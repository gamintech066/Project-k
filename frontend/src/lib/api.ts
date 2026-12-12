import type {
  AspectRatioOption,
  AutoOptimizePlanResponse,
  CaptionPreset,
  CaptionStyle,
  EncoderBenchmarkResult,
  JobInfo,
  MediaAsset,
  OptimizationRecommendation,
  ResourceSnapshot,
  StudioProject,
  SystemOverviewResponse,
  SystemPreferences,
  TranscriptSegment,
  WaveformData,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ??
  (typeof window !== "undefined" && window.location.port !== "3000"
    ? ""
    : "http://127.0.0.1:8000");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const payload = await res.json();
      detail = payload.detail || JSON.stringify(payload);
    } catch {
      detail = await res.text();
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHardwareOverview: (refresh = false) =>
    requestJson<SystemOverviewResponse>(`/api/system/hardware?refresh=${refresh}`),
  recheckGpu: () =>
    requestJson<SystemOverviewResponse>("/api/system/recheck-gpu", { method: "POST" }),
  getResources: () => requestJson<ResourceSnapshot>("/api/system/resources"),
  updatePreferences: (prefs: SystemPreferences) =>
    requestJson<{ preferences: SystemPreferences; recommendation: OptimizationRecommendation }>(
      "/api/system/preferences",
      { method: "PUT", body: JSON.stringify(prefs) }
    ),
  benchmarkEncoders: () =>
    requestJson<{
      benchmarks: EncoderBenchmarkResult[];
      recommendation: OptimizationRecommendation;
    }>("/api/system/benchmark-encoders", { method: "POST" }),
  planAutoOptimize: (runBenchmarks = true) =>
    requestJson<AutoOptimizePlanResponse>(
      `/api/system/auto-optimize/plan?run_benchmarks=${runBenchmarks}`,
      { method: "POST" }
    ),
  applyAutoOptimize: (payload: {
    confirm_large_download: boolean;
    confirm_disk_usage: boolean;
  }) =>
    requestJson<{ preferences: SystemPreferences; recommendation: OptimizationRecommendation }>(
      "/api/system/auto-optimize/apply",
      { method: "POST", body: JSON.stringify(payload) }
    ),

  listMedia: () => requestJson<MediaAsset[]>("/api/media"),
  uploadMedia: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return requestJson<MediaAsset>("/api/media/upload", { method: "POST", body: fd });
  },
  getMediaUrl: (filename: string) => `${API_BASE}/api/media/${encodeURIComponent(filename)}`,
  getWaveform: (filename: string, bins = 220) =>
    requestJson<WaveformData>(
      `/api/media/${encodeURIComponent(filename)}/waveform?bins=${bins}`
    ),

  listPresets: () => requestJson<CaptionPreset[]>("/api/presets"),
  savePreset: (preset: CaptionPreset) =>
    requestJson<CaptionPreset>("/api/presets", {
      method: "POST",
      body: JSON.stringify(preset),
    }),
  deletePreset: (presetId: string) =>
    requestJson<{ deleted: boolean; id: string }>(
      `/api/presets/${encodeURIComponent(presetId)}`,
      { method: "DELETE" }
    ),

  listProjects: () => requestJson<StudioProject[]>("/api/projects"),
  getProject: (projectId: string) =>
    requestJson<StudioProject>(`/api/projects/${encodeURIComponent(projectId)}`),
  saveProject: (project: Partial<StudioProject> & { name: string }) =>
    requestJson<StudioProject>("/api/projects", {
      method: "POST",
      body: JSON.stringify(project),
    }),
  deleteProject: (projectId: string) =>
    requestJson<{ deleted: boolean; id: string }>(
      `/api/projects/${encodeURIComponent(projectId)}`,
      { method: "DELETE" }
    ),

  resegmentTranscript: (payload: {
    segments: TranscriptSegment[];
    max_words: number;
    max_chars: number;
    pause_gap_sec: number;
  }) =>
    requestJson<{ segments: TranscriptSegment[] }>("/api/transcript/resegment", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  exportSubtitleText: async (payload: {
    format: "srt" | "vtt" | "ass";
    segments: TranscriptSegment[];
    caption_style: CaptionStyle;
    start_sec?: number | null;
    end_sec?: number | null;
  }) => {
    const res = await fetch(`${API_BASE}/api/transcript/export`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    return res.text();
  },

  startTranscription: (payload: {
    media_filename: string;
    language?: string;
    confirm_large_download?: boolean;
  }) =>
    requestJson<{ job: JobInfo; provider_notes: string[] }>("/api/transcribe", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startRender: (payload: {
    media_filename: string;
    output_name?: string;
    start_sec?: number | null;
    end_sec?: number | null;
    segments?: TranscriptSegment[];
    burn_subtitles?: boolean;
    caption_style?: CaptionStyle;
    aspect_ratio?: AspectRatioOption;
    crop_x_ratio?: number;
  }) =>
    requestJson<{ job: JobInfo; provider_notes: string[] }>("/api/render", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listJobs: () => requestJson<JobInfo[]>("/api/jobs"),
  cancelJob: (jobId: string) =>
    requestJson<JobInfo>(`/api/jobs/${jobId}/cancel`, { method: "POST" }),
};
