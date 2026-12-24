# -*- coding: utf-8 -*-
"""
What can be seen on a night level.

Darkness is not a rule: nothing in rules.py knows about it, and a solution
found in daylight is a solution at night.  This module only answers which
cells are lit, for the renderer, the mouse and the hints.
"""

LAMP_REACH = 3                # a lantern that has been hung up


def _spread(board, st, start, reach, out):
    """Light walks from cell to cell, so it does not go through walls, shut
    doors or standing flaps -- but it does show them."""
    x0, y0 = board.xy(start)
    limit = (reach + .5) ** 2
    seen, queue = {start}, [start]
    while queue:
        cell = queue.pop()
        out.add(cell)
        if cell != start and board.blocked(cell, st):
            continue
        for d in board.deltas:
            nxt = cell + d
            if nxt in seen or nxt in board.void:
                continue
            x, y = board.xy(nxt)
            if (x - x0) ** 2 + (y - y0) ** 2 <= limit:
                seen.add(nxt)
                queue.append(nxt)
    # inner corners touch the light only diagonally
    w = board.width
    for cell in [c for c in seen if c in out and not board.blocked(c, st)]:
        for d in (-w - 1, -w + 1, w - 1, w + 1):
            if cell + d in board.walls and cell + d not in board.void:
                out.add(cell + d)


def sources(board, st):
    """[(cell, how far it lights)]: the player and the other bodies carry a
    small light of their own, lanterns are brighter."""
    out = [(c, board.dark) for c in (st.player, st.twin, st.echo) if c >= 0]
    return out + [(c, LAMP_REACH) for c in sorted(st.lamps)]


def lit_cells(board, st):
    """Every cell in the light right now.  All of them in daylight."""
    if not board.dark:
        return frozenset(range(board.width * board.height))
    out = set()
    for cell, reach in sources(board, st):
        _spread(board, st, cell, reach, out)
    return frozenset(out)
