# -*- coding: utf-8 -*-
"""
Headless UI smoke test.  Run: python -m fangcun.tools.smoke_ui [--jobs N]

Every scene in both languages must render without text leaving its page, and
every shipped level must be winnable for three stars through the same
controls a player has, with the recorded solution as the player.

Chapters are independent of each other, so they run in parallel.
"""

import argparse
import os
import sys
import tempfile
import traceback
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import pygame

import fangcun.ui.app as app
from fangcun.ui.i18n import CHAPTERS, S

SCENES = ('menu', 'chapters', 'codex', 'settings')


class Probe(object):
    """The real app, with every drawn text checked against the screen."""

    def __init__(self):
        pygame.display.init()
        pygame.font.init()
        # never touch the real save file
        path = os.path.join(tempfile.mkdtemp(), 'save.json')
        app.save_path = lambda: path
        self.g = app.Game(pygame.display.set_mode((app.W, app.H)))
        self.fails = []
        plain = self.g.text

        def text(text, size, color, pos, anchor='topleft', bold=False):
            r = plain(text, size, color, pos, anchor, bold)
            if not self.g.screen.get_rect().contains(r):
                self.fails.append('%s [%s] text off screen: %r at %s'
                                  % (self.g.scene, self.g.lang.code, text, r))
            return r
        self.g.text = text

    def draw(self, what):
        try:
            self.g.update(16)
            self.g.draw()
        except Exception:
            self.fails.append('%s [%s]: %s' % (what, self.g.lang.code,
                                               traceback.format_exc()))


def check_scenes(_):
    p = Probe()
    for key, pair in S.items():
        if len(pair) != 2 or not all(pair):
            p.fails.append('string %s is not bilingual' % key)
    for p.g.lang.code in ('zh', 'en'):
        for scene in SCENES:
            p.g.scene = scene
            for i in range(len(app.ENTRIES) if scene == 'codex' else 1):
                p.g.pick_entry(i)
                p.draw(scene)
            if scene == 'menu':
                p.g.cheat_open = True
                p.draw('cheat')
                p.g.cheat_open = False
                p.g.show_lessons(app.ENTRIES)
                while p.g.lesson is not None:
                    p.draw('lesson')
                    p.g.dismiss_lesson()
    return p.fails, 0


def check_chapter(ch):
    p = Probe()
    g = p.g
    g.scene = 'levels'
    g.chapter_i = g.chapters.index(ch)
    for g.lang.code in ('zh', 'en'):
        p.draw('levels %d' % ch)
    won = 0
    for b in g.chapter_levels(ch):
        tag = g.key_of(b)
        g.start_level(b)
        g.rend.settle()
        for g.lang.code in ('en', 'zh'):
            p.draw(tag)
        g._play_line(list(b.solution), demo=False)
        while g.autoplay:
            g._auto_step()
        g.autoplay = None
        ok = g.won and g.moves == b.par and g.stars_for(g.moves) == 3
        won += ok
        if not ok:
            p.fails.append('%s: won=%s moves=%d par=%d'
                           % (tag, g.won, g.moves, b.par))
        for _ in range(20):
            g.update(100)
        for g.lang.code in ('en', 'zh'):
            p.draw('win ' + tag)
    return p.fails, won


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 1)
    args = ap.parse_args()
    with ProcessPoolExecutor(args.jobs) as pool:
        first = pool.submit(check_scenes, 0)
        results = list(pool.map(check_chapter, sorted(CHAPTERS)))
        results.append(first.result())
    fails = [f for r in results for f in r[0]]
    print('levels finished for three stars: %d' % sum(r[1] for r in results))
    if fails:
        print('\nFAILURES %d' % len(fails))
        for f in fails[:12]:
            print(' - ' + f)
        return 1
    print('UI SMOKE TEST PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
