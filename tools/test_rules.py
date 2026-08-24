# -*- coding: utf-8 -*-
"""Rule engine unit tests.  Run: python -m fangcun.tools.test_rules"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.levels.loader import parse_level, render_ascii
from fangcun.core.rules import (try_move, try_pull, try_bomb, try_anchor,
                                step_game, start_recording, finish_recording,
                                advance_echo)
from fangcun.core.board import UP, DOWN, LEFT, RIGHT

FAILED = []


def check(name, cond):
    if cond:
        print('  ok   %s' % name)
    else:
        print('  FAIL %s' % name)
        FAILED.append(name)


def run(board, st, moves):
    for ch in moves:
        d = {'U': UP, 'D': DOWN, 'L': LEFT, 'R': RIGHT}[ch]
        nxt = try_move(board, st, d, 'player')
        if nxt is None:
            return None
        st = nxt
    return st


print('--- basic push ---')
b = parse_level("""
#######
#@$  .#
#######
""")
s = b.start_state
s2 = run(b, s, 'R')
check('box pushed one cell', s2 is not None and len(s2.boxes) == 1)
s3 = run(b, s, 'RRR')
check('box reaches goal', s3 is not None and s3.is_won(b))
check('cannot pull backwards', run(b, s, 'L') is None)

print('--- corner block ---')
b = parse_level("""
######
#@$  #
#  . #
######
""")
s = b.start_state
s2 = run(b, s, 'RRR')
check('box stops at wall', s2 is None)

print('--- ice slide ---')
b = parse_level("""
##########
#@$~~~~ .#
##########
""")
s = b.start_state
s2 = run(b, s, 'R')
# box enters ice at col3, slides to col7 (last ice is col6, then floor col7)
check('box slides across ice', s2 is not None)
if s2:
    pos = list(s2.boxes)[0]
    x, _ = b.xy(pos)
    check('box slid past the ice field (x=%d)' % x, x == 8)

print('--- ice brake with a second box ---')
b = parse_level("""
##########
#@$~~$ ..#
##########
""")
s = b.start_state
s2 = run(b, s, 'R')
check('first box stops behind the second', s2 is not None)
if s2:
    xs = sorted(b.xy(p)[0] for p in s2.boxes)
    check('brake worked (xs=%s)' % xs, xs[0] == 5)

print('--- pit swallows box ---')
b = parse_level("""
########
#@$o  .#
#  $   #
########
""")
s = b.start_state
s2 = run(b, s, 'R')
check('box vanished into pit', s2 is not None and len(s2.boxes) == 1)
check('pit is now floor', s2 is not None and len(s2.pits) == 0)
if s2:
    s3 = run(b, s2, 'R')
    check('player can walk over filled pit', s3 is not None)

print('--- deep pit needs two boxes ---')
b = parse_level("""
##########
#@$O   . #
#        #
##########
""")
s = b.start_state
s2 = run(b, s, 'R')
check('deep pit half filled', s2 is not None and len(s2.half) == 1)
check('deep pit still blocks', s2 is not None and len(s2.pits) == 1)

print('--- portal ---')
b = parse_level("""
#########
#@$1  .2#
#       #
#########
""")
s = b.start_state
s2 = run(b, s, 'R')
check('box teleported', s2 is not None)
if s2:
    x, _ = b.xy(list(s2.boxes)[0])
    check('box came out of far mouth (x=%d)' % x, x == 8)

print('--- door and plate ---')
b = parse_level("""
##########
#@ $  |. #
#   p    #
##########
""")
s = b.start_state
check('door shut initially', not b.is_open_door(s))
s2 = run(b, s, 'R')
check('walk toward box', s2 is not None)
# push box down onto the plate
b2 = parse_level("""
##########
#@$ p    #
#        #
#     |. #
##########
""")
s = b2.start_state
s2 = run(b2, s, 'RR')
check('box on plate opens door', s2 is not None and b2.is_open_door(s2))

print('--- pull hook ---')
b = parse_level("""
; items: pull=1
########
# .$@  #
########
""")
s = b.start_state
s2 = try_pull(b, s, RIGHT)
check('pull drags box forward', s2 is not None)
if s2:
    check('pull consumed', s2.items[0] == 0)
    xs = [b.xy(p)[0] for p in s2.boxes]
    check('box moved right (x=%s)' % xs, xs[0] == 5)
check('pull without box fails', try_pull(b, s, LEFT) is None)

print('--- bomb ---')
b = parse_level("""
########
#@ #  .#
#  #$  #
########
""")
s = b.start_state
s2 = run(b, s, 'R')
s3 = try_bomb(b, s2, RIGHT) if s2 else None
check('bomb needs charges', s3 is None)
b = parse_level("""
; items: bomb=1
########
#@ #  .#
#  #$  #
########
""")
s = b.start_state
s2 = run(b, s, 'R')
s3 = try_bomb(b, s2, RIGHT)
check('wall blasted', s3 is not None and len(s3.blasted) == 1)
if s3:
    check('can walk through the hole', run(b, s3, 'R') is not None)

print('--- anchor ---')
b = parse_level("""
; items: anchor=1
##########
#@      .#
#  $     #
##########
""")
s = b.start_state
s2 = try_anchor(b, s)
check('anchor dropped', s2 is not None and s2.anchor == s.player)
if s2:
    s3 = run(b, s2, 'RRR')
    s4 = try_anchor(b, s3)
    check('anchor teleports back', s4 is not None and s4.player == s.player)
    check('boxes untouched by anchor', s4 is not None and s4.boxes == s3.boxes)

print('--- echo body ---')
b = parse_level("""
; echo: 4
##########
#@E      #
#  $   . #
##########
""")
s = b.start_state
s1 = run(b, s, 'R')
check('player on echo pad', s1 is not None and s1.player in b.echo_pads)
s2 = start_recording(b, s1, 0)
check('recording started', s2 is not None and s2.rec == ())
if s2:
    base = s2
    cur = s2
    for d in (RIGHT, RIGHT):
        cur = step_game(b, cur, ('move', d))
    check('recorded two moves', cur is not None and len(cur.rec) == 2)
    if cur:
        fin = finish_recording(base, cur.rec)
        check('echo spawned at pad', fin.echo == base.player)
        check('player rewound', fin.player == base.player)
        nxt = advance_echo(b, fin)
        check('echo moved', nxt.echo != fin.echo)
        check('queue consumed', len(nxt.equeue) == 1)

print('--- no infinite loop on paired portals ---')
b = parse_level("""
##########
#@$1~~~~2.#
##########
""")
s = b.start_state
s2 = run(b, s, 'R')
check('portal+ice terminates', True)   # reaching here means no hang

print('')
if FAILED:
    print('FAILED %d: %s' % (len(FAILED), FAILED))
    sys.exit(1)
print('ALL RULE TESTS PASSED')
