# Projects

Every roadmap stage has a hands-on project in the repo's [`projects/`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects) directory. Project directories are prefixed with their stage number.

| Project | Stage | What you'll build |
|---|---|---|
| [`02-tool-calling-loop`](./02-tool-calling-loop) | 2 | A complete tool-calling loop: calculator/weather/unit tools, parallel calls, is_error results, step limit; deterministic fake LLM plus optional Anthropic provider |
| [`03-react-agent`](./03-react-agent) | 3 | A ReAct agent from scratch with budgets, loop detection, a todo planner, short-term memory, and two-stage context compaction |
| [`04-rag-pipeline`](./04-rag-pipeline) | 4 | Offline RAG from scratch: chunking, BM25, TF-IDF vectors, RRF hybrid search, cited answers, then agentic retrieval via a search tool |
| [`05-mcp-server`](./05-mcp-server) | 5 | A safe MCP server (Python SDK 2.x `MCPServer`): sandboxed notes tools, text stats, unit converter, resources, a prompt, in-process client tests |
| [`05-langgraph-basics`](./05-langgraph-basics) | 5 | The stage 3 ReAct agent as a LangGraph `StateGraph`: agent/tool nodes, conditional edge, step cap, approval interrupt, checkpointer, fan-out/fan-in |
| [`06-research-assistant`](./06-research-assistant) | 6 | An orchestrator that plans subtasks, runs isolated research subagents in parallel over an offline corpus, refines the draft with an evaluator loop, and asks for human approval |
| [`07-mini-coding-agent`](./07-mini-coding-agent) | 7 | A minimal coding agent: workspace-confined file and shell tools, an allow/ask/deny permission gate, an append-only JSONL session log with resume, context compaction, and budgets |
| [`08-agent-evals`](./08-agent-evals) | 8 | An eval harness: YAML eval set, outcome/trajectory/LLM-judge graders, pass@k and pass^k over repeated trials, JSONL tracing, and a CI regression gate |

## How to run

All Python projects are managed with [uv](https://docs.astral.sh/uv/), and each project has its own isolated dependencies:

```bash
cd projects/<project-dir>
uv sync          # install dependencies
uv run pytest    # run tests
```

Tests use a deterministic fake LLM provider, so they run without an API key.

To try the projects with a real model but no API key, see [Running Projects with a Local Model (Ollama)](./local-models).
