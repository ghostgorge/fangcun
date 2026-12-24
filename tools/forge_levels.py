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
import math
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fangcun.tools.test_forge import compile_forge

RECIPES = os.path.join(HERE, 'forge', 'recipes.txt')
LIBRARY = os.path.join(os.path.dirname(HERE), 'levels', 'data',
                       'chapters.xsb')
CARRIED = ('name', 'name_en', 'tip')        # recipe headers kept in the level
PRODUCED = ('par', 'items', 'echo', 'solution')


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


def difficulty(head):
    """How hard the forge's own solution looks: pushes, changes of box,
    pushes away from every goal, and the size of the space to search."""
    st = dict((k, int(v)) for k, v in
              (p.split('=') for p in head['stats'].split()))
    return (st['pushes'] + 2 * st['switches'] + 3 * st['odd'] +
            2 * math.log(1 + st['states'] / 100.0, 2) +
            int(head['par']) / 4.0)


def running_order(recipes, picked):
    """[(final tag, recipe tag)].  Levels that introduce something keep their
    place; the rest of each chapter is sorted easy to hard by measurement,
    since a designer's guess about which one is hard is usually wrong."""
    out = []
    for ch in sorted(set(order(t)[0] for t in recipes)):
        tags = [t for t in sorted(recipes, key=order) if order(t)[0] == ch]
        free = [t for t in tags if 'tip' not in header(recipes[t])]
        ranked = iter(sorted(free,
                             key=lambda t: difficulty(header(picked[t]))))
        for t in tags:
            out.append((t, next(ranked) if t in free else t))
    return out


def assemble(folder, recipes):
    out = ['; FANGCUN level library',
           '; outlines and ideas by hand (tools/forge/recipes.txt), piece',
           '; placement by the forge, every level re-solved by verify_library.',
           '; par is the move-optimal length and drives the 3-star rating.',
           '']
    picked = {}
    for tag in recipes:
        got = candidates(folder, tag)
        if got:
            picked[tag] = got[0][1]
    missing = [t for t in sorted(recipes, key=order) if t not in picked]
    if missing:
        print('no candidate for: ' + ', '.join(missing))
        return 1
    for final, tag in running_order(recipes, picked):
        want, lines = header(recipes[tag]), picked[tag]
        have = header(lines)
        out.append('; level: ' + final)
        out += ['; %s: %s' % (k, want[k]) for k in CARRIED if k in want]
        out += ['; %s: %s' % (k, have[k]) for k in PRODUCED if k in have]
        out += [l for l in lines if not l.startswith(';')]
        out.append('---')
    with open(LIBRARY, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out) + '\n')
    print('wrote %d levels to %s' % (len(recipes), LIBRARY))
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
            input='\n'.join(recipes[tag]), capture_output=True, text=True)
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
        print('%-5s %-6s par %-4s %s' % (
            tag, head.get('score', 'NONE'), head.get('par', '-'),
            head.get('stats', '')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
