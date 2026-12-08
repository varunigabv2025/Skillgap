"""Experimental synthetic-profile predictions from a trusted trained artifact."""

from __future__ import annotations

import argparse
import json
import math
from numbers import Real
from pathlib import Path
from typing import Any

import pandas as pd

from .data_validation import CAREERS, SKILLS
from .model_persistence import ModelArtifactError, load_model
from .train_model import DEFAULT_MODEL_DIR, ROOT

MIN_ASSESSED_SKILLS = 3
PREDICTION_NOTE = (
    "Experimental matching to generated synthetic career profiles; not career suitability, "
    "employability, or a judgment of ability. Class scores are not guaranteed confidence."
)


class PredictionInputError(ValueError):
    """Raised for invalid or insufficient student skill inputs."""


class ModelUnavailableError(RuntimeError):
    """Raised when a valid locally generated classifier is not available."""


def validate_profile(profile: Any) -> dict[str, float | None]:
    if not isinstance(profile, dict):
        raise PredictionInputError("each profile must be a dictionary of skill scores")
    unknown = sorted(set(profile) - set(SKILLS))
    if unknown:
        raise PredictionInputError(f"unsupported feature name(s): {', '.join(unknown)}")
    normalized: dict[str, float | None] = {}
    assessed = 0
    for skill in SKILLS:
        value = profile.get(skill)
        if value is None:
            normalized[skill] = math.nan
            continue
        if isinstance(value, bool) or not isinstance(value, Real):
            raise PredictionInputError(f"'{skill}' must be a numeric score from 0 to 100, or null if unassessed")
        score = float(value)
        if not math.isfinite(score) or not 0 <= score <= 100:
            raise PredictionInputError(f"'{skill}' must be a finite score between 0 and 100")
        normalized[skill] = score
        assessed += 1
    if assessed < MIN_ASSESSED_SKILLS:
        raise PredictionInputError(f"at least {MIN_ASSESSED_SKILLS} assessed skill scores are required; got {assessed}")
    return normalized


def predict_profiles(profiles: dict[str, Any] | list[dict[str, Any]], *, model_dir: str | Path = DEFAULT_MODEL_DIR) -> dict[str, Any] | list[dict[str, Any]]:
    """Predict one or more profiles; missing skill keys/nulls remain distinct from zero."""
    single = isinstance(profiles, dict)
    batch = [profiles] if single else profiles
    if not isinstance(batch, list) or not batch:
        raise PredictionInputError("provide one profile dictionary or a non-empty list of profiles")
    profile_ids: list[str | None] = []
    prepared: list[dict[str, float | None]] = []
    for profile in batch:
        if isinstance(profile, dict) and "profile_id" in profile:
            profile_id = profile["profile_id"]
            if not isinstance(profile_id, str) or not profile_id.strip():
                raise PredictionInputError("profile_id must be a non-empty string")
            profile_ids.append(profile_id)
            profile = {key: value for key, value in profile.items() if key != "profile_id"}
        else:
            profile_ids.append(None)
        prepared.append(validate_profile(profile))
    try:
        model, metadata = load_model(model_dir)
    except (FileNotFoundError, ModelArtifactError, OSError, ValueError, EOFError, ImportError, AttributeError) as exc:
        raise ModelUnavailableError(f"trained model is missing or incompatible: {exc}") from exc
    frame = pd.DataFrame(prepared, columns=list(SKILLS))
    labels = model.predict(frame)
    probability_fn = getattr(model, "predict_proba", None)
    class_scores = probability_fn(frame) if callable(probability_fn) else None
    model_classes = list(getattr(model, "classes_", metadata["career_labels"]))
    results: list[dict[str, Any]] = []
    for index, label in enumerate(labels):
        scores = []
        if class_scores is not None:
            scores = sorted(
                [{"career": str(career), "score": float(score)} for career, score in zip(model_classes, class_scores[index], strict=True)],
                key=lambda item: item["score"], reverse=True,
            )
        results.append({
            "profile_id": profile_ids[index],
            "predicted_career_profile": str(label),
            "ranked_class_scores": scores,
            "class_score_type": "model_probability_not_confidence" if scores else None,
            "assessed_skill_count": int(sum(not math.isnan(v) for v in prepared[index].values())),
            "feature_order": list(SKILLS),
            "interpretation": PREDICTION_NOTE,
            "synthetic_data": True,
            "model_name": metadata["model_name"],
        })
    return results[0] if single else results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--profile-json", type=Path)
    inputs.add_argument("--examples", type=Path)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--output", type=Path, help="Optional JSON output path")
    args = parser.parse_args()
    input_path = args.profile_json or args.examples
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    source_profiles = payload.get("profiles") if isinstance(payload, dict) and "profiles" in payload else payload
    predictions = predict_profiles(source_profiles, model_dir=args.model_dir)
    if isinstance(predictions, dict):
        predictions = [predictions]
    output = {"notice": PREDICTION_NOTE, "predictions": predictions}
    serialized = json.dumps(output, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
