# AI Agents Lab — Claude Code guidelines

A repo for learning to build **AI agents** with friends and colleagues: **bilingual wiki notes** (VitePress, English default + Simplified Chinese) and **runnable learning projects** (Python). Content is organized around the learning roadmap in `docs/roadmap.md`.

## Repo layout

```
docs/                    # Wiki (VitePress); URL paths mirror file paths
  .vitepress/
    config.mts           # Shared config (base, markdown, search, locales)
    en.mts / zh.mts      # Per-locale nav, sidebar, and UI labels — maintained by hand
    shared.mts           # REPO URL constant
  roadmap.md             # Learning roadmap — the entry point; stages 0–5
  foundations/           # Stage 0: ML / LLM background
  agents/                # Stages 1–5: building agents (the core of the site)
  projects/              # English companion article per project
  glossary.md
  zh/                    # Simplified Chinese mirror (served at /zh/), same structure as docs/
projects/                # Learning projects; each one is a standalone uv project
  _template/             # Copy this to start a new project
  <section>-<topic>/     # section is `foundations` or `agents`, e.g. foundations-gradient-descent, agents-react-from-scratch
```

## Commands

- Wiki: `pnpm dev` (local preview), `pnpm build` (must pass before committing)
- Project: `cd projects/<name> && uv sync && uv run pytest`

## Language rules

| Where | Language |
|---|---|
| `docs/**` (except `docs/zh/`) | English — the source of truth |
| `docs/zh/**` | Simplified Chinese translation of the matching English page |
| Code: identifiers, comments, docstrings, printed output, test names | English |
| Project READMEs, `CLAUDE.md`, commit messages, PR descriptions | English |

- Every English page should have a Chinese counterpart at the same relative path under `docs/zh/`. When you add or change an English page, update the Chinese one in the same change. If a translation is deferred, create the zh page with a `::: info 翻译中` notice linking to the English page.
- Internal links in zh pages must be prefixed with `/zh/` (e.g. `/zh/foundations/transformer`).
- In Chinese pages, write a term as "中文（English）" the first time it appears.
- Code embedded with `<<< @/../projects/...` is shared by both locales — that's why code stays English.

## Adding a project

1. `cp -r projects/_template projects/<section>-<topic>`, then update `name` and `description` in `pyproject.toml`
2. Add dependencies with `uv add <pkg>` (never hand-edit the lockfile). Keep the `[[tool.uv.index]]` entry pointing at public PyPI
3. Fill in `README.md` (related article, learning goals, how to run, experiment log, questions)
4. Add at least one test in `tests/` that checks the core logic; `uv run pytest` must pass
5. Write companion articles in `docs/projects/` and `docs/zh/projects/`. Embed code with `<<< @/../projects/<name>/<file>.py` — **never paste source into Markdown**
6. Update both `projects/index.md` tables, the sidebars in `en.mts` and `zh.mts`, and any "hands-on" links in related theory articles

## Project conventions

- Python ≥ 3.11, managed with uv, isolated dependencies per project
- Readability over performance
- Should run on CPU in a few minutes by default; note GPU requirements in the README
- **Never commit** datasets, model weights, or large files (already in `.gitignore`); document how to download them
- Fix random seeds so results are reproducible

## Writing rules

0. Every new article or project belongs to a roadmap stage. Put it in the matching section (`foundations/` for stage 0, `agents/` for stages 1–5), tick it off in that section's `index.md`, and update the mapping table in `roadmap.md` (both locales)
1. Theory articles follow `docs/foundations/transformer.md`: TL;DR → background and motivation → core concepts → code example → common misconceptions → discussion questions → references
2. When adding an article, also update the sidebar, the section `index.md`, and `glossary.md` (both locales)
3. Math with `$...$` / `$$...$$`; prefer Mermaid for diagrams, with labels in the page's language
4. Cite original papers (arXiv) and reputable sources. Don't invent facts — mark anything uncertain as "TODO: verify" / "待核实"
5. Technical content only: no politics or current-affairs topics, and **no company-internal information** of any kind (this is a public site)
6. Prefer external links that are reachable from mainland China

## Before committing

- `pnpm build` passes (dead links fail the build)
- `uv run pytest` passes for every project you touched
