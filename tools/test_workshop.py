# -*- coding: utf-8 -*-
"""The level editor without its window.  Run: python -m fangcun.tools.test_workshop"""

import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fangcun.core.board import GLUE, LAMP
from fangcun.levels.loader import (load_file, fingerprint, parse_level,
                                   split_collection,
                                   LevelError)
from fangcun.levels.workshop import (Sheet, Drawer, Check, Arrange, accept,
                                     PORTAL, W, H)
from fangcun.solver.search import replay

FAILED = []


def check(name, cond):
    print('  %s %s' % ('ok  ' if cond else 'FAIL', name))
    if not cond:
        FAILED.append(name)


def at(x, y):
    return y * W + x


def refused(text):
    try:
        Sheet.from_text(text)
        return False
    except LevelError:
        return True


print('--- every shipped level fits on a sheet and survives it ---')
library = load_file(os.path.join(os.path.dirname(HERE), 'levels', 'data',
                                 'chapters.xsb'))
same = twice = 0
with open(os.path.join(os.path.dirname(HERE), 'levels', 'data',
                       'chapters.xsb'), encoding='utf-8') as f:
    blocks = split_collection(f.read())
for block in blocks:
    b, s = parse_level(block), Sheet.from_text(block)
    got = s.board()
    same += fingerprint(got) == fingerprint(b) and got.par == b.par \
        and got.solution == b.solution and not s.problem()
    twice += Sheet.from_text(s.text()).text() == s.text()
check('same puzzle after a round trip (%d)' % len(blocks),
      same == len(blocks) == len(library))
check('saving twice changes nothing', twice == len(blocks))
check('no two levels are the same',
      len(set(fingerprint(b) for b in library)) == len(library))

print('--- drawing ---')
s = Sheet.starter()
check('a new sheet can be played at once', s.problem() == '')
b = s.board()
check('its outer wall grew by itself', len(b.floor_cells) == 35
      and b.width == 7 + 2 + 2)
check('floor cannot touch the edge of the sheet',
      not s.put(at(0, 5), ' ') and not s.put(at(5, H - 1), ' '))
s.put(at(10, 7), '@')
check('there is only one player', s.cells.count('@') == 1
      and s.cells[at(8, 6)] == ' ')
s.put(at(10, 7), '.')
check('a goal slips under the player', s.cells[at(10, 7)] == '+')
s.put(at(10, 7), '$')
check('a box takes the place of the player and keeps the goal',
      s.cells[at(10, 7)] == '*' and s.problem() == 'w_player')
s.erase(at(10, 7))
check('the eraser takes one layer at a time', s.cells[at(10, 7)] == '.')
s.erase(at(10, 7))
s.erase(at(10, 7))
check('down to nothing', s.cells[at(10, 7)] is None)
s.put(at(8, 6), '@')
check('and a hole in the floor is solid wall',
      s.board() is not None and len(s.board().floor_cells) == 34)
s.put(at(7, 5), PORTAL)
check('a lonely portal is a problem', s.problem() == 'w_portal')
s.put(at(7, 8), PORTAL)
check('the second one makes the pair', s.problem() == ''
      and len(s.board().portals) == 2)
s.put(at(9, 8), '>')
check('pinwheels turn', s.turn(at(9, 8)) and s.cells[at(9, 8)] == 'v'
      and not s.turn(at(8, 8)))
s.put(at(11, 5), 'R')
s.put(at(11, 4), '$')
check('colours have to add up', s.problem() == 'w_colour')
s.put(at(11, 4), 'r')
check('and then do', s.problem() == '')
s.put(at(6, 4), 'E')
check('an echo pad comes with some tape', s.echo == 3)
shot = s.snapshot()
s.put(at(6, 5), '#')
s.restore(shot)
check('undo brings a sheet back', s.snapshot() == shot)
s = Sheet.starter()
check('a level can be moved about', s.shift(1, 0) and s.shift(0, -1)
      and s.problem() == '' and s.cells[at(9, 5)] == '@')
while s.shift(1, 0):
    pass
check('but not over the edge', s.problem() == ''
      and all(s.inside(i) for i, c in enumerate(s.cells) if c is not None))
for i in range(W * H):
    s.cells[i] = None
check('an empty sheet is no level', s.problem() == 'w_player')
s = Sheet.starter()
s.cells[at(9, 6)], s.cells[at(11, 6)] = ' ', '*'
check('solved from the start is no puzzle', s.problem() == 'w_done')

rng = random.Random(5)
crashes = 0
tools = list('#. R$r@MoO~tp|EFfB><^vHSAXNDKGL') + [PORTAL, ' ']
for n in range(300):
    s = Sheet.starter()
    for _ in range(rng.randint(5, 60)):
        i = rng.randrange(W * H)
        act = rng.random()
        if act < .75:
            s.put(i, rng.choice(tools))
        elif act < .9:
            s.erase(i)
        else:
            s.turn(i)
    try:
        if s.problem() == '':
            b = s.board()
            again = Sheet.from_text(s.text())
            crashes += fingerprint(again.board()) != fingerprint(b)
        else:
            s.text()
    except Exception as exc:
        crashes += 1
        print(repr(exc), s.text())
check('whatever is scribbled, a sheet without a problem() is a level',
      crashes == 0)

print('--- importing ---')
classic = """
    #####
    #   #
    #$  #
  ###  $##
  #  $ $ #
### # ## #   ######
#   # ## #####  ..#
# $  $          ..#
##### ### #@##  ..#
    #     #########
    #######
"""
s = Sheet.from_text(classic)
check('a classic level from the web', s.problem() == ''
      and len(s.board().goals) == 6)
check('dashes for floor', Sheet.from_text(
    '#####\n#@$.#\n#---#\n#####').problem() == '')
check('refuses what is no level', refused('hello') and refused('')
      and refused('#####\n#@?.#\n#####'))
check('refuses what is too big', refused('#' * 40 + '\n#@$.' + '#' * 36))
check('refuses a leak', refused('#####\n#@$. \n#####') or Sheet.from_text(
    '#####\n#@$. \n#####').problem() in ('w_goal', 'w_player', 'w_boxes', ''))

folder = tempfile.mkdtemp(prefix='fangcun_workshop_')
path = os.path.join(folder, 'my_levels.xsb')
d = Drawer(path)
got = d.take_in(classic + '\n\nTitle: two\n\n' + '#####\n#@$.#\n#####\n',
                'no %d')
check('several levels in one text', got == (2, 0) and len(d.sheets) == 2)
s = d.sheets[0]
s.name, s.theme, s.dark = '月下 "门"', 12, 2
s.items[GLUE], s.items[LAMP] = 1, 2
d.save()
again = Drawer(path)
check('the drawer keeps everything', [x.text() for x in again.sheets]
      == [x.text() for x in d.sheets] and again.sheets[0].name == s.name)
with open(path, 'a', encoding='utf-8') as f:
    f.write('---\n; name: broken\n#####\n#@?.#\n#####\n')
again = Drawer(path)
again.save()
check('what it cannot read it does not throw away',
      len(again.sheets) == 2 and '#@?.#' in open(path, encoding='utf-8').read())
liar = '; par: 1\n; solution: RRRR\n#####\n#@$.#\n#####'
d.take_in(liar)
check('claims about a solution are checked', d.sheets[0].solution == ()
      and d.sheets[0].par == 0)
d.take_in(liar.replace('RRRR', 'R'))
check('and kept if they are true', d.sheets[0].par == 1)

print('--- checking and arranging ---')
s = Sheet.starter()
c = Check(s)
c.run()
accept(s, c.result)
check('finds the solution', c.done and s.par == 2 and s.rating > 0
      and s.glance is True)
s.put(at(9, 7), '#')
check('which is void after the next change', s.par == 0
      and s.solution == ())
s = Sheet.starter()
s.put(at(6, 4), '$')
s.put(at(9, 8), '.')
c = Check(s)
c.run()
check('says so when there is none', c.result[0] is None
      and c.result[1] in ('unreachable', 'exhausted'))
s = Sheet.starter()
s.put(at(9, 8), '$')
s.put(at(12, 8), '.')
s.put(at(9, 5), '#')
s.put(at(10, 7), '#')
a = Arrange(s, 6.0, seed=3)
a.run()
check('arranges something harder', a.result is not None and a.solved > 3)
if a.result:
    s.cells = list(a.result[1])
    accept(s, a.result[2])
    b = s.board()
    check('that is really solvable', replay(b, s.solution).is_won(b)
          and s.cells.count('#') == 2)
    print('       %d tries, %d solvable, rating %d, par %d'
          % (a.tries, a.solved, s.rating, s.par))

print('')
if FAILED:
    print('FAILED %d: %s' % (len(FAILED), FAILED))
    sys.exit(1)
print('ALL WORKSHOP TESTS PASSED')
