"""Create a reproducible corrupted copy of the synthetic student dataset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .data_validation import SKILLS

ROOT = Path(__file__).resolve().parents[2]


def create_messy_data(frame: pd.DataFrame, seed: int = 42) -> tuple[pd.DataFrame, dict[str, object]]:
    """Return a corrupted copy and a manifest; never mutate the input frame."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("frame must be a non-empty pandas DataFrame")
    if not set(SKILLS).issubset(frame.columns) or not {"student_id", "career"}.issubset(frame.columns):
        raise ValueError("frame must contain student_id, career, and all skill columns")
    result = frame.copy(deep=True).reset_index(drop=True)
    rng = np.random.default_rng(seed)
    positions = rng.permutation(len(result))
    edits: dict[str, int] = {}

    def set_value(position: int, column: str, value: object, key: str) -> None:
        result.loc[position, column] = value
        edits[key] = edits.get(key, 0) + 1

    if len(positions) < 10:
        raise ValueError("at least 10 rows are required to create controlled corruptions")
    chosen = positions[:10]
    # Pandas columns inferred as integer cannot accept deliberate strings on
    # every supported version. Object dtype makes the malformed fixture explicit.
    for column in ("python", "sql", "statistics"):
        result[column] = result[column].astype(object)
    set_value(int(chosen[0]), "python", np.nan, "missing_skill_values")
    set_value(int(chosen[1]), "python", 120, "scores_above_100")
    set_value(int(chosen[2]), "sql", -8, "negative_scores")
    set_value(int(chosen[3]), "statistics", "not-a-score", "nonnumeric_skill_values")
    set_value(int(chosen[4]), "career", str(result.loc[chosen[4], "career"]).upper(), "capitalized_careers")
    set_value(int(chosen[5]), "career", f"  {result.loc[chosen[5], 'career']}  ", "whitespace_careers")
    set_value(int(chosen[6]), "career", np.nan, "missing_careers")
    set_value(int(chosen[7]), "career", "Unlisted Analyst", "invalid_careers")
    duplicate = result.iloc[[int(chosen[8])]].copy()
    result = pd.concat([result, duplicate], ignore_index=True)
    edits["exact_duplicate_rows_added"] = 1
    conflict = result.iloc[[int(chosen[9])]].copy()
    conflict.loc[:, "sql"] = (pd.to_numeric(conflict["sql"]).astype(float) + 1).clip(upper=99)
    result = pd.concat([result, conflict], ignore_index=True)
    edits["conflicting_id_rows_added"] = 1
    manifest: dict[str, object] = {
        "seed": seed,
        "source_rows": len(frame),
        "messy_rows": len(result),
        "controlled_corruptions": edits,
        "synthetic_data": True,
        "note": "Optional preprocessing fixture; not for model training.",
    }
    return result, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/students.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data/raw/students_messy.csv")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not args.input.is_file():
        raise FileNotFoundError(args.input)
    messy, manifest = create_messy_data(pd.read_csv(args.input), args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    messy.to_csv(args.output, index=False)
    manifest_path = args.output.with_name(f"{args.output.stem}_manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(messy)} rows to {args.output} and manifest {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
