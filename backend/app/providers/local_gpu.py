"""Local GPU compute provider (CUDA / hardware FFmpeg encoders)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from app.hardware.schemas import EncodingSettings, HardwareProfile, ModelRecommendation, ProcessingMode
from app.providers.base import ComputeProvider
from app.services.rendering import run_ffmpeg_render
from app.services.transcription import run_faster_whisper_transcription


class LocalGPUProvider(ComputeProvider):
    provider_id = "local-gpu"
    mode = ProcessingMode.LOCAL_GPU

    def health_check(self, hardware: HardwareProfile) -> tuple[bool, str]:
        gpu = hardware.primary_gpu
        if not gpu:
            return False, "No GPU detected on this machine."
        if hardware.cuda_runtime_available and gpu.cuda_compatible:
            return True, f"Compatible CUDA GPU ready ({gpu.model})."
        has_hw_enc = any(e.is_hardware for e in hardware.ffmpeg.video_encoders)
        if has_hw_enc:
            return (
                False,
                f"GPU '{gpu.model}' is not CUDA-compatible for AI ({gpu.cuda_compatibility_reason}); hardware encoder probing only.",
            )
        return False, gpu.cuda_compatibility_reason

    def capabilities(self, hardware: HardwareProfile) -> dict:
        gpu = hardware.primary_gpu
        return {
            "provider_id": self.provider_id,
            "mode": self.mode.value,
            "gpu_model": gpu.model if gpu else None,
            "cuda_compatible": bool(gpu and gpu.cuda_compatible and hardware.cuda_runtime_available),
            "supports_transcription": bool(gpu and gpu.cuda_compatible and hardware.cuda_runtime_available),
            "supports_rendering": hardware.ffmpeg.installed,
        }

    def transcribe(
        self,
        media_path: Path,
        model_rec: ModelRecommendation,
        threads: int,
        language: str | None,
        cancel_check: Callable[[], bool],
        progress_cb: Callable[[float, str], None],
    ) -> dict:
        if model_rec.device != "cuda":
            raise RuntimeError("LocalGPUProvider.transcribe called without CUDA-compatible model recommendation.")
        return run_faster_whisper_transcription(
            media_path=media_path,
            model_name=model_rec.model.value,
            device="cuda",
            compute_type=model_rec.compute_type,
            cpu_threads=threads,
            language=language,
            multilingual=model_rec.multilingual,
            cancel_check=cancel_check,
            progress_cb=progress_cb,
        )

    def render_video(
        self,
        input_path: Path,
        output_path: Path,
        encoding: EncodingSettings,
        ffmpeg_path: str,
        start_sec: float | None,
        end_sec: float | None,
        subtitle_path: Path | None,
        aspect_ratio: str,
        crop_x_ratio: float,
        register_process: Callable[[object], None],
        cancel_check: Callable[[], bool],
        progress_cb: Callable[[float, str], None],
    ) -> dict:
        return run_ffmpeg_render(
            ffmpeg_path=ffmpeg_path,
            input_path=input_path,
            output_path=output_path,
            encoding=encoding,
            start_sec=start_sec,
            end_sec=end_sec,
            subtitle_path=subtitle_path,
            aspect_ratio=aspect_ratio,
            crop_x_ratio=crop_x_ratio,
            register_process=register_process,
            cancel_check=cancel_check,
            progress_cb=progress_cb,
        )
