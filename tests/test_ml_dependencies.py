"""Basic smoke test for the project's core data and ML libraries."""

import numpy as np
import pandas as pd
import sklearn
from sklearn.preprocessing import MinMaxScaler


def test_core_ml_dependencies_work_together() -> None:
    """Check imports and a tiny deterministic transform, not model quality."""
    values = np.array([[0.0], [10.0]])
    frame = pd.DataFrame(values, columns=["experience"])
    scaled = MinMaxScaler().fit_transform(frame)

    assert frame.shape == (2, 1)
    assert scaled.tolist() == [[0.0], [1.0]]
    assert sklearn.__version__
