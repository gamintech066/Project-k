"""Policy tests covering diverse hardware profiles (CPU-only, NVIDIA, Intel, AMD, low RAM, no CUDA, no HW encoders)."""

from __future__ import annotations

from datetime import datetime, timezone

from app.hardware.encoder_advisor import recommend_encoding_settings
from app.hardware.model_advisor import recommend_whisper_model
from app.hardware.schemas import (
    CPUInfo,
    EncoderBenchmarkResult,
    ExportProfileId,
    FFmpegEncoderInfo,
    FFmpegInfo,
    GPUDeviceInfo,
    HardwareProfile,
    MemoryInfo,
    OSInfo,
    ProcessingMode,
    StorageVolumeInfo,
    SystemPreferences,
    WhisperModelSize,
)


def _make_profile(
    *,
    cores: int = 8,
    threads: int = 16,
    avx2: bool = True,
    sse42: bool = True,
    total_ram_mb: int = 16384,
    avail_ram_mb: int = 10000,
    pressure: str = "low",
    gpus: list[GPUDeviceInfo] | None = None,
    cuda_runtime: bool = False,
    encoders: list[FFmpegEncoderInfo] | None = None,
    free_disk_gb: float = 50.0,
) -> HardwareProfile:
    now = datetime.now(timezone.utc)
    gpu_list = gpus or []
    enc_list = encoders or [
        FFmpegEncoderInfo(name="libx264", codec="h264", vendor="cpu", is_hardware=False),
    ]
    return HardwareProfile(
        detected_at=now,
        os=OSInfo(system="Windows", caption="Windows 11", version="10.0.22631", architecture="64-bit"),
        cpu=CPUInfo(
            manufacturer="GenuineIntel",
            model="Test CPU",
            physical_cores=cores,
            logical_threads=threads,
            isa_flags={"SSE4.2": sse42, "AVX2": avx2},
        ),
        memory=MemoryInfo(
            total_mb=total_ram_mb,
            available_mb=avail_ram_mb,
            used_mb=total_ram_mb - avail_ram_mb,
            percent_used=round(((total_ram_mb - avail_ram_mb) / total_ram_mb) * 100, 1),
            pressure_level=pressure,  # type: ignore[arg-type]
        ),
        gpus=gpu_list,
        primary_gpu=gpu_list[0] if gpu_list else None,
        cuda_runtime_available=cuda_runtime,
        ctranslate2_cuda_devices=1 if cuda_runtime else 0,
        ctranslate2_cpu_compute_types=["int8", "float32"],
        ffmpeg=FFmpegInfo(installed=True, ffmpeg_path="ffmpeg", video_encoders=enc_list),
        storage_volumes=[StorageVolumeInfo(mount="J:", media_type="SSD", total_gb=200.0, free_gb=free_disk_gb)],
        workspace_volume=StorageVolumeInfo(mount="J:", media_type="SSD", total_gb=200.0, free_gb=free_disk_gb),
    )


def _bench(encoder: str, vendor: str, is_hw: bool, supported: bool, fps: float | None = None) -> EncoderBenchmarkResult:
    return EncoderBenchmarkResult(
        encoder=encoder,
        vendor=vendor,
        is_hardware=is_hw,
        supported=supported,
        fps=fps,
        duration_ms=round(30000.0 / fps, 1) if fps else None,
        error=None if supported else "Hardware device unavailable",
        tested_at=datetime.now(timezone.utc),
    )


def test_profile_cpu_only_machine() -> None:
    hw = _make_profile(cores=8, threads=16, avx2=True, total_ram_mb=16384, avail_ram_mb=9500)
    prefs = SystemPreferences(processing_mode=ProcessingMode.AUTO)
    model = recommend_whisper_model(hw, prefs)
    enc = recommend_encoding_settings(hw, prefs, benchmarks=[_bench("libx264", "cpu", False, True, 95.0)])
    assert model.device == "cpu"
    assert model.model == WhisperModelSize.MEDIUM
    assert model.requires_download_confirmation is True
    assert enc.encoder == "libx264"
    assert enc.is_hardware_encoder is False


def test_profile_compatible_nvidia_gpu() -> None:
    gpu = GPUDeviceInfo(
        manufacturer="NVIDIA",
        model="NVIDIA GeForce RTX 3060",
        dedicated_vram_mb=12288,
        free_vram_mb=11000,
        cuda_driver_version="12.4",
        cuda_compatible=True,
    )
    hw = _make_profile(
        gpus=[gpu],
        cuda_runtime=True,
        encoders=[
            FFmpegEncoderInfo(name="h264_nvenc", codec="h264", vendor="nvidia", is_hardware=True),
            FFmpegEncoderInfo(name="libx264", codec="h264", vendor="cpu", is_hardware=False),
        ],
    )
    prefs = SystemPreferences(processing_mode=ProcessingMode.AUTO)
    model = recommend_whisper_model(hw, prefs)
    benches = [
        _bench("h264_nvenc", "nvidia", True, True, 320.0),
        _bench("libx264", "cpu", False, True, 90.0),
    ]
    enc = recommend_encoding_settings(hw, prefs, benchmarks=benches)
    assert model.device == "cuda"
    assert model.model == WhisperModelSize.LARGE_V3
    assert model.compute_type == "float16"
    assert enc.encoder == "h264_nvenc"
    assert enc.is_hardware_encoder is True


def test_profile_intel_integrated_graphics_qsv() -> None:
    gpu = GPUDeviceInfo(
        manufacturer="Intel Corporation",
        model="Intel(R) Iris(R) Xe Graphics",
        dedicated_vram_mb=128,
        shared_memory_mb=8192,
        cuda_compatible=False,
        is_integrated=True,
    )
    hw = _make_profile(
        gpus=[gpu],
        cuda_runtime=False,
        encoders=[
            FFmpegEncoderInfo(name="h264_qsv", codec="h264", vendor="intel", is_hardware=True),
            FFmpegEncoderInfo(name="libx264", codec="h264", vendor="cpu", is_hardware=False),
        ],
    )
    prefs = SystemPreferences(processing_mode=ProcessingMode.AUTO)
    model = recommend_whisper_model(hw, prefs)
    benches = [
        _bench("h264_qsv", "intel", True, True, 180.0),
        _bench("libx264", "cpu", False, True, 75.0),
    ]
    enc = recommend_encoding_settings(hw, prefs, benchmarks=benches)
    assert model.device == "cpu"
    assert enc.encoder == "h264_qsv"
    assert enc.is_hardware_encoder is True


def test_profile_amd_gpu_amf() -> None:
    gpu = GPUDeviceInfo(
        manufacturer="Advanced Micro Devices, Inc.",
        model="AMD Radeon RX 6700 XT",
        dedicated_vram_mb=12288,
        cuda_compatible=False,
    )
    hw = _make_profile(
        gpus=[gpu],
        cuda_runtime=False,
        encoders=[
            FFmpegEncoderInfo(name="h264_amf", codec="h264", vendor="amd", is_hardware=True),
            FFmpegEncoderInfo(name="libx264", codec="h264", vendor="cpu", is_hardware=False),
        ],
    )
    prefs = SystemPreferences(processing_mode=ProcessingMode.AUTO)
    benches = [
        _bench("h264_amf", "amd", True, True, 240.0),
        _bench("libx264", "cpu", False, True, 85.0),
    ]
    enc = recommend_encoding_settings(hw, prefs, benchmarks=benches)
    assert enc.encoder == "h264_amf"
    assert enc.is_hardware_encoder is True


def test_profile_limited_ram_and_critical_pressure() -> None:
    hw = _make_profile(cores=4, threads=4, avx2=False, sse42=False, total_ram_mb=4096, avail_ram_mb=650, pressure="critical")
    prefs = SystemPreferences(processing_mode=ProcessingMode.AUTO, export_profile=ExportProfileId.MAX_QUALITY_4K)
    model = recommend_whisper_model(hw, prefs)
    enc = recommend_encoding_settings(hw, prefs)
    assert model.device == "cpu"
    assert model.model == WhisperModelSize.TINY
    assert model.requires_download_confirmation is False
    assert enc.max_concurrent_jobs == 1
    assert enc.max_width == 1920  # 4K safely capped on low-RAM/4-core machine


def test_profile_legacy_nvidia_no_cuda_falls_back_gracefully() -> None:
    gpu = GPUDeviceInfo(
        manufacturer="NVIDIA",
        model="NVIDIA GeForce GT 730",
        dedicated_vram_mb=4096,
        cuda_driver_version="11.4",
        compute_capability="3.5",
        cuda_compatible=False,
        cuda_compatibility_reason="CC 3.5 below modern CUDA requirement",
    )
    hw = _make_profile(
        cores=4,
        threads=4,
        avx2=False,
        sse42=False,
        total_ram_mb=8192,
        avail_ram_mb=1400,
        pressure="high",
        gpus=[gpu],
        cuda_runtime=False,
        encoders=[
            FFmpegEncoderInfo(name="h264_nvenc", codec="h264", vendor="nvidia", is_hardware=True),
            FFmpegEncoderInfo(name="libx264", codec="h264", vendor="cpu", is_hardware=False),
        ],
    )
    prefs = SystemPreferences(processing_mode=ProcessingMode.LOCAL_GPU)
    model = recommend_whisper_model(hw, prefs)
    benches = [
        _bench("h264_nvenc", "nvidia", True, False),
        _bench("libx264", "cpu", False, True, 45.0),
    ]
    enc = recommend_encoding_settings(hw, prefs, benchmarks=benches)
    assert model.device == "cpu"
    assert model.model == WhisperModelSize.TINY
    assert len(model.warnings) >= 1
    assert enc.encoder == "libx264"
    assert enc.is_hardware_encoder is False


def test_profile_slower_hardware_encoder_is_rejected_for_libx264() -> None:
    gpu = GPUDeviceInfo(
        manufacturer="Intel Corporation",
        model="Intel HD Graphics",
        dedicated_vram_mb=128,
        cuda_compatible=False,
        is_integrated=True,
    )
    hw = _make_profile(
        gpus=[gpu],
        encoders=[
            FFmpegEncoderInfo(name="h264_qsv", codec="h264", vendor="intel", is_hardware=True),
            FFmpegEncoderInfo(name="libx264", codec="h264", vendor="cpu", is_hardware=False),
        ],
    )
    prefs = SystemPreferences(processing_mode=ProcessingMode.AUTO)
    benches = [
        _bench("h264_qsv", "intel", True, True, 35.0),
        _bench("libx264", "cpu", False, True, 90.0),
    ]
    enc = recommend_encoding_settings(hw, prefs, benchmarks=benches)
    assert enc.encoder == "libx264"
    assert enc.is_hardware_encoder is False
