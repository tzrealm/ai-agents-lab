# 项目：07-mini-coding-agent

> **你将构建**：用纯 Python 实现一个最小的编程 Agent Harness（运行时框架）：文件和 shell 工具只能在工作区内操作，权限检查支持 allow / ask / deny 规则，会话日志用只追加的 JSONL 格式，可以据此恢复运行，另外还有简单的上下文压缩，以及步数和时间预算。一个按脚本行动的假模型会用它修复一个小仓库里的真实 bug，所以全程可以离线运行。

- **代码**：[`projects/07-mini-coding-agent`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/07-mini-coding-agent)
- **先读**：[什么是 Harness](/zh/agents/what-is-a-harness)、[权限、审批与沙箱](/zh/agents/permissions-sandboxing)、[会话日志、恢复与中断](/zh/agents/sessions-interrupts)
- **参考的案例**：[深入 Claude Code](/zh/agents/inside-claude-code)、[深入 OpenAI Codex CLI](/zh/agents/inside-codex-cli)

## 如何运行

```bash
cd projects/07-mini-coding-agent
uv sync
uv run python main.py    # offline demo, scripted fake model
uv run pytest            # offline tests, no API key
```

想试试真实模型：设置 `AGENT_PROVIDER=anthropic` 和 `ANTHROPIC_API_KEY`（可选 `AGENT_MODEL`，默认 `claude-opus-5-5`）。只在丢了也没关系的代码上这么做。

没有 API key？可以[用本地模型运行（Ollama）](/zh/projects/local-models)。

## 架构

```mermaid
flowchart TB
    D["demo.py<br/>仓库的临时副本"] --> A["agent.py 循环"]
    A --> LLM["llm.py<br/>假模型或 Anthropic"]
    A --> G["permissions.py"]
    G --> T["tools.py"]
    T --> W["workspace.py<br/>限制在工作区内的工具"]
    A --> S[("session.py<br/>JSONL 日志")]
    A --> C["compaction.py"]
    S --> C
```

| 文件 | 对应 Harness 的哪一部分 |
|---|---|
| `workspace.py` | 工具运行时 + 进程内的访问范围限制 |
| `tools.py` | 工具 schema 和分发器（能做什么） |
| `permissions.py` | 权限检查（允许做什么） |
| `session.py` | 会话日志、重建、崩溃修复 |
| `compaction.py` | 上下文管理器 |
| `agent.py` | Agent 循环、预算、用户插话、取消 |
| `llm.py` | Provider 适配器 |
| `demo.py` | 预设好的任务和配置 |

## Demo 任务

`sample_repo/stats.py` 有一个 bug：`mean()` 除以的是 `len(values) - 1`。`sample_repo/test_stats.py` 中的三个测试有两个失败。demo 会把这个文件夹复制到一个临时目录（仓库里已提交的文件不会被改动），然后分两个阶段运行：

1. 一个全新的 Agent，预算为 **3 次模型调用**：列出文件、读取 `stats.py`、运行测试，然后以 `max_steps` 状态停止。
2. 一个**新的** `Agent` 对象从 `session.jsonl` 恢复，修改 bug（因为 `edit_file` 对应 “ask” 规则，所以会先询问审批者），重新运行测试，然后结束。

预期输出（路径会不同）：

```text
Phase 1: start with a tight budget of 3 model calls
  model: Let me look at the repository.
  tool: list_files(.) -> ok: README.md
  tool: read_file(stats.py) -> ok: """A tiny module with a bug for the agent to fix."""
  model: Run the tests first to see the failure.
  tool: run_command(pytest -q) -> ok: exit code 1
  run_end: max_steps after 3 model calls

Phase 2: a fresh Agent object resumes from the JSONL log
  resume: rebuilt 7 messages from 12 events
  model: mean() divides by len - 1; it should divide by len.
  [approver] auto-approving edit_file(stats.py)
  tool: edit_file(stats.py) -> ok: Edited stats.py.
  tool: run_command(pytest -q) -> ok: exit code 0
  model: Fixed: mean() now divides by len(values). All tests pass.
  run_end: completed after 3 model calls
```

这个假模型只是几条简单规则，根据最后一次工具调用和结果决定下一步，所以在恢复或压缩之后也能继续工作：

<<< @/../projects/07-mini-coding-agent/demo.py#policy

## 代码讲解

### 1. 限制访问范围：先解析，再检查

模型给出的每个路径都要先解析成真实路径（处理掉 `..`，并找到符号链接指向的位置），结果必须在工作区根目录之内。要检查解析后的路径，而不是原来的字符串，才能防止通过符号链接跑到工作区外面。

<<< @/../projects/07-mini-coding-agent/workspace.py#confinement

编辑用的是字符串替换：原文必须完全一致，而且在文件里只出现一次，和 Claude Code 的 `Edit` 工具规则相同：

<<< @/../projects/07-mini-coding-agent/workspace.py#edit

### 2. 命令：白名单、不经过 shell、超时

模型选择的是命令的*名称*；实际运行什么由 Harness 决定。因为不经过 shell，`&&`、`|` 和 `>` 只会当作普通参数，不起特殊作用。

<<< @/../projects/07-mini-coding-agent/workspace.py#run_command

### 3. 权限检查

按 deny → ask → allow 的顺序检查，匹配到第一条就生效；都没匹配上就询问；需要询问（“ask”）但没有审批者时，一律拒绝（fail closed）。

<<< @/../projects/07-mini-coding-agent/permissions.py#gate

<<< @/../projects/07-mini-coding-agent/demo.py#gate_config

### 4. 循环

每轮循环开始时检查预算，每次调用模型前加入用户的插话，一轮中的所有工具结果放进一条 user 消息。

<<< @/../projects/07-mini-coding-agent/agent.py#loop

每次工具调用都要经过权限检查，检查结果会和这次调用记录在一起：

<<< @/../projects/07-mini-coding-agent/agent.py#run_tool

### 5. 会话日志与恢复

<<< @/../projects/07-mini-coding-agent/session.py#log

<<< @/../projects/07-mini-coding-agent/session.py#rebuild

<<< @/../projects/07-mini-coding-agent/agent.py#resume

### 6. 压缩

当消息的 JSON 大小超过 `max_context_chars` 时，Agent 会保留任务，加入一段摘要，再保留最近的几条消息。保留的部分从一条 assistant 消息开始，这样每个 `tool_result` 都能找到对应的 `tool_use`。压缩也会作为一个事件写进日志，回放时用的是同一个函数：

<<< @/../projects/07-mini-coding-agent/compaction.py#apply

### 7. 可选的真实模型

<<< @/../projects/07-mini-coding-agent/llm.py#anthropic

## 测试覆盖了什么

| 测试文件 | 检查内容 |
|---|---|
| `test_workspace.py` | 拒绝用 `..`、绝对路径和符号链接访问工作区外；编辑时原文只能匹配一处；白名单；参数检查；shell 语法不起作用；超时 |
| `test_permissions.py` | 规则解析；deny 优先于更具体的 allow；ask 优先于 allow，并会询问审批者；没有审批者时一律拒绝 |
| `test_session.py` | 重新打开后仍然只追加写入；最后一行没写完整时的处理；补上缺少结果的工具调用；插话和压缩的回放；用日志能回放出完全一致的最终上下文；取消时，每个工具调用都会有对应的结果 |
| `test_end_to_end.py` | demo 在临时副本中修复 bug，`sample_repo/` 保持不变；权限检查会阻止修改测试；在工具调用中途模拟崩溃后能恢复 |

`pyproject.toml` 设置了 `testpaths = ["tests"]`，所以运行项目自己的测试时，不会包含故意失败的 `sample_repo/test_stats.py`。

## 练习

1. 从 deny 列表中移除 `edit_file(test_*)`，写一个通过修改测试来“修复” bug 的假模型。哪个测试能发现它？
2. 在 `run_demo` 中设置 `max_context_chars=1500`，阅读日志中的 `compaction` 事件。假模型还能完成任务吗？为什么？
3. 把 `auto_approver` 换成一个调用 `input()` 的审批者，然后拒绝这次编辑。模型会看到什么？
4. 增加一个 `--fork` 选项：把一个日志的前 N 个事件复制到新文件中，并从那里恢复。
5. 在容器中运行 `run_command`（`docker run --rm -v <workspace>:/w -w /w python:3.12 …`），同时让文件工具留在宿主机上。需要防范的风险会有什么变化？

## 安全说明

访问范围限制和白名单都运行在 Agent 自己的进程里，只能防失误，防不住攻击者。`pytest` 会执行工作区里的代码，所以恶意仓库可以借它运行任何东西。见[项目 README](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/07-mini-coding-agent#safety-notes) 和[权限、审批与沙箱](/zh/agents/permissions-sandboxing)。
