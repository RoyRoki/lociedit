# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for CineFlow macOS .app
Build with:  pyinstaller CineFlow.spec
"""
import sys
from pathlib import Path

ROOT = Path(SPECPATH)

a = Analysis(
    [str(ROOT / "desktop.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        # Static web assets
        (str(ROOT / "static"),  "static"),
        # Bundled fonts
        (str(ROOT / "fonts"),   "fonts"),
    ],
    hiddenimports=[
        # FastAPI / Starlette
        "fastapi", "starlette", "starlette.middleware",
        "starlette.staticfiles", "starlette.responses",
        "uvicorn", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
        "uvicorn.lifespan.on", "anyio", "anyio._backends._asyncio",
        # Audio / ML
        "whisper", "torch", "tqdm", "ffmpeg",
        # Image processing
        "PIL", "PIL.ImageFont", "PIL.ImageDraw", "PIL.Image",
        # WebView
        "webview",
        # Data helpers
        "platformdirs",
        # Python standard lib extras
        "multipart", "python_multipart",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "sklearn"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CineFlow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,       # no terminal window
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CineFlow",
)

app = BUNDLE(
    coll,
    name="CineFlow.app",
    # Drop a 1024×1024 icon.icns in the project folder to use it
    icon=str(ROOT / "icon.icns") if (ROOT / "icon.icns").exists() else None,
    bundle_identifier="com.cineflow.app",
    info_plist={
        "CFBundleName": "CineFlow",
        "CFBundleDisplayName": "CineFlow",
        "CFBundleShortVersionString": "1.0.0",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "CineFlow does not use the microphone.",
        "NSCameraUsageDescription": "CineFlow does not use the camera.",
        "LSUIElement": False,
    },
)
