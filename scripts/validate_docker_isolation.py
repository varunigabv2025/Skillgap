"""Assert Compose publication, network membership, runtime UID and health."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def docker_json(*args: str):
    output = subprocess.check_output(["docker", *args], text=True)
    return json.loads(output)


def main() -> int:
    errors: list[str] = []
    services = {name: docker_json("compose", "-p", "skillgap121", "ps", "-q", name).strip()
                for name in ("frontend", "backend", "postgres")}
    for name, container_id in services.items():
        if not container_id:
            errors.append(f"{name}: Compose returned no container ID")
    if errors:
        return fail(errors)

    inspected = {name: docker_json("inspect", container_id)[0] for name, container_id in services.items()}
    frontend_ports = inspected["frontend"].get("NetworkSettings", {}).get("Ports", {})
    bindings = frontend_ports.get("8080/tcp") or []
    assert_with(errors, any(binding.get("HostIp") == "127.0.0.1" and binding.get("HostPort") == "8080"
                            for binding in bindings),
                f"frontend 8080/tcp must bind to 127.0.0.1:8080; Docker reported {bindings!r}")
    for service, port in (("backend", "8000/tcp"), ("postgres", "5432/tcp")):
        ports = inspected[service].get("NetworkSettings", {}).get("Ports", {})
        published = {key: value for key, value in ports.items() if value}
        assert_with(errors, not published,
                    f"{service} must have no host port bindings; Docker reported {published!r}")

    expected_networks = {"skillgap121_internal", "skillgap121_public"}
    memberships = {name: set(inspected[name].get("NetworkSettings", {}).get("Networks", {}))
                   for name in services}
    assert_with(errors, expected_networks <= memberships["frontend"],
                f"frontend must join internal and public; Docker reported {sorted(memberships['frontend'])}")
    for service in ("backend", "postgres"):
        assert_with(errors, memberships[service] == {"skillgap121_internal"},
                    f"{service} must join only skillgap121_internal; Docker reported {sorted(memberships[service])}")

    network_data = docker_json("network", "inspect", *sorted(expected_networks))
    networks = {entry["Name"]: entry for entry in network_data}
    assert_with(errors, networks.get("skillgap121_internal", {}).get("Internal") is True,
                "skillgap121_internal must have Docker Internal=true")
    assert_with(errors, networks.get("skillgap121_public", {}).get("Internal") is False,
                "skillgap121_public must be a normal non-internal bridge")

    try:
        uid_text = subprocess.check_output(["docker", "exec", services["backend"], "id", "-u"], text=True).strip()
        uid = int(uid_text)
        assert_with(errors, uid > 0, f"backend runtime UID must be non-zero; actual UID is {uid}")
    except (subprocess.CalledProcessError, ValueError) as exc:
        uid = None
        errors.append(f"could not verify backend runtime UID: {type(exc).__name__}: {exc}")

    health = {name: inspected[name].get("State", {}).get("Health", {}).get("Status", "missing")
              for name in services}
    for name, state in health.items():
        assert_with(errors, state == "healthy", f"{name} must be healthy; actual health={state}")

    report = {"status": "failed" if errors else "passed", "published_bindings": {
        "frontend_8080": bindings, "backend": {"published": False}, "postgres": {"published": False}},
        "network_membership": {key: sorted(value) for key, value in memberships.items()},
        "network_internal_flags": {key: networks.get(key, {}).get("Internal") for key in expected_networks},
        "backend_runtime_uid": uid, "health": health, "errors": errors}
    path = Path("reports/deployment/container_security.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 1 if errors else 0


def assert_with(errors: list[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def fail(errors: list[str]) -> int:
    for error in errors:
        print(f"Docker isolation validation failed: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
