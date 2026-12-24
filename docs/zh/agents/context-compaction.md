# 上下文压缩

> **一句话总结**：Agent 运行久了，上下文迟早会装不下。上下文压缩（Context Compaction）就是把历史缩短，让 Agent 能继续跑下去。通常先用成本低、丢信息少的方法，不够再用下一种：**清除旧的工具结果** → **给较早的轮次写摘要，最近几轮原样保留** → **带着结构化笔记重新开始**。每种方法都会丢东西，所以要事先决定哪些内容必须原样保留（任务、计划、关键事实），并用测试确认它们确实保留下来了。

## 背景与动机

[上下文、状态与记忆](./context-state-memory)中讲过：历史只增不减，而且每次调用都要重发。编程 Agent 读十个文件、跑几次测试，不到一小时就可能填满一个很大的上下文窗口。而且还没到上限，它就已经变慢、变贵，还会因为[上下文退化](./context-engineering)变得不那么可靠。

直接丢掉最早的消息是不行的：第一条消息通常就是任务本身，而且工具调用必须和它的结果成对出现。上下文压缩是一组技巧，*有选择地*缩短历史，同时保留 Agent 继续工作需要的信息。

## 核心概念

### 何时压缩

什么时候压缩，应该事先定好规则，而不是等报错了再压缩：

- **Token 阈值**：每次调用前估算历史大小，超过某个上限就压缩。这个上限要明显低于模型的窗口大小。
- **事件**：在适合告一段落的时候压缩，比如一个子任务完成后，或用户开始新话题时。
- **按需**：由用户或 Agent 主动要求，就像编程 Harness 里的 "compact" 命令。

判断要不要压缩时，用"约 4 个字符一个 token"粗略估算就够了；计费则要以 API 返回的 usage 或 token 计数接口为准。

### 四种技巧，按成本从低到高

```mermaid
flowchart TB
    A["超过阈值?"] -->|否| Z[调用模型]
    A -->|是| B[清除旧的<br/>工具结果]
    B --> C{"仍然超过?"}
    C -->|否| Z
    C -->|是| D[给旧轮次写摘要<br/>原样保留最近几轮]
    D --> Z
```

| 技巧 | 做什么 | 丢失什么 | 代价 |
|---|---|---|---|
| **裁剪（Trim）** | 丢掉最早的消息（保留任务） | 丢掉的内容全没了，而且不留痕迹 | 免费 |
| **清除工具结果** | 把旧工具结果的内容替换成占位符，保留调用本身 | 原始数据；Agent 可以重新调用工具 | 免费 |
| **写摘要（Summarize）** | 用一段摘要替换较早的轮次，最近几轮原样保留 | 摘要里没写到的细节 | 多一次模型调用（也可以用固定规则生成摘要） |
| **结构化笔记 / 重启** | 带着 Agent 平时记的笔记（计划、发现、进度日志），从全新的上下文开始 | 没有写下来的内容 | 取决于笔记记得够不够认真 |

**清除工具结果**往往是最好的第一步。工具输出通常占了历史的大部分，而 Agent 用完之后，很少再需要原始内容。Anthropic 的[上下文工程文章](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)把清除工具结果称为最轻量的压缩形式之一。

**写摘要**则需要判断哪些重要。好的摘要提示词会要求写清楚：做了哪些决定、了解到哪些事实（准确的数字、路径、名称）、哪里失败了和失败的原因、还有什么没做。同一篇文章建议，调提示词时先求全（可能重要的都写进来），再求精（删掉多余的）。

### 必须保留的内容

有些东西不能让写摘要的模型来决定去留：

| 原样保留 | 原因 |
|---|---|
| 原始任务 | 摘要会换一种说法，目标转述几次就容易走样 |
| 当前计划 / 待办列表 | Agent 靠它知道还剩什么没做（见[规划](./planning-reflection-loops)） |
| 最近几轮 | Agent 眼下正在用的信息，同时保证工具调用和结果成对完整 |
| 硬性约束 | "不许碰生产环境"、预算、用户偏好 |

在项目中，压缩器会把第一条消息改写成：*开头说明 + 原始任务（原文）+ 当前待办列表 + 摘要*，后面接上没有改动过的最近几轮。

### 保持消息结构合法

消息结构有两条规则，简单裁剪很容易违反：

1. **工具调用与结果配对**：`tool_result` 必须紧跟在包含对应 `tool_use` 的助手回复之后，从两者中间切开，请求就不合法了。
2. **角色交替**：历史中 user 和 assistant 轮次交替出现。

一个简单的解决办法是：选好切分位置，让保留的最近几轮以 **assistant** 消息开头，再把摘要放进它前面的一条 **user** 消息里。结果就是 `user(摘要)`、`assistant(...)`、`user(结果)`……既合法，又不会拆散任何一对。

### API 自带的功能

有些模型提供商已经能在服务端完成其中一部分工作。以 Anthropic 为例，文档中有：

- **[Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)**（beta）：在提示词到达模型之前按规则清除内容，例如 token 数超过触发阈值后，清除最旧的工具结果、保留最近几个，或者清除旧的 thinking 块。客户端仍保留完整历史。
- **[Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction)**（beta）：由 API 生成摘要，替换较早的轮次。可以由你主动要求，也可以在达到你设定的 token 阈值时自动执行，还可以选择保留最近几轮的原文。
- 客户端运行的 [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)：文档建议把它和 context editing 或 compaction 搭配使用，在清除内容之前，先把重要信息存进记忆文件。

这些功能还在 beta 阶段，变化很快，参数名和支持的模型请以最新文档为准。像项目中那样自己动手实现一遍，以后用现成的托管版本时，就更容易想清楚各种取舍。

### 取舍与常见问题

- **反复压缩（Thrashing）**：如果"摘要 + 保留的最近几轮"本身就接近阈值，每一步都会触发压缩。应该一次压到明显低于触发阈值（比如一半），或者少保留几轮。
- **缓存失效**：只要改动了前面的上下文，缓存的前缀就会失效。所以压缩次数要少，每次多压一些。Anthropic 的 context editing 文档也提到了这一点，并提供了"每次至少清除多少"的设置。
- **摘要失真**：给摘要再写摘要，内容会越来越不准。应该把新笔记合并进上一份摘要，而不是把旧摘要重新总结一遍；关键事实放进结构化笔记。
- **丢了却不知道**：Agent 不知道自己忘了什么。要在开头加一段说明，告诉它上下文已经压缩过，并保留相关工具，让它能重新读取原始内容。

## 代码示例

一个分两步的压缩器（根据项目中的 `memory.py` 简化）：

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
截断是直接丢掉信息，不留痕迹。压缩会尽量用更短的篇幅保留重要内容，并告诉 Agent 上下文压缩过。
:::

::: warning "好的摘要不会丢任何东西"
只要是摘要，就会丢信息。设计时要考虑到这一点：任务和计划原样保留，原始内容可以用工具重新读取，评估长时间运行时也要开着压缩来测。
:::

::: warning "压缩越晚越好"
等窗口快满了才压缩，Agent 其实已经在又贵、效果又差的上下文里工作了一段时间。应该在离上限还很远时就触发压缩。
:::

## 讨论问题

- 你的 Agent 在 30 步之前读过一个 2000 行的文件，之后又修改了它。之前读到的旧内容应该清除、写成摘要还是保留？为什么？
- 如何写一个自动化测试，验证摘要保留了"重要的东西"？
- 让 Agent 自己决定什么时候压缩，有哪些好处和坏处？
- 压缩和[会话恢复](./sessions-interrupts)如何配合：磁盘上应该保存完整历史，还是压缩后的历史？

## 参考资料

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025——关于压缩、笔记和清除工具结果的部分
- Anthropic 文档，[Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction) 与 [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)
- Anthropic 文档，[Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
