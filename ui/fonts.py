# -*- coding: utf-8 -*-
"""
Font resolution.

The game ships its own typefaces (both SIL Open Font License, see the
OFL-*.txt files in ui/assets), so Chinese renders the same everywhere
instead of as a row of tofu boxes on machines without a CJK font:

    ZCOOL KuaiLe    Chinese
    Sniglet         digits and Latin letters.  KuaiLe has its own, but its
                    5 reads as an S, and step counts are the one thing on
                    screen that must never be misread.

Should the files be missing -- a build that forgot its data files -- we fall
back to walking a list of system fonts and keep the first one that really
draws a Chinese glyph wider than zero pixels; SysFont happily returns an
object for a name it does not have, so it has to be measured.
"""

import os
import sys

import pygame

BUNDLED = 'ZCOOLKuaiLe-Regular.ttf'
LATIN = 'Sniglet-Regular.ttf'
LATIN_SCALE = .95             # brings both faces to the same visual size

CANDIDATES = [
    # Windows
    'microsoftyaheiui', 'microsoftyahei', 'msyh', 'simhei', 'simsun',
    'dengxian', 'kaiti',
    # macOS
    'pingfangsc', 'stheitisc', 'hiraginosansgb', 'applesdgothicneo',
    # Linux
    'notosanscjksc', 'notosanscjk', 'wenquanyimicrohei', 'wenquanyizenhei',
    'droidsansfallback', 'arphicukai', 'sourcehansanssc',
]

_PROBE = u'方寸推'          # characters any usable font must have
_cache = {}
_name = None


def asset(name=BUNDLED):
    """Path of a file in ui/assets, running from source or frozen."""
    here = os.path.dirname(os.path.abspath(__file__))
    folders = [os.path.join(here, 'assets')]
    base = getattr(sys, '_MEIPASS', None)
    if base:
        folders.append(os.path.join(base, 'fangcun', 'ui', 'assets'))
        folders.append(os.path.join(base, 'ui', 'assets'))
    for folder in folders:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    return None


def _pick():
    global _name
    if _name is None:
        _name = asset() or ''
        for cand in ([] if _name else CANDIDATES):
            try:
                if pygame.font.SysFont(cand, 24).size(_PROBE)[0] > 12:
                    _name = cand
                    break
            except Exception:
                continue
    return _name


def has_cjk():
    return bool(_pick())


class Mixed(object):
    """Two fonts on one baseline, with the part of pygame's Font interface
    the game uses."""

    def __init__(self, cjk, latin):
        self.cjk, self.latin = cjk, latin
        self.up = max(cjk.get_ascent(), latin.get_ascent())
        self.height = self.up + max(f.get_height() - f.get_ascent()
                                    for f in (cjk, latin))

    def runs(self, text):
        out = []
        for ch in text:
            font = self.latin if ord(ch) < 128 else self.cjk
            if out and (out[-1][0] is font):
                out[-1][1] += ch
            else:
                out.append([font, ch])
        return out

    def size(self, text):
        return sum(f.size(s)[0] for f, s in self.runs(text)), self.height

    def render(self, text, antialias, color):
        out = pygame.Surface((max(1, self.size(text)[0]), self.height),
                             pygame.SRCALPHA)
        out.fill(tuple(color[:3]) + (0,))
        x = 0
        for font, part in self.runs(text):
            img = font.render(part, antialias, color)
            out.blit(img, (x, self.up - font.get_ascent()))
            x += img.get_width()
        return out


def get(size, bold=False):
    key = (size, bold)
    if key not in _cache:
        name = _pick()
        if name.endswith('.ttf'):
            font = pygame.font.Font(name, size)
            font.set_bold(bold)
            latin = asset(LATIN)
            if latin:
                other = pygame.font.Font(latin, int(round(size *
                                                          LATIN_SCALE)))
                other.set_bold(bold)
                font = Mixed(font, other)
        elif name:
            font = pygame.font.SysFont(name, size, bold=bold)
        else:
            font = pygame.font.Font(None, int(size * 1.15))
        _cache[key] = font
    return _cache[key]


def resolved():
    return os.path.basename(_pick()) or '(default)'
