# 02 · Tool-calling loop

> A complete tool-calling loop in plain Python: the model requests tools, we run them (in parallel), send every result back in one message, and repeat until the model finishes or a step limit is hit.

- **Related articles**:
  - [Tool Calling End to End](../../docs/agents/tool-calling.md) · [中文](../../docs/zh/agents/tool-calling.md)
  - [Messages APIs and Structured Output](../../docs/agents/messages-api-structured-output.md) · [中文](../../docs/zh/agents/messages-api-structured-output.md)
  - [Writing Tools the Model Can Use Well](../../docs/agents/tool-design.md) · [中文](../../docs/zh/agents/tool-design.md)
  - Companion page: [docs/projects/02-tool-calling-loop.md](../../docs/projects/02-tool-calling-loop.md) · [中文](../../docs/zh/projects/02-tool-calling-loop.md)
- **Prerequisites**: Python basics; Stage 1 articles. No API key needed for the demo or tests.
- **Learning goals**:
  - [ ] Define tools with `name` / `description` / `input_schema` and dispatch calls by name
  - [ ] Match every `tool_result` to its `tool_use` by id, and return all results of a turn in **one** user message
  - [ ] Report failures as `is_error: true` results with actionable messages instead of crashing
  - [ ] Stop cleanly on `end_turn`, `max_tokens`, `refusal`, or a step limit
  - [ ] Test agent logic deterministically with a scripted fake LLM

## Files

| File | What it does |
|---|---|
| `llm.py` | `LLMProvider` protocol, `ScriptedLLM` (deterministic fake), `AnthropicLLM` (optional real provider) |
| `tools.py` | `calculator` (safe AST evaluator), `get_weather` (static table), `convert_units`; `ToolRegistry` turns every failure into an error result |
| `agent.py` | `run_agent()`: the loop, parallel execution, result message building, stop-reason handling |
| `main.py` | CLI demo; uses the fake provider unless told otherwise |
| `tests/` | Dispatch, ordering/ids, error path, step limit, stop reasons, provider parsing |

## Run

```bash
cd projects/02-tool-calling-loop
uv sync
uv run python main.py      # scripted demo: parallel calls, an error, a retry, an answer
uv run pytest
```

Optional real provider (Anthropic Messages API). The SDK is an optional extra, so tests never need it:

```bash
export ANTHROPIC_API_KEY=...            # never commit this
export AGENT_MODEL=claude-opus-5-5      # optional; this is the default
uv run --extra anthropic python main.py --provider anthropic \
  "What's the weather in Beijing in Fahrenheit, and what is 2 ** 16?"
```

`AGENT_PROVIDER=anthropic` works as an alternative to `--provider anthropic`.

### Local model with Ollama (no API key)

[Ollama](https://ollama.com/) serves an [Anthropic-compatible endpoint](https://docs.ollama.com/api/anthropic-compatibility), so the same provider works with a local model and no code changes. With Ollama running:

```bash
ollama pull qwen3.5:9b                # about 7.6 GB; any model with tool support works

export ANTHROPIC_BASE_URL=http://localhost:11434
export ANTHROPIC_API_KEY=ollama       # any non-empty value
export AGENT_MODEL=qwen3.5:9b
uv run --extra anthropic python main.py --provider anthropic
```

The first call is slow while the model loads. Ollama supports only a subset of the Anthropic API (no `tool_choice` or token counting, for example). To go back to Claude, run `unset ANTHROPIC_BASE_URL AGENT_MODEL` and set a real API key.

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | Set `parallel=False` in `run_agent` | Same results in the same order (ordering is by `tool_use`, not completion time) |
| | Make the calculator description one vague sentence and run the real provider | |
| | Split the tool results of one turn across two user messages (real provider) | |
| | Set `--max-steps 2` on the demo | |

## Questions to explore

- Which errors should be `is_error` results and which should stop the loop (e.g. auth failures, budget exhaustion)?
- What would you add so a tool that returns 50 KB of text doesn't blow up the context window?
- How would you add `strict: true` to the tool definitions, and what does it change in `ToolRegistry.execute`?
- Claude Opus 5.5 always thinks; why must the assistant turn be appended unchanged (`raw_content`) rather than rebuilt from parsed blocks?
- How would streaming change `AnthropicLLM.complete`?
