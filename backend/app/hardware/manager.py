"""Centralized HardwareManager for Project K."""

from __future__ import annotations

import json
import threading
import time

import psutil

from app.config import PREFERENCES_PATH
from app.hardware.benchmark import benchmark_available_encoders, load_cached_benchmarks
from app.hardware.encoder_advisor import (
    compute_thread_and_concurrency_budget,
    recommend_encoding_settings,
)
from app.hardware.inspector import compute_memory_pressure, inspect_hardware
from app.hardware.model_advisor import recommend_whisper_model
from app.hardware.schemas import (
    AutoOptimizeApplyRequest,
    AutoOptimizePlanResponse,
    EncoderBenchmarkResult,
    HardwareProfile,
    OptimizationRecommendation,
    ProcessingMode,
    SystemPreferences,
)


class HardwareManager:
    """Inspects hardware at startup, caches profile, monitors memory, and adapts settings."""

    def __init__(self, cache_ttl_seconds: float = 60.0) -> None:
        self._lock = threading.RLock()
        self._cache_ttl_seconds = cache_ttl_seconds
        self._hardware: HardwareProfile | None = None
        self._last_inspected_monotonic: float = 0.0
        self._benchmarks: list[EncoderBenchmarkResult] = load_cached_benchmarks()
        self._preferences: SystemPreferences = self._load_preferences()

    def _load_preferences(self) -> SystemPreferences:
        if PREFERENCES_PATH.exists():
            try:
                raw = json.loads(PREFERENCES_PATH.read_text(encoding="utf-8"))
                return SystemPreferences.model_validate(raw)
            except Exception:
                pass
        return SystemPreferences()

    def _save_preferences(self) -> None:
        try:
            PREFERENCES_PATH.write_text(
                self._preferences.model_dump_json(indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def startup_detect(self) -> HardwareProfile:
        """Perform full hardware detection at application startup."""
        with self._lock:
            self._hardware = inspect_hardware()
            self._last_inspected_monotonic = time.monotonic()
            return self._hardware

    def get_hardware(self, force_refresh: bool = False) -> HardwareProfile:
        """Return cached hardware info, refreshing if stale or requested."""
        with self._lock:
            now = time.monotonic()
            if (
                force_refresh
                or self._hardware is None
                or (now - self._last_inspected_monotonic) > self._cache_ttl_seconds
            ):
                self._hardware = inspect_hardware()
                self._last_inspected_monotonic = now
            return self._hardware

    def recheck_gpu(self) -> HardwareProfile:
        """Force re-inspection of GPU & CUDA availability."""
        return self.get_hardware(force_refresh=True)

    @staticmethod
    def _get_commit_free_mb() -> int:
        """Query free pagefile/commit memory safely without relying on Windows PDH counters."""
        import ctypes
        import os

        if os.name == "nt":
            try:
                class _MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]

                stat = _MEMORYSTATUSEX()
                stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                    return int(stat.ullAvailPageFile // (1024 * 1024))
            except Exception:
                return 0
        try:
            return int(psutil.swap_memory().free // (1024 * 1024))
        except Exception:
            return 0

    def check_memory_for_job(self, required_mb: int) -> tuple[bool, int, str]:
        """Check live RAM + commit headroom before launching an expensive job."""
        vm = psutil.virtual_memory()
        available_mb = int(vm.available // (1024 * 1024))
        commit_free_mb = self._get_commit_free_mb()
        pressure = compute_memory_pressure(float(vm.percent), available_mb)

        if available_mb < 180:
            return (
                False,
                available_mb,
                f"Critical memory exhaustion ({available_mb} MB physical RAM available). Close other apps before running jobs.",
            )

        # Lightweight/serialized jobs (<=750 MB, e.g. tiny/base int8 or 1080p FFmpeg) can safely
        # use modest OS commit headroom when physical RAM sits around 500-900 MB on 8GB desktops.
        if required_mb <= 750:
            effective_budget = available_mb + min(commit_free_mb, 1024) - 256
            if available_mb >= 256 and effective_budget >= required_mb:
                note = (
                    f"Memory check passed ({available_mb} MB free; tight physical RAM, serialized single-job mode)."
                    if pressure in ("high", "critical")
                    else f"Memory check passed ({available_mb} MB free)."
                )
                return True, available_mb, note
            return (
                False,
                available_mb,
                f"Insufficient free RAM ({available_mb} MB available; job needs ~{required_mb} MB).",
            )

        # Heavy jobs (>750 MB, e.g. small/medium/large-v3) require substantial physical RAM to avoid swap thrashing.
        min_physical = max(512, int(required_mb * 0.65))
        effective_budget = available_mb + min(commit_free_mb, 1536) - 384
        if available_mb < min_physical or effective_budget < required_mb:
            return (
                False,
                available_mb,
                f"Insufficient free RAM ({available_mb} MB available; heavy job needs ~{required_mb} MB).",
            )
        return True, available_mb, f"Memory check passed ({available_mb} MB free)."

    def get_preferences(self) -> SystemPreferences:
        with self._lock:
            return self._preferences.model_copy(deep=True)

    def update_preferences(self, new_prefs: SystemPreferences) -> SystemPreferences:
        with self._lock:
            self._preferences = new_prefs.model_copy(deep=True)
            self._save_preferences()
            return self.get_preferences()

    def get_benchmarks(self) -> list[EncoderBenchmarkResult]:
        with self._lock:
            return list(self._benchmarks)

    def run_encoder_benchmarks(self) -> list[EncoderBenchmarkResult]:
        """Run safe real FFmpeg micro-benchmarks on the current machine."""
        hw = self.get_hardware()
        threads, _ = compute_thread_and_concurrency_budget(hw, self._preferences)
        results = benchmark_available_encoders(hw.ffmpeg, threads=threads, save_cache=True)
        with self._lock:
            self._benchmarks = results
        return results

    def compute_recommendation(
        self,
        hardware: HardwareProfile | None = None,
        preferences: SystemPreferences | None = None,
        benchmarks: list[EncoderBenchmarkResult] | None = None,
    ) -> OptimizationRecommendation:
        """Compute adaptive processing mode, AI model, encoder, threads, and concurrency."""
        hw = hardware or self.get_hardware()
        prefs = preferences or self.get_preferences()
        bench = benchmarks if benchmarks is not None else self.get_benchmarks()

        model_rec = recommend_whisper_model(hw, prefs)
        enc_rec = recommend_encoding_settings(hw, prefs, benchmarks=bench)
        threads, concurrency = compute_thread_and_concurrency_budget(hw, prefs)

        if prefs.processing_mode == ProcessingMode.REMOTE_CLOUD:
            mode_resolved = "REMOTE_CLOUD"
        elif model_rec.device == "cuda" or (
            prefs.processing_mode != ProcessingMode.LOCAL_CPU and enc_rec.is_hardware_encoder
        ):
            mode_resolved = "LOCAL_GPU"
        else:
            mode_resolved = "LOCAL_CPU"

        warnings = list(hw.warnings) + list(model_rec.warnings)
        confirm_reasons: list[str] = []
        if model_rec.requires_download_confirmation:
            confirm_reasons.append(
                f"Download '{model_rec.model.value}' transcription model (~{model_rec.estimated_download_mb} MB)."
            )
        if not model_rec.already_cached and model_rec.estimated_download_mb >= 400:
            if hw.workspace_volume and hw.workspace_volume.free_gb < 5.0:
                confirm_reasons.append(
                    f"Workspace drive {hw.workspace_volume.mount} only has {hw.workspace_volume.free_gb} GB free."
                )

        return OptimizationRecommendation(
            mode_resolved=mode_resolved,  # type: ignore[arg-type]
            cpu_threads=threads,
            max_concurrent_jobs=concurrency,
            transcription=model_rec,
            encoding=enc_rec,
            warnings=list(dict.fromkeys(warnings)),
            requires_user_confirmation=len(confirm_reasons) > 0,
            confirmation_reasons=confirm_reasons,
        )

    def build_auto_optimize_plan(self, run_benchmarks: bool = True) -> AutoOptimizePlanResponse:
        """Inspect live machine, benchmark encoders if requested, and explain recommended changes."""
        hw = self.get_hardware(force_refresh=True)
        current = self.get_preferences()
        benchmarks = self.run_encoder_benchmarks() if (run_benchmarks and hw.ffmpeg.installed) else self.get_benchmarks()

        # Evaluate pure AUTO baseline (clearing overrides so Auto Optimize picks ideal settings)
        auto_baseline = SystemPreferences(
            processing_mode=ProcessingMode.AUTO,
            model_override=None,
            multilingual=current.multilingual,
            export_profile=current.export_profile,
            encoder_override=None,
            cpu_threads_override=None,
            max_concurrent_jobs_override=None,
            confirmed_large_downloads=current.confirmed_large_downloads,
            remote_worker_url=current.remote_worker_url,
        )
        recommended = self.compute_recommendation(
            hardware=hw,
            preferences=auto_baseline,
            benchmarks=benchmarks,
        )

        changes: list[str] = []
        if current.processing_mode != ProcessingMode.AUTO:
            changes.append(f"Processing mode: {current.processing_mode.value} -> AUTO ({recommended.mode_resolved})")
        else:
            changes.append(f"Processing mode: AUTO resolved to {recommended.mode_resolved}")

        if current.model_override and current.model_override != recommended.transcription.model:
            changes.append(
                f"Transcription model override cleared: {current.model_override.value} -> {recommended.transcription.model.value} ({recommended.transcription.compute_type})"
            )
        else:
            changes.append(
                f"Transcription model: {recommended.transcription.model.value} ({recommended.transcription.compute_type} on {recommended.transcription.device.upper()})"
            )

        if current.encoder_override and current.encoder_override != recommended.encoding.encoder:
            changes.append(
                f"Video encoder override cleared: {current.encoder_override} -> {recommended.encoding.encoder}"
            )
        else:
            changes.append(
                f"Video encoder: {recommended.encoding.encoder} (preset {recommended.encoding.preset}, cap {recommended.encoding.resolution_cap})"
            )

        changes.append(
            f"CPU threads: {recommended.cpu_threads} | Max concurrent heavy jobs: {recommended.max_concurrent_jobs}"
        )

        return AutoOptimizePlanResponse(
            hardware=hw,
            current_preferences=current,
            recommended=recommended,
            changes_summary=changes,
            requires_confirmation=recommended.requires_user_confirmation,
            confirmation_reasons=recommended.confirmation_reasons,
            benchmarks=benchmarks,
        )

    def apply_auto_optimize(self, req: AutoOptimizeApplyRequest) -> tuple[SystemPreferences, OptimizationRecommendation]:
        """Apply recommended settings, gating large model downloads on explicit confirmation."""
        plan = self.build_auto_optimize_plan(run_benchmarks=False)
        rec = plan.recommended
        current = self.get_preferences()

        if rec.requires_user_confirmation and not (req.confirm_large_download or req.confirm_disk_usage):
            raise ValueError(
                "Confirmation required before applying settings that download large models or consume significant disk space."
            )

        updated = current.model_copy(deep=True)
        updated.processing_mode = ProcessingMode.AUTO

        if req.apply_model:
            updated.model_override = rec.transcription.model
            if req.confirm_large_download and rec.transcription.model.value not in updated.confirmed_large_downloads:
                updated.confirmed_large_downloads.append(rec.transcription.model.value)
        if req.apply_encoding:
            updated.encoder_override = rec.encoding.encoder
        if req.apply_concurrency:
            updated.cpu_threads_override = rec.cpu_threads
            updated.max_concurrent_jobs_override = rec.max_concurrent_jobs

        saved = self.update_preferences(updated)
        final_rec = self.compute_recommendation(hardware=plan.hardware, preferences=saved, benchmarks=plan.benchmarks)
        return saved, final_rec
