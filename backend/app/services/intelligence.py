from pathlib import Path

import pandas as pd

from src.skillgap.career_comparison import compare_careers
from src.skillgap.career_requirements import DEFAULT_REQUIREMENTS_PATH, load_career_requirements
from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.model_persistence import load_model
from src.skillgap.predict import validate_profile
from src.skillgap.prerequisite_graph import DEFAULT_PREREQUISITES_PATH, load_prerequisite_graph
from src.skillgap.recommendation import recommend_for_career
from src.skillgap.roadmap import generate_roadmap
from src.skillgap.skill_gap import analyze_skill_gaps
from backend.app.exceptions import APIProblem


def require_static_data(request):
    data = getattr(request.app.state, "data", None)
    if data is None:
        raise APIProblem(503, "catalog_unavailable", "Career catalogs and prerequisite data are not available.")
    return data


def load_static(settings):
    requirements = load_career_requirements(settings.dataset_directory / "career_skills.csv")
    resources = pd.read_csv(settings.dataset_directory / "resources.csv")
    projects = pd.read_csv(settings.dataset_directory / "projects.csv")
    graph = load_prerequisite_graph(settings.configuration_directory / "skill_prerequisites.json")
    return {"requirements": requirements, "resources": resources, "projects": projects, "graph": graph}


def load_runtime_model(settings):
    try:
        return load_model(settings.model_artifact_path)
    except (OSError, ValueError, ImportError, EOFError, AttributeError):
        return None, None


def skill_profile_from_rows(rows):
    latest = {}
    for row in rows:
        if row.skill_id not in latest or row.assessed_at > latest[row.skill_id].assessed_at:
            latest[row.skill_id] = row
    return {skill: (latest[skill].proficiency if skill in latest else None) for skill in SKILLS}


def predict_with_model(model, metadata, profile):
    clean = validate_profile(profile)
    frame = pd.DataFrame([clean], columns=list(SKILLS))
    label = str(model.predict(frame)[0])
    classes = list(getattr(model, "classes_", metadata["career_labels"]))
    probability = getattr(model, "predict_proba", None)
    scores = [] if not callable(probability) else sorted(
        [{"career": str(name), "score": float(score)} for name, score in zip(classes, probability(frame)[0], strict=True)],
        key=lambda item: item["score"], reverse=True)
    return {"predicted_career_profile": label, "ranked_class_scores": scores,
            "assessed_skill_count": sum(value is not None for value in profile.values()),
            "interpretation": "Experimental fit to generated synthetic career profiles; not a judgment of ability, employability, or career suitability."}


def serialize_gap(profile, career, data):
    result = analyze_skill_gaps(profile, career, data["requirements"])
    output = result.to_dict()
    return output


def serialize_comparison(profile, data):
    return compare_careers(profile, data["requirements"]).to_dict()


def serialize_recommendations(profile, career, data, *, top_k=5, resource_type=None, difficulty=None, available_hours=None, preferred_skills=()):
    from src.skillgap.resource_recommender import ResourcePreferences
    prefs = ResourcePreferences(resource_type=resource_type, difficulty=difficulty, available_hours=available_hours,
                                preferred_skills=tuple(preferred_skills), max_recommendations=top_k)
    return recommend_for_career(profile, career, requirements=data["requirements"], resources=data["resources"],
                                projects=data["projects"], top_k=top_k, preferences=prefs,
                                project_difficulty=difficulty, available_project_hours=available_hours,
                                preferred_skills=tuple(preferred_skills)).to_dict()


def serialize_roadmap(profile, career, graph, weekly_hours, profile_id, *, previous_tasks=None):
    return generate_roadmap(profile, career, graph=graph, weekly_hours=weekly_hours,
                            student_id=profile_id, previous_tasks=previous_tasks)
