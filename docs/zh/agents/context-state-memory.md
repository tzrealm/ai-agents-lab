# 上下文、状态与记忆

> **一句话总结**：模型是无状态的：每次调用，它只能看到你放进上下文窗口的内容。Agent "记得"的所有内容，都是你的 Harness（运行时框架）重新放进去的。要区分三个范围：**上下文**（只管这一次调用）、**状态**（只管这个任务或会话，由你的代码保存）、**长期记忆**（跨会话保留，存在外部存储中，Agent 通过工具读写）。

## 背景与动机

聊天界面让人觉得模型记得之前的对话，其实不然。每次 API 调用都是独立的，所谓"记忆"，是客户端每次把完整历史重新发一遍。明白了这一点，Agent 的很多表现就好理解了：它会忘掉 50 轮之前的指令；每多走一步，成本就更高；新会话总是从零开始，除非你专门做了机制，把之前的知识带过来。

在设计上下文（下一篇）或压缩上下文（[上下文压缩](./context-compaction)）之前，要先弄清楚哪些东西存在哪里。这就是本文要讲的内容。

## 核心概念

### 每次调用时模型看到什么

会调用工具的 Agent，每一轮大致会发送这些内容：

| 部分 | 典型内容 | 调用之间会变吗？ |
|---|---|---|
| 系统提示词（System Prompt） | 角色、规则、工作方式、输出格式 | 很少 |
| 工具定义 | 每个工具的名称、描述、输入 schema | 很少 |
| 任务 | 用户目标，通常是第一条 user 消息 | 不变 |
| 历史 | 助手回复（文本 + 工具调用）和工具结果 | 每步都在增长 |
| 注入的状态 | 当前计划、检索到的文档、提醒 | 有时 |

除此之外的东西，比如磁盘上的文件、数据库、昨天那次会话里发生的事，对模型来说都不存在，除非某个工具把它们带进来。正如[核心组成](./core-components)所说，Agent 在这一轮能看到的一切，都在上下文窗口里。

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

- **上下文（Context）**：放进*这一次*模型调用的内容。它受上下文窗口限制，但在实践中，往往窗口还远没有装满，成本和模型的注意力就已经成了瓶颈。
- **状态（State）**：Harness 为当前任务或会话保存的东西，包括完整的消息历史（可能比实际发送的更长）、待办列表、用于预算和循环检测的计数器、Agent 创建的文件。状态就是普通的程序数据，其中哪些要放进上下文，由你决定。
- **长期记忆（Long-term Memory）**：会话结束后仍然保留的东西。它放在外部存储里，要进入上下文，只能靠工具读取，或者在会话开始时主动放进去。

常见术语和这三个范围的对应关系如下：

| 术语 | 范围 | 例子 |
|---|---|---|
| 短期记忆 / 工作记忆（Short-term / Working Memory） | 上下文 + 会话状态 | 当前任务的消息历史 |
| 草稿区（Scratchpad） | 会话状态（有时在上下文中） | Agent 工作时写下的笔记或计划 |
| 长期记忆 | 外部存储 | 一个 `/memories` 目录、一张用户偏好表 |
| 情景记忆（Episodic Memory） | 外部存储 | 以前运行的记录（"上次部署失败是因为……"） |
| 语义记忆（Semantic Memory） | 外部存储 | 事实和知识，通常通过检索获取（见 [Agentic RAG 与记忆](./agentic-rag-memory)） |

### 短期记忆：消息历史

在一个任务里，消息历史*就是* Agent 的记忆。它有三个特点，设计时要考虑到：

1. **只增不减**。每一步都会新增一条助手回复和一些工具结果，其中占地方最多的是大段的工具结果（整个文件、一长页搜索结果）。
2. **每次调用都要重发**。每一步的成本大致和历史长度成正比，所以总成本大致按步数的平方增长（提示词缓存降低的是价格，不是体积）。
3. **质量会下降**。上下文又长又杂乱时，模型更难找到关键信息，[上下文工程](./context-engineering)中的"上下文退化（Context Rot）"一节会讨论这一点。

常用的处理办法有裁剪、清除旧的工具结果和写摘要，[上下文压缩](./context-compaction)会详细介绍。

### 草稿区与结构化笔记

草稿区是 Agent 给自己记工作笔记的地方，比如计划、阶段性发现、已经试过的做法。它可以放在两个位置：

- **上下文之内**，就是对话的一部分（模型自己的推理文本，或工具返回的待办列表）。
- **上下文之外**，存成一个文件或结构化对象，Agent 通过工具更新，需要时再读回来。

第二种更可靠。压缩历史时，摘要可能丢掉细节，但笔记文件和保存在 Harness 状态里的待办列表不会丢。Anthropic 的[上下文工程文章](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)把这种做法叫*结构化笔记（Structured Note-taking）*：Agent 定期写笔记，存在上下文窗口之外，之后需要时再取回来。项目中的 `todo_write` 工具就是一个小例子：待办列表保存在程序状态里，每次压缩时都会原样写进摘要。

### 通过工具实现长期记忆

要跨会话记住东西，Agent 需要有地方存，还要有工具来读写。常见的形式有：

- **一个文件目录**，Agent 可以查看、创建和编辑。Anthropic API 提供了一个 [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)（`memory_20250818`），定义了 `view`、`create`、`str_replace`、`insert`、`delete`、`rename` 等命令。它在*客户端*运行：模型提出要操作 `/memories` 下的哪些内容，由你的应用在自己的存储上实际执行。
- **键值或 SQL 存储**，存放结构化事实（用户偏好、项目设置）。
- **向量库**，用来在大量历史笔记或文档中做模糊检索（阶段 4）。
- **研究系统**，例如 MemGPT（[Packer et al., 2023, arXiv:2310.08560](https://arxiv.org/abs/2310.08560)），借鉴了操作系统把内存分层的思路，让模型在较小的"主上下文"和更大的外部存储之间搬运信息。

长期记忆会带来短期记忆没有的问题：什么值得记？过时或错误的记忆怎么改？谁能读？另外，如果把不可信的输入写进记忆，[提示词注入](./security)就可能长期留存下来，持续产生影响。

## 代码示例

所有状态都由 Harness 管理，模型只能看到 `build_context` 返回的内容。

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

::: warning "模型记得前几轮的内容"
它只是重新读了一遍，因为你重新发了一遍。把某条消息从历史里删掉，对模型来说它就不存在了。正因为这样，上下文压缩才行得通。
:::

::: warning "状态和上下文是一回事"
状态是你的程序知道的所有内容，上下文是其中发给模型的那一部分。把两者分开，你就可以保留完整历史用于日志和回放，同时只把裁剪后的版本发给模型。
:::

::: warning "长期记忆就等于向量数据库"
很多有用的记忆就是几个 markdown 文件或数据库里的一行。先选能满足读取需求的最简单的存储方式。等真的需要在大型文档库里做模糊检索时，再考虑嵌入（Embedding）。
:::

## 讨论问题

- 以编程 Agent 为例，列出哪些内容该放进上下文，哪些只需留在会话状态里，哪些该存成长期记忆。
- 用户说"记住我习惯用公制单位"。这条信息该存在哪里？下周又怎么把它放回上下文？
- 如果 Agent 不经审核就能写自己的长期记忆，可能会出什么问题？
- 上下文中哪些部分每次调用都会变？这和提示词缓存有什么关系？

## 参考资料

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025
- Anthropic 文档，[Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023——"Memory" 一节
