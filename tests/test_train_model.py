from __future__ import annotations

import json

from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.train_model import run_training


def test_training_orchestrator_saves_selected_pipeline_and_actual_reports(tmp_path) -> None:
    source = tmp_path / "students.csv"
    generate_student_profiles(students_per_career=20).to_csv(source, index=False)
    output = run_training(source, report_dir=tmp_path / "reports", model_dir=tmp_path / "models", cv_folds=2, tune=False)
    assert output["metadata"]["training_dataset_size"] == 64
    assert output["parts"]["split_metadata"]["test_rows"] == 16
    assert (tmp_path / "models/career_classifier.joblib").is_file()
    assert (tmp_path / "models/model_metadata.json").is_file()
    assert json.loads((tmp_path / "reports/model_metrics.json").read_text())["final_test"]["accuracy"] >= 0
    assert (tmp_path / "reports/model_evaluation.md").is_file()
    assert (tmp_path / "reports/model_card.md").is_file()
