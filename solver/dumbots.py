# -*- coding: utf-8 -*-
"""
Dumb bots -- the anti-"too easy" gate.

Motivation
----------
A previous project shipped 80 levels and only discovered afterwards that 61
of them fell to three mindless strategies.  Difficulty had been judged by
eye, and the eye is a bad judge: a level can look intricate while still
yielding to "always push the box that reduces total distance the most".

So the check moves BEFORE the level enters the library, and it is
mechanical.  If a bot beats a late-chapter level, that level is deleted --
no human override.  These bots do not search; they are exactly as smart as
a bored player pattern-matching their way through, which is the failure
mode we are defending against.
"""

import random

from ..core.board import UP, DOWN, LEFT, RIGHT
from ..core.rules import try_move
from .deadlock import DeadlockTable

DIRS = (UP, DOWN, LEFT, RIGHT)

# A real careless player still doesn't shove a box into a corner on purpose,
# and they retry after wrecking a position.  Bots that lack both look far
# weaker than the players we are defending against, which would let easy
# levels slip through the gate.  So: avoid obviously dead pushes, and allow
# a few restarts per run.
EPSILON = 0.12
RESTARTS = 3


def _manhattan(board, a, b):
    ax, ay = board.xy(a)
    bx, by = board.xy(b)
    return abs(ax - bx) + abs(ay - by)


def _targets(board, st):
    out = [g for g in board.goals if g not in st.boxes]
    out.extend(p for p in st.pits)
    return out


def _box_score(board, st):
    """Total distance from unplaced boxes to their nearest target."""
    tg = _targets(board, st)
    if not tg:
        return 0
    total = 0
    for box in st.boxes:
        if box in board.goals:
            continue
        total += min(_manhattan(board, box, t) for t in tg)
    return total


# --------------------------------------------------------------- bot 1

def bot_greedy(board, limit, rng, dl=None):
    """Always take the move that reduces total box-to-goal distance most."""
    st = board.start_state
    rep = {}
    for _ in range(limit):
        if st.is_won(board):
            return True
        # Loop control keyed on the BOX layout only.  Keying on the full
        # state would kill the bot instantly, because wandering around
        # looking for a pushing position necessarily revisits cells -- which
        # is exactly what a careless human does.
        seat = rep.get(st.boxes, 0) + 1
        rep[st.boxes] = seat
        if seat > 70:
            return False

        cand = []
        options = list(DIRS)
        rng.shuffle(options)
        for d in options:
            nxt = try_move(board, st, d, 'player')
            if nxt is None:
                continue
            if dl is not None and nxt.boxes != st.boxes and dl.is_dead(nxt):
                continue
            val = _box_score(board, nxt)
            pushed = nxt.boxes != st.boxes
            cand.append(((0 if pushed else 1, val), nxt))
        if not cand:
            return False
        if rng.random() < EPSILON:
            st = rng.choice(cand)[1]
        else:
            st = min(cand, key=lambda t: t[0])[1]
    return st.is_won(board)


# --------------------------------------------------------------- bot 2

def bot_nearest(board, limit, rng, dl=None):
    """Fixate on the box closest to the player, shove it toward its goal."""
    st = board.start_state
    rep = {}
    for _ in range(limit):
        if st.is_won(board):
            return True
        # Loop control keyed on the BOX layout only.  Keying on the full
        # state would kill the bot instantly, because wandering around
        # looking for a pushing position necessarily revisits cells -- which
        # is exactly what a careless human does.
        seat = rep.get(st.boxes, 0) + 1
        rep[st.boxes] = seat
        if seat > 70:
            return False

        loose = [b for b in st.boxes if b not in board.goals]
        if not loose:
            return st.is_won(board)
        focus = min(loose, key=lambda b: _manhattan(board, st.player, b))
        tg = _targets(board, st)
        if not tg:
            return False
        goal = min(tg, key=lambda g: _manhattan(board, focus, g))

        cand = []
        options = list(DIRS)
        rng.shuffle(options)
        for d in options:
            nxt = try_move(board, st, d, 'player')
            if nxt is None:
                continue
            if dl is not None and nxt.boxes != st.boxes and dl.is_dead(nxt):
                continue
            if focus in nxt.boxes:
                moved = focus
                newpos = focus
            else:
                gone = st.boxes - nxt.boxes
                added = nxt.boxes - st.boxes
                if focus in gone and added:
                    newpos = list(added)[0]
                elif focus in gone:
                    newpos = None
                else:
                    newpos = focus
            if newpos is None:
                dist = -1
            else:
                dist = _manhattan(board, newpos, goal)
            walk = _manhattan(board, nxt.player, focus)
            cand.append(((dist, walk), nxt))
        if not cand:
            return False
        if rng.random() < EPSILON:
            st = rng.choice(cand)[1]
        else:
            st = min(cand, key=lambda t: t[0])[1]
    return st.is_won(board)


# --------------------------------------------------------------- bot 3

def bot_scan(board, limit, rng, dl=None):
    """Sweep boxes toward the goal region in reading order."""
    st = board.start_state
    rep = {}
    tg_all = list(board.goals)
    if not tg_all:
        return False
    cx = sum(board.xy(g)[0] for g in tg_all) / float(len(tg_all))
    cy = sum(board.xy(g)[1] for g in tg_all) / float(len(tg_all))

    for _ in range(limit):
        if st.is_won(board):
            return True
        seat = rep.get(st.boxes, 0) + 1
        rep[st.boxes] = seat
        if seat > 70:
            return False

        cand = []
        options = list(DIRS)
        rng.shuffle(options)
        for d in options:
            nxt = try_move(board, st, d, 'player')
            if nxt is None:
                continue
            if dl is not None and nxt.boxes != st.boxes and dl.is_dead(nxt):
                continue
            total = 0.0
            for box in nxt.boxes:
                if box in board.goals:
                    continue
                bx, by = board.xy(box)
                total += abs(bx - cx) + abs(by - cy)
            pushed = nxt.boxes != st.boxes
            cand.append(((0 if pushed else 1, total), nxt))
        if not cand:
            return False
        if rng.random() < EPSILON:
            st = rng.choice(cand)[1]
        else:
            st = min(cand, key=lambda t: t[0])[1]
    return st.is_won(board)


BOTS = (('greedy', bot_greedy), ('nearest', bot_nearest), ('scan', bot_scan))


def audit(board, par=None, trials=6, seed=12345):
    """Run every bot several times.  Returns (passed_ratio, detail).

    ``passed_ratio`` is the fraction of (bot, trial) runs that won.  Any
    non-zero value on a late-chapter level is a rejection.
    """
    limit = 400 if par is None else max(220, par * 8)
    dl = DeadlockTable(board)
    wins = 0
    runs = 0
    detail = {}
    for name, fn in BOTS:
        got = 0
        for t in range(trials):
            rng = random.Random(seed + t * 7919)
            won = False
            for _ in range(RESTARTS):
                try:
                    if fn(board, limit, rng, dl):
                        won = True
                        break
                except Exception:
                    pass
            if won:
                got += 1
            runs += 1
        detail[name] = got
        wins += got
    return (float(wins) / runs if runs else 0.0), detail


def any_bot_wins(board, par=None, trials=6, seed=12345):
    ratio, detail = audit(board, par, trials, seed)
    return ratio > 0.0, detail
