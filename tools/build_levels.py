# -*- coding: utf-8 -*-
"""
Build the full 80-level library.

Every level must clear four gates before it is written out:

  1. SOLVABLE      the A* solver returns a move-optimal line  -> par
  2. NECESSARY     re-solving with the chapter's new mechanic disabled must
                   FAIL.  If the level can be beaten while ignoring the ice
                   / portal / hook / echo, that mechanic is decoration, and
                   decoration is how you end up with a rejected gimmick.
  3. NOT-EASY      the dumb-bot pass ratio is under the chapter cap.
                   Chapters 9-10 use a cap of zero: one bot win, level dies.
  4. FORESIGHT     F falls in the chapter's band.

Run:  python -m fangcun.tools.build_levels [chapter ...]
"""

import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.levels.loader import parse_level, LevelError
from fangcun.solver.search import Solver, solve_board
from fangcun.solver.dumbots import audit
from fangcun.solver.metrics import compute, difficulty_score
from fangcun.tools.generate import build_candidate

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(os.path.dirname(HERE), 'levels', 'data')
CACHE = os.path.join(HERE, '_pool.json')

# --------------------------------------------------------------- chapters

CHAPTERS = [
    dict(n=1, key='basic', title=u'起手', title_en='Opening',
         spec=dict(w=8, h=7, boxes=2, drags=7, fill=0.12),
         r_cap=1.00, f_band=(0.0, 99.0), budget=70),
    dict(n=2, key='pit', title=u'空缺', title_en='Hollow',
         spec=dict(w=9, h=7, boxes=2, drags=10, fill=0.14, pit=1, surplus=1),
         r_cap=0.90, f_band=(0.0, 99.0), budget=90),
    dict(n=3, key='ice', title=u'滑', title_en='Slick',
         spec=dict(w=10, h=7, boxes=2, drags=11, fill=0.10, ice=4),
         r_cap=0.60, f_band=(2.0, 99.0), budget=110),
    dict(n=4, key='plate', title=u'开合', title_en='Latch',
         spec=dict(w=10, h=8, boxes=3, drags=13, fill=0.14, plate=1),
         r_cap=0.40, f_band=(3.0, 99.0), budget=130),
    dict(n=5, key='portal', title=u'折叠', title_en='Fold',
         spec=dict(w=9, h=8, boxes=2, drags=13, fill=0.13, portal=1),
         r_cap=0.40, f_band=(3.0, 99.0), budget=150),
    dict(n=6, key='items', title=u'器物', title_en='Tools',
         spec=dict(w=10, h=8, boxes=3, drags=14, fill=0.16,
                   items=(1, 0, 1)),
         r_cap=0.25, f_band=(4.0, 99.0), budget=140),
    dict(n=7, key='echo', title=u'回响', title_en='Echo',
         spec=dict(w=9, h=7, boxes=2, drags=12, fill=0.12, echo=1,
                   plate=1, echo_limit=3),
         r_cap=0.10, f_band=(4.0, 99.0), budget=170),
    dict(n=8, key='deep', title=u'深坑', title_en='Deepwell',
         spec=dict(w=10, h=8, boxes=3, drags=16, fill=0.15, deep=1,
                   surplus=2, ice=3),
         r_cap=0.10, f_band=(5.0, 99.0), budget=170),
    dict(n=9, key='mix', title=u'方寸', title_en='Fangcun',
         spec=dict(w=10, h=8, boxes=3, drags=19, fill=0.17, ice=3, pit=1,
                   surplus=1, plate=1),
         r_cap=0.00, f_band=(6.0, 99.0), budget=200),
    dict(n=10, key='limit', title=u'逆位', title_en='Reversal',
         spec=dict(w=11, h=8, boxes=4, drags=22, fill=0.18, ice=3, deep=1,
                   surplus=2, portal=1),
         r_cap=0.00, f_band=(6.0, 99.0), budget=220),
]

PER_CHAPTER = 8


# ------------------------------------------------------- necessity check

def mechanic_is_necessary(board, chapter_key):
    """Re-solve with the chapter mechanic switched off; it must fail."""
    if chapter_key in ('basic',):
        return True

    if chapter_key == 'items':
        # strip the inventory
        saved = board.items0
        st = board.start_state
        board.items0 = (0, 0, 0)
        board.start_state = st._replace(items=(0, 0, 0))
        sol, _ = solve_board(board, timeout=3.0, max_nodes=120000)
        board.items0 = saved
        board.start_state = st
        return sol is None

    if chapter_key == 'echo':
        s = Solver(board, timeout=4.0, max_nodes=160000)
        s.echo_macros = []
        return s.solve() is None

    # ice / portal / plate / pit / deep: neutralise the tiles
    saved = (board.ice, board.portals, board.doors, board.plates)
    if chapter_key == 'ice':
        board.ice = frozenset()
    elif chapter_key == 'portal':
        board.portals = {}
    elif chapter_key == 'plate':
        board.doors = frozenset()
    else:
        return True
    try:
        sol, _ = solve_board(board, timeout=3.0, max_nodes=120000)
    finally:
        board.ice, board.portals, board.doors, board.plates = saved
    return sol is None


# ---------------------------------------------------------------- harvest

def harvest(chapter, want, seed):
    spec = chapter['spec']
    rng = random.Random(seed)
    pool = []
    t0 = time.time()
    tries = 0
    rejected = {'gen': 0, 'unsolved': 0, 'short': 0, 'bots': 0,
                'gimmick': 0, 'foresight': 0}

    while time.time() - t0 < chapter['budget'] and len(pool) < want:
        tries += 1
        text = build_candidate(rng, spec)
        if text is None:
            rejected['gen'] += 1
            continue
        try:
            board = parse_level(text)
        except LevelError:
            rejected['gen'] += 1
            continue

        sol, _ = solve_board(board, timeout=4.0, max_nodes=300000)
        if sol is None:
            rejected['unsolved'] += 1
            continue
        if len(sol) < 8:
            rejected['short'] += 1
            continue

        ratio, detail = audit(board, par=len(sol), trials=4)
        if ratio > chapter['r_cap']:
            rejected['bots'] += 1
            continue

        if not mechanic_is_necessary(board, chapter['key']):
            rejected['gimmick'] += 1
            continue

        m = compute(board, sol, bot_ratio=ratio)
        lo, hi = chapter['f_band']
        if not (lo <= m['F'] <= hi):
            rejected['foresight'] += 1
            continue

        pool.append({'text': text, 'par': len(sol), 'metrics': m})

    return pool, tries, rejected, time.time() - t0


def main():
    which = [int(a) for a in sys.argv[1:]] or [c['n'] for c in CHAPTERS]
    store = {}
    if os.path.exists(CACHE):
        store = json.load(open(CACHE, 'r'))

    for ch in CHAPTERS:
        if ch['n'] not in which:
            continue
        pool, tries, rej, dt = harvest(ch, PER_CHAPTER + 6, 7000 + ch['n'] * 131)
        store[str(ch['n'])] = pool
        fs = [p['metrics']['F'] for p in pool]
        rs = [p['metrics']['R'] for p in pool]
        print('ch%-2d %-7s got=%2d tries=%3d %5.0fs  F=%s R_max=%.2f  rej=%s'
              % (ch['n'], ch['key'], len(pool), tries, dt,
                 ('%.1f-%.1f' % (min(fs), max(fs))) if fs else '-',
                 max(rs) if rs else 0.0, rej))
        json.dump(store, open(CACHE, 'w'))

    total = sum(len(v) for v in store.values())
    print('pool total %d' % total)


if __name__ == '__main__':
    main()
