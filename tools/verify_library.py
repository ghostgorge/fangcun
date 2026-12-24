# -*- coding: utf-8 -*-
"""
Ship gate: re-solve the entire shipped library from the actual data file.

    python -m fangcun.tools.verify_library [--jobs N] [--file PATH]

The levels are designed with the C++ forge, which has its own copy of the
rules.  Nothing it says is taken on trust: this parses the file that ships
and re-solves every level with rules.py, the engine the game runs on.

Checks per level:
  * parses, and has an English name
  * the recorded par EQUALS the solver's move-optimal length
    (a wrong par silently breaks the 3-star rating for that level)
  * the recorded solution, which demo and hints rely on, replays to a win
    in exactly par moves
  * the recorded difficulty is what solver/rating.py measures, and it goes
    up from every level to the next, from the first to the last
  * it cannot be solved at a glance (one box after another, no coming back)
  * no other level is the same board
  * mindless play does not clear it: see BOT_CAP

Exit code is non-zero on any failure.
"""

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.core.rules import line_cost
from fangcun.levels.loader import load_file, render_ascii
from fangcun.solver.dumbots import audit
from fangcun.solver.rating import measure, at_a_glance
from fangcun.solver.search import solve_board, replay
from fangcun.ui.i18n import CHAPTERS

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))), 'levels', 'data', 'chapters.xsb')


LEVELS = 102
BOT_CAP = 0.25                 # share of mindless runs that may win


def check(board):
    """[problems], and the row for the table.  Runs in a worker process."""
    t0 = time.time()
    bad = []
    if not board.name_en:
        bad.append('no English name')
    fin = replay(board, board.solution)
    if not board.solution or fin is None or not fin.is_won(board):
        bad.append('recorded solution does not win')
    elif line_cost(board.solution) != board.par:
        bad.append('recorded solution takes %d, par says %d'
                   % (line_cost(board.solution), board.par))
    else:
        hard = measure(board, board.solution, board.par).rating
        if hard != board.rating:
            bad.append('rating says %d, measured %d' % (board.rating, hard))
    easy = at_a_glance(board)
    if easy is not False:
        bad.append('solvable at a glance' if easy else
                   'at-a-glance test gave up')
    sol, stats = solve_board(board, timeout=240.0, max_nodes=4000000)
    if sol is None:
        bad.append('NOT SOLVED (%s)' % stats['reason'])
        return bad, (0, stats['nodes'], 0.0, time.time() - t0)
    fin = replay(board, sol)
    if fin is None or not fin.is_won(board):
        bad.append('solver output does not replay')
    if board.par != stats['cost']:
        bad.append('par=%d but optimal=%d' % (board.par, stats['cost']))
    ratio, _ = audit(board, par=stats['cost'], trials=4)
    if ratio > BOT_CAP:
        bad.append('mindless play wins %.0f%%, cap is %.0f%%'
                   % (100 * ratio, 100 * BOT_CAP))
    return bad, (stats['cost'], stats['nodes'], ratio, time.time() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 1)
    ap.add_argument('--file', default=DATA)
    args = ap.parse_args()

    boards = load_file(args.file)
    boards.sort(key=lambda b: (b.chapter, b.index))
    print('library: %d levels' % len(boards))
    t0 = time.time()
    failed = []
    looks = {}
    if len(boards) != LEVELS:
        failed.append('expected %d levels' % LEVELS)
    last = None
    for b in boards:
        tag = '%d-%d' % (b.chapter, b.index)
        if last and b.rating <= last.rating:
            failed.append('%s (%d) is not harder than the level before (%d)'
                          % (tag, b.rating, last.rating))
        last = b
        twin = looks.setdefault(render_ascii(b, b.start_state), tag)
        if twin != tag:
            failed.append('%s is the same board as %s' % (tag, twin))
    if sorted(set(b.chapter for b in boards)) != sorted(CHAPTERS):
        failed.append('chapters do not match the chapter names')

    with ProcessPoolExecutor(args.jobs) as pool:
        results = list(pool.map(check, boards))
    print('%-6s %-6s %-5s %-9s %-6s %-6s %s'
          % ('level', 'rating', 'par', 'nodes', 'bots', 'sec', 'name'))
    for b, (bad, (cost, nodes, ratio, sec)) in zip(boards, results):
        tag = '%d-%d' % (b.chapter, b.index)
        print('%-6s %-6d %-5d %-9d %-6.2f %-6.1f %s  %s'
              % (tag, b.rating, cost, nodes, ratio, sec, b.name, ' / '.join(bad)))
        failed += ['%s %s' % (tag, line) for line in bad]

    print('checked in %.0fs' % (time.time() - t0))
    if failed:
        print('\nFAILED %d:' % len(failed))
        for line in failed:
            print('  ' + line)
        return 1
    print('\nLIBRARY OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
