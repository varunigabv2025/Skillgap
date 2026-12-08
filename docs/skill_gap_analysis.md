# Phase 5: deterministic skill gap analysis

## Inputs and requirements

`career_requirements.py` reads `data/raw/career_skills.csv` and delegates
schema, label, score, source, uniqueness, and normalized-weight validation to
the shared Phase 2 validator. Queries return records in the shared
`data_validation.SKILLS` order. The 36-row requirements data defines nine
pairs per career. Machine Learning Engineer/web_development, Data
Scientist/web_development, Backend Developer/deep_learning, and Data
Engineer/deep_learning are intentionally undefined. An undefined pair is
reported as not applicable, never as a zero threshold or an unassessed student
skill.

Student input is a skills-only mapping. Skill values are finite real scores in
[0, 100], or null/absent for not assessed. Booleans, strings, unknown skill
names, NaN, infinity, and out-of-range values are rejected. Zero is preserved
as assessed zero proficiency. Validation does not call or load the Phase 4
classifier.

## Per-skill calculations

For current score `c`, positive requirement `r`, and importance weight `w`:

```text
absolute_gap = max(r - c, 0)
relative_gap = absolute_gap / r
weighted_gap = w * relative_gap
skill_coverage = min(c / r, 1)
priority_score = weighted_gap * 100
```

When `r == 0`, relative gap and absolute gap are 0, coverage is 1, and the
score is considered met at zero or exceeded above zero. Missing current scores
leave gap/coverage calculations unavailable and place the skill in an
assessment-required category. Excess in one skill is capped at that skill's
full coverage and cannot offset another skill's gap.

## Coverage and completeness

For assessed applicable skills `A`, each with normalized importance weight
`w` and skill coverage `s`:

```text
career_coverage_pct = 100 * sum(w * s for assessed applicable skills) / sum(w for assessed applicable skills)
assessment_completeness_pct = 100 * sum(assessed applicable weights) / sum(all applicable weights)
```

If nothing applicable is assessed, coverage is unavailable. Otherwise it is
labelled complete or partial. Partial coverage excludes unassessed weights
from the denominator; it does not silently treat them as mastered or zero.
Completeness is calculated per career because applicable skills differ.

## Priority and comparison

Priority uses weighted-gap score points. Default configurable thresholds are
high at 7.5 points or above, medium at 3.0 through below 7.5, and low above
zero through below 3.0. Zero-gap skills are met/exceeded, while missing scores
remain in assessment required. Ties are ordered by the stable feature order.
This ranking describes gap magnitude and importance only; it is not a
prerequisite-aware learning sequence. Prerequisite ordering is outside Phase 5.

Comparison analyzes all four careers and reports each career's coverage,
assessment completeness, gaps, and top assessed gaps. When completeness
varies or any career has unassessed skills, a coverage order is explicitly
exploratory and no definitive ranking is supplied. If any career has no
assessed applicable scores, comparison ordering is unavailable. A selected
career can still be analyzed independently of any Phase 4 ML output.

## Output schema, CLI, and reports

Dataclasses in `analysis_schema.py` expose `to_dict()` methods that produce
standard JSON-compatible values with nulls instead of NaN or infinity. Errors
carry structured code, message, and optional field metadata.

```powershell
python -m src.skillgap.career_requirements --validate data/raw/career_skills.csv
python -m src.skillgap.skill_gap --list-careers --requirements data/raw/career_skills.csv
python -m src.skillgap.skill_gap --profile-json <profile.json> --career "Data Scientist" --output reports/skill_gap/analysis.json --visualize
python -m src.skillgap.skill_gap --profile-json <profiles.json> --compare --output reports/skill_gap/comparison.json
python -m src.skillgap.skill_gap --examples examples/student_profiles.json --report-dir reports/skill_gap --visualize
```

Example runs generate `example_analyses.json`, `career_comparison.csv`,
`skill_gap_summary.md`, and six non-interactive Matplotlib visualizations in
`reports/skill_gap/`. Heatmap cells show `—` for unassessed and `N/A` for
undefined requirements; neither is drawn as a zero gap. CI uploads these as
`skillgap-phase-5-reports` and appends the actual Phase 4 test metrics and
Phase 5 sample summary to the Actions job summary.

## Relationship to Phase 4 and limitations

Phase 4 classifier predictions and Phase 5 deterministic coverage are separate
outputs and are never combined into an arbitrary score. These manually
authored synthetic requirements are illustrative, not verified industry
standards. Neither coverage nor classifier performance establishes
real-world career suitability, employability, or student ability. Do not use
these outputs for hiring or other consequential decisions.
