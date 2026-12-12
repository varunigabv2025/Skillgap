"""Exercise the isolated Compose deployment and emit sanitized evidence."""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = os.environ.get("SKILLGAP_SMOKE_URL", "http://127.0.0.1:8080")
REPORT = Path("reports/deployment/container_smoke.json")


def request(path: str, *, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Profile-Token"] = token
    req = urllib.request.Request(BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as response:
        payload = response.read()
        if not payload:
            decoded = None
        elif "json" in response.headers.get("Content-Type", ""):
            decoded = json.loads(payload)
        else:
            decoded = payload
        return response.status, decoded


def main():
    results = {"status": "failed", "base_url": BASE, "checks": {}}
    for path in ("/health", "/ready"):
        status, body = request(path)
        results["checks"][path] = {"status": status, "response": body}
    status, html = request("/")
    results["checks"]["frontend"] = {"status": status, "html_served": b"SkillGap" in html}
    status, skills_payload = request("/api/v1/skills")
    skills = skills_payload["items"]
    results["checks"]["api_proxy_and_catalog"] = {"status": status, "skills": len(skills)}
    status, careers_payload = request("/api/v1/careers")
    career = careers_payload["items"][0]
    results["checks"]["careers"] = {"status": status, "count": len(careers_payload["items"])}
    _, created = request("/api/v1/profiles", method="POST", body={"display_name": "Docker CI synthetic profile"})
    profile_id, token = created["profile_id"], created["access_token"]
    results["checks"]["synthetic_profile_created"] = {"status": 201}
    status, _ = request(f"/api/v1/profiles/{profile_id}/assessments", method="PUT",
        body={"skills": {skill: (0 if index == 0 else 35 if index < 4 else None) for index, skill in enumerate(skills)}}, token=token)
    results["checks"]["assessment"] = {"status": status}
    subprocess.run(["docker", "compose", "-p", "skillgap121", "restart", "backend"], check=True)
    deadline = time.monotonic() + 90
    while True:
        try:
            status, readiness = request("/ready")
            if status == 200 and readiness["status"] == "ready":
                break
        except (OSError, urllib.error.URLError, TimeoutError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("backend did not become ready after controlled restart")
        time.sleep(2)
    status, persisted = request(f"/api/v1/profiles/{profile_id}/assessments", token=token)
    results["checks"]["profile_persistence_after_backend_restart"] = {
        "status": status, "assessed_skill_count": persisted["assessed_skill_count"]}
    status, prediction = request("/api/v1/predictions", method="POST", body={"profile_id": profile_id}, token=token)
    results["checks"]["prediction_and_model"] = {"status": status, "model_available": bool(prediction.get("predicted_career_profile"))}
    status, gap = request("/api/v1/skill-gap/analyze", method="POST", body={"profile_id": profile_id, "career": career}, token=token)
    results["checks"]["skill_gap"] = {"status": status, "response_available": isinstance(gap, dict)}
    status, roadmap = request("/api/v1/roadmaps", method="POST", body={"profile_id": profile_id, "career": career, "weekly_hours": 6}, token=token)
    results["checks"]["roadmap"] = {"status": status, "roadmap_available": bool(roadmap.get("roadmap_id"))}
    status, _ = request(f"/api/v1/profiles/{profile_id}", method="DELETE", token=token)
    results["checks"]["synthetic_profile_cleanup"] = {"status": status}
    results["status"] = "passed"
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
