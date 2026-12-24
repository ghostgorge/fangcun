# -*- coding: utf-8 -*-
"""
What surrounds the board: landscape sheets, drifting clouds, falling scraps
and the paper curtain between scenes.
"""

import math
import random

import pygame

from . import sprites as S
from .paper import (Canvas, blurred, ease, mix, shade, silhouette, textured,
                    grain)

W, H = 1280, 800


def _hill(color, base, waves, w, h, seed):
    """One landscape sheet with its shadow, transparent above the ridge."""
    rng = random.Random(seed)
    phases = [rng.random() * 6.28 for _ in waves]
    ss = 2
    s = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    s.fill(tuple(color) + (0,))
    pts = [(0, h * ss)]
    for x in range(0, w * ss + 1, 8):
        y = base
        for (amp, period), ph in zip(waves, phases):
            y += amp * math.sin(x / float(ss) / period + ph)
        pts.append((x, y * ss))
    pts.append((w * ss, h * ss))
    pygame.draw.polygon(s, color, pts)
    sheet = textured(pygame.transform.smoothscale(s, (w, h)))
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    out.fill(tuple(color) + (0,))
    out.blit(blurred(silhouette(sheet, (30, 16, 30), 80), 6), (0, -7))
    # a lighter lip along the ridge: the cut edge catching light
    out.blit(silhouette(sheet, shade(color, .30)), (0, 0))
    out.blit(sheet, (0, 3))
    return out


class Scenery(object):

    def __init__(self, th, seed=1, busy=1.0):
        self.theme = th
        self.t = 0.0
        rng = random.Random(seed)
        sky = pygame.Surface((W, H))
        sky.fill(th.sky)
        # sun or moon: concentric sheets, like looking into a paper lamp
        cx, cy = 1030, 170
        for k, r in enumerate((190, 146, 104, 66)):
            c = Canvas(r * 2 + 4, r * 2 + 4, ss=2, base=th.sky)
            if th.dark:
                col = mix(th.sky, (255, 232, 170), (.08, .18, .34, .95)[k])
            else:
                col = mix(th.sky, (255, 246, 224) if k < 3 else th.accent,
                          (.28, .5, .8, .55)[k])
            c.circle(col, r + 2, r + 2, r)
            sky.blit(c.done(), (cx - r - 2, cy - r - 2))
        if th.dark:
            for _ in range(46):
                img = S.flake('star', rng.randint(8, 18), rng.randrange(12))
                img = img.copy()
                img.set_alpha(rng.randint(90, 210))
                sky.blit(img, (rng.randrange(W), rng.randrange(420)))
        sky.blit(grain(W, H), (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        self.sky = sky.convert()
        self.hills = []
        for k, (base, waves) in enumerate((
                (90, ((34, 190), (16, 74))),
                (110, ((30, 150), (12, 60))),
                (120, ((22, 210), (10, 82))))):
            hh = (330, 260, 180)[k]
            img = _hill(th.hills[k], base, waves, W + 60, hh, seed * 7 + k)
            self.hills.append((img.convert_alpha(), H - hh))
        self.flat = None
        col = mix(th.sky, (255, 255, 255), .12 if th.dark else .55)
        back = mix(col, th.hills[0] if not th.dark else (255, 255, 255), .4)
        self.clouds = []
        for k in range(4):
            w = rng.choice((130, 170, 210))
            img = S.cloud(w, col, back)
            self.clouds.append([img, rng.uniform(0, W + 260),
                                rng.uniform(30, 330), rng.uniform(5, 13)])
        n = int({'snow': 22, 'star': 10}.get(th.drift, 12) * busy)
        self.bits = [[rng.uniform(0, W), rng.uniform(-H, H),
                      rng.uniform(16, 40), rng.uniform(0, 6.28),
                      rng.choice((14, 18, 22))] for _ in range(n)]

    def tick(self, dt):
        self.t += dt
        s = dt / 1000.0
        for c in self.clouds:
            c[1] += c[3] * s
            if c[1] > W + 260:
                c[1] = 0.0
        for b in self.bits:
            b[1] += b[2] * s
            if b[1] > H + 30:
                b[1] = -30.0
                b[0] = random.uniform(0, W)

    def draw(self, surf, sway=True):
        """``sway`` keeps the hill sheets sliding over each other; without
        it the landscape is one flat blit, which is what play uses."""
        if sway:
            surf.blit(self.sky, (0, 0))
            self._clouds(surf)
            for k, (img, y) in enumerate(self.hills):
                x = -30 + math.sin(self.t / 2600.0 + k * 1.4) * (8 + 7 * k)
                surf.blit(img, (int(x), y))
        else:
            if self.flat is None:
                self.flat = self.sky.copy()
                for img, y in self.hills:
                    self.flat.blit(img, (-30, y))
            surf.blit(self.flat, (0, 0))
            self._clouds(surf)
        self.drift(surf)

    def _clouds(self, surf):
        for img, x, y, _ in self.clouds:
            surf.blit(img, (int(x) - 260, int(y)))

    def drift(self, surf):
        for x, y, v, ph, size in self.bits:
            frame = int(self.t / 110 + ph * 7) % 12
            surf.blit(S.flake(self.theme.drift, size, frame),
                      (int(x + math.sin(self.t / 900.0 + ph) * 26), int(y)))


class Curtain(object):
    """Two sheets with a zigzag cut close, the scene changes behind them,
    and they open again."""

    HALF = 230.0

    def __init__(self):
        self.t = None
        self.action = None
        self.sheets = {}

    def go(self, action, color, instant=False):
        if instant or self.t is not None:
            # never queue behind a running curtain: input must not get lost
            if self.t is not None and self.action:
                self.action()
                self.action = None
            action()
            return
        self.t = 0.0
        self.action = action
        self.color = tuple(color)

    def active(self):
        return self.t is not None

    def tick(self, dt):
        if self.t is None:
            return
        self.t += min(dt, 40)
        if self.t >= self.HALF and self.action:
            act, self.action = self.action, None
            act()
        if self.t >= self.HALF * 2 + 60:
            self.t = None

    def _sheet(self, left):
        key = (self.color, left)
        if key not in self.sheets:
            tooth = 40
            w = W // 2 + tooth
            c = Canvas(w, H, ss=2, base=self.color)
            edge = []
            n = 16
            for k in range(n + 1):
                y = H * k / float(n)
                x = w - (tooth if k % 2 else 4)
                edge.append((x if left else w - x, y))
            side = 0 if left else w
            c.poly(self.color, [(side, 0)] + edge + [(side, H)])
            inner = [(x + (-14 if left else 14), y) for x, y in edge]
            c.curve(shade(self.color, .35), inner, 3)
            for k in range(1, n, 2):
                x, y = edge[k]
                x += -34 if left else 34
                for q in range(4):
                    c.petal(shade(self.color, .35), x, y,
                            q * math.pi / 2, 15, 10)
            self.sheets[key] = textured(c.done()).convert_alpha()
        return self.sheets[key]

    def draw(self, surf):
        if self.t is None:
            return
        if self.t < self.HALF:
            u = ease(self.t / self.HALF)
        else:
            u = 1 - ease((self.t - self.HALF - 60) / self.HALF)
        w = W // 2 + 40
        off = int(w * (1 - u))
        surf.blit(self._sheet(True), (-off, 0))
        surf.blit(self._sheet(False), (W - w + off, 0))
