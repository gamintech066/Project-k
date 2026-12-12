"""Safe, real micro-benchmarking for FFmpeg encoders (never fabricates results)."""

from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone

from app.config import BENCHMARK_CACHE_PATH, TEMP_DIR, no_window_kwargs
from app.hardware.schemas import EncoderBenchmarkResult, FFmpegInfo


def _probe_single_encoder(
    ffmpeg_path: str,
    encoder: str,
    vendor: str,
    is_hardware: bool,
    threads: int = 2,
) -> EncoderBenchmarkResult:
    """Encode 30 synthetic 640x360 frames via lavfi testsrc2 to null muxer."""
    out_file = TEMP_DIR / f"bench_{encoder}_{int(time.time() * 1000)}.mp4"
    cmd = [
        ffmpeg_path,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=640x360:rate=30:duration=1",
        "-frames:v",
        "30",
        "-c:v",
        encoder,
    ]
    if encoder in ("libx264", "libx265"):
        cmd.extend(["-preset", "ultrafast", "-threads", str(max(1, threads))])
    elif "_nvenc" in encoder:
        cmd.extend(["-preset", "p1"])
    elif "_qsv" in encoder:
        cmd.extend(["-preset", "veryfast"])
    elif "_amf" in encoder:
        cmd.extend(["-quality", "speed"])

    cmd.extend(["-pix_fmt", "yuv420p", str(out_file)])

    start = time.perf_counter()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, **no_window_kwargs())
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if proc.returncode == 0 and out_file.exists() and out_file.stat().st_size > 0:
            fps = 30.0 / max(elapsed_ms / 1000.0, 0.001)
            return EncoderBenchmarkResult(
                encoder=encoder,
                vendor=vendor,
                is_hardware=is_hardware,
                supported=True,
                duration_ms=round(elapsed_ms, 1),
                fps=round(fps, 1),
                tested_at=datetime.now(timezone.utc),
            )
        err = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
        return EncoderBenchmarkResult(
            encoder=encoder,
            vendor=vendor,
            is_hardware=is_hardware,
            supported=False,
            duration_ms=round(elapsed_ms, 1),
            error=err[:300],
            tested_at=datetime.now(timezone.utc),
        )
    except Exception as exc:
        return EncoderBenchmarkResult(
            encoder=encoder,
            vendor=vendor,
            is_hardware=is_hardware,
            supported=False,
            error=f"{type(exc).__name__}: {exc}",
            tested_at=datetime.now(timezone.utc),
        )
    finally:
        if out_file.exists():
            try:
                out_file.unlink()
            except OSError:
                pass


def benchmark_available_encoders(
    ffmpeg: FFmpegInfo,
    threads: int = 2,
    save_cache: bool = True,
) -> list[EncoderBenchmarkResult]:
    """Safely test candidate H.264/HEVC encoders reported by FFmpeg on the live machine."""
    if not ffmpeg.installed or not ffmpeg.ffmpeg_path:
        return []

    priority_names = [
        "h264_nvenc",
        "h264_qsv",
        "h264_amf",
        "h264_videotoolbox",
        "libx264",
        "hevc_nvenc",
        "hevc_qsv",
        "hevc_amf",
        "libx265",
    ]
    by_name = {e.name: e for e in ffmpeg.video_encoders}
    candidates = [by_name[n] for n in priority_names if n in by_name]

    results: list[EncoderBenchmarkResult] = []
    for enc in candidates:
        results.append(
            _probe_single_encoder(
                ffmpeg_path=ffmpeg.ffmpeg_path,
                encoder=enc.name,
                vendor=enc.vendor,
                is_hardware=enc.is_hardware,
                threads=threads,
            )
        )

    if save_cache:
        try:
            payload = [r.model_dump(mode="json") for r in results]
            BENCHMARK_CACHE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass

    return results


def load_cached_benchmarks() -> list[EncoderBenchmarkResult]:
    if not BENCHMARK_CACHE_PATH.exists():
        return []
    try:
        raw = json.loads(BENCHMARK_CACHE_PATH.read_text(encoding="utf-8"))
        return [EncoderBenchmarkResult.model_validate(item) for item in raw]
    except Exception:
        return []
