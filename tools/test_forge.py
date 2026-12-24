# -*- coding: utf-8 -*-
"""
Differential test: the C++ forge must agree with core/rules.py exactly.

Plays random games on random boards crammed with every mechanic, in both
engines, and compares the complete state after every action.  A disagreement
is always a forge bug -- rules.py is the arbiter.

Run:  python -m fangcun.tools.test_forge [boards] [path/to/forge] [seed]
Needs g++ unless a compiled forge is given.
"""

import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fangcun.core.board import DIR_FROM_NAME, DIR_NAMES, LAMP
from fangcun.core.rules import step_game, echo_sequences, line_cost
from fangcun.levels.loader import parse_level, LevelError, format_solution, parse_solution
from fangcun.solver.rating import measure, at_a_glance
from fangcun.solver.search import solve_board

KINDS = ('move', 'pull', 'bomb', 'swap', 'fan', 'dye', 'patch', 'glue')
PIN = 4 * len(KINDS)


def compile_forge(folder):
    exe = os.path.join(folder, 'forge')
    subprocess.check_call(['g++', '-O2', '-std=c++17', '-o', exe,
                           os.path.join(HERE, 'forge', 'forge.cpp')])
    return exe


def random_level(rng, dense=True):
    w, h = rng.randint(4, 8), rng.randint(3, 6)
    cells = [' '] * (w * h)
    bag = ['@'] + ['$'] * rng.randint(1, 4) + ['.'] * rng.randint(0, 1)
    if rng.random() < .5:
        bag += ['r'] * rng.randint(1, 2) + ['R'] * rng.randint(0, 1)
    if rng.random() < .5:
        bag.append('M')
    bag += rng.sample(['P', 'T', 'b'], rng.randint(0, 2))
    if rng.random() < .4:
        bag += ['1', '2'] * rng.randint(1, 2)
    terrain = 'oOt~~~^v<>p|E##HSAXNDKGFfFfBB' if dense else 'ot~^v<>p|#FfB'
    for _ in range(rng.randint(2, max(2, w * h // 2))):
        bag.append(rng.choice(terrain))
    bag = bag[:w * h]
    spots = rng.sample(range(w * h), len(bag))
    for s, ch in zip(spots, bag):
        cells[s] = ch
    rows = ['#' * (w + 2)]
    for y in range(h):
        rows.append('#' + ''.join(cells[y * w:(y + 1) * w]) + '#')
    rows.append('#' * (w + 2))
    head = ['; echo: %d' % rng.randint(0, 3)]
    if dense:
        head.append('; items: pull=%d,bomb=%d,anchor=%d,swap=%d,'
                    'fan=%d,dye=%d,patch=%d,glue=%d' % tuple(
                        rng.randint(0, 2) for _ in range(8)))
    return '\n'.join(head + rows)


def glue_level(rng):
    """Three or four boxes in a small room and glue in hand: random play
    hardly ever sticks two together on a big crowded board."""
    w, h = rng.randint(4, 6), rng.randint(3, 5)
    bag = ['@'] + ['$'] * rng.randint(2, 4) + ['.'] * rng.randint(1, 3)
    bag += [rng.choice('oO~~t^v<>p|#rR12Nb') for _ in range(rng.randint(0, 5))]
    cells = [' '] * (w * h)
    for s, ch in zip(rng.sample(range(w * h), min(len(bag), w * h)), bag):
        cells[s] = ch
    rows = [''.join(cells[y * w:(y + 1) * w]) for y in range(h)]
    return '\n'.join(['; items: glue=%d,pull=%d,fan=%d' % (
        rng.randint(1, 2), rng.randint(0, 1), rng.randint(0, 1)),
        '#' * (w + 2)] + ['#%s#' % r for r in rows] + ['#' * (w + 2)])


def dump(st):
    def ls(cells):
        return ','.join(str(c) for c in sorted(cells))
    return '|'.join([str(st.player), ls(st.boxes - st.red), ls(st.red),
                     ls(st.pits), ls(st.half), ls(st.thin), ls(st.blasted),
                     ','.join(str(n) for n in st.items[:LAMP]), ls(st.loot),
                     str(st.flip), str(st.anchor), str(st.twin), str(st.echo),
                     ','.join(str(d) for d in st.equeue),
                     ','.join('%d,%d' % p for p in st.glue)])


def compare_play(forge, text, seed, steps):
    """Returns (turns that changed something, error or None)."""
    board = parse_level(text)
    out = subprocess.run([forge, 'fuzz', str(seed), str(steps)], input=text,
                         capture_output=True, text=True).stdout.splitlines()
    st = board.start_state
    if out[0] != dump(st):
        return 0, 'initial state\n  c++ %s\n  py  %s' % (out[0], dump(st))
    done = 0
    for n, line in enumerate(out[1:]):
        if line.startswith('T '):
            if int(line[2:]) != len(echo_sequences(board, st)):
                return done, 'turn %d: tape count %s vs %d' % (
                    n, line, len(echo_sequences(board, st)))
            continue
        head, rest, state = line.split(' ', 2)
        if head == 'E':
            action = ('echo', tuple(DIR_FROM_NAME[c] for c in rest))
            nxt, legal = step_game(board, st, action), True
        else:
            a, legal = int(head), rest == '1'
            action = ('anchor',) if a == PIN else (KINDS[a // 4], a % 4)
            nxt = step_game(board, st, action)
            if action[0] == 'glue' and len(st.glue) == 2:
                nxt = None                 # the forge keeps two pairs at most
        if (nxt is not None) != legal:
            return done, 'turn %d %r: legal c++ %s py %s' % (
                n, action, legal, nxt is not None)
        if nxt is not None:
            st = nxt
            done += 1
        if dump(st) != state:
            return done, 'turn %d %r\n  c++ %s\n  py  %s' % (
                n, action, state, dump(st))
    return done, None


def compare_solve(forge, text):
    """Shortest solutions must agree.  Returns (solved, error or None)."""
    out = subprocess.run([forge, 'solve', '20000'], input=text,
                         capture_output=True, text=True).stdout
    said = dict(p.split('=') for p in out.split('\n')[0].split())
    par = int(said['par'])
    if par == -2:
        return False, None
    sol, info = solve_board(parse_level(text), timeout=20)
    mine = info['cost'] if sol is not None else -1
    if info['reason'] in ('timeout', 'node limit'):
        return False, None
    if mine != par:
        return False, 'par: c++ %d py %d (%s)' % (
            par, mine, format_solution(sol or ()))
    if par > 0:
        line = parse_solution(out.split('\n')[1])
        hard = measure(parse_level(text), line, line_cost(line))
        if hard.par != par or hard.rating != int(said['rating']):
            return False, 'rating of the same line: c++ %s py %s' % (
                said, vars(hard))
        easy = at_a_glance(parse_level(text), 20000)
        if easy is not None and int(said['sweep']) != int(easy):
            return False, 'at a glance: c++ %s py %s' % (said['sweep'], easy)
    return par > 0, None


def main():
    boards = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    tmp = tempfile.mkdtemp(prefix='fangcun_forge_')
    forge = sys.argv[2] if len(sys.argv) > 2 else compile_forge(tmp)
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 20240)
    turns = solved = played = 0
    for n in range(boards):
        text = glue_level(rng) if n % 4 == 1 else \
            random_level(rng, dense=n % 3 != 0)
        try:
            parse_level(text)
        except LevelError:
            continue
        played += 1
        got, err = compare_play(forge, text, n + 1, 60)
        turns += got
        if err is None and (n % 3 == 0 or n % 4 == 1):
            ok, err = compare_solve(forge, text)
            solved += ok
        if err:
            print('DISAGREEMENT on board %d\n%s\n%s' % (n, text, err))
            return 1
    print('%d boards, %d effective turns, %d solvable boards: '
          'both engines agree' % (played, turns, solved))
    return 0


if __name__ == '__main__':
    sys.exit(main())
