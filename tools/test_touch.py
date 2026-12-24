# -*- coding: utf-8 -*-
"""
Playing with a finger, as on a phone: the real app gets the events SDL makes
out of touches.  Run: python -m fangcun.tools.test_touch
"""

import os
import sys
import tempfile

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ['FANGCUN_TOUCH'] = '1'
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import pygame

import fangcun.ui.app as app
from fangcun.levels.loader import parse_level
from fangcun.ui.workshop import TOOLS

FAILED = []


def check(name, cond):
    print('  %s %s' % ('ok  ' if cond else 'FAIL', name))
    if not cond:
        FAILED.append(name)


def level(text):
    b = parse_level(text)
    b.chapter, b.index, b.par = 1, 1, b.par or 9
    return b


def main():
    pygame.display.init()
    pygame.font.init()
    folder = tempfile.mkdtemp(prefix='fangcun_touch_')
    app.save_path = lambda: os.path.join(folder, 'save.json')
    g = app.Game(pygame.display.set_mode((app.W, app.H)))
    ev = pygame.event.Event

    def run(ms):
        while ms > 0:
            g.update(16)
            ms -= 16
        g.draw()

    def down(pos):
        g.draw()
        g.on_event(ev(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=True))

    def move(pos):
        g.on_event(ev(pygame.MOUSEMOTION, pos=pos, rel=(0, 0),
                      buttons=(1, 0, 0), touch=True))

    def up(pos):
        g.on_event(ev(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=True))

    def tap(pos):
        down(pos)
        up(pos)

    def swipe(*path):
        down(path[0])
        for a, b in zip(path, path[1:]):
            for k in range(1, 9):
                move((a[0] + (b[0] - a[0]) * k // 8,
                      a[1] + (b[1] - a[1]) * k // 8))
        up(path[-1])

    def cell(x, y):
        return g.rend.cell_rect(x + 1, y + 1).center

    def player():
        x, y = g.board.xy(g.state.player)
        return x - 1, y - 1

    def button(label):
        """Middle of the button with this label."""
        found, plain = [], g.button

        def spy(rect, fn, text='', *a, **k):
            if text.startswith(g._t(label)):
                found.append(rect)
            return plain(rect, fn, text, *a, **k)
        g.button = spy
        g.draw()
        g.button = plain
        return found[0]

    print('--- walking ---')
    b = level("""
###########
#@        #
#  $    . #
#         #
###########
""")
    g.scene = 'play'
    g.start_level(b)
    run(2500)
    swipe((400, 400), (480, 404))
    check('a swipe is one step', player() == (2, 1) and g.moves == 1)
    swipe((400, 400), (400, 480), (320, 484))
    check('a finger may turn on the way', player() == (1, 2)
          and g.moves == 3)
    swipe((400, 400), (412, 396))
    check('a trembling finger does not walk', g.moves == 3)
    down((300, 300))
    move((360, 300))
    run(900)
    held = g.moves
    up((360, 300))
    run(600)
    check('resting after a swipe walks on', held > 6 and g.moves == held)
    g.restart()
    tap(cell(9, 3))
    run(3000)
    check('a tap walks there', player() == (9, 3))
    g.restart()
    tap(cell(2, 2))
    run(2500)
    tap(cell(3, 2))
    check('a tap on the box next to you pushes it',
          g.state.boxes != b.start_state.boxes)
    n = g.moves
    r = button('undo')
    tap((r.x - 9, r.centery))
    check('a near miss still hits the button', g.moves == n - 1)
    check('and nothing is left hovering', g.mouse == (-1, -1))

    print('--- items ---')
    b = level("""
; items: pull=1
##########
#        #
# $@     #
#        #
##########
""")
    g.start_level(b)
    run(2500)
    tap(button('pull').center)
    check('a tap picks the item', g.pending_item == 0)
    swipe((400, 400), (520, 400))
    run(800)
    check('a swipe uses it, once', g.moves == 1 and g.state.items[0] == 0)

    print('--- getting about ---')
    tap((60, 44))
    tap((60, 44))
    check('two taps on the name open the cheats', g.cheat_open)
    tap((40, 700))
    check('a tap beside closes them', not g.cheat_open)
    g.on_event(ev(pygame.KEYDOWN, key=pygame.K_AC_BACK, mod=0))
    run(1500)
    check('the back button goes back', g.scene == 'levels')
    check('no full screen switch on a phone', 'full_on' not in g.SETTINGS)
    g.open_level(g.levels[0])
    run(3000)
    if g.lesson is not None:
        check('the words fit the device', 'Z' not in g._t('c_box_d'))
        tap((640, 300))
    check('a tap closes the card', g.lesson is None)
    for act in g.board.solution[:3]:
        g.apply(act)
    g.on_event(ev(pygame.APP_WILLENTERBACKGROUND))
    again = app.Save().data['progress']
    check('leaving the app keeps the attempt',
          g.key_of(g.board) in again)
    g.on_event(ev(pygame.APP_DIDENTERFOREGROUND))

    print('--- the workshop ---')
    g.new_sheet()
    run(1500)
    g.tool = [t[0] for t in TOOLS].index('#')
    x, y = 34 + 9 * 48 + 20, 96 + 4 * 41 + 15
    swipe((x, y), (x + 96, y))
    check('a finger paints', g.sheet.cells.count('#') == 3)
    tap((200, 46))
    check('a tap on the name starts typing', g.typing)
    tap((x, y + 300))
    check('a tap elsewhere ends it', not g.typing)

    print('')
    if FAILED:
        print('FAILED %d: %s' % (len(FAILED), FAILED))
        return 1
    print('ALL TOUCH TESTS PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
