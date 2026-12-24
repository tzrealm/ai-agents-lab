# Agent 团队与通信协议

> **一句话总结**：如果多个 Agent 是平等协作，而不是"主 Agent + 子 Agent"的上下级关系，就需要专门的协调机制：供大家认领工作的**共享任务板**（Shared Task Board）、格式固定的**消息传递**（Message Passing）、转移对话控制权的**交接**（Handoff），以及跨组织使用的标准协议，如 **A2A**。如果它们并行修改同一个代码库，每个 Agent 都需要自己**隔离的工作区**（例如每个 Agent 一个 git worktree）。难就难在协调，要像设计 API 一样认真设计。

## 背景与动机

[子 Agent](./subagents) 是上下级关系：主 Agent 派出一个任务，然后等结果。很多场景这样就够了，但有些工作不适合：

- 一段**客服对话**，需要从分诊 Agent（负责判断问题该转给谁）转给账单专员 Agent，之后由后者直接和用户交流。
- 一个**编程 Agent 团队**，每个 Agent 负责一个模块，需要互相通知"我改了你依赖的那个接口"。
- 一家公司的 Agent 需要请**另一家公司**的 Agent 做事，而双方都看不到对方的内部实现。

这些场景都需要让 Agent 能共享状态、互相对话。用到的其实是分布式系统里的老办法：工作队列、邮箱、接口约定、隔离，只是用在了 LLM Agent 上。

## 核心概念

### 四种协调方式

| 方式 | 谁掌握控制权 | 通过什么共享状态 | 例子 |
|---|---|---|---|
| **编排者 / 子 Agent** | 始终是主 Agent | 任务描述传入，结果传出 | [编排者-执行者](./orchestrator-evaluator) |
| **交接** | 在 Agent 之间依次传递 | 对话历史 | 分诊 → 退款 Agent |
| **共享任务板** | 每个 Agent 自己认领工作 | 带状态和依赖的任务列表 | 编程 Agent 团队 |
| **消息传递 / 协议** | 每个 Agent 各自独立 | 结构化消息 | 服务之间的 A2A |

### 共享任务板

任务板是一个供 Agent 读写的工作队列。每个任务有 id、描述、**状态**、**负责人**（owner）和**依赖**。

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Blocked: 有未完成依赖
    Blocked --> Pending: 依赖完成
    Pending --> InProgress: Agent 认领
    InProgress --> Completed: Agent 完成
    InProgress --> Pending: Agent 放弃
    Completed --> [*]
```

难点和任何并发系统一样：

- **原子认领**：两个 Agent 不能抢到同一个任务。可以用锁、数据库事务，或 compare-and-set（先比较再更新）。
- **依赖**：前置任务完成之前，任务保持阻塞。
- **负责人失联**：Agent 崩溃或提前停下，任务就会一直停在"进行中"。需要加超时，或由一个监督者重新分配。
- **任务大小**：太小，时间都花在协调上；太大，Agent 会长时间自己做，不同步进度。

Claude Code 的实验性功能 [Agent 团队（agent teams）](https://code.claude.com/docs/en/agent-teams)是一个具体例子。一个会话担任**团队负责人**（team lead）；**队友**（teammates）是独立的 Claude Code 实例，各自有自己的上下文窗口。它们通过**共享任务列表**（任务状态为待处理、进行中或已完成，并且可以依赖其他任务）和**邮箱**（mailbox，用于 Agent 之间直接发消息）来协调。认领任务时使用文件锁，防止两个队友认领同一个任务。文档建议从 3–5 个队友开始，提醒 token 成本会随队友数量增长，还建议在拆分工作时，让每个队友负责不同的一组文件。

### 消息传递与结构化协议

让 Agent 之间用自由文本聊天，上手容易，但不可靠。要像对待 API 一样对待 Agent 消息：

- **消息带类型**：用 `{"type": "task_result", "task_id": "...", "status": "done", "summary": "...", "artifacts": [...]}`，不要用一段文字描述。
- **意图明确**：请求、响应、状态更新、关闭请求，每种都有自己的 schema。
- **校验**：收到格式错误的消息就直接拒绝，不要留给下一个模型去猜。
- **信任**：来自另一个 Agent 的消息**只是输入，不代表授权**。Claude Code 的文档指出，队友发来的消息不能代替用户回应权限提示。任何系统都应该遵守同样的原则（参见[安全](./security)）。

### 交接

**交接**是把对话本身转给另一个 Agent。在 [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/handoffs/) 中，交接以**工具**的形式提供给模型：交接给名为 "Refund Agent" 的 Agent，就会变成一个叫 `transfer_to_refund_agent` 的工具。模型调用它之后，对话就由接收方 Agent 接手。

```python
from agents import Agent, handoff

billing_agent = Agent(name="Billing agent")
refund_agent = Agent(name="Refund agent")

triage_agent = Agent(
    name="Triage agent",
    handoffs=[billing_agent, handoff(refund_agent)],
)
```

默认情况下，接收方 Agent 能看到**完整的历史对话**。SDK 允许你用 `input_filter` 改变这一点（例如从历史中去掉工具调用），用 `input_type` 附加结构化元数据，用 `on_handoff` 运行回调。如果你想让专家 Agent 帮忙，但*不想*交出控制权，文档推荐改用"把 Agent 当作工具"（`Agent.as_tool`）。

```mermaid
flowchart LR
    U[用户] --> T[分诊 Agent]
    T -->|transfer_to_<br/>refund_agent| R[退款 Agent]
    T -->|transfer_to_<br/>billing_agent| B[账单 Agent]
    R --> U2[回复用户]
    B --> U2
```

### A2A：跨团队、跨组织的 Agent

[MCP](./mcp) 把 Agent 连接到**工具和数据**。**Agent2Agent（A2A）协议**则把 Agent 连接到**其他 Agent**，它们可能来自不同团队，用的框架也不同。A2A 把每个 Agent 都当作黑盒：不共享记忆、工具或内部逻辑。Google 于 2025 年 4 月发布 A2A，2025 年 6 月转入 Linux 基金会；[官方网站](https://a2a-protocol.org/latest/)目前将其列为 Agentic AI Foundation 的一部分，并介绍了 A2A v1.0 规范及多种语言的 SDK。

以下核心概念来自 [A2A 关键概念页](https://a2a-protocol.org/latest/topics/key-concepts/)：

| 概念 | 含义 |
|---|---|
| **Agent Card** | JSON 元数据：身份、端点 URL、能力、技能、认证要求 |
| **Task（任务）** | 一项有状态的工作，有 id 和生命周期，用于要运行很久或需要多轮的工作 |
| **Message（消息）** | 一轮通信，角色为 `user` 或 `agent` |
| **Part（内容块）** | 消息或产物中的内容：文本、原始字节、URL 或结构化数据 |
| **Artifact（产物）** | 任务交付的结果，由若干 Part 组成，可以流式传输 |

通信走 HTTP(S)，消息内容采用 JSON-RPC 2.0 格式。长任务的进度可以通过轮询、流式传输（Server-Sent Events）或向 webhook 推送通知来获取。

### 并行 Agent 的隔离

多个 Agent 并行**写入**时，需要各自独立的工作区，否则会互相覆盖修改。可选的办法由轻到重有：

| 隔离方式 | 防范什么 | 代价 |
|---|---|---|
| 规定每个文件由谁负责 | 两个 Agent 改同一个文件 | 只靠自觉，容易违反 |
| **每个 Agent 一个 git worktree** | 工作区里互相冲突的修改 | 成本低；每个分支一个工作目录，之后再合并 |
| 每个 Agent 一个容器 / 虚拟机 | 进程、端口、依赖冲突 | 更重，启动更慢 |

```bash
# One branch and directory per agent; they share the same .git object store
git worktree add ../feature-auth -b agent/auth
git worktree add ../feature-billing -b agent/billing
# ...agents work in parallel, then you review and merge each branch
git worktree remove ../feature-auth
```

Claude Code 直接支持这种做法：子 Agent 的定义可以设置 `isolation: worktree`，让它在独立的 git worktree 中运行；文档也介绍了如何在 [worktree](https://code.claude.com/docs/en/worktrees) 中运行多个会话。隔离之后，冲突会推迟到**合并时**才出现，看得见，也方便审查，不会在任务进行中不知不觉地发生。关于运行不可信代码，参见[权限与沙箱](./permissions-sandboxing)。

## 代码示例

一个最小的线程安全任务板，支持原子认领和依赖。任何"Agent 团队"的核心都是它。

```python
import threading
from dataclasses import dataclass, field

@dataclass
class Task:
    id: str
    description: str
    deps: set[str] = field(default_factory=set)
    state: str = "pending"          # pending | in_progress | completed
    owner: str | None = None

class TaskBoard:
    def __init__(self, tasks: list[Task]) -> None:
        self.tasks = {t.id: t for t in tasks}
        self._lock = threading.Lock()

    def claim_next(self, agent: str) -> Task | None:
        """Atomically claim the first unblocked pending task."""
        with self._lock:
            for task in self.tasks.values():
                deps_done = all(self.tasks[d].state == "completed" for d in task.deps)
                if task.state == "pending" and deps_done:
                    task.state, task.owner = "in_progress", agent
                    return task
            return None

    def complete(self, task_id: str, agent: str) -> None:
        with self._lock:
            task = self.tasks[task_id]
            if task.owner != agent:
                raise PermissionError(f"{agent} does not own {task_id}")
            task.state = "completed"
```

每个 Agent 运行一个循环：`claim_next` → 在自己的上下文（和自己的 worktree）中完成工作 → `complete` → 重复，直到没有剩余任务。

## 常见误区

::: warning "让 Agent 们自由聊天，它们就会自己组织起来"
没有规则的 Agent 对话往往会跑偏、重复劳动，或者停滞不前。真正好用的团队都有任务板、明确的分工规则，还有一个负责人或监督者来解决冲突。
:::

::: warning "A2A 会取代 MCP"
两者解决的是不同问题：MCP 把 Agent 连接到工具和数据，A2A 把 Agent 连接到 Agent。很多系统两者都用。
:::

::: warning "交接和子 Agent 是一回事"
子 Agent 把结果返回给调用者，控制权始终在调用者手里。交接则把对话交给另一个 Agent，之后由它直接和用户交流。
:::

::: warning "有了 worktree，并行修改就安全了"
worktree 能防止 Agent 在任务进行中互相覆盖文件，但防不住**语义**冲突：两个分支各自都没问题，合并后却出错。合并时仍然需要测试和审查。
:::

## 讨论问题

- 为"我改了另一个 Agent 依赖的接口"设计一个消息 schema。接收方需要哪些字段？
- 如果某个任务的负责人已经 10 分钟没有动静，应该怎么处理这个任务？
- 对于客服机器人，什么时候你会选择交接，而不是"把 Agent 当作工具"？
- 让你的 Agent 把任务交给外部 Agent 之前，你希望从 A2A Agent Card 里看到哪些信息？

## 参考资料

- Claude Code 文档，[Orchestrate teams of Claude Code sessions](https://code.claude.com/docs/en/agent-teams)（实验性功能）
- Claude Code 文档，[Create custom subagents](https://code.claude.com/docs/en/sub-agents) 与 [worktrees](https://code.claude.com/docs/en/worktrees)
- OpenAI Agents SDK，[Handoffs](https://openai.github.io/openai-agents-python/handoffs/)
- [A2A Protocol](https://a2a-protocol.org/latest/) 与 [Key concepts](https://a2a-protocol.org/latest/topics/key-concepts/)
- Linux Foundation，[Linux Foundation Launches the Agent2Agent Protocol Project](https://www.linuxfoundation.org/press/linux-foundation-launches-the-agent2agent-protocol-project-to-enable-secure-intelligent-communication-between-ai-agents)（2025 年 6 月）
- Git 文档，[git-worktree](https://git-scm.com/docs/git-worktree)
