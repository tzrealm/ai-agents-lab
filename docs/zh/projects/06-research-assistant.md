# 项目：06-research-assistant

> **你将构建**：用纯 Python 实现一个研究助手，把阶段 6 的几种模式组合在一起。**编排者（Orchestrator）**针对每个问题规划子任务；**研究子 Agent（Subagent）**并行执行这些子任务，每个都有自己全新的上下文，以及一个在内置小语料库上离线检索的 `search_corpus` 工具；**撰写者（Writer）**合并它们提炼后的笔记；**评估者-优化者（Evaluator-Optimizer）**循环最多进行 N 轮点评与修改；在报告定稿前，还会调用一个**人工审批钩子（Human Approval Hook）**。所有功能都用确定性的假 LLM 离线测试，真实模型是可选的。

- **代码**：[`projects/06-research-assistant`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/06-research-assistant)
- **先读**：[单 Agent 与多 Agent](/zh/agents/single-vs-multi-agent)、[编排者-工作者与评估者-优化者](/zh/agents/orchestrator-evaluator)、[子 Agent 与上下文隔离](/zh/agents/subagents)、[人在回路](/zh/agents/human-in-the-loop)

## 如何运行

```bash
cd projects/06-research-assistant
uv sync
uv run python main.py                  # offline fake LLM; asks for approval in a terminal
uv run python main.py --yes            # auto-approve
uv run python main.py --yes --strict   # evaluator never approves: watch the round cap
uv run pytest
```

想试试真实模型（可选，默认使用假模型）：

```bash
export ANTHROPIC_API_KEY=...               # never commit keys
export AGENT_MODEL=claude-opus-5-5         # lead: planner, writer, evaluator (default)
export WORKER_MODEL=claude-sonnet-5-5      # research subagents (default)
uv run python main.py --provider anthropic "How do evaluator loops decide when to stop?"
```

真实模型检索的也是同一个离线语料库，所以回答的内容仅限于 `corpus/` 里已有的资料。

## 架构

```mermaid
flowchart TD
    Q[问题] --> P[规划者]
    P --> D[dispatch]
    D --> W1[工作者 s1]
    D --> W2[工作者 s2]
    D --> W3[工作者 s3]
    W1 <--> S[(search_corpus)]
    W2 <--> S
    W3 <--> S
    W1 --> M["撰写者：合并"]
    W2 --> M
    W3 --> M
    M --> E{评估者}
    E -->|有问题| R[修改者]
    R --> E
    E -->|"通过 / 上限"| H{人工<br/>审批}
    H -->|批准| F[最终报告]
    H -->|拒绝| X[已拒绝]
```

| 模块 | 职责 |
|---|---|
| `llm.py` | Provider 接口、用于单轮调用的 `ask()`、可选的 `AnthropicLLM` |
| `prompts.py` | 各个角色的系统提示词和提示词构造函数 |
| `search.py` | 对 `corpus/*.md` 做 TF-IDF 检索，并以 `search_corpus` 工具的形式暴露 |
| `worker.py` | 一个研究子 Agent：拥有全新上下文的手写工具调用循环 |
| `orchestrator.py` | `plan_subtasks`、`dispatch`、`merge_findings`、`run_research` |
| `evaluator.py` | `evaluate`、`parse_critique` 和 `refine` 循环 |
| `approval.py` | `auto_approve`、`auto_deny`、`console_approval` |
| `fake_llm.py` | `FakeResearchLLM`（扮演所有角色）和 `ScriptedLLM`（按顺序回放响应） |

## 代码讲解

### 1. 一个能被循环当作真实 API 使用的 provider

每个 provider 返回的对象都有 `.content`（带 `.type` 的内容块列表）和 `.stop_reason`，也就是 Messages API 的响应形状。真实 provider 只传 `model`、`max_tokens`、`system`、`messages`，以及（有工具时）`tools`，不传其他参数：

<<< @/../projects/06-research-assistant/llm.py#anthropic

### 2. 一个小型离线检索工具

工具定义是模型能看到的部分；`run_search_tool` 负责校验输入，并返回 `[doc-id] Title: snippet` 格式的行，方便工作者引用来源。

<<< @/../projects/06-research-assistant/search.py#tool

### 3. 工作者提示词就是子 Agent 的全部世界

除了这段内容，工作者什么都看不到：目标、建议查询、输出格式和边界。

<<< @/../projects/06-research-assistant/prompts.py#worker_prompt

### 4. 工作者循环：隔离的上下文，一个限定范围的工具

每个工作者都从一个**全新**的消息列表开始。一轮中的所有工具调用都会被执行，**全部**结果放在**同一条** user 消息里返回。循环处理 `end_turn`、`max_tokens`、`refusal` 以及轮数上限；未知工具和用完的检索预算会以 `is_error` 结果返回，而不是抛出异常。

<<< @/../projects/06-research-assistant/worker.py#loop

### 5. 并行分派

工作者在线程池上运行。崩溃的工作者会变成一个失败的 `WorkerResult`；结果按计划顺序返回，保证每次运行可复现。

<<< @/../projects/06-research-assistant/orchestrator.py#dispatch

### 6. 评估者-优化者循环

评估者返回 `{"approved": ..., "issues": [...]}`。循环在以下情况停止：草稿通过评审；达到轮数上限（最后一轮之后不再做无意义的修改）；或者一次修改没有带来任何变化。

<<< @/../projects/06-research-assistant/evaluator.py#refine

### 7. 人工审批

在任何内容定稿之前，钩子会拿到草稿、来源、评审轮数和未解决的问题。控制台版本会打印一份审阅摘要；测试中使用 `auto_approve` / `auto_deny`。

<<< @/../projects/06-research-assistant/approval.py#console

### 8. 组装起来

<<< @/../projects/06-research-assistant/orchestrator.py#research

## 测试覆盖了什么

| 测试文件 | 检查内容 |
|---|---|
| `test_search.py` | 语料库能加载；相关文档排在最前；结果确定；工具错误处理 |
| `test_worker.py` | 检索 → 带引用的笔记；所有工具结果放在同一条 user 消息里；未知工具 → `is_error`；检索预算；拒绝回答；轮数上限；`max_tokens` |
| `test_evaluator.py` | JSON 解析的兜底处理；评审通过时循环停止；严格评估者下的轮数上限；没有引用的条目会被标出 |
| `test_orchestrator.py` | 计划解析；工作者真的在并行运行（`threading.Barrier` 只有在所有工作者同时运行时才会放行）；失败隔离；每个工作者的上下文只包含自己的子任务；原始工具结果不会到达撰写者；批准与拒绝两条路径；未解决的问题会展示给审阅者 |

## 练习

1. **被拒绝后重新规划**：当人工带着反馈拒绝时，把反馈交给修改者（或规划者）再问一次，并给人工审阅轮数设上限。
2. **统计成本**：使用真实 provider 时，按角色统计输入/输出 token（Anthropic 的响应里有 `usage` 字段），并打印每次运行的明细。它会随 `max_subtasks` 怎样变化？
3. **确定性关卡**：把"每个条目都有引用"这项检查从 LLM 评估者中移出来，改成先运行的普通代码。
4. **取各轮最佳**：达到轮数上限时，返回问题最少的那一版草稿，而不是最后一版。
5. **异步版本**：用 `asyncio` 和 SDK 的异步客户端重写 `dispatch`。哪些地方变了，哪些没变？
