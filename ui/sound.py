# -*- coding: utf-8 -*-
"""
Sounds, computed at start-up.  Like the pictures, there is no file on disk.

Two kinds of voice cover everything: paper (short filtered noise: steps,
scrapes, tears, flaps) and plucked strings (Karplus-Strong, tuned to a
pentatonic scale, so any two notes that happen to overlap get along).  Each
box that lights up plays the next note of the scale; the last one of a level
is heard as the end of a phrase, not as one more beep.

A machine without a sound device just gets silence.
"""

import array
import math
import random

import pygame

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
            raw = array.array('h', [raw[int(i * step)] for i in
                                    range(int(len(raw) / step))])
        if self.channels > 1:
            raw = array.array('h', [v for v in raw
                                    for _ in range(self.channels)])
        return pygame.mixer.Sound(buffer=raw.tobytes())

    def warm(self, budget=1):
        """Build a few sounds per frame, so that nothing ever waits."""
        if not self.ok:
            return
        for name in self.recipes:
            if name not in self.bank:
                self.bank[name] = self._build(name)
                budget -= 1
                if budget <= 0:
                    return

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
