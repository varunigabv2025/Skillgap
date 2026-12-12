from __future__ import annotations

import json
from unittest.mock import call, patch

import pytest

from scripts import validate_docker_isolation as validation


def test_container_ids_use_plain_text_and_accept_one_id():
    with patch.object(validation, "docker_text", return_value="abc123\n") as run_text:
        assert validation.container_ids("backend") == ["abc123"]
    run_text.assert_called_once_with("compose", "-p", "skillgap121", "ps", "-q", "backend")


def test_container_ids_can_select_stopped_migration_container():
    with patch.object(validation, "docker_text", return_value="migrate-id\n") as run_text:
        assert validation.container_ids("migrate", include_stopped=True) == ["migrate-id"]
    run_text.assert_called_once_with("compose", "-p", "skillgap121", "ps", "-a", "-q", "migrate")


@pytest.mark.parametrize("output, message", [
    ("\n", "no container IDs"),
    ("one\ntwo\n", "expected exactly one"),
])
def test_container_ids_reject_empty_or_multiple_ids(output, message):
    with patch.object(validation, "docker_text", return_value=output):
        with pytest.raises(RuntimeError, match=message):
            validation.container_ids("frontend")


def test_docker_json_parses_only_json_commands():
    payload = [{"Id": "abc", "State": {"Status": "running"}}]
    with patch.object(validation.subprocess, "check_output", return_value=json.dumps(payload)) as run:
        assert validation.docker_json("inspect", "abc") == payload
    run.assert_called_once_with(["docker", "inspect", "abc"], text=True)


def test_docker_json_reports_malformed_json():
    with patch.object(validation.subprocess, "check_output", return_value="plain container ID"):
        with pytest.raises(RuntimeError, match="malformed JSON"):
            validation.docker_json("inspect", "abc")


def test_inspect_container_uses_structured_json():
    container = {"Id": "abc", "State": {"Status": "exited", "ExitCode": 0}}
    with patch.object(validation, "docker_json", return_value=[container]) as run_json:
        assert validation.inspect_container("abc") == container
    run_json.assert_called_once_with("inspect", "abc")


def test_compose_network_validation_keeps_only_frontend_on_public():
    compose = {
        "services": {
            "migrate": {"networks": {"internal": {}}},
            "backend": {"networks": {"internal": {}}},
            "postgres": {"networks": {"internal": {}}},
            "frontend": {"networks": {"internal": {}, "public": {}}},
        },
        "networks": {"internal": {"internal": True}, "public": {"driver": "bridge"}},
    }
    errors = []
    actual = validation.validate_compose_networks(compose, errors)
    assert not errors
    assert actual["migrate"] == {"internal"}
    assert actual["backend"] == {"internal"}
    assert actual["postgres"] == {"internal"}
    assert actual["frontend"] == {"internal", "public"}


def test_health_poll_waits_through_starting_transition():
    starting = {"State": {"Health": {"Status": "starting"}}}
    healthy = {"State": {"Health": {"Status": "healthy"}}}
    states = iter([starting, healthy])
    clock_values = iter([0.0, 1.0, 2.0])
    with patch.object(validation, "inspect_container", side_effect=lambda _: next(states)) as inspect:
        result = validation.wait_for_health("frontend", "frontend-id", timeout=10, interval=1,
                                            clock=lambda: next(clock_values), sleep=lambda _: None)
    assert result == healthy
    assert inspect.call_args_list == [call("frontend-id"), call("frontend-id")]


def test_health_poll_has_bounded_timeout():
    starting = {"State": {"Health": {"Status": "starting"}}}
    ticks = iter([0.0, 1.0, 3.0])
    with patch.object(validation, "inspect_container", return_value=starting):
        with pytest.raises(TimeoutError, match="did not become healthy"):
            validation.wait_for_health("frontend", "frontend-id", timeout=2, interval=1,
                                       clock=lambda: next(ticks), sleep=lambda _: None)


@pytest.mark.parametrize("state, exit_code, expected", [
    ("exited", 0, True),
    ("exited", 1, False),
    ("running", None, False),
])
def test_migration_exit_state_is_checked(state, exit_code, expected):
    errors = []
    validation.validate_migration_state({"State": {"Status": state, "ExitCode": exit_code}}, errors)
    assert (not errors) is expected
