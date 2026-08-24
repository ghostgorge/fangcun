# -*- coding: utf-8 -*-
"""
Deadlock detection.

Ordered cheapest-first.  Every detector must be SOUND: it may only report
"dead" when the position is genuinely unsolvable.  A false positive makes
the solver miss real solutions, which silently corrupts every par value
and every difficulty metric downstream.

Because of that, detectors switch themselves off whenever a mechanic makes
their reasoning unsafe:

    pull item   -> boxes can be dragged out of corners      -> all off
    bomb item   -> topology can change                      -> all off
    ice         -> a box may slide *through* a "dead" cell   -> table off
    portals     -> non-local topology                        -> table off
    doors       -> topology changes as plates toggle         -> table off

Corner and freeze detection stay valid under ice and portals: a box wedged
between two orthogonal walls cannot be pushed by anything, on any surface.
"""

from ..core.board import UP, DOWN, LEFT, RIGHT


class DeadlockTable(object):
    """Per-board precomputed deadlock knowledge."""

    __slots__ = ('board', 'dead_cells', 'use_table', 'use_corner',
                 'use_wall', 'goal_rows', 'goal_cols')

    def __init__(self, board):
        self.board = board
        items = board.items0
        has_pull = items[0] > 0
        has_bomb = items[1] > 0
        exotic = bool(board.ice) or bool(board.portals) or bool(board.doors)

        self.use_corner = not (has_pull or has_bomb)
        # Wall deadlock argues 'this row has no goal, so the box is doomed'.
        # A portal lets a box leave its row entirely and ice can carry it
        # past the wall run, so the argument only holds on plain boards.
        self.use_wall = self.use_corner and not exotic
        self.use_table = self.use_corner and not exotic

        self.dead_cells = frozenset()
        if self.use_table:
            self.dead_cells = self._compute_dead_cells()

        # rows/cols that contain at least one goal or pit (for wall deadlock)
        self.goal_rows = set()
        self.goal_cols = set()
        targets = set(board.goals) | set(board.pits) | set(board.deep)
        for t in targets:
            x, y = board.xy(t)
            self.goal_rows.add(y)
            self.goal_cols.add(x)

    # ---------------------------------------------------------------- table

    def _compute_dead_cells(self):
        """Reverse BFS: which cells can a box ever be pushed *from* to reach
        a goal (or a pit)?  Everything else is a dead cell."""
        b = self.board
        walls = b.walls
        live = set(b.goals) | set(b.pits) | set(b.deep)
        queue = list(live)

        while queue:
            cell = queue.pop()
            for d in (UP, DOWN, LEFT, RIGHT):
                delta = b.deltas[d]
                prev = cell - delta          # where the box stood before
                pusher = prev - delta        # where the player must stand
                if prev in walls or pusher in walls:
                    continue
                if prev in live:
                    continue
                live.add(prev)
                queue.append(prev)

        dead = set()
        for cell in self.board.floor_cells:
            if cell not in live:
                dead.add(cell)
        return frozenset(dead)

    # --------------------------------------------------------------- checks

    def _corner_dead(self, st, box):
        b = self.board
        if box in b.goals:
            return False
        if box in st.pits:
            return False
        up = b.is_wall(box + b.deltas[UP], st)
        down = b.is_wall(box + b.deltas[DOWN], st)
        left = b.is_wall(box + b.deltas[LEFT], st)
        right = b.is_wall(box + b.deltas[RIGHT], st)
        return (up or down) and (left or right)

    def _wall_dead(self, st, box):
        """Box pinned flat against a long wall with no goal on that line."""
        b = self.board
        if box in b.goals or box in st.pits:
            return False
        x, y = b.xy(box)
        if b.is_wall(box + b.deltas[UP], st) or b.is_wall(box + b.deltas[DOWN], st):
            if y not in self.goal_rows:
                return True
        if b.is_wall(box + b.deltas[LEFT], st) or b.is_wall(box + b.deltas[RIGHT], st):
            if x not in self.goal_cols:
                return True
        return False

    def _frozen(self, st, box, boxes, seen):
        """A box is frozen if it cannot move on either axis, counting other
        frozen boxes as walls.  Recursion guarded by ``seen``."""
        b = self.board
        if box in seen:
            return True
        seen = seen | {box}

        def solid(cell):
            if b.is_wall(cell, st):
                return True
            if cell in boxes:
                return self._frozen(st, cell, boxes, seen)
            return False

        v_block = solid(box + b.deltas[UP]) or solid(box + b.deltas[DOWN])
        h_block = solid(box + b.deltas[LEFT]) or solid(box + b.deltas[RIGHT])
        return v_block and h_block

    def is_dead(self, st):
        """Top-level test.  True means: this position can never be won."""
        b = self.board

        # -- resource deadlock (pit mechanic) --------------------------------
        # every remaining goal needs a box, and pits already ate some
        n_goals = 0
        for g in b.goals:
            if g not in st.boxes:
                n_goals += 1
        free_boxes = 0
        for box in st.boxes:
            if box not in b.goals:
                free_boxes += 1
        if free_boxes < n_goals:
            return True

        if not self.use_corner:
            return False

        boxes = st.boxes
        for box in boxes:
            if box in b.goals:
                continue
            if self.use_table and box in self.dead_cells:
                return True
            if self._corner_dead(st, box):
                return True
            if self.use_wall and self._wall_dead(st, box):
                return True

        # freeze groups: only meaningful when a non-goal box is involved
        for box in boxes:
            if box in b.goals:
                continue
            if self._frozen(st, box, boxes, frozenset()):
                return True
        return False


def dead_cell_set(board):
    """Public helper for the in-game debug overlay."""
    return DeadlockTable(board).dead_cells
