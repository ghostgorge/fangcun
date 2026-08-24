# -*- coding: utf-8 -*-
"""
Ship gate: re-solve the entire shipped library from the actual data file.

The pool is built by the generator, but what ends up in the exe is
chapters.xsb, and the two can drift (an export bug, a hand edit, a bad
merge).  This re-parses the shipped file and re-solves every level, so the
thing being verified is the thing being shipped.

Checks per level:
  * parses
  * solver finds a solution
  * the recorded par EQUALS the solver's move-optimal length
    (a wrong par silently breaks the 3-star rating for that level)
  * the solution actually replays to a win through the real rule engine

Exit code is non-zero on any failure, so build_exe.bat aborts on it.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.levels.loader import load_file
from fangcun.solver.search import solve_board, replay
from fangcun.solver.dumbots import audit

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    'levels', 'data', 'chapters.xsb')

R_CAP = {1: 1.00, 2: 0.90, 3: 0.60, 4: 0.40, 5: 0.40,
         6: 0.25, 7: 0.10, 8: 0.10, 9: 0.00, 10: 0.00}


def main():
    boards = load_file(DATA)
    boards.sort(key=lambda b: (b.chapter, b.index))
    print('library: %d levels from %s' % (len(boards), os.path.basename(DATA)))

    bad = []
    t0 = time.time()
    by_ch = {}
    for b in boards:
        tag = '%d-%d' % (b.chapter, b.index)
        sol, stats = solve_board(b, timeout=30.0, max_nodes=1200000)
        if sol is None:
            bad.append('%s UNSOLVABLE (%s)' % (tag, stats['reason']))
            continue
        fin = replay(b, sol)
        if fin is None or not fin.is_won(b):
            bad.append('%s solution does not replay' % tag)
            continue
        if b.par != len(sol):
            bad.append('%s par=%d but optimal=%d' % (tag, b.par, len(sol)))
        ratio, _ = audit(b, par=len(sol), trials=4)
        cap = R_CAP.get(b.chapter, 1.0)
        if ratio > cap:
            bad.append('%s dumb-bot ratio %.2f exceeds cap %.2f'
                       % (tag, ratio, cap))
        rec = by_ch.setdefault(b.chapter, [])
        rec.append((len(sol), ratio))

    print('%-4s %-3s %-12s %s' % ('ch', 'n', 'par range', 'R max'))
    for ch in sorted(by_ch):
        rows = by_ch[ch]
        print('%-4d %-3d %-12s %.2f'
              % (ch, len(rows),
                 '%d-%d' % (min(r[0] for r in rows), max(r[0] for r in rows)),
                 max(r[1] for r in rows)))

    print('checked in %.1fs' % (time.time() - t0))
    if bad:
        print('\nFAILED %d:' % len(bad))
        for line in bad:
            print('  ' + line)
        return 1
    print('\nLIBRARY OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
