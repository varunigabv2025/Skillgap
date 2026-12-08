import numpy as np
import pytest
from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine_similarity

from src.skillgap.career_requirements import validate_requirements_frame
from src.skillgap.data_validation import SKILLS
from src.skillgap.feature_vectors import SKILL_TO_INDEX, normalize_vector, project_skill_vector, resource_skill_vector, student_gap_vector
from src.skillgap.generate_dataset import generate_career_requirements
from src.skillgap.similarity import batch_cosine_similarity, cosine_similarity, pairwise_cosine_similarity
from src.skillgap.skill_gap import analyze_skill_gaps


def test_vectors_have_shared_dimension_and_stable_skill_mapping():
    assert len(SKILL_TO_INDEX) == len(SKILLS) == 10
    assert resource_skill_vector("python").shape == (10,)
    assert project_skill_vector(["python", "sql"])[SKILL_TO_INDEX["python"]] == pytest.approx(1 / np.sqrt(2))
    assert np.linalg.norm(normalize_vector(np.zeros(10))) == 0


def test_student_vector_uses_weighted_assessed_gaps_and_ignores_missing():
    req = validate_requirements_frame(generate_career_requirements())
    result = analyze_skill_gaps({"python": 20, "sql": None}, "Machine Learning Engineer", req)
    vector = student_gap_vector(result, requirements=req)
    assert vector[SKILL_TO_INDEX["python"]] > 0
    assert vector[SKILL_TO_INDEX["sql"]] == 0
    assert vector[SKILL_TO_INDEX["web_development"]] == 0


def test_cosine_similarity_known_cases_and_batch_match_sklearn():
    assert cosine_similarity([1, 0], [1, 0]) == pytest.approx(1)
    assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0)
    assert cosine_similarity([0, 0], [1, 1]) == 0
    a = np.array([[1.0, 2, 0], [0, 1, 1], [0, 0, 0]])
    b = np.array([[2.0, 1, 0], [0, 1, 2]])
    np.testing.assert_allclose(pairwise_cosine_similarity(a, b), sklearn_cosine_similarity(a, b), atol=1e-12)
    np.testing.assert_allclose(batch_cosine_similarity(a[0], b), sklearn_cosine_similarity(a[0:1], b)[0], atol=1e-12)


def test_similarity_rejects_bad_shapes_and_non_finite_values():
    with pytest.raises(ValueError):
        cosine_similarity([1, 2], [1])
    with pytest.raises(ValueError):
        batch_cosine_similarity([1, np.nan], [[1, 2]])
    with pytest.raises(ValueError):
        pairwise_cosine_similarity([[1, 2]], [[1]])
