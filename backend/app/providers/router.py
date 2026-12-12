"""Provider router translating ProcessingMode + HardwareManager into an executable provider."""

from __future__ import annotations

from app.hardware.manager import HardwareManager
from app.hardware.schemas import ProcessingMode
from app.providers.base import ComputeProvider
from app.providers.local_cpu import LocalCPUProvider
from app.providers.local_gpu import LocalGPUProvider
from app.providers.remote_cloud import RemoteCloudProvider


def resolve_provider(manager: HardwareManager, task_kind: str = "transcription") -> tuple[ComputeProvider, list[str]]:
    """Resolve concrete ComputeProvider with graceful fallback on AUTO or unavailable GPU."""
    hw = manager.get_hardware()
    prefs = manager.get_preferences()
    rec = manager.compute_recommendation(hardware=hw, preferences=prefs)
    notes: list[str] = []

    cpu_provider = LocalCPUProvider()
    gpu_provider = LocalGPUProvider()

    if prefs.processing_mode == ProcessingMode.REMOTE_CLOUD:
        remote = RemoteCloudProvider(worker_url=prefs.remote_worker_url)
        ok, msg = remote.health_check(hw)
        if not ok:
            notes.append(f"{msg} Falling back to local CPU.")
            return cpu_provider, notes
        return remote, notes

    if prefs.processing_mode == ProcessingMode.LOCAL_CPU:
        return cpu_provider, notes

    if prefs.processing_mode == ProcessingMode.LOCAL_GPU:
        if task_kind == "transcription":
            ok, msg = gpu_provider.health_check(hw)
            if ok:
                return gpu_provider, notes
            notes.append(f"LOCAL_GPU unavailable for transcription ({msg}); falling back to LOCAL_CPU.")
            return cpu_provider, notes
        # For rendering, allow LocalGPUProvider if verified hardware encoder was selected
        if rec.encoding.is_hardware_encoder:
            return gpu_provider, notes
        notes.append("No verified hardware video encoder available; falling back to LOCAL_CPU libx264.")
        return cpu_provider, notes

    # AUTO mode
    if task_kind == "transcription" and rec.transcription.device == "cuda":
        return gpu_provider, notes
    if task_kind == "rendering" and rec.encoding.is_hardware_encoder:
        return gpu_provider, notes
    return cpu_provider, notes
