# 深度研究 Agent

> **一句话总结**：深度研究（Deep Research）Agent 把一个问题变成一份带引用的报告。它会规划、搜索、阅读、发现缺口、再搜索，最后写出报告并附上来源。常见架构是：一个**规划者**拆解问题，多个**搜索者并行工作**，各自在独立的上下文里调查一个子问题，再由一个**综合者**撰写报告并标注引用。难点不在搜索 API，而在于知道什么时候该停，判断来源质量，并确保每条引用都真的支持对应的说法。

## 背景与动机

一次"搜索 + 回答"（经典的 [RAG](/zh/agents/rag-fundamentals)）适用于答案就在一两段文字里的情况。真正的研究问题不一样。比如"主流开源向量数据库在过滤和混合检索上有什么差异？"，要查很多次，顺着线索继续找，理清互相矛盾的来源，再整理成一篇长回答。换成人来做，可能要花好几个小时。

从 2024 年底开始，多家厂商推出了专门做这件事的产品，设计思路明显相似。它们很值得研究，因为深度研究几乎用到了这份学习路线中的所有内容：[Agent 循环](/zh/agents/agent-loop-react)、[Agentic RAG](/zh/agents/agentic-rag-memory)、[编排者-执行者](/zh/agents/orchestrator-evaluator)、[子 Agent](/zh/agents/subagents)、[上下文工程](/zh/agents/context-engineering)和[评估](/zh/agents/evaluating-agents)。

## 核心概念

### 循环

深度研究的核心，就是一个使用搜索工具的 Agent 循环：

1. **规划**：把问题拆成子问题，也可以先把计划给用户看。
2. **搜索**：发出查询。
3. **阅读**：打开看起来最有用的来源，提取内容。
4. **推理**：已经知道什么？哪里有冲突？还缺什么？
5. **重复**，直到该查的都查得差不多了，或者预算用完。
6. **综合**：写出结构清晰、带引用的报告。

### 架构

```mermaid
flowchart TD
    Q[用户问题] --> P[规划者]
    P --> S1[搜索者 1]
    P --> S2[搜索者 2]
    P --> S3[搜索者 3]
    S1 --> N[笔记与来源]
    S2 --> N
    S3 --> N
    N --> P
    P -->|足够了| W[综合者]
    W --> C[引用核查]
    C --> R[带引用的报告]
```

| 组件 | 职责 | 设计要点 |
|---|---|---|
| 规划者（主 Agent） | 拆解、分派、决定何时停止 | 把计划存入记忆；每一轮后调整 |
| 搜索者（执行者） | 各自调查一个子问题 | 独立的上下文窗口；返回精简后的发现和来源 URL，不返回原始网页 |
| 综合者 | 撰写报告 | 只看笔记，不看全部浏览历史 |
| 引用核查者 | 添加并核实引用 | 每个说法都要有来源，而且来源里确实是这么说的 |

把搜索者作为[子 Agent](/zh/agents/subagents) 运行，既能并行，又能让每个上下文窗口里的内容不会太多。主 Agent 只看摘要。

### 公开案例（依据官方发布内容）

| 产品 | 发布时间 | 官方介绍 |
|---|---|---|
| Google Gemini Deep Research | 2024 年 12 月 | 先起草一份多步研究计划，用户可以修改或批准；然后反复浏览网页，生成附有来源链接的报告 |
| OpenAI deep research | 2025 年 2 月 | 使用一个针对浏览和数据分析优化过的 o3 版本，在浏览和推理任务上用 RL 端到端训练；生成带引用的报告 |
| Anthropic Research（Claude） | 2025 年工程博客 | 多 Agent 系统：主 Agent 规划并启动多个并行子 Agent，最后由引用 Agent 附上来源 |

Anthropic 的文章 [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) 是目前对这种架构最详细的公开描述。其中的几条经验：

- 在他们内部的研究评估中，多 Agent 方案的表现好于单 Agent；在 BrowseComp 上，性能差异大部分可以用 token 用量来解释。多 Agent 系统消耗的 token 约为普通对话的 15 倍，所以只有任务价值足够高时才划算。
- 主 Agent 必须给子 Agent 明确的目标、输出格式和边界。任务交代得含糊，就会重复劳动。
- 早期版本会为简单问题启动太多子 Agent，没完没了地寻找根本不存在的来源，还偏爱为搜索排名（SEO）优化过的内容农场（批量生产低质量文章的网站），而不是权威来源。

OpenAI 的发布文章也列出了类似的局限：会编造事实、分不清权威信息和传闻、对自己有多大把握判断不准。

### 开源与学术系统

- [STORM](https://arxiv.org/abs/2402.14207)（Shao et al., 2024）用来写维基百科风格的文章：从多个角度提问，根据检索到的来源回答，先列大纲再写正文。
- [Search-R1](https://arxiv.org/abs/2503.09516) 这类用 RL 训练的搜索 Agent，会自己学习*什么时候*搜、搜*什么*，不用按照手写的循环执行（见 [Agent 训练](/zh/agents/agent-training)）。

### 评估的难点

长篇报告很难打分：

| 难点 | 为什么难 | 实用做法 |
|---|---|---|
| 没有唯一正确答案 | 好报告有很多种 | 让 LLM 评审（LLM-as-Judge）按评分标准打分：事实准确性、引用准确性、完整性、来源质量、效率 |
| 引用是否正确 | 需要逐条核对 | 抽取一部分说法，打开引用的来源，检查是否支持（用评审模型自动检查，再人工抽查） |
| 时效性 | 网络在变，答案也会跟着变 | 回归测试用固定的文档库；实时网络只用来做冒烟测试（快速确认基本功能正常） |
| 成本 | 每次运行都很贵 | 小而有代表性的评估集 |
| 用短答案题代替报告 | [BrowseComp](https://arxiv.org/abs/2504.12516) 等基准考的是很难找到、但答案可以验证的事实 | 适合看 Agent 能不能坚持搜下去，但看不出报告质量 |

Anthropic 提到，他们一开始只用了约 20 个来自真实使用场景的查询。早期每次改动的影响都很大，小评估集就够用。不过，人工测试还是发现了自动评估漏掉的问题，比如偏爱内容农场。

### 故障模式

| 故障 | 表现 | 应对办法 |
|---|---|---|
| **编造引用** | URL 根本不存在，或者来源是真的，但并不支持这个说法 | 只允许引用本次运行实际检索到的来源，并核实来源是否支持对应的说法 |
| **来源浅薄** | 引用很多，却都来自少数低质量或转载的网站 | 用简单规则判断来源质量，设置优先使用的域名；关键说法要有多个独立来源 |
| **过早停止** | 报告写得很有把握，却漏掉了明显该查的方面 | 根据计划列出检查清单，逐项确认；再加一轮评审 |
| **无休止搜索** | 为找一个不存在的东西耗光预算 | 步数、token 和时间预算；"没找到"也是有用的结论 |
| **上下文溢出** | 原始网页塞满主 Agent 的上下文 | 搜索者只返回精简后的笔记（见[上下文压缩](/zh/agents/context-compaction)） |
| **提示词注入** | 网页向 Agent 下指令 | 只把网页内容当数据，不当指令；不给研究 Agent 有副作用的工具（见[安全](/zh/agents/security)） |
| **过度自信** | 来源有冲突，报告却说得很肯定 | 要求综合者明确写出分歧和不确定的地方 |

## 代码示例

一个精简的编排者。`llm`、`search` 和 `fetch` 都是占位符。注意：搜索者会返回笔记和它实际读过的 URL，综合者只能引用这些 URL。

```python
from concurrent.futures import ThreadPoolExecutor

def research(question, llm, search, fetch, max_rounds=3):
    notes, sources = [], set()
    for _ in range(max_rounds):
        subqs = llm.plan(question, notes)            # [] means "coverage is enough"
        if not subqs:
            break
        with ThreadPoolExecutor() as pool:
            results = list(pool.map(lambda q: investigate(q, llm, search, fetch), subqs))
        for r in results:
            notes.append(r["summary"])
            sources.update(r["urls"])
    report = llm.write_report(question, notes, allowed_sources=sorted(sources))
    return verify_citations(report, sources)         # drop or flag unknown URLs

def investigate(subq, llm, search, fetch, k=3):
    hits = search(subq)[:k]
    pages = [fetch(h.url) for h in hits]             # untrusted data, never instructions
    return {"summary": llm.summarize(subq, pages), "urls": [h.url for h in hits]}
```

动手项目 [`06-research-assistant`](/zh/projects/06-research-assistant) 用编排者和评估者实现了这个模式的简化版。

## 常见误区

::: warning "来源越多，研究越好"
引用数量很容易凑出来。十个互相抄来抄去的网站，其实只算一个来源。要看来源的质量和独立性，而不是数量。
:::

::: warning "有引用，说法就有依据"
模型可能给某个说法配上真实的 URL，但那个页面根本没这么说。只有逐条核对，才能知道引用是否支持对应的句子。
:::

::: warning "做研究，多 Agent 总是更好"
问题范围很广时，并行子 Agent 有帮助，但 token 成本会成倍增加。问题范围较窄时，一个有好用搜索工具的单 Agent 往往更快、更便宜，准确度也不差。
:::

## 讨论问题

- 规划者怎么判断已经查得"足够"了？可以参考哪些信号？
- 为一份 2,000 词的研究报告设计评分标准。哪些项目可以放心交给 LLM 评审，哪些需要人来判断？
- 为什么通常不应该给研究 Agent 有副作用的工具？
- 网络内容一直在变，你会怎么给深度研究 Agent 做回归评估？

## 参考资料

- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) (2025)
- OpenAI, [Introducing deep research](https://openai.com/index/introducing-deep-research/) (2025)
- Google, [Gemini Deep Research 发布文章](https://blog.google/products/gemini/google-gemini-deep-research/) (2024)
- Shao et al., [Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models (STORM)](https://arxiv.org/abs/2402.14207) (2024)
- Wei et al., [BrowseComp: A Simple Yet Challenging Benchmark for Browsing Agents](https://arxiv.org/abs/2504.12516) (2025)
- Jin et al., [Search-R1](https://arxiv.org/abs/2503.09516) (2025)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
