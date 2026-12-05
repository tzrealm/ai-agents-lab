# 开源 Harness 对比

> **一句话总结**：开源的编程 Agent Harness（运行时框架）要解决的问题和 Claude Code、Codex CLI 一样，理念却大相径庭。Aider 通过文本格式做编辑，并依赖 git；opencode 和 Cline 是完整的 Agent，采用 allow / ask / deny 式的审批；Goose 围绕 MCP 扩展和权限模式构建；Pi 刻意保持极简，完全没有权限系统，把隔离交给容器；DeepSeek Harness 把包括 Agent 循环在内的每个部分都做成可替换的插件；OpenHands 专注于在 Docker 等不同后端中运行 Agent。把它们放在一起看，就能分清哪些 harness 功能是必需的，哪些只是产品取舍。

## 背景与动机

前几篇文章里的两款产品打磨得很好，但带有很强的主观设计。开源 harness 让你可以读到循环本身，看清 provider 适配器是怎么写的，并把其中的模式搬到自己的 Agent 里。它们之间的分歧也很有启发性，比如权限到底该不该放在 harness 里。

范围与来源：下面每个项目都只依据其自身的 README 和官方文档来描述，阅读时间为 2026 年 12 月。这些项目变化很快（有几个最近改了名或迁移了组织），所以请把具体细节当作一份快照，并以链接中的来源为准。表格中写着“未涉及”的地方，表示本文所读的资料没有提到，并不代表该功能不存在。Zero2Agent 的 [Agent 基础课程](https://onefly.top/zero2Agent/learn-agent-basic/index.html)（中文）也讨论了其中几个 harness。

## 核心概念

### 全景

| Harness | 语言、许可证 | 使用界面 | 一句话理念 |
|---|---|---|---|
| [Aider](https://github.com/Aider-AI/aider) | Python，Apache-2.0 | 终端、通过注释接入 IDE | “终端里的 AI 结对编程”，以 git 为中心 |
| [opencode](https://github.com/anomalyco/opencode) | TypeScript，MIT | 终端、桌面、Web | “开源的编程 Agent” |
| [Cline](https://github.com/cline/cline) | TypeScript，Apache-2.0 | VS Code、JetBrains、CLI、桌面、SDK | IDE 里的人在回路（human-in-the-loop）Agent |
| [Goose](https://github.com/aaif-goose/goose) | Rust，Apache-2.0 | 桌面、CLI、ACP | 通用 Agent，通过 MCP 扩展 |
| [Pi](https://github.com/earendil-works/pi) | TypeScript，MIT | 终端、print/JSON、RPC、SDK | “极简、可扩展的 agent harness” |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | TypeScript，MIT | Web、桌面、headless、SDK、ACP | “一切皆插件”（开发者预览版） |
| [OpenHands](https://github.com/OpenHands/OpenHands) | TypeScript（仓库），MIT | Agent Canvas Web UI、自托管后端 | 在本地、Docker、VM 或云端后端上运行多个 Agent |

语言和许可证取自 GitHub 仓库的元数据。

### 按 harness 维度对比

| 维度 | Aider | opencode | Goose | Pi | DeepSeek Harness |
|---|---|---|---|---|---|
| **循环设计** | 按对话轮次进行；模型以文本编辑格式回复修改，由 Aider 应用，每次修改后可以运行 lint/测试 | 内置 `build`（完全访问）和 `plan`（只读）两个 Agent，外加一个 `general` 子 Agent | 基于 MCP 工具的 Agent 循环；oi-kit 组合了“状态机、操作、工具、模型 provider 和上下文管理” | 一轮 = 模型回复，然后是工具调用，需要时再进入下一轮；引导消息和后续消息在轮次之间排队 | 一步 = 一次模型请求加上它的工具；循环本身（`core/agent-loop`）是可替换的插件 |
| **工具 / 编辑** | 编辑格式：`whole`、`diff`（搜索/替换）、`diff-fenced`、`udiff`、架构师模式 `editor-*` | `read`、`edit`（涵盖 edit/write/patch）、`glob`、`grep`、`shell`、`webfetch`…… | 扩展（MCP server） | 默认 `read`、`bash`、`edit`、`write`；更多通过扩展提供 | 带作用域的工具注册表，配有“受保护的执行管线” |
| **Provider** | “几乎可以连接任何 LLM，包括本地模型” | “内置支持多种 LLM provider” | 多种模型 provider；部分本地模型可以在进程内运行 | `pi-ai`：“统一的多 provider LLM API（OpenAI、Anthropic、Google 等）” | 模型适配器是基础套件中的插件 |
| **可扩展性** | 未涉及 | MCP server、插件、自定义 Agent | MCP 扩展、自定义发行版、ACP | TypeScript 扩展可注册工具、命令、provider、事件处理器、UI；skills、提示词模板、包 | Cordis 插件提供服务、类型化事件和可撤销的副作用；profile 和 bundle |
| **权限 / 沙箱** | 未涉及（git 让修改可以回退） | 按操作设置 allow / ask / deny，**最后匹配的规则生效**，默认 `ask`；`shell` 以宿主机权限运行 | 模式：完全自主（Completely Autonomous，默认）、手动审批（Manual Approval）、智能审批（Smart Approval）；可按工具设置 | **没有内置**；用 Docker、micro-VM 扩展或策略沙箱做容器化 | 基础套件中包含沙箱和审批策略插件；文档警告它们“不保证隔离” |
| **上下文** | 关键符号的仓库地图（repo map），按文件依赖图排序，预算由 `--map-tokens` 控制（默认 1k） | 未涉及 | oi-kit 包含对话压缩 | 自动压缩和手动 `/compact`；在请求中用摘要替换较早的消息，原始消息保留在会话里 | 提示词片段和工具 schema 由 `core/system-prompt` 组装 |
| **会话** | git 提交就是持久记录 | 未涉及 | 可“从持久化的对话”恢复 | JSONL 树：`/tree`、`/fork`、`/clone`；分支摘要 | 由 `SessionEvent` 组成的只追加会话日志 |

Cline 的 README 描述了在创建文件、运行命令和浏览网页时的“人在回路审批”、自带密钥（bring-your-own-key）的 provider，以及一个驱动其所有界面的 SDK；OpenHands 的 Agent Canvas 可以驱动 OpenHands、Claude Code、Codex、Gemini CLI、Pi、OpenCode，“或任何支持 Agent-Client Protocol（ACP）的 Agent”，并提供在 Docker 沙箱中运行的模式。为了让宽表保持可读，这两个没有放进去。

[OpenClaw](https://github.com/openclaw/openclaw) 相关但不同：它是面向聊天渠道的个人助理网关，其中“模型和 agent harness（Claude、Codex、本地模型）都是可以替换的插件”。Pi 的 README 把它称为“一个真实世界的集成”。它是 harness 的使用方，而不是编程 Agent。

### 值得注意的模式

```mermaid
flowchart LR
    A["权限放在<br/>harness 里"] --- B["opencode、Goose<br/>Cline、Claude Code"]
    C["权限放在<br/>环境里"] --- D["Pi：容器<br/>micro-VM"]
    E["两者都有"] --- F["Codex CLI<br/>DeepSeek Harness"]
```

1. **在哪里实施限制，是一个真正的设计选择。** Pi 说得很直白：“Pi 不包含内置的权限系统……默认情况下，它以启动它的用户和进程的权限运行。”opencode 有规则，但也警告 `shell` “以宿主机用户的文件系统、进程和网络权限运行”。Codex CLI 和 Claude Code 把规则和操作系统沙箱结合起来。见[权限、审批与沙箱](/zh/agents/permissions-sandboxing)。
2. **规则优先级各不相同。** opencode 采用*最后*一条匹配的规则，所以具体的例外要写在宽泛规则之后。Claude Code 不管顺序，依次评估 deny、ask、allow。两种做法都说得通，但为其中一种写的策略放到另一种里就是错的。
3. **协议层正在趋同。** Goose（`goose acp`）、DeepSeek Harness（一个 ACP server profile）和 OpenHands（ACP Agent）都支持 Agent Client Protocol，因此前端和 harness 可以自由组合。工具层面则几乎都用 MCP。
4. **事件流就是 API。** Pi 有一个“把 Agent 事件写成 JSONL”的 JSON 模式，以及一个基于 stdin/stdout 的 RPC 模式；DeepSeek Harness 区分持久的会话事件和实时的 Agent 事件；Codex 有 `exec --json`；Claude Code 有 `stream-json`。能输出干净事件流的 harness，几乎可以免费获得 IDE、Web 和 CI 等界面。
5. **会话是树，不是线。** Pi 把“会话中的消息和事件”存成一棵树，只把当前活动分支发给模型。Claude Code 和 Codex 提供了 fork。见[会话日志、恢复与中断](/zh/agents/sessions-interrupts)。
6. **编辑是文本协议。** Aider 的搜索/替换块、Claude Code 的精确匹配 `old_string`、Codex 的 `apply_patch` crate：都避免让模型重写整个文件。

## 代码示例

同一个最小权限意图（“随便读，编辑前先问，永远不许 push”）在两种规则方言中的写法。Claude Code 的规则先评估 deny；opencode 则是最后匹配的规则生效。把它们当作草图看，确切的键名请查阅各项目的文档。

```jsonc
// Claude Code: .claude/settings.json
{ "permissions": {
    "allow": ["Read", "Bash(git status *)", "Bash(git diff *)"],
    "ask":   ["Edit"],
    "deny":  ["Bash(git push *)"] } }
```

```jsonc
// opencode: opencode.jsonc (V2 action names; last matching rule wins)
{ "$schema": "https://opencode.ai/config.json",
  "permissions": {
    "edit": "ask",
    "shell": { "*": "ask", "git status *": "allow", "git diff *": "allow", "git push *": "deny" } } }
```

待核实：opencode V2 的确切 JSON 结构需对照 [opencode permissions](https://opencode.ai/docs/permissions/) 确认；上面的操作名称和通配符语义来自该页面，嵌套结构只是示意。

## 常见误区

::: warning "开源就意味着可以放心在笔记本上运行"
能读到代码并不等于它被放进了沙箱。DeepSeek Harness 自己的安全声明说，该项目“尚未经过安全审计”，并建议使用“一次性的虚拟机、容器或专用环境”。Pi 也建议用容器化来获得更强的边界。
:::

::: warning "所有 harness 说的 'ask' 都是一个意思"
在 opencode 中，`ask` 会等待客户端响应；在 Goose 的智能审批中，由 harness 决定什么算有风险；在 Claude Code 的 `dontAsk` 模式下，任何需要询问的操作都会被自动拒绝。要看语义，而不是看关键字。
:::

::: warning "功能数量是衡量 harness 的标准"
Pi 有意“跳过了子 Agent 和计划模式之类的功能”，让用户以扩展的形式自行添加。更小的核心可能更容易审计和改造。
:::

## 讨论问题

- Pi 把所有隔离都交给环境。什么时候这比 harness 内的权限规则更好？
- 如果你要写一个策略检查工具，如何安全地把 deny 优先的规则转换成最后匹配生效的规则？
- DeepSeek Harness 把 Agent 循环本身也做成了插件。你会先替换什么？任何替代循环必须保持哪些不变量？

## 参考资料

- Aider, [README](https://github.com/Aider-AI/aider), [Repository map](https://aider.chat/docs/repomap.html), [Edit formats](https://aider.chat/docs/more/edit-formats.html)
- opencode, [README](https://github.com/anomalyco/opencode), [Docs](https://opencode.ai/docs/), [Permissions](https://opencode.ai/docs/permissions/)
- Cline, [README](https://github.com/cline/cline), [Docs](https://docs.cline.bot/)
- Goose, [README](https://github.com/aaif-goose/goose), [Permission modes](https://goose-docs.ai/docs/guides/managing-tools/goose-permissions)
- Pi, [README](https://github.com/earendil-works/pi), [How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md), [Sessions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/sessions.md)
- DeepSeek Harness, [README](https://github.com/deepseek-ai/deepseek-harness), [Architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md), [Safety](https://github.com/deepseek-ai/deepseek-harness/blob/main/SAFETY.md)
- OpenHands, [README](https://github.com/OpenHands/OpenHands)
- OpenClaw, [README](https://github.com/openclaw/openclaw)
- Zero2Agent, [Agent basics course](https://onefly.top/zero2Agent/learn-agent-basic/index.html)（中文）
