# 深入 Claude Code

> **一句话总结**：Claude Code 是 Anthropic 的编程 Agent Harness（运行时框架）。它的核心是一个 Agent 循环，内置文件、shell、搜索和网页工具，外面还有分层设置、allow/ask/deny 权限规则、权限模式、可选的操作系统沙箱、支持恢复和分叉的 JSONL 会话记录、自动与手动上下文压缩，以及各种扩展点（CLAUDE.md、Skills、子 Agent、Hooks、MCP、插件）。终端、IDE、桌面端、web、无头模式 `claude -p` 和 Claude Agent SDK 用的都是同一个引擎。本文把文档里写到的每个功能，对应到它实现的 Harness 概念。

## 背景与动机

[什么是 Harness](/zh/agents/what-is-a-harness) 列出了每个 Harness 都需要的组成部分。Claude Code 很适合当第一个案例，因为它的文档把每个部分的行为都写得特别清楚。下文的所有内容都来自 [code.claude.com/docs](https://code.claude.com/docs/en/overview) 上的官方文档，这些文档经常更新，这里的功能和版本号以 2026 年 12 月读到的文档为准。如果本文的结论超出了文档内容，会明确说明。

## 核心概念

### 功能地图

```mermaid
flowchart LR
    subgraph Context[上下文]
        CM["CLAUDE.md"]
        SK[Skills]
        CP["/compact"]
    end
    subgraph Loop[循环]
        AL[Agent 循环]
        SA[子 Agent]
        TK[任务列表]
    end
    subgraph Control[控制]
        PR[权限规则]
        PM[权限模式]
        HK[Hooks]
        SB[沙箱]
    end
    subgraph State[状态]
        JS[(JSONL 会话)]
        CK[检查点]
        WT[Worktrees]
    end
    Context --> AL
    AL --> Control
    AL --> State
    MCP[MCP 服务器] --> AL
```

| Harness 概念 | Claude Code 功能 | 文档写明的关键行为 |
|---|---|---|
| Agent 循环 | “收集上下文、采取行动、验证结果” | 可以随时打断；Claude 会根据任务调整各阶段 |
| 工具 | `Read`、`Edit`、`Write`、`Bash`、`WebFetch`、`WebSearch`、`Agent`、`Skill`、`Monitor`…… | `Edit` 是精确字符串替换；`Bash` 有超时和后台模式 |
| 规划 | 任务工具（`TaskCreate`、`TaskUpdate`……）或 `TodoWrite`；计划模式 | 任务工具只在部分模型上默认开启 |
| 上下文 | CLAUDE.md、自动记忆、Skills、上下文压缩、MCP 工具搜索 | Skills 和 MCP 工具定义按需加载 |
| 分派任务 | 子 Agent、fork、Agent 团队 | 有自己的上下文窗口；把摘要返回给父 Agent |
| 权限 | allow / ask / deny 规则、权限模式 | deny → ask → allow，第一条匹配的规则生效 |
| 隔离 | Bash 沙箱、worktrees | macOS 上用 Seatbelt，Linux/WSL2 上用 bubblewrap |
| 会话 | JSONL 会话记录、`--resume`、`--fork-session`、检查点 | 存放在 `~/.claude/projects/` 下 |
| 扩展 | Hooks、Skills、插件、MCP | Hooks 可以阻止工具调用 |
| 界面 | 终端、IDE、桌面端、web、`claude -p`、Agent SDK | 所有界面都用同一个引擎和同一套配置 |

### 工具

[工具参考](https://code.claude.com/docs/en/tools-reference)列出了工具的准确名称，权限规则和 Hook 匹配器里要用这些名称。有几个设计值得注意：

- **编辑就是精确替换字符串。** “Edit 工具执行精确的字符串替换。它接受一个 `old_string` 和一个 `new_string`”，除非设置了 `replace_all`，否则 `old_string` 必须正好匹配一处。这个要求迫使模型引用足够多的上下文；匹配失败时会报错，而不是去猜。我们的[迷你编程 Agent](/zh/projects/07-mini-coding-agent) 沿用了这一设计。
- **在 Unix 上通过 shell 搜索。** 在 macOS、Linux 和 WSL 上，`Glob` 和 `Grep` 默认不提供；Claude “改为通过 Bash 工具用 `find` 和 `grep` 搜索”，实际运行的是内嵌的 `bfs` 和 `ugrep`。这样一来，在 Hooks 和权限规则看来，搜索就是 `Bash` 调用。
- **Shell 命令有时间限制。** Bash 默认超时是两分钟，最长十分钟（可通过 `BASH_DEFAULT_TIMEOUT_MS` / `BASH_MAX_TIMEOUT_MS` 配置）。需要长时间运行的进程可以用 `run_in_background: true` 在后台运行，并用 `/tasks` 管理。
- **规划也是一种工具。** `TaskCreate`、`TaskGet`、`TaskList` 和 `TaskUpdate` 管理会话的任务列表，取代了早先的 `TodoWrite`。文档指出它们只在部分模型上默认开启，因为“在较新的模型上，Claude 不用列清单也能跟踪多步骤工作，而这些工具的定义和提醒会占用上下文。”这个例子很好地说明：模型进步了，有些 Harness 功能就可以退役了。

### 上下文：CLAUDE.md、Skills 与上下文压缩

[CLAUDE.md 文件](https://code.claude.com/docs/en/memory)用来保存跨会话都有效的指令，分四个作用域：托管策略（managed policy）、用户（`~/.claude/CLAUDE.md`）、项目（`./CLAUDE.md` 或 `./.claude/CLAUDE.md`）和本地（`./CLAUDE.local.md`）。工作目录及其上级目录中的 CLAUDE.md 在启动时加载，内容会拼接在一起，而不是相互覆盖；子目录中的 CLAUDE.md 则等 Claude 访问该目录里的文件时才加载。用 `@path` 可以导入其他文件。如果仓库里只有 `AGENTS.md`，Claude Code 就读取它。

[Skills](https://code.claude.com/docs/en/skills) 是位于 `.claude/skills/<name>/` 或 `~/.claude/skills/<name>/` 下、带 YAML frontmatter 的 `SKILL.md` 文件。上下文里平时只放描述；“技能的正文只在用到时才加载。”自定义斜杠命令“已经合并进 Skills”，所以 `/deploy` 可以是一个技能。Skills 遵循开放的 [Agent Skills](https://agentskills.io) 标准。通用做法见 [Skills](/zh/agents/skills)。

当上下文快满时，“接近自动压缩窗口时，Claude Code 会自动管理上下文，把对话压缩成一份摘要。”你可以用 `/compact focus on the API changes` 或 CLAUDE.md 中的 “Compact Instructions” 小节来指定压缩重点，并用 `/context` 查看用量（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。MCP 工具定义“默认不预先加载，而是通过工具搜索按需加载”。见[上下文压缩](/zh/agents/context-compaction)。

### 子 Agent 与并行工作

[子 Agent（Subagents）](https://code.claude.com/docs/en/sub-agents)是位于 `.claude/agents/` 或 `~/.claude/agents/` 中、带 frontmatter（`name`、`description`、`tools`、`model`……）的 Markdown 文件。内置的有 `Explore`、`Plan` 和一个通用 Agent。子 Agent “在自己的上下文窗口中工作”；它的工具调用不会进入父 Agent 的上下文，父 Agent 只拿到一份摘要。**fork** 则不同，一开始就带着当前对话的副本。默认情况下，子 Agent 还可以创建自己的子 Agent，“最多到主对话以下三层”。设置 `isolation: worktree` 会让子 Agent 在一个临时的 git worktree 中运行。Agent 团队（Agent teams）用来协调多个完整的会话；见[子 Agent](/zh/agents/subagents) 和 [Agent 团队](/zh/agents/agent-teams)。

[Worktrees](https://code.claude.com/docs/en/worktrees) 让并行的会话各用一份独立的代码目录：`claude --worktree feature-auth` 会在分支 `worktree-feature-auth` 上创建 `.claude/worktrees/feature-auth/`。隔离期间，Claude Code 会阻止针对主代码目录的编辑和命令。

### 权限、模式与沙箱

[权限规则](https://code.claude.com/docs/en/permissions)使用 `Tool(specifier)` 语法，例如 `Bash(npm run test *)` 或 `Read(./.env)`。“规则按顺序检查：先 deny，再 ask，最后 allow。按这个顺序，第一条匹配的规则决定结果，规则写得再具体也不会改变顺序。”所有作用域的规则会合并，任何一处写了 deny，就以 deny 为准。

权限模式（permission modes）决定默认怎么处理：`default`（手动）、`acceptEdits`、`plan`、`auto`（由后台分类器审查操作）、`dontAsk`（凡是需要确认的一律自动拒绝），以及 `bypassPermissions`。对于最后一种，文档建议“只在容器或虚拟机等隔离环境中使用”。在 CLI 中按 `Shift+Tab` 可以循环切换模式。

[Bash 沙箱](https://code.claude.com/docs/en/sandboxing)默认关闭。启用后，它在 macOS 上使用 Seatbelt，在 Linux 和 WSL2 上使用 bubblewrap，只允许写入工作目录（以及额外添加的目录和 `$TMPDIR`），并让网络流量经过一个代理，由代理检查主机名是否在允许的域名之内。它只覆盖 shell 命令：“Claude 的文件工具、MCP 服务器和 Hooks 都在沙箱之外运行。”它基于开源的 [`@anthropic-ai/sandbox-runtime`](https://github.com/anthropics/sandbox-runtime) 构建。详见[权限、审批与沙箱](/zh/agents/permissions-sandboxing)。

### Hooks、MCP 与插件

[Hooks](https://code.claude.com/docs/en/hooks) 会在特定的生命周期事件发生时运行，例如 `SessionStart`、`UserPromptSubmit`、`PreToolUse`、`PermissionRequest`、`PostToolUse`、`PreCompact`、`Stop` 和 `SessionEnd`。命令型 Hook 从 stdin 接收 JSON；“以退出码 2 退出即可阻止操作”，也可以输出带 `permissionDecision` 的 JSON。Hook 类型包括 `command`、`http`、`mcp_tool`、`prompt` 和 `agent`。如果已有 deny 或 ask 规则匹配，`PreToolUse` Hook 不能推翻它。

[MCP](https://code.claude.com/docs/en/mcp) 用于连接外部工具服务器（见 [MCP](/zh/agents/mcp)）。[插件（Plugins）](https://code.claude.com/docs/en/plugins)把 Skills、Agent、Hooks 和 MCP 服务器打成一个包，附带 `.claude-plugin/plugin.json` 清单，可以从插件市场安装。

### 会话与无头模式

每条消息、每次工具调用和每个结果都“写入 `~/.claude/projects/` 下的一个纯文本 JSONL 文件”。`--continue`/`--resume` 会在同一个会话 ID 下继续追加；`--fork-session` 或 `/branch` 则把历史复制到一个新 ID 下。检查点（checkpoints）会给编辑过的文件保存快照，按两次 `Esc` 就能回退；但对远程系统造成的影响，它管不了。更多内容见[会话日志、恢复与中断](/zh/agents/sessions-interrupts)。

[无头模式（Headless mode）](https://code.claude.com/docs/en/headless)就是 `claude -p "..."`，配合 `--output-format text|json|stream-json`、`--allowedTools`、`--permission-mode`，以及用于结构化输出的 `--json-schema`。[Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview)（Python 为 `claude-agent-sdk`，TypeScript 为 `@anthropic-ai/claude-agent-sdk`）以库的形式开放同一个循环。

## 代码示例

一个最简单的 Agent SDK 程序，改编自[官方快速入门](https://code.claude.com/docs/en/agent-sdk/quickstart)。注意执行工具的是 Harness，而不是你的代码。

```python
import asyncio
from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, ResultMessage

async def main():
    async for message in query(
        prompt="Review utils.py for bugs that would cause crashes. Fix any issues you find.",
        options=ClaudeAgentOptions(
            allowed_tools=["Read", "Glob"],   # pre-approved tools
            permission_mode="acceptEdits",    # auto-approve file edits
        ),
    ):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if hasattr(block, "text"):
                    print(block.text)
        elif isinstance(message, ResultMessage):
            print(f"Done: {message.subtype}")

asyncio.run(main())
```

再加一个项目级的 `.claude/settings.json`，用配置来落实最小权限原则：

```json
{
  "permissions": {
    "allow": ["Bash(npm run test *)", "Bash(git diff *)"],
    "ask": ["Bash(git push *)"],
    "deny": ["Read(./.env)", "Read(./secrets/**)", "Bash(curl *)"]
  }
}
```

## 常见误区

::: warning "CLAUDE.md 可以禁止危险操作"
CLAUDE.md 能影响行为，但“它们不是强制执行的配置。如果不管 Claude 怎么决定都要阻止某个操作，请使用 PreToolUse Hook”，或者用权限规则（[Memory](https://code.claude.com/docs/en/memory)）。
:::

::: warning "权限规则和沙箱是一回事"
规则决定 Claude Code 会尝试哪些工具调用；沙箱则由操作系统强制限制 shell 命令。文档建议两者都用，“实现多层防御（defense-in-depth），因为即使提示词注入绕过了 Claude 的判断，沙箱限制依然有效。”例如，`Bash(curl *)` 这条 deny 规则匹配不到 `sh -c "curl …"`，但沙箱的网络白名单能拦住它。
:::

::: warning "检查点能让一切都可撤销"
检查点只管文件编辑。“影响远程系统的操作（数据库、API、部署）无法用检查点保存。”
:::

## 讨论问题

- Claude Code 在 Unix 上为什么要通过 `Bash` 搜索，而不用专门的 `Grep`/`Glob` 工具？这对权限规则有什么影响？
- 在较新的模型上，任务列表工具现在默认关闭。随着模型进步，还有哪些 Harness 功能可能不再需要？哪些永远都需要？
- 什么情况下你会分别选用子 Agent、fork 或单独的 worktree 会话？

## 参考资料

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- Anthropic, [Tools reference](https://code.claude.com/docs/en/tools-reference)
- Anthropic, [Configure permissions](https://code.claude.com/docs/en/permissions) 和 [Sandboxing](https://code.claude.com/docs/en/sandboxing)
- Anthropic, [Hooks reference](https://code.claude.com/docs/en/hooks)
- Anthropic, [Memory (CLAUDE.md)](https://code.claude.com/docs/en/memory)、[Skills](https://code.claude.com/docs/en/skills)、[Subagents](https://code.claude.com/docs/en/sub-agents)
- Anthropic, [Worktrees](https://code.claude.com/docs/en/worktrees)、[Plugins](https://code.claude.com/docs/en/plugins)
- Anthropic, [Run Claude Code programmatically](https://code.claude.com/docs/en/headless) 和 [Agent SDK quickstart](https://code.claude.com/docs/en/agent-sdk/quickstart)
- Anthropic, [sandbox-runtime](https://github.com/anthropics/sandbox-runtime)（GitHub）
