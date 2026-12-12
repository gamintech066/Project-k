"""Processing provider abstraction (LOCAL_CPU, LOCAL_GPU, REMOTE_CLOUD)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable

from app.hardware.schemas import EncodingSettings, HardwareProfile, ModelRecommendation, ProcessingMode


class ComputeProvider(ABC):
    """Abstract compute provider so frontend and workflows stay hardware-agnostic."""

    provider_id: str
    mode: ProcessingMode

    @abstractmethod
    def health_check(self, hardware: HardwareProfile) -> tuple[bool, str]:
        """Return whether this provider can execute on the current hardware."""

    @abstractmethod
    def capabilities(self, hardware: HardwareProfile) -> dict:
        """Describe provider capabilities without exposing vendor-specific UI logic."""

    @abstractmethod
    def transcribe(
        self,
        media_path: Path,
        model_rec: ModelRecommendation,
        threads: int,
        language: str | None,
        cancel_check: Callable[[], bool],
        progress_cb: Callable[[float, str], None],
    ) -> dict:
        """Execute real transcription and return transcript payload."""

    @abstractmethod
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
        """Execute real FFmpeg video rendering."""
