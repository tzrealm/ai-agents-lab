# Agentic RAG 与记忆架构

> **一句话总结**：经典 RAG 在模型看到问题之前检索一次。**Agentic RAG** 把检索变成一个工具：由 Agent 决定*要不要*搜、*搜什么*、*要不要再搜一次*。多跳问题，也就是要先查到一个结果、才能接着查下一个的问题，正需要这种能力。**记忆**是把同样的思路用在 Agent 自己的经历上：把事实、事件和做事的方法写进长期存储，之后再检索出来。难的是决定写什么，以及怎么更新或删掉已经不对的内容。

## 背景与动机

[RAG 基础](./rag-fundamentals)中的流水线每次都做同样的事：把用户消息向量化，取 top k，生成回答。有三种常见情况会出问题：

- **根本不需要检索。** "谢谢！"或者"把上面的内容改成表格"也会触发一次搜索，不仅浪费 token，有时还会把不相关的内容带进回答。
- **直接拿问题去搜不行。** "昨天事故里出故障的那个服务归谁负责？"需要先搜一次找到这次事故，再用第一次搜到的信息进行*第二次*搜索。没看到第一次的结果，就写不出第二个查询。
- **知识根本不在文档库里。** 它在上周的对话里：用户的偏好、你们一起做出的决定、某个有效的修复方法。

前两种情况需要 **Agentic 检索**（agentic retrieval，由 Agent 主导的检索），第三种需要**记忆**（memory）。两者用的是同一套机制：工具、[Agent 循环](./agent-loop-react)，以及一个 Agent 可以搜索的存储。

## 核心概念

### 把检索做成工具

不在模型运行前先检索，而是给模型一个 `search` 工具，让它自己决定怎么用：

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
| 查询 | 用户的原始消息 | 由模型来写，可以改写 |
| 检索次数 | 1 | 0 到多次 |
| 多跳 | 不支持 | 支持，后面的查询可以用前面的结果 |
| 成本与延迟 | 可预测 | 不固定；需要步数预算 |
| 测试 | 检索步骤是确定性的 | 还必须测试模型的决策 |

这个工具的设计方式和其他工具一样（见[写出模型好用的工具](./tool-design)）：写清楚*什么时候*该搜索，提供一个 `query` 参数，以及可选的 `k` 和元数据过滤条件，返回的结果要带 id，方便引用。模型的其他工具也可以用来检索，比如 `grep`、`read_file`、SQL 查询、网页搜索。编程 Agent 的"检索"大多就是这样做的：直接搜索文件，而不是通过向量索引。

### 多跳检索

ReAct 循环本来就会一边推理、一边检索。有些研究专门把这种模式单独提了出来：

- **IRCoT**（[Trivedi et al., 2022](https://arxiv.org/abs/2212.10509)）让检索和思维链（chain-of-thought）的推理步骤交替进行：每一步推理都可以触发新的检索，检索结果又会用到下一步推理里。在多步问答上，它的效果好于"只检索一次再阅读"的做法。
- **Self-RAG**（[Asai et al., 2023](https://arxiv.org/abs/2310.11511)）训练模型自己决定*何时*检索，并用特殊的反思 token（reflection token）评价检索到的段落和自己的输出。

现在的模型已经支持工具调用，通常只要写好提示词、跑一个 Agent 循环就能做到这些，不必专门训练模型。但可能出现的问题是一样的：**检索不足**（本该搜索，却直接凭模型自己的知识回答）、**过度检索**（什么都搜，把上下文耗光），以及**查询跑偏**（连续几次搜索越来越偏离主题）。要给搜索次数设上限，并在评估集里加入"不该搜索"和"需要两跳"的用例。

### 记忆的类型

CoALA 框架（[Sumers et al., 2023](https://arxiv.org/abs/2309.02427)）借用了认知科学中的分类，和 Agent 正好对得上：

| 记忆 | 保存什么 | Agent 中的例子 | 典型存储 |
|---|---|---|---|
| **工作记忆**（working） | 当前决策所需的信息 | 当前的上下文窗口 | 提示词本身 |
| **情景记忆**（episodic） | 以前经历的记录 | "上周二部署失败，是因为少了一个环境变量" | 会话日志、带时间戳的事件记录 |
| **语义记忆**（semantic） | 关于世界和用户的事实 | "用户偏好 Python；这个仓库用 uv" | 键值形式的用户档案、笔记、向量库 |
| **程序性记忆**（procedural） | 怎么做事 | 系统提示词、技能、代码、工具定义 | 文件、提示词、Agent 的代码（以及模型权重） |

按 CoALA 的说法，**检索**是把长期记忆读入工作记忆，**学习**是写入长期记忆。用 RAG 检索文档库，相当于从别人写好的语义记忆里读取；Agent 记忆则多了写入这一步。从程序性记忆的角度，也能看出[技能（Skills）](./skills)为什么重要：需要时才加载"怎么做 X"，就是在检索程序性记忆。会话内的短期状态见[上下文、状态与记忆](./context-state-memory)。

### 写入记忆

什么时候写、写什么，需要专门设计，不能指望顺带就做好。常见的有两种方式：

- **在循环中写入**：给 Agent 一个 `remember`（或 `save_note`）工具，让它自己判断什么值得保存。做法简单，过程也看得见，但会分散模型做主任务的注意力。
- **在后台写入**：会话结束后（或每隔 N 轮），单独调用一次 LLM，从对话记录中提取长期有用的事实和事件。主循环更专注，但多了一条需要维护的流水线。

无论用哪种，都要想清楚：**什么**值得存（稳定的偏好和决定，而不是每一条消息）、**以什么形式**存（一条只记一件事，带上时间戳和来源，好过直接存一段原始对话）、以及**谁能看到**（按用户、按项目，还是共享）。

### 更新与遗忘

记忆库如果只增不减，时间一长，里面就会有错误的内容：用户改用 TypeScript 了，API 变了，bug 修好了。应对办法有：

- **更新而不是追加**：写入前先搜索相关记忆，让模型决定是新增、更新还是删除。
- **时间戳与出处**：记录每条记忆是什么时候、从哪里来的。发生冲突时，优先相信时间更近、来源更可靠的那条。
- **不只按相似度排序**：生成式 Agent（Generative Agents，[Park et al., 2023](https://arxiv.org/abs/2304.03442)）综合三个因素给记忆打分：**新近程度**（recency，距离上次访问越久，分数越低，按指数衰减）、**重要性**（importance，由模型打分）和**相关性**（relevance，嵌入相似度），并定期从原始记忆中提炼出更高层次的**反思**（reflection）。
- **支持手动删除**：用户应该能查看 Agent 记住了自己的哪些信息，并能删除。

记忆也可能被攻击者利用：提示词注入的内容一旦写进长期记忆，之后的每一个会话都会受影响。记忆和其他检索到的文本一样，都要当作不可信的数据（见[安全](./security)）。

### 案例：MemGPT

MemGPT（[Packer et al., 2023](https://arxiv.org/abs/2310.08560)）像操作系统管理内存那样管理上下文窗口，由模型自己调用函数，在不同层级之间搬运数据：

```mermaid
flowchart TB
    subgraph Main["主上下文 (提示词)"]
        SI[系统指令]
        WC[工作上下文]
        FQ["FIFO 队列<br/>+ 滚动摘要"]
    end
    subgraph External[外部上下文]
        RS["回忆存储<br/>(全部消息)"]
        AS["归档存储<br/>(任意文本)"]
    end
    WC <-->|函数调用| AS
    FQ -->|移出| RS
    RS -->|搜索| FQ
    AS -->|搜索| FQ
```

- **主上下文**（main context）包括只读的系统指令、固定大小且可读写的**工作上下文**（working context），以及一个存放近期消息的 FIFO（先进先出）队列。队列第一项是滚动摘要（recursive summary），概括已经移出队列的消息，每次移出新消息时，都在旧摘要的基础上更新。
- **外部上下文**（external context）包括**回忆存储**（recall storage，保存所有消息，包括已经移出队列的）和**归档存储**（archival storage，保存任意文本，按向量相似度搜索，分页返回）。
- 当提示词接近容量上限时（论文中的示例阈值是 70%），一条系统消息会提醒模型，让它把重要信息保存下来；达到清理阈值（flush threshold）时，较早的消息会移出队列，摘要也随之更新。
- 函数调用时带上 `request_heartbeat` 标志，模型就可以连续执行多个记忆操作，做完再轮到用户。

它的核心思路是：窗口有限，就让模型通过工具自己管理记忆。后来的许多 Agent 记忆系统和[上下文压缩](./context-compaction)都用到了这个思路。

## 代码示例

下面是一个检索工具和一个记忆工具，可以对照着看：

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

动手实践：[`04-rag-pipeline`](/zh/projects/04-rag-pipeline) 有一个 agentic 模式，用手写的工具调用循环，让模型自己决定怎么用 `search` 工具；测试中用一个按脚本回复的假模型，覆盖了并行搜索、错误的工具输入、无需检索直接回答等情况。

## 常见误区

::: warning "Agentic RAG 总比经典 RAG 好"
它需要更多次模型调用，延迟更高，行为也更难预测。如果几乎每个问题都正好只需要检索一次，固定的"先检索再生成"更简单，也更容易评估。
:::

::: warning "记忆就是把每条消息都塞进向量数据库"
原始对话记录很杂乱，还有很多已经过时的事实。有用的记忆需要整理：提取出事实和事件，带上时间戳，情况变了就更新。
:::

::: warning "记忆一旦写入就是真的"
事实会过时，来源也可能出错，甚至带有恶意。要保留出处、优先相信较新的信息、允许用户删除记忆，并把存下来的记忆当作不可信的输入。
:::

::: warning "上下文窗口足够大，就不需要记忆了"
会话总会结束，即使在同一个会话里，成本和注意力的限制依然存在。长期记忆要解决的是：哪些内容要跨会话保留，哪些内容要在需要时主动取回来。
:::

## 讨论问题

- 举一个例子：经典 RAG 答不好，而 Agentic 检索搜两次（两跳）就能答好的问题。你会怎么测试它？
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
