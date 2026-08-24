# -*- coding: utf-8 -*-
"""
Extended XSB parser.

Base XSB (compatible with the huge public Sokoban corpus):
    #  wall        @  player      +  player on goal
    .  goal        $  box         *  box on goal
       floor

FANGCUN extensions:
    o  shallow pit (one box fills it)
    O  deep pit    (two boxes)
    ~  ice
    p  pressure plate
    |  door
    E  echo pad
    1  portal mouth A      2  portal mouth B
    b  box standing on ice
    a  player standing on ice

Header comments carry metadata:
    ; level: 3-5
    ; name: Ice Waltz
    ; par: 47
    ; items: pull=1,bomb=0,anchor=2
    ; echo: 12
"""

from ..core.board import Board, make_state


class LevelError(Exception):
    pass


def _parse_header(lines):
    meta = {'name': '', 'chapter': 0, 'index': 0, 'par': 0,
            'items': (0, 0, 0), 'echo': 0}
    for raw in lines:
        body = raw[1:].strip()
        if ':' not in body:
            continue
        key, _, val = body.partition(':')
        key = key.strip().lower()
        val = val.strip()
        if key == 'level':
            if '-' in val:
                a, _, b = val.partition('-')
                try:
                    meta['chapter'] = int(a)
                    meta['index'] = int(b)
                except ValueError:
                    pass
        elif key == 'name':
            meta['name'] = val
        elif key == 'par':
            try:
                meta['par'] = int(val)
            except ValueError:
                pass
        elif key == 'echo':
            try:
                meta['echo'] = int(val)
            except ValueError:
                pass
        elif key == 'items':
            pull = bomb = anchor = 0
            for part in val.replace(' ', '').split(','):
                if not part or '=' not in part:
                    continue
                k, _, v = part.partition('=')
                try:
                    n = int(v)
                except ValueError:
                    continue
                if k == 'pull':
                    pull = n
                elif k == 'bomb':
                    bomb = n
                elif k == 'anchor':
                    anchor = n
            meta['items'] = (pull, bomb, anchor)
    return meta


def parse_level(text):
    """Parse one level block into a Board with its initial State."""
    raw_lines = text.rstrip('\n').split('\n')
    header = [l for l in raw_lines if l.lstrip().startswith(';')]
    grid = [l for l in raw_lines if not l.lstrip().startswith(';')]
    while grid and not grid[0].strip():
        grid.pop(0)
    while grid and not grid[-1].strip():
        grid.pop()
    if not grid:
        raise LevelError('empty level body')

    meta = _parse_header(header)

    # pad to a rectangle, then wrap in a wall ring so +-1 never wraps rows
    inner_w = max(len(l) for l in grid)
    grid = [l.ljust(inner_w) for l in grid]
    width = inner_w + 2
    height = len(grid) + 2

    board = Board(width, height)
    walls = set()
    goals = set()
    pits = set()
    deep = set()
    ice = set()
    plates = set()
    doors = set()
    pads = set()
    portal_a = []
    portal_b = []
    boxes = set()
    player = -1
    floors = set()

    for x in range(width):
        walls.add(x)
        walls.add((height - 1) * width + x)
    for y in range(height):
        walls.add(y * width)
        walls.add(y * width + width - 1)

    for gy, line in enumerate(grid):
        for gx, ch in enumerate(line):
            idx = (gy + 1) * width + (gx + 1)
            if ch == '#':
                walls.add(idx)
                continue
            floors.add(idx)
            if ch == '@':
                player = idx
            elif ch == '+':
                player = idx
                goals.add(idx)
            elif ch == '$':
                boxes.add(idx)
            elif ch == '*':
                boxes.add(idx)
                goals.add(idx)
            elif ch == '.':
                goals.add(idx)
            elif ch == 'o':
                pits.add(idx)
            elif ch == 'O':
                deep.add(idx)
                pits.add(idx)
            elif ch == '~':
                ice.add(idx)
            elif ch == 'b':
                boxes.add(idx)
                ice.add(idx)
            elif ch == 'a':
                player = idx
                ice.add(idx)
            elif ch == 'p':
                plates.add(idx)
            elif ch == '|':
                doors.add(idx)
            elif ch == 'E':
                pads.add(idx)
            elif ch == '1':
                portal_a.append(idx)
            elif ch == '2':
                portal_b.append(idx)

    if player < 0:
        raise LevelError('level has no player')

    portals = {}
    for a, b in zip(portal_a, portal_b):
        portals[a] = b
        portals[b] = a

    board.walls = frozenset(walls)
    board.goals = frozenset(goals)
    board.pits = frozenset(pits - deep)
    board.deep = frozenset(deep)
    board.ice = frozenset(ice)
    board.plates = frozenset(plates)
    board.doors = frozenset(doors)
    board.echo_pads = frozenset(pads)
    board.portals = portals
    board.floor_cells = frozenset(floors)
    board.name = meta['name']
    board.chapter = meta['chapter']
    board.index = meta['index']
    board.par = meta['par']
    board.items0 = meta['items']
    board.echo_limit = meta['echo']

    n_goals = len(goals)
    n_boxes = len(boxes)
    # a box may legitimately end up parked on a pressure plate instead of a
    # goal, so plates count toward the capacity for surplus boxes
    capacity = len(board.pits) + 2 * len(board.deep) + len(board.plates)
    if n_boxes < n_goals:
        raise LevelError('fewer boxes (%d) than goals (%d)' % (n_boxes, n_goals))
    if n_boxes > n_goals + capacity:
        raise LevelError('boxes exceed goals plus pit capacity')

    board.start_state = make_state(player, boxes, board.pits, board.deep,
                                   meta['items'], meta['echo'])
    return board


def parse_collection(text):
    """Split a file into level blocks.  Blocks are separated by a line
    containing only dashes, or by a new '; level:' header."""
    blocks = []
    current = []
    for line in text.split('\n'):
        stripped = line.strip()
        if stripped.startswith('---'):
            if current:
                blocks.append('\n'.join(current))
                current = []
            continue
        if stripped.lower().startswith('; level:') and current:
            joined = '\n'.join(current)
            if any(c in joined for c in '#@'):
                blocks.append(joined)
                current = []
        current.append(line)
    if current:
        joined = '\n'.join(current)
        if joined.strip():
            blocks.append(joined)

    out = []
    for b in blocks:
        if not b.strip():
            continue
        try:
            out.append(parse_level(b))
        except LevelError:
            continue
    return out


def load_file(path):
    f = open(path, 'r', encoding='utf-8')
    try:
        return parse_collection(f.read())
    finally:
        f.close()


def render_ascii(board, st):
    """Debug helper: state back to text."""
    rows = []
    for y in range(board.height):
        row = []
        for x in range(board.width):
            i = y * board.width + x
            if i in board.walls and i not in st.blasted:
                row.append('#')
            elif i == st.player:
                row.append('+' if i in board.goals else '@')
            elif i == st.echo:
                row.append('e')
            elif i in st.boxes:
                row.append('*' if i in board.goals else '$')
            elif i in st.pits:
                row.append('O' if i in board.deep else 'o')
            elif i in board.goals:
                row.append('.')
            elif i in board.doors:
                row.append('|' if not board.is_open_door(st) else '/')
            elif i in board.plates:
                row.append('p')
            elif i in board.echo_pads:
                row.append('E')
            elif i in board.portals:
                row.append('1')
            elif i in board.ice:
                row.append('~')
            else:
                row.append(' ')
        rows.append(''.join(row))
    return '\n'.join(rows)
