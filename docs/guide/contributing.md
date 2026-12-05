# Contributing

## Option 1: Submit a pull request

1. Fork the repo and clone it locally
2. Install dependencies and preview locally:

   ```bash
   pnpm install
   pnpm dev
   ```

3. Add or edit Markdown under `docs/` (English) and `docs/zh/` (Simplified Chinese), and add sidebar entries in `docs/.vitepress/en.mts` / `zh.mts`
4. Make sure `pnpm build` passes, then open a pull request

Articles follow this structure: TL;DR → background and motivation → core concepts → code example → common misconceptions → discussion questions → references. Pick an unchecked topic from [Articles by Stage](/agents/).

## Adding a project

1. Copy the template: `cp -r projects/_template projects/<stage>-<topic>` (e.g. `03-react-agent`)
2. Update `name` in `pyproject.toml` and add dependencies with `uv add`
3. Write the code and tests; make sure `uv run pytest` passes
4. Write a companion article in `docs/projects/` (and `docs/zh/projects/`), embedding source with `<<< @/../projects/...`

## Option 2: Edit online

Each page has an "Edit this page on GitHub" link at the bottom.

## Option 3: Send it to a maintainer

Not comfortable with Git? Send your notes, ideas, or corrections to a maintainer and they'll merge them in.

## Conventions

- Docs: English first; keep the Chinese version in sync (a translation can follow in a later PR — mark it as pending)
- Code: identifiers, comments, docstrings, and printed output in English
- Math with `$...$`, diagrams with Mermaid
- Cite sources; mark anything uncertain as "TODO: verify"
