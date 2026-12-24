# 什么是 Harness

> **一句话总结**：Harness（运行时框架）是包在模型外面的运行环境：它运行循环、执行工具、决定哪些内容进入上下文、控制权限、记录会话、加载扩展，并提供一个或多个用户界面。模型选择下一步做什么；Harness 决定这一步能动哪些东西，以及模型接下来能看到什么。编程 Agent 是目前最成功的一类 Agent，很大程度上是因为它们的 Harness 能通过编译器、测试、linter 和 `git diff`，给模型快速、客观的反馈。

## 背景与动机

在 [Agent 的核心组成](/zh/agents/core-components) 中，控制循环只占表格里的一行。但在 Claude Code 或 Codex CLI 这样的产品里，大部分代码都在实现这一行。调用模型只要一行代码，它周围的一切（工具执行、权限确认、上下文限制、崩溃恢复、终端 UI、IDE 插件、CI 模式）都是 Harness。

Claude Code 自己的文档就是这样使用这个词的：“Claude Code 是包在模型外面的一层，负责提供工具，并管理模型看到的上下文。agentic harness 这个术语指的就是这一层。”（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）

即使你不打算做编程 Agent，也值得研究 Harness。同样的问题（这个工具可以做什么、上下文满了怎么办、崩溃后如何恢复、人怎么打断），每个上线运行的 Agent 都会遇到。编程 Agent 只是最早碰到这些问题，也受影响最大。

## 核心概念

### Harness 的组成部分

```mermaid
flowchart TB
    UI["UI 界面<br/>CLI / IDE / web / CI"] --> L[Agent 循环]
    L --> M[模型 API]
    M --> L
    L --> P[权限检查]
    P --> T[工具运行时]
    T --> S["沙箱<br/>（操作系统强制执行）"]
    S --> E["文件、shell、<br/>网络"]
    T --> L
    L <--> C[上下文管理器]
    L --> G[(会话日志)]
    X["扩展<br/>hooks / skills / MCP"] -.-> L
    X -.-> T
```

| 组成部分 | 职责 | 典型的设计问题 |
|---|---|---|
| **Agent 循环（Agent loop）** | 调用模型、运行模型请求的工具、把结果传回模型、停止 | 停止条件是什么？步数、时间、成本预算？是否并行调用工具？ |
| **工具运行时（Tool runtime）** | 实现并执行工具（读取、编辑、shell、搜索、网页） | 怎么应用编辑？超时怎么设？返回多少输出？ |
| **上下文管理器（Context manager）** | 决定模型每一轮看到什么 | 系统提示词、项目指令文件、上下文压缩、按需加载 |
| **权限检查（Permission gate）** | 决定*这一次*调用能否执行 | allow / ask / deny 规则、模式、谁来审批 |
| **沙箱（Sandbox）** | 强制执行限制，模型无法改变 | 用进程、容器还是虚拟机？能否访问外网？ |
| **会话日志（Session log）** | 记录发生的一切 | 恢复、分叉、回放、审计 |
| **扩展（Extensions）** | 让用户不用 fork Harness 就能添加功能 | Hooks、插件、Skills、MCP 服务器、子 Agent |
| **UI 界面（UI surfaces）** | 让同一个循环能在不同地方使用 | 终端、IDE、桌面、web、无头（headless）/CI、SDK |

本阶段后续的每篇文章会拆解其中一两行：[权限与沙箱](/zh/agents/permissions-sandboxing)、[会话与中断](/zh/agents/sessions-interrupts)，以及两个产品案例：[Claude Code](/zh/agents/inside-claude-code) 和 [Codex CLI](/zh/agents/inside-codex-cli)。

### 一个运行时，多个界面

两款主流产品的文档都写明，它们的多个前端共用同一个引擎。Claude Code 说“每个界面都连接到同一个 Claude Code 引擎，所以你仓库里的 CLAUDE.md 文件、设置和 MCP 服务器在所有界面里都能用”（[Overview](https://code.claude.com/docs/en/overview)）。它的无头模式（`claude -p`）和 Claude Agent SDK 把同一个循环开放给脚本使用。Codex CLI 也类似，提供了用于非交互场景的 `codex exec` 和一个本地 app server；它的 Python SDK “通过 JSON-RPC 控制本地的 Codex app-server”（[Codex SDK](https://developers.openai.com/codex/sdk)）。

这对设计的启发是：把循环、工具、权限和会话格式放进一个核心，这个核心完全不管界面怎么显示。这样，每个界面都只是一个很薄的客户端，只负责发送用户输入和显示事件。

### 为什么编程 Agent 效果这么好

[错误累积](/zh/agents/why-demos-break)说明了一点：Agent 如果不能发现并修正自己的错误，长任务就会失败。软件工程恰好特别容易提供这种反馈：

| 反馈来源 | 告诉 Agent 什么 | 速度 |
|---|---|---|
| 类型检查器 / 编译器 | 代码结构有错，并指出文件和行号 | 秒级 |
| 单元测试 | 行为不对，通常还会给出期望值 | 秒级到分钟级 |
| Linter 和格式化工具 | 代码风格问题和某几类 bug | 秒级 |
| `git diff` / `git status` | 具体改了什么 | 即时 |
| 版本控制本身 | 任何改动都可以撤销 | 即时 |

Claude Code 把它的循环描述为三个相互交织的阶段：收集上下文、采取行动、验证结果（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。在代码仓库里，第三个阶段成本低，结果也客观。大多数其他领域（写作、研究、客服）没有“跑一下测试”这一步，这也是它们需要评估和人工审核（阶段 8）的原因之一。这只是一般性的观察，不是哪家厂商的说法。

### Harness、框架与 SDK 的区别

这几个词的含义有重叠，本 wiki 这样区分：

| 术语 | 你能得到什么 | 你还要自己写什么 | 例子 |
|---|---|---|---|
| **模型 SDK（Model SDK）**（客户端库） | 带类型的 API 调用、流式输出、重试 | 整个循环、工具、权限 | Anthropic 和 OpenAI 的 Python SDK |
| **Agent 框架（Agent framework）** | 各种组件：图、状态、工具抽象、记忆 | 工具、策略、UI；运行时要自己组装 | LangGraph（[阶段 5](/zh/agents/langgraph)） |
| **Harness** | 一个完整的运行时，设计上已替你做好取舍，自带工具、权限、会话、UI | 配置、指令、扩展 | Claude Code、Codex CLI、opencode、Pi |
| **基于 Harness 的 Agent SDK** | 以库的形式提供 Harness 的循环和工具 | 外层的应用 | Claude Agent SDK、Codex SDK |

Anthropic 自己也是这样区分的：Agent SDK 是“一个运行 Claude Code 二进制文件的库”，内置工具、权限、会话和 Hooks；而用 Client SDK 时，“你需要自己编写工具循环”（[Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)）。另见 [SDK 对比](/zh/agents/sdk-comparison)。

## 代码示例

一个迷你版的 Harness。调用模型只有一行，其余都是 Harness。

```python
def run(task, llm, tools, gate, log, max_steps=20):
    messages = [{"role": "user", "content": task}]
    log.append("user_message", text=task)
    for _ in range(max_steps):                      # loop + budget
        messages = maybe_compact(messages, log)     # context manager
        turn = llm.complete(SYSTEM, TOOL_SCHEMAS, messages)
        log.append("assistant_message", content=turn.content)
        messages.append({"role": "assistant", "content": turn.content})
        calls = [b for b in turn.content if b["type"] == "tool_use"]
        if not calls:
            return turn                             # model says it's done
        results = []
        for call in calls:
            decision = gate.check(call)             # permission gate
            output, is_error = (tools.run(call) if decision.allowed   # tool runtime
                                else (f"Denied: {decision.reason}", True))
            results.append({"type": "tool_result", "tool_use_id": call["id"],
                            "content": output, "is_error": is_error})
        log.append("tool_results", content=results) # session log
        messages.append({"role": "user", "content": results})
    return "Stopped: step budget exhausted"
```

项目 [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent) 完整实现了这里的每一行，包括真正的访问范围限制、allow/ask/deny 权限检查、支持恢复的 JSONL 日志，以及上下文压缩。

## 常见误区

::: warning "Harness 只是一个 while 循环"
循环只有十行。生产级 Harness 复杂在各种边缘情况：模型出错时，权限规则要依然有效；权限规则出错时，沙箱要依然有效；崩溃后，会话还在；任务很长时，上下文还够用；扩展点也不能绕过上面任何一项。
:::

::: warning "提示词里的指令就是安全边界"
Claude Code 的文档明确指出，CLAUDE.md 文件是“上下文，而不是强制执行的配置”，并且“权限规则由 Claude Code 执行，而不是由模型执行”（[Memory](https://code.claude.com/docs/en/memory)、[Permissions](https://code.claude.com/docs/en/permissions)）。凡是必须保证的限制，都应该写进 Harness 代码或交给操作系统，而不是写在给模型看的文本里。
:::

::: warning "模型越好，Harness 就越不重要"
更好的模型能在 Harness 里做出更好的决定。但如果网页里被注入了恶意提示词，要求执行 `rm -rf`，它拦不住；会话崩溃了，它恢复不了；2 MB 的日志，它也塞不进上下文窗口。
:::

## 讨论问题

- 选一个你在用的 Agent。表格里列出的 Harness 八个组成部分中，哪一个最薄弱？你怎么发现它薄弱？
- 对于研究型 Agent 或客服 Agent，什么能起到“跑一下测试”的作用？
- 如果要用一套代码库同时支持 CLI、IDE 和 web，核心和界面的分界线该划在哪里？

## 参考资料

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- Anthropic, [Claude Code overview](https://code.claude.com/docs/en/overview)
- Anthropic, [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)
- OpenAI, [Codex CLI repository](https://github.com/openai/codex) 和 [Codex SDK](https://developers.openai.com/codex/sdk)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Zero2Agent，[Agent 基础课程](https://onefly.top/zero2Agent/learn-agent-basic/index.html)（中文）
