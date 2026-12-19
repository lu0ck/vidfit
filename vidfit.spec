# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: one-file, windowed build of VidFit.

Run `python tools/fetch_ffmpeg.py` first so vendor/<platform>/ has the
ffmpeg/ffprobe binaries this bundles. Without them, the built app falls
back to ffmpeg/ffprobe on the system PATH (vidfit.ffmpeg_path.find_tool).
"""

import sys
from pathlib import Path

block_cipher = None

project_root = Path(SPECPATH)
platform_key = "win32" if sys.platform == "win32" else "linux"
vendor_dir = project_root / "vendor" / platform_key
binaries = [(str(p), ".") for p in vendor_dir.iterdir()] if vendor_dir.is_dir() else []

a = Analysis(
    [str(project_root / "vidfit" / "__main__.py")],
    pathex=[],
    binaries=binaries,
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="vidfit",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
