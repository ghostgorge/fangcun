# -*- coding: utf-8 -*-
"""
The workshop, tested with real mouse, key and text events against the real
app.  Run: python -m fangcun.tools.test_editor
"""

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
from fangcun.levels.loader import load_file
from fangcun.levels.workshop import Sheet, Drawer, W as COLS, H as ROWS
from fangcun.ui import clipboard, sprites
from fangcun.ui.workshop import TABLE, CELL, TOOLS

FAILED = []


def check(name, cond):
    print('  %s %s' % ('ok  ' if cond else 'FAIL', name))
    if not cond:
        FAILED.append(name)


def main():
    pygame.display.init()
    pygame.font.init()
    folder = tempfile.mkdtemp(prefix='fangcun_editor_')
    app.save_path = lambda: os.path.join(folder, 'save.json')
    drawer = os.path.join(folder, 'my_levels.xsb')
    g = app.Game(pygame.display.set_mode((app.W, app.H)))
    g.lang.code = 'zh'
    ev = pygame.event.Event

    def run(ms):
        while ms > 0:
            g.update(16)
            ms -= 16
        g.draw()

    def key(k, mod=0):
        g.on_event(ev(pygame.KEYDOWN, key=k, mod=mod))
        g.on_event(ev(pygame.KEYUP, key=k, mod=mod))

    def spot(x, y):
        """Middle of a cell of the sheet."""
        ch = sprites.cell_h(CELL)
        return TABLE.x + x * CELL + CELL // 2, TABLE.y + y * ch + ch // 2

    def down(pos, button=1):
        g.draw()
        g.on_event(ev(pygame.MOUSEBUTTONDOWN, pos=pos, button=button))

    def up(pos, button=1):
        g.on_event(ev(pygame.MOUSEBUTTONUP, pos=pos, button=button))

    def click(pos, button=1):
        down(pos, button)
        up(pos, button)

    def drag(cells, button=1):
        down(spot(*cells[0]), button)
        for c in cells[1:]:
            g.on_event(ev(pygame.MOUSEMOTION, pos=spot(*c), rel=(0, 0),
                          buttons=(1, 0, 0)))
        up(spot(*cells[-1]), button)

    def tool(what):
        g.tool = [t[0] for t in TOOLS].index(what)

    def press(label):
        """Click the button that carries this label."""
        found = []
        plain = g.button

        def spy(rect, fn, text='', *a, **k):
            if text == g._t(label):
                found.append(rect)
            return plain(rect, fn, text, *a, **k)
        g.button = spy
        g.draw()
        g.button = plain
        click(found[0].center)

    def cell(x, y):
        return g.sheet.cells[y * COLS + x]

    def wait(sec):
        t0 = time.time()
        while g.task is not None and time.time() - t0 < sec:
            run(16)
            time.sleep(.01)

    print('--- getting there ---')
    for _ in range(2):
        key(pygame.K_DOWN)
    key(pygame.K_RETURN)
    run(1500)
    check('the menu leads to the workshop', g.scene == 'mine')
    click((190, 240))
    run(1500)
    check('the first card makes a new level', g.scene == 'edit'
          and len(g.drawer.sheets) == 1 and g.sheet.name == '新关卡 1')

    print('--- drawing ---')
    n = len(g.past)
    tool('#')
    drag([(9, 4), (9, 5), (10, 5), (10, 5), (9, 5)])
    check('dragging paints', cell(9, 4) == cell(9, 5) == cell(10, 5) == '#')
    check('one stroke is one step to undo', len(g.past) == n + 1)
    key(pygame.K_z)
    check('Z takes it back', cell(9, 4) == cell(10, 5) == ' ')
    key(pygame.K_y)
    check('Y brings it again', cell(10, 5) == '#')
    key(pygame.K_z, pygame.KMOD_CTRL)
    key(pygame.K_z, pygame.KMOD_CTRL | pygame.KMOD_SHIFT)
    check('so do Ctrl+Z and Ctrl+Shift+Z', cell(10, 5) == '#')
    drag([(9, 4), (9, 5), (10, 5)], 3)
    check('right button rubs out', cell(9, 4) == cell(10, 5) == ' ')
    drag([(9, 4)], 3)
    check('and again, down to nothing', cell(9, 4) is None)
    n = len(g.past)
    drag([(1, 1), (2, 1)], 3)
    check('a stroke that changes nothing is no step', len(g.past) == n)
    tool('>')
    click(spot(12, 7))
    click(spot(12, 7))
    check('clicking a pinwheel again turns it', cell(12, 7) == 'v')
    tool('$')
    click(spot(11, 6), 2)
    check('middle button picks a piece up', TOOLS[g.tool][0] == '.')
    click(spot(0, 0))
    check('the edge stays free', cell(0, 0) is None)
    # a palette entry, through its picture
    g.draw()
    g.mouse = (-1, -1)
    click((1022 + 24, 24 + 6 + 47 + 20))
    check('the palette picks a tool', TOOLS[g.tool][0] == '$')
    key(pygame.K_LEFT)
    check('arrows move the whole level', cell(7, 6) == '@')
    key(pygame.K_RIGHT)

    print('--- its settings ---')
    dial = (1130, 24 + 6 * 47 + 60 + 20)
    click(dial)
    click(dial)
    check('looks', g.sheet.theme == 3)
    click(dial, 3)
    check('right click goes back', g.sheet.theme == 2)
    click((dial[0], dial[1] + 48))
    check('night', g.sheet.dark == 1)
    click((dial[0], dial[1] + 48), 3)
    check('and day', g.sheet.dark == 0)
    hand = (1022 + 20, 24 + 6 * 47 + 60 + 146 + 50)
    click(hand)
    click(hand)
    check('items in hand', g.sheet.items[0] == 2)
    click(hand, 3)
    click(hand, 3)
    check('and out again', not any(g.sheet.items))

    print('--- its name ---')
    click((200, 46))
    check('a click on the name starts typing', g.typing)
    for _ in range(5):
        key(pygame.K_BACKSPACE)
    g.on_event(ev(pygame.TEXTEDITING, text='mei', start=0, length=3))
    key(pygame.K_BACKSPACE)
    g.draw()
    check('keys the input method is using are left to it', g.typing
          and g.composing == 'mei')
    g.on_event(ev(pygame.TEXTINPUT, text='梅花'))
    key(pygame.K_z)
    g.on_event(ev(pygame.TEXTINPUT, text='z'))
    key(pygame.K_LSHIFT)
    key(pygame.K_LSHIFT)
    check('letters are letters while typing', g.sheet.name == '梅花z'
          and cell(12, 7) == 'v' and not g.cheat_open)
    key(pygame.K_RETURN)
    check('Enter ends it', not g.typing and g.scene == 'edit')

    print('--- solving ---')
    press('check')
    wait(30)
    check('Solve finds the shortest way', g.sheet.par == 2
          and g.sheet.glance is True and g.sheet.rating > 0)
    run(50)
    tool('#')
    for y in (5, 6, 7):
        click(spot(10, y))
    check('drawing on makes that void', g.sheet.par == 0)
    for y in (4, 8):
        click(spot(10, y))
    press('check')
    wait(30)
    check('an impossible one is called so', g.sheet.par == 0
          and g.toast == g._t('check_lost'))
    for _ in range(5):
        key(pygame.K_z)
    check('undo brings the result back too', g.sheet.par == 2)
    tool('$')
    click(spot(8, 7))
    tool('.')
    click(spot(12, 8))
    tool('#')
    click(spot(9, 5))
    before = list(g.sheet.cells)
    press('arrange')
    t0 = time.time()
    while g.task is not None and g.task.best is None \
            and time.time() - t0 < 20:
        run(16)
        time.sleep(.02)
    run(300)
    g.task.seconds = 0
    g.task.stop()                          # enough for a test
    wait(10)
    check('Arrange lays it out anew', g.sheet.cells != before
          and g.sheet.par > 0 and g.sheet.cells.count('#') == 1)
    key(pygame.K_z)
    check('and can be taken back', g.sheet.cells == before)
    press('arrange')
    key(pygame.K_ESCAPE)
    check('Esc stops it without leaving', g.task is None
          and g.scene == 'edit')
    for _ in range(3):
        key(pygame.K_z)

    print('--- playing it ---')
    tool('@')
    drag([(8, 6)], 3)
    key(pygame.K_RETURN)
    run(1500)
    check('not without a player', g.scene == 'edit'
          and g.toast == g._t('w_player'))
    key(pygame.K_z)
    key(pygame.K_RETURN)
    run(3000)
    while g.lesson is not None:            # box and pinwheel
        key(pygame.K_RETURN)
    check('Enter tries it', g.scene == 'play' and g.board.name == '梅花z')
    key(pygame.K_RIGHT)
    key(pygame.K_RIGHT)
    run(2500)
    check('it can be won, for stars', g.won
          and g.save.rec(g.key_of(g.board)).get('stars') == 3)
    check('without counting among the levels of the game',
          not any(g.cleared(b) for b in g.levels))
    key(pygame.K_RETURN)
    run(1500)
    check('and leads back to the table', g.scene == 'edit')
    key(pygame.K_ESCAPE)
    run(1500)
    check('Esc goes to the drawer, and it is kept', g.scene == 'mine'
          and [s.name for s in Drawer(drawer).sheets] == ['梅花z'])

    print('--- the drawer ---')
    key(pygame.K_RETURN)
    run(1500)
    check('Enter plays the chosen level', g.scene == 'play')
    key(pygame.K_ESCAPE)
    run(1500)
    check('leaving comes back here', g.scene == 'mine')
    press('m_copy')
    check('duplicate', len(g.drawer.sheets) == 2 and g.mine_i == 2
          and g.mine().id != g.drawer.sheets[0].id)
    kept = []
    real = clipboard.copy, clipboard.paste
    clipboard.copy = lambda text: kept.append(text) or True
    clipboard.paste = lambda: kept[-1]
    press('m_share')
    check('share copies plain text', '#' in kept[-1] and '梅花z' in kept[-1]
          and '; id' not in kept[-1])
    press('m_paste')
    check('paste takes it in', len(g.drawer.sheets) == 3
          and g.mine_i == 1 and g.mine().par == 2)
    kept.append('hello')
    press('m_paste')
    check('nonsense is refused politely', len(g.drawer.sheets) == 3
          and g.toast == g._t('import_none'))
    clipboard.copy = lambda text: False
    press('m_share')
    check('without a clipboard it goes to a file', any(
        n.startswith('share_') for n in os.listdir(folder)))
    clipboard.copy, clipboard.paste = real
    press('m_delete')
    check('deleting asks first', len(g.drawer.sheets) == 3)
    run(3000)
    press('m_delete')
    check('and forgets the first click after a while',
          len(g.drawer.sheets) == 3)
    press('sure')
    check('the second click does it', len(g.drawer.sheets) == 2
          and len(Drawer(drawer).sheets) == 2)
    shipped = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(app.__file__))), 'levels', 'data', 'chapters.xsb')
    g.on_event(ev(pygame.DROPFILE, file=shipped))
    n = len(load_file(shipped))
    check('a dropped file is taken in whole', len(g.drawer.sheets) == n + 2)
    key(pygame.K_PAGEDOWN)
    run(100)
    check('many levels make pages', g.mine_i == 9)
    g.save.data['levels'].clear()
    bad = 0
    for s in g.drawer.sheets:              # every mechanic, drawn
        g.sheet, g.table_img = s, None
        g.scene = 'edit'
        run(16)
        bad += bool(s.problem())
    g.scene = 'mine'
    check('all of them can be edited', bad == 0)

    print('')
    if FAILED:
        print('FAILED %d: %s' % (len(FAILED), FAILED))
        return 1
    print('ALL EDITOR TESTS PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
