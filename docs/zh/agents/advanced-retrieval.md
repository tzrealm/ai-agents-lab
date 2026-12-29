# 进阶检索

> **一句话总结**：RAG 出问题，多半是检索出了问题，而每种问题都有对应的解决办法。把关键词检索和向量检索结合起来（**混合检索**），用**倒数排名融合**合并结果；补上切分时丢掉的上下文（**上下文检索**）；检索前先把含糊的查询改清楚（**查询改写**、**HyDE**）；如果问题针对整个文档库，就用由实体和社区摘要构成的图（**GraphRAG**）；用**元数据过滤**缩小检索范围。每次只加一项，并用评估集衡量效果。

## 背景与动机

[RAG 基础](./rag-fundamentals)里的基础流水线（分块、向量化、取 top-k、生成）在演示中效果出奇地好，但用久了就会遇到几类典型问题：

| 问题类型 | 例子 | 对应技术 |
|---|---|---|
| 嵌入模型漏掉需要精确匹配的词 | "错误 `E1234` 是什么意思？" | 混合检索（BM25 + 向量） |
| 分块缺少上下文 | 分块里写着"营收增长 3%"，但没说是哪家公司、哪个季度 | 上下文检索 |
| 查询和答案的写法差别很大 | 聊了十轮之后问"它老是超时，为什么？" | 查询改写、HyDE |
| 问题针对整个文档库 | "这些报告的主要主题有哪些？" | GraphRAG |
| 主题对了，范围错了 | 答案来自旧版本，或来自另一个客户的数据 | 元数据过滤 |

这些技术都有代价，每一项都会增加延迟、成本或索引的复杂度。所以要先弄清楚你遇到的到底是哪种问题。判断时要靠检索评估（用标注过的问题测 recall@k），不能只看几条查询就下结论。

## 核心概念

### 混合检索与倒数排名融合

关键词检索（BM25）和向量检索各有短板：BM25 能准确找到标识符，但换个说法就找不到了；嵌入能找到意思相同、说法不同的内容，却分不清相近的精确字符串。两种都跑一遍再合并结果，通常比只用其中一种好。

难点在于合并：BM25 分数是没有上限的正数，余弦相似度在 $[-1, 1]$ 之间，而且每次查询的分数分布都不一样。要把它们相加，得先归一化，也就是换算到同一个尺度，而且合适的权重也不固定。

**倒数排名融合**（Reciprocal Rank Fusion，RRF，[Cormack, Clarke & Büttcher, 2009](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf)）只看排名、不看分数，避开了这个问题：

$$\text{RRF}(d) = \sum_{r \in R} \frac{1}{k + \text{rank}_r(d)}$$

其中 $R$ 是所有排名列表的集合，$\text{rank}_r(d)$ 从 1 开始计数，文档没有出现在某个列表里，这个列表给它加的分就是 0。常数 $k$ 用来减小前几名的优势；论文在预实验中把 $k$ 定为 60，并指出具体取多少影响不大。如果一篇文档在*两个*检索器里都排得比较靠前，合并后就会升到最前面，即使它在哪一边都不是第一名。

```mermaid
flowchart LR
    Q[查询] --> B[BM25 top-N]
    Q --> V[向量 top-N]
    B --> F["RRF (只看排名)"]
    V --> F
    F --> K[top-k 给 LLM]
    F -.-> R["重排序（可选）"]
    R -.-> K
```

### 上下文检索

切成分块后，上下文就丢了。比如一个分块写着"The company's revenue grew by 3% over the previous quarter"（公司营收比上季度增长 3%），但没说是哪家公司、哪个季度。如果问题里写明了公司和季度，BM25 和嵌入都没法把它和这个分块对上。

Anthropic 的[上下文检索（Contextual Retrieval）](https://www.anthropic.com/news/contextual-retrieval)（2024 年 9 月）在建索引时解决这个问题：对每个分块，把**整篇文档和该分块**一起交给 LLM，让它写一段简短的上下文，说明这个分块在整篇文档里讲的是什么。先把这段上下文（据原文，通常为 50–100 个 token）加到分块前面，再建索引，嵌入索引（"contextual embeddings"）和 BM25 索引（"contextual BM25"）**都**这样处理。

下面是 Anthropic 在自己的评估集上得到的结果，指标为 top-20 检索失败率（1 − recall@20）：

| 方案 | 失败率 | 降低幅度 |
|---|---|---|
| 标准嵌入 | 5.7% | — |
| 上下文嵌入 | 3.7% | 35% |
| 上下文嵌入 + 上下文 BM25 | 2.9% | 49% |
| ……再加重排序 | 1.9% | 67% |

原文还有两点实用提示。第一，有了提示词缓存（prompt caching），成本不会太高，因为每篇文档只需缓存一次，它的所有分块都能复用（他们估算，用 Claude 3 Haiku 处理，每百万文档 token 的一次性成本约为 1.02 美元）。第二，嵌入模型和数据集不同，提升幅度也不同，所以要自己做评估。原文也指出，知识库小于约 20 万 token 时，直接把全部内容放进提示词，可能比做检索更简单。

### 查询改造

直接拿用户的原话去检索，效果往往不好。检索前可以先处理一下：

- **改写**（rewriting）：把对话中的一句话改成不看上文也能懂的完整查询（"*它*为什么超时？"→"支付 webhook 为什么超时？"），展开缩写、修正错别字。Ma 等人（[2023](https://arxiv.org/abs/2305.14283)）把这个过程称为 *Rewrite-Retrieve-Read*，并专门训练了一个小型改写模型；实践中，一般先从写个提示词、调用一次 LLM 来改写开始。
- **拆分**（decomposition）：如果一个问题包含几个部分，就拆成几个子查询，分别检索。这已经接近 [Agentic RAG](./agentic-rag-memory) 了，也就是由 Agent 决定运行哪些子查询。
- **HyDE**（Hypothetical Document Embeddings，假设文档嵌入，[Gao et al., 2022](https://arxiv.org/abs/2212.10496)）：让 LLM *先写一个假设的答案*，把它向量化，再去找和它相近的真实文档。思路是：和问题相比，编出来的答案更像真正的答案；而编码器把文本压缩成向量时，往往会保留要点，丢掉编造的细节。论文报告，即使没有相关性标注，也不做专门训练（零样本），效果也很好。

这些方法都要在检索前多调用一次 LLM，会增加延迟，也多了一个可能出错的环节。用 HyDE 时尤其要注意：如果模型对你的领域本来就有错误的认识，检索也会跟着跑偏。

### GraphRAG

标准 RAG 检索的是和问题匹配的段落。但有些是**全局性问题**，在任何一个段落里都找不到完整答案，比如"这个数据集的主要主题是什么？"，标准 RAG 就很难答好。

微软的 GraphRAG（[Edge et al., 2024](https://arxiv.org/abs/2404.16130)）用了另一种索引：

1. 把文档库切分成文本单元（text unit）。
2. 用 LLM 抽取**实体、关系和事实陈述**（claims），形成一张知识图谱。
3. 对图做层次聚类，把联系紧密的实体分成一个个**社区**（community）（实现中使用 Leiden 算法）。
4. 让 LLM 从最底层的社区开始，逐层向上，为**每个社区预先生成摘要**。

查询时，**全局搜索**（global search）先根据各个社区摘要分别回答问题，得到一批部分答案，再汇总成最终答案。[GraphRAG 文档](https://microsoft.github.io/graphrag/)还介绍了**局部搜索**（local search，从问题中的实体出发，扩展到它们的邻居）、**DRIFT 搜索**（在局部搜索基础上加入社区信息）和**基础搜索**（basic search，即普通的 top-k 向量 RAG）。论文报告，文档库约有一百万 token 时，对于需要理解全局的问题，GraphRAG 的回答比常规 RAG 更全面、更多样。

代价是：建索引时要用 LLM 处理整个文档库，成本比给分块做向量化高得多，重建也慢得多。只有用户确实会问针对整个文档库的问题时，才值得用它。

### 元数据过滤

很多时候，要改进检索，最有效的办法是*缩小搜索范围*。给分块附上结构化元数据，比如来源、产品、版本、日期、语言、租户、访问权限，然后用它们来过滤：

- **前置过滤**（pre-filtering）：在相似度搜索之前缩小候选范围。结果精确，但如果过滤条件很严、只剩少量分块符合，某些 ANN 索引可能变慢或漏掉结果。
- **后置过滤**（post-filtering）：先取 top-N，再去掉不符合条件的结果。实现简单，但最后剩下的结果可能太少。

过滤条件可以来自应用本身，比如用户所属的租户和权限（这类条件一定要在代码里强制执行，不能只靠提示词要求模型遵守），也可以由 LLM 从查询中提取（"2024 年的文档里"→ `year = 2024`）。

### 先试哪一个

| 情况 | 从这里开始 |
|---|---|
| 大量标识符、编码、名称 | 混合检索 + RRF |
| 分块离开所在文档就看不懂 | 上下文检索（至少把标题、小节名拼到分块前） |
| 多轮对话或含糊的查询 | 查询改写 |
| 针对整个文档库的问题 | GraphRAG 或预先计算的摘要 |
| 多版本、多租户或有权限控制 | 元数据过滤 |
| recall@50 不错但 recall@5 很差 | 重排序 |

## 代码示例

RRF 和上下文检索建索引这一步，大致写法如下：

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

动手实践：[`04-rag-pipeline`](/zh/projects/04-rag-pipeline) 实现了 BM25、向量基线和 RRF，还在每个分块前面加上文档标题，这是补充上下文最简单的做法。把它扩展成完整的上下文检索，是项目建议的实验之一。

## 常见误区

::: warning "混合检索需要仔细调分数权重"
如果按分数加权合并，确实需要调权重，因为 BM25 分数和余弦分数的尺度不同。RRF 只用排名，不需要归一化，所以在开始调参数之前，先默认用它就很稳妥。
:::

::: warning "GraphRAG 是全面升级版的 RAG"
它解决的是另一类问题（理解整个文档库），而且索引成本高得多。如果只是要"找到能回答这个问题的那段话"，普通检索或混合检索通常就够了。GraphRAG 自己的文档里也保留了基础向量搜索模式，用来处理这类问题。
:::

::: warning "HyDE 和查询改写总是有用"
它们会多一次 LLM 调用，也可能带来新的错误：改写可能丢掉关键词，假设的答案可能让检索偏向看似合理、其实错误的内容。要用你自己的数据测一测。
:::

::: warning "只要告诉模型，它就会遵守访问控制"
权限必须写成检索过滤条件，在代码里强制执行。只要是检索出来的内容，都可能出现在回答里，靠提示词里的指令是防不住的，见[安全](./security)。
:::

::: warning "论文和博客里的数字，换成我的文档库也一样"
比如上下文检索能把失败率降低多少，这类结果是在特定的数据集、嵌入模型和参数设置下测出来的。可以参考它们决定先试什么，然后用你自己的评估集测量。
:::

## 讨论问题

- 从你熟悉的某个 RAG 系统里挑出十条失败的查询。它们分别属于上面问题类型表里的哪一行？
- 什么情况下你会选择按分数加权合并，而不是 RRF？
- 你会怎么判断用户问的是"局部"问题，还是"全局"到值得用 GraphRAG 的问题？
- 要正确回答"版本 3 改了什么？"，分块上需要哪些元数据？

## 参考资料

- Cormack, Clarke & Büttcher, [Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf), SIGIR 2009
- Anthropic, [Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval), 2024
- Gao et al., [Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496)（HyDE）, 2022
- Ma et al., [Query Rewriting for Retrieval-Augmented Large Language Models](https://arxiv.org/abs/2305.14283), 2023
- Edge et al., [From Local to Global: A Graph RAG Approach to Query-Focused Summarization](https://arxiv.org/abs/2404.16130), 2024
- Microsoft, [GraphRAG 文档](https://microsoft.github.io/graphrag/)
- Robertson & Zaragoza, [The Probabilistic Relevance Framework: BM25 and Beyond](https://www.nowpublishers.com/article/Details/INR-019), 2009
