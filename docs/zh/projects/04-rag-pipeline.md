# 项目：RAG 流水线（`04-rag-pipeline`）

> **一句话总结**：用几百行 Python 实现一条完整的检索增强问答流水线，可以离线运行。它包括：互相重叠、带 id 方便引用的分块，BM25，用作对照基线的 TF-IDF 向量检索，用倒数排名融合实现的混合检索，以及带引用的回答。之后再把检索器变成一个 `search` 工具，由模型自己决定什么时候用。

- **代码**：[`projects/04-rag-pipeline`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/04-rag-pipeline)
- **建议先读**：[RAG 基础](/zh/agents/rag-fundamentals)、[进阶检索](/zh/agents/advanced-retrieval)、[Agentic RAG 与记忆架构](/zh/agents/agentic-rag-memory)

## 你将构建什么

```mermaid
flowchart TB
    D[corpus/*.md] --> C["分块 (doc#n)"]
    C --> B[BM25 索引]
    C --> V[TF-IDF 向量]
    Q[问题] --> B
    Q --> V
    B --> F[RRF 融合]
    V --> F
    F --> P[带标签的来源]
    P --> G[生成器]
    G --> A[回答 + 引用]
```

| 模式 | 做了什么 |
|---|---|
| `bm25` / `vector` / `hybrid` | 经典 RAG：总是先检索 top-k，再生成一次 |
| `agentic` | 模型拿到一个 `search` 工具，自己决定要不要搜、搜什么、搜几次 |

整个项目不需要联网，也不需要 API key。默认的"生成器"并不是真模型，只是摘录和问题最匹配的句子；设置了 `ANTHROPIC_API_KEY` 后，改由 Claude 生成回答。

## 运行

```bash
cd projects/04-rag-pipeline
uv sync
uv run python main.py "How should an agent handle a failing tool?"
uv run python main.py --mode agentic "What is episodic memory?"
uv run python main.py --docs "What is a harness?"   # 改为索引本 wiki
uv run pytest
```

输出会列出每条命中结果的融合分数，以及它在两个检索器中各自的排名，方便你对比 BM25 和向量检索的结果哪里一样、哪里不一样。

没有 API key？可以[用本地模型运行（Ollama）](/zh/projects/local-models)。

## 代码导读

### 1. 带重叠的分块

文档按固定词数切成一块块，每块和前一块重叠 `overlap` 个词。这样，一个句子就算在这一块被切断，也会在相邻的分块里完整出现。分块 id 的格式是 `doc#n`，每次运行都一样，回答里引用的就是它。

<<< @/../projects/04-rag-pipeline/chunking.py#chunking

每个分块都保存了文档标题，建索引时会拼到正文前面（`Chunk.indexed_text`）。这是上下文检索（Contextual Retrieval）思路的简化版：单独一句"It needs explicit stop conditions"很难搜到，如果同时写明它来自哪篇文档，就容易多了。

### 2. BM25

一个词在当前分块里出现得多、在整个文档库里比较少见，而且分块又比较短，BM25 给的分就高。公式见 [RAG 基础](/zh/agents/rag-fundamentals)。

<<< @/../projects/04-rag-pipeline/bm25.py#bm25

### 3. 不用下载模型的向量检索基线

真实系统会用神经网络嵌入模型把文本转成向量。为了能离线运行，这里用 L2 归一化的 TF-IDF 向量代替。代码结构一样：把文档库转成向量，把查询转成向量，再按余弦相似度找最近的。但它只能匹配两边都有的词，比较不同模式时要记住这个局限。

**TF-IDF**（词频-逆文档频率，term frequency–inverse document frequency）用来给词分配权重：一个词在当前分块里出现得越多、在整个文档库里越少见，权重就越高。这里用的是 [scikit-learn](https://scikit-learn.org/stable/modules/feature_extraction.html#tfidf-term-weighting) 的平滑版本：

$$\text{tf-idf}(t,d)=\text{tf}(t,d)\cdot\left(\ln\frac{1+n}{1+\text{df}(t)}+1\right)$$

其中 $\text{tf}(t,d)$ 是词 $t$ 在分块 $d$ 中出现的次数，$n$ 是分块总数，$\text{df}(t)$ 是包含词 $t$ 的分块数。例如 $n = 100$ 时：

| 词 | tf | df | idf | tf-idf |
|---|---|---|---|---|
| the | 5 | 100 | 1.0 | 5.0 |
| refund | 3 | 4 | 4.0 | 12.0 |

"the" 出现的次数更多，但每个分块里都有，所以 "refund" 的权重更高。词表中的每个词对应向量的一个维度，该维度的值就是这个词的 tf-idf 权重。经过 L2 归一化后，非零向量的长度都是 1，所以 `search` 里的点积就是余弦相似度。

<<< @/../projects/04-rag-pipeline/vectors.py#vectors

### 4. 倒数排名融合

BM25 分数和余弦相似度的数值范围不同，不能直接相加。RRF 不看分数，只看排名，所以不需要归一化：

<<< @/../projects/04-rag-pipeline/hybrid.py#rrf

检索器会查询两个索引，融合两边的候选列表，并记录每条结果在各检索器中的排名，方便展示：

<<< @/../projects/04-rag-pipeline/hybrid.py#hybrid

### 5. 来源与引用

检索到的分块会放在带 id 的标签里，系统提示词要求用 `[doc#n]` 的形式引用。id 的格式固定，所以程序可以自动检查引用：如果引用了一个从没检索到的 id，就说明很可能有问题。

<<< @/../projects/04-rag-pipeline/rag.py#prompt

<<< @/../projects/04-rag-pipeline/rag.py#citations

### 6. Agentic 模式：把检索变成工具

把同一个检索器包装成工具。工具描述会告诉模型它返回什么，以及什么时候应该再搜一次：

<<< @/../projects/04-rag-pipeline/agentic.py#tool

循环就是前几个阶段手写的工具调用循环：追加 assistant 的回复，执行每个 `tool_use` 块，把**所有**结果放进**同一条** user 消息里发回去，遇到 `end_turn` 就停止。工具输入有错时，会返回 `is_error` 结果，程序不会崩溃。

<<< @/../projects/04-rag-pipeline/agentic.py#loop

离线时由 `RuleBasedLLM` 扮演模型：遇到有实际内容的问题就搜一次，遇到打招呼、闲聊就不检索。测试使用 `ScriptedLLM` 回放预设的响应，包括并行搜索、未知工具、`max_tokens` 和 `refusal`，不需要 API key 也能覆盖循环的每个分支。

## 可以尝试的实验

| 实验 | 观察什么 |
|---|---|
| `--chunk-size 20 --overlap 0` 对比 `--chunk-size 150` | 一种结果精确但内容零碎，另一种内容完整但夹杂无关信息 |
| 在 "E1234" 这类标识符和换了说法的问题上，对比 `--mode bm25` 与 `--mode vector` | 各自擅长什么；为什么换了说法后 TF-IDF 还是匹配不上 |
| 把 `Retriever` 里的 `rrf_k` 改成 1 和 1000 | 排第一的结果对融合顺序的影响有多大 |
| `--docs` | 简单按词数分块时，Markdown 表格和列表会带来什么问题 |
| 写 20 个已知答案分块的问题 | 测出每种模式的 recall@k，这就是你的第一个检索评估 |
| 用真实模型在 agentic 模式下，问一个包含两个小问的问题 | 它会搜一次还是搜好几次？ |

## 讨论问题

- 现在的生成器只能摘录原文。换成会用自己的话复述的真实 LLM 后，会出现哪些新问题？你怎么检查回答是否忠于原文？
- Agent 什么时候*不*应该检索？怎么测试它没有做多余的检索？
- 相邻的重叠分块经常会一起被检索出来。生成回答前应该把它们合并吗？
