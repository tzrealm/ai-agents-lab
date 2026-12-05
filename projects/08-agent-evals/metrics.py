"""pass@k and pass^k from n trials with c successes per task.

pass@k: probability that at least one of k sampled trials succeeds
        (unbiased estimator from Chen et al., 2021, the Codex/HumanEval paper).
pass^k: probability that all k sampled trials succeed
        (estimator from Yao et al., 2024, the tau-bench paper).
Both are computed per task and then averaged across tasks.
"""

from __future__ import annotations

from math import comb


# #region metrics
def pass_at_k(n: int, c: int, k: int) -> float:
    """1 - C(n-c, k) / C(n, k): chance that a random k-subset contains a success."""
    _check(n, c, k)
    if n - c < k:  # every k-subset must include at least one success
        return 1.0
    return 1.0 - comb(n - c, k) / comb(n, k)


def pass_hat_k(n: int, c: int, k: int) -> float:
    """C(c, k) / C(n, k): chance that a random k-subset is all successes."""
    _check(n, c, k)
    return comb(c, k) / comb(n, k)
# #endregion metrics


def _check(n: int, c: int, k: int) -> None:
    if not (0 <= c <= n and 1 <= k <= n):
        raise ValueError(f"need 0 <= c <= n and 1 <= k <= n, got n={n}, c={c}, k={k}")


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank percentile, q in [0, 100]."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, round(q / 100 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]
