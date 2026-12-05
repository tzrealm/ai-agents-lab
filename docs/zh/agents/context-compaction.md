# 上下文压缩

> **一句话总结**：长时间运行的 Agent 迟早会撑满上下文，上下文压缩（Context Compaction）通过缩减历史让运行得以继续。通常按代价从低到高、破坏性从小到大的顺序进行：**清除旧的工具结果** → **总结较早的轮次，最近几轮原样保留** → **基于结构化笔记重新开始**。每种方法都会丢东西，所以要事先决定哪些内容必须原样保留（任务、计划、关键事实），并用测试确认它们确实保留下来了。

## 背景与动机

[上下文、状态与记忆](./context-state-memory)中讲过：历史只增不减，而且每次调用都要重发。一个读了十个文件、跑了几次测试的 Coding Agent，不到一小时就可能填满一个很大的上下文窗口。而早在触及硬上限之前，它就会变慢、变贵，并且由于[上下文腐化](./context-engineering)而变得不那么可靠。

你不能简单地丢掉最早的消息：第一条消息通常就是任务本身，而且工具调用必须和它的结果成对出现。上下文压缩就是一组*有意识地*缩减历史、同时保留 Agent 继续工作所需信息的技巧。

## 核心概念

### 何时压缩

压缩由策略触发，而不是由错误触发：

- **Token 阈值**：每次调用前估算历史大小，超过某个上限就压缩。这个上限要明显低于模型的窗口大小。
- **事件**：在自然的边界处压缩，比如一个子任务完成后，或用户开启新话题时。
- **按需**：由用户或 Agent 主动要求，就像 Coding 工具里的 "compact" 命令。

用"约 4 个字符一个 token"这样的粗略规则来估算，对触发条件来说足够了；计费则应以 API 返回的 usage 或 token 计数接口为准。

### 四种技巧，从便宜到昂贵

```mermaid
flowchart TB
    A["超过阈值?"] -->|否| Z[调用模型]
    A -->|是| B[清除旧的<br/>工具结果]
    B --> C{"仍然超过?"}
    C -->|否| Z
    C -->|是| D[总结旧轮次<br/>保留最近几轮]
    D --> Z
```

| 技巧 | 做什么 | 丢失什么 | 代价 |
|---|---|---|---|
| **裁剪（Trim）** | 丢掉最早的消息（保留任务） | 被丢掉的一切，不留痕迹 | 免费 |
| **清除工具结果** | 把旧工具结果的内容替换成占位符，保留调用本身 | 原始数据；Agent 可以重新调用工具 | 免费 |
| **总结（Summarize）** | 用一段摘要替换较早的轮次，最近几轮原样保留 | 摘要没有捕捉到的细节 | 多一次模型调用（或确定性摘要） |
| **结构化笔记 / 重启** | 基于 Agent 维护的笔记（计划、发现、进度日志）开启全新上下文 | 没有写下来的一切 | 取决于记笔记的纪律 |

**清除工具结果**往往是最好的第一步。工具输出通常占历史的大头，而 Agent 一旦据此行动，原始内容就很少再用到。Anthropic 的[上下文工程文章](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)把清除工具结果称为最轻量的压缩形式之一。

**总结**则需要判断力。好的总结提示词会要求保留：做出的决定、学到的事实（精确的数字、路径、名称）、失败了什么以及原因、还剩下什么要做。同一篇文章建议先针对召回率调优总结提示词（把可能重要的都捕捉到），再为精确度做删减。

### 必须保留的内容

有些东西不应该交给总结器去判断：

| 原样保留 | 原因 |
|---|---|
| 原始任务 | 摘要会转述，而被转述的目标会逐渐偏移 |
| 当前计划 / 待办列表 | 这是 Agent 对剩余工作的地图（见[规划](./planning-reflection-loops)） |
| 最近几轮 | Agent 的即时工作记忆，同时保证工具调用/结果成对完整 |
| 硬性约束 | "不许碰生产环境"、预算、用户偏好 |

在项目中，压缩器会把第一条消息重建为：*标记头 + 原始任务（原文）+ 当前待办列表 + 摘要*，后面接上未经改动的最近几轮。

### 保持消息结构合法

有两条结构规则会让朴素的裁剪失败：

1. **工具调用与结果配对**：`tool_result` 必须紧跟在包含对应 `tool_use` 的助手回复之后，在两者之间切断会产生非法请求。
2. **角色交替**：历史中 user 和 assistant 轮次交替出现。

一个简单的解决办法是：选择切分点时，让保留下来的尾部以 **assistant** 消息开头，并把摘要放在它前面的一条 **user** 消息里。结果就是 `user(摘要)`、`assistant(...)`、`user(结果)`……既合法，又不会拆散任何一对。

### API 层面的选项

一些模型提供商已经开始在服务端完成其中一部分工作。以 Anthropic 为例，文档中有：

- **[Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)**（beta）：在提示词到达模型之前按规则清除内容，例如在超过 token 触发阈值后清除最旧的工具结果、保留最近几个，或清除旧的 thinking 块。客户端仍保留完整历史。
- **[Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction)**（beta）：由 API 生成摘要来替换较早的轮次，可以在你发起请求时执行，也可以在达到你配置的 token 阈值时自动执行，并提供保留最近几轮原文的选项。
- 客户端运行的 [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)：文档建议把它和 context editing 或 compaction 搭配使用，以便在内容被清除之前，把重要信息存进记忆文件。

这些功能处于 beta 阶段，变化很快，参数名和支持的模型请以最新文档为准。像项目中那样亲手实现一遍，会让你在采用托管版本时更容易想清楚其中的取舍。

### 取舍与故障模式

- **抖动（Thrashing）**：如果"摘要 + 保留的尾部"本身就接近阈值，就会每一步都触发压缩。应该把历史压到明显低于触发点的目标值（比如一半），或者少保留几轮。
- **缓存失效**：对前面上下文的任何修改都会让缓存前缀失效。所以要压缩得少一些、每次多压一些。Anthropic 的 context editing 文档也提到了这一点，并为此提供了"每次至少清除多少"的设置。
- **摘要漂移**：对摘要再做摘要会逐渐失真。应该把新笔记合并进上一份摘要，而不是重新总结摘要文本；关键事实放进结构化笔记。
- **无声的丢失**：Agent 不知道自己忘了什么。加一个标记头说明上下文已被压缩，并保留相关工具，让它能重新读取原始来源。

## 代码示例

一个两阶段的压缩器（简化自项目中的 `memory.py`）：

```python
def maybe_compact(memory, threshold=4000, keep_recent=4, keep_results=2):
    if estimate_tokens(memory.messages) <= threshold:
        return None
    # Stage 1: clear all but the newest tool results; keep the calls themselves.
    results = [b for m in memory.messages if m["role"] == "user" and isinstance(m["content"], list)
               for b in m["content"] if b["type"] == "tool_result"]
    for block in results[:-keep_results]:
        block["content"] = "[Old tool result cleared. Re-run the tool if needed.]"
    if estimate_tokens(memory.messages) <= threshold:
        return "cleared"
    # Stage 2: fold older turns into a summary; the tail must start with an assistant turn.
    cut = max(1, len(memory.messages) - keep_recent)
    while cut < len(memory.messages) and memory.messages[cut]["role"] != "assistant":
        cut += 1
    memory.summary = summarizer.summarize(memory.messages[1:cut], previous=memory.summary)
    head = f"[Context compacted]\nOriginal task:\n{memory.task}\n\nSummary:\n{memory.summary}"
    memory.messages = [{"role": "user", "content": head}] + memory.messages[cut:]
    return "summarized"
```

项目中的测试会检查：触发条件、最近几轮是否原样保留、角色是否仍然交替、任务和待办列表是否保留下来。见 [`03-react-agent`](/zh/projects/03-react-agent)。

## 常见误区

::: warning "压缩就是截断"
截断会不留痕迹地丢掉信息。压缩则试图以更小的形式保留重要内容，并告诉 Agent 发生过压缩。
:::

::: warning "好的摘要不会丢任何东西"
所有摘要都有损。要为此做设计：任务和计划原样保留，原始来源可以通过工具重新读取，并且在开启压缩的情况下评估长时间运行的表现。
:::

::: warning "压缩越晚越好"
等到窗口快满了才压缩，意味着 Agent 已经在一个退化且昂贵的上下文里工作了一段时间。应该在远未到达上限时就触发。
:::

## 讨论问题

- 你的 Agent 在 30 步之前读过一个 2000 行的文件，之后又修改了它。那次旧的读取结果应该清除、总结还是保留？为什么？
- 如何写一个自动化测试，验证摘要保留了"重要的东西"？
- 让 Agent 自己决定何时压缩，有哪些利弊？
- 压缩和[会话恢复](./sessions-interrupts)如何配合：磁盘上应该保存完整历史，还是压缩后的历史？

## 参考资料

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025——关于压缩、笔记和清除工具结果的部分
- Anthropic 文档，[Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction) 与 [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)
- Anthropic 文档，[Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
