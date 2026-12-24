# -*- coding: utf-8 -*-
"""
Lessons: a tiny stage on which each mechanic shows itself.

Version 2.0 taught every new piece with a level of its own.  Those levels
were solved the moment one looked at them, so they are gone.  What replaced
them is this: the first time a mechanic turns up, a card plays it on a
stage a few cells wide, with the real rules engine and the real renderer.
Nothing in a lesson can drift away from the game, because it is the game.
"""

import pygame

from ..core.board import (PULL, BOMB, ANCHOR, SWAP, FAN, DYE, PATCH,
                          GLUE)
from ..core.rules import step_game, start_recording, finish_recording
from ..core.sight import lit_cells
from ..levels.loader import parse_level, parse_solution
from . import theme
from .render import Renderer

# key -> (sprite for lists, tiny level, what is played on it)
LESSONS = {
    'c_box': ('box', """
########
#@ $  .#
########""", 'RRRR'),
    'c_pit': ('pit', """
########
#@$ o  #
########""", 'RRRRR'),
    'c_deep': ('deep', """
########
#      #
#   $  #
#@$ O  #
########""", 'RRUURDD'),
    'c_ice': ('ice', """
#########
#@$~~~~~#
#########""", 'RR'),
    'c_red': ('red', """
########
#@$R.  #
#   r  #
#      #
########""", 'RRDDRRULDLU'),
    'c_wind': ('wind', """
#######
#@$>v #
#   . #
#######""", 'RR'),
    'c_thin': ('thin', """
########
#@ tt  #
########""", 'RRRRR'),
    'c_portal': ('portal', """
##########
#@$1###2 #
##########""", 'RR'),
    'c_plate': ('plate', """
########
#@$p#  #
#   |  #
########""", 'RDRRRR'),
    'c_flap': ('flap', """
########
#@$B#  #
#   F  #
#   f  #
########""", 'RDRRR'),
    'c_pull': ('pull', """
; items: pull=2
#######
#$@.  #
#######""", 'pRpR'),
    'c_bomb': ('bomb', """
; items: bomb=1
#######
#  #  #
# @#  #
#  #  #
#######""", 'bRRRR'),
    'c_anchor': ('anchor', """
; items: anchor=1
########
#@ tt  #
########""", 'aRRRRa'),
    'c_swap': ('swap', """
; items: swap=1
########
#@ o $ #
########""", 'sR'),
    'c_fan': ('fan', """
; items: fan=1
##########
#@  $   .#
##########""", 'fR'),
    'c_dye': ('dye', """
; items: dye=1
#######
#@$ R #
#######""", 'dRRR'),
    'c_patch': ('patch', """
; items: patch=1
#######
#@o $.#
#######""", 'kRRRR'),
    'c_glue': ('glue', """
; items: glue=1
#########
#@$$o   #
#   o   #
#########""", 'gRRRRR'),
    'c_dark': ('lamp', """
; dark: 1
###########
#@   L    #
#  ### ## #
#   $ .   #
###########""", 'RRRRRlDDRRRUULLL'),
    'c_twin': ('twin', """
###########
#@$ .#. $M#
###########""", 'RR'),
    'c_pad': ('pad', """
; echo: 3
#########
#  p #  #
#@E  |  #
#########""", 'Re(UR)RRRRR'),
}

_ITEMS = {PULL: 'c_pull', BOMB: 'c_bomb', ANCHOR: 'c_anchor', SWAP: 'c_swap',
          FAN: 'c_fan', DYE: 'c_dye', PATCH: 'c_patch', GLUE: 'c_glue'}


def needed(board):
    """Keys of the lessons someone should have had before this level."""
    out = ['c_box']
    for key, there in (('c_pit', board.pits), ('c_deep', board.deep),
                       ('c_ice', board.ice), ('c_red', board.red_goals),
                       ('c_wind', board.wind), ('c_thin', board.thin),
                       ('c_portal', board.portals), ('c_plate', board.doors),
                       ('c_flap', board.flaps)):
        if there:
            out.append(key)
    for slot in sorted(_ITEMS):
        if board.items0[slot] or slot in board.loot.values():
            out.append(_ITEMS[slot])
    if board.dark:
        out.append('c_dark')
    if board.start_state.twin >= 0:
        out.append('c_twin')
    if board.echo_pads and board.echo_limit:
        out.append('c_pad')
    return out


def unfold(actions):
    """Solution actions as single beats: an echo is really recorded."""
    out = []
    for act in actions:
        if act[0] == 'echo':
            out.append(('rec',))
            out += [('move', d) for d in act[1]]
            out.append(('stop',))
        else:
            out.append(act)
    return out


class LessonStage(object):
    """Plays one lesson over and over on a surface of its own."""

    BEAT = 430.0
    REST = 1300.0

    def __init__(self, key, size, chapter=1):
        _, text, line = LESSONS[key]
        self.key = key
        self.surface = pygame.Surface(size).convert()
        self.rend = Renderer(self.surface)
        self.board = parse_level(text.strip('\n'))
        self.board.chapter = 11 if self.board.dark else chapter
        self.board.index = 1
        self.script = unfold(parse_solution(line))
        self.rewind()

    def rewind(self):
        b = self.board
        self.state = b.start_state
        self.base = None
        self.todo = list(self.script)
        self.wait = self.REST * .6
        w, h = self.surface.get_size()
        self.rend.known = set()
        self.rend.reset(b, self.state, pygame.Rect(10, 0, w - 20, h - 26),
                        intro=False)

    def step(self):
        act = self.todo.pop(0)
        old = self.state
        trace = []
        if act[0] == 'rec':
            self.base = old
            self.state = start_recording(self.board, old)
            return
        if act[0] == 'stop':
            self.state = finish_recording(self.base, old.rec)
            self.rend.begin(self.board, old, self.state)
            return
        self.state = step_game(self.board, old, act, trace)
        self.rend.begin(self.board, old, self.state, trace, act)

    def tick(self, dt):
        self.rend.tick(dt)
        if self.rend.busy():
            return
        self.wait -= dt
        if self.wait > 0:
            return
        if not self.todo:
            self.rewind()
            return
        self.step()
        self.wait = self.BEAT if self.todo else self.REST
        if self.todo and self.todo[0][0] in ('rec', 'stop'):
            self.wait = self.BEAT * 1.6

    def draw(self):
        th = theme.of(self.board.chapter)
        self.surface.fill(th.hills[0] if th.dark else th.sky)
        self.rend.draw(self.board, self.state,
                       lit=lit_cells(self.board, self.state)
                       if self.board.dark else None)
        if self.state.rec is not None:
            r = self.surface.get_rect().inflate(-12, -12)
            pygame.draw.rect(self.surface, theme.RED, r, 4, border_radius=12)
            pygame.draw.circle(self.surface, theme.RED,
                               (r.x + 20, r.y + 20), 8)
        return self.surface
