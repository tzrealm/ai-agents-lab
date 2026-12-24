# 毕业项目指南

> **一句话总结**：毕业项目（Capstone）把整条学习路线的内容合到一起，做出一个真正有人能用的 Agent 产品。分 11 个里程碑来做：先写 PRD（产品需求文档）、设计架构，然后依次完成查询引擎、工具与技能、知识库、上下文与记忆、权限与会话、Hook 与命令、子 Agent 编排、评估，最后做 Web 界面并完成演示。在各阶段项目的基础上做，不要从零开始；范围要小；项目算不算完成，由评估集说了算。

## 背景与动机

学习路线的每个阶段都单独讲一个概念。而真实的 Agent 产品，往往是在**各部分衔接的地方**出问题：加了记忆，权限却失效了；子 Agent 让成本超出预算；工具在测试里能用，接上界面就不行了。毕业项目就是要让你主动去面对这些问题。

目标是做出一个能用的产品：有明确的用户，质量经过测量，还有能拿给别人看的演示，而不是列一长串功能。一个能稳定做好一件事的小 Agent，好过一个功能很多、却只在演示时成功过一次的 Agent（见[为什么 Agent Demo 一上线就不稳定](/zh/agents/why-demos-break)）。

## 如何使用本指南

- 代码放在 `projects/capstone-<name>/` 下（例如 `projects/capstone-repo-doctor/`），和其他项目一样从 `projects/_template` 复制。
- 按顺序完成各个里程碑，但每一个都先做**最简单的版本**：尽早让整个流程从头到尾跑通，再逐步完善。
- 有些里程碑可能不适合你的项目。确定用不上就跳过，并在 PRD 中写明原因。
- 每个里程碑都列出了**要做什么**、**完成标准**和**相关阅读**。

```mermaid
flowchart LR
    M1["1 PRD"] --> M2["2 架构"]
    M2 --> M3["3 查询引擎"]
    M3 --> M4["4 工具/技能"]
    M4 --> M5["5 知识库"]
    M5 --> M6["6 上下文/记忆"]
    M6 --> M7["7 权限"]
    M7 --> M8["8 Hook/命令"]
    M8 --> M9["9 子 Agent"]
    M9 --> M10["10 评估"]
    M10 --> M11["11 界面+演示"]
    M10 -.->|尽早开始| M3
```

图中的虚线很重要：查询引擎一跑通，就要写第一批评估用例，不要拖到最后。

## 里程碑

### 1. PRD：问题、用户、成功指标

写代码之前，先写一份一页的产品需求文档（Product Requirements Document，PRD）。

```markdown
# <Capstone name>

## Problem
Who has this problem, how often, and what do they do today?

## Users and scenarios
- Primary user:
- 3–5 concrete scenarios (input → expected outcome)

## Why an agent?
Why not a fixed workflow or a single LLM call? (see Workflows vs agents)

## Scope
- In scope:
- Out of scope (explicitly):

## Success metrics
- Task success rate on the eval set: target __%
- Cost per task: ≤ $__ ; latency: ≤ __ s (p50)
- Safety: zero unapproved side effects in the eval set

## Risks
Irreversible actions, sensitive data, prompt injection sources
```

（模板保留英文，方便直接复制到项目 README 中。）

**完成标准**：一起学习的同学读完后，能猜到你的演示会展示什么。**相关阅读**：[工作流与 Agent 的区别](/zh/agents/workflow-vs-agent)、[什么是 Agent](/zh/agents/what-is-an-agent)。

### 2. 系统架构

画出组件和信任边界，并对照下面的清单：

| 问题 | 你的回答 |
|---|---|
| 用哪些模型和 SDK？ | 见 [SDK 对比](/zh/agents/sdk-comparison) |
| 单 Agent 还是多 Agent？ | 见[单 Agent 与多 Agent](/zh/agents/single-vs-multi-agent) |
| 哪些步骤是固定工作流，哪些交给 Agent？ | 见[工作流模式](/zh/agents/workflow-patterns) |
| 状态放在哪里（会话、记忆、知识库）？ | |
| 哪些工具有副作用？由谁审批？ | |
| 不可信内容从哪里进入？ | 见[安全](/zh/agents/security) |
| 记录和追踪哪些内容？ | 见[追踪、成本与延迟](/zh/agents/observability) |
| 同步请求还是后台任务？ | 见[异步架构](/zh/agents/async-architecture) |

**完成标准**：有一张架构图和一份填好的清单。**相关阅读**：[Agent 的核心组成](/zh/agents/core-components)、[什么是 Harness](/zh/agents/what-is-a-harness)。

### 3. 查询引擎（核心循环）

也就是那个调用模型、执行工具、追加结果、判断何时停止的循环。要设好步数、token 和时间的预算，能处理格式错误的工具调用；如果有界面，还要支持流式输出。

**完成标准**：PRD 中的一个场景能在命令行里从头到尾跑通，测试时用假 LLM。**复用**：[`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop)、[`03-react-agent`](/zh/projects/03-react-agent)。**相关阅读**：[Agent 循环与 ReAct](/zh/agents/agent-loop-react)、[容错](/zh/agents/fault-tolerance)。

### 4. 工具与技能

设计少量命名清晰的工具，配上严格的 schema，错误信息要能告诉模型怎么改。把"某件事该怎么做"这类知识打包成按需加载的技能，不要全塞进系统提示词。可以考虑通过 MCP 对外提供工具，方便其他客户端复用。

**完成标准**：每个工具都有 schema、能让模型看懂怎么用的 docstring，以及一个单元测试。**复用**：[`05-mcp-server`](/zh/projects/05-mcp-server)。**相关阅读**：[工具调用](/zh/agents/tool-calling)、[写出模型好用的工具](/zh/agents/tool-design)、[MCP](/zh/agents/mcp)、[Skills](/zh/agents/skills)。

### 5. 知识库

如果 Agent 需要某个领域的知识，就加上检索：分块、嵌入（把文本转成向量）、混合检索，并在回答里注明来源。如果不需要，就在 PRD 中说明并跳过这个里程碑。

**完成标准**：对检索做了评估（正确的文本块有没有出现在前 k 个结果中？），并且 Agent 会注明引用了哪些检索内容。**复用**：[`04-rag-pipeline`](/zh/projects/04-rag-pipeline)。**相关阅读**：[RAG 基础](/zh/agents/rag-fundamentals)、[进阶检索](/zh/agents/advanced-retrieval)、[Agentic RAG 与记忆](/zh/agents/agentic-rag-memory)。

### 6. 上下文与记忆

决定每一轮的上下文里放什么、长会话怎么压缩，以及要不要跨会话保存内容、保存哪些。

**完成标准**：超过上下文窗口长度的会话仍能正常工作；如果有跨会话记忆，用户可以查看并删除它。**相关阅读**：[上下文、状态与记忆](/zh/agents/context-state-memory)、[上下文工程](/zh/agents/context-engineering)、[上下文压缩](/zh/agents/context-compaction)。

### 7. 权限与会话

把每个工具归为只读、可逆或不可逆三类。有风险的工具要加上审批或沙箱。把会话保存下来，让运行可以中断、恢复和回放。

**完成标准**：未经审批，不可逆操作不会发生；进程被杀掉后能恢复会话。**复用**：[`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent)。**相关阅读**：[权限、审批与沙箱](/zh/agents/permissions-sandboxing)、[会话日志、恢复与中断](/zh/agents/sessions-interrupts)、[人工介入](/zh/agents/human-in-the-loop)。

### 8. Hook 与命令

加入扩展点：**Hook** 在工具调用前后运行你的代码（检查规则、记日志、格式化）；**命令**（Command，斜杠命令或快捷方式）让用户快速完成常见操作。

**完成标准**：至少有一个 Hook 能强制执行某条规则，而这条规则只靠提示词是保证不了的。**相关阅读**：[深入 Claude Code](/zh/agents/inside-claude-code)、[深入 Codex CLI](/zh/agents/inside-codex-cli)、[开源 Harness 对比](/zh/agents/open-source-harnesses)。

### 9. 子 Agent 编排

只有对任务确实有帮助时才做：把互不依赖的子任务（搜索、审查、测试）交给子 Agent，它们的上下文各自独立，输出什么也要事先约定清楚。

**完成标准**：你能用评估结果证明，多 Agent 编排的版本在质量或延迟上比单 Agent 版本好，并且你测量过它的成本。**复用**：[`05-langgraph-basics`](/zh/projects/05-langgraph-basics)、[`06-research-assistant`](/zh/projects/06-research-assistant)。**相关阅读**：[子 Agent](/zh/agents/subagents)、[编排者-执行者与评估者-优化者](/zh/agents/orchestrator-evaluator)、[Agent 团队](/zh/agents/agent-teams)、[LangGraph](/zh/agents/langgraph)。

### 10. 评估

把 PRD 中的场景变成评估集：先准备 20–50 个贴近真实的用例。能用代码明确判断对错的，就用代码检查；不能的，就让 LLM 评审按评分标准打分。在 CI 中运行评估，每次修改提示词也要跑一遍。除了成功率，也要跟踪成本和延迟。

**完成标准**：你能给出 PRD 指标里的成功率、成本和延迟；一旦效果变差（回归），构建就会失败。**复用**：[`08-agent-evals`](/zh/projects/08-agent-evals)。**相关阅读**：[评估 Agent](/zh/agents/evaluating-agents)、[评估驱动开发](/zh/agents/eval-driven-development)。

### 11. Web 界面、部署与演示

做一个简单的 Web 界面：实时显示 Agent 的每一步，并在需要时请用户审批。然后部署到别人能试用的地方，密钥放在环境变量里，开启追踪。最后做一个 5 分钟的演示：讲清问题，现场跑一次，展示一个失败案例和你的处理办法，再给出评估数据。

**完成标准**：团队之外的人能在没有你帮助的情况下完成一个任务。**相关阅读**：[追踪、成本与延迟](/zh/agents/observability)、[异步架构](/zh/agents/async-architecture)。

## 项目选题

| 选题 | 难度 | 核心里程碑 | 说明 |
|---|---|---|---|
| 面向某个开源项目的**文档问答 Agent** | ★☆☆ | 3、4、5、10 | 很容易判断是否成功（答案 + 引用）；适合作为第一个毕业项目 |
| 生成带引用简报的**个人研究助手** | ★★☆ | 3、4、6、9、10 | 在 `06-research-assistant` 基础上扩展；见[深度研究 Agent](/zh/agents/deep-research) |
| **仓库医生**：诊断并修复仓库中失败的测试 | ★★☆ | 3、4、7、8、10 | 跑一遍测试就能验证结果；需要沙箱 |
| 面向 CSV/SQL 数据集的**数据分析 Agent** | ★★☆ | 3、4、7、10 | 只读 SQL 加 Python 沙箱；用标准答案核对结果 |
| 基于模拟工单系统的**客服分诊 Agent** | ★★★ | 全部，尤其是 7、9 | 有副作用、需要审批、要记住客户历史 |
| 只做一类具体任务的**语音或浏览器助手** | ★★★ | 3、4、7、10、11 | 难点是延迟和安全；见[多模态与实时 Agent](/zh/agents/multimodal-realtime) |

选一个能**自动**判断 Agent 是否成功的题目。只要做到这一点，里程碑 10 和 11 就会轻松很多。

## 评分标准

可用于自评或互评。每项打 0–3 分。

| 维度 | 0 分 | 3 分 |
|---|---|---|
| **问题与 PRD** | 问题含糊，没有指标 | 用户、场景具体，目标可量化 |
| **架构是否合适** | 默认处处都用 Agent | 只在需要的地方用 Agent；信任边界明确 |
| **核心循环与工具** | 不稳定；遇到错误的工具调用就崩溃 | 有预算、工具约定清晰、出错时能妥善处理 |
| **上下文、记忆、知识** | 上下文一直增长直到出错 | 上下文经过认真设计；检索和记忆的效果都测量过 |
| **安全与权限** | 任何工具都能做任何事 | 最小权限，不可逆操作需审批，考虑了提示词注入 |
| **评估** | 手动跑过几次 | CI 中的自动化评估集，涵盖成功率、成本和延迟 |
| **可观测性** | 只有 `print` | 每次运行都有追踪记录；失败可以回放 |
| **产品与演示** | 只能在作者电脑上运行 | 已部署、他人可用，坦诚说明局限 |
| **代码质量** | 没有测试，难以阅读 | 不需要 API 密钥就能通过测试；代码易读；README 完整 |

满分 27 分，达到 18 分就是一个很不错的毕业项目。**评估**和**安全**两项最重要：只要其中一项是 0 分，不管其他项多高，这个项目都还不能上生产。

## 复用各阶段项目

| 阶段项目 | 用途 |
|---|---|
| [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) | 查询引擎和工具 schema 的起点 |
| [`03-react-agent`](/zh/projects/03-react-agent) | 循环结构、停止条件、测试用的假 LLM |
| [`04-rag-pipeline`](/zh/projects/04-rag-pipeline) | 知识库和检索评估 |
| [`05-mcp-server`](/zh/projects/05-mcp-server) | 通过 MCP 对外提供你的工具 |
| [`05-langgraph-basics`](/zh/projects/05-langgraph-basics) | 如果选择用图框架做编排 |
| [`06-research-assistant`](/zh/projects/06-research-assistant) | 编排者-执行者模式与评估者模式 |
| [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent) | 权限、会话、恢复、中断 |
| [`08-agent-evals`](/zh/projects/08-agent-evals) | 评估框架、LLM 评审、回归检查 |

需要用到其他项目的代码时，直接复制过来，不要跨项目 import。按照仓库约定，每个项目都要保持独立。

## 常见误区

::: warning "11 个里程碑都要做到最深"
里程碑是检查清单，不是必须完成的指标。认真做好五个，并说明为什么跳过其余几个，比十一个都只做个表面要好。
:::

::: warning "评估放到最后做"
如果评估最后才做，你根本不知道里程碑 4–9 有没有用。循环一跑通就写第一批用例，之后每完成一个里程碑，就给评估集加一些用例。
:::

::: warning "用多 Agent 会让项目显得更厉害"
评审的人看重的是实际测出来的可靠性，而不是 Agent 的数量。只有评估结果显示，子 Agent 带来的效果值得多花的成本，才加入它们。
:::

## 讨论问题

- 你的选题能靠什么自动判断是否成功？如果没有这样的信号，你打算怎么评估？
- 你的哪些工具执行后无法撤销？每一个的审批流程是什么？
- 如果时间只剩一半，你会先砍掉什么？
- 演示之后，你觉得真实用户最先会遇到什么问题？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Zero2Agent，[Agent Basic and Learning Map](https://onefly.top/zero2Agent/learn-agent-basic/index.html)
- 本站：[学习路线](/zh/roadmap)、[按阶段浏览文章](/zh/agents/)
