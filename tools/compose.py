# -*- coding: utf-8 -*-
"""
Compose the background music.

    python -m fangcun.tools.compose [--only NAME] [--wav DIR]

Writes ui/assets/music/*.ogg.  A tool for whoever changes the music: players
only ever get the finished files, and the game itself needs neither numpy nor
ffmpeg, both of which this does.

The tunes are written out below in numbered notation (jianpu) and played by
a few synthesised instruments: a plucked string (Karplus-Strong), a bamboo
flute, a bell, a soft drone and some wood.  Everything uses the five notes
the sound effects are tuned to (d e f# a b, see ui/sound.py), so a box that
lights up is always in key.

Each piece is laid out on a ring, not on a line: whatever still rings at the
end is added to the beginning, and so is the reverberation.  That is why the
loop has no seam.
"""

import argparse
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'ui', 'assets', 'music')
RATE = 44100
D4 = 293.66
STEPS = {1: 0, 2: 2, 3: 4, 5: 7, 6: 9}          # the pentatonic scale

# what the left hand plays under a bar: scale degrees, low to high
CHORDS = {'I': (1, 5, 11, 13), 'vi': (6 - 10, 3, 6, 11), 'V': (5 - 10, 2, 5, 12),
          'ii': (2, 6, 12, 15), 'iii': (3 - 10, 6 - 10, 3, 6)}


def semitones(degree):
    """Scale degree to semitones; every ten degrees is an octave."""
    octave, step = divmod(degree, 10)
    return 12 * octave + STEPS[step]


def parse(tune):
    """[(beat, length, degree)] and the number of beats.

    Digits are scale degrees, 0 a rest, ' an octave up, a comma an octave
    down, _ half a beat, - holds the note one more beat, | is for the eye."""
    out, at = [], 0.0
    for tok in tune.replace('|', ' | ').split():
        if tok == '|':
            if at % 4:
                raise ValueError('bar ends on beat %s in %s' % (at, tune))
            continue
        if tok == '-':
            b, n, d = out[-1]
            out[-1] = (b, n + 1.0, d)
            at += 1.0
            continue
        length = .5 if '_' in tok else 1.0
        degree = int(tok[0])
        if degree:
            degree += 10 * (tok.count("'") - tok.count(','))
            out.append((at, length, degree))
        else:
            out.append((at, length, None))
        at += length
    return [n for n in out if n[2] is not None], at


# ------------------------------------------------------------- instruments

def fade(n, tail):
    env = np.ones(n)
    k = min(n, int(RATE * tail))
    env[n - k:] = np.cos(np.linspace(0, np.pi / 2, k)) ** 2
    return env


def string(freq, seconds, rng, bright=.5, damp=.996):
    """Karplus-Strong, one period at a time.  Rendered on a whole number of
    samples per period and then stretched to the exact pitch."""
    size = max(4, int(round(RATE / freq)) - 1)
    n = int(RATE * seconds)
    ring = rng.uniform(-1, 1, size)
    for _ in range(int(6 - 5 * bright)):
        ring = (ring + np.roll(ring, 1)) / 2
    pick = max(1, int(size * .22))               # where it is plucked
    ring = ring - np.roll(ring, pick)
    ring -= ring.mean()
    out = np.empty(n + 2 * size)
    keep = damp ** (440.0 / freq) if freq < 440 else damp
    for at in range(0, len(out), size):
        part = out[at:at + size]
        part[:] = ring[:len(part)]
        ring = keep * (.5 * ring + .5 * np.roll(ring, 1))
    # averaging neighbours delays by half a sample per period
    true = RATE / (size + .5)
    pos = np.arange(n) * freq / true
    pos = pos[pos < len(out) - 1]
    got = np.zeros(n)
    got[:len(pos)] = np.interp(pos, np.arange(len(out)), out)
    got *= fade(n, .25)
    k = int(RATE * .002)
    got[:k] *= np.linspace(0, 1, k)
    return got / max(1e-9, np.abs(got).max())


def flute(freq, seconds, rng, low=False):
    n = int(RATE * (seconds + .16))
    t = np.arange(n) / RATE
    late = np.clip((t - .28) / .5, 0, 1)         # vibrato comes in later
    bend = -.35 * np.exp(-t / .035)              # blown into tune
    vib = .16 * late * np.sin(2 * np.pi * 4.9 * t + rng.uniform(0, 6))
    phase = 2 * np.pi * np.cumsum(freq * 2 ** ((vib + bend) / 12)) / RATE
    parts = ((1, 1.0), (2, .20), (3, .11), (4, .03)) if low else \
        ((1, 1.0), (2, .34), (3, .16), (4, .07), (5, .03))
    tone = sum(a * np.sin(k * phase) for k, a in parts)
    breath = np.convolve(rng.normal(0, 1, n), np.ones(9) / 9, 'same')
    env = np.clip(t / .07, 0, 1) ** 1.3
    env *= 1 - .22 * np.clip(t / max(.2, seconds), 0, 1)
    off = np.clip((seconds + .14 - t) / .14, 0, 1)
    return (tone + .05 * breath) * env * off * .7


def bell(freq, seconds, rng):
    t = np.arange(int(RATE * seconds)) / RATE
    out = np.zeros(len(t))
    for ratio, amp, life in ((1, 1, 1), (2.0, .5, .7), (2.99, .28, .45),
                             (4.21, .14, .25), (5.43, .08, .16)):
        if freq * ratio < RATE * .4:
            out += amp * np.sin(2 * np.pi * freq * ratio * t) * \
                np.exp(-t / (life * seconds * .28))
    out[:60] *= np.linspace(0, 1, 60)
    return out * fade(len(t), .2) * .6


def drone(freq, seconds, rng):
    t = np.arange(int(RATE * (seconds + 1.2))) / RATE
    out = np.zeros(len(t))
    for k, a in ((1, 1.0), (2, .30), (3, .10)):
        for off in (-.9, .9):                    # two of them, slightly apart
            out += a * np.sin(2 * np.pi * (freq * k + off * .35) * t
                              + rng.uniform(0, 6))
    swell = np.clip(t / 1.2, 0, 1) * np.clip((t[-1] - t) / 1.2, 0, 1)
    return out * np.sin(swell * np.pi / 2) ** 2 * .3


def wood(pitch, rng):
    t = np.arange(int(RATE * .16)) / RATE
    out = np.sin(2 * np.pi * pitch * t) * np.exp(-t / .022)
    out += .5 * np.sin(2 * np.pi * pitch * 2.62 * t) * np.exp(-t / .010)
    return out * .7


def drum(rng, deep=78.0):
    t = np.arange(int(RATE * .55)) / RATE
    f = deep * (1 + .7 * np.exp(-t / .03))
    out = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t / .16)
    skin = np.convolve(rng.normal(0, 1, len(t)), np.ones(24) / 24, 'same')
    return out + skin * np.exp(-t / .02) * .5


# ----------------------------------------------------------------- the ring

class Ring(object):
    """One loop.  Whatever is written past the end lands at the start."""

    def __init__(self, beats, bpm, seed):
        self.beat = 60.0 / bpm
        self.n = int(round(beats * self.beat * RATE))
        self.dry = np.zeros((self.n, 2))
        self.wet = np.zeros((self.n, 2))
        self.rng = np.random.default_rng(seed)

    def add(self, beat, sound, gain, pan=0.0, send=.3, loose=.010):
        """pan -1..1; send: how much goes to the hall; loose: nobody plays
        exactly on the beat."""
        at = int((beat * self.beat + self.rng.uniform(0, loose)) * RATE)
        gain *= self.rng.uniform(.88, 1.06)
        left, right = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1)
                                                            * np.pi / 4)
        pair = np.stack([sound * left, sound * right], 1) * gain
        at %= self.n
        while len(pair):
            k = min(len(pair), self.n - at)
            self.dry[at:at + k] += pair[:k]
            self.wet[at:at + k] += pair[:k] * send
            pair, at = pair[k:], 0

    def echo(self, beats, gain):
        """A repeat on the other side, for the pieces that want one."""
        d = int(beats * self.beat * RATE)
        turned = np.roll(self.dry, d, 0)[:, ::-1] * gain
        self.dry += turned + np.roll(turned, d, 0)[:, ::-1] * gain

    def finish(self, room=1.7, loud=.085):
        """The hall, as a circular convolution, then a gentle high cut: this
        is to be thought to, not listened to.  All pieces come out equally
        loud, so that changing chapters never means reaching for a knob."""
        m = min(self.n, int(RATE * room * 1.6))
        t = np.arange(m) / RATE
        out = self.dry.copy()
        for ch in (0, 1):
            hall = self.rng.normal(0, 1, m) * np.exp(-t * 6.0 / room)
            hall *= np.clip(t / .012, 0, 1)
            hall = np.convolve(hall, np.ones(7) / 7, 'same')
            hall /= np.sqrt((hall ** 2).sum())
            out[:, ch] += np.fft.irfft(np.fft.rfft(self.wet[:, ch])
                                       * np.fft.rfft(hall, self.n), self.n)
        f = np.fft.rfftfreq(self.n, 1.0 / RATE)
        cut = 1 / np.sqrt(1 + (f / 5200.0) ** 4)
        cut *= 1 / np.sqrt(1 + (38.0 / np.maximum(f, 1e-3)) ** 4)
        for ch in (0, 1):
            out[:, ch] = np.fft.irfft(np.fft.rfft(out[:, ch]) * cut, self.n)
        k = int(RATE * .4)
        blocks = (out[:self.n // k * k].reshape(-1, k, 2) ** 2).mean((1, 2))
        blocks = np.sort(blocks)[len(blocks) // 3:]
        out *= loud / np.sqrt(blocks.mean())
        return np.tanh(out * 1.1) / 1.1          # round off the few peaks


# ---------------------------------------------------------- playing styles

def hz(degree):
    return D4 * 2 ** (semitones(degree) / 12.0)


def sing(ring, tune, start, voice, gain, pan=0.0, up=0, send=.45):
    """The melody on a sustained voice, a little breath between notes."""
    for beat, length, degree in parse(tune)[0]:
        sec = length * ring.beat
        ring.add(start + beat, voice(hz(degree + up), sec * .97, ring.rng),
                 gain, pan, send, .012)


def pick(ring, tune, start, gain, pan=0.0, up=0, ring_for=2.6, bright=.55,
         send=.3, grace=.18):
    """The melody on a string.  Long notes are sometimes led into from the
    note below, the way a zither player slides into them."""
    for beat, length, degree in parse(tune)[0]:
        if length >= 1.5 and ring.rng.random() < grace:
            low = {1: 6 - 10, 2: 1, 3: 2, 5: 3, 6: 5}[degree % 10] \
                + degree // 10 * 10
            ring.add(start + beat - .16, string(hz(low + up), .5, ring.rng,
                                                bright), gain * .55, pan, send)
        ring.add(start + beat, string(hz(degree + up),
                                      min(ring_for, length * ring.beat + 1.6),
                                      ring.rng, bright), gain, pan, send)


def broken(ring, chords, start, gain, figure, down=10, pan=-.25, bright=.3):
    """Broken chords, a figure of eighths per bar: 0..3 picks a chord note,
    a dot is a rest."""
    for bar, name in enumerate(chords.split()):
        for k, ch in enumerate(figure):
            if ch == '.':
                continue
            d = CHORDS[name][int(ch)] - down
            ring.add(start + bar * 4 + k * 4.0 / len(figure),
                     string(hz(d), 2.4, ring.rng, bright, .997),
                     gain * (1.15 if k == 0 else .85), pan, .22)


def floor(ring, chords, start, gain, down=20, every=4):
    """A held low note under every bar."""
    for bar, name in enumerate(chords.split()):
        d = CHORDS[name][0] - down
        ring.add(start + bar * 4, drone(hz(d), every * ring.beat, ring.rng),
                 gain, 0, .2, 0)


def knock(ring, bars, start, pattern, gain, pan=.35):
    """x high wood, o low wood, D drum; one bar of the pattern repeats."""
    for bar in range(bars):
        for k, ch in enumerate(pattern):
            if ch == '.':
                continue
            snd = drum(ring.rng) if ch == 'D' else \
                wood(980 if ch == 'x' else 660, ring.rng)
            ring.add(start + bar * 4 + k * 4.0 / len(pattern), snd,
                     gain * (1.6 if ch == 'D' else 1), 0 if ch == 'D' else pan,
                     .35)


# ------------------------------------------------------------- the pieces

def spring():
    """Title page: a walk through a paper garden."""
    a = ("3 5_ 6_ 5 - | 3 2_ 3_ 1 - | 2 3_ 5_ 6 5_ 3_ | 2 - - 0 |"
         "3 5_ 6_ 1' - | 6 5_ 6_ 3 - | 2 3_ 5_ 3_ 2_ 1_ 6,_ | 1 - - 0")
    b = ("6 1'_ 6_ 5 6 | 3 5_ 3_ 2 - | 1_ 2_ 3 5 6_ 5_ | 3 - - 0 |"
         "6 1'_ 2'_ 1' 6 | 5 6_ 5_ 3 2 | 3_ 5_ 2_ 3_ 6, 2 | 1 - - 0")
    under = ("I vi ii V I vi V I", "vi I vi I vi I V I")
    r = Ring(4 * 34, 84, 1)
    broken(r, 'I V', 0, .34, '01232123')
    for k, at in enumerate((8, 72)):
        broken(r, under[0] + ' ' + under[1], at, .32, '01232123')
        floor(r, under[0] + ' ' + under[1], at, .16)
        if k == 0:
            pick(r, a, at, .55, .2)
            sing(r, b, at + 32, flute, .23, .1)
        else:
            sing(r, a, at, flute, .23, .1)
            pick(r, b, at + 32, .55, .2)
            sing(r, "0 0 0 0 | 0 0 5 3 | 0 0 0 0 | 5 6 5 0 | 0 0 0 0 |"
                    "0 0 1 2 | 0 0 0 0 | 3 5 3 0", at + 32, flute, .13, -.3)
    return r.finish()


def cutting():
    """The first chapters: quiet hands at work."""
    a = ("5 3_ 5_ 6 - | 5 3_ 2_ 3 - | 1 2_ 3_ 5 3 | 2 - - - |"
         "5 3_ 5_ 6 1' | 6 5_ 3_ 2 - | 3 2_ 1_ 6, 2 | 1 - - -")
    b = ("1' - 6_ 5_ 6 | 5 3 5 - | 6 - 5_ 3_ 5 | 3 2 - - |"
         "1 2 3 5 | 6_ 5_ 6_ 1'_ 5 - | 3 5_ 2_ 3 1 | 1 - - -")
    under = "I vi I V I ii V I vi I vi V I vi V I"
    r = Ring(4 * 26, 72, 2)
    broken(r, under + ' ' + 'I vi I V I ii V I I V', 0, .30, '0.2.1.3.')
    pick(r, a, 0, .55, .2)
    sing(r, b, 32, lambda f, s, g: flute(f, s, g, True), .17, .05)
    pick(r, a, 64, .50, .2, 10, 2.0, .7)
    sing(r, "0 0 0 0 | 6 - 5 - | 0 0 0 0 | 5 - - 0 | 0 0 0 0 | 2 - 3 - |"
            "0 0 0 0 | 5 - - 0", 64, lambda f, s, g: flute(f, s, g, True),
         .12, -.3)
    floor(r, under + ' I vi I V I ii V I I V', 0, .13)
    return r.finish()


def clever():
    """Tools and pinwheels: something small is ticking and turning."""
    a = ("5,_ 5_ 3_ 5_ 6_ 5_ 3 | 2_ 3_ 5_ 3_ 2 0 | 5,_ 5_ 3_ 5_ 6_ 1'_ 6 |"
         "5 0 5 0 | 1'_ 6_ 5_ 6_ 3 0 | 5_ 3_ 2_ 3_ 1 0 |"
         "2_ 3_ 2_ 1_ 6,_ 1_ 2 | 5, - - 0")
    b = ("3 3_ 5_ 2 - | 3 3_ 5_ 6 - | 1'_ 1'_ 6_ 5_ 6 5 | 3_ 5_ 2 - 0 |"
         "3 3_ 5_ 2 - | 3 5_ 6_ 1' - | 6_ 5_ 3_ 5_ 2_ 3_ 1 | 5, - - 0")
    ua, ub = "V ii V V vi I ii V", "iii V I V iii I ii V"
    r = Ring(4 * 34, 96, 3)
    line = ' '.join((ua, ub, ua, ub, 'V V'))
    broken(r, line, 0, .30, '0.21.123', bright=.2)
    knock(r, 34, 0, 'x..o..x.', .10)
    knock(r, 8, 64, '.x......', .07, -.4)
    pick(r, a, 0, .50, .2, 0, 1.4, .6, grace=0)
    sing(r, b, 32, flute, .19, .1)
    pick(r, a, 64, .46, .25, 10, 1.1, .75, grace=0)
    pick(r, b, 96, .50, .2, 0, 1.6, .6)
    sing(r, "0 0 0 0 | 5 - 3 - | 0 0 0 0 | 2 - - 0 | 0 0 0 0 | 6 - 5 - |"
            "0 0 0 0 | 2 - - 0", 96, flute, .12, -.3)
    return r.finish(1.2)


def lantern():
    """Night: one light, and how far it reaches."""
    a = ("6, - 1 2 | 3 - - - | 2 3_ 2_ 1 6, | 6, - - 0 |"
         "6, - 1 2 | 3 - 5 6 | 5_ 3_ 2 3 - | 6, - - 0")
    b = ("6 - 5_ 3_ 5 | 3 - - 2 | 1 2_ 3_ 2 1 | 6, - - 0 |"
         "3 - 5 6 | 1' - 6 5 | 3_ 5_ 3_ 2_ 1 2 | 6, - - 0")
    ua, ub = "vi iii ii vi vi I iii vi", "vi iii ii vi iii I V vi"
    r = Ring(4 * 20, 58, 4)

    def xiao(f, s, g):
        return flute(f, s, g, True)
    floor(r, ' '.join(('vi vi', ua, ub, 'vi vi')), 0, .30, 10)
    broken(r, ' '.join(('vi vi', ua, ub, 'vi vi')), 0, .24, '0..2..1.', 10)
    sing(r, a, 8, xiao, .24, -.1, send=.7)
    sing(r, b, 40, xiao, .24, -.1, send=.7)
    for beat, d in ((2, 16), (5.5, 13), (15, 15), (27, 12), (39, 16),
                    (47, 13), (59, 16), (66, 15), (73, 13), (75.5, 16),
                    (78, 12)):
        r.add(beat, bell(hz(d), 3.6, r.rng), .13, r.rng.uniform(-.6, .6), .8)
    return r.finish(2.6)


def answering():
    """Gates, echoes and flaps: every phrase is answered from afar."""
    a = ("2 - 3_ 5_ 6 | 5 - - 0 | 3 - 2_ 3_ 5 | 2 - - 0 |"
         "6 - 5_ 6_ 1' | 6 - - 0 | 5 3 2 1 | 2 - - 0")
    b = ("6, - 1 2 | 3 - - 0 | 5 - 3 2 | 1 - - 0 |"
         "6, 1 2 3 | 5 - 6 - | 3 - 5_ 3_ 1 | 2 - - 0")
    ua, ub = "ii V iii ii vi vi I ii", "vi iii V I vi V iii ii"
    r = Ring(4 * 26, 76, 5)
    line = ' '.join((ua, ub, ua, 'ii ii'))
    broken(r, line, 0, .27, '01213121', 10, bright=.25)
    pick(r, a, 0, .42, .3, 0, 2.6, .6)
    r.echo(1.5, .34)
    floor(r, line, 0, .17)
    knock(r, 24, 0, 'o.....x.', .07)
    sing(r, b, 32, lambda f, s, g: flute(f, s, g, True), .19, -.05)
    for beat, length, d in parse(a)[0]:
        r.add(64 + beat, bell(hz(d + 10), 2.6, r.rng), .20, .2, .7)
    return r.finish(2.1)


def scroll():
    """The last chapters: the whole scroll unrolled."""
    a = ("1 1_ 2_ 3 5 | 6 - 5 - | 3 3_ 5_ 6 1' | 5 - - 0 |"
         "6 6_ 1'_ 2' 1' | 6 5 3 - | 2 3 5_ 6_ 3_ 2_ | 1 - - 0")
    b = ("1' - 2'_ 1'_ 6 | 5 - 3 - | 6 - 1'_ 6_ 5 | 3 - - 0 |"
         "2' - 1'_ 2'_ 3' | 1' - 6 - | 5_ 6_ 1'_ 6_ 5_ 3_ 2 | 1 - - 0")
    ua, ub = "I vi iii V vi I V I", "vi I vi iii V vi V I"
    r = Ring(4 * 34, 88, 6)
    line = ' '.join((ua, ub, ua, ub, 'I V'))
    broken(r, line, 0, .30, '01231232')
    floor(r, line, 0, .20)
    knock(r, 32, 0, 'D.....D.', .16)
    knock(r, 16, 64, '..x...xx', .06)
    pick(r, a, 0, .55, .2)
    sing(r, b, 32, flute, .21, .1)
    sing(r, a, 64, flute, .20, -.1)
    pick(r, a, 64, .36, .3, 10, 2.0, .7)
    pick(r, b, 96, .52, .2)
    sing(r, b, 96, flute, .15, -.2)
    return r.finish()


PIECES = (('spring', spring), ('cutting', cutting), ('clever', clever),
          ('lantern', lantern), ('answering', answering), ('scroll', scroll))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--wav', default='', help='also keep the raw audio here')
    args = ap.parse_args()
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    for name, fn in PIECES:
        if args.only and name != args.only:
            continue
        pcm = (fn() * 32767).astype('<i2')
        if args.wav:
            pcm.tofile(os.path.join(args.wav, name + '.s16'))
        path = os.path.join(OUT, name + '.ogg')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar',
                        str(RATE), '-ac', '2', '-i', '-', '-ar', '32000',
                        '-c:a', 'libvorbis', '-q:a', '1', '-map_metadata', '-1', path],
                       input=pcm.tobytes(), check=True)
        print('%-10s %5.1f s  %4d kB' % (name, len(pcm) / float(RATE),
                                         os.path.getsize(path) // 1024))


if __name__ == '__main__':
    sys.exit(main())
