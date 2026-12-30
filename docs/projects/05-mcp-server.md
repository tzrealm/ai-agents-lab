# 05 · MCP Server

> **What you'll build**: a small, safe MCP server with the official Python SDK (`mcp` 2.x). It has note-taking tools over one JSON file in a sandbox directory, a text-stats tool with structured output, a unit converter, two resources, and a prompt. You'll test it offline as plain functions and through an in-process MCP client, then connect it to Claude Code or any stdio-capable host.

- **Read first**: [Model Context Protocol (MCP)](/agents/mcp), [Writing tools the model can use well](/agents/tool-design)
- **Source**: `projects/05-mcp-server/` in the repo
- **Stage**: [Stage 5 · Tool ecosystem & frameworks](/roadmap)

## Run it

```bash
cd projects/05-mcp-server
uv sync
uv run pytest                               # offline, no API key
uv run python server.py                     # stdio server: waits for a client (Ctrl+C to quit)
uv run --with "mcp[cli]" mcp dev server.py  # optional: open it in the MCP Inspector
```

Connect it to Claude Code (from the project directory; everything after `--` is the launch command):

```bash
claude mcp add notes --transport stdio --env NOTES_DIR="$HOME/mcp-notes" \
  -- uv run --directory "$(pwd)" python server.py
```

Then run `/mcp` inside Claude Code to check the connection. Other hosts usually take a JSON entry with `command`, `args`, and `env`. There's a template in `projects/05-mcp-server/README.md`.

## Architecture

```mermaid
flowchart LR
    H["Host<br/>(Claude Code)"] <-->|"stdio JSON-RPC"| S["server.py<br/>MCPServer"]
    S --> T["Tools<br/>notes, stats, units"]
    S --> R["Resources<br/>notes://..."]
    S --> P["Prompt<br/>review_notes"]
    T --> F[("sandbox/<br/>notes.json")]
    R --> F
```

| Primitive | Name | Controlled by | Annotations |
|---|---|---|---|
| Tool | `add_note`, `search_notes`, `list_notes` | Model | `search_notes` / `list_notes` read-only |
| Tool | `delete_note` | Model | `destructiveHint: true`, so hosts should confirm |
| Tool | `text_stats`, `convert_units` | Model | read-only, closed world |
| Resource | `notes://all`, `notes://{note_id}` | Application | JSON |
| Prompt | `review_notes(topic)` | User | Shown as a slash command in many hosts |

## Walkthrough

### 1. The server object

`MCPServer` is the 2.x name for what 1.x called `FastMCP` (`mcp.server.fastmcp` now raises an error that points to the migration guide). `instructions` is a server-level hint that hosts can show to the model.

<<< @/../projects/05-mcp-server/server.py#server

### 2. A store that can't escape its sandbox

No tool takes a path. The only file the server touches is `notes.json` inside `NOTES_DIR`, written atomically through a temp file. Removing whole classes of mistakes this way beats validating paths after the fact.

<<< @/../projects/05-mcp-server/server.py#store

### 3. Tools: type hints in, schema out

Each decorated function becomes a tool. The signature becomes `inputSchema`, and the docstring becomes the description the model reads. `ToolAnnotations` attach hints like `read_only_hint` and `destructive_hint`. Hosts may use them for approval decisions, but the spec says to treat them as untrusted unless the server is trusted. `text_stats` returns a `TypedDict`, so the SDK also generates an `outputSchema` and sends `structuredContent`. A bare `dict` return gets neither.

<<< @/../projects/05-mcp-server/server.py#tools

For failures you expect, such as bad input, raise the SDK's `ToolError`. The client gets a tool result with `isError: true` and your message, so the model can see what went wrong and recover, the same idea as stage 2's error results. Any other exception, including `ValueError`, counts as a crash: the result is still `isError: true`, but the model only sees `Error executing tool <name>`, and the details stay in the server log so internals don't leak.

<<< @/../projects/05-mcp-server/server.py#convert

### 4. Resources and a prompt

Resources are addressed by URI. `notes://{note_id}` is a template, and the SDK passes `note_id` as an argument. If the note doesn't exist, the handler raises `ResourceNotFoundError`, which reaches the client as a protocol error, because resource reads have no `isError` result. The prompt is a user-triggered template that nudges the model to use the tools in a particular way. It's a small taste of the "packaged procedure" idea that [Skills](/agents/skills) take further.

<<< @/../projects/05-mcp-server/server.py#resources

<<< @/../projects/05-mcp-server/server.py#prompts

### 5. Testing through the protocol

The decorators return the original functions, so most tests just call them. For protocol-level checks, `mcp.Client` accepts the server object and connects **in-process**, with no subprocess and no network. The test checks the listed schemas and annotations, structured content, and that a failing tool comes back as `is_error` rather than as an exception.

<<< @/../projects/05-mcp-server/tests/test_server.py#client

## What the tests check

| Test | Property |
|---|---|
| `test_add_and_search_notes` | Notes persist to the sandbox file; tags normalized; search matches all words |
| `test_add_note_validates_input` | Empty titles and oversized bodies are rejected |
| `test_delete_note` | Delete is idempotent and reports a missing id |
| `test_text_stats`, `test_convert_units[...]` | Utility logic, including temperature offsets |
| `test_convert_units_rejects_mixed_dimensions` | `kg → m` raises instead of returning nonsense |
| `test_client_lists_and_calls_tools` | Schemas, annotations, `structuredContent`, and `isError` over MCP |
| `test_client_reads_resource_and_prompt` | Static and templated resources, prompt rendering |
| `test_client_sees_validation_and_not_found_messages` | The client receives the actual error message, for both a rejected tool call and a missing note resource |

## Try it by hand in Claude Code

The automated tests show that the server is correct. They can't show whether a real model picks the right tool, or what the host does before running it. Check that by hand after connecting the server.

**Before you start**

- Open a **new** Claude Code session in the project where you ran `claude mcp add`, and check that `/mcp` lists `notes`.
- Use the default permission mode (`Shift+Tab` switches modes), because other modes may skip approval prompts. When asked, approve one call at a time rather than always allowing the tool.

| # | You type | What you should see | Why test it |
|---|---|---|---|
| 1 | `Save a note titled "MCP transports" saying stdio and Streamable HTTP` | A call to `add_note`, perhaps after `search_notes` to check for duplicates | You never named a tool, so the model has to choose from the **descriptions** |
| 2 | `Use the notes tools to convert 1 kg to m` | `Cannot convert 'kg' to 'm'`, then an explanation from the model | Shows whether the **error message** is good enough to act on |
| 3 | `@notes:notes://all Summarize these notes` | A summary based on `notes://all`, without `search_notes`. The host may attach the content directly, or the model may read it with a tool such as `ReadMcpResourceTool` | With a **resource**, you choose the data by URI instead of leaving the model to search for it |
| 4 | `/mcp__notes__review_notes MCP` | The model searches the notes, then lists key points and open questions | A **prompt** is a template that the user triggers |
| 5 | `Delete that note`, then **reject** the approval | The note is still there | The **safety boundary** is in the host, not in the model's good behavior |
| 6 | In another new session: `What notes do I have?` | The note is still listed | Notes live in the **server's file**, not in the conversation |

Model behavior varies between runs. In step 2, for example, the model may answer without calling the tool. If so, tell it that it must call the tool.

Don't rely on the model's word that something was saved or deleted. After steps 1 and 5, look at the data itself:

```bash
cat ~/mcp-notes/notes.json
```

Non-ASCII text appears as `\uXXXX` escapes there, which is the default behavior of `json.dumps`.

**If `/mcp` doesn't list `notes`**

- The session was open before you registered the server: start a new one.
- The session started in another directory: `claude mcp add` uses the **local** scope by default, so the server only loads in the project where you added it. Run `claude mcp get notes` there to check it. To use the server in every project, add it with `-s user`.

**What each kind of test tells you**

| | Automated tests | Testing by hand |
|---|---|---|
| Checks | Tool logic, schemas, error results | Tool choice, recovery from errors, approval prompts |
| Repeatable | Yes, same result every time | No, one run is only one sample |
| Needs a model | No | Yes |

## Exercises

1. Add `update_note(note_id, body)` and decide on its annotations. Is it idempotent? Destructive?
2. Make `search_notes` return only ids, titles, and a `notes://{id}` URI, and let the host read the resource for full text. What changes in context use?
3. Add a `tags://{tag}` resource template that lists notes with that tag.
4. Run with `transport="streamable-http"` and connect with `Client("http://localhost:8000/mcp")` from a separate script.
5. Write a [skill](/agents/skills) that teaches an agent your note-taking conventions (titles, tags, when to search first) on top of this server's tools.

Next: [LangGraph in depth](/agents/langgraph) and project [`05-langgraph-basics`](/projects/05-langgraph-basics).
