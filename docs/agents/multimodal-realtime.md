# Multimodal and Real-Time Agents

> **TL;DR**: Multimodal agents see and hear, not just read. Vision lets an agent read screenshots, scans, and charts. Voice agents must answer within a conversational latency budget, so they either use one speech-to-speech model or chain STT → LLM → TTS. Computer-use agents run a screenshot → action loop over a real GUI. The agent loop is unchanged; what changes is the **cost per observation**, the **latency budget**, and a much larger **attack surface**.

## Background and motivation

Everything in earlier stages assumed text in, text out. But a lot of the world doesn't have a clean API: scanned invoices, dashboards that only exist as pixels, legacy desktop apps, phone calls. Models that accept images (and in some cases audio) let an agent work with these directly.

Three things are different once you leave text:

1. **Observations are expensive.** A screenshot costs far more tokens than a JSON tool result, and a long GUI session produces hundreds of them.
2. **Time matters.** A coding agent can think for a minute. A voice agent that pauses for three seconds sounds broken.
3. **The environment talks back.** Anything visible on screen or audible in a call is model input — including instructions planted by an attacker.

## Core concepts

### Vision inputs

Most frontier chat models accept images as content blocks next to text. Typical agent uses:

| Input | Typical task | Watch out for |
|---|---|---|
| Screenshots | Read UI state, find a button, check a rendered page | Small text, resolution limits, stale screenshots |
| Documents (PDF, scans) | Extract fields, answer questions over pages | Tables and multi-column layouts; verify extracted numbers |
| Charts and diagrams | Describe trends, read values | Models estimate values from pixels — not exact |
| Photos | Inspect a product, read a label | Ambiguity; ask for another angle rather than guess |

Practical rules: resize images to what the API recommends (very large images are downscaled anyway), crop to the relevant region when you can, and prefer a text source (DOM, accessibility tree, the PDF's text layer) when one exists — it is cheaper and more exact. Use pixels when they are the only source of truth.

### Voice agents: two architectures

```mermaid
flowchart LR
    subgraph S2S["Speech-to-speech"]
        A1[User audio] --> M[Realtime model]
        M --> A2[Agent audio]
    end
    subgraph Chain["Chained pipeline"]
        B1[User audio] --> STT[STT]
        STT --> LLM[LLM + tools]
        LLM --> TTS[TTS]
        TTS --> B2[Agent audio]
    end
```

| | Speech-to-speech | Chained STT → LLM → TTS |
|---|---|---|
| How | One model takes audio in and produces audio out | Three components; text in the middle |
| Strengths | Simpler; can keep tone and prosody; fewer hops | Each stage swappable; full transcript; easy to insert policy checks and logging |
| Weaknesses | Less visibility and control over intermediate steps | Each hop adds latency; tone of voice is lost in transcription |
| Examples | OpenAI Realtime API (WebRTC in the browser, WebSocket on the server) | Any STT + any LLM + any TTS |

OpenAI's voice-agents guide frames the trade-off the same way: speech-to-speech is the simpler path with one model, the chained path gives more control at each stage.

### Latency budget

People expect a reply within roughly the gap of a natural conversational turn. Rather than quote a single number, budget your pipeline end to end:

$$
T_{\text{reply}} = T_{\text{endpoint}} + T_{\text{STT}} + T_{\text{LLM first token}} + T_{\text{TTS first audio}} + T_{\text{network}}
$$

What helps:

- **Stream everything**: start TTS on the first sentence, not the full answer.
- **Fast endpointing**: deciding that the user has *finished* speaking is often the biggest single delay.
- **Filler and acknowledgements** before slow tool calls ("Let me check that…").
- **Smaller or faster models** for the conversational layer; delegate heavy reasoning to a background agent.

### Turn-taking and interruptions

Voice is full-duplex in practice: people interrupt ("barge-in"). A voice agent needs:

- **Voice activity detection (VAD)** or semantic turn detection to decide when the user's turn ends.
- **Interruption handling**: stop audio playback immediately, and record in the conversation state how much of the reply the user actually heard — otherwise the model believes it said things the user never heard.
- **Tool calls without dead air**: run them asynchronously and keep the user informed.

### Computer use and browser agents

A computer-use agent controls a GUI the same way a person does:

```mermaid
flowchart LR
    G[Goal] --> SS[Screenshot]
    SS --> R["Model reasons"]
    R --> ACT["Action (click/type)"]
    ACT --> EXEC[Harness executes]
    EXEC --> SS
    R -->|done| D[Report]
```

Two well-documented examples:

- **Anthropic computer use**: a client-side tool. Claude returns actions such as `screenshot`, `left_click`, `type`, `key`, `scroll`; *your* application executes them in an environment you control and returns the result (usually a new screenshot). Anthropic does not execute anything itself. The tool has gone through several versions, so check the current docs for tool type names and model support.
- **OpenAI Computer-Using Agent (CUA)**: announced in January 2025 as the model behind Operator. It combines GPT-4o's vision with reasoning trained by reinforcement learning, perceives via screenshots, and acts with a virtual mouse and keyboard. OpenAI reported results on OSWorld, WebArena, and WebVoyager, and noted it was still unreliable on unfamiliar interfaces and precise text editing.

Design choices for GUI agents:

| Choice | Option A | Option B |
|---|---|---|
| Observation | Screenshots (works on anything) | DOM / accessibility tree (cheaper, exact, web/apps only) |
| Scope | Full desktop in a VM | Browser only |
| Actions | Raw coordinates | Element references (selectors, IDs) |

Many practical browser agents combine both: structured page data when available, screenshots for verification and for canvas-like UIs.

### Safety concerns

GUI and voice agents inherit every risk from [Security](./security) and add new ones:

- **Prompt injection through pixels**: text on a web page, in an image, or in an email can instruct the agent. Anthropic's docs explicitly call this out and recommend not relying on classifiers alone.
- **Over-acting**: a click can buy something, send an email, or accept terms. Require human confirmation for consequential actions (see [Human-in-the-loop](./human-in-the-loop)).
- **Credentials and personal data** appear on screen; keep secrets away from the model's environment.
- **Voice-specific**: impersonation and social engineering, and consent/disclosure requirements for recording.

Both vendors' guidance converges on the same controls: run in a dedicated VM or container with minimal privileges ([Permissions and sandboxing](./permissions-sandboxing)), restrict network access to an allowlist, confirm before irreversible actions, and monitor runs.

## Code example

A minimal screenshot → action loop. `llm`, `take_screenshot`, `execute`, `is_risky`, and `prune_old_images` are placeholders; the shape matches the client-side tool loop described in the Anthropic docs.

```python
def computer_use_loop(goal, llm, take_screenshot, execute, max_steps=30):
    messages = [{"role": "user", "content": goal}]
    for _ in range(max_steps):
        reply = llm(messages, tools=["computer"])
        messages.append(reply)
        if not reply.tool_calls:                     # model is done
            return reply.text
        results = []
        for call in reply.tool_calls:
            if is_risky(call, take_screenshot()):        # e.g. clicking "Buy" or "Send"
                raise PermissionError("needs human approval")
            execute(call)                            # click / type / scroll in a sandboxed VM
            results.append({"id": call.id, "image": take_screenshot()})
        messages.append({"role": "user", "content": results})
        # Keep only the last few screenshots to control token cost
        prune_old_images(messages, keep_last=3)
    return "step budget exhausted"
```

## Common misconceptions

::: warning "Computer use is the universal integration"
It works on anything with a screen, which is its appeal, but it is slow, expensive per step, and brittle when layouts change. If an API, CLI, or DOM is available, use it. Pixels are the fallback, not the default.
:::

::: warning "Voice is just text with TTS on the end"
Latency, endpointing, and interruptions dominate the user experience. A great text agent can be an unusable voice agent if it takes several seconds to start speaking or keeps talking over the user.
:::

::: warning "The model can read exact numbers from a chart"
Vision models estimate from pixels. For anything that matters, get the underlying data or verify extracted values against a text source.
:::

## Discussion questions

- For a task like "file an expense report in a web app", what would you gain and lose by using the DOM instead of screenshots?
- In a chained voice pipeline, where would you place a policy check, and what does it cost in latency?
- How would you represent "the user interrupted after hearing half the answer" in the conversation history?
- Why is prompt injection worse for a computer-use agent than for a text-only RAG agent?

## References

- Anthropic, [Computer use tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) (docs)
- OpenAI, [Computer-Using Agent](https://openai.com/index/computer-using-agent/) (January 2025)
- OpenAI, [Realtime API guide](https://developers.openai.com/api/docs/guides/realtime) and [Voice agents guide](https://developers.openai.com/api/docs/guides/voice-agents)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
