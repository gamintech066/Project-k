"use client";

import { useState } from "react";
import { FileAudio, Play, Scissors, Sliders, Users } from "lucide-react";
import type { TranscriptSegment } from "@/lib/types";

interface TranscriptPanelProps {
  mediaLoaded: boolean;
  segments: TranscriptSegment[];
  currentTime: number;
  selectedSegmentId: number | null;
  selectedWordIdx: number | null;
  language: string;
  transcribing: boolean;
  onLanguageChange: (lang: string) => void;
  onTranscribe: () => void;
  onSelectWord: (segId: number, wordIdx: number, seekTime: number) => void;
  onSelectSegment: (segId: number, seekTime: number) => void;
  onUpdateWordText: (segId: number, wordIdx: number, text: string) => void;
  onUpdateSegmentSpeaker: (segId: number, speaker: string) => void;
  onResegment: (maxWords: number, maxChars: number, pauseGap: number) => void;
}

export function TranscriptPanel({
  mediaLoaded,
  segments,
  currentTime,
  selectedSegmentId,
  selectedWordIdx,
  language,
  transcribing,
  onLanguageChange,
  onTranscribe,
  onSelectWord,
  onSelectSegment,
  onUpdateWordText,
  onUpdateSegmentSpeaker,
  onResegment,
}: TranscriptPanelProps) {
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");
  const [showSegControls, setShowSegControls] = useState(false);
  const [maxWords, setMaxWords] = useState(7);
  const [maxChars, setMaxChars] = useState(42);
  const [pauseGap, setPauseGap] = useState(0.6);

  const commitWordEdit = (segId: number, wordIdx: number) => {
    const trimmed = editValue.trim();
    if (trimmed) {
      onUpdateWordText(segId, wordIdx, trimmed);
    }
    setEditingKey(null);
  };

  return (
    <aside className="flex flex-col h-full liquid-glass rounded-2xl overflow-hidden select-none">
      {/* Header + Transcribe Trigger */}
      <div className="p-3 border-b border-white/[0.08] space-y-2.5 bg-white/[0.02]">
        <div className="flex items-center justify-between">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#a1a7b3] flex items-center gap-1.5">
            <FileAudio className="w-3.5 h-3.5 text-[#f5b942]" />
            Transcript
          </h2>
          <button
            onClick={() => setShowSegControls((v) => !v)}
            disabled={segments.length === 0}
            title="Caption segmentation settings"
            className="px-2.5 py-1 rounded-full liquid-pill hover:bg-white/[0.1] text-[11px] text-[#d4d8df] inline-flex items-center gap-1 disabled:opacity-30 cursor-pointer transition-colors"
          >
            <Sliders className="w-3 h-3" /> Segment
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <select
            value={language}
            onChange={(e) => onLanguageChange(e.target.value)}
            className="flex-1 bg-black/35 border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-xs text-[#f5f5f7] focus:outline-none focus:border-white/25"
          >
            <option value="auto">Auto (Multilingual / Hinglish)</option>
            <option value="en">English</option>
            <option value="hi">Hindi</option>
          </select>
          <button
            onClick={onTranscribe}
            disabled={!mediaLoaded || transcribing}
            className="px-3.5 py-1.5 rounded-full liquid-pill-accent text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer shrink-0 transition-transform active:scale-95"
          >
            <Play className="w-3 h-3" />
            {transcribing ? "Queuing..." : "Transcribe"}
          </button>
        </div>

        {showSegControls && segments.length > 0 ? (
          <div className="liquid-glass-subtle rounded-xl p-2.5 space-y-2 text-[11px]">
            <div className="grid grid-cols-3 gap-2">
              <label className="space-y-1 text-[#a1a7b3]">
                <span>Max Words</span>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={maxWords}
                  onChange={(e) => setMaxWords(Number(e.target.value) || 7)}
                  className="w-full bg-black/40 border border-white/[0.1] rounded-lg px-2 py-1 font-mono text-[#f5f5f7]"
                />
              </label>
              <label className="space-y-1 text-[#a1a7b3]">
                <span>Max Chars</span>
                <input
                  type="number"
                  min={10}
                  max={100}
                  value={maxChars}
                  onChange={(e) => setMaxChars(Number(e.target.value) || 42)}
                  className="w-full bg-black/40 border border-white/[0.1] rounded-lg px-2 py-1 font-mono text-[#f5f5f7]"
                />
              </label>
              <label className="space-y-1 text-[#a1a7b3]">
                <span>Pause (s)</span>
                <input
                  type="number"
                  min={0.1}
                  max={3}
                  step="0.1"
                  value={pauseGap}
                  onChange={(e) => setPauseGap(Number(e.target.value) || 0.6)}
                  className="w-full bg-black/40 border border-white/[0.1] rounded-lg px-2 py-1 font-mono text-[#f5f5f7]"
                />
              </label>
            </div>
            <button
              onClick={() => {
                onResegment(maxWords, maxChars, pauseGap);
                setShowSegControls(false);
              }}
              className="w-full py-1.5 rounded-full liquid-pill hover:bg-white/[0.12] text-[#f5f5f7] font-medium inline-flex items-center justify-center gap-1 cursor-pointer"
            >
              <Scissors className="w-3 h-3" /> Apply Segmentation
            </button>
          </div>
        ) : null}
      </div>

      {/* Word-Level Interactive List */}
      <div className="flex-1 min-h-0 overflow-y-auto p-2.5 space-y-2">
        {segments.length === 0 ? (
          <div className="liquid-glass-subtle rounded-xl p-4 text-xs text-[#6e7482] space-y-1.5">
            <p className="text-[#d4d8df] font-medium">Word-level transcript ready</p>
            <p>
              Run transcription on loaded footage to inspect real word timestamps, click any word to seek video, double-click to edit, or adjust cue boundaries.
            </p>
          </div>
        ) : (
          segments.map((seg) => {
            const isCueActive = currentTime >= seg.start && currentTime <= seg.end;
            const isCueSelected = selectedSegmentId === seg.id;
            return (
              <div
                key={seg.id}
                onClick={() => onSelectSegment(seg.id, seg.start)}
                className={`rounded-xl border p-2.5 transition-all cursor-pointer space-y-1.5 ${
                  isCueSelected
                    ? "border-amber-300/45 bg-white/[0.08] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]"
                    : isCueActive
                    ? "border-white/[0.16] bg-white/[0.055]"
                    : "border-white/[0.06] bg-white/[0.025] hover:border-white/[0.12] hover:bg-white/[0.04]"
                }`}
              >
                <div className="flex items-center justify-between gap-2 text-[10px] font-mono">
                  <span className={isCueActive ? "text-[#f5b942]" : "text-[#6e7482]"}>
                    {seg.start.toFixed(2)}s → {seg.end.toFixed(2)}s
                  </span>
                  <label
                    onClick={(e) => e.stopPropagation()}
                    className="inline-flex items-center gap-1 text-[#6e7482]"
                    title="Manual speaker tag"
                  >
                    <Users className="w-2.5 h-2.5" />
                    <input
                      value={seg.speaker ?? ""}
                      placeholder="Speaker"
                      onChange={(e) => onUpdateSegmentSpeaker(seg.id, e.target.value)}
                      className="w-20 bg-transparent border-b border-transparent focus:border-white/25 text-right text-[10px] text-[#a1a7b3] focus:outline-none"
                    />
                  </label>
                </div>

                {seg.words && seg.words.length > 0 ? (
                  <div className="flex flex-wrap gap-1 leading-relaxed">
                    {seg.words.map((w, wIdx) => {
                      const key = `${seg.id}-${wIdx}`;
                      const isEditing = editingKey === key;
                      const isWordActive = currentTime >= w.start && currentTime <= w.end;
                      const isWordSelected =
                        selectedSegmentId === seg.id && selectedWordIdx === wIdx;

                      if (isEditing) {
                        return (
                          <input
                            key={key}
                            autoFocus
                            value={editValue}
                            onClick={(e) => e.stopPropagation()}
                            onChange={(e) => setEditValue(e.target.value)}
                            onBlur={() => commitWordEdit(seg.id, wIdx)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") commitWordEdit(seg.id, wIdx);
                              if (e.key === "Escape") setEditingKey(null);
                            }}
                            className="bg-black/60 border border-[#f5b942] rounded-lg px-2 py-0.5 text-xs text-[#f5f5f7] w-24 focus:outline-none"
                          />
                        );
                      }

                      return (
                        <button
                          key={key}
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectWord(seg.id, wIdx, w.start);
                          }}
                          onDoubleClick={(e) => {
                            e.stopPropagation();
                            setEditingKey(key);
                            setEditValue(w.word.trim());
                          }}
                          title={`${w.start.toFixed(2)}s–${w.end.toFixed(2)}s (click to seek · double-click to edit)`}
                          className={`px-1.5 py-0.5 rounded-lg text-xs transition-all cursor-pointer ${
                            isWordSelected
                              ? "bg-amber-400/25 text-amber-100 ring-1 ring-amber-300/60"
                              : isWordActive
                              ? "liquid-pill-accent font-semibold"
                              : "text-[#e7e9ee] hover:bg-white/[0.09]"
                          }`}
                        >
                          {w.word.trim()}
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <p className="text-xs text-[#e7e9ee]">{seg.text}</p>
                )}
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
