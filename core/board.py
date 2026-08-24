# -*- coding: utf-8 -*-
"""
Board / State  --  the data foundation of FANGCUN.

Design notes
------------
* Coordinates are flat integers: idx = y * width + x.
  Every level is guaranteed to be surrounded by a solid wall ring, so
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

# ---------------------------------------------------------------- tiles

FLOOR = ' '
WALL = '#'
GOAL = '.'
PIT = 'o'          # shallow pit: one box fills it
DEEP = 'O'         # deep pit: needs two boxes
ICE = '~'
PLATE = 'p'
DOOR = '|'
ECHO_PAD = 'E'
PORTAL_A = '1'
PORTAL_B = '2'

# entities placed on top of tiles (parsed out of the map text)
BOX = '$'
BOX_ON_GOAL = '*'
PLAYER = '@'
PLAYER_ON_GOAL = '+'

# ---------------------------------------------------------------- moves

UP, DOWN, LEFT, RIGHT = 0, 1, 2, 3
DIR_NAMES = ('U', 'D', 'L', 'R')
DIR_FROM_NAME = {'U': UP, 'D': DOWN, 'L': LEFT, 'R': RIGHT}


class Board(object):
    """Static level geometry.  Never changes during play."""

    __slots__ = ('width', 'height', 'walls', 'goals', 'pits', 'deep',
                 'ice', 'plates', 'doors', 'echo_pads', 'portals',
                 'start_state', 'name', 'chapter', 'index', 'par',
                 'items0', 'echo_limit', 'deltas', 'floor_cells')

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.walls = frozenset()
        self.goals = frozenset()
        self.pits = frozenset()       # shallow pits (initial)
        self.deep = frozenset()       # deep pits (initial)
        self.ice = frozenset()
        self.plates = frozenset()
        self.doors = frozenset()
        self.echo_pads = frozenset()
        self.portals = {}             # idx -> paired idx (bidirectional)
        self.start_state = None
        self.name = ''
        self.chapter = 0
        self.index = 0
        self.par = 0
        self.items0 = (0, 0, 0)       # pull, bomb, anchor
        self.echo_limit = 0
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
        """A cell blocks movement if it is a wall (and not blasted away)."""
        if idx in self.walls:
            return idx not in st.blasted
        return False

    def is_open_door(self, st):
        """Doors open while any plate carries a box, the player or the echo."""
        if not self.plates:
            return True
        for p in self.plates:
            if p in st.boxes or p == st.player or p == st.echo:
                return True
        return False

    def blocked(self, idx, st):
        """Terrain-level block test (walls, closed doors, unfilled pits are
        handled separately because boxes may enter pits)."""
        if self.is_wall(idx, st):
            return True
        if idx in self.doors and not self.is_open_door(st):
            return True
        return False


# ---------------------------------------------------------------- state

_StateBase = namedtuple(
    'State',
    ['player', 'boxes', 'pits', 'half', 'blasted',
     'items', 'anchor', 'echo', 'equeue', 'rec', 'rec_mark'])


class State(_StateBase):
    """Immutable dynamic state.

    player   : int index
    boxes    : frozenset of int
    pits     : frozenset of int  -- cells that are still open pits
    half     : frozenset of int  -- deep pits already half filled
    blasted  : frozenset of int  -- walls destroyed by bombs
    items    : (pull, bomb, anchor) remaining
    anchor   : int index or -1
    echo     : int index or -1   -- the echo body, -1 when absent
    equeue   : tuple of remaining directions for the echo body
    rec      : tuple of recorded directions, or None when not recording
    rec_mark : history length when recording began (-1 when idle)
    """

    __slots__ = ()

    def is_won(self, board):
        if not board.goals:
            return False
        for g in board.goals:
            if g not in self.boxes:
                return False
        return True

    # a compact key that ignores fields irrelevant to search when unused
    def key(self):
        return (self.player, self.boxes, self.pits, self.half,
                self.blasted, self.items, self.echo, self.equeue, self.rec)


def make_state(player, boxes, pits, deep, items, echo_limit):
    """Build the initial state for a board."""
    return State(player=player,
                 boxes=frozenset(boxes),
                 pits=frozenset(pits) | frozenset(deep),
                 half=frozenset(),
                 blasted=frozenset(),
                 items=tuple(items),
                 anchor=-1,
                 echo=-1,
                 equeue=(),
                 rec=None,
                 rec_mark=-1)
