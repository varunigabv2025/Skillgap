"""Clean student profile data while recording every decision."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .data_validation import CAREERS, SKILLS, STUDENT_COLUMNS

ROOT = Path(__file__).resolve().parents[2]
CAREER_LOOKUP = {career.casefold(): career for career in CAREERS}


def validate_cleaned_students(frame: pd.DataFrame) -> None:
    missing = sorted(set(STUDENT_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"cleaned data missing columns: {', '.join(missing)}")
    if frame["student_id"].isna().any() or frame["student_id"].duplicated().any():
        raise ValueError("cleaned student_id values must be present and unique")
    if frame["career"].isna().any() or not frame["career"].isin(CAREERS).all():
        raise ValueError("cleaned career values must be canonical known careers")
    if not pd.api.types.is_bool_dtype(frame["is_synthetic"]):
        raise ValueError("is_synthetic must have boolean dtype")
    for skill in SKILLS:
        scores = frame[skill].dropna()
        if not scores.between(0, 100).all():
            raise ValueError(f"cleaned '{skill}' scores must be between 0 and 100")


def preprocess_students(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Standardize and clean a student table; keep missing skill scores missing."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("frame must be a pandas DataFrame")
    original = frame.copy(deep=True)
    cleaned = frame.copy(deep=True)
    cleaned.columns = [re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", str(c).strip().casefold())).strip("_") for c in cleaned.columns]
    if cleaned.columns.duplicated().any():
        raise ValueError("column normalization produced duplicate column names")
    missing_columns = sorted(set(STUDENT_COLUMNS) - set(cleaned.columns))
    if missing_columns:
        raise ValueError(f"student data missing required columns: {', '.join(missing_columns)}")
    missing_before = {skill: int(cleaned[skill].isna().sum()) for skill in SKILLS}
    invalid_numeric: dict[str, int] = {}
    out_of_range: dict[str, int] = {}
    for skill in SKILLS:
        original_values = cleaned[skill]
        numeric = pd.to_numeric(original_values, errors="coerce")
        invalid_numeric[skill] = int((original_values.notna() & numeric.isna()).sum())
        invalid_range = numeric.notna() & ~numeric.between(0, 100)
        out_of_range[skill] = int(invalid_range.sum())
        cleaned[skill] = numeric.mask(invalid_range).astype(float)
    cleaned["student_id"] = cleaned["student_id"].map(lambda x: x.strip() if isinstance(x, str) else x)
    cleaned["career"] = cleaned["career"].map(
        lambda x: CAREER_LOOKUP.get(x.strip().casefold(), x.strip()) if isinstance(x, str) else x
    )
    exact_mask = cleaned.duplicated(keep="first")
    exact_duplicates = int(exact_mask.sum())
    deduped = cleaned.loc[~exact_mask].copy()
    valid_id = deduped["student_id"].notna() & deduped["student_id"].astype(str).str.strip().ne("")
    conflict_ids = set(deduped.loc[valid_id & deduped["student_id"].duplicated(keep=False), "student_id"])
    conflict_mask = deduped["student_id"].isin(conflict_ids)
    missing_id_mask = ~valid_id
    invalid_career = ~deduped["career"].isin(CAREERS)
    reasons = pd.Series(index=deduped.index, dtype="object")
    reasons.loc[conflict_mask] = "conflicting_student_id"
    reasons.loc[missing_id_mask] = "missing_student_id"
    reasons.loc[invalid_career & deduped["career"].notna()] = "unknown_career"
    reasons.loc[deduped["career"].isna()] = "missing_career"
    quarantine_mask = reasons.notna()
    quarantined = deduped.loc[quarantine_mask].copy()
    quarantined["quarantine_reason"] = reasons.loc[quarantine_mask]
    kept = deduped.loc[~quarantine_mask].copy()
    for skill in SKILLS:
        # A numeric score column remains nullable when bad/missing values occur.
        kept[skill] = kept[skill].astype(float)
    # IQR flags describe potential unusual observations and do not remove them.
    outlier_counts: dict[str, int] = {}
    for skill in SKILLS:
        values = kept[skill].dropna()
        if values.empty:
            outlier_counts[skill] = 0
            continue
        q1, q3 = values.quantile([0.25, 0.75])
        iqr = q3 - q1
        outlier_counts[skill] = int(((values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr)).sum())
    validate_cleaned_students(kept)
    missing_after = {skill: int(kept[skill].isna().sum()) for skill in SKILLS}
    report: dict[str, Any] = {
        "input_rows": len(original), "clean_rows": len(kept), "quarantined_rows": len(quarantined),
        "exact_duplicate_rows_removed": exact_duplicates,
        "conflicting_student_ids": sorted(str(value) for value in conflict_ids),
        "conflicting_id_rows_quarantined": int(conflict_mask.sum()),
        "invalid_numeric_values": invalid_numeric, "out_of_range_scores": out_of_range,
        "missing_skill_values_before": missing_before, "missing_skill_values_after": missing_after,
        "quarantine_reasons": {str(k): int(v) for k, v in quarantined["quarantine_reason"].value_counts().items()},
        "outlier_flags_iqr": outlier_counts,
        "validation": {"passed": True, "missing_features_allowed": True, "valid_extremes_removed": False},
        "synthetic_data": bool(kept["is_synthetic"].all()),
    }
    return kept.loc[:, list(STUDENT_COLUMNS)].reset_index(drop=True), quarantined.reset_index(drop=True), report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/students_messy.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--validate", type=Path, help="Validate cleaned CSV and exit")
    args = parser.parse_args()
    if args.validate:
        validate_cleaned_students(pd.read_csv(args.validate))
        print(f"Validated cleaned stage: {args.validate}")
        return 0
    if not args.input.is_file():
        raise FileNotFoundError(args.input)
    clean, quarantine, report = preprocess_students(pd.read_csv(args.input))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    clean.to_csv(args.output_dir / "students_clean.csv", index=False)
    quarantine.to_csv(args.output_dir / "students_quarantined.csv", index=False)
    (args.output_dir / "preprocessing_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Input {len(clean) + len(quarantine)} rows; clean {len(clean)}; quarantined {len(quarantine)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
