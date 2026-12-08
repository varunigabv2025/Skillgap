from __future__ import annotations

import json

from src.skillgap.data_validation import CAREERS
from src.skillgap.evaluate_model import PLOT_NAMES, evaluate_candidates, evaluate_test, write_evaluation_reports
from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.model_registry import build_classifier
from src.skillgap.training_data import split_training_data


def test_candidate_cv_and_heldout_report_generation(tmp_path) -> None:
    parts = split_training_data(generate_student_profiles(students_per_career=20))
    cv = evaluate_candidates(parts["X_train"], parts["y_train"], cv_folds=2)
    assert set(cv) == {"dummy", "knn", "logistic_regression", "decision_tree", "random_forest", "svc", "gradient_boosting"}
    assert all(0 <= value["macro_f1_mean"] <= 1 for value in cv.values())
    model = build_classifier("logistic_regression").fit(parts["X_train"], parts["y_train"])
    test_metrics = evaluate_test(model, parts["X_test"], parts["y_test"])
    assert test_metrics["career_labels"] == list(CAREERS)
    assert len(test_metrics["confusion_matrix"]) == len(CAREERS)
    report = write_evaluation_reports(tmp_path, cv, {}, "logistic_regression", model,
        parts["X_train"], parts["y_train"], parts["X_test"], parts["y_test"])
    assert report["final_test"]["accuracy"] == test_metrics["accuracy"]
    assert json.loads((tmp_path / "model_metrics.json").read_text())["selected_model"] == "logistic_regression"
    assert (tmp_path / "cross_validation_comparison.csv").is_file()
    assert all((tmp_path / name).is_file() for name in PLOT_NAMES)
