# The Agent Loop and ReAct

> **TL;DR**: An agent is a loop: the model reasons about what to do, calls a tool, observes the result, and repeats until it can answer. ReAct (Yao et al., 2022) named this pattern of interleaving reasoning and actions. The loop itself is simple; the engineering is in **when it stops**: a final answer, step/time/cost budgets, loop detection, and graceful handling of truncated or refused turns.

## Background and motivation

[What Is an Agent](./what-is-an-agent) introduced the loop in a few lines of code. Those few lines hide most of what goes wrong in practice. An agent with no step limit can call the same search 40 times. One with no cost budget can burn through a long context on every turn. One that ignores a truncated response may execute half a tool call. And one that crashes on the first tool error never gets to recover.

This article looks at the loop as a piece of software you own. Where did the pattern come from, what are its moving parts, and what stop conditions does a minimal production loop need? The hands-on project [`03-react-agent`](/projects/03-react-agent) implements everything here in about 150 lines of Python.

## Core concepts

### ReAct: reasoning and acting, interleaved

Before ReAct, two lines of work were mostly separate. **Chain-of-thought** prompting had models reason step by step, but only over what they already knew, so they could hallucinate facts and carry errors forward. **Action generation** had models emit actions in an environment, but with no explicit reasoning about why.

The ReAct paper ([Yao et al., 2022, arXiv:2210.03629](https://arxiv.org/abs/2210.03629), published at ICLR 2023) combined them. The model writes a *thought*, then an *action*, then receives an *observation* from the environment, and the cycle repeats. The paper reports that on HotpotQA and FEVER, interacting with a simple Wikipedia API reduced the hallucination and error propagation seen with chain-of-thought alone. On the ALFWorld and WebShop interactive benchmarks, ReAct beat imitation- and reinforcement-learning baselines by 34 and 10 absolute points of success rate, prompted with only one or two examples. The authors also stress that the trajectories are easier for people to read and debug.

```mermaid
flowchart LR
    T["Thought<br/>what next?"] --> A["Action<br/>call a tool"]
    A --> O["Observation<br/>tool result"]
    O --> T
    T -->|goal reached| F[Final answer]
    T -->|budget hit| S[Stop]
```

### Native tool calling vs text-parsed ReAct

The original ReAct prompts asked the model to write plain text in a fixed format, which the harness parsed with regular expressions:

```text
Thought: I need the hotel price.
Action: read_file
Action Input: {"path": "notes/hotel.md"}
```

Modern model APIs support tool calling directly. You send tool definitions (name, description, JSON schema). The model returns structured `tool_use` blocks with a name, an id, and parsed arguments. You return `tool_result` blocks that reference those ids. See [Tool Calling](./tool-calling) for the mechanics.

| | Text-parsed ReAct | Native tool calling |
|---|---|---|
| Action format | Free text you parse | Structured blocks with JSON arguments |
| Failure modes | Wrong labels, invalid JSON, extra prose, hallucinated "Observation:" lines | Schema-mismatched arguments (rarer, and easy to validate) |
| Parallel calls | Awkward | Several `tool_use` blocks in one turn |
| Reasoning | Explicit `Thought:` lines | Text blocks before tool calls, or the model's built-in reasoning |
| When to use | Models without tool support, or teaching | Almost always |

The *idea* of ReAct (think, act, observe) survives intact; only the wire format changed. The project includes a small text parser (`react_text.py`) just to show how fragile the old format is.

### Anatomy of one iteration

Each turn of a native tool-calling loop does the same five things:

1. **Check budgets** before spending anything.
2. **Call the model** with the system prompt, tool definitions, and history.
3. **Append the assistant turn verbatim** to the history, including its tool calls.
4. **Branch on the stop reason**: a final answer ends the loop; tool calls get executed.
5. **Execute every requested tool** and send *all* results back in **one** user message, each tagged with its `tool_use_id` and an error flag.

Step 5 matters more than it looks. Tool errors become `is_error` results the model can read and react to ("no such file, use list_files"). They are not exceptions that kill the run. Recovering from errors is a large part of what makes an agent useful.

### Stop conditions

A loop needs more than one way to end. Some endings are success, some are protective, and some are signals from the API.

| Stop condition | Kind | What to do |
|---|---|---|
| Model returns text with no tool calls (`end_turn`) | Success | Return the answer |
| Step budget reached | Protective | Stop and report partial progress |
| Wall-clock budget reached | Protective | Stop; long-running tools need their own timeouts |
| Token / cost budget reached | Protective | Stop before the next call, not after |
| Same call repeated N times | Protective | Warn the model first, then stop |
| Output truncated (`max_tokens`) | API signal | Don't run a possibly incomplete tool call; stop or retry with more room |
| Model declined (`refusal`) | API signal | Surface it; don't retry blindly |
| Unrecoverable tool or infra error | Failure | Stop with a clear status ([Fault Tolerance](./fault-tolerance)) |

Return a **status** along with the answer (`done`, `max_steps`, `loop_detected`...). Callers, evals, and dashboards need to tell "finished" apart from "gave up".

### Budgets: steps, time, and cost

Budgets turn an open-ended loop into a bounded one. They also protect you from the [compounding error](./why-demos-break) problem: the longer a run goes, the more chances it has to drift.

- **Steps** (model calls) are the simplest knob. Set it from observed runs: if successful runs take 5–8 steps, a limit of 15–20 catches runaways without cutting off honest work.
- **Time** matters for interactive use. Check the clock before each call. Inject the clock in tests so they stay deterministic.
- **Tokens/cost** grow faster than steps, because every call re-sends the whole history. Track `input_tokens + output_tokens` from the API's usage field. Compaction ([Context Compaction](./context-compaction)) is what keeps the per-call cost from growing without limit.

### Loop detection

Models sometimes get stuck: re-reading the same file, re-running the same failing search. The simplest detector counts identical calls (same tool name, same canonicalized arguments). A two-threshold policy works well. At the first threshold, *don't execute* the call; return an error result telling the model it is repeating itself. Many models change course when told. At the second threshold, stop the run.

Identical-call counting misses subtler loops, such as alternating between two calls or paging through results forever. Production harnesses add heuristics like "no new information in K steps", but there is no perfect detector. Budgets are the backstop.

## Code example

A stripped-down version of the loop. The project's `agent.py` adds time and token budgets, tracing, and compaction.

```python
def run(task, llm, tools, max_steps=12):
    messages = [{"role": "user", "content": task}]
    seen = Counter()
    for step in range(max_steps):
        response = llm.complete(SYSTEM, messages, tools.specs())
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason in ("refusal", "max_tokens"):
            return response.stop_reason, response.text
        if not response.tool_calls:                      # end_turn: final answer
            return "done", response.text
        results = []
        for call in response.tool_calls:
            key = (call.name, json.dumps(call.input, sort_keys=True))
            seen[key] += 1
            if seen[key] >= 3:
                content, is_error = "You already tried this exact call. Try something else.", True
            else:
                content, is_error = tools.execute(call.name, call.input)
            results.append({"type": "tool_result", "tool_use_id": call.id,
                            "content": content, "is_error": is_error})
        messages.append({"role": "user", "content": results})  # ALL results, ONE message
    return "max_steps", "Stopped: step budget exhausted."
```

See the full implementation in the project walkthrough: [`03-react-agent`](/projects/03-react-agent).

## Common misconceptions

::: warning "ReAct is a framework or a library"
ReAct is a prompting and control pattern from a paper. Every tool-calling loop that lets the model think, act, and observe is doing ReAct, whatever library it uses.
:::

::: warning "The step limit is the stop condition"
The step limit is a safety net. The normal exit is the model deciding it's done. If most runs end by hitting the limit, something else is broken: unclear tools, missing context, or an impossible task.
:::

::: warning "Tool errors should raise exceptions"
An exception ends the run. An error *result* lets the model read what went wrong and try again. Reserve exceptions for failures in the harness itself.
:::

::: warning "Check the budget after the call"
By then you've already paid. Check before each model call so the last call you make is one you can afford.
:::

## Discussion questions

- Your agent's successful runs take 4–9 steps. What step limit would you pick, and how would you revisit it over time?
- How would you detect an agent that alternates between two different calls without making progress?
- When the model's output is cut off by `max_tokens` mid-tool-call, is it better to stop, or to retry with a higher limit? What could go wrong with each?
- What information should the final status carry so that an [eval](./evaluating-agents) can grade the run?

## References

- Yao et al., [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629), 2022 (ICLR 2023)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic docs, [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
