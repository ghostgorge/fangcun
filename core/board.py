# -*- coding: utf-8 -*-
"""
Board / State  --  the data foundation of FANGCUN.

Design notes
------------
* Coordinates are flat integers: idx = y * width + x.
  Every level is guaranteed to be surrounded by a solid ring, so
  LEFT/RIGHT (+-1) can never wrap across a row.  This removes all
  boundary checks from the hot path.
* ``State`` is an immutable value object.  It is hashable, so the same
  object serves three masters:
      - the Undo stack (just push/pop references),
      - the A* solver (dict keys / visited sets),
      - the dumb-bot difficulty auditors.
  Nothing in the codebase may mutate a State in place.
"""

from collections import namedtuple

# ---------------------------------------------------------------- moves

UP, DOWN, LEFT, RIGHT = 0, 1, 2, 3
DIRS = (UP, DOWN, LEFT, RIGHT)
DIR_NAMES = ('U', 'D', 'L', 'R')
DIR_FROM_NAME = {'U': UP, 'D': DOWN, 'L': LEFT, 'R': RIGHT}


def opposite(d):
    """UP<->DOWN, LEFT<->RIGHT."""
    return d ^ 1


def mirrored(d):
    """What the mirror twin does when the player moves in direction d."""
    return d ^ 1 if d >= LEFT else d


# ---------------------------------------------------------------- items
# Order is part of the save/solution format: append, never reorder.

PULL, BOMB, ANCHOR, SWAP, FAN, DYE, PATCH, GLUE, LAMP = range(9)
ITEM_KEYS = ('pull', 'bomb', 'anchor', 'swap', 'fan', 'dye', 'patch', 'glue',
             'lamp')
NO_ITEMS = (0,) * len(ITEM_KEYS)
AIMED = (PULL, BOMB, SWAP, FAN, DYE, PATCH, GLUE)    # used toward a direction


class Board(object):
    """Static level geometry.  Never changes during play."""

    __slots__ = ('width', 'height', 'walls', 'void', 'frame', 'goals',
                 'red_goals', 'pits', 'deep', 'ice', 'plates', 'doors',
                 'echo_pads', 'portals', 'wind', 'thin', 'loot',
                 'flaps', 'buttons', 'dark',
                 'start_state', 'name', 'name_en', 'chapter', 'index',
                 'par', 'rating', 'items0', 'echo_limit', 'tip', 'solution',
                 'deltas', 'floor_cells', 'key')

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.walls = frozenset()      # everything solid, void included
        self.void = frozenset()       # solid cells outside the silhouette
        self.frame = frozenset()      # walls touching the void: uncuttable
        self.goals = frozenset()      # every goal, whatever its colour
        self.red_goals = frozenset()  # the subset that wants a red box
        self.pits = frozenset()       # shallow pits (initial)
        self.deep = frozenset()       # deep pits (initial)
        self.ice = frozenset()
        self.plates = frozenset()
        self.doors = frozenset()
        self.echo_pads = frozenset()
        self.portals = {}             # idx -> paired idx (bidirectional)
        self.wind = {}                # idx -> direction it blows
        self.thin = frozenset()       # tissue floor (initial)
        self.loot = {}                # idx -> item slot lying on the floor
        self.flaps = {}               # idx -> flip value in which it stands
        self.buttons = frozenset()    # stepping on one turns every flap
        self.dark = 0                 # how far one sees; 0: broad daylight
        self.start_state = None
        self.name = ''
        self.name_en = ''
        self.chapter = 0
        self.index = 0
        self.par = 0
        self.rating = 0               # measured difficulty, see forge.cpp
        self.items0 = NO_ITEMS
        self.echo_limit = 0
        self.tip = ''
        self.solution = ()            # recorded optimal line, may be empty
        self.key = ''                 # fingerprint, filled in when needed
        self.deltas = (-width, width, -1, 1)
        self.floor_cells = frozenset()

    # -- geometry helpers ------------------------------------------------

    def xy(self, idx):
        return idx % self.width, idx // self.width

    def idx(self, x, y):
        return y * self.width + x

    def step(self, idx, direction):
        return idx + self.deltas[direction]

    def is_wall(self, idx, st):
        """A cell blocks movement if it is a wall (and not cut away)."""
        if idx in self.walls:
            return idx not in st.blasted
        return False

    def is_open_door(self, st):
        """Doors open while any plate carries a box or a body."""
        if not self.plates:
            return True
        for p in self.plates:
            if (p in st.boxes or p == st.player or p == st.echo
                    or p == st.twin):
                return True
        return False

    def is_raised(self, idx, st):
        """Is there a flap here, and is it standing up right now?"""
        return self.flaps.get(idx, -1) == st.flip

    def blocked(self, idx, st):
        """Can nothing ENTER this cell?  Walls, closed doors and raised
        flaps; open pits are handled separately because boxes may enter
        them.  A door or flap never crushes: what already stands there holds
        it down and may leave."""
        if self.is_wall(idx, st):
            return True
        if idx in self.doors and not self.is_open_door(st):
            return True
        return self.is_raised(idx, st)


# ---------------------------------------------------------------- state

_StateBase = namedtuple(
    'State',
    ['player', 'boxes', 'red', 'pits', 'half', 'thin', 'blasted',
     'items', 'loot', 'flip', 'anchor', 'twin', 'echo', 'equeue', 'rec',
     'glue', 'lamps'])


class State(_StateBase):
    """Immutable dynamic state.

    player   : int index
    boxes    : frozenset of int  -- every box, whatever its colour
    red      : frozenset of int  -- the subset of boxes that are red
    pits     : frozenset of int  -- cells that are open pits right now
    half     : frozenset of int  -- deep pits already half filled
    thin     : frozenset of int  -- tissue cells that have not torn yet
    blasted  : frozenset of int  -- walls removed by scissors
    items    : count in hand per slot, in the order of ITEM_KEYS
    loot     : frozenset of int  -- cells whose item is still on the floor
    flip     : 0 or 1            -- which set of flaps is standing
    anchor   : int index or -1   -- where the pin is stuck
    twin     : int index or -1   -- the mirror twin
    echo     : int index or -1   -- the echo body, -1 when absent
    equeue   : tuple of remaining directions for the echo body
    rec      : tuple of recorded directions, or None when not recording
    glue     : sorted tuple of (a, b), a < b: pairs of boxes stuck together
    lamps    : frozenset of int  -- cells where a lantern hangs.  Light only:
               no rule ever looks at it, and solvers drop it (see plain())
    """

    __slots__ = ()

    def is_won(self, board):
        """Every goal carries a box of its own colour."""
        if not board.goals:
            return False
        for g in board.goals:
            if g not in self.boxes:
                return False
            if (g in board.red_goals) != (g in self.red):
                return False
        return True

    def mate(self, box):
        """The box this one is glued to, or -1."""
        for a, b in self.glue:
            if a == box:
                return b
            if b == box:
                return a
        return -1

    def plain(self, board):
        """The same position without anything that is only about light.  Two
        states that differ in lanterns alone are one state to a solver."""
        if not self.lamps and not self.items[LAMP] and not board.dark:
            return self
        items = list(self.items)
        items[LAMP] = 0
        return self._replace(
            items=tuple(items), lamps=frozenset(),
            loot=frozenset(c for c in self.loot if board.loot[c] != LAMP))

    def key(self):
        """Search key.  Every field can change what is reachable, so the
        state is its own key -- a hand-picked subset is exactly how the
        previous version came to ignore the anchor."""
        return self


def make_state(player, boxes, red=(), pits=(), deep=(), thin=(),
               items=NO_ITEMS, loot=(), twin=-1):
    """Build the initial state for a board."""
    return State(player=player,
                 boxes=frozenset(boxes),
                 red=frozenset(red),
                 pits=frozenset(pits) | frozenset(deep),
                 half=frozenset(),
                 thin=frozenset(thin),
                 blasted=frozenset(),
                 items=tuple(items),
                 loot=frozenset(loot),
                 flip=0,
                 anchor=-1,
                 twin=twin,
                 echo=-1,
                 equeue=(),
                 rec=None,
                 glue=(),
                 lamps=frozenset())
