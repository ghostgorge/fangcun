# -*- coding: utf-8 -*-
"""
FANGCUN entry point.

Everything here exists because of one failure mode: a PyInstaller build made
with console=False runs through runw.exe, which has no stdout and no stderr.
If anything raises before the window opens -- a missing DLL, a font probe,
a level file that did not get bundled -- the process dies silently and the
user sees a double-click that "does nothing".  There is no traceback
anywhere to find.

So: the App CONSTRUCTOR is inside the try block, not just the main loop; a
startup log is written next to the save file from the very first line; and
any escaping exception is shown with a native MessageBoxW, which works
without a console.
"""

import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
PARENT = os.path.dirname(HERE)
if PARENT not in sys.path:
    sys.path.insert(0, PARENT)


def log_path():
    try:
        from fangcun.ui.device import folder
        return os.path.join(folder(), 'startup.log')
    except Exception:
        return os.path.join(os.path.abspath('.'), 'fangcun_startup.log')


def note(msg):
    try:
        f = open(log_path(), 'a', encoding='utf-8')
        f.write(msg + '\n')
        f.close()
    except Exception:
        pass


def popup(title, body):
    """Native message box -- the only way to report anything under runw.exe."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, body, title, 0x10)
        return
    except Exception:
        pass
    try:
        sys.stderr.write(title + '\n' + body + '\n')
    except Exception:
        pass


def window_fits(pygame, w, h):
    """Is there room for a window that is large enough to read?  Laptops
    are often lower than the game is high, or count in tiny pixels; the
    game starts in full screen there, F11 brings the window back."""
    try:
        dw, dh = pygame.display.get_desktop_sizes()[0]
    except (AttributeError, IndexError, pygame.error):
        return True
    times = min(dw // w, (dh - 80) // h)         # title bar and task bar
    zoom = 1.0
    try:
        import ctypes
        zoom = ctypes.windll.user32.GetDpiForSystem() / 96.0
    except Exception:                            # not Windows, or an old one
        pass
    note('desktop %dx%d, zoom %.2f' % (dw, dh, zoom))
    return times >= 1 and times >= .7 * zoom


def main():
    note('--- start, python %s, frozen=%s'
         % (sys.version.split()[0], getattr(sys, 'frozen', False)))
    from fangcun.ui.device import PHONE
    if PHONE:                      # sideways only; back is a key like others
        os.environ.setdefault('SDL_IOS_ORIENTATIONS',
                              'LandscapeLeft LandscapeRight')
        os.environ.setdefault('SDL_ANDROID_TRAP_BACK_BUTTON', '1')
        os.environ.setdefault('SDL_IOS_HIDE_HOME_INDICATOR', '2')
    # real pixels on Windows, instead of a picture blown up by the system
    os.environ.setdefault('SDL_WINDOWS_DPI_AWARENESS', 'permonitorv2')
    # smooth edges where the picture is enlarged: full screen and phones
    os.environ.setdefault('SDL_RENDER_SCALE_QUALITY', 'linear')
    import pygame
    note('pygame %s' % pygame.version.ver)
    pygame.mixer.pre_init(44100, -16, 2, 512)     # small buffer: no lag
    pygame.init()
    note('pygame.init done')

    from fangcun.ui.app import Game, W, H
    from fangcun.ui import fonts

    try:
        # the game always draws W x H, pygame enlarges it
        full = PHONE or not window_fits(pygame, W, H)
        screen = pygame.display.set_mode(
            (W, H), pygame.SCALED | (pygame.FULLSCREEN if full
                                     else pygame.RESIZABLE))
    except pygame.error as exc:
        note('scaled display refused: %s' % exc)
        screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption('FANGCUN')
    note('display ready')

    fonts.get(20)
    note('font resolved: %s' % fonts.resolved())

    game = Game(screen)
    note('sound: %s' % ('on' if game.snd.ok else 'no device'))
    note('levels loaded: %d' % len(game.levels))
    game.run()
    pygame.quit()
    note('clean exit')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        tb = traceback.format_exc()
        note('CRASH\n' + tb)
        popup('FANGCUN failed to start',
              tb + '\n\nA copy of this was written to:\n' + log_path())
        sys.exit(1)
