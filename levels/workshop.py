# -*- coding: utf-8 -*-
"""
Levels made by the player: the sheet they are cut from, and the drawer they
are kept in.  No pygame in here, so all of it can be tested.

On a sheet a cell is nothing (None), floor or a piece.  The outer wall is
never drawn by hand: it grows around whatever floor there is.  That way a
level cannot leak, which is the mistake everybody makes with a plain grid
editor.  Inner walls are ordinary pieces.
"""

import os
import random
import time
import uuid

from ..core.board import ITEM_KEYS, NO_ITEMS, DYE
from ..core.rules import line_cost
from ..solver.rating import measure, at_a_glance
from ..solver.search import Solver, replay
from .loader import (parse_level, split_collection, format_solution,
                     LevelError, TILES, _outside, _parse_header)

W, H = 20, 14                  # the sheet; the outer ring is only for walls

# things that stand on something, and the letter for every combination the
# file format knows
STANDS = {'@': {' ': '@', '.': '+', '~': 'a'},
          '$': {' ': '$', '.': '*', 'R': '%', '~': 'b', 'p': 'P', 't': 'T'},
          'r': {' ': 'r', '.': '!', 'R': '&'},
          'M': {' ': 'M'}}
SPLIT = dict((ch, (piece, base)) for piece, on in STANDS.items()
             for base, ch in on.items())
TURN = {'^': '>', '>': 'v', 'v': '<', '<': '^'}
PORTAL = '12'                  # one tool for both mouths
MAX_ITEMS = 9


def split(ch):
    """(what stands there or None, what it stands on)"""
    return SPLIT.get(ch, (None, ch))


class Sheet(object):

    def __init__(self):
        self.id = uuid.uuid4().hex[:8]
        self.name = ''
        self.theme = 1
        self.echo = 0
        self.dark = 0
        self.items = list(NO_ITEMS)
        self.cells = [None] * (W * H)
        self.forget()

    def forget(self):
        """The level changed, so whatever was proved about it is void."""
        self.par = self.rating = 0
        self.solution = ()
        self.glance = None

    @classmethod
    def starter(cls):
        """A small room that can be played at once and built upon."""
        s = cls()
        for y in range(4, 9):
            for x in range(6, 13):
                s.cells[y * W + x] = ' '
        for x, y, ch in ((8, 6, '@'), (9, 6, '$'), (11, 6, '.')):
            s.cells[y * W + x] = ch
        return s

    # -------------------------------------------------------------- drawing

    @staticmethod
    def inside(i):
        return 0 < i % W < W - 1 and 0 < i // W < H - 1

    def put(self, i, tool):
        """Place a piece.  Returns whether anything changed."""
        if not self.inside(i):
            return False
        old = self.cells[i]
        stands, base = split(old)
        if tool in STANDS:
            new = STANDS[tool].get(base, STANDS[tool][' '])
        elif tool == PORTAL:
            if base in ('1', '2'):
                return False
            n = [self.cells.count(c) for c in PORTAL]
            new = PORTAL[0] if n[0] <= n[1] else PORTAL[1]
        elif stands and tool in STANDS[stands]:
            new = STANDS[stands][tool]
        else:
            new = tool
        if new == old:
            return False
        if tool in '@M':                   # there is only one of each
            for k, ch in enumerate(self.cells):
                if split(ch)[0] == tool:
                    self.cells[k] = split(ch)[1]
        self.cells[i] = new
        if new == 'E' and not self.echo:
            self.echo = 3
        self.forget()
        return True

    def turn(self, i):
        """Turn a pinwheel a quarter."""
        if self.cells[i] in TURN:
            self.cells[i] = TURN[self.cells[i]]
            self.forget()
            return True
        return False

    def erase(self, i):
        """One layer: what stands there, then the ground, then the floor."""
        old = self.cells[i]
        if old is None:
            return False
        stands, base = split(old)
        self.cells[i] = base if stands else None if old == ' ' else ' '
        self.forget()
        return True

    def shift(self, dx, dy):
        """Move everything one cell over, if there is room."""
        new = [None] * (W * H)
        for i, ch in enumerate(self.cells):
            if ch is None:
                continue
            j = i + dx + dy * W
            if abs(i % W + dx - j % W) or not 0 <= j < W * H \
                    or not self.inside(j):
                return False
            new[j] = ch
        self.cells = new
        return True

    def walls(self):
        """Empty cells that become outer wall: all that touch the floor."""
        out = set()
        for i, ch in enumerate(self.cells):
            if ch is None or ch == '#':
                continue
            for dy in (-W, 0, W):
                for dx in (-1, 0, 1):
                    if self.cells[i + dy + dx] is None:
                        out.add(i + dy + dx)
        return out

    def snapshot(self):
        return (tuple(self.cells), self.echo, self.dark, tuple(self.items),
                self.theme, self.par, self.rating, self.solution, self.glance)

    def restore(self, shot):
        (cells, self.echo, self.dark, items, self.theme, self.par,
         self.rating, self.solution, self.glance) = shot
        self.cells, self.items = list(cells), list(items)

    # ----------------------------------------------------------------- text

    def rows(self):
        """The level as drawn rows, outline closed, cut to size."""
        grown = self.walls()
        cells = ['#' if i in grown else ' ' if ch is None else ch
                 for i, ch in enumerate(self.cells)]
        blank = _outside(cells, W, H)
        for i, ch in enumerate(self.cells):
            if ch is None and i not in grown and i not in blank:
                cells[i] = '#'             # a hole in the middle is solid
        rows = [''.join(cells[y * W:(y + 1) * W]).rstrip() for y in range(H)]
        while rows and not rows[0]:
            rows.pop(0)
        while rows and not rows[-1]:
            rows.pop()
        left = min([len(r) - len(r.lstrip()) for r in rows if r] or [0])
        return [r[left:] for r in rows]

    def text(self, private=True):
        """As stored.  Without ``private`` it is what one hands to others."""
        head = []
        if private:
            head.append(('id', self.id))
        head += [('name', self.name), ('theme', self.theme)]
        if self.echo and 'E' in self.cells:
            head.append(('echo', self.echo))
        if self.dark:
            head.append(('dark', self.dark))
        if any(self.items):
            head.append(('items', ','.join('%s=%d' % (k, n) for k, n in
                                           zip(ITEM_KEYS, self.items) if n)))
        if self.solution:
            head += [('par', self.par), ('rating', self.rating),
                     ('solution', format_solution(self.solution))]
        return '\n'.join(['; %s: %s' % kv for kv in head] + self.rows())

    @classmethod
    def from_text(cls, text):
        """Any XSB level, ours or from anywhere else.  LevelError if it is
        none, or if it does not fit on the sheet."""
        lines = text.replace('\r', '').replace('\t', '    ').split('\n')
        head = [l for l in lines if l.lstrip().startswith(';')]
        grid = [l.rstrip() for l in lines if not l.lstrip().startswith(';')]
        meta = _parse_header(head)
        extra = {}
        for l in head:
            k, _, v = l.strip()[1:].partition(':')
            extra[k.strip().lower()] = v.strip()
        # Elsewhere - and _ mean floor, and titles or authors may stand
        # between the levels.
        grid = [l.replace('-', ' ').replace('_', ' ') for l in grid
                if '#' in l or not l]
        while grid and not grid[0]:
            grid.pop(0)
        while grid and not grid[-1]:
            grid.pop()
        for l in grid:
            for ch in l:
                if ch not in TILES:
                    raise LevelError('unknown tile %r' % ch)
        if not grid:
            raise LevelError('empty level body')
        left = min(len(l) - len(l.lstrip()) for l in grid if l)
        grid = [l[left:] for l in grid]
        w, h = max(len(l) for l in grid), len(grid)
        if w > W or h > H:
            raise LevelError('too big')
        s = cls()
        ox, oy = (W - w) // 2, (H - h) // 2
        flat = [' '] * (W * H)
        for y, l in enumerate(grid):
            for x, ch in enumerate(l):
                flat[(oy + y) * W + ox + x] = ch
        blank = _outside(flat, W, H)
        s.cells = [None if i in blank else ch for i, ch in enumerate(flat)]
        for i, ch in enumerate(s.cells):
            if ch not in (None, '#') and not s.inside(i):
                raise LevelError('outline is not closed')
        # outer walls grow by themselves; keep only what would not
        for i in [i for i, ch in enumerate(s.cells) if ch == '#']:
            near = [i + dx + dy for dy in (-W, 0, W) for dx in (-1, 0, 1)
                    if 0 <= i % W + dx < W and 0 <= i + dx + dy < W * H]
            edge = len(near) < 9 or any(flat[j] == ' ' and j in blank
                                        for j in near)
            if edge and any(s.cells[j] not in (None, '#') for j in near):
                s.cells[i] = None
        s.name = meta['name'] or extra.get('title', '')
        s.echo, s.dark = meta['echo'], max(0, min(3, meta['dark']))
        s.items = [max(0, min(MAX_ITEMS, n)) for n in meta['items']]
        s.par, s.rating = meta['par'], meta['rating']
        s.solution = meta['solution']
        try:
            s.theme = max(1, int(extra.get('theme', meta['chapter'] or 1)))
        except ValueError:
            pass
        if extra.get('id'):
            s.id = extra['id']
        return s

    # ------------------------------------------------------------- checking

    def problem(self):
        """Why this cannot be played yet: a key for the interface, or ''."""
        have = {}
        for ch in self.cells:
            stands, base = split(ch)
            for part in (stands, base):
                have[part] = have.get(part, 0) + 1

        def n(ch):
            return have.get(ch, 0)
        if not n('@'):
            return 'w_player'
        if not n('.') + n('R'):
            return 'w_goal'
        if n('$') + n('r') < n('.') + n('R'):
            return 'w_boxes'
        dyes = self.items[DYE] + n('D')
        if max(0, n('.') - n('$')) + max(0, n('R') - n('r')) > dyes:
            return 'w_colour'
        if n('1') != n('2'):
            return 'w_portal'
        board = self.board()
        if board.start_state.is_won(board):
            return 'w_done'
        return ''

    def board(self):
        """The playable board.  LevelError if there is a problem()."""
        b = parse_level(self.text())
        b.chapter, b.index = self.theme, 0
        return b


# ----------------------------------------------------------------- solving

class Task(object):
    """Something slow done on a thread of the caller's choosing."""

    def __init__(self):
        self.stopped = False
        self.solver = None
        self.done = False
        self.result = None

    def stop(self):
        self.stopped = True
        if self.solver is not None:
            self.solver.cancelled = True

    def solve(self, board, nodes, seconds):
        self.solver = Solver(board, max_nodes=nodes, timeout=seconds)
        if self.stopped:
            self.solver.cancelled = True
        return self.solver.solve(), self.solver.reason


class Check(Task):
    """Is it solvable, how short, how hard?  ``result`` is
    (solution or None, reason, par, rating, at a glance)."""

    def __init__(self, sheet, nodes=1500000, seconds=60.0):
        Task.__init__(self)
        self.board = sheet.board()
        self.limits = nodes, seconds

    def run(self):
        try:
            sol, reason = self.solve(self.board, *self.limits)
            if sol:
                cost = line_cost(sol)
                hard = measure(self.board, sol, cost)
                easy = at_a_glance(self.board, 60000)
                self.result = (tuple(sol), '', cost, hard.rating, easy)
            else:
                self.result = (None, reason, 0, 0, None)
        finally:
            self.done = True


class Arrange(Task):
    """Moves boxes, goals and the player around on the given ground and
    keeps the hardest arrangement it can solve.  The levels of the game were
    laid out in the same way, only by a much faster program
    (tools/forge); this one is for getting an idea."""

    def __init__(self, sheet, seconds=25.0, seed=None):
        Task.__init__(self)
        self.shot = sheet.snapshot()
        self.seconds = seconds
        self.rng = random.Random(seed)
        self.tries = self.solved = 0
        self.best = None                   # (score, cells, facts)

    def _pieces(self, cells):
        """What is loose, and the cells it may go to."""
        pieces, ground = [], list(cells)
        for i, ch in enumerate(cells):
            stands, base = split(ch)
            if stands in ('@', '$', 'r'):
                pieces.append(stands)
                ground[i] = base
            if base in ('.', 'R'):
                pieces.append(base)
                ground[i] = ' '
        return pieces, ground

    @staticmethod
    def _paint(ground, layout):
        cells = list(ground)
        for piece, i in layout:
            if piece not in STANDS:
                cells[i] = piece
        for piece, i in layout:
            if piece in STANDS:
                new = STANDS[piece].get(cells[i])
                if new is None or split(cells[i])[0]:
                    return None
                cells[i] = new
        return cells

    def run(self):
        try:
            self._run()
        finally:
            self.done = True

    def _run(self):
        rng, sheet = self.rng, Sheet()
        sheet.restore(self.shot)
        pieces, ground = self._pieces(sheet.cells)
        free = [i for i, ch in enumerate(ground) if ch == ' ']
        if len(free) < len(pieces) + 1 or len(pieces) < 3:
            return
        end = time.time() + self.seconds
        layout, value, stale = None, -1e9, 0
        while time.time() < end and not self.stopped:
            new = list(layout) if layout else \
                [(p, rng.choice(free)) for p in pieces]
            if layout:
                for _ in range(1 + (rng.random() < .35)):
                    k = rng.randrange(len(new))
                    new[k] = (new[k][0], rng.choice(free))
            cells = self._paint(ground, new)
            if cells is None:
                continue
            sheet.cells = cells
            if sheet.problem():
                continue
            self.tries += 1
            board = sheet.board()
            sol, _ = self.solve(board, 9000, 1.5)
            if not sol:
                stale += 1
            else:
                self.solved += 1
                cost = line_cost(sol)
                hard = measure(board, sol, cost)
                easy = at_a_glance(board, 6000)
                got = hard.rating - (250 if easy else 0)
                if got >= value:
                    stale = 0 if got > value else stale + 1
                    layout, value = new, got
                    if self.best is None or got > self.best[0]:
                        self.best = (got, cells, (tuple(sol), '', cost,
                                                  hard.rating, easy))
                else:
                    stale += 1
            if stale > 60:                 # stuck: begin somewhere else
                layout, value, stale = None, -1e9, 0
        self.result = self.best


def accept(sheet, facts):
    """Write down what a Check or an Arrange found out."""
    sheet.solution, _, sheet.par, sheet.rating, sheet.glance = facts


# ------------------------------------------------------------------ drawer

class Drawer(object):
    """All own levels, in one text file."""

    def __init__(self, path):
        self.path = path
        self.sheets = []
        self.spoilt = []                   # blocks nobody can read: kept
        try:
            with open(path, encoding='utf-8') as f:
                text = f.read()
        except (IOError, OSError, UnicodeDecodeError):
            return
        for block in split_collection(text):
            try:
                self.sheets.append(Sheet.from_text(block))
            except LevelError:
                self.spoilt.append(block)

    def save(self):
        """Write to the side first: a crash must not cost anybody's work."""
        text = '\n---\n'.join([s.text() for s in self.sheets] + self.spoilt)
        try:
            tmp = self.path + '.new'
            with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text + '\n')
            os.replace(tmp, self.path)
            return True
        except (IOError, OSError):
            return False

    def take_in(self, text, name='%d'):
        """Add every level found in a text.  (how many, how many refused)"""
        got = bad = 0
        for block in split_collection(foreign(text)):
            if '#' not in block:           # titles, or no level at all
                continue
            try:
                s = Sheet.from_text(block)
            except LevelError:
                bad += 1
                continue
            s.id = uuid.uuid4().hex[:8]    # never the id of another sheet
            check_claim(s)
            s.name = s.name or name % (len(self.sheets) + 1)
            self.sheets.insert(0, s)
            got += 1
        if got:
            self.save()
        return got, bad


def foreign(text):
    """Level collections from elsewhere separate levels by blank lines."""
    if any(mark in text for mark in ('---', '; level:', '; theme:')):
        return text
    out, grid = [], False
    for line in text.replace('\r', '').split('\n'):
        wall = '#' in line and not line.lstrip().startswith(';')
        if grid and not wall and not line.strip():
            out.append('---')
            grid = False
        grid = grid or wall
        out.append(line)
    return '\n'.join(out)


def check_claim(sheet):
    """A level from somebody else says what its solution is.  Play it: the
    numbers are taken from what really happens, or dropped."""
    line = sheet.solution
    sheet.forget()
    if not line:
        return
    try:
        board = sheet.board()
        st = replay(board, line)
        if st is not None and st.is_won(board):
            sheet.solution, sheet.par = line, line_cost(line)
            sheet.rating = measure(board, line, sheet.par).rating
    except LevelError:
        pass
