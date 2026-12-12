"""Adaptive faster-whisper model selection based on real system resources."""

from __future__ import annotations

from pathlib import Path

from app.config import MODEL_CACHE_DIR
from app.hardware.schemas import (
    HardwareProfile,
    ModelRecommendation,
    ProcessingMode,
    SystemPreferences,
    WhisperModelSize,
)

MODEL_SPECS: dict[WhisperModelSize, dict[str, int | bool]] = {
    WhisperModelSize.TINY: {
        "download_mb": 75,
        "ram_int8_mb": 240,
        "ram_fp32_mb": 420,
        "vram_fp16_mb": 650,
        "large_download": False,
    },
    WhisperModelSize.BASE: {
        "download_mb": 145,
        "ram_int8_mb": 400,
        "ram_fp32_mb": 720,
        "vram_fp16_mb": 900,
        "large_download": False,
    },
    WhisperModelSize.SMALL: {
        "download_mb": 485,
        "ram_int8_mb": 1350,
        "ram_fp32_mb": 2100,
        "vram_fp16_mb": 1650,
        "large_download": True,
    },
    WhisperModelSize.MEDIUM: {
        "download_mb": 1520,
        "ram_int8_mb": 2700,
        "ram_fp32_mb": 4400,
        "vram_fp16_mb": 3400,
        "large_download": True,
    },
    WhisperModelSize.LARGE_V3: {
        "download_mb": 3080,
        "ram_int8_mb": 4800,
        "ram_fp32_mb": 7200,
        "vram_fp16_mb": 5800,
        "large_download": True,
    },
}


def is_model_cached(model: WhisperModelSize, cache_dir: Path | None = None) -> bool:
    """Check if a faster-whisper model snapshot exists in local HuggingFace cache."""
    root = (cache_dir or MODEL_CACHE_DIR) / "hub"
    if not root.exists():
        return False
    slug = model.value
    for candidate in (
        root / f"models--Systran--faster-whisper-{slug}",
        root / f"models--guillaumekln--faster-whisper-{slug}",
    ):
        snapshots = candidate / "snapshots"
        if snapshots.exists() and any(
            (snap / "model.bin").is_file()
            for snap in snapshots.iterdir()
            if snap.is_dir()
        ):
            return True
    return False


def recommend_whisper_model(
    hardware: HardwareProfile,
    preferences: SystemPreferences,
    cache_dir: Path | None = None,
) -> ModelRecommendation:
    """Select an appropriate multilingual faster-whisper model from actual hardware & pressure."""
    reasons: list[str] = []
    warnings: list[str] = []

    gpu = hardware.primary_gpu
    can_use_cuda = (
        preferences.processing_mode != ProcessingMode.LOCAL_CPU
        and hardware.cuda_runtime_available
        and gpu is not None
        and gpu.cuda_compatible
        and (gpu.free_vram_mb if gpu.free_vram_mb is not None else gpu.dedicated_vram_mb) >= 1200
    )

    if preferences.processing_mode == ProcessingMode.LOCAL_GPU and not can_use_cuda:
        warnings.append(
            "LOCAL_GPU mode requested, but no CUDA-compatible GPU with sufficient VRAM is available; falling back to CPU."
        )

    device: str = "cuda" if can_use_cuda else "cpu"
    free_vram_mb = (
        (gpu.free_vram_mb if gpu and gpu.free_vram_mb is not None else (gpu.dedicated_vram_mb if gpu else 0))
        if device == "cuda"
        else 0
    )

    avail_ram_mb = hardware.memory.available_mb
    total_ram_mb = hardware.memory.total_mb
    pressure = hardware.memory.pressure_level
    has_avx2 = hardware.cpu.isa_flags.get("AVX2", False)
    cores = hardware.cpu.physical_cores
    disk_free_gb = hardware.workspace_volume.free_gb if hardware.workspace_volume else 5.0

    if device == "cuda":
        compute_type = "float16" if free_vram_mb >= 3600 else "int8_float16"
        reasons.append(f"Using CUDA on {gpu.model} ({free_vram_mb} MB VRAM available, compute_type={compute_type}).")
        if free_vram_mb >= 6200 and avail_ram_mb >= 5500 and disk_free_gb >= 6.0:
            auto_model = WhisperModelSize.LARGE_V3
            reasons.append("High VRAM (>= 6.2 GB) and RAM allow large-v3 multilingual accuracy.")
        elif free_vram_mb >= 3600 and avail_ram_mb >= 3500 and disk_free_gb >= 3.5:
            auto_model = WhisperModelSize.MEDIUM
            reasons.append("VRAM (>= 3.6 GB) supports medium multilingual model comfortably.")
        elif free_vram_mb >= 2000 and avail_ram_mb >= 2200:
            auto_model = WhisperModelSize.SMALL
            reasons.append("VRAM (2.0-3.5 GB) fits small multilingual model safely.")
        else:
            auto_model = WhisperModelSize.BASE
            reasons.append("Limited VRAM (< 2.0 GB); selecting lightweight base model.")
    else:
        cpu_types = hardware.ctranslate2_cpu_compute_types
        compute_type = "int8" if (not cpu_types or "int8" in cpu_types) else "float32"
        reasons.append(f"Using CPU inference ({hardware.cpu.model}, {cores} cores, compute_type={compute_type}).")

        if pressure == "critical" or avail_ram_mb < 1200:
            auto_model = WhisperModelSize.TINY
            reasons.append(
                f"System RAM is under {pressure} pressure ({avail_ram_mb} MB free); choosing tiny (~240 MB RAM) to prevent OOM."
            )
        elif not has_avx2:
            if avail_ram_mb >= 1800 and total_ram_mb >= 7500 and pressure in ("low", "moderate"):
                auto_model = WhisperModelSize.BASE
                reasons.append(
                    "CPU lacks AVX2; selecting lightweight multilingual base model for practical local speed."
                )
            else:
                auto_model = WhisperModelSize.TINY
                reasons.append(
                    f"CPU lacks AVX2 and free RAM is {avail_ram_mb} MB ({pressure} pressure); selecting tiny for responsive stability."
                )
        elif cores >= 8 and avail_ram_mb >= 8000 and total_ram_mb >= 15000 and disk_free_gb >= 4.0:
            auto_model = WhisperModelSize.MEDIUM
            reasons.append("AVX2 multi-core CPU with >= 8 GB free RAM supports medium model.")
        elif cores >= 4 and avail_ram_mb >= 3500 and total_ram_mb >= 11000 and disk_free_gb >= 2.0:
            auto_model = WhisperModelSize.SMALL
            reasons.append("AVX2 CPU with >= 3.5 GB free RAM supports small model.")
        elif avail_ram_mb >= 1500:
            auto_model = WhisperModelSize.BASE
            reasons.append("Selecting balanced lightweight base model for current RAM headroom.")
        else:
            auto_model = WhisperModelSize.TINY
            reasons.append("Limited available RAM; selecting tiny model.")

    selected = preferences.model_override or auto_model
    if preferences.model_override and preferences.model_override != auto_model:
        reasons.append(
            f"User override active: '{preferences.model_override.value}' (hardware recommendation was '{auto_model.value}')."
        )

    spec = MODEL_SPECS[selected]
    est_ram = int(spec["ram_int8_mb"] if "int8" in compute_type else spec["ram_fp32_mb"])
    est_vram = int(spec["vram_fp16_mb"]) if device == "cuda" else 0
    est_download = int(spec["download_mb"])
    cached = is_model_cached(selected, cache_dir=cache_dir)

    if est_ram > avail_ram_mb and device == "cpu":
        warnings.append(
            f"Selected model '{selected.value}' typically needs ~{est_ram} MB RAM, while only {avail_ram_mb} MB is currently free."
        )
    if device == "cuda" and est_vram > free_vram_mb:
        warnings.append(
            f"Selected model '{selected.value}' typically needs ~{est_vram} MB VRAM, while {free_vram_mb} MB is free."
        )
    if not cached and disk_free_gb * 1024 < est_download + 512:
        warnings.append(
            f"Low disk space ({disk_free_gb:.2f} GB free) for downloading '{selected.value}' (~{est_download} MB)."
        )

    is_large = bool(spec["large_download"])
    already_confirmed = selected.value in preferences.confirmed_large_downloads
    requires_confirm = is_large and (not cached) and (not already_confirmed)
    if requires_confirm:
        warnings.append(
            f"Model '{selected.value}' (~{est_download} MB download) is not cached locally and requires confirmation before downloading."
        )

    return ModelRecommendation(
        model=selected,
        multilingual=preferences.multilingual,
        compute_type=compute_type,
        device=device,  # type: ignore[arg-type]
        estimated_ram_mb=est_ram,
        estimated_vram_mb=est_vram,
        estimated_download_mb=est_download,
        already_cached=cached,
        requires_download_confirmation=requires_confirm,
        reasons=reasons,
        warnings=warnings,
    )
