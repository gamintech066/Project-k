"""Real speech-to-text transcription via faster-whisper."""

from __future__ import annotations

from pathlib import Path
from typing import Callable


def _format_srt_timestamp(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms, 3600_000)
    mins, rem = divmod(rem, 60_000)
    secs, msec = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{msec:03d}"


def _format_vtt_timestamp(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms, 3600_000)
    mins, rem = divmod(rem, 60_000)
    secs, msec = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}.{msec:03d}"


def build_srt(segments: list[dict]) -> str:
    lines: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        lines.append(str(idx))
        lines.append(f"{_format_srt_timestamp(seg['start'])} --> {_format_srt_timestamp(seg['end'])}")
        lines.append(seg["text"].strip())
        lines.append("")
    return "\n".join(lines).strip() + ("\n" if lines else "")


def build_vtt(segments: list[dict]) -> str:
    lines = ["WEBVTT", ""]
    for seg in segments:
        lines.append(f"{_format_vtt_timestamp(seg['start'])} --> {_format_vtt_timestamp(seg['end'])}")
        lines.append(seg["text"].strip())
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _decode_audio_16k_mono(media_path: Path):
    """Decode audio to 16 kHz mono float32 via FFmpeg (avoids PyAV 19 metadata_errors incompatibility)."""
    import subprocess
    import numpy as np
    from app.config import discover_ffmpeg_binaries, no_window_kwargs

    ffmpeg_path, _ = discover_ffmpeg_binaries()
    if ffmpeg_path:
        cmd = [
            ffmpeg_path,
            "-nostdin",
            "-threads",
            "1",
            "-i",
            str(media_path),
            "-vn",
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "pipe:1",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=180, **no_window_kwargs())
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"FFmpeg audio decode failed: {err[-300:]}")
        return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0

    # Fallback to PyAV without deprecated metadata_errors kwarg
    import av

    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks: list[bytes] = []
    with av.open(str(media_path), mode="r") as container:
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                chunks.append(resampled.to_ndarray().tobytes())
    return np.frombuffer(b"".join(chunks), dtype=np.int16).astype(np.float32) / 32768.0


def run_faster_whisper_transcription(
    media_path: Path,
    model_name: str,
    device: str,
    compute_type: str,
    cpu_threads: int,
    language: str | None,
    multilingual: bool,
    cancel_check: Callable[[], bool],
    progress_cb: Callable[[float, str], None],
) -> dict:
    """Transcribe media locally using faster-whisper with word-level timestamps."""
    from faster_whisper import WhisperModel

    if cancel_check():
        raise InterruptedError("Transcription cancelled before model load")

    progress_cb(5.0, f"Loading faster-whisper '{model_name}' ({device}/{compute_type})...")
    model = WhisperModel(
        model_name,
        device=device,
        compute_type=compute_type,
        cpu_threads=max(1, cpu_threads),
    )

    if cancel_check():
        raise InterruptedError("Transcription cancelled after model load")

    progress_cb(12.0, "Decoding 16 kHz mono audio stream via FFmpeg...")
    audio_waveform = _decode_audio_16k_mono(media_path)

    if cancel_check():
        raise InterruptedError("Transcription cancelled after audio decode")

    progress_cb(18.0, "Transcribing audio stream...")
    effective_lang = language if (language and language != "auto") else (None if multilingual else "en")
    segments_gen, info = model.transcribe(
        audio_waveform,
        language=effective_lang,
        task="transcribe",
        word_timestamps=True,
        vad_filter=True,
    )

    duration = float(getattr(info, "duration", 0.0) or 0.0)
    segments: list[dict] = []
    for seg in segments_gen:
        if cancel_check():
            raise InterruptedError("Transcription cancelled mid-stream")
        words = []
        if seg.words:
            for w in seg.words:
                words.append(
                    {
                        "word": w.word,
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                        "probability": round(float(getattr(w, "probability", 0.0) or 0.0), 3),
                    }
                )
        segments.append(
            {
                "id": int(seg.id),
                "start": round(float(seg.start), 3),
                "end": round(float(seg.end), 3),
                "text": seg.text.strip(),
                "words": words,
            }
        )
        if duration > 0:
            pct = 15.0 + min(80.0, (float(seg.end) / duration) * 80.0)
            progress_cb(pct, f"Transcribed {seg.end:.1f}s / {duration:.1f}s")

    return {
        "model": model_name,
        "device": device,
        "compute_type": compute_type,
        "language": getattr(info, "language", effective_lang or "unknown"),
        "language_probability": round(float(getattr(info, "language_probability", 0.0) or 0.0), 3),
        "duration": round(duration, 2),
        "segments": segments,
        "srt": build_srt(segments),
        "vtt": build_vtt(segments),
    }
