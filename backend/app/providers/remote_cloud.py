"""Remote cloud compute provider extension point (explicitly unconfigured by default)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from app.hardware.schemas import EncodingSettings, HardwareProfile, ModelRecommendation, ProcessingMode
from app.providers.base import ComputeProvider


class RemoteCloudProvider(ComputeProvider):
    """Stub provider enabling future remote cloud workers without UI/pipeline rewrites."""

    provider_id = "remote-cloud"
    mode = ProcessingMode.REMOTE_CLOUD

    def __init__(self, worker_url: str | None = None) -> None:
        self.worker_url = worker_url

    def health_check(self, hardware: HardwareProfile) -> tuple[bool, str]:
        if not self.worker_url:
            return (
                False,
                "Remote cloud worker is not configured yet. Configure a worker endpoint or use LOCAL_CPU / AUTO.",
            )
        return False, f"Remote cloud worker dispatch to '{self.worker_url}' is planned and not yet connected."

    def capabilities(self, hardware: HardwareProfile) -> dict:
        return {
            "provider_id": self.provider_id,
            "mode": self.mode.value,
            "configured": bool(self.worker_url),
            "supports_transcription": False,
            "supports_rendering": False,
            "status": "planned",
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
        raise NotImplementedError("Remote cloud transcription worker is not configured.")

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
        raise NotImplementedError("Remote cloud rendering worker is not configured.")
