# 会话日志、恢复与中断

> **一句话总结**：把会话当作一份**只追加的事件日志（append-only event log）**，把内存中的对话当作可以从日志重建的缓存。这一个决定就能带来崩溃后的恢复（resume）、为尝试另一种方案而做的分叉（fork）、用于调试和评估的回放（replay），以及一条审计轨迹。难点都在边缘情况：一个已经开始却没记下结果的工具调用、一个在任务中途输入纠正的用户、一个恰好落在两次工具调用之间的取消，以及仍在后台运行的工作。

## 背景与动机

一个长的编程任务可能要调用模型几百次。进程会被杀掉，笔记本会休眠，网络会断，用户会改主意。如果 Agent 的状态只存在于一个 Python 列表里，上面任何一种情况都会让工作丢失。如果状态存在于磁盘上的日志里，就能接着做下去。

生产级 Harness（运行时框架）在文档中写明的正是这种设计。Claude Code：“每条消息、每次工具使用及其结果都会写入 `~/.claude/projects/` 下的纯文本 JSONL 文件，这使得回退、恢复和分叉会话成为可能”（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。Pi：“持久化的会话是 JSONL 文件。每个树节点都有一个 ID，并指向它的父节点”（[How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md)）。Codex 保存“会话 rollout 文件”，供 `codex resume` 和 `codex fork` 读取（[CLI reference](https://developers.openai.com/codex/cli/reference)）。DeepSeek Harness 的 `core/session` 负责“只追加日志”（[architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md)）。

## 核心概念

### 日志是唯一的事实来源

```mermaid
flowchart LR
    L[Agent 循环] -->|追加| G[("session.jsonl")]
    G -->|回放| R[rebuild_messages]
    R --> Q["下一次请求<br/>的消息"]
    G --> F["分叉<br/>（复制前缀）"]
    G --> D["调试 / 评估<br/>回放"]
    G --> A[审计]
```

让这套机制成立的规则是通用的设计技巧，而不是某个产品在文档中公开的内部实现：

| 规则 | 原因 |
|---|---|
| 只追加，从不改写 | 崩溃最多丢掉最后一行，绝不会破坏历史 |
| 先记录，再据此行动 | 模型的工具请求在工具运行前就已记录，所以工具执行中途的崩溃可以被发现 |
| 记录决定，而不只是数据 | 压缩、权限决定、插话都是事件，所以回放能重现完全一致的上下文 |
| 只有一个重建函数 | 恢复、分叉和回放都调用它，因此它们不会互相偏离 |
| 容忍被截断的最后一行 | 如果最后一行不是合法 JSON，就丢掉它，保留其余部分 |

我们项目中的事件类型：

| 事件 | 是否作为模型输入？ | 用途 |
|---|---|---|
| `session_start` | — | 任务和系统提示词 |
| `user_message`、`interjection` | 是 | 用户说的话，包括任务中途说的 |
| `assistant_message` | 是 | 模型输出，包括 `tool_use` 块 |
| `tool_results` | 是 | 一轮中的所有结果，放在一条消息里 |
| `compaction` | 是（回放时） | 摘要和截断点 |
| `permission`、`run_end` | 否 | 审计轨迹和运行状态 |

### 恢复与分叉

**恢复**会重新打开同一个会话并继续追加。**分叉**会把历史复制到一个新会话中，原会话保持不变。各产品的文档里也是同样的划分：Claude Code 的 `--continue`/`--resume` 会“在同一个会话 ID 下”重新打开，而 `--fork-session` 或 `/branch` 会“把历史复制到一个新的会话 ID”；Codex 有 `codex resume` 和 `codex fork`；Pi 有 `/fork` 和 `/clone`，还有 `/tree`，后者在单个会话文件内移动，因为“Pi 把条目存成一棵树，所以回到更早的某个点不会抹掉你离开的那个分支”。

树形日志是更一般的形式：每个条目指向它的父条目，“活动分支”就是要发给模型的内容，而一次分叉只是一个新的叶子。Pi 还指出，压缩“不会删除原始的会话条目”；摘要只在之后的请求中替换较早的消息。

### 部分完成的状态：悬空的工具调用

这是最重要的边缘情况。模型请求了一个工具，harness 记录了这个请求，然后进程挂了。文件写进去了吗？部署执行了吗？你不知道。

有两条规则来处理它：

1. 恢复时，每个没有已记录结果的 `tool_use` 都会得到一个合成的错误结果，比如 “Interrupted … its effect is unknown; re-check the state before retrying.” 这样对话重新变得合法（API 要求每个 `tool_use` 都有对应的 `tool_result`），同时模型被告知要先核实，而不是盲目重复。
2. 优先使用幂等工具，这样重复执行也无害。见[容错](/zh/agents/fault-tolerance)。

Claude Code 为 `claude -p` 在收到 SIGTERM 后的行为记录了一个相关的选择：它“在会话中把该命令记录为已被终止”，恢复时“保持被中断的那一轮原样，由你的下一条提示推动对话”，除非设置了 `CLAUDE_CODE_RESUME_INTERRUPTED_TURN=1`（[headless](https://code.claude.com/docs/en/headless)）。

### 插话：用户在任务中途发言

Agent 工作时，用户一定会打字。harness 必须决定这些文本何时送达模型。Claude Code 的文档给出了两个选项：按 `Esc` “立即停止 Claude。正在运行的工具调用会被取消”，或者输入一条纠正，它会被放进队列，并且“在这些调用结束后、在同一轮之内”被读取（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。Pi 区分了**引导（steering）**消息和**后续（follow-up）**消息：前者“在当前助手轮次之后进入”，后者“在 Agent 完成其待处理工作之后进入”。

通用的做法是：把用户输入放进一个队列；在安全点（下一次模型调用之前）取出，追加在待处理的工具结果之后（在一条 user 消息里，工具结果必须排在前面），并把它记录为一个事件，让回放也包含它。

### 取消

```mermaid
sequenceDiagram
    participant U as 用户
    participant H as Harness
    participant T as 工具
    H->>T: 运行工具 1
    U->>H: 取消
    T-->>H: 结果 1
    H->>H: 工具 2 得到取消结果
    H->>H: 记录 tool_results
    H->>H: 记录 run_end（已取消）
```

在安全点取消，并给每个未关闭的 `tool_use` 配上一个结果（真实结果或“Cancelled by the user”），让日志始终可以恢复。一次留下半截轮次的取消，不过是多绕了几步的崩溃。

### 后台任务

有些工作的生命周期比一轮更长：开发服务器、监听式构建、耗时很长的测试套件、子 Agent。Claude Code 的 Bash 工具可以设置 `run_in_background: true`，用 `/tasks` 管理；在 `claude -p` 中，运行会等待后台工作，并且默认在“连续空闲等待 10 分钟后”停止它（[Tools reference](https://code.claude.com/docs/en/tools-reference)、[headless](https://code.claude.com/docs/en/headless)）。各处的设计问题都一样：输出去哪里（一个 Agent 之后能读取的文件），完成情况如何报告回会话（作为一个事件），以及会话结束时由谁来终止它。运行时间更长的架构见[异步与事件驱动的 Agent](/zh/agents/async-architecture)。

### 为调试和评估而回放

完整的日志让你可以：

- **重新渲染**一次运行，准确看到模型在第 37 步时看到了什么，包括压缩在内。
- **重新驱动**一次运行：用一个返回已记录助手消息的假模型，在不调用 API 的情况下测试 harness 的改动。
- 从第 N 步**分支**，换一个提示词或模型来比较结果，这正是轨迹级[评估](/zh/agents/evaluating-agents)的核心。

## 代码示例

来自 [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent)。日志每行追加一个 JSON 对象，并容忍被截断的最后一行：

<<< @/../projects/07-mini-coding-agent/session.py#log

从事件重建对话，包括回放压缩和修复悬空的工具调用：

<<< @/../projects/07-mini-coding-agent/session.py#rebuild

这样一来，恢复只需要几行：重建，让日志与修复结果保持一致，然后重新进入循环：

<<< @/../projects/07-mini-coding-agent/agent.py#resume

demo 在三次调用的预算用完后停止，然后一个*新的* `Agent` 对象从文件恢复并完成修复。

## 常见误区

::: warning "保存消息列表就等于会话日志"
快照会丢失事件的顺序、权限决定，以及两次快照之间发生的一切。只追加日志可以生成任意快照；快照却生成不了日志。
:::

::: warning "恢复就是重试最后一步"
重试一个非幂等的工具（发邮件、部署、迁移）可能会让它执行两次。把被中断的调用标记为未知，让模型先检查状态。
:::

::: warning "压缩会删除历史"
不应该如此。压缩的是你*发送*的内容，而不是你*存储*的内容。保留原始事件，并把压缩记录为一个事件，这样回放既能重现完整历史，也能重现压缩后的上下文。
:::

## 讨论问题

- 你的 Agent 中哪些工具不是幂等的？恢复时应该如何处理每一个？
- 如果在一个要跑十分钟的测试套件运行期间收到插话，harness 应该取消测试、等待，还是提前送达消息？你会记录什么？
- 要在单个文件中支持 Pi 式的树形分支，我们的日志格式需要增加什么？

## 参考资料

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)（会话、中断与引导）
- Anthropic, [Run Claude Code programmatically](https://code.claude.com/docs/en/headless)（SIGTERM、恢复、退出时的后台任务）
- Anthropic, [Tools reference](https://code.claude.com/docs/en/tools-reference)（后台命令）
- OpenAI, [Codex CLI reference](https://developers.openai.com/codex/cli/reference) 和 [Non-interactive mode](https://developers.openai.com/codex/noninteractive)
- Pi, [How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md) 和 [Sessions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/sessions.md)
- DeepSeek Harness, [Architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md)
