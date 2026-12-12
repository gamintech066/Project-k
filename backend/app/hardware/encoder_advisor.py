"""Adaptive FFmpeg video encoder and export profile selection."""

from __future__ import annotations

from app.hardware.schemas import (
    EncoderBenchmarkResult,
    EncodingSettings,
    ExportProfileId,
    HardwareProfile,
    ProcessingMode,
    SystemPreferences,
)

PROFILE_DEFAULTS: dict[ExportProfileId, dict] = {
    ExportProfileId.DRAFT_FAST: {
        "max_width": 1280,
        "max_height": 720,
        "resolution_cap": "720p",
        "cpu_preset": "veryfast",
        "hw_preset": "fast",
        "crf": 26,
        "bitrate_kbps": 2500,
    },
    ExportProfileId.BALANCED_CREATOR: {
        "max_width": 1920,
        "max_height": 1080,
        "resolution_cap": "1080p",
        "cpu_preset": "medium",
        "hw_preset": "medium",
        "crf": 21,
        "bitrate_kbps": 6000,
    },
    ExportProfileId.HIGH_QUALITY_1080P: {
        "max_width": 1920,
        "max_height": 1080,
        "resolution_cap": "1080p",
        "cpu_preset": "slow",
        "hw_preset": "slow",
        "crf": 18,
        "bitrate_kbps": 10000,
    },
    ExportProfileId.MAX_QUALITY_4K: {
        "max_width": 3840,
        "max_height": 2160,
        "resolution_cap": "2160p",
        "cpu_preset": "medium",
        "hw_preset": "medium",
        "crf": 18,
        "bitrate_kbps": 24000,
    },
}


def compute_thread_and_concurrency_budget(
    hardware: HardwareProfile,
    preferences: SystemPreferences,
) -> tuple[int, int]:
    """Compute safe FFmpeg/CPU thread count and concurrent heavy job limit."""
    cores = max(1, hardware.cpu.physical_cores)
    threads_logical = max(1, hardware.cpu.logical_threads)
    total_ram = hardware.memory.total_mb
    avail_ram = hardware.memory.available_mb
    pressure = hardware.memory.pressure_level

    if pressure == "critical" or avail_ram < 1000:
        auto_threads = max(1, min(2, cores))
        auto_concurrency = 1
    elif pressure == "high" or total_ram <= 8500 or cores <= 4:
        # Leave at least 1 core for UI/OS responsiveness on <=4 core or 8GB machines
        auto_threads = max(1, cores - 1) if cores > 2 else cores
        auto_concurrency = 1
    elif cores >= 12 and avail_ram >= 12000:
        auto_threads = max(4, threads_logical - 2)
        auto_concurrency = 3
    elif cores >= 6 and avail_ram >= 6000:
        auto_threads = max(2, threads_logical - 2)
        auto_concurrency = 2
    else:
        auto_threads = max(2, cores)
        auto_concurrency = 1

    threads = preferences.cpu_threads_override or auto_threads
    concurrency = preferences.max_concurrent_jobs_override or auto_concurrency
    return max(1, min(threads, threads_logical)), max(1, min(concurrency, 4))


def recommend_encoding_settings(
    hardware: HardwareProfile,
    preferences: SystemPreferences,
    benchmarks: list[EncoderBenchmarkResult] | None = None,
) -> EncodingSettings:
    """Select the safest, fastest verified video encoder and export settings."""
    reasons: list[str] = []
    profile = preferences.export_profile
    spec = dict(PROFILE_DEFAULTS[profile])
    threads, concurrency = compute_thread_and_concurrency_budget(hardware, preferences)

    # Guard 4K export on constrained machines
    if profile == ExportProfileId.MAX_QUALITY_4K and (
        hardware.memory.total_mb < 11500 or hardware.cpu.physical_cores < 6
    ):
        spec["max_width"] = 1920
        spec["max_height"] = 1080
        spec["resolution_cap"] = "1080p (capped from 4K for 8GB/4-core safety)"
        reasons.append(
            "4K profile requested, but machine has <= 8 GB RAM or < 6 cores; capping output at 1080p to preserve stability."
        )

    # On high/critical memory pressure, also step down CPU preset slightly to cut frame buffer memory
    cpu_preset = spec["cpu_preset"]
    if hardware.memory.pressure_level in ("high", "critical") and cpu_preset == "slow":
        cpu_preset = "medium"
        reasons.append("Stepped CPU preset from slow to medium due to elevated memory pressure.")

    available_names = {e.name for e in hardware.ffmpeg.video_encoders}
    bench_map = {b.encoder: b for b in (benchmarks or [])}
    allow_hw = preferences.processing_mode != ProcessingMode.LOCAL_CPU

    chosen_encoder = "libx264"
    is_hw = False

    if preferences.encoder_override:
        ov = preferences.encoder_override
        b = bench_map.get(ov)
        if b is not None and not b.supported:
            reasons.append(
                f"Requested encoder '{ov}' failed live hardware benchmark ({b.error}); falling back to libx264."
            )
        elif ov in available_names or not hardware.ffmpeg.installed:
            chosen_encoder = ov
            is_hw = any(tag in ov for tag in ("_nvenc", "_qsv", "_amf", "_videotoolbox"))
            reasons.append(f"Using user-selected encoder '{ov}'.")
        else:
            reasons.append(f"Requested encoder '{ov}' is not available in FFmpeg; falling back to libx264.")
    elif not hardware.ffmpeg.installed:
        chosen_encoder = "libx264"
        is_hw = False
        reasons.append("FFmpeg is not currently installed; defaulting target profile to portable libx264.")
    else:
        cpu_bench = bench_map.get("libx264")
        cpu_fps = cpu_bench.fps if (cpu_bench and cpu_bench.supported and cpu_bench.fps) else None

        hw_candidates = ["h264_nvenc", "h264_qsv", "h264_amf", "h264_videotoolbox"]
        if allow_hw:
            for cand in hw_candidates:
                if cand not in available_names:
                    continue
                b = bench_map.get(cand)
                if b is not None:
                    if not b.supported:
                        reasons.append(f"Skipped {cand}: live benchmark failed ({b.error or 'unsupported'}).")
                        continue
                    if cpu_fps and b.fps and b.fps < cpu_fps * 0.9:
                        reasons.append(
                            f"Skipped {cand} ({b.fps} fps) because CPU libx264 benchmarked faster ({cpu_fps} fps)."
                        )
                        continue
                    chosen_encoder = cand
                    is_hw = True
                    reasons.append(
                        f"Selected verified hardware encoder {cand} (benchmarked at {b.fps} fps)."
                    )
                    break
                else:
                    # Without benchmarks yet, only select HW encoder if matching compatible GPU vendor exists
                    gpu_vendors = " ".join(g.manufacturer + " " + g.model for g in hardware.gpus).lower()
                    if cand == "h264_nvenc" and "nvidia" in gpu_vendors and hardware.primary_gpu and hardware.primary_gpu.cuda_compatible:
                        chosen_encoder = cand
                        is_hw = True
                        reasons.append("Selected h264_nvenc for compatible NVIDIA GPU (run benchmark to verify speed).")
                        break
                    if cand == "h264_qsv" and "intel" in gpu_vendors and any("uhd" in g.model.lower() or "iris" in g.model.lower() or "hd graphics" in g.model.lower() or "arc" in g.model.lower() for g in hardware.gpus):
                        chosen_encoder = cand
                        is_hw = True
                        reasons.append("Selected h264_qsv for Intel graphics (run benchmark to verify speed).")
                        break
                    if cand == "h264_amf" and ("amd" in gpu_vendors or "radeon" in gpu_vendors):
                        chosen_encoder = cand
                        is_hw = True
                        reasons.append("Selected h264_amf for AMD GPU (run benchmark to verify speed).")
                        break

        if not is_hw:
            if "libx264" in available_names or not hardware.ffmpeg.installed:
                chosen_encoder = "libx264"
                if cpu_fps:
                    reasons.append(f"Using reliable CPU encoder libx264 (benchmarked at {cpu_fps} fps, {threads} threads).")
                else:
                    reasons.append(f"Using reliable CPU encoder libx264 ({threads} threads).")

    preset = spec["hw_preset"] if is_hw else cpu_preset
    if chosen_encoder == "h264_nvenc":
        preset = {"fast": "p2", "medium": "p4", "slow": "p6"}.get(preset, "p4")

    return EncodingSettings(
        profile=profile,
        encoder=chosen_encoder,
        is_hardware_encoder=is_hw,
        resolution_cap=spec["resolution_cap"],
        max_width=spec["max_width"],
        max_height=spec["max_height"],
        preset=preset,
        crf_or_cq=spec["crf"],
        bitrate_kbps=spec["bitrate_kbps"],
        threads=threads,
        max_concurrent_jobs=concurrency,
        reasons=reasons,
    )
