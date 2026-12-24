# -*- coding: utf-8 -*-
"""
The workshop: two scenes for making levels, mixed into the Game class.

``mine`` is the drawer with everything made so far, ``edit`` the table one
level is cut on.  What a sheet is and what may be put on it is decided in
levels/workshop.py; here it is only shown and clicked on.
"""

import math
import os
import threading
import time

import pygame

from ..core.board import ITEM_KEYS
from ..levels.loader import LOOT
from ..levels import workshop as shop
from . import clipboard
from . import sprites as S
from . import theme
from .paper import CREAM, clamp, mix, shade
from .scenery import W, H

INK, DIM = (74, 48, 52), (150, 120, 114)
LETTER = dict((v, k) for k, v in LOOT.items())
ERASE = 'erase'

# the palette, five to a row: (what to put, picture, name)
TOOLS = [
    (' ', 'floor', 't_floor'), ('#', 'wall', 't_wall'),
    (ERASE, 'eraser', 't_erase'), ('@', 'player', 't_player'),
    ('M', 'twin', 'c_twin'),
    ('$', 'box', 't_box'), ('r', 'red', 't_red'), ('.', 'goal', 't_goal'),
    ('R', 'red_goal', 't_red_goal'), ('E', 'pad', 'c_pad'),
    ('o', 'pit', 'c_pit'), ('O', 'deep', 'c_deep'), ('t', 'thin', 'c_thin'),
    ('~', 'ice', 'c_ice'), ('>', 'wind', 't_wind'),
    ('p', 'plate', 't_plate'), ('|', 'door', 't_door'),
    ('F', 'flap', 't_flap'), ('f', 'flap_flat', 't_flap_flat'),
    ('B', 'button', 't_button'),
    (shop.PORTAL, 'portal', 'c_portal')] + [
    (LETTER[k], ITEM_KEYS[k], ITEM_KEYS[k]) for k in (8, 7, 0, 1, 2, 3, 4, 5,
                                                      6)]
KIND = dict((what, kind) for what, kind, _ in TOOLS)

CELL = 48
TABLE = pygame.Rect(34, 96, shop.W * CELL, shop.H * S.cell_h(CELL))
SIDE = pygame.Rect(1022, 24, 234, 752)
PER_PAGE = 8
NAME_LIMIT = 14


# ---------------------------------------------------------------- pictures

def draw_cell(surf, rect, ch, th, mate=0, bare=False):
    """One cell of a sheet, made of the sprites the game itself uses."""
    t, stands = rect.w, None
    stands, base = shop.split(ch)
    if not bare:
        surf.blit(S.tile(t, th.floor[(rect.x // t + rect.y // rect.h) % 2]),
                  rect)
    flat = {'~': lambda: S.ice(t, 1), 'o': lambda: S.pit(t),
            'O': lambda: S.pit(t, True), 't': lambda: S.tissue(t),
            'p': lambda: S.plate(t), 'f': lambda: S.flap(t, 0),
            'F': lambda: S.flap(t, 0), 'B': lambda: S.button(t),
            '.': lambda: S.goal(t), 'R': lambda: S.goal(t, True),
            'E': lambda: S.pad(t), '1': lambda: S.portal(t, mate, 0),
            '2': lambda: S.portal(t, mate, 8)}
    if base in flat:
        surf.blit(flat[base](), rect)
    if base in shop.TURN:
        surf.blit(S.wind_tile(t, '^v<>'.index(base), 2), rect)
        img = S.pinwheel(t * .6, 3)
        surf.blit(img, img.get_rect(center=rect.center))
    foot = (rect.centerx, rect.bottom - int(t * .02))
    up = {'|': lambda: S.door(t), 'F': lambda: S.flap(t, 6)}
    if base in up:
        img = up[base]()
        surf.blit(img, img.get_rect(midbottom=foot))
    if base in LOOT:
        img = S.icon(ITEM_KEYS[LOOT[base]], int(t * .68))
        surf.blit(img, img.get_rect(center=rect.center))
    people = {'@': lambda: S.person(t), 'M': lambda: S.person(t, 'twin'),
              '$': lambda: S.box(t), 'r': lambda: S.box(t, True)}
    if stands:
        img = people[stands]()
        surf.blit(img, img.get_rect(midbottom=foot))


def draw_sheet(surf, sheet, t, ox, oy, cells=None):
    """The whole sheet, back to front."""
    th, ch = theme.of(sheet.theme), S.cell_h(t)
    grown = sheet.walls()
    wh = max(2, int(t * .27))
    pairs, count = {}, [0, 0]
    for i, c in enumerate(sheet.cells):
        if c in ('1', '2'):
            pairs[i] = count[int(c) - 1]
            count[int(c) - 1] += 1
    blocks = [i in grown or c == '#' for i, c in enumerate(sheet.cells)]

    def rect(i):
        return pygame.Rect(ox + (i % shop.W) * t, oy + (i // shop.W) * ch, t,
                           ch)
    for i, c in enumerate(sheet.cells):
        if c is not None and not blocks[i]:
            surf.blit(S.tile(t, th.floor[(i % shop.W + i // shop.W) % 2]),
                      rect(i))
    for y in range(shop.H):
        row = range(y * shop.W, (y + 1) * shop.W)
        for i in row:                      # sides, then lids: no seams
            if blocks[i]:
                r = rect(i)
                pygame.draw.rect(surf, th.side, r.move(0, 0))
        for i in row:
            if blocks[i]:
                r = rect(i).move(0, -wh)
                pygame.draw.rect(surf, th.wall, r)
                if t >= 24:
                    lid = r.inflate(-t // 4, -ch // 4)
                    pygame.draw.rect(surf, shade(th.wall, .13), lid,
                                     border_radius=t // 8)
        for i in row:
            c = sheet.cells[i]
            if c is not None and not blocks[i] and c != ' ':
                draw_cell(surf, rect(i), c, th, pairs.get(i, 0), True)


_pictures = {}


def picture(sheet, w, h):
    """A sheet cut to its outline, for the cards in the drawer."""
    key = (sheet.snapshot()[0], sheet.theme, sheet.dark, w, h)
    if key in _pictures:
        return _pictures[key]
    if len(_pictures) > 60:
        _pictures.clear()
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    used = [i for i, c in enumerate(sheet.cells) if c is not None]
    if used:
        xs, ys = [i % shop.W for i in used], [i // shop.W for i in used]
        x0, x1 = min(xs) - 1, max(xs) + 1
        y0, y1 = min(ys) - 1, max(ys) + 1
        t, ch = 40, S.cell_h(40)
        big = pygame.Surface(((x1 - x0 + 1) * t, (y1 - y0 + 1) * ch + 14),
                             pygame.SRCALPHA)
        big.fill(tuple(theme.of(sheet.theme).side) + (0,))
        draw_sheet(big, sheet, t, -x0 * t, -y0 * ch + 12)
        k = min(w / float(big.get_width()), h / float(big.get_height()), 1.0)
        img = pygame.transform.smoothscale(
            big, (int(big.get_width() * k), int(big.get_height() * k)))
        out.blit(img, img.get_rect(center=(w // 2, h // 2)))
        if sheet.dark:
            moon = S.icon('moon', 34)
            out.blit(moon, (w - 38, 2))
    _pictures[key] = out
    return out


# ------------------------------------------------------------------ scenes

class Workshop(object):
    """Needs what Game has: drawing tools, sounds, scenes, toasts."""

    def open_workshop(self, path):
        self.drawer = shop.Drawer(path)
        self.mine_i = 0                    # 0 is the "new" card
        self.sure_t = 0.0                  # time left to confirm a deletion
        self.sheet = None
        self.tool = 1
        self.stroke = None                 # [tool, cells done, changed]
        self.past, self.ahead = [], []     # snapshots
        self.task = None                   # Check or Arrange at work
        self.task_for = None
        self.task_t = 0.0
        self.typing = False
        self.composing = ''                # what an input method is up to
        self.table_img = None
        self.sheet_keys = {}
        self.problems = {}
        self.less = []

    # -------------------------------------------------------------- drawer

    def mine(self):
        """The chosen sheet, None on the "new" card."""
        k = self.mine_i - 1
        return self.drawer.sheets[k] if 0 <= k < len(self.drawer.sheets) \
            else None

    def new_sheet(self):
        s = shop.Sheet.starter()
        s.name = self._t('new_name', len(self.drawer.sheets) + 1)
        self.drawer.sheets.insert(0, s)
        self.mine_i = 1
        self.edit(s)

    def edit(self, sheet):
        def ready():
            self.sheet = sheet
            self.past, self.ahead = [], []
            self.stroke = self.table_img = None
            self.end_typing()
        self.go('edit', ready)

    def play_sheet(self, sheet, origin):
        why = sheet.problem()
        if why:
            self.set_toast(self._t(why))
            self.rend.bump()
            self.snd.play('bump')
            return
        self.drawer.save()
        board = sheet.board()
        board.name = sheet.name
        self.open_level(board, own=sheet, origin=origin)

    def mine_do(self, what):
        s = self.mine()
        if what == 'paste':
            self.import_text(clipboard.paste())
        elif what == 'new' or s is None:
            self.new_sheet()
        elif what == 'play':
            self.play_sheet(s, 'mine')
        elif what == 'edit':
            self.edit(s)
        elif what == 'copy':
            twin = shop.Sheet()
            twin.restore(s.snapshot())
            twin.name = self._t('copy_name', s.name)[:NAME_LIMIT]
            self.drawer.sheets.insert(self.mine_i, twin)
            self.mine_i += 1
            self.drawer.save()
        elif what == 'share':
            self.share(s)
        elif what == 'delete':
            if self.sure_t <= 0:
                self.sure_t = 2600.0
                return
            self.sure_t = 0.0
            self.drawer.sheets.remove(s)
            self.mine_i = min(self.mine_i, len(self.drawer.sheets))
            self.drawer.save()
            self.snd.play('tear')

    def share(self, sheet):
        text = sheet.text(private=False)
        if clipboard.copy(text):
            self.set_toast(self._t('shared'), 3200)
            return
        path = os.path.join(os.path.dirname(self.drawer.path),
                            'share_%s.xsb' % sheet.id)
        try:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text + '\n')
            self.set_toast(self._t('shared_file', path), 6000)
        except (IOError, OSError):
            self.set_toast(self._t('share_failed'))

    def import_text(self, text):
        got, bad = self.drawer.take_in(text, self._t('new_name', 0)[:-1]
                                       .rstrip() + ' %d')
        if got:
            self.mine_i = 1
            if self.scene != 'mine':
                self.leave_edit()
            self.set_toast(self._t('imported', got), 3000)
        else:
            self.set_toast(self._t('import_big' if bad else 'import_none'),
                           3400)

    def drop_file(self, path):
        """An .xsb file was dropped on the window."""
        if self.scene not in ('mine', 'edit', 'menu', 'chapters'):
            return
        try:
            if os.path.getsize(path) > 2000000:
                raise IOError('too big')
            with open(path, encoding='utf-8', errors='replace') as f:
                text = f.read()
        except (IOError, OSError):
            self.set_toast(self._t('import_none'))
            return
        if self.scene in ('menu', 'chapters'):
            self.scene = 'mine'
        self.import_text(text)

    def on_mine_key(self, ev):
        n = len(self.drawer.sheets) + 1
        ctrl = getattr(ev, 'mod', 0) & (pygame.KMOD_CTRL | pygame.KMOD_META)
        step = {pygame.K_LEFT: -1, pygame.K_RIGHT: 1, pygame.K_UP: -4,
                pygame.K_DOWN: 4, pygame.K_PAGEUP: -PER_PAGE,
                pygame.K_PAGEDOWN: PER_PAGE}.get(ev.key)
        if step:
            self.mine_i = int(clamp(self.mine_i + step, 0, n - 1))
            self.sure_t = 0.0
        elif ctrl and ev.key == pygame.K_v:
            self.mine_do('paste')
        elif ctrl and ev.key == pygame.K_c and self.mine():
            self.mine_do('share')
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            s = self.mine()
            self.mine_do('new' if s is None else 'edit' if s.problem()
                         else 'play')
        elif ev.key == pygame.K_e and self.mine():
            self.mine_do('edit')
        elif ev.key == pygame.K_DELETE and self.mine():
            self.mine_do('delete')
        elif ev.key == pygame.K_ESCAPE:
            self.go('menu')

    def pick_mine(self, i):
        again, self.mine_i = self.mine_i == i, i
        self.sure_t = 0.0
        if i == 0:
            self.new_sheet()
        elif again:
            s = self.mine()
            self.mine_do('edit' if s.problem() else 'play')

    def draw_mine(self):
        th = theme.MENU
        self.scenery().draw(self.screen)
        n = len(self.drawer.sheets)
        self.heading(self._t('workshop'), th, self._t('mine_count', n))
        page = self.mine_i // PER_PAGE
        for i in range(page * PER_PAGE, min(n + 1, (page + 1) * PER_PAGE)):
            k = i - page * PER_PAGE
            r = pygame.Rect(52 + (k % 4) * 296, 112 + (k // 4) * 282, 280, 262)
            sel = i == self.mine_i
            dy = -5 if sel or r.collidepoint(self.mouse) else 0
            if sel:
                self.paper(r.inflate(12, 12), theme.GOLD, 22, dy)
            self.paper(r, (255, 250, 238), 18, dy)
            self.hot.append((r, lambda i=i: self.pick_mine(i)))
            if i == 0:
                self._new_card(r, dy)
            else:
                self._sheet_card(self.drawer.sheets[i - 1], r, dy)
        self._mine_bar(page, n // PER_PAGE + 1)

    def _new_card(self, r, dy):
        c = (r.centerx, r.y + 104 + dy)
        pygame.draw.circle(self.screen, theme.AMBER, c, 42)
        for a, b in (((-20, 0), (20, 0)), ((0, -20), (0, 20))):
            pygame.draw.line(self.screen, CREAM, (c[0] + a[0], c[1] + a[1]),
                             (c[0] + b[0], c[1] + b[1]), 9)
        self.text(self._t('new_level'), 26, INK, (r.centerx, r.y + 178 + dy),
                  'center')
        self.fit_text(self._t('new_level_d'), 16, DIM,
                      (r.centerx, r.y + 210 + dy), r.w - 30, 'center')

    def _sheet_card(self, s, r, dy):
        th = theme.of(s.theme)
        pane = pygame.Rect(r.x + 12, r.y + 12 + dy, r.w - 24, 166)
        pygame.draw.rect(self.screen, th.hills[0] if th.dark else
                         mix(th.sky, (255, 255, 255), .25), pane,
                         border_radius=12)
        img = picture(s, pane.w - 16, pane.h - 14)
        self.screen.blit(img, img.get_rect(center=pane.center))
        self.fit_text(s.name or '—', 23, INK, (r.x + 20, r.y + 188 + dy),
                      r.w - 40)
        why = self.problem_of(s)
        y = r.y + 234 + dy
        if why:
            self.fit_text(self._t(why), 16, theme.RED, (r.x + 20, y),
                          r.w - 40, 'midleft')
            return
        best = self.save.rec(self.key_of_sheet(s)).get('best')
        line = '%s %s' % (self._t('par'), s.par or '?')
        if best is not None:
            line += '    %s %d' % (self._t('best'), best)
        self.text(line, 16, DIM, (r.x + 20, y), 'midleft')
        if s.rating:
            k = self.grade_of(s.rating)
            self.knots(r.right - 18 - k * 16, y, k, 17)

    def key_of_sheet(self, s):
        """Fingerprint of a sheet; computing it needs a parsed board."""
        shot = s.snapshot()[:4]
        if shot not in self.sheet_keys:
            if len(self.sheet_keys) > 200:
                self.sheet_keys.clear()
            self.sheet_keys[shot] = self.key_of(s.board())
        return self.sheet_keys[shot]

    def _mine_bar(self, page, pages):
        y, s = 700, self.mine()
        x = 52
        for what, icon in (('play', 'next'), ('edit', 'pencil'),
                           ('copy', 'copy'), ('share', 'share'),
                           ('delete', 'bin')):
            label = self._t('sure' if what == 'delete' and self.sure_t > 0
                            else 'm_' + what)
            w = 148
            self.button(pygame.Rect(x, y, w, 50),
                        lambda what=what: self.mine_do(what), label, icon,
                        selected=what == 'delete' and self.sure_t > 0,
                        size=19, enabled=s is not None)
            x += w + 12
        self.button(pygame.Rect(1064, y, 164, 50),
                    lambda: self.mine_do('paste'), self._t('m_paste'),
                    'paste', size=19)
        if pages > 1:
            for dx, icon, step in ((866, 'prev', -1), (1000, 'next', 1)):
                to = page + step
                self.button(pygame.Rect(dx, y, 50, 50), lambda to=to: setattr(
                    self, 'mine_i', to * PER_PAGE), '', icon,
                    enabled=0 <= to < pages)
            self.text('%d/%d' % (page + 1, pages), 20, theme.MENU.ink,
                      (958, y + 25), 'center')

    # --------------------------------------------------------------- table

    def cell_under(self, pos):
        x = (pos[0] - TABLE.x) // CELL
        y = (pos[1] - TABLE.y) // S.cell_h(CELL)
        if 0 <= x < shop.W and 0 <= y < shop.H:
            return y * shop.W + x
        return None

    def remember(self):
        """Call before changing the sheet."""
        self.past.append(self.sheet.snapshot())
        del self.past[:-300]
        self.ahead = []
        self.stop_task()
        self.table_img = None

    def edit_undo(self, back=True):
        src, dst = (self.past, self.ahead) if back else (self.ahead,
                                                         self.past)
        if not src:
            return
        self.stop_task()
        dst.append(self.sheet.snapshot())
        self.sheet.restore(src.pop())
        self.table_img = None
        self.snd.play('undo')

    def start_stroke(self, cell, tool):
        """Mouse down on the table."""
        self.end_typing()
        self.remember()
        self.stroke = [tool, set(), False]
        if tool == '>' and self.sheet.cells[cell] in shop.TURN:
            self.sheet.turn(cell)          # one more click turns it
            self.stroke = [None, set(), True]
            self.snd.play('click')
            return
        self.stroke_over(cell)

    def stroke_over(self, cell):
        tool, done, _ = self.stroke
        if tool is None or cell in done:
            return
        done.add(cell)
        changed = self.sheet.erase(cell) if tool == ERASE \
            else self.sheet.put(cell, tool)
        if changed:
            self.stroke[2] = True
            self.table_img = None
            self.snd.play('step' if len(done) % 2 else 'step2')

    def end_stroke(self):
        if self.stroke is not None and not self.stroke[2]:
            self.past.pop()                # nothing happened: no undo step
        self.stroke = None

    def on_edit_click(self, pos, button):
        """Left puts, right rubs out, middle picks up what is there."""
        cell = self.cell_under(pos)
        if button == 1:
            for rect, fn in reversed(self.hot):
                if rect.collidepoint(pos):
                    self.end_typing()
                    self.snd.play('click')
                    fn()
                    return
        if button == 3:
            for rect, fn in reversed(self.less):
                if rect.collidepoint(pos):
                    fn()
                    return
        if cell is None:
            self.end_typing()
            return
        if button in (1, 3):
            self.start_stroke(cell, TOOLS[self.tool][0] if button == 1
                              else ERASE)
        elif button == 2:
            stands, base = shop.split(self.sheet.cells[cell])
            what = stands or base
            what = '>' if what in shop.TURN else shop.PORTAL \
                if what in ('1', '2') else what
            for k, (t, _, _) in enumerate(TOOLS):
                if t == what:
                    self.tool = k

    def on_edit_motion(self, pos):
        if self.stroke is not None:
            cell = self.cell_under(pos)
            if cell is not None:
                self.stroke_over(cell)

    def leave_edit(self):
        self.stop_task()
        self.end_typing()
        self.drawer.save()
        self.go('mine')

    def on_text(self, text):
        """TEXTINPUT while the name is being typed."""
        if self.typing:
            self.composing = ''
            self.sheet.name = (self.sheet.name + ''.join(
                ch for ch in text if ch.isprintable()))[:NAME_LIMIT]

    def end_typing(self):
        """Also sends the keyboard of a phone away, and gives the letters
        back to the game where an input method had them."""
        if self.typing:
            self.typing, self.composing = False, ''
            pygame.key.stop_text_input()

    def start_typing(self):
        self.typing = True
        self.composing = ''
        pygame.key.start_text_input()
        pygame.key.set_text_input_rect(pygame.Rect(60, 60, 300, 30))

    def on_edit_key(self, ev):
        ctrl = getattr(ev, 'mod', 0) & (pygame.KMOD_CTRL | pygame.KMOD_META)
        shift = getattr(ev, 'mod', 0) & pygame.KMOD_SHIFT
        if self.typing:
            if self.composing:             # the input method is using them
                return
            if ev.key == pygame.K_BACKSPACE:
                self.sheet.name = self.sheet.name[:-1]
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER,
                            pygame.K_ESCAPE, pygame.K_TAB):
                self.end_typing()
            return
        move = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0),
                pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}.get(ev.key)
        if move:
            self.remember()
            if not self.sheet.shift(*move):
                self.past.pop()
        elif ev.key == pygame.K_y or (ev.key == pygame.K_z and shift):
            self.edit_undo(False)
        elif ev.key in (pygame.K_z, pygame.K_BACKSPACE):
            self.edit_undo()
        elif ctrl and ev.key == pygame.K_c:
            self.share(self.sheet)
        elif ctrl and ev.key == pygame.K_s:
            self.drawer.save()
            self.set_toast(self._t('saved'))
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_F5):
            self.play_sheet(self.sheet, 'edit')
        elif ev.key in (pygame.K_e, pygame.K_DELETE):
            self.tool = 2
        elif ev.key == pygame.K_ESCAPE:
            if self.task is not None:
                self.stop_task()
            else:
                self.leave_edit()

    # -- settings of the level ----------------------------------------------

    def set_theme(self, step):
        self.remember()
        n = len(theme.CHAPTERS)
        self.sheet.theme = (self.sheet.theme - 1 + step) % n + 1

    def set_dark(self, step=1):
        self.remember()
        self.sheet.dark = (self.sheet.dark + step) % 4
        self.sheet.forget()

    def set_echo(self, step=1):
        self.remember()
        self.sheet.echo = (self.sheet.echo - 1 + step) % 5 + 1
        self.sheet.forget()

    def set_item(self, slot, step=1):
        self.remember()
        self.sheet.items[slot] = (self.sheet.items[slot] + step) % 4
        self.sheet.forget()

    # -- slow helpers --------------------------------------------------------

    def start_task(self, kind):
        """Solve it or lay it out, on the side."""
        if self.task is not None:
            self.stop_task()
            return
        why = self.sheet.problem()
        if why and not (kind == 'arrange' and why == 'w_done'):
            self.set_toast(self._t(why))
            self.snd.play('bump')
            return
        self.task = shop.Check(self.sheet) if kind == 'check' \
            else shop.Arrange(self.sheet)
        self.task_for = self.sheet
        self.task_t = time.time()
        t = threading.Thread(target=self.task.run)
        t.daemon = True
        t.start()

    def stop_task(self):
        if self.task is not None:
            self.task.stop()
            self.task = None

    def take_task(self):
        task = self.task
        if task is None or not task.done:
            return
        self.task = None
        if self.sheet is not self.task_for:
            return
        if isinstance(task, shop.Arrange):
            if task.result is None:
                self.set_toast(self._t('arrange_none'), 3400)
                return
            self.past.append(self.sheet.snapshot())
            self.ahead = []
            self.sheet.cells = list(task.result[1])
            shop.accept(self.sheet, task.result[2])
            self.table_img = None
            self.snd.play('page')
            self.set_toast(self._t('arranged', task.solved), 3400)
        elif task.result is None:
            self.set_toast(self._t('check_gave_up'), 3400)
        elif task.result[0] is None:
            lost = task.result[1] in ('unreachable', 'exhausted')
            self.set_toast(self._t('check_lost' if lost
                                   else 'check_gave_up'), 3400)
            self.snd.play('bump')
        else:
            shop.accept(self.sheet, task.result)
            self.drawer.save()
            self.snd.play('star')

    def tick_workshop(self, dt):
        if self.sure_t > 0:
            self.sure_t -= dt
        if self.scene == 'edit':
            self.take_task()

    # -- drawing the table ---------------------------------------------------

    def draw_edit(self):
        s = self.sheet
        th = theme.of(s.theme)
        self.less = []                     # areas that take a right click
        self.scenery(s.theme).draw(self.screen, sway=False)
        self._table(th)
        self._title_row(th)
        self._palette()
        self._level_settings()
        self._status(th)

    def _table(self, th):
        s = self.sheet
        if self.table_img is None or self.table_img[0] != s.theme:
            ch = S.cell_h(CELL)
            img = pygame.Surface((TABLE.w, TABLE.h + 16), pygame.SRCALPHA)
            img.fill(tuple(th.rims[2]) + (0,))
            mat = (255, 255, 255, 40) if th.dark else (120, 80, 60, 30)
            pygame.draw.rect(img, mat, (0, 16, TABLE.w, TABLE.h),
                             border_radius=16)
            for y in range(1, shop.H):
                for x in range(1, shop.W):
                    pygame.draw.circle(img, mat[:3] + (90,),
                                       (x * CELL, 16 + y * ch), 2)
            draw_sheet(img, s, CELL, 0, 16)
            self.table_img = (s.theme, img)
        self.screen.blit(self.table_img[1], (TABLE.x, TABLE.y - 16))
        cell = self.cell_under(self.mouse)
        if cell is not None and shop.Sheet.inside(cell) \
                and not self.cheat_open:
            r = pygame.Rect(TABLE.x + cell % shop.W * CELL,
                            TABLE.y + cell // shop.W * S.cell_h(CELL), CELL,
                            S.cell_h(CELL))
            what = TOOLS[self.tool][0]
            if what not in (ERASE, ' ', '#') and self.stroke is None \
                    and self.sheet.cells[cell] is None:
                ghost = pygame.Surface(r.size, pygame.SRCALPHA)
                draw_cell(ghost, ghost.get_rect(), '1' if what == shop.PORTAL
                          else what, th)
                ghost.set_alpha(130)
                self.screen.blit(ghost, r)
            pygame.draw.rect(self.screen, theme.RED if what == ERASE
                             else theme.AMBER, r, 3, border_radius=8)

    def _title_row(self, th):
        s = self.sheet
        r = pygame.Rect(34, 22, 380, 50)
        self.paper(r, (255, 250, 238) if not self.typing
                   else (255, 240, 200), 14)
        self.screen.blit(S.icon('pencil', 26), (r.x + 12, r.y + 12))
        shown = s.name + self.composing
        a = self.fit_text(shown or self._t('no_name'), 24,
                          INK if shown else DIM, (r.x + 48, r.centery),
                          r.w - 70, 'midleft')
        if self.typing and int(self.time / 450) % 2 == 0:
            pygame.draw.line(self.screen, theme.RED, (a.right + 3, r.y + 12),
                             (a.right + 3, r.bottom - 12), 3)
        self.hot.append((r, self.start_typing))
        x = r.right + 14
        for name, fn, ok in (('undo', self.edit_undo, bool(self.past)),
                             ('redo', lambda: self.edit_undo(False),
                              bool(self.ahead)),
                             ('share', lambda: self.share(s), True)):
            self.button(pygame.Rect(x, 24, 52, 46), fn, '', name, enabled=ok)
            x += 62
        self.button(pygame.Rect(TABLE.right - 124, 24, 124, 46),
                    self._escape, self._t('back'), 'prev')

    def _palette(self):
        x0, y0, step = SIDE.x, SIDE.y, 47
        box = pygame.Rect(x0 - 4, y0, SIDE.w + 8, 6 * step + 48)
        self.paper(box, (255, 250, 238), 16)
        over = None
        for k, (what, kind, name) in enumerate(TOOLS):
            r = pygame.Rect(x0 + 2 + (k % 5) * step, y0 + 6 + (k // 5) * step,
                            43, 43)
            if k == self.tool:
                pygame.draw.rect(self.screen, theme.AMBER, r.inflate(4, 4),
                                 border_radius=9)
            elif r.collidepoint(self.mouse):
                over = k
                pygame.draw.rect(self.screen, (250, 226, 180), r,
                                 border_radius=9)
            if kind == 'eraser':
                img = S.icon('eraser', 34)
                self.screen.blit(img, img.get_rect(center=r.center))
            else:
                spot = r.inflate(-9, -5)
                self.rend.draw_sample(spot, kind)
                if kind == 'floor':        # cream on cream: show its edge
                    pygame.draw.rect(self.screen, (196, 160, 130), pygame.Rect(
                        spot.x, spot.bottom - S.cell_h(spot.w), spot.w,
                        S.cell_h(spot.w)), 2, border_radius=5)
            self.hot.append((r, lambda k=k: setattr(self, 'tool', k)))
        name = TOOLS[self.tool if over is None else over][2]
        self.fit_text(self._t(name), 18, INK, (box.centerx, box.bottom - 22),
                      box.w - 24, 'center')

    def _dial(self, y, label, value, fn, enabled=True):
        """One setting: click for the next value, right click for the last."""
        r = pygame.Rect(SIDE.x - 4, y, SIDE.w + 8, 40)
        self.paper(r, (255, 250, 238) if enabled else (222, 212, 204), 12)
        self.text(label, 17, DIM, (r.x + 14, r.centery), 'midleft')
        self.fit_text(value, 18, INK if enabled else DIM,
                      (r.right - 14, r.centery), r.w - 100, 'midright')
        if enabled:
            self.hot.append((r, lambda: fn(1)))
            self.less.append((r, lambda: fn(-1)))

    def _level_settings(self):
        s, y = self.sheet, SIDE.y + 6 * 47 + 60
        self._dial(y, self._t('look'), self.lang.chapter(s.theme),
                   self.set_theme)
        self._dial(y + 48, self._t('night'), self._t('night_%d' % s.dark),
                   self.set_dark)
        self._dial(y + 96, self._t('tape'),
                   str(s.echo) if 'E' in s.cells else '—', self.set_echo,
                   'E' in s.cells)
        y += 146
        box = pygame.Rect(SIDE.x - 4, y, SIDE.w + 8, 122)
        self.paper(box, (255, 250, 238), 14)
        self.text(self._t('in_hand'), 16, DIM, (box.x + 14, y + 8))
        for k in range(len(ITEM_KEYS)):
            r = pygame.Rect(box.x + 5 + (k % 5) * 46, y + 30 + (k // 5) * 45,
                            44, 42)
            n = s.items[k]
            if r.collidepoint(self.mouse):
                pygame.draw.rect(self.screen, (250, 226, 180), r,
                                 border_radius=9)
            img = S.icon(ITEM_KEYS[k], 32)
            if not n:
                img = img.copy()
                img.set_alpha(90)
            self.screen.blit(img, (r.x + 1, r.y + 4))
            if n:
                self.text(str(n), 18, theme.RED, (r.right - 3, r.bottom),
                          'bottomright')
            self.hot.append((r, lambda k=k: self.set_item(k)))
            self.less.append((r, lambda k=k: self.set_item(k, -1)))
        y = box.bottom + 12
        half = (SIDE.w - 4) // 2
        busy = type(self.task).__name__
        self.button(pygame.Rect(SIDE.x - 4, y, half, 46),
                    lambda: self.start_task('check'),
                    self._t('stop' if busy == 'Check' else 'check'), 'hint',
                    size=18, selected=busy == 'Check')
        self.button(pygame.Rect(SIDE.x + half + 8, y, half, 46),
                    lambda: self.start_task('arrange'),
                    self._t('stop' if busy == 'Arrange' else 'arrange'),
                    'knot', size=18, selected=busy == 'Arrange')
        self.button(pygame.Rect(SIDE.x - 4, y + 56, SIDE.w + 8, 50),
                    lambda: self.play_sheet(s, 'edit'), self._t('try_it'),
                    'next', selected=True, size=22)

    def _status(self, th):
        """One line about what is on the table."""
        s = self.sheet
        r = pygame.Rect(TABLE.x, TABLE.bottom + 18, TABLE.w, 52)
        self.paper(r, (255, 250, 238), 14)
        x, y = r.x + 20, r.centery
        if self.task is not None:
            sec = int(time.time() - self.task_t)
            if isinstance(self.task, shop.Arrange):
                got = self.task.best
                line = self._t('arranging', sec, self.task.tries,
                               self.task.solved)
                a = self.text(line, 19, INK, (x, y), 'midleft')
                if got:
                    self.knots(a.right + 16, y, self.grade_of(got[2][3]), 20)
            else:
                nodes = getattr(self.task.solver, 'nodes', 0)
                self.text(self._t('checking', sec, nodes), 19, INK, (x, y),
                          'midleft')
            u = (self.time / 900.0) % 1.0
            pygame.draw.circle(self.screen, theme.AMBER, (int(
                r.right - 60 + 26 * math.cos(u * 6.28)), y), 7)
            return
        why = self.problem_of(s)
        if why:
            self.fit_text(self._t(why), 19, theme.RED, (x, y), r.w - 40,
                          'midleft')
            return
        if not s.par:
            best = self.save.rec(self.key_of_sheet(s)).get('best')
            line = self._t('beaten', best) if best else self._t('unchecked')
            self.fit_text(line, 19, DIM, (x, y), r.w - 40, 'midleft')
            return
        a = self.text('%s %d' % (self._t('par'), s.par), 21, INK, (x, y),
                      'midleft')
        a = self.text(self._t('hardness'), 19, DIM, (a.right + 34, y),
                      'midleft')
        k = self.knots(a.right + 10, y, self.grade_of(s.rating), 20)
        if s.glance is not None:
            self.fit_text(self._t('glance' if s.glance else 'no_glance'), 18,
                          theme.RED if s.glance else (70, 140, 96),
                          (k + 34, y), r.right - k - 60, 'midleft')

    def problem_of(self, sheet):
        """sheet.problem(), remembered, because it parses the level."""
        shot = sheet.snapshot()[:4]
        if shot not in self.problems:
            if len(self.problems) > 200:
                self.problems.clear()
            self.problems[shot] = sheet.problem()
        return self.problems[shot]
