"""Pydantic schemas for hardware detection, adaptive decisions, and system preferences."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class ProcessingMode(str, Enum):
    AUTO = "AUTO"
    LOCAL_CPU = "LOCAL_CPU"
    LOCAL_GPU = "LOCAL_GPU"
    REMOTE_CLOUD = "REMOTE_CLOUD"


class WhisperModelSize(str, Enum):
    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE_V3 = "large-v3"


class ExportProfileId(str, Enum):
    DRAFT_FAST = "draft_fast"
    BALANCED_CREATOR = "balanced_creator"
    HIGH_QUALITY_1080P = "high_quality_1080p"
    MAX_QUALITY_4K = "max_quality_4k"


class OSInfo(BaseModel):
    system: str
    caption: str
    version: str
    build: str | None = None
    architecture: str


class CPUInfo(BaseModel):
    manufacturer: str
    model: str
    physical_cores: int
    logical_threads: int
    max_clock_mhz: int | None = None
    isa_flags: dict[str, bool] = Field(default_factory=dict)


class MemoryInfo(BaseModel):
    total_mb: int
    available_mb: int
    used_mb: int
    percent_used: float
    pressure_level: Literal["low", "moderate", "high", "critical"]


class GPUDeviceInfo(BaseModel):
    index: int = 0
    manufacturer: str
    model: str
    pnp_device_id: str | None = None
    driver_version: str | None = None
    dedicated_vram_mb: int = 0
    free_vram_mb: int | None = None
    used_vram_mb: int | None = None
    shared_memory_mb: int | None = None
    cuda_driver_version: str | None = None
    compute_capability: str | None = None
    cuda_compatible: bool = False
    cuda_compatibility_reason: str = "Not evaluated"
    is_integrated: bool = False


class FFmpegEncoderInfo(BaseModel):
    name: str
    codec: str
    vendor: Literal["cpu", "nvidia", "intel", "amd", "apple", "other"]
    is_hardware: bool
    description: str = ""


class FFmpegInfo(BaseModel):
    installed: bool
    ffmpeg_path: str | None = None
    ffprobe_path: str | None = None
    version: str | None = None
    hwaccels: list[str] = Field(default_factory=list)
    video_encoders: list[FFmpegEncoderInfo] = Field(default_factory=list)


class EncoderBenchmarkResult(BaseModel):
    encoder: str
    vendor: str
    is_hardware: bool
    supported: bool
    duration_ms: float | None = None
    fps: float | None = None
    error: str | None = None
    tested_at: datetime


class StorageVolumeInfo(BaseModel):
    mount: str
    label: str = ""
    media_type: Literal["SSD", "NVMe", "HDD", "Unknown"] = "Unknown"
    bus_type: str | None = None
    total_gb: float
    free_gb: float


class HardwareProfile(BaseModel):
    detected_at: datetime
    os: OSInfo
    cpu: CPUInfo
    memory: MemoryInfo
    gpus: list[GPUDeviceInfo] = Field(default_factory=list)
    primary_gpu: GPUDeviceInfo | None = None
    cuda_runtime_available: bool = False
    ctranslate2_cuda_devices: int = 0
    ctranslate2_cpu_compute_types: list[str] = Field(default_factory=list)
    ffmpeg: FFmpegInfo
    storage_volumes: list[StorageVolumeInfo] = Field(default_factory=list)
    workspace_volume: StorageVolumeInfo | None = None
    warnings: list[str] = Field(default_factory=list)


class ResourceSnapshot(BaseModel):
    timestamp: datetime
    cpu_percent: float
    ram_total_mb: int
    ram_available_mb: int
    ram_used_mb: int
    ram_percent: float
    memory_pressure: Literal["low", "moderate", "high", "critical"]
    gpu_vram_total_mb: int | None = None
    gpu_vram_used_mb: int | None = None
    gpu_vram_free_mb: int | None = None
    workspace_free_gb: float
    active_heavy_jobs: int
    queued_jobs: int


class ModelRecommendation(BaseModel):
    model: WhisperModelSize
    multilingual: bool = True
    compute_type: str
    device: Literal["cpu", "cuda"]
    estimated_ram_mb: int
    estimated_vram_mb: int
    estimated_download_mb: int
    already_cached: bool = False
    requires_download_confirmation: bool = False
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EncodingSettings(BaseModel):
    profile: ExportProfileId
    encoder: str
    is_hardware_encoder: bool
    resolution_cap: str
    max_width: int
    max_height: int
    preset: str
    crf_or_cq: int
    bitrate_kbps: int | None = None
    threads: int
    max_concurrent_jobs: int
    reasons: list[str] = Field(default_factory=list)


class OptimizationRecommendation(BaseModel):
    mode_resolved: Literal["LOCAL_CPU", "LOCAL_GPU", "REMOTE_CLOUD"]
    cpu_threads: int
    max_concurrent_jobs: int
    transcription: ModelRecommendation
    encoding: EncodingSettings
    warnings: list[str] = Field(default_factory=list)
    requires_user_confirmation: bool = False
    confirmation_reasons: list[str] = Field(default_factory=list)


class SystemPreferences(BaseModel):
    processing_mode: ProcessingMode = ProcessingMode.AUTO
    model_override: WhisperModelSize | None = None
    multilingual: bool = True
    export_profile: ExportProfileId = ExportProfileId.BALANCED_CREATOR
    encoder_override: str | None = None
    cpu_threads_override: int | None = None
    max_concurrent_jobs_override: int | None = None
    confirmed_large_downloads: list[str] = Field(default_factory=list)
    remote_worker_url: str | None = None


class AutoOptimizePlanResponse(BaseModel):
    hardware: HardwareProfile
    current_preferences: SystemPreferences
    recommended: OptimizationRecommendation
    changes_summary: list[str]
    requires_confirmation: bool
    confirmation_reasons: list[str]
    benchmarks: list[EncoderBenchmarkResult] = Field(default_factory=list)


class AutoOptimizeApplyRequest(BaseModel):
    confirm_large_download: bool = False
    confirm_disk_usage: bool = False
    apply_model: bool = True
    apply_encoding: bool = True
    apply_concurrency: bool = True
