# -*- coding: utf-8 -*-
"""
Board rendering.

Palette rule from the design doc: everything is low-saturation EXCEPT a box
sitting on its goal, which is warm orange.  That single exception is what
lets the player read their progress from across the room without counting
anything.

Animation timings are deliberate and small.  80ms per step is long enough
to see which box moved and short enough that nobody waits on it; a puzzle
game that makes you watch animations is a puzzle game you close.  Ice
slides run 40ms per cell so a long glide still reads as one motion.
"""

import math

import pygame

# ------------------------------------------------------------------ palette

BG          = (24, 24, 27)
WALL        = (58, 58, 64)
FLOOR       = (238, 238, 234)
GRID        = (226, 226, 221)
GOAL_RING   = (176, 176, 168)
BOX         = (186, 158, 118)
BOX_EDGE    = (150, 124, 88)
BOX_DONE    = (232, 138, 46)
BOX_DONE_ED = (196, 106, 26)
PLAYER      = (58, 106, 178)
PLAYER_EDGE = (38, 76, 132)
ECHO        = (58, 106, 178)
ICE         = (196, 226, 232)
ICE_LINE    = (168, 206, 216)
PIT         = (30, 30, 34)
PIT_HALF    = (72, 66, 58)
PLATE       = (206, 200, 186)
PLATE_ON    = (232, 190, 120)
DOOR        = (120, 96, 72)
PORTAL_A    = (128, 96, 190)
PORTAL_B    = (96, 150, 160)
PAD         = (168, 196, 168)
HINT        = (232, 138, 46)
DEAD_CELL   = (208, 92, 92)

TEXT        = (238, 238, 234)
TEXT_DIM    = (150, 150, 156)
PANEL       = (36, 36, 41)
PANEL_EDGE  = (64, 64, 70)

STEP_MS = 80
SLIDE_MS = 40


def ease(t):
    """Smooth in/out; keeps a single step from looking mechanical."""
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


def reserve(font, *variants):
    """Widest rendering among the given strings.

    Used everywhere a label can switch language: reserving on the Chinese
    string alone makes the English one overflow its box.
    """
    return max(font.size(v)[0] for v in variants)


class Motion(object):
    """One entity travelling from cell a to cell b."""

    __slots__ = ('kind', 'ax', 'ay', 'bx', 'by', 'dur', 'gone')

    def __init__(self, kind, a, b, cells, gone=False):
        self.kind = kind
        self.ax, self.ay = a
        self.bx, self.by = b
        self.gone = gone
        self.dur = STEP_MS if cells <= 1 else STEP_MS + SLIDE_MS * (cells - 1)

    def at(self, elapsed):
        t = ease(elapsed / float(self.dur)) if self.dur else 1.0
        return (self.ax + (self.bx - self.ax) * t,
                self.ay + (self.by - self.ay) * t)


class Renderer(object):

    def __init__(self, surface):
        self.surface = surface
        self.tile = 40
        self.ox = 0
        self.oy = 0
        self.motions = []
        self.anim_t = 0.0
        self.anim_len = 0.0
        self.shake = 0.0
        self.enabled = True

    # ------------------------------------------------------------ layout

    def fit(self, board, rect):
        inner_w = board.width
        inner_h = board.height
        self.tile = max(16, min(rect.width // inner_w, rect.height // inner_h))
        self.ox = rect.x + (rect.width - self.tile * inner_w) // 2
        self.oy = rect.y + (rect.height - self.tile * inner_h) // 2

    def cell_rect(self, x, y):
        return pygame.Rect(self.ox + x * self.tile, self.oy + y * self.tile,
                           self.tile, self.tile)

    def px(self, fx, fy):
        return (self.ox + fx * self.tile, self.oy + fy * self.tile)

    # --------------------------------------------------------- animation

    def begin(self, board, old, new):
        """Derive what visibly moved between two states."""
        self.motions = []
        self.anim_t = 0.0
        self.anim_len = 0.0
        if not self.enabled:
            return

        def xy(i):
            return board.xy(i)

        if old.player != new.player:
            a, b = xy(old.player), xy(new.player)
            cells = abs(a[0] - b[0]) + abs(a[1] - b[1])
            self.motions.append(Motion('player', a, b, max(1, cells)))

        gone = old.boxes - new.boxes
        added = new.boxes - old.boxes
        # pair each departed box with the nearest arrival
        pool = list(added)
        for g in gone:
            ga = xy(g)
            if pool:
                best = min(pool, key=lambda c: abs(xy(c)[0] - ga[0]) +
                           abs(xy(c)[1] - ga[1]))
                pool.remove(best)
                gb = xy(best)
                cells = abs(ga[0] - gb[0]) + abs(ga[1] - gb[1])
                self.motions.append(Motion('box', ga, gb, max(1, cells)))
            else:
                self.motions.append(Motion('box', ga, ga, 1, gone=True))

        if old.echo >= 0 and new.echo >= 0 and old.echo != new.echo:
            a, b = xy(old.echo), xy(new.echo)
            cells = abs(a[0] - b[0]) + abs(a[1] - b[1])
            self.motions.append(Motion('echo', a, b, max(1, cells)))

        if self.motions:
            self.anim_len = max(m.dur for m in self.motions)

    def bump(self):
        if self.enabled:
            self.shake = 90.0

    def tick(self, dt):
        if self.anim_len > 0:
            self.anim_t += dt
            if self.anim_t >= self.anim_len:
                self.anim_t = 0.0
                self.anim_len = 0.0
                self.motions = []
        if self.shake > 0:
            self.shake = max(0.0, self.shake - dt)

    def busy(self):
        return self.anim_len > 0

    def _moving(self, kind, cell):
        """Return the animated position for an entity, or None."""
        if self.anim_len <= 0:
            return None
        for m in self.motions:
            if m.kind != kind:
                continue
            if (m.bx, m.by) == cell and not m.gone:
                return m.at(self.anim_t)
        return None

    # ------------------------------------------------------------- tiles

    def _floor(self, r):
        pygame.draw.rect(self.surface, FLOOR, r)
        pygame.draw.rect(self.surface, GRID, r, 1)

    def _ice(self, r):
        pygame.draw.rect(self.surface, ICE, r)
        step = max(6, self.tile // 4)
        for k in range(-r.height, r.width, step):
            x1 = r.x + k
            pygame.draw.line(self.surface, ICE_LINE,
                             (max(r.x, x1), r.y + max(0, r.x - x1)),
                             (min(r.right, x1 + r.height),
                              r.y + min(r.height, r.right - x1)), 1)
        pygame.draw.rect(self.surface, GRID, r, 1)

    def _pit(self, r, half, deep=False):
        """Draw a pit.

        A shallow pit and an unfilled deep pit MUST look different: one
        costs a single box, the other costs two, and that difference
        decides whether the level is solvable at all.  Drawing them
        identically (as v1.0 did) hides information the player needs to
        plan with, which reads as unfairness rather than difficulty.

        shallow      plain dark well
        deep, empty  dark well with a second inner ring (= two boxes)
        deep, half   lighter fill, one box already swallowed
        """
        pygame.draw.rect(self.surface, FLOOR, r)
        pad = max(3, self.tile // 8)
        inset = r.inflate(-pad, -pad)
        rad = max(2, self.tile // 8)
        pygame.draw.rect(self.surface, PIT_HALF if half else PIT, inset,
                         border_radius=rad)
        if half:
            pygame.draw.rect(self.surface, PIT, inset, 2, border_radius=rad)
        elif deep:
            inner = inset.inflate(-pad * 2, -pad * 2)
            if inner.width > 2 and inner.height > 2:
                pygame.draw.rect(self.surface, PIT_HALF, inner, 2,
                                 border_radius=max(1, rad // 2))

    def _box(self, cx, cy, done):
        pad = max(3, self.tile // 9)
        r = pygame.Rect(cx + pad, cy + pad,
                        self.tile - 2 * pad, self.tile - 2 * pad)
        rad = max(3, self.tile // 7)
        if done:
            glow = r.inflate(pad, pad)
            s = pygame.Surface((glow.width, glow.height), pygame.SRCALPHA)
            pygame.draw.rect(s, (BOX_DONE[0], BOX_DONE[1], BOX_DONE[2], 60),
                             s.get_rect(), border_radius=rad + 3)
            self.surface.blit(s, glow.topleft)
        pygame.draw.rect(self.surface, BOX_DONE if done else BOX, r,
                         border_radius=rad)
        pygame.draw.rect(self.surface, BOX_DONE_ED if done else BOX_EDGE, r,
                         2, border_radius=rad)

    def _player(self, cx, cy, alpha=255):
        pad = max(4, self.tile // 6)
        r = pygame.Rect(cx + pad, cy + pad,
                        self.tile - 2 * pad, self.tile - 2 * pad)
        if alpha >= 255:
            pygame.draw.ellipse(self.surface, PLAYER, r)
            pygame.draw.ellipse(self.surface, PLAYER_EDGE, r, 2)
        else:
            s = pygame.Surface((r.width, r.height), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (ECHO[0], ECHO[1], ECHO[2], alpha),
                                s.get_rect())
            pygame.draw.ellipse(s, (PLAYER_EDGE[0], PLAYER_EDGE[1],
                                    PLAYER_EDGE[2], alpha), s.get_rect(), 2)
            self.surface.blit(s, r.topleft)

    # ------------------------------------------------------------ codex

    def draw_sample(self, rect, kind):
        """Render one cell of the given kind, using the SAME primitives the
        board uses.  The legend therefore cannot drift out of sync with the
        game -- a legend that lies is worse than no legend."""
        old_tile, old_ox, old_oy = self.tile, self.ox, self.oy
        self.tile = min(rect.width, rect.height)
        self.ox, self.oy = rect.x, rect.y
        r = pygame.Rect(rect.x, rect.y, self.tile, self.tile)

        if kind == 'wall':
            pygame.draw.rect(self.surface, WALL, r)
        elif kind == 'ice':
            self._ice(r)
        elif kind == 'pit':
            self._pit(r, False, False)
        elif kind == 'deep':
            self._pit(r, False, True)
        elif kind == 'deep_half':
            self._pit(r, True, True)
        else:
            self._floor(r)

        if kind == 'goal':
            pygame.draw.circle(self.surface, GOAL_RING, r.center,
                               max(3, self.tile // 7))
        elif kind == 'box':
            self._box(r.x, r.y, False)
        elif kind == 'box_done':
            pygame.draw.circle(self.surface, GOAL_RING, r.center,
                               max(3, self.tile // 7))
            self._box(r.x, r.y, True)
        elif kind == 'player':
            self._player(r.x, r.y)
        elif kind == 'echo':
            self._player(r.x, r.y, alpha=102)
        elif kind == 'plate':
            pygame.draw.rect(self.surface, PLATE,
                             r.inflate(-max(4, self.tile // 5),
                                       -max(4, self.tile // 5)),
                             border_radius=3)
        elif kind == 'plate_on':
            pygame.draw.rect(self.surface, PLATE_ON,
                             r.inflate(-max(4, self.tile // 5),
                                       -max(4, self.tile // 5)),
                             border_radius=3)
        elif kind == 'door':
            pygame.draw.rect(self.surface, DOOR,
                             r.inflate(-max(2, self.tile // 8), 0))
        elif kind == 'door_open':
            pygame.draw.rect(self.surface, DOOR, r, 2)
        elif kind == 'portal_a':
            pygame.draw.circle(self.surface, PORTAL_A, r.center,
                               self.tile // 3, 3)
        elif kind == 'portal_b':
            pygame.draw.circle(self.surface, PORTAL_B, r.center,
                               self.tile // 3, 3)
        elif kind == 'pad':
            pygame.draw.circle(self.surface, PAD, r.center, self.tile // 3, 2)
            pygame.draw.circle(self.surface, PAD, r.center, self.tile // 6, 1)

        self.tile, self.ox, self.oy = old_tile, old_ox, old_oy

    # -------------------------------------------------------------- main

    def draw(self, board, st, hint=None, dead_cells=None, show_dead=False):
        sx = 0
        if self.shake > 0:
            sx = int(2 * math.sin(self.shake * 0.7))
        base_ox = self.ox
        self.ox += sx

        W = board.width
        for y in range(board.height):
            for x in range(W):
                i = y * W + x
                r = self.cell_rect(x, y)
                if i in board.walls and i not in st.blasted:
                    pygame.draw.rect(self.surface, WALL, r)
                    continue
                if i in st.pits:
                    self._pit(r, i in st.half, i in board.deep)
                    continue
                if i in board.ice:
                    self._ice(r)
                else:
                    self._floor(r)

                if i in board.doors:
                    if board.is_open_door(st):
                        pygame.draw.rect(self.surface, DOOR, r, 2)
                    else:
                        pygame.draw.rect(self.surface, DOOR, r.inflate(
                            -max(2, self.tile // 8), 0))
                elif i in board.plates:
                    on = (i in st.boxes or i == st.player or i == st.echo)
                    pygame.draw.rect(self.surface,
                                     PLATE_ON if on else PLATE,
                                     r.inflate(-max(4, self.tile // 5),
                                               -max(4, self.tile // 5)),
                                     border_radius=3)
                elif i in board.portals:
                    col = PORTAL_A if board.portals[i] > i else PORTAL_B
                    pygame.draw.circle(self.surface, col, r.center,
                                       self.tile // 3, 3)
                elif i in board.echo_pads:
                    pygame.draw.circle(self.surface, PAD, r.center,
                                       self.tile // 3, 2)
                    pygame.draw.circle(self.surface, PAD, r.center,
                                       self.tile // 6, 1)

                if i in board.goals and i not in st.boxes:
                    pygame.draw.circle(self.surface, GOAL_RING, r.center,
                                       max(3, self.tile // 7))

                if show_dead and dead_cells and i in dead_cells:
                    s = pygame.Surface((r.width, r.height), pygame.SRCALPHA)
                    s.fill((DEAD_CELL[0], DEAD_CELL[1], DEAD_CELL[2], 70))
                    self.surface.blit(s, r.topleft)

        if hint:
            for i in hint.get('cells', ()):
                r = self.cell_rect(*board.xy(i))
                pygame.draw.rect(self.surface, HINT, r, 3, border_radius=4)

        for i in st.boxes:
            cell = board.xy(i)
            pos = self._moving('box', cell)
            cx, cy = self.px(*pos) if pos else self.px(*cell)
            self._box(cx, cy, i in board.goals)

        if st.echo >= 0:
            cell = board.xy(st.echo)
            pos = self._moving('echo', cell)
            cx, cy = self.px(*pos) if pos else self.px(*cell)
            self._player(cx, cy, alpha=102)

        cell = board.xy(st.player)
        pos = self._moving('player', cell)
        cx, cy = self.px(*pos) if pos else self.px(*cell)
        self._player(cx, cy)

        self.ox = base_ox
