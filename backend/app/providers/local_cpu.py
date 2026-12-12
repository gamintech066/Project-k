"""Local CPU compute provider using faster-whisper (CPU) and FFmpeg."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from app.hardware.schemas import EncodingSettings, HardwareProfile, ModelRecommendation, ProcessingMode
from app.providers.base import ComputeProvider
from app.services.rendering import run_ffmpeg_render
from app.services.transcription import run_faster_whisper_transcription


class LocalCPUProvider(ComputeProvider):
    provider_id = "local-cpu"
    mode = ProcessingMode.LOCAL_CPU

    def health_check(self, hardware: HardwareProfile) -> tuple[bool, str]:
        return True, f"Local CPU ready ({hardware.cpu.model}, {hardware.cpu.physical_cores} cores)."

    def capabilities(self, hardware: HardwareProfile) -> dict:
        return {
            "provider_id": self.provider_id,
            "mode": self.mode.value,
            "supports_transcription": True,
            "supports_rendering": hardware.ffmpeg.installed,
            "compute_types": hardware.ctranslate2_cpu_compute_types or ["int8", "float32"],
            "isa_flags": hardware.cpu.isa_flags,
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
        return run_faster_whisper_transcription(
            media_path=media_path,
            model_name=model_rec.model.value,
            device="cpu",
            compute_type=model_rec.compute_type if "float16" not in model_rec.compute_type else "int8",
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
