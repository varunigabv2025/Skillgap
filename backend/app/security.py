import hashlib
import secrets

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from .database import get_db
from .exceptions import APIProblem
from .models import StudentProfile
from .repositories import ProfileRepository


def issue_profile_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_profile(profile_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)) -> StudentProfile:
    if not x_profile_token or not x_profile_token.strip():
        raise APIProblem(401, "profile_access_required", "A profile access token is required.")
    profile = ProfileRepository.get(db, profile_id)
    if profile is None or not secrets.compare_digest(profile.token_hash, token_hash(x_profile_token)):
        raise APIProblem(404, "profile_not_found", "Profile was not found or access was denied.")
    return profile
