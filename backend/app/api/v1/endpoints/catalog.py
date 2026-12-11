from fastapi import APIRouter, Request

from src.skillgap.data_validation import CAREERS, SKILLS
from backend.app.services.intelligence import require_static_data

router = APIRouter(prefix="/api/v1", tags=["Careers and skills"])


@router.get("/careers")
def careers():
    return {"items": list(CAREERS)}


@router.get("/careers/{career_id}")
def career_detail(career_id: str, request: Request):
    frame = require_static_data(request)["requirements"]
    subset = frame.loc[frame.career == career_id]
    if subset.empty:
        from backend.app.exceptions import APIProblem
        raise APIProblem(404, "career_not_found", "Career was not found.")
    return {"career": career_id, "requirements_count": len(subset), "limitations": "Illustrative authored requirements."}


@router.get("/careers/{career_id}/requirements")
def career_requirements(career_id: str, request: Request):
    frame = require_static_data(request)["requirements"]
    subset = frame.loc[frame.career == career_id]
    if subset.empty:
        from backend.app.exceptions import APIProblem
        raise APIProblem(404, "career_not_found", "Career requirements were not found.")
    return {"career": career_id, "requirements": subset.to_dict(orient="records")}


@router.get("/skills")
def skills():
    return {"items": list(SKILLS)}


@router.get("/skills/{skill_id}")
def skill_detail(skill_id: str):
    if skill_id not in SKILLS:
        from backend.app.exceptions import APIProblem
        raise APIProblem(404, "skill_not_found", "Skill was not found.")
    return {"skill_id": skill_id}


@router.get("/skills/{skill_id}/prerequisites")
def skill_prerequisites(skill_id: str, request: Request):
    graph = require_static_data(request)["graph"]
    if skill_id not in graph:
        from backend.app.exceptions import APIProblem
        raise APIProblem(404, "skill_not_found", "Skill was not found.")
    return {"skill_id": skill_id, "prerequisites": [
        {"skill_id": node, **graph.edges[node, skill_id]} for node in graph.predecessors(skill_id)]}
