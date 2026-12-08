# SkillGap Intelligence Engine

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
3. **Exploratory Data Analysis** — inspect and visualize data before modeling.
4. **Career Recommendation Model** — train, evaluate, and explain a reproducible baseline model with leakage-aware splits.
5. **Skill Gap and Learning Roadmap** — compare skill profiles and order learning steps using prerequisite relationships.
6. **API and Persistence** — expose validated functionality through FastAPI and PostgreSQL.
7. **Frontend Experience** — build the React and TypeScript student interface.
8. **Testing and Delivery** — add appropriate tests, Docker support, and GitHub Actions.

Each phase will be implemented only after it is explicitly requested.

## Current development progress

- **Phase 1 — Project Foundation:** complete.
- **Phase 2 — Data Collection and Generation:** implemented; GitHub Actions generates, validates, tests, and uploads the four datasets as a workflow artifact.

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

The smoke test checks that NumPy, Pandas, and Scikit-learn can be imported and perform a small basic operation. It does not evaluate a career model.

## Continuous integration

GitHub Actions runs on pushes and pull requests targeting `main`. The Ubuntu job uses Python 3.12, installs the pinned dependencies from `requirements.txt`, verifies NumPy, Pandas, Scikit-learn, Matplotlib, and Seaborn imports, then runs the Pytest smoke tests.

On some managed Windows systems, Windows Application Control may block Pandas native extension modules with an error such as `An Application Control policy has blocked this file.` This is an operating-system policy restriction, not evidence that changing or downgrading project dependencies will fix the issue. Do not disable or bypass the policy; ask an authorized administrator to review the block. Cloud CI provides a separate supported environment for validating the project.

## Data and privacy

Do not commit credentials, environment files, private student data, or generated model binaries. Use only the minimum information needed for a learning task. Any synthetic dataset will be labeled and its limits documented. Model recommendations should be reviewed critically and should not be treated as definitive career advice.
