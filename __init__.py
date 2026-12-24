# -*- coding: utf-8 -*-
"""FANGCUN -- a paper-cut Sokoban.

An explicit __init__.py rather than relying on implicit namespace packages:
PyInstaller resolves a real package far more reliably, and `python -m
fangcun.tools.*` then fails loudly on a wrong working directory instead of
silently importing nothing.
"""

__version__ = '2.0.0'
