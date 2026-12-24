# -*- coding: utf-8 -*-
"""
A* solver producing MOVE-optimal solutions.

Move-optimal (not push-optimal) is required because ``par`` drives the
three-star rating the player sees.  If par were push-optimal the rating
would be unreachable and the whole progression system would be a lie.

Cost is what the move counter shows: one per action, except that recording
an echo costs the steps that were walked to record it.

Heuristic
---------
Pushes still needed, as an optimal assignment of boxes to goals of their own
colour over the push-distance tables.  One turn moves one body, and a body
moves at most one box, so pushes bound moves from below; with a twin or an
echo on the board a turn can hold two pushes and the bound is halved.  Each
use of an item moves or recolours at most one box, and the boxes it never
touches have to be pushed the whole way: with W uses left, the W dearest
goals are free.  A push that moves a glued pair moves two boxes, so each of
them counts for half.  Every variant is admissible, and states are reopened when a
cheaper path turns up, so the first win popped is a true optimum.
"""

import heapq
import time

from ..core.rules import (step_game, legal_actions, echo_sequences,
                          finish_recording, action_cost, line_cost)
from .deadlock import DeadlockTable

INF = float('inf')


def assignment(cost, spare=0):
    """[least total of picking one distinct column per row when k rows may be
    left out, for k = 0..spare].  Rows are few (goals of one colour), so a DP
    over column subsets beats anything cleverer in Python."""
    best = {(0, 0): 0}                     # (columns used, rows left out)
    for row in cost:
        grown = {}
        for (used, out), total in best.items():
            if out < spare and total < grown.get((used, out + 1), INF):
                grown[used, out + 1] = total
            for j, c in enumerate(row):
                bit = 1 << j
                if used & bit or c == INF:
                    continue
                k = (used | bit, out)
                if total + c < grown.get(k, INF):
                    grown[k] = total + c
        best = grown
    least = [INF] * (spare + 1)
    for (used, out), total in best.items():
        least[out] = min(least[out], total)
    for k in range(spare):
        least[k + 1] = min(least[k + 1], least[k])
    return least


class Solver(object):

    def __init__(self, board, max_nodes=600000, timeout=10.0,
                 with_items=True, prune=True):
        self.board = board
        self.max_nodes = max_nodes
        self.timeout = timeout
        self.with_items = with_items
        self.prune = prune                 # False: plain uniform-cost search
        self.dl = DeadlockTable(board)
        self.nodes = 0
        self.reason = ''
        self.cancelled = False             # set from another thread to stop
        self._h = {}

    # -- heuristic -------------------------------------------------------

    def _pushes_left(self, goals, boxes, st, cuts, spare):
        """In half pushes."""
        tables = self.dl.push_tables(cuts)
        loose = self.dl.loose_tables(cuts) if st.glue else None
        rows = []
        for g in goals:
            rows.append([loose[g].get(b, INF) if st.mate(b) >= 0
                         else 2 * tables[g].get(b, INF) for b in boxes])
        return assignment(rows, spare)

    def h(self, st):
        wild, cuts = self.dl.uses_left(st)
        two_bodies = st.twin >= 0 or st.echo >= 0 or (
            self.board.echo_limit > 0 and bool(self.board.echo_pads))
        key = (st.boxes, st.red, cuts, wild, st.glue)
        got = self._h.get(key)
        if got is None:
            plain = self._pushes_left(self.dl.plain_goals,
                                      st.boxes - st.red, st, cuts, wild)
            red = self._pushes_left(self.board.red_goals, st.red, st, cuts,
                                    wild)
            got = min(plain[k] + red[wild - k] for k in range(wild + 1))
            if got != INF:
                got = (got + 1) // 2
            if two_bodies and got != INF:
                got = (got + 1) // 2
            self._h[key] = got
        return got

    # -- successors ------------------------------------------------------

    def successors(self, st):
        out = legal_actions(self.board, st)
        if not self.with_items:
            out = [p for p in out if p[0][0] == 'move']
        if st.echo < 0 and st.player in self.board.echo_pads:
            for seq in echo_sequences(self.board, st):
                out.append((('echo', seq), finish_recording(st, seq)))
        return out

    # -- main ------------------------------------------------------------

    def solve(self, start=None):
        board = self.board
        if start is None:
            start = board.start_state
        start = start.plain(board)
        self.nodes = 0
        self.reason = ''
        if start.is_won(board):
            return []

        t0 = time.time()
        prune = self.prune
        h0 = self.h(start) if prune else 0
        if h0 == INF or (prune and self.dl.is_dead(start)):
            self.reason = 'unreachable'
            return None

        counter = 0
        open_heap = [(h0, 0, counter, start)]
        best_g = {start: 0}
        parent = {start: (None, None)}

        while open_heap:
            _, neg_g, _, st = heapq.heappop(open_heap)
            g = -neg_g
            if g > best_g[st]:
                continue

            self.nodes += 1
            if self.nodes % 1024 == 0:
                if self.cancelled:
                    self.reason = 'cancelled'
                    return None
                if time.time() - t0 > self.timeout:
                    self.reason = 'timeout'
                    return None
                if self.nodes > self.max_nodes:
                    self.reason = 'node limit'
                    return None

            if st.is_won(board):
                return self._rebuild(parent, st)

            for action, nxt in self.successors(st):
                ng = g + action_cost(action)
                if ng >= best_g.get(nxt, INF):
                    continue
                hv = 0
                if prune:
                    if self.dl.is_dead(nxt):
                        continue
                    hv = self.h(nxt)
                    if hv == INF:
                        continue
                best_g[nxt] = ng
                parent[nxt] = (st, action)
                counter += 1
                heapq.heappush(open_heap, (ng + hv, -ng, counter, nxt))

        self.reason = 'exhausted'
        return None

    def _rebuild(self, parent, st):
        actions = []
        while True:
            st, action = parent[st]
            if st is None:
                break
            actions.append(action)
        actions.reverse()
        return actions


def solve_board(board, timeout=10.0, max_nodes=600000):
    s = Solver(board, max_nodes=max_nodes, timeout=timeout)
    sol = s.solve()
    return sol, {'nodes': s.nodes, 'reason': s.reason,
                 'cost': line_cost(sol) if sol is not None else None}


def replay(board, actions):
    """Apply a solution, returning the final state (or None if invalid)."""
    st = board.start_state
    for a in actions:
        st = step_game(board, st, a)
        if st is None:
            return None
    return st
