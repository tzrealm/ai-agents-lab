# 上下文、状态与记忆

> **一句话总结**：模型是无状态的：每次调用，它只能看到你放进上下文窗口的内容。Agent "记得"的一切，都是你的 harness 选择重新放回去的。要区分三个范围：**上下文**（这一次调用）、**状态**（这个任务或会话，由你的代码保存）、**长期记忆**（跨会话，存在外部存储中，Agent 通过工具读写）。

## 背景与动机

聊天界面让人觉得模型记得之前的对话，其实不然。每次 API 调用都是独立的，所谓"记忆"，是客户端每次把完整历史重新发一遍。这一个事实就能解释 Agent 的很多行为：Agent 会忘掉埋在 50 轮之前的指令；成本每一步都在增长；新会话从零开始，除非你专门做了跨会话传递知识的机制。

在设计上下文（下一篇）或压缩上下文（[上下文压缩](./context-compaction)）之前，你需要先搞清楚什么东西住在哪里。这篇文章就来建立这个心智模型。

## 核心概念

### 每次调用时模型看到什么

每一轮，一个带工具调用的 Agent 大致会发送这些内容：

| 部分 | 典型内容 | 调用之间会变吗？ |
|---|---|---|
| 系统提示词（System Prompt） | 角色、规则、工作方式、输出格式 | 很少 |
| 工具定义 | 每个工具的名称、描述、输入 schema | 很少 |
| 任务 | 用户目标，通常是第一条 user 消息 | 不变 |
| 历史 | 助手回复（文本 + 工具调用）和工具结果 | 每步都在增长 |
| 注入的状态 | 当前计划、检索到的文档、提醒 | 有时 |

除此之外的一切——磁盘上的文件、数据库、昨天那次会话里发生的事——对模型来说都不存在，除非某个工具把它带进来。正如[核心组成](./core-components)所说，上下文窗口就是 Agent 在这一轮的全部工作世界。

### "记忆"的三个范围

```mermaid
flowchart TB
    subgraph S[会话状态 - 你的代码]
        C["上下文窗口<br/>本次调用"]
        H[完整历史]
        P[计划 / 待办]
    end
    L[("长期记忆<br/>文件 数据库 向量")]
    H -->|挑选| C
    P -->|注入| C
    C -->|工具调用| L
    L -->|工具结果| C
```

- **上下文（Context）**：放进*这一次*模型调用的内容。它受上下文窗口限制，但在实践中，成本和注意力会更早成为瓶颈。
- **状态（State）**：harness 为当前任务或会话保存的东西，包括完整的消息历史（可能比实际发送的更长）、待办列表、用于预算和循环检测的计数器、Agent 创建的文件。状态就是普通的程序数据，由你决定其中哪些变成上下文。
- **长期记忆（Long-term Memory）**：会话结束后依然保留的东西。它存放在外部存储中，只能通过工具或在会话开始时有意注入，才能进入上下文。

常见术语与这三个范围的对应关系：

| 术语 | 范围 | 例子 |
|---|---|---|
| 短期记忆 / 工作记忆（Short-term / Working Memory） | 上下文 + 会话状态 | 当前任务的消息历史 |
| 草稿区（Scratchpad） | 会话状态（有时在上下文中） | Agent 工作时写下的笔记或计划 |
| 长期记忆 | 外部存储 | 一个 `/memories` 目录、一张用户偏好表 |
| 情景记忆（Episodic Memory） | 外部存储 | 过往运行的记录（"上次部署失败是因为……"） |
| 语义记忆（Semantic Memory） | 外部存储 | 事实和知识，通常通过检索获取（见 [Agentic RAG 与记忆](./agentic-rag-memory)） |

### 短期记忆：消息历史

在一个任务内部，历史*就是* Agent 的记忆。设计时要围绕它的三个特点：

1. **只增不减**。每一步都会新增一条助手回复和若干工具结果，大块的工具结果（整个文件、一长页搜索结果）占了大部分体积。
2. **每次调用都要重发**。每一步的成本大致随历史长度线性增长，所以总成本大致随步数平方增长（提示词缓存降低的是价格，不是体积）。
3. **质量会下降**。又长又嘈杂的上下文会让模型更难找到关键信息，[上下文工程](./context-engineering)中的"上下文腐化（Context Rot）"一节会讨论这一点。

管理它的手段是裁剪、清除旧的工具结果和总结，这些是[上下文压缩](./context-compaction)的主题。

### 草稿区与结构化笔记

草稿区是 Agent 存放自己工作笔记的地方：计划、阶段性发现、已经尝试过的做法。它可以放在两个位置：

- **上下文之内**，作为对话的一部分（模型自己的推理文本，或工具回显的待办列表）。
- **上下文之外**，作为一个文件或结构化对象，Agent 通过工具更新，需要时再读回来。

第二种更稳健。历史被压缩时，摘要可能丢掉细节，但笔记文件或保存在 harness 状态里的待办列表不会丢。Anthropic 的[上下文工程文章](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)把这称为*结构化笔记（Structured Note-taking）*：Agent 定期写下保存在上下文窗口之外的笔记，之后再取回。项目中的 `todo_write` 工具就是一个小例子：待办列表保存在程序状态里，压缩器会把它固定写进每一份摘要。

### 通过工具实现长期记忆

要跨会话记住东西，Agent 需要存储，以及使用存储的工具。常见形态：

- **一个文件目录**，Agent 可以查看、创建和编辑。Anthropic API 提供了一个 [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)（`memory_20250818`），定义了 `view`、`create`、`str_replace`、`insert`、`delete`、`rename` 等命令。它在*客户端*运行：模型请求对 `/memories` 下的路径进行操作，由你的应用在你控制的存储上执行。
- **键值或 SQL 存储**，存放结构化事实（用户偏好、项目设置）。
- **向量库**，在大量历史笔记或文档上做模糊召回（阶段 4）。
- **研究系统**，例如 MemGPT（[Packer et al., 2023, arXiv:2310.08560](https://arxiv.org/abs/2310.08560)），借鉴操作系统的分层内存思想，让模型在较小的"主上下文"和更大的外部存储之间搬运信息。

长期记忆会带来短期记忆没有的问题：什么值得记？过时或错误的记忆如何修正？谁能读取？而且，从不可信输入写入的记忆，会成为[提示词注入](./security)的持久化载体。

## 代码示例

所有状态都归 harness 所有，模型只能看到 `build_context` 返回的内容。

```python
@dataclass
class Session:
    task: str
    history: list[dict] = field(default_factory=list)   # short-term memory (state)
    todos: TodoList = field(default_factory=TodoList)  # scratchpad (state)
    steps: int = 0                                      # bookkeeping (never sent)

def build_context(session: Session, memory_store) -> list[dict]:
    """Decide what of the state becomes context for this call."""
    prefs = memory_store.get("user_preferences")        # long-term memory, loaded once
    head = f"{session.task}\n\nKnown user preferences:\n{prefs}" if prefs else session.task
    return [{"role": "user", "content": head}] + session.history[-40:]  # crude trim
```

项目把状态放在 `ShortTermMemory`（`memory.py`）和 `TodoList`（`tools.py`）中，见 [`03-react-agent`](/zh/projects/03-react-agent)。

## 常见误区

::: warning "模型记得之前的轮次"
它只是重新读了一遍，因为你重新发了。把某条消息从历史里删掉，它就消失了——这也正是上下文压缩能够成立的原因。
:::

::: warning "状态和上下文是一回事"
状态是你的程序知道的一切，上下文是你发出去的那一部分。把两者分开，你就可以保留完整历史用于日志和回放，同时只把裁剪后的版本发给模型。
:::

::: warning "长期记忆就等于向量数据库"
很多有用的记忆就是几个 markdown 文件或数据库里的一行。先用能满足读取需求的最简单存储，真正需要在大规模语料上做模糊召回时，再考虑 embedding。
:::

## 讨论问题

- 对一个 Coding Agent，列出哪些内容属于上下文、哪些只属于会话状态、哪些属于长期记忆。
- 用户说"记住我习惯用公制单位"。这条信息该存在哪里？下周它又如何回到上下文中？
- 如果 Agent 可以不经审核地写入自己的长期记忆，可能会出什么问题？
- 上下文中哪些部分每次调用都会变？这和提示词缓存有什么关系？

## 参考资料

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025
- Anthropic 文档，[Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023——"Memory" 一节
