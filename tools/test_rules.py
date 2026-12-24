# -*- coding: utf-8 -*-
"""Rule engine unit tests.  Run: python -m fangcun.tools.test_rules"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.core.board import (UP, DOWN, LEFT, RIGHT, PULL, BOMB, ANCHOR,
                                SWAP, LAMP, DIR_FROM_NAME)
from fangcun.core.rules import (step_game, start_recording, finish_recording,
                                echo_sequences, action_cost, line_cost)
from fangcun.core.sight import lit_cells
from fangcun.levels.loader import (parse_level, render_ascii, LevelError,
                                   format_solution, parse_solution)
from fangcun.solver.deadlock import DeadlockTable
from fangcun.solver.search import solve_board, replay
from fangcun.solver.rating import at_a_glance

FAILED = []


def section(name):
    print('--- %s ---' % name)


def check(name, cond):
    print('  %s %s' % ('ok  ' if cond else 'FAIL', name))
    if not cond:
        FAILED.append(name)


def play(board, moves, st=None):
    """Play letters UDLR through full turns; None as soon as one is illegal."""
    st = st or board.start_state
    for ch in moves:
        st = step_game(board, st, ('move', DIR_FROM_NAME[ch]))
        if st is None:
            return None
    return st


# Coordinates below are columns and rows of the drawing in the test.  The
# loader wraps every board in a ring of void, hence the shift by one.

def at(board, cell):
    x, y = board.xy(cell)
    return x - 1, y - 1


def xs(board, cells):
    return sorted(at(board, c)[0] for c in cells)


def cell(board, x, y):
    return board.idx(x + 1, y + 1)


section('push')
b = parse_level("""
#######
#@$  .#
#######
""")
check('box pushed one cell', xs(b, play(b, 'R').boxes) == [3])
check('box reaches goal', play(b, 'RRR').is_won(b))
check('walking away does not drag it', play(b, 'RL').boxes ==
      play(b, 'R').boxes)
check('walls are solid', play(b, 'L') is None)
b = parse_level("""
########
#@$$ ..#
########
""")
check('two boxes in a row do not move', play(b, 'R') is None)

section('ice')
b = parse_level("""
##########
#@$~~~~ .#
##########
""")
s = play(b, 'R')
check('box slides across and one cell off the ice', xs(b, s.boxes) == [7])
s = play(b, 'RR')
check('player slides too, up to the box', at(b, s.player)[0] == 6)
b = parse_level("""
##########
#@$~~$ ..#
##########
""")
check('a second box is a brake', xs(b, play(b, 'R').boxes) == [4, 5])

section('pits')
b = parse_level("""
########
#@$o  .#
#  $   #
########
""")
s = play(b, 'R')
check('box fills the pit and is gone', len(s.boxes) == 1 and not s.pits)
check('filled pit can be walked on', play(b, 'RR') is not None)
b = parse_level("""
########
#@ o $.#
########
""")
check('open pit stops the player', play(b, 'RR') is None)
b = parse_level("""
##########
#@$O   . #
#        #
##########
""")
s = play(b, 'R')
check('deep pit wants a second box', len(s.half) == 1 and len(s.pits) == 1)

section('pinwheel')
b = parse_level("""
########
#@$>>v##
#### v##
#### . #
########
""")
s = play(b, 'R')
check('wind carries a box round the corner', at(b, list(s.boxes)[0]) == (5, 3))
check('and blows it onto the goal', s.is_won(b))
b = parse_level("""
########
#.$  <@#
#      #
########
""")
check('leaving along the wind is fine', at(b, play(b, 'L').player)[0] < 5)
b = parse_level("""
########
#@ < $.#
########
""")
check('nothing enters against the wind', play(b, 'RR') is None)
b = parse_level("""
########
#@$<  .#
########
""")
check('nor can a box be pushed in', play(b, 'R') is None)
b = parse_level("""
#######
#@$.  #
# >v  #
# ^<  #
#######
""")
check('a ring of pinwheels terminates', play(b, 'DR') is not None)

section('tissue')
b = parse_level("""
########
#@t $ .#
########
""")
s = play(b, 'R')
check('tissue holds while you stand on it', not s.pits and len(s.thin) == 1)
s = play(b, 'RR')
check('and tears into a pit when you leave', len(s.pits) == 1 and not s.thin)
check('no way back over it', play(b, 'RRL') is None)
b = parse_level("""
########
#@$t  .#
########
""")
s = play(b, 'RR')
check('a follower keeps it up one turn longer', not s.pits)
s = play(b, 'RRR')
check('then it tears', len(s.pits) == 1)

section('plates and gates')
b = parse_level("""
##########
#@$ p    #
#        #
#     |. #
##########
""")
check('gate starts shut', not b.is_open_door(b.start_state))
check('a box on the plate opens it', b.is_open_door(play(b, 'RR')))
check('so does the pusher stepping on it', b.is_open_door(play(b, 'RRR')))
check('empty again, it shuts', not b.is_open_door(play(b, 'RRRR')))

section('portals')
b = parse_level("""
#########
#@$1  .2#
#       #
#########
""")
check('box comes out of the far mouth', xs(b, play(b, 'R').boxes) == [7])
b = parse_level("""
###########
#@$1 $  2.#
#        .#
###########
""")
s = play(b, 'R')
s = s._replace(player=cell(b, 4, 1))
s = play(b, 'RRR', s)
check('blocked exit: the second box stops short', s is None or
      len(s.boxes) == 2)
b = parse_level("""
##########
#@$1~~~~2.#
##########
""".replace('##########\n', '###########\n'))
check('portal on ice terminates', play(b, 'R') is not None)

section('two colours')
b = parse_level("""
########
#@$  R #
#  r . #
########
""")
s = play(b, 'RRR')
check('teal on a red goal does not count', len(s.boxes & b.goals) == 1 and
      not s.is_won(b))
b = parse_level("""
########
#@r  R #
########
""")
check('red on red does', play(b, 'RRR').is_won(b))

section('mirror twin')
b = parse_level("""
###########
#   @#M   #
#  $ # $  #
#  . # .  #
###########
""")
s = play(b, 'L')
check('twin mirrors left and right',
      at(b, s.player)[0] == 3 and at(b, s.twin)[0] == 7)
s = play(b, 'LD')
check('twin pushes boxes', s.is_won(b))
s = play(b, 'R')
check('turn is illegal when neither can move', s is None)
b = parse_level("""
#########
##@ #  M#
#  $. $.#
#########
""")
s = play(b, 'R')
check('one leaning on a wall lets the other catch up',
      at(b, s.player)[0] == 3 and at(b, s.twin)[0] == 6)

section('thread')
b = parse_level("""
; items: pull=1
########
# .$@  #
########
""")
s = step_game(b, b.start_state, ('pull', RIGHT))
check('drags the box behind you', xs(b, s.boxes) == [4])
check('is used up', s.items[PULL] == 0)
check('needs a box behind you',
      step_game(b, b.start_state, ('pull', LEFT)) is None)

section('scissors')
b = parse_level("""
; items: bomb=1
########
#@#   .#
#  #$  #
########
""")
s = step_game(b, b.start_state, ('bomb', RIGHT))
check('cut an inner wall', len(s.blasted) == 1)
check('and walk through', play(b, 'R', s) is not None)
check('the frame cannot be cut',
      step_game(b, b.start_state, ('bomb', UP)) is None)

section('swap charm')
b = parse_level("""
; items: swap=1
########
#@ oo$.#
########
""")
s = step_game(b, b.start_state, ('swap', RIGHT))
check('trades places across pits', at(b, s.player)[0] == 5 and
      xs(b, s.boxes) == [1])
check('walls block the line',
      step_game(b, b.start_state, ('swap', DOWN)) is None)

section('flaps')
b = parse_level("""
#########
#@$B F f#
#       #
#########
""")
F, f = cell(b, 5, 1), cell(b, 7, 1)
st = b.start_state
check('one set stands, the other lies flat',
      b.is_raised(F, st) and not b.is_raised(f, st))
s = play(b, 'R')
check('a box on the button turns both sets',
      not b.is_raised(F, s) and b.is_raised(f, s))
s = play(b, 'RR')
check('box off, player on: that is no new press',
      s.flip == 1 and at(b, s.player) == (3, 1))
s = play(b, 'RRD')
check('stepping off does nothing either', s.flip == 1)
s = play(b, 'RRDU')
check('stepping on again turns them back', s.flip == 0)
b = parse_level("""
########
#@F   B#
#      #
########
""")
check('a standing flap blocks', play(b, 'R') is None)
b = parse_level("""
#########
#@ $f B #
#      M#
#########
""")
s = step_game(b, b.start_state._replace(
    boxes=frozenset([cell(b, 4, 1)]), player=cell(b, 5, 1),
    twin=-1, flip=1), ('move', LEFT))
check('what stands on a flap holds it down and can be pushed off',
      s is not None)

section('fan')
b = parse_level("""
; items: fan=2
##########
#@ $   . #
#  $ o   #
##########
""")
trace = []
s = step_game(b, b.start_state, ('fan', RIGHT), trace)
check('blows the box to the wall', cell(b, 8, 1) in s.boxes and
      at(b, s.player) == (1, 1) and s.items[4] == 1)
check('and says so in the trace', trace[0][0] == 'box' and
      len(trace[0][2]) == 5)
s = play(b, 'D')
s = step_game(b, s, ('fan', RIGHT))
check('a pit on the way swallows it', len(s.boxes) == 1 and not s.pits)
check('nothing in line, nothing spent',
      step_game(b, b.start_state, ('fan', DOWN)) is None)
b = parse_level("""
; items: fan=1
#######
#@ $ v#
#    .#
#     #
#######
""")
s = step_game(b, b.start_state, ('fan', RIGHT))
check('a pinwheel turns it', xs(b, s.boxes) == [5] and
      at(b, min(s.boxes))[1] == 3)

section('dye')
b = parse_level("""
; items: dye=1
########
#@$ R  #
########
""")
s = step_game(b, b.start_state, ('dye', RIGHT))
check('the box changes colour in place', s.red == s.boxes and
      s.boxes == b.start_state.boxes)
check('which makes the level winnable',
      play(b, 'RR', s).is_won(b) and not play(b, 'RR').is_won(b))
check('no colour is ever short while dye is left',
      not DeadlockTable(b).is_dead(b.start_state))
check('needs a box right there',
      step_game(b, b.start_state, ('dye', LEFT)) is None)

section('patch')
b = parse_level("""
; items: patch=2
#######
#@oO$.#
#######
""")
s = step_game(b, b.start_state, ('patch', RIGHT))
check('closes a pit', len(s.pits) == 1 and s.items[6] == 1)
s = play(b, 'R', s)
s = step_game(b, s, ('patch', RIGHT))
check('a deep one keeps a layer', len(s.pits) == 1 and len(s.half) == 1)

section('at a glance')
b = parse_level("""
########
#@$ .  #
#  $ . #
#      #
########
""")
check('two errands are not a puzzle', at_a_glance(b) is True)
b = parse_level("""
 ###   ###
##. ### .##
# $       #
## $     ##
 ##@    ##
  ##   ##
   ## ##
    ###
""")
sol, _ = solve_board(b)
check('having to come back to a box is', sol and at_a_glance(b) is False)

section('pushpin')
b = parse_level("""
; items: anchor=1
##########
#@      .#
#  $     #
##########
""")
s1 = step_game(b, b.start_state, ('anchor',))
s2 = play(b, 'RRR', s1)
s3 = step_game(b, s2, ('anchor',))
check('drop, walk, jump back', s1.anchor == b.start_state.player
      and s3.player == b.start_state.player and s3.boxes == s2.boxes)
check('jumping spends the pin', s3.items[ANCHOR] == 0 and s3.anchor < 0)
check('the pin is part of the search key', s1.key() != b.start_state.key())
check('and costs a move, both times', action_cost(('anchor',)) == 1)

section('items on the floor')
b = parse_level("""
########
#@H $. #
########
""")
s = play(b, 'R')
check('picked up by walking over', s.items[PULL] == 1 and not s.loot)

section('echo')
b = parse_level("""
; echo: 3
##########
#@E  $ . #
#        #
##########
""")
s0 = play(b, 'R')
armed = start_recording(b, s0)
check('recording starts only on a bell', armed.rec == () and
      start_recording(b, b.start_state) is None)
s = play(b, 'RR', armed)
check('the tape holds the footsteps', s.rec == (RIGHT, RIGHT))
check('items are locked while recording',
      step_game(b, s, ('anchor',)) is None)
check('the tape has an end', play(b, 'RRLL', armed) is None)
e = finish_recording(s0, s.rec)
check('time rewinds, the echo stays', e.player == s0.player ==
      e.echo and e.boxes == s0.boxes)
s = play(b, 'D', e)
check('it steps when you step', at(b, s.echo) == (3, 1) and
      len(s.equeue) == 1)
check('one action does the same',
      step_game(b, s0, ('echo', (RIGHT, RIGHT))) == e)
check('and costs what was walked',
      line_cost([('echo', (RIGHT, RIGHT)), ('move', DOWN)]) == 3)
tapes = echo_sequences(b, s0)
check('no tape walks into a wall', (UP,) not in tapes and
      (RIGHT, RIGHT) in tapes)
b = parse_level("""
; echo: 3
#######
#@E $.#
#######
""")
check('a bell can simply be walked over', play(b, 'RR') is not None)

section('deadlock marks')
b = parse_level("""
#######
#     #
#@$ . #
#     #
#######
""")
dl = DeadlockTable(b)
check('box in a corner is lost', not dl.is_dead(b.start_state) and
      dl.is_dead(b.start_state._replace(boxes=frozenset([cell(b, 1, 3)]))))
b = parse_level("""
########
#   $  #
#@$ .  #
#      #
########
""")
spare = b.start_state._replace(
    boxes=frozenset([cell(b, 1, 3), cell(b, 2, 2)]))
check('a spare box in a corner is not', not DeadlockTable(b).is_dead(spare))
b = parse_level("""
; items: pull=1
#######
#@    #
#   . #
#$    #
#######
""")
check('nor is any box while a thread could free it',
      not DeadlockTable(b).is_dead(b.start_state))

section('solver')
b = parse_level("""
#######
#@$  .#
#######
""")
sol, info = solve_board(b)
check('finds the optimum', info['cost'] == 3 and replay(b, sol).is_won(b))
line = [('move', RIGHT), ('pull', UP), ('bomb', DOWN), ('swap', LEFT),
        ('fan', UP), ('dye', LEFT), ('patch', DOWN),
        ('glue', UP), ('lamp',), ('anchor',), ('echo', (RIGHT, UP)), ('move', DOWN)]
check('solutions survive writing and reading',
      list(parse_solution(format_solution(line))) == line)

section('glue')


def act(board, line, st=None):
    """Play actions written the way solutions are."""
    st = st or board.start_state
    for a in parse_solution(line):
        st = step_game(board, st, a)
        if st is None:
            return None
    return st


b = parse_level("""
; items: glue=2
########
# @$$ .#
#    $.#
########
""")
st = act(b, 'gR')
check('sticks two boxes in a row', st.glue == (
    (cell(b, 3, 1), cell(b, 4, 1)),) and sum(st.items) == 1)
check('needs a second box right behind', act(b, 'gL') is None
      and act(b, 'gU') is None)
check('a box takes glue only once', act(b, 'gRgR') is None)
st = act(b, 'gRR')
check('the pair moves as one', st is not None
      and xs(b, st.boxes) == [4, 5, 5])
check('and both halves have to fit', act(b, 'gRRRR') is None)
b = parse_level("""
; items: glue=1
#######
#     #
#  $  #
#. $ .#
#  @  #
#     #
#######
""")
check('two boxes in a row do not move without glue',
      act(b, 'U') is None and act(b, 'gUU') is not None)
st = act(b, 'gURUL')
check('a pair moves sideways too',
      sorted(at(b, c) for c in st.boxes) == [(2, 2), (2, 3)])

b = parse_level("""
; items: glue=1
########
#@$$~~~#
# ..   #
########
""")
check('slides only while both halves are on ice',
      xs(b, act(b, 'gRR').boxes) == [3, 4]
      and xs(b, act(b, 'gRRR').boxes) == [5, 6])
b = parse_level("""
; items: glue=1
#########
#@$$o   #
# ..    #
#########
""")
st = act(b, 'gRR')
check('a pair bridges a pit', st.pits and xs(b, st.boxes) == [3, 4])
check('and nobody walks under it', act(b, 'gRRR').pits
      and xs(b, act(b, 'gRRR').boxes) == [4, 5])
b = parse_level("""
; items: glue=1
#########
#@$$oO  #
#$$..   #
#########
""")
st = act(b, 'gRRR')
check('over two pits it goes down', len(st.boxes) == 2 and not st.glue
      and [at(b, c) for c in st.pits] == [(5, 1)] and st.half == st.pits)
b = parse_level("""
; items: glue=1
#########
#@$$1>  #
# ..  2 #
#########
""")
check('portals and pinwheels are plain floor to it',
      xs(b, act(b, 'gRR').boxes) == [3, 4]
      and xs(b, act(b, 'gRRRR').boxes) == [5, 6])
b = parse_level("""
; items: glue=1,pull=1,swap=1,fan=1
########
#      #
# $$@  #
#..    #
########
""")
st = act(b, 'gLpR')
check('the thread drags the whole pair', xs(b, st.boxes) == [3, 4]
      and at(b, st.player) == (5, 2) and len(st.glue) == 1)
check('the charm does not tear glue', act(b, 'gLsL') is None
      and act(b, 'sL') is not None)
check('the fan blows both', xs(b, act(b, 'gLfL').boxes) == [1, 2])
b = parse_level("""
; items: glue=1
########
#@$rR.##
########
""")
st = act(b, 'gRR')
check('each half keeps its colour', xs(b, st.red) == [4]
      and xs(b, st.boxes) == [3, 4])
b = parse_level("""
; items: glue=1
######
#@$ .#
# $ .#
#    #
######
""")
check('a pair in a corner is not given up',
      not DeadlockTable(b).is_dead(act(b, 'DLUgR') or b.start_state))
sol, info = solve_board(b)
check('solver handles glue', sol is not None and replay(b, sol).is_won(b))

section('darkness')
b = parse_level("""
; dark: 1
; items: lamp=1
##########
#@    #  #
#  $ .#  #
#    L   #
##########
""")
st = b.start_state
seen = lit_cells(b, st)
check('one sees the cells next to oneself', cell(b, 2, 1) in seen
      and cell(b, 1, 2) in seen and cell(b, 3, 1) not in seen)
check('and the walls around them', cell(b, 0, 1) in seen
      and cell(b, 0, 0) in seen)
nxt = act(b, 'Rl')
check('a lantern lights more and stays', cell(b, 5, 1) in lit_cells(b, nxt)
      and nxt.lamps == frozenset([cell(b, 2, 1)]) and nxt.items[LAMP] == 0
      and cell(b, 5, 1) in lit_cells(b, act(b, 'LD', nxt)))
check('hanging one is free', line_cost(parse_solution('Rl')) == 1)
check('only one per cell', act(b, 'll') is None)
check('to a solver light does not exist',
      nxt.plain(b) == act(b, 'R').plain(b)
      and not nxt.plain(b).items[LAMP] and not nxt.plain(b).loot)
sol, info = solve_board(b)
check('so solutions never hang one', sol and ('lamp',) not in sol)
b = parse_level("""
; dark: 2
; items: lamp=1
#######
#@#  .#
# # $ #
# #   #
# #   #
#     #
#######
""")
seen = lit_cells(b, act(b, 'l'))
check('light does not go through walls', cell(b, 1, 4) in seen
      and cell(b, 2, 2) in seen and cell(b, 3, 1) not in seen)
b = parse_level("""
#####
#@$.#
#####
""")
check('by day everything is lit', len(lit_cells(b, b.start_state))
      == b.width * b.height)

section('loader')
for name, text in (
        ('leaking outline', '#####\n#@$. \n#####'),
        ('no player', '#####\n# $.#\n#####'),
        ('too few boxes', '######\n#@$..#\n######'),
        ('missing colour', '######\n#@$R #\n######'),
        ('unknown character', '######\n#@$.?#\n######'),
        ('lonely portal', '#######\n#@$.1 #\n#######')):
    try:
        parse_level(text)
        check('rejects ' + name, False)
    except LevelError:
        check('rejects ' + name, True)
b = parse_level("""
  #####
###   #
# $ # #
# @.  #
#######
""")
check('blanks outside the outline are not floor',
      cell(b, 1, 1) not in b.floor_cells and cell(b, 0, 0) in b.void)
drawn = render_ascii(b, b.start_state)
again = parse_level(drawn)
check('drawing a board and reading it back agrees',
      render_ascii(again, again.start_state).split() == drawn.split())

print('')
if FAILED:
    print('FAILED %d: %s' % (len(FAILED), FAILED))
    sys.exit(1)
print('ALL RULE TESTS PASSED')
