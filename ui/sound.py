# -*- coding: utf-8 -*-
"""
Sounds, computed at start-up, and the music, which is not: a minute and a
half of it would take too long, so tools/compose.py renders it beforehand.

Two kinds of voice cover everything: paper (short filtered noise: steps,
scrapes, tears, flaps) and plucked strings (Karplus-Strong, tuned to a
pentatonic scale, so any two notes that happen to overlap get along).  Each
box that lights up plays the next note of the scale; the last one of a level
is heard as the end of a phrase, not as one more beep.

A machine without a sound device just gets silence.
"""

import array
import math
import os
import random
import threading

import pygame

from . import fonts

RATE = 22050
SCALE = (0, 2, 4, 7, 9, 12, 14, 16, 19, 21)       # gong shang jue zhi yu


def _pack(samples, gain):
    top = max(1e-6, max(abs(v) for v in samples))
    k = 32767.0 * gain / top
    return array.array('h', [int(v * k) for v in samples])


def paper(ms, bright, gain, attack=.08, seed=1):
    """A rustle.  bright 0..1 is how much of the hiss is let through."""
    rng = random.Random(seed)
    n = int(RATE * ms / 1000.0)
    out, low, body = [], 0.0, 0.0
    for i in range(n):
        u = i / float(n)
        env = min(1.0, u / attack) * (1 - u) ** 2.2
        white = rng.uniform(-1, 1)
        low += (white - low) * (.08 + .85 * bright)
        body += (low - body) * .04          # take the rumble out again
        out.append((low - body) * env)
    return _pack(out, gain)


def pluck(note, ms, gain, base=293.66, seed=7):
    """A plucked string, `note` semitones above d1."""
    freq = base * 2 ** (note / 12.0)
    size = max(2, int(RATE / freq))
    rng = random.Random(seed)
    ring = [rng.uniform(-1, 1) for _ in range(size)]
    for _ in range(2):                      # softer finger, rounder tone
        ring = [(ring[k] + ring[k - 1]) * .5 for k in range(size)]
    n = int(RATE * ms / 1000.0)
    out = []
    for i in range(n):
        k = i % size
        v = ring[k]
        ring[k] = (v + ring[(k + 1) % size]) * .4985
        out.append(v * min(1.0, (n - i) / (RATE * .05)))
    return _pack(out, gain)


def thud(ms, freq, gain):
    n = int(RATE * ms / 1000.0)
    return _pack([math.sin(2 * math.pi * freq * (1 - .35 * i / n) * i / RATE)
                  * (1 - i / float(n)) ** 2.5 for i in range(n)], gain)


def mixed(*parts):
    """Overlay [(delay in ms, samples)]."""
    n = max(int(RATE * d / 1000.0) + len(s) for d, s in parts)
    out = [0] * n
    for d, s in parts:
        at = int(RATE * d / 1000.0)
        for i, v in enumerate(s):
            out[at + i] += v
    return array.array('h', [max(-32767, min(32767, v)) for v in out])


def _recipes():
    out = {
        'step': lambda: paper(55, .30, .10, seed=3),
        'step2': lambda: paper(60, .22, .10, seed=4),
        'push': lambda: paper(120, .12, .26, .2, seed=5),
        'bump': lambda: thud(80, 120, .22),
        'slide': lambda: paper(330, .5, .12, .3, seed=8),
        'fall': lambda: mixed((0, paper(160, .2, .24, seed=9)),
                              (90, thud(150, 85, .42))),
        'tear': lambda: paper(210, .9, .20, .02, seed=11),
        'flap': lambda: mixed((0, paper(70, .7, .24, .02, seed=12)),
                              (60, paper(70, .6, .20, .02, seed=13)),
                              (115, paper(90, .5, .16, .02, seed=14))),
        'gate': lambda: thud(130, 160, .22),
        'warp': lambda: mixed((0, pluck(12, 260, .14)),
                              (60, pluck(19, 320, .14))),
        'item': lambda: mixed((0, pluck(7, 260, .16)),
                              (0, paper(120, .7, .12, seed=16))),
        'fan': lambda: paper(460, .35, .30, .35, seed=17),
        'undo': lambda: paper(70, .45, .10, .5, seed=18),
        'click': lambda: paper(38, .55, .20, .05, seed=19),
        'page': lambda: paper(260, .6, .16, .4, seed=20),
        'win': lambda: mixed(*[(110 * k, pluck(n, 1100, .22)) for k, n in
                               enumerate((0, 4, 7, 12, 16, 12, 19))]),
        'star': lambda: pluck(24, 420, .18),
    }
    for k, n in enumerate(SCALE):
        out['light%d' % k] = lambda n=n: pluck(n, 700, .26)
    return out


class Sounds(object):

    def __init__(self, volume=2):
        self.volume = volume               # 0 off, 1 soft, 2 full
        self.recipes = _recipes()
        self.bank = {}
        self.ok = False
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(RATE, -16, 1, 256)
            self.rate, self.bits, self.channels = pygame.mixer.get_init()
            pygame.mixer.set_num_channels(12)
            self.ok = self.bits == -16
        except pygame.error:
            pass

    def _build(self, name):
        raw = self.recipes[name]()
        # the mixer may have been opened at another rate or in stereo
        if self.rate != RATE:
            step = RATE / float(self.rate)
            out, last = [], len(raw) - 1
            for i in range(int(last / step)):
                k = int(i * step)
                u = i * step - k
                out.append(int(raw[k] * (1 - u) + raw[k + 1] * u))
            raw = array.array('h', out)
        if self.channels > 1:
            raw = array.array('h', [v for v in raw
                                    for _ in range(self.channels)])
        return pygame.mixer.Sound(buffer=raw.tobytes())

    def warm(self):
        """Build everything on the side, so that no frame has to wait."""
        def work():
            try:
                for name in self.recipes:
                    if name not in self.bank:
                        self.bank[name] = self._build(name)
            except pygame.error:
                pass                       # the mixer was shut down meanwhile
        if self.ok:
            t = threading.Thread(target=work)
            t.daemon = True
            t.start()

    def play(self, name, gain=1.0):
        if not self.ok or not self.volume:
            return
        snd = self.bank.get(name)
        if snd is None:
            snd = self.bank[name] = self._build(name)
        snd.set_volume(gain * (.4 if self.volume == 1 else .9))
        snd.play()

    def light(self, k):
        self.play('light%d' % min(k, len(SCALE) - 1))


# chapter -> piece; every other page plays the first one
TITLE = 'spring'
PIECES = {1: 'cutting', 2: 'cutting', 3: 'cutting', 4: 'cutting',
          5: 'cutting', 6: 'clever', 7: 'clever', 8: 'lantern', 9: 'clever',
          10: 'clever', 11: 'lantern', 12: 'clever', 13: 'answering',
          14: 'answering', 15: 'answering', 16: 'scroll', 17: 'scroll'}


class Music(object):
    """Background music.  One piece fades out before the next one starts,
    and asking for the piece that is already playing does nothing, so going
    from level to level never interrupts it."""

    FADE = 700.0
    LEVELS = (0.0, .30, .62)

    def __init__(self, volume=2, ok=True):
        self.volume = volume               # 0 off, 1 soft, 2 full
        self.ok = ok
        self.want = None
        self.now = None
        self.level = 0.0                   # 0..1 while fading
        self.missing = set()

    def ask(self, piece):
        self.want = piece

    def tick(self, dt):
        if not self.ok:
            return
        want = self.want if self.volume else None
        if want in self.missing:
            want = None
        try:
            if want != self.now:
                self.level -= dt / self.FADE
                if self.now is None or self.level <= 0:
                    self._start(want)
            elif self.now is not None and self.level < 1:
                self.level = min(1.0, self.level + dt / self.FADE)
            else:
                return
            pygame.mixer.music.set_volume(self.LEVELS[self.volume or 1]
                                          * max(0.0, self.level))
        except pygame.error:
            self.missing.add(want)         # broken or missing: stay silent
            self.now = None

    def set_volume(self, volume):
        self.volume = volume
        if self.ok and volume and self.now:
            pygame.mixer.music.set_volume(self.LEVELS[volume] * self.level)

    def hold(self, still):
        """Quiet while the window is put away."""
        if self.ok and self.now:
            (pygame.mixer.music.pause if still
             else pygame.mixer.music.unpause)()

    def _start(self, piece):
        self.level = 0.0
        pygame.mixer.music.stop()
        self.now = None
        if piece is None:
            return
        path = fonts.asset(os.path.join('music', piece + '.ogg'))
        if path is None:
            self.missing.add(piece)
            return
        pygame.mixer.music.load(path)
        pygame.mixer.music.set_volume(0.0)
        pygame.mixer.music.play(-1)
        self.now = piece
