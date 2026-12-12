"""Assert Compose publication, network membership, runtime UID and service state."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable


PROJECT = "skillgap121"
HEALTH_TIMEOUT_SECONDS = 180
HEALTH_POLL_SECONDS = 5


def docker_text(*args: str) -> str:
    """Run a Docker command whose output is plain text."""
    return subprocess.check_output(["docker", *args], text=True)


def docker_json(*args: str):
    """Run a Docker command that is documented to return JSON."""
    command = ["docker", *args]
    output = subprocess.check_output(command, text=True)
    try:
        return json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Docker command returned malformed JSON ({' '.join(command)}): {exc}") from exc


def container_ids(service: str, *, include_stopped: bool = False) -> list[str]:
    command = ["compose", "-p", PROJECT, "ps"]
    if include_stopped:
        command.append("-a")
    command.extend(["-q", service])
    output = docker_text(*command)
    ids = [line.strip() for line in output.splitlines() if line.strip()]
    if not ids:
        raise RuntimeError(f"{service}: docker compose ps returned no container IDs")
    if len(ids) != 1:
        raise RuntimeError(f"{service}: expected exactly one container ID, received {len(ids)}: {ids!r}")
    return ids


def inspect_container(container_id: str) -> dict:
    inspected = docker_json("inspect", container_id)
    if not isinstance(inspected, list) or len(inspected) != 1 or not isinstance(inspected[0], dict):
        raise RuntimeError(f"docker inspect {container_id} must return exactly one container object")
    return inspected[0]


def wait_for_health(
    service: str,
    container_id: str,
    *,
    timeout: int = HEALTH_TIMEOUT_SECONDS,
    interval: int = HEALTH_POLL_SECONDS,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    deadline = clock() + timeout
    last = "not inspected"
    while True:
        data = inspect_container(container_id)
        state = data.get("State", {})
        last = state.get("Health", {}).get("Status", "missing")
        if last == "healthy":
            return data
        if last in {"unhealthy", "missing"}:
            raise RuntimeError(f"{service}: health check failed; actual state={last}")
        if clock() >= deadline:
            raise TimeoutError(f"{service}: health did not become healthy within {timeout}s; last state={last}")
        sleep(interval)


def assert_with(errors: list[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def validate_compose_networks(compose: dict, errors: list[str]) -> dict[str, set[str]]:
    service_networks = {name: set(service.get("networks", {}))
                        for name, service in compose.get("services", {}).items()}
    expected = {"migrate": {"internal"}, "backend": {"internal"}, "postgres": {"internal"},
                "frontend": {"internal", "public"}}
    for service, networks in expected.items():
        assert_with(errors, service_networks.get(service) == networks,
                    f"{service} service networks must be {sorted(networks)}; "
                    f"Compose reported {sorted(service_networks.get(service, set()))}")
    declared = compose.get("networks", {})
    assert_with(errors, declared.get("internal", {}).get("internal") is True,
                "Compose internal network must be declared internal")
    assert_with(errors, declared.get("public", {}).get("internal", False) is False,
                "Compose public network must not be internal")
    return service_networks


def validate_migration_state(migration: dict, errors: list[str]) -> dict:
    state = migration.get("State", {})
    assert_with(errors, state.get("Status") == "exited",
                f"migrate must have exited; actual state={state.get('Status')!r}")
    assert_with(errors, state.get("ExitCode") == 0,
                f"migrate must exit 0; actual exit code={state.get('ExitCode')!r}")
    return state


def fail(errors: list[str]) -> int:
    for error in errors:
        print(f"Docker isolation validation failed: {error}", file=sys.stderr)
    return 1


def main() -> int:
    errors: list[str] = []
    try:
        ids = {name: container_ids(name)[0] for name in ("frontend", "backend", "postgres")}
        migration_id = container_ids("migrate", include_stopped=True)[0]
        migration = inspect_container(migration_id)
        migration_state = validate_migration_state(migration, errors)

        inspected = {name: wait_for_health(name, container_id) for name, container_id in ids.items()}
        frontend_ports = inspected["frontend"].get("NetworkSettings", {}).get("Ports", {})
        bindings = frontend_ports.get("8080/tcp") or []
        assert_with(errors, any(binding.get("HostIp") == "127.0.0.1" and binding.get("HostPort") == "8080"
                                for binding in bindings),
                    f"frontend 8080/tcp must bind to 127.0.0.1:8080; Docker reported {bindings!r}")
        for service in ("backend", "postgres"):
            ports = inspected[service].get("NetworkSettings", {}).get("Ports", {})
            published = {key: value for key, value in ports.items() if value}
            assert_with(errors, not published,
                        f"{service} must have no host port bindings; Docker reported {published!r}")

        expected_networks = {"skillgap121_internal", "skillgap121_public"}
        memberships = {name: set(inspected[name].get("NetworkSettings", {}).get("Networks", {}))
                       for name in ids}
        assert_with(errors, memberships["frontend"] == expected_networks,
                    f"frontend must join exactly internal and public; Docker reported {sorted(memberships['frontend'])}")
        for service in ("backend", "postgres"):
            assert_with(errors, memberships[service] == {"skillgap121_internal"},
                        f"{service} must join only skillgap121_internal; Docker reported {sorted(memberships[service])}")
        network_data = docker_json("network", "inspect", *sorted(expected_networks))
        networks = {entry["Name"]: entry for entry in network_data}
        assert_with(errors, networks.get("skillgap121_internal", {}).get("Internal") is True,
                    "skillgap121_internal must have Docker Internal=true")
        assert_with(errors, networks.get("skillgap121_public", {}).get("Internal") is False,
                    "skillgap121_public must be a normal non-internal bridge")

        compose = docker_json("compose", "-p", PROJECT, "config", "--format", "json")
        service_networks = validate_compose_networks(compose, errors)

        uid_text = docker_text("exec", ids["backend"], "id", "-u").strip()
        try:
            uid = int(uid_text)
        except ValueError as exc:
            raise RuntimeError(f"backend runtime UID must be numeric; Docker returned {uid_text!r}") from exc
        assert_with(errors, uid > 0, f"backend runtime UID must be non-zero; actual UID is {uid}")

        health = {name: inspected[name].get("State", {}).get("Health", {}).get("Status", "missing")
                  for name in ids}
        report = {"status": "failed" if errors else "passed",
                  "published_bindings": {"frontend_8080": bindings,
                                         "backend": {"published": False}, "postgres": {"published": False}},
                  "network_membership": {key: sorted(value) for key, value in memberships.items()},
                  "compose_networks": {key: sorted(value) for key, value in service_networks.items()},
                  "network_internal_flags": {key: networks.get(key, {}).get("Internal") for key in expected_networks},
                  "backend_runtime_uid": uid, "migration": {"status": migration_state.get("Status"),
                  "exit_code": migration_state.get("ExitCode")}, "health": health, "errors": errors}
    except (subprocess.CalledProcessError, RuntimeError, TimeoutError) as exc:
        return fail([str(exc)])

    path = Path("reports/deployment/container_security.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
