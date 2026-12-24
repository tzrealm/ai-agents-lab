# 子 Agent 与上下文隔离

> **一句话总结**：**子 Agent**（Subagent）是主 Agent 为某个子任务启动的 Agent，有**全新的上下文窗口**、自己的提示词，通常还有**受限的工具集**。读文件、搜索、执行命令这类会产生大量杂乱输出的工作，都由它来做，最后只返回**精简后的结果**。这样主上下文能保持干净、专注。代价是要多花 token，而且你没告诉子 Agent 的事，它一概不知道。

## 背景与动机

Agent 的上下文窗口很快就会被填满。一次代码库搜索可能返回几千行；一次网页搜索会返回整页内容；一次失败的构建会吐出长长的日志。这些内容全都留在历史里，之后每一轮都会分散模型的注意力。[上下文压缩（Context Compaction）](./context-compaction)是一种解法：事后把历史总结一下。**子 Agent** 是另一种：从一开始就不让无关内容进来。

这个思路和调用函数一样：调用者传入参数，函数使用自己的局部变量，只有返回值会传回来。子 Agent 一路上读过的所有内容，在它结束时都会被丢弃。

这种模式是随着编程 Agent 流行起来的。按 Claude Code 文档的说法，子 Agent 是专门的助手：每个都在自己的上下文窗口中运行，有自定义的系统提示词、可用工具和权限规则，最后把摘要返回给主对话（[文档](https://code.claude.com/docs/en/sub-agents)）。

## 核心概念

### 分派任务的约定

```mermaid
sequenceDiagram
    participant M as 主 Agent
    participant S as 子 Agent
    participant T as 工具
    M->>S: 任务描述
    Note over S: 全新上下文
    S->>T: 搜索 / 读取 / 运行
    T-->>S: 原始输出（很大）
    S->>T: 更多调用
    T-->>S: 更多输出
    S-->>M: 精简结果
    Note over M: 只有结果<br/>进入主上下文
```

| 部分 | 主 Agent 的职责 | 子 Agent 的职责 |
|---|---|---|
| **输入** | 写出完整的任务描述：目标、约束、"完成"的标准、返回格式 | 只依据这份描述工作 |
| **工具** | 选出能完成任务的最小工具集 | 只使用分给它的工具 |
| **输出** | 规定结果的格式（带引用的要点、一个结论、文件路径） | 按这个格式返回，并保持精简 |
| **失败** | 决定如何处理"没能完成" | 如实报告，不要乱猜 |

### 全新上下文：好处与隐患

子 Agent 启动时**完全没有**主对话的内容。在 Claude Code 中，每次调用子 Agent 都会创建一个带全新上下文的新实例；除非主 Agent 明确分叉（fork）当前对话，否则它看不到主 Agent 的历史（[文档](https://code.claude.com/docs/en/sub-agents)）。

用子 Agent 图的就是这一点，但它最常出错也是因为这一点。子 Agent 需要的一切都必须写在任务描述里。对比一下：

```text
Bad:  "Look into the auth bug."
Good: "Find where session tokens are validated in src/auth/. The bug: users are
       logged out after exactly 60 minutes even with 'remember me' checked.
       Don't modify files. Return: the file paths and line numbers involved,
       and your best hypothesis in under 10 lines."
```

Cognition 的 [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents) 从上下文的角度指出了这个风险：子 Agent 只看到自己的子任务，就会误解任务。所以子 Agent 最适合**定义清楚的问题**和**以读为主的工作**，修改操作应该留给了解全局的那个 Agent。

### 给每个子 Agent 限定工具

每个子 Agent 都有自己的工具列表，所以你可以按任务只给最小权限：

| 子 Agent 角色 | 工具 | 原因 |
|---|---|---|
| 代码库探索者 | 读取、搜索 | 改不了任何东西 |
| 测试执行者 | shell（受限）、读取 | 运行测试，报告失败 |
| 评审者 | 读取、diff | 不受之前思路影响，没有编辑权限 |
| 网页研究员 | 网页搜索、抓取 | 把不可信的网页内容与主上下文隔离 |

最后一行对[安全](./security)很重要：子 Agent 读取不可信的网页，只返回简短摘要，这样进入主 Agent 的注入文本就会少很多。不过摘要本身仍可能夹带注入的指令，所以光靠这一点还不够安全。

### Claude Code 是怎么做的

Claude Code 的[子 Agent 文档](https://code.claude.com/docs/en/sub-agents)是一个很好的具体参考：

- **定义方式**：一个带 YAML frontmatter 的 Markdown 文件，正文就是系统提示词。`name` 和 `description` 是必填项。项目级文件放在 `.claude/agents/`，用户级放在 `~/.claude/agents/`。
- **限定范围的字段**：`tools`（白名单）或 `disallowedTools`（黑名单）、`model`（比如日常工作用更便宜的模型）、`permissionMode`、`mcpServers`、`skills`、`maxTurns`，以及 `isolation: worktree`，用于在独立的 git worktree 中运行。
- **内置子 Agent**：*Explore*（只读的代码库搜索）、*Plan*（计划模式下的只读调研）和 *general-purpose*（全部工具）。
- **分派方式**：根据每个子 Agent 的 `description` 自动分派，或者由你按名字指定。
- **执行方式**：子 Agent 可以在前台运行（阻塞），也可以在后台运行（并发）。

```markdown
---
name: code-reviewer
description: Reviews code for quality and best practices. Use proactively after code changes.
tools: Read, Glob, Grep
model: sonnet
---

You are a code reviewer. Analyze the code and provide specific,
actionable feedback on quality, security, and best practices.
```

文档也说明了什么时候**不该**用子 Agent：需要频繁来回沟通、反复修改，或者多个阶段之间要共享大量上下文时，优先留在主对话里。

### 成本权衡

| 你得到的 | 你付出的 |
|---|---|
| 主上下文保持精简 → 长任务中注意力更集中 | 每个子 Agent 都要重新读取自己的系统提示词、工具定义和文件 |
| 并行的子 Agent 缩短实际耗时 | 总 token 上升（数据见[单 Agent 与多 Agent](./single-vs-multi-agent)） |
| 日常子任务可以用更便宜的模型 | 较弱的模型写的摘要可能较差，而主 Agent 看不到它漏掉了什么 |
| 每个任务都能做到最小权限 | 要维护更多配置 |

经验法则：如果子任务的**原始输出远多于有用的结果**，就交给子 Agent，比如在整个仓库里搜索、阅读长文档、跑测试套件。如果结果和工作过程本身差不多长，就不要交出去。

## 代码示例

项目中的研究执行者用一个函数展示了完整的约定：全新的消息列表（隔离）、一个限定范围的工具、搜索预算，输出只有一段精简的笔记。

<<< @/../projects/06-research-assistant/worker.py#loop

子 Agent 知道的全部信息都来自任务描述，所以目标、格式和边界都要写清楚：

<<< @/../projects/06-research-assistant/prompts.py#worker_prompt

项目的测试直接检查了隔离是否生效：每个执行者的第一条消息只包含它自己的子任务，原始的 `tool_result` 也不会传给撰写者。

## 常见误区

::: warning "子 Agent 记得我们之前聊过的内容"
它是从零开始的。如果它需要你之前做出的某个决定，就把这个决定写进任务描述。
:::

::: warning "子 Agent 能省 token"
它省的是**主上下文**的 token。总 token 通常会上升，因为每个子 Agent 都有自己的启动开销，也要自己去读资料。
:::

::: warning "把所有事都交给子 Agent，让主 Agent 保持干净"
每分派一次，就多一次交接，也就会多丢一些信息。前后联系紧密、需要反复修改的工作，放在同一个上下文里做更好。
:::

::: warning "摘要总是准确的"
主 Agent 会相信返回的内容。要让子 Agent 给出证据（路径、行号、引用），结果才能核对。
:::

## 讨论问题

- 你的 Agent 经常看到的最大的原始工具输出是什么？在那里用子 Agent 划算吗？
- 为一个"找出根本原因"的子 Agent 写一份任务描述。里面必须写什么，子 Agent 才不会误解任务？
- 你系统里的哪些子 Agent 角色应该是只读的？怎样用代码强制做到，而不只是写在提示词里？
- 子 Agent 的摘要漏掉了重要内容却没说，你怎样才能发现？

## 参考资料

- Claude Code 文档，[Create custom subagents](https://code.claude.com/docs/en/sub-agents)
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Walden Yan（Cognition），[Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents)
- 动手实践：[`06-research-assistant`](/zh/projects/06-research-assistant)
