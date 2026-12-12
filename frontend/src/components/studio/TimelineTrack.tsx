"use client";

import { useEffect, useRef, useState } from "react";
import type { TranscriptSegment, WaveformData } from "@/lib/types";

interface TimelineTrackProps {
  duration: number;
  currentTime: number;
  trimStart: number;
  trimEnd: number;
  waveform: WaveformData | null;
  segments: TranscriptSegment[];
  selectedSegmentId: number | null;
  onSeek: (sec: number) => void;
  onTrimChange: (start: number, end: number) => void;
  onSelectSegment: (segId: number, seekTime: number) => void;
  onResizeSegment: (segId: number, start: number, end: number) => void;
}

type DragMode =
  | { type: "playhead" }
  | { type: "trim-start" }
  | { type: "trim-end" }
  | { type: "seg-start"; segId: number }
  | { type: "seg-end"; segId: number };

export function TimelineTrack({
  duration,
  currentTime,
  trimStart,
  trimEnd,
  waveform,
  segments,
  selectedSegmentId,
  onSeek,
  onTrimChange,
  onSelectSegment,
  onResizeSegment,
}: TimelineTrackProps) {
  const trackContainerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [dragMode, setDragMode] = useState<DragMode | null>(null);

  const effectiveDuration = Math.max(duration, 1);

  const clientXToTime = (clientX: number): number => {
    const el = trackContainerRef.current;
    if (!el) return 0;
    const rect = el.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / Math.max(1, rect.width)));
    return ratio * effectiveDuration;
  };

  useEffect(() => {
    if (!dragMode) return;

    const handleMove = (e: MouseEvent) => {
      const t = clientXToTime(e.clientX);
      if (dragMode.type === "playhead") {
        onSeek(t);
      } else if (dragMode.type === "trim-start") {
        const clamped = Math.max(0, Math.min(t, (trimEnd > 0 ? trimEnd : effectiveDuration) - 0.5));
        onTrimChange(Number(clamped.toFixed(2)), trimEnd > 0 ? trimEnd : effectiveDuration);
      } else if (dragMode.type === "trim-end") {
        const clamped = Math.min(effectiveDuration, Math.max(t, trimStart + 0.5));
        onTrimChange(trimStart, Number(clamped.toFixed(2)));
      } else if (dragMode.type === "seg-start") {
        const seg = segments.find((s) => s.id === dragMode.segId);
        if (seg) {
          const nextStart = Math.max(0, Math.min(t, seg.end - 0.15));
          onResizeSegment(seg.id, Number(nextStart.toFixed(2)), seg.end);
        }
      } else if (dragMode.type === "seg-end") {
        const seg = segments.find((s) => s.id === dragMode.segId);
        if (seg) {
          const nextEnd = Math.min(effectiveDuration, Math.max(t, seg.start + 0.15));
          onResizeSegment(seg.id, seg.start, Number(nextEnd.toFixed(2)));
        }
      }
    };

    const handleUp = () => setDragMode(null);
    window.addEventListener("mousemove", handleMove);
    window.addEventListener("mouseup", handleUp);
    return () => {
      window.removeEventListener("mousemove", handleMove);
      window.removeEventListener("mouseup", handleUp);
    };
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    ctx.clearRect(0, 0, width, height);

    const peaks = waveform?.peaks ?? [];
    if (peaks.length === 0) {
      ctx.fillStyle = "rgba(255,255,255,0.12)";
      ctx.fillRect(0, height / 2 - 0.5, width, 1);
      return;
    }

    const barWidth = width / peaks.length;
    const grad = ctx.createLinearGradient(0, 0, 0, height);
    grad.addColorStop(0, "rgba(125, 196, 255, 0.85)");
    grad.addColorStop(0.5, "rgba(96, 165, 250, 0.95)");
    grad.addColorStop(1, "rgba(125, 196, 255, 0.7)");
    ctx.fillStyle = grad;

    peaks.forEach((amp, i) => {
      const h = Math.max(2, amp * (height - 6));
      const x = i * barWidth;
      const y = (height - h) / 2;
      ctx.fillRect(x, y, Math.max(1.2, barWidth - 1.2), h);
    });
  }, [waveform]);

  const playheadPct = Math.max(0, Math.min(100, (currentTime / effectiveDuration) * 100));
  const trimInPct = Math.max(0, Math.min(100, (trimStart / effectiveDuration) * 100));
  const trimOutPct = Math.max(
    trimInPct,
    Math.min(100, ((trimEnd > 0 ? trimEnd : effectiveDuration) / effectiveDuration) * 100)
  );

  const ticks = [0, 0.25, 0.5, 0.75, 1].map((r) => ({
    pct: r * 100,
    label: `${(r * effectiveDuration).toFixed(1)}s`,
  }));

  return (
    <section className="h-44 shrink-0 liquid-glass rounded-2xl overflow-hidden flex flex-col select-none">
      <div className="flex flex-1 min-h-0">
        {/* Track Labels */}
        <div className="w-24 shrink-0 border-r border-white/[0.08] bg-white/[0.025] text-[10px] font-mono text-[#6e7482] flex flex-col">
          <div className="h-6 border-b border-white/[0.07] px-3 flex items-center">TIME</div>
          <div className="flex-1 border-b border-white/[0.05] px-3 flex items-center text-[#c7ccd6]">
            V1 · VIDEO
          </div>
          <div className="flex-1 border-b border-white/[0.05] px-3 flex items-center text-sky-300/90">
            A1 · AUDIO
          </div>
          <div className="flex-1 px-3 flex items-center text-[#f5b942]">C1 · CAPTIONS</div>
        </div>

        {/* Interactive Multi-Track Canvas */}
        <div
          ref={trackContainerRef}
          onMouseDown={(e) => {
            if (e.target === trackContainerRef.current) {
              onSeek(clientXToTime(e.clientX));
              setDragMode({ type: "playhead" });
            }
          }}
          className="relative flex-1 min-w-0 flex flex-col overflow-hidden cursor-pointer"
        >
          {/* Time Ruler */}
          <div
            onMouseDown={(e) => {
              e.stopPropagation();
              onSeek(clientXToTime(e.clientX));
              setDragMode({ type: "playhead" });
            }}
            className="h-6 border-b border-white/[0.07] bg-white/[0.02] relative"
          >
            {ticks.map((t) => (
              <span
                key={t.pct}
                style={{ left: `${t.pct}%` }}
                className={`absolute top-1 text-[10px] font-mono text-[#6e7482] ${
                  t.pct === 100 ? "-translate-x-full pr-1.5" : "pl-1.5"
                }`}
              >
                {t.label}
              </span>
            ))}
          </div>

          {/* V1 Video Track */}
          <div className="flex-1 border-b border-white/[0.05] relative px-0.5 py-1.5">
            <div
              style={{
                left: `${trimInPct}%`,
                width: `${Math.max(1, trimOutPct - trimInPct)}%`,
              }}
              className="absolute inset-y-1.5 rounded-lg bg-white/[0.06] border border-white/[0.14] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] flex items-center justify-between overflow-hidden"
            >
              <div
                onMouseDown={(e) => {
                  e.stopPropagation();
                  setDragMode({ type: "trim-start" });
                }}
                title="Drag trim In"
                className="w-2 h-full bg-[#f5b942]/85 hover:bg-[#f5b942] cursor-ew-resize shrink-0"
              />
              <span className="text-[10px] font-mono text-[#d4d8df] truncate px-2">
                Clip {trimStart.toFixed(1)}s – {(trimEnd > 0 ? trimEnd : effectiveDuration).toFixed(1)}s
              </span>
              <div
                onMouseDown={(e) => {
                  e.stopPropagation();
                  setDragMode({ type: "trim-end" });
                }}
                title="Drag trim Out"
                className="w-2 h-full bg-[#f5b942]/85 hover:bg-[#f5b942] cursor-ew-resize shrink-0"
              />
            </div>
          </div>

          {/* A1 Audio Waveform Track */}
          <div
            onMouseDown={(e) => {
              e.stopPropagation();
              onSeek(clientXToTime(e.clientX));
              setDragMode({ type: "playhead" });
            }}
            className="flex-1 border-b border-white/[0.05] relative bg-black/25"
          >
            <canvas
              ref={canvasRef}
              width={960}
              height={40}
              className="w-full h-full block pointer-events-none"
            />
          </div>

          {/* C1 Caption Cue Blocks */}
          <div className="flex-1 relative py-1.5">
            {segments.map((seg) => {
              const leftPct = Math.max(0, (seg.start / effectiveDuration) * 100);
              const widthPct = Math.max(
                0.8,
                ((seg.end - seg.start) / effectiveDuration) * 100
              );
              const isSelected = selectedSegmentId === seg.id;
              return (
                <div
                  key={seg.id}
                  style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                  onMouseDown={(e) => {
                    e.stopPropagation();
                    onSelectSegment(seg.id, seg.start);
                  }}
                  title={`${seg.start.toFixed(2)}s–${seg.end.toFixed(2)}s: ${seg.text}`}
                  className={`absolute inset-y-1.5 rounded-lg border flex items-center justify-between overflow-hidden cursor-pointer transition-colors ${
                    isSelected
                      ? "bg-amber-400/25 border-amber-300/80 text-amber-100 shadow-[0_0_12px_rgba(245,185,66,0.25)]"
                      : "bg-amber-400/10 border-amber-400/30 text-amber-100/85 hover:border-amber-300/60"
                  }`}
                >
                  <div
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      setDragMode({ type: "seg-start", segId: seg.id });
                    }}
                    className="w-1.5 h-full hover:bg-[#f5b942] cursor-ew-resize shrink-0"
                  />
                  <span className="text-[10px] truncate px-1">{seg.text}</span>
                  <div
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      setDragMode({ type: "seg-end", segId: seg.id });
                    }}
                    className="w-1.5 h-full hover:bg-[#f5b942] cursor-ew-resize shrink-0"
                  />
                </div>
              );
            })}
          </div>

          {/* Glowing Playhead */}
          <div
            style={{ left: `${playheadPct}%` }}
            className="pointer-events-none absolute top-0 bottom-0 w-px bg-[#f5b942] shadow-[0_0_8px_rgba(245,185,66,0.8)] z-10"
          >
            <div className="w-2.5 h-2.5 -ml-[5px] bg-[#f5b942] rotate-45 -mt-1 rounded-[2px]" />
          </div>
        </div>
      </div>
    </section>
  );
}
