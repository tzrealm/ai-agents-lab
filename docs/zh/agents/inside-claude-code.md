# 深入 Claude Code

> **一句话总结**：Claude Code 是 Anthropic 的编程 Agent Harness（运行时框架）：一个 Agent 循环，内置文件、shell、搜索和网页工具，外面包着分层设置、allow/ask/deny 权限规则、权限模式、可选的操作系统沙箱、支持恢复和分叉的 JSONL 会话记录、自动与手动上下文压缩，以及各种扩展点（CLAUDE.md、skills、子 Agent、hooks、MCP、插件）。同一个引擎驱动着终端、IDE、桌面端、web、无头模式 `claude -p` 和 Claude Agent SDK。本文把每个有文档记载的功能对应到它所实现的 Harness 概念上。

## 背景与动机

[什么是 Harness](/zh/agents/what-is-a-harness) 列出了每个 Harness 都需要的组成部分。Claude Code 很适合作为第一个案例研究，因为它的文档对每个部分的行为都写得格外明确。下文的所有内容都来自 [code.claude.com/docs](https://code.claude.com/docs/en/overview) 上的官方文档，这些文档更新频繁；这里的功能和版本号反映的是 2026 年 12 月阅读时的文档。凡是本文超出文档做出概括的地方，都会明确说明。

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

| Harness 概念 | Claude Code 功能 | 文档中的关键行为 |
|---|---|---|
| Agent 循环 | “收集上下文、采取行动、验证结果” | 你可以随时打断；Claude 会根据任务调整各阶段 |
| 工具 | `Read`、`Edit`、`Write`、`Bash`、`WebFetch`、`WebSearch`、`Agent`、`Skill`、`Monitor`…… | `Edit` 是精确字符串替换；`Bash` 有超时和后台模式 |
| 规划 | 任务工具（`TaskCreate`、`TaskUpdate`……）或 `TodoWrite`；计划模式 | 任务工具只在部分模型上默认开启 |
| 上下文 | CLAUDE.md、自动记忆、skills、上下文压缩、MCP 工具搜索 | Skills 和 MCP 工具定义按需加载 |
| 任务委派 | 子 Agent、fork、Agent 团队 | 拥有独立的上下文窗口；摘要返回给父 Agent |
| 权限 | allow / ask / deny 规则、权限模式 | deny → ask → allow，按顺序首个匹配生效 |
| 隔离 | Bash 沙箱、worktrees | macOS 上用 Seatbelt，Linux/WSL2 上用 bubblewrap |
| 会话 | JSONL 会话记录、`--resume`、`--fork-session`、检查点 | 存放在 `~/.claude/projects/` 下 |
| 扩展 | Hooks、skills、插件、MCP | Hooks 可以阻止一次工具调用 |
| 界面 | 终端、IDE、桌面端、web、`claude -p`、Agent SDK | 到处都是同一个引擎和同一套配置 |

### 工具

[工具参考](https://code.claude.com/docs/en/tools-reference)列出了权限规则和 hook 匹配器中使用的确切工具名。有几个设计选择值得注意：

- **编辑是精确字符串替换。**“Edit 工具执行精确字符串替换。它接受一个 `old_string` 和一个 `new_string`”，并且除非设置了 `replace_all`，否则 `old_string` 必须恰好匹配一次。唯一匹配的要求迫使模型引用足够多的上下文，匹配失败时会报错而不是去猜。我们的[迷你编程 Agent](/zh/projects/07-mini-coding-agent) 沿用了这一设计。
- **在 Unix 上搜索走 shell。**在 macOS、Linux 和 WSL 上，`Glob` 和 `Grep` 默认不存在；Claude “改为通过 Bash 工具用 `find` 和 `grep` 搜索”，它们实际运行的是内嵌的 `bfs` 和 `ugrep`。这样一来，搜索在 hooks 和权限规则看来就是 `Bash` 调用。
- **Shell 命令有边界。**Bash 默认超时是两分钟，上限是十分钟（可通过 `BASH_DEFAULT_TIMEOUT_MS` / `BASH_MAX_TIMEOUT_MS` 配置）。长时间运行的进程可以用 `run_in_background: true` 在后台运行，并用 `/tasks` 管理。
- **规划也是一种工具。**`TaskCreate`、`TaskGet`、`TaskList` 和 `TaskUpdate` 管理会话的任务列表，取代了较早的 `TodoWrite`。文档指出它们只在部分模型上默认开启，因为“在较新的模型上，Claude 不需要书面清单也能跟踪多步骤工作，而这些工具的定义和提醒会占用上下文。”这是一个 Harness 功能随着模型进步而被淘汰的好例子。

### 上下文：CLAUDE.md、skills 与上下文压缩

[CLAUDE.md 文件](https://code.claude.com/docs/en/memory)在四个作用域中跨会话携带指令：托管策略（managed policy）、用户（`~/.claude/CLAUDE.md`）、项目（`./CLAUDE.md` 或 `./.claude/CLAUDE.md`）和本地（`./CLAUDE.local.md`）。工作目录及其上级目录中的文件在启动时加载并拼接在一起，而不是相互覆盖；子目录中的文件则在 Claude 访问那里的文件时才加载。`@path` 导入可以引入其他文件。如果仓库里只有 `AGENTS.md`，Claude Code 会改为读取它。

[Skills](https://code.claude.com/docs/en/skills) 是位于 `.claude/skills/<name>/` 或 `~/.claude/skills/<name>/` 下、带 YAML frontmatter 的 `SKILL.md` 文件。只有描述会常驻上下文；“skill 的正文只在被使用时才加载。”自定义斜杠命令“已经合并进 skills”，所以 `/deploy` 可以是一个 skill。Skills 遵循开放的 [Agent Skills](https://agentskills.io) 标准。通用模式见 [Skills](/zh/agents/skills)。

当上下文快满时，“在接近自动压缩窗口时，Claude Code 会自动管理上下文。它会把对话压缩成一份摘要。”你可以用 `/compact focus on the API changes` 或 CLAUDE.md 中的 “Compact Instructions” 小节来引导压缩，并用 `/context` 查看用量（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。MCP 工具定义“默认延迟加载，通过工具搜索按需载入”。见[上下文压缩](/zh/agents/context-compaction)。

### 子 Agent 与并行工作

[子 Agent（Subagents）](https://code.claude.com/docs/en/sub-agents)是位于 `.claude/agents/` 或 `~/.claude/agents/` 中、带 frontmatter（`name`、`description`、`tools`、`model`……）的 Markdown 文件。内置的有 `Explore`、`Plan` 和一个通用 Agent。子 Agent “在自己的上下文窗口中工作”；它的工具调用不会进入父 Agent 的上下文，父 Agent 只拿到一份摘要。而 **fork** 则是以对话的副本作为起点。默认情况下，子 Agent 可以继续派生自己的子 Agent，“最多到主对话以下三层”。设置 `isolation: worktree` 会让子 Agent 在一个临时的 git worktree 中运行。Agent 团队（Agent teams）协调多个完整的会话；见[子 Agent](/zh/agents/subagents) 和 [Agent 团队](/zh/agents/agent-teams)。

[Worktrees](https://code.claude.com/docs/en/worktrees) 为并行会话提供各自独立的检出目录：`claude --worktree feature-auth` 会在分支 `worktree-feature-auth` 上创建 `.claude/worktrees/feature-auth/`。处于隔离状态时，Claude Code 会阻止针对主检出目录的编辑和命令。

### 权限、模式与沙箱

[权限规则](https://code.claude.com/docs/en/permissions)使用 `Tool(specifier)` 语法，例如 `Bash(npm run test *)` 或 `Read(./.env)`。“规则按顺序求值：先 deny，再 ask，最后 allow。按这个顺序的第一个匹配决定结果，规则的具体程度不会改变这个顺序。”所有设置作用域中的规则会合并，任何一处的 deny 都会胜出。

权限模式（permission modes）设定基线：`default`（手动）、`acceptEdits`、`plan`、`auto`（由后台分类器审查操作）、`dontAsk`（凡是需要确认的一律自动拒绝），以及 `bypassPermissions`——文档建议它“只在容器或虚拟机等隔离环境中使用”。在 CLI 中按 `Shift+Tab` 可以循环切换模式。

[Bash 沙箱](https://code.claude.com/docs/en/sandboxing)默认关闭。启用后，它在 macOS 上使用 Seatbelt，在 Linux 和 WSL2 上使用 bubblewrap，把写入限制在工作目录内（外加额外添加的目录和 `$TMPDIR`），并让网络流量经过一个代理，由代理按允许的域名检查主机名。它只覆盖 shell 命令：“Claude 的文件工具、MCP 服务器和 hooks 都在沙箱之外运行。”它基于开源的 [`@anthropic-ai/sandbox-runtime`](https://github.com/anthropics/sandbox-runtime) 构建。详见[权限、审批与沙箱](/zh/agents/permissions-sandboxing)。

### Hooks、MCP 与插件

[Hooks](https://code.claude.com/docs/en/hooks) 在生命周期事件上运行，例如 `SessionStart`、`UserPromptSubmit`、`PreToolUse`、`PermissionRequest`、`PostToolUse`、`PreCompact`、`Stop` 和 `SessionEnd`。命令型 hook 从 stdin 接收 JSON；“以退出码 2 退出即可阻止该操作”，或者输出带 `permissionDecision` 的 JSON。Hook 类型包括 `command`、`http`、`mcp_tool`、`prompt` 和 `agent`。`PreToolUse` hook 无法推翻匹配到的 deny 或 ask 规则。

[MCP](https://code.claude.com/docs/en/mcp) 用于连接外部工具服务器（见 [MCP](/zh/agents/mcp)）。[插件（Plugins）](https://code.claude.com/docs/en/plugins)把 skills、Agent、hooks 和 MCP 服务器打包成一个单元，带有 `.claude-plugin/plugin.json` 清单，从插件市场安装。

### 会话与无头模式

每条消息、每次工具调用和每个结果都“写入 `~/.claude/projects/` 下的一个纯文本 JSONL 文件”。`--continue`/`--resume` 会追加到同一个会话 ID；`--fork-session` 或 `/branch` 则把历史复制到一个新 ID。检查点（checkpoints）会对被编辑的文件做快照，按两次 `Esc` 就可以回退；但它们不覆盖远程副作用。更多内容见[会话日志、恢复与中断](/zh/agents/sessions-interrupts)。

[无头模式（Headless mode）](https://code.claude.com/docs/en/headless)就是 `claude -p "..."`，配合 `--output-format text|json|stream-json`、`--allowedTools`、`--permission-mode`，以及用于结构化输出的 `--json-schema`。[Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview)（Python 为 `claude-agent-sdk`，TypeScript 为 `@anthropic-ai/claude-agent-sdk`）以库的形式开放同一个循环。

## 代码示例

一个最小的 Agent SDK 程序，改编自[官方快速入门](https://code.claude.com/docs/en/agent-sdk/quickstart)。注意执行工具的是 Harness，而不是你的代码。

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

再加一个项目级的 `.claude/settings.json`，用数据的形式表达最小权限原则：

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
CLAUDE.md 能影响行为，但“它们不是强制执行的配置。要想无论 Claude 如何决定都阻止某个操作，请使用 PreToolUse hook”或权限规则（[Memory](https://code.claude.com/docs/en/memory)）。
:::

::: warning "权限规则和沙箱是一回事"
规则决定 Claude Code 会尝试哪些工具调用；沙箱则是围绕 shell 命令的操作系统级强制执行。文档建议两者都用，“以实现纵深防御，因为即使提示词注入绕过了 Claude 的决策，沙箱限制依然有效。”例如，`Bash(curl *)` 这条 deny 规则匹配不到 `sh -c "curl …"`，而沙箱的网络白名单可以拦住它。
:::

::: warning "检查点能让一切都可撤销"
检查点只覆盖文件编辑。“影响远程系统的操作（数据库、API、部署）无法被检查点记录。”
:::

## 讨论问题

- 为什么 Claude Code 在 Unix 上可能会让搜索走 `Bash`，而不是使用专门的 `Grep`/`Glob` 工具？这对权限规则有什么影响？
- 任务列表工具现在在较新的模型上默认关闭。还有哪些 Harness 功能可能会随着模型进步而变得不再必要？哪些永远不会？
- 什么时候你会选择子 Agent、fork，或者单独的 worktree 会话？

## 参考资料

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- Anthropic, [Tools reference](https://code.claude.com/docs/en/tools-reference)
- Anthropic, [Configure permissions](https://code.claude.com/docs/en/permissions) 和 [Sandboxing](https://code.claude.com/docs/en/sandboxing)
- Anthropic, [Hooks reference](https://code.claude.com/docs/en/hooks)
- Anthropic, [Memory (CLAUDE.md)](https://code.claude.com/docs/en/memory)、[Skills](https://code.claude.com/docs/en/skills)、[Subagents](https://code.claude.com/docs/en/sub-agents)
- Anthropic, [Worktrees](https://code.claude.com/docs/en/worktrees)、[Plugins](https://code.claude.com/docs/en/plugins)
- Anthropic, [Run Claude Code programmatically](https://code.claude.com/docs/en/headless) 和 [Agent SDK quickstart](https://code.claude.com/docs/en/agent-sdk/quickstart)
- Anthropic, [sandbox-runtime](https://github.com/anthropics/sandbox-runtime)（GitHub）
