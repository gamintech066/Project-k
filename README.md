# Project K (v1.0.0)

Hardware-adaptive, local-first AI video editing and content production platform.

## Download Desktop App (Windows)

- **Windows Installer (`Project-K-Setup-1.0.0.exe`)**: Download directly from [GitHub Releases (`v1.0.0`)](https://github.com/gamintech066/Project-k/releases/tag/v1.0.0).
- Runs completely offline & locally on `127.0.0.1` with bundled FFmpeg and Edge WebView2 desktop shell.

## Architecture

- **Backend (`backend/`)**: Python FastAPI service with centralized `HardwareManager`, OS/GPU/FFmpeg/Storage inspector, real FFmpeg encoder micro-benchmarking, adaptive `faster-whisper` model selection, provider abstraction (`AUTO`, `LOCAL_CPU`, `LOCAL_GPU`, `REMOTE_CLOUD` stub), live resource monitoring, and bounded job queue with cancellation & original-file safety.
- **Frontend (`frontend/`)**: Next.js + TypeScript + Tailwind CSS Liquid Glass workspace featuring the **Projects Hub** (`/`), **Studio NLE** (`/studio`), and **System & Performance** (`/settings/system`) with live telemetry and **Auto Optimize** inspection/confirmation flow.
- **Desktop (`desktop/`)**: Standalone Windows desktop launcher (`project_k_desktop.py` + `pyinstaller` + Inno Setup installer) and Tauri v2 configuration sharing the web frontend and local FastAPI sidecar.

## Running Locally

### 1. Backend
```powershell
cd J:\project-k\backend
J:\project-k\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend
```powershell
cd J:\project-k\frontend
npm.cmd run dev
```

### 3. Tests
```powershell
cd J:\project-k\backend
J:\project-k\.venv\Scripts\python.exe -m pytest -v
```
