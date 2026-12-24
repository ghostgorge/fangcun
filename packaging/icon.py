# -*- coding: utf-8 -*-
"""
Draw the app icon out of the game's own paper pieces.
Run: python -m fangcun.packaging.icon     (writes packaging/icons)
"""

import os
import struct
import sys

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

import pygame

from fangcun.ui import sprites as S
from fangcun.ui import theme
from fangcun.ui.paper import Canvas, shade, textured

OUT = os.path.join(HERE, 'icons')
N = 1024


def ground():
    """Red paper with the corners of a window flower cut into it."""
    c = Canvas(N, N, ss=1, base=theme.RED)
    c.rect(theme.RED, 0, 0, N, N, 0)
    deep = shade(theme.RED, -.16)
    for x in (0, N):
        for y in (0, N):
            c.circle(deep, x, y, N * .30)
            c.circle(theme.RED, x, y, N * .235)
            c.circle(deep, x, y, N * .17)
    return textured(c.done())


def piece(size):
    """The box, standing on its goal."""
    out = pygame.Surface((N, N), pygame.SRCALPHA)
    goal = S.goal(int(size * 1.5))
    out.blit(_tint(goal, (255, 226, 170)),
             goal.get_rect(center=(N // 2, int(N * .60))))
    box = S.box(size)
    out.blit(box, box.get_rect(center=(N // 2, int(N * .49))))
    return out


def _tint(img, color):
    img = img.copy()
    img.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
    img.fill(tuple(color) + (0,), special_flags=pygame.BLEND_RGBA_ADD)
    return img


def scaled(img, n):
    while img.get_width() > n * 2:         # halving keeps small ones crisp
        img = pygame.transform.smoothscale(img, (img.get_width() // 2,) * 2)
    return pygame.transform.smoothscale(img, (n, n))


def rounded(img, r):
    mask = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255), mask.get_rect(), border_radius=r)
    out = img.convert_alpha()
    out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return out


def write_ico(path, img):
    """A Windows icon is a small directory of PNG files."""
    sizes, blobs = (16, 24, 32, 48, 64, 128, 256), []
    for n in sizes:
        tmp = path + '.png'
        pygame.image.save(scaled(img, n), tmp)
        with open(tmp, 'rb') as f:
            blobs.append(f.read())
        os.remove(tmp)
    at = 6 + 16 * len(sizes)
    head = struct.pack('<HHH', 0, 1, len(sizes))
    for n, blob in zip(sizes, blobs):
        head += struct.pack('<BBBBHHII', n % 256, n % 256, 0, 0, 1, 32,
                            len(blob), at)
        at += len(blob)
    with open(path, 'wb') as f:
        f.write(head + b''.join(blobs))


def main():
    pygame.display.init()
    pygame.display.set_mode((8, 8))
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    bg, full = ground(), ground()
    full.blit(piece(560), (0, 0))

    def save(img, name):
        pygame.image.save(img, os.path.join(OUT, name))
    flat = pygame.Surface((N, N))          # Apple wants no transparency
    flat.blit(full, (0, 0))
    for name, n in (('AppIcon60x60@2x.png', 120), ('AppIcon60x60@3x.png', 180),
                    ('AppIcon76x76@2x~ipad.png', 152)):
        save(scaled(flat, n), name)
    save(scaled(rounded(full, 200), 512), 'icon.png')
    save(scaled(bg, 432), 'android_bg.png')
    save(scaled(piece(430), 432), 'android_fg.png')
    write_ico(os.path.join(OUT, 'fangcun.ico'), rounded(full, 180))


if __name__ == '__main__':
    main()
