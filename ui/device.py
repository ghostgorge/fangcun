# -*- coding: utf-8 -*-
"""What kind of machine this is, and where it lets us keep files.

Imported by main.py before anything else, so nothing but the standard
library in here.
"""

import os
import sys

ANDROID = 'ANDROID_ARGUMENT' in os.environ \
    or hasattr(sys, 'getandroidapilevel')
IOS = sys.platform == 'ios'
PHONE = ANDROID or IOS
# no keyboard, no hovering mouse; the variable is for trying it on a desk
TOUCH = PHONE or bool(os.environ.get('FANGCUN_TOUCH'))


def folder():
    """Where the save, the own levels and the log live."""
    if ANDROID:                    # private to the app, survives updates
        base = os.environ.get('ANDROID_PRIVATE') or os.path.abspath('.')
    else:
        base = os.path.expanduser('~')
        if IOS:                    # the home itself may not be written to
            base = os.path.join(base, 'Documents')
    path = os.path.join(base, 'fangcun_save' if PHONE else '.fangcun')
    try:
        if not os.path.isdir(path):
            os.makedirs(path)
    except OSError:
        path = os.path.abspath('.')
    return path
