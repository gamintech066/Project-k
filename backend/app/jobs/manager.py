"""Bounded job queue with memory checks, cancellation, temp cleanup, and recovery."""

from __future__ import annotations

import queue
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel

from app.hardware.manager import HardwareManager


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobInfo(BaseModel):
    id: str
    kind: str
    title: str
    status: JobStatus
    progress_pct: float = 0.0
    message: str = "Queued"
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_seconds: float | None = None
    estimated_ram_mb: int = 512
    source_path: str | None = None
    output_paths: list[str] = []
    result: dict[str, Any] | None = None
    error: str | None = None


@dataclass
class _InternalJob:
    info: JobInfo
    fn: Callable[[Callable[[object], None], Callable[[], bool], Callable[[float, str], None], Callable[[Path], None]], dict[str, Any]]
    cancel_event: threading.Event = field(default_factory=threading.Event)
    processes: list[Any] = field(default_factory=list)
    temp_paths: list[Path] = field(default_factory=list)


class JobManager:
    """Queues and executes heavy AI/FFmpeg jobs without overwhelming machine RAM or deleting originals."""

    def __init__(self, hardware_manager: HardwareManager) -> None:
        self._hw = hardware_manager
        self._lock = threading.RLock()
        self._jobs: dict[str, _InternalJob] = {}
        self._queue: queue.Queue[str] = queue.Queue()
        self._active_count = 0
        self._shutdown = False
        # Start a pool of 4 worker threads; dynamic concurrency limit is enforced via semaphore/condition
        self._cond = threading.Condition(self._lock)
        self._workers: list[threading.Thread] = []
        for idx in range(4):
            t = threading.Thread(target=self._worker_loop, name=f"projectk-worker-{idx}", daemon=True)
            t.start()
            self._workers.append(t)

    def counts(self) -> tuple[int, int]:
        with self._lock:
            active = sum(1 for j in self._jobs.values() if j.info.status == JobStatus.RUNNING)
            queued = sum(1 for j in self._jobs.values() if j.info.status == JobStatus.QUEUED)
            return active, queued

    def list_jobs(self) -> list[JobInfo]:
        with self._lock:
            return [
                j.info.model_copy(deep=True)
                for j in sorted(self._jobs.values(), key=lambda x: x.info.created_at, reverse=True)
            ]

    def get_job(self, job_id: str) -> JobInfo | None:
        with self._lock:
            j = self._jobs.get(job_id)
            return j.info.model_copy(deep=True) if j else None

    def submit(
        self,
        kind: str,
        title: str,
        estimated_ram_mb: int,
        source_path: str | None,
        fn: Callable[[Callable[[object], None], Callable[[], bool], Callable[[float, str], None], Callable[[Path], None]], dict[str, Any]],
    ) -> JobInfo:
        job_id = uuid.uuid4().hex[:12]
        info = JobInfo(
            id=job_id,
            kind=kind,
            title=title,
            status=JobStatus.QUEUED,
            progress_pct=0.0,
            message="Waiting in processing queue",
            created_at=datetime.now(timezone.utc),
            estimated_ram_mb=estimated_ram_mb,
            source_path=source_path,
        )
        internal = _InternalJob(info=info, fn=fn)
        with self._lock:
            self._jobs[job_id] = internal
            self._cond.notify_all()
        self._queue.put(job_id)
        return info.model_copy(deep=True)

    def cancel_job(self, job_id: str) -> JobInfo | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            if job.info.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
                return job.info.model_copy(deep=True)

            job.cancel_event.set()
            for proc in list(job.processes):
                try:
                    if hasattr(proc, "poll") and proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=2)
                        except Exception:
                            proc.kill()
                except Exception:
                    pass

            if job.info.status == JobStatus.QUEUED:
                job.info.status = JobStatus.CANCELLED
                job.info.finished_at = datetime.now(timezone.utc)
                job.info.message = "Cancelled while queued"
                self._cleanup_temp_files(job)
                self._cond.notify_all()
            else:
                job.info.message = "Cancellation requested..."
            return job.info.model_copy(deep=True)

    def _cleanup_temp_files(self, job: _InternalJob) -> None:
        """Delete only explicitly registered temp artifacts; NEVER touch source_path."""
        src_resolved = Path(job.info.source_path).resolve() if job.info.source_path else None
        for tp in job.temp_paths:
            try:
                resolved = tp.resolve()
                if src_resolved and resolved == src_resolved:
                    continue
                if tp.is_file():
                    tp.unlink()
            except Exception:
                pass

    def _max_concurrency(self) -> int:
        rec = self._hw.compute_recommendation()
        return max(1, rec.max_concurrent_jobs)

    def _worker_loop(self) -> None:
        while not self._shutdown:
            try:
                job_id = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            with self._lock:
                job = self._jobs.get(job_id)
                if not job or job.info.status == JobStatus.CANCELLED or job.cancel_event.is_set():
                    self._queue.task_done()
                    continue

                # Wait until concurrency slot is open
                while not self._shutdown and not job.cancel_event.is_set():
                    if self._active_count < self._max_concurrency():
                        break
                    self._cond.wait(timeout=0.5)

                if self._shutdown or job.cancel_event.is_set():
                    job.info.status = JobStatus.CANCELLED
                    job.info.finished_at = datetime.now(timezone.utc)
                    job.info.message = "Cancelled before execution"
                    self._cleanup_temp_files(job)
                    self._queue.task_done()
                    continue

                # Memory safety gate before starting heavy job
                ok_mem, avail_mb, mem_msg = self._hw.check_memory_for_job(job.info.estimated_ram_mb)
                if not ok_mem:
                    job.info.status = JobStatus.FAILED
                    job.info.finished_at = datetime.now(timezone.utc)
                    job.info.error = mem_msg
                    job.info.message = f"Paused/blocked for memory safety ({avail_mb} MB free)"
                    self._queue.task_done()
                    continue

                self._active_count += 1
                job.info.status = JobStatus.RUNNING
                job.info.started_at = datetime.now(timezone.utc)
                job.info.message = "Running"

            def _register_proc(proc: object) -> None:
                with self._lock:
                    job.processes.append(proc)

            def _register_temp(path: Path) -> None:
                with self._lock:
                    job.temp_paths.append(path)

            def _cancel_check() -> bool:
                return job.cancel_event.is_set()

            def _progress(pct: float, msg: str) -> None:
                with self._lock:
                    job.info.progress_pct = round(max(0.0, min(100.0, pct)), 1)
                    job.info.message = msg

            try:
                result = job.fn(_register_proc, _cancel_check, _progress, _register_temp)
                with self._lock:
                    finished = datetime.now(timezone.utc)
                    job.info.finished_at = finished
                    if job.info.started_at:
                        job.info.duration_seconds = round(
                            (finished - job.info.started_at).total_seconds(), 2
                        )
                    if job.cancel_event.is_set():
                        job.info.status = JobStatus.CANCELLED
                        job.info.message = "Cancelled by user; original files preserved"
                        self._cleanup_temp_files(job)
                    else:
                        job.info.status = JobStatus.COMPLETED
                        job.info.progress_pct = 100.0
                        job.info.message = "Completed"
                        job.info.result = result
                        if isinstance(result, dict) and result.get("output_path"):
                            job.info.output_paths = [str(result["output_path"])]
            except Exception as exc:
                with self._lock:
                    finished = datetime.now(timezone.utc)
                    job.info.finished_at = finished
                    if job.info.started_at:
                        job.info.duration_seconds = round(
                            (finished - job.info.started_at).total_seconds(), 2
                        )
                    if job.cancel_event.is_set():
                        job.info.status = JobStatus.CANCELLED
                        job.info.message = "Cancelled by user; temp files cleaned"
                    else:
                        job.info.status = JobStatus.FAILED
                        job.info.error = f"{type(exc).__name__}: {exc}"
                        job.info.message = f"Failed: {exc}"
                    self._cleanup_temp_files(job)
            finally:
                with self._lock:
                    self._active_count = max(0, self._active_count - 1)
                    self._cond.notify_all()
                self._queue.task_done()

    def shutdown(self) -> None:
        self._shutdown = True
        with self._lock:
            for job_id in list(self._jobs.keys()):
                job = self._jobs[job_id]
                if job.info.status in (JobStatus.QUEUED, JobStatus.RUNNING):
                    self.cancel_job(job_id)
            self._cond.notify_all()
