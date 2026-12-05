# AI Agents Lab

Learn to build **AI agents** together: **notes** (a bilingual [VitePress](https://vitepress.dev/) wiki — English by default, with 简体中文) plus **runnable code** (standalone Python projects), organized around a [learning roadmap](https://tzrealm.github.io/ai-agents-lab/roadmap).

🌐 Site: https://tzrealm.github.io/ai-agents-lab/ · [中文](https://tzrealm.github.io/ai-agents-lab/zh/)

## Layout

```
docs/                # Wiki, English (default locale)
  roadmap.md         #   learning roadmap (stages 1–9 + capstone)
  agents/            #   articles, listed by stage
docs/zh/             # Wiki, Simplified Chinese (same structure)
projects/            # Learning projects, each a standalone uv project
  _template/         #   template for new projects
  <stage>-<topic>/   #   e.g. 02-tool-calling-loop, 03-react-agent
```

## Wiki

```bash
pnpm install
pnpm dev      # http://localhost:5173/ai-agents-lab/   (Chinese: /ai-agents-lab/zh/)
pnpm build
```

## Projects

Requires [uv](https://docs.astral.sh/uv/):

```bash
cd projects/<stage>-<topic>
uv sync
uv run pytest     # tests use a fake LLM provider, no API key needed
```

See the [project list](https://tzrealm.github.io/ai-agents-lab/projects/) for what's planned.

> 国内用户可设置 `UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` 加速依赖下载。

## Deployment and CI

- `.github/workflows/deploy.yml` — deploys to GitHub Pages on push to `main` (Settings → Pages → Source: **GitHub Actions**)
- `.github/workflows/projects.yml` — runs tests for every project under `projects/`

For a custom domain, set `BASE=/` and put the domain in `docs/public/CNAME`.

## Contributing

See [docs/guide/contributing.md](docs/guide/contributing.md) · [中文](docs/zh/guide/contributing.md).
