# Agent 的核心组成

> **一句话总结**：Agent = LLM + Context + Tools，由一个管理状态的控制循环驱动。模型负责决策；上下文是它能看到的一切；工具是它行动的方式；循环（即 **Harness**）决定它被允许做什么、何时停止。

## 背景与动机

Agent 表现不好时，"模型太笨"很少是全部原因。问题通常出在某个具体组件上：上下文缺失、工具令人困惑、没有停止条件。了解各个组成部分，才能定位问题，也能看清学习路线后续各阶段分别在解决什么。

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
| **模型（LLM）** | 决策者 | 下一步该做什么？目标达成了吗？ | 阶段 2 |
| **上下文（Context）** | 本轮模型输入中的一切：系统提示词、目标、历史、工具结果、检索到的知识 | 模型此刻知道什么？ | 阶段 3（上下文工程） |
| **工具（Tools）** | 模型可以请求调用的函数：读取数据、执行操作 | Agent 能做什么、能看到什么？ | 阶段 2、5（MCP） |
| **状态与记忆（State & Memory）** | 持久保留的内容：轮次内、跨轮次、跨会话 | 它记得什么？存在哪里？ | 阶段 3、4 |
| **控制循环（Harness）** | 运行循环的代码：执行工具、实施限制和权限、处理错误、决定何时停止 | 允许做什么？何时结束？ | 阶段 3、7、8 |
| **环境（Environment）** | 工具作用的外部世界：文件、API、数据库、浏览器 | 操作落在哪里？会返回什么反馈？ | 贯穿始终 |

### 模型

模型做出所有决策：调用哪个工具、用什么参数、是否已经完成。更好的模型能做出更好的决策，但模型只知道上下文里有的东西，也只能通过你给它的工具来行动。

### 上下文

上下文窗口就是 Agent 在这一轮的全部工作世界，不在里面的东西对模型来说就不存在。它的容量也有限：随着工具结果越堆越多，旧内容必须被总结或丢弃。决定放进去什么，就是**上下文工程**（阶段 3）。

### 工具

工具由三部分组成：供模型阅读的名称、描述和参数 schema，以及被调用时实际运行的代码。工具分两类：

- **信息类工具**：搜索、读文件、查询数据库——可以安全重试。
- **操作类工具**：发邮件、写文件、退款——有副作用，需要更加小心。

模型是通过阅读工具的名称和描述来选择工具的，所以写工具更像是写文档，而不只是写代码。

### 状态与记忆

- **上下文内（短期）**：当前上下文窗口里的对话历史。
- **外部（长期）**：Agent 通过工具读写的笔记、文件、向量库、数据库。

Lilian Weng 在 [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/) 中把 Agent 的能力概括为**规划、记忆和工具使用**，可以和上面的结构视角互相补充。

### 控制循环（Harness）

[什么是 Agent](./what-is-an-agent) 里的循环看起来很简单，但在生产环境中它承担了很多职责：

- 停止条件，以及步数、时间、成本预算
- 危险工具运行前的权限检查
- 把工具错误转化成有用的反馈，而不是直接崩溃
- 记录每一步，方便回放和评估

阶段 7 会拆解 Claude Code 等真实的 harness，看它们是怎么做的。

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
同一个模型，因上下文、工具和 harness 的不同，可能成为非常出色或非常糟糕的 Agent。Agent 的质量很大程度上取决于模型之外的工程。
:::

::: warning "更大的上下文窗口能解决记忆问题"
更大的窗口有帮助，但成本、延迟以及模型对超长输入的注意力仍然是限制。你仍然需要决定放进去什么。
:::

## 讨论问题

- 对于你用过的某个 Agent，你会最先改进哪个组成部分？为什么？
- 你的工具里哪些属于"操作类工具"？它们需要什么防护措施？
- 第 1 轮和第 20 轮的上下文里，分别应该放些什么？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)——见 "the augmented LLM" 一节
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
- Zero2Agent，[一个 Agent 系统的核心组成](https://onefly.top/zero2Agent/learn-agent-basic/03-core-components/index.html)
