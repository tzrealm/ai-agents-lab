# 进阶检索

> **一句话总结**：RAG 的大多数失败其实是检索的失败，而每种失败都有针对性的解法。把关键词检索和向量检索结合起来（**混合检索**），用**倒数排名融合**合并结果；把分块被切出来时丢掉的上下文补回去（**上下文检索**）；在检索前改造含糊的查询（**查询改写**、**HyDE**）；面对整个语料层面的问题，使用由实体和社区摘要构成的图（**GraphRAG**）；用**元数据过滤**缩小检索范围。每次只加一项，并用评估集衡量效果。

## 背景与动机

[RAG 基础](./rag-fundamentals)里的基础流水线——分块、向量化、取 top-k、生成——在演示中效果出奇地好，到了真实场景却会以几种典型的方式失败：

| 失败类型 | 例子 | 对应技术 |
|---|---|---|
| 嵌入模型漏掉精确词 | "错误 `E1234` 是什么意思？" | 混合检索（BM25 + 向量） |
| 分块缺少上下文 | 分块里写着"营收增长 3%"——哪家公司？哪个季度？ | 上下文检索 |
| 查询长得不像答案 | 聊了十轮之后问"它老是超时，为什么？" | 查询改写、HyDE |
| 问题针对整个语料 | "这些报告的主要主题有哪些？" | GraphRAG |
| 主题对了，范围错了 | 答案来自旧版本，或来自另一个客户的数据 | 元数据过滤 |

这些技术都不是免费的，每一项都会增加延迟、成本或索引的复杂度。所以先确定你真正遇到的是哪种失败——靠检索评估（在标注过的问题上测 recall@k），而不是凭肉眼看几条查询。

## 核心概念

### 混合检索与倒数排名融合

关键词检索（BM25）和向量检索的失败方式不同：BM25 能精准命中标识符，但会漏掉同义改写；嵌入能捕捉同义改写，却会模糊精确字符串。两者同时跑、再合并结果，通常比单独使用任何一个都好。

难点在于合并：BM25 分数是没有上界的正数，余弦相似度落在 $[-1, 1]$ 之间，而且两者的分布随查询而变。直接相加需要先归一化，合适的权重也不固定。

**倒数排名融合**（Reciprocal Rank Fusion，RRF，[Cormack, Clarke & Büttcher, 2009](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf)）干脆只用排名，绕开了这个问题：

$$\text{RRF}(d) = \sum_{r \in R} \frac{1}{k + \text{rank}_r(d)}$$

其中 $R$ 是所有排名列表的集合，$\text{rank}_r(d)$ 从 1 开始计数，某个列表里没有出现的文档在该列表上贡献为 0。常数 $k$ 用来削弱最靠前几名的优势；论文在预实验中把 $k$ 定为 60，并指出具体取值并不关键。被*两个*检索器都排得比较靠前的文档会升到最前面，即使它在任何一边都不是第一名。

```mermaid
flowchart LR
    Q[查询] --> B[BM25 top-N]
    Q --> V[向量 top-N]
    B --> F["RRF (只看排名)"]
    V --> F
    F --> R[重排序]
    R --> K[top-k 给 LLM]
```

### 上下文检索

分块会剥离上下文。一个写着"The company's revenue grew by 3% over the previous quarter"的分块没有说明是哪家公司、哪个季度，所以无论 BM25 还是嵌入，都很难把它和一个点名了公司和季度的问题匹配起来。

Anthropic 的[上下文检索（Contextual Retrieval）](https://www.anthropic.com/news/contextual-retrieval)（2024 年 9 月）在建索引时解决这个问题：对每个分块，把**整篇文档和该分块**一起交给 LLM，让它写一段简短的上下文，说明这个分块在文档中的位置。这段上下文（据原文，通常为 50–100 个 token）被拼接在分块前面，然后**同时**用于构建嵌入索引（"contextual embeddings"）和 BM25 索引（"contextual BM25"）。

在 Anthropic 自己的评估集上报告的结果，指标为 top-20 检索失败率（1 − recall@20）：

| 方案 | 失败率 | 降低幅度 |
|---|---|---|
| 标准嵌入 | 5.7% | — |
| 上下文嵌入 | 3.7% | 35% |
| 上下文嵌入 + 上下文 BM25 | 2.9% | 49% |
| ……再加重排序 | 1.9% | 67% |

原文还有两点实用提示：提示词缓存（prompt caching）让这件事成本可控，因为每篇文档只需缓存一次、被它的所有分块复用（他们估算用 Claude 3 Haiku 一次性处理的成本约为每百万文档 token 1.02 美元）；另外，提升幅度因嵌入模型和数据集而异——所以要跑你自己的评估。原文也指出，对于小于约 20 万 token 的知识库，直接把全部内容放进提示词可能比做检索更简单。

### 查询改造

用户的原话往往不是一个好的检索查询。检索前先改造一下：

- **改写**（rewriting）：把对话中的一句话改成独立完整的查询（"*它*为什么超时？"→"支付 webhook 为什么超时？"），展开缩写、修正错别字。Ma 等人（[2023](https://arxiv.org/abs/2305.14283)）把这个过程称为 *Rewrite-Retrieve-Read*，并专门训练了一个小型改写模型；实践中，常见的起点是用提示词调用一次 LLM 来改写。
- **拆分**（decomposition）：把多部分组成的问题拆成若干子查询，分别检索。这已经接近 [Agentic RAG](./agentic-rag-memory)——由 Agent 决定运行哪些子查询。
- **HyDE**（Hypothetical Document Embeddings，假设文档嵌入，[Gao et al., 2022](https://arxiv.org/abs/2212.10496)）：让 LLM *先写一个假设的答案*，把它向量化，再去找与之相近的真实文档。思路是：一个假答案比问题本身更像真答案；而编码器的稠密"瓶颈"倾向于保留相关的要点、过滤掉编造的细节。论文报告了在没有相关性标注的情况下很强的零样本效果。

这些方法都会在检索前多一次 LLM 调用——增加延迟，也多了一个出错的环节。尤其是 HyDE，如果模型的先验知识不符合你的领域，它可能把检索带偏到模型"以为"的方向上。

### GraphRAG

标准 RAG 检索的是与问题相匹配的段落。面对答案不在任何单一段落里的**全局性问题**，它就力不从心了，比如"这个数据集的主要主题是什么？"

微软的 GraphRAG（[Edge et al., 2024](https://arxiv.org/abs/2404.16130)）构建了一种不同的索引：

1. 把语料切分成文本单元（text unit）。
2. 用 LLM 抽取**实体、关系和论断**，形成一张知识图谱。
3. 对图做层次聚类，得到若干**社区**（community）（实现中使用 Leiden 算法）。
4. 让 LLM 自底向上地为**每个社区预先生成摘要**。

查询时，**全局搜索**（global search）把问题分发到各个社区摘要上生成部分答案，再把它们汇总成最终答案。[GraphRAG 文档](https://microsoft.github.io/graphrag/)还介绍了**局部搜索**（local search，从问题中的实体出发，扩展到它们的邻居）、**DRIFT 搜索**（在局部搜索基础上加入社区信息）和**基础搜索**（basic search，即普通的 top-k 向量 RAG）。论文报告，在百万 token 量级语料的全局理解类问题上，GraphRAG 在回答的全面性和多样性上都优于常规 RAG。

代价是：建索引需要用 LLM 处理整个语料，成本远高于给分块做向量化，重建也慢得多。只有当用户确实会问语料层面的问题时，才值得用它。

### 元数据过滤

很多时候，最有效的检索改进是*少搜一点*。给分块附上结构化元数据——来源、产品、版本、日期、语言、租户、访问权限——然后按它过滤：

- **前置过滤**（pre-filtering）：在相似度搜索之前缩小候选集。结果精确，但遇到选择性很强的过滤条件时，某些 ANN 索引可能变慢或损失召回。
- **后置过滤**（post-filtering）：先取 top-N，再剔除不符合条件的结果。实现简单，但最后剩下的结果可能太少。

过滤条件可以来自应用本身（用户所属租户和权限——一定要在代码里强制执行，绝不能靠叮嘱模型），也可以由 LLM 从查询中抽取（"2024 年的文档里"→ `year = 2024`）。

### 先试哪一个

| 情况 | 从这里开始 |
|---|---|
| 大量标识符、编码、名称 | 混合检索 + RRF |
| 分块离开所在文档就看不懂 | 上下文检索（至少把标题、小节名拼到分块前） |
| 多轮对话或含糊的查询 | 查询改写 |
| 针对整个语料的问题 | GraphRAG 或预先计算的摘要 |
| 多版本、多租户或有权限控制 | 元数据过滤 |
| recall@50 不错但 recall@5 很差 | 重排序 |

## 代码示例

RRF 和上下文检索的索引步骤，骨架如下：

```python
def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)

def contextualize(document: str, chunk: str, llm) -> str:
    # Cache the document part of the prompt: it is identical for every chunk.
    context = llm(f"<document>{document}</document>\n<chunk>{chunk}</chunk>\n"
                  "Give a short context that situates this chunk within the document, "
                  "to improve search retrieval. Answer only with the context.")
    return f"{context}\n{chunk}"   # index THIS text in both BM25 and the vector store
```

动手实践：[`04-rag-pipeline`](/zh/projects/04-rag-pipeline) 实现了 BM25、向量基线和 RRF，并把文档标题拼接到分块前面，作为最简化的上下文补全。把它扩展成完整的上下文检索，是项目建议的实验之一。

## 常见误区

::: warning "混合检索需要仔细调分数权重"
加权分数融合确实需要，因为 BM25 和余弦分数的量纲不同。RRF 只用排名，不需要归一化——在调任何参数之前，它是一个稳健的默认选择。
:::

::: warning "GraphRAG 是全面升级版的 RAG"
它针对的是另一类问题（语料层面的整体理解），而且索引成本高得多。对于"找到能回答这个问题的那段话"这类需求，普通检索或混合检索通常就够了——GraphRAG 自己的文档里也保留了基础向量搜索模式来处理这类问题。
:::

::: warning "HyDE 和查询改写总是有用"
它们会多一次 LLM 调用，也会引入错误：改写可能丢掉关键的词，假设答案可能把检索引向看似合理但实际错误的内容。要在你自己的数据上测量。
:::

::: warning "只要告诉模型，它就会遵守访问控制"
权限必须作为检索过滤条件在代码里强制执行。任何被检索出来的内容都可能出现在回答里，提示词里的指令不是安全边界——见[安全](./security)。
:::

::: warning "论文和博客里的数字能直接迁移到我的语料上"
像上下文检索的失败率降低幅度这样的结果，是在特定的数据集、嵌入模型和参数设置下测出来的。用它们来决定先试什么，然后在你自己的评估集上测量。
:::

## 讨论问题

- 从你熟悉的某个 RAG 系统里挑出十条失败的查询。它们分别属于失败类型表里的哪一行？
- 什么情况下你会选择加权分数融合而不是 RRF？
- 你会如何判断用户的问题是否足够"全局"，值得上 GraphRAG？
- 要正确回答"版本 3 改了什么？"，分块上需要哪些元数据？

## 参考资料

- Cormack, Clarke & Büttcher, [Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf), SIGIR 2009
- Anthropic, [Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval), 2024
- Gao et al., [Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496)（HyDE）, 2022
- Ma et al., [Query Rewriting for Retrieval-Augmented Large Language Models](https://arxiv.org/abs/2305.14283), 2023
- Edge et al., [From Local to Global: A Graph RAG Approach to Query-Focused Summarization](https://arxiv.org/abs/2404.16130), 2024
- Microsoft, [GraphRAG 文档](https://microsoft.github.io/graphrag/)
- Robertson & Zaragoza, [The Probabilistic Relevance Framework: BM25 and Beyond](https://www.nowpublishers.com/article/Details/INR-019), 2009
