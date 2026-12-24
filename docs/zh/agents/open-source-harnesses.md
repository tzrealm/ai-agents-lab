# 开源 Harness 对比

> **一句话总结**：开源的编程 Agent Harness（运行时框架）要解决的问题和 Claude Code、Codex CLI 一样，但思路差别很大。Aider 通过文本格式做编辑，并依靠 git；opencode 和 Cline 是完整的 Agent，采用 allow / ask / deny 式的审批；Goose 以 MCP 扩展和权限模式为核心；Pi 有意做得极简，完全没有权限系统，隔离交给容器；DeepSeek Harness 把包括 Agent 循环在内的每个部分都做成可替换的插件；OpenHands 的重点是在 Docker 等不同后端中运行 Agent。放在一起对比，就能看出哪些 Harness 功能必不可少，哪些只是产品取舍。

## 背景与动机

前几篇文章里的两款产品打磨得很好，但设计上有很多自己的主张。开源 Harness 则让你能直接读循环的代码，看模型提供方（provider）的适配器怎么写，再把好的做法用到自己的 Agent 里。它们之间的分歧也很有启发，比如权限到底该不该由 Harness 来管。

范围与来源：下面对每个项目的介绍，都只依据它自己的 README 和官方文档，阅读时间为 2026 年 12 月。这些项目变化很快（有几个最近改了名或换了组织），所以具体细节只代表当时的情况，请以链接里的最新内容为准。表格中的“未涉及”表示本文读过的资料没有提到，不代表没有这个功能。Zero2Agent 的 [Agent 基础课程](https://onefly.top/zero2Agent/learn-agent-basic/index.html)（中文）也讨论了其中几个 Harness。

## 核心概念

### 总览

| Harness | 语言、许可证 | 使用界面 | 一句话介绍 |
|---|---|---|---|
| [Aider](https://github.com/Aider-AI/aider) | Python，Apache-2.0 | 终端、通过注释接入 IDE | “终端里的 AI 结对编程”，以 git 为中心 |
| [opencode](https://github.com/anomalyco/opencode) | TypeScript，MIT | 终端、桌面、Web | “开源的编程 Agent” |
| [Cline](https://github.com/cline/cline) | TypeScript，Apache-2.0 | VS Code、JetBrains、CLI、桌面、SDK | IDE 里支持人工介入（human-in-the-loop）的 Agent |
| [Goose](https://github.com/aaif-goose/goose) | Rust，Apache-2.0 | 桌面、CLI、ACP | 通用 Agent，通过 MCP 扩展 |
| [Pi](https://github.com/earendil-works/pi) | TypeScript，MIT | 终端、print/JSON、RPC、SDK | “极简、可扩展的 Agent Harness” |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | TypeScript，MIT | Web、桌面、无头（headless）、SDK、ACP | “一切皆插件”（开发者预览版） |
| [OpenHands](https://github.com/OpenHands/OpenHands) | TypeScript（仓库），MIT | Agent Canvas Web UI、自托管后端 | 在本地、Docker、VM 或云端后端上运行多个 Agent |

语言和许可证取自 GitHub 仓库的元数据。

### 逐项对比

| 维度 | Aider | opencode | Goose | Pi | DeepSeek Harness |
|---|---|---|---|---|---|
| **循环设计** | 按对话轮次进行；模型用文本编辑格式给出修改，由 Aider 应用，每次修改后可以运行 lint/测试 | 内置 `build`（完全访问）和 `plan`（只读）两个 Agent，外加一个 `general` 子 Agent | Agent 循环调用 MCP 工具；oi-kit 组合了“状态机、操作、工具、模型提供方和上下文管理” | 一轮 = 模型回复，然后是工具调用，需要时再来一轮；引导消息和后续消息在轮次之间排队 | 一步 = 一次模型请求加上它的工具；循环本身（`core/agent-loop`）是可替换的插件 |
| **工具 / 编辑** | 编辑格式：`whole`、`diff`（搜索/替换）、`diff-fenced`、`udiff`、架构师模式 `editor-*` | `read`、`edit`（涵盖 edit/write/patch）、`glob`、`grep`、`shell`、`webfetch`…… | 扩展（MCP 服务器） | 默认 `read`、`bash`、`edit`、`write`；其他工具通过扩展添加 | 区分作用域的工具注册表，配有“受保护的执行流水线” |
| **模型提供方** | “几乎可以连接任何 LLM，包括本地模型” | “内置支持多种 LLM 提供方” | 支持多种模型提供方；部分本地模型可以在进程内运行 | `pi-ai`：“统一的 LLM API，支持多个提供方（OpenAI、Anthropic、Google 等）” | 模型适配器是基础套件中的插件 |
| **可扩展性** | 未涉及 | MCP 服务器、插件、自定义 Agent | MCP 扩展、自定义发行版、ACP | TypeScript 扩展可注册工具、命令、模型提供方、事件处理器、UI；还有 Skills、提示词模板、包 | Cordis 插件可以提供服务、带类型的事件和可撤销的副作用；还有 profile 和 bundle |
| **权限 / 沙箱** | 未涉及（git 让修改可以回退） | 按操作设置 allow / ask / deny，**最后匹配的规则生效**，默认 `ask`；`shell` 以宿主机用户的权限运行 | 模式：完全自主（Completely Autonomous，默认）、手动审批（Manual Approval）、智能审批（Smart Approval）；可按工具设置 | **没有内置**；需要自己用 Docker、micro-VM 扩展或策略沙箱来隔离 | 基础套件中包含沙箱和审批策略插件；文档警告它们“不保证隔离” |
| **上下文** | 列出关键符号的仓库地图（repo map），按文件依赖图排序，用 `--map-tokens` 控制 token 预算（默认 1k） | 未涉及 | oi-kit 包含对话压缩 | 自动压缩和手动 `/compact`；请求里用摘要代替较早的消息，原始消息仍保留在会话里 | 由 `core/system-prompt` 组装提示词片段和工具 schema |
| **会话** | git 提交就是长期保存的记录 | 未涉及 | 可以“从已保存的对话”恢复 | JSONL 树：`/tree`、`/fork`、`/clone`；分支摘要 | 只追加的会话日志，由 `SessionEvent` 组成 |

Cline 的 README 提到：创建文件、运行命令和浏览网页时有“人工介入审批”；模型提供方的密钥由用户自带（bring-your-own-key）；所有界面都基于同一个 SDK。OpenHands 的 Agent Canvas 可以运行 OpenHands、Claude Code、Codex、Gemini CLI、Pi、OpenCode，“或任何支持 Agent-Client Protocol（ACP）的 Agent”，并提供在 Docker 沙箱中运行的模式。上面的表格已经很宽，所以没有放这两个项目。

[OpenClaw](https://github.com/openclaw/openclaw) 与它们有关，但不是同一类：它是个人助理的网关，用来接入各种聊天渠道，其中“模型和 Agent Harness（Claude、Codex、本地模型）都是可以替换的插件”。Pi 的 README 把它列为“一个真实的集成案例”。它是使用 Harness 的一方，本身不是编程 Agent。

### 值得注意的规律

```mermaid
flowchart LR
    A["权限放在<br/>Harness 里"] --- B["opencode、Goose、<br/>Cline、Claude Code"]
    C["权限放在<br/>环境里"] --- D["Pi：容器、<br/>micro-VM"]
    E["两者都有"] --- F["Codex CLI、<br/>DeepSeek Harness"]
```

1. **在哪一层做限制，确实需要取舍。** Pi 说得很直白：“Pi 没有内置权限系统……默认情况下，启动它的用户和进程有什么权限，它就有什么权限。”opencode 有规则，但也警告 `shell` “以宿主机用户的文件系统、进程和网络权限运行”。Codex CLI 和 Claude Code 把规则和操作系统沙箱结合起来。见[权限、审批与沙箱](/zh/agents/permissions-sandboxing)。
2. **规则优先级各不相同。** opencode 以*最后*一条匹配的规则为准，所以具体的例外要写在宽泛的规则后面。Claude Code 不管书写顺序，总是先看 deny，再看 ask，最后看 allow。两种做法都有道理，但为其中一种写的策略，拿到另一种里用就会出错。
3. **协议层正在走向统一。** Goose（`goose acp`）、DeepSeek Harness（一个 ACP server profile）和 OpenHands（ACP Agent）都支持 Agent Client Protocol，因此前端和 Harness 可以混搭。工具这边，则几乎都用 MCP。
4. **事件流就是 API。** Pi 有一个“把 Agent 事件写成 JSONL”的 JSON 模式，以及一个通过 stdin/stdout 通信的 RPC 模式；DeepSeek Harness 把长期保存的会话事件和实时的 Agent 事件分开；Codex 有 `exec --json`；Claude Code 有 `stream-json`。只要 Harness 能输出清晰的事件流，再支持 IDE、Web 和 CI 等界面就几乎不用额外花功夫。
5. **会话是一棵树，不是一条线。** Pi 把“会话中的消息和事件”存成一棵树，只把当前分支发给模型。Claude Code 和 Codex 提供了分叉（fork）功能。见[会话日志、恢复与中断](/zh/agents/sessions-interrupts)。
6. **编辑靠的是文本协议。** Aider 的搜索/替换块、Claude Code 的精确匹配 `old_string`、Codex 的 `apply_patch` crate，都不需要模型重写整个文件。

## 代码示例

同样的最小权限要求（“随便读，编辑前先问，绝不许 push”），用两种规则写法来表达。Claude Code 先检查 deny；opencode 则以最后匹配的规则为准。这里只是示意，准确的键名请查各项目的文档。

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

待核实：opencode V2 的准确 JSON 结构需要对照 [opencode permissions](https://opencode.ai/docs/permissions/) 确认；上面的操作名称和通配符含义来自这个页面，嵌套结构只是示意。

## 常见误区

::: warning "开源就可以放心在自己电脑上运行"
能读到代码，不等于它就在沙箱里运行。DeepSeek Harness 自己的安全声明说，该项目“尚未经过安全审计”，并建议使用“一次性的虚拟机、容器或专用环境”。Pi 也建议用容器来加强隔离。
:::

::: warning "所有 Harness 说的 'ask' 都是一个意思"
在 opencode 中，`ask` 会等待客户端响应；在 Goose 的智能审批中，由 Harness 决定什么算有风险；在 Claude Code 的 `dontAsk` 模式下，凡是需要询问的操作都会自动拒绝。要看实际含义，不能只看关键字。
:::

::: warning "Harness 的功能越多越好"
Pi 有意“不做子 Agent 和计划模式之类的功能”，让用户自己用扩展添加。核心更小，可能更容易审查和改造。
:::

## 讨论问题

- Pi 把隔离全部交给运行环境。什么情况下，这比在 Harness 里设权限规则更好？
- 如果你要写一个策略检查工具，怎样把 deny 优先的规则安全地转换成“最后匹配生效”的规则？
- DeepSeek Harness 把 Agent 循环本身也做成了插件。你会先换掉什么？不管换成什么样的循环，哪些规则必须始终成立？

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
