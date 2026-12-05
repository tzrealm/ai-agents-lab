# Projects

Every topic has runnable code in the repo's [`projects/`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects) directory.

| Project | Section | What it covers | Dependencies |
|---|---|---|---|
| [Gradient Descent from Scratch](./foundations-gradient-descent) | Foundations | Hand-written gradient descent for linear regression with NumPy | numpy |

## How to run

All Python projects are managed with [uv](https://docs.astral.sh/uv/), and each project has its own isolated dependencies:

```bash
cd projects/<project-dir>
uv sync          # install dependencies
uv run pytest    # run tests
```
