# -*- coding: utf-8 -*-
"""Print the pictures of a folder into a build log, small and as base64."""

import base64
import glob
import os
import subprocess
import sys

try:
    import pygame
except ImportError:
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q',
                           'pygame==2.6.1'])
    import pygame



def show(name, img, w, h):
    pygame.image.save(img, 'small.jpg')
    with open('small.jpg', 'rb') as f:
        data = base64.b64encode(f.read()).decode('ascii')
    print('PICTURE %s %dx%d' % (name, w, h))
    for i in range(0, len(data), 4000):
        print('DATA ' + data[i:i + 4000])
    print('END ' + name)


for path in sorted(glob.glob(os.path.join(sys.argv[1], '*.png'))):
    name = os.path.basename(path)
    full = pygame.image.load(path)
    w, h = full.get_size()
    k = 900 / max(w, h)
    show(name, pygame.transform.smoothscale(full, (int(w * k), int(h * k))),
         w, h)
    if name.startswith('1_'):              # is it sharp?
        part = pygame.Rect(0, 0, min(w, 600), min(h, 600))
        part.center = (w // 2, h // 2)
        show('detail_' + name, full.subsurface(part), w, h)
