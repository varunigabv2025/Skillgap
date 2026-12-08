"""NumPy implementation of cosine similarity for one or many candidates."""

from __future__ import annotations

import numpy as np


def _vector(value: object, *, name: str) -> np.ndarray:
    result = np.asarray(value, dtype=float)
    if result.ndim != 1 or result.size == 0:
        raise ValueError(f"{name} must be a non-empty one-dimensional vector")
    if not np.isfinite(result).all():
        raise ValueError(f"{name} must contain only finite values")
    return result


def cosine_similarity(left: object, right: object) -> float:
    a, b = _vector(left, name="left"), _vector(right, name="right")
    if a.shape != b.shape:
        raise ValueError("vectors must have matching dimensions")
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator == 0.0:
        return 0.0
    return float(np.clip(np.dot(a, b) / denominator, -1.0, 1.0))


def batch_cosine_similarity(query: object, candidates: object) -> np.ndarray:
    vector = _vector(query, name="query")
    matrix = np.asarray(candidates, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] != vector.size:
        raise ValueError("candidates must be a 2D matrix with the same feature dimension as query")
    if not np.isfinite(matrix).all():
        raise ValueError("candidates must contain only finite values")
    q_norm = float(np.linalg.norm(vector))
    norms = np.linalg.norm(matrix, axis=1)
    denominators = norms * q_norm
    products = matrix @ vector
    return np.divide(products, denominators, out=np.zeros_like(products), where=denominators > 0).clip(-1.0, 1.0)


def pairwise_cosine_similarity(left: object, right: object) -> np.ndarray:
    a, b = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if a.ndim != 2 or b.ndim != 2 or a.shape[1] != b.shape[1] or a.shape[1] == 0:
        raise ValueError("both inputs must be 2D matrices with matching non-zero feature dimensions")
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("matrices must contain only finite values")
    a_norms, b_norms = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    denom = a_norms[:, None] * b_norms[None, :]
    return np.divide(a @ b.T, denom, out=np.zeros((a.shape[0], b.shape[0])), where=denom > 0).clip(-1.0, 1.0)
