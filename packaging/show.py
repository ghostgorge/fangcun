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

for path in sorted(glob.glob(os.path.join(sys.argv[1], '*.png'))):
    img = pygame.image.load(path)
    w, h = img.get_size()
    k = 900 / max(w, h)
    img = pygame.transform.smoothscale(img, (int(w * k), int(h * k)))
    pygame.image.save(img, 'small.jpg')
    with open('small.jpg', 'rb') as f:
        data = base64.b64encode(f.read()).decode('ascii')
    name = os.path.basename(path)
    print('PICTURE %s %dx%d' % (name, w, h))
    for i in range(0, len(data), 4000):
        print('DATA ' + data[i:i + 4000])
    print('END ' + name)
