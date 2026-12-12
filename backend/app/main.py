"""Project K FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.studio import router as studio_router
from app.api.system import router as system_router
from app.config import FRONTEND_OUT_DIR
from app.hardware.manager import HardwareManager
from app.jobs.manager import JobManager
from app.jobs.monitor import ResourceMonitor


@asynccontextmanager
async def lifespan(app: FastAPI):
    hw_manager = HardwareManager()
    hw_manager.startup_detect()
    app.state.hardware_manager = hw_manager
    app.state.resource_monitor = ResourceMonitor()
    app.state.job_manager = JobManager(hw_manager)
    try:
        yield
    finally:
        app.state.job_manager.shutdown()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Project K Core API",
        version="0.1.0",
        description="Adaptive local-first AI video production backend.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "tauri://localhost",
            "http://tauri.localhost",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(system_router)
    app.include_router(studio_router)

    @app.get("/api/health")
    def health() -> dict:
        hw = app.state.hardware_manager.get_hardware()
        return {
            "status": "ok",
            "ffmpeg_installed": hw.ffmpeg.installed,
            "cuda_runtime_available": hw.cuda_runtime_available,
            "detected_at": hw.detected_at.isoformat(),
        }

    if FRONTEND_OUT_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(FRONTEND_OUT_DIR), html=True), name="static-ui")

    return app


app = create_app()
