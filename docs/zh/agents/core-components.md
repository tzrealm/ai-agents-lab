# Agent 的核心组成

> **一句话总结**：Agent = LLM + Context + Tools，由一个负责管理状态的控制循环来运行。模型负责做决定；上下文是它能看到的一切；工具是它采取行动的手段；循环（即 **Harness**，运行时框架）决定它可以做什么、什么时候停止。

## 背景与动机

Agent 表现不好时，往往不能只怪"模型太笨"。问题通常出在某个具体的部分：上下文缺了信息、工具让模型看不明白、没有停止条件。了解了各个组成部分，才能定位问题，也能明白学习路线后面各阶段讲的是哪一部分。

## 核心概念

### 全景图

```mermaid
flowchart TB
    subgraph H[Harness / 控制循环]
        M[LLM]
        C[上下文]
        S[状态与记忆]
    end
    U[用户目标] --> C
    C --> M
    M -->|调用工具| T[工具]
    T -->|结果| C
    T <--> E[环境]
    S <--> C
    M -->|最终回答| U
```

### 各组成部分

| 组成部分 | 是什么 | 回答什么问题 | 在哪个阶段深入 |
|---|---|---|---|
| **模型（LLM）** | 做决定的角色 | 下一步该做什么？目标达成了吗？ | 阶段 2 |
| **上下文（Context）** | 这一轮输入给模型的全部内容：系统提示词、目标、历史、工具结果、检索到的知识 | 模型此刻知道什么？ | 阶段 3（上下文工程） |
| **工具（Tools）** | 模型可以请求调用的函数：读取数据、执行操作 | Agent 能做什么、能看到什么？ | 阶段 2、5（MCP） |
| **状态与记忆（State & Memory）** | 需要保留的内容：一轮之内、多轮之间、多个会话之间 | 它记得什么？存在哪里？ | 阶段 3、4 |
| **控制循环（Harness）** | 运行循环的代码：执行工具、落实限制和权限、处理错误、决定什么时候停止 | 允许做什么？什么时候结束？ | 阶段 3、7、8 |
| **环境（Environment）** | 工具能接触到的外部世界：文件、API、数据库、浏览器 | 操作会影响到哪里？会得到什么反馈？ | 各阶段都会涉及 |

### 模型

所有决定都由模型来做：调用哪个工具、用什么参数、任务是否已经完成。模型越好，决定就做得越好，但它只知道上下文里有的内容，也只能通过你给它的工具来行动。

### 上下文

在每一轮里，Agent 能看到的只有上下文窗口里的内容，不在里面的东西对模型来说就不存在。窗口的容量也有限：工具结果越堆越多，旧内容就得做摘要或者丢掉。决定往里面放什么，就是**上下文工程**（阶段 3）。

### 工具

一个工具包括给模型看的名称、描述和参数 schema（参数的格式定义），以及调用时实际运行的代码。工具分两类：

- **信息类工具**：搜索、读文件、查询数据库。可以放心重试。
- **操作类工具**：发邮件、写文件、退款。会产生实际影响（副作用），需要更加小心。

模型靠阅读名称和描述来选择工具，所以写工具与其说像写代码，不如说更像写文档。

### 状态与记忆

- **上下文内（短期）**：当前上下文窗口里的对话历史。
- **外部（长期）**：Agent 通过工具读写的笔记、文件、向量库、数据库。

Lilian Weng 在 [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/) 中把 Agent 的能力概括为**规划、记忆和工具使用**，正好可以补充上面从结构出发的讲法。

### 控制循环（Harness）

[什么是 Agent](./what-is-an-agent) 里的循环看起来很简单，但在生产环境中，它要负责很多事：

- 设置停止条件，以及步数、时间和成本的预算
- 在有风险的工具运行前检查权限
- 把工具错误变成有用的反馈，而不是直接崩溃
- 记录每一步，方便回放和评估

阶段 7 会拆解 Claude Code 等真实的 Harness，看它们是怎么做的。

## 代码示例

把各组成部分对应到代码上：

```python
SYSTEM = "You are a support agent. Use tools to look things up; never guess order details."  # context

tools = {                                   # tools (information + action)
    "get_order": get_order,
    "issue_refund": issue_refund,
}
REQUIRES_APPROVAL = {"issue_refund"}        # harness policy

def run(goal, llm, max_steps=8):            # harness / control loop
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": goal}]          # state (in-context)
    for _ in range(max_steps):
        reply = llm(messages, tools=tools)                  # model
        messages.append(reply)
        if not reply.tool_calls:
            return reply.text
        for call in reply.tool_calls:
            if call.name in REQUIRES_APPROVAL and not ask_human(call):
                result = "Denied by user."
            else:
                result = tools[call.name](**call.arguments)  # environment
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    return "Stopped: step limit reached."
```

## 常见误区

::: warning "模型就是 Agent"
同一个模型，换一套上下文、工具和 Harness，做出来的 Agent 可能非常好用，也可能非常糟糕。Agent 的质量很大程度上取决于模型之外的工程。
:::

::: warning "更大的上下文窗口能解决记忆问题"
窗口更大确实有帮助，但成本和延迟仍然是限制，输入太长时模型也未必都能注意到。该放什么进去，还是得由你决定。
:::

## 讨论问题

- 挑一个你用过的 Agent，你会最先改进它的哪个部分？为什么？
- 你的工具里哪些属于"操作类工具"？它们需要哪些防护措施？
- 第 1 轮和第 20 轮的上下文里，分别应该放些什么？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)——见 "the augmented LLM" 一节
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
- Zero2Agent，[一个 Agent 系统的核心组成](https://onefly.top/zero2Agent/learn-agent-basic/03-core-components/index.html)
