from __future__ import annotations

from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.training_data import split_training_data
from src.skillgap.tune_model import tune_models


def test_tuning_uses_bounded_search_and_returns_cv_results() -> None:
    parts = split_training_data(generate_student_profiles(students_per_career=12), test_size=.25)
    results = tune_models(parts["X_train"], parts["y_train"], cv_folds=2)
    assert set(results) == {"knn", "logistic_regression", "decision_tree", "random_forest", "svc", "gradient_boosting"}
    for item in results.values():
        assert 0 <= item["best_macro_f1"] <= 1
        assert item["candidates"]
        assert all("mean_macro_f1" in row and "std_macro_f1" in row for row in item["candidates"])
