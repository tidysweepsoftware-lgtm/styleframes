# -*- mode: python ; coding: utf-8 -*-
# One file:            .venv\Scripts\pyinstaller --noconfirm --distpath dist-onefile --workpath build\onefile StyleFrames.spec
# A folder, for Setup: the same with SF_FOLDER=1 set, --distpath dist-setup --workpath build\setup (make-setup.ps1 does it)
import os
from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    ['styleframes.py'],
    pathex=[],
    binaries=[],
    datas=[('art/icon.ico', 'art'), ('ui', 'ui')],
    hiddenimports=collect_submodules('yt_dlp'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'cv2'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

FOLDER = os.environ.get('SF_FOLDER') == '1'
exe = EXE(
    pyz, a.scripts, *([] if FOLDER else [a.binaries, a.datas]), [],
    exclude_binaries=FOLDER, name='StyleFrames', debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    runtime_tmpdir=None, console=False, disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
    codesign_identity=None, entitlements_file=None, icon=['art/icon.ico'],
)
if FOLDER:
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='StyleFrames')
