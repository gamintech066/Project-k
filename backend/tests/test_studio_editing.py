"""Tests for Range streaming, FFmpeg waveforms, word re-segmentation, ASS burn-in, and presets."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import UPLOADS_DIR, discover_ffmpeg_binaries
from app.hardware.encoder_advisor import recommend_encoding_settings
from app.hardware.inspector import inspect_hardware
from app.hardware.schemas import SystemPreferences
from app.main import create_app
from app.services.rendering import extract_waveform_peaks, probe_media, run_ffmpeg_render
from app.services.subtitles_ass import (
    CaptionStyle,
    build_ass,
    resegment_words,
    shift_segments_for_trim,
)


def test_word_resegment_shift_and_ass_generation() -> None:
    words = [
        {"word": "Hello", "start": 5.0, "end": 5.3, "probability": 0.99},
        {"word": "world", "start": 5.35, "end": 5.7, "probability": 0.98},
        {"word": "from", "start": 6.5, "end": 6.7, "probability": 0.97},
        {"word": "Project", "start": 6.75, "end": 7.1, "probability": 0.99},
        {"word": "K", "start": 7.12, "end": 7.4, "probability": 0.99},
    ]
    segs = resegment_words(words, max_words=4, max_chars=40, pause_gap_sec=0.5)
    assert len(segs) == 2
    assert segs[0]["text"] == "Hello world"
    assert segs[1]["text"] == "from Project K"

    shifted = shift_segments_for_trim(segs, start_sec=5.0, end_sec=7.2)
    assert len(shifted) == 2
    assert shifted[0]["start"] == 0.0
    assert shifted[0]["words"][0]["start"] == 0.0
    assert shifted[1]["end"] == 2.2

    style = CaptionStyle(
        font_family="Arial",
        font_size=60,
        text_color="#FFFFFF",
        highlight_color="#E5A93C",
        animation="karaoke_highlight",
    )
    ass_text = build_ass(shifted, style, play_res_x=1080, play_res_y=1920)
    assert "PlayResX: 1080" in ass_text
    assert "PlayResY: 1920" in ass_text
    assert r"\kf" in ass_text
    assert "Dialogue: 0,0:00:00.00,0:00:00.70" in ass_text

    # Test word_by_word + uppercase + italic + spacing + slide_up variations
    wbw_style = CaptionStyle(
        text_transform="uppercase",
        italic=True,
        letter_spacing=2.0,
        shadow_depth=3.0,
        animation="word_by_word",
    )
    wbw_ass = build_ass(shifted, wbw_style, play_res_x=1080, play_res_y=1920)
    assert "HELLO" in wbw_ass
    assert "PROJECT" in wbw_ass
    assert wbw_ass.count("Dialogue:") == 5

    slide_ass = build_ass(shifted, CaptionStyle(animation="slide_up"), play_res_x=1920, play_res_y=1080)
    assert r"\move(" in slide_ass


def test_real_waveform_and_ass_vertical_burnin_render(tmp_path: Path) -> None:
    ffmpeg_path, ffprobe_path = discover_ffmpeg_binaries()
    assert ffmpeg_path is not None

    src = tmp_path / "src_landscape.mp4"
    subprocess.run(
        [
            ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:rate=24:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            str(src),
        ],
        check=True,
        timeout=25,
    )

    wf = extract_waveform_peaks(ffmpeg_path, src, num_bins=40)
    assert wf["available"] is True
    assert len(wf["peaks"]) == 40
    assert max(wf["peaks"]) > 0.1

    ass_path = tmp_path / "styled.ass"
    segs = [
        {
            "id": 0,
            "start": 0.0,
            "end": 1.4,
            "text": "Project K Studio",
            "words": [
                {"word": "Project", "start": 0.0, "end": 0.5},
                {"word": "K", "start": 0.5, "end": 0.9},
                {"word": "Studio", "start": 0.9, "end": 1.4},
            ],
        }
    ]
    ass_path.write_text(
        build_ass(segs, CaptionStyle(), play_res_x=608, play_res_y=1080),
        encoding="utf-8",
    )

    hw = inspect_hardware()
    enc = recommend_encoding_settings(hw, SystemPreferences())
    out = tmp_path / "vertical_burned.mp4"
    res = run_ffmpeg_render(
        ffmpeg_path=ffmpeg_path,
        input_path=src,
        output_path=out,
        encoding=enc,
        start_sec=0.3,
        end_sec=1.8,
        subtitle_path=ass_path,
        aspect_ratio="9:16",
        crop_x_ratio=0.5,
    )
    assert out.is_file() and out.stat().st_size > 2000
    assert res["aspect_ratio"] == "9:16"
    info = probe_media(ffprobe_path, out)
    assert info["probed"] is True
    assert info["height"] > info["width"]
    assert info["has_audio"] is True


def test_studio_api_range_presets_and_projects() -> None:
    app = create_app()
    sample = UPLOADS_DIR / "test_range_sample.bin"
    sample.write_bytes(b"0123456789" * 200)
    try:
        with TestClient(app) as client:
            r_full = client.get("/api/media/test_range_sample.bin")
            assert r_full.status_code == 200
            assert r_full.headers.get("accept-ranges") == "bytes"

            r_part = client.get(
                "/api/media/test_range_sample.bin",
                headers={"Range": "bytes=0-99"},
            )
            assert r_part.status_code == 206
            assert r_part.headers.get("content-range") == "bytes 0-99/2000"
            assert len(r_part.content) == 100

            presets = client.get("/api/presets")
            assert presets.status_code == 200
            assert len(presets.json()) >= 8

            created = client.post(
                "/api/presets",
                json={
                    "id": "unit-test-preset",
                    "name": "Unit Test Preset",
                    "built_in": False,
                    "style": CaptionStyle().model_dump(),
                },
            )
            assert created.status_code == 200
            assert client.delete("/api/presets/unit-test-preset").status_code == 200
    finally:
        sample.unlink(missing_ok=True)
