"""Caption styling schema, preset persistence, word re-segmentation, and ASS/SRT/VTT generation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.config import PRESETS_DIR


class CaptionStyle(BaseModel):
    font_family: str = "Arial"
    font_weight: int = Field(default=700, ge=400, le=900)
    font_size: int = Field(default=54, ge=18, le=120)
    italic: bool = False
    text_transform: Literal["none", "uppercase", "titlecase"] = "none"
    letter_spacing: float = Field(default=0.0, ge=-1.0, le=8.0)
    text_color: str = "#FFFFFF"
    highlight_color: str = "#F5B942"
    active_word_bg_color: str | None = None
    background_color: str = "#0B0C0E"
    background_opacity: float = Field(default=0.72, ge=0.0, le=1.0)
    outline_color: str = "#000000"
    outline_width: float = Field(default=2.5, ge=0.0, le=8.0)
    shadow_depth: float = Field(default=1.5, ge=0.0, le=6.0)
    position: Literal["top", "middle", "bottom"] = "bottom"
    alignment: Literal["left", "center", "right"] = "center"
    margin_v: int = Field(default=84, ge=10, le=400)
    animation: Literal[
        "none", "fade", "pop", "karaoke_highlight", "word_by_word", "slide_up"
    ] = "karaoke_highlight"


class CaptionPreset(BaseModel):
    id: str
    name: str
    built_in: bool = False
    style: CaptionStyle


DEFAULT_PRESETS: list[CaptionPreset] = [
    CaptionPreset(
        id="minimal-editorial",
        name="Minimal Editorial",
        built_in=True,
        style=CaptionStyle(
            font_family="Arial",
            font_weight=600,
            font_size=48,
            text_color="#F5F5F7",
            highlight_color="#F5B942",
            background_color="#0B0C0E",
            background_opacity=0.0,
            outline_color="#000000",
            outline_width=2.5,
            shadow_depth=2.0,
            position="bottom",
            alignment="center",
            margin_v=76,
            animation="fade",
        ),
    ),
    CaptionPreset(
        id="creator-highlight",
        name="Creator Word Highlight",
        built_in=True,
        style=CaptionStyle(
            font_family="Arial",
            font_weight=800,
            font_size=56,
            text_color="#FFFFFF",
            highlight_color="#F5B942",
            background_color="#0B0C0E",
            background_opacity=0.68,
            outline_color="#000000",
            outline_width=2.5,
            shadow_depth=1.5,
            position="bottom",
            alignment="center",
            margin_v=92,
            animation="karaoke_highlight",
        ),
    ),
    CaptionPreset(
        id="hormozi-punch",
        name="Punchy Bold (CAPS)",
        built_in=True,
        style=CaptionStyle(
            font_family="Impact",
            font_weight=800,
            font_size=68,
            text_transform="uppercase",
            letter_spacing=1.5,
            text_color="#FFFFFF",
            highlight_color="#FACC15",
            background_color="#000000",
            background_opacity=0.0,
            outline_color="#000000",
            outline_width=5.0,
            shadow_depth=3.5,
            position="bottom",
            alignment="center",
            margin_v=110,
            animation="karaoke_highlight",
        ),
    ),
    CaptionPreset(
        id="kinetic-word-by-word",
        name="Kinetic Word-by-Word",
        built_in=True,
        style=CaptionStyle(
            font_family="Impact",
            font_weight=800,
            font_size=76,
            text_transform="uppercase",
            letter_spacing=2.0,
            text_color="#FACC15",
            highlight_color="#34D399",
            background_color="#0B0C0E",
            background_opacity=0.0,
            outline_color="#000000",
            outline_width=5.5,
            shadow_depth=4.0,
            position="middle",
            alignment="center",
            margin_v=80,
            animation="word_by_word",
        ),
    ),
    CaptionPreset(
        id="podcast-box",
        name="Podcast Frosted Pill",
        built_in=True,
        style=CaptionStyle(
            font_family="Segoe UI",
            font_weight=700,
            font_size=46,
            text_color="#F8FAFC",
            highlight_color="#38BDF8",
            active_word_bg_color="#1E293B",
            background_color="#0F131A",
            background_opacity=0.84,
            outline_color="#000000",
            outline_width=0.0,
            shadow_depth=0.5,
            position="bottom",
            alignment="center",
            margin_v=68,
            animation="karaoke_highlight",
        ),
    ),
    CaptionPreset(
        id="warm-serif-cinema",
        name="Warm Serif Cinema",
        built_in=True,
        style=CaptionStyle(
            font_family="Georgia",
            font_weight=600,
            font_size=50,
            italic=True,
            letter_spacing=1.0,
            text_color="#FDE68A",
            highlight_color="#FFFFFF",
            background_color="#0B0C0E",
            background_opacity=0.0,
            outline_color="#000000",
            outline_width=2.0,
            shadow_depth=3.0,
            position="bottom",
            alignment="center",
            margin_v=72,
            animation="slide_up",
        ),
    ),
    CaptionPreset(
        id="neon-cyber-glow",
        name="Neon Cyber Contrast",
        built_in=True,
        style=CaptionStyle(
            font_family="Arial",
            font_weight=800,
            font_size=58,
            italic=True,
            text_transform="uppercase",
            letter_spacing=1.5,
            text_color="#67E8F9",
            highlight_color="#F472B6",
            background_color="#090D16",
            background_opacity=0.45,
            outline_color="#0B132B",
            outline_width=4.0,
            shadow_depth=3.0,
            position="bottom",
            alignment="center",
            margin_v=90,
            animation="pop",
        ),
    ),
    CaptionPreset(
        id="clean-mono-tech",
        name="Clean Mono Terminal",
        built_in=True,
        style=CaptionStyle(
            font_family="Courier New",
            font_weight=700,
            font_size=42,
            letter_spacing=0.5,
            text_color="#E2E8F0",
            highlight_color="#4ADE80",
            background_color="#0A0E12",
            background_opacity=0.88,
            outline_color="#000000",
            outline_width=1.0,
            shadow_depth=1.0,
            position="bottom",
            alignment="left",
            margin_v=64,
            animation="karaoke_highlight",
        ),
    ),
]


def list_caption_presets() -> list[CaptionPreset]:
    presets: dict[str, CaptionPreset] = {p.id: p for p in DEFAULT_PRESETS}
    for path in sorted(PRESETS_DIR.glob("*.json")):
        try:
            item = CaptionPreset.model_validate_json(path.read_text(encoding="utf-8"))
            presets[item.id] = item
        except Exception:
            continue
    return list(presets.values())


def save_caption_preset(preset: CaptionPreset) -> CaptionPreset:
    clean_id = "".join(c for c in preset.id.lower() if c.isalnum() or c in ("-", "_")) or "custom-preset"
    saved = preset.model_copy(update={"id": clean_id, "built_in": False})
    (PRESETS_DIR / f"{clean_id}.json").write_text(saved.model_dump_json(indent=2), encoding="utf-8")
    return saved


def delete_caption_preset(preset_id: str) -> bool:
    if any(p.id == preset_id for p in DEFAULT_PRESETS):
        return False
    target = PRESETS_DIR / f"{preset_id}.json"
    if target.is_file():
        target.unlink()
        return True
    return False


def _apply_text_transform(text: str, transform: str) -> str:
    if transform == "uppercase":
        return text.upper()
    if transform == "titlecase":
        return text.title()
    return text


def resegment_words(
    words: list[dict],
    max_words: int = 7,
    max_chars: int = 42,
    pause_gap_sec: float = 0.6,
    speaker: str | None = None,
) -> list[dict]:
    """Group word-level timestamps cleanly into caption segments without altering word timings."""
    if not words:
        return []

    segments: list[dict] = []
    bucket: list[dict] = []
    char_count = 0

    for w in words:
        w_text = str(w.get("word") or "").strip()
        if not w_text:
            continue
        w_start = float(w.get("start") or 0.0)
        w_end = max(w_start, float(w.get("end") or w_start))
        normalized = {
            "word": w_text,
            "start": round(w_start, 3),
            "end": round(w_end, 3),
            "probability": round(float(w.get("probability") or 1.0), 3),
        }
        if bucket:
            prev_end = float(bucket[-1]["end"])
            gap = w_start - prev_end
            next_chars = char_count + 1 + len(w_text)
            if len(bucket) >= max_words or next_chars > max_chars or gap >= pause_gap_sec:
                segments.append(
                    {
                        "id": len(segments),
                        "start": bucket[0]["start"],
                        "end": bucket[-1]["end"],
                        "text": " ".join(item["word"] for item in bucket),
                        "speaker": speaker,
                        "words": bucket,
                    }
                )
                bucket = []
                char_count = 0

        bucket.append(normalized)
        char_count += len(w_text) + (1 if len(bucket) > 1 else 0)

    if bucket:
        segments.append(
            {
                "id": len(segments),
                "start": bucket[0]["start"],
                "end": bucket[-1]["end"],
                "text": " ".join(item["word"] for item in bucket),
                "speaker": speaker,
                "words": bucket,
            }
        )
    return segments


def shift_segments_for_trim(
    segments: list[dict],
    start_sec: float | None = None,
    end_sec: float | None = None,
) -> list[dict]:
    """Shift and clip caption segments & word timestamps relative to trimmed clip start."""
    offset = max(0.0, float(start_sec or 0.0))
    clip_end = float(end_sec) if (end_sec is not None and end_sec > offset) else None
    shifted: list[dict] = []

    for seg in segments:
        s0 = float(seg.get("start") or 0.0)
        s1 = float(seg.get("end") or s0)
        if s1 <= offset:
            continue
        if clip_end is not None and s0 >= clip_end:
            continue

        new_start = max(0.0, s0 - offset)
        new_end = (min(s1, clip_end) if clip_end is not None else s1) - offset
        if new_end <= new_start:
            continue

        new_words: list[dict] = []
        for w in seg.get("words") or []:
            ws = float(w.get("start") or s0)
            we = float(w.get("end") or ws)
            if we <= offset:
                continue
            if clip_end is not None and ws >= clip_end:
                continue
            w_adj_s = max(new_start, ws - offset)
            w_adj_e = max(w_adj_s, (min(we, clip_end) if clip_end is not None else we) - offset)
            new_words.append(
                {
                    "word": str(w.get("word") or "").strip(),
                    "start": round(w_adj_s, 3),
                    "end": round(w_adj_e, 3),
                    "probability": float(w.get("probability") or 1.0),
                }
            )

        text = str(seg.get("text") or "").strip()
        if not text and new_words:
            text = " ".join(w["word"] for w in new_words)

        if text:
            shifted.append(
                {
                    "id": len(shifted),
                    "start": round(new_start, 3),
                    "end": round(new_end, 3),
                    "text": text,
                    "speaker": seg.get("speaker"),
                    "words": new_words,
                }
            )

    return shifted


def _hex_to_ass_color(hex_color: str, opacity: float = 1.0) -> str:
    """Convert #RRGGBB + opacity (0..1) into ASS &HAABBGGRR (00=opaque, FF=transparent)."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        cleaned = "FFFFFF"
    try:
        r = int(cleaned[0:2], 16)
        g = int(cleaned[2:4], 16)
        b = int(cleaned[4:6], 16)
    except ValueError:
        r, g, b = 255, 255, 255
    alpha = max(0, min(255, int(round((1.0 - max(0.0, min(1.0, opacity))) * 255))))
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def _format_ass_time(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs, 360000)
    mins, rem = divmod(rem, 6000)
    secs, csec = divmod(rem, 100)
    return f"{hrs:d}:{mins:02d}:{secs:02d}.{csec:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def _ass_alignment_num(position: str, alignment: str) -> int:
    col = {"left": 1, "center": 2, "right": 3}.get(alignment, 2)
    row_offset = {"bottom": 0, "middle": 3, "top": 6}.get(position, 0)
    return col + row_offset


def build_ass(
    segments: list[dict],
    style: CaptionStyle,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> str:
    """Generate an ASS subtitle script with typography, transforms, colours, and animations."""
    scale_factor = play_res_y / 1080.0
    font_size = max(16, int(round(style.font_size * scale_factor)))
    margin_v = max(12, int(round(style.margin_v * scale_factor)))
    outline = round(style.outline_width * scale_factor, 2)
    shadow = round(style.shadow_depth * scale_factor, 2)
    spacing = round(style.letter_spacing * scale_factor, 2)
    bold_flag = -1 if style.font_weight >= 600 else 0
    italic_flag = -1 if style.italic else 0
    border_style = 3 if style.background_opacity > 0.05 else 1

    primary_c = _hex_to_ass_color(
        style.highlight_color if style.animation == "karaoke_highlight" else style.text_color,
        1.0,
    )
    secondary_c = _hex_to_ass_color(style.text_color, 1.0)
    outline_c = _hex_to_ass_color(style.outline_color, 1.0)
    back_c = _hex_to_ass_color(style.background_color, style.background_opacity)
    align_num = _ass_alignment_num(style.position, style.alignment)

    header = "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {play_res_x}",
            f"PlayResY: {play_res_y}",
            "ScaledBorderAndShadow: yes",
            "WrapStyle: 1",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            (
                f"Style: Default,{style.font_family},{font_size},{primary_c},{secondary_c},"
                f"{outline_c},{back_c},{bold_flag},{italic_flag},0,0,100,100,{spacing},0,{border_style},"
                f"{outline if border_style == 1 else max(outline, 6.0)},{shadow},{align_num},48,48,{margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    for seg in segments:
        s0 = float(seg.get("start") or 0.0)
        s1 = max(s0 + 0.05, float(seg.get("end") or s0 + 0.5))
        words = seg.get("words") or []
        speaker = str(seg.get("speaker") or "").strip()

        if style.animation == "word_by_word" and words:
            for w in words:
                ws = float(w.get("start") or s0)
                we = max(ws + 0.06, float(w.get("end") or ws + 0.15))
                word_raw = _apply_text_transform(str(w.get("word") or "").strip(), style.text_transform)
                word_txt = _escape_ass_text(word_raw)
                if not word_txt:
                    continue
                pop_tag = r"{\fscx92\fscy92\t(0,80,\fscx106\fscy106)\t(80,150,\fscx100\fscy100)}"
                events.append(
                    f"Dialogue: 0,{_format_ass_time(ws)},{_format_ass_time(we)},Default,{speaker},0,0,0,,{pop_tag}{word_txt}"
                )
            continue

        prefix = ""
        if style.animation == "fade":
            prefix = r"{\fad(120,120)}"
        elif style.animation == "pop":
            prefix = r"{\t(0,90,\fscx108\fscy108)\t(90,180,\fscx100\fscy100)}"
        elif style.animation == "slide_up":
            x_pos = play_res_x // 2
            y_end = (
                margin_v + font_size // 2
                if style.position == "top"
                else play_res_y // 2
                if style.position == "middle"
                else play_res_y - margin_v
            )
            y_start = y_end + max(14, int(round(24 * scale_factor)))
            prefix = rf"{{\fad(110,80)\move({x_pos},{y_start},{x_pos},{y_end},0,180)}}"

        if style.animation == "karaoke_highlight" and words:
            parts: list[str] = []
            cursor = s0
            for w in words:
                ws = max(cursor, float(w.get("start") or cursor))
                we = max(ws + 0.04, float(w.get("end") or ws + 0.1))
                gap_cs = max(0, int(round((ws - cursor) * 100)))
                dur_cs = max(4, int(round((we - ws) * 100)))
                raw_w = _apply_text_transform(str(w.get("word") or "").strip(), style.text_transform)
                word_txt = _escape_ass_text(raw_w)
                if not word_txt:
                    continue
                if gap_cs > 0:
                    parts.append(rf"{{\k{gap_cs}}}")
                parts.append(rf"{{\kf{dur_cs}}}{word_txt} ")
                cursor = we
            body = "".join(parts).rstrip()
            if not body:
                body = _escape_ass_text(
                    _apply_text_transform(str(seg.get("text") or "").strip(), style.text_transform)
                )
        else:
            body = _escape_ass_text(
                _apply_text_transform(str(seg.get("text") or "").strip(), style.text_transform)
            )

        if not body:
            continue

        events.append(
            f"Dialogue: 0,{_format_ass_time(s0)},{_format_ass_time(s1)},Default,{speaker},0,0,0,,{prefix}{body}"
        )

    return header + "\n" + "\n".join(events) + "\n"
