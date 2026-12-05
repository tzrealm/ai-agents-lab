# Agentic RAG 与记忆架构

> **一句话总结**：经典 RAG 在模型看到问题之前检索一次。**Agentic RAG** 把检索变成一个工具：由 Agent 决定*要不要*搜、*搜什么*、*要不要再搜一次*——多跳问题恰恰需要这种能力。**记忆**是把同样的思路用在 Agent 自己的经历上：把事实、事件和做事的方法写进长期存储，之后再检索出来。真正的难点在于决定写什么，以及如何更新或遗忘那些已经不再成立的内容。

## 背景与动机

[RAG 基础](./rag-fundamentals)中的流水线永远做同一件事：把用户消息向量化，取 top k，生成回答。这在三种常见情况下会出问题：

- **根本不需要检索。** "谢谢！"或者"把上面的内容改成表格"照样会触发一次搜索，既浪费 token，有时还会把不相关的文本带进回答。
- **问题本身不是好的查询。** "昨天事故里出故障的那个服务归谁负责？"需要先搜一次找到这次事故，再用第一次搜到的信息进行*第二次*搜索。读到第一次的结果之前，你根本写不出第二个查询。
- **知识压根不在语料里。** 它在上周的对话里：用户的偏好、你们一起做出的决定、某个奏效的修复方法。

前两种情况需要**智能体式检索**（agentic retrieval），第三种需要**记忆**（memory）。两者依赖相同的机制：工具、[Agent 循环](./agent-loop-react)，以及一个 Agent 可以搜索的存储。

## 核心概念

### 把检索作为工具

不再在模型运行前先做检索，而是给模型一个 `search` 工具，让它自己主导：

```mermaid
flowchart LR
    Q[问题] --> M[模型]
    M -->|"search(query)"| S[检索器]
    S -->|分块 + id| M
    M -->|还需要吗?| M
    M -->|完成| A[带引用的回答]
```

| | 经典 RAG | Agentic RAG |
|---|---|---|
| 何时检索 | 总是，且只检索一次 | 由模型决定 |
| 查询 | 用户的原始消息 | 由模型撰写，可以改写 |
| 检索次数 | 1 | 0 到多次 |
| 多跳 | 不支持 | 支持——后面的查询用到前面的结果 |
| 成本与延迟 | 可预测 | 不固定；需要步数预算 |
| 测试 | 检索步骤是确定性的 | 还必须测试模型的决策 |

这个工具的设计方式和其他工具一样（见[编写模型好用的工具](./tool-design)）：清楚描述*什么时候*该搜索，一个 `query` 参数，可选的 `k` 和元数据过滤条件，以及带可引用 id 的结果。模型的其他工具也可以是检索——`grep`、`read_file`、一条 SQL 查询、一次网页搜索。编程 Agent 的"检索"大多就是这样做的：直接搜索文件，而不是通过向量索引。

### 多跳检索

推理与检索交替进行，本来就是 ReAct 循环自然会做的事。一些研究工作把这种模式明确化了：

- **IRCoT**（[Trivedi et al., 2022](https://arxiv.org/abs/2212.10509)）让检索和思维链（chain-of-thought）的推理步骤交替进行：每一步推理都可以触发新的检索，每次检索的结果又指导下一步推理。在多步问答上，它优于"检索一次再阅读"的做法。
- **Self-RAG**（[Asai et al., 2023](https://arxiv.org/abs/2310.11511)）训练模型自己决定*何时*检索，并用特殊的反思 token（reflection token）评判检索到的段落和自己的输出。

借助如今支持工具调用的模型，你通常只需一个用提示词驱动的 Agent 循环就能得到这种行为，不必专门训练模型——但失败模式是一样的：**检索不足**（本该搜索，却凭参数化记忆作答）、**过度检索**（什么都搜，耗光上下文），以及**查询漂移**（连续几次搜索越来越偏离主题）。要给搜索次数设上限，并在评估集里加入"不该搜索"和"需要两跳"的用例。

### 记忆的类型

CoALA 框架（[Sumers et al., 2023](https://arxiv.org/abs/2309.02427)）借用了认知科学中的分类，可以很自然地对应到 Agent 上：

| 记忆 | 保存什么 | Agent 中的例子 | 典型存储 |
|---|---|---|---|
| **工作记忆**（working） | 当前决策所需的信息 | 当前的上下文窗口 | 提示词本身 |
| **情景记忆**（episodic） | 过往经历的记录 | "上周二部署失败，是因为少了一个环境变量" | 会话日志、带时间戳的事件记录 |
| **语义记忆**（semantic） | 关于世界和用户的事实 | "用户偏好 Python；这个仓库用 uv" | 键值形式的用户档案、笔记、向量库 |
| **程序性记忆**（procedural） | 怎么做事 | 系统提示词、技能、代码、工具定义 | 文件、提示词、Agent 的代码（以及模型权重） |

按 CoALA 的说法，**检索**是把长期记忆读入工作记忆，**学习**是写入长期记忆。基于文档语料的 RAG，是从别人写好的语义记忆中检索；Agent 记忆则多了写入这条路径。程序性记忆也解释了[技能（Skills）](./skills)为什么重要：按需加载"怎么做 X"，就是一种程序性检索。会话内的短期状态见[上下文、状态与记忆](./context-state-memory)。

### 写入记忆

写入是一个设计决策，而不是顺带发生的副作用。常见的两种模式：

- **在循环中写入**：给 Agent 一个 `remember`（或 `save_note`）工具，让它自己判断什么值得保存。简单透明，但会和主任务争夺模型的注意力。
- **在后台写入**：会话结束后（或每隔 N 轮），由一次单独的 LLM 调用从对话记录中抽取持久的事实和事件。主循环更专注，但多了一条需要维护的流水线。

无论哪种，都要想清楚：**什么**值得存（稳定的偏好和决定，而不是每一条消息）、**以什么形式**存（带时间戳和来源的原子事实，好过一段原始对话）、以及**谁能看到**（按用户、按项目，还是共享）。

### 更新与遗忘

一个只增不减的记忆库，时间一长就会出错：用户改用 TypeScript 了，API 变了，bug 修好了。应对策略：

- **更新而不是追加**：写入前先搜索相关记忆，让模型决定是新增、更新还是删除。
- **时间戳与出处**：记录每条记忆是何时、从哪里来的，发生冲突时优先采信更新、来源更可靠的那条。
- **不只按相似度排序**：生成式智能体（Generative Agents，[Park et al., 2023](https://arxiv.org/abs/2304.03442)）综合三个因素给记忆打分：**时近性**（recency，按上次访问以来的时间做指数衰减）、**重要性**（importance，由模型打分）和**相关性**（relevance，嵌入相似度），并定期从原始记忆中提炼出更高层次的**反思**（reflection）。
- **显式删除**：用户应该能查看并删除 Agent 关于自己的记忆。

记忆也是一个攻击面：一次被写进长期记忆的提示词注入，会影响之后的每一个会话。要像对待任何检索到的文本一样，把记忆当作不可信的数据（见[安全](./security)）。

### 案例：MemGPT

MemGPT（[Packer et al., 2023](https://arxiv.org/abs/2310.08560)）像操作系统对待内存那样对待上下文窗口，由模型自己发起函数调用，在不同层级之间搬运数据：

```mermaid
flowchart TB
    subgraph Main["主上下文 (提示词)"]
        SI[系统指令]
        WC[工作上下文]
        FQ["FIFO 队列<br/>+ 递归摘要"]
    end
    subgraph External[外部上下文]
        RS["回忆存储<br/>(全部消息)"]
        AS["归档存储<br/>(任意文本)"]
    end
    WC <-->|函数调用| AS
    FQ -->|换出| RS
    RS -->|搜索| FQ
    AS -->|搜索| FQ
```

- **主上下文**（main context）包括只读的系统指令、固定大小且可读写的**工作上下文**（working context），以及一个存放近期消息的 FIFO 队列，队列第一项是对已换出消息的递归摘要。
- **外部上下文**（external context）包括**回忆存储**（recall storage，保存所有消息，包括被换出的）和**归档存储**（archival storage，保存任意文本，按向量相似度搜索，分页返回）。
- 当提示词接近容量上限时（论文中的示例阈值是 70%），一条系统消息会提醒模型，让它把重要信息保存下来；达到刷新阈值时，较早的消息会被换出，摘要随之更新。
- 函数调用上的 `request_heartbeat` 标志让模型可以连续执行多个记忆操作，再把控制权交还给用户。

它的核心思想——在有限窗口的压力下，由模型通过工具自己管理记忆——在后来的许多 Agent 记忆系统和[上下文压缩](./context-compaction)中都能看到。

## 代码示例

一个检索工具和一个记忆工具并排放在一起：

```python
TOOLS = [
    {"name": "search_docs",
     "description": "Search the product docs. Use for questions about features or APIs. "
                    "Returns chunks with ids like [doc#3]; cite them. Search again with "
                    "different words if results are off-topic.",
     "input_schema": {"type": "object",
                      "properties": {"query": {"type": "string"}},
                      "required": ["query"]}},
    {"name": "remember",
     "description": "Save a durable fact about the user or project (a preference, a decision). "
                    "Not for transient chat. Overwrites an existing memory with the same key.",
     "input_schema": {"type": "object",
                      "properties": {"key": {"type": "string"}, "fact": {"type": "string"}},
                      "required": ["key", "fact"]}},
]

def remember(store: dict, key: str, fact: str) -> str:
    store[key] = {"fact": fact, "updated_at": now()}   # update, don't append
    return f"Saved {key!r}."
```

动手实践：[`04-rag-pipeline`](/zh/projects/04-rag-pipeline) 有一个 agentic 模式，由模型通过手写的工具调用循环来驱动 `search` 工具；测试中用脚本化的假模型覆盖了并行搜索、错误的工具输入、无需检索直接作答等情况。

## 常见误区

::: warning "Agentic RAG 总比经典 RAG 好"
它需要更多次模型调用，延迟更高，行为也更难预测。如果几乎每个问题都恰好需要检索一次，固定的"先检索再生成"更简单，也更容易评估。
:::

::: warning "记忆就是把每条消息都塞进向量数据库"
原始对话记录噪声大，还充斥着已经过时的事实。有用的记忆是经过整理的：带时间戳的事实和事件，并在情况变化时更新。
:::

::: warning "记忆一旦写入就是真的"
事实会过时，来源也可能出错甚至带有恶意。要保留出处、优先采信较新的信息、允许用户删除记忆，并把已存储的记忆当作不可信输入。
:::

::: warning "上下文窗口足够大，就不需要记忆了"
会话总会结束，即使在同一个会话里，成本和注意力的限制依然存在。长期记忆关心的是哪些内容能跨会话保留下来，以及哪些内容在需要时被有意地取回。
:::

## 讨论问题

- 举一个经典 RAG 会失败、而两跳的智能体式检索能成功的问题。你会怎么测试它？
- 对于你常用的某个助手，哪些记忆属于情景记忆、语义记忆和程序性记忆？
- 你更倾向于在循环中写入记忆，还是在后台写入？什么情况会让你改变选择？
- 当两条记忆互相矛盾时，Agent 应该怎么处理？

## 参考资料

- Trivedi et al., [Interleaving Retrieval with Chain-of-Thought Reasoning for Knowledge-Intensive Multi-Step Questions](https://arxiv.org/abs/2212.10509)（IRCoT）, 2022
- Asai et al., [Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection](https://arxiv.org/abs/2310.11511), 2023
- Yao et al., [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629), 2022
- Sumers et al., [Cognitive Architectures for Language Agents](https://arxiv.org/abs/2309.02427)（CoALA）, 2023
- Park et al., [Generative Agents: Interactive Simulacra of Human Behavior](https://arxiv.org/abs/2304.03442), 2023
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023——见其中关于记忆的部分
