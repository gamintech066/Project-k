"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Clock,
  Film,
  FolderOpen,
  Plus,
  Search,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  CaptionPreset,
  MediaAsset,
  StudioProject,
  SystemOverviewResponse,
} from "@/lib/types";

function formatRelativeDate(iso?: string): string {
  if (!iso) return "Recently";
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "Recently";
  }
}

function formatDuration(sec?: number | null): string {
  if (!sec || !Number.isFinite(sec)) return "—";
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function HomeHub() {
  const router = useRouter();
  const [projects, setProjects] = useState<StudioProject[]>([]);
  const [mediaList, setMediaList] = useState<MediaAsset[]>([]);
  const [presets, setPresets] = useState<CaptionPreset[]>([]);
  const [overview, setOverview] = useState<SystemOverviewResponse | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadHub = useCallback(async () => {
    try {
      const [projs, media, prs, ov] = await Promise.all([
        api.listProjects().catch(() => []),
        api.listMedia().catch(() => []),
        api.listPresets().catch(() => []),
        api.getHardwareOverview(false).catch(() => null),
      ]);
      setProjects(projs);
      setMediaList(media);
      setPresets(prs);
      if (ov) setOverview(ov);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHub();
  }, [loadHub]);

  const handleCreateFromUpload = async (file: File | undefined) => {
    if (!file) return;
    setCreating(true);
    setErrorMsg(null);
    try {
      const asset = await api.uploadMedia(file);
      const cleanName = asset.original_name.replace(/\.[^.]+$/, "") || "New Project";
      const created = await api.saveProject({
        name: cleanName,
        media_filename: asset.filename,
        media_info: asset.media_info,
        segments: [],
        trim_start: 0,
        trim_end: Number(asset.media_info?.duration || 0),
        aspect_ratio: "source",
        crop_x_ratio: 0.5,
      });
      router.push(`/studio/?project=${encodeURIComponent(created.id)}`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create project");
      setCreating(false);
    }
  };

  const handleDeleteProject = async (id: string, name: string) => {
    if (!window.confirm(`Delete project "${name}"? Your original uploaded media file will be preserved.`)) {
      return;
    }
    try {
      await api.deleteProject(id);
      setProjects((prev) => prev.filter((p) => p.id !== id));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to delete project");
    }
  };

  const filteredProjects = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return projects;
    return projects.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        (p.media_filename ?? "").toLowerCase().includes(q)
    );
  }, [projects, searchQuery]);

  return (
    <div className="space-y-6 pb-8">
      {/* Hero / Workspace Launcher */}
      <section className="liquid-glass rounded-3xl p-6 md:p-7 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
        <div className="space-y-3 max-w-2xl">
          <div className="flex items-center gap-3">
            <img
              src="/logo.png"
              alt="Project K"
              className="h-10 w-10 rounded-xl object-cover border border-white/[0.16] shadow-lg"
            />
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-[#f5f5f7]">
                Project K Studio
              </h1>
              <p className="text-xs text-[#a1a7b3]">
                Local-first AI video production · Adapts automatically to your CPU, GPU, and memory.
              </p>
            </div>
          </div>

          {overview ? (
            <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] font-mono">
              <Link
                href="/settings/system/"
                className="px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.1] text-[#d4d8df] inline-flex items-center gap-1.5"
              >
                <SlidersHorizontal className="w-3 h-3 text-[#f5b942]" />
                {overview.recommendation.mode_resolved} ·{" "}
                {overview.recommendation.transcription.model} ·{" "}
                {overview.recommendation.encoding.encoder}
              </Link>
              <span className="px-3 py-1 rounded-full bg-white/[0.04] border border-white/[0.08] text-[#a1a7b3]">
                {overview.hardware.cpu.physical_cores}C/{overview.hardware.cpu.logical_threads}T ·{" "}
                {overview.hardware.memory.available_mb} MB free RAM
              </span>
            </div>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label className="px-4 py-2.5 rounded-full liquid-pill-accent text-xs font-semibold inline-flex items-center gap-2 cursor-pointer active:scale-95 transition-transform">
            <Plus className="w-4 h-4" />
            {creating ? "Creating Project..." : "New Project from Video"}
            <input
              type="file"
              accept="video/*,audio/*"
              className="hidden"
              disabled={creating}
              onChange={(e) => handleCreateFromUpload(e.target.files?.[0])}
            />
          </label>

          <Link
            href="/studio/"
            className="px-4 py-2.5 rounded-full liquid-pill hover:bg-white/[0.12] text-xs font-medium text-[#f5f5f7] inline-flex items-center gap-1.5"
          >
            Open Editor
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </section>

      {errorMsg ? (
        <div className="rounded-2xl border border-red-400/35 bg-red-500/15 px-4 py-3 text-xs text-red-200">
          {errorMsg}
        </div>
      ) : null}

      {/* All Projects Grid */}
      <section className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-2">
            <FolderOpen className="w-4 h-4 text-[#f5b942]" />
            <h2 className="text-sm font-semibold text-[#f5f5f7]">
              Your Projects ({projects.length})
            </h2>
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-[#6e7482] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search projects..."
              className="w-full bg-black/35 border border-white/[0.1] focus:border-white/25 rounded-full pl-8 pr-3 py-1.5 text-xs text-[#f5f5f7] focus:outline-none"
            />
          </div>
        </div>

        {loading ? (
          <div className="liquid-glass rounded-2xl p-8 text-xs text-[#a1a7b3]">
            Loading your workspace projects...
          </div>
        ) : filteredProjects.length === 0 ? (
          <div className="liquid-glass rounded-2xl p-8 text-center space-y-3">
            <p className="text-sm font-medium text-[#e7e9ee]">
              {searchQuery ? "No matching projects found" : "No saved projects yet"}
            </p>
            <p className="text-xs text-[#6e7482] max-w-md mx-auto">
              Upload a video or audio recording to create your first Project K editing workspace with word-level transcription and caption styling.
            </p>
            <label className="inline-flex items-center gap-2 px-4 py-2 rounded-full liquid-pill-accent text-xs font-semibold cursor-pointer">
              <Upload className="w-3.5 h-3.5" /> Upload Footage
              <input
                type="file"
                accept="video/*,audio/*"
                className="hidden"
                onChange={(e) => handleCreateFromUpload(e.target.files?.[0])}
              />
            </label>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {filteredProjects.map((proj) => {
              const dur = Number(proj.media_info?.duration || 0);
              const w = proj.media_info?.width;
              const h = proj.media_info?.height;
              return (
                <div
                  key={proj.id}
                  className="liquid-glass rounded-2xl p-4 flex flex-col justify-between gap-4 hover:border-white/20 transition-colors"
                >
                  <div className="space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h3 className="text-sm font-semibold text-[#f5f5f7] truncate">
                          {proj.name}
                        </h3>
                        <p className="text-[11px] font-mono text-[#6e7482] truncate mt-0.5">
                          {proj.media_filename || "No media attached"}
                        </p>
                      </div>
                      <button
                        onClick={() => handleDeleteProject(proj.id, proj.name)}
                        title="Delete project"
                        className="p-1.5 rounded-full hover:bg-red-500/15 text-[#6e7482] hover:text-red-300 cursor-pointer shrink-0"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    <div className="flex flex-wrap gap-1.5 text-[10px] font-mono">
                      <span className="px-2 py-0.5 rounded-full bg-white/[0.05] border border-white/[0.08] text-[#d4d8df]">
                        {formatDuration(dur)}
                      </span>
                      {w && h ? (
                        <span className="px-2 py-0.5 rounded-full bg-white/[0.05] border border-white/[0.08] text-[#a1a7b3]">
                          {w}×{h}
                        </span>
                      ) : null}
                      <span className="px-2 py-0.5 rounded-full bg-amber-400/10 border border-amber-300/25 text-amber-200">
                        {proj.segments?.length ?? 0} captions
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-white/[0.05] border border-white/[0.08] text-[#a1a7b3]">
                        {proj.aspect_ratio || "source"}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t border-white/[0.07]">
                    <span className="text-[11px] text-[#6e7482] inline-flex items-center gap-1">
                      <Clock className="w-3 h-3" />
                      {formatRelativeDate(proj.updated_at)}
                    </span>

                    <Link
                      href={`/studio/?project=${encodeURIComponent(proj.id)}`}
                      className="px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.14] text-xs font-medium text-[#f5f5f7] inline-flex items-center gap-1"
                    >
                      Open <ArrowRight className="w-3 h-3" />
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Quick Workflows + Source Media + Caption Styles */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5 liquid-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#a1a7b3] flex items-center gap-1.5">
            <Film className="w-3.5 h-3.5 text-[#f5b942]" /> Source Media Library ({mediaList.length})
          </h2>
          {mediaList.length === 0 ? (
            <p className="text-xs text-[#6e7482]">
              Uploaded videos and audio clips will appear here for one-click reuse across projects.
            </p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
              {mediaList.map((m) => (
                <Link
                  key={m.filename}
                  href={`/studio/?media=${encodeURIComponent(m.filename)}`}
                  className="flex items-center justify-between gap-3 liquid-glass-subtle hover:border-white/20 rounded-xl px-3 py-2 text-xs transition-colors"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-[#f5f5f7] truncate">{m.original_name}</div>
                    <div className="text-[10px] font-mono text-[#6e7482]">
                      {(m.size_bytes / (1024 * 1024)).toFixed(1)} MB ·{" "}
                      {formatDuration(m.media_info?.duration)}
                      {m.media_info?.width ? ` · ${m.media_info.width}×${m.media_info.height}` : ""}
                    </div>
                  </div>
                  <span className="text-[11px] text-[#f5b942] shrink-0">Edit →</span>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-7 liquid-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[#a1a7b3] flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-[#f5b942]" /> Caption Variations & Quick Formats
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {presets.slice(0, 8).map((p) => (
              <Link
                key={p.id}
                href={`/studio/?preset=${encodeURIComponent(p.id)}`}
                className="liquid-glass-subtle hover:border-white/25 rounded-xl p-2.5 transition-colors"
              >
                <div
                  style={{
                    fontFamily: p.style.font_family,
                    color: p.style.text_color,
                    fontStyle: p.style.italic ? "italic" : "normal",
                  }}
                  className="text-xs font-semibold truncate"
                >
                  Aa{" "}
                  <span style={{ color: p.style.highlight_color }}>
                    {p.style.text_transform === "uppercase" ? "WORD" : "Word"}
                  </span>
                </div>
                <div className="text-[10px] text-[#a1a7b3] truncate mt-1">{p.name}</div>
              </Link>
            ))}
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            <Link
              href="/studio/?aspect=9:16"
              className="px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.12] text-[11px] text-[#d4d8df]"
            >
              Start Vertical 9:16 Reel →
            </Link>
            <Link
              href="/studio/?aspect=1:1"
              className="px-3 py-1 rounded-full liquid-pill hover:bg-white/[0.12] text-[11px] text-[#d4d8df]"
            >
              Start Square 1:1 Post →
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
