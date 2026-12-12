export type ProcessingMode = "AUTO" | "LOCAL_CPU" | "LOCAL_GPU" | "REMOTE_CLOUD";
export type WhisperModelSize = "tiny" | "base" | "small" | "medium" | "large-v3";
export type ExportProfileId =
  | "draft_fast"
  | "balanced_creator"
  | "high_quality_1080p"
  | "max_quality_4k";

export type AspectRatioOption = "source" | "16:9" | "9:16" | "1:1" | "4:5";
export type CaptionPosition = "top" | "middle" | "bottom";
export type CaptionAlignment = "left" | "center" | "right";
export type CaptionTextTransform = "none" | "uppercase" | "titlecase";
export type CaptionAnimation =
  | "none"
  | "fade"
  | "pop"
  | "karaoke_highlight"
  | "word_by_word"
  | "slide_up";

export interface WordToken {
  word: string;
  start: number;
  end: number;
  probability?: number;
}

export interface TranscriptSegment {
  id: number;
  start: number;
  end: number;
  text: string;
  speaker?: string | null;
  words: WordToken[];
}

export interface CaptionStyle {
  font_family: string;
  font_weight: number;
  font_size: number;
  italic?: boolean;
  text_transform?: CaptionTextTransform;
  letter_spacing?: number;
  text_color: string;
  highlight_color: string;
  active_word_bg_color?: string | null;
  background_color: string;
  background_opacity: number;
  outline_color: string;
  outline_width: number;
  shadow_depth?: number;
  position: CaptionPosition;
  alignment: CaptionAlignment;
  margin_v: number;
  animation: CaptionAnimation;
}

export interface CaptionPreset {
  id: string;
  name: string;
  built_in: boolean;
  style: CaptionStyle;
}

export interface MediaAsset {
  filename: string;
  original_name: string;
  size_bytes: number;
  media_info: {
    probed?: boolean;
    duration?: number;
    has_video?: boolean;
    has_audio?: boolean;
    width?: number;
    height?: number;
    video_codec?: string;
    audio_codec?: string;
    [key: string]: unknown;
  };
}

export interface WaveformData {
  available: boolean;
  peaks: number[];
  duration?: number;
  bins?: number;
  reason?: string;
}

export interface StudioProject {
  id: string;
  name: string;
  media_filename?: string | null;
  media_info?: MediaAsset["media_info"] | null;
  segments: TranscriptSegment[];
  caption_style: CaptionStyle;
  trim_start?: number | null;
  trim_end?: number | null;
  aspect_ratio: AspectRatioOption;
  crop_x_ratio: number;
  updated_at?: string;
}

export interface OSInfo {
  system: string;
  caption: string;
  version: string;
  build?: string | null;
  architecture: string;
}

export interface CPUInfo {
  manufacturer: string;
  model: string;
  physical_cores: number;
  logical_threads: number;
  max_clock_mhz?: number | null;
  isa_flags: Record<string, boolean>;
}

export interface MemoryInfo {
  total_mb: number;
  available_mb: number;
  used_mb: number;
  percent_used: number;
  pressure_level: "low" | "moderate" | "high" | "critical";
}

export interface GPUDeviceInfo {
  index: number;
  manufacturer: string;
  model: string;
  pnp_device_id?: string | null;
  driver_version?: string | null;
  dedicated_vram_mb: number;
  free_vram_mb?: number | null;
  used_vram_mb?: number | null;
  shared_memory_mb?: number | null;
  cuda_driver_version?: string | null;
  compute_capability?: string | null;
  cuda_compatible: boolean;
  cuda_compatibility_reason: string;
  is_integrated: boolean;
}

export interface FFmpegEncoderInfo {
  name: string;
  codec: string;
  vendor: string;
  is_hardware: boolean;
  description: string;
}

export interface FFmpegInfo {
  installed: boolean;
  ffmpeg_path?: string | null;
  ffprobe_path?: string | null;
  version?: string | null;
  hwaccels: string[];
  video_encoders: FFmpegEncoderInfo[];
}

export interface StorageVolumeInfo {
  mount: string;
  label: string;
  media_type: "SSD" | "NVMe" | "HDD" | "Unknown";
  bus_type?: string | null;
  total_gb: number;
  free_gb: number;
}

export interface HardwareProfile {
  detected_at: string;
  os: OSInfo;
  cpu: CPUInfo;
  memory: MemoryInfo;
  gpus: GPUDeviceInfo[];
  primary_gpu?: GPUDeviceInfo | null;
  cuda_runtime_available: boolean;
  ctranslate2_cuda_devices: number;
  ctranslate2_cpu_compute_types: string[];
  ffmpeg: FFmpegInfo;
  storage_volumes: StorageVolumeInfo[];
  workspace_volume?: StorageVolumeInfo | null;
  warnings: string[];
}

export interface ResourceSnapshot {
  timestamp: string;
  cpu_percent: number;
  ram_total_mb: number;
  ram_available_mb: number;
  ram_used_mb: number;
  ram_percent: number;
  memory_pressure: "low" | "moderate" | "high" | "critical";
  gpu_vram_total_mb?: number | null;
  gpu_vram_used_mb?: number | null;
  gpu_vram_free_mb?: number | null;
  workspace_free_gb: number;
  active_heavy_jobs: number;
  queued_jobs: number;
}

export interface ModelRecommendation {
  model: WhisperModelSize;
  multilingual: boolean;
  compute_type: string;
  device: "cpu" | "cuda";
  estimated_ram_mb: number;
  estimated_vram_mb: number;
  estimated_download_mb: number;
  already_cached: boolean;
  requires_download_confirmation: boolean;
  reasons: string[];
  warnings: string[];
}

export interface EncodingSettings {
  profile: ExportProfileId;
  encoder: string;
  is_hardware_encoder: boolean;
  resolution_cap: string;
  max_width: number;
  max_height: number;
  preset: string;
  crf_or_cq: number;
  bitrate_kbps?: number | null;
  threads: number;
  max_concurrent_jobs: number;
  reasons: string[];
}

export interface OptimizationRecommendation {
  mode_resolved: "LOCAL_CPU" | "LOCAL_GPU" | "REMOTE_CLOUD";
  cpu_threads: number;
  max_concurrent_jobs: number;
  transcription: ModelRecommendation;
  encoding: EncodingSettings;
  warnings: string[];
  requires_user_confirmation: boolean;
  confirmation_reasons: string[];
}

export interface SystemPreferences {
  processing_mode: ProcessingMode;
  model_override: WhisperModelSize | null;
  multilingual: boolean;
  export_profile: ExportProfileId;
  encoder_override: string | null;
  cpu_threads_override: number | null;
  max_concurrent_jobs_override: number | null;
  confirmed_large_downloads: string[];
  remote_worker_url: string | null;
}

export interface EncoderBenchmarkResult {
  encoder: string;
  vendor: string;
  is_hardware: boolean;
  supported: boolean;
  duration_ms?: number | null;
  fps?: number | null;
  error?: string | null;
  tested_at: string;
}

export interface SystemOverviewResponse {
  hardware: HardwareProfile;
  preferences: SystemPreferences;
  recommendation: OptimizationRecommendation;
  benchmarks: EncoderBenchmarkResult[];
  providers: {
    transcription: { provider_id: string; mode: string; notes: string[] };
    rendering: { provider_id: string; mode: string; notes: string[] };
  };
}

export interface AutoOptimizePlanResponse {
  hardware: HardwareProfile;
  current_preferences: SystemPreferences;
  recommended: OptimizationRecommendation;
  changes_summary: string[];
  requires_confirmation: boolean;
  confirmation_reasons: string[];
  benchmarks: EncoderBenchmarkResult[];
}

export interface JobInfo {
  id: string;
  kind: string;
  title: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  progress_pct: number;
  message: string;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  duration_seconds?: number | null;
  estimated_ram_mb: number;
  source_path?: string | null;
  output_paths: string[];
  result?: Record<string, unknown> | null;
  error?: string | null;
}
