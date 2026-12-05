# 多模态与实时 Agent

> **一句话总结**：多模态 Agent 不只会读文字，还能看、能听。有了视觉能力，Agent 能读截图、扫描件和图表。语音 Agent 必须在对话可接受的延迟内回应，所以要么用一个语音到语音的模型，要么把 STT → LLM → TTS 串起来。计算机操作 Agent 则在真实的图形界面上跑"截图 → 动作"循环。Agent 循环本身没变，变的是**每次观察的成本**、**延迟预算**，以及大得多的**攻击面**。

## 背景与动机

前面各阶段都默认输入是文字、输出也是文字。但现实世界里很多东西没有干净的 API：扫描的发票、只以像素形式存在的仪表盘、老旧的桌面软件、电话。能接收图像（有的还能接收音频）的模型，让 Agent 可以直接处理这些东西。

离开纯文本之后，有三件事变得不同：

1. **观察变贵了。**一张截图消耗的 token 远多于一段 JSON 工具结果，而一次较长的图形界面操作会产生成百上千张截图。
2. **时间变得关键。**Coding Agent 可以想一分钟，语音 Agent 停顿三秒听起来就像坏了。
3. **环境会"说话"。**屏幕上能看到的、通话里能听到的一切都是模型输入——包括攻击者埋进去的指令。

## 核心概念

### 视觉输入

大多数前沿对话模型都支持把图像作为内容块和文字放在一起。Agent 中的典型用法：

| 输入 | 典型任务 | 注意事项 |
|---|---|---|
| 截图 | 读取界面状态、找到按钮、检查渲染出的页面 | 小字号文字、分辨率限制、截图过时 |
| 文档（PDF、扫描件） | 提取字段、针对多页内容回答问题 | 表格和多栏排版；提取出的数字要核对 |
| 图表 | 描述趋势、读数 | 模型是从像素估算数值，并不精确 |
| 照片 | 检查商品、读标签 | 有歧义时，宁可请用户换个角度再拍，也别瞎猜 |

实践原则：按 API 建议的尺寸缩放图片（过大的图片反正也会被缩小），尽量裁剪到相关区域；如果存在文本来源（DOM、无障碍树（accessibility tree）、PDF 的文字层），优先用它——更便宜也更精确。只有像素是唯一可信来源时才用像素。

### 语音 Agent：两种架构

```mermaid
flowchart LR
    subgraph S2S["语音到语音"]
        A1[用户语音] --> M[实时模型]
        M --> A2[Agent 语音]
    end
    subgraph Chain["串联流水线"]
        B1[用户语音] --> STT[STT]
        STT --> LLM["LLM + 工具"]
        LLM --> TTS[TTS]
        TTS --> B2[Agent 语音]
    end
```

| | 语音到语音（Speech-to-Speech） | 串联 STT → LLM → TTS |
|---|---|---|
| 做法 | 一个模型直接输入音频、输出音频 | 三个组件，中间是文本 |
| 优点 | 更简单；能保留语气和韵律；环节更少 | 每一段可替换；有完整转写；方便插入策略检查和日志 |
| 缺点 | 对中间过程的可见性和控制力较弱 | 每多一跳就多一份延迟；转写时会丢掉语气 |
| 例子 | OpenAI Realtime API（浏览器端用 WebRTC，服务端用 WebSocket） | 任意 STT + 任意 LLM + 任意 TTS |

OpenAI 的语音 Agent 指南也是这样权衡的：语音到语音是只用一个模型的简单路线，串联路线则让你在每个环节都有更多控制。

### 延迟预算

人们期待对方在自然的对话间隙内回应。与其背一个固定数字，不如把整条链路的延迟拆开来做预算：

$$
T_{\text{回复}} = T_{\text{判断说完}} + T_{\text{STT}} + T_{\text{LLM 首 token}} + T_{\text{TTS 首段音频}} + T_{\text{网络}}
$$

有效的做法：

- **全程流式**：第一句话生成出来就开始 TTS，不要等完整答案。
- **快速判断说话结束（endpointing）**：判断用户已经*说完*，往往是最大的单项延迟。
- 在耗时的工具调用前先**垫一句话**（"我帮您查一下……"）。
- 对话层用**更小或更快的模型**，把重推理交给后台 Agent。

### 话轮转换与打断

实际的语音对话是全双工的：人会插话（打断，barge-in）。语音 Agent 需要：

- **语音活动检测（Voice Activity Detection，VAD）**或语义层面的话轮检测，判断用户这一轮什么时候结束。
- **打断处理**：立即停止播放，并在对话状态里记下用户实际听到了回复的多少——否则模型会以为自己说过一些用户根本没听到的话。
- **工具调用不冷场**：异步执行工具，同时让用户知道进展。

### 计算机操作与浏览器 Agent

计算机操作（Computer Use）Agent 像人一样操作图形界面：

```mermaid
flowchart LR
    G[目标] --> SS[截图]
    SS --> R[模型推理]
    R --> ACT["动作（点击/输入）"]
    ACT --> EXEC[harness 执行]
    EXEC --> SS
    R -->|完成| D[汇报结果]
```

两个文档比较完善的例子：

- **Anthropic computer use**：一个客户端工具。Claude 返回 `screenshot`、`left_click`、`type`、`key`、`scroll` 等动作，由*你的*应用在你控制的环境中执行，再把结果（通常是新截图）返回。Anthropic 自己不执行任何操作。这个工具已经迭代过多个版本，具体的工具类型名和支持的模型请以当前文档为准。
- **OpenAI Computer-Using Agent（CUA）**：2025 年 1 月发布，是 Operator 背后的模型。它把 GPT-4o 的视觉能力和经强化学习训练的推理能力结合起来，通过截图感知，用虚拟鼠标和键盘行动。OpenAI 公布了它在 OSWorld、WebArena 和 WebVoyager 上的结果，也指出它在陌生界面和精确文本编辑上仍不可靠。

图形界面 Agent 的设计选择：

| 选择 | 方案 A | 方案 B |
|---|---|---|
| 观察方式 | 截图（什么界面都适用） | DOM / 无障碍树（更便宜、更精确，仅限网页/应用） |
| 范围 | 虚拟机里的完整桌面 | 仅浏览器 |
| 动作 | 原始坐标 | 元素引用（选择器、ID） |

很多实用的浏览器 Agent 两者兼用：能拿到结构化页面数据时就用它，截图用于验证以及处理类似 canvas 的界面。

### 安全问题

图形界面和语音 Agent 继承了[安全](/zh/agents/security)一文中的所有风险，还多了新的：

- **通过像素的提示词注入（Prompt Injection）**：网页上、图片里或邮件中的文字都可能向 Agent 下指令。Anthropic 的文档明确提到这一点，并建议不要只依赖分类器。
- **过度操作**：一次点击就可能下单、发邮件或接受条款。对有后果的操作要求人工确认（见[人机协同](/zh/agents/human-in-the-loop)）。
- **凭证和个人数据**会出现在屏幕上；不要让密钥出现在模型的环境里。
- **语音特有的风险**：冒充与社会工程，以及录音需要告知和征得同意。

两家厂商的建议殊途同归：在权限最小的专用虚拟机或容器中运行（见[权限与沙箱](/zh/agents/permissions-sandboxing)），把网络访问限制在白名单内，不可逆操作前先确认，并监控每次运行。

## 代码示例

一个最小的"截图 → 动作"循环。`llm`、`take_screenshot`、`execute`、`is_risky` 和 `prune_old_images` 都是占位符；整体结构与 Anthropic 文档中描述的客户端工具循环一致。

```python
def computer_use_loop(goal, llm, take_screenshot, execute, max_steps=30):
    messages = [{"role": "user", "content": goal}]
    for _ in range(max_steps):
        reply = llm(messages, tools=["computer"])
        messages.append(reply)
        if not reply.tool_calls:                     # model is done
            return reply.text
        results = []
        for call in reply.tool_calls:
            if is_risky(call, take_screenshot()):        # e.g. clicking "Buy" or "Send"
                raise PermissionError("needs human approval")
            execute(call)                            # click / type / scroll in a sandboxed VM
            results.append({"id": call.id, "image": take_screenshot()})
        messages.append({"role": "user", "content": results})
        # Keep only the last few screenshots to control token cost
        prune_old_images(messages, keep_last=3)
    return "step budget exhausted"
```

## 常见误区

::: warning "计算机操作是万能的集成方式"
它对任何有屏幕的东西都适用，这正是它的吸引力。但它慢、每一步都贵，界面布局一变就容易出错。有 API、CLI 或 DOM 可用时就用它们。像素是兜底手段，不是默认选项。
:::

::: warning "语音就是文本加个 TTS"
延迟、判断说话结束和打断处理决定了用户体验。一个出色的文本 Agent，如果要好几秒才开口，或者总是抢话，作为语音 Agent 就没法用。
:::

::: warning "模型能从图表里读出精确数字"
视觉模型是从像素估算的。凡是重要的数字，要么拿到底层数据，要么用文本来源核对提取结果。
:::

## 讨论问题

- 对于"在网页应用里提交报销单"这样的任务，用 DOM 而不是截图，会得到什么、失去什么？
- 在串联的语音流水线里，你会把策略检查放在哪个位置？它会增加多少延迟？
- "用户听了一半就打断了"这件事，你会如何在对话历史中表示？
- 为什么提示词注入对计算机操作 Agent 的威胁比对纯文本 RAG Agent 更大？

## 参考资料

- Anthropic, [Computer use tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool)（文档）
- OpenAI, [Computer-Using Agent](https://openai.com/index/computer-using-agent/)（2025 年 1 月）
- OpenAI, [Realtime API 指南](https://developers.openai.com/api/docs/guides/realtime) 与 [Voice agents 指南](https://developers.openai.com/api/docs/guides/voice-agents)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
