# 会话日志、恢复与中断

> **一句话总结**：把会话当作一份**只追加的事件日志（append-only event log）**，内存中的对话只是缓存，随时可以从日志重建。只要做了这个决定，就能在崩溃后恢复（resume），能分叉（fork）出去尝试另一种方案，能回放（replay）会话来调试和评估，还能留下审计记录。难点都在边缘情况：工具调用已经开始，却没记下结果；用户在任务中途输入纠正；取消正好发生在两次工具调用之间；还有工作仍在后台运行。

## 背景与动机

一个长的编程任务可能要调用模型几百次。进程会被杀掉，笔记本会休眠，网络会断，用户会改主意。如果 Agent 的状态只放在一个 Python 列表里，遇到上面任何一种情况，之前的工作就全丢了。如果状态写在磁盘上的日志里，就能接着做下去。

生产级 Harness（运行时框架）的文档里写的正是这种设计。Claude Code：“每条消息、每次工具使用及其结果都会写入 `~/.claude/projects/` 下的纯文本 JSONL 文件，因此可以回退、恢复和分叉会话”（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。Pi：“会话以 JSONL 文件保存。每个树节点都有一个 ID，并指向它的父节点”（[How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md)）。Codex 保存“会话 rollout 文件”，供 `codex resume` 和 `codex fork` 读取（[CLI reference](https://developers.openai.com/codex/cli/reference)）。DeepSeek Harness 的 `core/session` 负责维护“只追加的日志”（[architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md)）。

## 核心概念

### 一切以日志为准

```mermaid
flowchart LR
    L[Agent 循环] -->|追加| G[("session.jsonl")]
    G -->|回放| R[rebuild_messages]
    R --> Q["下一次请求<br/>的消息"]
    G --> F["分叉<br/>（复制前缀）"]
    G --> D["调试 / 评估<br/>回放"]
    G --> A[审计]
```

这套机制要靠下面几条规则。它们是通用的设计方法，不是某个产品在文档里公开的内部实现：

| 规则 | 原因 |
|---|---|
| 只追加，不改写 | 崩溃最多丢掉最后一行，不会损坏历史记录 |
| 先记录，再执行 | 工具运行前就已记下模型的请求，所以工具执行到一半崩溃也能发现 |
| 不只记录数据，也记录决定 | 压缩、权限决定、插话都是事件，所以回放能还原出完全一样的上下文 |
| 只有一个重建函数 | 恢复、分叉和回放都调用它，所以结果不会各不相同 |
| 允许最后一行不完整 | 如果最后一行不是合法 JSON，就丢掉它，其余照常保留 |

我们项目中的事件类型：

| 事件 | 会作为模型输入吗？ | 用途 |
|---|---|---|
| `session_start` | — | 任务和系统提示词 |
| `user_message`、`interjection` | 是 | 用户说的话，包括任务中途说的 |
| `assistant_message` | 是 | 模型输出，包括 `tool_use` 块 |
| `tool_results` | 是 | 一轮中的所有结果，放在一条消息里 |
| `compaction` | 是（回放时） | 摘要和压缩到哪里为止 |
| `permission`、`run_end` | 否 | 审计记录和运行状态 |

### 恢复与分叉

**恢复**是重新打开同一个会话，继续往后追加。**分叉**是把历史复制到一个新会话，原会话不变。各产品的文档也是这样区分的：Claude Code 的 `--continue`/`--resume` 会“在同一个会话 ID 下”重新打开，而 `--fork-session` 或 `/branch` 会“把历史复制到一个新的会话 ID”；Codex 有 `codex resume` 和 `codex fork`；Pi 有 `/fork` 和 `/clone`，还有 `/tree`，它可以在同一个会话文件里切换位置，因为“Pi 把条目存成一棵树，所以回到更早的位置，不会抹掉你离开的那个分支”。

树形日志更通用：每个条目指向它的父条目，发给模型的是“当前分支”，分叉只是多了一个新的叶子节点。Pi 还说明，压缩“不会删除原始的会话条目”；只是在之后的请求里，用摘要代替较早的消息。

### 只完成一半：没有结果的工具调用

这种调用也叫悬空的工具调用（dangling tool call），是最重要的边缘情况。模型请求调用工具，Harness 记下了请求，然后进程挂了。文件写进去了吗？部署执行了吗？你不知道。

可以用两条规则来处理：

1. 恢复时，日志里没有结果的每个 `tool_use`，都补上一条错误结果，比如“Interrupted … its effect is unknown; re-check the state before retrying.”（已中断，执行效果未知，重试前请先检查状态）。这样对话又符合 API 要求了（每个 `tool_use` 都必须有对应的 `tool_result`），模型也知道要先核实，而不是直接重做一遍。
2. 优先使用幂等的工具，也就是重复执行也没有坏处的工具。见[容错](/zh/agents/fault-tolerance)。

Claude Code 的文档也写了类似的处理方式：`claude -p` 收到 SIGTERM 后，会“在会话中把这条命令记录为已终止”；恢复时“中断的那一轮保持原样，由你的下一条提示词继续对话”，除非设置了 `CLAUDE_CODE_RESUME_INTERRUPTED_TURN=1`（[headless](https://code.claude.com/docs/en/headless)）。

### 插话：用户在任务中途发言

Agent 工作时，用户难免会输入内容。Harness 必须决定什么时候把这些内容交给模型。Claude Code 的文档给出了两种方式：一是按 `Esc` “立即停止 Claude，正在运行的工具调用会取消”；二是输入纠正，内容先排队，“等这些调用一结束，就在同一轮内”读取（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。Pi 区分了**引导**（steering）消息和**后续**（follow-up）消息：前者“在模型当前这一轮结束后加入”，后者“在 Agent 做完手头的工作后加入”。

通用的做法是：先把用户输入放进队列；到了安全的时间点（下一次调用模型之前）再取出来，加在待提交的工具结果后面（在一条 user 消息里，工具结果必须排在前面），并记录成一个事件，这样回放时也能看到。

### 取消

```mermaid
sequenceDiagram
    participant U as 用户
    participant H as Harness
    participant T as 工具
    H->>T: 运行工具 1
    U->>H: 取消
    T-->>H: 结果 1
    H->>H: 给工具 2 填上“已取消”的结果
    H->>H: 记录 tool_results
    H->>H: 记录 run_end（已取消）
```

要在安全的时间点取消，并给每个还没有结果的 `tool_use` 补上结果（真实结果，或“Cancelled by the user”，即用户已取消），这样日志始终可以恢复。如果取消后留下只写了一半的轮次，那和崩溃没什么区别。

### 后台任务

有些工作一轮之内结束不了：开发服务器、监听文件变化的自动构建、耗时很长的测试、子 Agent。Claude Code 的 Bash 工具可以设置 `run_in_background: true`，用 `/tasks` 管理；用 `claude -p` 运行时，会等待后台工作完成，但默认“连续空闲等待 10 分钟后”就会停止它（[Tools reference](https://code.claude.com/docs/en/tools-reference)、[headless](https://code.claude.com/docs/en/headless)）。不管用哪个产品，要解决的设计问题都一样：输出写到哪里（写进文件，Agent 之后可以读）；完成后怎么通知会话（记成一个事件）；会话结束时由谁来终止它。需要运行更久的架构见[异步与事件驱动的 Agent](/zh/agents/async-architecture)。

### 用回放来调试和评估

完整的日志让你可以：

- **重现**一次运行，准确看到模型在第 37 步时看到了什么，包括压缩后的内容。
- **重跑**一次运行：用一个假模型依次返回日志里的助手消息，不调用 API 就能测试 Harness 的改动。
- 从第 N 步**分叉**，换一个提示词或模型来比较结果，这正是按执行轨迹做[评估](/zh/agents/evaluating-agents)的核心。

## 代码示例

来自 [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent)。日志每次追加一行，每行一个 JSON 对象；最后一行不完整也没关系：

<<< @/../projects/07-mini-coding-agent/session.py#log

从事件重建对话，包括回放压缩，以及给没有结果的工具调用补上结果：

<<< @/../projects/07-mini-coding-agent/session.py#rebuild

这样，恢复只需要几行代码：重建对话，把修复的内容同步到日志，再重新进入循环：

<<< @/../projects/07-mini-coding-agent/agent.py#resume

demo 用完三次调用的预算后停止，然后由一个*新的* `Agent` 对象从文件恢复会话，把 bug 修完。

## 常见误区

::: warning "保存消息列表就等于会话日志"
快照里没有事件的先后顺序和权限决定，也没有两次快照之间发生的事。有了只追加的日志，可以生成任意时刻的快照；但有了快照，却还原不出日志。
:::

::: warning "恢复就是重试最后一步"
如果工具不是幂等的（发邮件、部署、迁移），重试可能会让它执行两次。应该把中断的调用标记为“结果未知”，让模型先检查状态。
:::

::: warning "压缩会删除历史"
不应该删除。要压缩的是*发送*的内容，不是*存储*的内容。保留原始事件，把压缩也记录成一个事件，这样回放时既能还原完整历史，也能还原压缩后的上下文。
:::

## 讨论问题

- 你的 Agent 中哪些工具不是幂等的？恢复时应该分别怎么处理？
- 如果测试要跑十分钟，中途用户插话了，Harness 应该取消测试、等它跑完，还是提前把消息交给模型？你会在日志里记录什么？
- 要在单个文件中支持 Pi 式的树形分支，我们的日志格式需要增加什么？

## 参考资料

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)（会话、中断和引导）
- Anthropic, [Run Claude Code programmatically](https://code.claude.com/docs/en/headless)（SIGTERM、恢复、退出时的后台任务）
- Anthropic, [Tools reference](https://code.claude.com/docs/en/tools-reference)（后台命令）
- OpenAI, [Codex CLI reference](https://developers.openai.com/codex/cli/reference) 和 [Non-interactive mode](https://developers.openai.com/codex/noninteractive)
- Pi, [How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md) 和 [Sessions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/sessions.md)
- DeepSeek Harness, [Architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md)
