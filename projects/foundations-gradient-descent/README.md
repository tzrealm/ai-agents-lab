# Gradient Descent from Scratch

> Hand-write gradient descent with NumPy to fit `y = w * x + b`, and build intuition for how learning rate and step count affect training.

- **Related article**: [Gradient Descent in Practice](../../docs/projects/foundations-gradient-descent.md) · [中文](../../docs/zh/projects/foundations-gradient-descent.md)
- **Prerequisites**: derivatives, mean squared error
- **Learning goals**:
  - [ ] Derive the MSE gradients with respect to `w` and `b`
  - [ ] Observe how the loss curve changes when the learning rate is too large or too small

## Run

```bash
cd projects/foundations-gradient-descent
uv sync
uv run python gradient_descent.py
uv run pytest
```

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | `lr=0.1, steps=500` | Converges to w≈3.0, b≈0.5 |

## Questions to explore

- What happens if you set `lr` to `1.5`? Why?
- How would you change this to mini-batch stochastic gradient descent (SGD)?
