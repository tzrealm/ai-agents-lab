# 项目：RAG 流水线（`04-rag-pipeline`）

> **一句话总结**：用几百行 Python 从零实现一条可以完全离线运行的检索增强问答流水线：带可引用 id 的重叠分块、BM25、TF-IDF 向量基线、基于倒数排名融合的混合检索，以及带引用的回答。随后把检索器变成一个 `search` 工具，由模型自己决定什么时候用它。

- **代码**：[`projects/04-rag-pipeline`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/04-rag-pipeline)
- **建议先读**：[RAG 基础](/zh/agents/rag-fundamentals)、[进阶检索](/zh/agents/advanced-retrieval)、[Agentic RAG 与记忆架构](/zh/agents/agentic-rag-memory)

## 你将构建什么

```mermaid
flowchart LR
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

整个项目不需要联网，也不需要 API key。默认的"生成器"是一个抽取式的替身：直接摘录和问题最匹配的句子；设置了 `ANTHROPIC_API_KEY` 后，改由 Claude 生成回答。

## 运行

```bash
cd projects/04-rag-pipeline
uv sync
uv run python main.py "How should an agent handle a failing tool?"
uv run python main.py --mode agentic "What is episodic memory?"
uv run python main.py --docs "What is a harness?"   # 改为索引本 wiki
uv run pytest
```

输出会列出每条命中结果的融合分数，以及它在两个检索器中各自的排名，方便你观察 BM25 和向量检索在哪里一致、在哪里分歧。

## 代码导读

### 1. 带重叠的分块

文档按词窗口切分，每个窗口和前一个窗口共享 `overlap` 个词，这样在某个边界被切断的句子，会在相邻分块里完整出现。分块 id 形如 `doc#n`，每次运行都稳定不变——回答引用的就是它。

<<< @/../projects/04-rag-pipeline/chunking.py#chunking

文档标题保存在每个分块上，并在建索引时拼到正文前面（`Chunk.indexed_text`）。这是上下文检索（Contextual Retrieval）思路的一个迷你版本：一句"It needs explicit stop conditions"本身很难被搜到，但如果它同时带上了所属文档的标题，就容易多了。

### 2. BM25

BM25 偏好这样的词：在当前分块中出现频繁、在整个语料中比较罕见，并且出现在较短的分块里。公式见 [RAG 基础](/zh/agents/rag-fundamentals)。

<<< @/../projects/04-rag-pipeline/bm25.py#bm25

### 3. 不需要下载模型的向量基线

真实系统会用神经网络嵌入模型把文本向量化。为了保持离线，这里使用 L2 归一化的 TF-IDF 向量：代码结构完全一样（向量化语料、向量化查询、按余弦相似度找最近邻），但它只能匹配共同出现的词。比较不同模式时要记住这个局限。

<<< @/../projects/04-rag-pipeline/vectors.py#vectors

### 4. 倒数排名融合

BM25 分数和余弦相似度不在同一个量纲上。RRF 完全不看分数，只看排名，所以不需要做任何归一化：

<<< @/../projects/04-rag-pipeline/hybrid.py#rrf

检索器同时查询两个索引，融合它们的候选列表，并记录每条结果在各检索器中的排名，用于展示：

<<< @/../projects/04-rag-pipeline/hybrid.py#hybrid

### 5. 来源与引用

检索到的分块被包在带 id 的标签里，系统提示词要求用 `[doc#n]` 的形式引用。因为 id 是结构化的，引用可以被程序自动检查：任何被引用但从未被检索到的 id 都是危险信号。

<<< @/../projects/04-rag-pipeline/rag.py#prompt

<<< @/../projects/04-rag-pipeline/rag.py#citations

### 6. Agentic 模式：把检索变成工具

同一个检索器被包装成工具。工具描述告诉模型它会返回什么，以及什么时候应该换个说法再搜一次：

<<< @/../projects/04-rag-pipeline/agentic.py#tool

循环就是前几个阶段的手写工具调用循环：追加 assistant 回合，执行每个 `tool_use` 块，把**所有**结果放进**同一条** user 消息里发回去，遇到 `end_turn` 就停止。错误的工具输入会变成一个 `is_error` 结果，而不是让程序崩溃。

<<< @/../projects/04-rag-pipeline/agentic.py#loop

离线时由 `RuleBasedLLM` 扮演模型：遇到有实际内容的问题就搜一次，遇到寒暄就不检索。测试使用 `ScriptedLLM` 精确回放预设的响应——并行搜索、未知工具、`max_tokens`、`refusal`——这样不需要 API key 也能覆盖循环的每个分支。

## 可以尝试的实验

| 实验 | 观察什么 |
|---|---|
| `--chunk-size 20 --overlap 0` 对比 `--chunk-size 150` | 精确但支离破碎 vs 完整但被稀释的命中结果 |
| 在 "E1234" 这类标识符和换了说法的问题上，对比 `--mode bm25` 与 `--mode vector` | 各自擅长什么；为什么 TF-IDF 仍然匹配不了同义改写 |
| 把 `Retriever` 里的 `rrf_k` 改成 1 和 1000 | 排第一的结果对融合顺序的影响有多大 |
| `--docs` | Markdown 表格和列表如何拖累朴素的词窗口分块 |
| 写 20 个已知答案分块的问题 | 测出每种模式的 recall@k——你的第一个检索评估 |
| 用真实模型在 agentic 模式下问一个两段式问题 | 它会搜一次还是搜好几次？ |

## 讨论问题

- 抽取式生成器只能摘录原文。一旦换成会改写措辞的真实 LLM，会出现哪些新的失败模式？你会如何检查忠实度？
- Agent 什么时候*不*应该检索？你会如何测试它没有过度检索？
- 相互重叠的相邻分块经常被一起检索出来。生成前应该把它们合并吗？
