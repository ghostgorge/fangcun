# -*- coding: utf-8 -*-
"""
Extended XSB parser.

Base XSB (compatible with the huge public Sokoban corpus):
    #  wall        @  player      +  player on goal
    .  goal        $  box         *  box on goal
       floor (blank cells outside the walls are not part of the level)

FANGCUN extensions -- terrain:
    o  shallow pit (one box fills it)      O  deep pit (two boxes)
    ~  ice                                 t  tissue floor, tears when left
    ^ v < >  pinwheel blowing that way
    p  pressure plate                      |  door
    E  echo pad
    F  paper flap, standing                f  paper flap, lying flat
    B  button: turns every flap when something steps on it
    1  portal mouth A                      2  portal mouth B
       (the n-th 1 pairs with the n-th 2, in reading order)

FANGCUN extensions -- colours:
    r  red box     R  red goal     &  red box on a red goal
    %  plain box on a red goal     !  red box on a plain goal

FANGCUN extensions -- people and items:
    M  mirror twin
    H  thread      S  scissors     A  pushpin     X  swap charm
    N  fan         D  dye          K  patch       G  glue
    L  lantern
    b  box on ice  a  player on ice
    P  box on a pressure plate     T  box on tissue

Header comments carry metadata:
    ; level: 3-5
    ; name: ...          ; name_en: Ice Waltz
    ; par: 47            ; echo: 4
    ; items: pull=1,anchor=2      (in hand from the start)
    ; dark: 2            (night level: how many cells one can see)
    ; rating: 742        (measured difficulty)
    ; tip: c_ice         (codex entry introduced by this level)
    ; solution: RRU bL sU a e(UUL) D
"""

import hashlib

from ..core.board import (Board, make_state, ITEM_KEYS, NO_ITEMS,
                          UP, DOWN, LEFT, RIGHT, DIR_NAMES, DIR_FROM_NAME,
                          PULL, BOMB, ANCHOR, SWAP, FAN, DYE, PATCH, GLUE,
                          LAMP)

WIND = {'^': UP, 'v': DOWN, '<': LEFT, '>': RIGHT}
LOOT = {'H': PULL, 'S': BOMB, 'A': ANCHOR, 'X': SWAP,
        'N': FAN, 'D': DYE, 'K': PATCH, 'G': GLUE, 'L': LAMP}

ON_GOAL = set('.+*!')
ON_RED_GOAL = set('R&%')
PLAIN_BOX = set('$*%bPT')
RED_BOX = set('r&!')
ON_ICE = set('~ba')
PLAYER = set('@+a')

TILES = (set('# -_oOtpP|E12MFfB') | set(WIND) | set(LOOT) | ON_GOAL
         | ON_RED_GOAL | PLAIN_BOX | RED_BOX | ON_ICE | PLAYER)


class LevelError(Exception):
    pass


# ------------------------------------------------------ solution notation

_ACTION_PREFIX = {'pull': 'p', 'bomb': 'b', 'swap': 's',
                  'fan': 'f', 'dye': 'd', 'patch': 'k', 'glue': 'g'}
_PREFIX_ACTION = dict((v, k) for k, v in _ACTION_PREFIX.items())


def format_solution(actions):
    """Actions to text, e.g. ``RRUpLa e(UUL)D`` without the spaces."""
    out = []
    for a in actions:
        if a[0] == 'move':
            out.append(DIR_NAMES[a[1]])
        elif a[0] == 'anchor':
            out.append('a')
        elif a[0] == 'lamp':
            out.append('l')
        elif a[0] == 'echo':
            out.append('e(%s)' % ''.join(DIR_NAMES[d] for d in a[1]))
        else:
            out.append(_ACTION_PREFIX[a[0]] + DIR_NAMES[a[1]])
    return ''.join(out)


def parse_solution(text):
    out = []
    text = ''.join(text.split())
    i = 0
    try:
        while i < len(text):
            ch = text[i]
            if ch in DIR_FROM_NAME:
                out.append(('move', DIR_FROM_NAME[ch]))
            elif ch == 'a':
                out.append(('anchor',))
            elif ch == 'l':
                out.append(('lamp',))
            elif ch == 'e':
                end = text.index(')', i)
                out.append(('echo', tuple(DIR_FROM_NAME[c]
                                          for c in text[i + 2:end])))
                i = end
            else:
                i += 1
                out.append((_PREFIX_ACTION[ch], DIR_FROM_NAME[text[i]]))
            i += 1
    except (KeyError, IndexError, ValueError):
        raise LevelError('bad solution text: %r' % text)
    return tuple(out)


# ----------------------------------------------------------------- header

def _parse_items(val):
    items = list(NO_ITEMS)
    for part in val.replace(' ', '').split(','):
        k, eq, v = part.partition('=')
        if not eq:
            continue
        if k not in ITEM_KEYS:
            raise LevelError('unknown item %r' % k)
        items[ITEM_KEYS.index(k)] = int(v)
    return tuple(items)


def _parse_header(lines):
    meta = {'name': '', 'name_en': '', 'chapter': 0, 'index': 0, 'par': 0,
            'items': NO_ITEMS, 'echo': 0, 'tip': '', 'solution': (),
            'rating': 0, 'dark': 0}
    for raw in lines:
        key, colon, val = raw.strip()[1:].partition(':')
        if not colon:
            continue
        key = key.strip().lower()
        val = val.strip()
        try:
            if key == 'level':
                a, _, b = val.partition('-')
                meta['chapter'], meta['index'] = int(a), int(b)
            elif key in ('name', 'name_en', 'tip'):
                meta[key] = val
            elif key in ('par', 'echo', 'rating', 'dark'):
                meta[key] = int(val)
            elif key == 'items':
                meta['items'] = _parse_items(val)
            elif key == 'solution':
                meta['solution'] = parse_solution(val)
        except ValueError:
            raise LevelError('bad header line: %r' % raw)
    return meta


# ------------------------------------------------------------------- body

def _outside(cells, width, height):
    """Blank cells connected to the border: everything beyond the walls."""
    seen = set()
    queue = [i for i in range(width * height)
             if i % width in (0, width - 1)
             or i // width in (0, height - 1)]
    while queue:
        i = queue.pop()
        if i in seen or cells[i] != ' ':
            continue
        seen.add(i)
        x, y = i % width, i // width
        if x > 0:
            queue.append(i - 1)
        if x < width - 1:
            queue.append(i + 1)
        if y > 0:
            queue.append(i - width)
        if y < height - 1:
            queue.append(i + width)
    return seen


def parse_level(text):
    """Parse one level block into a Board with its initial State."""
    raw_lines = text.rstrip('\n').split('\n')
    header = [l for l in raw_lines if l.lstrip().startswith(';')]
    grid = [l.rstrip() for l in raw_lines if not l.lstrip().startswith(';')]
    while grid and not grid[0].strip():
        grid.pop(0)
    while grid and not grid[-1].strip():
        grid.pop()
    if not grid:
        raise LevelError('empty level body')

    meta = _parse_header(header)

    # surround with a blank ring: rows can never wrap, and the ring is where
    # the flood fill for "outside" starts
    inner_w = max(len(l) for l in grid)
    width = inner_w + 2
    height = len(grid) + 2
    cells = [' '] * (width * height)
    for gy, line in enumerate(grid):
        for gx, ch in enumerate(line):
            if ch not in TILES:
                raise LevelError('unknown tile %r' % ch)
            cells[(gy + 1) * width + gx + 1] = ch

    void = _outside(cells, width, height)
    solid = set(i for i, ch in enumerate(cells) if ch == '#')

    def where(chars):
        return [i for i, ch in enumerate(cells)
                if ch in chars and i not in void]

    players = where(PLAYER)
    if len(players) != 1:
        raise LevelError('level needs exactly one player, has %d'
                         % len(players))
    twins = where('M')
    if len(twins) > 1:
        raise LevelError('level has more than one mirror twin')

    mouths_a, mouths_b = where('1'), where('2')
    if len(mouths_a) != len(mouths_b):
        raise LevelError('unpaired portal mouth')
    portals = {}
    for a, b in zip(mouths_a, mouths_b):
        portals[a] = b
        portals[b] = a

    board = Board(width, height)
    board.void = frozenset(void)
    board.walls = frozenset(solid | void)
    around = (-width - 1, -width, -width + 1, -1, 1,
              width - 1, width, width + 1)
    board.frame = frozenset(w for w in solid
                            if any(w + d in void for d in around))
    board.floor_cells = frozenset(range(width * height)) - board.walls
    # an unclosed outline leaks: the flood would have eaten the floor and
    # left walkable cells right next to the outside
    for i in board.floor_cells:
        if any(i + d in void for d in board.deltas):
            raise LevelError('outline is not closed near column %d, row %d'
                             % (i % width, i // width))

    red_goals = where(ON_RED_GOAL)
    board.goals = frozenset(where(ON_GOAL) + red_goals)
    board.red_goals = frozenset(red_goals)
    board.pits = frozenset(where('o'))
    board.deep = frozenset(where('O'))
    board.ice = frozenset(where(ON_ICE))
    board.thin = frozenset(where('tT'))
    board.wind = dict((i, WIND[cells[i]]) for i in where(WIND))
    board.plates = frozenset(where('pP'))
    board.doors = frozenset(where('|'))
    board.echo_pads = frozenset(where('E'))
    board.portals = portals
    board.flaps = dict([(i, 0) for i in where('F')] +
                       [(i, 1) for i in where('f')])
    board.buttons = frozenset(where('B'))
    board.loot = dict((i, LOOT[cells[i]]) for i in where(LOOT))
    board.name = meta['name']
    board.name_en = meta['name_en']
    board.chapter = meta['chapter']
    board.index = meta['index']
    board.par = meta['par']
    board.rating = meta['rating']
    board.items0 = meta['items']
    board.echo_limit = meta['echo']
    board.dark = meta['dark']
    board.tip = meta['tip']
    board.solution = meta['solution']

    red = where(RED_BOX)
    plain = where(PLAIN_BOX)
    dyes = meta['items'][DYE] + sum(1 for v in board.loot.values() if v == DYE)
    short = (max(0, len(red_goals) - len(red)) +
             max(0, len(board.goals) - len(red_goals) - len(plain)))
    if len(red) + len(plain) < len(board.goals):
        raise LevelError('fewer boxes than goals')
    if short > dyes:
        raise LevelError('not enough boxes of the right colour')

    board.start_state = make_state(
        players[0], plain + red, red, board.pits, board.deep, board.thin,
        meta['items'], board.loot, twins[0] if twins else -1)
    return board


# ------------------------------------------------------------- collections

def split_collection(text):
    """Split a file into level blocks, one per ``; level:`` header or
    dashed separator line."""
    blocks = []
    current = []

    def flush():
        if any(l.strip() and not l.lstrip().startswith(';')
               for l in current):
            blocks.append('\n'.join(current))
            del current[:]

    for line in text.split('\n'):
        stripped = line.strip()
        if stripped.startswith('---'):
            flush()
            continue
        if stripped.lower().startswith('; level:'):
            flush()
        current.append(line)
    flush()
    return blocks


def parse_collection(text):
    """Parse every level in a file.

    A malformed level raises.  Skipping it quietly would ship a library that
    is one level short with nobody the wiser.
    """
    out = []
    for n, block in enumerate(split_collection(text), 1):
        try:
            out.append(parse_level(block))
        except LevelError as exc:
            raise LevelError('level block %d: %s' % (n, exc))
    return out


def load_file(path):
    f = open(path, 'r', encoding='utf-8')
    try:
        return parse_collection(f.read())
    finally:
        f.close()


def render_ascii(board, st):
    """Debug helper: state back to text, in the same alphabet."""
    wind = dict((v, k) for k, v in WIND.items())
    loot = dict((v, k) for k, v in LOOT.items())
    rows = []
    for y in range(board.height):
        row = []
        for x in range(board.width):
            i = y * board.width + x
            goal = i in board.goals
            red_goal = i in board.red_goals
            if i in board.void:
                ch = ' '
            elif i in board.walls and i not in st.blasted:
                ch = '#'
            elif i == st.player:
                ch = '+' if goal else '@'
            elif i == st.twin:
                ch = 'M'
            elif i == st.echo:
                ch = 'e'
            elif i in st.red:
                ch = '&' if red_goal else ('!' if goal else 'r')
            elif i in st.boxes:
                ch = '%' if red_goal else ('*' if goal else '$')
            elif i in st.pits:
                ch = 'O' if i in board.deep and i not in st.half else 'o'
            elif goal:
                ch = 'R' if red_goal else '.'
            elif i in board.doors:
                ch = '/' if board.is_open_door(st) else '|'
            elif i in board.plates:
                ch = 'p'
            elif i in board.echo_pads:
                ch = 'E'
            elif i in board.flaps:
                ch = 'F' if board.is_raised(i, st) else 'f'
            elif i in board.buttons:
                ch = 'B'
            elif i in board.portals:
                ch = '1' if board.portals[i] > i else '2'
            elif i in board.wind:
                ch = wind[board.wind[i]]
            elif i in st.loot:
                ch = loot[board.loot[i]]
            elif i in board.ice:
                ch = '~'
            elif i in st.thin:
                ch = 't'
            else:
                ch = ' '
            row.append(ch)
        rows.append(''.join(row).rstrip())
    return '\n'.join(rows)


def fingerprint(board):
    """Short name of the puzzle itself: the same wherever it is filed and
    however its outer wall is drawn, different as soon as anything that
    matters changes.  Scores are kept under it."""
    st = board.start_state
    at = [board.xy(i) for i in board.floor_cells]
    x0, y0 = min(x for x, _ in at), min(y for _, y in at)

    def spot(i):
        if i < 0:
            return None
        x, y = board.xy(i)
        return x - x0, y - y0

    def spots(cells):
        return sorted(spot(i) for i in cells)

    def pairs(table, value=lambda v: v):
        return sorted((spot(i), value(v)) for i, v in table.items())

    parts = [spots(board.floor_cells), spots(board.goals),
             spots(board.red_goals), spots(board.pits), spots(board.deep),
             spots(board.ice), spots(board.thin), pairs(board.wind),
             spots(board.plates), spots(board.doors),
             pairs(board.portals, spot), pairs(board.flaps),
             spots(board.buttons), pairs(board.loot), spot(st.player),
             spots(st.boxes), spots(st.red), spot(st.twin),
             [(ITEM_KEYS[k], n) for k, n in enumerate(board.items0) if n]]
    if board.items0[BOMB] or BOMB in board.loot.values():
        parts.append(('cut', spots(board.walls - board.void - board.frame)))
    if board.echo_limit and board.echo_pads:
        parts.append(('echo', board.echo_limit, spots(board.echo_pads)))
    if board.dark:
        parts.append(('dark', board.dark))
    return hashlib.sha1(repr(parts).encode('ascii')).hexdigest()[:12]
