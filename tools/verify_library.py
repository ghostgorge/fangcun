# -*- coding: utf-8 -*-
"""
Ship gate: re-solve the entire shipped library from the actual data file.

    python -m fangcun.tools.verify_library [--jobs N] [--file PATH]

The levels are designed with the C++ forge, which has its own copy of the
rules.  Nothing it says is taken on trust: this parses the file that ships
and re-solves every level with rules.py, the engine the game runs on.

Checks per level:
  * parses, has an English name, and its tip key exists
  * the recorded par EQUALS the solver's move-optimal length
    (a wrong par silently breaks the 3-star rating for that level)
  * the recorded solution, which demo and hints rely on, replays to a win
    in exactly par moves
  * no other level is the same board
  * mindless play does not clear it: see bot_cap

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
from fangcun.solver.search import solve_board, replay
from fangcun.ui.i18n import CHAPTERS, S

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))), 'levels', 'data', 'chapters.xsb')


def bot_cap(index):
    """Share of bot runs that may win.  A chapter opens with a lesson, which
    is allowed to be obvious, and has to demand thought by its middle."""
    return {1: 1.0, 2: 0.7, 3: 0.5}.get(index, 0.25)


def check(board):
    """[problems], and the row for the table.  Runs in a worker process."""
    t0 = time.time()
    bad = []
    if not board.name_en:
        bad.append('no English name')
    if board.tip and (board.tip not in S or board.tip + '_d' not in S):
        bad.append('unknown tip %r' % board.tip)
    fin = replay(board, board.solution)
    if not board.solution or fin is None or not fin.is_won(board):
        bad.append('recorded solution does not win')
    elif line_cost(board.solution) != board.par:
        bad.append('recorded solution takes %d, par says %d'
                   % (line_cost(board.solution), board.par))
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
    if ratio > bot_cap(board.index):
        bad.append('mindless play wins %.0f%%, cap is %.0f%%'
                   % (100 * ratio, 100 * bot_cap(board.index)))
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
    for b in boards:
        tag = '%d-%d' % (b.chapter, b.index)
        twin = looks.setdefault(render_ascii(b, b.start_state), tag)
        if twin != tag:
            failed.append('%s is the same board as %s' % (tag, twin))
    if sorted(set(b.chapter for b in boards)) != sorted(CHAPTERS):
        failed.append('chapters do not match the chapter names')

    with ProcessPoolExecutor(args.jobs) as pool:
        results = list(pool.map(check, boards))
    print('%-6s %-5s %-9s %-6s %-6s %s'
          % ('level', 'par', 'nodes', 'bots', 'sec', 'name'))
    for b, (bad, (cost, nodes, ratio, sec)) in zip(boards, results):
        tag = '%d-%d' % (b.chapter, b.index)
        print('%-6s %-5d %-9d %-6.2f %-6.1f %s  %s'
              % (tag, cost, nodes, ratio, sec, b.name, ' / '.join(bad)))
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
