# 项目：06-research-assistant

> **你将构建**：用纯 Python 实现一个研究助手，把阶段 6 的几种模式组合在一起。**编排者**（Orchestrator）把每个问题拆成子任务；**研究子 Agent**（Subagent）并行执行这些子任务，每个都有自己全新的上下文，并用 `search_corpus` 工具离线检索项目自带的小文档库；**撰写者**（Writer）合并它们精简后的笔记；**评估者-优化者**（Evaluator-Optimizer）循环检查并修改草稿，最多 N 轮；报告定稿前，还要经过一个**人工审批 Hook**（Human Approval Hook，在固定时机自动调用的函数）。所有功能都用输出固定的假 LLM 离线测试，真实模型可选。

- **代码**：[`projects/06-research-assistant`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/06-research-assistant)
- **先读**：[单 Agent 与多 Agent](/zh/agents/single-vs-multi-agent)、[编排者-执行者与评估者-优化者](/zh/agents/orchestrator-evaluator)、[子 Agent 与上下文隔离](/zh/agents/subagents)、[人工介入](/zh/agents/human-in-the-loop)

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

真实模型检索的也是同一个离线文档库，所以只能根据 `corpus/` 里已有的资料回答。

没有 API key？可以[用本地模型运行（Ollama）](/zh/projects/local-models)。

## 架构

```mermaid
flowchart TD
    Q[问题] --> P[规划者]
    P --> D[dispatch]
    D --> W1[执行者 s1]
    D --> W2[执行者 s2]
    D --> W3[执行者 s3]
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
| `search.py` | 对 `corpus/*.md` 做 TF-IDF 检索，并包装成 `search_corpus` 工具 |
| `worker.py` | 一个研究子 Agent：手写的工具调用循环，使用全新的上下文 |
| `orchestrator.py` | `plan_subtasks`、`dispatch`、`merge_findings`、`run_research` |
| `evaluator.py` | `evaluate`、`parse_critique` 和 `refine` 循环 |
| `approval.py` | `auto_approve`、`auto_deny`、`console_approval` |
| `fake_llm.py` | `FakeResearchLLM`（扮演所有角色）和 `ScriptedLLM`（按顺序回放响应） |

## 代码讲解

### 1. 让循环像调用真实 API 一样使用 provider

每个 provider 返回的对象都有 `.content`（带 `.type` 的内容块列表）和 `.stop_reason`，和 Messages API 的响应结构一样。真实 provider 只传 `model`、`max_tokens`、`system`、`messages`，以及（有工具时）`tools`，不传其他参数：

<<< @/../projects/06-research-assistant/llm.py#anthropic

### 2. 一个小型离线检索工具

工具定义是模型能看到的部分；`run_search_tool` 负责校验输入，并返回 `[doc-id] Title: snippet` 格式的行，方便执行者引用来源。

<<< @/../projects/06-research-assistant/search.py#tool

### 3. 子 Agent 只能看到执行者提示词

执行者能看到的只有这些：目标、建议的查询、输出格式和任务边界。

<<< @/../projects/06-research-assistant/prompts.py#worker_prompt

### 4. 执行者循环：独立的上下文，只有一个限定用途的工具

每个执行者都从一个**全新**的消息列表开始。一轮中的所有工具调用都会执行，**全部**结果放在**同一条** user 消息里返回。循环会处理 `end_turn`、`max_tokens`、`refusal` 和轮数上限；遇到未知工具或检索次数用完时，会返回 `is_error` 结果，不抛异常。

<<< @/../projects/06-research-assistant/worker.py#loop

### 5. 并行分派

执行者在线程池里运行。某个执行者崩溃时，会得到一个标记为失败的 `WorkerResult`；结果按计划中的顺序返回，所以每次运行的结果都能复现。

<<< @/../projects/06-research-assistant/orchestrator.py#dispatch

### 6. 评估者-优化者循环

评估者返回 `{"approved": ..., "issues": [...]}`。循环在以下情况停止：草稿通过评审；达到轮数上限（最后一轮之后不再修改，因为改了也没人检查）；或者修改后内容没有任何变化。

<<< @/../projects/06-research-assistant/evaluator.py#refine

### 7. 人工审批

定稿之前，Hook 会拿到草稿、来源、评审轮数和还没解决的问题。控制台版本会打印一份摘要供人审阅；测试中使用 `auto_approve` / `auto_deny`。

<<< @/../projects/06-research-assistant/approval.py#console

### 8. 组装起来

<<< @/../projects/06-research-assistant/orchestrator.py#research

## 测试覆盖了什么

| 测试文件 | 检查内容 |
|---|---|
| `test_search.py` | 文档库能加载；相关文档排在最前；每次结果相同；工具错误处理 |
| `test_worker.py` | 检索 → 带引用的笔记；所有工具结果放在同一条 user 消息里；未知工具 → `is_error`；检索预算；模型拒绝回答；轮数上限；`max_tokens` |
| `test_evaluator.py` | JSON 解析失败时的备用方案；评审通过时循环停止；评估者一直不通过时，达到轮数上限就停止；没有引用的条目会被标出来 |
| `test_orchestrator.py` | 计划解析；执行者真的在并行运行（`threading.Barrier` 只有在所有执行者同时运行时才会放行）；一个执行者失败不影响其他执行者；每个执行者的上下文只包含自己的子任务；原始工具结果不会传给撰写者；批准和拒绝两种情况；没解决的问题会展示给审阅者 |

## 练习

1. **被拒绝后重新规划**：当人拒绝并给出反馈时，把反馈交给修改者（或规划者），改完再请人审批，并限制人工审批的轮数。
2. **统计成本**：使用真实 provider 时，按角色统计输入/输出 token（Anthropic 的响应里有 `usage` 字段），并打印每次运行的明细。改变 `max_subtasks`，成本会怎么变？
3. **用代码做检查**：把"每个条目都有引用"这项检查从 LLM 评估者里拿出来，改用普通代码，并且先运行它。
4. **选出最好的一轮**：达到轮数上限时，返回问题最少的那一版草稿，而不是最后一版。
5. **异步版本**：用 `asyncio` 和 SDK 的异步客户端重写 `dispatch`。哪些地方变了，哪些没变？
