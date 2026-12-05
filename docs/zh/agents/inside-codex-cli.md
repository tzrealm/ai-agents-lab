# 深入 OpenAI Codex CLI

> **一句话总结**：Codex CLI 是 OpenAI 开源（Apache-2.0）的编程 Agent，主要用 Rust 编写。它的 Harness（运行时框架）设计围绕两个相互独立的开关：由操作系统强制执行的**沙箱模式（sandbox mode）**（`read-only`、`workspace-write`、`danger-full-access`），以及决定何时询问人类的**审批策略（approval policy）**（`on-request`、`never` 或细粒度配置）。配置是分层的 TOML（CLI 参数 > 受信任项目的 `.codex/config.toml` > profile > `~/.codex/config.toml` > 系统配置），项目指令来自 `AGENTS.md`，会话保存为可恢复或分叉的 JSONL rollout 文件，MCP 服务器以工具的形式接入，`codex exec` 和 Codex SDK 则把同一个 Agent 开放给脚本使用。

## 背景与动机

对比两个解决同样问题的 Harness，是区分“设计选择”和“必然需求”最快的方法。Codex CLI 是 [Claude Code](/zh/agents/inside-claude-code) 的一个很好的对照：它是开源的，所以对某些行为我们既可以引用文档，也可以引用代码；而且它的权限模型组织方式也不同。

资料来源：[openai/codex](https://github.com/openai/codex) 仓库（语言和许可证信息来自 GitHub 的元数据：Rust、Apache-2.0），以及从其 `docs/` 文件夹链接出去的官方文档。在撰写本文时，`developers.openai.com/codex/...` 链接会重定向到 `learn.chatgpt.com/docs/...`；本文引用的是仓库中使用的 `developers.openai.com` URL。Codex 变化很快。举个例子：文档现在说 `approval_policy = "untrusted"` 已被弃用，`codex exec --full-auto` 也不再支持，而这两者在较早的教程中都出现过。

## 核心概念

### 两个开关：沙箱与审批

```mermaid
flowchart TB
    M["模型提出<br/>一条命令"] --> R{"执行策略<br/>规则"}
    R --> A{"审批<br/>策略"}
    A -->|需要审批| H[询问用户]
    A -->|自动| S["在沙箱中运行<br/>（操作系统强制）"]
    H -->|批准| S
    H -->|拒绝| D[报告给模型]
    S --> O[输出给模型]
```

[Agent approvals and security](https://developers.openai.com/codex/agent-approvals-security) 和 [sandboxing](https://developers.openai.com/codex/sandboxing) 两个页面描述了：

| 沙箱模式 | Agent 能做什么 |
|---|---|
| `read-only` | “查看文件，但未经审批不能编辑文件或运行命令” |
| `workspace-write` | “读取文件、在工作区内编辑，并在该边界内运行常规的本地命令” |
| `danger-full-access` | “在没有沙箱限制的情况下运行”（没有文件系统或网络边界） |

| 审批策略 | 含义 |
|---|---|
| `on-request` | 沙箱允许的命令无需审批直接运行；其他命令需走审批流程（待核实：具体的升级行为） |
| `never` | 不弹出任何审批确认（`-a never`） |
| `{ granular = { ... } }` | 让某些类别的确认保持交互，其他类别自动拒绝 |
| `untrusted` | 已弃用；文档警告它“可能导致任一客户端无法启动” |

文档中给出的预设：

| 意图 | 参数 |
|---|---|
| 自动（默认预设） | `--sandbox workspace-write --ask-for-approval on-request` |
| 安全的只读浏览 | `--sandbox read-only --ask-for-approval on-request` |
| 只读 CI | `--sandbox read-only --ask-for-approval never` |
| 危险的完全访问 | `--dangerously-bypass-approvals-and-sandbox`（别名 `--yolo`），标注为不推荐 |

这种分离才是有意思的设计思路。沙箱回答“这个进程在物理上能做什么？”，审批策略回答“什么时候打断人类？”。例如，你可以完全无人值守地运行（`never`），同时依然算得上比较安全，因为沙箱是 `read-only`。Codex 还有执行策略规则（execution-policy rules），用于对特定命令放行或要求确认（[rules](https://developers.openai.com/codex/exec-policy)）；本文不介绍它们的语法。

### 平台原生的沙箱

Codex 使用各操作系统自带的机制来强制执行沙箱，而不是用容器：

| 平台 | 机制（依据文档和源码） |
|---|---|
| macOS | Seatbelt，“使用内置的 Seatbelt 框架，开箱即用”；`codex-core` 依赖 `/usr/bin/sandbox-exec` |
| Linux / WSL2 | 用 bubblewrap 做文件系统和命名空间隔离，再加上 seccomp 做系统调用过滤；使用 `PATH` 中的 `bwrap` 或自带的副本。Landlock 作为旧版实现保留 |
| Windows | 在 PowerShell 中使用原生 Windows 沙箱；在 WSL2 下使用 Linux 实现 |

Linux 部分的细节来自 [`codex-linux-sandbox` README](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox)：“该辅助程序使用 bubblewrap 进行文件系统和命名空间隔离，并使用 seccomp 进行系统调用过滤”，而它的 seccomp 模块“保留了旧版的 Landlock 文件系统实现”。[`codex-core` README](https://github.com/openai/codex/tree/main/codex-rs/core) 补充说，在 `workspace-write` 模式下，Seatbelt 配置会让 `.git`、解析出的 gitdir 和 `.codex` 保持只读，这样 Agent 能编辑你的代码，却不能改写仓库元数据或它自己的配置。

工作区之外的可写位置放在 `sandbox_workspace_write.writable_roots` 中；`workspace-write` 模式下的出站网络由 `sandbox_workspace_write.network_access` 控制（[config reference](https://developers.openai.com/codex/config-reference)）。待核实：`network_access` 的默认值；撰写本文时参考页面并未说明。`codex sandbox` 可以在同样的沙箱中运行任意命令，用来测试策略很方便。

### 分层配置

[Config basics](https://developers.openai.com/codex/config-basic) 给出了优先级，从高到低：

1. CLI 参数和 `-c`/`--config` 覆盖项
2. 项目的 `.codex/config.toml` 文件，离得最近的优先（仅限受信任的项目）
3. 用 `--profile name` 选择的 profile 文件（`~/.codex/name.config.toml`）
4. 用户配置 `~/.codex/config.toml`
5. 云端托管的默认值（如果为已登录的工作区下发了的话）
6. Unix 上的系统配置 `/etc/codex/config.toml`
7. 内置默认值

信任规则对安全很重要：“只有当你信任该项目时，Codex 才会加载项目的 `.codex/` 层。”克隆下来的仓库无法悄悄放宽你的沙箱。Claude Code 对项目设置也有类似的工作区信任步骤（[Permissions](https://code.claude.com/docs/en/permissions)）。

模型提供方同样可以配置：`model_provider` 默认为 `openai`，`model_providers.<id>` 用于定义自定义提供方，其中 `openai`、`ollama` 和 `lmstudio` 作为内置项被保留。

### AGENTS.md

[AGENTS.md](https://developers.openai.com/codex/guides/agents-md) 是 Codex 的指令文件。Codex 先读取全局的 `~/.codex/AGENTS.override.md` 或 `AGENTS.md`，然后从项目根目录逐级走到工作目录，每个目录最多取一个文件（依次为 `AGENTS.override.md`、`AGENTS.md`、配置的备用文件名）。文件按从根到下的顺序拼接，因此“离当前目录越近的文件会覆盖前面的指引，因为它们在合并后的提示词中出现得更靠后”。合并后的总大小受 `project_doc_max_bytes` 限制，默认 32 KiB。`/init` 可以生成一个初始文件。

### MCP、会话与斜杠命令

- **MCP**：`codex mcp add <name> -- <command>` 或一个 `[mcp_servers.<name>]` 表；支持 STDIO 和 streamable HTTP 传输，通过 `codex mcp login` 进行 OAuth，并可用 `enabled_tools` / `disabled_tools` 过滤（[MCP](https://developers.openai.com/codex/mcp)）。
- **会话**：会话保存为 rollout 文件；在源码中，rollout crate 把它们存放在 Codex home 目录下的 `sessions` 子目录中（[`codex-rs/rollout`](https://github.com/openai/codex/tree/main/codex-rs/rollout)）。`codex resume` 继续一个会话；`codex fork` 创建“一个新的对话，同时保留原始记录”；`--ephemeral` 则不保存 rollout 文件。
- **斜杠命令**包括 `/compact`（总结以释放上下文）、`/permissions`、`/review`、`/init`、`/mcp`、`/diff`、`/model`、`/new`、`/resume` 和 `/fork`（[CLI reference](https://developers.openai.com/codex/cli/reference)）。

### 非交互模式与 SDK

[`codex exec`](https://developers.openai.com/codex/noninteractive) 在没有 TUI 的情况下运行任务。“默认情况下，`codex exec` 在只读沙箱中运行”；需要编辑的脚本要传入 `--sandbox workspace-write`。`--json` 会把 stdout 变成 JSONL 事件流（`thread.started`、`turn.started`、`turn.completed`、`turn.failed`、`item.*`、`error`），`--output-schema` 要求最终输出符合指定 schema，`codex exec resume --last "..."` 则继续之前的一次运行。

[Codex SDK](https://developers.openai.com/codex/sdk) 以 `@openai/codex-sdk`（TypeScript）和 `openai-codex`（Python）发布。Python SDK “通过 JSON-RPC 控制本地的 Codex app-server”。

## 代码示例

一个项目级配置：保留默认沙箱，为安装依赖包放开网络，并添加一个 MCP 服务器。键名来自官方配置参考，值仅作示意。

```toml
# .codex/config.toml  (only loaded once you trust the project)
sandbox_mode = "workspace-write"
approval_policy = "on-request"

[sandbox_workspace_write]
network_access = true
writable_roots = ["../shared-fixtures"]

[mcp_servers.docs]
command = "npx"
args = ["-y", "@upstash/context7-mcp"]
```

用 TypeScript SDK 编写脚本，示例来自官方文档：

```ts
import { Codex } from "@openai/codex-sdk";

const codex = new Codex();
const thread = codex.startThread();
const result = await thread.run("Make a plan to diagnose and fix the CI failures");
console.log(result.finalResponse);
// later: codex.resumeThread(threadId, { sandboxMode: "workspace-write" })
```

## 常见误区

::: warning "审批策略设为 never 就意味着毫无安全保障"
`never` 只是去掉了确认提示，沙箱依然生效。真正危险的组合是两者都去掉，而这正是 `--dangerously-bypass-approvals-and-sandbox` 所做的事。
:::

::: warning "仓库里的 .codex/config.toml 总会生效"
项目层只对受信任的项目加载。这是有意为之：否则克隆一个仓库就可能让它的 Agent 获得 `danger-full-access`。
:::

::: warning "旧参数仍然可用"
早期 Codex 教程中的一些参数和取值（`codex exec` 上的 `--full-auto`、`approval_policy = "untrusted"`）在文档中已被标注为不支持或已弃用。复制配置之前先查看最新文档。
:::

## 讨论问题

- Codex 把“进程能做什么”（沙箱）和“何时询问”（审批策略）分开。Claude Code 则把规则、模式和可选的沙箱组合在一起。两种设计分别让什么事情变得更容易？
- 为什么要在可写的工作区内让 `.git` 保持只读？它防范的是什么攻击或意外？
- `codex exec` 默认只读，而交互模式的预设是 `workspace-write`。为什么 Harness 可能会为无人值守的运行选择更严格的默认值？

## 参考资料

- OpenAI, [openai/codex](https://github.com/openai/codex)（GitHub），包括 [`codex-rs/linux-sandbox`](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox) 和 [`codex-rs/core`](https://github.com/openai/codex/tree/main/codex-rs/core)
- OpenAI, [Agent approvals and security](https://developers.openai.com/codex/agent-approvals-security) 和 [Sandboxing](https://developers.openai.com/codex/sandboxing)
- OpenAI, [Config basics](https://developers.openai.com/codex/config-basic) 和 [Config reference](https://developers.openai.com/codex/config-reference)
- OpenAI, [AGENTS.md](https://developers.openai.com/codex/guides/agents-md)、[MCP](https://developers.openai.com/codex/mcp)、[Non-interactive mode](https://developers.openai.com/codex/noninteractive)、[Codex SDK](https://developers.openai.com/codex/sdk)、[CLI reference](https://developers.openai.com/codex/cli/reference)
