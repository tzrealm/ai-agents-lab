# Running Projects with a Local Model (Ollama)

> **TL;DR**: no API key needed. [Ollama](https://ollama.com/) serves an [Anthropic-compatible endpoint](https://docs.ollama.com/api/anthropic-compatibility), so every project that calls a model can use a local one by setting a few environment variables, with no code changes. Small local models are slower and less reliable, so check the answers.

## Set up

With Ollama installed and running:

```bash
ollama pull qwen3.5:9b                # about 7.6 GB; any model with tool support should work

export ANTHROPIC_BASE_URL=http://localhost:11434
export ANTHROPIC_API_KEY=ollama       # any non-empty value
export AGENT_MODEL=qwen3.5:9b
export WORKER_MODEL=qwen3.5:9b        # only used by project 06
export JUDGE_MODEL=qwen3.5:9b         # only used by project 08
```

This works because the Anthropic SDK, and `langchain-anthropic` in the LangGraph project, read the server address from `ANTHROPIC_BASE_URL`. The variables last only for the current terminal.

## Run a project

Go to `projects/<project-dir>`, run `uv sync`, then run the command below. Results are from single runs of `qwen3.5:9b` on Ollama 0.40.11 on a Mac with 32 GB of memory; yours will vary.

| Project | Command | What happened |
|---|---|---|
| [`02-tool-calling-loop`](/projects/02-tool-calling-loop) | `uv run --extra anthropic python main.py --provider anthropic` | Correct answer in 3 model calls |
| [`03-react-agent`](/projects/03-react-agent) | `uv run python main.py --provider anthropic` | Wrote the correct file, then hit the 120-second budget (`timeout`) |
| [`04-rag-pipeline`](/projects/04-rag-pipeline) | `uv run python main.py --provider anthropic --mode agentic "What is episodic memory?"` | Correct, cited answer in 17 s |
| [`05-langgraph-basics`](/projects/05-langgraph-basics) | `uv run --extra anthropic python main.py --provider anthropic` | Completed in 20 s |
| [`06-research-assistant`](/projects/06-research-assistant) | `uv run python main.py --provider anthropic "How do evaluator loops decide when to stop?"` | **Did not finish in 15 minutes.** With `llama3.1` for both models it finished in 90 s |
| [`07-mini-coding-agent`](/projects/07-mini-coding-agent) | `AGENT_PROVIDER=anthropic uv run python main.py` | Found and fixed the bug in 33 s; tests passed |
| [`08-agent-evals`](/projects/08-agent-evals) | `uv run --extra anthropic python main.py --provider anthropic --trials 1 --k 1` | All 16 cases did not finish in 280 s; a 3-case subset took about 3 minutes and passed 1 of 3 |

[`05-mcp-server`](/projects/05-mcp-server) isn't listed because the server itself never calls a model.

## Know the limits

- **Finishing isn't the same as being right.** In project 03, `llama3.1` finished in 15 seconds with status `done`, but it never read the notes and made up the numbers.
- **Speed.** The first call also has to load the model. `qwen3.5:9b` thinks before answering, which can take a minute or more on open-ended prompts such as project 06's planning step. If a run seems stuck, try a smaller task or a faster model.
- **Parallel calls may queue.** Project 06 runs subagents in parallel, but they share one GPU.
- **`strict: true` had no effect.** In our test, Ollama accepted it on tool definitions but didn't enforce the schema, so keep validating tool input in your own code.
- **Only part of the Anthropic API is supported.** For example, `tool_choice` and token counting are not available.
- **Costs shown by project 08 don't apply.** They come from example prices; local runs have no API fee.

## Switch back to Claude

```bash
unset ANTHROPIC_BASE_URL AGENT_MODEL WORKER_MODEL JUDGE_MODEL
export ANTHROPIC_API_KEY=...          # your real key; never commit it
```
