# 项目：07-mini-coding-agent

> **你将构建**：用纯 Python 实现一个最小的编程 Agent Harness（运行时框架）：限制在工作区内的文件和 shell 工具，带 allow / ask / deny 规则的权限闸门，支持恢复的只追加 JSONL 会话日志，简单的上下文压缩，以及步数和时间预算。一个脚本化的假模型驱动它修复一个小仓库里的真实 bug，所以一切都可以离线运行。

- **代码**：[`projects/07-mini-coding-agent`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/07-mini-coding-agent)
- **先读**：[什么是 Harness](/zh/agents/what-is-a-harness)、[权限、审批与沙箱](/zh/agents/permissions-sandboxing)、[会话日志、恢复与中断](/zh/agents/sessions-interrupts)
- **所模仿的案例**：[深入 Claude Code](/zh/agents/inside-claude-code)、[深入 OpenAI Codex CLI](/zh/agents/inside-codex-cli)

## 如何运行

```bash
cd projects/07-mini-coding-agent
uv sync
uv run python main.py    # offline demo, scripted fake model
uv run pytest            # offline tests, no API key
```

想试试真实模型：设置 `AGENT_PROVIDER=anthropic` 和 `ANTHROPIC_API_KEY`（可选 `AGENT_MODEL`，默认 `claude-opus-5-5`）。只在可以随便丢弃的代码上这么做。

## 架构

```mermaid
flowchart TB
    D["demo.py<br/>仓库的临时副本"] --> A["agent.py 循环"]
    A --> LLM["llm.py<br/>假模型或 Anthropic"]
    A --> G["permissions.py"]
    G --> T["tools.py"]
    T --> W["workspace.py<br/>受限的工具"]
    A --> S[("session.py<br/>JSONL 日志")]
    A --> C["compaction.py"]
    S --> C
```

| 文件 | 对应的 harness 部分 |
|---|---|
| `workspace.py` | 工具运行时 + 进程内的范围限制 |
| `tools.py` | 工具 schema 和分发器（能力） |
| `permissions.py` | 权限闸门（权限） |
| `session.py` | 会话日志、重建、崩溃修复 |
| `compaction.py` | 上下文管理器 |
| `agent.py` | Agent 循环、预算、插话、取消 |
| `llm.py` | Provider 适配器 |
| `demo.py` | 脚本化的任务和配置 |

## Demo 任务

`sample_repo/stats.py` 有一个 bug：`mean()` 除以的是 `len(values) - 1`。`sample_repo/test_stats.py` 中的三个测试有两个失败。demo 会把这个文件夹复制到一个临时目录（已提交的文件永远不会被改动），然后分两个阶段运行：

1. 一个全新的 Agent，预算为 **3 次模型调用**：列出文件、读取 `stats.py`、运行测试，然后以 `max_steps` 状态停止。
2. 一个**新的** `Agent` 对象从 `session.jsonl` 恢复，修改 bug（因为 `edit_file` 是一条 “ask” 规则，所以会询问审批者），重新运行测试，然后结束。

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

这个假模型是一个小策略，它查看最后一次工具调用及其结果，所以在恢复或压缩之后也能继续工作：

<<< @/../projects/07-mini-coding-agent/demo.py#policy

## 代码讲解

### 1. 范围限制：先解析，再检查

模型提供的每个路径都会被解析（折叠 `..` 并跟随符号链接），而且必须留在工作区根目录之内。检查解析后的路径而不是字符串，才能挡住通过符号链接的逃逸。

<<< @/../projects/07-mini-coding-agent/workspace.py#confinement

编辑采用精确且唯一的字符串替换，和 Claude Code 的 `Edit` 工具是同一个约定：

<<< @/../projects/07-mini-coding-agent/workspace.py#edit

### 2. 命令：白名单、不经过 shell、超时

模型选择的是命令的*名称*；实际运行什么由 harness 决定。因为不经过 shell，`&&`、`|` 和 `>` 都只是无效的普通参数。

<<< @/../projects/07-mini-coding-agent/workspace.py#run_command

### 3. 权限闸门

deny → ask → allow，首个匹配生效；没有匹配的一律询问；没有审批者时，“ask” 会失败关闭。

<<< @/../projects/07-mini-coding-agent/permissions.py#gate

<<< @/../projects/07-mini-coding-agent/demo.py#gate_config

### 4. 循环

每次迭代开始时检查预算，每次模型调用前送达插话，一轮中的所有工具结果放进一条 user 消息。

<<< @/../projects/07-mini-coding-agent/agent.py#loop

每次工具调用都要经过闸门，而闸门的决定会记录在调用旁边：

<<< @/../projects/07-mini-coding-agent/agent.py#run_tool

### 5. 会话日志与恢复

<<< @/../projects/07-mini-coding-agent/session.py#log

<<< @/../projects/07-mini-coding-agent/session.py#rebuild

<<< @/../projects/07-mini-coding-agent/agent.py#resume

### 6. 压缩

当消息的 JSON 大小超过 `max_context_chars` 时，Agent 保留任务，加入一段摘要，并保留从一条 assistant 消息开始的最近尾部，这样没有任何 `tool_result` 会丢失它对应的 `tool_use`。压缩会被记录为一个事件，并由同一个函数回放：

<<< @/../projects/07-mini-coding-agent/compaction.py#apply

### 7. 可选的真实模型

<<< @/../projects/07-mini-coding-agent/llm.py#anthropic

## 测试覆盖了什么

| 测试文件 | 检查内容 |
|---|---|
| `test_workspace.py` | 拒绝 `..`、绝对路径和符号链接逃逸；唯一匹配的编辑；白名单；参数检查；shell 语法无效；超时 |
| `test_permissions.py` | 规则解析；deny 胜过更具体的 allow；ask 胜过 allow 并会调用审批者；没有审批者时失败关闭 |
| `test_session.py` | 重新打开后仍只追加写入；被截断的最后一行；悬空工具调用的修复；插话和压缩的回放；日志能回放出完全一致的最终上下文；取消会关闭每个工具调用 |
| `test_end_to_end.py` | demo 在临时副本中修复 bug，且 `sample_repo/` 保持不变；闸门阻止编辑测试；在工具调用中途模拟崩溃后能恢复 |

`pyproject.toml` 设置了 `testpaths = ["tests"]`，所以故意失败的 `sample_repo/test_stats.py` 永远不会被项目自己的测试运行收集到。

## 练习

1. 从 deny 列表中移除 `edit_file(test_*)`，写一个通过修改测试来“修复” bug 的假模型。哪个测试能抓住它？
2. 在 `run_demo` 中设置 `max_context_chars=1500`，阅读日志中的 `compaction` 事件。假模型还能完成任务吗？为什么？
3. 把 `auto_approver` 换成一个调用 `input()` 的审批者，然后拒绝这次编辑。模型会看到什么？
4. 增加一个 `--fork` 选项：把一个日志的前 N 个事件复制到新文件中，并从那里恢复。
5. 在容器中运行 `run_command`（`docker run --rm -v <workspace>:/w -w /w python:3.12 …`），同时让文件工具留在宿主机上。威胁模型会有什么变化？

## 安全说明

范围限制和白名单都运行在 Agent 自己的进程中，只能防住失误，防不住攻击者。`pytest` 会执行工作区里的代码，因此一个恶意仓库可以借它运行任何东西。见[项目 README](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/07-mini-coding-agent#safety-notes) 和[权限、审批与沙箱](/zh/agents/permissions-sandboxing)。
