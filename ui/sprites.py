# -*- coding: utf-8 -*-
"""
Every piece on the board, cut from paper.

All functions are cached and take the tile width in pixels.  Flat things
(goals, plates, ice...) are drawn for a cell of (tile, tile * SQUASH), the
foreshortening that makes the board look like a table seen from a chair.
Standing things (boxes, people, doors) are drawn upright and anchored at the
bottom centre.
"""

import functools
import math

import pygame

from .paper import (Canvas, CREAM, bordered, mix, shade, textured,
                    star_points)
from .theme import (TEAL, RED, GOLD, AMBER, INDIGO, HAIR, SKIN, PORTALS)

SQUASH = 0.86
SPIN_FRAMES = 24


def cached(fn):
    return functools.lru_cache(maxsize=None)(fn)


def cell_h(t):
    return int(round(t * SQUASH))


def squashed(surf):
    w, h = surf.get_size()
    return pygame.transform.smoothscale(surf, (w, int(round(h * SQUASH))))


# ------------------------------------------------------------------- boxes

@cached
def box(t, red=False, lit=False):
    """A paper lantern box: window lattice on the front, lit on its goal."""
    w, h = int(t), int(t * 1.08)
    base = RED if red else TEAL
    if lit:
        base = mix(base, (255, 140, 60) if red else (56, 200, 180), 0.5)
    top, dark = shade(base, 0.26), shade(base, -0.30)
    pane = GOLD if lit else shade(base, 0.72)
    c = Canvas(w, h, base=CREAM)
    x0, x1 = t * .12, t * .88
    bot = h - t * .07
    front = bot - t * .56
    lid = front - t * .26
    bw = x1 - x0
    # body, then the lid as a second sheet folded back
    c.rect(dark, x0, lid + t * .05, bw, bot - lid - t * .05, t * .09)
    c.rect(base, x0, lid, bw, bot - lid - t * .045, t * .09)
    c.rect(top, x0, lid, bw, front - lid + t * .03, t * .09,
           border_bottom_left_radius=t * .03,
           border_bottom_right_radius=t * .03)
    # lid ribbon
    mid = t * .5
    c.rect(shade(top, .45), mid - t * .05, lid + t * .025, t * .10,
           front - lid - t * .02, t * .02)
    # front window
    fy = front + t * .075
    fh = bot - t * .045 - fy - t * .055
    c.rect(shade(base, -.16), x0 + t * .07, fy, bw - t * .14, fh, t * .05)
    cy = fy + fh / 2.0
    if red:
        r = fh * .43
        c.circle(pane, mid, cy, r)
        c.circle(shade(base, -.16), mid, cy, r * .74)
        for k in range(6):
            a = math.pi / 6 + k * math.pi / 3
            c.petal(pane, mid, cy, a, r * .74, r * .46)
        for sx in (-1, 1):
            for sy in (-1, 1):
                c.circle(pane, mid + sx * bw * .335, cy + sy * fh * .30,
                         t * .028)
    else:
        r = fh * .44
        c.poly(pane, [(mid, cy - r), (mid + r, cy), (mid, cy + r),
                      (mid - r, cy)])
        q = r * .62
        c.poly(shade(base, -.16), [(mid, cy - q), (mid + q, cy),
                                   (mid, cy + q), (mid - q, cy)])
        for k in range(4):
            c.petal(pane, mid, cy, k * math.pi / 2, q * .86, q * .5)
        for sx in (-1, 1):
            for sy in (-1, 1):
                x = mid + sx * bw * .345
                y = cy + sy * fh * .30
                c.poly(pane, [(x, y - t * .045), (x + sx * t * .045, y),
                              (x, y + t * .045), (x - sx * t * .045, y)])
    return bordered(textured(c.done()), max(1, t * .028))


# ------------------------------------------------------------------ people

OUTFITS = {
    'player': (AMBER, (214, 72, 58), GOLD),
    'twin': (INDIGO, (120, 190, 214), (190, 200, 250)),
    'echo': ((150, 196, 206), (226, 244, 246), (226, 244, 246)),
}


@cached
def person(t, who='player', view='front', eyes='open', step=0):
    """The paper child.  view: front / back / side (faces right).
    step: -1, 0, 1 lifts one foot."""
    coat, trim, charm = OUTFITS[who]
    ghost = who == 'echo'
    hair = (96, 146, 160) if ghost else HAIR
    skin = (214, 236, 238) if ghost else SKIN
    w, h = int(t * 1.02), int(t * 1.34)
    c = Canvas(w, h, base=CREAM)
    m = w / 2.0
    ground = h - t * .06
    side = view == 'side'
    lean = t * .03 if side else 0

    # legs
    for s in (-1, 1):
        lift = t * .05 if step == s else 0
        x = m + s * t * (.075 if side else .105)
        c.rect(shade(coat, -.55), x - t * .055, ground - t * .17 - lift,
               t * .11, t * .15, t * .03)
        c.ellipse(hair, x + (t * .025 if side else 0),
                  ground - t * .025 - lift, t * .078, t * .038)

    # coat: a folded triangle of paper
    ty, by = h - t * .66, ground - t * .10
    half_top = t * (.105 if side else .13)
    half_bot = t * (.225 if side else .275)
    c.poly(coat, [(m - half_top + lean, ty), (m + half_top + lean, ty),
                  (m + half_bot, by), (m - half_bot, by)])
    c.ellipse(coat, m, by, half_bot, t * .05)
    hem = t * .062
    c.poly(trim, [(m - half_bot * .955, by - hem),
                  (m + half_bot * .955, by - hem),
                  (m + half_bot, by), (m - half_bot, by)])
    c.ellipse(trim, m, by, half_bot, t * .05)
    c.rect(coat, m - half_bot * .95, by - hem - t * .025,
           half_bot * 1.9, t * .03)
    # sleeves
    for s in ((1,) if side else (-1, 1)):
        x = m + s * (t * .02 if side else t * .185)
        swing = -step * s * t * .025
        c.line(shade(coat, -.14), (x, ty + t * .09),
               (x + (t * .10 if side else s * t * .065),
                ty + t * .235 + swing), t * .10)
        c.circle(skin, x + (t * .115 if side else s * t * .078),
                 ty + t * .265 + swing, t * .042)
    # paper-cut flower on the coat
    if view != 'side':
        fy = ty + t * .245
        for k in range(4):
            c.petal(charm, m, fy, math.pi / 4 + k * math.pi / 2,
                    t * .085, t * .06)
    c.rect(trim, m - t * .13 + lean, ty - t * .012, t * .26, t * .05,
           t * .02)

    # head
    hx, hy, r = m + lean, h - t * .885, t * .265
    for s in (-1, 1):                              # hair buns
        bx = hx + s * t * (.15 if side else .205)
        c.circle(hair, bx, hy - t * .215, t * .098)
        c.circle(trim, bx - s * t * .02, hy - t * .135, t * .045)
    c.circle(hair, hx, hy, r)
    if view == 'back':
        c.line(shade(hair, .25), (hx, hy - r * .9), (hx, hy + r * .55),
               t * .014)
        for s in (-1, 1):
            c.arc(shade(hair, .18), hx, hy, r * .72,
                  math.pi / 2 - s * .4, math.pi / 2 - s * 1.35, t * .014)
        return finish_person(c, t, ghost)

    fx = hx + (t * .055 if side else 0)
    c.ellipse(skin, fx, hy + t * .045, r * (.80 if side else .86), r * .76)
    # fringe
    c.poly(hair, [(fx - r * .92, hy - t * .03), (fx - r * .80, hy - r * .82),
                  (fx + r * .80, hy - r * .82), (fx + r * .92, hy - t * .03),
                  (fx + r * .42, hy - t * .085), (fx, hy - t * .035),
                  (fx - r * .42, hy - t * .085)])
    ey = hy + t * .06
    dots = ((-.02, .135) if side else (-.095, .095))
    for dx in dots:
        x = fx + t * dx
        if eyes == 'open':
            c.ellipse(hair, x, ey, t * .026, t * .036)
            c.circle((255, 255, 255), x + t * .009, ey - t * .013, t * .010)
        else:
            c.arc(hair, x, ey - t * .012, t * .032, .25, math.pi - .25,
                  t * .015)
    cheek = (190, 224, 230) if ghost else (250, 160, 146)
    for dx in ((.17,) if side else (-.165, .165)):
        c.ellipse(cheek, fx + t * dx, ey + t * .058, t * .036, t * .026)
    c.arc((90, 140, 150) if ghost else (190, 74, 70),
          fx + (t * .06 if side else 0), ey + t * .052, t * .034,
          .3, math.pi - .3, t * .013)
    return finish_person(c, t, ghost)


def finish_person(c, t, ghost):
    out = bordered(textured(c.done()), max(1, t * .03),
                   (255, 255, 255) if ghost else CREAM)
    if ghost:
        out.fill((255, 255, 255, 176), special_flags=pygame.BLEND_RGBA_MULT)
    return out


# ------------------------------------------------------------------- goals

@cached
def goal(t, red=False):
    """An empty flower cut into the floor."""
    col = mix(RED if red else TEAL, (255, 255, 255), .12)
    c = Canvas(t, t, base=col)
    m = t / 2.0
    n = 6 if red else 4
    for k in range(n):
        a = -math.pi / 2 + k * 2 * math.pi / n
        c.petal(col, m, m, a, t * .40, t * (.25 if red else .30))
    hole = (252, 244, 226)
    for k in range(n):
        a = -math.pi / 2 + k * 2 * math.pi / n
        c.petal(hole, m + math.cos(a) * t * .055, m + math.sin(a) * t * .055,
                a, t * .285, t * (.15 if red else .19))
    c.circle(col, m, m, t * .085)
    c.circle(hole, m, m, t * .045)
    return squashed(c.done())


@cached
def bloom(t, red=False):
    """The same flower wide open, under a box that has arrived."""
    a_col, b_col = ((255, 176, 120), (255, 214, 140)) if red \
        else ((255, 208, 96), (255, 232, 158))
    s = int(t * 1.5)
    c = Canvas(s, s, base=a_col)
    m = s / 2.0
    n = 6 if red else 8
    for k in range(n):
        c.petal(a_col, m, m, -math.pi / 2 + k * 2 * math.pi / n,
                t * .74, t * (.44 if red else .36))
    for k in range(n):
        c.petal(b_col, m, m, -math.pi / 2 + k * 2 * math.pi / n,
                t * .62, t * (.26 if red else .2))
    return squashed(c.done())


# ----------------------------------------------------------------- terrain

@cached
def tile(t, color):
    """One paper floor tile."""
    h = cell_h(t)
    c = Canvas(t, h, base=color)
    g = max(1, t * .018)
    c.rect(shade(color, -.13), g, g + t * .02, t - 2 * g, h - 2 * g, t * .07)
    c.rect(color, g, g, t - 2 * g, h - 2 * g - t * .015, t * .07)
    return textured(c.done())


@cached
def ice(t, variant=0):
    h = cell_h(t)
    base = (190, 226, 240)
    c = Canvas(t, h, base=base)
    g = max(1, t * .012)
    c.rect((142, 190, 216), g, g + t * .02, t - 2 * g, h - 2 * g, t * .05)
    c.rect(base, g, g, t - 2 * g, h - 2 * g - t * .015, t * .05)
    white = (232, 247, 252)
    if variant == 0:
        c.line(white, (t * .16, h * .62), (t * .46, h * .20), t * .055)
        c.line(white, (t * .32, h * .66), (t * .52, h * .38), t * .03)
    elif variant == 1:
        c.line(white, (t * .52, h * .82), (t * .84, h * .38), t * .055)
        c.line(white, (t * .44, h * .74), (t * .58, h * .54), t * .03)
    else:
        x, y = t * .5, h * .5
        for k in range(3):
            a = k * math.pi / 3 + math.pi / 6
            dx, dy = math.cos(a) * t * .2, math.sin(a) * t * .2 * SQUASH
            c.line(white, (x - dx, y - dy), (x + dx, y + dy), t * .032)
    return c.done()


@cached
def tissue(t):
    """Thin paper: pale, crumpled, with a tear-here line around it."""
    h = cell_h(t)
    base = (255, 236, 176)
    c = Canvas(t, h, base=base)
    c.rect((92, 70, 78), t * .05, h * .07, t * .90, h * .87, t * .06)
    c.rect(base, t * .085, h * .10, t * .83, h * .79, t * .05)
    fold = (240, 208, 128)
    c.curve(fold, [(t * .12, h * .40), (t * .36, h * .30), (t * .55, h * .46),
                   (t * .88, h * .28)], t * .022)
    c.curve(fold, [(t * .20, h * .84), (t * .42, h * .62), (t * .55, h * .46),
                   (t * .66, h * .70), (t * .86, h * .74)], t * .022)
    ink = (196, 142, 70)
    n = 6
    for k in range(n):
        u = (k + .28) / n
        v = (k + .72) / n
        for y in (h * .145, h * .845):
            c.line(ink, (t * (.12 + .76 * u), y), (t * (.12 + .76 * v), y),
                   t * .024)
        for x in (t * .13, t * .87):
            c.line(ink, (x, h * (.17 + .65 * u)), (x, h * (.17 + .65 * v)),
                   t * .024)
    return textured(c.done())


@cached
def pit(t, deep=False, half=False, torn=False):
    """A hole through several sheets.  One rim layer per box it still wants,
    plus that many dots in the middle -- the difference between one and two
    decides whether a level is solvable, so it has to be impossible to
    miss."""
    h = cell_h(t)
    c = Canvas(t, h, base=(70, 50, 62))
    layers = [(150, 118, 112), (104, 78, 86), (66, 48, 62)]
    if deep:
        layers += [(46, 32, 48), (30, 20, 36)]
    inset = t * .045
    if torn:
        pts = []
        for k in range(22):
            a = k * 2 * math.pi / 22
            r = .46 if k % 2 else .385
            r += .03 * math.sin(k * 5.3)
            pts.append((t * .5 + math.cos(a) * t * r * 1.05,
                        h * .5 + math.sin(a) * h * r * 1.07))
        c.poly((214, 176, 112), pts)
        c.poly(layers[1], [(t * .5 + (x - t * .5) * .87,
                            h * .5 + (y - h * .5) * .85 + t * .015)
                           for x, y in pts])
        c.poly(layers[2], [(t * .5 + (x - t * .5) * .72,
                            h * .5 + (y - h * .5) * .66 + t * .045)
                           for x, y in pts])
    else:
        step = t * (.052 if deep else .06)
        for k, col in enumerate(layers):
            x = inset + k * step
            y = inset + k * step * 1.18
            c.rect(col, x, y, t - 2 * x, h - y - inset - k * step * .45,
                   t * .10)
    if half:
        x, y = t * .17, h * .24
        c.rect(shade(TEAL, -.42), x, y, t - 2 * x, h * .60, t * .07)
        c.rect(shade(TEAL, -.22), x, y, t - 2 * x, h * .54, t * .07)
        c.poly(shade(TEAL, .1), [(t * .5, y + h * .10), (t * .64, y + h * .27),
                                 (t * .5, y + h * .44), (t * .36, y + h * .27)])
    n = 2 if deep and not half else 1
    if not torn:
        for k in range(n):
            x = t * .5 + (k - (n - 1) / 2.0) * t * .19
            c.circle((214, 96, 66), x, h * .5, t * .062)
            c.circle((250, 176, 128), x, h * .5, t * .062, t * .02)
    return c.done()


@cached
def patch(t):
    """A filled hole: the box lies flush, stitched into the floor."""
    h = cell_h(t)
    base = (150, 196, 186)
    c = Canvas(t, h, base=base)
    x, y = t * .07, h * .08
    c.rect(shade(base, -.25), x, y + t * .02, t - 2 * x, h - 2 * y, t * .08)
    c.rect(base, x, y, t - 2 * x, h - 2 * y - t * .01, t * .08)
    thread = (250, 244, 226)
    for k in range(5):
        u = .20 + .15 * k
        c.line(thread, (t * u - t * .03, h * .17), (t * u + t * .03, h * .17),
               t * .025)
        c.line(thread, (t * u - t * .03, h * .81), (t * u + t * .03, h * .81),
               t * .025)
    for k in range(4):
        v = .29 + .14 * k
        c.line(thread, (t * .155, h * v - t * .025),
               (t * .155, h * v + t * .025), t * .025)
        c.line(thread, (t * .845, h * v - t * .025),
               (t * .845, h * v + t * .025), t * .025)
    return textured(c.done())


# --------------------------------------------------------------- mechanisms

@cached
def wind_tile(t, direction, phase):
    """Chevrons running the way the pinwheel blows."""
    s = int(t)
    base = (214, 240, 214)
    c = Canvas(s, s, base=base)
    g = t * .02
    c.rect((150, 198, 156), g, g + t * .02, t - 2 * g, t - 2 * g, t * .12)
    c.rect(base, g, g, t - 2 * g, t - 2 * g - t * .02, t * .12)
    ang = (-math.pi / 2, math.pi / 2, math.pi, 0)[direction]
    ca, sa = math.cos(ang), math.sin(ang)
    for k in range(3):
        u = ((k + phase / 8.0) / 3.0) * .84 - .42
        fade = 1 - abs(u) / .46
        col = mix(base, (70, 156, 98), .25 + .7 * fade)
        pts = []
        for du, dv in ((-.08, -.27), (.05, 0), (-.08, .27)):
            x, y = (u + du) * t, dv * t
            pts.append((t / 2 + x * ca - y * sa, t / 2 + x * sa + y * ca))
        c.curve(col, pts, t * .05)
    return squashed(c.done())


@cached
def pinwheel(size, frame, colors=None):
    """Spinning paper toy; one of SPIN_FRAMES frames of a quarter turn."""
    cols = colors or ((222, 72, 68), GOLD, (62, 160, 150), (250, 246, 234))
    s = int(size)
    c = Canvas(s, s, base=CREAM)
    m = s / 2.0
    turn = frame * (math.pi / 2) / SPIN_FRAMES
    if colors is None or len(set(cols)) > 2:
        # four different blades repeat only after a full turn; keep the two
        # opposite pairs equal so a half turn is enough to hide the seam
        cols = (cols[0], cols[1], cols[0], cols[1])
    for k in range(4):
        a = turn + k * math.pi / 2
        r = s * .46
        tip = (m + math.cos(a) * r, m + math.sin(a) * r)
        fold = (m + math.cos(a + .72) * r * .66,
                m + math.sin(a + .72) * r * .66)
        c.poly(cols[k], [(m, m), tip, fold])
        c.poly(shade(cols[k], -.22),
               [(m, m), (m + (tip[0] - m) * .52, m + (tip[1] - m) * .52),
                fold])
    c.circle(CREAM, m, m, s * .085)
    c.circle((92, 62, 60), m, m, s * .045)
    return bordered(c.done(), max(1, s * .025))


@cached
def plate(t, down=False):
    h = cell_h(t)
    c = Canvas(t, h, base=(214, 150, 70))
    x, y = t / 2.0, h / 2.0
    c.ellipse((146, 108, 84), x, y + t * .03, t * .37, h * .37)
    if down:
        c.ellipse((255, 224, 132), x, y + t * .015, t * .33, h * .32)
        c.ellipse((240, 164, 60), x, y + t * .015, t * .33, h * .32, t * .03)
        col = (240, 164, 60)
    else:
        c.ellipse((206, 142, 74), x, y + t * .01, t * .345, h * .345)
        c.ellipse((238, 184, 108), x, y - t * .03, t * .345, h * .345)
        col = (190, 116, 56)
    yy = y + (t * .015 if down else -t * .03)
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        c.petal(col, x, yy, a, t * .19, t * .12)
    return c.done()


@cached
def door(t, openness=0):
    """Two gate leaves.  openness 0..6: folded shut to folded away."""
    w, h = int(t), int(t * 1.02)
    red, dark = (186, 52, 54), (118, 30, 42)
    c = Canvas(w, h, base=CREAM)
    bot = h - t * .06
    top = bot - t * .80
    post = t * .085
    leaf = (t - 2 * post) / 2.0 * (1 - openness / 6.0 * .84)
    for s in (0, 1):
        x = post if s == 0 else t - post - leaf
        c.rect(dark, x, top + t * .10, leaf, bot - top - t * .10, t * .01)
        c.rect(red, x, top + t * .08, leaf - t * .01 * (1 - s),
               bot - top - t * .115, t * .01)
        if leaf > t * .2:
            for r in range(3):
                for q in range(2):
                    c.circle(GOLD, x + leaf * (.30 + .40 * q),
                             top + t * (.24 + .19 * r), t * .032)
    for s in (0, 1):
        x = t * .02 if s == 0 else t - t * .02 - post
        c.rect((94, 62, 56), x, top, post, bot - top, t * .02)
        c.rect((134, 92, 74), x, top, post * .5, bot - top, t * .02)
    # the lintel stays put, so an open gate still reads as a gate
    c.rect(dark, 0, top - t * .05, t, t * .15, t * .04)
    c.rect((226, 110, 62), 0, top - t * .07, t, t * .12, t * .04)
    c.poly(GOLD, star_points(t / 2, top - t * .01, t * .05, .5, 4))
    return bordered(textured(c.done()), max(1, t * .02))


@cached
def portal(t, pair, frame):
    """A paper spiral, one third of a turn per loop of frames."""
    col = PORTALS[pair % len(PORTALS)]
    s = int(t)
    c = Canvas(s, s, base=col)
    m = s / 2.0
    c.circle(shade(col, -.45), m, m + t * .015, t * .45)
    c.circle(shade(col, .35), m, m, t * .43)
    c.circle(shade(col, -.55), m, m, t * .37)
    turn = frame * (2 * math.pi / 3) / SPIN_FRAMES
    for k in range(3):
        inner, outer = [], []
        for i in range(15):
            u = i / 14.0
            a = turn + k * 2 * math.pi / 3 + u * 2.7
            r = t * (.36 * (1 - u) + .03)
            wd = t * .075 * (1 - u) + t * .008
            outer.append((m + math.cos(a) * r, m + math.sin(a) * r))
            inner.append((m + math.cos(a + .35) * max(0, r - wd),
                          m + math.sin(a + .35) * max(0, r - wd)))
        c.poly(shade(col, .28 if k else .55), outer + inner[::-1])
    c.circle(CREAM, m, m, t * .035)
    return squashed(c.done())


COBALT = (62, 104, 190)


@cached
def flap(t, k):
    """A pleated screen hinged to the floor.  k = 0 lying flat (a floor
    tile) .. 6 standing (a sprite as tall as a gate)."""
    pale = (214, 226, 246)
    if k == 0:
        h = cell_h(t)
        c = Canvas(t, h, base=pale)
        x, y = t * .06, h * .08
        c.rect(shade(COBALT, .1), x, y, t - 2 * x, h - 2 * y, t * .05)
        c.rect(pale, x + t * .035, y + t * .03, t - 2 * x - t * .07,
               h - 2 * y - t * .06, t * .03)
        for q in range(1, 6):              # dashed folds: walk on it freely
            fx = t * (.06 + .88 * q / 6.0)
            for r in range(3):
                c.line(mix(COBALT, pale, .35), (fx, h * (.20 + .23 * r)),
                       (fx, h * (.31 + .23 * r)), t * .022)
        return textured(c.done())
    w, h = int(t), int(t * 1.02)
    c = Canvas(w, h, base=CREAM)
    bot = h - t * .07
    tall = t * (.10 + .68 * k / 6.0)
    dip = t * .055                         # pleats: zigzag top and bottom
    n = 6
    for q in range(n):
        x0, x1 = t * (.03 + .94 * q / n), t * (.03 + .94 * (q + 1) / n)
        a, b = (0, dip) if q % 2 == 0 else (dip, 0)
        col = COBALT if q % 2 == 0 else (112, 152, 222)
        c.poly(col, [(x0, bot - tall + a), (x1, bot - tall + b),
                     (x1, bot - dip + b), (x0, bot - dip + a)])
        c.poly(pale, [(x0, bot - tall + a + t * .06),
                      (x1, bot - tall + b + t * .06),
                      (x1, bot - tall + b + t * .11),
                      (x0, bot - tall + a + t * .11)])
    return bordered(textured(c.done()), max(1, t * .022))


@cached
def button(t, down=False):
    """Step on it and every flap turns over."""
    h = cell_h(t)
    c = Canvas(t, h, base=(206, 218, 242))
    x, y = t / 2.0, h / 2.0
    c.rect((206, 218, 242), t * .12, h * .13, t * .76, h * .74, t * .12)
    c.rect(shade(COBALT, .25), t * .12, h * .13, t * .76, h * .74, t * .12,
           t * .03)
    lift = 0 if down else t * .07
    c.ellipse(shade(COBALT, -.4), x, y + t * .03, t * .26, h * .26)
    c.ellipse(COBALT if not down else shade(COBALT, -.18), x,
              y + t * .02 - lift, t * .26, h * .26)
    ink = (236, 242, 255)
    yy = y + t * .02 - lift
    c.poly(ink, [(x - t * .13, yy - t * .015), (x + t * .13, yy - t * .015),
                 (x, yy - t * .12)])
    c.poly(ink, [(x - t * .13, yy + t * .02), (x + t * .13, yy + t * .02),
                 (x, yy + t * .12)])
    return c.done()


@cached
def pad(t):
    """Echo pad: a bell printed on the floor."""
    col = (58, 132, 146)
    c = Canvas(t, t, base=col)
    m = t / 2.0
    c.circle((178, 218, 220), m, m, t * .42)
    c.circle((236, 248, 246), m, m, t * .37)
    c.poly(col, [(m - t * .075, m - t * .13), (m + t * .075, m - t * .13),
                 (m + t * .14, m + t * .09), (m - t * .14, m + t * .09)])
    c.circle(col, m, m - t * .13, t * .075)
    c.rect(col, m - t * .175, m + t * .075, t * .35, t * .045, t * .02)
    c.circle(col, m, m + t * .16, t * .04)
    return squashed(c.done())


@cached
def ripple(t, k):
    """Expanding ring, k = 0..11."""
    s = int(t * 1.3)
    a = int(190 * (1 - k / 11.0))
    c = Canvas(s, s, ss=3, base=(58, 132, 146))
    c.circle((58, 132, 146, a), s / 2.0, s / 2.0, t * (.36 + .26 * k / 11.0),
             max(1, t * .035))
    return squashed(c.done())


# ------------------------------------------------------------------- items

@cached
def icon(name, s):
    """Items and buttons, on a square of s pixels."""
    c = Canvas(s, s, base=CREAM)
    m = s / 2.0
    ink = (86, 58, 60)
    if name == 'pull':                      # spool of red thread
        c.rect((198, 142, 84), s * .22, s * .14, s * .56, s * .13, s * .05)
        c.rect((198, 142, 84), s * .22, s * .73, s * .56, s * .13, s * .05)
        c.rect(RED, s * .27, s * .25, s * .46, s * .50, s * .05)
        for k in range(4):
            y = s * (.32 + .115 * k)
            c.line(shade(RED, .35), (s * .28, y + s * .03),
                   (s * .72, y - s * .02), s * .03)
        c.curve(RED, [(s * .72, s * .62), (s * .86, s * .66),
                      (s * .84, s * .82), (s * .93, s * .90)], s * .04)
    elif name == 'bomb':                    # scissors
        steel = (150, 164, 176)
        c.poly(steel, [(m - s * .03, s * .60), (m + s * .06, s * .56),
                       (s * .76, s * .08), (s * .66, s * .10)])
        c.poly(shade(steel, .3), [(m + s * .03, s * .60), (m - s * .06, s * .56),
                                  (s * .24, s * .08), (s * .34, s * .10)])
        for sx in (-1, 1):
            c.line((222, 72, 68), (m + sx * s * .02, s * .56),
                   (m + sx * s * .13, s * .70), s * .07)
            c.circle((222, 72, 68), m + sx * s * .19, s * .78, s * .135,
                     s * .06)
        c.circle(ink, m, s * .555, s * .035)
    elif name == 'anchor':                  # pushpin
        c.poly((150, 160, 170), [(m - s * .03, s * .58), (m + s * .03, s * .58),
                                 (m, s * .95)])
        c.ellipse(shade(TEAL, -.2), m, s * .56, s * .25, s * .09)
        c.poly(TEAL, [(m - s * .11, s * .28), (m + s * .11, s * .28),
                      (m + s * .17, s * .54), (m - s * .17, s * .54)])
        c.ellipse(TEAL, m, s * .54, s * .17, s * .05)
        c.ellipse(shade(TEAL, -.12), m, s * .27, s * .23, s * .09)
        c.ellipse(shade(TEAL, .35), m, s * .22, s * .23, s * .10)
    elif name == 'swap':                    # charm with two chasing arrows
        c.rect((255, 222, 128), s * .20, s * .08, s * .60, s * .84, s * .08)
        c.rect((214, 96, 66), s * .25, s * .13, s * .50, s * .74, s * .05,
               s * .03)
        for sgn, col in ((1, RED), (-1, TEAL)):
            y = m - sgn * s * .13
            c.line(col, (m - s * .13, y), (m + s * .13, y), s * .065)
            tip = m + sgn * s * .20
            c.poly(col, [(tip, y), (tip - sgn * s * .13, y - s * .10),
                         (tip - sgn * s * .13, y + s * .10)])
    elif name == 'fan':                     # round straw fan, held aslant
        x, y = s * .42, s * .38
        c.line((132, 84, 56), (x, y), (s * .88, s * .90), s * .085)
        c.circle((190, 128, 62), x, y, s * .35)
        c.circle((244, 212, 138), x, y, s * .295)
        for q in range(-2, 3):
            a = math.pi * 1.25 + q * .42
            c.line((206, 150, 78), (x + s * .19, y + s * .20),
                   (x + s * .19 + math.cos(a) * s * (.46 - .03 * abs(q)),
                    y + s * .20 + math.sin(a) * s * (.46 - .03 * abs(q))),
                   s * .026)
        c.circle((214, 78, 62), x + s * .19, y + s * .20, s * .075)
    elif name == 'dye':                     # pot with two colours in it
        c.rect((236, 224, 204), s * .16, s * .36, s * .68, s * .50, s * .20)
        c.rect((206, 186, 160), s * .16, s * .36, s * .68, s * .50, s * .20,
               s * .035)
        c.ellipse((206, 186, 160), m, s * .38, s * .36, s * .12)
        c.ellipse(TEAL, m, s * .38, s * .30, s * .085)
        c.poly(RED, [(m, s * .30), (s * .79, s * .36), (s * .74, s * .43),
                     (m, s * .465)])
        c.petal(TEAL, s * .36, s * .16, math.pi / 2, s * .20, s * .13)
        c.petal(RED, s * .62, s * .10, math.pi / 2, s * .22, s * .14)
    elif name == 'patch':                   # stitched square of paper
        c.rect((150, 196, 186), s * .16, s * .16, s * .68, s * .68, s * .08)
        c.rect((122, 172, 164), s * .16, s * .16, s * .68, s * .68, s * .08,
               s * .035)
        for q in range(4):
            u = s * (.29 + .14 * q)
            for a, b in (((u - s * .035, s * .255), (u + s * .035, s * .255)),
                         ((u - s * .035, s * .745), (u + s * .035, s * .745)),
                         ((s * .255, u - s * .035), (s * .255, u + s * .035)),
                         ((s * .745, u - s * .035), (s * .745, u + s * .035))):
                c.line((250, 244, 226), a, b, s * .035)
        c.poly((250, 244, 226), star_points(m, m, s * .13, .45, 4))
    elif name == 'glue':                    # paste pot with its brush
        c.line((176, 116, 66), (s * .62, s * .34), (s * .86, s * .06),
               s * .075)
        c.poly(HONEY, [(s * .50, s * .30), (s * .66, s * .40),
                       (s * .52, s * .52), (s * .42, s * .44)])
        c.rect((92, 134, 190), s * .16, s * .46, s * .62, s * .42, s * .16)
        c.rect((244, 246, 248), s * .16, s * .55, s * .62, s * .22, s * .02)
        for q in range(3):
            c.petal((92, 134, 190), s * (.31 + .16 * q), s * .75,
                    -math.pi / 2, s * .16, s * .12)
        c.ellipse((70, 106, 160), s * .47, s * .47, s * .31, s * .085)
        c.ellipse(HONEY, s * .47, s * .465, s * .26, s * .06)
        c.rect(HONEY, s * .24, s * .46, s * .10, s * .20, s * .05)
    elif name == 'lamp':                    # lantern on a hook
        c.arc(ink, m, s * .16, s * .09, math.pi, 2 * math.pi, s * .045)
        c.rect(AMBER, s * .34, s * .17, s * .32, s * .08, s * .03)
        c.ellipse(RED, m, s * .47, s * .33, s * .235)
        c.ellipse((255, 176, 92), m, s * .47, s * .21, s * .235)
        c.ellipse((255, 232, 150), m, s * .47, s * .09, s * .235)
        c.rect(AMBER, s * .34, s * .68, s * .32, s * .08, s * .03)
        for q in (-1, 0, 1):
            c.line(AMBER, (m + q * s * .08, s * .76),
                   (m + q * s * .08, s * (.90 if q else .95)), s * .04)
    elif name == 'pencil':
        c.poly((246, 172, 48), [(s * .62, s * .12), (s * .86, s * .36),
                                (s * .38, s * .84), (s * .14, s * .60)])
        c.poly((255, 226, 190), [(s * .14, s * .60), (s * .38, s * .84),
                                 (s * .08, s * .92)])
        c.poly(ink, [(s * .14, s * .78), (s * .22, s * .87), (s * .08, s * .92)])
        c.line((222, 72, 68), (s * .66, s * .16), (s * .82, s * .32), s * .10)
    elif name == 'eraser':
        c.poly((240, 150, 150), [(s * .52, s * .14), (s * .90, s * .44),
                                 (s * .66, s * .72), (s * .28, s * .42)])
        c.poly((250, 246, 238), [(s * .28, s * .42), (s * .66, s * .72),
                                 (s * .50, s * .88), (s * .12, s * .60)])
        c.line(ink, (s * .30, s * .93), (s * .92, s * .93), s * .05)
    elif name == 'copy':
        c.rect(ink, s * .30, s * .12, s * .50, s * .58, s * .08, s * .08)
        c.rect(ink, s * .16, s * .30, s * .50, s * .58, s * .08)
    elif name == 'share':
        c.line(ink, (s * .28, s * .52), (s * .72, s * .26), s * .08)
        c.line(ink, (s * .28, s * .52), (s * .72, s * .78), s * .08)
        for x, y in ((.26, .52), (.74, .25), (.74, .79)):
            c.circle(ink, s * x, s * y, s * .135)
    elif name == 'paste':
        c.rect(ink, s * .18, s * .16, s * .64, s * .72, s * .08, s * .08)
        c.rect(ink, s * .36, s * .08, s * .28, s * .16, s * .05)
        c.line(ink, (m, s * .36), (m, s * .66), s * .08)
        c.poly(ink, [(m - s * .15, s * .56), (m + s * .15, s * .56),
                     (m, s * .76)])
    elif name == 'bin':
        c.rect(ink, s * .16, s * .20, s * .68, s * .09, s * .04)
        c.rect(ink, s * .40, s * .11, s * .20, s * .10, s * .03)
        c.poly(ink, [(s * .23, s * .35), (s * .77, s * .35), (s * .70, s * .90),
                     (s * .30, s * .90)])
    elif name == 'moon':
        c.circle((255, 226, 148), m, m, s * .34)
        c.circle((74, 62, 104), m + s * .15, m - s * .09, s * .27)
    elif name == 'redo':
        c.arc(ink, m - s * .02, m + s * .04, s * .25, math.pi * .45,
              math.pi * 1.85, s * .10)
        c.poly(ink, [(s * .90, s * .40), (s * .56, s * .44),
                     (s * .76, s * .14)])
    elif name == 'explain':
        c.circle(ink, m, m, s * .36, s * .09)
        c.rect(ink, m - s * .05, s * .45, s * .10, s * .24, s * .03)
        c.circle(ink, m, s * .345, s * .06)
    elif name == 'knot':                    # difficulty mark
        for q in range(4):
            c.petal(RED, m, m, math.pi / 4 + q * math.pi / 2, s * .42, s * .30)
        c.circle((255, 224, 150), m, m, s * .10)
    elif name == 'undo':
        c.arc(ink, m + s * .02, m + s * .04, s * .25, -math.pi * .85,
              math.pi * .55, s * .10)
        c.poly(ink, [(s * .10, s * .40), (s * .44, s * .44), (s * .24, s * .14)])
    elif name == 'restart':
        c.arc(ink, m, m, s * .27, -math.pi * .35, math.pi * 1.35, s * .10)
        c.poly(ink, [(s * .90, s * .36), (s * .58, s * .38), (s * .68, s * .08)])
    elif name == 'hint':                    # paper lamp
        c.circle((255, 206, 84), m, s * .40, s * .27)
        c.rect((255, 206, 84), m - s * .13, s * .52, s * .26, s * .16)
        c.rect(ink, m - s * .13, s * .69, s * .26, s * .07, s * .03)
        c.rect(ink, m - s * .09, s * .79, s * .18, s * .07, s * .03)
        c.petal((255, 250, 226), m, s * .56, -math.pi / 2, s * .30, s * .18)
    elif name == 'menu':
        for k in range(3):
            c.line(ink, (s * .24, s * (.28 + .22 * k)),
                   (s * .76, s * (.28 + .22 * k)), s * .10)
    elif name == 'rec':
        c.circle((222, 72, 68), m, m, s * .27)
    elif name == 'stop':
        c.rect((222, 72, 68), s * .27, s * .27, s * .46, s * .46, s * .07)
    elif name in ('next', 'prev'):
        d = 1 if name == 'next' else -1
        c.curve(ink, [(m - d * s * .12, s * .22), (m + d * s * .16, m),
                      (m - d * s * .12, s * .78)], s * .13)
    elif name == 'lock':
        c.arc(ink, m, s * .42, s * .17, math.pi, 2 * math.pi, s * .08)
        c.rect(ink, m - s * .21, s * .42, s * .08, s * .10)
        c.rect(ink, m + s * .13, s * .42, s * .08, s * .10)
        c.rect(AMBER, s * .22, s * .46, s * .56, s * .40, s * .08)
        c.circle(ink, m, s * .62, s * .055)
        c.line(ink, (m, s * .62), (m, s * .74), s * .05)
    out = c.done()
    if name in ('pull', 'bomb', 'anchor', 'swap', 'fan', 'dye', 'patch',
                'glue', 'lamp', 'hint', 'lock', 'knot'):
        out = bordered(out, max(1, s * .035))
    return out


HONEY = (255, 224, 150)


@cached
def strap(t, upright):
    """The strip of pasted paper that holds two boxes together."""
    a, b = t * .56, t * .23
    c = Canvas(int(a), int(b), base=HONEY)
    n = 4                                  # pinked ends
    left = [(a * (.02 if k % 2 else .11), b * (.06 + .88 * k / (2.0 * n)))
            for k in range(2 * n + 1)]
    c.poly(HONEY, left + [(a - x, y) for x, y in reversed(left)])
    for y in (.27, .73):
        c.line((226, 132, 72), (a * .17, b * y), (a * .83, b * y),
               max(1, t * .022))
    for k in range(3):
        c.poly((222, 72, 68), star_points(a * (.32 + .18 * k), b * .5,
                                          b * .17, .45, 4))
    out = bordered(c.done(), max(1, t * .018), (128, 78, 44))
    return pygame.transform.rotate(out, 90) if upright else out


@cached
def lamp_post(t):
    """A lantern hung up on the board, on a bent bamboo stick."""
    w, h = int(t * .62), int(t * 1.24)
    c = Canvas(w, h, base=CREAM)
    wood = (150, 104, 62)
    c.curve(wood, [(w * .86, h * .97), (w * .84, h * .50), (w * .74, h * .16),
                   (w * .40, h * .08)], t * .06)
    c.line(wood, (w * .40, h * .08), (w * .40, h * .20), t * .025)
    m, y = w * .40, h * .42
    c.rect(AMBER, m - t * .11, h * .19, t * .22, t * .06, t * .02)
    c.ellipse(RED, m, y, t * .22, t * .21)
    c.ellipse((255, 176, 92), m, y, t * .15, t * .21)
    c.ellipse((255, 236, 164), m, y, t * .07, t * .21)
    c.rect(AMBER, m - t * .11, y + t * .19, t * .22, t * .06, t * .02)
    for q in (-1, 0, 1):
        c.line(AMBER, (m + q * t * .05, y + t * .25),
               (m + q * t * .05, y + t * (.38 if q else .43)), t * .028)
    return bordered(c.done(), max(1, t * .024))


@cached
def star(size, on=True, dark=False):
    s = int(size)
    c = Canvas(s, s, base=CREAM)
    m = s / 2.0
    col = GOLD if on else ((92, 84, 108) if dark else (226, 208, 188))
    c.poly(shade(col, -.25), star_points(m, m + s * .07, s * .44, .5))
    c.poly(col, star_points(m, m + s * .03, s * .44, .5))
    if on:
        c.poly(shade(col, .45), star_points(m, m + s * .03, s * .22, .5))
        return bordered(c.done(), max(1, s * .03))
    return c.done()


# ---------------------------------------------------------- things in the air

@cached
def flake(kind, s, frame):
    """Small drifting scraps, 12 frames of tumbling."""
    c = Canvas(s, s, ss=3, base=CREAM)
    m = s / 2.0
    a = frame * 2 * math.pi / 12
    thin = .35 + .65 * abs(math.cos(a / 2))
    if kind == 'petal':
        c.petal((246, 130, 130), m - math.cos(a) * s * .4,
                m - math.sin(a) * s * .4, a, s * .8, s * .55 * thin)
    elif kind == 'leaf':
        x, y = m - math.cos(a) * s * .42, m - math.sin(a) * s * .42
        c.petal((122, 178, 96), x, y, a, s * .84, s * .42 * thin)
        c.line((84, 138, 72), (x, y), (m + math.cos(a) * s * .3,
                                       m + math.sin(a) * s * .3), s * .05)
    elif kind == 'snow':
        for k in range(3):
            b = a / 4 + k * math.pi / 3
            dx, dy = math.cos(b) * s * .42, math.sin(b) * s * .42
            c.line((255, 255, 255), (m - dx, m - dy), (m + dx, m + dy),
                   s * .11)
    elif kind == 'firefly':
        k = .5 + .5 * math.sin(a)
        for q in range(4, 0, -1):
            c.circle((236, 240, 140, int(26 + 34 * k)), m, m, s * .11 * q)
        c.circle((255, 252, 200), m, m, s * .09)
    elif kind == 'star':
        r = s * (.26 + .2 * abs(math.sin(a / 2)))
        c.poly((255, 226, 148), star_points(m, m, r, .4, 4))
    else:
        w = s * .34 * thin
        ca, sa = math.cos(a), math.sin(a)
        pts = [(-s * .34, -w), (s * .34, -w), (s * .34, w), (-s * .34, w)]
        c.poly((250, 196, 96), [(m + x * ca - y * sa, m + x * sa + y * ca)
                                for x, y in pts])
    return c.done()


@cached
def cloud(w, color, back):
    """Auspicious cloud: overlapping scrolls."""
    h = int(w * .5)
    c = Canvas(w, h, ss=3, base=color)
    lumps = ((.22, .66, .17), (.42, .46, .24), (.64, .52, .21), (.80, .68, .15))
    c.rect(color, w * .10, h * .66, w * .82, h * .28, h * .14)
    for x, y, r in lumps:
        c.circle(color, w * x, h * y + h * .06, w * r * .92)
    for x, y, r in lumps[1:3]:
        c.arc(back, w * x, h * y + h * .10, w * r * .52, math.pi * .75,
              math.pi * 2.25, w * .018)
        c.arc(back, w * x + w * r * .14, h * y + h * .14, w * r * .26,
              math.pi * .9, math.pi * 2.4, w * .016)
    out = textured(c.done())
    out.fill(tuple(color) + (0,), pygame.Rect(0, int(h * .94), w, h))
    return out


@cached
def lantern(w, color):
    """Hanging decoration."""
    h = int(w * 1.9)
    c = Canvas(w, h, ss=3, base=CREAM)
    m = w / 2.0
    c.line((120, 74, 60), (m, 0), (m, h * .20), w * .03)
    c.rect(GOLD, m - w * .19, h * .17, w * .38, h * .05, w * .03)
    c.ellipse(color, m, h * .40, w * .44, h * .20)
    c.ellipse(shade(color, .22), m, h * .40, w * .25, h * .20)
    c.ellipse(color, m, h * .40, w * .11, h * .20)
    c.rect(GOLD, m - w * .19, h * .575, w * .38, h * .05, w * .03)
    for k in range(5):
        x = m + (k - 2) * w * .07
        c.line(GOLD, (x, h * .62), (x, h * (.86 if k % 2 else .92)), w * .035)
    return bordered(textured(c.done()), max(1, w * .02))
