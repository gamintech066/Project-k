"""FastAPI live integration tests against real HardwareManager and FFmpeg."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app


def test_system_endpoints_and_auto_optimize_flow() -> None:
    app = create_app()
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        hw_resp = client.get("/api/system/hardware")
        assert hw_resp.status_code == 200
        data = hw_resp.json()
        assert data["hardware"]["cpu"]["physical_cores"] >= 1
        assert data["recommendation"]["transcription"]["model"] in ("tiny", "base", "small", "medium", "large-v3")

        res_resp = client.get("/api/system/resources")
        assert res_resp.status_code == 200
        assert res_resp.json()["ram_total_mb"] > 0

        bench_resp = client.post("/api/system/benchmark-encoders")
        assert bench_resp.status_code == 200
        benchmarks = bench_resp.json()["benchmarks"]
        assert any(b["encoder"] == "libx264" and b["supported"] is True for b in benchmarks)

        plan_resp = client.post("/api/system/auto-optimize/plan?run_benchmarks=false")
        assert plan_resp.status_code == 200
        plan = plan_resp.json()
        assert len(plan["changes_summary"]) >= 3

        # Apply auto-optimize (without large model confirmation if required)
        if not plan["requires_confirmation"]:
            apply_resp = client.post(
                "/api/system/auto-optimize/apply",
                json={"confirm_large_download": False, "confirm_disk_usage": False},
            )
            assert apply_resp.status_code == 200

        # Also test that selecting large-v3 requires explicit download confirmation
        prefs_resp = client.get("/api/system/preferences")
        prefs = prefs_resp.json()
        prefs["model_override"] = "large-v3"
        prefs["confirmed_large_downloads"] = []
        upd = client.put("/api/system/preferences", json=prefs)
        assert upd.status_code == 200
        assert upd.json()["recommendation"]["transcription"]["requires_download_confirmation"] is True

        # Reset model override back to None so default remains lightweight
        prefs["model_override"] = None
        client.put("/api/system/preferences", json=prefs)

        from app.config import ROOT_DIR

        if (ROOT_DIR / "frontend" / "out" / "index.html").is_file():
            home = client.get("/")
            assert home.status_code == 200
            assert "Project K" in home.text
            studio_page = client.get("/studio/")
            assert studio_page.status_code == 200
            sys_page = client.get("/settings/system/")
            assert sys_page.status_code == 200
