"use client";

import { useEffect, useMemo, useRef } from "react";
import { Pause, Play, SkipBack, SkipForward, Volume2, VolumeX } from "lucide-react";
import { api } from "@/lib/api";
import type {
  AspectRatioOption,
  CaptionStyle,
  MediaAsset,
  TranscriptSegment,
} from "@/lib/types";

interface VideoCanvasProps {
  media: MediaAsset | null;
  currentTime: number;
  duration: number;
  isPlaying: boolean;
  muted: boolean;
  aspectRatio: AspectRatioOption;
  cropXRatio: number;
  trimStart: number;
  trimEnd: number;
  segments: TranscriptSegment[];
  captionStyle: CaptionStyle;
  showCaptions: boolean;
  videoRef: React.RefObject<HTMLVideoElement | null>;
  onTimeUpdate: (sec: number) => void;
  onDurationLoaded: (sec: number) => void;
  onPlayingChange: (playing: boolean) => void;
  onTogglePlay: () => void;
  onSeek: (sec: number) => void;
  onToggleMute: () => void;
}

function formatTimecode(sec: number): string {
  const safe = Math.max(0, sec);
  const mins = Math.floor(safe / 60);
  const secs = Math.floor(safe % 60);
  const ms = Math.floor((safe % 1) * 100);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}.${String(ms).padStart(2, "0")}`;
}

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return `rgba(11,12,14,${alpha})`;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function applyTransform(text: string, transform?: string): string {
  if (transform === "uppercase") return text.toUpperCase();
  if (transform === "titlecase") {
    return text.replace(/\b\w/g, (c) => c.toUpperCase());
  }
  return text;
}

export function VideoCanvas({
  media,
  currentTime,
  duration,
  isPlaying,
  muted,
  aspectRatio,
  cropXRatio,
  trimStart,
  trimEnd,
  segments,
  captionStyle,
  showCaptions,
  videoRef,
  onTimeUpdate,
  onDurationLoaded,
  onPlayingChange,
  onTogglePlay,
  onSeek,
  onToggleMute,
}: VideoCanvasProps) {
  const stageRef = useRef<HTMLDivElement | null>(null);

  const activeSegment = useMemo(
    () =>
      segments.find((seg) => currentTime >= seg.start && currentTime <= seg.end) ?? null,
    [segments, currentTime]
  );

  const activeWordOnly = useMemo(() => {
    if (!activeSegment || captionStyle.animation !== "word_by_word") return null;
    return (
      activeSegment.words?.find(
        (w) => currentTime >= w.start && currentTime <= w.end
      ) ??
      activeSegment.words?.[0] ??
      null
    );
  }, [activeSegment, captionStyle.animation, currentTime]);

  useEffect(() => {
    const vid = videoRef.current;
    if (!vid) return;
    if (isPlaying && trimEnd > trimStart && currentTime >= trimEnd) {
      vid.pause();
      vid.currentTime = trimStart;
      onPlayingChange(false);
    }
  }, [currentTime, isPlaying, trimStart, trimEnd, videoRef, onPlayingChange]);

  const isPortraitBox =
    aspectRatio === "9:16" || aspectRatio === "4:5" || aspectRatio === "1:1";

  const aspectBoxStyle = useMemo((): React.CSSProperties => {
    const srcW = media?.media_info?.width || 16;
    const srcH = media?.media_info?.height || 9;
    if (aspectRatio === "9:16") return { aspectRatio: "9 / 16", height: "100%", maxWidth: "100%" };
    if (aspectRatio === "1:1") return { aspectRatio: "1 / 1", height: "100%", maxWidth: "100%" };
    if (aspectRatio === "4:5") return { aspectRatio: "4 / 5", height: "100%", maxWidth: "100%" };
    if (aspectRatio === "16:9") return { aspectRatio: "16 / 9", width: "100%", maxHeight: "100%" };
    return {
      aspectRatio: `${srcW} / ${srcH}`,
      width: srcW >= srcH ? "100%" : "auto",
      height: srcH > srcW ? "100%" : "auto",
      maxWidth: "100%",
      maxHeight: "100%",
    };
  }, [aspectRatio, media]);

  const positionClass =
    captionStyle.position === "top"
      ? "top-4"
      : captionStyle.position === "middle"
      ? "top-1/2 -translate-y-1/2"
      : "bottom-5";

  const alignClass =
    captionStyle.alignment === "left"
      ? "text-left items-start"
      : captionStyle.alignment === "right"
      ? "text-right items-end"
      : "text-center items-center";

  const previewFontPx = Math.max(13, Math.round(captionStyle.font_size * 0.36));
  const outlinePx = Math.max(0, Math.round(captionStyle.outline_width * 0.6));
  const shadowPx = Math.max(0, Math.round((captionStyle.shadow_depth ?? 1.5) * 1.2));
  const textShadowParts: string[] = [];
  if (outlinePx > 0) {
    textShadowParts.push(
      `0 0 ${outlinePx + 1}px ${captionStyle.outline_color}`,
      `${outlinePx}px ${outlinePx}px 0 ${captionStyle.outline_color}`,
      `-${outlinePx}px -${outlinePx}px 0 ${captionStyle.outline_color}`
    );
  }
  if (shadowPx > 0) {
    textShadowParts.push(`0 ${shadowPx}px ${shadowPx * 2}px rgba(0,0,0,0.85)`);
  }
  const textShadow = textShadowParts.length ? textShadowParts.join(", ") : "none";

  return (
    <div className="flex flex-col h-full liquid-glass rounded-2xl overflow-hidden select-none">
      {/* Viewport Stage */}
      <div
        ref={stageRef}
        className="flex-1 min-h-0 flex items-center justify-center p-3 overflow-hidden bg-black/35 relative"
      >
        {!media ? (
          <div className="text-center space-y-2 max-w-sm">
            <div className="text-sm font-medium text-[#e7e9ee]">No media loaded on canvas</div>
            <p className="text-xs text-[#6e7482]">
              Upload a video or pick an existing clip from the studio bar to preview footage, inspect waveforms, and design captions.
            </p>
          </div>
        ) : (
          <div
            style={aspectBoxStyle}
            className={`relative bg-black rounded-xl border border-white/[0.12] overflow-hidden flex items-center justify-center shadow-[0_16px_48px_rgba(0,0,0,0.65)] ${
              isPortraitBox ? "h-full" : ""
            }`}
          >
            <video
              ref={videoRef}
              src={api.getMediaUrl(media.filename)}
              muted={muted}
              playsInline
              preload="metadata"
              onClick={onTogglePlay}
              onTimeUpdate={(e) => onTimeUpdate(e.currentTarget.currentTime)}
              onLoadedMetadata={(e) => {
                const dur = e.currentTarget.duration;
                if (Number.isFinite(dur) && dur > 0) onDurationLoaded(dur);
              }}
              onPlay={() => onPlayingChange(true)}
              onPause={() => onPlayingChange(false)}
              style={{
                objectFit: aspectRatio === "source" ? "contain" : "cover",
                objectPosition: `${cropXRatio * 100}% 50%`,
              }}
              className="w-full h-full cursor-pointer"
            />

            {/* Synchronized Live Caption Overlay */}
            {showCaptions && activeSegment ? (
              <div
                className={`pointer-events-none absolute inset-x-4 flex flex-col ${positionClass} ${alignClass}`}
              >
                <div
                  style={{
                    fontFamily: captionStyle.font_family,
                    fontWeight: captionStyle.font_weight,
                    fontStyle: captionStyle.italic ? "italic" : "normal",
                    letterSpacing: `${captionStyle.letter_spacing ?? 0}px`,
                    fontSize: `${previewFontPx}px`,
                    lineHeight: 1.24,
                    backgroundColor:
                      captionStyle.background_opacity > 0.02
                        ? hexToRgba(
                            captionStyle.background_color,
                            captionStyle.background_opacity
                          )
                        : "transparent",
                    textShadow,
                  }}
                  className="px-3.5 py-1.5 rounded-xl max-w-[92%] backdrop-blur-sm transition-transform duration-150"
                >
                  {captionStyle.animation === "word_by_word" && activeWordOnly ? (
                    <span
                      style={{ color: captionStyle.text_color }}
                      className="inline-block scale-105 transition-transform"
                    >
                      {applyTransform(
                        activeWordOnly.word.trim(),
                        captionStyle.text_transform
                      )}
                    </span>
                  ) : activeSegment.words && activeSegment.words.length > 0 ? (
                    <span className="inline-flex flex-wrap gap-x-1.5 justify-center">
                      {activeSegment.words.map((w, idx) => {
                        const isWordActive =
                          currentTime >= w.start && currentTime <= w.end;
                        const isHighlightMode =
                          captionStyle.animation === "karaoke_highlight";
                        return (
                          <span
                            key={`${activeSegment.id}-${idx}`}
                            style={{
                              color:
                                isHighlightMode && isWordActive
                                  ? captionStyle.highlight_color
                                  : captionStyle.text_color,
                              backgroundColor:
                                isHighlightMode &&
                                isWordActive &&
                                captionStyle.active_word_bg_color
                                  ? captionStyle.active_word_bg_color
                                  : "transparent",
                              transform:
                                isWordActive && captionStyle.animation === "pop"
                                  ? "scale(1.07)"
                                  : "none",
                            }}
                            className="inline-block px-0.5 rounded transition-all duration-75"
                          >
                            {applyTransform(w.word.trim(), captionStyle.text_transform)}
                          </span>
                        );
                      })}
                    </span>
                  ) : (
                    <span style={{ color: captionStyle.text_color }}>
                      {applyTransform(activeSegment.text, captionStyle.text_transform)}
                    </span>
                  )}
                </div>
              </div>
            ) : null}

            {/* Floating Liquid Glass Aspect Ratio Badge */}
            <div className="pointer-events-none absolute top-2.5 left-2.5 px-2.5 py-0.5 rounded-full liquid-pill text-[10px] font-mono text-[#e7e9ee]">
              {aspectRatio === "source"
                ? `${media.media_info?.width ?? "?"}×${media.media_info?.height ?? "?"}`
                : aspectRatio}
            </div>
          </div>
        )}
      </div>

      {/* Liquid Glass Transport Bar */}
      <div className="h-11 px-3.5 border-t border-white/[0.08] bg-white/[0.03] flex items-center justify-between text-xs">
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => onSeek(Math.max(0, currentTime - 1))}
            disabled={!media}
            title="Back 1s (J)"
            className="p-1.5 rounded-full hover:bg-white/[0.08] text-[#a1a7b3] hover:text-[#f5f5f7] disabled:opacity-30 cursor-pointer"
          >
            <SkipBack className="w-3.5 h-3.5" />
          </button>

          <button
            onClick={onTogglePlay}
            disabled={!media}
            title="Play / Pause (Space)"
            className="px-3 py-1 rounded-full liquid-pill-accent font-semibold inline-flex items-center gap-1 disabled:opacity-30 cursor-pointer active:scale-95 transition-transform"
          >
            {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
          </button>

          <button
            onClick={() => onSeek(Math.min(duration || 9999, currentTime + 1))}
            disabled={!media}
            title="Forward 1s (L)"
            className="p-1.5 rounded-full hover:bg-white/[0.08] text-[#a1a7b3] hover:text-[#f5f5f7] disabled:opacity-30 cursor-pointer"
          >
            <SkipForward className="w-3.5 h-3.5" />
          </button>

          <button
            onClick={onToggleMute}
            disabled={!media}
            title="Mute / Unmute"
            className="p-1.5 rounded-full hover:bg-white/[0.08] text-[#a1a7b3] hover:text-[#f5f5f7] disabled:opacity-30 ml-1 cursor-pointer"
          >
            {muted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
          </button>
        </div>

        <div className="px-3 py-0.5 rounded-full bg-black/35 border border-white/[0.08] font-mono text-[11px] text-[#e7e9ee]">
          <span className="text-[#f5b942]">{formatTimecode(currentTime)}</span>
          <span className="text-[#6e7482]"> / {formatTimecode(duration)}</span>
        </div>

        <div className="text-[11px] font-mono text-[#6e7482] hidden sm:block">
          Trim {trimStart.toFixed(1)}s–{(trimEnd > 0 ? trimEnd : duration).toFixed(1)}s
        </div>
      </div>
    </div>
  );
}
