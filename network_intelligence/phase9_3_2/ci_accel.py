"""Phase 9.3.2 Accelerated Covariance Intersection (Stage E).

Preserves the exact trace-minimization Covariance Intersection objective over
w in [0, 1] while replacing 23 sequential scalar ``np.linalg.inv`` loops with
batched linear algebra, single best-w state reconstruction, symmetry/PSD
enforcement, and singular/ill-conditioned matrix stabilization.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np

# Precompute default linspace grids once to avoid repeated allocations
_GRID_CACHE: Dict[int, np.ndarray] = {
    21: np.linspace(0.0, 1.0, 21, dtype=np.float64)[:, None, None],
}


def _get_weight_grid(grid_steps: int) -> np.ndarray:
    steps = max(2, int(grid_steps))
    w = _GRID_CACHE.get(steps)
    if w is None:
        w = np.linspace(0.0, 1.0, steps, dtype=np.float64)[:, None, None]
        if len(_GRID_CACHE) < 16:
            _GRID_CACHE[steps] = w
    return w


def _safe_sym_invert_pair(
    P1: np.ndarray,
    P2: np.ndarray,
    max_cond: float = 1e12,
) -> Tuple[np.ndarray, np.ndarray, bool]:
    """Invert a pair of symmetric covariances with batched inv and ridge fallback."""
    P1s = 0.5 * (P1 + P1.T)
    P2s = 0.5 * (P2 + P2.T)
    if not (np.all(np.isfinite(P1s)) and np.all(np.isfinite(P2s))):
        raise ValueError("Covariance matrices must contain finite values.")

    dim = P1s.shape[0]
    eye = np.eye(dim, dtype=np.float64)
    stabilized = False

    try:
        cond1 = float(np.linalg.cond(P1s))
        cond2 = float(np.linalg.cond(P2s))
        if not (np.isfinite(cond1) and np.isfinite(cond2)) or cond1 > max_cond or cond2 > max_cond:
            raise np.linalg.LinAlgError("Ill-conditioned covariance matrix.")
        pair_inv = np.linalg.inv(np.stack((P1s, P2s), axis=0))
        if np.all(np.isfinite(pair_inv)):
            return pair_inv[0], pair_inv[1], False
    except np.linalg.LinAlgError:
        pass

    # Adaptive PSD projection + ridge stabilization for singular / near-singular matrices
    stabilized = True
    def _stabilize(M: np.ndarray) -> np.ndarray:
        vals, vecs = np.linalg.eigh(M)
        floor = max(1e-9, float(np.max(vals)) * 1e-10 if np.max(vals) > 0.0 else 1e-9)
        vals_clipped = np.maximum(vals, floor)
        M_psd = (vecs * vals_clipped) @ vecs.T
        return 0.5 * (M_psd + M_psd.T)

    P1_reg = _stabilize(P1s)
    P2_reg = _stabilize(P2s)
    for jitter in (1e-9, 1e-7, 1e-5, 1e-3):
        try:
            pair_inv = np.linalg.inv(np.stack((P1_reg + jitter * eye, P2_reg + jitter * eye), axis=0))
            if np.all(np.isfinite(pair_inv)):
                return pair_inv[0], pair_inv[1], stabilized
        except np.linalg.LinAlgError:
            continue

    return np.linalg.pinv(P1_reg), np.linalg.pinv(P2_reg), True


@dataclass(frozen=True)
class CiFusionMetadata:
    omega: float
    trace: float
    stabilized: bool
    min_eigenvalue: float


def fast_covariance_intersection_fuse(
    x1: np.ndarray,
    P1: np.ndarray,
    x2: np.ndarray,
    P2: np.ndarray,
    grid_steps: int = 21,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """Fast batched Covariance Intersection minimizing trace(P_ci(w)) over w in [0, 1].

    Drop-in replacement for ``sensing.fusion.track_fusion.covariance_intersection_fuse``
    with matching return tuple ``(best_x, best_P, best_w)``.
    """
    best_x, best_P, best_w, _ = fast_covariance_intersection_fuse_with_info(
        x1, P1, x2, P2, grid_steps=grid_steps
    )
    return best_x, best_P, best_w


def fast_covariance_intersection_fuse_with_info(
    x1: np.ndarray,
    P1: np.ndarray,
    x2: np.ndarray,
    P2: np.ndarray,
    grid_steps: int = 21,
) -> Tuple[np.ndarray, np.ndarray, float, CiFusionMetadata]:
    """Batched Covariance Intersection returning fused state, covariance, omega, and health info."""
    x1_arr = np.asarray(x1, dtype=np.float64)
    x2_arr = np.asarray(x2, dtype=np.float64)
    P1_arr = np.asarray(P1, dtype=np.float64)
    P2_arr = np.asarray(P2, dtype=np.float64)

    if not (np.all(np.isfinite(x1_arr)) and np.all(np.isfinite(x2_arr))):
        raise ValueError("State vectors must contain finite values.")

    p1_inv, p2_inv, stabilized = _safe_sym_invert_pair(P1_arr, P2_arr)
    w_col = _get_weight_grid(grid_steps)

    # Batched (K, D, D) information matrix mixture -> single C-level batched inv
    p_inv_stack = w_col * p1_inv + (1.0 - w_col) * p2_inv

    try:
        P_ci_stack = np.linalg.inv(p_inv_stack)
        traces = np.einsum("kii->k", P_ci_stack)
        if not np.all(np.isfinite(traces)):
            raise np.linalg.LinAlgError("Non-finite trace in CI grid.")
    except np.linalg.LinAlgError:
        stabilized = True
        dim = P1_arr.shape[0]
        eye = np.eye(dim, dtype=np.float64)
        P_ci_stack = np.linalg.pinv(p_inv_stack + 1e-9 * eye)
        traces = np.einsum("kii->k", P_ci_stack)

    best_idx = int(np.argmin(traces))
    best_w = float(w_col[best_idx, 0, 0])
    best_P = 0.5 * (P_ci_stack[best_idx] + P_ci_stack[best_idx].T)

    # Ensure positive-semidefiniteness against tiny floating-point overshoot
    eigvals = np.linalg.eigvalsh(best_P)
    min_eig = float(eigvals[0])
    if min_eig < 0.0:
        stabilized = True
        vals, vecs = np.linalg.eigh(best_P)
        vals = np.maximum(vals, 1e-12)
        best_P = 0.5 * (((vecs * vals) @ vecs.T) + ((vecs * vals) @ vecs.T).T)
        min_eig = float(np.min(vals))

    # Reconstruct fused state once at the winning weight (instead of 21x inside loop)
    info_vec = best_w * (p1_inv @ x1_arr) + (1.0 - best_w) * (p2_inv @ x2_arr)
    best_x = best_P @ info_vec
    best_tr = float(np.trace(best_P))

    return (
        best_x,
        best_P,
        best_w,
        CiFusionMetadata(
            omega=best_w,
            trace=best_tr,
            stabilized=stabilized,
            min_eigenvalue=min_eig,
        ),
    )
