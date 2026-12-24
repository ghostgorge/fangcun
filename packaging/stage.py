# -*- coding: utf-8 -*-
"""
Lay out what goes into a phone app.  Needs Python 3.13, the version inside
the apps: everything is compiled here, a phone would do it at every start.

    python packaging/stage.py game OUT --pygame SOURCE
        OUT/fangcun gets the game without its tools and documents, and
        OUT/pygame the Python half of pygame; packaging/native compiles
        the other half
    python packaging/stage.py stdlib LIB OUT
        the standard library without what no game needs
"""

import argparse
import compileall
import os
import py_compile
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTS = ('__init__.py', 'main.py', 'core', 'solver', 'levels', 'ui')
PYGAME = '2.6.1'

# Left out of the standard library: tests, tools for programmers, and
# modules that bring large libraries along.
NOT_NEEDED = (
    'test', 'tests', 'idlelib', 'tkinter', 'turtledemo', 'turtle.py',
    'ensurepip', 'venv', 'lib2to3', 'pydoc_data', 'pydoc.py', 'doctest.py',
    '_pyrepl', 'sqlite3', 'site-packages', 'dbm', 'curses', 'xmlrpc',
    'wsgiref', 'mailbox.py', 'imaplib.py', '__pycache__')
NOT_NEEDED_START = ('config-3', '_sysconfigdata')
NO_EXTENSION = (
    '_ssl', '_hashlib', '_sqlite3', '_xxtestfuzz', 'xxlimited',
    'xxlimited_35', 'xxsubtype', '_ctypes_test', '_curses', '_dbm',
    '_codecs_cn', '_codecs_hk', '_codecs_iso2022', '_codecs_jp',
    '_codecs_kr', '_codecs_tw', '_multibytecodec', '_interpreters',
    '_interpchannels', '_interpqueues', '_lsprof')


def dropped(folder, names):
    out = []
    for n in names:
        stem = n.split('.')[0]
        if (n in NOT_NEEDED or n.startswith(NOT_NEEDED_START)
                or n.endswith('.so') and (stem in NO_EXTENSION
                                          or stem.startswith('_test'))):
            out.append(n)
    return out


def precompile(folder, keep_source):
    if sys.version_info[:2] != (3, 13):
        sys.exit('needs Python 3.13, this is ' + sys.version.split()[0])
    ok = compileall.compile_dir(
        folder, quiet=1, legacy=not keep_source, stripdir=folder,
        invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    if not ok:
        sys.exit('something in %s does not compile' % folder)
    if not keep_source:
        for base, _, names in os.walk(folder):
            for n in names:
                if n.endswith('.py'):
                    os.remove(os.path.join(base, n))


def stage_stdlib(lib, out):
    shutil.copytree(lib, out, ignore=dropped)
    precompile(out, False)


def stage_game(out, parts):
    to = os.path.join(out, 'fangcun')
    os.makedirs(to)
    for part in parts:
        src = os.path.join(ROOT, part)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(to, part),
                            ignore=shutil.ignore_patterns('__pycache__'))
        else:
            shutil.copy(src, to)


def stage_pygame(out, source):
    to = os.path.join(out, 'pygame')
    shutil.copytree(os.path.join(source, 'src_py'), to,
                    ignore=shutil.ignore_patterns(
                        '__pycache__', '__pyinstaller', '*.ico', '*.icns',
                        '*.bmp', '_camera*', 'camera.py', 'midi.py',
                        'macosx.py', '_sdl2'))
    # setup.py writes this file; it is not run here
    with open(os.path.join(source, 'buildconfig', 'version.py.in'),
              encoding='utf-8') as f:
        text = f.read()
    text += '\nver = "%s"  # pylint: disable=invalid-name\n' % PYGAME
    text += 'vernum = PygameVersion(%s)\n' % ', '.join(PYGAME.split('.'))
    text += 'rev = ""\n__all__ = ["SDL", "ver", "vernum", "rev"]\n'
    with open(os.path.join(to, 'version.py'), 'w', encoding='utf-8') as f:
        f.write(text)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='what', required=True)
    p = sub.add_parser('game')
    p.add_argument('out')
    p.add_argument('--pygame', required=True)
    p.add_argument('--tools', action='store_true', help='for test builds')
    p = sub.add_parser('stdlib')
    p.add_argument('lib')
    p.add_argument('out')
    args = ap.parse_args()
    if os.path.exists(args.out):
        sys.exit('%s exists already' % args.out)
    if args.what == 'stdlib':
        stage_stdlib(args.lib, args.out)
        return
    os.makedirs(args.out)
    stage_game(args.out, PARTS + (('tools',) if args.tools else ()))
    stage_pygame(args.out, args.pygame)
    precompile(args.out, True)


if __name__ == '__main__':
    main()
