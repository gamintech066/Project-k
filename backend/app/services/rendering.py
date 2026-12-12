"""Real FFmpeg media probing, waveform peak extraction, and adaptive video rendering."""

from __future__ import annotations

import json
import math
import re
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Callable

from app.config import TEMP_DIR, WAVEFORMS_DIR, no_window_kwargs
from app.hardware.schemas import EncodingSettings


def probe_media(ffprobe_path: str | None, media_path: Path) -> dict:
    """Inspect duration, resolution, codec, and audio presence using ffprobe."""
    if not ffprobe_path:
        return {"probed": False, "reason": "ffprobe not installed"}
    cmd = [
        ffprobe_path,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, **no_window_kwargs())
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "probed": True,
        "duration": round(float(fmt.get("duration") or 0.0), 3),
        "size_bytes": int(fmt.get("size") or media_path.stat().st_size),
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
        "width": int(v_stream["width"]) if v_stream and v_stream.get("width") else None,
        "height": int(v_stream["height"]) if v_stream and v_stream.get("height") else None,
        "video_codec": v_stream.get("codec_name") if v_stream else None,
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
    }


def extract_waveform_peaks(
    ffmpeg_path: str | None,
    media_path: Path,
    num_bins: int = 240,
) -> dict:
    """Extract normalized real audio amplitude peaks via FFmpeg 4 kHz mono PCM."""
    cache_file = WAVEFORMS_DIR / f"{media_path.name}_{num_bins}.json"
    if cache_file.is_file():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    if not ffmpeg_path or not Path(ffmpeg_path).is_file():
        return {"peaks": [], "available": False, "reason": "FFmpeg not installed"}

    sample_rate = 4000
    cmd = [
        ffmpeg_path,
        "-nostdin",
        "-threads",
        "1",
        "-i",
        str(media_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "s16le",
        "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=60, **no_window_kwargs())
    if proc.returncode != 0 or not proc.stdout:
        return {"peaks": [], "available": False, "reason": "No audio stream detected"}

    total_samples = len(proc.stdout) // 2
    if total_samples == 0:
        return {"peaks": [], "available": False, "reason": "Empty audio stream"}

    samples = struct.unpack(f"<{total_samples}h", proc.stdout[: total_samples * 2])
    bins = max(16, min(num_bins, total_samples))
    step = total_samples / bins
    raw_peaks: list[float] = []
    for i in range(bins):
        lo = int(i * step)
        hi = max(lo + 1, int((i + 1) * step))
        peak = max(abs(samples[j]) for j in range(lo, min(hi, total_samples)))
        raw_peaks.append(peak / 32768.0)

    max_val = max(raw_peaks) if raw_peaks else 1.0
    norm = max(max_val, 0.05)
    peaks = [round(min(1.0, p / norm), 3) for p in raw_peaks]
    result = {
        "available": True,
        "peaks": peaks,
        "duration": round(total_samples / sample_rate, 3),
        "bins": len(peaks),
    }
    try:
        cache_file.write_text(json.dumps(result), encoding="utf-8")
    except OSError:
        pass
    return result


def compute_target_dimensions(
    src_width: int,
    src_height: int,
    aspect_ratio: str,
    max_width: int,
    max_height: int,
) -> tuple[int, int]:
    """Compute even target export resolution matching aspect_ratio and hardware cap."""
    ratios = {
        "16:9": 16.0 / 9.0,
        "9:16": 9.0 / 16.0,
        "1:1": 1.0,
        "4:5": 4.0 / 5.0,
    }
    if aspect_ratio not in ratios:
        scale = min(1.0, max_width / max(1, src_width), max_height / max(1, src_height))
        w = max(2, int(math.floor((src_width * scale) / 2) * 2))
        h = max(2, int(math.floor((src_height * scale) / 2) * 2))
        return w, h

    target_ar = ratios[aspect_ratio]
    if target_ar >= 1.0:
        w = min(max_width, max(720, src_width))
        h = int(round(w / target_ar))
        if h > max_height:
            h = max_height
            w = int(round(h * target_ar))
    else:
        # Vertical / portrait (9:16, 4:5)
        cap_h = min(max_width, 1920) if max_height >= 1080 else 1280
        h = min(cap_h, max(src_height, 1080))
        w = int(round(h * target_ar))

    w = max(2, (w // 2) * 2)
    h = max(2, (h // 2) * 2)
    return w, h


def _escape_ffmpeg_filter_path(path: Path) -> str:
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", r"\:")
    s = s.replace("'", r"\'")
    return s


def run_ffmpeg_render(
    ffmpeg_path: str,
    input_path: Path,
    output_path: Path,
    encoding: EncodingSettings,
    start_sec: float | None = None,
    end_sec: float | None = None,
    subtitle_path: Path | None = None,
    aspect_ratio: str = "source",
    crop_x_ratio: float = 0.5,
    register_process: Callable[[object], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
    progress_cb: Callable[[float, str], None] | None = None,
) -> dict:
    """Render MP4 video safely to temp file then move to output_path."""
    if not Path(ffmpeg_path).exists():
        raise FileNotFoundError(f"FFmpeg binary not found at {ffmpeg_path}")
    if not input_path.exists():
        raise FileNotFoundError(f"Source media not found: {input_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_out = TEMP_DIR / f"render_{output_path.stem}_{id(output_path)}.mp4"

    cmd = [ffmpeg_path, "-y", "-hide_banner", "-loglevel", "info"]
    if start_sec is not None and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-i", str(input_path)])
    if end_sec is not None and end_sec > 0:
        if start_sec is not None and start_sec > 0:
            cmd.extend(["-t", f"{max(0.1, end_sec - start_sec):.3f}"])
        else:
            cmd.extend(["-to", f"{end_sec:.3f}"])

    # Video filters: aspect-ratio crop + adaptive resolution cap + even dimensions + ASS/SRT burn-in
    vf_parts: list[str] = []
    ratios = {
        "16:9": "16/9",
        "9:16": "9/16",
        "1:1": "1/1",
        "4:5": "4/5",
    }
    if aspect_ratio in ratios:
        ar_expr = ratios[aspect_ratio]
        pan = max(0.0, min(1.0, float(crop_x_ratio)))
        vf_parts.append(
            f"crop=w='if(gt(iw/ih,{ar_expr}),ih*{ar_expr},iw)':"
            f"h='if(gt(iw/ih,{ar_expr}),ih,iw/({ar_expr}))':"
            f"x='(iw-ow)*{pan:.3f}':y='(ih-oh)/2'"
        )
        if aspect_ratio in ("9:16", "4:5"):
            cap_h = 1920 if encoding.max_height >= 1080 else 1280
            vf_parts.append(f"scale=-2:'min(ih,{cap_h})'")
        else:
            vf_parts.append(
                f"scale='min(iw,{encoding.max_width})':'min(ih,{encoding.max_height})':force_original_aspect_ratio=decrease"
            )
    else:
        vf_parts.append(
            f"scale='min(iw,{encoding.max_width})':'min(ih,{encoding.max_height})':force_original_aspect_ratio=decrease"
        )

    vf_parts.append("pad=ceil(iw/2)*2:ceil(ih/2)*2")

    if subtitle_path and subtitle_path.exists():
        escaped = _escape_ffmpeg_filter_path(subtitle_path)
        if subtitle_path.suffix.lower() == ".ass":
            vf_parts.append(f"ass='{escaped}'")
        else:
            vf_parts.append(f"subtitles='{escaped}'")

    cmd.extend(["-vf", ",".join(vf_parts), "-c:v", encoding.encoder])

    if encoding.encoder in ("libx264", "libx265"):
        cmd.extend(
            [
                "-preset",
                encoding.preset,
                "-crf",
                str(encoding.crf_or_cq),
                "-threads",
                str(encoding.threads),
            ]
        )
    elif "_nvenc" in encoding.encoder:
        cmd.extend(["-preset", encoding.preset, "-cq", str(encoding.crf_or_cq)])
    elif "_qsv" in encoding.encoder:
        cmd.extend(["-preset", encoding.preset, "-global_quality", str(encoding.crf_or_cq)])
    elif "_amf" in encoding.encoder:
        cmd.extend(["-quality", "balanced", "-rc", "cqp", "-qp_i", str(encoding.crf_or_cq)])

    cmd.extend(
        [
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(temp_out),
        ]
    )

    if progress_cb:
        progress_cb(10.0, f"Encoding with {encoding.encoder} ({encoding.preset})...")

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        **no_window_kwargs(),
    )
    if register_process:
        register_process(proc)

    stderr_lines: list[str] = []
    time_re = re.compile(r"time=(\d+):(\d+):(\d+\.\d+)")
    assert proc.stderr is not None
    for line in proc.stderr:
        stderr_lines.append(line)
        if cancel_check and cancel_check():
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
            if temp_out.exists():
                temp_out.unlink(missing_ok=True)
            raise InterruptedError("Video render cancelled by user")
        m = time_re.search(line)
        if m and progress_cb:
            secs = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
            progress_cb(min(95.0, 15.0 + secs * 2.0), f"Rendered {secs:.1f}s ({encoding.encoder})")

    ret = proc.wait()
    if ret != 0:
        if temp_out.exists():
            temp_out.unlink(missing_ok=True)
        tail = "".join(stderr_lines[-12:])
        raise RuntimeError(f"FFmpeg render failed (exit {ret}): {tail.strip()}")

    shutil.move(str(temp_out), str(output_path))
    return {
        "output_path": str(output_path),
        "encoder": encoding.encoder,
        "preset": encoding.preset,
        "aspect_ratio": aspect_ratio,
        "size_bytes": output_path.stat().st_size,
    }
