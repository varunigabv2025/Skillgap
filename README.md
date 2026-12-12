# SkillGap Intelligence Engine

## Local container deployment

The Phase 12.1 Docker deployment and validation commands are documented in [Docker setup](docs/docker_setup.md), [deployment architecture](docs/deployment_architecture.md), and [Docker validation](docs/docker_validation.md). The local frontend is served at `http://127.0.0.1:8080`; FastAPI and PostgreSQL remain internal to Compose.

SkillGap Intelligence Engine is an educational career and skill development project. It explores how machine learning and transparent algorithms can help students compare their current technical skills with possible career paths, identify learning gaps, and plan practical next steps.

Career suggestions are exploratory guidance, not judgments of a student's ability, employability, or future success. Early examples may use clearly labeled synthetic data; synthetic data cannot establish how well a model works for real students or labor markets.

## Project objectives

- Analyze a student's stated technical skills.
- Train and evaluate our own machine learning model to suggest potentially relevant career paths.
- Identify skills that may be useful to develop for a selected path.
- Build prerequisite-aware learning roadmaps and recommend practical projects and resources.
- Explain recommendations in terms a student can inspect and question.
- Update suggestions as a student records new skills.

Core machine learning functionality will not depend on external LLM APIs. Rule-based comparisons and machine learning predictions will be identified separately.

## Technology stack

- **Data and machine learning:** Python, NumPy, Pandas, Scikit-learn, Joblib
- **Visualization and skill relationships:** Matplotlib, Seaborn, NetworkX
- **API:** FastAPI
- **Frontend:** React and TypeScript
- **Persistence and deployment:** PostgreSQL, Docker
- **Quality and automation:** Pytest, GitHub Actions

## Planned development phases

1. **Project Foundation** — repository setup, dependencies, documentation, and a smoke test.
2. **Data Collection and Generation** — create reproducible synthetic profiles, illustrative career requirements, learning resources, project ideas, and dataset validation.
3. **Data Preprocessing and Exploratory Analysis** — create a controlled messy fixture, clean and quarantine invalid rows, inspect data quality, and visualize data before modeling.
4. **Career Classification and Model Evaluation** — compare seven reproducible classifiers, tune on training-only cross-validation, and evaluate a selected pipeline on an untouched test split.
5. **Weighted Skill Gap Analysis and Career Comparison** — compare assessed skills with authored requirements and report coverage, completeness, and deterministic priority scores.
6. **Content-Based Recommendations** — rank learning resources and practical projects against weighted skill gaps, preferences, career relevance, difficulty, and prerequisites.
7. **API and Persistence** — expose validated functionality through FastAPI and PostgreSQL.
8. **Explainable AI and Prediction Reliability** — expose transparent explanations, robustness checks, and uncertainty indicators.
9. **Backend Testing and Delivery** — validate the API and PostgreSQL persistence, demonstrate end-to-end behavior, and publish CI reports.
10. **Interactive Frontend** — build a responsive React/TypeScript workspace over the existing profile, assessment, career, gap, recommendation, roadmap, progress, and explainability API.

Each phase will be implemented only after it is explicitly requested.

## Current development progress

- **Phase 1 — Project Foundation:** complete.
- **Phase 2 — Data Collection and Generation:** implemented; GitHub Actions generates, validates, tests, and uploads the four datasets as a workflow artifact.
- **Phase 3 — Data Preprocessing and Exploratory Analysis:** implemented; GitHub Actions creates an optional corrupted copy, preprocesses it, validates the clean stage, produces EDA reports/plots, runs tests, and uploads artifacts.
- **Phase 4 — Career Classification and Model Evaluation:** implemented; GitHub Actions trains and compares seven models, performs bounded training-only tuning, evaluates the selected pipeline, generates example predictions, and uploads model/report artifacts.
- **Phase 5 — Weighted Skill Gap Analysis and Career Comparison:** implemented; GitHub Actions analyzes the eight example profiles against all supported careers and publishes JSON/CSV/Markdown reports and six visualizations.
- **Phase 6 — Content-Based Recommendations:** implemented; deterministic NumPy cosine similarity and configurable ranking recommend learning resources and practical projects, with readiness checks, manual-judgment evaluation, and CI reports.
- **Phase 7 — Prerequisite-Aware Learning Roadmaps:** implemented with prerequisite graph validation, scheduling, progress tracking, and adaptive roadmaps.
- **Phase 8 — Explainable AI and Prediction Reliability:** model inspection, native and permutation importance, local explanations with optional SHAP, feature response, sensitivity, bounded counterfactuals, reliability metrics, and uncertainty indicators.

Phase 9 adds the FastAPI/PostgreSQL backend, profile-scoped API access, database
migrations, end-to-end validation, and CI artifact generation. See
[docs/backend_api.md](docs/backend_api.md) for API startup, privacy behavior,
database tables, and validation commands.

Phase 10 adds a React and TypeScript workspace under `frontend/`, backed by the
existing API without browser-side mock results. See the [frontend setup](docs/frontend_setup.md),
[architecture](docs/frontend_architecture.md), [design system](docs/ui_design_system.md),
and [API integration](docs/frontend_api_integration.md) documents. The UI includes
anonymous profile creation, assessed versus unassessed skills, career exploration,
gap analysis, recommendations, roadmap and progress screens, explainability, and
profile settings. Phase 10 validation and local setup are documented there.

Phase 8 reports and plots are uploaded as the `skillgap-phase-8-reports` GitHub Actions artifact. Run locally after Phase 4 training:

```powershell
python -m src.skillgap.explainability --profiles examples/student_profiles.json --data data/raw/students.csv --model-dir models --report-dir reports/explainability --counterfactual-target "Machine Learning Engineer" --permutation-repeats 10 --seed 42
```

Phase 8 does not establish causation, real-world career suitability, or employability. A counterfactual is hypothetical, skill coverage is separate from classifier probability, and students remain free to select any career. See [docs/explainable_ai.md](docs/explainable_ai.md) for methodology and limitations.

## Phase 2 datasets

- data/raw/students.csv contains 1,000 synthetic profiles, balanced across four illustrative career labels. Every row is marked is_synthetic=True.
- data/raw/career_skills.csv contains illustrative skill thresholds and normalized relative weights. These values are manually authored and are not verified industry standards.
- data/raw/resources.csv contains three difficulty levels for each of the ten skills. Links that could not be inspected are marked unverified.
- data/raw/projects.csv contains 24 learning-oriented project ideas spanning all four careers and three difficulty levels.

All student scores are generated with NumPy using seed 42 by default. These datasets are educational examples, not evidence of career suitability, job readiness, or real-world skill distributions.

## Generate, validate, and test Phase 2 data

Run from the repository root:

    python -m src.skillgap.generate_dataset --output-dir data/raw --students-per-career 250 --seed 42
    python -m src.skillgap.data_validation --data-dir data/raw
    python -m pytest -q

GitHub Actions runs the same generation, validation, import, and test checks on Ubuntu with Python 3.12. Successful runs upload the generated CSV files as the skillgap-phase-2-datasets artifact for 14 days.

## Phase 3 preprocessing and EDA

The generated student CSV remains the unmodified source. The optional
`students_messy.csv` fixture is reproducibly corrupted (seed 42 by default)
only to exercise the cleaning pipeline; it is not training input. The
preprocessor standardizes headers and known career labels, converts invalid
scores to missing values, removes exact row duplicates, quarantines conflicting
or unusable student IDs/targets, and preserves valid extreme scores. Missing
skill values remain missing for later train-split-only imputation. A JSON report
records input/clean/quarantine counts, quality checks, and IQR outlier flags.

Run the Phase 3 steps from the repository root:

```powershell
python -m src.skillgap.create_messy_data --input data/raw/students.csv --output data/raw/students_messy.csv --seed 42
python -m src.skillgap.preprocessing --input data/raw/students_messy.csv --output-dir data/processed
python -m src.skillgap.preprocessing --validate data/processed/students_clean.csv
python -m src.skillgap.eda --data-dir data/raw --output-dir reports/eda --messy data/raw/students_messy.csv --clean data/processed/students_clean.csv
python -m pytest -q
```

The notebook `notebooks/01_data_exploration.ipynb` reuses these modules. EDA
tables/plots and generated CSVs are CI artifacts, not tracked source data.
The career requirements table has 36 authored pairs rather than the 40-pair
career-skill product: four role/skill thresholds are intentionally undefined;
their absence does not imply the skill is irrelevant. All student datasets
remain synthetic and illustrative.

## Phase 4 model training and prediction

The classifier is trained from the original `data/raw/students.csv`. The
intentionally corrupted Phase 3 fixture is excluded. Ten skills are features;
`career` is the target; student IDs and the synthetic-data marker are excluded.
The split is stratified 80/20 with seed 42. All seven candidates use pipelines
that fit imputation/scaling inside cross-validation folds. Hyperparameter
searches use training data only, with macro F1 as the primary selection metric.
The untouched test partition is used only for final selected-model evaluation.

After generating and validating Phase 2 data, run:

```powershell
python -m src.skillgap.train_model --data data/raw/students.csv --report-dir reports/ml --model-dir models --seed 42 --cv-folds 5
python -m src.skillgap.predict --examples examples/student_profiles.json --model-dir models --output reports/ml/example_predictions.json
python -m pytest -q
```

Model files are written to `models/career_classifier.joblib` and
`models/model_metadata.json`; run-specific JSON/CSV/Markdown metrics and seven
plots are saved under `reports/ml/`. Example predictions are generated by the
trained pipeline, not hardcoded. GitHub Actions publishes
`skillgap-phase-4-models` and `skillgap-phase-4-ml-reports` artifacts for 14
days. Synthetic career classification performance does not establish
real-world career suitability or employability.

## Phase 5 skill gap analysis

Phase 5 provides a deterministic, rule-based analysis separate from Phase 4 ML
predictions. It loads career requirements from `data/raw/career_skills.csv`;
intentionally undefined role/skill pairs remain not applicable. Missing scores
remain unassessed, and zero is a measured score. Weighted coverage uses only
assessed applicable requirements and is marked partial when assessment is
incomplete. Priority scores sort current gaps; they do not encode prerequisite
order or represent a probability of employment, success, or ability.

After generating the source datasets, list careers or analyze a supplied JSON
profile:

```powershell
python -m src.skillgap.career_requirements --validate data/raw/career_skills.csv
python -m src.skillgap.skill_gap --list-careers --requirements data/raw/career_skills.csv
python -m src.skillgap.skill_gap --profile-json examples/student_profiles.json --career "Machine Learning Engineer" --requirements data/raw/career_skills.csv --output reports/skill_gap/selected_career.json --visualize
python -m src.skillgap.skill_gap --profile-json examples/student_profiles.json --compare --requirements data/raw/career_skills.csv --output reports/skill_gap/career_comparison.json
python -m src.skillgap.skill_gap --examples examples/student_profiles.json --requirements data/raw/career_skills.csv --report-dir reports/skill_gap --visualize
```

Phase 5 writes generated analyses, a career comparison CSV, a Markdown
summary, and six plots under `reports/skill_gap/`. CI uploads these as
`skillgap-phase-5-reports` and adds actual Phase 4 test metrics plus Phase 5
example coverage to the GitHub Actions job summary.

## Phase 6 content-based recommendations

The Phase 6 engine is a deterministic content-based recommender, not a trained
collaborative-filtering model. It uses the ten shared skill dimensions,
Phase 5 weighted gaps, authored career relevance, NumPy cosine similarity,
and transparent configurable ranking components. Incomplete assessments stay
unknown. Resource prerequisite and difficulty readiness use documented,
configurable illustrative thresholds. Recommendations and scores are guidance,
not probabilities or evidence of mastery.

After generating and validating the Phase 2 catalogs, request recommendations:

```powershell
python -m src.skillgap.recommendation --profile-json examples/student_profiles.json --career "Machine Learning Engineer" --kind combined --top-k 5 --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --output reports/recommendations/example.json
python -m src.skillgap.recommendation --profile-json examples/student_profiles.json --career "Machine Learning Engineer" --for-skill machine_learning --kind combined --top-k 5 --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --output reports/recommendations/machine_learning.json
python -m src.skillgap.recommendation --examples examples/student_profiles.json --kind resources --top-k 5 --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --output reports/recommendations/batch.json
python -m src.skillgap.evaluate_recommendations --profiles examples/student_profiles.json --judgments examples/recommendation_relevance.json --requirements data/raw/career_skills.csv --resources data/raw/resources.csv --projects data/raw/projects.csv --report-dir reports/recommendations
python -m pytest -q
```

Recommendation JSON, evaluation metrics, a baseline comparison CSV, a
Markdown summary, and seven plots are written under `reports/recommendations/`.
GitHub Actions publishes them as `skillgap-phase-6-reports`. Relevance
judgments are manually authored skill-level examples and cannot establish
student satisfaction or learning effectiveness. See
[`docs/recommendation_system.md`](docs/recommendation_system.md) for details.

## Phase 7 prerequisite-aware learning roadmaps

Phase 7 combines Phase 5 gap analysis with Phase 6 content recommendations to
create prerequisite-aware learning tasks, weekly schedules, milestones, and
JSON-backed progress records. The prerequisite graph lives in
`data/config/skill_prerequisites.json`; its proficiency thresholds are
illustrative, configurable educational assumptions. Activities and estimated
hours do not prove mastery or guarantee completion dates. Adaptive updates are
rule-based and preserve prior progress history.

```powershell
python -m src.skillgap.prerequisite_graph --validate
python -m src.skillgap.roadmap_service --profile-json examples/student_profiles.json --profile-id beginner_profile --career "Machine Learning Engineer" --weekly-hours 6 --output reports/roadmap/roadmap.json
python -m src.skillgap.roadmap_service --profile-json examples/student_profiles.json --profile-id beginner_profile --career "Machine Learning Engineer" --previous-roadmap reports/roadmap/roadmap.json --reassess-skill python --score 75 --output reports/roadmap/revised.json
python -m src.skillgap.roadmap_examples --profiles examples/student_profiles.json --report-dir reports/roadmap
python -m pytest -q
```

Roadmap reports and nine visualizations are written under `reports/roadmap/`;
CI publishes them as `skillgap-phase-7-reports`. See
[`docs/learning_roadmap.md`](docs/learning_roadmap.md) for implementation and
limitations.

## Repository layout

```text
data/                 Data storage areas (raw, processed, external)
models/               Trained model artifacts (kept out of Git)
notebooks/            Exploratory and learning notebooks
reports/figures/      Generated analysis figures
src/skillgap/         Application and machine learning source code
tests/                Automated checks and smoke tests
```

## Setup

Use Python 3.14 or a compatible Python version and an isolated virtual environment. From the repository root:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, call the environment executable directly:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run the smoke test

```powershell
python -m pytest -q
```

The test suite checks library imports and core pipeline, preprocessing, model, and prediction behavior. Career model metrics are generated by Phase 4 CI and are not hardcoded.

## Continuous integration

GitHub Actions runs on pushes and pull requests targeting `main`. Its Python 3.12 job runs the existing data/model workflow and disposable PostgreSQL migration/integration checks. Phase 11 adds independent Python static-analysis and frontend validation jobs, then a PostgreSQL-backed Playwright job and an always-run report aggregation job.

The workflow also provisions a temporary PostgreSQL service for Phase 9,
applies Alembic migrations, runs PostgreSQL integration tests and an API
demonstration, and uploads the generated backend report as
`skillgap-phase-9-reports`.

On some managed Windows systems, Windows Application Control may block Pandas native extension modules with an error such as `An Application Control policy has blocked this file.` This is an operating-system policy restriction, not evidence that changing or downgrading project dependencies will fix the issue. Do not disable or bypass the policy; ask an authorized administrator to review the block. Cloud CI provides a separate supported environment for validating the project.

## Data and privacy

Do not commit credentials, environment files, private student data, or generated model binaries. Use only the minimum information needed for a learning task. Any synthetic dataset will be labeled and its limits documented. Model recommendations should be reviewed critically and should not be treated as definitive career advice.

## Phase 11 quality validation

Phase 11 adds bounded property-based tests, PostgreSQL constraint/rollback/concurrency/history coverage, API privacy and profile-isolation regressions, frontend component coverage, axe-core browser audits, responsive layout assertions, and measured serial performance smoke baselines. CI runs Ruff, Bandit, npm audit, pytest-cov, Vitest V8 coverage, TypeScript, ESLint, the production build, PostgreSQL integration and Playwright. Measurements and findings are published in the `skillgap-phase-11-quality-reports` workflow artifact; completion is based on actual workflow results, not this source-level checklist.

Useful local commands:

```text
python -m pip install -r requirements-quality.txt
python -m pytest -q --cov=backend --cov=src/skillgap --cov-report=term-missing
ruff check backend src tests
bandit -r backend src -ll
cd frontend && npm ci
cd frontend && npm run typecheck && npm run lint && npm run test:coverage && npm run build
cd frontend && npm run test:e2e
```

PostgreSQL integration requires a disposable PostgreSQL database through `SKILLGAP_TEST_DATABASE_URL`. Browser integration also requires the CI-provisioned backend, generated model/data artifacts and Chromium. Coverage and performance values are published only after those tools run. The model remains trained on synthetic data; its documented limitations are unchanged.
