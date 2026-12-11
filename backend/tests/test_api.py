import pytest


def test_health_readiness_and_catalog(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/api/v1/careers").status_code == 200
    assert client.get("/api/v1/skills").status_code == 200
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    methods = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
    assert sum(1 for item in openapi.json()["paths"].values()
               for method in item if method.lower() in methods) == 44


def test_profile_token_is_returned_once_and_required(client, profile):
    profile_id, token = profile
    assert client.get(f"/api/v1/profiles/{profile_id}").status_code == 401
    assert client.get(f"/api/v1/profiles/{profile_id}", headers={"X-Profile-Token": token}).status_code == 200


def test_cross_profile_access_is_rejected(client, profile):
    profile_id, _ = profile
    other = client.post("/api/v1/profiles", json={}).json()
    response = client.get(f"/api/v1/profiles/{profile_id}", headers={"X-Profile-Token": other["access_token"]})
    assert response.status_code == 404


def test_second_profile_token_cannot_access_or_mutate_first_profiles_routes(client, profile):
    profile_id, _ = profile
    other = client.post("/api/v1/profiles", json={"display_name": "synthetic other profile"}).json()
    headers = {"X-Profile-Token": other["access_token"]}
    requests = [
        ("GET", f"/api/v1/profiles/{profile_id}", None),
        ("PATCH", f"/api/v1/profiles/{profile_id}", {"display_name": "unauthorized"}),
        ("DELETE", f"/api/v1/profiles/{profile_id}", None),
        ("GET", f"/api/v1/profiles/{profile_id}/assessments", None),
        ("PUT", f"/api/v1/profiles/{profile_id}/assessments", {"skills": {"python": 25}}),
        ("GET", f"/api/v1/profiles/{profile_id}/assessment-history", None),
        ("GET", f"/api/v1/profiles/{profile_id}/predictions", None),
        ("GET", f"/api/v1/profiles/{profile_id}/skill-gap-history", None),
        ("GET", f"/api/v1/profiles/{profile_id}/roadmaps", None),
        ("POST", "/api/v1/predictions", {"profile_id": profile_id}),
        ("POST", "/api/v1/predictions/batch", {"profiles": [
            {"profile_id": profile_id, "skills": {"python": 20}}]}),
        ("POST", "/api/v1/skill-gap/analyze", {"profile_id": profile_id, "career": "Data Scientist"}),
        ("POST", "/api/v1/skill-gap/compare", {"profile_id": profile_id}),
        ("POST", "/api/v1/recommendations/resources", {"profile_id": profile_id, "career": "Data Scientist"}),
        ("POST", "/api/v1/recommendations/projects", {"profile_id": profile_id, "career": "Data Scientist"}),
        ("POST", "/api/v1/recommendations/combined", {"profile_id": profile_id, "career": "Data Scientist"}),
        ("POST", "/api/v1/roadmaps", {"profile_id": profile_id, "career": "Data Scientist"}),
        ("POST", "/api/v1/explainability/prediction", {"profile_id": profile_id}),
        ("POST", "/api/v1/explainability/sensitivity", {"profile_id": profile_id}),
        ("POST", "/api/v1/explainability/counterfactual", {
            "profile_id": profile_id, "target_career": "Data Scientist"}),
    ]
    for method, path, body in requests:
        response = client.request(method, path, headers=headers, json=body)
        assert response.status_code == 404, f"{method} {path}: {response.status_code} {response.text}"

    owner = client.get(f"/api/v1/profiles/{profile_id}", headers={"X-Profile-Token": profile[1]})
    assert owner.status_code == 200
    assert owner.json()["display_name"] == "Test learner"
    assert client.get(f"/api/v1/profiles/{other['profile_id']}", headers=headers).status_code == 200


def test_assessment_validation_and_unassessed_remains_null(client, profile):
    profile_id, token = profile
    headers = {"X-Profile-Token": token}
    invalid = client.put(f"/api/v1/profiles/{profile_id}/assessments", headers=headers,
                         json={"skills": {"python": 101}})
    assert invalid.status_code == 422
    valid = client.put(f"/api/v1/profiles/{profile_id}/assessments", headers=headers,
                       json={"skills": {"python": 0, "sql": 70}})
    assert valid.status_code == 200
    scores = client.get(f"/api/v1/profiles/{profile_id}/assessments", headers=headers).json()["skills"]
    assert scores["python"] == 0
    assert scores["deep_learning"] is None
    cleared = client.put(f"/api/v1/profiles/{profile_id}/assessments", headers=headers,
                         json={"skills": {"python": None}})
    assert cleared.status_code == 200
    assert cleared.json()["skills"]["python"] is None


def test_invalid_fields_and_delete(client, profile):
    profile_id, token = profile
    headers = {"X-Profile-Token": token}
    assert client.post("/api/v1/profiles", json={"unexpected": 1}).status_code == 422
    assert client.delete(f"/api/v1/profiles/{profile_id}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/profiles/{profile_id}", headers=headers).status_code == 404


def test_streamed_request_size_limit_and_cors_origin_validation():
    from pydantic import ValidationError
    from fastapi.testclient import TestClient

    from backend.app.config import Settings
    from backend.app.main import create_app

    with pytest.raises(ValidationError):
        Settings(allowed_cors_origins=["*"])
    app = create_app(settings=Settings(environment="test", max_request_bytes=32))
    with TestClient(app) as limited_client:
        response = limited_client.post("/api/v1/profiles", content=b"x" * 64,
                                       headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_model_unavailable_is_explicit(client, profile):
    profile_id, token = profile
    model, metadata = client.app.state.model, client.app.state.model_metadata
    client.app.state.model = None
    client.app.state.model_metadata = None
    try:
        response = client.post("/api/v1/predictions", headers={"X-Profile-Token": token},
                               json={"profile_id": profile_id, "skills": {"python": 90, "sql": 50, "statistics": 60}})
    finally:
        client.app.state.model, client.app.state.model_metadata = model, metadata
    assert response.status_code == 503


def test_batch_authorization_failure_rolls_back_all_predictions(client, profile):
    profile_id, token = profile
    if client.app.state.model is None:
        pytest.skip("trained Phase 4 artifact is unavailable")
    response = client.post("/api/v1/predictions/batch", headers={"X-Profile-Token": token}, json={"profiles": [
        {"profile_id": profile_id, "skills": {"python": 90, "sql": 50, "statistics": 60}},
        {"profile_id": "not-owned", "skills": {"python": 90, "sql": 50, "statistics": 60}},
    ]})
    assert response.status_code == 404
    history = client.get(f"/api/v1/profiles/{profile_id}/predictions", headers={"X-Profile-Token": token})
    assert history.status_code == 200
    assert history.json()["items"] == []


def test_roadmap_routes_use_persisted_roadmap_and_task_ids(client, profile):
    profile_id, token = profile
    headers = {"X-Profile-Token": token}
    created = client.post("/api/v1/roadmaps", headers=headers,
                          json={"profile_id": profile_id, "career": "Machine Learning Engineer"})
    assert created.status_code == 201
    roadmap = created.json()
    roadmap_id = roadmap["roadmap_id"]
    fetched = client.get(f"/api/v1/roadmaps/{roadmap_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["roadmap_id"] == roadmap_id
    tasks = client.get(f"/api/v1/roadmaps/{roadmap_id}/tasks", headers=headers)
    assert tasks.status_code == 200
    assert {task["task_id"] for task in roadmap["tasks"]} == {
        task["task_id"] for task in tasks.json()["items"]
    }


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", "/api/v1/profiles/p", None),
    ("PATCH", "/api/v1/profiles/p", {"display_name": "updated"}),
    ("DELETE", "/api/v1/profiles/p", None),
    ("GET", "/api/v1/profiles/p/assessments", None),
    ("PUT", "/api/v1/profiles/p/assessments", {"skills": {"python": 10}}),
    ("GET", "/api/v1/profiles/p/assessment-history", None),
    ("POST", "/api/v1/predictions", {"profile_id": "p"}),
    ("POST", "/api/v1/predictions/batch", {"profiles": [{"profile_id": "p"}]}),
    ("GET", "/api/v1/profiles/p/predictions", None),
    ("POST", "/api/v1/skill-gap/analyze", {"profile_id": "p", "career": "Data Scientist"}),
    ("POST", "/api/v1/skill-gap/compare", {"profile_id": "p"}),
    ("GET", "/api/v1/profiles/p/skill-gap-history", None),
    ("POST", "/api/v1/recommendations/resources", {"profile_id": "p", "career": "Data Scientist"}),
    ("POST", "/api/v1/recommendations/projects", {"profile_id": "p", "career": "Data Scientist"}),
    ("POST", "/api/v1/recommendations/combined", {"profile_id": "p", "career": "Data Scientist"}),
    ("POST", "/api/v1/roadmaps", {"profile_id": "p", "career": "Data Scientist"}),
    ("GET", "/api/v1/profiles/p/roadmaps", None),
    ("GET", "/api/v1/roadmaps/r", None),
    ("GET", "/api/v1/roadmaps/r/tasks", None),
    ("GET", "/api/v1/roadmaps/r/schedule", None),
    ("GET", "/api/v1/roadmaps/r/milestones", None),
    ("GET", "/api/v1/roadmaps/r/next-tasks", None),
    ("PATCH", "/api/v1/roadmaps/r/tasks/t", {"status": "in_progress"}),
    ("POST", "/api/v1/roadmaps/r/reassessments", {"skill_id": "python", "proficiency": 0}),
    ("GET", "/api/v1/roadmaps/r/progress", None),
    ("GET", "/api/v1/roadmaps/r/progress-history", None),
    ("POST", "/api/v1/roadmaps/r/revise", {"skill_id": "python", "proficiency": 0}),
    ("GET", "/api/v1/roadmaps/r/revisions", None),
    ("POST", "/api/v1/explainability/prediction", {"profile_id": "p"}),
    ("POST", "/api/v1/explainability/sensitivity", {"profile_id": "p"}),
    ("POST", "/api/v1/explainability/counterfactual", {"profile_id": "p", "target_career": "Data Scientist"}),
])
def test_all_profile_scoped_api_routes_reject_missing_credentials(client, method, path, body):
    response = client.request(method, path, json=body)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "profile_access_required"


def test_empty_profile_token_is_rejected(client, profile):
    profile_id, _ = profile
    for token in ("", "   "):
        response = client.get(f"/api/v1/profiles/{profile_id}", headers={"X-Profile-Token": token})
        assert response.status_code == 401


def test_sensitive_input_is_not_echoed_by_validation_errors(client):
    secret_like_value = "synthetic-private-name-" + ("x" * 120)
    response = client.post("/api/v1/profiles", json={"display_name": secret_like_value})
    assert response.status_code == 422
    assert secret_like_value not in response.text


def test_request_logs_do_not_include_profile_ids_or_credentials(client, profile, caplog):
    profile_id, token = profile
    caplog.set_level("INFO", logger="skillgap.http")
    response = client.get(f"/api/v1/profiles/{profile_id}", headers={"X-Profile-Token": token})
    assert response.status_code == 200
    application_logs = "\n".join(record.getMessage() for record in caplog.records
                                   if record.name == "skillgap.http")
    assert profile_id not in application_logs
    assert token not in application_logs


def test_client_request_id_is_not_echoed_into_logs(client, caplog):
    from uuid import UUID

    supplied = "synthetic-private-request-secret"
    caplog.set_level("INFO", logger="skillgap.http")
    response = client.get("/health", headers={"X-Request-ID": supplied})
    assert response.status_code == 200
    assert str(UUID(response.headers["x-request-id"])) == response.headers["x-request-id"]
    assert supplied not in caplog.text


def test_unexpected_error_response_and_logs_do_not_echo_exception_data(client, caplog):
    from fastapi.testclient import TestClient

    secret_like_value = "synthetic-private-error-payload"

    def fail_with_private_value():
        raise RuntimeError(secret_like_value)

    client.app.add_api_route("/quality-test-error", fail_with_private_value, methods=["GET"])
    caplog.set_level("ERROR")
    safe_client = TestClient(client.app, raise_server_exceptions=False)
    response = safe_client.get("/quality-test-error")
    assert response.status_code == 500
    assert secret_like_value not in response.text
    assert secret_like_value not in caplog.text
    assert "RuntimeError" in caplog.text


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", "/api/v1/careers/Data%20Scientist", None),
    ("GET", "/api/v1/careers/Data%20Scientist/requirements", None),
    ("GET", "/api/v1/skills/python/prerequisites", None),
    ("POST", "/api/v1/skill-gap/analyze", {"profile_id": "profile", "career": "Data Scientist"}),
    ("POST", "/api/v1/skill-gap/compare", {"profile_id": "profile"}),
    ("POST", "/api/v1/recommendations/resources", {"profile_id": "profile", "career": "Data Scientist"}),
    ("POST", "/api/v1/recommendations/projects", {"profile_id": "profile", "career": "Data Scientist"}),
    ("POST", "/api/v1/recommendations/combined", {"profile_id": "profile", "career": "Data Scientist"}),
    ("POST", "/api/v1/roadmaps", {"profile_id": "profile", "career": "Data Scientist"}),
])
def test_static_data_unavailable_returns_503_without_partial_records(client, profile, method, path, body, monkeypatch):
    from backend.app.api.v1.endpoints import health

    # Keep readiness checks inside the fixture's disposable SQLite database;
    # never connect to a developer's configured PostgreSQL instance here.
    monkeypatch.setattr(health, "SessionLocal", client.app.state.test_sessionmaker)
    profile_id, token = profile
    original = client.app.state.data
    client.app.state.data = None
    try:
        readiness = client.get("/ready")
        assert readiness.status_code == 503
        assert readiness.json()["components"]["datasets"] is False
        request_body = {**body, "profile_id": profile_id} if body and "profile_id" in body else body
        response = client.request(method, path, json=request_body,
                                  headers={"X-Profile-Token": token} if body and "profile_id" in body else None)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "catalog_unavailable"
        history = client.get(f"/api/v1/profiles/{profile_id}/skill-gap-history",
                             headers={"X-Profile-Token": token})
        assert history.status_code == 200
        assert history.json()["items"] == []
    finally:
        client.app.state.data = original


def test_public_catalog_and_client_openapi_contract_match(client):
    from pathlib import Path

    api_schema = client.get("/openapi.json").json()
    frontend_schema = __import__("json").loads(
        (Path(__file__).resolve().parents[2] / "frontend" / "openapi.json").read_text(encoding="utf-8"))
    assert set(api_schema["paths"]) == set(frontend_schema["paths"])
    for path, operations in api_schema["paths"].items():
        assert set(operations) == set(frontend_schema["paths"][path])


def test_repeated_task_transition_conflicts_without_duplicate_progress_event(client, profile):
    if client.app.state.data is None:
        pytest.skip("static catalog artifacts are unavailable")
    profile_id, token = profile
    headers = {"X-Profile-Token": token}
    skills = client.get("/api/v1/skills").json()["items"]
    client.put(f"/api/v1/profiles/{profile_id}/assessments", headers=headers,
               json={"skills": {skill: 80 for skill in skills}})
    response = client.post("/api/v1/roadmaps", headers=headers,
                           json={"profile_id": profile_id, "career": "Data Scientist"})
    assert response.status_code == 201
    roadmap = response.json()
    task = next((item for item in roadmap["tasks"] if item["status"] == "available"), None)
    if task is None:
        pytest.skip("planner produced no currently available task for this synthetic profile")
    path = f"/api/v1/roadmaps/{roadmap['roadmap_id']}/tasks/{task['task_id']}"
    assert client.patch(path, headers=headers, json={"status": "in_progress"}).status_code == 200
    conflict = client.patch(path, headers=headers, json={"status": "in_progress"})
    assert conflict.status_code == 409
    history = client.get(f"/api/v1/roadmaps/{roadmap['roadmap_id']}/progress-history", headers=headers)
    assert history.status_code == 200
    changed = [event for event in history.json()["items"]
               if event["event_type"] == "task_status_changed" and event["payload"].get("to") == "in_progress"]
    assert len(changed) == 1


def test_roadmap_revision_with_missing_catalog_does_not_persist_assessment(client, profile):
    profile_id, token = profile
    headers = {"X-Profile-Token": token}
    created = client.post("/api/v1/roadmaps", headers=headers,
                          json={"profile_id": profile_id, "career": "Data Scientist"})
    assert created.status_code == 201
    roadmap_id = created.json()["roadmap_id"]
    before = client.get(f"/api/v1/profiles/{profile_id}/assessment-history", headers=headers)
    assert before.status_code == 200

    original = client.app.state.data
    client.app.state.data = None
    try:
        response = client.post(f"/api/v1/roadmaps/{roadmap_id}/revise", headers=headers,
                               json={"skill_id": "python", "proficiency": 40})
        assert response.status_code == 503
        after = client.get(f"/api/v1/profiles/{profile_id}/assessment-history", headers=headers)
        assert after.status_code == 200
        assert after.json()["items"] == before.json()["items"]
        revisions = client.get(f"/api/v1/roadmaps/{roadmap_id}/revisions", headers=headers)
        assert revisions.status_code == 200 and revisions.json()["items"] == []
        assert client.get(f"/api/v1/roadmaps/{roadmap_id}", headers=headers).json()["version"] == 1
    finally:
        client.app.state.data = original
