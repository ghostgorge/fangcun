# -*- coding: utf-8 -*-
"""
The solver's shortcuts must never cost it a solution.

Solves random small boards twice: once as the game does, once with every
bound and deadlock rule switched off, which is slow but cannot be wrong.
Both have to find the same number of moves, or both none.

Run:  python -m fangcun.tools.test_solver [boards] [seed]
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.core.rules import line_cost
from fangcun.levels.loader import parse_level, LevelError, format_solution
from fangcun.solver.search import Solver, replay

TERRAIN = '####~~oOt^v<>p|FfB12E'
ITEMS = 'HSXNDKAGG'


def glue_level(rng):
    """Boxes and glue in a small room with corners to get stuck in."""
    w, h = rng.randint(3, 5), rng.randint(3, 4)
    goals = rng.randint(2, 3)
    bag = ['@'] + ['$'] * goals + ['.'] * goals
    bag += rng.sample('##oo~~t>vHN$', rng.randint(1, 3))
    bag = bag[:w * h]
    cells = [' '] * (w * h)
    for spot, ch in zip(rng.sample(range(w * h), len(bag)), bag):
        cells[spot] = ch
    rows = [''.join(cells[y * w:(y + 1) * w]) for y in range(h)]
    return '\n'.join(['; items: glue=1', '#' * (w + 2)] +
                     ['#%s#' % r for r in rows] + ['#' * (w + 2)])


def random_level(rng):
    w, h = rng.randint(4, 6), rng.randint(3, 4)
    goals = rng.randint(1, 3)
    bag = ['@'] + ['$'] * (goals + rng.randint(0, 1)) + ['.'] * goals
    if rng.random() < .4:
        bag += ['r', 'R']
    if rng.random() < .15:
        bag.append('M')
    bag += rng.sample(ITEMS, rng.randint(0, 2))
    bag += [rng.choice(TERRAIN) for _ in range(rng.randint(0, w * h // 3))]
    bag = bag[:w * h]
    cells = [' '] * (w * h)
    for spot, ch in zip(rng.sample(range(w * h), len(bag)), bag):
        cells[spot] = ch
    rows = ['#' * (w + 2)]
    for y in range(h):
        rows.append('#' + ''.join(cells[y * w:(y + 1) * w]) + '#')
    rows.append('#' * (w + 2))
    head = []
    if rng.random() < .3:
        head = ['; items: %s=1' % rng.choice(
            ('pull', 'bomb', 'swap', 'fan', 'dye', 'patch', 'glue', 'glue'))]
    if 'E' in bag:
        head.append('; echo: 2')
    return '\n'.join(head + rows)


def main():
    boards = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    solved = hopeless = skipped = glued = 0
    fast = slow = 0
    while solved + hopeless < boards:
        text = (glue_level if rng.random() < .4 else random_level)(rng)
        try:
            board = parse_level(text)
        except LevelError:
            continue
        plain = Solver(board, max_nodes=40000, timeout=20, prune=False)
        want = plain.solve()
        if want is None and plain.reason != 'exhausted':
            skipped += 1
            continue
        clever = Solver(board, max_nodes=400000, timeout=60)
        got = clever.solve()
        fast, slow = fast + clever.nodes, slow + plain.nodes
        if (got is None) != (want is None) or (
                want is not None and line_cost(got) != line_cost(want)):
            print(text)
            print('plain  ', want and format_solution(want), plain.reason)
            print('clever ', got and format_solution(got), clever.reason)
            print('THE BOUND IS WRONG')
            return 1
        if got is not None and not replay(board, got).is_won(board):
            print(text)
            print('SOLUTION DOES NOT WIN')
            return 1
        glued += got is not None and any(a[0] == 'glue' for a in got)
        solved += want is not None
        hopeless += want is None
    print('%d solvable (%d with glue) and %d hopeless boards agree (%d too big to check); '
          'nodes %d instead of %d' % (solved, glued, hopeless, skipped, fast, slow))
    return 0


if __name__ == '__main__':
    sys.exit(main())
