# 05-mcp-server

> A small, safe MCP server built with the official Python SDK (`mcp` 2.x, `MCPServer` — formerly `FastMCP`): note-taking tools over a JSON file in a sandbox directory, a text-stats tool, a unit converter, two resources, and one prompt.

- **Related articles**:
  - [Model Context Protocol (MCP)](../../docs/agents/mcp.md) · [中文](../../docs/zh/agents/mcp.md)
  - [Skills: Loading Knowledge on Demand](../../docs/agents/skills.md) · [中文](../../docs/zh/agents/skills.md)
  - Companion walkthrough: [docs/projects/05-mcp-server.md](../../docs/projects/05-mcp-server.md) · [中文](../../docs/zh/projects/05-mcp-server.md)
- **Prerequisites**: tool calling (stage 2), Python 3.11+, [uv](https://docs.astral.sh/uv/)
- **Learning goals**:
  - [ ] Expose tools, resources, and prompts from plain type-hinted Python functions
  - [ ] See how type hints and docstrings become the JSON Schema and descriptions a client shows the model
  - [ ] Use tool annotations (`readOnlyHint`, `destructiveHint`, ...) to tell hosts which calls deserve approval
  - [ ] Keep a server safe by design: no path arguments, size limits, one sandboxed file
  - [ ] Test a server offline, both as functions and through an in-process MCP client

## Layout

| File | What it does |
|---|---|
| `server.py` | The `MCPServer` instance, the note store, tools, resources (`notes://all`, `notes://{note_id}`), and the `review_notes` prompt |
| `tests/test_server.py` | Direct function tests plus protocol tests via `mcp.Client(server.mcp)` (in-process, no subprocess, no network) |

## Run

```bash
cd projects/05-mcp-server
uv sync
uv run pytest
uv run python server.py   # speaks MCP over stdio; it waits for a client, so Ctrl+C to quit
```

Notes are stored in `./sandbox/notes.json` by default; set `NOTES_DIR` to move them.

### Poke at it with the MCP Inspector

```bash
uv run --with "mcp[cli]" mcp dev server.py
```

### Connect it to Claude Code

Use an absolute path so the server starts from any directory. Everything after `--` is the command that launches the server:

```bash
claude mcp add notes --transport stdio --env NOTES_DIR="$HOME/mcp-notes" \
  -- uv run --directory "$(pwd)" python server.py
claude mcp list
```

Inside Claude Code, `/mcp` shows the server's status. Try: "Save a note titled 'MCP transports' saying stdio and Streamable HTTP", then "Convert 5 miles to km".

For a step-by-step check (errors, resources, prompts, approvals) and what to do if `/mcp` doesn't list the server, see [Try it by hand in Claude Code](../../docs/projects/05-mcp-server.md#try-it-by-hand-in-claude-code) · [中文](../../docs/zh/projects/05-mcp-server.md#在-claude-code-里手动测试).

### Connect it to other MCP hosts

Most desktop hosts accept a JSON config with this shape (check your host's docs for the file location):

```json
{
  "mcpServers": {
    "notes": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/projects/05-mcp-server", "python", "server.py"],
      "env": { "NOTES_DIR": "/absolute/path/to/notes" }
    }
  }
}
```

### Serve over Streamable HTTP (optional)

Change the last line of `server.py` to `mcp.run(transport="streamable-http")` and connect a client to `http://localhost:8000/mcp` (the SDK's defaults). Only bind to localhost unless you add authentication.

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | Remove the docstring from `convert_units` and reconnect | |
| | Change `text_stats` to return a bare `dict` | (Expect: no `outputSchema`, no `structuredContent`) |
| | Ask the host to delete a note | Does your host prompt for approval? Does it use `destructiveHint`? |

## Questions to explore

- Which of these tools would you allow without approval, and why? Does the host respect the annotations, or its own rules?
- Should `search_notes` return full bodies or just ids and titles plus a resource URI?
- When does a capability belong in a resource rather than a read-only tool?
- What would change if this server ran remotely for many users (auth, per-user storage, rate limits)?
