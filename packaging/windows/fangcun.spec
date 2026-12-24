# -*- mode: python -*-
# Windows:  pyinstaller packaging/windows/fangcun.spec
# Gives dist/fangcun.exe, one file, no console, no installation.
# The repository has to lie in a folder called "fangcun".
import os
import re

ROOT = os.path.dirname(os.path.dirname(SPECPATH))
with open(os.path.join(ROOT, '__init__.py'), encoding='utf-8') as f:
    VERSION = re.search(r"__version__ = '(.+?)'", f.read()).group(1)
NUMBERS = tuple(int(n) for n in VERSION.split('.')) + (0,)

info = os.path.join(workpath, 'version.txt')
os.makedirs(workpath, exist_ok=True)
with open(info, 'w', encoding='utf-8') as f:
    f.write('''VSVersionInfo(
  ffi=FixedFileInfo(filevers=%r, prodvers=%r),
  kids=[StringFileInfo([StringTable('080404B0', [
    StringStruct('FileDescription', '方寸'),
    StringStruct('ProductName', '方寸 FANGCUN'),
    StringStruct('FileVersion', %r),
    StringStruct('ProductVersion', %r),
    StringStruct('OriginalFilename', 'fangcun.exe')])]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])])
''' % (NUMBERS, NUMBERS, VERSION, VERSION))

a = Analysis(
    [os.path.join(ROOT, 'main.py')],
    pathex=[os.path.dirname(ROOT)],
    datas=[(os.path.join(ROOT, 'levels', 'data', 'chapters.xsb'),
            'fangcun/levels/data'),
           (os.path.join(ROOT, 'ui', 'assets'), 'fangcun/ui/assets')],
    excludes=['tkinter', 'numpy', 'PIL', 'unittest', 'pydoc', 'doctest',
              'ssl', '_ssl', '_hashlib', 'sqlite3', 'xmlrpc', 'lib2to3',
              'setuptools', 'pkg_resources'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name='fangcun', console=False, upx=False, version=info,
          icon=os.path.join(ROOT, 'packaging', 'icons', 'fangcun.ico'))
