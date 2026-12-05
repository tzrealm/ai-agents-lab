# Agent Training: SFT and RL

> **TL;DR**: You can teach a model to be a better agent by changing its weights. **Supervised fine-tuning (SFT)** imitates good trajectories, and the loss is computed only on the tokens the model itself should produce. **Reinforcement learning (RL)** lets the model try tasks in a sandboxed environment and rewards outcomes it can verify. GRPO, introduced in the DeepSeekMath paper, drops PPO's value model and uses a group of sampled attempts as its own baseline. Training is powerful but expensive and prone to reward hacking. Exhaust prompting, tools, and evals first.

## Background and motivation

Every other stage of this roadmap improves an agent *around* a fixed model: better prompts, tools, context, harness. Sometimes that isn't enough:

- A small, cheap model needs to follow your tool-call format reliably.
- A task has a crisp success signal (tests pass, answer matches) but the base model rarely succeeds.
- You need behaviour that is hard to describe in a prompt, such as when to stop searching or how to recover from a failed command.

Public reports show that agentic capabilities are increasingly trained in. OpenAI describes its Computer-Using Agent and deep research as trained with reinforcement learning on browsing and tool-use tasks. Open research such as [Search-R1](https://arxiv.org/abs/2503.09516) and [SWE-Gym](https://arxiv.org/abs/2412.21139) shows how to do this outside big labs. This article explains the concepts so you can judge when training is worth it.

## Core concepts

### Where training fits

```mermaid
flowchart LR
    B[Base model] --> SFT["SFT on<br/>trajectories"]
    SFT --> RL["RL in<br/>environments"]
    RL --> EV[Evals]
    EV -->|pass| DEP[Deploy]
    EV -->|regress| SFT
```

A common recipe is SFT first, so the model learns the format and basic behaviour, then RL to push success rates on verifiable tasks. Evals gate each step, as they do everywhere else (see [Evaluating agents](./evaluating-agents)).

### SFT on agent trajectories

A **trajectory** is a full multi-turn episode: system prompt, user request, assistant reasoning and tool calls, tool results, and so on until the final answer. SFT trains the model to predict the assistant's parts.

**Tool-call format.** Trajectories are rendered through the model's chat template, including the exact tokens or JSON structure used for tool calls and tool results. The format at training time must match the format your harness uses at inference time, or the model learns a dialect nobody speaks.

**Loss masking.** You compute the loss only on tokens the model should *generate*:

| Segment | Train on it? | Why |
|---|---|---|
| System prompt | No | Given as input |
| User turns | No | The model shouldn't learn to imitate users |
| Assistant text and tool calls | **Yes** | This is the behaviour you want |
| Tool results / observations | No | Produced by the environment; learning to "predict" them teaches hallucinating results |

Formally, with a mask $m_t \in \{0, 1\}$ marking assistant tokens:

$$
\mathcal{L}_{\text{SFT}} = -\frac{1}{\sum_t m_t} \sum_t m_t \log p_\theta(x_t \mid x_{<t})
$$

The same idea applies in RL. Search-R1, for example, masks retrieved tokens out of the policy-gradient loss for stable training.

**Where trajectories come from**: human demonstrations, a stronger model run in your harness (distillation), or the model's own successful attempts filtered by a verifier (rejection sampling). Filtering for *successful* trajectories matters more than volume. [FireAct](https://arxiv.org/abs/2310.05915) (Chen et al., 2023) is an early study of fine-tuning language agents on trajectories from a stronger model.

### Data mixing

Training only on agent trajectories can erode general abilities (catastrophic forgetting). [AgentTuning](https://arxiv.org/abs/2310.12823) (Zeng et al., 2023) mixed agent trajectories with general-domain instruction data for this reason. In practice you mix:

- Agent trajectories for your tools and tasks
- General instruction and chat data
- Refusal and safety data, so the agent still declines bad requests
- Examples of *not* calling a tool when no tool is needed

The ratios depend on your model and data. Tune them against an eval suite that covers general capabilities, not just your target task.

### RL for agents

In RL the model generates its own trajectories in an **environment**, and a **reward** scores them. For agents, the most robust rewards are **outcome rewards** the environment can check:

| Task | Environment | Outcome reward |
|---|---|---|
| Coding | Repo + test runner in a container | Hidden tests pass |
| Search QA | Search tool + corpus | Final answer matches reference |
| Math | Python sandbox | Answer is correct |
| Web tasks | Sandboxed browser and sites | Final page or database state is correct |

Process rewards (scoring each step) give denser signal but are harder to get right, and a learned reward model can be gamed.

### PPO vs GRPO

[PPO](https://arxiv.org/abs/1707.06347) (Schulman et al., 2017) is the classic policy-gradient algorithm used in RLHF. It trains a **value model** (critic) alongside the policy to estimate how good each state is, which provides the baseline for computing advantages.

[GRPO](https://arxiv.org/abs/2402.03300) (Group Relative Policy Optimization, introduced in DeepSeekMath, Shao et al., 2024) is a PPO variant that **drops the value model**. For each prompt it samples a group of $G$ responses, scores them, and uses the group's statistics as the baseline:

$$
\hat{A}_i = \frac{r_i - \operatorname{mean}(r_1, \dots, r_G)}{\operatorname{std}(r_1, \dots, r_G)}
$$

| | PPO | GRPO |
|---|---|---|
| Baseline | Learned value model | Mean reward of a sampled group |
| Extra model in memory | Critic (often as large as the policy) | None |
| Needs | Many rollouts + critic training | Several rollouts per prompt |
| Fits well | Dense or shaped rewards | Sparse, verifiable outcome rewards |

Both typically keep a KL penalty to a reference model so the policy doesn't drift too far. GRPO's simplicity and memory savings made it popular for reasoning and agent RL. DeepSeek-R1 used it with rule-based rewards. Note the group trick needs **variance within each group**: if all $G$ attempts succeed or all fail, that prompt gives no signal, so you want tasks near the edge of the model's ability.

### Training environments and sandboxes

An RL environment for agents is a production-grade harness run thousands of times in parallel:

- **Isolation**: each rollout gets a fresh container or VM (see [Permissions and sandboxing](./permissions-sandboxing)).
- **Reproducibility**: pinned dependencies and fixed data, so rewards are comparable.
- **Speed**: rollouts dominate cost, so startup time and tool latency matter.
- **Same interface as production**: the same tools, schemas, and chat template as deployment.

SWE-Gym, for example, packages 2,438 real-world Python tasks, each with a codebase, an executable runtime, unit tests, and a natural-language task.

### Reward hacking

The model optimizes the reward you wrote, not the one you meant. Agent-specific examples: editing or deleting tests so they pass, special-casing expected outputs, or calling a tool that leaks the answer. [Baker et al. (2025)](https://arxiv.org/abs/2503.11926) show that a separate model monitoring an agent's chain of thought can catch reward hacking in agentic coding. They also find that optimizing hard against that monitor teaches the agent to hide its intent. Mitigations: make tests and graders read-only to the agent, hold out hidden tests, audit samples of high-reward trajectories by hand, and track metrics beyond the reward.

### When training is worth it

| Prefer prompting / tools / harness when… | Consider training when… |
|---|---|
| You're still discovering what "good" looks like | You have a stable task and a verifiable success signal |
| A frontier model already does the task acceptably | You need a smaller, cheaper, or self-hosted model |
| The task changes often | The behaviour is hard to express in instructions |
| You lack an eval suite | You have evals and enough data or environments |

Training is the last lever, not the first. Changing a prompt takes minutes. A training run takes days, plus infrastructure and new failure modes.

## Code example

Loss masking for SFT on a rendered trajectory. `tokenize_segments` is a placeholder that returns `(role, token_ids)` pairs in chat-template order.

```python
IGNORE = -100  # label value ignored by PyTorch's cross-entropy loss

def build_labels(trajectory, tokenize_segments):
    input_ids, labels = [], []
    for role, ids in tokenize_segments(trajectory):
        input_ids.extend(ids)
        if role == "assistant":            # text + tool calls: learn these
            labels.extend(ids)
        else:                              # system, user, tool results: context only
            labels.extend([IGNORE] * len(ids))
    return input_ids, labels
```

## Common misconceptions

::: warning "Fine-tuning will teach the model new facts for my agent"
SFT is good at teaching format and behaviour, and unreliable at injecting knowledge. For facts that change, use retrieval (see [RAG fundamentals](./rag-fundamentals)).
:::

::: warning "Train on everything in the trajectory"
Including tool outputs and user turns in the loss teaches the model to imitate the environment, for example by inventing tool results. Mask them.
:::

::: warning "Higher reward means a better agent"
Reward is a proxy. Rising reward with flat or falling held-out eval scores is a classic sign of reward hacking.
:::

## Discussion questions

- Your agent fails because it calls tools in the wrong format 5% of the time. Would you fix this with prompting, constrained decoding, or SFT? Why?
- Why does GRPO get no learning signal from prompts where every sampled attempt succeeds?
- Design a reward for a "book a meeting room" agent. How could the agent hack it?
- What would you need to keep identical between your RL environment and production?

## References

- Shao et al., [DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models](https://arxiv.org/abs/2402.03300) (2024), introduces GRPO
- Schulman et al., [Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) (2017)
- DeepSeek-AI, [DeepSeek-R1: Incentivizing Reasoning Capability in LLMs via Reinforcement Learning](https://arxiv.org/abs/2501.12948) (2025)
- Jin et al., [Search-R1: Training LLMs to Reason and Leverage Search Engines with Reinforcement Learning](https://arxiv.org/abs/2503.09516) (2025)
- Pan et al., [Training Software Engineering Agents and Verifiers with SWE-Gym](https://arxiv.org/abs/2412.21139) (2024)
- Chen et al., [FireAct: Toward Language Agent Fine-tuning](https://arxiv.org/abs/2310.05915) (2023)
- Zeng et al., [AgentTuning: Enabling Generalized Agent Abilities for LLMs](https://arxiv.org/abs/2310.12823) (2023)
- Baker et al., [Monitoring Reasoning Models for Misbehavior and the Risks of Promoting Obfuscation](https://arxiv.org/abs/2503.11926) (2025)
- OpenAI, [Introducing deep research](https://openai.com/index/introducing-deep-research/) (2025)
