# -*- coding: utf-8 -*-
"""
Run the forge over the recipes and collect the best candidate of each level.

    python -m fangcun.tools.forge_levels OUT_DIR [--only 3-2,4-1]
           [--seconds 20] [--seeds 4] [--jobs 4] [--forge PATH]

Writes one file per (level, seed) to OUT_DIR and prints a score table.
``--pick`` instead assembles levels/data/chapters.xsb from the best
candidate of every level in OUT_DIR.  Nothing here is trusted: run
tools.verify_library afterwards, which re-solves the result with rules.py.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fangcun.levels.loader import (load_file, parse_level, fingerprint,
                                   LevelError)
from fangcun.tools.test_forge import compile_forge

RECIPES = os.path.join(HERE, 'forge', 'recipes.txt')
LIBRARY = os.path.join(os.path.dirname(HERE), 'levels', 'data',
                       'chapters.xsb')
CARRIED = ('name', 'name_en')               # recipe headers kept in the level
PRODUCED = ('par', 'rating', 'items', 'echo', 'dark',
            'solution')
PER_CHAPTER = 6


def header(lines):
    out = {}
    for l in lines:
        if l.startswith(';') and ':' in l:
            k, _, v = l[1:].partition(':')
            out[k.strip()] = v.strip()
    return out


def read_recipes():
    recipes, tag = {}, None
    with open(RECIPES, encoding='utf-8') as f:
        for line in f.read().split('\n'):
            if line.startswith('; level:'):
                tag = line.split(':')[1].strip()
                recipes[tag] = []
            if tag:
                recipes[tag].append(line)
    return recipes


def order(tag):
    a, b = tag.split('-')
    return int(a), int(b)


def candidates(folder, tag):
    """[(score, lines)] best first."""
    out = []
    for name in os.listdir(folder):
        if name.startswith(tag + '_'):
            with open(os.path.join(folder, name), encoding='utf-8') as f:
                lines = f.read().rstrip('\n').split('\n')
            head = header(lines)
            if 'score' in head:
                out.append((float(head['score']), name, lines))
    out.sort(key=lambda c: (-c[0], c[1]))
    return [(s, l) for s, _, l in out]


def target(tag):
    """(low, high, longest): the measured difficulty wanted at this place in
    the library, and how many steps it may take to get there.  The curve
    climbs from the first level to the last without falling back between
    chapters; solver/rating.py says what the number means.  Glue, pinwheels
    and night come one after another and are new to the hands, so over
    those three chapters it climbs at a third of the pace."""
    ch, i = order(tag)
    n = (ch - 1) * PER_CHAPTER + i - 1
    n = n if n < 54 else 54 + (n - 54) / 3.0 if n < 72 else n - 12
    want = 500 + 12 * n + .016 * n * n
    return int(want - 20), int(want + 30), int(24 + .042 * want)


# Seeds aim a little below or above the target in turn, which gives
# running_order() different ratings to build its staircase from.
SPREAD = (0, -40, 40, -20, 20)


def brief(tag, recipe, seed=0):
    low, high, longest = target(tag)
    shift = SPREAD[seed % len(SPREAD)]
    return '\n'.join(['; rate: %d-%d' % (low + shift, high + shift),
                      '; longest: %d' % longest] + recipe)


def shipped():
    """Fingerprints of the boards that are in the game now."""
    try:
        return set(fingerprint(b) for b in load_file(LIBRARY))
    except (IOError, OSError, LevelError):
        return set()


def running_order(folder, recipes, keep=()):
    """[(final tag, recipe tag, lines)]: one candidate per recipe so that
    the difficulty rises strictly over the whole library, chapters staying
    together, with the best total score.  None if that cannot be done.
    Boards in ``keep`` go first wherever they fit in: people have earned
    stars on them."""
    best = {-1: (0.0, None)}         # last rating so far -> (score, picks)
    for ch in sorted(set(order(t)[0] for t in recipes)):
        tags = [t for t in sorted(recipes, key=order) if order(t)[0] == ch]
        pool = []
        for bit, t in enumerate(tags):
            pool += [(int(header(l)['rating']), 1 << bit,
                      s + 1e6 * (keep and fingerprint(parse_level(
                          '\n'.join(l))) in keep), t, l)
                     for s, l in candidates(folder, t)]
        pool.sort(key=lambda p: p[:3])
        # (recipes used, last rating) -> (score, picks); picks are a linked
        # list, because most branches are thrown away
        reach = dict(((0, last), got) for last, got in best.items())
        for rating, bit, score, tag, lines in pool:
            for (used, last), (total, picks) in list(reach.items()):
                if used & bit or rating <= last:
                    continue
                key, total = (used | bit, rating), total + score
                if key not in reach or total > reach[key][0]:
                    reach[key] = (total, (picks, tag, lines))
        full = (1 << len(tags)) - 1
        best = dict((last, got) for (used, last), got in reach.items()
                    if used == full)
        if not best:
            print('chapter %d cannot continue the climb' % ch)
            return None
    picks = max(best.values(), key=lambda g: g[0])[1]
    chain = []
    while picks:
        picks, tag, lines = picks
        chain.append((tag, lines))
    chain.reverse()
    count, out = {}, []
    for tag, lines in chain:
        ch = order(tag)[0]
        count[ch] = count.get(ch, 0) + 1
        out.append(('%d-%d' % (ch, count[ch]), tag, lines))
    return out


def assemble(folder, recipes):
    missing = [t for t in sorted(recipes, key=order)
               if not candidates(folder, t)]
    if missing:
        print('no candidate for: ' + ', '.join(missing))
        return 1
    old = shipped()
    chosen = running_order(folder, recipes, old)
    if chosen is None:
        return 1
    print('%d of %d boards stay' % (len([1 for _, _, l in chosen if
          fingerprint(parse_level('\n'.join(l))) in old]), len(old)))
    out = ['; FANGCUN level library',
           '; outlines and ideas by hand (tools/forge/recipes.txt), piece',
           '; placement by the forge, every level re-solved by verify_library.',
           '; par is the move-optimal length and drives the 3-star rating;',
           '; rating is the measured difficulty (solver/rating.py) and only',
           '; ever goes up from one level to the next.',
           '']
    for final, tag, lines in chosen:
        want, have = header(recipes[tag]), header(lines)
        out.append('; level: ' + final)
        out += ['; %s: %s' % (k, want[k]) for k in CARRIED if k in want]
        out += ['; %s: %s' % (k, have[k]) for k in PRODUCED if k in have]
        out += [l for l in lines if not l.startswith(';')]
        out.append('---')
    with open(LIBRARY, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out) + '\n')
    print('wrote %d levels to %s' % (len(chosen), LIBRARY))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('folder')
    ap.add_argument('--only', default='')
    ap.add_argument('--seconds', type=float, default=20)
    ap.add_argument('--seeds', type=int, default=4)
    ap.add_argument('--first-seed', type=int, default=1)
    ap.add_argument('--states', type=int, default=120000)
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 1)
    ap.add_argument('--forge', default='')
    ap.add_argument('--pick', action='store_true')
    args = ap.parse_args()

    recipes = read_recipes()
    if args.pick:
        return assemble(args.folder, recipes)
    if not os.path.isdir(args.folder):
        os.makedirs(args.folder)
    forge = args.forge or compile_forge(tempfile.mkdtemp())
    only = [t for t in args.only.split(',') if t]

    def work(job):
        tag, seed = job
        got = subprocess.run(
            [forge, 'grow', str(seed), str(args.seconds), str(args.states)],
            input=brief(tag, recipes[tag], seed), capture_output=True, text=True)
        path = os.path.join(args.folder, '%s_%03d.txt' % (tag, seed))
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(got.stdout)

    jobs = [(t, s) for t in sorted(recipes, key=order)
            if not only or t in only
            for s in range(args.first_seed, args.first_seed + args.seeds)]
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(work, jobs))

    for tag in sorted(recipes, key=order):
        got = candidates(args.folder, tag)
        head = header(got[0][1]) if got else {}
        if only and tag not in only:
            continue
        want = target(tag)
        have = sorted(int(header(l)['rating']) for _, l in got)
        print('%-5s want %4d-%-4d got %-18s par %-4s %s' % (
            tag, want[0], want[1], ' '.join(map(str, have)) or 'NONE',
            head.get('par', '-'), head.get('stats', '')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
