"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Gauge,
  HardDrive,
  Monitor,
  RefreshCw,
  Sparkles,
  Wrench,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  AutoOptimizePlanResponse,
  ExportProfileId,
  ProcessingMode,
  ResourceSnapshot,
  SystemOverviewResponse,
  SystemPreferences,
  WhisperModelSize,
} from "@/lib/types";

const MODEL_OPTIONS: Array<{ value: WhisperModelSize; label: string; sizeHint: string }> = [
  { value: "tiny", label: "tiny (Multilingual)", sizeHint: "~75 MB download · ~240 MB RAM" },
  { value: "base", label: "base (Multilingual)", sizeHint: "~145 MB download · ~400 MB RAM" },
  { value: "small", label: "small (Multilingual)", sizeHint: "~485 MB download · ~1.35 GB RAM" },
  { value: "medium", label: "medium (Multilingual)", sizeHint: "~1.52 GB download · ~2.7 GB RAM" },
  { value: "large-v3", label: "large-v3 (Multilingual)", sizeHint: "~3.08 GB download · ~4.8 GB RAM" },
];

const EXPORT_PROFILES: Array<{ value: ExportProfileId; label: string }> = [
  { value: "draft_fast", label: "Draft Fast (720p · CRF 26)" },
  { value: "balanced_creator", label: "Balanced Creator (1080p · CRF 21)" },
  { value: "high_quality_1080p", label: "High Quality 1080p (CRF 18)" },
  { value: "max_quality_4k", label: "Max Quality 4K (2160p when supported)" },
];

export function SystemSettingsView() {
  const [overview, setOverview] = useState<SystemOverviewResponse | null>(null);
  const [resources, setResources] = useState<ResourceSnapshot | null>(null);
  const [prefs, setPrefs] = useState<SystemPreferences | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [benchmarking, setBenchmarking] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [optPlan, setOptPlan] = useState<AutoOptimizePlanResponse | null>(null);
  const [confirmDownloadCheck, setConfirmDownloadCheck] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadAll = useCallback(async (refresh = false) => {
    try {
      const [ov, res] = await Promise.all([
        api.getHardwareOverview(refresh),
        api.getResources(),
      ]);
      setOverview(ov);
      setPrefs(ov.preferences);
      setResources(res);
      setErrorMessage(null);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to inspect hardware");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll(false);
    const timer = setInterval(async () => {
      try {
        setResources(await api.getResources());
      } catch {
        // Ignore transient poll failures
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [loadAll]);

  const handleSavePrefs = async (nextPrefs: SystemPreferences) => {
    setSaving(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await api.updatePreferences(nextPrefs);
      setPrefs(res.preferences);
      setOverview((prev) =>
        prev
          ? { ...prev, preferences: res.preferences, recommendation: res.recommendation }
          : prev
      );
      setStatusMessage("Processing preferences updated.");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to save preferences");
    } finally {
      setSaving(false);
    }
  };

  const handleRecheckGpu = async () => {
    setSaving(true);
    setErrorMessage(null);
    try {
      const res = await api.recheckGpu();
      setOverview((prev) =>
        prev
          ? { ...prev, hardware: res.hardware, recommendation: res.recommendation }
          : prev
      );
      setStatusMessage("GPU and CUDA capabilities re-evaluated.");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "GPU recheck failed");
    } finally {
      setSaving(false);
    }
  };

  const handleRunBenchmarks = async () => {
    setBenchmarking(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await api.benchmarkEncoders();
      setOverview((prev) =>
        prev
          ? { ...prev, benchmarks: res.benchmarks, recommendation: res.recommendation }
          : prev
      );
      setStatusMessage("Encoder micro-benchmarks completed on live hardware.");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Benchmark failed");
    } finally {
      setBenchmarking(false);
    }
  };

  const handleAutoOptimizePlan = async () => {
    setOptimizing(true);
    setErrorMessage(null);
    setStatusMessage(null);
    setConfirmDownloadCheck(false);
    try {
      const plan = await api.planAutoOptimize(true);
      setOptPlan(plan);
      setOverview((prev) =>
        prev ? { ...prev, hardware: plan.hardware, benchmarks: plan.benchmarks } : prev
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Auto Optimize inspection failed");
    } finally {
      setOptimizing(false);
    }
  };

  const handleConfirmAutoOptimize = async () => {
    if (!optPlan) return;
    setOptimizing(true);
    setErrorMessage(null);
    try {
      const res = await api.applyAutoOptimize({
        confirm_large_download: confirmDownloadCheck,
        confirm_disk_usage: confirmDownloadCheck,
      });
      setPrefs(res.preferences);
      setOverview((prev) =>
        prev
          ? { ...prev, preferences: res.preferences, recommendation: res.recommendation }
          : prev
      );
      setOptPlan(null);
      setStatusMessage("Auto Optimize applied verified settings for this machine.");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to apply Auto Optimize");
    } finally {
      setOptimizing(false);
    }
  };

  if (loading || !overview || !prefs) {
    return (
      <div className="liquid-glass rounded-2xl p-8 text-sm text-[#a1a7b3]">
        Inspecting local machine hardware, memory headroom, and FFmpeg encoders...
      </div>
    );
  }

  const { hardware, recommendation, benchmarks } = overview;

  return (
    <div className="space-y-5">
      {/* Header + Auto Optimize CTA */}
      <div className="liquid-glass rounded-2xl p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[#f5f5f7]">
            System & Performance
          </h1>
          <p className="text-xs text-[#a1a7b3] mt-1">
            Hardware-adaptive configuration for transcription, video rendering, and memory safety.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={handleRecheckGpu}
            disabled={saving || optimizing}
            className="px-3.5 py-2 rounded-full liquid-pill hover:bg-white/[0.1] text-xs font-medium text-[#f5f5f7] inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Recheck Hardware
          </button>

          <button
            onClick={handleAutoOptimizePlan}
            disabled={optimizing || benchmarking}
            className="px-4 py-2 rounded-full liquid-pill-accent text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {optimizing ? "Inspecting & Benchmarking..." : "Auto Optimize"}
          </button>
        </div>
      </div>

      {errorMessage ? (
        <div className="rounded-2xl border border-red-400/35 bg-red-500/15 backdrop-blur-md text-red-200 px-4 py-3 text-xs flex items-center gap-2">
          <XCircle className="w-4 h-4 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      ) : null}

      {statusMessage ? (
        <div className="rounded-2xl border border-emerald-400/35 bg-emerald-500/15 backdrop-blur-md text-emerald-200 px-4 py-3 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusMessage}</span>
        </div>
      ) : null}

      {optPlan ? (
        <section className="liquid-glass rounded-2xl border-amber-300/40 p-5 space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="text-sm font-semibold text-[#f5f5f7]">
                Auto Optimize Recommendation
              </h2>
              <p className="text-xs text-[#a1a7b3] mt-0.5">
                Based on live system inspection and safe capability checks on this machine.
              </p>
            </div>
            <button
              onClick={() => setOptPlan(null)}
              className="text-xs text-[#a1a7b3] hover:text-[#f5f5f7] cursor-pointer"
            >
              Dismiss
            </button>
          </div>

          <ul className="space-y-1.5 text-xs font-mono text-[#e7e9ee] bg-black/35 border border-white/[0.08] rounded-xl p-3">
            {optPlan.changes_summary.map((line, i) => (
              <li key={i}>• {line}</li>
            ))}
          </ul>

          <div className="space-y-1 text-xs text-[#a1a7b3]">
            {optPlan.recommended.transcription.reasons.map((r, i) => (
              <p key={`mr-${i}`}>— {r}</p>
            ))}
            {optPlan.recommended.encoding.reasons.map((r, i) => (
              <p key={`er-${i}`}>— {r}</p>
            ))}
          </div>

          {optPlan.requires_confirmation ? (
            <div className="border border-amber-400/35 bg-amber-500/10 rounded-xl p-3 space-y-2">
              <div className="text-xs font-medium text-amber-200 flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4" />
                Confirmation required before applying
              </div>
              <ul className="text-xs text-amber-100/90 space-y-1">
                {optPlan.confirmation_reasons.map((reason, idx) => (
                  <li key={idx}>• {reason}</li>
                ))}
              </ul>
              <label className="flex items-center gap-2 text-xs text-[#f5f5f7] pt-1 cursor-pointer">
                <input
                  type="checkbox"
                  checked={confirmDownloadCheck}
                  onChange={(e) => setConfirmDownloadCheck(e.target.checked)}
                />
                I confirm downloading the recommended model / using the required disk space.
              </label>
            </div>
          ) : null}

          <div className="flex items-center justify-end gap-2">
            <button
              onClick={() => setOptPlan(null)}
              className="px-3.5 py-1.5 rounded-full liquid-pill text-xs text-[#a1a7b3] hover:text-[#f5f5f7] cursor-pointer"
            >
              Cancel
            </button>
            <button
              onClick={handleConfirmAutoOptimize}
              disabled={
                optimizing || (optPlan.requires_confirmation && !confirmDownloadCheck)
              }
              className="px-4 py-1.5 rounded-full liquid-pill-accent text-xs font-semibold disabled:opacity-40 cursor-pointer"
            >
              Apply Recommended Settings
            </button>
          </div>
        </section>
      ) : null}

      {hardware.warnings.length > 0 ? (
        <section className="rounded-2xl border border-amber-400/25 bg-amber-500/[0.07] backdrop-blur-md p-4 space-y-1.5">
          <div className="text-xs font-semibold text-amber-200 flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5" />
            Hardware & Compatibility Notices
          </div>
          {hardware.warnings.map((w, i) => (
            <p key={i} className="text-xs text-amber-100/80">
              • {w}
            </p>
          ))}
        </section>
      ) : null}

      {/* Live Resource Usage */}
      <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="liquid-glass rounded-2xl p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#6e7482] flex items-center gap-1.5">
            <Gauge className="w-3.5 h-3.5" /> CPU Usage
          </div>
          <div className="text-lg font-mono font-semibold mt-1.5">
            {resources ? `${resources.cpu_percent.toFixed(1)}%` : "—"}
          </div>
          <div className="text-[11px] text-[#a1a7b3] mt-0.5">
            {hardware.cpu.physical_cores}C / {hardware.cpu.logical_threads}T
          </div>
        </div>

        <div className="liquid-glass rounded-2xl p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#6e7482]">
            System Memory
          </div>
          <div className="text-lg font-mono font-semibold mt-1.5">
            {resources ? `${resources.ram_available_mb} MB` : `${hardware.memory.available_mb} MB`}
            <span className="text-xs font-normal text-[#6e7482]"> free</span>
          </div>
          <div className="text-[11px] text-[#a1a7b3] mt-0.5">
            of {hardware.memory.total_mb} MB ({resources?.memory_pressure ?? hardware.memory.pressure_level})
          </div>
        </div>

        <div className="liquid-glass rounded-2xl p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#6e7482]">GPU VRAM</div>
          <div className="text-lg font-mono font-semibold mt-1.5">
            {resources?.gpu_vram_total_mb
              ? `${resources.gpu_vram_free_mb ?? 0} MB`
              : hardware.primary_gpu
              ? `${hardware.primary_gpu.dedicated_vram_mb} MB`
              : "None"}
          </div>
          <div className="text-[11px] text-[#a1a7b3] mt-0.5">
            {hardware.primary_gpu?.cuda_compatible
              ? "CUDA active"
              : hardware.primary_gpu
              ? "CPU fallback active"
              : "CPU-only host"}
          </div>
        </div>

        <div className="liquid-glass rounded-2xl p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#6e7482] flex items-center gap-1.5">
            <HardDrive className="w-3.5 h-3.5" /> Workspace Disk
          </div>
          <div className="text-lg font-mono font-semibold mt-1.5">
            {resources ? `${resources.workspace_free_gb} GB` : `${hardware.workspace_volume?.free_gb ?? 0} GB`}
          </div>
          <div className="text-[11px] text-[#a1a7b3] mt-0.5">
            {hardware.workspace_volume
              ? `${hardware.workspace_volume.mount} (${hardware.workspace_volume.media_type})`
              : "Local storage"}
          </div>
        </div>
      </section>

      {/* Detected Hardware Details */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="liquid-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Cpu className="w-4 h-4 text-[#f5b942]" /> Detected Hardware
          </h2>
          <dl className="grid grid-cols-3 gap-y-2.5 text-xs">
            <dt className="text-[#6e7482]">OS</dt>
            <dd className="col-span-2 font-mono text-[#e7e9ee]">
              {hardware.os.caption} ({hardware.os.version}, {hardware.os.architecture})
            </dd>

            <dt className="text-[#6e7482]">CPU</dt>
            <dd className="col-span-2 font-mono text-[#e7e9ee]">{hardware.cpu.model}</dd>

            <dt className="text-[#6e7482]">ISA Features</dt>
            <dd className="col-span-2 font-mono text-[#a1a7b3]">
              {Object.entries(hardware.cpu.isa_flags)
                .filter(([, v]) => v)
                .map(([k]) => k)
                .join(", ") || "Basic x86-64"}
              {!hardware.cpu.isa_flags.AVX2 ? " · No AVX2" : ""}
            </dd>

            <dt className="text-[#6e7482]">FFmpeg</dt>
            <dd className="col-span-2 font-mono text-[#e7e9ee] break-all">
              {hardware.ffmpeg.installed
                ? hardware.ffmpeg.version?.split("Copyright")[0].trim()
                : "Not installed"}
            </dd>

            <dt className="text-[#6e7482]">Storage</dt>
            <dd className="col-span-2 font-mono text-[#a1a7b3] space-y-0.5">
              {hardware.storage_volumes.map((v) => (
                <div key={v.mount}>
                  {v.mount} {v.media_type} — {v.free_gb} GB free / {v.total_gb} GB
                </div>
              ))}
            </dd>
          </dl>
        </div>

        <div className="liquid-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Monitor className="w-4 h-4 text-[#f5b942]" /> GPU & CUDA Compatibility
          </h2>
          {hardware.gpus.length === 0 ? (
            <p className="text-xs text-[#a1a7b3]">No GPU detected; running in CPU-only mode.</p>
          ) : (
            <div className="space-y-3">
              {hardware.gpus.map((gpu) => (
                <div
                  key={gpu.index}
                  className="liquid-glass-subtle rounded-xl p-3 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#f5f5f7]">{gpu.model}</span>
                    <span
                      className={`px-2.5 py-0.5 rounded-full font-mono text-[11px] border ${
                        gpu.cuda_compatible
                          ? "border-emerald-400/35 bg-emerald-500/15 text-emerald-200"
                          : "border-amber-300/35 bg-amber-400/15 text-amber-200"
                      }`}
                    >
                      {gpu.cuda_compatible ? "CUDA Compatible" : "CUDA Unavailable / Fallback"}
                    </span>
                  </div>
                  <div className="font-mono text-[#a1a7b3]">
                    Dedicated: {gpu.dedicated_vram_mb} MB
                    {gpu.shared_memory_mb ? ` · Shared: ${gpu.shared_memory_mb} MB` : ""}
                    {gpu.driver_version ? ` · Driver: ${gpu.driver_version}` : ""}
                    {gpu.cuda_driver_version ? ` · CUDA Cap: ${gpu.cuda_driver_version}` : ""}
                  </div>
                  <p className="text-[#a1a7b3]">{gpu.cuda_compatibility_reason}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Processing & Model Preferences */}
      <section className="liquid-glass rounded-2xl p-5 space-y-5">
        <div>
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Wrench className="w-4 h-4 text-[#f5b942]" /> Active Runtime Configuration
          </h2>
          <p className="text-xs text-[#a1a7b3] mt-0.5">
            Resolved Mode:{" "}
            <span className="font-mono text-[#f5f5f7]">{recommendation.mode_resolved}</span> ·
            Model:{" "}
            <span className="font-mono text-[#f5f5f7]">
              {recommendation.transcription.model} ({recommendation.transcription.compute_type} /{" "}
              {recommendation.transcription.device})
            </span>{" "}
            · Encoder:{" "}
            <span className="font-mono text-[#f5f5f7]">
              {recommendation.encoding.encoder} ({recommendation.encoding.resolution_cap})
            </span>
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="space-y-1.5">
            <label className="block text-[#a1a7b3] font-medium">Processing Mode</label>
            <select
              value={prefs.processing_mode}
              onChange={(e) =>
                handleSavePrefs({
                  ...prefs,
                  processing_mode: e.target.value as ProcessingMode,
                })
              }
              className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-3 py-2 text-[#f5f5f7]"
            >
              <option value="AUTO">AUTO (Best verified hardware)</option>
              <option value="LOCAL_CPU">LOCAL CPU</option>
              <option value="LOCAL_GPU">LOCAL GPU (with safe fallback)</option>
              <option value="REMOTE_CLOUD">REMOTE CLOUD (Provider stub)</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="block text-[#a1a7b3] font-medium">Transcription Model</label>
            <select
              value={prefs.model_override ?? "auto"}
              onChange={(e) => {
                const v = e.target.value;
                handleSavePrefs({
                  ...prefs,
                  model_override: v === "auto" ? null : (v as WhisperModelSize),
                });
              }}
              className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-3 py-2 text-[#f5f5f7]"
            >
              <option value="auto">Automatic (Hardware recommended)</option>
              {MODEL_OPTIONS.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label} — {m.sizeHint}
                </option>
              ))}
            </select>
            {recommendation.transcription.requires_download_confirmation ? (
              <div className="text-[11px] text-amber-200 flex items-center justify-between gap-2 pt-1">
                <span>
                  Needs ~{recommendation.transcription.estimated_download_mb} MB download confirmation
                </span>
                <button
                  onClick={() =>
                    handleSavePrefs({
                      ...prefs,
                      confirmed_large_downloads: Array.from(
                        new Set([
                          ...prefs.confirmed_large_downloads,
                          recommendation.transcription.model,
                        ])
                      ),
                    })
                  }
                  className="underline text-[#f5b942] cursor-pointer"
                >
                  Confirm Download
                </button>
              </div>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <label className="block text-[#a1a7b3] font-medium">Export Profile</label>
            <select
              value={prefs.export_profile}
              onChange={(e) =>
                handleSavePrefs({
                  ...prefs,
                  export_profile: e.target.value as ExportProfileId,
                })
              }
              className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-3 py-2 text-[#f5f5f7]"
            >
              {EXPORT_PROFILES.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="space-y-1.5">
            <label className="block text-[#a1a7b3] font-medium">Video Encoder</label>
            <select
              value={prefs.encoder_override ?? "auto"}
              onChange={(e) =>
                handleSavePrefs({
                  ...prefs,
                  encoder_override: e.target.value === "auto" ? null : e.target.value,
                })
              }
              className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-3 py-2 text-[#f5f5f7]"
            >
              <option value="auto">Automatic (Benchmarked fastest)</option>
              <option value="libx264">libx264 (CPU Reliable)</option>
              <option value="h264_nvenc">h264_nvenc (NVIDIA)</option>
              <option value="h264_qsv">h264_qsv (Intel Quick Sync)</option>
              <option value="h264_amf">h264_amf (AMD AMF)</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <label className="block text-[#a1a7b3] font-medium">
              CPU Threads ({recommendation.cpu_threads} active)
            </label>
            <input
              type="number"
              min={1}
              max={hardware.cpu.logical_threads}
              value={prefs.cpu_threads_override ?? recommendation.cpu_threads}
              onChange={(e) =>
                handleSavePrefs({
                  ...prefs,
                  cpu_threads_override: Number(e.target.value) || null,
                })
              }
              className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-3 py-2 text-[#f5f5f7] font-mono"
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-[#a1a7b3] font-medium">
              Max Concurrent Heavy Jobs ({recommendation.max_concurrent_jobs} active)
            </label>
            <input
              type="number"
              min={1}
              max={4}
              value={prefs.max_concurrent_jobs_override ?? recommendation.max_concurrent_jobs}
              onChange={(e) =>
                handleSavePrefs({
                  ...prefs,
                  max_concurrent_jobs_override: Number(e.target.value) || null,
                })
              }
              className="w-full bg-black/40 border border-white/[0.1] rounded-xl px-3 py-2 text-[#f5f5f7] font-mono"
            />
          </div>
        </div>
      </section>

      {/* Encoder Benchmark Matrix */}
      <section className="liquid-glass rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold">FFmpeg Encoder Capability Benchmarks</h2>
            <p className="text-xs text-[#a1a7b3] mt-0.5">
              Project K tests candidate encoders with real frames rather than assuming hardware encoding works.
            </p>
          </div>
          <button
            onClick={handleRunBenchmarks}
            disabled={benchmarking || !hardware.ffmpeg.installed}
            className="px-3.5 py-1.5 rounded-full liquid-pill hover:bg-white/[0.12] text-xs font-medium text-[#f5f5f7] disabled:opacity-40 cursor-pointer"
          >
            {benchmarking ? "Benchmarking..." : "Run Safe Benchmark"}
          </button>
        </div>

        {benchmarks.length === 0 ? (
          <p className="text-xs text-[#a1a7b3]">
            No encoder benchmark run yet. Click &ldquo;Run Safe Benchmark&rdquo; or &ldquo;Auto Optimize&rdquo; to test real encoders on this machine.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-white/[0.08] text-[#6e7482]">
                  <th className="py-2 pr-4 font-medium">Encoder</th>
                  <th className="py-2 pr-4 font-medium">Type</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 pr-4 font-medium">Speed</th>
                  <th className="py-2 font-medium">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06] font-mono">
                {benchmarks.map((b) => (
                  <tr key={b.encoder}>
                    <td className="py-2 pr-4 text-[#f5f5f7]">{b.encoder}</td>
                    <td className="py-2 pr-4 text-[#a1a7b3]">
                      {b.is_hardware ? `Hardware (${b.vendor})` : "CPU"}
                    </td>
                    <td className="py-2 pr-4">
                      {b.supported ? (
                        <span className="text-emerald-300">Verified</span>
                      ) : (
                        <span className="text-red-300">Unsupported</span>
                      )}
                    </td>
                    <td className="py-2 pr-4 text-[#e7e9ee]">
                      {b.fps ? `${b.fps.toFixed(1)} fps` : "—"}
                    </td>
                    <td className="py-2 text-[#a1a7b3] font-sans">
                      {b.error || (b.duration_ms ? `30 frames in ${b.duration_ms} ms` : "OK")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
