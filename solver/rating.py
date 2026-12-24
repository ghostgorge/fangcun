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
    night       a flat extra when most of the board is dark at first

A push counts ten, so a rating of 900 is as hard as ninety pushes in a row.

``at_a_glance`` is the other half: a yes or no to "can this be solved by
taking the boxes one after another without ever coming back to one?".  A
level where that works is an errand, not a puzzle, however long it is.

``tools/forge/forge.cpp`` computes both while it searches, and
tools/test_forge.py checks that the two agree.
"""

from ..core.rules import step_game, legal_actions
from .deadlock import DeadlockTable, INF


NIGHT = 160


def moved(st, nxt):
    """[(cells left, cells entered)], one entry for every box or glued pair
    that moved.  Nothing entered: it went down a pit."""
    if st.boxes == nxt.boxes:
        return []
    old = [p for p in st.glue if p not in nxt.glue]
    new = [p for p in nxt.glue if p not in st.glue]
    out = [(p, new[k] if k < len(new) else ()) for k, p in enumerate(old)]
    gone = st.boxes.difference(nxt.boxes, *old)
    come = sorted(nxt.boxes.difference(st.boxes, *new))
    for k, src in enumerate(sorted(gone)):
        out.append(((src,), (come[k],) if k < len(come) else ()))
    return out


class Measure(object):

    def __init__(self, board, actions, cost):
        self.par = cost
        self.pushes = self.switches = self.odd = self.uses = 0
        dl = DeadlockTable(board)

        def far(red, cells):
            goals = [g for g in board.goals if (g in board.red_goals) == red]
            tables = dl.loose_tables() if len(cells) > 1 else dl.push_tables()
            return sum(min([tables[g].get(c, INF) for g in goals] or [INF])
                       for c in cells)

        st, last = board.start_state, ()
        for action in actions:
            nxt = step_game(board, st, action)
            if nxt is None:
                raise ValueError('illegal action %r' % (action,))
            self.uses += action[0] != 'move'
            self.uses += nxt.flip != st.flip
            for src, dst in moved(st, nxt):
                self.pushes += 1
                self.switches += not last or not set(last) <= set(src)
                last = dst
                if not dst:
                    self.uses += 1
                    continue
                red = min(src) in st.red
                self.odd += far(red, dst) > far(red, src)
                self.uses += (min(dst) in board.ice or
                              len(dst) == 1 and (dst[0] in board.portals
                                                 or dst[0] in board.wind))
            st = nxt
        self.rating = (10 * self.pushes + 40 * self.switches + 60 * self.odd
                       + 20 * self.uses + 4 * self.par
                       + NIGHT * bool(board.dark))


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
    first = (start, frozenset(), frozenset())
    seen, stack = {first}, [first]
    while stack:
        st, cur, nailed = stack.pop()
        if st.is_won(board):
            return True
        if len(seen) > max_nodes:
            return None
        for _, nxt in legal_actions(board, st):
            key = (nxt, cur, nailed)
            step = moved(st, nxt)
            if step:
                src, dst = step[0]
                if not nailed.isdisjoint(src):
                    continue
                left = nailed
                if not cur.issubset(src):
                    left = nailed | cur
                    # whatever is still open has to be done by the others
                    if len(board.goals - left) > len(nxt.boxes - left):
                        continue
                key = (nxt, frozenset(dst), left)
            if key in seen or dead(nxt):
                continue
            seen.add(key)
            stack.append(key)
    return False
