# -*- coding: utf-8 -*-
"""
Dumb bots -- the anti-"too easy" gate.

Motivation
----------
A previous project shipped 80 levels and only discovered afterwards that 61
of them fell to three mindless strategies.  Difficulty had been judged by
eye, and the eye is a bad judge: a level can look intricate while still
yielding to "always push the box that reduces total distance the most".

So the check is mechanical.  These bots do not search; they are exactly as
smart as a bored player pattern-matching their way through, which is the
failure mode we are defending against.  They never use items and never
record an echo -- a level that needs either is out of their reach by
construction, which is correct: working out where to spend the one pair of
scissors is precisely the thinking they lack.
"""

import random

from ..core.board import DIRS
from ..core.rules import step_game
from .deadlock import DeadlockTable

# A real careless player still doesn't shove a box into a corner on purpose,
# and they retry after wrecking a position.  Bots that lack both look far
# weaker than the players we are defending against, which would let easy
# levels slip through the gate.  So: avoid obviously dead pushes, and allow
# a few restarts per run.
EPSILON = 0.12
RESTARTS = 3
PATIENCE = 70          # turns spent on one box layout before giving up


def _manhattan(board, a, b):
    ax, ay = board.xy(a)
    bx, by = board.xy(b)
    return abs(ax - bx) + abs(ay - by)


def _home(board, st, box):
    """Is this box on a goal of its own colour?"""
    return box in board.goals and \
        (box in board.red_goals) == (box in st.red)


def _targets(board, st, red):
    """Goals of one colour still waiting for a box, plus every open pit."""
    return [g for g in board.goals
            if (g in board.red_goals) == red
            and not (g in st.boxes and _home(board, st, g))] + list(st.pits)


def _loose(board, st):
    return [b for b in st.boxes if not _home(board, st, b)]


# Each strategy ranks a successor state; the smallest rank is played.

def greedy(board, before, after):
    """Whatever brings all boxes closest to their nearest target."""
    total = 0
    for red in (False, True):
        boxes = [b for b in _loose(board, after) if (b in after.red) == red]
        tg = _targets(board, after, red)
        if tg:
            total += sum(min(_manhattan(board, b, t) for t in tg)
                         for b in boxes)
    return (after.boxes == before.boxes, total)


def nearest(board, before, after):
    """Fixate on the box closest to the player, shove it to its target."""
    loose = _loose(board, before)
    if not loose:
        return (0, 0)
    focus = min(loose, key=lambda b: (_manhattan(board, before.player, b), b))
    tg = _targets(board, before, focus in before.red)
    if not tg:
        return (0, 0)
    goal = min(tg, key=lambda g: (_manhattan(board, focus, g), g))
    now = focus
    if focus not in after.boxes:
        new = after.boxes - before.boxes
        now = min(new) if new else None
    dist = -1 if now is None else _manhattan(board, now, goal)
    return (dist, _manhattan(board, after.player, focus))


def scan(board, before, after):
    """Sweep everything toward the middle of the goal area."""
    n = float(len(board.goals))
    cx = sum(board.xy(g)[0] for g in board.goals) / n
    cy = sum(board.xy(g)[1] for g in board.goals) / n
    total = 0.0
    for box in _loose(board, after):
        x, y = board.xy(box)
        total += abs(x - cx) + abs(y - cy)
    return (after.boxes == before.boxes, total)


BOTS = (('greedy', greedy), ('nearest', nearest), ('scan', scan))


def play(board, rank, limit, rng, dl):
    """One attempt.  True if the level falls."""
    st = board.start_state
    seen = {}
    for _ in range(limit):
        if st.is_won(board):
            return True
        # Loop control is keyed on the BOX layout only.  Keying on the full
        # state would kill the bot instantly, because wandering around
        # looking for a pushing position necessarily revisits cells -- which
        # is exactly what a careless human does.
        seen[st.boxes] = seen.get(st.boxes, 0) + 1
        if seen[st.boxes] > PATIENCE:
            return False
        cand = []
        options = list(DIRS)
        rng.shuffle(options)
        for d in options:
            nxt = step_game(board, st, ('move', d))
            if nxt is None:
                continue
            if nxt.boxes != st.boxes and dl.is_dead(nxt):
                continue
            cand.append(nxt)
        if not cand:
            return False
        if rng.random() < EPSILON:
            st = rng.choice(cand)
        else:
            st = min(cand, key=lambda n: rank(board, st, n))
    return st.is_won(board)


def audit(board, par=None, trials=6, seed=12345):
    """Run every bot several times.  Returns (share of runs won, detail)."""
    limit = 400 if par is None else max(220, par * 8)
    dl = DeadlockTable(board)
    detail = {}
    for name, rank in BOTS:
        detail[name] = 0
        for t in range(trials):
            rng = random.Random(seed + t * 7919)
            if any(play(board, rank, limit, rng, dl)
                   for _ in range(RESTARTS)):
                detail[name] += 1
    return sum(detail.values()) / float(trials * len(BOTS)), detail
