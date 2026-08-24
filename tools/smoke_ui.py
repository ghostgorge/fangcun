# -*- coding: utf-8 -*-
"""Headless UI smoke test: every scene must render and basic play must work."""
import os, sys
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
sys.path.insert(0, '/home/claude')
import pygame
pygame.init()
from fangcun.ui.app import Game, W, H, DIR_KEYS
from fangcun.ui import fonts

# isolate the save file
import fangcun.ui.app as appmod
appmod.save_path = lambda: '/tmp/fangcun_smoke_save.json'
if os.path.exists('/tmp/fangcun_smoke_save.json'):
    os.remove('/tmp/fangcun_smoke_save.json')

screen = pygame.display.set_mode((W, H))
g = Game(screen)
print('levels loaded:', len(g.levels), '| font:', fonts.resolved(), '| cjk:', fonts.has_cjk())

fails = []
def key(k):
    g.on_key(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0))

for scene in ('menu', 'chapters', 'levels', 'settings'):
    g.scene = scene
    try:
        g.draw(); g.update(16)
    except Exception as e:
        import traceback; fails.append('%s: %s' % (scene, traceback.format_exc()))
print('scene render:', 'OK' if not fails else 'FAIL')

# play a real level end-to-end using the solver's own solution
from fangcun.solver.search import solve_board
for tag in ((1,1),(3,2),(6,3),(7,1),(10,1)):
    b = [x for x in g.levels if (x.chapter,x.index)==tag][0]
    g.chapter_i = g.chapters.index(b.chapter)
    g.level_i = b.index-1
    g.start_level(b)
    sol,_ = solve_board(b, timeout=30)
    if sol is None:
        fails.append('%s no solution' % (tag,)); continue
    for a in sol:
        g.rend.anim_len = 0; g.rend.motions = []
        if a[0]=='echo':
            from fangcun.core.rules import step_game
            g.history.append(g.state); g.state = step_game(b, g.state, a); g.moves += len(a[1]); g._after_move()
        else:
            g.apply(a)
    try:
        g.draw()
    except Exception:
        import traceback; fails.append('draw %s: %s' % (tag, traceback.format_exc()))
    ok = g.won
    stars = g.stars_for(g.moves)
    print('  %s par=%-3d moves=%-3d won=%-5s stars=%d' % (tag, b.par, g.moves, ok, stars))
    if not ok: fails.append('%s did not register win' % (tag,))
    if stars != 3: fails.append('%s optimal play gave %d stars' % (tag, stars))

# undo / restart / cheat overlay
b = g.levels[0]; g.start_level(b)
def key_settled(k):
    # input is intentionally ignored while a move animation plays (80ms),
    # so let it finish the way the real loop would
    for _ in range(12):
        g.update(16)
    key(k)
key_settled(pygame.K_RIGHT); key_settled(pygame.K_RIGHT)
m1 = g.moves
key_settled(pygame.K_z); m2 = g.moves
if m2 != m1-1: fails.append('undo did not roll back (%d->%d)' % (m1,m2))
key_settled(pygame.K_r)
if g.moves != 0: fails.append('restart did not reset')
g.cheat_open = True
try: g.draw()
except Exception: import traceback; fails.append('cheat draw: '+traceback.format_exc())
g.cheat_open = False

# language toggle must not break layout
g.lang.toggle(); g.scene='play'
try: g.draw()
except Exception: import traceback; fails.append('en draw: '+traceback.format_exc())

# save round-trip
g.save.clear_level('1-1', 7, 3)
g.save.flush(); g.save.load()
if g.save.rec('1-1').get('stars') != 3: fails.append('save round-trip failed')

print()
if fails:
    print('FAILURES %d' % len(fails))
    for f in fails[:6]: print(' -', f.split('\n')[0] if '\n' in f else f)
    sys.exit(1)
print('UI SMOKE TEST PASSED')
