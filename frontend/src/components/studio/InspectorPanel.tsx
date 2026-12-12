"use client";

import { useState } from "react";
import {
  BookmarkPlus,
  Download,
  Film,
  Layers,
  Palette,
  Scissors,
  Square,
  Trash2,
} from "lucide-react";
import { API_BASE } from "@/lib/api";
import type {
  AspectRatioOption,
  CaptionAlignment,
  CaptionAnimation,
  CaptionPosition,
  CaptionPreset,
  CaptionStyle,
  CaptionTextTransform,
  JobInfo,
  SystemOverviewResponse,
  TranscriptSegment,
} from "@/lib/types";

type InspectorTab = "style" | "timing" | "export" | "queue";

interface InspectorPanelProps {
  activeTab: InspectorTab;
  onTabChange: (tab: InspectorTab) => void;
  presets: CaptionPreset[];
  captionStyle: CaptionStyle;
  onStyleChange: (next: CaptionStyle) => void;
  onSavePreset: (name: string) => void;
  onDeletePreset: (id: string) => void;
  selectedSegment: TranscriptSegment | null;
  selectedWordIdx: number | null;
  onNudgeWordTime: (segId: number, wordIdx: number, deltaStart: number, deltaEnd: number) => void;
  onNudgeSegmentTime: (segId: number, deltaStart: number, deltaEnd: number) => void;
  onSplitSegmentAtWord: (segId: number, wordIdx: number) => void;
  onMergeWithNext: (segId: number) => void;
  aspectRatio: AspectRatioOption;
  cropXRatio: number;
  trimStart: number;
  trimEnd: number;
  burnSubtitles: boolean;
  onAspectRatioChange: (ar: AspectRatioOption) => void;
  onCropXChange: (x: number) => void;
  onBurnSubtitlesChange: (burn: boolean) => void;
  onStartRender: () => void;
  onExportSubtitles: (fmt: "srt" | "vtt" | "ass") => void;
  overview: SystemOverviewResponse | null;
  mediaLoaded: boolean;
  hasTranscript: boolean;
  jobs: JobInfo[];
  cancellingIds: Record<string, boolean>;
  onCancelJob: (jobId: string) => void;
}

export function InspectorPanel({
  activeTab,
  onTabChange,
  presets,
  captionStyle,
  onStyleChange,
  onSavePreset,
  onDeletePreset,
  selectedSegment,
  selectedWordIdx,
  onNudgeWordTime,
  onNudgeSegmentTime,
  onSplitSegmentAtWord,
  onMergeWithNext,
  aspectRatio,
  cropXRatio,
  trimStart,
  trimEnd,
  burnSubtitles,
  onAspectRatioChange,
  onCropXChange,
  onBurnSubtitlesChange,
  onStartRender,
  onExportSubtitles,
  overview,
  mediaLoaded,
  hasTranscript,
  jobs,
  cancellingIds,
  onCancelJob,
}: InspectorPanelProps) {
  const [presetName, setPresetName] = useState("");
  const selectedWord =
    selectedSegment && selectedWordIdx !== null
      ? selectedSegment.words?.[selectedWordIdx] ?? null
      : null;

  const activeJobsCount = jobs.filter(
    (j) => j.status === "queued" || j.status === "running"
  ).length;

  return (
    <aside className="flex flex-col h-full liquid-glass rounded-2xl overflow-hidden select-none">
      {/* Liquid Pill Segmented Tabs */}
      <div className="p-2 border-b border-white/[0.08] bg-white/[0.02]">
        <div className="grid grid-cols-4 gap-1 bg-black/35 p-1 rounded-full border border-white/[0.08] text-[11px]">
          {(
            [
              { id: "style", label: "Style", icon: Palette },
              { id: "timing", label: "Timing", icon: Scissors },
              { id: "export", label: "Export", icon: Film },
              { id: "queue", label: `Jobs${activeJobsCount ? ` (${activeJobsCount})` : ""}`, icon: Layers },
            ] as const
          ).map((t) => {
            const Icon = t.icon;
            const isActive = activeTab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => onTabChange(t.id)}
                className={`py-1.5 rounded-full flex items-center justify-center gap-1 transition-all cursor-pointer ${
                  isActive
                    ? "bg-white/[0.15] text-[#f5f5f7] font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.22)]"
                    : "text-[#6e7482] hover:text-[#d4d8df]"
                }`}
              >
                <Icon className="w-3 h-3" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto p-3.5 space-y-4 text-xs">
        {/* STYLE & TEXT VARIATIONS TAB */}
        {activeTab === "style" ? (
          <>
            <div className="space-y-2">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                Caption Templates ({presets.length})
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {presets.map((p) => (
                  <div
                    key={p.id}
                    className="group flex items-center justify-between gap-1 liquid-glass-subtle hover:border-white/20 rounded-xl px-2.5 py-2 transition-colors"
                  >
                    <button
                      onClick={() => onStyleChange(p.style)}
                      className="flex-1 text-left cursor-pointer min-w-0"
                    >
                      <div
                        style={{
                          fontFamily: p.style.font_family,
                          color: p.style.text_color,
                          fontStyle: p.style.italic ? "italic" : "normal",
                        }}
                        className="text-[11px] font-semibold truncate"
                      >
                        Aa{" "}
                        <span style={{ color: p.style.highlight_color }}>
                          {p.style.text_transform === "uppercase" ? "WORD" : "Word"}
                        </span>
                      </div>
                      <div className="text-[10px] text-[#a1a7b3] truncate mt-0.5">
                        {p.name}
                      </div>
                    </button>
                    {!p.built_in ? (
                      <button
                        onClick={() => onDeletePreset(p.id)}
                        className="text-[#6e7482] hover:text-red-300 cursor-pointer shrink-0"
                        title="Delete preset"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>
              <div className="flex items-center gap-1.5 pt-1">
                <input
                  value={presetName}
                  onChange={(e) => setPresetName(e.target.value)}
                  placeholder="Save current style as preset..."
                  className="flex-1 bg-black/40 border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-xs focus:outline-none focus:border-white/25"
                />
                <button
                  onClick={() => {
                    if (presetName.trim()) {
                      onSavePreset(presetName.trim());
                      setPresetName("");
                    }
                  }}
                  disabled={!presetName.trim()}
                  className="px-3 py-1.5 rounded-full liquid-pill hover:bg-white/[0.12] text-xs inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer"
                >
                  <BookmarkPlus className="w-3 h-3" /> Save
                </button>
              </div>
            </div>

            <div className="border-t border-white/[0.08] pt-3 space-y-3">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                Typography & Text Case
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="space-y-1 text-[#a1a7b3]">
                  <span>Font</span>
                  <select
                    value={captionStyle.font_family}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, font_family: e.target.value })
                    }
                    className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-[#f5f5f7]"
                  >
                    <option value="Arial">Arial</option>
                    <option value="Segoe UI">Segoe UI</option>
                    <option value="Impact">Impact</option>
                    <option value="Georgia">Georgia</option>
                    <option value="Courier New">Courier New</option>
                  </select>
                </label>

                <label className="space-y-1 text-[#a1a7b3]">
                  <span>Weight</span>
                  <select
                    value={captionStyle.font_weight}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, font_weight: Number(e.target.value) })
                    }
                    className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-[#f5f5f7]"
                  >
                    <option value={400}>Regular (400)</option>
                    <option value={600}>Semibold (600)</option>
                    <option value={700}>Bold (700)</option>
                    <option value={800}>ExtraBold (800)</option>
                  </select>
                </label>

                <label className="space-y-1 text-[#a1a7b3]">
                  <span>Case Transform</span>
                  <select
                    value={captionStyle.text_transform ?? "none"}
                    onChange={(e) =>
                      onStyleChange({
                        ...captionStyle,
                        text_transform: e.target.value as CaptionTextTransform,
                      })
                    }
                    className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-[#f5f5f7]"
                  >
                    <option value="none">As Typed</option>
                    <option value="uppercase">ALL CAPS</option>
                    <option value="titlecase">Title Case</option>
                  </select>
                </label>

                <label className="flex items-center justify-between bg-black/35 border border-white/[0.1] rounded-xl px-2.5 py-1.5 mt-4 cursor-pointer">
                  <span className="text-[#a1a7b3]">Italic</span>
                  <input
                    type="checkbox"
                    checked={Boolean(captionStyle.italic)}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, italic: e.target.checked })
                    }
                    className="accent-[#f5b942]"
                  />
                </label>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <label className="block space-y-1 text-[#a1a7b3]">
                  <div className="flex justify-between">
                    <span>Size</span>
                    <span className="font-mono text-[#f5f5f7]">{captionStyle.font_size}px</span>
                  </div>
                  <input
                    type="range"
                    min={24}
                    max={96}
                    value={captionStyle.font_size}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, font_size: Number(e.target.value) })
                    }
                    className="w-full accent-[#f5b942]"
                  />
                </label>

                <label className="block space-y-1 text-[#a1a7b3]">
                  <div className="flex justify-between">
                    <span>Spacing</span>
                    <span className="font-mono text-[#f5f5f7]">
                      {(captionStyle.letter_spacing ?? 0).toFixed(1)}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={-1}
                    max={6}
                    step={0.5}
                    value={captionStyle.letter_spacing ?? 0}
                    onChange={(e) =>
                      onStyleChange({
                        ...captionStyle,
                        letter_spacing: Number(e.target.value),
                      })
                    }
                    className="w-full accent-[#f5b942]"
                  />
                </label>
              </div>
            </div>

            <div className="border-t border-white/[0.08] pt-3 space-y-3">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                Colours, Outline & Shadow
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex items-center justify-between liquid-glass-subtle rounded-xl px-2.5 py-1.5">
                  <span className="text-[#a1a7b3]">Text</span>
                  <input
                    type="color"
                    value={captionStyle.text_color}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, text_color: e.target.value })
                    }
                    className="w-6 h-5 bg-transparent cursor-pointer"
                  />
                </label>
                <label className="flex items-center justify-between liquid-glass-subtle rounded-xl px-2.5 py-1.5">
                  <span className="text-[#a1a7b3]">Highlight</span>
                  <input
                    type="color"
                    value={captionStyle.highlight_color}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, highlight_color: e.target.value })
                    }
                    className="w-6 h-5 bg-transparent cursor-pointer"
                  />
                </label>
                <label className="flex items-center justify-between liquid-glass-subtle rounded-xl px-2.5 py-1.5">
                  <span className="text-[#a1a7b3]">Box</span>
                  <input
                    type="color"
                    value={captionStyle.background_color}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, background_color: e.target.value })
                    }
                    className="w-6 h-5 bg-transparent cursor-pointer"
                  />
                </label>
                <label className="flex items-center justify-between liquid-glass-subtle rounded-xl px-2.5 py-1.5">
                  <span className="text-[#a1a7b3]">Outline</span>
                  <input
                    type="color"
                    value={captionStyle.outline_color}
                    onChange={(e) =>
                      onStyleChange({ ...captionStyle, outline_color: e.target.value })
                    }
                    className="w-6 h-5 bg-transparent cursor-pointer"
                  />
                </label>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <label className="space-y-1 text-[#a1a7b3]">
                  <span>Box {Math.round(captionStyle.background_opacity * 100)}%</span>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={captionStyle.background_opacity}
                    onChange={(e) =>
                      onStyleChange({
                        ...captionStyle,
                        background_opacity: Number(e.target.value),
                      })
                    }
                    className="w-full accent-[#f5b942]"
                  />
                </label>
                <label className="space-y-1 text-[#a1a7b3]">
                  <span>Stroke {captionStyle.outline_width.toFixed(1)}</span>
                  <input
                    type="range"
                    min={0}
                    max={6}
                    step={0.5}
                    value={captionStyle.outline_width}
                    onChange={(e) =>
                      onStyleChange({
                        ...captionStyle,
                        outline_width: Number(e.target.value),
                      })
                    }
                    className="w-full accent-[#f5b942]"
                  />
                </label>
                <label className="space-y-1 text-[#a1a7b3]">
                  <span>Shadow {(captionStyle.shadow_depth ?? 1.5).toFixed(1)}</span>
                  <input
                    type="range"
                    min={0}
                    max={6}
                    step={0.5}
                    value={captionStyle.shadow_depth ?? 1.5}
                    onChange={(e) =>
                      onStyleChange({
                        ...captionStyle,
                        shadow_depth: Number(e.target.value),
                      })
                    }
                    className="w-full accent-[#f5b942]"
                  />
                </label>
              </div>
            </div>

            <div className="border-t border-white/[0.08] pt-3 space-y-2.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                Position & Motion Preset
              </div>
              <div className="grid grid-cols-3 gap-1.5">
                <select
                  value={captionStyle.position}
                  onChange={(e) =>
                    onStyleChange({
                      ...captionStyle,
                      position: e.target.value as CaptionPosition,
                    })
                  }
                  className="bg-black/40 border border-white/[0.1] rounded-xl px-2 py-1.5 text-[#f5f5f7]"
                >
                  <option value="bottom">Bottom</option>
                  <option value="middle">Middle</option>
                  <option value="top">Top</option>
                </select>
                <select
                  value={captionStyle.alignment}
                  onChange={(e) =>
                    onStyleChange({
                      ...captionStyle,
                      alignment: e.target.value as CaptionAlignment,
                    })
                  }
                  className="bg-black/40 border border-white/[0.1] rounded-xl px-2 py-1.5 text-[#f5f5f7]"
                >
                  <option value="left">Left</option>
                  <option value="center">Center</option>
                  <option value="right">Right</option>
                </select>
                <select
                  value={captionStyle.animation}
                  onChange={(e) =>
                    onStyleChange({
                      ...captionStyle,
                      animation: e.target.value as CaptionAnimation,
                    })
                  }
                  className="bg-black/40 border border-white/[0.1] rounded-xl px-2 py-1.5 text-[#f5f5f7]"
                >
                  <option value="karaoke_highlight">Word Highlight</option>
                  <option value="word_by_word">Word-by-Word</option>
                  <option value="pop">Pop Scale</option>
                  <option value="slide_up">Slide Up</option>
                  <option value="fade">Fade</option>
                  <option value="none">Static</option>
                </select>
              </div>
            </div>
          </>
        ) : null}

        {/* TIMING & SELECTION TAB */}
        {activeTab === "timing" ? (
          <div className="space-y-4">
            {!selectedSegment ? (
              <p className="text-[#6e7482]">
                Select any caption block on the timeline or click a word in the transcript to inspect and adjust timing.
              </p>
            ) : (
              <>
                <div className="liquid-glass-subtle rounded-xl p-3 space-y-2.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                    Selected Caption Cue #{selectedSegment.id + 1}
                  </div>
                  <p className="text-[#f5f5f7]">{selectedSegment.text}</p>
                  <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                    <div className="space-y-1">
                      <span className="text-[#6e7482]">Start: {selectedSegment.start.toFixed(2)}s</span>
                      <div className="flex gap-1">
                        <button
                          onClick={() => onNudgeSegmentTime(selectedSegment.id, -0.1, 0)}
                          className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                        >
                          -0.1s
                        </button>
                        <button
                          onClick={() => onNudgeSegmentTime(selectedSegment.id, 0.1, 0)}
                          className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                        >
                          +0.1s
                        </button>
                      </div>
                    </div>
                    <div className="space-y-1">
                      <span className="text-[#6e7482]">End: {selectedSegment.end.toFixed(2)}s</span>
                      <div className="flex gap-1">
                        <button
                          onClick={() => onNudgeSegmentTime(selectedSegment.id, 0, -0.1)}
                          className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                        >
                          -0.1s
                        </button>
                        <button
                          onClick={() => onNudgeSegmentTime(selectedSegment.id, 0, 0.1)}
                          className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                        >
                          +0.1s
                        </button>
                      </div>
                    </div>
                  </div>
                  <button
                    onClick={() => onMergeWithNext(selectedSegment.id)}
                    className="w-full py-1.5 rounded-full liquid-pill hover:bg-white/[0.12] text-xs cursor-pointer"
                  >
                    Merge With Next Cue
                  </button>
                </div>

                {selectedWord && selectedWordIdx !== null ? (
                  <div className="rounded-xl border border-amber-300/35 bg-amber-400/[0.08] p-3 space-y-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#f5b942]">
                      Selected Word: &ldquo;{selectedWord.word.trim()}&rdquo;
                    </div>
                    <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                      <div className="space-y-1">
                        <span className="text-[#6e7482]">In: {selectedWord.start.toFixed(2)}s</span>
                        <div className="flex gap-1">
                          <button
                            onClick={() => onNudgeWordTime(selectedSegment.id, selectedWordIdx, -0.05, 0)}
                            className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                          >
                            -0.05s
                          </button>
                          <button
                            onClick={() => onNudgeWordTime(selectedSegment.id, selectedWordIdx, 0.05, 0)}
                            className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                          >
                            +0.05s
                          </button>
                        </div>
                      </div>
                      <div className="space-y-1">
                        <span className="text-[#6e7482]">Out: {selectedWord.end.toFixed(2)}s</span>
                        <div className="flex gap-1">
                          <button
                            onClick={() => onNudgeWordTime(selectedSegment.id, selectedWordIdx, 0, -0.05)}
                            className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                          >
                            -0.05s
                          </button>
                          <button
                            onClick={() => onNudgeWordTime(selectedSegment.id, selectedWordIdx, 0, 0.05)}
                            className="flex-1 py-1 rounded-lg liquid-pill hover:bg-white/[0.12] cursor-pointer"
                          >
                            +0.05s
                          </button>
                        </div>
                      </div>
                    </div>
                    <button
                      onClick={() => onSplitSegmentAtWord(selectedSegment.id, selectedWordIdx)}
                      disabled={selectedWordIdx === 0}
                      className="w-full py-1.5 rounded-full liquid-pill hover:bg-white/[0.12] text-xs disabled:opacity-40 cursor-pointer"
                    >
                      Split Cue Starting At This Word
                    </button>
                  </div>
                ) : null}
              </>
            )}
          </div>
        ) : null}

        {/* EXPORT & FRAMING TAB */}
        {activeTab === "export" ? (
          <div className="space-y-4">
            <div className="space-y-2">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                Framing & Aspect Ratio
              </div>
              <div className="grid grid-cols-5 gap-1">
                {(["source", "16:9", "9:16", "1:1", "4:5"] as AspectRatioOption[]).map((ar) => (
                  <button
                    key={ar}
                    onClick={() => onAspectRatioChange(ar)}
                    className={`py-1.5 rounded-full border text-[11px] font-mono cursor-pointer transition-all ${
                      aspectRatio === ar
                        ? "border-amber-300/60 bg-amber-400/20 text-amber-200"
                        : "border-white/[0.08] bg-white/[0.03] text-[#a1a7b3] hover:text-[#f5f5f7]"
                    }`}
                  >
                    {ar}
                  </button>
                ))}
              </div>
              {aspectRatio !== "source" ? (
                <label className="block space-y-1 text-[#a1a7b3] pt-1">
                  <div className="flex justify-between">
                    <span>Horizontal Crop Focus</span>
                    <span className="font-mono">{Math.round(cropXRatio * 100)}%</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.02}
                    value={cropXRatio}
                    onChange={(e) => onCropXChange(Number(e.target.value))}
                    className="w-full accent-[#f5b942]"
                  />
                </label>
              ) : null}
            </div>

            <div className="border-t border-white/[0.08] pt-3 space-y-2.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                MP4 Video Render
              </div>
              <div className="text-[11px] font-mono text-[#a1a7b3] liquid-glass-subtle rounded-xl p-2.5 space-y-1">
                <div>Range: {trimStart.toFixed(2)}s → {trimEnd.toFixed(2)}s</div>
                <div>
                  Encoder: {overview?.recommendation.encoding.encoder ?? "libx264"} (
                  {overview?.recommendation.encoding.preset ?? "medium"})
                </div>
              </div>
              <label className="flex items-center gap-2 text-xs text-[#e7e9ee] cursor-pointer">
                <input
                  type="checkbox"
                  checked={burnSubtitles}
                  onChange={(e) => onBurnSubtitlesChange(e.target.checked)}
                  disabled={!hasTranscript}
                  className="accent-[#f5b942]"
                />
                Burn styled ASS captions into MP4
              </label>
              <button
                onClick={onStartRender}
                disabled={!mediaLoaded || !overview?.hardware.ffmpeg.installed}
                className="w-full py-2 rounded-full liquid-pill-accent font-semibold disabled:opacity-40 cursor-pointer"
              >
                Render MP4 Export
              </button>
            </div>

            <div className="border-t border-white/[0.08] pt-3 space-y-2">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#6e7482]">
                Subtitle Files
              </div>
              <div className="grid grid-cols-3 gap-1.5">
                {(["srt", "vtt", "ass"] as const).map((fmt) => (
                  <button
                    key={fmt}
                    onClick={() => onExportSubtitles(fmt)}
                    disabled={!hasTranscript}
                    className="py-1.5 rounded-full liquid-pill hover:bg-white/[0.12] text-[11px] font-mono uppercase inline-flex items-center justify-center gap-1 disabled:opacity-40 cursor-pointer"
                  >
                    <Download className="w-3 h-3" /> {fmt}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : null}

        {/* PROCESSING QUEUE TAB */}
        {activeTab === "queue" ? (
          <div className="space-y-2.5">
            {jobs.length === 0 ? (
              <p className="text-[#6e7482]">No active or completed jobs yet.</p>
            ) : (
              jobs.map((job) => {
                const isPendingCancel = cancellingIds[job.id] === true;
                return (
                  <div
                    key={job.id}
                    className="liquid-glass-subtle rounded-xl p-2.5 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-[#f5f5f7] truncate">{job.title}</span>
                      {(job.status === "queued" || job.status === "running") && (
                        <button
                          onClick={() => onCancelJob(job.id)}
                          disabled={isPendingCancel}
                          className="px-2.5 py-0.5 rounded-full border border-red-400/40 bg-red-500/15 text-red-200 hover:bg-red-500/25 inline-flex items-center gap-1 text-[11px] disabled:opacity-40 cursor-pointer shrink-0"
                        >
                          <Square className="w-2.5 h-2.5" />
                          {isPendingCancel ? "Cancelling..." : "Cancel"}
                        </button>
                      )}
                    </div>
                    <div className="w-full h-1.5 bg-black/40 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-[#f5b942] rounded-full transition-all"
                        style={{ width: `${job.progress_pct}%` }}
                      />
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-[#a1a7b3]">
                      <span className="truncate">
                        {job.status} · {job.error || job.message}
                      </span>
                      {job.status === "completed" &&
                      job.result &&
                      typeof job.result.download_url === "string" ? (
                        <a
                          href={`${API_BASE}${job.result.download_url}`}
                          className="text-[#f5b942] underline font-medium shrink-0 ml-2"
                        >
                          Download
                        </a>
                      ) : null}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        ) : null}
      </div>
    </aside>
  );
}
