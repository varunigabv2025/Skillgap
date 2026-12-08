from fastapi import APIRouter

from .endpoints import catalog, explainability, health, intelligence, profiles, roadmaps

api_router = APIRouter()
for module in (health, catalog, profiles, intelligence, roadmaps, explainability):
    api_router.include_router(module.router)
