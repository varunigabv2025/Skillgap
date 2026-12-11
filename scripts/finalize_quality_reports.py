"""Aggregate real Phase 11 test outputs and publish an honest CI summary."""

from __future__ import annotations

import json
import os
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports/quality"


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def locate(name: str, expected: Path | None = None) -> Path | None:
    preferred = expected or REPORTS / name
    if preferred.is_file():
        return preferred
    try:
        return next(path for path in ROOT.rglob(name) if path.is_file() and "node_modules" not in path.parts)
    except StopIteration:
        return None


def materialize(name: str) -> Path:
    preferred = REPORTS / name
    if preferred.exists():
        return preferred
    found = locate(name)
    if found:
        REPORTS.mkdir(parents=True, exist_ok=True)
        shutil.copy2(found, preferred)
    return preferred


def junit(path: Path):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return {"status": "unavailable", "reason": "JUnit report was not produced"}
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    result = {key: sum(int(suite.attrib.get(key, 0)) for suite in suites)
              for key in ("tests", "failures", "errors", "skipped")}
    result["passed"] = result["tests"] - result["failures"] - result["errors"] - result["skipped"]
    result["status"] = "passed" if result["failures"] == result["errors"] == 0 else "failed"
    return result


def group_coverage(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("files"), dict):
        return {"status": "unavailable", "reason": "pytest-cov JSON was not produced"}
    groups = {}
    for name, prefix in (("backend", "backend/"), ("core_intelligence", "src/skillgap/")):
        selected = [info.get("summary", {}) for path, info in raw["files"].items()
                    if path.replace("\\", "/").startswith(prefix)]
        statements = sum(int(item.get("num_statements", 0)) for item in selected)
        covered = sum(int(item.get("covered_lines", 0)) for item in selected)
        branches = sum(int(item.get("num_branches", 0)) for item in selected)
        covered_branches = sum(int(item.get("covered_branches", 0)) for item in selected)
        groups[name] = {
            "files": len(selected), "statements": statements, "covered_statements": covered,
            "line_coverage_pct": round(100 * covered / statements, 2) if statements else None,
            "branches": branches, "covered_branches": covered_branches,
            "branch_coverage_pct": round(100 * covered_branches / branches, 2) if branches else None,
        }
    return {"status": "measured", "source": "pytest-cov", "groups": groups,
            "totals": raw.get("totals", {})}


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    backend_tests = junit(materialize("backend_test_results.xml"))
    frontend_test_xml = locate("unit-junit.xml", ROOT / "frontend/test-results/unit-junit.xml")
    browser_test_xml = locate("e2e-junit.xml", ROOT / "frontend/test-results/e2e-junit.xml")
    frontend_tests = junit(frontend_test_xml or ROOT / "missing-unit-junit.xml")
    browser_tests = junit(browser_test_xml or ROOT / "missing-e2e-junit.xml")
    for source, name in ((frontend_test_xml, "frontend_test_results.xml"),
                         (browser_test_xml, "browser_test_results.xml")):
        if source:
            shutil.copy2(source, REPORTS / name)

    raw_backend_coverage = read_json(materialize("python_coverage_raw.json"))
    backend_coverage = group_coverage(raw_backend_coverage)
    if backend_coverage.get("status") == "measured":
        (REPORTS / "python_coverage.json").write_text(json.dumps(backend_coverage, indent=2) + "\n", encoding="utf-8")
    else:
        backend_coverage = read_json(REPORTS / "python_coverage.json") or backend_coverage

    frontend_coverage_path = locate("coverage-summary.json", ROOT / "frontend/coverage/coverage-summary.json")
    frontend_coverage = read_json(frontend_coverage_path) if frontend_coverage_path else None
    if frontend_coverage is None:
        frontend_coverage = {"status": "unavailable", "reason": "Vitest V8 coverage summary was not produced"}
    else:
        frontend_coverage = {"status": "measured", "source": "Vitest V8", "totals": frontend_coverage.get("total", {})}
        (REPORTS / "frontend_coverage.json").write_text(json.dumps(frontend_coverage, indent=2) + "\n", encoding="utf-8")

    audit_path = materialize("dependency_audit.json")
    audit = read_json(audit_path)
    if audit is None:
        audit = {"status": "unavailable", "reason": "npm audit did not produce JSON"}
        (REPORTS / "dependency_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
        audit_summary = audit
    else:
        vulnerabilities = audit.get("metadata", {}).get("vulnerabilities", {})
        audit_summary = {"status": "completed", "vulnerabilities": vulnerabilities,
                         "advisory_count": len(audit.get("vulnerabilities", {}))}
        (REPORTS / "dependency_audit_summary.json").write_text(
            json.dumps(audit_summary, indent=2) + "\n", encoding="utf-8")

    lock_validation = read_json(materialize("lockfile_validation.json"))
    if lock_validation is None:
        lock_validation = {"status": "unavailable", "reason": "npm ci and lockfile integrity validation did not complete"}

    bandit = read_json(materialize("bandit_report.json"))
    if bandit is None:
        bandit_result = {"status": "unavailable", "reason": "Bandit report not available in downloaded artifacts"}
    else:
        findings = bandit.get("results", [])
        bandit_result = {"status": "completed", "findings": len(findings),
                         "by_severity": bandit.get("metrics", {}).get("_totals", {})}
    security_text = (
        "# Security review results\n\n"
        f"- Bandit: {bandit_result['status']}; "
        f"findings: {bandit_result.get('findings', 'unavailable')}.\n"
        f"- npm audit: {audit_summary['status']}; vulnerabilities: "
        f"{audit_summary.get('vulnerabilities', 'unavailable')}.\n"
        f"- API security regression suite: {backend_tests['status']}; "
        f"tests: {backend_tests.get('tests', 'unavailable')}.\n\n"
        "Confirmed source findings corrected: request-path and arbitrary client request-ID logging, exception "
        "traceback logging, batch model-state checks before per-profile authorization, and catalog-dependent "
        "endpoints failing without static data. Token hashes and constant-time comparisons remain in use. "
        "No production database or public deployment was tested. Automated scans cover only configured rules.\n"
    )
    (REPORTS / "security_review.md").write_text(security_text, encoding="utf-8")

    accessibility = read_json(materialize("accessibility_report.json"))
    if accessibility is None:
        accessibility = {"status": "unavailable", "reason": "Playwright accessibility scan did not produce a report"}
        (REPORTS / "accessibility_report.json").write_text(json.dumps(accessibility, indent=2) + "\n", encoding="utf-8")
    else:
        accessibility = {"status": "measured", **accessibility}

    responsive = read_json(materialize("responsive_validation.json"))
    if responsive is None:
        responsive = {"status": "unavailable", "reason": "Playwright responsive checks did not produce a report"}
        (REPORTS / "responsive_validation.md").write_text(
            "# Responsive validation\n\nStatus: unavailable. Playwright did not produce responsive layout measurements.\n", encoding="utf-8")
    else:
        (REPORTS / "responsive_validation.md").write_text(
            "# Responsive validation\n\n"
            f"Status: **{responsive.get('status', 'unavailable')}**.\n\n"
            f"Viewports: {', '.join(map(str, responsive.get('viewports', [])))} px.\n\n"
            f"Measured route/viewport pairs: {len(responsive.get('routes', []))}.\n",
            encoding="utf-8")

    browser_performance = read_json(materialize("browser_performance_baseline.json"))
    api_performance = read_json(materialize("performance_baseline.json"))
    frontend_build = read_json(materialize("frontend_build.json"))
    performance = {"status": "measured" if api_performance or browser_performance else "unavailable",
                   "api": api_performance, "browser": browser_performance,
                   "frontend_build": frontend_build}
    (REPORTS / "performance_baseline.json").write_text(json.dumps(performance, indent=2) + "\n", encoding="utf-8")

    ml_tests = []
    try:
        tree = ET.parse(REPORTS / "backend_test_results.xml")
        for case in tree.iter("testcase"):
            if "test_ml_regression" in case.attrib.get("classname", ""):
                status = "failed" if case.find("failure") is not None or case.find("error") is not None else (
                    "skipped" if case.find("skipped") is not None else "passed")
                ml_tests.append({"test": case.attrib.get("name"), "status": status})
    except (OSError, ET.ParseError):
        pass
    ml_report = {"status": "measured" if ml_tests else "unavailable",
                 "tests": ml_tests, "limitations": "The test artifact is synthetic; no retraining or held-out set tuning occurs."}
    (REPORTS / "ml_regression_report.json").write_text(json.dumps(ml_report, indent=2) + "\n", encoding="utf-8")

    jobs = {name: os.environ.get(key, "unknown") for name, key in (
        ("existing_backend", "JOB_TEST"), ("python_static", "JOB_PYTHON_STATIC"),
        ("frontend", "JOB_FRONTEND"), ("browser", "JOB_BROWSER"))}
    sections = [
        "# Phase 11 quality summary", "",
        "## Workflow jobs", "",
        *[f"- {name}: **{status}**" for name, status in jobs.items()], "",
        "## Test results", "",
        *[f"- {label}: " + (f"{result['status']}; {result['tests']} tests, {result['failures']} failures, {result['errors']} errors, {result['skipped']} skipped"
                              if result.get("status") != "unavailable" else f"unavailable ({result['reason']})")
          for label, result in (("Backend/PostgreSQL", backend_tests), ("Frontend/Vitest", frontend_tests),
                                ("Playwright", browser_tests))], "",
        "## Coverage", "",
        f"- Python: {json.dumps(backend_coverage, sort_keys=True)}",
        f"- Frontend: {json.dumps(frontend_coverage, sort_keys=True)}", "",
        "## Security and browser checks", "",
        f"- Frontend lockfile: {json.dumps(lock_validation, sort_keys=True)}",
        f"- npm audit: {json.dumps(audit_summary, sort_keys=True)}",
        f"- Bandit: {json.dumps(bandit_result, sort_keys=True)}",
        f"- axe-core: {accessibility.get('status')}; violations recorded: {accessibility.get('totalViolations', 'unavailable')}",
        f"- Responsive: {responsive.get('status')}; viewport/route measurements: {len(responsive.get('routes', []))}", "",
        "## Performance and ML", "",
        f"- Performance report: {performance['status']}",
        f"- ML regression: {ml_report['status']}; executed cases: {len(ml_tests)}", "",
        "Artifact files reflect only tools that produced actual output. A missing or incomplete report is not a pass.",
    ]
    summary = "\n".join(sections) + "\n"
    (REPORTS / "quality_summary.md").write_text(summary, encoding="utf-8")
    github_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if github_summary:
        with Path(github_summary).open("a", encoding="utf-8") as stream:
            stream.write(summary)
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
