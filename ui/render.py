# -*- coding: utf-8 -*-
"""
The stage: a level as a layered paper cut-out standing on the table.

What is static (paper rims, floor, walls) is composed once per level into a
base sheet plus one strip per wall row.  Everything that stands up is then
painted row by row from back to front, so people and boxes pass correctly
behind and in front of walls without any 3D machinery.

Motion comes from the rule engine's own trace (see core/rules.py): the
renderer is told which cells a piece crossed and never guesses.  Animation
only ever trails the game state.  Input is never blocked on it -- a new turn
simply starts from wherever the pieces are on screen at that moment.
"""

import math
import random

import pygame

from ..core.board import DIRS, UP, DOWN, LEFT, RIGHT, ITEM_KEYS
from ..core.sight import LAMP_REACH, lit_cells
from . import sprites as S
from . import theme
from .paper import (Canvas, blob, blurred, bordered, clamp, ease, ease_out, glow,
                    mix, pop, shade, silhouette, textured, CREAM)

STEP_MS = 118          # one step; walkers hop it
SLIDE_MS = 52          # each further cell of a glide
WARP_MS = 170
FALL_MS = 210
UNDO_MS = 90
BUMP_MS = 170

INTRO_RIM = 90         # stagger between the paper rims unfolding
INTRO_ROW = 45
INTRO_MS = 760

BODIES = ('player', 'twin', 'echo')
NIGHT = (22, 18, 40)


def ready(surf):
    """Match the screen format, which makes every later blit faster."""
    return surf.convert_alpha() if pygame.display.get_surface() else surf


class Actor(object):
    """A standing piece and the motion it is still finishing."""

    def __init__(self, kind, x, y, red=False):
        self.kind = kind
        self.red = red
        self.x, self.y = float(x), float(y)
        self.z = 0.0
        self.path = []                # [(how, x, y, duration)]
        self.t = 0.0
        self.sx0, self.sy0 = self.x, self.y
        self.facing = DOWN
        self.turn = 1.0               # 0..1 while flipping over
        self.foot = 1
        self.scale = 1.0
        self.squash = 0.0             # decays; positive = squat
        self.tilt = 0.0
        self.lean = None              # (dx, dy, t) after bumping
        self.born = 0.0               # pop-in countdown
        self.lit = False
        self.lit_t = 0.0
        self.gone = False

    def go(self, path):
        self.path = path
        self.t = 0.0
        self.sx0, self.sy0 = self.x, self.y
        self.scale = 1.0
        self.z = 0.0

    def face(self, d):
        if d != self.facing:
            if (d in (LEFT, RIGHT)) or (self.facing in (LEFT, RIGHT)):
                self.turn = 0.0
            self.facing = d

    def total(self):
        return sum(p[3] for p in self.path) - self.t

    def tick(self, dt):
        self.squash *= 0.80 ** (dt / 16.0)
        self.tilt *= 0.84 ** (dt / 16.0)
        self.turn = min(1.0, self.turn + dt / 120.0)
        if self.born > 0:
            self.born = max(0.0, self.born - dt)
        if self.lit:
            self.lit_t += dt
        if self.lean:
            dx, dy, t = self.lean
            self.lean = (dx, dy, t + dt) if t + dt < BUMP_MS else None
        self.t += dt
        while self.path and self.t >= self.path[0][3]:
            how, x, y, dur = self.path.pop(0)
            self.t -= dur
            self.x, self.y = x, y
            self.sx0, self.sy0 = x, y
            self.z = 0.0
            self.scale = 1.0
            if how == 'hop':
                self.squash = 0.13
            elif how == 'slide' and not self.path and self.kind == 'box':
                self.squash = 0.07
            elif how == 'fall':
                self.gone = True
        if not self.path:
            self.t = 0.0
            return
        how, x, y, dur = self.path[0]
        u = clamp(self.t / float(dur))
        if how == 'warp':
            self.scale = 1 - ease(u * 2) if u < .5 else ease(u * 2 - 1)
            if u >= .5:
                self.x, self.y = x, y
            return
        if how == 'fall':
            v = ease(clamp(u * 1.8))
            self.x = self.sx0 + (x - self.sx0) * v
            self.y = self.sy0 + (y - self.sy0) * v
            self.scale = 1.0 - .45 * ease(clamp(u * 1.8 - .8))
            self.z = -.32 * ease(clamp(u * 1.8 - .8))
            return
        v = ease(u) if how != 'glide' else u
        self.x = self.sx0 + (x - self.sx0) * v
        self.y = self.sy0 + (y - self.sy0) * v
        if how == 'hop':
            self.z = .20 * math.sin(math.pi * u)


class Scrap(object):
    """One flying bit of paper."""

    __slots__ = ('x', 'y', 'vx', 'vy', 'spin', 'a', 'life', 'age', 'col',
                 'size', 'fall')

    def __init__(self, x, y, vx, vy, col, size, life, fall):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.col, self.size, self.life, self.fall = col, size, life, fall
        self.a = random.random() * 6.28
        self.spin = random.uniform(-9, 9)
        self.age = 0.0


class Renderer(object):

    def __init__(self, surface):
        self.surface = surface
        self.enabled = True
        self.clock = 0.0
        self.board = None
        self.theme = theme.MENU
        self.tile = 48
        self.ch = S.cell_h(48)
        self.wh = 16
        self.ox = self.oy = 0
        self.rect = None
        self.base = None
        self.still = None
        self.strips = {}
        self.rims = []
        self.blasted = frozenset()
        self.boxes = {}
        self.bodies = {}
        self.falling = []
        self.scraps = []
        self.hold = {}                # cell -> [sprite, remaining ms]
        self.later = []               # [remaining ms, function]
        self.floats = []              # icons rising after a pickup
        self.door_t = self.door_want = 0.0
        self.flap_t = self.flap_want = 0.0    # 0: the F set stands, 1: f
        self.gusts = []               # [cells, dx, dy, age]: the fan
        self.known = set()            # cells seen so far (night levels)
        self.shade_of = []            # how dark every cell is on screen
        self.veil = None              # [levels it was made for, sheet]
        self.veil_t = 0.0
        self.shape = None
        self.intro = INTRO_MS
        self.cheer = None

    # ------------------------------------------------------------ layout

    def fit(self, board, rect):
        """Choose the tile size and compose the static sheets if needed."""
        key = (rect.x, rect.y, rect.w, rect.h)
        if self.board is board and self.rect == key:
            return
        self.board = board
        self.rect = key
        self.rims = []
        self.theme = theme.of(board.chapter)
        cols, rows = board.width - 2, board.height - 2
        self.tile = int(max(26, min(86, rect.w / (cols + 1.1),
                                    rect.h / (rows * S.SQUASH + 1.5))))
        self.ch = S.cell_h(self.tile)
        self.wh = int(self.tile * .27)
        self.ox = rect.x + (rect.w - self.tile * board.width) // 2
        self.oy = (rect.y + (rect.h - self.ch * board.height) // 2
                   + int(self.tile * .25))
        self._compose(frozenset())

    def cell_rect(self, x, y):
        return pygame.Rect(self.ox + x * self.tile, self.oy + y * self.ch,
                           self.tile, self.ch)

    def cell_at(self, pos):
        """Board index under a mouse position, or None."""
        if self.board is None:
            return None
        x = (pos[0] - self.ox) // self.tile
        y = (pos[1] - self.oy) // self.ch
        if 0 <= x < self.board.width and 0 <= y < self.board.height:
            return int(y * self.board.width + x)
        return None

    # ------------------------------------------------------ static sheets

    def _compose(self, blasted):
        b, t, ch, th = self.board, self.tile, self.ch, self.theme
        self.blasted = blasted
        m = int(t * .9)
        self.margin = m
        size = (b.width * t + 2 * m, b.height * ch + 2 * m)

        def rects(cells, grow=0.0):
            return [(m + (i % b.width) * t - grow,
                     m + (i // b.width) * ch - grow * S.SQUASH,
                     t + 2 * grow, ch + 2 * grow * S.SQUASH) for i in cells]

        solid = (b.walls - b.void) - blasted
        body = solid | b.floor_cells | blasted

        # -- rims: three sheets, widest at the bottom --------------------
        if not self.rims or self.rims[0][0] is not b:
            self.rims = []
            lift = max(2, int(t * .055))
            for k, grow in enumerate((.50, .33, .16)):
                col = th.rims[k]
                sheet = blob(size, rects(body, t * grow), col, t * .30)
                stack = pygame.Surface(size, pygame.SRCALPHA)
                stack.fill(tuple(col) + (0,))
                sh = blurred(silhouette(sheet, (30, 16, 30), 96),
                             max(3, t // 9))
                stack.blit(sh, (int(t * .05), int(t * (.20 if k == 0
                                                       else .09))))
                edge = silhouette(sheet, shade(col, -.24))
                for d in range(lift):
                    stack.blit(edge, (0, lift - d))
                stack.blit(textured(sheet), (0, 0))
                self.rims.append((b, ready(stack), -k * lift))
            self.rim_lift = 2 * lift

        # -- floor -------------------------------------------------------
        up = self.rim_lift
        base = pygame.Surface(size, pygame.SRCALPHA)
        base.fill(tuple(shade(th.floor[1], -.2)) + (0,))
        base.blit(blob(size, rects(body), shade(th.floor[1], -.2), t * .16),
                  (0, 0))
        for i in sorted(b.floor_cells | blasted):
            x, y = b.xy(i)
            if i in b.ice:
                img = S.ice(t, (x * 7 + y * 13) % 5 if (x * 7 + y * 13) % 5
                            < 3 else 0)
            else:
                img = S.tile(t, th.floor[(x + y) % 2])
            base.blit(img, (m + x * t, m + y * ch))
        cast = blob(size, rects(solid), (52, 30, 44), t * .16, ss=1)
        cast = blurred(silhouette(cast, (52, 30, 44), 92), max(3, t // 10))
        base.blit(cast, (int(t * .10), int(t * .15)))
        self.base = ready(base)
        self.still = self.shape = None

        # -- walls, one strip per row ------------------------------------
        top = blob(size, rects(solid), th.wall, t * .20)
        inner = blurred(silhouette(top, (255, 255, 255)), max(4, int(t * .24)))
        inner = pygame.mask.from_surface(inner, 214)
        light = shade(th.wall, .13)
        inlay = inner.to_surface(setcolor=light + (255,),
                                 unsetcolor=light + (0,))
        inlay = pygame.transform.smoothscale(
            pygame.transform.smoothscale(inlay, (size[0] * 2, size[1] * 2)),
            size)
        sides = [silhouette(top, shade(th.side, v)) for v in (-.22, 0, .12)]
        top.blit(silhouette(inlay, shade(th.wall, -.22), 120), (1, 2))
        top.blit(inlay, (0, 0))
        textured(top)
        rng = random.Random(b.chapter * 100 + b.index)
        for i in sorted(solid):
            if rng.random() < .42:
                x, y = b.xy(i)
                img = S_motif(t, shade(th.wall, -.17), rng.randrange(3))
                top.blit(img, (m + x * t, m + y * ch))
        self.strips = {}
        wh = self.wh
        for y in sorted(set(i // b.width for i in solid)):
            area = pygame.Rect(0, m + y * ch, size[0], ch)
            strip = pygame.Surface((size[0], ch + wh), pygame.SRCALPHA)
            strip.fill(tuple(th.side) + (0,))
            sheet_h = max(3, wh // 4)
            for k in range(wh):
                tone = 0 if k % sheet_h == 0 else (2 if k % sheet_h ==
                                                   sheet_h - 1 else 1)
                strip.blit(sides[tone], (0, wh - k), area)
            strip.blit(top, (0, 0), area)
            self.strips[y] = ready(strip)

    def _press(self):
        """Flatten rims and floor into one sheet, cropped to its ink."""
        w, h = self.base.get_size()
        out = pygame.Surface((w, h + self.rim_lift * 2), pygame.SRCALPHA)
        for _, sheet, dy in self.rims:
            sheet.set_alpha(255)
            out.blit(sheet, (0, dy + self.rim_lift))
        self.base.set_alpha(255)
        out.blit(self.base, (0, 0))
        area = out.get_bounding_rect()
        return ready(out.subsurface(area).copy()), area

    # ------------------------------------------------------------- state

    def reset(self, board, st, rect, intro=True):
        """Put every piece on its starting cell.  The stage itself is kept
        if it is already standing, so restarting a level is instant.  What
        has been seen of a night level stays known, too."""
        if self.board is not board:
            self.known = set()
        self.fit(board, rect)
        if st.blasted != self.blasted:
            self._compose(st.blasted)
        self.boxes = {}
        self.bodies = {}
        for i in st.boxes:
            self._add_box(st, i)
        for name in BODIES:
            i = getattr(st, name)
            if i >= 0:
                self.bodies[name] = Actor(name, *board.xy(i))
        self.falling = []
        self.scraps = []
        self.hold = {}
        self.later = []
        self.floats = []
        self.gusts = []
        self.cheer = None
        self.shade_of = []
        self.flap_t = self.flap_want = float(st.flip)
        self.door_t = self.door_want = \
            1.0 if board.is_open_door(st) else 0.0
        self.intro = 0.0 if intro and self.enabled else INTRO_MS

    def _add_box(self, st, i):
        a = Actor('box', *self.board.xy(i), red=i in st.red)
        a.lit = self._home(st, i)
        a.lit_t = 9999.0
        self.boxes[i] = a
        return a

    def _home(self, st, i):
        b = self.board
        return i in b.goals and (i in b.red_goals) == (i in st.red)

    # --------------------------------------------------------- animation

    def _route(self, actor, path):
        """Engine trace to screen segments."""
        b = self.board
        walker = actor.kind != 'box'
        out = []
        for n, (cell, how) in enumerate(path):
            x, y = b.xy(cell)
            if how == 'warp':
                out.append(('warp', x, y, WARP_MS))
            elif how == 'fall':
                out.append(('fall', x, y, FALL_MS))
            elif n == 0:
                out.append(('hop' if walker else 'slide', x, y, STEP_MS))
            else:
                out.append(('glide', x, y, SLIDE_MS))
        return out

    def begin(self, board, old, new, trace=None, action=None):
        """Animate from one state to the next.

        With a trace the pieces follow it.  Without one (undo, items) they
        take the short way.
        """
        if not self.enabled:
            self._snap(new)
            return
        longest = 0.0
        moved = set()
        falls = {}
        aside = {}                    # a glued box steps where its mate is
        for who, start, path in trace or ():
            if who == 'box':
                a = aside.pop(start, None) or self.boxes.pop(start, None)
                if a is None:
                    continue
                route = self._route(a, path)
                a.go(route)
                if path[-1][1] == 'fall':
                    self.falling.append(a)
                    falls[path[-1][0]] = a.total()
                else:
                    end = path[-1][0]
                    if end in self.boxes:
                        aside[end] = self.boxes[end]
                    self.boxes[end] = a
                self._dust(start, path)
            else:
                a = self.bodies.get(who)
                if a is None:
                    continue
                x0, y0 = board.xy(start)
                x1, y1 = board.xy(path[0][0])
                for d, (dx, dy) in enumerate(((0, -1), (0, 1), (-1, 0),
                                              (1, 0))):
                    if (x1 - x0, y1 - y0) == (dx, dy):
                        a.face(d)
                a.foot = -a.foot
                a.go(self._route(a, path))
                moved.add(who)
            longest = max(longest, a.total())

        if action is not None and len(action) > 1 \
                and action[0] in ITEM_KEYS:
            self.bodies['player'].face(action[1])
        jump = action is not None and action[0] in ('anchor', 'swap')
        if action is not None and action[0] == 'dye':
            self._recolour(old, new)
        self._shift_pairs(old, new)
        self._reconcile(new, moved, jump)
        if action is not None and action[0] == 'glue':
            for cell in {c for p in new.glue for c in p} - \
                    {c for p in old.glue for c in p}:
                self.boxes[cell].squash = .16
                self._puff(cell, S.HONEY, 7, .8)()
        for cell in new.lamps - old.lamps:
            self._puff(cell, theme.GOLD, 16, 1.2)()
        if action is not None and action[0] == 'fan':
            self._gust(board, old, action[1])
        elif action is not None and action[0] == 'patch':
            cell = old.player + board.deltas[action[1]]
            self._hold(cell, old, 150)
            self._after(150, self._puff(cell, (150, 196, 186), 12))

        for cell, a in self.boxes.items():
            home = self._home(new, cell)
            if home and not a.lit:
                self._after(a.total(), self._light(a, cell))
            elif not home and a.lit:
                a.lit = False

        # tiles change when the piece that changed them gets there
        if new.flip != old.flip:
            for cell in board.buttons:
                if cell == new.player or cell in new.boxes \
                        or cell in (new.twin, new.echo):
                    self._after(longest, self._puff(cell, S.COBALT, 8))
        for cell in (old.pits - new.pits) | (new.half - old.half):
            if cell in falls:
                self._hold(cell, old, falls[cell])
                self._after(falls[cell], self._puff(cell, theme.TEAL, 9))
        for cell in new.pits - old.pits:
            self._hold(cell, old, STEP_MS * .55)
            self._after(STEP_MS * .55,
                        self._puff(cell, (250, 220, 150), 12))
        for cell in new.blasted - old.blasted:
            self._after(60, self._puff(cell, self.theme.wall, 20, 1.5))
        if new.blasted != self.blasted:
            self._compose(new.blasted)
        for cell in old.loot - new.loot:
            if trace is not None:
                x, y = board.xy(cell)
                name = ITEM_KEYS[board.loot[cell]]
                self.floats.append([name, x, y, 0.0])

    def _recolour(self, old, new):
        """The dyed box changes colour where it stands."""
        for cell in old.red ^ new.red:
            a = self.boxes.get(cell)
            if a is not None:
                a.red = cell in new.red
                a.squash = .2
                a.lit = False
                self._puff(cell, theme.RED if a.red else theme.TEAL, 16)()

    def _gust(self, board, st, d):
        """Strokes of wind from the player to the box they blew at."""
        cells, pos = [], st.player
        while True:
            pos += board.deltas[d]
            cells.append(board.xy(pos))
            if pos in st.boxes or pos in board.walls:
                break
        dx, dy = ((0, -1), (0, 1), (-1, 0), (1, 0))[d]
        self.gusts.append([cells, dx, dy, 0.0])

    def _shift_pairs(self, old, new):
        """A glued pair that moved without a trace (thread, undo) keeps its
        halves in order instead of swapping them."""
        was = [p for p in old.glue if p not in new.glue]
        now = [p for p in new.glue if p not in old.glue]
        if old.boxes == new.boxes:
            return
        for p, q in zip(was, now):
            if q[1] - q[0] != p[1] - p[0] or not all(
                    c in self.boxes for c in p) or all(
                    c in self.boxes for c in q):
                continue
            pair = [self.boxes.pop(c) for c in p]
            for a, c in zip(pair, q):
                self.boxes[c] = a
                a.go([('slide',) + tuple(self.board.xy(c)) + (UNDO_MS,)])

    def _reconcile(self, new, moved, jump):
        """Bring every piece the trace did not mention to where the state
        says it is."""
        b = self.board
        lost = [i for i in self.boxes if i not in new.boxes]
        fresh = [i for i in new.boxes if i not in self.boxes]
        for i in lost:
            a = self.boxes[i]
            same = [j for j in fresh if (j in new.red) == a.red]
            if not same:
                del self.boxes[i]
                continue
            j = min(same, key=lambda c: abs(b.xy(c)[0] - b.xy(i)[0])
                    + abs(b.xy(c)[1] - b.xy(i)[1]))
            fresh.remove(j)
            self.boxes[j] = self.boxes.pop(i)
            x, y = b.xy(j)
            a.go([('warp', x, y, WARP_MS) if jump
                  else ('slide', x, y, UNDO_MS)])
        for i in fresh:
            self._add_box(new, i).born = 160.0
        for i, a in self.boxes.items():        # colours after a double swap
            a.red = i in new.red
        for name in BODIES:
            i = getattr(new, name)
            if i < 0:
                self.bodies.pop(name, None)
                continue
            x, y = b.xy(i)
            a = self.bodies.get(name)
            if a is None:
                a = self.bodies[name] = Actor(name, x, y)
                a.born = 260.0
            elif name not in moved:
                end = a.path[-1][1:3] if a.path else (a.x, a.y)
                if end != (x, y):
                    a.go([('warp', x, y, WARP_MS) if jump
                          else ('slide', x, y, UNDO_MS)])

    def _snap(self, new):
        """No animation: rebuild the pieces in place."""
        facing = dict((k, a.facing) for k, a in self.bodies.items())
        self.boxes = {}
        for i in new.boxes:
            self._add_box(new, i)
        self.bodies = {}
        for name in BODIES:
            i = getattr(new, name)
            if i >= 0:
                self.bodies[name] = Actor(name, *self.board.xy(i))
                self.bodies[name].facing = facing.get(name, DOWN)
        self.hold = {}
        self.falling = []
        if new.blasted != self.blasted:
            self._compose(new.blasted)

    def bump(self, direction=None):
        """The player walked into something."""
        a = self.bodies.get('player')
        if a is None or not self.enabled:
            return
        if direction is None:
            a.tilt = 9
            return
        a.face(direction)
        dx, dy = ((0, -1), (0, 1), (-1, 0), (1, 0))[direction]
        a.lean = (dx, dy, 0.0)

    def celebrate(self):
        if self.enabled:
            self.cheer = 0.0

    def _after(self, ms, fn):
        self.later.append([ms, fn])

    def _hold(self, cell, old, ms):
        self.hold[cell] = [self._ground(cell, old), ms]

    def _light(self, actor, cell):
        def run():
            if self.boxes.get(cell) is actor and not actor.lit:
                actor.lit = True
                actor.lit_t = 0.0
                actor.squash = .16
                self._puff(cell, theme.GOLD, 10, 1.0)()
        return run

    def _puff(self, cell, color, n, power=1.0):
        def run():
            r = self.cell_rect(*self.board.xy(cell))
            t = self.tile
            for _ in range(n):
                a = random.random() * 2 * math.pi
                v = t * random.uniform(.8, 2.6) * power
                self.scraps.append(Scrap(
                    r.centerx, r.centery, math.cos(a) * v,
                    math.sin(a) * v * .7 - t * 2.2 * power,
                    shade(color, random.uniform(-.2, .4)),
                    t * random.uniform(.05, .11),
                    random.uniform(420, 800), t * 9))
        return run

    def _dust(self, start, path):
        r = self.cell_rect(*self.board.xy(start))
        t = self.tile
        for _ in range(3):
            self.scraps.append(Scrap(
                r.centerx + random.uniform(-.3, .3) * t, r.bottom - t * .12,
                random.uniform(-1, 1) * t, random.uniform(-1.6, -.5) * t,
                shade(self.theme.floor[1], -.12), t * .05,
                random.uniform(240, 420), t * 6))

    def confetti(self, n=70):
        sw, _ = self.surface.get_size()
        cols = (theme.RED, theme.GOLD, theme.TEAL, (246, 150, 150),
                (120, 180, 110), (250, 244, 230))
        for _ in range(n):
            self.scraps.append(Scrap(
                random.uniform(0, sw), random.uniform(-260, -10),
                random.uniform(-40, 40), random.uniform(120, 260),
                random.choice(cols), random.uniform(5, 9),
                random.uniform(2600, 4200), 26))

    def tick(self, dt):
        self.clock += dt
        self.door_t += (self.door_want - self.door_t) * (1 - .78 **
                                                         (dt / 16.0))
        self.flap_t += (self.flap_want - self.flap_t) * (1 - .74 **
                                                         (dt / 16.0))
        for g in self.gusts:
            g[3] += dt
        self.gusts = [g for g in self.gusts if g[3] < 420]
        if self.intro < INTRO_MS:
            self.intro += dt
        for a in self.boxes.values():
            a.tick(dt)
        for a in self.bodies.values():
            a.tick(dt)
        for a in self.falling:
            a.tick(dt)
        self.falling = [a for a in self.falling if not a.gone]
        for cell in list(self.hold):
            self.hold[cell][1] -= dt
            if self.hold[cell][1] <= 0:
                del self.hold[cell]
        due = []
        for item in self.later:
            item[0] -= dt
            if item[0] <= 0:
                due.append(item)
        if due:
            self.later = [i for i in self.later if i[0] > 0]
            for item in due:
                item[1]()
        s = dt / 1000.0
        for p in self.scraps:
            p.age += dt
            p.vy += p.fall * s
            p.x += p.vx * s
            p.y += p.vy * s
            p.a += p.spin * s
        self.scraps = [p for p in self.scraps if p.age < p.life]
        for f in self.floats:
            f[3] += dt
        self.floats = [f for f in self.floats if f[3] < 700]
        if self.cheer is not None:
            self.cheer += dt

    def busy(self):
        """Is any piece still on its way?"""
        if any(a.path for a in self.boxes.values()):
            return True
        return bool(self.falling) or any(
            a.path for a in self.bodies.values())

    def settle(self):
        """Finish all motion at once (tests, screenshots)."""
        self.intro = INTRO_MS
        for _ in range(200):
            self.tick(16)
            if not self.busy() and not self.later:
                break

    # -------------------------------------------------------------- tiles

    def _ground(self, i, st):
        """Sprite of a cell whose floor can change, or None."""
        b, t = self.board, self.tile
        if i in st.pits:
            deep = i in b.deep
            return S.pit(t, deep, i in st.half,
                         torn=i in b.thin)
        if i in st.thin:
            return S.tissue(t)
        if i in b.pits or i in b.deep or i in b.thin:
            return S.patch(t)
        return None

    def _floor_things(self, st):
        b, t, surf = self.board, self.tile, self.surface
        for i in b.pits | b.deep | b.thin:
            r = self.cell_rect(*b.xy(i))
            img = self.hold[i][0] if i in self.hold else self._ground(i, st)
            surf.blit(img, r)
        phase = int(self.clock / 70) % 8
        for i, d in b.wind.items():
            surf.blit(S.wind_tile(t, d, phase), self.cell_rect(*b.xy(i)))
        for i in b.plates:
            down = (i in st.boxes or i == st.player or i == st.echo
                    or i == st.twin)
            surf.blit(S.plate(t, down), self.cell_rect(*b.xy(i)))
        for i in b.flaps:
            surf.blit(S.flap(t, 0), self.cell_rect(*b.xy(i)))
        for i in b.buttons:
            down = i in st.boxes or i in (st.player, st.echo, st.twin)
            surf.blit(S.button(t, down), self.cell_rect(*b.xy(i)))
        frame = int(self.clock / 45) % S.SPIN_FRAMES
        order = sorted(min(i, o) for i, o in b.portals.items())
        pair = dict((i, k) for k, i in enumerate(sorted(set(order))))
        for i, o in b.portals.items():
            surf.blit(S.portal(t, pair[min(i, o)], frame),
                      self.cell_rect(*b.xy(i)))
        for i in b.echo_pads:
            r = self.cell_rect(*b.xy(i))
            surf.blit(S.pad(t), r)
            if st.echo < 0:
                img = S.ripple(t, int(self.clock / 110) % 12)
                surf.blit(img, img.get_rect(center=r.center))
        for i in b.goals:
            r = self.cell_rect(*b.xy(i))
            red = i in b.red_goals
            a = self.boxes.get(i)
            if a is not None and a.lit:
                k = pop(a.lit_t / 420.0)
                img = S.bloom(t, red)
                if k < .98 or a.lit_t < 420:
                    img = pygame.transform.smoothscale(
                        img, (max(1, int(img.get_width() * k)),
                              max(1, int(img.get_height() * k))))
                surf.blit(img, img.get_rect(center=r.center))
            else:
                surf.blit(S.goal(t, red), r)

    # ------------------------------------------------------------- pieces

    def _screen(self, x, y):
        """Centre of the floor under a piece at fractional cell (x, y)."""
        return (self.ox + (x + .5) * self.tile, self.oy + (y + .5) * self.ch)

    def _place(self, img, cx, foot, sx=1.0, sy=1.0, tilt=0.0):
        """Blit a standing sprite by its bottom centre."""
        if abs(sx - 1) > .012 or abs(sy - 1) > .012:
            img = pygame.transform.smoothscale(
                img, (max(1, int(img.get_width() * sx)),
                      max(1, int(img.get_height() * sy))))
        if abs(tilt) > .6:
            img = pygame.transform.rotozoom(img, tilt, 1.0)
        self.surface.blit(img, img.get_rect(midbottom=(int(cx), int(foot))))

    def _soft_shadow(self, cx, cy, w, alpha=70):
        key = int(w)
        img = _oval_shadow(key, alpha)
        self.surface.blit(img, img.get_rect(center=(int(cx + self.tile * .05),
                                                    int(cy))))

    def _draw_box(self, a):
        t = self.tile
        cx, cy = self._screen(a.x, a.y)
        k = a.scale * (pop(1 - a.born / 160.0) if a.born else 1.0)
        if k < .04:
            return
        hop = 0.0
        if self.cheer is not None:
            u = (self.cheer - (a.x + a.y) * 45) / 420.0
            if 0 < u < 1:
                hop = math.sin(math.pi * u) * .42
        # set back a little, so a wall in front hides less of it
        foot = cy + self.ch * .40 - (a.z + hop) * t
        if a.lit and a.z >= 0:
            pulse = .92 + .08 * math.sin(self.clock / 420.0 + a.x)
            g = glow(int(t * 1.05), (255, 196, 92), 130)
            r = g.get_rect(center=(int(cx), int(foot - t * .45)))
            g.set_alpha(int(255 * pulse * min(1, a.lit_t / 300.0)))
            self.surface.blit(g, r)
        img = S.box(t, a.red, a.lit)
        self._place(img, cx, foot, k * (1 + a.squash * .7),
                    k * (1 - a.squash), a.tilt)
        if not a.path and not a.lit:
            i = self.board.idx(int(round(a.x)), int(round(a.y)))
            if i in self.board.goals:          # wrong colour: say what the
                tag = _covered(int(t * .5),    # box is hiding
                               i in self.board.red_goals)
                self.surface.blit(tag, tag.get_rect(
                    center=(int(cx + t * .30), int(foot - t * .80))))

    def _draw_body(self, a, st):
        t = self.tile
        cx, cy = self._screen(a.x, a.y)
        k = a.scale * (pop(1 - a.born / 260.0) if a.born else 1.0)
        if k < .04:
            return
        view = {UP: 'back', DOWN: 'front'}.get(a.facing, 'side')
        eyes = 'open'
        if (self.clock + len(a.kind) * 700) % 3600 < 130:
            eyes = 'shut'
        step = a.foot if a.path else 0
        z = a.z
        lift = 0.0
        if self.cheer is not None:
            lift = abs(math.sin(self.cheer / 170.0)) * .22
            view, eyes = 'front', 'shut'
            step = 1 if int(self.cheer / 170) % 2 else -1
        img = S.person(t, a.kind, view, eyes, step)
        if view == 'side' and a.facing == LEFT:
            img = pygame.transform.flip(img, True, False)
        breathe = .016 * math.sin(self.clock / 330.0) if not a.path else 0.0
        turn = .25 + .75 * math.sin(a.turn * math.pi / 2)
        tilt = a.tilt
        if a.path and a.path[0][0] == 'hop':
            tilt += {LEFT: 5, RIGHT: -5}.get(a.facing, 0)
        elif a.path and a.path[0][0] == 'glide':
            tilt += {LEFT: -9, RIGHT: 9}.get(a.facing, 0)
        if a.lean:
            dx, dy, lt = a.lean
            u = math.sin(math.pi * lt / BUMP_MS)
            cx += dx * u * t * .13
            cy += dy * u * t * .10
            tilt -= dx * u * 9
        if a.kind == 'echo':                   # a fresh echo peeks out from
            p = self.bodies.get('player')      # behind whoever made it
            if p is not None and abs(p.x - a.x) + abs(p.y - a.y) < .3:
                cx -= t * .24
        foot = cy + self.ch * .30 - (z + lift) * t
        self._place(img, cx, foot, k * turn * (1 + a.squash * .7),
                    k * (1 - a.squash + breathe), tilt)

    def _draw_strap(self, a, b):
        """Glue between two boxes, drawn over the nearer one."""
        t = self.tile
        k = min(a.scale, b.scale)
        if k < .9 or a.born or b.born:
            return
        x0, y0 = self._screen(a.x, a.y)
        x1, y1 = self._screen(b.x, b.y)
        hop = (a.z + b.z) * .5 * t
        if self.cheer is not None:
            return
        img = S.strap(t, abs(a.y - b.y) > .5)
        self.surface.blit(img, img.get_rect(center=(
            int((x0 + x1) / 2), int((y0 + y1) / 2 - t * .22 - hop))))

    # -------------------------------------------------------------- night

    def _hidden(self, a):
        """Is this piece somewhere nobody has looked yet?"""
        return self.board.idx(int(round(a.x)), int(round(a.y))) \
            not in self.known

    def _darken(self, lit, dt_cap=24.0):
        """Lay the night over the board: black where nobody has been, dusk
        over what is only remembered."""
        b, t = self.board, self.tile
        want = [0 if i in lit else 150 if i in self.known else 255
                for i in range(b.width * b.height)]
        if len(self.shade_of) != len(want):
            self.shade_of = [float(v) for v in want]
        passed, self.veil_t = self.clock - self.veil_t, self.clock
        k = 1 - .80 ** (min(120.0, max(0.0, passed)) / 16.0)
        if not self.enabled:
            k = 1.0
        for i, v in enumerate(want):
            d = v - self.shade_of[i]
            self.shade_of[i] = v if abs(d) < 3 else self.shade_of[i] + d * k
        now = tuple(int(v) for v in self.shade_of)
        if self.shape is None:
            sheet, area = self.still
            tall = pygame.Surface((area.w, area.h + self.wh), pygame.SRCALPHA)
            ink = silhouette(sheet, NIGHT)
            for up in range(0, self.wh + 1, max(1, self.wh // 6)):
                tall.blit(ink, (0, self.wh - up))
            tall.blit(ink, (0, 0))
            self.shape = ready(tall)
            self.veil = None
        # every other frame will do while the light is changing
        if self.veil is None or not self.enabled or (
                self.veil[0] != now and self.clock - self.veil[2] > 25):
            small = pygame.Surface((b.width * 2, b.height * 2),
                                   pygame.SRCALPHA)
            for i, v in enumerate(now):
                x, y = b.xy(i)
                small.fill((255, 255, 255, v), (x * 2, y * 2, 2, 2))
            # The edge of the light is soft, so it is worked out at eight dots
            # to a cell and blown up once; doing all of it at full size took
            # longer than a frame may.
            low = b.width * 8, b.height * 8
            soft = pygame.transform.smoothscale(pygame.transform.smoothscale(
                small, (b.width, b.height)), low)
            edge = _between(pygame.transform.smoothscale(small, low), soft)
            m, area = self.margin, self.still[1]
            veil = self.shape.copy()
            veil.blit(pygame.transform.smoothscale(
                edge, (b.width * t, b.height * self.ch)),
                (m - area.x, m - area.y + self.wh // 3),
                special_flags=pygame.BLEND_RGBA_MULT)
            self.veil = [now, veil, self.clock]
        m, area = self.margin, self.still[1]
        self.surface.blit(self.veil[1], (self.ox - m + area.x,
                                         self.oy - m + area.y - self.wh))

    def _candle(self, x, y, reach):
        """The warm middle of a light."""
        cx, cy = self._screen(x, y)
        flicker = 1 + .02 * math.sin(self.clock / 170.0 + x)
        g = glow(int(self.tile * (reach + .7) * flicker / 6) * 6,
                 (255, 190, 100), 74)
        self.surface.blit(g, g.get_rect(center=(int(cx), int(cy))))

    # --------------------------------------------------------------- main

    def draw(self, board, st, hint=(), dead_cells=(), aims=(), hover=None,
             trail=(), preview=(), lit=None):
        """``lit``: the cells in the light, None by day."""
        t, ch, surf = self.tile, self.ch, self.surface
        m = self.margin
        at = (self.ox - m, self.oy - m)
        intro = self.intro < INTRO_MS

        # -- paper rims and floor ----------------------------------------
        if intro:
            for k, (_, sheet, dy) in enumerate(self.rims):
                u = clamp((self.intro - k * INTRO_RIM) / 300.0)
                sheet.set_alpha(int(255 * min(1, u * 1.6)))
                surf.blit(sheet, (at[0], at[1] + dy + self.rim_lift
                                  + int((1 - pop(u)) * 60)))
            u = clamp((self.intro - 230) / 260.0)
            self.base.set_alpha(int(255 * u))
            surf.blit(self.base, (at[0], at[1] + int((1 - pop(u)) * 40)))
            if u < 1:
                return
        else:
            if self.still is None:
                self.still = self._press()
            surf.blit(self.still[0], (at[0] + self.still[1].x,
                                      at[1] + self.still[1].y))

        night = lit is not None
        if night:
            self.known |= lit
            preview = [p for p in preview if p[1] in self.known]
        self._floor_things(st)

        def seen(i):                   # what nobody saw must not stick out
            return not night or i in self.known

        for i in dead_cells:
            r = self.cell_rect(*board.xy(i))
            surf.blit(_wash(r.w, r.h, (208, 70, 70), 74), r)
        for n, i in enumerate(trail):
            r = self.cell_rect(*board.xy(i))
            pygame.draw.circle(surf, (58, 132, 146), r.center,
                               max(3, t // 11))
            pygame.draw.circle(surf, CREAM, r.center, max(1, t // 22))
        if hover is not None and hover in board.floor_cells \
                and not (night and hover not in self.known):
            r = self.cell_rect(*board.xy(hover))
            surf.blit(_frame(r.w, r.h, self.theme.accent, 120), r)
        beat = .5 + .5 * math.sin(self.clock / 160.0)

        def mark_hint():
            for i in hint:
                r = self.cell_rect(*board.xy(i)).inflate(int(beat * 6),
                                                         int(beat * 6))
                surf.blit(_frame(r.w, r.h, (238, 120, 40), 235), r)
        mark_hint()

        # -- pin, item pickups -------------------------------------------
        if st.anchor >= 0:
            cx, cy = self._screen(*board.xy(st.anchor))
            img = S.icon('anchor', int(t * .56))
            surf.blit(img, img.get_rect(midbottom=(int(cx + t * .24),
                                                   int(cy + ch * .1))))

        # -- shadows, under everything that stands -------------------------
        for a in self.boxes.values():
            if a.z >= 0 and a.scale > .3:
                cx, cy = self._screen(a.x, a.y)
                self._soft_shadow(cx + t * .05, cy + ch * .30, t * 1.02)
        for a in self.bodies.values():
            cx, cy = self._screen(a.x, a.y)
            self._soft_shadow(cx, cy + ch * .34, t * (.66 - a.z * .5))

        # -- standing pieces, back to front --------------------------------
        queue = []
        for y, strip in self.strips.items():
            u = 1.0
            if intro:
                u = clamp((self.intro - 380 - (y - 1) * INTRO_ROW * .6)
                          / 230.0)
            if u > 0:
                queue.append((y - .02, 0, self._strip_painter(strip, y, u,
                                                              at[0])))
        self.door_want = 1.0 if board.is_open_door(st) else 0.0
        for i in filter(seen, board.doors):
            x, y = board.xy(i)
            ajar = 1.0 if (i in st.boxes or i in (st.player, st.twin,
                                                  st.echo)) else self.door_t
            queue.append((y + .02, 1, self._door_painter(x, y, ajar)))
        self.flap_want = float(st.flip)
        for i, side in board.flaps.items():
            up = self.flap_t if side else 1 - self.flap_t
            k = int(round(clamp(up) * 6))
            if k and seen(i) and not (i in st.boxes or i in (st.player, st.twin,
                                                 st.echo)):
                x, y = board.xy(i)
                queue.append((y + .02, 1, self._flap_painter(x, y, k)))
        spin = int(self.clock / 16) % S.SPIN_FRAMES
        for i in board.wind:
            if i in st.boxes or not seen(i):
                continue
            x, y = board.xy(i)
            queue.append((y - .01, 1, self._wheel_painter(x, y, spin)))
        for i in st.lamps:
            x, y = board.xy(i)
            queue.append((y - .08, 1, self._lamp_painter(x, y)))
        for i in st.loot:
            if i not in st.boxes and seen(i):
                x, y = board.xy(i)
                queue.append((y, 1, self._loot_painter(i, x, y)))
        if not intro or self.intro > 560:
            for a in self.boxes.values():
                if night and self._hidden(a):
                    continue
                queue.append((a.y + (.05 if a.path else 0), 2,
                              lambda a=a: self._draw_box(a)))
            for p, q in st.glue:
                if p in self.boxes and q in self.boxes:
                    a, b = self.boxes[p], self.boxes[q]
                    if night and self._hidden(a) and self._hidden(b):
                        continue
                    queue.append((max(a.y, b.y) + .055, 2, lambda a=a, b=b:
                                  self._draw_strap(a, b)))
            for a in self.falling:
                queue.append((a.y - .4, 0, lambda a=a: self._draw_box(a)))
            for name in ('echo', 'twin', 'player'):
                a = self.bodies.get(name)
                if a is not None:
                    queue.append((a.y + .10, 3,
                                  lambda a=a: self._draw_body(a, st)))
        queue.sort(key=lambda q: (q[0], q[1]))
        for q in queue:
            q[2]()

        if night and not intro:
            self._darken(lit)
            for a in self.bodies.values():
                self._candle(a.x, a.y, board.dark)
            for i in st.lamps:
                self._candle(*board.xy(i) + (LAMP_REACH,))
            mark_hint()

        # -- aiming an item: what it would do, then where to aim ----------
        for src, dst in preview:
            x0, y0 = self._screen(*board.xy(src))
            x1, y1 = self._screen(*board.xy(dst))
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) / (t * .30)))
            for q in range(1, n):
                u = (q + (self.clock / 260.0) % 1.0) / n
                pygame.draw.circle(surf, CREAM, (int(x0 + (x1 - x0) * u),
                                                 int(y0 + (y1 - y0) * u)),
                                   max(3, t // 14))
            r = self.cell_rect(*board.xy(dst))
            surf.blit(_frame(r.w, r.h, (238, 120, 40), 200), r)
        for d, i in aims:
            r = self.cell_rect(*board.xy(i))
            img = _aim(t, d)
            k = 1 + .10 * beat
            img = pygame.transform.smoothscale(
                img, (int(img.get_width() * k), int(img.get_height() * k)))
            surf.blit(img, img.get_rect(center=r.center))
        for g in self.gusts:
            self._draw_gust(g)
        for name, x, y, age in self.floats:
            cx, cy = self._screen(x, y)
            img = S.icon(name, int(t * .6)).copy()
            img.set_alpha(int(255 * (1 - clamp((age - 350) / 350.0))))
            surf.blit(img, img.get_rect(center=(int(cx), int(
                cy - t * (.7 + .8 * ease_out(age / 700.0))))))
        self.draw_scraps()

    def draw_scraps(self):
        for p in self.scraps:
            k = p.size * (1 - clamp((p.age / p.life - .7) / .3))
            if k < .6:
                continue
            ca, sa = math.cos(p.a) * k, math.sin(p.a) * k
            f = .45 + .55 * abs(math.sin(p.a * 1.7))
            pts = [(p.x + ca, p.y + sa), (p.x - sa * f, p.y + ca * f),
                   (p.x - ca, p.y - sa), (p.x + sa * f, p.y - ca * f)]
            pygame.draw.polygon(self.surface, p.col, pts)

    def _strip_painter(self, strip, y, u, x0):
        def run():
            drop = int((1 - pop(u)) * self.tile * .9)
            strip.set_alpha(int(255 * min(1, u * 2)) if u < 1 else 255)
            self.surface.blit(strip, (x0, self.oy + y * self.ch - self.wh
                                      - drop))
        return run

    def _door_painter(self, x, y, ajar):
        def run():
            cx, cy = self._screen(x, y)
            img = S.door(self.tile, int(round(ajar * 6)))
            self.surface.blit(img, img.get_rect(
                midbottom=(int(cx), int(cy + self.ch * .42))))
        return run

    def _flap_painter(self, x, y, k):
        def run():
            cx, cy = self._screen(x, y)
            img = S.flap(self.tile, k)
            self.surface.blit(img, img.get_rect(
                midbottom=(int(cx), int(cy + self.ch * .44))))
        return run

    def _draw_gust(self, g):
        cells, dx, dy, age = g
        t = self.tile
        x0, y0 = self._screen(*cells[0])
        span = len(cells) * (t if dx else self.ch)
        for k, off in enumerate((-.22, .02, .24)):
            u = clamp((age - k * 50) / 300.0)
            if not 0 < u < 1:
                continue
            a, b = span * ease_out(u) - t * .5, 0
            tail = max(-t * .5, a - t * .8)
            wide = off * (self.ch if dx else t)
            pts = []
            for q in range(7):
                along = tail + (a - tail) * q / 6.0
                sway = wide + math.sin(q * 1.1 + k) * t * .05
                pts.append((x0 + dx * along + (0 if dx else sway),
                            y0 + dy * along + (sway if dx else 0)
                            - t * .25))
            pygame.draw.lines(self.surface, CREAM, False, pts,
                              max(2, t // 16))

    def _lamp_painter(self, x, y):
        def run():
            cx, cy = self._screen(x, y)
            img = S.lamp_post(self.tile)
            self.surface.blit(img, img.get_rect(
                midbottom=(int(cx + self.tile * .30),
                           int(cy + self.ch * .24))))
        return run

    def _wheel_painter(self, x, y, frame):
        def run():
            cx, cy = self._screen(x, y)
            img = S.pinwheel(self.tile * .60, frame)
            self.surface.blit(img, img.get_rect(center=(int(cx), int(cy))))
        return run

    def _loot_painter(self, i, x, y):
        def run():
            cx, cy = self._screen(x, y)
            t = self.tile
            bob = math.sin(self.clock / 300.0 + x) * t * .05
            g = glow(int(t * .55), (255, 214, 110), 110)
            self.surface.blit(g, g.get_rect(center=(int(cx),
                                                    int(cy - t * .12))))
            self._soft_shadow(cx, cy + self.ch * .25, t * .4)
            name = ITEM_KEYS[self.board.loot[i]]
            img = S.icon(name, int(t * .66))
            self.surface.blit(img, img.get_rect(
                center=(int(cx), int(cy - t * .16 + bob))))
        return run

    # -------------------------------------------------------------- codex

    def draw_sample(self, rect, kind):
        """One cell of the given kind, made of the SAME sprites the board
        uses, so the legend cannot drift out of step with the game."""
        t = min(rect.w, rect.h)
        th = theme.MENU
        ch = S.cell_h(t)
        cell = pygame.Rect(rect.x, rect.y + (rect.h - ch), t, ch)
        surf = self.surface
        frame = int(self.clock / 45) % S.SPIN_FRAMES
        ground = {'ice': lambda: S.ice(t, 2), 'pit': lambda: S.pit(t),
                  'deep': lambda: S.pit(t, True), 'thin': lambda: S.tissue(t),
                  'deep_half': lambda: S.pit(t, True, True),
                  'torn': lambda: S.pit(t, torn=True),
                  'patched': lambda: S.patch(t),
                  'flap_flat': lambda: S.flap(t, 0),
                  'button': lambda: S.button(t),
                  'wind': lambda: S.wind_tile(t, RIGHT,
                                              int(self.clock / 70) % 8)}
        surf.blit(S.tile(t, th.floor[0]), cell)
        if kind in ground:
            surf.blit(ground[kind](), cell)
        foot = (cell.centerx, cell.bottom - int(t * .02))
        flat = {'goal': lambda: S.goal(t), 'red_goal': lambda: S.goal(t, True),
                'plate': lambda: S.plate(t), 'pad': lambda: S.pad(t),
                'plate_on': lambda: S.plate(t, True),
                'portal': lambda: S.portal(t, 0, frame)}
        up = {'box': lambda: S.box(t), 'red': lambda: S.box(t, True),
              'box_done': lambda: S.box(t, False, True),
              'player': lambda: S.person(t), 'door': lambda: S.door(t),
              'twin': lambda: S.person(t, 'twin'),
              'door_open': lambda: S.door(t, 6), 'flap': lambda: S.flap(t, 6),
              'echo': lambda: S.person(t, 'echo')}
        if kind == 'floor':
            return
        if kind in flat:
            surf.blit(flat[kind](), cell)
        elif kind == 'wind':
            img = S.pinwheel(t * .6, int(self.clock / 16) % S.SPIN_FRAMES)
            surf.blit(img, img.get_rect(center=cell.center))
        elif kind == 'wall':
            wh = int(t * .3)
            pygame.draw.rect(surf, th.side, cell, border_radius=t // 7)
            pygame.draw.rect(surf, th.wall, cell.move(0, -wh),
                             border_radius=t // 7)
            pygame.draw.rect(surf, shade(th.wall, .13),
                             cell.move(0, -wh).inflate(-t // 4, -t // 4),
                             border_radius=t // 9)
        elif kind in up:
            if kind == 'box_done':
                img = S.bloom(t)
                surf.blit(img, img.get_rect(center=cell.center))
            img = up[kind]()
            surf.blit(img, img.get_rect(midbottom=foot))
        elif kind in ITEM_KEYS:
            img = S.icon(kind, int(t * .74))
            surf.blit(img, img.get_rect(center=(cell.centerx,
                                                cell.centery - int(t * .1))))


# ------------------------------------------------------- small shared stamps

def _between(a, b):
    """Average of two sheets, alpha included."""
    for s in (a, b):
        s.fill((128, 128, 128, 128), special_flags=pygame.BLEND_RGBA_MULT)
    a.blit(b, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
    return a


@S.cached
def _covered(s, red):
    """Badge on a box that sits on a goal of the other colour."""
    c = Canvas(s, s, base=CREAM)
    c.circle(theme.RED if red else theme.TEAL, s / 2.0, s / 2.0, s * .48)
    c.circle(CREAM, s / 2.0, s / 2.0, s * .41)
    out = c.done()
    img = pygame.transform.smoothscale(S.goal(s * 2, red), (
        int(s * .74), int(s * .74 * S.SQUASH)))
    out.blit(img, img.get_rect(center=(s // 2, s // 2)))
    return out


@S.cached
def S_motif(t, color, kind):
    """Little cut-out on top of a wall block."""
    c = Canvas(t, t, base=color)
    m = t / 2.0
    if kind == 0:
        for k in range(4):
            c.petal(color, m, m, math.pi / 4 + k * math.pi / 2, t * .17,
                    t * .11)
    elif kind == 1:
        for dx in (-.13, 0, .13):
            c.circle(color, m + dx * t, m, t * .035)
    else:
        c.arc(color, m, m + t * .05, t * .12, math.pi, 2 * math.pi, t * .035)
        c.arc(color, m, m + t * .05, t * .05, math.pi, 2 * math.pi, t * .03)
    return S.squashed(c.done())


@S.cached
def _oval_shadow(w, alpha):
    h = max(4, int(w * .42))
    c = Canvas(w, h, ss=2, base=(40, 20, 36))
    for k in range(6):
        u = 1 - k / 6.0
        c.ellipse((40, 20, 36, int(alpha * (1 - u * u * .92))),
                  w / 2.0, h / 2.0, w * .5 * u, h * .5 * u)
    return c.done()


@S.cached
def _wash(w, h, color, alpha):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    s.fill(tuple(color) + (alpha,))
    return s


@S.cached
def _frame(w, h, color, alpha):
    c = Canvas(w, h, ss=2, base=color)
    c.rect(tuple(color) + (alpha,), 1, 1, w - 2, h - 2, w * .16,
           max(2, w * .06))
    return c.done()


@S.cached
def _aim(t, d):
    """Big arrow shown on cells an armed item can be used toward."""
    s = int(t * .8)
    c = Canvas(s, s, base=CREAM)
    m = s / 2.0
    a = (-math.pi / 2, math.pi / 2, math.pi, 0)[d]
    ca, sa = math.cos(a), math.sin(a)
    pts = [(.40, 0), (.02, -.34), (.02, -.13), (-.34, -.13), (-.34, .13),
           (.02, .13), (.02, .34)]
    c.poly((238, 120, 40), [(m + (x * ca - y * sa) * s,
                             m + (x * sa + y * ca) * s) for x, y in pts])
    return bordered(c.done(), max(1, s * .04))


# --------------------------------------------------------------- thumbnails

def _night_cover(out, board, mid, t):
    lit = lit_cells(board, board.start_state)
    small = pygame.Surface((board.width, board.height), pygame.SRCALPHA)
    for i in range(board.width * board.height):
        small.set_at(board.xy(i), (255, 255, 255, 0 if i in lit else 250))
    x0, y0 = mid(0)
    veil = silhouette(out, NIGHT)
    big = pygame.Surface(out.get_size(), pygame.SRCALPHA)
    big.fill((255, 255, 255, 250))
    size = (int(board.width * t), int(board.height * t))
    at = (int(x0 - t / 2), int(y0 - t / 2))
    big.fill((255, 255, 255, 0), pygame.Rect(at, size))
    big.blit(pygame.transform.smoothscale(small, size), at)
    veil.blit(big, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    out.blit(veil, (0, 0))


_thumbs = {}


def thumbnail(board, w, h, dim=False):
    """The level's silhouette as a small paper cut-out."""
    key = (board.chapter, board.index, w, h, dim)
    if key in _thumbs:
        return _thumbs[key]
    th = theme.of(board.chapter)
    cols, rows = board.width - 2, board.height - 2
    t = min((w - 26) / float(cols), (h - 26) / float(rows))
    ox = (w - t * board.width) / 2.0
    oy = (h - t * board.height) / 2.0

    def rects(cells, grow=0.0):
        return [(ox + (i % board.width) * t - grow,
                 oy + (i // board.width) * t - grow, t + 2 * grow,
                 t + 2 * grow) for i in cells]

    solid = board.walls - board.void
    wall, floor = th.wall, th.floor[0]
    rim = th.rims[2]
    if dim:
        wall, floor, rim = (mix(c, (150, 140, 140), .6)
                            for c in (wall, floor, rim))
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    body = solid | board.floor_cells
    sheet = blob((w, h), rects(body, 3), rim, t * .4, 3)
    out.fill(tuple(rim) + (0,))
    out.blit(blurred(silhouette(sheet, (30, 16, 30), 110), 3), (2, 4))
    out.blit(sheet, (0, 0))
    out.blit(blob((w, h), rects(solid), wall, t * .3, 3), (0, 0))
    out.blit(blob((w, h), rects(board.floor_cells), floor, t * .2, 3), (0, 0))
    if not dim:
        c = Canvas(w, h, base=floor)
        st = board.start_state

        def mid(i):
            x, y = board.xy(i)
            return ox + (x + .5) * t, oy + (y + .5) * t

        spots = [(board.ice, (170, 214, 234)), (st.pits, (84, 60, 72)),
                 (board.thin, (250, 220, 140)),
                 (board.wind, (130, 200, 140)), (board.plates, (232, 170, 90)),
                 (board.doors, (186, 52, 54)),
                 (board.portals, theme.PORTALS[0]),
                 (board.echo_pads, (58, 132, 146)),
                 ([i for i, v in board.flaps.items() if v == st.flip],
                  S.COBALT),
                 ([i for i, v in board.flaps.items() if v != st.flip],
                  (190, 208, 240))]
        for cells, col in spots:
            for i in cells:
                x, y = mid(i)
                c.rect(col, x - t * .42, y - t * .42, t * .84, t * .84,
                       t * .2)
        for i in board.buttons:
            c.circle(S.COBALT, mid(i)[0], mid(i)[1], t * .30)
        for i in board.loot:
            c.poly(theme.AMBER, S.star_points(mid(i)[0], mid(i)[1], t * .36,
                                              .5, 4))
        for i in board.goals:
            col = theme.RED if i in board.red_goals else theme.TEAL
            c.circle(col, mid(i)[0], mid(i)[1], t * .24, max(1, t * .12))
        for i in st.boxes:
            col = theme.RED if i in st.red else theme.TEAL
            x, y = mid(i)
            c.rect(col, x - t * .34, y - t * .34, t * .68, t * .68, t * .14)
        for i, col in ((st.player, theme.AMBER), (st.twin, theme.INDIGO)):
            if i >= 0:
                c.circle(col, mid(i)[0], mid(i)[1], t * .34)
        out.blit(c.done(), (0, 0))
        if board.dark:                     # no peeking: only what the start
            _night_cover(out, board, mid, t)   # shows
    _thumbs[key] = out
    return out
