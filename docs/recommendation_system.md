# Phase 6: Content-Based Recommendation System

## Architecture and scope

Phase 6 combines validated Phase 2 catalogs, Phase 5 assessed skill gaps, ten
ordered technical-skill features, a NumPy cosine implementation, transparent
ranking, deterministic explanations, evaluation, and reports. It is a
content-based rule-and-vector ranking system; it is not a trained
collaborative-filtering model. It adds no API, persistence, learning-roadmap
graph, or external recommendation/LLM service.

`resource_loader.py` and `project_loader.py` reuse the Phase 2 dataset
validators for CSV schema, unique IDs, allowed skills/careers/difficulty,
prerequisites, URLs/status labels, and positive finite durations. Catalog
schemas remain unchanged. Resource career filtering uses only skills with an
authored requirement for that career; project career filtering uses the
existing `relevant_careers` field.

The service accepts a skills-only profile and career. `profile_id` from an
example is used only to label report rows; `student_id` and `is_synthetic` are
never features. Outputs are JSON serializable and include target career,
assessment completeness, recommendation metadata, score components, readiness
status, explanations, and limitations.

## Feature representation and similarity

The stable vector index is `data_validation.SKILLS`. Phase 5's `weighted_gap`
already includes career importance and relative deficit. The student vector
uses that value only for assessed positive gaps. Missing/unassessed and
not-applicable skills remain zero dimensions; zero here means no confirmed
learning need, not a measured score of zero. A resource vector marks its
single catalog skill, and a project vector marks its catalogued skills.
Career-specific weights apply to candidate features; the already-weighted
student gap vector is not weighted a second time. L2 normalization leaves a
zero vector as zeros.

`similarity.py` computes `dot(A, B) / (norm(A) * norm(B))` with NumPy. A
zero-norm input returns similarity zero. Batch and pairwise forms validate
dimensions and finite values; tests compare pairwise results against
`sklearn.metrics.pairwise.cosine_similarity` within floating-point tolerance.

## Mandatory filters, readiness, and ranking

Before ranking, resources must match an assessed positive gap or an explicitly
preferred skill, plus any requested type, difficulty, and time filters.
Projects must match the selected career and at least one assessed gap or
preferred skill; optional difficulty and time constraints are enforced.
No-gap profiles without explicit skill preferences receive no irrelevant
catalog fillers. Short lists stay short.

For catalogued prerequisite skills, a missing score yields assessment
required, and a score below the configurable `ReadinessPolicy`
`prerequisite_min_proficiency` yields prerequisites required for resources or
a stretch project. The default threshold is 60/100. Difficulty floors default
to 0 for beginner, 50 for intermediate, and 70 for advanced. These are
illustrative configuration defaults, not empirically derived requirements;
the outputs separately list unmet catalog prerequisites and skills below the
configured difficulty floor. Unknown is never treated as mastered.

`RankingWeights` defaults to content similarity 45%, weighted gap relevance
30%, difficulty compatibility 15%, and preference compatibility 10%.
They are illustrative, not empirically optimized. Components are bounded
between zero and one. If an optional component is unavailable, remaining
weights are renormalized. Cosine angle and gap coverage overlap in meaning to
some extent; cosine uses vector direction while gap relevance reports
coverage relative to the largest weighted deficit for resources or total
weighted deficits for projects. Stable title and identifier tie-breakers make
rank order deterministic. Ranking values are not probabilities.

Readiness groups are `ready_to_learn`, `prerequisites_required`, and
`assessment_required` for resources; projects use `ready_to_attempt`,
`stretch_project`, and `assessment_required`. Explanations are assembled from
the actual selected skills, score components, readiness, duration, and
verification status. They do not claim that a resource or project guarantees
skill mastery.

## Evaluation methodology and results

`examples/recommendation_relevance.json` contains manually authored
profile/career cases and relevant skills, separate from ranking code. A result
is treated as relevant when it covers a judged skill. The evaluation computes
Precision@K, Recall@K, F1@K, MRR, NDCG@K, catalog recommendation coverage,
skill-gap coverage, and recommendation diversity. Precision@K divides by K,
including when fewer than K candidates exist. Empty judgments return zero
recall/NDCG; short candidate lists are not padded with fabricated items.

The baseline returns gap-matching resources or career-matching gap projects
in stable identifier order. It uses the same candidate eligibility filters
and relevance judgments as personalized ranking but does not score the
student profile. Macro scores summarize manually constructed examples only;
they are not evidence of satisfaction, learning effectiveness, or real-world
career outcomes.

Actual local run (seed 42 dataset, eight manual cases, K=5):

| Candidate type | Strategy | Precision@5 | Recall@5 | F1@5 | MRR | NDCG@5 |
|---|---|---:|---:|---:|---:|---:|
| Resources | Personalized | 0.875 | 0.757 | 0.778 | 1.000 | 0.984 |
| Resources | Baseline | 0.675 | 0.625 | 0.621 | 0.906 | 0.806 |
| Projects | Personalized | 0.800 | 0.845 | 0.770 | 1.000 | 1.000 |
| Projects | Baseline | 0.775 | 0.783 | 0.735 | 0.906 | 0.908 |

Recall uses binary relevant candidate items among the same gap-eligible
catalog candidates; skill-gap coverage separately measures distinct assessed
gaps practiced. These values are generated results for the manual judgments,
not fixed targets or real-world estimates.

After generating/validating the Phase 2 datasets, run:

```powershell
python -m src.skillgap.recommendation --profile-json examples/student_profiles.json --career "Data Scientist" --kind combined --top-k 5 --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --output reports/recommendations/data_scientist.json
python -m src.skillgap.recommendation --profile-json examples/student_profiles.json --career "Data Scientist" --for-skill statistics --kind combined --top-k 5 --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --output reports/recommendations/statistics.json
python -m src.skillgap.recommendation --examples examples/student_profiles.json --kind combined --top-k 5 --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --output reports/recommendations/batch.json
python -m src.skillgap.evaluate_recommendations --profiles examples/student_profiles.json --judgments examples/recommendation_relevance.json --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --report-dir reports/recommendations
```

Generated reports:

- `resource_recommendations.json`
- `project_recommendations.json`
- `recommendation_metrics.json`
- `recommendation_comparison.csv`
- `recommendation_summary.md`
- `01_resource_ranking.png` through `07_difficulty_distribution.png`

Actual evaluation values are written to the JSON and Markdown reports and
appended to the GitHub Actions job summary. CI publishes
`skillgap-phase-6-reports`.

## Limitations

Source resources, career thresholds, preference judgments, and project
metadata are small curated/illustrative catalogs. Resource verification
labels are preserved from the source catalog and are not rechecked live.
Manual relevance labels are subjective; the ten-skill representation cannot
capture student goals or nuanced content quality. Ranking weights and
readiness thresholds need validation. No outcome, employability, mastery, or
student satisfaction claim follows from recommendation scores or evaluation
metrics.
