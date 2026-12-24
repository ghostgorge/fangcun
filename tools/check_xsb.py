# -*- coding: utf-8 -*-
"""
Verify any .sok / .xsb level file with the FANGCUN solver.

Usage:
    python -m fangcun.tools.check_xsb <file> [timeout_seconds]

Point it at the output of any third-party generator (SokoGenerator, an
online pack, a hand-made set) and it answers the only question that
matters: is each level actually solvable?

Verdicts
--------
  SOLVABLE     a full solution was found; the move count is the true
               optimum, so it doubles as a correct `par` value
  UNSOLVABLE   the search space was exhausted -- proven impossible, not
               "hard".  A generator emitting these has a real bug.
  UNKNOWN      the budget ran out.  NOT a verdict: the level may well be
               solvable.  Re-run with a longer timeout before blaming
               anyone.

The UNKNOWN category is the important one.  A checker that silently
folded timeouts into "unsolvable" would be committing exactly the error
it is meant to detect.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.levels.loader import parse_level, LevelError, TILES
from fangcun.solver.search import solve_board, replay
from fangcun.solver.deadlock import DeadlockTable
from fangcun.solver.dumbots import audit


def split_blocks(text):
    """Split a level file into blocks.

    Different tools separate levels differently: a line of dashes, a
    ``; level:`` header, a title line, or just a blank line.  Rather than
    guessing the convention, group runs of consecutive lines that look
    like board rows and treat each run as one level.  Comment lines in
    front of a board stay with it: they may carry items and echo length.
    """
    blocks = []
    current = []
    notes = []
    for raw in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        line = raw.rstrip()
        stripped = line.strip()
        # rows open and close with a wall, which keeps titles such as
        # "# 12" or "Level #3" from being taken for part of a board
        looks_board = (len(stripped) > 2 and stripped[0] == stripped[-1]
                       == '#' and set(stripped) <= TILES
                       and stripped.count('#') > 1)
        if looks_board:
            current.append(line)
            continue
        if current:
            blocks.append('\n'.join(notes + current))
            current, notes = [], []
        if stripped.startswith(';') and ':' in stripped:
            notes.append(stripped)
    if current:
        blocks.append('\n'.join(notes + current))
    return blocks


def describe(board):
    st = board.start_state
    return '%dx%d  boxes=%d goals=%d' % (
        board.width - 2, board.height - 2,
        len(st.boxes), len(board.goals))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0

    f = open(path, 'r', encoding='utf-8', errors='replace')
    text = f.read()
    f.close()

    blocks = split_blocks(text)
    if not blocks:
        print('no level-looking blocks found in %s' % path)
        return 2

    print('file: %s' % path)
    print('found %d level block(s), timeout %.0fs each\n' % (len(blocks), timeout))
    print('%-5s %-22s %-11s %-8s %-7s %s'
          % ('#', 'size', 'verdict', 'optimal', 'dead%', 'note'))
    print('-' * 78)

    stats = {'SOLVABLE': 0, 'UNSOLVABLE': 0, 'UNKNOWN': 0, 'BAD': 0}
    unsolvable_blocks = []

    for i, block in enumerate(blocks, 1):
        try:
            board = parse_level(block)
        except LevelError as exc:
            stats['BAD'] += 1
            print('%-5d %-22s %-11s %-8s %-7s %s'
                  % (i, '-', 'MALFORMED', '-', '-', exc))
            continue

        t0 = time.time()
        sol, info = solve_board(board, timeout=timeout, max_nodes=3000000)
        dt = time.time() - t0

        # how much of the board is a trap: cells a box can never leave
        dl = DeadlockTable(board)
        floors = len(board.floor_cells) or 1
        dead_pct = 100.0 * len(dl.dead_cells) / floors

        if sol is not None:
            ok = replay(board, sol)
            if ok is None or not ok.is_won(board):
                stats['BAD'] += 1
                note = 'solver output failed to replay (report this)'
                verdict = 'BROKEN'
                shown = '-'
            else:
                stats['SOLVABLE'] += 1
                verdict = 'SOLVABLE'
                shown = str(info['cost'])
                ratio, _ = audit(board, par=info['cost'], trials=3)
                if ratio >= 0.5:
                    note = 'trivial: mindless play clears it %.0f%%' % (ratio * 100)
                elif ratio > 0:
                    note = 'easy-ish (bots clear %.0f%%)' % (ratio * 100)
                else:
                    note = 'needs real thought'
        elif info['reason'] in ('timeout', 'node limit'):
            stats['UNKNOWN'] += 1
            verdict = 'UNKNOWN'
            shown = '-'
            note = 'budget hit after %.0fs -- retry with a bigger timeout' % dt
        else:
            stats['UNSOLVABLE'] += 1
            unsolvable_blocks.append((i, block))
            verdict = 'UNSOLVABLE'
            shown = '-'
            note = 'proven impossible (searched %d states)' % info['nodes']

        print('%-5d %-22s %-11s %-8s %-7s %s'
              % (i, describe(board), verdict, shown,
                 '%.0f' % dead_pct, note))

    print('-' * 78)
    print('solvable %d | unsolvable %d | unknown %d | malformed %d'
          % (stats['SOLVABLE'], stats['UNSOLVABLE'],
             stats['UNKNOWN'], stats['BAD']))

    if unsolvable_blocks:
        print('\nUnsolvable levels, reproduced below so you can file an issue:')
        for idx, block in unsolvable_blocks:
            print('\n--- level %d ---' % idx)
            print(block)

    if stats['UNKNOWN']:
        print('\nNote: UNKNOWN is not a failure. Re-run those with a longer '
              'timeout before concluding anything.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
