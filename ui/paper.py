# -*- coding: utf-8 -*-
"""
Paper: the drawing primitives everything else on screen is cut from.

There is no image file in the game.  Every shape is drawn as vectors on an
oversized canvas and scaled down once, which gives clean cut edges at any
tile size; the results are cached, so a frame is nothing but blits.

Two details do most of the work of making flat colour read as paper:

* a soft offset shadow under every sheet, and
* a white cut edge around everything that stands up.

Transparent pixels are pre-filled with the edge colour at alpha 0.  Scaling
averages the hidden colour in too, so leaving them black would draw a dirty
outline around every sprite.
"""

import math
import random

import pygame

CREAM = (255, 250, 238)


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(c, amount):
    """amount < 0 darkens, > 0 lightens; -1..1."""
    return mix(c, (0, 0, 0) if amount < 0 else (255, 255, 255), abs(amount))


# ------------------------------------------------------------------ easing

def ease(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out(t):
    return 1.0 - (1.0 - clamp(t)) ** 3


def pop(t):
    """Overshoots a little and settles: things that spring up from a page."""
    t = clamp(t) - 1.0
    return 1.0 + 2.7 * t * t * t + 1.7 * t * t


# ----------------------------------------------------------------- texture

_grain = {}


def grain(w, h):
    """A light paper-fibre sheet to multiply over flat colour."""
    key = (w, h)
    if key not in _grain:
        rng = random.Random(7)
        n = 128
        fine = pygame.image.frombuffer(
            bytes(v for _ in range(n * n)
                  for v in (rng.randint(243, 255),) * 3), (n, n), 'RGB')
        tile = pygame.transform.smoothscale(fine, (256, 256))
        for _ in range(26):
            x, y = rng.randrange(16, 240), rng.randrange(16, 240)
            a = rng.random() * math.pi
            r = rng.randint(4, 12)
            pygame.draw.line(tile, (236, 234, 230), (x, y),
                             (int(x + math.cos(a) * r),
                              int(y + math.sin(a) * r)))
        sheet = pygame.Surface((w, h))
        for y in range(0, h, 256):
            for x in range(0, w, 256):
                sheet.blit(tile, (x, y))
        _grain[key] = sheet
    return _grain[key]


def textured(surf):
    surf.blit(grain(*surf.get_size()), (0, 0),
              special_flags=pygame.BLEND_RGB_MULT)
    return surf


# ------------------------------------------------------- shadows and edges

def silhouette(surf, color, alpha=255):
    m = pygame.mask.from_surface(surf, 90)
    return m.to_surface(setcolor=tuple(color) + (alpha,),
                        unsetcolor=tuple(color) + (0,))


def blurred(surf, k):
    """Cheap blur: scale down and back up."""
    w, h = surf.get_size()
    small = pygame.transform.smoothscale(
        surf, (max(1, w // k), max(1, h // k)))
    return pygame.transform.smoothscale(small, (w, h))


def shadow(surf, blur=4, alpha=80, pad=8):
    """Soft shadow of a sprite; blit at (x - pad + dx, y - pad + dy)."""
    w, h = surf.get_size()
    out = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
    out.fill((30, 16, 30, 0))
    out.blit(silhouette(surf, (30, 16, 30), alpha), (pad, pad))
    return blurred(out, blur)


def bordered(surf, r, color=CREAM):
    """Put a cut-paper edge of r pixels around a sprite."""
    w, h = surf.get_size()
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    out.fill(tuple(color) + (0,))
    sil = silhouette(surf, color)
    steps = max(8, int(r * 5))
    for k in range(steps):
        a = 2 * math.pi * k / steps
        out.blit(sil, (round(math.cos(a) * r), round(math.sin(a) * r)))
    out.blit(surf, (0, 0))
    return out


# ------------------------------------------------------------------ canvas

class Canvas(object):
    """Oversized drawing surface with coordinates in final pixels."""

    def __init__(self, w, h, ss=4, base=CREAM):
        self.w, self.h, self.ss = int(w), int(h), ss
        self.surf = pygame.Surface((self.w * ss, self.h * ss),
                                   pygame.SRCALPHA)
        self.surf.fill(tuple(base[:3]) + (0,))

    def _p(self, pts):
        return [(x * self.ss, y * self.ss) for x, y in pts]

    def poly(self, color, pts):
        pygame.draw.polygon(self.surf, color, self._p(pts))

    def circle(self, color, x, y, r, width=0):
        s = self.ss
        pygame.draw.circle(self.surf, color, (int(x * s), int(y * s)),
                           max(1, int(r * s)),
                           max(1, int(width * s)) if width else 0)

    def ellipse(self, color, x, y, rx, ry, width=0):
        s = self.ss
        pygame.draw.ellipse(
            self.surf, color,
            pygame.Rect(int((x - rx) * s), int((y - ry) * s),
                        max(1, int(2 * rx * s)), max(1, int(2 * ry * s))),
            max(1, int(width * s)) if width else 0)

    def rect(self, color, x, y, w, h, r=0, width=0, **corners):
        s = self.ss
        kw = dict((k, int(v * s)) for k, v in corners.items())
        pygame.draw.rect(self.surf, color,
                         pygame.Rect(int(x * s), int(y * s),
                                     max(1, int(w * s)), max(1, int(h * s))),
                         max(1, int(width * s)) if width else 0,
                         border_radius=int(r * s), **kw)

    def line(self, color, a, b, width=1):
        """Round-capped stroke."""
        s = self.ss
        ax, ay, bx, by = a[0] * s, a[1] * s, b[0] * s, b[1] * s
        r = width * s / 2.0
        d = math.hypot(bx - ax, by - ay) or 1.0
        nx, ny = -(by - ay) / d * r, (bx - ax) / d * r
        pygame.draw.polygon(self.surf, color,
                            [(ax + nx, ay + ny), (bx + nx, by + ny),
                             (bx - nx, by - ny), (ax - nx, ay - ny)])
        for x, y in ((ax, ay), (bx, by)):
            pygame.draw.circle(self.surf, color, (int(x), int(y)),
                               max(1, int(r)))

    def curve(self, color, pts, width=1):
        for a, b in zip(pts, pts[1:]):
            self.line(color, a, b, width)

    def arc(self, color, x, y, r, a0, a1, width=1, squash=1.0):
        n = max(6, int(abs(a1 - a0) * 8))
        self.curve(color, [(x + math.cos(a0 + (a1 - a0) * i / n) * r,
                            y + math.sin(a0 + (a1 - a0) * i / n) * r * squash)
                           for i in range(n + 1)], width)

    def petal(self, color, x, y, angle, length, width):
        """A leaf-shaped cut pointing away from (x, y)."""
        ca, sa = math.cos(angle), math.sin(angle)
        pts = []
        for side in (1, -1):
            seg = []
            for i in range(9):
                t = i / 8.0
                u = t * length
                v = side * math.sin(math.pi * t) * width / 2.0
                seg.append((x + ca * u - sa * v, y + sa * u + ca * v))
            pts += seg if side == 1 else seg[::-1]
        self.poly(color, pts)

    def done(self, texture=False):
        out = pygame.transform.smoothscale(self.surf, (self.w, self.h))
        return textured(out) if texture else out


# ------------------------------------------------------------- cell shapes

def blob(size, rects, color, smooth, ss=2):
    """Union of rectangles as one sheet with every corner rounded.

    Blurring the union and cutting it at half strength rounds inner and
    outer corners alike, the way scissors do.
    """
    w, h = size
    canvas = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    canvas.fill((255, 255, 255, 0))
    for x, y, rw, rh in rects:
        canvas.fill((255, 255, 255, 255),
                    pygame.Rect(int(x * ss), int(y * ss),
                                int(math.ceil(rw * ss)),
                                int(math.ceil(rh * ss))))
    k = max(1, int(smooth * ss))
    if k > 1:
        canvas = blurred(canvas, k)
    m = pygame.mask.from_surface(canvas, 127)
    sheet = m.to_surface(setcolor=tuple(color) + (255,),
                         unsetcolor=tuple(color) + (0,))
    return pygame.transform.smoothscale(sheet, (w, h))


def glow(radius, color, strength=150):
    """Radial light, for normal alpha blitting."""
    n = 64
    small = pygame.Surface((n, n), pygame.SRCALPHA)
    small.fill(tuple(color) + (0,))
    for r in range(n // 2, 0, -1):
        a = int(strength * (1.0 - r / (n / 2.0)) ** 1.8)
        pygame.draw.circle(small, tuple(color) + (a,), (n // 2, n // 2), r)
    return pygame.transform.smoothscale(small, (radius * 2, radius * 2))


def star_points(x, y, r, inner=0.46, n=5, turn=0.0):
    pts = []
    for k in range(n * 2):
        a = -math.pi / 2 + turn + k * math.pi / n
        rr = r if k % 2 == 0 else r * inner
        pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
    return pts
