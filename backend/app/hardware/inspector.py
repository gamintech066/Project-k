"""System-level hardware inspection for Windows, Linux, and macOS."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import psutil

from app.config import DATA_DIR, discover_ffmpeg_binaries, no_window_kwargs
from app.hardware.schemas import (
    CPUInfo,
    FFmpegEncoderInfo,
    FFmpegInfo,
    GPUDeviceInfo,
    HardwareProfile,
    MemoryInfo,
    OSInfo,
    StorageVolumeInfo,
)

# Known legacy NVIDIA PCI device IDs (10DE:<dev_id>) that are Fermi/Kepler (< CC 5.0)
# and cannot run modern CUDA 12.x / CTranslate2 4.x CUDA kernels.
_LEGACY_NVIDIA_KEPLER_FERMI_IDS = {
    "1287": ("GK208B Kepler", "3.5"),
    "1288": ("GK208 Kepler", "3.5"),
    "1289": ("GK208 Kepler", "3.5"),
    "128B": ("GK208B Kepler", "3.5"),
    "0F02": ("GF108 Fermi", "2.1"),
    "104A": ("GF119 Fermi", "2.1"),
    "107D": ("GK107 Kepler", "3.0"),
    "1180": ("GK104 Kepler", "3.0"),
    "1187": ("GK104 Kepler", "3.0"),
    "11C0": ("GK106 Kepler", "3.0"),
}


def compute_memory_pressure(percent_used: float, available_mb: int) -> str:
    if available_mb < 768 or percent_used >= 92.0:
        return "critical"
    if available_mb < 1800 or percent_used >= 82.0:
        return "high"
    if available_mb < 3500 or percent_used >= 68.0:
        return "moderate"
    return "low"


def _detect_cpu_isa_flags() -> dict[str, bool]:
    flags = {
        "SSE2": False,
        "SSE3": False,
        "SSSE3": False,
        "SSE4.1": False,
        "SSE4.2": False,
        "AVX": False,
        "AVX2": False,
        "AVX512F": False,
        "FMA": False,
    }
    if os.name == "nt":
        try:
            kernel32 = ctypes.windll.kernel32
            feature_ids = {
                "SSE2": 10,
                "SSE3": 13,
                "SSSE3": 36,
                "SSE4.1": 37,
                "SSE4.2": 38,
                "AVX": 39,
                "AVX2": 40,
                "AVX512F": 41,
                "FMA": 48,
            }
            for name, fid in feature_ids.items():
                flags[name] = bool(kernel32.IsProcessorFeaturePresent(fid))
        except Exception:
            pass
    elif Path("/proc/cpuinfo").exists():
        try:
            text = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore").lower()
            m = re.search(r"flags\s*:\s*(.+)", text)
            if m:
                tokens = set(m.group(1).split())
                mapping = {
                    "SSE2": "sse2",
                    "SSE3": "sse3",
                    "SSSE3": "ssse3",
                    "SSE4.1": "sse4_1",
                    "SSE4.2": "sse4_2",
                    "AVX": "avx",
                    "AVX2": "avx2",
                    "AVX512F": "avx512f",
                    "FMA": "fma",
                }
                for k, tok in mapping.items():
                    flags[k] = tok in tokens
        except Exception:
            pass
    return flags


def _run_windows_cim_probe() -> dict:
    """Single batched PowerShell/CIM probe for Windows OS, CPU, GPU, DXGI memory, and Disk."""
    ps_script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$os = Get-CimInstance Win32_OperatingSystem | Select-Object -First 1 Caption, Version, BuildNumber, OSArchitecture, TotalVisibleMemorySize, FreePhysicalMemory
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1 Name, Manufacturer, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed
$gpus = @(Get-CimInstance Win32_VideoController | Select-Object Name, AdapterCompatibility, AdapterRAM, DriverVersion, PNPDeviceID, Status)
$regGpus = @(Get-ItemProperty -Path "HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*" -ErrorAction SilentlyContinue | Select-Object DriverDesc, "HardwareInformation.qwMemorySize")

$disks = @{}
try {
    $phys = Get-PhysicalDisk | Select-Object DeviceId, FriendlyName, MediaType, BusType
    $parts = Get-Partition | Where-Object { $_.DriveLetter } | Select-Object DriveLetter, DiskNumber
    foreach ($p in $parts) {
        $pd = $phys | Where-Object { [string]$_.DeviceId -eq [string]$p.DiskNumber } | Select-Object -First 1
        if ($pd) {
            $disks["$($p.DriveLetter):"] = @{
                media_type = "$($pd.MediaType)"
                bus_type = "$($pd.BusType)"
                friendly_name = "$($pd.FriendlyName)"
            }
        }
    }
} catch {}

$logical = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | Select-Object DeviceID, VolumeName, Size, FreeSpace)

$sharedMemTotalMb = $null
try {
    # WDDM shared system memory limit is typically half of physical RAM; also probe GPU Adapter Memory perf counters
    $counters = Get-Counter '\GPU Adapter Memory(*)\Shared Usage' -ErrorAction SilentlyContinue
    if ($counters -and $os.TotalVisibleMemorySize) {
        $sharedMemTotalMb = [int][math]::Floor(($os.TotalVisibleMemorySize / 1024.0) / 2.0)
    }
} catch {}

@{
    os = $os
    cpu = $cpu
    gpus = $gpus
    reg_gpus = $regGpus
    disk_map = $disks
    logical_disks = $logical
    shared_mem_estimate_mb = $sharedMemTotalMb
} | ConvertTo-Json -Depth 5 -Compress
"""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=12,
            **no_window_kwargs(),
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout.strip())
    except Exception:
        pass
    return {}


def _probe_nvidia_smi() -> tuple[str | None, list[dict]]:
    """Query nvidia-smi for real GPU stats and driver CUDA ceiling."""
    smi_path = shutil.which("nvidia-smi")
    if not smi_path:
        default_smi = Path(r"C:\Windows\System32\nvidia-smi.exe")
        if default_smi.is_file():
            smi_path = str(default_smi)
    if not smi_path:
        return None, []

    cuda_ver: str | None = None
    try:
        summary = subprocess.run([smi_path], capture_output=True, text=True, timeout=6, **no_window_kwargs())
        if summary.returncode == 0:
            m = re.search(r"CUDA Version:\s*([0-9]+\.[0-9]+)", summary.stdout)
            if m:
                cuda_ver = m.group(1)
    except Exception:
        pass

    devices: list[dict] = []
    try:
        q = subprocess.run(
            [
                smi_path,
                "--query-gpu=index,name,driver_version,memory.total,memory.free,memory.used,pci.device_id",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=6,
            **no_window_kwargs(),
        )
        if q.returncode == 0:
            for line in q.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 6:
                    def _to_int(val: str) -> int | None:
                        try:
                            return int(float(val))
                        except Exception:
                            return None

                    devices.append(
                        {
                            "index": _to_int(parts[0]) or 0,
                            "name": parts[1],
                            "driver_version": parts[2],
                            "memory_total_mb": _to_int(parts[3]) or 0,
                            "memory_free_mb": _to_int(parts[4]),
                            "memory_used_mb": _to_int(parts[5]),
                            "pci_device_id": parts[6] if len(parts) > 6 else None,
                        }
                    )
    except Exception:
        pass
    return cuda_ver, devices


def _probe_ctranslate2_subprocess() -> dict:
    """Run ctranslate2 device & compute-type probe safely (in-process when frozen)."""
    if getattr(sys, "frozen", False):
        out: dict = {
            "available": True,
            "cuda_devices": 0,
            "cpu_types": [],
            "cuda_types": [],
            "error": None,
        }
        try:
            import ctranslate2

            out["cuda_devices"] = int(ctranslate2.get_cuda_device_count())
            out["cpu_types"] = sorted(list(ctranslate2.get_supported_compute_types("cpu")))
            if out["cuda_devices"] > 0:
                out["cuda_types"] = sorted(list(ctranslate2.get_supported_compute_types("cuda")))
        except Exception as exc:
            out["available"] = False
            out["error"] = f"{type(exc).__name__}: {exc}"
        return out

    code = (
        "import json, ctranslate2\n"
        "out = {'available': True, 'cuda_devices': 0, 'cpu_types': [], 'cuda_types': [], 'error': None}\n"
        "try:\n"
        "    out['cuda_devices'] = int(ctranslate2.get_cuda_device_count())\n"
        "    out['cpu_types'] = sorted(list(ctranslate2.get_supported_compute_types('cpu')))\n"
        "    if out['cuda_devices'] > 0:\n"
        "        out['cuda_types'] = sorted(list(ctranslate2.get_supported_compute_types('cuda')))\n"
        "except Exception as e:\n"
        "    out['error'] = f'{type(e).__name__}: {e}'\n"
        "print(json.dumps(out))\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout.strip().splitlines()[-1])
        return {
            "available": False,
            "cuda_devices": 0,
            "cpu_types": [],
            "cuda_types": [],
            "error": (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[:300],
        }
    except Exception as exc:
        return {
            "available": False,
            "cuda_devices": 0,
            "cpu_types": [],
            "cuda_types": [],
            "error": f"{type(exc).__name__}: {exc}",
        }


def _classify_encoder_vendor(name: str) -> tuple[str, bool]:
    lower = name.lower()
    if "_nvenc" in lower:
        return "nvidia", True
    if "_qsv" in lower:
        return "intel", True
    if "_amf" in lower:
        return "amd", True
    if "_videotoolbox" in lower:
        return "apple", True
    if "_vaapi" in lower or "_v4l2m2m" in lower or "_mf" in lower:
        return "other", True
    return "cpu", False


def _inspect_ffmpeg() -> FFmpegInfo:
    ffmpeg_path, ffprobe_path = discover_ffmpeg_binaries()
    if not ffmpeg_path:
        return FFmpegInfo(installed=False)

    version: str | None = None
    hwaccels: list[str] = []
    encoders: list[FFmpegEncoderInfo] = []

    try:
        v_proc = subprocess.run([ffmpeg_path, "-version"], capture_output=True, text=True, timeout=6, **no_window_kwargs())
        if v_proc.returncode == 0 and v_proc.stdout:
            first_line = v_proc.stdout.splitlines()[0].strip()
            version = first_line
    except Exception:
        pass

    try:
        h_proc = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-hwaccels"],
            capture_output=True,
            text=True,
            timeout=6,
            **no_window_kwargs(),
        )
        if h_proc.returncode == 0:
            for line in h_proc.stdout.splitlines():
                s = line.strip()
                if s and not s.lower().startswith("hardware acceleration"):
                    hwaccels.append(s)
    except Exception:
        pass

    try:
        e_proc = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=8,
            **no_window_kwargs(),
        )
        if e_proc.returncode == 0:
            pattern = re.compile(r"^\s*(V[\.\w]{5})\s+(\S+)\s+(.*)$")
            interesting = (
                "libx264",
                "libx265",
                "libsvtav1",
                "libvpx",
                "h264_",
                "hevc_",
                "av1_",
            )
            for line in e_proc.stdout.splitlines():
                m = pattern.match(line)
                if not m:
                    continue
                enc_name = m.group(2)
                desc = m.group(3).strip()
                if any(tok in enc_name for tok in interesting):
                    vendor, is_hw = _classify_encoder_vendor(enc_name)
                    codec = "h264" if "264" in enc_name else "hevc" if ("265" in enc_name or "hevc" in enc_name) else "av1" if "av1" in enc_name else "other"
                    encoders.append(
                        FFmpegEncoderInfo(
                            name=enc_name,
                            codec=codec,
                            vendor=vendor,  # type: ignore[arg-type]
                            is_hardware=is_hw,
                            description=desc,
                        )
                    )
    except Exception:
        pass

    return FFmpegInfo(
        installed=True,
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
        version=version,
        hwaccels=hwaccels,
        video_encoders=encoders,
    )


def _extract_dev_id(pnp_device_id: str | None) -> str | None:
    if not pnp_device_id:
        return None
    m = re.search(r"DEV_([0-9A-Fa-f]{4})", pnp_device_id)
    return m.group(1).upper() if m else None


def inspect_hardware() -> HardwareProfile:
    """Inspect real machine hardware using OS utilities, nvidia-smi, FFmpeg, and isolated probes."""
    warnings: list[str] = []
    win_data = _run_windows_cim_probe() if os.name == "nt" else {}
    isa_flags = _detect_cpu_isa_flags()

    # OS Info
    os_raw = win_data.get("os") or {}
    os_info = OSInfo(
        system=platform.system(),
        caption=str(os_raw.get("Caption") or f"{platform.system()} {platform.release()}"),
        version=str(os_raw.get("Version") or platform.version()),
        build=str(os_raw.get("BuildNumber")) if os_raw.get("BuildNumber") else None,
        architecture=str(os_raw.get("OSArchitecture") or platform.machine()),
    )

    # CPU Info
    cpu_raw = win_data.get("cpu") or {}
    physical_cores = int(cpu_raw.get("NumberOfCores") or psutil.cpu_count(logical=False) or 1)
    logical_threads = int(cpu_raw.get("NumberOfLogicalProcessors") or psutil.cpu_count(logical=True) or physical_cores)
    cpu_freq = psutil.cpu_freq()
    max_clock = int(cpu_raw.get("MaxClockSpeed")) if cpu_raw.get("MaxClockSpeed") else (int(cpu_freq.max) if cpu_freq and cpu_freq.max else None)
    cpu_info = CPUInfo(
        manufacturer=str(cpu_raw.get("Manufacturer") or platform.processor() or "Unknown"),
        model=str(cpu_raw.get("Name") or platform.processor() or "Unknown CPU").strip(),
        physical_cores=physical_cores,
        logical_threads=logical_threads,
        max_clock_mhz=max_clock,
        isa_flags=isa_flags,
    )

    if not isa_flags.get("AVX2", False):
        warnings.append(
            "CPU lacks AVX2 instructions"
            + (" (and lacks SSE4.2)" if not isa_flags.get("SSE4.2", False) else "")
            + "; CPU inference will run slower and requires x86-64 baseline-compatible wheels (numpy < 2.5)."
        )

    # Memory Info
    vm = psutil.virtual_memory()
    total_mb = int(vm.total // (1024 * 1024))
    available_mb = int(vm.available // (1024 * 1024))
    used_mb = int(vm.used // (1024 * 1024))
    pressure = compute_memory_pressure(float(vm.percent), available_mb)
    memory_info = MemoryInfo(
        total_mb=total_mb,
        available_mb=available_mb,
        used_mb=used_mb,
        percent_used=round(float(vm.percent), 1),
        pressure_level=pressure,  # type: ignore[arg-type]
    )
    if pressure in ("high", "critical"):
        warnings.append(
            f"System RAM is under {pressure} pressure ({available_mb} MB available of {total_mb} MB total)."
        )

    # CTranslate2 runtime probe (isolated subprocess)
    ct2_probe = _probe_ctranslate2_subprocess()
    ct2_cuda_count = int(ct2_probe.get("cuda_devices") or 0)
    ct2_cpu_types = list(ct2_probe.get("cpu_types") or [])
    if not ct2_probe.get("available"):
        warnings.append(f"CTranslate2 runtime probe warning: {ct2_probe.get('error')}")

    # GPU Info (merge Windows CIM + Registry VRAM + nvidia-smi)
    cuda_driver_ver, smi_gpus = _probe_nvidia_smi()
    win_gpus = win_data.get("gpus") or []
    if isinstance(win_gpus, dict):
        win_gpus = [win_gpus]
    reg_gpus = win_data.get("reg_gpus") or []
    if isinstance(reg_gpus, dict):
        reg_gpus = [reg_gpus]
    shared_mem_est = win_data.get("shared_mem_estimate_mb")

    gpus: list[GPUDeviceInfo] = []
    for idx, wg in enumerate(win_gpus):
        name = str(wg.get("Name") or "Unknown GPU")
        manufacturer = str(wg.get("AdapterCompatibility") or "Unknown")
        pnp_id = wg.get("PNPDeviceID")
        driver_ver = wg.get("DriverVersion")
        adapter_ram_bytes = int(wg.get("AdapterRAM") or 0)
        dedicated_mb = adapter_ram_bytes // (1024 * 1024)

        # Check 64-bit registry qwMemorySize for >4GB cards
        for rg in reg_gpus:
            if rg.get("DriverDesc") and rg.get("DriverDesc") == name:
                qw = rg.get("HardwareInformation.qwMemorySize")
                if isinstance(qw, (int, float)) and qw > 0:
                    dedicated_mb = int(qw // (1024 * 1024))
                    break

        is_igpu = any(k in name.lower() for k in ("uhd", "iris", "hd graphics", "radeon(tm) graphics", "vega")) and "rtx" not in name.lower() and "gtx" not in name.lower()

        smi_match = smi_gpus[idx] if idx < len(smi_gpus) and "nvidia" in (manufacturer + name).lower() else None
        if not smi_match and "nvidia" in (manufacturer + name).lower() and smi_gpus:
            smi_match = smi_gpus[0]

        free_vram = None
        used_vram = None
        driver_display = driver_ver
        if smi_match:
            dedicated_mb = smi_match.get("memory_total_mb") or dedicated_mb
            free_vram = smi_match.get("memory_free_mb")
            used_vram = smi_match.get("memory_used_mb")
            driver_display = smi_match.get("driver_version") or driver_ver

        dev_id = _extract_dev_id(pnp_id)
        cc_str: str | None = None
        cuda_ok = False
        cuda_reason = "No CUDA device detected."

        if "nvidia" in (manufacturer + name).lower():
            if dev_id and dev_id in _LEGACY_NVIDIA_KEPLER_FERMI_IDS:
                arch_name, cc_str = _LEGACY_NVIDIA_KEPLER_FERMI_IDS[dev_id]
                cuda_ok = False
                cuda_reason = (
                    f"{name} ({arch_name}, Compute Capability {cc_str}, driver CUDA {cuda_driver_ver or 'unknown'}) "
                    "is below the modern CUDA 12 / CTranslate2 CC >= 5.0 requirement; GPU compute disabled, falling back safely to CPU."
                )
            elif ct2_cuda_count > 0:
                cuda_ok = True
                cuda_reason = f"CUDA runtime active (driver CUDA {cuda_driver_ver or 'unknown'}, {ct2_cuda_count} device(s))."
            else:
                cuda_ok = False
                cuda_reason = (
                    f"NVIDIA GPU detected (driver CUDA {cuda_driver_ver or 'unknown'}), "
                    "but CTranslate2 reported 0 usable CUDA devices (missing CUDA 12 runtime or unsupported architecture)."
                )
        elif "intel" in (manufacturer + name).lower():
            cuda_reason = "Intel GPU (no CUDA; eligible for Intel Quick Sync video encoding if FFmpeg qsv succeeds)."
        elif "amd" in (manufacturer + name).lower() or "ati" in (manufacturer + name).lower():
            cuda_reason = "AMD GPU (no CUDA; eligible for AMD AMF video encoding if FFmpeg amf succeeds)."

        gpus.append(
            GPUDeviceInfo(
                index=idx,
                manufacturer=manufacturer,
                model=name,
                pnp_device_id=pnp_id,
                driver_version=driver_display,
                dedicated_vram_mb=dedicated_mb,
                free_vram_mb=free_vram,
                used_vram_mb=used_vram,
                shared_memory_mb=int(shared_mem_est) if shared_mem_est else None,
                cuda_driver_version=cuda_driver_ver if "nvidia" in (manufacturer + name).lower() else None,
                compute_capability=cc_str,
                cuda_compatible=cuda_ok,
                cuda_compatibility_reason=cuda_reason,
                is_integrated=is_igpu,
            )
        )

    # Pick primary GPU: prefer discrete CUDA-compatible GPU, then discrete GPU, then first GPU
    primary_gpu: GPUDeviceInfo | None = None
    if gpus:
        primary_gpu = sorted(
            gpus,
            key=lambda g: (not g.cuda_compatible, g.is_integrated, -g.dedicated_vram_mb),
        )[0]
        if primary_gpu and "nvidia" in primary_gpu.manufacturer.lower() and not primary_gpu.cuda_compatible:
            warnings.append(primary_gpu.cuda_compatibility_reason)

    # FFmpeg inspection
    ffmpeg_info = _inspect_ffmpeg()
    if not ffmpeg_info.installed:
        warnings.append("FFmpeg binary not found; video probing and rendering are unavailable until FFmpeg is installed.")

    # Storage inspection
    storage_volumes: list[StorageVolumeInfo] = []
    disk_map = win_data.get("disk_map") or {}
    logical_disks = win_data.get("logical_disks") or []
    if isinstance(logical_disks, dict):
        logical_disks = [logical_disks]

    if logical_disks:
        for ld in logical_disks:
            mount = str(ld.get("DeviceID") or "")
            if not mount:
                continue
            size_b = int(ld.get("Size") or 0)
            free_b = int(ld.get("FreeSpace") or 0)
            meta = disk_map.get(mount) or {}
            raw_mt = str(meta.get("media_type") or "").upper()
            raw_bus = str(meta.get("bus_type") or "")
            media_type = "NVMe" if "NVME" in raw_bus.upper() else ("SSD" if "SSD" in raw_mt else ("HDD" if "HDD" in raw_mt else "Unknown"))
            storage_volumes.append(
                StorageVolumeInfo(
                    mount=mount,
                    label=str(meta.get("friendly_name") or ld.get("VolumeName") or ""),
                    media_type=media_type,  # type: ignore[arg-type]
                    bus_type=raw_bus or None,
                    total_gb=round(size_b / (1024**3), 2),
                    free_gb=round(free_b / (1024**3), 2),
                )
            )
    else:
        for part in psutil.disk_partitions(all=False):
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except Exception:
                continue
            storage_volumes.append(
                StorageVolumeInfo(
                    mount=part.mountpoint,
                    media_type="Unknown",
                    total_gb=round(usage.total / (1024**3), 2),
                    free_gb=round(usage.free / (1024**3), 2),
                )
            )

    data_drive = str(DATA_DIR.drive or DATA_DIR.anchor).rstrip("\\/").upper()
    workspace_vol = next(
        (v for v in storage_volumes if v.mount.rstrip("\\/").upper() == data_drive),
        storage_volumes[0] if storage_volumes else None,
    )
    if workspace_vol and workspace_vol.free_gb < 2.0:
        warnings.append(f"Workspace drive {workspace_vol.mount} has low free space ({workspace_vol.free_gb} GB).")

    return HardwareProfile(
        detected_at=datetime.now(timezone.utc),
        os=os_info,
        cpu=cpu_info,
        memory=memory_info,
        gpus=gpus,
        primary_gpu=primary_gpu,
        cuda_runtime_available=ct2_cuda_count > 0,
        ctranslate2_cuda_devices=ct2_cuda_count,
        ctranslate2_cpu_compute_types=ct2_cpu_types,
        ffmpeg=ffmpeg_info,
        storage_volumes=storage_volumes,
        workspace_volume=workspace_vol,
        warnings=warnings,
    )
