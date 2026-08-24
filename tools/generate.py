# -*- coding: utf-8 -*-
"""
Level generator.

Strategy: reverse generation.  Start from the SOLVED position (every box
sitting on a goal) and drag boxes backwards.  Any position reached this way
is solvable by construction -- replaying the drags forwards is a valid
solution -- which turns level building from rejection sampling with a ~1%
hit rate into something that lands almost every time.

Mechanics (ice, pits, portals, plates) are sprinkled on afterwards and the
level is then RE-VERIFIED with the real solver, because adding ice can both
break a solution and trivialise one.

Nothing reaches the library without passing, in order:
    1. solver finds a move-optimal solution   -> gives par
    2. dumb-bot audit under the chapter cap   -> the anti-easy gate
    3. foresight F within the chapter band
"""

import random
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.core.board import UP, DOWN, LEFT, RIGHT
from fangcun.levels.loader import parse_level, LevelError
from fangcun.solver.search import solve_board
from fangcun.solver.dumbots import audit
from fangcun.solver.metrics import compute

DIRS = (UP, DOWN, LEFT, RIGHT)


# --------------------------------------------------------------- geometry

class Grid(object):
    """A mutable character canvas the generator scribbles on."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.cells = [['#'] * w for _ in range(h)]

    def carve_room(self, rng, fill=0.16):
        for y in range(1, self.h - 1):
            for x in range(1, self.w - 1):
                self.cells[y][x] = ' '
        inner = [(x, y) for y in range(1, self.h - 1)
                 for x in range(1, self.w - 1)]
        rng.shuffle(inner)
        n_walls = int(len(inner) * fill)
        for x, y in inner[:n_walls]:
            self.cells[y][x] = '#'

    def floors(self):
        return [(x, y) for y in range(1, self.h - 1)
                for x in range(1, self.w - 1) if self.cells[y][x] != '#']

    def text(self):
        return '\n'.join(''.join(r) for r in self.cells)


def connected(grid, cells):
    if not cells:
        return False
    start = cells[0]
    want = set(cells)
    seen = {start}
    stack = [start]
    while stack:
        x, y = stack.pop()
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            n = (x + dx, y + dy)
            if n in want and n not in seen:
                seen.add(n)
                stack.append(n)
    return len(seen) == len(want)


# ------------------------------------------------------- reverse dragging

def _walk_reachable(grid, boxes, start):
    seen = {start}
    stack = [start]
    while stack:
        x, y = stack.pop()
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            n = (x + dx, y + dy)
            if n in seen or n in boxes:
                continue
            if not (0 <= n[0] < grid.w and 0 <= n[1] < grid.h):
                continue
            if grid.cells[n[1]][n[0]] == '#':
                continue
            seen.add(n)
            stack.append(n)
    return seen


def reverse_generate(grid, rng, n_boxes, drags, tries=260):
    """Drag boxes backwards from the solved position.

    Returns (goals, boxes, player) or None.
    """
    floors = grid.floors()
    if len(floors) < n_boxes + 6:
        return None
    if not connected(grid, floors):
        return None

    goals = set(rng.sample(floors, n_boxes))
    boxes = set(goals)
    free = [c for c in floors if c not in boxes]
    if not free:
        return None
    player = rng.choice(free)

    done = 0
    for _ in range(tries):
        if done >= drags:
            break
        reach = _walk_reachable(grid, boxes, player)
        options = []
        for bx, by in boxes:
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                stand = (bx - dx, by - dy)      # player ends here after drag
                behind = (bx - 2 * dx, by - 2 * dy)
                if stand in boxes or behind in boxes:
                    continue
                for c in (stand, behind):
                    if not (0 <= c[0] < grid.w and 0 <= c[1] < grid.h):
                        break
                    if grid.cells[c[1]][c[0]] == '#':
                        break
                else:
                    if stand in reach:
                        options.append(((bx, by), stand, behind))
        if not options:
            break
        box, stand, behind = rng.choice(options)
        boxes.discard(box)
        boxes.add(stand)
        player = behind
        done += 1

    if boxes == goals:
        return None
    if player in boxes:
        return None
    return goals, boxes, player


# ------------------------------------------------------------- decoration

def paint(grid, goals, boxes, player, extras=None):
    """Render a level to extended XSB text."""
    extras = extras or {}
    out = []
    for y in range(grid.h):
        row = []
        for x in range(grid.w):
            c = (x, y)
            ch = grid.cells[y][x]
            if ch == '#':
                row.append('#')
                continue
            special = extras.get(c)
            if c == player:
                row.append('a' if special == '~' else
                           ('+' if c in goals else '@'))
            elif c in boxes:
                row.append('b' if special == '~' else
                           ('*' if c in goals else '$'))
            elif c in goals:
                row.append('.')
            elif special:
                row.append(special)
            else:
                row.append(' ')
        out.append(''.join(row))
    return '\n'.join(out)


def sprinkle(grid, rng, goals, boxes, player, spec):
    """Add mechanic tiles on cells that are not otherwise occupied."""
    extras = {}
    busy = set(goals) | set(boxes) | {player}
    free = [c for c in grid.floors() if c not in busy]
    rng.shuffle(free)

    def take(n):
        out = []
        while free and len(out) < n:
            out.append(free.pop())
        return out

    n_ice = spec.get('ice', 0)
    if n_ice:
        # ice is far more interesting in a contiguous strip than scattered
        seeds = take(1)
        if seeds:
            sx, sy = seeds[0]
            horiz = rng.random() < 0.5
            placed = 0
            for k in range(n_ice):
                c = (sx + k, sy) if horiz else (sx, sy + k)
                if c in busy or c in extras:
                    continue
                if not (0 < c[0] < grid.w - 1 and 0 < c[1] < grid.h - 1):
                    continue
                if grid.cells[c[1]][c[0]] == '#':
                    continue
                extras[c] = '~'
                placed += 1
            if placed < 2:
                for c in list(extras):
                    if extras[c] == '~':
                        del extras[c]

    for cell in take(spec.get('pit', 0)):
        extras[cell] = 'o'
    for cell in take(spec.get('deep', 0)):
        extras[cell] = 'O'
    if spec.get('portal', 0):
        pair = take(2)
        if len(pair) == 2:
            extras[pair[0]] = '1'
            extras[pair[1]] = '2'
    if spec.get('plate', 0):
        pd = take(2)
        if len(pd) == 2:
            extras[pd[0]] = 'p'
            extras[pd[1]] = '|'
    for cell in take(spec.get('echo', 0)):
        extras[cell] = 'E'
    return extras


# ---------------------------------------------------------------- pipeline

def build_candidate(rng, spec):
    w = spec['w']
    h = spec['h']
    grid = Grid(w, h)
    grid.carve_room(rng, spec.get('fill', 0.16))
    floors = grid.floors()
    if len(floors) < spec['boxes'] + 8 or not connected(grid, floors):
        return None

    res = reverse_generate(grid, rng, spec['boxes'], spec['drags'])
    if res is None:
        return None
    goals, boxes, player = res

    extras = sprinkle(grid, rng, goals, boxes, player, spec)

    # pits need surplus boxes to be worth anything
    surplus = spec.get('surplus', 0)
    if surplus:
        busy = set(goals) | set(boxes) | {player}
        cand = [c for c in grid.floors()
                if c not in busy and c not in extras]
        rng.shuffle(cand)
        for c in cand[:surplus]:
            boxes.add(c)

    body = paint(grid, goals, boxes, player, extras)
    head = []
    items = spec.get('items', (0, 0, 0))
    if any(items):
        head.append('; items: pull=%d,bomb=%d,anchor=%d' % items)
    if spec.get('echo', 0):
        head.append('; echo: %d' % spec.get('echo_limit', 10))
    return '\n'.join(head + [body])


def evaluate(text, r_cap, solve_timeout=4.0, need_metrics=True):
    """Full gate.  Returns (board, solution, metrics) or None."""
    try:
        board = parse_level(text)
    except LevelError:
        return None
    if len(board.start_state.boxes) == 0:
        return None

    sol, stats = solve_board(board, timeout=solve_timeout, max_nodes=350000)
    if sol is None:
        return None
    if len(sol) < 6:
        return None

    ratio, detail = audit(board, par=len(sol), trials=4)
    if ratio > r_cap:
        return None

    m = compute(board, sol, bot_ratio=ratio, quick=not need_metrics)
    m['bots'] = detail
    return board, sol, m
