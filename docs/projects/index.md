# Projects

Every roadmap stage has a hands-on project in the repo's [`projects/`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects) directory. Project directories are prefixed with their stage number.

| Project | Stage | What you'll build | Status |
|---|---|---|---|
| `02-tool-calling-loop` | 2 | A complete tool-calling loop with a fake LLM provider | Planned |
| `03-react-agent` | 3 | A ReAct agent from scratch with planning, memory, and compaction | Planned |
| `04-rag-pipeline` | 4 | Retrieval over this wiki's docs, upgraded to agentic RAG | Planned |
| `05-mcp-server` | 5 | An MCP server exposing a few useful tools | Planned |
| `05-langgraph-basics` | 5 | The stage 3 agent rebuilt with LangGraph | Planned |
| `06-research-assistant` | 6 | Orchestrator + parallel research subagents + evaluator | Planned |
| `07-mini-coding-agent` | 7 | A minimal coding agent with permissions and a session log | Planned |
| `08-agent-evals` | 8 | Evals and tracing for the stage 6 project | Planned |

## How to run

All Python projects are managed with [uv](https://docs.astral.sh/uv/), and each project has its own isolated dependencies:

```bash
cd projects/<project-dir>
uv sync          # install dependencies
uv run pytest    # run tests
```

Tests use a deterministic fake LLM provider, so they run without an API key.
