"""Runtime paths and portable configuration for Project K (source & packaged desktop)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


if _is_frozen():
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    ROOT_DIR = Path(sys.executable).resolve().parent
    _default_base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Project K"
    _default_cache = _default_base / "cache"
    _default_data = _default_base / "data"
else:
    ROOT_DIR = Path(__file__).resolve().parents[2]
    RESOURCE_DIR = ROOT_DIR
    _default_cache = ROOT_DIR / ".cache"
    _default_data = ROOT_DIR / "data"

BACKEND_DIR = RESOURCE_DIR / "backend"
TOOLS_DIR = RESOURCE_DIR / "tools"
FRONTEND_OUT_DIR = RESOURCE_DIR / "frontend" / "out"
CACHE_DIR = Path(os.environ.get("PROJECT_K_CACHE_DIR", str(_default_cache)))
MODEL_CACHE_DIR = Path(os.environ.get("PROJECT_K_MODEL_CACHE_DIR", str(CACHE_DIR / "hf")))
DATA_DIR = Path(os.environ.get("PROJECT_K_DATA_DIR", str(_default_data)))
UPLOADS_DIR = DATA_DIR / "uploads"
EXPORTS_DIR = DATA_DIR / "exports"
TEMP_DIR = DATA_DIR / "temp"
PROJECTS_DIR = DATA_DIR / "projects"
PRESETS_DIR = DATA_DIR / "presets"
WAVEFORMS_DIR = DATA_DIR / "waveforms"
PREFERENCES_PATH = DATA_DIR / "system_preferences.json"
BENCHMARK_CACHE_PATH = DATA_DIR / "encoder_benchmarks.json"

for _d in (
    CACHE_DIR,
    MODEL_CACHE_DIR,
    DATA_DIR,
    UPLOADS_DIR,
    EXPORTS_DIR,
    TEMP_DIR,
    PROJECTS_DIR,
    PRESETS_DIR,
    WAVEFORMS_DIR,
):
    _d.mkdir(parents=True, exist_ok=True)

# Keep HuggingFace / CTranslate2 model downloads inside Project K's portable cache
os.environ.setdefault("HF_HOME", str(MODEL_CACHE_DIR))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(MODEL_CACHE_DIR / "hub"))
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def no_window_kwargs() -> dict:
    """Return Windows creationflags to suppress console popups in GUI/desktop mode."""
    import subprocess

    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def discover_ffmpeg_binaries() -> tuple[str | None, str | None]:
    """Locate ffmpeg and ffprobe executables, preferring bundled/portable tools/ffmpeg."""
    import shutil

    exe_suffix = ".exe" if os.name == "nt" else ""
    ffmpeg_name = f"ffmpeg{exe_suffix}"
    ffprobe_name = f"ffprobe{exe_suffix}"

    env_ffmpeg = os.environ.get("PROJECT_K_FFMPEG_PATH")
    env_ffprobe = os.environ.get("PROJECT_K_FFPROBE_PATH")
    if env_ffmpeg and Path(env_ffmpeg).is_file():
        probe = env_ffprobe if (env_ffprobe and Path(env_ffprobe).is_file()) else None
        if not probe:
            sibling = Path(env_ffmpeg).with_name(ffprobe_name)
            probe = str(sibling) if sibling.is_file() else shutil.which("ffprobe")
        return env_ffmpeg, probe

    for base_tools in (TOOLS_DIR / "ffmpeg", ROOT_DIR / "tools" / "ffmpeg"):
        if base_tools.exists():
            found_ffmpeg = next(base_tools.rglob(ffmpeg_name), None)
            found_ffprobe = next(base_tools.rglob(ffprobe_name), None)
            if found_ffmpeg:
                return str(found_ffmpeg), str(found_ffprobe) if found_ffprobe else shutil.which("ffprobe")

    return shutil.which("ffmpeg"), shutil.which("ffprobe")
