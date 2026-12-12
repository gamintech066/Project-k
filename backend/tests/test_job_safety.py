"""Tests for bounded concurrency, memory safety gating, cancellation, cleanup, and file preservation."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from app.hardware.manager import HardwareManager
from app.hardware.schemas import SystemPreferences
from app.jobs.manager import JobManager, JobStatus


def test_job_queue_concurrency_and_original_file_preservation(tmp_path: Path) -> None:
    mgr = HardwareManager()
    mgr.startup_detect()
    prefs = mgr.get_preferences()
    prefs.max_concurrent_jobs_override = 1
    mgr.update_preferences(prefs)

    jm = JobManager(mgr)
    original_file = tmp_path / "important_podcast.mp4"
    original_file.write_bytes(b"original-creator-footage")

    active_peak = 0
    current_active = 0
    lock = threading.Lock()

    def make_task(idx: int):
        def _run(_reg_proc, cancel_check, progress_cb, register_temp):
            nonlocal active_peak, current_active
            temp_artifact = tmp_path / f"temp_{idx}.tmp"
            temp_artifact.write_bytes(b"temp")
            register_temp(temp_artifact)
            with lock:
                current_active += 1
                active_peak = max(active_peak, current_active)
            try:
                progress_cb(50.0, "Working")
                time.sleep(0.15)
                if cancel_check():
                    raise InterruptedError("cancelled")
                return {"idx": idx}
            finally:
                with lock:
                    current_active -= 1

        return _run

    try:
        j1 = jm.submit("test", "Job 1", 128, str(original_file), make_task(1))
        j2 = jm.submit("test", "Job 2", 128, str(original_file), make_task(2))

        deadline = time.time() + 10
        while time.time() < deadline:
            s1 = jm.get_job(j1.id)
            s2 = jm.get_job(j2.id)
            if s1 and s2 and s1.status == JobStatus.COMPLETED and s2.status == JobStatus.COMPLETED:
                break
            time.sleep(0.05)

        assert active_peak == 1
        assert original_file.read_bytes() == b"original-creator-footage"
    finally:
        jm.shutdown()


def test_job_cancellation_cleans_temp_files_without_touching_source(tmp_path: Path) -> None:
    mgr = HardwareManager()
    mgr.startup_detect()
    jm = JobManager(mgr)

    original_file = tmp_path / "raw_interview.mp4"
    original_file.write_bytes(b"do-not-delete-me")
    temp_file = tmp_path / "intermediate_render.mp4"

    started = threading.Event()

    def _cancellable(_reg_proc, cancel_check, _progress_cb, register_temp):
        temp_file.write_bytes(b"partial")
        register_temp(temp_file)
        started.set()
        for _ in range(100):
            if cancel_check():
                raise InterruptedError("cancelled")
            time.sleep(0.05)
        return {"ok": True}

    try:
        job = jm.submit("render", "Cancellable render", 128, str(original_file), _cancellable)
        assert started.wait(timeout=5)
        jm.cancel_job(job.id)

        deadline = time.time() + 5
        final = None
        while time.time() < deadline:
            final = jm.get_job(job.id)
            if final and final.status == JobStatus.CANCELLED:
                break
            time.sleep(0.05)

        assert final is not None
        assert final.status == JobStatus.CANCELLED
        assert not temp_file.exists()
        assert original_file.exists() and original_file.read_bytes() == b"do-not-delete-me"
    finally:
        jm.shutdown()


def test_memory_safety_blocks_excessive_job_allocation() -> None:
    mgr = HardwareManager()
    mgr.startup_detect()
    jm = JobManager(mgr)
    try:
        # Request absurd 10 TB RAM allocation to verify safety gate rejects without crashing
        job = jm.submit(
            "transcription",
            "Oversized memory job",
            10_000_000,
            None,
            lambda *_args: {"ok": True},
        )
        deadline = time.time() + 5
        final = None
        while time.time() < deadline:
            final = jm.get_job(job.id)
            if final and final.status == JobStatus.FAILED:
                break
            time.sleep(0.05)
        assert final is not None
        assert final.status == JobStatus.FAILED
        assert "Insufficient free RAM" in (final.error or "") or "Critical memory pressure" in (final.error or "")
    finally:
        jm.shutdown()
