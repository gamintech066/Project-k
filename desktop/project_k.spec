# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(r"J:\project-k")
FFMPEG_BIN = ROOT / "tools" / "ffmpeg" / "ffmpeg-9.1-essentials_build" / "bin"

datas = [
    (str(ROOT / "frontend" / "out"), "frontend/out"),
    (str(ROOT / "desktop" / "icon.ico"), "desktop"),
    (str(FFMPEG_BIN / "ffmpeg.exe"), "tools/ffmpeg"),
    (str(FFMPEG_BIN / "ffprobe.exe"), "tools/ffmpeg"),
]
binaries = []
hiddenimports = []

for pkg in (
    "app",
    "uvicorn",
    "fastapi",
    "starlette",
    "pydantic",
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "tokenizers",
    "huggingface_hub",
    "webview",
    "pythonnet",
    "clr_loader",
    "bottle",
    "proxy_tools",
):
    tmp_d, tmp_b, tmp_h = collect_all(pkg)
    datas += tmp_d
    binaries += tmp_b
    hiddenimports += tmp_h

hiddenimports += collect_submodules("uvicorn")
hiddenimports += collect_submodules("app")

a = Analysis(
    [str(ROOT / "desktop" / "project_k_desktop.py")],
    pathex=[str(ROOT / "backend")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Project K",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "desktop" / "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Project K",
)
