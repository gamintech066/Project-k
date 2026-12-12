"""Project K Native Windows Desktop Application (Edge WebView2 + embedded FastAPI)."""

from __future__ import annotations

import ctypes
import multiprocessing
import os
import socket
import sys
import threading
import time
import traceback
from pathlib import Path

if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    ROOT_DIR = Path(sys.executable).resolve().parent
else:
    ROOT_DIR = Path(__file__).resolve().parents[1]
    RESOURCE_DIR = ROOT_DIR
    BACKEND_DIR = ROOT_DIR / "backend"
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    os.environ.setdefault("PROJECT_K_CACHE_DIR", str(ROOT_DIR / ".cache"))
    os.environ.setdefault("PROJECT_K_DATA_DIR", str(ROOT_DIR / "data"))


def _setup_gui_streams() -> Path:
    """Redirect None stdout/stderr in console=False Windows builds to a local log file."""
    log_dir = (
        Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Project K"
        if getattr(sys, "frozen", False)
        else ROOT_DIR / "data"
    )
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "desktop.log"
    if sys.stdout is None or sys.stderr is None:
        fh = log_file.open("a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = fh
        if sys.stderr is None:
            sys.stderr = fh
    return log_file


def _acquire_single_instance_mutex() -> object | None:
    """Ensure only one Project K desktop window launches at a time on Windows."""
    if os.name != "nt":
        return object()
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Local\\ProjectKDesktopSingleInstance")
    last_err = kernel32.GetLastError()
    # ERROR_ALREADY_EXISTS == 183
    if last_err == 183:
        if handle:
            kernel32.CloseHandle(handle)
        return None
    return handle


def _pick_port(preferred: int = 8765) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return preferred


def main() -> int:
    multiprocessing.freeze_support()
    log_file = _setup_gui_streams()
    mutex_handle = _acquire_single_instance_mutex()
    if mutex_handle is None:
        # Another instance is already running; exit cleanly without spawning duplicate windows
        return 0

    try:
        import httpx
        import uvicorn
        import webview

        from app.config import FRONTEND_OUT_DIR
        from app.main import create_app

        if not FRONTEND_OUT_DIR.is_dir():
            raise RuntimeError(f"Compiled desktop UI not found at {FRONTEND_OUT_DIR}")

        port = _pick_port(8765)
        fastapi_app = create_app()
        config = uvicorn.Config(
            fastapi_app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            log_config=None,
        )
        server = uvicorn.Server(config)

        server_thread = threading.Thread(
            target=server.run, name="project-k-desktop-api", daemon=True
        )
        server_thread.start()

        base_url = f"http://127.0.0.1:{port}"
        ready = False
        for _ in range(100):
            try:
                r = httpx.get(f"{base_url}/api/health", timeout=1.5, trust_env=False)
                if r.status_code == 200:
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(0.25)

        if not ready:
            server.should_exit = True
            raise RuntimeError("Project K embedded backend failed to start within timeout.")

        window = webview.create_window(
            "Project K",
            f"{base_url}/",
            width=1360,
            height=860,
            min_size=(1024, 680),
            background_color="#06070a",
            text_select=True,
        )

        def _on_closed() -> None:
            server.should_exit = True

        window.events.closed += _on_closed

        icon_candidates = [
            RESOURCE_DIR / "desktop" / "icon.ico",
            ROOT_DIR / "desktop" / "icon.ico",
            ROOT_DIR / "icon.ico",
        ]
        icon_path = next((p for p in icon_candidates if p.is_file()), None)

        try:
            webview.start(
                gui="edgechromium",
                debug=False,
                icon=str(icon_path) if icon_path else None,
            )
        finally:
            server.should_exit = True
            server_thread.join(timeout=4.0)
        return 0
    except Exception:
        with log_file.open("a", encoding="utf-8") as f:
            f.write("\n=== Project K Desktop Startup Error ===\n")
            traceback.print_exc(file=f)
        return 1
    finally:
        if os.name == "nt" and mutex_handle:
            try:
                ctypes.windll.kernel32.CloseHandle(mutex_handle)
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
