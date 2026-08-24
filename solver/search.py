# -*- coding: utf-8 -*-
"""
A* solver producing MOVE-optimal solutions.

Move-optimal (not push-optimal) is required because ``par`` drives the
three-star rating the player sees.  If par were push-optimal the rating
would be unreachable and the whole progression system would be a lie.

Heuristic
---------
Lower bound on remaining moves = optimal assignment of boxes to goals under
push-distance.  Push distance is itself a lower bound on move distance (each
push costs at least one move), and the optimal assignment is a lower bound
on any assignment, so the heuristic is admissible and A* returns a genuine
optimum.

When pits are present a box may legally vanish instead of reaching a goal,
so the assignment degenerates; there we fall back to a per-box minimum,
which is weaker but still admissible.
"""

import heapq
import time

from ..core.board import UP, DOWN, LEFT, RIGHT
from ..core.rules import try_move, try_pull, try_bomb, step_game
from .deadlock import DeadlockTable

INF = float('inf')


# ------------------------------------------------------------ push metric

def push_distances(board, target, soft_walls=frozenset()):
    """Minimum pushes to bring a box from any cell to ``target``.

    ``soft_walls`` are treated as open.  With a bomb in the inventory the
    player can remove an ordinary wall, so counting it as solid would make
    the bound inadmissible in the wrong direction (it would overestimate,
    and A* would report unsolvable).
    """
    dist = {target: 0}
    queue = [target]
    head = 0
    walls = board.walls - soft_walls
    while head < len(queue):
        cell = queue[head]
        head += 1
        base = dist[cell]
        for d in (UP, DOWN, LEFT, RIGHT):
            delta = board.deltas[d]
            prev = cell - delta
            pusher = prev - delta
            if prev in walls or pusher in walls:
                continue
            if prev in dist:
                continue
            dist[prev] = base + 1
            queue.append(prev)
    return dist


# ------------------------------------------------------ hungarian O(n^3)

def hungarian(cost):
    """Minimum-cost assignment.  cost is n x m (n <= m).  Returns the total."""
    n = len(cost)
    if n == 0:
        return 0
    m = len(cost[0])
    u = [0] * (n + 1)
    v = [0] * (m + 1)
    p = [0] * (m + 1)
    way = [0] * (m + 1)

    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            for j in range(1, m + 1):
                if used[j]:
                    continue
                cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j] = cur
                    way[j] = j0
                if minv[j] < delta:
                    delta = minv[j]
                    j1 = j
            if delta == INF:
                return INF
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1

    total = 0
    for j in range(1, m + 1):
        if p[j]:
            total += cost[p[j] - 1][j - 1]
    return total


# ---------------------------------------------------------------- solver

class Solver(object):

    def __init__(self, board, max_nodes=600000, timeout=10.0,
                 with_items=True):
        self.board = board
        self.max_nodes = max_nodes
        self.timeout = timeout
        self.with_items = with_items
        self.dl = DeadlockTable(board)
        self.goals = sorted(board.goals)
        self.sinks = sorted(set(board.pits) | set(board.deep))
        soft = frozenset()
        if board.items0[1] > 0:
            soft = frozenset(self._bombable_walls())
        self.gdist = {}
        for g in self.goals:
            self.gdist[g] = push_distances(board, g, soft)
        self.sdist = {}
        for s in self.sinks:
            self.sdist[s] = push_distances(board, s, soft)
        self.has_pits = bool(self.sinks)
        # Ice makes one push travel several cells and portals are shortcuts;
        # in both cases push-distance OVERESTIMATES the true cost and would
        # break admissibility.  Fall back to a weak but sound bound: every
        # unsatisfied goal still needs at least one push, hence one move.
        self.exotic = bool(board.ice) or bool(board.portals)
        self.echo_macros = self._build_macros()
        self.nodes = 0
        self.reason = ''

    def _build_macros(self):
        """All direction sequences the echo body could have been given.

        Capped hard: 4**n grows fast and these branches only appear on the
        few states where the player stands on a pad, so a small cap keeps
        chapter 7 searchable while still covering every useful replay.
        """
        limit = min(self.board.echo_limit, 4)
        if limit <= 0 or not self.board.echo_pads:
            return []
        out = []
        frontier = [()]
        for _ in range(limit):
            nxt = []
            for seq in frontier:
                for d in (UP, DOWN, LEFT, RIGHT):
                    cand = seq + (d,)
                    out.append(cand)
                    nxt.append(cand)
            frontier = nxt
        return out

    def _bombable_walls(self):
        b = self.board
        out = []
        for w in b.walls:
            x, y = b.xy(w)
            if x == 0 or y == 0 or x == b.width - 1 or y == b.height - 1:
                continue
            out.append(w)
        return out

    # -- heuristic -------------------------------------------------------

    def h(self, st):
        boxes = [b for b in st.boxes if b not in self.board.goals]
        open_goals = [g for g in self.goals if g not in st.boxes]
        if not open_goals:
            return 0
        if not boxes:
            return INF

        if self.exotic:
            return len(open_goals)

        if self.has_pits or len(boxes) != len(open_goals):
            # Anchor on goals, not on boxes: a surplus box may legitimately
            # end its life on a pressure plate or in a pit, so demanding that
            # EVERY box can reach a goal would wrongly declare the level dead.
            total = 0
            for g in open_goals:
                best = INF
                table = self.gdist[g]
                for box in boxes:
                    dv = table.get(box)
                    if dv is not None and dv < best:
                        best = dv
                if best is INF:
                    return INF
                total += best
            return total

        rows = []
        for box in boxes:
            row = []
            for g in open_goals:
                dv = self.gdist[g].get(box)
                row.append(INF if dv is None else dv)
            rows.append(row)
        return hungarian(rows)

    # -- successors ------------------------------------------------------

    def successors(self, st):
        # Must go through step_game, never try_move: try_move resolves the
        # player only, while step_game also advances the echo body.  Using
        # the former here made the solver believe the echo never moves, so
        # plate-held doors never opened and every chapter-7 level looked
        # unsolvable.
        board = self.board
        out = []
        for d in (UP, DOWN, LEFT, RIGHT):
            nxt = step_game(board, st, ('move', d))
            if nxt is not None:
                out.append((('move', d), nxt))
        if self.echo_macros and st.echo < 0 and st.player in board.echo_pads:
            for seq in self.echo_macros:
                nxt = step_game(board, st, ('echo', seq))
                if nxt is not None:
                    out.append((('echo', seq), nxt))
        if self.with_items:
            pull, bomb, _ = st.items
            if pull > 0:
                for d in (UP, DOWN, LEFT, RIGHT):
                    nxt = step_game(board, st, ('pull', d))
                    if nxt is not None:
                        out.append((('pull', d), nxt))
            if bomb > 0:
                for d in (UP, DOWN, LEFT, RIGHT):
                    nxt = step_game(board, st, ('bomb', d))
                    if nxt is not None:
                        out.append((('bomb', d), nxt))
        return out

    # -- main ------------------------------------------------------------

    def solve(self, start=None):
        board = self.board
        if start is None:
            start = board.start_state
        if start.is_won(board):
            return []

        t0 = time.time()
        h0 = self.h(start)
        if h0 is INF:
            self.reason = 'unreachable'
            return None

        counter = 0
        open_heap = [(h0, 0, counter, start)]
        best_g = {start.key(): 0}
        parent = {start.key(): (None, None)}
        self.nodes = 0

        while open_heap:
            f, g, _, st = heapq.heappop(open_heap)
            key = st.key()
            if g > best_g.get(key, INF):
                continue

            self.nodes += 1
            if self.nodes % 4096 == 0:
                if time.time() - t0 > self.timeout:
                    self.reason = 'timeout'
                    return None
                if self.nodes > self.max_nodes:
                    self.reason = 'node limit'
                    return None

            if st.is_won(board):
                return self._rebuild(parent, key)

            for action, nxt in self.successors(st):
                nkey = nxt.key()
                # recording costs the player one keypress per recorded move
                ng = g + (len(action[1]) if action[0] == 'echo' else 1)
                if ng >= best_g.get(nkey, INF):
                    continue
                if self.dl.is_dead(nxt):
                    continue
                hv = self.h(nxt)
                if hv is INF:
                    continue
                best_g[nkey] = ng
                parent[nkey] = (key, action)
                counter += 1
                heapq.heappush(open_heap, (ng + hv, ng, counter, nxt))

        self.reason = 'exhausted'
        return None

    def _rebuild(self, parent, key):
        actions = []
        while True:
            prev, action = parent[key]
            if prev is None:
                break
            actions.append(action)
            key = prev
        actions.reverse()
        return actions


def solve_board(board, timeout=10.0, max_nodes=600000):
    s = Solver(board, max_nodes=max_nodes, timeout=timeout)
    sol = s.solve()
    return sol, {'nodes': s.nodes, 'reason': s.reason}


def solvable_from(board, state, timeout=1.5, max_nodes=40000, solver=None):
    """Cheap yes/no reachability probe used by the foresight metric.

    Returns True / False / None, where None means 'budget exhausted, unknown'.
    Unknown results are discarded by callers rather than guessed at.
    """
    s = solver or Solver(board, max_nodes=max_nodes, timeout=timeout)
    s.max_nodes = max_nodes
    s.timeout = timeout
    sol = s.solve(state)
    if sol is not None:
        return True
    if s.reason in ('timeout', 'node limit'):
        return None
    return False


def replay(board, actions):
    """Apply a solution, returning the final state (or None if invalid)."""
    from ..core.rules import step_game
    st = board.start_state
    for a in actions:
        st = step_game(board, st, a)
        if st is None:
            return None
    return st
