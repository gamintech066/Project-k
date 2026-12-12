"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Eye, EyeOff, FolderOpen, Save, SlidersHorizontal, Upload } from "lucide-react";
import { api } from "@/lib/api";
import type {
  AspectRatioOption,
  CaptionPreset,
  CaptionStyle,
  JobInfo,
  MediaAsset,
  StudioProject,
  SystemOverviewResponse,
  TranscriptSegment,
  WaveformData,
} from "@/lib/types";
import { InspectorPanel } from "./studio/InspectorPanel";
import { TimelineTrack } from "./studio/TimelineTrack";
import { TranscriptPanel } from "./studio/TranscriptPanel";
import { VideoCanvas } from "./studio/VideoCanvas";

const DEFAULT_STYLE: CaptionStyle = {
  font_family: "Arial",
  font_weight: 700,
  font_size: 54,
  italic: false,
  text_transform: "none",
  letter_spacing: 0,
  text_color: "#FFFFFF",
  highlight_color: "#F5B942",
  active_word_bg_color: null,
  background_color: "#0B0C0E",
  background_opacity: 0.72,
  outline_color: "#000000",
  outline_width: 2.5,
  shadow_depth: 1.5,
  position: "bottom",
  alignment: "center",
  margin_v: 84,
  animation: "karaoke_highlight",
};

export function StudioWorkspace() {
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const [overview, setOverview] = useState<SystemOverviewResponse | null>(null);
  const [presets, setPresets] = useState<CaptionPreset[]>([]);
  const [mediaList, setMediaList] = useState<MediaAsset[]>([]);
  const [projects, setProjects] = useState<StudioProject[]>([]);

  const [projectId, setProjectId] = useState<string | null>(null);
  const [projectName, setProjectName] = useState("Untitled Project");
  const [activeMedia, setActiveMedia] = useState<MediaAsset | null>(null);
  const [waveform, setWaveform] = useState<WaveformData | null>(null);

  const [segments, setSegments] = useState<TranscriptSegment[]>([]);
  const [captionStyle, setCaptionStyle] = useState<CaptionStyle>(DEFAULT_STYLE);
  const [aspectRatio, setAspectRatio] = useState<AspectRatioOption>("source");
  const [cropXRatio, setCropXRatio] = useState(0.5);
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(0);
  const [showCaptions, setShowCaptions] = useState(true);
  const [burnSubtitles, setBurnSubtitles] = useState(true);

  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [muted, setMuted] = useState(false);

  const [selectedSegmentId, setSelectedSegmentId] = useState<number | null>(null);
  const [selectedWordIdx, setSelectedWordIdx] = useState<number | null>(null);
  const [inspectorTab, setInspectorTab] = useState<"style" | "timing" | "export" | "queue">("style");
  const [language, setLanguage] = useState("auto");

  const [jobs, setJobs] = useState<JobInfo[]>([]);
  const [cancellingIds, setCancellingIds] = useState<Record<string, boolean>>({});
  const [uploading, setUploading] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadedJobIdsRef = useRef<Set<string>>(new Set());

  const loadMediaWaveform = useCallback(async (filename: string) => {
    try {
      const wf = await api.getWaveform(filename, 220);
      setWaveform(wf);
    } catch {
      setWaveform(null);
    }
  }, []);

  const selectMediaAsset = useCallback(
    async (asset: MediaAsset, matchedJobs?: JobInfo[]) => {
      setActiveMedia(asset);
      setProjectName(asset.original_name.replace(/\.[^.]+$/, ""));
      setProjectId(null);
      setCurrentTime(0);
      setIsPlaying(false);
      const probedDur = Number(asset.media_info?.duration || 0);
      setDuration(probedDur);
      setTrimStart(0);
      setTrimEnd(probedDur);
      setSelectedSegmentId(null);
      setSelectedWordIdx(null);
      setSegments([]);
      loadMediaWaveform(asset.filename);

      // Bind latest completed transcription matching THIS exact media file
      const jobPool = matchedJobs ?? jobs;
      const matchingTx = jobPool.find(
        (j) =>
          j.kind === "transcription" &&
          j.status === "completed" &&
          j.result &&
          (j.result.media_filename === asset.filename ||
            (j.source_path && j.source_path.endsWith(asset.filename))) &&
          Array.isArray(j.result.segments)
      );
      if (matchingTx && matchingTx.result) {
        loadedJobIdsRef.current.add(matchingTx.id);
        setSegments(matchingTx.result.segments as TranscriptSegment[]);
      }
    },
    [jobs, loadMediaWaveform]
  );

  // Initial load: hardware overview, presets, projects, uploaded media, jobs
  useEffect(() => {
    Promise.all([
      api.getHardwareOverview(false).catch(() => null),
      api.listPresets().catch(() => []),
      api.listMedia().catch(() => []),
      api.listProjects().catch(() => []),
      api.listJobs().catch(() => []),
    ]).then(([ov, prs, media, projs, jobList]) => {
      if (ov) setOverview(ov);
      setPresets(prs);
      setMediaList(media);
      setProjects(projs);
      setJobs(jobList);

      const params =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search)
          : new URLSearchParams();
      const qProject = params.get("project");
      const qMedia = params.get("media");
      const qPreset = params.get("preset");
      const qAspect = params.get("aspect") as AspectRatioOption | null;

      const requestedProj = qProject
        ? projs.find((p) => p.id === qProject)
        : undefined;
      const requestedMedia = qMedia
        ? media.find((m) => m.filename === qMedia)
        : undefined;

      if (requestedMedia) {
        selectMediaAsset(requestedMedia, jobList);
      } else {
        const targetProj = requestedProj ?? projs[0];
        if (targetProj && targetProj.media_filename) {
          const mf = targetProj.media_filename;
          const m: MediaAsset = media.find((x) => x.filename === mf) ?? {
            filename: mf,
            original_name: targetProj.name,
            size_bytes: 0,
            media_info: targetProj.media_info ?? {},
          };
          setProjectId(targetProj.id);
          setProjectName(targetProj.name);
          setActiveMedia(m);
          const dur = Number(m.media_info?.duration || 0);
          setDuration(dur);
          setTrimStart(targetProj.trim_start ?? 0);
          setTrimEnd(targetProj.trim_end ?? dur);
          setSegments(targetProj.segments ?? []);
          setCaptionStyle(targetProj.caption_style ?? DEFAULT_STYLE);
          setAspectRatio(targetProj.aspect_ratio ?? "source");
          setCropXRatio(targetProj.crop_x_ratio ?? 0.5);
          loadMediaWaveform(m.filename);
        } else if (media.length > 0) {
          selectMediaAsset(media[0], jobList);
        }
      }

      if (qPreset) {
        const presetMatch = prs.find((p) => p.id === qPreset);
        if (presetMatch) setCaptionStyle(presetMatch.style);
      }
      if (qAspect && ["source", "16:9", "9:16", "1:1", "4:5"].includes(qAspect)) {
        setAspectRatio(qAspect);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Poll live job statuses and bind newly completed transcription for activeMedia
  const refreshJobs = useCallback(async () => {
    try {
      const list = await api.listJobs();
      setJobs(list);
      if (activeMedia) {
        const latestTx = list.find(
          (j) =>
            j.kind === "transcription" &&
            j.status === "completed" &&
            !loadedJobIdsRef.current.has(j.id) &&
            j.result &&
            (j.result.media_filename === activeMedia.filename ||
              (j.source_path && j.source_path.endsWith(activeMedia.filename))) &&
            Array.isArray(j.result.segments)
        );
        if (latestTx && latestTx.result) {
          loadedJobIdsRef.current.add(latestTx.id);
          setSegments(latestTx.result.segments as TranscriptSegment[]);
          setStatusNotice("Transcription complete; word timestamps loaded.");
        }
      }
    } catch {
      // Ignore transient poll failures
    }
  }, [activeMedia]);

  useEffect(() => {
    const timer = setInterval(refreshJobs, 2000);
    return () => clearInterval(timer);
  }, [refreshJobs]);

  const seekTo = useCallback((sec: number) => {
    const clamped = Math.max(0, duration > 0 ? Math.min(sec, duration) : sec);
    setCurrentTime(clamped);
    if (videoRef.current) {
      videoRef.current.currentTime = clamped;
    }
  }, [duration]);

  const togglePlay = useCallback(() => {
    const vid = videoRef.current;
    if (!vid) return;
    if (vid.paused) {
      if (trimEnd > trimStart && vid.currentTime >= trimEnd) {
        vid.currentTime = trimStart;
      }
      vid.play().catch(() => {});
    } else {
      vid.pause();
    }
  }, [trimStart, trimEnd]);

  // Global keyboard shortcuts (Space play/pause, J/L step 1s) when not typing in an input
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      } else if (e.key.toLowerCase() === "j") {
        e.preventDefault();
        seekTo(currentTime - 1);
      } else if (e.key.toLowerCase() === "l") {
        e.preventDefault();
        seekTo(currentTime + 1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [togglePlay, seekTo, currentTime]);

  const handleUpload = async (file: File | undefined) => {
    if (!file) return;
    setUploading(true);
    setErrorMsg(null);
    setStatusNotice(null);
    try {
      const asset = await api.uploadMedia(file);
      setMediaList((prev) => [asset, ...prev]);
      await selectMediaAsset(asset);
      setStatusNotice(`Uploaded ${asset.original_name}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleTranscribe = async () => {
    if (!activeMedia) return;
    setTranscribing(true);
    setErrorMsg(null);
    setStatusNotice(null);
    try {
      await api.startTranscription({
        media_filename: activeMedia.filename,
        language,
        confirm_large_download: false,
      });
      setInspectorTab("queue");
      await refreshJobs();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Transcription failed to queue");
    } finally {
      setTranscribing(false);
    }
  };

  const handleStartRender = async () => {
    if (!activeMedia) return;
    setErrorMsg(null);
    setStatusNotice(null);
    try {
      await api.startRender({
        media_filename: activeMedia.filename,
        start_sec: trimStart > 0 ? trimStart : undefined,
        end_sec: trimEnd > 0 && trimEnd < duration ? trimEnd : undefined,
        segments,
        burn_subtitles: burnSubtitles && segments.length > 0,
        caption_style: captionStyle,
        aspect_ratio: aspectRatio,
        crop_x_ratio: cropXRatio,
      });
      setInspectorTab("queue");
      await refreshJobs();
      setStatusNotice("Render job queued.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Render failed to queue");
    }
  };

  const handleSaveProject = async () => {
    if (!activeMedia) return;
    setErrorMsg(null);
    try {
      const saved = await api.saveProject({
        id: projectId ?? undefined,
        name: projectName.trim() || activeMedia.original_name,
        media_filename: activeMedia.filename,
        media_info: activeMedia.media_info,
        segments,
        caption_style: captionStyle,
        trim_start: trimStart,
        trim_end: trimEnd,
        aspect_ratio: aspectRatio,
        crop_x_ratio: cropXRatio,
      });
      setProjectId(saved.id);
      setProjects((prev) => [saved, ...prev.filter((p) => p.id !== saved.id)]);
      setStatusNotice(`Saved project "${saved.name}".`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save project");
    }
  };

  const handleLoadProject = (proj: StudioProject) => {
    if (!proj.media_filename) return;
    const asset = mediaList.find((m) => m.filename === proj.media_filename) ?? {
      filename: proj.media_filename,
      original_name: proj.name,
      size_bytes: 0,
      media_info: proj.media_info ?? {},
    };
    setProjectId(proj.id);
    setProjectName(proj.name);
    setActiveMedia(asset);
    const dur = Number(asset.media_info?.duration || 0);
    setDuration(dur);
    setTrimStart(proj.trim_start ?? 0);
    setTrimEnd(proj.trim_end ?? dur);
    setSegments(proj.segments ?? []);
    setCaptionStyle(proj.caption_style ?? DEFAULT_STYLE);
    setAspectRatio(proj.aspect_ratio ?? "source");
    setCropXRatio(proj.crop_x_ratio ?? 0.5);
    loadMediaWaveform(asset.filename);
    setStatusNotice(`Loaded project "${proj.name}".`);
  };

  const handleExportSubtitles = async (fmt: "srt" | "vtt" | "ass") => {
    try {
      const content = await api.exportSubtitleText({
        format: fmt,
        segments,
        caption_style: captionStyle,
        start_sec: trimStart > 0 ? trimStart : undefined,
        end_sec: trimEnd > 0 && trimEnd < duration ? trimEnd : undefined,
      });
      const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${projectName || "captions"}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Subtitle export failed");
    }
  };

  const handleUpdateWordText = (segId: number, wordIdx: number, newText: string) => {
    setSegments((prev) =>
      prev.map((seg) => {
        if (seg.id !== segId) return seg;
        const words = seg.words.map((w, i) => (i === wordIdx ? { ...w, word: newText } : w));
        return { ...seg, words, text: words.map((w) => w.word.trim()).join(" ") };
      })
    );
  };

  const handleNudgeWordTime = (
    segId: number,
    wordIdx: number,
    deltaStart: number,
    deltaEnd: number
  ) => {
    setSegments((prev) =>
      prev.map((seg) => {
        if (seg.id !== segId) return seg;
        const words = seg.words.map((w, i) => {
          if (i !== wordIdx) return w;
          const nextStart = Math.max(0, Number((w.start + deltaStart).toFixed(3)));
          const nextEnd = Math.max(nextStart + 0.05, Number((w.end + deltaEnd).toFixed(3)));
          return { ...w, start: nextStart, end: nextEnd };
        });
        return {
          ...seg,
          words,
          start: words[0]?.start ?? seg.start,
          end: words[words.length - 1]?.end ?? seg.end,
        };
      })
    );
  };

  const handleResizeSegment = (segId: number, nextStart: number, nextEnd: number) => {
    setSegments((prev) =>
      prev.map((seg) =>
        seg.id === segId ? { ...seg, start: nextStart, end: nextEnd } : seg
      )
    );
  };

  const handleNudgeSegmentTime = (segId: number, deltaStart: number, deltaEnd: number) => {
    setSegments((prev) =>
      prev.map((seg) => {
        if (seg.id !== segId) return seg;
        const nextStart = Math.max(0, Number((seg.start + deltaStart).toFixed(2)));
        const nextEnd = Math.max(nextStart + 0.15, Number((seg.end + deltaEnd).toFixed(2)));
        return { ...seg, start: nextStart, end: nextEnd };
      })
    );
  };

  const handleSplitSegmentAtWord = (segId: number, wordIdx: number) => {
    if (wordIdx <= 0) return;
    setSegments((prev) => {
      const next: TranscriptSegment[] = [];
      for (const seg of prev) {
        if (seg.id !== segId || wordIdx >= seg.words.length) {
          next.push(seg);
          continue;
        }
        const leftWords = seg.words.slice(0, wordIdx);
        const rightWords = seg.words.slice(wordIdx);
        next.push({
          id: next.length,
          start: leftWords[0].start,
          end: leftWords[leftWords.length - 1].end,
          text: leftWords.map((w) => w.word.trim()).join(" "),
          speaker: seg.speaker,
          words: leftWords,
        });
        next.push({
          id: next.length,
          start: rightWords[0].start,
          end: rightWords[rightWords.length - 1].end,
          text: rightWords.map((w) => w.word.trim()).join(" "),
          speaker: seg.speaker,
          words: rightWords,
        });
      }
      return next.map((s, idx) => ({ ...s, id: idx }));
    });
  };

  const handleMergeWithNext = (segId: number) => {
    setSegments((prev) => {
      const idx = prev.findIndex((s) => s.id === segId);
      if (idx === -1 || idx >= prev.length - 1) return prev;
      const cur = prev[idx];
      const nxt = prev[idx + 1];
      const mergedWords = [...(cur.words || []), ...(nxt.words || [])];
      const merged: TranscriptSegment = {
        id: cur.id,
        start: cur.start,
        end: nxt.end,
        text: mergedWords.length
          ? mergedWords.map((w) => w.word.trim()).join(" ")
          : `${cur.text} ${nxt.text}`.trim(),
        speaker: cur.speaker ?? nxt.speaker,
        words: mergedWords,
      };
      return [...prev.slice(0, idx), merged, ...prev.slice(idx + 2)].map((s, i) => ({
        ...s,
        id: i,
      }));
    });
  };

  const handleResegment = async (maxWords: number, maxChars: number, pauseGap: number) => {
    try {
      const res = await api.resegmentTranscript({
        segments,
        max_words: maxWords,
        max_chars: maxChars,
        pause_gap_sec: pauseGap,
      });
      setSegments(res.segments);
      setSelectedSegmentId(null);
      setSelectedWordIdx(null);
      setStatusNotice(`Re-segmented into ${res.segments.length} cues.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Re-segmentation failed");
    }
  };

  const selectedSegment = useMemo(
    () => segments.find((s) => s.id === selectedSegmentId) ?? null,
    [segments, selectedSegmentId]
  );

  return (
    <div className="flex-1 min-h-0 flex flex-col p-2.5 gap-2.5">
      {/* Studio Top Bar */}
      <div className="h-11 shrink-0 liquid-glass rounded-2xl px-3.5 flex items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <input
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
            className="bg-black/35 border border-white/[0.1] focus:border-[#f5b942] rounded-xl px-2.5 py-1 text-xs font-medium text-[#f5f5f7] w-40 focus:outline-none"
          />

          <button
            onClick={handleSaveProject}
            disabled={!activeMedia}
            className="px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.12] text-[#e7e9ee] inline-flex items-center gap-1 disabled:opacity-40 cursor-pointer"
          >
            <Save className="w-3 h-3" /> Save
          </button>

          {/* Upload new file */}
          <label className="px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.12] text-[#e7e9ee] inline-flex items-center gap-1 cursor-pointer">
            <Upload className="w-3 h-3" /> {uploading ? "Uploading..." : "Upload"}
            <input
              type="file"
              accept="video/*,audio/*"
              className="hidden"
              onChange={(e) => handleUpload(e.target.files?.[0])}
            />
          </label>

          {/* Switch uploaded media */}
          {mediaList.length > 0 ? (
            <select
              value={activeMedia?.filename ?? ""}
              onChange={(e) => {
                const found = mediaList.find((m) => m.filename === e.target.value);
                if (found) selectMediaAsset(found);
              }}
              className="bg-black/35 border border-white/[0.1] rounded-xl px-2.5 py-1 text-xs text-[#e7e9ee] max-w-[170px]"
            >
              {mediaList.map((m) => (
                <option key={m.filename} value={m.filename}>
                  {m.original_name}
                </option>
              ))}
            </select>
          ) : null}

          {/* Reopen saved project */}
          {projects.length > 0 ? (
            <div className="hidden lg:inline-flex items-center gap-1.5 text-[#a1a7b3]">
              <FolderOpen className="w-3 h-3" />
              <select
                value={projectId ?? ""}
                onChange={(e) => {
                  const found = projects.find((p) => p.id === e.target.value);
                  if (found) handleLoadProject(found);
                }}
                className="bg-black/35 border border-white/[0.1] rounded-xl px-2.5 py-1 text-xs text-[#e7e9ee] max-w-[150px]"
              >
                <option value="">Saved Projects ({projects.length})</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          {errorMsg ? (
            <span className="text-red-300 truncate max-w-xs">{errorMsg}</span>
          ) : statusNotice ? (
            <span className="text-emerald-300 truncate max-w-xs">{statusNotice}</span>
          ) : (
            <span className="hidden xl:inline text-[11px] font-mono text-[#6e7482]">
              Space Play/Pause · J/L ±1s
            </span>
          )}

          <button
            onClick={() => setShowCaptions((v) => !v)}
            className="px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.12] text-[#e7e9ee] inline-flex items-center gap-1 cursor-pointer"
            title="Toggle live caption overlay"
          >
            {showCaptions ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
            Captions
          </button>

          {overview ? (
            <Link
              href="/settings/system"
              className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.1] text-[11px] font-mono text-[#a1a7b3]"
            >
              <SlidersHorizontal className="w-3 h-3 text-[#f5b942]" />
              {overview.recommendation.mode_resolved} · {overview.recommendation.transcription.model} ·{" "}
              {overview.recommendation.encoding.encoder}
            </Link>
          ) : null}
        </div>
      </div>

      {/* Main 3-Area NLE Body: Left Transcript | Center Canvas | Right Contextual Panel */}
      <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 gap-2.5 overflow-hidden">
        <div className="lg:col-span-3 h-full min-h-0 overflow-hidden">
          <TranscriptPanel
            mediaLoaded={Boolean(activeMedia)}
            segments={segments}
            currentTime={currentTime}
            selectedSegmentId={selectedSegmentId}
            selectedWordIdx={selectedWordIdx}
            language={language}
            transcribing={transcribing}
            onLanguageChange={setLanguage}
            onTranscribe={handleTranscribe}
            onSelectWord={(segId, wordIdx, seekTime) => {
              setSelectedSegmentId(segId);
              setSelectedWordIdx(wordIdx);
              setInspectorTab("timing");
              seekTo(seekTime);
            }}
            onSelectSegment={(segId, seekTime) => {
              setSelectedSegmentId(segId);
              setSelectedWordIdx(null);
              seekTo(seekTime);
            }}
            onUpdateWordText={handleUpdateWordText}
            onUpdateSegmentSpeaker={(segId, speaker) =>
              setSegments((prev) =>
                prev.map((s) => (s.id === segId ? { ...s, speaker } : s))
              )
            }
            onResegment={handleResegment}
          />
        </div>

        <div className="lg:col-span-6 h-full min-h-0 overflow-hidden">
          <VideoCanvas
            media={activeMedia}
            currentTime={currentTime}
            duration={duration}
            isPlaying={isPlaying}
            muted={muted}
            aspectRatio={aspectRatio}
            cropXRatio={cropXRatio}
            trimStart={trimStart}
            trimEnd={trimEnd}
            segments={segments}
            captionStyle={captionStyle}
            showCaptions={showCaptions}
            videoRef={videoRef}
            onTimeUpdate={setCurrentTime}
            onDurationLoaded={(dur) => {
              setDuration(dur);
              setTrimEnd((prev) => (prev > 0 ? Math.min(prev, dur) : dur));
            }}
            onPlayingChange={setIsPlaying}
            onTogglePlay={togglePlay}
            onSeek={seekTo}
            onToggleMute={() => setMuted((m) => !m)}
          />
        </div>

        <div className="lg:col-span-3 h-full min-h-0 overflow-hidden">
          <InspectorPanel
            activeTab={inspectorTab}
            onTabChange={setInspectorTab}
            presets={presets}
            captionStyle={captionStyle}
            onStyleChange={setCaptionStyle}
            onSavePreset={async (name) => {
              const id = name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
              const saved = await api.savePreset({
                id,
                name,
                built_in: false,
                style: captionStyle,
              });
              setPresets((prev) => [...prev.filter((p) => p.id !== saved.id), saved]);
              setStatusNotice(`Saved preset "${saved.name}".`);
            }}
            onDeletePreset={async (id) => {
              await api.deletePreset(id);
              setPresets((prev) => prev.filter((p) => p.id !== id));
            }}
            selectedSegment={selectedSegment}
            selectedWordIdx={selectedWordIdx}
            onNudgeWordTime={handleNudgeWordTime}
            onNudgeSegmentTime={handleNudgeSegmentTime}
            onSplitSegmentAtWord={handleSplitSegmentAtWord}
            onMergeWithNext={handleMergeWithNext}
            aspectRatio={aspectRatio}
            cropXRatio={cropXRatio}
            trimStart={trimStart}
            trimEnd={trimEnd}
            burnSubtitles={burnSubtitles}
            onAspectRatioChange={setAspectRatio}
            onCropXChange={setCropXRatio}
            onBurnSubtitlesChange={setBurnSubtitles}
            onStartRender={handleStartRender}
            onExportSubtitles={handleExportSubtitles}
            overview={overview}
            mediaLoaded={Boolean(activeMedia)}
            hasTranscript={segments.length > 0}
            jobs={jobs}
            cancellingIds={cancellingIds}
            onCancelJob={async (jobId) => {
              setCancellingIds((prev) => ({ ...prev, [jobId]: true }));
              try {
                await api.cancelJob(jobId);
                await refreshJobs();
              } finally {
                setCancellingIds((prev) => ({ ...prev, [jobId]: false }));
              }
            }}
          />
        </div>
      </div>

      {/* Bottom Multi-Track Timeline */}
      <TimelineTrack
        duration={duration}
        currentTime={currentTime}
        trimStart={trimStart}
        trimEnd={trimEnd}
        waveform={waveform}
        segments={segments}
        selectedSegmentId={selectedSegmentId}
        onSeek={seekTo}
        onTrimChange={(s, e) => {
          setTrimStart(s);
          setTrimEnd(e);
        }}
        onSelectSegment={(segId, seekTime) => {
          setSelectedSegmentId(segId);
          setSelectedWordIdx(null);
          setInspectorTab("timing");
          seekTo(seekTime);
        }}
        onResizeSegment={handleResizeSegment}
      />
    </div>
  );
}
