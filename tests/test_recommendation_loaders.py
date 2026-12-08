import pytest

from src.skillgap.generate_dataset import generate_learning_resources, generate_project_recommendations
from src.skillgap.project_loader import ProjectDataError, filter_projects, load_projects
from src.skillgap.resource_loader import ResourceDataError, filter_resources, load_resources


def test_resource_catalog_validates_and_filters():
    resources = load_resources(generate_learning_resources())
    assert len(resources) == 30
    assert len(filter_resources(resources, skill="python", difficulty="beginner")) == 1
    assert len(filter_resources(resources, resource_type="tutorial", max_hours=8)) > 0
    backend_resources = filter_resources(resources, career="Machine Learning Engineer")
    assert "web_development" not in set(backend_resources["skill"])


def test_resource_loader_rejects_duplicate_ids_and_unknown_skill():
    resources = generate_learning_resources()
    resources.loc[1, "resource_id"] = resources.loc[0, "resource_id"]
    with pytest.raises(ResourceDataError):
        load_resources(resources)
    with pytest.raises(ResourceDataError):
        load_resources(generate_learning_resources().drop(columns=["title"]))
    resources = generate_learning_resources()
    resources.loc[0, "skill"] = "cryptography"
    with pytest.raises(ResourceDataError):
        load_resources(resources)


def test_project_catalog_and_filters():
    projects = load_projects(generate_project_recommendations())
    assert len(projects) == 24
    assert len(filter_projects(projects, skill="sql", career="Data Engineer")) > 0
    assert len(filter_projects(projects, difficulty="beginner", max_hours=10)) > 0


def test_project_loader_rejects_invalid_career_and_duration():
    projects = generate_project_recommendations()
    projects.loc[0, "relevant_careers"] = "Unlisted"
    with pytest.raises(ProjectDataError):
        load_projects(projects)
    projects = generate_project_recommendations()
    projects.loc[0, "estimated_hours"] = 0
    with pytest.raises(ProjectDataError):
        load_projects(projects)
