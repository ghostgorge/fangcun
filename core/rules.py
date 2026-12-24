# -*- coding: utf-8 -*-
"""
rules.py  --  the single arbiter of movement.

ARCHITECTURAL CONSTRAINT (do not violate)
-----------------------------------------
Every entity that can move -- the player, a pushed box, the mirror twin,
the echo body, anything sliding on ice or carried by a pinwheel, anything
coming out of a portal -- resolves its motion through the functions in this
module.  There is exactly one place where "can this thing go there" is
decided.

The reason is combinatorial: ice x portal x wind x pit x tissue x door x
echo x twin is hundreds of interaction pairs.  With a single arbiter they
are code paths through one function.  With per-mechanic movement code they
are opportunities for the solver and the renderer to disagree about what
happened, and that class of bug is effectively undebuggable once levels are
built on top.

All functions here are pure: they take a State and return a new State (or
None if the action is illegal).  Nothing is mutated in place.

``trace``, where accepted, is an optional list that receives what moved and
along which cells, as (who, start, path) with path entries (cell, how) and
how one of 'step', 'warp', 'fall'.  It exists so that the renderer replays
the engine's own account instead of re-deriving a second one; it never
influences the result.
"""

from .board import (DIRS, PULL, BOMB, ANCHOR, SWAP, FAN, DYE, PATCH, GLUE,
                    LAMP, AIMED, ITEM_KEYS, opposite, mirrored)

BODIES = ('player', 'twin', 'echo')   # also the names of the State fields


# ------------------------------------------------------------------ util

def _body_at(st, idx, mover):
    """Is the cell taken by a walking body other than the one asking?"""
    if st.player == idx and mover != 'player':
        return True
    if st.twin == idx and mover != 'twin':
        return True
    if st.echo == idx and mover != 'echo':
        return True
    return False


def _portal_out(board, st, idx, boxes, mover):
    """If idx is a portal mouth, return the exit cell, else idx itself.

    Returns None when the exit is obstructed -- the caller treats that as
    'the portal refuses entry' and rests the body in the mouth.
    """
    dest = board.portals.get(idx)
    if dest is None:
        return idx
    if board.blocked(dest, st) or dest in boxes:
        return None
    if _body_at(st, dest, mover):
        return None
    return dest


def _headwind(board, idx, direction):
    """A pinwheel cannot be entered from the side it blows toward."""
    w = board.wind.get(idx)
    return w is not None and w == opposite(direction)


# ----------------------------------------------------------------- glide

FELL = -1


def _glide(board, st, start, direction, boxes, mover, momentum=False,
           path=None, blown=False):
    """Carry one thing from ``start`` until it comes to rest.

    This is the only motion loop in the game.  A step is always taken (or
    refused); after it the thing keeps going only if it stands on ice
    (same direction) or on a pinwheel (the pinwheel's direction).

    ``momentum`` means the thing has already arrived at ``start`` this turn
    -- a pusher that stepped into the box's old cell -- so failing to go
    further is a rest, not an illegal move.  ``blown`` means the fan sent it:
    every floor is as good as ice.

    Returns (cell, pits, half), with cell == FELL when a box dropped into a
    pit, or None when the thing could not move at all.
    """
    pits, half = st.pits, st.half
    is_box = mover == 'box'
    pos = start
    moved = momentum
    seen = set()

    while True:
        nxt = pos + board.deltas[direction]
        if board.blocked(nxt, st) or nxt in boxes:
            break
        if _body_at(st, nxt, mover) or _headwind(board, nxt, direction):
            break
        if nxt in pits:
            if not is_box:
                break                          # walkers stop at the brink
            if nxt in board.deep and nxt not in half:
                half = half | {nxt}            # deep pit, first box
            else:
                pits = pits - {nxt}            # filled level with the floor
                half = half - {nxt}
            if path is not None:
                path.append((nxt, 'fall'))
            return FELL, pits, half

        pos = nxt
        moved = True
        if path is not None:
            path.append((pos, 'step'))
        out = _portal_out(board, st, pos, boxes, mover)
        if out is None:
            break                              # exit blocked: rest in mouth
        if out != pos and path is not None:
            path.append((out, 'warp'))
        pos = out

        if pos in board.wind:
            direction = board.wind[pos]
        elif pos not in board.ice and not blown:
            break
        if (pos, direction) in seen:
            break                              # a ring of pinwheels
        seen.add((pos, direction))

    if not moved:
        return None
    return pos, pits, half


def _shove(board, st, cell, direction, trace=None, blown=False):
    """Set the box at ``cell`` moving.  New State, or None if it is stuck."""
    mate = st.mate(cell)
    if mate >= 0:
        return _shove_pair(board, st, (cell, mate), direction, trace, blown)
    path = None if trace is None else []
    rest = st.boxes - {cell}
    res = _glide(board, st, cell, direction, rest, 'box', path=path,
                 blown=blown)
    if res is None:
        return None
    if trace is not None:
        trace.append(('box', cell, path))
    dest, pits, half = res
    boxes, red = rest, st.red
    if dest != FELL:
        boxes = rest | {dest}
    if cell in red:
        red = red - {cell}
        if dest != FELL:
            red = red | {dest}
    return st._replace(boxes=boxes, red=red, pits=pits, half=half)


def _pair_fits(board, st, pair, there, others):
    """Can a glued pair stand on ``there``, coming from ``pair``?  A cell one
    half leaves is free for the other: it holds doors and flaps down."""
    for c in there:
        if c in pair:
            continue
        if board.blocked(c, st) or c in others or _body_at(st, c, 'box'):
            return False
    return True


def _drop(board, pits, half, c):
    """One box goes down the pit at c."""
    if c in board.deep and c not in half:
        return pits, half | {c}
    return pits - {c}, half - {c}


def _shove_pair(board, st, pair, direction, trace=None, blown=False):
    """Two glued boxes move as one stiff piece.

    It is too heavy for a pinwheel and too long for a portal, so both are
    plain floor to it.  It slides only while BOTH halves are on ice, and a
    half that hangs over a pit is held up by the other: they go down only
    when nothing is left to rest on.
    """
    step = board.deltas[direction]
    others = st.boxes.difference(pair)
    pits, half = st.pits, st.half
    at, paths = pair, ([], [])
    while True:
        there = (at[0] + step, at[1] + step)
        if not _pair_fits(board, st, at, there, others):
            break
        at = there
        sunk = at[0] in pits and at[1] in pits
        for k in (0, 1):
            paths[k].append((at[k], 'fall' if sunk else 'step'))
        if sunk:
            break
        if not blown and not (at[0] in board.ice and at[1] in board.ice):
            break
    if at == pair:
        return None
    sunk = at[0] in pits and at[1] in pits
    if trace is not None:
        for k in (0, 1):
            trace.append(('box', pair[k], paths[k]))
    boxes, red = others, st.red.difference(pair)
    glue = [p for p in st.glue if pair[0] not in p]
    if sunk:
        for c in at:
            pits, half = _drop(board, pits, half, c)
    else:
        boxes = others.union(at)
        red = red.union(at[k] for k in (0, 1) if pair[k] in st.red)
        glue.append((min(at), max(at)))
    return st._replace(boxes=boxes, red=red, pits=pits, half=half,
                       glue=tuple(sorted(glue)))


# ------------------------------------------------------------- main move

def try_move(board, st, direction, actor='player', trace=None):
    """One body takes one step.  Returns a new State, or None if illegal.

    Resolves this body only -- see step_game for a whole turn.
    """
    origin = getattr(st, actor)
    if origin < 0:
        return None
    ahead = origin + board.deltas[direction]
    path = None if trace is None else []

    if ahead not in st.boxes:
        res = _glide(board, st, origin, direction, st.boxes, actor,
                     path=path)
        if res is None:
            return None
        if trace is not None:
            trace.append((actor, origin, path))
        return st._replace(**{actor: res[0]})

    # ---- pushing a box -------------------------------------------------
    if _headwind(board, ahead, direction):
        return None                            # the pusher could not follow
    st = _shove(board, st, ahead, direction, trace)
    if st is None:
        return None
    boxes = st.boxes
    if trace is not None:
        path = [(ahead, 'step')]
        trace.append((actor, origin, path))

    # The pusher follows into the vacated cell, and from there behaves like
    # anything else that has just arrived somewhere.
    landing = ahead
    out = _portal_out(board, st, landing, boxes, actor)
    if out is not None and out != landing:
        landing = out
        if path is not None:
            path.append((out, 'warp'))
    if landing in board.wind:
        landing = _glide(board, st, landing, board.wind[landing], boxes,
                         actor, momentum=True, path=path)[0]
    elif landing in board.ice:
        landing = _glide(board, st, landing, direction, boxes,
                         actor, momentum=True, path=path)[0]
    return st._replace(**{actor: landing})


def _move_pair(board, st, direction, trace=None):
    """Player and mirror twin act on the same keypress.

    The turn is legal if EITHER of them moves; letting one lean on a wall
    while the other walks is how the pair gets out of alignment, which is
    the entire puzzle.  The player goes first, unless the twin is what is in
    the way -- then the twin gets the chance to clear out.
    """
    other = mirrored(direction)
    first = try_move(board, st, direction, 'player', trace)
    if first is not None:
        return try_move(board, first, other, 'twin', trace) or first
    first = try_move(board, st, other, 'twin', trace)
    if first is None:
        return None
    return try_move(board, first, direction, 'player', trace) or first


# ----------------------------------------------------------------- items

def _spend(st, slot):
    items = list(st.items)
    items[slot] -= 1
    return tuple(items)


def try_pull(board, st, direction):
    """Thread: step forward while dragging the box behind you, and whatever
    is glued to it."""
    if st.items[PULL] <= 0:
        return None
    back = st.player + board.deltas[opposite(direction)]
    if back not in st.boxes:
        return None
    front = st.player + board.deltas[direction]
    if board.blocked(front, st) or front in st.boxes or front in st.pits:
        return None
    if _body_at(st, front, 'player') or _headwind(board, front, direction):
        return None
    old, glue = (back,), st.glue
    mate = st.mate(back)
    if mate >= 0:
        old = (back, mate)
    new = tuple(c + board.deltas[direction] for c in old)
    if mate >= 0:
        if not _pair_fits(board, st, old + (st.player,), new,
                          st.boxes.difference(old)):
            return None
        glue = tuple(sorted([p for p in glue if back not in p] +
                            [(min(new), max(new))]))
    return st._replace(
        player=front, boxes=st.boxes.difference(old).union(new),
        red=st.red.difference(old).union(
            new[k] for k in range(len(old)) if old[k] in st.red),
        glue=glue, items=_spend(st, PULL))


def try_bomb(board, st, direction):
    """Scissors: cut away one adjacent inner wall.  The frame is immune."""
    if st.items[BOMB] <= 0:
        return None
    target = st.player + board.deltas[direction]
    if target not in board.walls or target in st.blasted:
        return None
    if target in board.void or target in board.frame:
        return None
    return st._replace(blasted=st.blasted | {target},
                       items=_spend(st, BOMB))


def try_anchor(board, st):
    """Pushpin: first use marks this cell, second use jumps back to it."""
    if st.anchor < 0:
        if st.items[ANCHOR] <= 0:
            return None
        return st._replace(anchor=st.player)
    if st.anchor == st.player or st.anchor in st.boxes:
        return None
    if st.anchor in st.pits or board.blocked(st.anchor, st):
        return None
    if _body_at(st, st.anchor, 'player'):
        return None
    return st._replace(player=st.anchor, anchor=-1,
                       items=_spend(st, ANCHOR))


def _in_sight(board, st, direction):
    """The first box in a straight line from the player, or None.

    Sight passes over pits, ice, pinwheels and portals, and is stopped by
    walls, shut doors, raised flaps and other bodies.
    """
    pos = st.player
    while True:
        pos += board.deltas[direction]
        if board.blocked(pos, st) or _body_at(st, pos, 'player'):
            return None
        if pos in st.boxes:
            return pos


def try_swap(board, st, direction):
    """Swap charm: trade places with the first box in line of sight.  Both
    sides simply appear, so nothing slides afterwards.  Glue is stronger
    than the charm."""
    if st.items[SWAP] <= 0:
        return None
    pos = _in_sight(board, st, direction)
    if pos is None or st.mate(pos) >= 0:
        return None
    boxes = (st.boxes - {pos}) | {st.player}
    red = st.red
    if pos in red:
        red = (red - {pos}) | {st.player}
    return st._replace(player=pos, boxes=boxes, red=red,
                       items=_spend(st, SWAP))


def try_fan(board, st, direction, trace=None):
    """Fan: blow the first box in line of sight away.  It slides as if the
    whole floor were ice; pits still swallow it, pinwheels still turn it."""
    if st.items[FAN] <= 0:
        return None
    pos = _in_sight(board, st, direction)
    if pos is None:
        return None
    st = _shove(board, st, pos, direction, trace, blown=True)
    if st is None:
        return None
    return st._replace(items=_spend(st, FAN))


def try_dye(board, st, direction):
    """Dye: an adjacent box changes to the other colour."""
    if st.items[DYE] <= 0:
        return None
    pos = st.player + board.deltas[direction]
    if pos not in st.boxes:
        return None
    return st._replace(red=st.red ^ {pos}, items=_spend(st, DYE))


def try_patch(board, st, direction):
    """Patch: paper over an adjacent pit, as good as dropping a box in."""
    if st.items[PATCH] <= 0:
        return None
    pos = st.player + board.deltas[direction]
    if pos not in st.pits or pos in st.boxes:
        return None
    pits, half = _drop(board, st.pits, st.half, pos)
    return st._replace(pits=pits, half=half, items=_spend(st, PATCH))


def try_glue(board, st, direction):
    """Glue: the box in front sticks to the one right behind it, for good.
    A box takes glue once: there are pairs, never longer chains."""
    if st.items[GLUE] <= 0:
        return None
    near = st.player + board.deltas[direction]
    far = near + board.deltas[direction]
    if near not in st.boxes or far not in st.boxes:
        return None
    if st.mate(near) >= 0 or st.mate(far) >= 0:
        return None
    pair = (min(near, far), max(near, far))
    return st._replace(glue=tuple(sorted(st.glue + (pair,))),
                       items=_spend(st, GLUE))


def try_lamp(board, st):
    """Lantern: hang it right here.  It gives light and nothing else, so it
    costs no move either (see action_cost)."""
    if st.items[LAMP] <= 0 or st.player in st.lamps:
        return None
    return st._replace(lamps=st.lamps | {st.player}, items=_spend(st, LAMP))


# ------------------------------------------------------------------ echo

def start_recording(board, st):
    """Arm the recorder.  Costs nothing until something is recorded."""
    if st.rec is not None or st.echo >= 0 or board.echo_limit <= 0:
        return None
    if st.player not in board.echo_pads:
        return None
    return st._replace(rec=())


def finish_recording(base_state, recorded):
    """Rewind to the moment recording started and spawn the echo body.

    ``base_state`` is the state captured when recording was armed; the echo
    starts exactly where the player was standing then.
    """
    return base_state._replace(echo=base_state.player,
                               equeue=tuple(recorded), rec=None)


def echo_sequences(board, st):
    """Every recording the player could really make from here.

    A recording is made by walking, so a direction that bumps into a wall
    never gets on tape.  Enumerating raw 4**n sequences instead would let
    the solver use tapes no player can produce, and publish a par nobody can
    reach.
    """
    armed = start_recording(board, st)
    if armed is None:
        return []
    out = []
    frontier = [armed]
    while frontier:
        grown = []
        for cur in frontier:
            for d in DIRS:
                nxt = step_game(board, cur, ('move', d))
                if nxt is not None:
                    out.append(nxt.rec)
                    if len(nxt.rec) < board.echo_limit:
                        grown.append(nxt)
        frontier = grown
    return out


def advance_echo(board, st, trace=None):
    """Play back one recorded action for the echo body.

    A blocked replay still consumes the action: the echo is a recording, not
    an agent.  It does NOT vanish when the queue empties -- a body that
    dissolved on the last frame could never hold a plate down, which would
    kill the best combination in the game.
    """
    if st.echo < 0 or not st.equeue:
        return st
    moved = try_move(board, st, st.equeue[0], 'echo', trace) or st
    return moved._replace(equeue=st.equeue[1:])


# -------------------------------------------------------------- top step

def _occupied(st, c):
    return (c in st.boxes or c == st.player or c == st.twin or c == st.echo)


def _settle(board, before, st):
    """End of turn: tissue tears where someone left, items get picked up,
    buttons that were empty and now are not turn the flaps.

    Tearing looks at the turn as a whole, so a player following a box over
    tissue keeps the cell alive until the player leaves it too.
    """
    if st.thin:
        torn = [c for c in st.thin
                if _occupied(before, c) and not _occupied(st, c)]
        if torn:
            st = st._replace(thin=st.thin.difference(torn),
                             pits=st.pits.union(torn))
    if st.player in st.loot:
        items = list(st.items)
        items[board.loot[st.player]] += 1
        st = st._replace(items=tuple(items), loot=st.loot - {st.player})
    pressed = [c for c in board.buttons
               if _occupied(st, c) and not _occupied(before, c)]
    if len(pressed) % 2:
        st = st._replace(flip=1 - st.flip)
    return st


_ITEM_USE = {'pull': try_pull, 'bomb': try_bomb, 'swap': try_swap,
             'dye': try_dye, 'patch': try_patch, 'glue': try_glue}


def step_game(board, st, action, trace=None):
    """Play one whole turn.  Returns a new State or None.

    action is one of:
        ('move', d) ('anchor',) ('lamp',)
        ('pull', d) ('bomb', d) ('swap', d) ('fan', d) ('dye', d) ('patch', d)
        ('glue', d)
        ('echo', seq)   -- record seq from this pad and rewind, in one go
    """
    kind = action[0]

    if kind == 'move':
        if st.twin >= 0:
            nxt = _move_pair(board, st, action[1], trace)
        else:
            nxt = try_move(board, st, action[1], 'player', trace)
        if nxt is not None and nxt.rec is not None:
            if len(nxt.rec) >= board.echo_limit:
                return None
            nxt = nxt._replace(rec=nxt.rec + (action[1],))
    elif kind == 'echo':
        armed = start_recording(board, st)
        if armed is None or not action[1]:
            return None
        cur = armed
        for d in action[1]:
            cur = step_game(board, cur, ('move', d))
            if cur is None:
                return None
        return finish_recording(st, action[1])
    elif st.rec is not None:
        return None                 # the tape only records footsteps
    elif kind == 'lamp':
        return try_lamp(board, st)  # not a turn: nothing else happens
    elif kind == 'anchor':
        nxt = try_anchor(board, st)
    elif kind == 'fan':
        nxt = try_fan(board, st, action[1], trace)
    elif kind in _ITEM_USE:
        nxt = _ITEM_USE[kind](board, st, action[1])
    else:
        return None

    if nxt is None:
        return None
    return _settle(board, st, advance_echo(board, nxt, trace))


def action_cost(action):
    """Moves shown on the counter.  Recording costs what was walked, and
    putting up a light is free: seeing better must not cost a star."""
    if action[0] == 'lamp':
        return 0
    return len(action[1]) if action[0] == 'echo' else 1


def line_cost(actions):
    return sum(action_cost(a) for a in actions)


def legal_actions(board, st):
    """Every (action, next_state) from here that changes the puzzle: echo
    recordings and lanterns excluded."""
    out = []
    for d in DIRS:
        nxt = step_game(board, st, ('move', d))
        if nxt is not None:
            out.append((('move', d), nxt))
    if any(st.items) or st.anchor >= 0:
        for slot in AIMED:
            if st.items[slot] > 0:
                for d in DIRS:
                    act = (ITEM_KEYS[slot], d)
                    nxt = step_game(board, st, act)
                    if nxt is not None:
                        out.append((act, nxt))
        nxt = step_game(board, st, ('anchor',))
        if nxt is not None:
            out.append((('anchor',), nxt))
    return out
