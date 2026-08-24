# -*- coding: utf-8 -*-
"""
Application layer: scenes, input, progression, save data.

Two decisions here carry most of the design weight.

1. Undo is unlimited and free.  The punishment for a mistake is a lower
   star rating, never lost time.  Sokoban's traditional "restart the level"
   penalty does not make the game harder, it makes people quit; the
   difficulty lives in reaching par, which unlimited undo does not help
   with at all.

2. The deadlock indicator informs but never acts.  It shows a quiet marker
   when the position is provably lost.  It does not pop up, does not
   restart for you, and is off by default in the last two chapters.  Being
   told you are dead saves pointless shoving; being *rescued* would remove
   the tension the whole game is built on.
"""

import json
import math
import os
import sys
import threading

import pygame

from ..core.board import UP, DOWN, LEFT, RIGHT
from ..core.rules import (step_game, start_recording, finish_recording,
                          try_anchor)
from ..levels.loader import load_file
from ..solver.deadlock import DeadlockTable
from ..solver.search import Solver  # noqa: F401  (demo + hints)
from . import fonts
from .i18n import Lang
from .render import (Renderer, reserve, BG, TEXT, TEXT_DIM, PANEL,
                     PANEL_EDGE, BOX_DONE, PLAYER, GOAL_RING, DEAD_CELL)

W, H = 1000, 700
KEY_DELAY = 250
KEY_REPEAT = 90
CHEAT_GAP = 400

DIR_KEYS = {
    pygame.K_UP: UP, pygame.K_w: UP,
    pygame.K_DOWN: DOWN, pygame.K_s: DOWN,
    pygame.K_LEFT: LEFT, pygame.K_a: LEFT,
    pygame.K_RIGHT: RIGHT, pygame.K_d: RIGHT,
}


# Codex pages.  Ordered by the chapter that introduces each element, so
# reading it top to bottom mirrors the order the game teaches them in.
CODEX = [
    (u'\u57fa\u7840', 'Basics', [
        ('wall', 'c_wall', 'c_wall_d'),
        ('goal', 'c_goal', 'c_goal_d'),
        ('box', 'c_box', 'c_box_d'),
        ('box_done', 'c_boxdone', 'c_boxdone_d'),
        ('player', 'c_player', 'c_player_d'),
    ]),
    (u'\u5730\u5f62', 'Terrain', [
        ('pit', 'c_pit', 'c_pit_d'),
        ('deep', 'c_deep', 'c_deep_d'),
        ('ice', 'c_ice', 'c_ice_d'),
        ('portal_a', 'c_portal', 'c_portal_d'),
    ]),
    (u'\u673a\u5173', 'Mechanisms', [
        ('plate', 'c_plate', 'c_plate_d'),
        ('door', 'c_door', 'c_door_d'),
        ('pad', 'c_pad', 'c_pad_d'),
        ('echo', 'c_echo', 'c_echo_d'),
    ]),
    (u'\u9053\u5177', 'Items', [
        ('floor', 'c_pull', 'c_pull_d'),
        ('floor', 'c_bomb', 'c_bomb_d'),
        ('floor', 'c_anchor', 'c_anchor_d'),
    ]),
]


def save_path():
    base = os.path.expanduser('~')
    folder = os.path.join(base, '.fangcun')
    try:
        if not os.path.isdir(folder):
            os.makedirs(folder)
    except Exception:
        folder = os.path.abspath('.')
    return os.path.join(folder, 'save.json')


class Save(object):

    def __init__(self):
        self.data = {'levels': {}, 'lang': 'zh',
                     'deadlock': True, 'anim': True}
        self.load()

    def load(self):
        try:
            f = open(save_path(), 'r', encoding='utf-8')
            got = json.load(f)
            f.close()
            if isinstance(got, dict):
                self.data.update(got)
        except Exception:
            pass

    def flush(self):
        try:
            f = open(save_path(), 'w', encoding='utf-8')
            json.dump(self.data, f, ensure_ascii=False, indent=1)
            f.close()
        except Exception:
            pass

    def rec(self, key):
        return self.data['levels'].get(key, {})

    def clear_level(self, key, moves, stars):
        cur = self.data['levels'].setdefault(key, {})
        cur['cleared'] = True
        cur['tries'] = cur.get('tries', 0) + 1
        if 'best' not in cur or moves < cur['best']:
            cur['best'] = moves
        cur['stars'] = max(cur.get('stars', 0), stars)
        self.flush()

    def attempt(self, key):
        cur = self.data['levels'].setdefault(key, {})
        cur['tries'] = cur.get('tries', 0) + 1


class Game(object):

    def __init__(self, screen):
        self.screen = screen
        self.save = Save()
        self.lang = Lang(self.save.data.get('lang', 'zh'))
        self.rend = Renderer(screen)
        self.rend.enabled = bool(self.save.data.get('anim', True))
        self.clock = pygame.time.Clock()
        self.levels = self._load_levels()
        self.chapters = sorted(set(b.chapter for b in self.levels))
        self.scene = 'menu'
        self.menu_i = 0
        self.chapter_i = 0
        self.level_i = 0
        self.running = True
        self.cheat_open = False
        self.cheat_i = 0
        self.cheat_used = False
        self.show_dead_cells = False
        self.last_shift = -9999
        self.toast = ''
        self.toast_t = 0
        self.board = None
        self.state = None
        self.history = []
        self.moves = 0
        self.dl = None
        self.dead_cells = frozenset()
        self.is_dead_now = False
        self.rec_base = None
        self.rec_hist = 0
        self.hint_tier = 0
        self.hint_cells = ()
        self.hint_thread = None
        self.hint_busy = False
        self.hint_solution = None
        self.autoplay = None
        self.autoplay_t = 0
        self.won = False
        self.win_t = 0
        self.repeat_key = None
        self.repeat_t = 0
        self.repeat_started = False
        # -1 = none, 0 = hook, 1 = bomb.  Both need a direction, so pressing
        # the item key only arms it; the next arrow spends it.  Arming is
        # cancelled by any other key so a stray press can't eat a charge.
        self.pending_item = -1
        self.demo_mode = False
        self.demo_paused = False
        self.demo_speed = 1.0
        self.demo_total = 0
        self.demo_busy = False
        self.demo_sol = None
        self.codex_page = 0

    # ------------------------------------------------------------- levels

    def _load_levels(self):
        # Frozen and source layouts differ, and the frozen one is only ever
        # exercised by an actual PyInstaller build -- running from source can
        # never catch a mistake here.  So: try every plausible location and
        # report all of them if none exists, rather than failing on one guess.
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        rel = os.path.join('levels', 'data', 'chapters.xsb')
        candidates = [os.path.join(here, rel)]
        base = getattr(sys, '_MEIPASS', None)
        if base:
            # datas puts the file under <_MEIPASS>/fangcun/levels/data
            candidates.insert(0, os.path.join(base, 'fangcun', rel))
            candidates.insert(1, os.path.join(base, rel))
        path = None
        for cand in candidates:
            if os.path.isfile(cand):
                path = cand
                break
        if path is None:
            raise IOError('chapters.xsb not found, looked in:\n  ' +
                          '\n  '.join(candidates))
        boards = load_file(path)
        boards.sort(key=lambda b: (b.chapter, b.index))
        return boards

    def chapter_levels(self, ch):
        return [b for b in self.levels if b.chapter == ch]

    def key_of(self, board):
        return '%d-%d' % (board.chapter, board.index)

    def cleared_in(self, ch):
        n = 0
        for b in self.chapter_levels(ch):
            if self.save.rec(self.key_of(b)).get('cleared'):
                n += 1
        return n

    def unlocked(self, ch):
        if ch <= 1 or self.save.data.get('all_unlocked'):
            return True
        prev = self.chapter_levels(ch - 1)
        if not prev:
            return True
        return self.cleared_in(ch - 1) >= int(math.ceil(len(prev) * 0.6))

    # --------------------------------------------------------------- play

    def start_level(self, board):
        self.board = board
        self.state = board.start_state
        self.history = []
        self.moves = 0
        self.dl = DeadlockTable(board)
        self.dead_cells = self.dl.dead_cells
        self.is_dead_now = False
        self.rec_base = None
        self.hint_tier = 0
        self.hint_cells = ()
        self.hint_solution = None
        self.hint_busy = False
        self.autoplay = None
        self.won = False
        self.cheat_used = False
        self.show_dead_cells = False
        self.scene = 'play'
        # stale motions reference the previous state's cells; leaving them
        # in place makes a restart-mid-animation flicker the old board
        self.rend.motions = []
        self.rend.anim_len = 0.0
        self.rend.anim_t = 0.0
        self.save.attempt(self.key_of(board))

    def stars_for(self, moves):
        par = self.board.par or moves
        if moves <= par:
            s = 3
        elif moves <= int(par * 1.3):
            s = 2
        else:
            s = 1
        if self.hint_tier >= 3 or self.cheat_used:
            return 0
        if self.hint_tier == 2:
            s = min(s, 1)
        elif self.hint_tier == 1:
            s = min(s, 2)
        return s

    def apply(self, action):
        """Apply one action.  NEVER gated on animation.

        v1.0 refused input while a move animation played.  That felt fine
        for an 80ms step but an ice slide runs 360ms, and during it every
        keypress -- including Z and R -- was silently swallowed.  Dropping
        a player's input is never acceptable in a puzzle game: the logical
        state advances immediately and the renderer catches up, cutting the
        previous animation short if it has to.
        """
        if self.won:
            return
        nxt = step_game(self.board, self.state, action)
        if nxt is None:
            self.rend.bump()
            return
        self.history.append(self.state)
        self.rend.begin(self.board, self.state, nxt)
        self.state = nxt
        # a macro echo (tier-3 hint playback) supersedes any armed recorder
        if action[0] == 'echo':
            self.rec_base = None
            self.moves += len(action[1])
        else:
            self.moves += 1
        self._after_move()

    def _after_move(self):
        st = self.state
        board = self.board
        # stepping onto a pad arms the recorder automatically
        if (st.rec is None and st.echo < 0 and board.echo_limit > 0
                and st.player in board.echo_pads and self.rec_base is None):
            armed = start_recording(board, st, len(self.history))
            if armed is not None:
                self.state = armed
                self.rec_base = armed
                self.rec_hist = len(self.history)
        self.is_dead_now = bool(self.dl.is_dead(self.state))
        if self.state.is_won(board):
            self.won = True
            self.win_t = 0
            stars = self.stars_for(self.moves)
            self.save.clear_level(self.key_of(board), self.moves, stars)

    def end_recording(self):
        if self.state.rec is None or self.rec_base is None:
            return
        seq = self.state.rec
        if not seq:
            self.state = self.rec_base._replace(rec=None, rec_mark=-1)
            self.rec_base = None
            return
        self.history = self.history[:self.rec_hist]
        self.state = finish_recording(self.rec_base, seq)
        self.rec_base = None
        self.is_dead_now = bool(self.dl.is_dead(self.state))

    def undo(self):
        if not self.history or self.won:
            return
        self.state = self.history.pop()
        self.moves = max(0, self.moves - 1)
        if self.rec_base is not None and len(self.history) < self.rec_hist:
            self.rec_base = None
            self.state = self.state._replace(rec=None, rec_mark=-1)
        self.rend.motions = []
        self.rend.anim_len = 0
        self.is_dead_now = bool(self.dl.is_dead(self.state))

    def restart(self):
        self.start_level(self.board)

    # --------------------------------------------------------------- hint

    def request_hint(self):
        if self.hint_busy or self.won:
            return
        self.hint_tier = min(3, self.hint_tier + 1)
        if self.hint_solution is None:
            self.hint_busy = True
            self.hint_thread = threading.Thread(target=self._solve_hint)
            self.hint_thread.daemon = True
            self.hint_thread.start()
        else:
            self._use_hint()

    def _solve_hint(self):
        try:
            s = Solver(self.board, max_nodes=400000, timeout=8.0)
            sol = s.solve(self.state)
            self.hint_solution = sol
        except Exception:
            self.hint_solution = None
        self.hint_busy = False

    def _use_hint(self):
        sol = self.hint_solution
        if not sol:
            self.set_toast(self.lang('no_hint'))
            return
        board = self.board
        st = self.state
        first_box = None
        dest = None
        cur = st
        for a in sol:
            nxt = step_game(board, cur, a)
            if nxt is None:
                break
            moved = cur.boxes - nxt.boxes
            if moved:
                first_box = list(moved)[0]
                arrived = nxt.boxes - cur.boxes
                dest = list(arrived)[0] if arrived else None
                break
            cur = nxt
        if self.hint_tier == 1 and first_box is not None:
            self.hint_cells = (first_box,)
        elif self.hint_tier == 2 and first_box is not None:
            self.hint_cells = tuple(c for c in (first_box, dest)
                                    if c is not None)
        elif self.hint_tier >= 3:
            self.hint_cells = ()
            self.autoplay = list(sol)
            self.autoplay_t = 0

    # -------------------------------------------------------------- demo

    def start_demo(self):
        """Cheat: replay the optimal line from the opening position.

        Deliberately restarts the level first.  Demonstrating from the
        current position would show how to finish whatever mess the player
        already made; showing it from the start is what actually teaches
        the idea the level is built around.
        """
        if self.demo_busy or self.board is None:
            return
        self.cheat_used = True
        self.start_level(self.board)
        self.cheat_used = True          # start_level resets it
        self.demo_busy = True
        self.demo_sol = None
        t = threading.Thread(target=self._solve_demo)
        t.daemon = True
        t.start()

    def _solve_demo(self):
        try:
            s = Solver(self.board, max_nodes=1500000, timeout=25.0)
            self.demo_sol = s.solve(self.board.start_state)
        except Exception:
            self.demo_sol = None
        self.demo_busy = False

    def _launch_demo(self):
        sol = self.demo_sol
        self.demo_sol = None
        if not sol:
            self.set_toast(self.lang('demo_fail'))
            self.demo_mode = False
            return
        self.autoplay = list(sol)
        self.demo_total = len(sol)
        self.demo_mode = True
        self.demo_paused = False
        self.autoplay_t = 0

    def stop_demo(self):
        self.autoplay = None
        self.demo_mode = False
        self.demo_paused = False

    # -------------------------------------------------------------- toast

    def set_toast(self, text):
        self.toast = text
        self.toast_t = 2200

    # -------------------------------------------------------------- input

    def on_key(self, ev):
        if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
            now = pygame.time.get_ticks()
            if now - self.last_shift < CHEAT_GAP:
                self.cheat_open = not self.cheat_open
                self.cheat_i = 0
                self.last_shift = -9999
            else:
                self.last_shift = now
            return

        if self.cheat_open:
            self.on_cheat_key(ev)
            return

        if self.scene == 'menu':
            self.on_menu_key(ev)
        elif self.scene == 'chapters':
            self.on_chapters_key(ev)
        elif self.scene == 'levels':
            self.on_levels_key(ev)
        elif self.scene == 'codex':
            self.on_codex_key(ev)
        elif self.scene == 'settings':
            self.on_settings_key(ev)
        elif self.scene == 'play':
            self.on_play_key(ev)

    def on_menu_key(self, ev):
        if ev.key in (pygame.K_UP, pygame.K_w):
            self.menu_i = (self.menu_i - 1) % 5
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.menu_i = (self.menu_i + 1) % 5
        elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
            if self.menu_i in (0, 1):
                self.scene = 'chapters'
            elif self.menu_i == 2:
                self.codex_page = 0
                self.scene = 'codex'
            elif self.menu_i == 3:
                self.scene = 'settings'
            else:
                self.running = False
        elif ev.key == pygame.K_ESCAPE:
            self.running = False

    def on_chapters_key(self, ev):
        n = len(self.chapters)
        if ev.key in (pygame.K_LEFT, pygame.K_a):
            self.chapter_i = (self.chapter_i - 1) % n
        elif ev.key in (pygame.K_RIGHT, pygame.K_d):
            self.chapter_i = (self.chapter_i + 1) % n
        elif ev.key in (pygame.K_UP, pygame.K_w):
            self.chapter_i = (self.chapter_i - 5) % n
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.chapter_i = (self.chapter_i + 5) % n
        elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
            ch = self.chapters[self.chapter_i]
            if self.unlocked(ch):
                self.level_i = 0
                self.scene = 'levels'
            else:
                self.set_toast(self.lang('unlock_hint'))
        elif ev.key == pygame.K_ESCAPE:
            self.scene = 'menu'

    def on_levels_key(self, ev):
        ch = self.chapters[self.chapter_i]
        items = self.chapter_levels(ch)
        n = len(items)
        if ev.key in (pygame.K_LEFT, pygame.K_a):
            self.level_i = (self.level_i - 1) % n
        elif ev.key in (pygame.K_RIGHT, pygame.K_d):
            self.level_i = (self.level_i + 1) % n
        elif ev.key in (pygame.K_UP, pygame.K_w):
            self.level_i = (self.level_i - 4) % n
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.level_i = (self.level_i + 4) % n
        elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
            self.start_level(items[self.level_i])
        elif ev.key == pygame.K_ESCAPE:
            self.scene = 'chapters'

    def on_codex_key(self, ev):
        pages = len(CODEX)
        if ev.key in (pygame.K_LEFT, pygame.K_a, pygame.K_UP, pygame.K_w):
            self.codex_page = (self.codex_page - 1) % pages
        elif ev.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN,
                        pygame.K_s, pygame.K_SPACE):
            self.codex_page = (self.codex_page + 1) % pages
        elif ev.key == pygame.K_l:
            self.lang.toggle()
            self.save.data['lang'] = self.lang.code
            self.save.flush()
        elif ev.key == pygame.K_ESCAPE:
            self.scene = 'menu'

    def on_settings_key(self, ev):
        if ev.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_l):
            self.lang.toggle()
            self.save.data['lang'] = self.lang.code
            self.save.flush()
        elif ev.key == pygame.K_k:
            self.save.data['deadlock'] = not self.save.data.get('deadlock', True)
            self.save.flush()
        elif ev.key == pygame.K_j:
            self.save.data['anim'] = not self.save.data.get('anim', True)
            self.rend.enabled = bool(self.save.data['anim'])
            self.save.flush()
        elif ev.key == pygame.K_ESCAPE:
            self.scene = 'menu'

    def on_play_key(self, ev):
        if self.demo_mode:
            if ev.key == pygame.K_SPACE:
                self.demo_paused = not self.demo_paused
            elif ev.key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                self.demo_speed = min(4.0, self.demo_speed * 1.5)
            elif ev.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self.demo_speed = max(0.25, self.demo_speed / 1.5)
            elif ev.key in (pygame.K_ESCAPE, pygame.K_r):
                self.stop_demo()
                if ev.key == pygame.K_r:
                    self.restart()
            return
        if self.won:
            if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.next_level()
            elif ev.key == pygame.K_r:
                self.restart()
            elif ev.key == pygame.K_ESCAPE:
                self.scene = 'levels'
            return

        if ev.key in DIR_KEYS:
            d = DIR_KEYS[ev.key]
            if self.pending_item == 0:
                self.pending_item = -1
                self.apply(('pull', d))
            elif self.pending_item == 1:
                self.pending_item = -1
                self.apply(('bomb', d))
            else:
                self.apply(('move', d))
                self.repeat_key = ev.key
                self.repeat_t = 0
                self.repeat_started = False
            return
        self.pending_item = -1
        if ev.key in (pygame.K_z, pygame.K_BACKSPACE):
            self.undo()
            self.repeat_key = ev.key
            self.repeat_t = 0
            self.repeat_started = False
        elif ev.key == pygame.K_r:
            self.restart()
        elif ev.key == pygame.K_t:
            self.end_recording()
        elif ev.key == pygame.K_h:
            self.request_hint()
        elif ev.key == pygame.K_1:
            if self.state.items[0] > 0:
                self.pending_item = 0
            else:
                self.rend.bump()
        elif ev.key == pygame.K_2:
            if self.state.items[1] > 0:
                self.pending_item = 1
            else:
                self.rend.bump()
        elif ev.key == pygame.K_3:
            nxt = try_anchor(self.board, self.state)
            if nxt is not None:
                self.history.append(self.state)
                self.state = nxt
                self._after_move()
            else:
                self.rend.bump()
        elif ev.key == pygame.K_ESCAPE:
            self.scene = 'levels'

    def on_cheat_key(self, ev):
        if ev.key in (pygame.K_UP, pygame.K_w):
            self.cheat_i = (self.cheat_i - 1) % 5
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.cheat_i = (self.cheat_i + 1) % 5
        elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
            if self.cheat_i == 0 and self.scene == 'play':
                self.cheat_open = False
                self.start_demo()
            elif self.cheat_i == 1 and self.scene == 'play':
                self.cheat_used = True
                self.save.clear_level(self.key_of(self.board), self.moves, 0)
                self.cheat_open = False
                self.next_level()
            elif self.cheat_i == 2:
                self.save.data['all_unlocked'] = True
                self.save.flush()
                self.cheat_open = False
            elif self.cheat_i == 3:
                self.show_dead_cells = not self.show_dead_cells
                self.cheat_used = True
            else:
                self.cheat_open = False
        elif ev.key == pygame.K_ESCAPE:
            self.cheat_open = False

    def next_level(self):
        ch = self.chapters[self.chapter_i]
        items = self.chapter_levels(ch)
        if self.level_i + 1 < len(items):
            self.level_i += 1
            self.start_level(items[self.level_i])
        else:
            self.scene = 'levels'

    # --------------------------------------------------------------- loop

    def update(self, dt):
        self.rend.tick(dt)
        if self.toast_t > 0:
            self.toast_t -= dt

        if self.hint_busy is False and self.hint_solution is not None \
                and self.hint_tier > 0 and not self.hint_cells \
                and self.autoplay is None:
            self._use_hint()

        if self.repeat_key is not None:
            keys = pygame.key.get_pressed()
            if not keys[self.repeat_key]:
                self.repeat_key = None
            else:
                self.repeat_t += dt
                need = KEY_DELAY if not self.repeat_started else KEY_REPEAT
                if self.repeat_t >= need:
                    self.repeat_t = 0
                    self.repeat_started = True
                    if self.scene == 'play' and not self.won:
                        if self.repeat_key in DIR_KEYS:
                            self.apply(('move', DIR_KEYS[self.repeat_key]))
                        elif self.repeat_key in (pygame.K_z,
                                                 pygame.K_BACKSPACE):
                            self.undo()

        if self.demo_busy is False and self.demo_sol is not None:
            self._launch_demo()

        if self.autoplay is not None and not self.rend.busy():
            if not (self.demo_mode and self.demo_paused):
                self.autoplay_t += dt
                # demo runs slower than a hint replay: it is meant to be
                # watched and understood, not skipped past
                gap = (240.0 / self.demo_speed) if self.demo_mode else 110.0
                if self.autoplay_t > gap:
                    self.autoplay_t = 0
                    if self.autoplay:
                        self.apply(self.autoplay.pop(0))
                    else:
                        self.autoplay = None
                        self.demo_mode = False

        if self.won:
            self.win_t += dt

    def run(self):
        while self.running:
            dt = self.clock.tick(60)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                elif ev.type == pygame.KEYDOWN:
                    self.on_key(ev)
                elif ev.type == pygame.KEYUP:
                    if ev.key == self.repeat_key:
                        self.repeat_key = None
            self.update(dt)
            self.draw()
            pygame.display.flip()
        self.save.flush()

    # ------------------------------------------------------------ drawing

    def _t(self, key, *a):
        return self.lang(key, *a)

    def _stars(self, surf, x, y, n, size=13):
        for i in range(3):
            col = BOX_DONE if i < n else (86, 86, 92)
            pts = []
            for k in range(10):
                ang = math.pi / 2 + k * math.pi / 5
                r = size if k % 2 == 0 else size * 0.45
                pts.append((x + i * (size * 2.4) + r * math.cos(ang),
                            y - r * math.sin(ang)))
            pygame.draw.polygon(surf, col, pts)

    def draw(self):
        self.screen.fill(BG)
        if self.scene == 'menu':
            self.draw_menu()
        elif self.scene == 'chapters':
            self.draw_chapters()
        elif self.scene == 'levels':
            self.draw_levels()
        elif self.scene == 'codex':
            self.draw_codex()
        elif self.scene == 'settings':
            self.draw_settings()
        elif self.scene == 'play':
            self.draw_play()
        if self.cheat_open:
            self.draw_cheat()
        if self.toast_t > 0:
            self.draw_toast()

    def draw_toast(self):
        f = fonts.get(20)
        surf = f.render(self.toast, True, TEXT)
        pad = 14
        box = pygame.Rect(0, 0, surf.get_width() + pad * 2, surf.get_height() + pad)
        box.centerx = W // 2
        box.bottom = H - 40
        pygame.draw.rect(self.screen, PANEL, box, border_radius=6)
        pygame.draw.rect(self.screen, PANEL_EDGE, box, 1, border_radius=6)
        self.screen.blit(surf, (box.x + pad, box.y + pad // 2))

    def draw_menu(self):
        ft = fonts.get(64, bold=True)
        fs = fonts.get(20)
        title = ft.render(self._t('title'), True, TEXT)
        self.screen.blit(title, (W // 2 - title.get_width() // 2, 150))
        sub = fs.render(self._t('subtitle'), True, TEXT_DIM)
        self.screen.blit(sub, (W // 2 - sub.get_width() // 2, 228))

        fm = fonts.get(26)
        keys = ['start', 'chapters', 'codex', 'settings', 'quit']
        for i, k in enumerate(keys):
            zh, en = self.lang.both(k)
            wid = reserve(fm, zh, en)
            sel = (i == self.menu_i)
            txt = fm.render(self._t(k), True, TEXT if sel else TEXT_DIM)
            x = W // 2 - wid // 2
            y = 320 + i * 52
            if sel:
                bar = pygame.Rect(x - 26, y + 4, 8, txt.get_height() - 8)
                pygame.draw.rect(self.screen, BOX_DONE, bar, border_radius=2)
            self.screen.blit(txt, (x, y))

        done = sum(1 for b in self.levels
                   if self.save.rec(self.key_of(b)).get('cleared'))
        fi = fonts.get(17)
        info = fi.render(self._t('cleared_pct', done, len(self.levels)),
                         True, TEXT_DIM)
        self.screen.blit(info, (W // 2 - info.get_width() // 2, H - 70))

    def draw_chapters(self):
        fh = fonts.get(30, bold=True)
        head = fh.render(self._t('chapters'), True, TEXT)
        self.screen.blit(head, (60, 50))

        fc = fonts.get(22)
        fs = fonts.get(15)
        for i, ch in enumerate(self.chapters):
            col = i % 5
            row = i // 5
            x = 60 + col * 178
            y = 130 + row * 190
            box = pygame.Rect(x, y, 158, 160)
            open_ = self.unlocked(ch)
            sel = (i == self.chapter_i)
            pygame.draw.rect(self.screen, PANEL, box, border_radius=8)
            pygame.draw.rect(self.screen,
                             BOX_DONE if sel else PANEL_EDGE, box,
                             2 if sel else 1, border_radius=8)
            num = fc.render(self._t('chapter', ch), True,
                            TEXT if open_ else TEXT_DIM)
            self.screen.blit(num, (x + 16, y + 16))
            items = self.chapter_levels(ch)
            if open_:
                got = self.cleared_in(ch)
                pr = fs.render('%d / %d' % (got, len(items)), True, TEXT_DIM)
                self.screen.blit(pr, (x + 16, y + 58))
                barw = 126
                pygame.draw.rect(self.screen, (60, 60, 66),
                                 pygame.Rect(x + 16, y + 86, barw, 6),
                                 border_radius=3)
                if items:
                    pygame.draw.rect(
                        self.screen, BOX_DONE,
                        pygame.Rect(x + 16, y + 86,
                                    int(barw * got / float(len(items))), 6),
                        border_radius=3)
                stars = sum(self.save.rec(self.key_of(b)).get('stars', 0)
                            for b in items)
                st = fs.render('%d *' % stars, True, TEXT_DIM)
                self.screen.blit(st, (x + 16, y + 108))
            else:
                lk = fs.render(self._t('locked'), True, TEXT_DIM)
                self.screen.blit(lk, (x + 16, y + 58))

        fi = fonts.get(16)
        tip = fi.render(self._t('unlock_hint'), True, TEXT_DIM)
        self.screen.blit(tip, (60, H - 46))

    def draw_levels(self):
        ch = self.chapters[self.chapter_i]
        items = self.chapter_levels(ch)
        fh = fonts.get(30, bold=True)
        head = fh.render(self._t('chapter', ch), True, TEXT)
        self.screen.blit(head, (60, 50))

        fc = fonts.get(24, bold=True)
        fn = fonts.get(16)
        fs = fonts.get(14)
        for i, b in enumerate(items):
            col = i % 4
            row = i // 4
            x = 60 + col * 220
            y = 130 + row * 200
            box = pygame.Rect(x, y, 196, 172)
            sel = (i == self.level_i)
            rec = self.save.rec(self.key_of(b))
            pygame.draw.rect(self.screen, PANEL, box, border_radius=8)
            pygame.draw.rect(self.screen, BOX_DONE if sel else PANEL_EDGE,
                             box, 2 if sel else 1, border_radius=8)
            idx = fc.render('%d-%d' % (b.chapter, b.index), True, TEXT)
            self.screen.blit(idx, (x + 16, y + 14))
            name = b.name if self.lang.code == 'zh' else (b.name or '')
            if name:
                nm = fn.render(name, True, TEXT_DIM)
                self.screen.blit(nm, (x + 16, y + 50))
            self._stars(self.screen, x + 26, y + 104, rec.get('stars', 0))
            if rec.get('cleared'):
                bs = fs.render('%s %d  /  %s %d' %
                               (self._t('best'), rec.get('best', 0),
                                self._t('par'), b.par), True, TEXT_DIM)
            else:
                bs = fs.render('%s %d' % (self._t('par'), b.par), True, TEXT_DIM)
            self.screen.blit(bs, (x + 16, y + 132))

    def draw_settings(self):
        fh = fonts.get(30, bold=True)
        self.screen.blit(fh.render(self._t('settings'), True, TEXT), (60, 50))
        fm = fonts.get(22)
        fi = fonts.get(16)
        rows = [
            ('lang', 'Enter', u'\u4e2d\u6587' if self.lang.code == 'zh' else 'English'),
            ('deadlock_on', 'K', self._t('on') if self.save.data.get('deadlock', True) else self._t('off')),
            ('anim_on', 'J', self._t('on') if self.save.data.get('anim', True) else self._t('off')),
        ]
        for i, (key, hot, val) in enumerate(rows):
            y = 150 + i * 56
            zh, en = self.lang.both(key)
            self.screen.blit(fm.render(self._t(key), True, TEXT), (80, y))
            self.screen.blit(fm.render(val, True, BOX_DONE), (80 + max(220, reserve(fm, zh, en) + 40), y))
            self.screen.blit(fi.render('[%s]' % hot, True, TEXT_DIM), (W - 140, y + 4))
        self.screen.blit(fi.render(self._t('keys'), True, TEXT_DIM), (80, H - 110))
        self.screen.blit(fi.render(self._t('keys_item'), True, TEXT_DIM), (80, H - 82))
        self.screen.blit(fi.render(self._t('cheat') + ':  Shift x2', True, TEXT_DIM), (80, H - 54))

    def draw_play(self):
        board = self.board
        area = pygame.Rect(30, 96, W - 300, H - 130)
        self.rend.fit(board, area)
        hint = {'cells': self.hint_cells} if self.hint_cells else None
        self.rend.draw(board, self.state, hint=hint,
                       dead_cells=self.dead_cells,
                       show_dead=self.show_dead_cells)
        self.draw_hud()
        if self.demo_busy:
            f = fonts.get(20, bold=True)
            self.screen.blit(f.render(self._t('demo_solving'), True, BOX_DONE),
                             (34, 62))
        elif self.demo_mode:
            self.draw_demo_hud()
        if self.won:
            self.draw_win()

    def draw_hud(self):
        board = self.board
        st = self.state
        fh = fonts.get(24, bold=True)
        fm = fonts.get(19)
        fs = fonts.get(15)

        head = '%d-%d' % (board.chapter, board.index)
        self.screen.blit(fh.render(head, True, TEXT), (34, 30))
        if board.name:
            self.screen.blit(fm.render(board.name, True, TEXT_DIM), (110, 36))

        panel = pygame.Rect(W - 250, 96, 220, H - 130)
        pygame.draw.rect(self.screen, PANEL, panel, border_radius=8)
        pygame.draw.rect(self.screen, PANEL_EDGE, panel, 1, border_radius=8)
        px, py = panel.x + 18, panel.y + 20

        zh, en = self.lang.both('moves')
        lw = max(reserve(fm, zh, en),
                 reserve(fm, *self.lang.both('par')),
                 reserve(fm, *self.lang.both('best'))) + 16
        rec = self.save.rec(self.key_of(board))
        rows = [(self._t('moves'), str(self.moves)),
                (self._t('par'), str(board.par)),
                (self._t('best'), str(rec.get('best', '-')))]
        for i, (k, v) in enumerate(rows):
            self.screen.blit(fm.render(k, True, TEXT_DIM), (px, py + i * 30))
            self.screen.blit(fm.render(v, True, TEXT), (px + lw, py + i * 30))

        py += 106
        pull, bomb, anchor = st.items
        if any(board.items0):
            self.screen.blit(fm.render(self._t('items'), True, TEXT_DIM), (px, py))
            py += 30
            for i, (k, n, hot) in enumerate((('pull', pull, '1'),
                                             ('bomb', bomb, '2'),
                                             ('anchor', anchor, '3'))):
                if board.items0[i] <= 0:
                    continue
                col = TEXT if n > 0 else (86, 86, 92)
                sel = (self.pending_item == i)
                label = '[%s] %s  x%d' % (hot, self._t(k), n)
                self.screen.blit(fm.render(label, True,
                                           BOX_DONE if sel else col), (px, py))
                py += 28
            py += 8

        if st.rec is not None:
            self.screen.blit(fm.render(self._t('echo_rec'), True, BOX_DONE),
                             (px, py))
            py += 26
            left = board.echo_limit - len(st.rec)
            self.screen.blit(fs.render(self._t('echo_left', left), True,
                                       TEXT_DIM), (px, py))
            py += 30
        elif st.echo >= 0 and st.equeue:
            self.screen.blit(fs.render(self._t('echo_left', len(st.equeue)),
                                       True, TEXT_DIM), (px, py))
            py += 30

        if self.hint_busy:
            self.screen.blit(fs.render('...', True, TEXT_DIM), (px, py))
            py += 24
        elif self.hint_tier:
            self.screen.blit(fs.render(self._t('hint') + ' %d' % self.hint_tier,
                                       True, TEXT_DIM), (px, py))
            py += 24

        if self.is_dead_now and self.save.data.get('deadlock', True) \
                and board.chapter < 9:
            r = pygame.Rect(panel.right - 46, panel.y + 16, 28, 28)
            pygame.draw.circle(self.screen, (110, 110, 116), r.center, 13, 2)
            self.screen.blit(fm.render('!', True, (150, 150, 156)),
                             (r.centerx - 3, r.centery - 12))
            self.screen.blit(fs.render(self._t('deadlock'), True, (128, 128, 134)),
                             (panel.x + 18, panel.bottom - 40))

        fi = fonts.get(14)
        self.screen.blit(fi.render(self._t('keys'), True, TEXT_DIM), (34, H - 28))

    def draw_win(self):
        t = min(1.0, self.win_t / 600.0)
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((16, 16, 18, int(150 * t)))
        self.screen.blit(overlay, (0, 0))
        fh = fonts.get(46, bold=True)
        fm = fonts.get(20)
        stars = self.stars_for(self.moves)
        txt = fh.render(self._t('cleared'), True, TEXT)
        self.screen.blit(txt, (W // 2 - txt.get_width() // 2, H // 2 - 110))
        self._stars(self.screen, W // 2 - 46, H // 2 - 20, stars, 18)
        info = fm.render('%s %d   %s %d' % (self._t('moves'), self.moves,
                                            self._t('par'), self.board.par),
                         True, TEXT_DIM)
        self.screen.blit(info, (W // 2 - info.get_width() // 2, H // 2 + 30))
        tip = fm.render('Enter: %s    R: %s    Esc: %s' %
                        (self._t('next'), self._t('retry'), self._t('back')),
                        True, TEXT_DIM)
        self.screen.blit(tip, (W // 2 - tip.get_width() // 2, H // 2 + 80))

    def draw_codex(self):
        page = self.codex_page % len(CODEX)
        zh, en, rows = CODEX[page]
        fh = fonts.get(30, bold=True)
        ft = fonts.get(20, bold=True)
        fd = fonts.get(16)
        fi = fonts.get(15)

        self.screen.blit(fh.render(self._t('codex'), True, TEXT), (60, 44))
        title = zh if self.lang.code == 'zh' else en
        self.screen.blit(ft.render(title, True, BOX_DONE), (200, 52))

        # page dots
        for i in range(len(CODEX)):
            c = BOX_DONE if i == page else (76, 76, 82)
            pygame.draw.circle(self.screen, c, (W - 150 + i * 22, 60), 5)

        y = 116
        for kind, nkey, dkey in rows:
            card = pygame.Rect(56, y, W - 112, 96)
            pygame.draw.rect(self.screen, PANEL, card, border_radius=8)
            pygame.draw.rect(self.screen, PANEL_EDGE, card, 1, border_radius=8)

            cell = pygame.Rect(card.x + 22, card.y + 22, 52, 52)
            pygame.draw.rect(self.screen, (248, 248, 245),
                             cell.inflate(8, 8), border_radius=4)
            self.rend.draw_sample(cell, kind)

            self.screen.blit(ft.render(self._t(nkey), True, TEXT),
                             (card.x + 100, card.y + 20))
            desc = self._t(dkey)
            # wrap by measured width, since the same line is much wider in
            # English than in Chinese
            avail = card.width - 130
            words = list(desc) if self.lang.code == 'zh' else desc.split(' ')
            joiner = '' if self.lang.code == 'zh' else ' '
            line, lines = '', []
            for w in words:
                trial = (line + joiner + w) if line else w
                if fd.size(trial)[0] > avail and line:
                    lines.append(line)
                    line = w
                else:
                    line = trial
            if line:
                lines.append(line)
            for k, ln in enumerate(lines[:2]):
                self.screen.blit(fd.render(ln, True, TEXT_DIM),
                                 (card.x + 100, card.y + 50 + k * 21))
            y += 106

        if page == len(CODEX) - 1:
            note = self._t('c_items_note')
            self.screen.blit(fi.render(note, True, TEXT_DIM), (60, y + 4))

        self.screen.blit(fi.render(self._t('codex_hint'), True, TEXT_DIM),
                         (60, H - 34))

    def draw_demo_hud(self):
        fm = fonts.get(20, bold=True)
        fs = fonts.get(15)
        bar = pygame.Rect(30, 58, W - 300, 30)
        done = self.demo_total - len(self.autoplay or ())
        label = self._t('demo_running', done, self.demo_total)
        if self.demo_paused:
            label += '   ' + self._t('demo_paused')
        self.screen.blit(fm.render(label, True, BOX_DONE), (bar.x + 4, bar.y))
        self.screen.blit(fs.render(self._t('speed', self.demo_speed), True,
                                   TEXT_DIM), (bar.x + 250, bar.y + 4))
        self.screen.blit(fs.render(self._t('demo_keys'), True, TEXT_DIM),
                         (bar.x + 360, bar.y + 4))
        if self.demo_total:
            track = pygame.Rect(bar.x + 4, bar.bottom + 2, bar.width - 8, 4)
            pygame.draw.rect(self.screen, (60, 60, 66), track, border_radius=2)
            fill = pygame.Rect(track.x, track.y,
                               int(track.width * done / float(self.demo_total)),
                               4)
            pygame.draw.rect(self.screen, BOX_DONE, fill, border_radius=2)

    def draw_cheat(self):
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((10, 10, 12, 190))
        self.screen.blit(overlay, (0, 0))
        box = pygame.Rect(0, 0, 460, 320)
        box.center = (W // 2, H // 2)
        pygame.draw.rect(self.screen, PANEL, box, border_radius=10)
        pygame.draw.rect(self.screen, PANEL_EDGE, box, 1, border_radius=10)
        fh = fonts.get(26, bold=True)
        fm = fonts.get(20)
        fi = fonts.get(14)
        self.screen.blit(fh.render(self._t('cheat'), True, TEXT),
                         (box.x + 28, box.y + 22))
        keys = ['cheat_demo', 'cheat_skip', 'cheat_all', 'cheat_dead',
                'cheat_close']
        for i, k in enumerate(keys):
            y = box.y + 78 + i * 40
            sel = (i == self.cheat_i)
            if sel:
                pygame.draw.rect(self.screen, BOX_DONE,
                                 pygame.Rect(box.x + 18, y + 4, 6, 20),
                                 border_radius=2)
            self.screen.blit(fm.render(self._t(k), True,
                                       TEXT if sel else TEXT_DIM),
                             (box.x + 36, y))
        self.screen.blit(fi.render(self._t('cheat_note'), True, TEXT_DIM),
                         (box.x + 28, box.bottom - 34))
