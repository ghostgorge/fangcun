# -*- coding: utf-8 -*-
"""
Text to and from the system clipboard.

pygame.scrap hands over raw bytes and leaves the encoding to luck, which on
Windows means Chinese level names turn into noise.  SDL itself does it
properly in UTF-8 on every platform, and it is already loaded: pygame sits
on top of it.  So ask SDL directly, and fall back to pygame.scrap.
"""

import ctypes
import glob
import os
import sys

import pygame

from .device import ANDROID, IOS

_lib = None


def _candidates():
    if IOS:                            # built into the program itself
        return [None]
    if ANDROID:                        # see packaging/native
        return ['libmain.so']
    here = os.path.dirname(os.path.abspath(pygame.__file__))
    if sys.platform.startswith('win'):
        return ['SDL2.dll', os.path.join(here, 'SDL2.dll')]
    out = []
    for pattern in ('../pygame.libs/libSDL2-2*.so*', '.libs/libSDL2-2*.so*',
                    '.dylibs/libSDL2-2*.dylib'):
        out += glob.glob(os.path.join(here, pattern))
    return out + ['libSDL2-2.0.so.0', 'libSDL2-2.0.0.dylib']


def _sdl():
    """The SDL pygame is running on, or None."""
    global _lib
    if _lib is None:
        _lib = False
        for name in _candidates():
            try:
                lib = ctypes.CDLL(name)
                lib.SDL_WasInit.restype = ctypes.c_uint32
                if not lib.SDL_WasInit(0x20):   # another copy, never started
                    continue
                lib.SDL_SetClipboardText.argtypes = [ctypes.c_char_p]
                lib.SDL_GetClipboardText.restype = ctypes.c_void_p
                lib.SDL_free.argtypes = [ctypes.c_void_p]
                _lib = lib
                break
            except (OSError, AttributeError, TypeError):
                continue
    return _lib or None


def copy(text):
    """True if the text is on the clipboard now."""
    lib = _sdl()
    if lib is not None:
        try:
            if lib.SDL_SetClipboardText(text.encode('utf-8')) == 0:
                return True
        except (OSError, ValueError):
            pass
    try:
        if not pygame.scrap.get_init():
            pygame.scrap.init()
        pygame.scrap.put(pygame.SCRAP_TEXT, text.encode('utf-8') + b'\0')
        return True
    except (pygame.error, AttributeError, NotImplementedError):
        return False


def paste():
    """The text on the clipboard, '' if there is none."""
    lib = _sdl()
    if lib is not None:
        try:
            ptr = lib.SDL_GetClipboardText()
            if ptr:
                raw = ctypes.string_at(ptr)
                lib.SDL_free(ptr)
                return raw.decode('utf-8', 'replace')
        except (OSError, ValueError):
            pass
    try:
        if not pygame.scrap.get_init():
            pygame.scrap.init()
        raw = pygame.scrap.get(pygame.SCRAP_TEXT) or b''
        return raw.replace(b'\0', b'').decode('utf-8', 'replace')
    except (pygame.error, AttributeError, NotImplementedError):
        return ''
