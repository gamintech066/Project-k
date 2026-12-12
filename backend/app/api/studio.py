"""Studio media upload/streaming, waveforms, presets, project persistence, transcription, and rendering."""

from __future__ import annotations

import json
import mimetypes
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app.config import EXPORTS_DIR, PROJECTS_DIR, TEMP_DIR, UPLOADS_DIR
from app.hardware.schemas import WhisperModelSize
from app.providers.router import resolve_provider
from app.services.rendering import (
    compute_target_dimensions,
    extract_waveform_peaks,
    probe_media,
)
from app.services.subtitles_ass import (
    CaptionPreset,
    CaptionStyle,
    build_ass,
    delete_caption_preset,
    list_caption_presets,
    resegment_words,
    save_caption_preset,
    shift_segments_for_trim,
)
from app.services.transcription import build_srt, build_vtt

router = APIRouter(prefix="/api", tags=["studio"])

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_filename(name: str) -> str:
    cleaned = _SAFE_FILENAME_RE.sub("_", Path(name).name).strip("._")
    return cleaned or "media.mp4"


def _resolve_upload(filename: str) -> Path:
    target = (UPLOADS_DIR / Path(filename).name).resolve()
    if not target.is_file() or target.parent != UPLOADS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Uploaded media file not found.")
    return target


class ProjectSaveRequest(BaseModel):
    id: str | None = None
    name: str
    media_filename: str | None = None
    media_info: dict | None = None
    segments: list[dict] = Field(default_factory=list)
    caption_style: CaptionStyle = Field(default_factory=CaptionStyle)
    trim_start: float | None = None
    trim_end: float | None = None
    aspect_ratio: str = "source"
    crop_x_ratio: float = 0.5


class TranscribeRequest(BaseModel):
    media_filename: str
    language: str | None = "auto"
    model_override: WhisperModelSize | None = None
    confirm_large_download: bool = False


class ResegmentRequest(BaseModel):
    segments: list[dict] = Field(default_factory=list)
    max_words: int = Field(default=7, ge=1, le=20)
    max_chars: int = Field(default=42, ge=10, le=100)
    pause_gap_sec: float = Field(default=0.6, ge=0.1, le=3.0)


class ExportTranscriptRequest(BaseModel):
    format: str = "srt"
    segments: list[dict] = Field(default_factory=list)
    caption_style: CaptionStyle = Field(default_factory=CaptionStyle)
    start_sec: float | None = None
    end_sec: float | None = None


class RenderRequest(BaseModel):
    media_filename: str
    output_name: str | None = None
    start_sec: float | None = None
    end_sec: float | None = None
    segments: list[dict] = Field(default_factory=list)
    burn_subtitles: bool = False
    caption_style: CaptionStyle = Field(default_factory=CaptionStyle)
    aspect_ratio: str = "source"
    crop_x_ratio: float = 0.5


@router.get("/media")
def list_uploaded_media(request: Request) -> list[dict]:
    hw = request.app.state.hardware_manager.get_hardware()
    items: list[dict] = []
    for f in sorted(UPLOADS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not f.is_file():
            continue
        info = {}
        if hw.ffmpeg.installed:
            try:
                info = probe_media(hw.ffmpeg.ffprobe_path, f)
            except Exception:
                info = {"probed": False}
        items.append(
            {
                "filename": f.name,
                "original_name": f.name.split("_", 1)[1] if "_" in f.name else f.name,
                "size_bytes": f.stat().st_size,
                "media_info": info,
            }
        )
    return items


@router.post("/media/upload")
async def upload_media(request: Request, file: UploadFile = File(...)) -> dict:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    hw = request.app.state.hardware_manager.get_hardware()
    if hw.workspace_volume and hw.workspace_volume.free_gb < 0.5:
        raise HTTPException(status_code=507, detail="Insufficient disk space for media upload.")

    safe_name = f"{uuid.uuid4().hex[:8]}_{_safe_filename(file.filename)}"
    dest = UPLOADS_DIR / safe_name
    with dest.open("wb") as out:
        while chunk := await file.read(1024 * 512):
            out.write(chunk)

    probe = {}
    if hw.ffmpeg.installed:
        try:
            probe = probe_media(hw.ffmpeg.ffprobe_path, dest)
        except Exception as exc:
            probe = {"probed": False, "error": str(exc)}
    else:
        probe = {"probed": False, "reason": "ffprobe not installed"}

    return {
        "filename": safe_name,
        "original_name": file.filename,
        "size_bytes": dest.stat().st_size,
        "media_info": probe,
    }


@router.get("/media/{filename}")
def stream_media(filename: str, request: Request):
    """Stream uploaded video/audio with HTTP 206 Byte-Range support for accurate seeking."""
    target = _resolve_upload(filename)
    file_size = target.stat().st_size
    media_type = mimetypes.guess_type(target.name)[0] or "video/mp4"
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(
            path=str(target),
            media_type=media_type,
            headers={"Accept-Ranges": "bytes"},
        )

    m = re.match(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not m:
        raise HTTPException(status_code=416, detail="Invalid Range header")

    start_str, end_str = m.groups()
    start = int(start_str) if start_str else 0
    end = int(end_str) if end_str else file_size - 1
    if start >= file_size or end < start:
        raise HTTPException(
            status_code=416,
            detail="Requested range not satisfiable",
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    end = min(end, file_size - 1)
    chunk_size = end - start + 1

    def _iter_range(chunk_len: int = 1024 * 256):
        with target.open("rb") as fh:
            fh.seek(start)
            remaining = chunk_size
            while remaining > 0:
                data = fh.read(min(chunk_len, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    return StreamingResponse(
        _iter_range(),
        status_code=206,
        media_type=media_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(chunk_size),
        },
    )


@router.get("/media/{filename}/waveform")
def get_media_waveform(filename: str, request: Request, bins: int = 240) -> dict:
    target = _resolve_upload(filename)
    hw = request.app.state.hardware_manager.get_hardware()
    return extract_waveform_peaks(hw.ffmpeg.ffmpeg_path, target, num_bins=max(32, min(bins, 600)))


@router.get("/presets", response_model=list[CaptionPreset])
def get_presets() -> list[CaptionPreset]:
    return list_caption_presets()


@router.post("/presets", response_model=CaptionPreset)
def create_or_update_preset(body: CaptionPreset) -> CaptionPreset:
    return save_caption_preset(body)


@router.delete("/presets/{preset_id}")
def remove_preset(preset_id: str) -> dict:
    deleted = delete_caption_preset(preset_id)
    if not deleted:
        raise HTTPException(status_code=400, detail="Built-in presets cannot be deleted or preset not found.")
    return {"deleted": True, "id": preset_id}


@router.get("/projects")
def list_projects() -> list[dict]:
    items: list[dict] = []
    for p in sorted(PROJECTS_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            items.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return items


@router.get("/projects/{project_id}")
def get_project(project_id: str) -> dict:
    target = (PROJECTS_DIR / f"{_safe_filename(project_id)}.json").resolve()
    if not target.is_file() or target.parent != PROJECTS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Project not found.")
    return json.loads(target.read_text(encoding="utf-8"))


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict:
    target = (PROJECTS_DIR / f"{_safe_filename(project_id)}.json").resolve()
    if not target.is_file() or target.parent != PROJECTS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Project not found.")
    target.unlink()
    return {"deleted": True, "id": project_id}


@router.post("/projects")
def save_project(body: ProjectSaveRequest) -> dict:
    pid = _safe_filename(body.id) if body.id else uuid.uuid4().hex[:10]
    payload = {
        "id": pid,
        "name": body.name,
        "media_filename": body.media_filename,
        "media_info": body.media_info,
        "segments": body.segments,
        "caption_style": body.caption_style.model_dump(mode="json"),
        "trim_start": body.trim_start,
        "trim_end": body.trim_end,
        "aspect_ratio": body.aspect_ratio,
        "crop_x_ratio": body.crop_x_ratio,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    target = PROJECTS_DIR / f"{pid}.json"
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


@router.post("/transcript/resegment")
def resegment_transcript(body: ResegmentRequest) -> dict:
    all_words: list[dict] = []
    for seg in body.segments:
        words = seg.get("words") or []
        if words:
            all_words.extend(words)
        elif seg.get("text"):
            all_words.append(
                {
                    "word": str(seg["text"]).strip(),
                    "start": float(seg.get("start") or 0.0),
                    "end": float(seg.get("end") or 0.0),
                    "probability": 1.0,
                }
            )
    new_segments = resegment_words(
        all_words,
        max_words=body.max_words,
        max_chars=body.max_chars,
        pause_gap_sec=body.pause_gap_sec,
    )
    return {"segments": new_segments}


@router.post("/transcript/export")
def export_transcript(body: ExportTranscriptRequest) -> Response:
    fmt = body.format.lower().strip()
    segs = shift_segments_for_trim(body.segments, start_sec=body.start_sec, end_sec=body.end_sec)
    if fmt == "srt":
        content = build_srt(segs)
        media_type = "application/x-subrip"
    elif fmt == "vtt":
        content = build_vtt(segs)
        media_type = "text/vtt"
    elif fmt == "ass":
        content = build_ass(segs, body.caption_style)
        media_type = "text/plain"
    else:
        raise HTTPException(status_code=400, detail="Unsupported subtitle format (use srt, vtt, or ass).")
    return Response(content=content, media_type=media_type)


@router.post("/transcribe")
def start_transcription(request: Request, body: TranscribeRequest) -> dict:
    media_path = _resolve_upload(body.media_filename)

    hw_mgr = request.app.state.hardware_manager
    prefs = hw_mgr.get_preferences()
    if body.model_override is not None:
        prefs.model_override = body.model_override
    if body.confirm_large_download and prefs.model_override:
        if prefs.model_override.value not in prefs.confirmed_large_downloads:
            prefs.confirmed_large_downloads.append(prefs.model_override.value)

    hw = hw_mgr.get_hardware()
    rec = hw_mgr.compute_recommendation(hardware=hw, preferences=prefs)
    if rec.transcription.requires_download_confirmation and not body.confirm_large_download:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Model '{rec.transcription.model.value}' (~{rec.transcription.estimated_download_mb} MB) "
                "is not cached locally and requires explicit download confirmation."
            ),
        )

    provider, notes = resolve_provider(hw_mgr, task_kind="transcription")
    job_mgr = request.app.state.job_manager

    def _run(register_proc, cancel_check, progress_cb, _register_temp):
        res = provider.transcribe(
            media_path=media_path,
            model_rec=rec.transcription,
            threads=rec.cpu_threads,
            language=body.language,
            cancel_check=cancel_check,
            progress_cb=progress_cb,
        )
        res["media_filename"] = body.media_filename
        res["provider_notes"] = notes
        return res

    job = job_mgr.submit(
        kind="transcription",
        title=f"Transcribe {media_path.name} ({rec.transcription.model.value})",
        estimated_ram_mb=rec.transcription.estimated_ram_mb,
        source_path=str(media_path),
        fn=_run,
    )
    return {"job": job.model_dump(mode="json"), "provider_notes": notes}


@router.post("/render")
def start_render(request: Request, body: RenderRequest) -> dict:
    media_path = _resolve_upload(body.media_filename)

    hw_mgr = request.app.state.hardware_manager
    hw = hw_mgr.get_hardware()
    if not hw.ffmpeg.installed or not hw.ffmpeg.ffmpeg_path:
        raise HTTPException(
            status_code=400,
            detail="FFmpeg is not installed on this machine; rendering is unavailable.",
        )

    rec = hw_mgr.compute_recommendation(hardware=hw)
    provider, notes = resolve_provider(hw_mgr, task_kind="rendering")
    out_stem = _safe_filename(body.output_name or f"{media_path.stem}_export_{uuid.uuid4().hex[:6]}")
    if not out_stem.lower().endswith(".mp4"):
        out_stem += ".mp4"
    output_path = EXPORTS_DIR / out_stem
    ffmpeg_path = hw.ffmpeg.ffmpeg_path

    # Probe source resolution so ASS PlayRes matches exact exported pixel dimensions
    src_w, src_h = 1920, 1080
    try:
        p = probe_media(hw.ffmpeg.ffprobe_path, media_path)
        if p.get("width") and p.get("height"):
            src_w, src_h = int(p["width"]), int(p["height"])
    except Exception:
        pass
    play_w, play_h = compute_target_dimensions(
        src_w, src_h, body.aspect_ratio, rec.encoding.max_width, rec.encoding.max_height
    )

    def _run(register_proc, cancel_check, progress_cb, register_temp):
        sub_path: Path | None = None
        if body.burn_subtitles and body.segments:
            shifted_segs = shift_segments_for_trim(
                body.segments, start_sec=body.start_sec, end_sec=body.end_sec
            )
            if shifted_segs:
                sub_path = TEMP_DIR / f"subs_{uuid.uuid4().hex[:8]}.ass"
                sub_path.write_text(
                    build_ass(
                        shifted_segs,
                        body.caption_style,
                        play_res_x=play_w,
                        play_res_y=play_h,
                    ),
                    encoding="utf-8",
                )
                register_temp(sub_path)

        res = provider.render_video(
            input_path=media_path,
            output_path=output_path,
            encoding=rec.encoding,
            ffmpeg_path=ffmpeg_path,
            start_sec=body.start_sec,
            end_sec=body.end_sec,
            subtitle_path=sub_path,
            aspect_ratio=body.aspect_ratio,
            crop_x_ratio=body.crop_x_ratio,
            register_process=register_proc,
            cancel_check=cancel_check,
            progress_cb=progress_cb,
        )
        res["download_url"] = f"/api/exports/{output_path.name}"
        res["provider_notes"] = notes
        return res

    est_render_ram = 550 if rec.encoding.max_height >= 2160 else 260
    job = request.app.state.job_manager.submit(
        kind="render",
        title=f"Render {out_stem} ({rec.encoding.encoder}, {body.aspect_ratio})",
        estimated_ram_mb=est_render_ram,
        source_path=str(media_path),
        fn=_run,
    )
    return {"job": job.model_dump(mode="json"), "provider_notes": notes}


@router.get("/jobs")
def list_jobs(request: Request) -> list[dict]:
    return [j.model_dump(mode="json") for j in request.app.state.job_manager.list_jobs()]


@router.get("/jobs/{job_id}")
def get_job(request: Request, job_id: str) -> dict:
    job = request.app.state.job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job.model_dump(mode="json")


@router.post("/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str) -> dict:
    job = request.app.state.job_manager.cancel_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job.model_dump(mode="json")


@router.get("/exports/{filename}")
def download_export(filename: str) -> FileResponse:
    target = (EXPORTS_DIR / Path(filename).name).resolve()
    if not target.is_file() or target.parent != EXPORTS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Export file not found.")
    return FileResponse(path=str(target), filename=target.name, media_type="video/mp4")
