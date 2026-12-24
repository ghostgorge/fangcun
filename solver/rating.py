# -*- coding: utf-8 -*-
"""
How hard is a level?  Read off its recorded optimal solution.

The library is ordered by this number, so it has to mean something and be
reproducible.  It deliberately ignores the size of the search space: for
people that says little (a big empty room has a huge space and is easy).
What does matter is counted instead:

    pushes      how much has to happen at all
    switches    how often one lets go of a box to work on another, i.e. how
                far the level is from "finish one box, then the next"
    odd         pushes that take a box AWAY from every goal, the ones nobody
                tries first
    uses        glides, pits, turned flaps, items: things to foresee
    par         length, with little weight; walking is not thinking

A push counts ten, so a rating of 900 is as hard as ninety pushes in a row.

``at_a_glance`` is the other half: a yes or no to "can this be solved by
taking the boxes one after another without ever coming back to one?".  A
level where that works is an errand, not a puzzle, however long it is.

``tools/forge/forge.cpp`` computes both while it searches, and
tools/test_forge.py checks that the two agree.
"""

from ..core.rules import step_game, legal_actions
from .deadlock import DeadlockTable, INF


class Measure(object):

    def __init__(self, board, actions, cost):
        self.par = cost
        self.pushes = self.switches = self.odd = self.uses = 0
        tables = DeadlockTable(board).push_tables()

        def far(goals):
            return lambda c: min([tables[g].get(c, INF) for g in goals]
                                 or [INF])

        away = {False: far(board.goals - board.red_goals),
                True: far(board.red_goals)}
        st, last = board.start_state, None
        for action in actions:
            nxt = step_game(board, st, action)
            if nxt is None:
                raise ValueError('illegal action %r' % (action,))
            self.uses += action[0] != 'move'
            self.uses += nxt.flip != st.flip
            gone = sorted(st.boxes - nxt.boxes)
            come = sorted(nxt.boxes - st.boxes)
            for k, src in enumerate(gone):
                dst = come[k] if k < len(come) else None
                self.pushes += 1
                self.switches += src != last
                last = dst
                if dst is None:
                    self.uses += 1
                    continue
                table = away[src in st.red]
                self.odd += table(dst) > table(src)
                self.uses += (dst in board.ice or dst in board.portals
                              or dst in board.wind)
            st = nxt
        self.rating = (10 * self.pushes + 40 * self.switches + 60 * self.odd
                       + 20 * self.uses + 4 * self.par)


def measure(board, actions, cost):
    return Measure(board, actions, cost)


def at_a_glance(board, max_nodes=600000):
    """True, False, or None if it gave up.

    Every box that is left for another one counts as nailed down from then
    on.  With two bodies on the board "one box at a time" means nothing, so
    levels with a twin or an echo always answer False.
    """
    start = board.start_state
    if start.twin >= 0 or (board.echo_pads and board.echo_limit):
        return False
    dead = DeadlockTable(board).is_dead
    first = (start, None, frozenset())
    seen, stack = {first}, [first]
    while stack:
        st, cur, nailed = stack.pop()
        if st.is_won(board):
            return True
        if len(seen) > max_nodes:
            return None
        for _, nxt in legal_actions(board, st):
            key = (nxt, cur, nailed)
            gone = st.boxes - nxt.boxes
            if gone:
                src = min(gone)
                if src in nailed:
                    continue
                come = nxt.boxes - st.boxes
                left = nailed
                if cur is not None and src != cur:
                    left = nailed | {cur}
                    # whatever is still open has to be done by the others
                    if len(board.goals - left) > len(nxt.boxes - left):
                        continue
                key = (nxt, min(come) if come else None, left)
            if key in seen or dead(nxt):
                continue
            seen.add(key)
            stack.append(key)
    return False
