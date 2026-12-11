"""Bounded, single-user API smoke benchmarks for the isolated CI stack."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


BASE = os.environ.get("SKILLGAP_BENCHMARK_URL", "http://127.0.0.1:8000")
ITERATIONS = int(os.environ.get("SKILLGAP_BENCHMARK_ITERATIONS", "8"))
OUTPUT = Path(os.environ.get("SKILLGAP_BENCHMARK_OUTPUT", "reports/quality/performance_baseline.json"))


def request(path: str, *, method: str = "GET", payload: dict | None = None,
            token: str | None = None) -> tuple[int, object, float]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Profile-Token"] = token
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=body, headers=headers, method=method)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            content = response.read()
            elapsed = (time.perf_counter() - started) * 1000
            return response.status, json.loads(content) if content else None, elapsed
    except urllib.error.HTTPError as exc:
        message = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} returned HTTP {exc.code}: {message[:300]}") from exc


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(fraction * len(ordered)) - 1)], 3)


def measure(results: dict, name: str, action, samples: int = ITERATIONS) -> None:
    latencies: list[float] = []
    failures = 0
    started = time.perf_counter()
    messages: list[str] = []
    for _ in range(samples):
        try:
            status, _value, latency = action()
            if not 200 <= status < 300:
                failures += 1
                messages.append(f"unexpected HTTP status {status}")
            else:
                latencies.append(latency)
        except Exception as error:  # benchmark records operational failure then exits nonzero below
            failures += 1
            messages.append(type(error).__name__)
    elapsed = time.perf_counter() - started
    results[name] = {
        "sample_count": samples,
        "concurrency": 1,
        "cold_start": False,
        "latency_ms": {
            "p50": percentile(latencies, 0.50),
            "p95": percentile(latencies, 0.95),
            "p99": percentile(latencies, 0.99) if len(latencies) >= 100 else None,
            "p99_status": "measured" if len(latencies) >= 100 else "not_reported_fewer_than_100_samples",
        },
        "throughput_requests_per_second": round(len(latencies) / elapsed, 3) if elapsed else 0,
        "failure_count": failures,
        "failure_rate": round(failures / samples, 4) if samples else 0,
        "failure_categories": sorted(set(messages)),
    }


def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    profile_credentials: list[tuple[str, str]] = []
    cleanup_succeeded = True
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app",
                               "--host", "127.0.0.1", "--port", "8000", "--no-access-log"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    start = time.perf_counter()
    startup_ms = None
    try:
        for _ in range(90):
            if server.poll() is not None:
                raise RuntimeError("FastAPI exited before readiness")
            try:
                status, _, _ = request("/ready")
                if status == 200:
                    startup_ms = round((time.perf_counter() - start) * 1000, 3)
                    break
            except (OSError, RuntimeError, urllib.error.URLError):
                pass
            time.sleep(1)
        if startup_ms is None:
            raise RuntimeError("FastAPI readiness did not succeed within 90 seconds")

        status, created, _ = request("/api/v1/profiles", method="POST", payload={"display_name": "synthetic quality benchmark"})
        if status != 201:
            raise RuntimeError(f"synthetic profile creation returned HTTP {status}")
        profile_id, token = created["profile_id"], created["access_token"]
        profile_credentials.append((profile_id, token))
        headers_token = token
        careers = request("/api/v1/careers")[1]["items"]
        skills = request("/api/v1/skills")[1]["items"]
        career = careers[0]
        scores = {skill: (35 if index % 3 == 0 else None) for index, skill in enumerate(skills)}
        if "python" in scores:
            scores["python"] = 35
        if "sql" in scores:
            scores["sql"] = 30
        results: dict[str, dict] = {}

        def create_synthetic_profile():
            result = request("/api/v1/profiles", method="POST",
                             payload={"display_name": "synthetic quality benchmark"})
            if result[0] == 201:
                profile_credentials.append((result[1]["profile_id"], result[1]["access_token"]))
            return result

        measure(results, "profile_creation", create_synthetic_profile)

        measure(results, "profile_read", lambda: request(f"/api/v1/profiles/{profile_id}", token=headers_token))
        measure(results, "assessment_submission", lambda: request(
            f"/api/v1/profiles/{profile_id}/assessments", method="PUT", payload={"skills": scores}, token=headers_token))
        measure(results, "career_prediction", lambda: request(
            "/api/v1/predictions", method="POST", payload={"profile_id": profile_id}, token=headers_token))
        measure(results, "career_comparison", lambda: request(
            "/api/v1/skill-gap/compare", method="POST", payload={"profile_id": profile_id}, token=headers_token))
        measure(results, "skill_gap_analysis", lambda: request(
            "/api/v1/skill-gap/analyze", method="POST", payload={"profile_id": profile_id, "career": career}, token=headers_token))
        measure(results, "recommendations", lambda: request(
            "/api/v1/recommendations/combined", method="POST",
            payload={"profile_id": profile_id, "career": career, "top_k": 3}, token=headers_token))
        roadmap = None

        def create_roadmap():
            nonlocal roadmap
            result = request("/api/v1/roadmaps", method="POST",
                             payload={"profile_id": profile_id, "career": career, "weekly_hours": 4}, token=headers_token)
            roadmap = result[1]
            return result

        measure(results, "roadmap_generation", create_roadmap, samples=4)
        if roadmap:
            roadmap_id = roadmap["roadmap_id"]
            measure(results, "database_read_roadmap", lambda: request(
                f"/api/v1/roadmaps/{roadmap_id}", token=headers_token))
            measure(results, "roadmap_revision", lambda: request(
                f"/api/v1/roadmaps/{roadmap_id}/revise", method="POST",
                payload={"skill_id": "python", "proficiency": 40}, token=headers_token), samples=3)
        measure(results, "explainability_metadata", lambda: request("/api/v1/explainability/model"))

        cleanup_status = request(f"/api/v1/profiles/{profile_id}", method="DELETE", token=headers_token)[0]
        cleanup_succeeded = cleanup_status == 204
        if cleanup_succeeded:
            profile_credentials = [item for item in profile_credentials if item[0] != profile_id]
        for extra_id, extra_token in profile_credentials[:]:
            status = request(f"/api/v1/profiles/{extra_id}", method="DELETE", token=extra_token)[0]
            cleanup_succeeded = cleanup_succeeded and status == 204
            if status == 204:
                profile_credentials.remove((extra_id, extra_token))
        document = {
            "status": "passed" if all(row["failure_count"] == 0 for row in results.values()) and cleanup_succeeded else "failed",
            "environment": "disposable PostgreSQL service, synthetic profile, CI-hosted FastAPI",
            "execution": {"concurrency": 1, "maximum_iterations_per_operation": ITERATIONS,
                          "load_test_style": "bounded serial smoke; no public target or stress load"},
            "startup": {"cold_readiness_ms": startup_ms, "samples": 1, "classification": "single cold process start"},
            "operations": results,
            "cleanup": {"all_synthetic_profiles_deleted": cleanup_succeeded},
            "acceptance": "latency is a measured baseline; no threshold is asserted until repeated CI baselines are reviewed",
        }
        OUTPUT.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": document["status"], "startup_ms": startup_ms,
                          "operations": len(results), "cleanup": cleanup_succeeded}))
        return 0 if document["status"] == "passed" else 1
    except Exception as error:
        OUTPUT.write_text(json.dumps({"status": "failed", "error_category": type(error).__name__,
                                      "note": "Details are in the workflow step output."}, indent=2) + "\n", encoding="utf-8")
        print(f"quality benchmark failed: {type(error).__name__}", file=sys.stderr)
        return 1
    finally:
        for profile_id, token in profile_credentials[:]:
            try:
                request(f"/api/v1/profiles/{profile_id}", method="DELETE", token=token)
            except Exception:
                cleanup_succeeded = False
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    raise SystemExit(main())
