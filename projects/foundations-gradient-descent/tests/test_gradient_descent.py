import numpy as np

from gradient_descent import fit, gradients


def test_recovers_true_parameters() -> None:
    rng = np.random.default_rng(42)
    x = rng.uniform(-1, 1, 500)
    y = 3.0 * x + 0.5 + rng.normal(0, 0.05, 500)
    w, b, history = fit(x, y)
    assert abs(w - 3.0) < 0.05
    assert abs(b - 0.5) < 0.05
    assert history[-1] < history[0]


def test_gradient_is_zero_at_optimum() -> None:
    x = np.array([0.0, 1.0, 2.0])
    y = 2.0 * x + 1.0
    dw, db = gradients(2.0, 1.0, x, y)
    assert dw == 0.0 and db == 0.0
