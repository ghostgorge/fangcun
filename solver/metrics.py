# -*- coding: utf-8 -*-
"""
Difficulty metrics.

The headline number is F, foresight depth: how many moves pass between
making a losing choice and being able to tell that you made one.

Why F and not length: a 200-move level with 20 boxes is long, not hard --
the player never has to hold anything in their head, they just execute.  A
30-move level where step 3 quietly forecloses step 25 is hard, because the
player must simulate 22 moves ahead to see it.  F measures exactly that
distance, and it is the axis late chapters are tuned on.

    F = 1   mistake is visible immediately (box shoved into a corner)
    F = 15  you play on comfortably for fifteen moves before the trap shuts
"""

from ..core.board import UP, DOWN, LEFT, RIGHT
from ..core.rules import step_game, legal_actions
from .deadlock import DeadlockTable
from .search import Solver, solvable_from


def branching(board, solution):
    """Mean number of legal actions along the optimal path."""
    st = board.start_state
    total = 0
    count = 0
    for action in solution:
        total += len(legal_actions(board, st))
        count += 1
        st = step_game(board, st, action)
        if st is None:
            break
    return (float(total) / count) if count else 0.0


def _detect_depth(board, state, dl, max_depth=24):
    """How deep can play continue before every line is provably dead?

    BFS layer by layer; the first layer where nothing survives is the depth
    at which the mistake becomes detectable.
    """
    frontier = [state]
    seen = set()
    for depth in range(1, max_depth + 1):
        nxt_frontier = []
        for st in frontier:
            for action in legal_actions(board, st, with_items=False):
                nxt = step_game(board, st, action)
                if nxt is None:
                    continue
                key = nxt.key()
                if key in seen:
                    continue
                seen.add(key)
                if dl.is_dead(nxt):
                    continue
                nxt_frontier.append(nxt)
            if len(nxt_frontier) > 900:
                break
        if not nxt_frontier:
            return depth
        frontier = nxt_frontier
        if len(frontier) > 900:
            frontier = frontier[:900]
    return max_depth


def foresight(board, solution, max_samples=26, probe_timeout=1.2):
    """Average delay between a losing branch and its detectability."""
    if not solution:
        return 0.0
    dl = DeadlockTable(board)
    probe = Solver(board, max_nodes=45000, timeout=probe_timeout)

    positions = list(range(len(solution)))
    if len(positions) > max_samples:
        stride = float(len(positions)) / max_samples
        positions = [int(i * stride) for i in range(max_samples)]

    st = board.start_state
    states = [st]
    for action in solution:
        st = step_game(board, st, action)
        if st is None:
            break
        states.append(st)

    samples = []
    for i in positions:
        if i >= len(states) - 1:
            continue
        cur = states[i]
        best = solution[i]
        alts = 0
        for action in legal_actions(board, cur):
            if action == best:
                continue
            nxt = step_game(board, cur, action)
            if nxt is None:
                continue
            if nxt.key() == states[i + 1].key():
                continue
            alts += 1
            if alts > 3:
                break
            if dl.is_dead(nxt):
                samples.append(1)
                continue
            verdict = solvable_from(board, nxt, solver=probe,
                                    timeout=probe_timeout, max_nodes=45000)
            if verdict is None or verdict is True:
                continue
            samples.append(_detect_depth(board, nxt, dl))

    if not samples:
        return 0.0
    return sum(samples) / float(len(samples))


def deadlock_density(board, solution, walk_steps=260, seed=99):
    """Fraction of random reachable positions that are already lost."""
    import random
    rng = random.Random(seed)
    dl = DeadlockTable(board)
    st = board.start_state
    dead = 0
    total = 0
    for _ in range(walk_steps):
        acts = legal_actions(board, st, with_items=False)
        if not acts:
            break
        nxt = step_game(board, st, rng.choice(acts))
        if nxt is None:
            break
        st = nxt
        total += 1
        if dl.is_dead(st):
            dead += 1
            st = board.start_state
    return (float(dead) / total) if total else 0.0


def compute(board, solution, bot_ratio=None, quick=False):
    """Bundle every metric for one level."""
    out = {
        'L': len(solution),
        'B': round(branching(board, solution), 2),
        'D': round(deadlock_density(board, solution), 3),
        'F': 0.0,
        'R': bot_ratio if bot_ratio is not None else -1.0,
        'boxes': len(board.start_state.boxes),
    }
    if not quick:
        out['F'] = round(foresight(board, solution), 2)
    return out


def difficulty_score(m, norms):
    """Weighted blend used to order levels inside a chapter."""
    def nz(key):
        lo, hi = norms.get(key, (0.0, 1.0))
        if hi <= lo:
            return 0.0
        v = (m.get(key, 0.0) - lo) / (hi - lo)
        return max(0.0, min(1.0, v))
    return (0.40 * nz('F') + 0.25 * nz('D') + 0.15 * nz('B') +
            0.10 * nz('L') + 0.10 * min(1.0, m.get('boxes', 1) / 6.0))
