"""Live system resource monitoring (CPU, RAM, GPU VRAM, Disk space)."""

from __future__ import annotations

import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

from app.config import DATA_DIR, no_window_kwargs
from app.hardware.inspector import compute_memory_pressure
from app.hardware.schemas import ResourceSnapshot


class ResourceMonitor:
    """Samples live CPU, RAM, disk, and GPU VRAM without blocking the event loop."""

    def __init__(self, gpu_poll_interval_sec: float = 4.0) -> None:
        self._gpu_poll_interval = gpu_poll_interval_sec
        self._last_gpu_poll = 0.0
        self._cached_gpu_vram: tuple[int | None, int | None, int | None] = (None, None, None)
        # Prime psutil cpu_percent non-blocking baseline
        psutil.cpu_percent(interval=None)

    def _poll_gpu_vram(self) -> tuple[int | None, int | None, int | None]:
        now = time.monotonic()
        if (now - self._last_gpu_poll) < self._gpu_poll_interval:
            return self._cached_gpu_vram

        smi = shutil.which("nvidia-smi") or (
            r"C:\Windows\System32\nvidia-smi.exe"
            if Path(r"C:\Windows\System32\nvidia-smi.exe").is_file()
            else None
        )
        if not smi:
            self._last_gpu_poll = now
            return (None, None, None)

        try:
            proc = subprocess.run(
                [
                    smi,
                    "--query-gpu=memory.total,memory.used,memory.free",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=3,
                **no_window_kwargs(),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
                if len(parts) >= 3:
                    self._cached_gpu_vram = (
                        int(float(parts[0])),
                        int(float(parts[1])),
                        int(float(parts[2])),
                    )
        except Exception:
            pass

        self._last_gpu_poll = now
        return self._cached_gpu_vram

    def snapshot(self, active_heavy_jobs: int = 0, queued_jobs: int = 0) -> ResourceSnapshot:
        cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
        vm = psutil.virtual_memory()
        total_mb = int(vm.total // (1024 * 1024))
        avail_mb = int(vm.available // (1024 * 1024))
        used_mb = int(vm.used // (1024 * 1024))
        pressure = compute_memory_pressure(float(vm.percent), avail_mb)
        disk = psutil.disk_usage(str(DATA_DIR))
        v_total, v_used, v_free = self._poll_gpu_vram()

        return ResourceSnapshot(
            timestamp=datetime.now(timezone.utc),
            cpu_percent=cpu_pct,
            ram_total_mb=total_mb,
            ram_available_mb=avail_mb,
            ram_used_mb=used_mb,
            ram_percent=round(float(vm.percent), 1),
            memory_pressure=pressure,  # type: ignore[arg-type]
            gpu_vram_total_mb=v_total,
            gpu_vram_used_mb=v_used,
            gpu_vram_free_mb=v_free,
            workspace_free_gb=round(disk.free / (1024**3), 2),
            active_heavy_jobs=active_heavy_jobs,
            queued_jobs=queued_jobs,
        )
