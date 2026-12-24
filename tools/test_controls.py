# -*- coding: utf-8 -*-
"""
Controls, tested with real key and mouse events against the real app.
Run: python -m fangcun.tools.test_controls
"""

import json
import os
import sys
import tempfile
import time

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

import pygame

import fangcun.ui.app as app
from fangcun.core.board import RIGHT
from fangcun.levels.loader import parse_level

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
    path = os.path.join(tempfile.mkdtemp(), 'save.json')
    app.save_path = lambda: path

    print('--- save migration ---')
    screen = pygame.display.set_mode((app.W, app.H))
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'library': 3, 'levels': {
            '1-1': {'best': 21, 'stars': 3, 'cleared': True},
            '11-2': {'best': 99, 'stars': 1, 'cleared': True},
            '99-9': {'best': 1}}, 'progress': {'4-1': {'line': 'rr', 'hint': 0}}}, f)
    g = app.Game(screen)
    here = dict((b.key or g.key_of(b), b) for b in g.levels)
    gate = [b for b in g.levels if g.save.rec(g.key_of(b)).get('best') == 99]
    check('scores of version 3 moved along with their levels',
          g.save.rec(g.key_of(g.levels[0])).get('stars') == 3
          and all(k in here for k in g.save.data['levels'])
          and [b.chapter for b in gate] == [13]
          and list(g.save.data['progress'].values()) ==
          [{'line': 'rr', 'hint': 0}])
    check('and what was reached stays open', g.toast
          and all(g.unlocked(b.chapter) for b in gate))
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'levels': {'1-1': {'best': 9, 'stars': 3}},
                   'lang': 'en', 'all_unlocked': True}, f)
    g = app.Game(screen)
    check('old records are kept, but not applied to new levels',
          not g.save.data['levels'] and
          g.save.data['levels_v1']['1-1']['best'] == 9)
    check('settings survive', g.lang.code == 'en' and
          g.save.data['all_unlocked'])
    g.save.data['all_unlocked'] = False

    def key(k):
        g.on_key(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0))

    def run(ms):
        while ms > 0:
            g.update(16)
            ms -= 16
        g.draw()

    def click(pos, button=1):
        g.draw()
        g.on_click(pos, button)

    def click_cell(x, y):
        click(g.rend.cell_rect(x + 1, y + 1).center)

    def player():
        x, y = g.board.xy(g.state.player)
        return x - 1, y - 1

    print('--- menus ---')
    g.draw()
    key(pygame.K_DOWN)
    key(pygame.K_RETURN)
    run(1500)
    check('keyboard opens the chapters', g.scene == 'chapters')
    click((app.W // 2, 660))
    run(1500)
    check('locked chapters stay shut', g.scene == 'chapters' and g.toast)
    click((130, 210))
    run(1500)
    check('clicking a chapter opens it', g.scene == 'levels')
    click((250, 270))
    run(1500)
    check('clicking a level starts it', g.scene == 'play' and
          (g.board.chapter, g.board.index) == (1, 1))
    check('a new mechanic explains itself first',
          g.lesson is not None and g.lesson.key == 'c_box')
    run(6000)
    key(pygame.K_RIGHT)
    check('the board waits meanwhile', g.moves == 0)
    key(pygame.K_RETURN)
    check('Enter closes the card', g.lesson is None and
          g.save.data['seen'] == ['c_box'])
    key(pygame.K_i)
    check('I brings it back', g.lesson is not None)
    click((640, 300))
    check('a click closes it too', g.lesson is None)
    line = list(g.board.solution)
    for act in line[:5]:
        g.apply(act)
    before = g.state
    key(pygame.K_ESCAPE)
    run(1500)
    check('Esc goes back', g.scene == 'levels')
    click((250, 270))
    run(1500)
    check('an unfinished level is picked up where it was left',
          g.state == before and g.moves == 5 and g.lesson is None)
    for _ in range(5):
        key(pygame.K_z)
    check('with its whole history', g.state == g.board.start_state)
    key(pygame.K_y)
    key(pygame.K_y)
    check('Y walks forward again', g.moves == 2 and len(g.future) == 3)
    g.apply(line[2])
    check('until something new is done', g.moves == 3 and not g.future)
    for act in line[3:]:
        g.apply(act)
    check('a finished level leaves nothing to resume',
          g.won and not g.save.data['progress'])
    run(1500)
    key(pygame.K_ESCAPE)
    run(1500)

    print('--- input during animation ---')
    b = level("""
###########
#@$~~~~~  #
#        .#
###########
""")
    g.start_level(b)
    run(2500)
    key(pygame.K_RIGHT)
    busy = g.rend.busy()
    key(pygame.K_z)
    check('undo works mid-animation', busy and g.moves == 0 and
          g.state == b.start_state)
    key(pygame.K_RIGHT)
    key(pygame.K_r)
    check('so does restart', g.moves == 0 and g.state == b.start_state)
    b = level("""
###########
#@        #
#  $    . #
#         #
###########
""")
    g.start_level(b)
    for k in (pygame.K_RIGHT, pygame.K_d, pygame.K_RIGHT, pygame.K_s):
        key(k)
    check('rapid input is never dropped', g.moves == 4)

    print('--- mouse on the board ---')
    g.start_level(b)
    run(2500)
    click_cell(9, 1)
    run(2500)
    check('click walks there', player() == (9, 1) and g.moves == 8)
    click_cell(2, 2)
    run(3000)
    check('around the box', player() == (2, 2) and
          g.state.boxes == b.start_state.boxes)
    click_cell(3, 2)
    check('clicking the box next to you pushes it',
          g.state.boxes != b.start_state.boxes)
    n = g.moves
    click((40, 400), 3)
    check('right click undoes', g.moves == n - 1)

    print('--- items ---')
    b = level("""
; items: pull=1,bomb=1,anchor=1,swap=1
##########
#  # .   #
# $@     #
#        #
##########
""")
    g.start_level(b)
    run(2500)
    key(pygame.K_1)
    check('1 arms the thread', g.pending_item == 0 and
          [d for d, _ in g.aims()] == [RIGHT])
    key(pygame.K_RIGHT)
    check('a direction uses it', g.moves == 1 and g.state.items[0] == 0)
    key(pygame.K_z)
    key(pygame.K_2)
    key(pygame.K_ESCAPE)
    check('Esc only cancels aiming', g.scene == 'play' and
          g.pending_item < 0 and g.state.items[1] == 1)
    key(pygame.K_2)
    key(pygame.K_UP)
    check('2 cuts a wall', len(g.state.blasted) == 1)
    key(pygame.K_z)
    key(pygame.K_4)
    key(pygame.K_LEFT)
    check('4 swaps', player() == (2, 2))
    key(pygame.K_z)
    key(pygame.K_3)
    check('the pin costs a move', g.moves == 1)
    key(pygame.K_z)
    check('and undo gives back exactly that one', g.moves == 0 and
          g.state == b.start_state)
    key(pygame.K_2)
    key(pygame.K_UP)
    key(pygame.K_r)
    check('restart puts the wall back', not g.state.blasted and
          not g.rend.blasted)
    key(pygame.K_2)
    key(pygame.K_DOWN)
    check('an item that does nothing is not spent', g.moves == 0 and
          g.state.items[:4] == (1, 1, 1, 1))
    b = level("""
; items: fan=1,patch=1
##########
#@  $   o#
#o       #
##########
""")
    g.start_level(b)
    run(2500)
    key(pygame.K_1)
    check('digits follow the panel, not a fixed list',
          g.pending_item == app.FAN)
    check('aiming shows where the box will end up',
          g.previews() == [(b.idx(5, 2), b.idx(9, 2))])
    g.draw()
    key(pygame.K_RIGHT)
    check('the fan sends it there', not g.state.boxes and
          len(g.state.pits) == 1)
    key(pygame.K_2)
    key(pygame.K_DOWN)
    check('the patch closes the other pit', not g.state.pits)
    b = level("""
#########
#@  B   #
#       #
#  F $ .#
#########
""")
    g.start_level(b)
    run(2500)
    click_cell(6, 1)
    run(2500)
    check('a stroll goes round buttons', player() == (6, 1) and
          g.state.flip == 0)

    print('--- glue and lanterns ---')
    b = level("""
; items: glue=1,lamp=1
; dark: 1
############
#@ $$    ..#
#          #
#          #
############
""")
    g.start_level(b)
    run(2500)
    check('at night one sees one step', b.idx(4, 2) not in g.lit()
          and b.idx(3, 2) in g.lit())
    seen = len(g.rend.known)
    key(pygame.K_RIGHT)
    check('and remembers', len(g.rend.known) > seen)
    key(pygame.K_1)
    key(pygame.K_RIGHT)
    check('glue pastes two boxes together', len(g.state.glue) == 1
          and g.moves == 2)
    key(pygame.K_RIGHT)
    run(300)
    g.draw()
    check('and they move as one', sorted(b.xy(i)[0] for i in g.state.boxes)
          == [5, 6] and g.moves == 3)
    lit = len(g.lit())
    key(pygame.K_2)
    check('a lantern is hung on the spot, for free', g.moves == 3
          and len(g.state.lamps) == 1 and len(g.lit()) > lit)
    for _ in range(4):
        key(pygame.K_z)
    check('undo takes all of it back', g.state == b.start_state)
    click_cell(9, 3)
    check('nobody walks to where nobody has looked', g.moves == 0)
    for _ in range(3):
        key(pygame.K_RIGHT)
    key(pygame.K_1)
    key(pygame.K_LEFT)
    check('glue that holds nothing is not spent', g.state.items[7] == 1)

    print('--- echo ---')
    b = level("""
; echo: 3
###########
#@E $  .  #
#         #
###########
""")
    g.start_level(b)
    run(2500)
    key(pygame.K_t)
    check('T does nothing away from the bell', g.state.rec is None)
    key(pygame.K_RIGHT)
    key(pygame.K_RIGHT)
    check('the bell can be crossed', g.state.rec is None and g.moves == 2)
    key(pygame.K_LEFT)
    key(pygame.K_t)
    check('T starts recording', g.state.rec == ())
    key(pygame.K_t)
    check('T again cancels an empty tape', g.state.rec is None and
          g.moves == 3 and g.state.echo < 0)
    key(pygame.K_t)
    key(pygame.K_RIGHT)
    key(pygame.K_RIGHT)
    key(pygame.K_t)
    check('stopping rewinds and leaves an echo', player() == (2, 1) and
          g.state.echo == g.state.player and g.moves == 5)
    key(pygame.K_z)
    check('undo removes the whole recording', g.state.echo < 0 and
          g.moves == 3)
    key(pygame.K_t)
    for _ in range(3):
        key(pygame.K_RIGHT)
    check('a full tape waits a moment', g.state.rec is not None)
    run(700)
    check('then rewinds by itself', g.state.rec is None and
          len(g.state.equeue) == 3 and g.moves == 6)
    g.start_level(b)
    key(pygame.K_RIGHT)
    key(pygame.K_t)
    key(pygame.K_RIGHT)
    key(pygame.K_z)
    key(pygame.K_z)
    check('undo while recording steps back, then disarms',
          g.state.rec is None and g.moves == 1)

    print('--- hints and demo ---')
    g.lang.code = 'zh'
    b = next(x for x in g.levels if x.chapter == 2 and x.solution)
    g.start_level(b)
    run(2500)
    key(pygame.K_h)
    run(50)
    check('first hint points at a box', g.hint_tier == 1 and
          len(g.hint_cells) == 1)
    plain = level("""
########
#@     #
#  $ . #
#      #
########
""")

    def ask():
        key(pygame.K_h)
        t0 = time.time()
        while g.asking and time.time() - t0 < 25:
            run(16)
            time.sleep(.01)
    g.start_level(plain)
    key(pygame.K_RIGHT)
    ask()
    ask()
    check('off the known line the solver steps in', g.hint_tier == 2 and
          len(g.hint_cells) == 2)
    check('hints cap the rating', g.stars_for(1) == 1)
    g.start_level(plain)
    g.state = g.state._replace(boxes=frozenset([plain.idx(2, 4)]))
    ask()
    check('a lost position says so and costs nothing', g.hint_tier == 0 and
          g.toast == g._t('hint_lost'))
    g.start_level(b)
    key(pygame.K_LSHIFT)
    key(pygame.K_LSHIFT)
    check('Shift twice opens the cheats', g.cheat_open)
    key(pygame.K_RETURN)
    run(50)
    check('demo starts', g.demo_mode and not g.cheat_open)
    key(pygame.K_SPACE)
    left = len(g.autoplay)
    run(1500)
    check('Space pauses it', g.demo_paused and len(g.autoplay) == left)
    key(pygame.K_SPACE)
    for _ in range(4):
        key(pygame.K_EQUALS)
    t0 = time.time()
    while g.demo_mode and not g.won and time.time() - t0 < 30:
        g.update(60)
    check('and it finishes the level', g.won and g.moves == b.par)
    check('without a rating', g.stars_for(g.moves) == 0 and
          'best' not in g.save.rec(g.key_of(b)))
    run(2500)
    tag = g.key_of(b)
    key(pygame.K_RETURN)
    run(2500)
    check('Enter goes on to the next level', g.scene == 'play' and
          g.key_of(g.board) != tag)

    print('')
    if FAILED:
        print('FAILED %d: %s' % (len(FAILED), FAILED))
        return 1
    print('ALL CONTROL TESTS PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
