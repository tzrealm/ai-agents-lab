"""Gradient descent from scratch with NumPy, fitting simple linear regression y = w * x + b."""

import numpy as np


def mse_loss(w: float, b: float, x: np.ndarray, y: np.ndarray) -> float:
    """Mean squared error loss."""
    return float(np.mean((w * x + b - y) ** 2))


def gradients(w: float, b: float, x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Partial derivatives of the loss with respect to w and b."""
    err = w * x + b - y
    return float(2 * np.mean(err * x)), float(2 * np.mean(err))


def fit(
    x: np.ndarray, y: np.ndarray, lr: float = 0.1, steps: int = 500
) -> tuple[float, float, list[float]]:
    """Train with gradient descent. Returns (w, b, loss at each step)."""
    w, b = 0.0, 0.0
    history = []
    for _ in range(steps):
        dw, db = gradients(w, b, x, y)
        w -= lr * dw
        b -= lr * db
        history.append(mse_loss(w, b, x, y))
    return w, b, history


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    x = rng.uniform(-1, 1, 200)
    y = 3.0 * x + 0.5 + rng.normal(0, 0.1, 200)  # ground truth: w=3.0, b=0.5

    w, b, history = fit(x, y)
    print(f"w = {w:.3f}, b = {b:.3f}, final loss = {history[-1]:.4f}")
