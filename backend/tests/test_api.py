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
