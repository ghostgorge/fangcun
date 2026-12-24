# -*- coding: utf-8 -*-
"""
Deadlock detection and push-distance tables.

Every detector must be SOUND: it may only report "dead" when the position is
genuinely unsolvable.  A false positive makes the solver miss real solutions,
which silently corrupts every par value downstream -- and shows the player a
"this position is lost" mark on a position that is not.

Version 1 got this wrong twice.  It condemned any box touching a wall whose
row held no goal (a one-cell stub is a wall too, and a box walks past it),
and it condemned surplus boxes for sitting in a corner (a box nobody needs
may sit wherever it likes).  Both are gone; everything below is phrased as a
COUNT of boxes that can still be useful, so spare boxes cost nothing.

The tables are built on a graph of cells a box might travel between that is
deliberately generous -- doors and flaps count as open, pits as filled, portals as
free, and ice as somewhere a box may stop or not.  Generous means a "no" is
a real no.
"""

from ..core.board import (UP, DOWN, LEFT, RIGHT, DIRS, PULL, BOMB, SWAP,
                          FAN, DYE, GLUE, opposite)

INF = float('inf')

# Items that move a box, a wall or a colour some other way than by pushing.
# The patch is not one of them: the tables count pits as filled already.
WILD = (PULL, BOMB, SWAP, FAN, DYE, GLUE)

ANY_CUT = 'any'                        # push_tables(): scissors still in hand


class DeadlockTable(object):
    """Per-board precomputed deadlock knowledge."""

    def __init__(self, board):
        self.board = board
        self.plain_goals = board.goals - board.red_goals
        self.dist = {}                     # blasted walls -> goal -> table
        self._loose = {}                   # the same for glued boxes
        self._dead = {}
        self.dead_cells = self._compute_dead_cells()

    # ---------------------------------------------------------------- tables

    def push_tables(self, blasted=frozenset()):
        """goal -> {cell: least pushes to bring a box from cell to goal}."""
        got = self.dist.get(blasted)
        if got is None:
            got = dict((g, self._push_distances(g, self._solid(blasted)))
                       for g in self.board.goals)
            self.dist[blasted] = got
        return got

    def loose_tables(self, blasted=frozenset()):
        """goal -> {cell: least steps} for a box that is glued to another.

        It may be moved from its mate's side, so there need not be room for
        a pusher behind it, and pinwheels and portals mean nothing to it.
        What is left is the plain distance, ice being free."""
        got = self._loose.get(blasted)
        if got is None:
            solid = self._solid(blasted)
            got = {}
            for goal in self.board.goals:
                dist, now, cost = {goal: 0}, [goal], 0
                while now:
                    later = []
                    while now:
                        cell = now.pop()
                        if dist[cell] < cost:
                            continue
                        for d in self.board.deltas:
                            prev = cell + d
                            if prev in solid:
                                continue
                            c = 0 if prev in self.board.ice else 1
                            if cost + c < dist.get(prev, INF):
                                dist[prev] = cost + c
                                (later if c else now).append(prev)
                    now = later
                    cost += 1
                got[goal] = dist
            self._loose[blasted] = got
        return got

    def _solid(self, blasted):
        if blasted is ANY_CUT:
            b = self.board
            blasted = b.walls - b.void - b.frame
        return self.board.walls - blasted

    def _edges_into(self, cell, solid):
        """(previous cell, cost) pairs: one box step that can end here.

        A box gliding on ice or carried by a pinwheel moves on without being
        pushed again, so those steps are free.
        """
        b = self.board
        landings = [cell]
        partner = b.portals.get(cell)
        if partner is not None:
            landings.append(partner)       # came out of the other mouth
        for land in landings:
            for d in DIRS:
                if b.wind.get(land) == opposite(d):
                    continue
                prev = land - b.deltas[d]
                if prev in solid:
                    continue
                carried = b.wind.get(prev) == d
                if not carried and prev - b.deltas[d] in solid:
                    continue               # nowhere for the pusher to stand
                yield prev, 0 if carried or prev in b.ice else 1

    def _push_distances(self, target, solid):
        dist = {target: 0}
        layer = [target]
        cost = 0
        while layer:
            later = []
            while layer:                   # exhaust free steps first
                cell = layer.pop()
                if dist[cell] < cost:
                    continue
                for prev, c in self._edges_into(cell, solid):
                    if cost + c < dist.get(prev, INF):
                        dist[prev] = cost + c
                        (later if c else layer).append(prev)
            layer = later
            cost += 1
        return dist

    def _compute_dead_cells(self):
        """Cells where no box can ever do any good again: it reaches neither
        a goal nor a hole.  Shown by the debug overlay."""
        b = self.board
        if any(b.items0) or b.loot:
            return frozenset()
        live = set(b.goals) | b.pits | b.deep | b.thin
        queue = list(live)
        while queue:
            for prev, _ in self._edges_into(queue.pop(), b.walls):
                if prev not in live:
                    live.add(prev)
                    queue.append(prev)
        return b.floor_cells - live

    # --------------------------------------------------------------- checks

    def _movable_only_by_pushing(self, st):
        """False while an item in hand, or still on the floor, could move a
        box or a wall in some other way."""
        for slot in WILD:
            if st.items[slot] > 0:
                return False
        for cell in st.loot:
            if self.board.loot[cell] in WILD:
                return False
        return True

    def uses_left(self, st):
        """(boxes that items could still get hold of, tables key): what the
        player holds or could still pick up.  Glue takes two boxes, and so
        may a thread or a fan once boxes can come in pairs.  While scissors
        are among it, every wall that could be cut counts as gone."""
        left = list(st.items)
        for cell in st.loot:
            left[self.board.loot[cell]] += 1
        both = 2 if st.glue or left[GLUE] else 1
        return ((left[PULL] + left[FAN]) * both + 2 * left[GLUE]
                + left[SWAP] + left[DYE],
                ANY_CUT if left[BOMB] else st.blasted)

    def _frozen(self, st, box, boxes, seen):
        """A box is frozen if it cannot move on either axis, counting other
        frozen boxes as walls.  Recursion guarded by ``seen``."""
        b = self.board
        if st.mate(box) >= 0:
            return False                   # its mate may drag it along
        seen = seen | {box}

        def solid(cell):
            if b.is_wall(cell, st):
                return True
            if cell in seen:
                return True
            return cell in boxes and self._frozen(st, cell, boxes, seen)

        return ((solid(box + b.deltas[UP]) or solid(box + b.deltas[DOWN]))
                and (solid(box + b.deltas[LEFT])
                     or solid(box + b.deltas[RIGHT])))

    def _short_of_boxes(self, st, goals, boxes, frozen_check, tables):
        """Not enough boxes of this colour can still reach a goal."""
        if len(boxes) < len(goals):
            return True
        if tables is None:
            return False
        spare = len(boxes) - len(goals)
        for box in boxes:
            if box in goals:
                continue
            useful = st.mate(box) >= 0 or any(box in tables[g]
                                              for g in goals)
            if useful and frozen_check:
                useful = not self._frozen(st, box, st.boxes, frozenset())
            if not useful:
                spare -= 1
                if spare < 0:
                    return True
        return False

    def is_dead(self, st):
        """True means: this position can never be won."""
        by_push = self._movable_only_by_pushing(st)
        if not by_push and (st.items[DYE] > 0 or any(
                self.board.loot[c] == DYE for c in st.loot)):
            # colours can still change: only the total is certain
            return len(st.boxes) < len(self.board.goals)
        key = (st.boxes, st.red, st.blasted, by_push, st.glue)
        got = self._dead.get(key)
        if got is None:
            tables = self.push_tables(st.blasted) if by_push else None
            got = (self._short_of_boxes(st, self.plain_goals,
                                        st.boxes - st.red, by_push, tables)
                   or self._short_of_boxes(st, self.board.red_goals,
                                           st.red, by_push, tables))
            self._dead[key] = got
        return got


def dead_cell_set(board):
    """Public helper for the in-game debug overlay."""
    return DeadlockTable(board).dead_cells
