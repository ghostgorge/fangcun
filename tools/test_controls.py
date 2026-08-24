import os, sys, time
os.environ['SDL_VIDEODRIVER']='dummy'; os.environ['SDL_AUDIODRIVER']='dummy'
sys.path.insert(0,'/home/claude')
import pygame; pygame.init()
import fangcun.ui.app as A
A.save_path = lambda: '/tmp/t_save.json'
if os.path.exists('/tmp/t_save.json'): os.remove('/tmp/t_save.json')
from fangcun.ui.app import Game, W, H, CODEX
screen = pygame.display.set_mode((W,H))
g = Game(screen)
fails=[]
def key(k): g.on_key(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0))

# --- scenes render ---
for sc in ('menu','chapters','levels','codex','settings'):
    g.scene=sc
    try: g.draw(); g.update(16)
    except Exception:
        import traceback; fails.append(sc+': '+traceback.format_exc().splitlines()[-1])
print('scenes:', 'OK' if not fails else fails)

# --- codex all pages, both languages ---
for lang in ('zh','en'):
    g.lang.code=lang; g.scene='codex'
    for p in range(len(CODEX)):
        g.codex_page=p
        try: g.draw()
        except Exception:
            import traceback; fails.append('codex %s p%d: %s'%(lang,p,traceback.format_exc().splitlines()[-1]))
print('codex pages x2 langs:', 'OK' if not fails else 'FAIL')
g.lang.code='zh'

# --- THE key regression: Z / R during an ice-slide animation ---
ice = [b for b in g.levels if b.ice and b.chapter==3][0]
g.chapter_i=g.chapters.index(ice.chapter); g.level_i=ice.index-1
g.start_level(ice)
from fangcun.solver.search import solve_board
sol,_=solve_board(ice,timeout=30)
# make a move, then immediately (mid-animation) hit Z
g.apply(sol[0]); m_before=g.moves
busy_now = g.rend.busy()
key(pygame.K_z); m_after=g.moves
print('mid-animation busy=%s  moves %d -> %d  (Z %s)'%(busy_now,m_before,m_after,'WORKS' if m_after<m_before else 'IGNORED'))
if m_after>=m_before: fails.append('Z ignored during animation')

g.apply(sol[0]); g.apply(sol[1] if len(sol)>1 else sol[0])
key(pygame.K_r)
print('R during animation -> moves=%d (%s)'%(g.moves,'WORKS' if g.moves==0 else 'IGNORED'))
if g.moves!=0: fails.append('R ignored during animation')

# rapid input must never be dropped
g.start_level(ice); n=0
for a in sol:
    before=g.moves; g.apply(a)
    if g.moves>before: n+=1
print('rapid apply: %d/%d accepted, won=%s'%(n,len(sol),g.won))
if n!=len(sol): fails.append('rapid input dropped %d'%(len(sol)-n))

# --- demo from cheat menu ---
g.start_level(ice)
g.cheat_open=True; g.cheat_i=0
key(pygame.K_RETURN)
print('demo requested, solving...', end=' ')
t0=time.time()
while g.demo_busy and time.time()-t0<40: g.update(16); time.sleep(0.01)
g.update(16)
print('mode=%s total=%d'%(g.demo_mode,g.demo_total))
if not g.demo_mode: fails.append('demo did not start')
else:
    try: g.draw()
    except Exception:
        import traceback; fails.append('demo hud: '+traceback.format_exc().splitlines()[-1])
    key(pygame.K_SPACE); paused=g.demo_paused; key(pygame.K_SPACE)
    key(pygame.K_EQUALS); spd=g.demo_speed
    print('  pause toggled=%s  speed=%.2f'%(paused,spd))
    guard=0
    while g.demo_mode and guard<9000:
        g.rend.anim_len=0; g.rend.motions=[]
        g.update(300); guard+=1
    print('  demo finished: won=%s moves=%d par=%d stars=%d'%(g.won,g.moves,ice.par,g.stars_for(g.moves)))
    if not g.won: fails.append('demo did not reach a win')
    if g.stars_for(g.moves)!=0: fails.append('demo should not be rated')

print()
print('FAILURES:', fails if fails else 'none')
sys.exit(1 if fails else 0)
