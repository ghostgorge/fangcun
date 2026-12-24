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
from fangcun.levels.workshop import Sheet
from fangcun.ui.i18n import CHAPTERS, S
from fangcun.ui.workshop import TOOLS

SCENES = ('menu', 'chapters', 'codex', 'settings')
# everything the workshop may say in a toast
SAYS = ('shared', 'share_failed', 'import_none', 'import_big', 'w_player',
        'w_goal', 'w_boxes', 'w_colour', 'w_portal', 'w_done', 'check_lost',
        'check_gave_up', 'arrange_none', 'saved', 'migrated_new',
        'migrated_kept')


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


def check_workshop(_):
    p = Probe()
    g = p.g
    for b in ('', '; dark: 2\n; items: glue=1,lamp=2\n'):
        for body in ('#####\n#@$.#\n#####', '#####\n# $.#\n#####',
                     '; par: 12\n; rating: 1700\n#####\n#@*E#\n#####',
                     '; theme: 17\n########\n#@$1 .r#\n########'):
            g.drawer.sheets.append(Sheet.from_text(b + body))
    g.drawer.sheets[0].name = '剪' * 14
    g.drawer.sheets[1].name = 'W' * 14
    for g.lang.code in ('zh', 'en'):
        g.scene = 'mine'
        for g.mine_i in range(len(g.drawer.sheets) + 1):
            p.draw('mine')
        g.mine_do('delete')
        p.draw('mine')
        g.scene = 'edit'
        for s in g.drawer.sheets:
            g.sheet, g.table_img = s, None
            p.draw('edit')
        g.sheet = s = g.drawer.sheets[2]
        for s.glance in (True, False):
            p.draw('edit')
        g.sheet = g.drawer.sheets[0]
        p.g.save.clear_level(g.key_of_sheet(g.sheet), 123, 1)
        for g.typing in (True, False):
            p.draw('edit')
        for g.tool in range(len(TOOLS)):
            p.draw('edit')
        for kind in ('check', 'arrange'):
            g.start_task(kind)
            p.draw('edit')
            g.stop_task()
        for key in SAYS:
            g.set_toast(g._t(key), 900)
            p.draw('toast ' + key)
        for args in (('imported', 99), ('arranged', 999),
                     ('shared_file', '~/.fangcun/share_01234567.xsb')):
            g.set_toast(g._t(*args), 900)
            p.draw('toast ' + args[0])
        g.toast_t = 0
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
        second = pool.submit(check_workshop, 0)
        results = list(pool.map(check_chapter, sorted(CHAPTERS)))
        results += [first.result(), second.result()]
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
