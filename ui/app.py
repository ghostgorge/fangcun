# -*- coding: utf-8 -*-
"""
Application layer: scenes, input, progression, save data.

Two decisions here carry most of the design weight.

1. Undo is unlimited and free.  The punishment for a mistake is a lower
   star rating, never lost time.  Sokoban's traditional "restart the level"
   penalty does not make the game harder, it makes people quit; the
   difficulty lives in reaching par, which unlimited undo does not help
   with at all.

2. The lost-position mark informs but never acts.  It shows a quiet note
   when the position is provably lost.  It does not pop up, does not
   restart for you, and stays silent in the finale.  Being told you are dead
   saves pointless shoving; being *rescued* would remove the tension the
   whole game is built on.

Every action a player takes goes through ``apply`` -> ``rules.step_game``
and costs what ``rules.action_cost`` says, so the number on screen and the
solver's par are always counting the same thing.
"""

import json
import math
import os
import sys
import threading

import pygame

from ..core.board import (UP, DOWN, LEFT, RIGHT, DIRS, ANCHOR, SWAP, FAN,
                          LAMP, AIMED, ITEM_KEYS)
from ..core.rules import (step_game, start_recording, finish_recording,
                          action_cost)
from ..core.sight import lit_cells
from ..levels.loader import (load_file, format_solution, parse_solution,
                             fingerprint, LevelError)
from ..solver.deadlock import DeadlockTable
from ..solver.search import Solver
from . import device
from . import fonts
from . import lessons
from . import sprites as S
from . import theme
from .i18n import Lang
from .legacy import V3
from .paper import (Canvas, CREAM, bordered, clamp, ease_out, mix, pop, shade,
                    shadow, textured)
from .render import Renderer, thumbnail
from .scenery import Curtain, Scenery, W, H
from .sound import Sounds, Music, PIECES, TITLE
from .workshop import Workshop

KEY_DELAY = 250
KEY_REPEAT = 105
HOLD_DELAY = 330                 # a finger that rests after a swipe walks on
SWIPE = 34                       # how far it has to go to mean a direction
CHEAT_GAP = 400
WALK_MS = 95                  # pace of click-to-walk
LIBRARY = 4                   # how scores are filed: 4 = by fingerprint

DIR_KEYS = {
    pygame.K_UP: UP, pygame.K_w: UP,
    pygame.K_DOWN: DOWN, pygame.K_s: DOWN,
    pygame.K_LEFT: LEFT, pygame.K_a: LEFT,
    pygame.K_RIGHT: RIGHT, pygame.K_d: RIGHT,
}
# the first, second, third... item of the level, as listed in the panel
ITEM_KEYCODES = dict((getattr(pygame, 'K_%d' % (n + 1)), n)
                     for n in range(len(ITEM_KEYS)))
CONFIRM = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)

STAGE = pygame.Rect(24, 86, 980, 690)
PANEL = pygame.Rect(1022, 24, 234, 752)

# The codex: every lesson there is, grouped.
CODEX = [
    ('p_basic', ('c_box',)),
    ('p_terrain', ('c_pit', 'c_deep', 'c_ice', 'c_thin', 'c_wind')),
    ('p_mech', ('c_plate', 'c_flap', 'c_portal', 'c_pad')),
    ('p_people', ('c_red', 'c_twin')),
    ('p_items', ('c_pull', 'c_bomb', 'c_anchor', 'c_swap', 'c_fan', 'c_dye',
                 'c_patch', 'c_glue')),
    ('p_night', ('c_dark',)),
]
ENTRIES = [key for _, keys in CODEX for key in keys]

EMBLEMS = {1: 'box', 2: 'pit', 3: 'ice', 4: 'red', 5: 'portal',
           6: 'thin', 7: 'bomb', 8: 'twin', 9: 'dye', 10: 'glue',
           11: 'lamp', 12: 'wind', 13: 'door', 14: 'pad', 15: 'flap',
           16: 'swap', 17: 'box_done'}


def grade(board):
    """1..5 knots, from the measured difficulty."""
    return grade_of(board.rating)


def grade_of(rating):
    return int(clamp(1 + (rating - 480) // 240, 1, 5))


# ------------------------------------------------------------------- save

def save_path():
    return os.path.join(device.folder(), 'save.json')


class Save(object):

    def __init__(self):
        self.data = {'library': LIBRARY, 'levels': {}, 'lang': 'zh',
                     'deadlock': True, 'anim': True, 'sound': 2, 'music': 2,
                     'seen': [], 'progress': {}}
        self.migrated = False
        self.load()

    def load(self):
        try:
            f = open(save_path(), 'r', encoding='utf-8')
            got = json.load(f)
            f.close()
        except Exception:
            return
        if not isinstance(got, dict):
            return
        old = got.get('library', 1)
        if old != LIBRARY:
            # Levels that are still around take their scores along.  The
            # others are gone; what was achieved there is set aside.
            was = got.get('levels') or {}
            if was:
                got['levels_v%s' % old] = was
                self.migrated = 'kept' if old == 3 else 'new'
            for key in ('levels', 'progress'):
                table = got.get(key) or {}
                got[key] = dict((V3[k], v) for k, v in table.items()
                                if k in V3) if old == 3 else {}
            got['library'] = LIBRARY
        self.data.update(got)

    def flush(self):
        try:
            f = open(save_path(), 'w', encoding='utf-8')
            json.dump(self.data, f, ensure_ascii=False, indent=1)
            f.close()
        except Exception:
            pass

    def rec(self, key):
        return self.data['levels'].get(key, {})

    def clear_level(self, key, moves, stars, rated=True):
        """Record a clear.  Unrated clears (demo, skip) count as cleared but
        never touch the best score."""
        cur = self.data['levels'].setdefault(key, {})
        cur['cleared'] = True
        if rated and ('best' not in cur or moves < cur['best']):
            cur['best'] = moves
        cur['stars'] = max(cur.get('stars', 0), stars)
        self.flush()

    def attempt(self, key):
        cur = self.data['levels'].setdefault(key, {})
        cur['tries'] = cur.get('tries', 0) + 1


# --------------------------------------------------------------- paper UI

@S.cached
def card(w, h, color, radius=14, edge=3, lift=6):
    """A sheet of paper with a shadow.  Blit at (x - 12, y - 12)."""
    c = Canvas(w, h, ss=2, base=color)
    c.rect(shade(color, .45) if sum(color) < 600 else CREAM, 0, 0, w, h,
           radius)
    c.rect(color, edge, edge, w - 2 * edge, h - 2 * edge,
           max(2, radius - edge))
    sheet = textured(c.done())
    out = pygame.Surface((w + 24, h + 24 + lift), pygame.SRCALPHA)
    out.fill((30, 16, 30, 0))
    sh = shadow(sheet, 6, 84, 12)
    out.blit(sh, (lift // 2, lift))
    out.blit(sheet, (12, 12))
    return out.convert_alpha()


class Game(Workshop):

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
        self.scenes = {}                   # chapter -> Scenery
        self.curtain = Curtain()
        self.snd = Sounds(self.save.data.get('sound', 2))
        self.snd.warm()
        self.music = Music(self.save.data.get('music', 2), self.snd.ok)
        self.time = 0.0
        self.kept_at = 0.0
        self.menu_i = 0
        self.chapter_i = 0
        self.level_i = 0
        self.codex_i = 0
        self.codex_stage = None
        self.lesson = None                 # LessonStage on show
        self.lesson_queue = []             # keys still to be shown
        self.settings_i = 0
        self.running = True
        self.hot = []                      # clickable areas of this frame
        self.mouse = (-1, -1)
        self.texts = {}
        self.cheat_open = False
        self.cheat_i = 0
        self.last_shift = -9999
        self.toast = ''
        self.toast_t = 0
        self.board = None
        self.own = None                    # the sheet, if it is a home-made
        self.origin = 'levels'             # where leaving the level leads
        self.open_workshop(os.path.join(os.path.dirname(save_path()),
                                        'my_levels.xsb'))
        pygame.key.stop_text_input()       # or an input method eats WASD
        self.job = 0                       # id of the newest solver request
        self.solver = None
        self._reset_play()
        if self.save.migrated:
            self.set_toast(self._t('migrated_' + self.save.migrated), 5200)

    def _reset_play(self):
        self.state = None
        self.history = []                  # (state, moves, action) per turn
        self.future = []                   # undone actions, last one first
        self.moves = 0
        self.dl = None
        self.dead_cells = frozenset()
        self.is_dead_now = False
        self.lit_for = (None, None)        # state -> lit cells, remembered
        self.rec_base = None               # (state, moves, history length)
        self.rec_wait = 0.0                # full tape: rewind when it hits 0
        self.hint_tier = 0
        self.hint_cells = ()
        self.on_line = {}                  # state -> rest of known solution
        self.stop_solver()
        self.answer = None
        self.asking = None                 # 'hint' or 'demo' while solving
        self.autoplay = None
        self.autoplay_t = 0
        self.demo_mode = False
        self.demo_paused = False
        self.demo_speed = 1.0
        self.demo_total = 0
        self.won = False
        self.win_t = 0
        self.new_best = False
        self.stamped = 0
        self.cheat_used = False
        self.show_dead_cells = False
        self.pending_item = -1
        self.walk = []
        self.walk_t = 0
        self.repeat_key = None
        self.repeat_t = 0
        self.repeat_started = False
        self.finger = None                 # where a touch began, or turned
        self.swipe = None                  # direction the finger is dragging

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
        if not board.key:
            board.key = fingerprint(board)
        return board.key

    grade_of = staticmethod(grade_of)

    def cleared(self, board):
        return bool(self.save.rec(self.key_of(board)).get('cleared'))

    def cleared_in(self, ch):
        return sum(1 for b in self.chapter_levels(ch) if self.cleared(b))

    def unlocked(self, ch):
        i = self.chapters.index(ch)
        if i == 0 or self.save.data.get('all_unlocked'):
            return True
        # chapters may be put in later: what was reached once stays open
        if any(self.cleared(b) for b in self.levels if b.chapter >= ch):
            return True
        prev = self.chapters[i - 1]
        need = int(math.ceil(len(self.chapter_levels(prev)) * 0.6))
        return self.cleared_in(prev) >= need

    def continue_at(self):
        """First level still to be cleared among the open chapters."""
        for b in self.levels:
            if self.unlocked(b.chapter) and not self.cleared(b):
                return b
        return self.levels[0]

    # ------------------------------------------------------------- scenes

    def scenery(self, ch=0):
        if ch not in self.scenes:
            self.scenes[ch] = Scenery(theme.of(ch) if ch else theme.MENU,
                                      ch + 1)
        return self.scenes[ch]

    def go(self, scene, before=None):
        """Change scene behind the paper curtain."""
        th = self.board_theme() if self.scene == 'play' else theme.MENU

        def switch():
            if before:
                before()
            self.scene = scene
        self.snd.play('page')
        self.curtain.go(switch, th.wall, instant=not self.rend.enabled)

    def board_theme(self):
        return theme.of(self.board.chapter) if self.board else theme.MENU

    def open_level(self, board, own=None, origin='levels'):
        self.own, self.origin = own, origin
        if own is None:
            self.chapter_i = self.chapters.index(board.chapter)
            self.level_i = self.chapter_levels(board.chapter).index(board)

        def ready():
            # Everything is cut out and cached on first use.  Do that now,
            # behind the closed curtain, not in the middle of the intro.
            self.start_level(board)
            self.resume()
            seen = self.save.data['seen']
            self.show_lessons([k for k in lessons.needed(board)
                               if k not in seen])
            intro, self.rend.intro = self.rend.intro, 1e9
            self.draw_play()
            self.rend.intro = intro
        self.go('play', ready)

    # ------------------------------------------------------------ lessons

    def show_lessons(self, keys):
        """Play these mechanics on a card, one after another."""
        self.lesson_queue = list(keys)
        self._next_lesson()

    def _next_lesson(self):
        if not self.lesson_queue:
            self.lesson = None
            return
        ch = self.board.chapter if self.scene == 'play' or self.board else 1
        self.lesson = lessons.LessonStage(self.lesson_queue[0], (644, 250),
                                          ch)

    def dismiss_lesson(self):
        if self.lesson is None:
            return
        key = self.lesson_queue.pop(0)
        if key not in self.save.data['seen']:
            self.save.data['seen'].append(key)
            self.save.flush()
        self.snd.play('page')
        self._next_lesson()

    # -------------------------------------------------- leaving and resuming

    def keep_progress(self):
        """Remember an unfinished attempt.  Levels are long now; closing the
        window should not cost anybody their evening."""
        if self.scene != 'play' or self.board is None:
            return
        if self.state is not None and self.state.rec is not None:
            self.end_recording()
        kept, key = self.save.data['progress'], self.key_of(self.board)
        if self.won or self.cheat_used or not self.history:
            kept.pop(key, None)
        else:
            kept[key] = {'line': format_solution([h[2] for h in
                                                  self.history]),
                         'hint': self.hint_tier}
        self.save.flush()

    def resume(self):
        """Replay the remembered attempt, if there is one."""
        got = self.save.data['progress'].get(self.key_of(self.board))
        if not got:
            return
        st, moves, history = self.state, 0, []
        try:
            for act in parse_solution(got['line']):
                nxt = step_game(self.board, st, act)
                if nxt is None:
                    return
                self.rend.known |= lit_cells(self.board, nxt) \
                    if self.board.dark else set()
                history.append((st, moves, act))
                st, moves = nxt, moves + action_cost(act)
        except (LevelError, KeyError, TypeError):
            return
        if not history or st.is_won(self.board):
            return
        self.state, self.moves, self.history = st, moves, history
        self.hint_tier = int(got.get('hint', 0))
        self.is_dead_now = bool(self.dl.is_dead(st))
        self.rend.reset(self.board, st, self.stage_rect())
        self.set_toast(self._t('resumed', moves), 3200)

    # --------------------------------------------------------------- play

    def stage_rect(self):
        return STAGE

    def slots(self):
        """Items this level deals in, in panel order."""
        b = self.board
        return [s for s in range(len(ITEM_KEYS))
                if b.items0[s] or s in b.loot.values()]

    def start_level(self, board, intro=True):
        self.board = board
        self._reset_play()
        self.state = board.start_state
        self.dl = DeadlockTable(board)
        self.dead_cells = self.dl.dead_cells
        st, line = board.start_state, list(board.solution)
        for k, act in enumerate(line):
            self.on_line[st.plain(board)] = line[k:]
            st = step_game(board, st, act)
            if st is None:                 # stale recording: ignore it
                self.on_line = {}
                break
        self.scene = 'play'
        self.rend.reset(board, self.state, self.stage_rect(), intro)
        self.save.attempt(self.key_of(board))

    def stars_for(self, moves):
        par = self.board.par or moves
        if moves <= par:
            s = 3
        elif moves <= max(par + 2, int(par * 1.15)):
            s = 2
        else:
            s = 1
        if self.hint_tier >= 3 or self.cheat_used:
            return 0
        return min(s, 3 - self.hint_tier)

    def apply(self, action):
        """Apply one action.  NEVER gated on animation.

        v1.0 refused input while a move animation played.  Dropping a
        player's input is never acceptable in a puzzle game: the logical
        state advances immediately and the renderer catches up, cutting the
        previous animation short if it has to.
        """
        if self.won or self.state is None:
            return False
        if self.rec_wait > 0:              # tape is full: rewind first
            self.end_recording()
        trace = []
        nxt = step_game(self.board, self.state, action, trace)
        if nxt is None:
            self.rend.bump(action[1] if action[0] == 'move' else None)
            self.snd.play('bump')
            return False
        self.history.append((self.state, self.moves, action))
        self.future = []
        if self.board.dark:
            self.rend.known |= lit_cells(self.board, nxt)
        self.rend.begin(self.board, self.state, nxt, trace, action)
        self._sound_of(self.state, nxt, trace, action)
        self.state = nxt
        self.moves += action_cost(action)
        self.hint_cells = ()
        self._after_move()
        return True

    def _lit(self, st):
        b = self.board
        return sum(1 for g in b.goals if g in st.boxes
                   and (g in b.red_goals) == (g in st.red))

    def _sound_of(self, old, new, trace, action):
        """What this turn sounds like.  Late events wait for the picture."""
        play, later = self.snd.play, self.rend._after
        b = self.board
        paths = [(who, path) for who, _, path in trace]
        pushed = [p for who, p in paths if who == 'box']
        if action[0] == 'fan':
            play('fan')
        elif action[0] in ('swap', 'anchor'):
            play('warp')
        elif action[0] in ('dye', 'patch', 'glue', 'lamp'):
            play('item')
        elif action[0] == 'bomb':
            play('tear')
        elif pushed or action[0] == 'pull':
            play('push')
        else:
            play('step' if self.moves % 2 else 'step2')
        if any(len(p) > 2 for _, p in paths):
            play('slide', .8)
        if any(how == 'warp' for _, p in paths for _, how in p):
            later(80, lambda: play('warp', .8))
        reach = 120 + 52 * max([len(p) - 1 for _, p in paths] or [0])
        if len(new.boxes) < len(old.boxes):
            later(reach + 40, lambda: play('fall'))
        if new.pits - old.pits:
            later(60, lambda: play('tear', .8))
        if new.flip != old.flip:
            later(reach, lambda: play('flap'))
        if b.doors and b.is_open_door(old) != b.is_open_door(new):
            later(reach, lambda: play('gate'))
        if len(new.loot) < len(old.loot):
            later(reach, lambda: play('item'))
        before, now = self._lit(old), self._lit(new)
        if new.is_won(b):
            later(reach, lambda: play('win'))
        elif now > before:
            # the scale climbs with every box that lights up
            later(reach, lambda: self.snd.light(now - 1))

    def _after_move(self):
        st = self.state
        self.is_dead_now = bool(self.dl.is_dead(st))
        if st.is_won(self.board):
            self.won = True
            self.win_t = 0
            self.walk = []
            self.repeat_key = None
            key = self.key_of(self.board)
            best = self.save.rec(key).get('best')
            rated = not (self.cheat_used or self.hint_tier >= 3)
            self.new_best = rated and (best is None or self.moves < best)
            self.save.data['progress'].pop(key, None)
            self.save.clear_level(key, self.moves,
                                  self.stars_for(self.moves), rated)
            self.rend.celebrate()
        elif st.rec is not None and len(st.rec) >= self.board.echo_limit:
            self.rec_wait = 420.0

    # -- echo -------------------------------------------------------------

    def toggle_recording(self):
        if self.won:
            return
        if self.state.rec is not None:
            self.end_recording()
            return
        armed = start_recording(self.board, self.state)
        if armed is None:
            if self.board.echo_limit:
                self.set_toast(self._t('rec_done' if self.state.echo >= 0
                                       else 'rec_where'))
            return
        self.pending_item = -1
        self.rec_base = (self.state, self.moves, len(self.history))
        self.state = armed

    def end_recording(self):
        self.rec_wait = 0.0
        if self.state.rec is None or self.rec_base is None:
            return
        seq = self.state.rec
        base, moves, depth = self.rec_base
        self.rec_base = None
        self.future = []
        now = self.state
        del self.history[depth:]
        if seq:
            # walking the tape was real footwork, so it stays on the counter
            self.history.append((base, moves, ('echo', tuple(seq))))
            self.state = finish_recording(base, seq)
            self.moves = moves + len(seq)
        else:
            self.state = base
        self.rend.begin(self.board, now, self.state)
        self.is_dead_now = bool(self.dl.is_dead(self.state))

    # -- undo, restart ------------------------------------------------------

    def undo(self):
        if self.won or self.state is None:
            return
        self.pending_item = -1
        self.hint_cells = ()
        self.walk = []
        self.rec_wait = 0.0
        if self.rec_base and len(self.history) <= self.rec_base[2]:
            self.state = self.rec_base[0]  # nothing on tape: just disarm
            self.rec_base = None
            return
        if not self.history:
            return
        now = self.state
        self.state, self.moves, act = self.history.pop()
        self.future.append(act)
        self.rend.begin(self.board, now, self.state)
        self.snd.play('undo')
        self.is_dead_now = bool(self.dl.is_dead(self.state))

    def redo(self):
        if self.won or not self.future:
            return
        future = self.future
        self.apply(future.pop())
        self.future = future               # apply() forgets it: not here

    def restart(self):
        used, tier = self.cheat_used, self.hint_tier
        self.start_level(self.board, intro=False)
        # a restart must not launder a demo or a hint into three stars the
        # moment after they were shown... but a fresh visit to the level may
        self.cheat_used, self.hint_tier = used, tier

    # -- items --------------------------------------------------------------

    def aims(self, slot=None):
        """[(direction, cell)] where the armed item would do something."""
        slot = self.pending_item if slot is None else slot
        if slot not in AIMED:
            return []
        out = []
        for d in DIRS:
            if step_game(self.board, self.state,
                         (ITEM_KEYS[slot], d)) is not None:
                out.append((d, self.state.player + self.board.deltas[d]))
        return out

    def previews(self):
        """[(from, to)]: where the armed item would send a box.  Only for
        items that reach across the board, where counting cells is no fun."""
        slot = self.pending_item
        if slot not in (FAN, SWAP):
            return []
        old, out = self.state, []
        for d, _ in self.aims():
            new = step_game(self.board, old, (ITEM_KEYS[slot], d))
            src = old.boxes - new.boxes
            dst = (new.boxes - old.boxes) or (old.pits - new.pits) \
                or (new.half - old.half)
            if src and dst:
                out.append((min(src), min(dst)))
        return out

    def use_item(self, slot):
        if self.won or self.state.rec is not None:
            return
        if slot in (ANCHOR, LAMP):         # used on the spot, no aiming
            self.pending_item = -1
            self.apply((ITEM_KEYS[slot],))
            return
        if self.pending_item == slot or self.state.items[slot] <= 0:
            self.pending_item = -1
            if self.state.items[slot] <= 0:
                self.rend.bump()
                self.snd.play('bump')
            return
        if not self.aims(slot):
            self.set_toast(self._t('no_target'))
            self.rend.bump()
            return
        self.pending_item = slot
        self.snd.play('click')

    def push_dir(self, d):
        """A direction from the keyboard or the mouse."""
        slot, self.pending_item = self.pending_item, -1
        if slot >= 0:
            return self.apply((ITEM_KEYS[slot], d))
        return self.apply(('move', d))

    # -- click to walk ------------------------------------------------------

    def click_cell(self, cell):
        b, st = self.board, self.state
        diff = cell - st.player
        for d in DIRS:
            if b.deltas[d] == diff:
                self.push_dir(d)
                return
        if self.pending_item >= 0:         # aim at any cell in that line
            x0, y0 = b.xy(st.player)
            x1, y1 = b.xy(cell)
            if x0 == x1 or y0 == y1:
                self.push_dir(RIGHT if x1 > x0 else LEFT if x1 < x0
                              else DOWN if y1 > y0 else UP)
            else:
                self.pending_item = -1
            return
        self.walk = self.find_walk(cell)
        self.walk_t = WALK_MS

    def find_walk(self, cell):
        """Shortest stroll to a cell that disturbs nothing on the way.

        With a twin or a live echo every step has consequences, so there
        only neighbouring cells can be clicked.
        """
        b, st = self.board, self.state
        if b.dark and cell not in self.rend.known:
            return []                      # no telling whether one can
        if cell not in b.floor_cells or st.twin >= 0 or st.equeue \
                or st.rec is not None:
            return []
        seen = {st.player: []}
        queue = [st]
        while queue:
            cur = queue.pop(0)
            if cur.player == cell:
                return seen[cell]
            for d in DIRS:
                nxt = step_game(b, cur, ('move', d))
                if nxt is None or nxt.player in seen:
                    continue
                if nxt.boxes != st.boxes or nxt.thin != st.thin \
                        or nxt.flip != st.flip:
                    continue
                seen[nxt.player] = seen[cur.player] + [('move', d)]
                queue.append(nxt)
        return []

    # --------------------------------------------------------- hint, demo

    def stop_solver(self):
        if self.solver is not None:
            self.solver.cancelled = True
            self.solver = None
        self.job += 1

    def ask(self, purpose):
        """Find a line from the current state, on a thread if need be."""
        known = self.on_line.get(self.state.plain(self.board))
        self.stop_solver()
        self.asking = purpose
        if known is not None:
            self.answer = (self.job, known, '')
            return
        job, start = self.job, self.state
        solver = self.solver = Solver(self.board, max_nodes=900000,
                                      timeout=20.0)

        def work():
            try:
                sol = solver.solve(start)
                self.answer = (job, sol, solver.reason)
            except Exception as exc:
                self.answer = (job, None, repr(exc))
        t = threading.Thread(target=work)
        t.daemon = True
        t.start()

    def take_answer(self):
        if self.answer is None:
            return
        job, sol, reason = self.answer
        self.answer = None
        if job != self.job:
            return                         # the position has moved on
        purpose, self.asking = self.asking, None
        if not sol:
            if purpose == 'demo':
                self.set_toast(self._t('demo_fail'))
            else:
                lost = reason in ('unreachable', 'exhausted')
                self.set_toast(self._t('hint_lost' if lost else 'no_hint'))
            return
        if purpose == 'demo':
            self._play_line(sol)
        else:
            self._show_hint(sol)

    def request_hint(self):
        if self.asking or self.won or self.autoplay is not None:
            return
        if self.state.rec is not None:
            self.end_recording()
        self.walk = []
        self.ask('hint')

    def _show_hint(self, sol):
        """Tier 1 marks the box, tier 2 adds where it goes, tier 3 plays it
        out.  The rating only drops once there is something to show."""
        self.hint_tier = min(3, self.hint_tier + 1)
        if self.hint_tier >= 3:
            self._play_line(sol, demo=False)
            return
        cur, first, dest = self.state, None, None
        for act in sol:
            nxt = step_game(self.board, cur, act)
            gone = cur.boxes - nxt.boxes
            if gone:
                first = min(gone)
                arrived = nxt.boxes - cur.boxes
                dest = min(arrived) if arrived else None
                break
            cur = nxt
        cells = (first,) if self.hint_tier == 1 else (first, dest)
        self.hint_cells = tuple(c for c in cells if c is not None)

    def _play_line(self, sol, demo=True):
        """Feed a solution through the same controls a player has.  An echo
        step is unfolded into really recording it."""
        steps = lessons.unfold(sol)
        self.autoplay = steps
        self.autoplay_t = 0
        self.demo_mode = demo
        self.demo_paused = False
        self.demo_total = len(steps)

    def start_demo(self):
        """Cheat: play the optimal line from the opening position.

        Restarts first.  Showing how to finish whatever mess is on the board
        teaches nothing; showing it from the start teaches the idea the
        level is built around.
        """
        self.start_level(self.board, intro=False)
        self.cheat_used = True
        self.ask('demo')

    def stop_demo(self):
        self.autoplay = None
        self.demo_mode = False
        self.demo_paused = False

    def _auto_step(self):
        act = self.autoplay.pop(0)
        if act[0] in ('rec', 'stop'):
            if (self.state.rec is None) == (act[0] == 'rec'):
                self.toggle_recording()
        elif not self.apply(act):
            self.stop_demo()

    # -------------------------------------------------------------- toast

    def set_toast(self, text, ms=2200):
        self.toast = text
        self.toast_t = ms

    # -------------------------------------------------------------- input

    def knock(self):
        """Twice in a row opens the cheats."""
        now = pygame.time.get_ticks()
        if now - self.last_shift < CHEAT_GAP:
            self.cheat_open = not self.cheat_open
            self.cheat_i = 0
            self.last_shift = -9999
        else:
            self.last_shift = now

    def on_key(self, ev):
        if ev.key in (pygame.K_LSHIFT, pygame.K_RSHIFT):
            if self.scene != 'edit':       # capitals are typed there
                self.knock()
            return
        if ev.key == pygame.K_F11:
            self.toggle_fullscreen()
            return
        if self.lesson is not None:
            if ev.key in CONFIRM or ev.key == pygame.K_ESCAPE:
                self.dismiss_lesson()
            return
        if self.cheat_open:
            self.on_cheat_key(ev)
            return
        getattr(self, 'on_%s_key' % self.scene)(ev)

    def tap_on(self, pos):
        """The button under a finger.  Fingers are wide, so a near miss
        counts, for the closest one."""
        for rect, fn in reversed(self.hot):
            if rect.collidepoint(pos):
                return pos
        near = [r for r, _ in self.hot if r.inflate(28, 28).collidepoint(pos)]
        if not near:
            return None
        r = min(near, key=lambda r: max(abs(pos[0] - r.centerx) - r.w / 2.0,
                                        abs(pos[1] - r.centery) - r.h / 2.0))
        return (int(clamp(pos[0], r.x, r.right - 1)),
                int(clamp(pos[1], r.y, r.bottom - 1)))

    def on_touch(self, pos):
        """A finger comes down.  Buttons answer at once; on the board it
        may become a tap or a swipe, so wait and see."""
        at = self.tap_on(pos)
        free = self.lesson is None and not self.cheat_open
        if at is not None and (free or self.cheat_open):
            table = self.scene == 'edit' and free \
                and self.cell_under(pos) is not None
            self.on_click(pos if table else at)
        elif self.scene == 'play' and free and not self.won \
                and not self.demo_mode:
            self.finger, self.swipe = pos, None
        elif self.demo_mode and free:
            self.stop_demo()
        else:
            self.on_click(pos)

    def on_drag(self, pos):
        """The finger moves on: every turn of it is a step, and holding it
        still keeps walking."""
        if self.finger is None:
            return
        dx, dy = pos[0] - self.finger[0], pos[1] - self.finger[1]
        if max(abs(dx), abs(dy)) < SWIPE:
            return
        d = (RIGHT if dx > 0 else LEFT) if abs(dx) >= abs(dy) \
            else DOWN if dy > 0 else UP
        self.finger = pos
        if d == self.swipe or self.won:
            return
        armed = self.pending_item >= 0
        self.walk = []
        if self.autoplay is not None:
            self.stop_demo()
        self.push_dir(d)
        self.swipe = d
        self.repeat_t = 0
        self.repeat_started = False
        if armed:                          # one swipe aims, it does not walk
            self.finger = None

    def on_lift(self, pos):
        """The finger is gone; if it never moved, that was a tap."""
        tapped = self.finger is not None and self.swipe is None
        self.finger = self.swipe = None
        if tapped:
            self.on_click(pos)
        self.mouse = (-1, -1)              # nothing hovers over glass

    def on_click(self, pos, button=1):
        """Left click presses whatever was drawn last under the cursor;
        right click is undo on the board and back everywhere else."""
        self.mouse = pos
        if self.lesson is not None:
            if button in (1, 3):
                self.dismiss_lesson()
            return
        if self.scene == 'edit' and not self.cheat_open \
                and not self.curtain.active():
            self.on_edit_click(pos, button)
            return
        if button == 3:
            if self.scene == 'play' and not self.cheat_open:
                self.undo()
            else:
                self.on_key(pygame.event.Event(pygame.KEYDOWN,
                                               key=pygame.K_ESCAPE, mod=0))
            return
        if button != 1:
            return
        for rect, fn in reversed(self.hot):
            if rect.collidepoint(pos):
                self.snd.play('click')
                fn()
                return
        if self.cheat_open:
            self.cheat_open = False
        elif self.scene == 'play' and not self.won and not self.demo_mode \
                and self.autoplay is None:
            cell = self.rend.cell_at(pos)
            if cell is not None:
                self.click_cell(cell)

    MENU = ('start', 'chapters', 'workshop', 'codex', 'settings') + (
        () if device.IOS else ('quit',))   # apps do not quit themselves there

    def menu_pick(self, i):
        self.menu_i = i
        what = self.MENU[i]
        if what == 'start':
            self.open_level(self.continue_at())
        elif what == 'quit':
            self.running = False
        elif what == 'workshop':
            self.go('mine')
        else:
            self.go(what)

    def on_menu_key(self, ev):
        n = len(self.MENU)
        if ev.key in (pygame.K_UP, pygame.K_w):
            self.menu_i = (self.menu_i - 1) % n
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.menu_i = (self.menu_i + 1) % n
        elif ev.key in CONFIRM:
            self.menu_pick(self.menu_i)
        elif ev.key == pygame.K_ESCAPE and 'quit' in self.MENU:
            self.running = False

    @staticmethod
    def _grid_move(ev, i, n, cols):
        d = DIR_KEYS.get(ev.key)
        step = {LEFT: -1, RIGHT: 1, UP: -cols, DOWN: cols}.get(d, 0)
        return (i + step) % n

    def pick_chapter(self, i):
        self.chapter_i = min(i, len(self.chapters) - 1)
        if i == len(self.chapters):        # the card after the last one
            self.go('mine')
            return
        if self.unlocked(self.chapters[i]):
            self.level_i = 0
            self.go('levels')
        else:
            self.set_toast(self._t('unlock_hint'))

    def on_chapters_key(self, ev):
        if ev.key in DIR_KEYS:
            self.chapter_i = self._grid_move(ev, self.chapter_i,
                                             len(self.chapters) + 1, 6)
        elif ev.key in CONFIRM:
            self.pick_chapter(self.chapter_i)
        elif ev.key == pygame.K_ESCAPE:
            self.go('menu')

    def on_levels_key(self, ev):
        items = self.chapter_levels(self.chapters[self.chapter_i])
        if ev.key in DIR_KEYS:
            self.level_i = self._grid_move(ev, self.level_i, len(items), 3)
        elif ev.key in CONFIRM:
            self.open_level(items[self.level_i])
        elif ev.key == pygame.K_ESCAPE:
            self.go('chapters')

    def pick_entry(self, i):
        self.codex_i = i % len(ENTRIES)
        self.codex_stage = None

    def on_codex_key(self, ev):
        if ev.key in DIR_KEYS:
            self.pick_entry(self.codex_i + {LEFT: -1, RIGHT: 1, UP: -4,
                                            DOWN: 4}[DIR_KEYS[ev.key]])
        elif ev.key in CONFIRM:
            self.pick_entry(self.codex_i + 1)
        elif ev.key == pygame.K_ESCAPE:
            self.go('menu')

    SETTINGS = ('lang', 'music_on', 'sound_on', 'deadlock_on', 'anim_on') + (
        () if device.TOUCH else ('full_on',))

    def toggle_setting(self, i):
        self.settings_i = i
        name = self.SETTINGS[i]
        data = self.save.data
        if name == 'lang':
            self.lang.toggle()
            data['lang'] = self.lang.code
        elif name == 'music_on':
            data['music'] = (data.get('music', 2) + 1) % 3
            self.music.set_volume(data['music'])
        elif name == 'sound_on':
            self.snd.volume = data['sound'] = (data.get('sound', 2) + 1) % 3
            self.snd.light(4)
        elif name == 'deadlock_on':
            data['deadlock'] = not data.get('deadlock', True)
        elif name == 'anim_on':
            data['anim'] = not data.get('anim', True)
            self.rend.enabled = data['anim']
        else:
            self.toggle_fullscreen()
        self.save.flush()

    def toggle_fullscreen(self):
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error:
            pass

    def on_settings_key(self, ev):
        n = len(self.SETTINGS)
        if ev.key in (pygame.K_UP, pygame.K_w):
            self.settings_i = (self.settings_i - 1) % n
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.settings_i = (self.settings_i + 1) % n
        elif ev.key in CONFIRM or ev.key in DIR_KEYS:
            self.toggle_setting(self.settings_i)
        elif ev.key == pygame.K_ESCAPE:
            self.go('menu')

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
            if ev.key in CONFIRM:
                self.next_level()
            elif ev.key == pygame.K_r:
                self.restart()
            elif ev.key == pygame.K_ESCAPE:
                self.leave()
            return

        self.walk = []
        if self.autoplay is not None:      # any key takes back control
            self.stop_demo()
        if ev.key in DIR_KEYS:
            armed = self.pending_item >= 0
            self.push_dir(DIR_KEYS[ev.key])
            if not armed:
                self._hold(ev.key)
            return
        if ev.key in ITEM_KEYCODES:
            slots, n = self.slots(), ITEM_KEYCODES[ev.key]
            if n < len(slots):
                self.use_item(slots[n])
            return
        was_armed = self.pending_item >= 0
        self.pending_item = -1
        again = ev.key == pygame.K_y or (
            ev.key == pygame.K_z
            and getattr(ev, 'mod', 0) & pygame.KMOD_SHIFT)
        if again:
            self.redo()
            self._hold(pygame.K_y if ev.key == pygame.K_y else None)
        elif ev.key in (pygame.K_z, pygame.K_BACKSPACE):
            self.undo()
            self._hold(ev.key)
        elif ev.key == pygame.K_r:
            self.restart()
        elif ev.key == pygame.K_t:
            self.toggle_recording()
        elif ev.key == pygame.K_h:
            self.request_hint()
        elif ev.key == pygame.K_i:
            self.show_lessons(lessons.needed(self.board))
        elif ev.key == pygame.K_ESCAPE and not was_armed:
            self.leave()

    def leave(self):
        self.keep_progress()
        self.go(self.origin)

    def _hold(self, key):
        self.repeat_key = key
        self.repeat_t = 0
        self.repeat_started = False

    CHEATS = ('cheat_demo', 'cheat_skip', 'cheat_all', 'cheat_dead',
              'cheat_close')

    def cheat_pick(self, i):
        self.cheat_i = i
        what = self.CHEATS[i]
        playing = self.scene == 'play' and self.board is not None
        if what == 'cheat_demo' and playing:
            self.cheat_open = False
            self.start_demo()
        elif what == 'cheat_skip' and playing:
            self.cheat_open = False
            if self.own is None:
                self.save.clear_level(self.key_of(self.board), 0, 0, False)
            self.next_level()
        elif what == 'cheat_all':
            self.save.data['all_unlocked'] = True
            self.save.flush()
            self.cheat_open = False
        elif what == 'cheat_dead' and playing:
            self.show_dead_cells = not self.show_dead_cells
            self.cheat_used = True
        elif what == 'cheat_close':
            self.cheat_open = False

    def on_cheat_key(self, ev):
        n = len(self.CHEATS)
        if ev.key in (pygame.K_UP, pygame.K_w):
            self.cheat_i = (self.cheat_i - 1) % n
        elif ev.key in (pygame.K_DOWN, pygame.K_s):
            self.cheat_i = (self.cheat_i + 1) % n
        elif ev.key in CONFIRM:
            self.cheat_pick(self.cheat_i)
        elif ev.key == pygame.K_ESCAPE:
            self.cheat_open = False

    def next_level(self):
        if self.own is not None:
            self.go(self.origin)
            return
        items = self.chapter_levels(self.chapters[self.chapter_i])
        if self.level_i + 1 < len(items):
            self.open_level(items[self.level_i + 1])
            return

        def on():
            if self.chapter_i + 1 < len(self.chapters):
                self.chapter_i += 1
        self.go('chapters', on)

    # --------------------------------------------------------------- loop

    def update(self, dt):
        self.time += dt
        self.curtain.tick(dt)
        ch = self.board.chapter if self.scene == 'play' else \
            self.chapters[self.chapter_i] if self.scene == 'levels' else 0
        self.scenery(self.sheet.theme if self.scene == 'edit'
                     else ch).tick(dt)
        self.tick_workshop(dt)
        if device.TOUCH and self.time - self.kept_at > 5000:
            self.kept_at = self.time       # phones end an app without a word
            if self.scene == 'play' and self.state is not None \
                    and self.state.rec is None:
                self.keep_progress()
        self.rend.tick(dt)
        self.music.ask(PIECES.get(ch, TITLE))
        self.music.tick(dt)
        if self.lesson is not None:
            self.lesson.tick(dt)
        if self.scene == 'codex' and self.codex_stage is not None:
            self.codex_stage.tick(dt)
        if self.toast_t > 0:
            self.toast_t -= dt
        if self.scene == 'play':
            self.update_play(dt)

    def update_play(self, dt):
        self.take_answer()
        if self.rec_wait > 0:
            self.rec_wait -= dt
            if self.rec_wait <= 0:
                self.end_recording()

        if self.swipe is not None and self.finger is not None:
            self.repeat_t += dt
            if self.repeat_t >= (KEY_REPEAT if self.repeat_started
                                 else HOLD_DELAY) and not self.won:
                self.repeat_t, self.repeat_started = 0, True
                self.apply(('move', self.swipe))

        if self.repeat_key is not None:
            if not pygame.key.get_pressed()[self.repeat_key]:
                self.repeat_key = None
            else:
                self.repeat_t += dt
                need = KEY_REPEAT if self.repeat_started else KEY_DELAY
                if self.repeat_t >= need and not self.won:
                    self.repeat_t = 0
                    self.repeat_started = True
                    if self.repeat_key in DIR_KEYS:
                        self.apply(('move', DIR_KEYS[self.repeat_key]))
                    elif self.repeat_key == pygame.K_y:
                        self.redo()
                    else:
                        self.undo()

        if self.walk:
            self.walk_t += dt
            if self.walk_t >= WALK_MS:
                self.walk_t = 0
                self.apply(self.walk.pop(0))

        if self.autoplay is not None and not self.demo_paused:
            self.autoplay_t += dt
            # a demo is meant to be watched and understood, not skipped past
            gap = 300.0 / self.demo_speed if self.demo_mode else 190.0
            if self.autoplay_t > gap and not self.rend.busy():
                self.autoplay_t = 0
                if self.autoplay:
                    self._auto_step()
                else:
                    self.stop_demo()

        if self.won:
            before = self.win_t
            self.win_t += dt
            if before < 380 <= self.win_t and self.rend.enabled:
                self.rend.confetti()

    def on_event(self, ev):
        if ev.type == pygame.QUIT:
            self.running = False
        elif ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_AC_BACK:         # the back button of Android
                self._escape()
                return
            self.on_key(ev)
        elif ev.type == pygame.KEYUP:
            if ev.key == self.repeat_key:
                self.repeat_key = None
        elif ev.type == pygame.MOUSEMOTION:
            self.mouse = ev.pos
            if self.scene == 'edit':
                self.on_edit_motion(ev.pos)
            self.on_drag(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            if getattr(ev, 'touch', False):        # a finger, on any machine
                self.on_touch(ev.pos)
            else:
                self.on_click(ev.pos, ev.button)
        elif ev.type == pygame.MOUSEBUTTONUP:
            self.end_stroke()
            if getattr(ev, 'touch', False):
                self.on_lift(ev.pos)
        elif ev.type == pygame.TEXTINPUT:
            self.on_text(ev.text)
        elif ev.type == pygame.TEXTEDITING:
            self.composing = ev.text if self.typing else ''
        elif ev.type == pygame.DROPFILE:
            self.drop_file(ev.file)
        elif ev.type == pygame.WINDOWMINIMIZED:
            self.music.hold(True)
        elif ev.type == pygame.WINDOWRESTORED:
            self.music.hold(False)
        elif ev.type in (pygame.APP_WILLENTERBACKGROUND,
                         pygame.APP_TERMINATING):
            self.music.hold(True)
            self.put_away()                # a phone may never come back
        elif ev.type == pygame.APP_DIDENTERFOREGROUND:
            self.music.hold(False)

    def put_away(self):
        """Write down everything there is to lose."""
        self.keep_progress()
        self.drawer.save()
        self.save.flush()

    def run(self):
        while self.running:
            dt = min(100, self.clock.tick(60))
            for ev in pygame.event.get():
                self.on_event(ev)
            self.update(dt)
            self.draw()
            pygame.display.flip()
        self.stop_solver()
        self.stop_task()
        self.put_away()

    # ------------------------------------------------------- drawing tools

    def _t(self, key, *a):
        return self.lang(key, *a)

    def text(self, text, size, color, pos, anchor='topleft', bold=False):
        key = (text, size, color, bold)
        img = self.texts.get(key)
        if img is None:
            if len(self.texts) > 600:
                self.texts.clear()
            img = fonts.get(size, bold).render(text, True, color)
            self.texts[key] = img
        r = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
        self.screen.blit(img, r)
        return r

    def fit_text(self, text, size, color, pos, width, anchor='topleft'):
        while size > 11 and fonts.get(size).size(text)[0] > width:
            size -= 1
        return self.text(text, size, color, pos, anchor)

    def paragraph(self, text, size, color, x, y, width, lines=3, lead=1.35):
        """Wrap by measured width: per character in Chinese, per word in
        English."""
        font = fonts.get(size)
        zh = self.lang.code == 'zh'
        out, line = [], ''
        for w in (list(text) if zh else text.split(' ')):
            trial = line + ('' if zh or not line else ' ') + w
            if line and font.size(trial)[0] > width:
                # closing punctuation never starts a line
                if zh and w in '，。、；：？！）':
                    line = trial
                    continue
                out.append(line)
                line = w
            else:
                line = trial
        out.append(line)
        for ln in out[:lines]:
            self.text(ln, size, color, (x, y))
            y += int(size * lead)
        return y

    def paper(self, rect, color, radius=14, dy=0):
        img = card(rect.w, rect.h, tuple(color), radius)
        self.screen.blit(img, (rect.x - 12, rect.y - 12 + dy))

    def button(self, rect, fn, label='', icon=None, selected=False,
               color=None, ink=None, size=20, enabled=True, note=''):
        """Immediate-mode paper button; registers itself for clicks."""
        over = enabled and rect.collidepoint(self.mouse)
        color = color or (255, 250, 238)
        if not enabled:
            color = mix(color, (160, 150, 150), .35)
        if selected:
            color = theme.AMBER
            ink = (74, 48, 52)
        dy = -3 if over else 0
        self.paper(rect, color, min(16, rect.h // 3), dy)
        ink = ink or (74, 48, 52)
        if not enabled:
            ink = mix(ink, color, .5)
        x = rect.x + 14
        if icon:
            s = min(rect.h - 14, 34)
            img = S.icon(icon, s)
            if not enabled:
                img = img.copy()
                img.set_alpha(110)
            if label:
                self.screen.blit(img, (rect.x + 9,
                                       rect.centery - s // 2 + dy))
                x = rect.x + 9 + s + 8
            else:
                self.screen.blit(img, img.get_rect(
                    center=(rect.centerx, rect.centery + dy)))
        if label:
            if icon:
                self.fit_text(label, size, ink, (x, rect.centery + dy),
                              rect.right - x - (34 if note else 8),
                              'midleft')
            else:
                self.fit_text(label, size, ink,
                              (rect.centerx, rect.centery + dy),
                              rect.w - 16, 'center')
        if note:
            self.text(note, 14, mix(ink, color, .35),
                      (rect.right - 11, rect.centery + dy), 'midright')
        if enabled and fn:
            self.hot.append((rect, fn))
        return over

    def stars(self, x, y, n, size=22, dark=False, total=3):
        for i in range(total):
            img = S.star(size, i < n, dark)
            self.screen.blit(img, img.get_rect(
                center=(int(x + (i - (total - 1) / 2.0) * size * 1.12),
                        int(y))))

    def heading(self, text, th, sub=''):
        r = self.text(text, 40, th.ink, (64, 38))
        if sub:
            self.text(sub, 20, th.ink_dim, (r.right + 20, r.bottom - 8),
                      'bottomleft')
        self.button(pygame.Rect(W - 164, 38, 112, 46), self._escape,
                    self._t('back'), 'prev')

    def _escape(self):
        self.on_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE,
                                       mod=0))

    # ------------------------------------------------------------- scenes

    def draw(self):
        self.hot = []
        getattr(self, 'draw_' + self.scene)()
        if self.cheat_open:
            self.draw_cheat()
        if self.lesson is not None:
            self.draw_lesson()
        if self.toast_t > 0:
            self.draw_toast()
        self.curtain.draw(self.screen)

    def draw_toast(self):
        font = fonts.get(21)
        w = font.size(self.toast)[0] + 48
        k = clamp(self.toast_t / 220.0)
        r = pygame.Rect(0, 0, w, 48)
        low = 132 if self.scene == 'edit' else 22     # above its status line
        r.midbottom = (W // 2, int(H - low + (1 - k) * (low + 68)))
        self.paper(r, (74, 48, 52), 16)
        self.text(self.toast, 21, CREAM, r.center, 'center')

    def draw_menu(self):
        th = theme.MENU
        sc = self.scenery()
        sc.draw(self.screen)
        self._menu_parade()
        # the two title characters hang like lanterns and swing
        for k, chs in enumerate('方寸'):
            img = _title_card(chs, theme.RED if k == 0 else (186, 46, 52))
            a = math.sin(self.time / 900.0 + k * 1.1) * 3.2
            top = (W // 2 - 130 + k * 260, -6)
            swung = pygame.transform.rotozoom(img, a, 1.0)
            off = pygame.math.Vector2(0, img.get_height() / 2.0).rotate(-a)
            self.screen.blit(swung, swung.get_rect(
                center=(top[0] + off.x, top[1] + off.y)))
        self.text(self._t('subtitle'), 24, th.ink, (W // 2, 344), 'center')
        for i, k in enumerate(self.MENU):
            label = self._t(k)
            if k == 'start' and any(self.cleared(b) for b in self.levels):
                label = self._t('continue')
            r = pygame.Rect(W // 2 - 116, 380 + i * 56, 232, 46)
            if i == self.menu_i:
                r = r.move(int(math.sin(self.time / 240.0) * 3), 0)
            self.button(r, lambda i=i: self.menu_pick(i), label,
                        selected=i == self.menu_i, size=24)
        done = sum(1 for b in self.levels if self.cleared(b))
        self.text(self._t('cleared_pct', done, len(self.levels)), 19,
                  th.ink, (30, 26))

    def _menu_parade(self):
        """Pinwheels in the field, and a child who never gets tired of
        pushing a box across the page."""
        for x, y, s, v in ((150, 560, 120, 13), (262, 640, 84, 19),
                           (1120, 600, 132, 15), (1010, 672, 78, 22)):
            pygame.draw.line(self.screen, (150, 104, 84), (x, y),
                             (x, y + s * 1.35), max(4, s // 18))
            img = S.pinwheel(s, int(self.time / v) % S.SPIN_FRAMES)
            self.screen.blit(img, img.get_rect(center=(x, y)))
        t, span = 72, W + 420
        beat = self.time / 330.0
        n, u = divmod(beat, 1.0)
        x = ((n + clamp(u * 1.6)) * 54.0) % span - 200
        z = math.sin(math.pi * clamp(u * 1.6)) * 11
        img = S.person(t, 'player', 'side', 'open',
                       (1 if int(n) % 2 else -1) if z > 1 else 0)
        self.screen.blit(img, img.get_rect(midbottom=(int(x),
                                                      int(H - 12 - z))))
        box = S.box(t, False, False)
        self.screen.blit(box, box.get_rect(midbottom=(int(x) + 64, H - 12)))

    def knots(self, x, y, n, size=17):
        """Difficulty: n knots, left to right from x."""
        img = S.icon('knot', size)
        for k in range(n):
            self.screen.blit(img, img.get_rect(
                midleft=(int(x + k * size * .92), int(y))))
        return x + n * size * .92

    def draw_chapters(self):
        th = theme.MENU
        self.scenery().draw(self.screen)
        got = sum(self.save.rec(self.key_of(b)).get('stars', 0)
                  for b in self.levels)
        self.heading(self._t('chapters'), th,
                     self._t('stars_total', got, 3 * len(self.levels)))
        for i, ch in enumerate(self.chapters):
            r = self._chapter_spot(i)
            self._chapter_card(i, ch, r)
            self.hot.append((r, lambda i=i: self.pick_chapter(i)))
        i = len(self.chapters)             # room for one more: one's own
        r = self._chapter_spot(i)
        sel = i == self.chapter_i
        dy = -5 if sel or r.collidepoint(self.mouse) else 0
        if sel:
            self.paper(r.inflate(12, 12), theme.GOLD, 20, dy)
        self.paper(r, (255, 250, 238), 16, dy)
        img = S.icon('pencil', 64)
        self.screen.blit(img, img.get_rect(center=(r.centerx,
                                                   r.y + 66 + dy)))
        self.text(self._t('workshop'), 28, (74, 48, 52),
                  (r.centerx, r.y + 128 + dy), 'center')
        self.fit_text(self._t('mine_count', len(self.drawer.sheets)), 16,
                      (150, 120, 114), (r.centerx, r.y + 164 + dy), 170,
                      'center')
        self.hot.append((r, lambda: self.pick_chapter(i)))

    @staticmethod
    def _chapter_spot(i):
        return pygame.Rect(36 + (i % 6) * 203, 112 + (i // 6) * 224, 190, 206)

    def _chapter_card(self, i, ch, r):
        open_, tone = self.unlocked(ch), theme.of(ch)
        sel = i == self.chapter_i
        dy = -5 if sel or r.collidepoint(self.mouse) else 0
        color = tone.wall if open_ else (172, 160, 158)
        if sel:
            self.paper(r.inflate(12, 12), theme.GOLD, 20, dy)
        self.paper(r, color, 16, dy)
        window = pygame.Rect(r.x + 12, r.y + 14 + dy, 84, 84)
        _window(self.screen, window, tone.floor[0] if open_
                else (206, 196, 192), shade(color, -.25))
        if open_:
            self.rend.draw_sample(pygame.Rect(window.centerx - 26,
                                              window.y + 11, 52, 60),
                                  EMBLEMS.get(ch, 'box'))
        else:
            img = S.icon('lock', 42)
            self.screen.blit(img, img.get_rect(center=window.center))
        cx = (window.right + r.right) // 2
        self.fit_text(self._t('chapter', ch), 15, shade(color, .62),
                      (cx, r.y + 34 + dy), 84, 'center')
        self.fit_text(self.lang.chapter(ch), 29, CREAM,
                      (cx, r.y + 66 + dy), 82, 'center')
        items = self.chapter_levels(ch)
        if not open_:
            self.text(self._t('locked'), 17, CREAM,
                      (r.centerx, r.y + 156 + dy), 'center')
            return
        for k, b in enumerate(items):
            c = (int(r.centerx + (k - (len(items) - 1) / 2.0) * 28),
                 r.y + 132 + dy)
            n = self.save.rec(self.key_of(b)).get('stars', 0)
            pygame.draw.circle(self.screen, shade(color, -.3), c, 11)
            if self.cleared(b):
                pygame.draw.circle(self.screen, theme.GOLD if n == 3
                                   else CREAM, c, 8)
            elif self.key_of(b) in self.save.data['progress']:
                pygame.draw.circle(self.screen, CREAM, c, 8, 2)
        self.knots(r.x + 16, r.y + 174 + dy, max(grade(b) for b in items), 19)
        got = sum(self.save.rec(self.key_of(b)).get('stars', 0)
                  for b in items)
        a = self.text('%d/%d' % (got, 3 * len(items)), 17, CREAM,
                      (r.right - 16, r.y + 174 + dy), 'midright')
        img = S.star(20, True)
        self.screen.blit(img, img.get_rect(midright=(a.x - 4, a.centery)))

    def draw_levels(self):
        ch = self.chapters[self.chapter_i]
        th = theme.of(ch)
        self.scenery(ch).draw(self.screen)
        self.heading(self.lang.chapter(ch), th, self._t('chapter', ch))
        for i, b in enumerate(self.chapter_levels(ch)):
            col, row = i % 3, i // 3
            r = pygame.Rect(76 + col * 386, 122 + row * 322, 356, 298)
            sel = i == self.level_i
            over = r.collidepoint(self.mouse)
            dy = -5 if sel or over else 0
            if sel:
                self.paper(r.inflate(12, 12), theme.GOLD, 22, dy)
            self.paper(r, (255, 250, 238), 18, dy)
            pane = pygame.Rect(r.x + 14, r.y + 14 + dy, r.w - 28, 196)
            pygame.draw.rect(self.screen, mix(th.sky, (255, 255, 255), .25)
                             if not th.dark else th.hills[0], pane,
                             border_radius=12)
            rec = self.save.rec(self.key_of(b))
            img = thumbnail(b, pane.w - 24, pane.h - 16)
            self.screen.blit(img, img.get_rect(center=pane.center))
            y = r.y + 222 + dy
            tag = self.text('%d-%d' % (b.chapter, b.index), 18,
                            th.side, (r.x + 22, y + 4))
            self.fit_text(self.lang.level(b), 25, (74, 48, 52),
                          (tag.right + 12, y), 170)
            self.stars(r.right - 60, y + 15, rec.get('stars', 0), 26)
            line = '%s %d' % (self._t('par'), b.par)
            if 'best' in rec:
                line += '    %s %d' % (self._t('best'), rec['best'])
            a = self.text(line, 17, (150, 120, 114), (r.x + 22, y + 40))
            if self.key_of(b) in self.save.data['progress']:
                self.text(self._t('unfinished'), 15, th.accent
                          if not th.dark else th.side,
                          (a.right + 14, a.centery), 'midleft')
            n = grade(b)
            self.knots(r.right - 21 - n * 17, a.centery, n, 18)
            self.hot.append((r, lambda b=b: self.open_level(b)))

    def draw_settings(self):
        th = theme.MENU
        self.scenery().draw(self.screen)
        self.heading(self._t('settings'), th)
        data = self.save.data
        full = bool(self.screen.get_flags() & pygame.FULLSCREEN)
        values = (self._t('lang_name'),
                  self._t(('off', 'soft', 'on')[data.get('music', 2)]),
                  self._t(('off', 'soft', 'on')[data.get('sound', 2)]),
                  self._t('on' if data.get('deadlock', True) else 'off'),
                  self._t('on' if data.get('anim', True) else 'off'),
                  self._t('on' if full else 'off'))
        for i, (k, v) in enumerate(zip(self.SETTINGS, values)):
            r = pygame.Rect(W // 2 - 300, 116 + i * 68, 600, 54)
            sel = i == self.settings_i
            if sel:
                self.paper(r.inflate(10, 10), theme.GOLD, 22)
            self.paper(r, (255, 250, 238), 18)
            self.text(self._t(k), 24, (74, 48, 52),
                      (r.x + 28, r.centery), 'midleft')
            self.text(v, 24, th.accent, (r.right - 28, r.centery),
                      'midright')
            self.hot.append((r, lambda i=i: self.toggle_setting(i)))
        r = pygame.Rect(W // 2 - 400, 536, 800, 150)
        self.paper(r, (255, 250, 238), 18)
        for k, key in enumerate(('keys', 'keys_item', 'cheat_key')):
            self.fit_text(self._t(key), 19, (110, 82, 80),
                          (r.centerx, r.y + 36 + k * 39), r.w - 48, 'center')

    def draw_codex(self):
        """Every mechanic on the left, the chosen one at work on the right."""
        th = theme.MENU
        self.scenery().draw(self.screen)
        self.heading(self._t('codex'), th)
        y, n = 104, 0
        for title, keys in CODEX:
            self.text(self._t(title), 17, th.ink_dim, (62, y))
            y += 25
            for k, key in enumerate(keys):
                r = pygame.Rect(58 + (k % 4) * 136, y + (k // 4) * 54, 128, 46)
                sel = n == self.codex_i
                self.button(r, lambda n=n: self.pick_entry(n), selected=sel)
                self.rend.draw_sample(pygame.Rect(r.x + 9, r.y + 5, 32, 36),
                                      lessons.LESSONS[key][0])
                self.fit_text(self._t(key), 18, (74, 48, 52),
                              (r.x + 48, r.centery), r.w - 54, 'midleft')
                n += 1
            y += ((len(keys) + 3) // 4) * 54 + 8
        key = ENTRIES[self.codex_i]
        if self.codex_stage is None or self.codex_stage.key != key:
            self.codex_stage = lessons.LessonStage(key, (584, 300))
        r = pygame.Rect(618, 104, 604, 560)
        self.paper(r, (255, 250, 238), 20)
        self.screen.blit(self.codex_stage.draw(), (r.x + 10, r.y + 10))
        self.text(self._t(key), 32, (74, 48, 52), (r.x + 30, r.y + 332))
        bottom = self.paragraph(self._t(key + '_d'), 21, (120, 92, 88),
                                r.x + 30, r.y + 386, r.w - 60, 4)
        if key in CODEX[-1][1]:
            self.paragraph(self._t('c_items_note'), 17, (160, 132, 124),
                           r.x + 30, max(bottom + 14, r.y + 486), r.w - 60, 2)

    def draw_lesson(self):
        """A new mechanic introduces itself."""
        self.hot = []
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((40, 22, 34, 140))
        self.screen.blit(veil, (0, 0))
        key = self.lesson.key
        th = self.board_theme()
        r = pygame.Rect(0, 0, 720, 520)
        r.center = (W // 2, H // 2)
        self.paper(r, th.wall, 26)
        inner = r.inflate(-36, -36)
        self.paper(inner, (255, 250, 238), 18)
        fresh = key not in self.save.data['seen']
        self.screen.blit(self.lesson.draw(), (inner.x + 20, inner.y + 20))
        y = inner.y + 288
        a = self.text(self._t(key), 32, (74, 48, 52), (inner.x + 26, y))
        if fresh:
            self.text(self._t('new_thing'), 17, theme.RED,
                      (a.right + 16, a.centery + 2), 'midleft')
        self.paragraph(self._t(key + '_d'), 20, (120, 92, 88), inner.x + 26,
                       y + 50, inner.w - 52, 3)
        more = len(self.lesson_queue) - 1
        label = self._t('lesson_next', more) if more else \
            self._t('lesson_go')
        self.button(pygame.Rect(inner.right - 212, inner.bottom - 62, 188, 46),
                    self.dismiss_lesson, label, 'next', selected=True,
                    size=20)

    # --------------------------------------------------------------- play

    def draw_play(self):
        board, st = self.board, self.state
        th = theme.of(board.chapter)
        self.scenery(board.chapter).draw(self.screen, sway=False)
        self.rend.fit(board, self.stage_rect())
        hover = None
        if not (self.won or self.demo_mode or self.cheat_open):
            hover = self.rend.cell_at(self.mouse)
        self.rend.draw(board, st, hint=self.hint_cells,
                       dead_cells=self.dead_cells if self.show_dead_cells
                       else (), aims=self.aims(), hover=hover,
                       trail=self._tape_cells(), preview=self.previews(),
                       lit=self.lit())
        # title ribbon
        name = self.lang.level(board)
        tag = '%d-%d' % (board.chapter, board.index)
        if self.own is not None:
            tag = self._t('own')
        n = grade(board) if board.rating else 0
        w = fonts.get(26).size(name)[0] + fonts.get(20).size(tag)[0] + 68 \
            + n * 18
        r = pygame.Rect(28, 22, w, 46)
        self.paper(r, th.wall, 14)
        if device.TOUCH and not self.cheat_open:
            self.hot.append((r, self.knock))
        a = self.text(tag, 20, shade(th.wall, .6), (r.x + 18, r.centery + 1),
                      'midleft')
        a = self.text(name, 26, CREAM, (a.right + 14, r.centery), 'midleft')
        self.knots(a.right + 12, r.centery, n, 20)
        if st.rec is not None:
            self._draw_recording()
        if self.demo_mode:
            self.draw_demo(r.right + 24)
        elif self.asking:
            self.text(self._t('thinking'), 20, th.ink, (r.right + 24,
                                                        r.centery), 'midleft')
        self.draw_panel()
        if self.won:
            self.draw_win()

    def lit(self):
        """Cells in the light on a night level, None by day.  Solving it
        brings the morning."""
        if not self.board.dark:
            return None
        if self.won:
            return frozenset(range(self.board.width * self.board.height))
        if self.lit_for[0] is not self.state:
            self.lit_for = (self.state, lit_cells(self.board, self.state))
        return self.lit_for[1]

    def _tape_cells(self):
        """Where the echo is going to walk, as far as it can be foretold."""
        st = self.state
        if st.rec is not None or not st.equeue:
            return ()
        cell, out = st.echo, []
        for d in st.equeue:
            nxt = cell + self.board.deltas[d]
            if nxt not in self.board.walls:
                cell = nxt
            out.append(cell)
        return out

    def _draw_recording(self):
        """Red corners around the stage, like a viewfinder."""
        if int(self.time / 480) % 3 == 2:
            return
        r = STAGE.inflate(-6, -6)
        for sx, x in ((1, r.left), (-1, r.right)):
            for sy, y in ((1, r.top), (-1, r.bottom)):
                pygame.draw.line(self.screen, theme.RED, (x, y),
                                 (x + sx * 46, y), 6)
                pygame.draw.line(self.screen, theme.RED, (x, y),
                                 (x, y + sy * 46), 6)

    def draw_panel(self):
        board, st = self.board, self.state
        x, w = PANEL.x, PANEL.w
        ink, dim = (74, 48, 52), (150, 120, 114)

        r = pygame.Rect(x, PANEL.y, w, 176)
        self.paper(r, (255, 250, 238), 18)
        self.text(self._t('moves'), 18, dim, (r.centerx, r.y + 24), 'center')
        self.text(str(self.moves), 50, ink, (r.centerx, r.y + 62), 'center')
        # the stars a finish right now would earn
        self.stars(r.centerx, r.y + 109, self.stars_for(self.moves), 26)
        best = self.save.rec(self.key_of(board)).get('best', '-')
        self.text('%s %s' % (self._t('par'), board.par or '?'), 18, dim,
                  (r.x + 24, r.y + 148), 'midleft')
        self.text('%s %s' % (self._t('best'), best), 18, dim,
                  (r.right - 24, r.y + 148), 'midright')

        y = r.bottom + 20
        for n_, s in enumerate(self.slots()):
            n = st.items[s]
            pinned = s == ANCHOR and st.anchor >= 0
            self.button(pygame.Rect(x, y, w, 50),
                        lambda s=s: self.use_item(s),
                        '%s  x%d' % (self._t(ITEM_KEYS[s]), n),
                        ITEM_KEYS[s], selected=self.pending_item == s
                        or pinned, enabled=n > 0, note='%d' % (n_ + 1))
            y += 60
        if self.pending_item >= 0:
            self.text(self._t('aim'), 17, self.board_theme().ink,
                      (x + w // 2, y + 8), 'center')
            y += 30

        if board.echo_pads and board.echo_limit:
            y = self._draw_tape(x, y, w)

        # bottom block: controls
        half = (w - 12) // 2
        by = PANEL.bottom - 164
        grid = (('undo', self.undo, bool(self.history)),
                ('redo', self.redo, bool(self.future)),
                ('restart', self.restart, True),
                ('hint', self.request_hint, not self.asking),
                ('explain', lambda: self.show_lessons(
                    lessons.needed(board)), True),
                ('menu', self._escape, True))
        for k, (name, fn, ok) in enumerate(grid):
            self.button(pygame.Rect(x + (k % 2) * (half + 12),
                                    by + (k // 2) * 57, half, 46),
                        fn, self._t(name), name, size=18,
                        enabled=ok and not self.demo_mode and not self.won)
        note = ''
        if self.cheat_used:
            note = self._t('cheat_note')
        elif self.hint_tier >= 3:
            note = self._t('hint_none')
        elif self.hint_tier:
            note = self._t('hint_max', self.hint_tier, 3 - self.hint_tier)
        if note:
            self.fit_text(note, 16, self.board_theme().ink,
                          (x + w // 2, by - 26), w, 'center')
        if self.is_dead_now and not self.won \
                and (self.own or board.chapter < self.chapters[-1]) \
                and self.save.data.get('deadlock', True):
            r = pygame.Rect(x, by - 88, w, 42)
            self.paper(r, (226, 214, 208), 14)
            self.fit_text(self._t('deadlock'), 18, (128, 88, 86), r.center,
                          w - 20, 'center')

    def _draw_tape(self, x, y, w):
        """The recorder: one button and a strip of tape."""
        board, st = self.board, self.state
        on = st.rec is not None
        ready = st.echo < 0 and st.player in board.echo_pads
        self.button(pygame.Rect(x, y, w, 50), self.toggle_recording,
                    self._t('rec_stop' if on else 'rec_start'),
                    'stop' if on else 'rec', selected=on,
                    enabled=on or ready, note='T')
        y += 72
        tape = st.rec if on else st.equeue
        n = board.echo_limit
        step = min(44, w // n)
        for k in range(n):
            cx = int(x + w / 2.0 + (k - (n - 1) / 2.0) * step)
            r = pygame.Rect(0, 0, step - 7, 34)
            r.center = (cx, y)
            pygame.draw.rect(self.screen, mix(self.board_theme().sky,
                                              (74, 48, 52), .22), r,
                             border_radius=8)
            if tape and k < len(tape):
                img = _arrow(26, tape[k], theme.RED if on
                             else (58, 132, 146))
                self.screen.blit(img, img.get_rect(center=r.center))
        return y + 36

    def draw_demo(self, x):
        done = self.demo_total - len(self.autoplay or ())
        label = self._t('demo_running', done, self.demo_total)
        if self.demo_paused:
            label = self._t('demo_paused')
        r = pygame.Rect(x, 22, 1000 - x, 46)
        self.paper(r, (255, 250, 238), 14)
        track = pygame.Rect(r.x + 8, r.bottom - 9, r.w - 16, 4)
        pygame.draw.rect(self.screen, (226, 208, 188), track,
                         border_radius=2)
        if self.demo_total:
            track.w = int(track.w * done / float(self.demo_total))
            pygame.draw.rect(self.screen, theme.AMBER, track, border_radius=2)
        a = self.text(label, 19, (74, 48, 52), (r.x + 16, r.centery - 3),
                      'midleft')
        self.fit_text('%s   %s' % (self._t('speed', self.demo_speed),
                                   self._t('demo_keys')), 16,
                      (150, 120, 114), (r.right - 16, r.centery - 3),
                      r.right - a.right - 34, 'midright')

    def draw_win(self):
        t = self.win_t - 420
        if t < 0:
            return
        k = clamp(t / 260.0)
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((40, 22, 34, int(110 * k)))
        self.screen.blit(veil, (0, 0))
        stars = self.stars_for(self.moves)

        def before(ms):                    # crossed this mark just now?
            return self.stamped < ms <= t
        r = pygame.Rect(0, 0, 520, 372)
        r.center = (STAGE.centerx, int(H // 2 + (1 - pop(k)) * 260))
        th = self.board_theme()
        self.paper(r, th.wall, 26)
        self.paper(r.inflate(-34, -34), (255, 250, 238), 18)
        self.text(self._t('perfect' if stars == 3 else 'cleared'), 46,
                  th.side, (r.centerx, r.y + 70), 'center')
        for i in range(3):
            u = clamp((t - 260 - i * 210) / 260.0)
            img = S.star(78, False)
            c = (r.centerx + (i - 1) * 92, r.y + 156 - (8 if i == 1 else 0))
            self.screen.blit(img, img.get_rect(center=c))
            if i < stars and before(260 + i * 210):
                self.snd.play('star')
            if i < stars and u > 0:
                img = S.star(78, True)
                img = pygame.transform.rotozoom(
                    img, (1 - ease_out(u)) * 60, 2.2 - 1.2 * pop(u))
                self.screen.blit(img, img.get_rect(center=c))
        line = '%s %d    %s %s' % (self._t('moves'), self.moves,
                                   self._t('par'), self.board.par or '?')
        self.text(line, 22, (120, 92, 88), (r.centerx, r.y + 230), 'center')
        over = self.moves - (self.board.par or self.moves)
        note = self._t('new_best') if self.new_best else ''
        if over > 0:
            note += ('    ' if note else '') + self._t('over_par', over)
        if note:
            self.text(note, 19, th.accent if not th.dark else th.side,
                      (r.centerx, r.y + 258), 'center')
        if k >= 1:
            y = r.bottom - 88
            self.button(pygame.Rect(r.x + 36, y, 122, 48), self._escape,
                        self._t('back'), 'prev', size=18)
            self.button(pygame.Rect(r.x + 170, y, 122, 48), self.restart,
                        self._t('retry'), 'restart', size=18)
            self.button(pygame.Rect(r.x + 304, y, 180, 48), self.next_level,
                        self._t('next' if self.own is None else 'done'),
                        'next', selected=True, size=20)
        self.stamped = t
        self.rend.draw_scraps()

    def draw_cheat(self):
        self.hot = []                      # nothing underneath is clickable
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((40, 22, 34, 150))
        self.screen.blit(veil, (0, 0))
        r = pygame.Rect(0, 0, 440, 440)
        r.center = (W // 2, H // 2)
        self.paper(r, (255, 250, 238), 22)
        self.hot.append((r, lambda: None))
        self.text(self._t('cheat'), 30, (74, 48, 52), (r.centerx, r.y + 40),
                  'center')
        for i, k in enumerate(self.CHEATS):
            ok = self.scene == 'play' or k in ('cheat_all', 'cheat_close')
            self.button(pygame.Rect(r.x + 50, r.y + 76 + i * 61, r.w - 100,
                                    48),
                        lambda i=i: self.cheat_pick(i), self._t(k),
                        selected=i == self.cheat_i, enabled=ok)
        self.text(self._t('cheat_note'), 16, (150, 120, 114),
                  (r.centerx, r.bottom - 32), 'center')


# ----------------------------------------------------------- one-off sheets

@S.cached
def _title_card(ch, color):
    """A lantern-shaped card with one character cut out of it."""
    w, h = 220, 312
    c = Canvas(w, h, ss=2, base=CREAM)
    for x in (w * .34, w * .66):
        c.line((150, 104, 84), (x, 0), (x, h * .2), 4)
    c.rect(theme.GOLD, w * .26, h * .16, w * .48, h * .06, 6)
    c.rect(color, w * .06, h * .20, w * .88, h * .68, 46)
    c.rect(shade(color, .22), w * .06, h * .20, w * .88, h * .68, 46, 5)
    c.rect(theme.GOLD, w * .26, h * .86, w * .48, h * .05, 6)
    for k in range(7):
        x = w * (.32 + .06 * k)
        c.line(theme.GOLD, (x, h * .91), (x, h * (.965 if k % 2 else .99)), 4)
    for sx in (.17, .83):
        for sy in (.29, .79):
            for q in range(4):
                c.petal(shade(color, .3), w * sx, h * sy,
                        math.pi / 4 + q * math.pi / 2, 17, 11)
    sheet = textured(c.done())
    glyph = fonts.get(150).render(ch, True, (255, 244, 214))
    drop = fonts.get(150).render(ch, True, shade(color, -.4))
    at = glyph.get_rect(center=(w // 2, int(h * .54)))
    sheet.blit(drop, at.move(-3, -4))      # the hole's upper edge in shade
    sheet.blit(glyph, at)
    sheet = bordered(sheet, 3)
    out = shadow(sheet, 6, 90, 14)
    full = pygame.Surface((w + 28, h + 14), pygame.SRCALPHA)
    full.fill((30, 16, 30, 0))
    full.blit(out, (6, -8))
    full.blit(sheet, (14, 0))
    return full


@S.cached
def _arrow(s, d, color):
    c = Canvas(s, s, base=color)
    m = s / 2.0
    a = (-math.pi / 2, math.pi / 2, math.pi, 0)[d]
    ca, sa = math.cos(a), math.sin(a)
    pts = [(.42, 0), (.02, -.36), (.02, -.14), (-.38, -.14), (-.38, .14),
           (.02, .14), (.02, .36)]
    c.poly(color, [(m + (x * ca - y * sa) * s, m + (x * sa + y * ca) * s)
                   for x, y in pts])
    return c.done()


def _window(surf, rect, pane, frame):
    """Octagonal window cut into a chapter card."""
    img = _window_sheet(rect.w, rect.h, tuple(pane), tuple(frame))
    surf.blit(img, rect)


@S.cached
def _window_sheet(w, h, pane, frame):
    c = Canvas(w, h, ss=2, base=frame)

    def octagon(i):
        k = w * .28
        return [(k, i), (w - k, i), (w - i, k), (w - i, h - k),
                (w - k, h - i), (k, h - i), (i, h - k), (i, k)]
    c.poly(frame, octagon(0))
    c.poly(shade(pane, -.10), octagon(5))
    c.poly(pane, [(x, y + 3) for x, y in octagon(8)])
    return textured(c.done())
