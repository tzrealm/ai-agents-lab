# Model Context Protocol (MCP)

> **TL;DR**: MCP is an open protocol that lets any AI application (the **host**) connect to any capability provider (a **server**) through one standard interface. Servers expose **tools** (the model calls them), **resources** (the application attaches them as context), and **prompts** (the user picks them). Messages are JSON-RPC over **stdio** or **Streamable HTTP**. MCP standardizes the plumbing. It does not make a server trustworthy: approval and permissions are still the host's job.

## Background and motivation

In [Tool calling end to end](./tool-calling) you defined tools inside your own agent: a name, a description, a schema, and a Python function. That works until you want the *same* tool in a second application. Your GitHub integration written for one chat app has to be rewritten for an IDE, again for a CLI agent, and again for the next framework.

With $N$ AI applications and $M$ systems to connect, bespoke integrations cost $N \times M$. A shared protocol turns that into $N + M$: each application implements an MCP client once, each system ships an MCP server once, and any pair can talk.

```mermaid
flowchart LR
    subgraph Before["N × M integrations"]
        A1[Chat app] --- G1[GitHub]
        A1 --- D1[Database]
        A2[IDE] --- G1
        A2 --- D1
    end
    subgraph After["N + M with MCP"]
        B1[Chat app] --- P((MCP))
        B2[IDE] --- P
        P --- G2[GitHub server]
        P --- D2[DB server]
    end
```

The specification says MCP takes inspiration from the [Language Server Protocol](https://microsoft.github.io/language-server-protocol/), which did the same for programming-language support in editors: write a language server once, and every LSP-capable editor gets it.

## Core concepts

### Architecture: host, client, server

| Role | What it is | Example |
|---|---|---|
| **Host** | The AI application the user interacts with. Creates clients, enforces security policy and consent, and integrates the LLM | Claude Code, an IDE, a desktop chat app, your own agent |
| **Client** | A connector inside the host. Each client talks to **exactly one** server | One per configured server |
| **Server** | A program that exposes tools, resources, and prompts. Local process or remote service | A notes server, a GitHub server, a database server |

```mermaid
flowchart LR
    subgraph Host["Host (AI app)"]
        L[LLM]
        C1[Client 1]
        C2[Client 2]
    end
    C1 <-->|stdio| S1["Local server<br/>(files, git)"]
    C2 <-->|Streamable HTTP| S2["Remote server<br/>(SaaS API)"]
    L -.-> C1
    L -.-> C2
```

One design principle from the [architecture page](https://modelcontextprotocol.io/specification/2026-07-28/architecture) matters a lot for security: servers should not be able to read the whole conversation or "see into" other servers. The host holds the conversation; each server only gets what its requests carry.

### Server primitives

The spec organizes the three server primitives by **who controls them**:

| Primitive | Controlled by | What it is | Typical UI |
|---|---|---|---|
| **Tools** | Model | Functions the model can call to act or fetch information. Each has a name, description, JSON Schema `inputSchema`, optionally an `outputSchema` | Tool calls in the agent loop |
| **Resources** | Application | Data identified by a URI (`file:///...`, `notes://all`), read by the host and attached as context. URI templates allow parameters | File pickers, "attach context" menus |
| **Prompts** | User | Named, parameterized message templates | Slash commands, menu entries |

This split is useful when designing a server. "Search my notes" is a tool, because the model decides when to search. "The current note" is a resource, because the app or user decides to attach it. "Weekly review" is a prompt, because the user triggers it on purpose.

Tools can also carry **annotations** such as `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint`. Hosts can use them to decide what needs confirmation. The spec says annotations should be treated as **untrusted** unless they come from a trusted server.

### Client features

Servers sometimes need something from the host side. In the current revision (`2026-07-28`):

- **Elicitation**: the server asks the user for more input (for example, a confirmation or a missing field).
- **Sampling** (server asks the host's LLM for a completion) and **Roots** (host tells the server which directories it may use) still work but are **deprecated** as of `2026-07-28`. The suggested migrations are to call an LLM provider directly instead of Sampling, and to pass directories through tool parameters or configuration instead of Roots.

Older material often lists sampling and roots as core features. That was true up to `2025-11-25`.

### Transports

| Transport | How it works | Use when |
|---|---|---|
| **stdio** | The client launches the server as a subprocess. Newline-delimited JSON-RPC over stdin/stdout. Logs go to stderr | Local tools on the user's machine |
| **Streamable HTTP** | Each message is an HTTP POST to one MCP endpoint. The reply is a JSON object or a request-scoped SSE stream | Remote and shared servers |

The older **HTTP+SSE** transport (from `2024-11-05`) is deprecated in favor of Streamable HTTP. Remote servers use OAuth-based authorization, which the spec defines in detail.

### Lifecycle: from handshake to stateless

Up to revision `2025-11-25`, a connection began with an `initialize` request. Client and server exchanged protocol versions and capabilities, then the client sent `notifications/initialized`. Streamable HTTP tracked this as a session with an `Mcp-Session-Id` header.

Revision [`2026-07-28`](https://modelcontextprotocol.io/specification/2026-07-28/changelog) made the protocol **stateless**:

- No `initialize` handshake. Every request carries its protocol version and client capabilities in `_meta`.
- Servers implement `server/discover` so clients can look up supported versions and capabilities in advance.
- No protocol-level sessions. Servers that need state across calls hand out explicit handles as ordinary tool arguments.
- Server-to-client requests (elicitation and the deprecated sampling and roots) use a **multi round-trip** pattern. The server returns an `input_required` result, and the client retries the original request with the answers.

SDKs hide most of this. The official Python SDK 2.x speaks both eras, probes with `server/discover`, and falls back to the handshake for older servers. Still, when you read logs or older tutorials, know which era you're looking at.

### Security and approval boundaries

The spec's key principles are user consent and control, data privacy, and tool safety. Tools are arbitrary code execution, and hosts must get explicit user consent before invoking any tool. The protocol cannot enforce these. Implementers have to.

In practice, the boundaries sit in different places:

| Risk | Who must handle it |
|---|---|
| A tool deletes or sends something | Host: approval prompts, allowlists, read-only modes |
| A tool result contains injected instructions ("ignore previous instructions...") | Host and model: treat tool output as data (see [Security](/agents/security)) |
| A malicious or compromised server | User and host: install only trusted servers, pin versions, review what they request |
| A server reads more than it should | Server author: least privilege, no arbitrary paths, sandbox directories |
| Remote server credentials | Both: OAuth flows, scoped tokens, never tokens in tool arguments |

Stage 7's [Permissions, approvals, and sandboxing](/agents/permissions-sandboxing) looks at how real harnesses implement the host side.

### Ecosystem

- Official SDKs exist for many languages. The [Python SDK](https://github.com/modelcontextprotocol/python-sdk) is the one used in this stage's project.
- The **MCP Inspector** is a developer tool for connecting to a server and calling its tools by hand.
- Most agent frameworks can consume MCP servers as tool sources (see [Framework survey](./framework-survey)), and many hosts (IDEs, CLI agents, desktop apps) act as MCP clients.
- Optional **extensions** add features outside the core, for example Tasks (long-running operations), MCP Apps (interactive UI), and Skills over MCP.

## Code example

A minimal server with the Python SDK 2.x. In SDK 1.x the class was `FastMCP` from `mcp.server.fastmcp`; in 2.x it is `MCPServer`:

```python
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

mcp = MCPServer("demo")

@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def convert_km_to_miles(km: float) -> float:
    """Convert kilometres to miles."""         # becomes the tool description
    return km / 1.609344                        # type hints become the JSON Schema

@mcp.resource("notes://{note_id}")
def note(note_id: str) -> str:
    """Return one note by id."""
    return load_note(note_id)

@mcp.prompt()
def weekly_review(week: str) -> str:
    return f"Summarize my notes from week {week} and list open questions."

if __name__ == "__main__":
    mcp.run()          # stdio by default
```

The same SDK includes a client. In tests you can connect to the server object in-process, without a subprocess:

```python
from mcp import Client

async with Client(mcp) as client:
    tools = await client.list_tools()
    result = await client.call_tool("convert_km_to_miles", {"km": 10})
```

The full project, with sandboxed notes, annotations, resources, a prompt, tests, and Claude Code setup, is [`05-mcp-server`](/projects/05-mcp-server).

## Common misconceptions

::: warning "MCP is a new kind of tool calling"
The model still does ordinary tool calling. MCP standardizes how the *host* discovers and invokes tools that live in another process. To the model, an MCP tool looks like any other tool in its list.
:::

::: warning "If it's an MCP server, it's safe"
MCP is plumbing, not a trust guarantee. A server can be buggy, overly broad, or malicious, and tool results can carry prompt injection. Treat installing a server like installing software, and keep approval for destructive actions in the host.
:::

::: warning "Connect every server you can find"
Every connected tool's name, description, and schema take up context and compete for the model's attention. Too many similar tools make tool selection worse. Connect what the task needs. Prefer a few well-designed tools (see [Writing tools the model can use well](./tool-design)).
:::

::: warning "Resources and tools are interchangeable"
They can return the same data, but control differs. A tool runs when the model decides. A resource is attached when the application or user decides. Choose based on who should be in control.
:::

## Discussion questions

- Take an internal API you use often. Which parts would you expose as tools, which as resources, and which as prompts?
- Your host shows an approval prompt for every tool call. How would you use annotations and allowlists to reduce prompts without giving up safety?
- What changes when you move a stdio server to Streamable HTTP for a whole team: auth, multi-tenancy, rate limits, logging?
- Revision `2026-07-28` removed protocol sessions. Where would you keep per-user state now?

## References

- [MCP specification, revision 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28), including [Architecture](https://modelcontextprotocol.io/specification/2026-07-28/architecture), [Server features](https://modelcontextprotocol.io/specification/2026-07-28/server), [Transports](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports), and the [changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
- [Deprecated features registry](https://modelcontextprotocol.io/specification/2026-07-28/deprecated) (Sampling, Roots, Logging, HTTP+SSE)
- [Specification source on GitHub](https://github.com/modelcontextprotocol/modelcontextprotocol)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) and its [migration guide (v1 → v2)](https://py.sdk.modelcontextprotocol.io/migration/)
- Claude Code docs, [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp)
- Anthropic, [Introducing the Model Context Protocol](https://www.anthropic.com/news/model-context-protocol), 2024
