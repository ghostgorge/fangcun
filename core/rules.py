# -*- coding: utf-8 -*-
"""
rules.py  --  the single arbiter of movement.

ARCHITECTURAL CONSTRAINT (do not violate)
-----------------------------------------
Every entity that can move -- the player, a pushed box, the echo body,
anything sliding on ice, anything coming out of a portal -- resolves its
motion through the functions in this module.  There is exactly one place
where "can this thing go there" is decided.

The reason is combinatorial: ice x portal x pit x door x echo is 32
interaction pairs.  With a single arbiter they are 32 code paths through
one function.  With per-mechanic movement code they are 32 opportunities
for the solver and the renderer to disagree about what happened, and that
class of bug is effectively undebuggable once levels are built on top.

All functions here are pure: they take a State and return a new State (or
None if the action is illegal).  Nothing is mutated in place.
"""

from .board import State, UP, DOWN, LEFT, RIGHT

SLIDE_GUARD = 400          # hard cap on any chain, prevents infinite loops


# ------------------------------------------------------------------ util

def _occupied_by_actor(st, idx, actor):
    """Is the cell taken by a *moving* body other than the one asking?"""
    if actor != 'player' and st.player == idx:
        return True
    if actor != 'echo' and st.echo == idx and st.echo >= 0:
        return True
    return False


def _portal_out(board, st, idx, boxes, actor):
    """If idx is a portal mouth, return the exit cell, else idx itself.

    Returns None when the exit is obstructed -- the caller treats that as
    'the portal refuses entry' and stops the body at the mouth.
    """
    dest = board.portals.get(idx)
    if dest is None:
        return idx
    if board.blocked(dest, st):
        return None
    if dest in boxes:
        return None
    if _occupied_by_actor(st, dest, actor):
        return None
    return dest


# ------------------------------------------------------------- box slide

def _move_box(board, st, start, direction, boxes):
    """Resolve a box entering ``start``+dir and any ice chain that follows.

    Returns (final_pos, pits, half) where final_pos is None when the box
    fell into a pit and ceased to exist.  Returns None when the box cannot
    move at all (caller must reject the push).
    """
    pits = st.pits
    half = st.half
    pos = start
    moved = False
    guard = 0

    while guard < SLIDE_GUARD:
        guard += 1
        nxt = board.step(pos, direction)

        # terrain refusal
        if board.blocked(nxt, st):
            break
        if nxt in boxes:
            break
        if _occupied_by_actor(st, nxt, 'box'):
            break

        # a pit swallows the box
        if nxt in pits:
            if nxt in board.deep and nxt not in half:
                half = half | {nxt}          # deep pit, first box
            else:
                pits = pits - {nxt}          # filled level with the floor
                half = half - {nxt}
            return (None, pits, half)

        pos = nxt
        moved = True

        # portals relocate the box, motion continues from the exit
        out = _portal_out(board, st, pos, boxes, 'box')
        if out is None:
            break                            # exit blocked: rest in the mouth
        pos = out

        # only ice keeps a body moving
        if pos not in board.ice:
            break

    if not moved:
        return None
    return (pos, pits, half)


# ---------------------------------------------------------- player slide

def _move_body(board, st, start, direction, boxes, actor):
    """Resolve a walking body (player or echo) plus its ice chain.

    A walking body never enters an open pit -- it stops in front of one.
    Returns the final cell, or None when it could not move at all.
    """
    pos = start
    moved = False
    guard = 0

    while guard < SLIDE_GUARD:
        guard += 1
        nxt = board.step(pos, direction)

        if board.blocked(nxt, st):
            break
        if nxt in boxes:
            break
        if nxt in st.pits:
            break
        if _occupied_by_actor(st, nxt, actor):
            break

        pos = nxt
        moved = True

        out = _portal_out(board, st, pos, boxes, actor)
        if out is None:
            break
        pos = out

        if pos not in board.ice:
            break

    if not moved:
        return None
    return pos


# ------------------------------------------------------------- main move

def try_move(board, st, direction, actor='player'):
    """Attempt one step.  Returns a new State, or None if illegal.

    This does NOT advance the echo body -- see step_game.
    """
    origin = st.player if actor == 'player' else st.echo
    if origin < 0:
        return None

    boxes = st.boxes
    ahead = board.step(origin, direction)

    # ---- pushing a box -------------------------------------------------
    if ahead in boxes:
        rest = boxes - {ahead}
        res = _move_box(board, st, ahead, direction, rest)
        if res is None:
            return None
        dest, pits, half = res
        new_boxes = rest if dest is None else (rest | {dest})

        # the pusher always advances exactly one cell into the vacated spot,
        # then continues sliding if that cell is ice
        landing = ahead
        if landing in board.ice:
            slid = _move_body(board, st, landing, direction, new_boxes, actor)
            if slid is not None:
                landing = slid
        out = _portal_out(board, st, landing, new_boxes, actor)
        if out is not None:
            landing = out

        if actor == 'player':
            return st._replace(player=landing, boxes=new_boxes,
                               pits=pits, half=half)
        return st._replace(echo=landing, boxes=new_boxes,
                           pits=pits, half=half)

    # ---- plain walk ----------------------------------------------------
    dest = _move_body(board, st, origin, direction, boxes, actor)
    if dest is None:
        return None
    if actor == 'player':
        return st._replace(player=dest)
    return st._replace(echo=dest)


# ----------------------------------------------------------------- items

def try_pull(board, st, direction):
    """Grappling hook: step forward while dragging the box behind you."""
    pull, bomb, anchor = st.items
    if pull <= 0:
        return None
    back = board.step(st.player, direction ^ 1)   # UP<->DOWN, LEFT<->RIGHT
    if back not in st.boxes:
        return None
    front = board.step(st.player, direction)
    if board.blocked(front, st) or front in st.boxes or front in st.pits:
        return None
    if _occupied_by_actor(st, front, 'player'):
        return None
    new_boxes = (st.boxes - {back}) | {st.player}
    return st._replace(player=front, boxes=new_boxes,
                       items=(pull - 1, bomb, anchor))


def try_bomb(board, st, direction):
    """Blow up one adjacent ordinary wall.  Border walls are immune."""
    pull, bomb, anchor = st.items
    if bomb <= 0:
        return None
    target = board.step(st.player, direction)
    if target not in board.walls or target in st.blasted:
        return None
    x, y = board.xy(target)
    if x == 0 or y == 0 or x == board.width - 1 or y == board.height - 1:
        return None
    return st._replace(blasted=st.blasted | {target},
                       items=(pull, bomb - 1, anchor))


def try_anchor(board, st):
    """First use drops a marker, second use teleports the player back.

    Deliberately does NOT move boxes -- it removes tedium (long walk-backs)
    without touching any puzzle logic.
    """
    pull, bomb, anchor = st.items
    if st.anchor < 0:
        if anchor <= 0:
            return None
        return st._replace(anchor=st.player)
    if st.anchor == st.player:
        return None
    if st.anchor in st.boxes:
        return None
    return st._replace(player=st.anchor, anchor=-1,
                       items=(pull, bomb, max(0, anchor - 1)))


# ------------------------------------------------------------------ echo

def start_recording(board, st, history_len):
    if st.rec is not None or st.echo >= 0:
        return None
    if st.player not in board.echo_pads:
        return None
    if board.echo_limit <= 0:
        return None
    return st._replace(rec=(), rec_mark=history_len)


def push_record(st, direction):
    if st.rec is None:
        return st
    return st._replace(rec=st.rec + (direction,))


def finish_recording(base_state, recorded):
    """Rewind to the moment recording started and spawn the echo body.

    ``base_state`` is the state captured when the pad was stepped on; the
    echo starts exactly where the player was standing then.
    """
    return base_state._replace(echo=base_state.player,
                               equeue=tuple(recorded),
                               rec=None,
                               rec_mark=-1)


def advance_echo(board, st):
    """Play back one recorded action for the echo body.

    A blocked replay still consumes the action: the echo is a recording,
    not an agent.  When the queue empties the echo dissolves.
    """
    if st.echo < 0 or not st.equeue:
        return st
    direction = st.equeue[0]
    rest = st.equeue[1:]
    moved = try_move(board, st, direction, actor='echo')
    if moved is None:
        moved = st
    # The echo does NOT vanish when its queue empties -- it stays put.
    # A body that dissolved on the last frame could never hold a pressure
    # plate down, which would kill the single best combination in the game
    # (echo stands on the plate, player walks through the opened door).
    # Staying also keeps it as an obstacle, which is half its puzzle value.
    return moved._replace(equeue=rest)


# -------------------------------------------------------------- top step

def step_game(board, st, action, history_len=0):
    """Apply one player action and let the echo follow.

    action is one of:
        ('move', d) ('pull', d) ('bomb', d) ('anchor',) ('rec',)
    Returns a new State or None.
    """
    kind = action[0]

    if kind == 'move':
        nxt = try_move(board, st, action[1], 'player')
    elif kind == 'pull':
        nxt = try_pull(board, st, action[1])
    elif kind == 'bomb':
        nxt = try_bomb(board, st, action[1])
    elif kind == 'anchor':
        nxt = try_anchor(board, st)
    elif kind == 'rec':
        return start_recording(board, st, history_len)
    elif kind == 'echo':
        # Macro form used by the solver and by replay.  Recording rewinds the
        # world to the moment the pad was touched, so its NET effect is
        # exactly 'an echo sequence now exists' -- the interactive record /
        # rewind flow and this macro are equivalent by construction.
        if st.echo >= 0:
            return None
        # ``rec == ()`` means the recorder was just armed by stepping on the
        # pad and nothing has been recorded yet -- so the current state IS
        # the rewind target, and installing the echo here is exactly what
        # ending an empty recording would produce.  Anything already
        # recorded is a different situation and the macro refuses it.
        if st.rec not in (None, ()):
            return None
        if st.player not in board.echo_pads:
            return None
        seq = tuple(action[1])
        if not seq or len(seq) > board.echo_limit:
            return None
        return st._replace(echo=st.player, equeue=seq,
                           rec=None, rec_mark=-1)
    else:
        return None

    if nxt is None:
        return None

    if nxt.rec is not None and kind == 'move':
        nxt = push_record(nxt, action[1])
        if len(nxt.rec) > board.echo_limit:
            return None

    nxt = advance_echo(board, nxt)
    return nxt


def legal_actions(board, st, with_items=True):
    """Enumerate every action that changes the state -- solver front door."""
    out = []
    for d in (UP, DOWN, LEFT, RIGHT):
        if try_move(board, st, d, 'player') is not None:
            out.append(('move', d))
    if with_items:
        pull, bomb, anchor = st.items
        if pull > 0:
            for d in (UP, DOWN, LEFT, RIGHT):
                if try_pull(board, st, d) is not None:
                    out.append(('pull', d))
        if bomb > 0:
            for d in (UP, DOWN, LEFT, RIGHT):
                if try_bomb(board, st, d) is not None:
                    out.append(('bomb', d))
    return out
