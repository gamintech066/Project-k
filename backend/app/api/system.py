"""System, hardware detection, live telemetry, and Auto Optimize API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.hardware.schemas import (
    AutoOptimizeApplyRequest,
    AutoOptimizePlanResponse,
    SystemPreferences,
)
from app.providers.router import resolve_provider

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/hardware")
def get_hardware_overview(request: Request, refresh: bool = False) -> dict:
    hw_mgr = request.app.state.hardware_manager
    hw = hw_mgr.get_hardware(force_refresh=refresh)
    prefs = hw_mgr.get_preferences()
    benchmarks = hw_mgr.get_benchmarks()
    rec = hw_mgr.compute_recommendation(hardware=hw, preferences=prefs, benchmarks=benchmarks)
    tx_provider, tx_notes = resolve_provider(hw_mgr, task_kind="transcription")
    ren_provider, ren_notes = resolve_provider(hw_mgr, task_kind="rendering")
    return {
        "hardware": hw.model_dump(mode="json"),
        "preferences": prefs.model_dump(mode="json"),
        "recommendation": rec.model_dump(mode="json"),
        "benchmarks": [b.model_dump(mode="json") for b in benchmarks],
        "providers": {
            "transcription": {
                "provider_id": tx_provider.provider_id,
                "mode": tx_provider.mode.value,
                "notes": tx_notes,
                "capabilities": tx_provider.capabilities(hw),
            },
            "rendering": {
                "provider_id": ren_provider.provider_id,
                "mode": ren_provider.mode.value,
                "notes": ren_notes,
                "capabilities": ren_provider.capabilities(hw),
            },
        },
    }


@router.post("/recheck-gpu")
def recheck_gpu(request: Request) -> dict:
    hw_mgr = request.app.state.hardware_manager
    hw = hw_mgr.recheck_gpu()
    rec = hw_mgr.compute_recommendation(hardware=hw)
    return {
        "hardware": hw.model_dump(mode="json"),
        "recommendation": rec.model_dump(mode="json"),
    }


@router.get("/resources")
def get_live_resources(request: Request) -> dict:
    monitor = request.app.state.resource_monitor
    job_mgr = request.app.state.job_manager
    active, queued = job_mgr.counts()
    snap = monitor.snapshot(active_heavy_jobs=active, queued_jobs=queued)
    return snap.model_dump(mode="json")


@router.get("/preferences", response_model=SystemPreferences)
def get_preferences(request: Request) -> SystemPreferences:
    return request.app.state.hardware_manager.get_preferences()


@router.put("/preferences")
def update_preferences(request: Request, prefs: SystemPreferences) -> dict:
    hw_mgr = request.app.state.hardware_manager
    saved = hw_mgr.update_preferences(prefs)
    rec = hw_mgr.compute_recommendation(preferences=saved)
    return {
        "preferences": saved.model_dump(mode="json"),
        "recommendation": rec.model_dump(mode="json"),
    }


@router.post("/benchmark-encoders")
def benchmark_encoders(request: Request) -> dict:
    hw_mgr = request.app.state.hardware_manager
    hw = hw_mgr.get_hardware()
    if not hw.ffmpeg.installed:
        raise HTTPException(
            status_code=400,
            detail="FFmpeg is not installed on this machine. Install FFmpeg before benchmarking encoders.",
        )
    results = hw_mgr.run_encoder_benchmarks()
    rec = hw_mgr.compute_recommendation(hardware=hw, benchmarks=results)
    return {
        "benchmarks": [r.model_dump(mode="json") for r in results],
        "recommendation": rec.model_dump(mode="json"),
    }


@router.post("/auto-optimize/plan", response_model=AutoOptimizePlanResponse)
def auto_optimize_plan(request: Request, run_benchmarks: bool = True) -> AutoOptimizePlanResponse:
    hw_mgr = request.app.state.hardware_manager
    return hw_mgr.build_auto_optimize_plan(run_benchmarks=run_benchmarks)


@router.post("/auto-optimize/apply")
def auto_optimize_apply(request: Request, body: AutoOptimizeApplyRequest) -> dict:
    hw_mgr = request.app.state.hardware_manager
    try:
        saved, rec = hw_mgr.apply_auto_optimize(body)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "preferences": saved.model_dump(mode="json"),
        "recommendation": rec.model_dump(mode="json"),
    }
