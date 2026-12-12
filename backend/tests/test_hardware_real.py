"""Real-machine hardware detection, FFmpeg benchmark, and rendering verification tests.

These tests run directly against the physical machine with zero mocked hardware data.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from app.config import TEMP_DIR
from app.hardware.benchmark import benchmark_available_encoders
from app.hardware.inspector import inspect_hardware
from app.hardware.manager import HardwareManager
from app.services.rendering import probe_media, run_ffmpeg_render


def test_real_hardware_inspection_returns_valid_machine_facts() -> None:
    hw = inspect_hardware()
    assert hw.os.system
    assert hw.cpu.model
    assert hw.cpu.physical_cores >= 1
    assert hw.cpu.logical_threads >= hw.cpu.physical_cores
    assert hw.memory.total_mb > 512
    assert hw.memory.available_mb > 0
    assert len(hw.storage_volumes) >= 1
    assert hw.workspace_volume is not None
    assert hw.workspace_volume.free_gb > 0
    # Verify CTranslate2 probe ran without crashing main process
    assert isinstance(hw.ctranslate2_cpu_compute_types, list)


def test_real_ffmpeg_detected_and_benchmarked() -> None:
    hw = inspect_hardware()
    assert hw.ffmpeg.installed is True, "Portable FFmpeg should be installed in J:\\project-k\\tools\\ffmpeg"
    assert hw.ffmpeg.ffmpeg_path is not None
    assert Path(hw.ffmpeg.ffmpeg_path).is_file()
    encoder_names = {e.name for e in hw.ffmpeg.video_encoders}
    assert "libx264" in encoder_names

    results = benchmark_available_encoders(hw.ffmpeg, threads=2, save_cache=False)
    by_name = {r.encoder: r for r in results}
    assert "libx264" in by_name
    assert by_name["libx264"].supported is True
    assert (by_name["libx264"].fps or 0) > 0


def test_real_hardware_manager_adaptive_selection_and_render(tmp_path: Path) -> None:
    mgr = HardwareManager()
    hw = mgr.startup_detect()
    rec = mgr.compute_recommendation(hardware=hw)

    # Verify model selection never picks an unconfirmed large model automatically on constrained RAM
    assert rec.transcription.multilingual is True
    if rec.transcription.model.value in ("small", "medium", "large-v3"):
        assert hw.memory.available_mb >= 3500 or hw.cuda_runtime_available
    assert rec.cpu_threads >= 1
    assert rec.max_concurrent_jobs >= 1

    # Generate a real 1-second synthetic test video using FFmpeg and render it through Project K's pipeline
    src = tmp_path / "source_clip.mp4"
    out = tmp_path / "exported_clip.mp4"
    assert hw.ffmpeg.ffmpeg_path is not None
    subprocess.run(
        [
            hw.ffmpeg.ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=24:duration=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            str(src),
        ],
        check=True,
        timeout=20,
    )
    assert src.exists()

    render_res = run_ffmpeg_render(
        ffmpeg_path=hw.ffmpeg.ffmpeg_path,
        input_path=src,
        output_path=out,
        encoding=rec.encoding,
    )
    assert out.exists() and out.stat().st_size > 1000
    assert render_res["encoder"] == rec.encoding.encoder

    info = probe_media(hw.ffmpeg.ffprobe_path, out)
    assert info["probed"] is True
    assert info["has_video"] is True
    assert info["has_audio"] is True
    # Original file remains untouched
    assert src.exists()
    # Ensure temp directory did not leave stale render files behind
    assert not any(p.name.startswith(f"render_{out.stem}") for p in TEMP_DIR.iterdir())
