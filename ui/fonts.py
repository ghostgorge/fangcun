# -*- coding: utf-8 -*-
"""
Font resolution.

pygame's default font has no CJK coverage, so Chinese renders as a row of
tofu boxes.  There is no portable "give me a CJK font" call either, so the
only reliable approach is to walk a per-platform name list and keep the
first one that actually draws a Chinese glyph wider than zero pixels.

The width probe matters: SysFont happily returns a fallback object for a
name it does not have, and that object silently draws tofu.  Asking it to
measure a Chinese character is the cheapest way to catch that.
"""

import pygame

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

_PROBE = u'\u65b9\u5bf8\u63a8'          # the game title characters
_cache = {}
_resolved_name = None
_has_cjk = True


def _pick_name():
    global _resolved_name, _has_cjk
    if _resolved_name is not None:
        return _resolved_name
    available = set()
    try:
        available = set(pygame.font.get_fonts())
    except Exception:
        pass
    for name in CANDIDATES:
        if available and name not in available:
            continue
        try:
            probe = pygame.font.SysFont(name, 24)
            if probe.size(_PROBE)[0] > 12:
                _resolved_name = name
                return name
        except Exception:
            continue
    # last resort: try every name regardless of the enumeration
    for name in CANDIDATES:
        try:
            probe = pygame.font.SysFont(name, 24)
            if probe.size(_PROBE)[0] > 12:
                _resolved_name = name
                return name
        except Exception:
            continue
    _has_cjk = False
    _resolved_name = ''
    return ''


def has_cjk():
    _pick_name()
    return _has_cjk


def get(size, bold=False):
    key = (size, bold)
    if key in _cache:
        return _cache[key]
    name = _pick_name()
    font = None
    if name:
        try:
            font = pygame.font.SysFont(name, size, bold=bold)
        except Exception:
            font = None
    if font is None:
        font = pygame.font.Font(None, int(size * 1.15))
    _cache[key] = font
    return font


def resolved():
    return _pick_name() or '(default)'
