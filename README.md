# AI Learning Lab

Learn AI together: **notes** (a bilingual [VitePress](https://vitepress.dev/) wiki — English by default, with 简体中文) plus **runnable code** (standalone Python projects).

## Layout

```
docs/        # Wiki, English (default locale)
docs/zh/     # Wiki, Simplified Chinese
projects/    # Learning projects, each a standalone uv project
  _template/                 # template for new projects
  basics-gradient-descent/   # example: gradient descent from scratch
```

## Wiki

```bash
pnpm install
pnpm dev      # http://localhost:5173/ai-learning-lab/   (Chinese: /ai-learning-lab/zh/)
pnpm build
```

## Projects

Requires [uv](https://docs.astral.sh/uv/):

```bash
cd projects/basics-gradient-descent
uv sync
uv run python gradient_descent.py
uv run pytest
```

> 国内用户可设置 `UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` 加速依赖下载。

## Deployment and CI

- `.github/workflows/deploy.yml` — deploys to GitHub Pages on push to `main` (Settings → Pages → Source: **GitHub Actions**)
- `.github/workflows/projects.yml` — runs tests for every project under `projects/`

For a custom domain, set `BASE=/` and put the domain in `docs/public/CNAME`.

## Contributing

See [docs/guide/contributing.md](docs/guide/contributing.md) · [中文](docs/zh/guide/contributing.md).
