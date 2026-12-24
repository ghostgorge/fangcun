# Runs inside the app in place of the game's start (see TEST_HOOK in
# ../native/main.c): starts the game and plays a little by hand.  The taps
# enter through SDL with the coordinates a finger has, in points and not in
# pixels, so this also shows that touches arrive where the picture is.
import ctypes
import os
import runpy
import threading
import time


class Event(ctypes.Structure):
    """SDL_MouseButtonEvent and SDL_MouseMotionEvent start alike."""
    _fields_ = [('type', ctypes.c_uint32), ('timestamp', ctypes.c_uint32),
                ('window', ctypes.c_uint32), ('which', ctypes.c_uint32),
                ('button', ctypes.c_uint8), ('state', ctypes.c_uint8),
                ('clicks', ctypes.c_uint8), ('pad', ctypes.c_uint8),
                ('x', ctypes.c_int32), ('y', ctypes.c_int32),
                ('dx', ctypes.c_int32), ('dy', ctypes.c_int32),
                ('rest', ctypes.c_uint8 * 32)]


def play():
    from fangcun.ui import device
    out = open(os.path.join(device.folder(), '..', 'tap.txt'), 'w',
               buffering=1)
    log = os.path.join(device.folder(), 'startup.log')
    while not (os.path.exists(log) and 'levels loaded' in open(log).read()):
        time.sleep(.5)
    time.sleep(3)
    sdl = ctypes.CDLL(None)
    sdl.SDL_GetWindowFromID.restype = ctypes.c_void_p
    sdl.SDL_GetRenderer.restype = ctypes.c_void_p
    sdl.SDL_GetRenderer.argtypes = [ctypes.c_void_p]
    pair = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int)]
    sdl.SDL_GetWindowSize.argtypes = pair
    sdl.SDL_GetRendererOutputSize.argtypes = pair
    number = next(n for n in range(1, 20) if sdl.SDL_GetWindowFromID(n))
    win = sdl.SDL_GetWindowFromID(number)
    a, b = ctypes.c_int(), ctypes.c_int()
    sdl.SDL_GetRendererOutputSize(sdl.SDL_GetRenderer(win), a, b)
    out.write('pixels %d %d\n' % (a.value, b.value))
    sdl.SDL_GetWindowSize(win, a, b)
    w, h = a.value, b.value
    out.write('points %d %d\n' % (w, h))
    k = min(w / 1280.0, h / 800.0)

    def send(kind, x, y, button=0, state=0):
        ev = Event(kind, 0, number, 0xffffffff, button, state, 1, 0,
                   int((w - 1280 * k) / 2 + x * k),
                   int((h - 800 * k) / 2 + y * k))
        if kind == 0x400:                     # held left button
            ev.button = 1
        sdl.SDL_PushEvent(ctypes.byref(ev))

    def finger(x, y, x2=None, y2=None):
        send(0x401, x, y, 1, 1)
        if x2 is not None:
            for i in range(1, 6):
                time.sleep(.03)
                send(0x400, x + (x2 - x) * i / 5, y + (y2 - y) * i / 5)
        time.sleep(.05)
        send(0x402, x if x2 is None else x2, y if y2 is None else y2, 1, 0)

    finger(640, 399)                          # start
    time.sleep(12)
    finger(987, 603)                          # the lesson's own button
    time.sleep(3)
    finger(640, 400, 640, 620)                # push the box down
    time.sleep(3)
    game = GAMES[0]
    out.write('scene %s steps %s\n' % (game.scene, game.moves))
    out.write('tap done\n')


GAMES = []


def remember():
    """Keep hold of the game object, to ask it afterwards."""
    from fangcun.ui import app
    begin = app.Game.__init__

    def init(self, *a, **k):
        GAMES.append(self)
        begin(self, *a, **k)
    app.Game.__init__ = init


remember()
threading.Thread(target=play, daemon=True).start()
runpy.run_module('fangcun.main', run_name='__main__')
