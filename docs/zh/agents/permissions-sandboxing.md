# 权限、审批与沙箱

> **一句话总结**：工具的**能力（capability）**是它能做什么；**权限（permission）**是这一次具体调用能不能运行。Harness（运行时框架）用分层把两者分开：由 harness 评估的 allow / ask / deny 规则，决定何时打断人的审批模式（approval mode），以及由操作系统（进程、容器或虚拟机）强制执行的沙箱（sandbox）——即使规则或模型出了错，沙箱依然有效。再加上网络出口（egress）控制，让密钥根本够不着，而不只是不出现在提示词里，并记录每一个决定以便审计。

## 背景与动机

编程 Agent 需要 shell。而 shell 能做你的用户账号能做的任何事：删除文件、读取 `~/.ssh`、推送到生产环境、用 `curl` 把 token 偷偷发出去。去掉这项能力，Agent 就没用了，所以你需要一个独立的层，逐个调用地决定什么是允许的。

这一层不仅要在模型犯糊涂时起作用，也要在模型被操纵时起作用。[提示词注入](/zh/agents/security)意味着 Agent 读到的任何文本（README、issue、网页、测试 fixture）都可能包含指令。Claude Code 的文档直接点明：权限和沙箱要一起使用，“以实现纵深防御，因为即使提示词注入绕过了 Claude 的决策，沙箱限制依然有效”（[Permissions](https://code.claude.com/docs/en/permissions)）。

## 核心概念

### 能力不等于权限

```mermaid
flowchart LR
    M["模型请求<br/>工具调用"] --> V[校验输入]
    V --> R{"规则<br/>deny / ask / allow"}
    R -->|deny| X[向模型返回错误]
    R -->|ask| H{审批者}
    H -->|否| X
    H -->|是| E
    R -->|allow| E[执行]
    E --> S["沙箱<br/>（操作系统强制）"]
    S --> L[(审计日志)]
    X --> L
```

| 层 | 回答什么问题 | 由谁强制执行 | 模型犯糊涂时还有效吗？ | 模型被恶意操纵时还有效吗？ |
|---|---|---|---|---|
| 工具设计 | 这个工具到底能做什么？ | Harness 代码 | 是 | 部分有效 |
| 权限规则 | 这次调用能运行吗？ | Harness | 是 | 规则够严时大体有效 |
| 审批 | 人同意吗？ | 人 + harness | 是 | 取决于人 |
| 沙箱 | 进程在物理上能触及什么？ | 操作系统内核 / hypervisor | 是 | 是，在其边界内 |
| 提示词指令 | 模型应该尝试做什么？ | 无 | 否 | 否 |

最后一行是为了说明一点：系统提示词或 CLAUDE.md 里的文字是指导，不是控制。Claude Code 的说法是：“权限规则由 Claude Code 强制执行，而不是由模型执行。”

### 规则：allow、ask、deny

大多数 harness 最终都收敛到三种效果，匹配对象是工具名加上针对其输入的模式：

| Harness | 语法示例 | 优先级 | 无匹配时 |
|---|---|---|---|
| Claude Code | `Bash(npm run test *)`、`Read(./.env)` | deny → ask → allow，首个匹配生效；不考虑具体程度 | 取决于工具类型和模式 |
| opencode | `shell` 下的 `"git push *": "deny"` | 最后匹配的规则生效 | `ask` |
| Codex CLI | 沙箱模式 + 审批策略 + exec-policy 规则 | 见[深入 Codex CLI](/zh/agents/inside-codex-cli) | 按审批策略 |
| 我们的项目 | `run_command(pytest*)` | deny → ask → allow | `ask`，没有审批者时失败关闭 |

Claude Code 的文档讲清楚了 deny 优先为什么有用：“像 `Bash(aws *)` 这样宽泛的 deny 规则会阻止所有匹配的调用，包括那些同时匹配更窄的 allow 规则（如 `Bash(aws s3 ls)`）的调用。”来自各个设置作用域的规则会合并，而且“如果某个工具在任一层级被拒绝，其他层级都无法允许它”。

对命令字符串做模式匹配，比看上去要弱。Claude Code 警告说，deny 规则“不会匹配通过路径调用或在 `sh -c` 内部调用的同一程序”，并建议配合沙箱的网络白名单使用。这是一条通用的教训：字符串规则能拦住失误；只有沙箱能拦住规避。

### 审批模式

模式为规则没有决定的所有情况设定默认答案：

| 风格 | Claude Code | Codex CLI | Goose |
|---|---|---|---|
| 大多数操作都询问 | `default`（Manual） | `read-only` + `on-request` | Manual Approval |
| 只自动接受编辑 | `acceptEdits` | — | — |
| 计划 / 只读 | `plan` | `read-only` 沙箱 | — |
| 由分类器决定 | `auto` | `approvals_reviewer=auto_review` | Smart Approval |
| 从不询问，改为拒绝 | `dontAsk` | `-a never`（沙箱仍然生效） | — |
| 全部允许 | `bypassPermissions` | `--yolo` | Completely Autonomous |

Claude Code 和 Codex 的文档都把最后一行留给隔离环境使用。无人值守的运行（CI、定时任务）需要为“没人在场时的 ask”做出决定；失败关闭（fail closed，即拒绝并告诉模型）是安全的默认做法，Claude Code 的 `dontAsk` 和我们项目中没有审批者时的权限闸门都是这样做的。

### 最小权限的实践

最小权限（least privilege）是一条通用的安全原则，而不是某个产品的功能。对 Agent 来说，它意味着：

- **窄工具胜过宽工具。** 允许一个 `run_tests` 工具比允许 `bash` 容易得多。我们的项目把 `pytest` 这样的白名单名称映射到由 harness 选定的固定 argv，并且不经过 shell 运行，所以 `&&` 和 `|` 只是普通参数。
- **通过解析路径来限制范围。** 解析出真实路径（处理 `..` 并跟随符号链接），检查它是否在工作区内，而不是对输入做字符串匹配。
- **保护 Agent 自身的控制机制。** Codex 的 Seatbelt profile 即使在 `workspace-write` 下也让 `.git` 和 `.codex` 保持只读（[codex-core README](https://github.com/openai/codex/tree/main/codex-rs/core)）。Claude Code 把 `.git` 和 `.claude` 视为受保护路径。能编辑自己配置的 Agent，就能给自己授予权限。
- **不要让 Agent 修改判定标准。** 如果目标是“让测试通过”，就禁止编辑测试。我们的 demo 正是这么做的。

### 沙箱的层级

| 层级 | 示例 | 隔离程度 | 代价 |
|---|---|---|---|
| 进程内检查 | 路径限制、命令白名单 | 只防失误 | 免费 |
| 操作系统进程沙箱 | macOS Seatbelt；Linux bubblewrap、seccomp、Landlock | 限制子进程的文件系统和网络 | 低；原生支持 |
| 容器 | Docker（OpenHands 的选项、Pi 的纯 Docker 模式） | 独立的文件系统和进程命名空间，共享内核 | 中等；需要镜像 |
| 虚拟机 / micro-VM | Pi 的 Gondolin micro-VM 扩展、云端沙箱 | 独立内核 | 较高；最强 |

Claude Code 的 Bash 沙箱和 Codex CLI 都使用操作系统原生沙箱：macOS 上是 Seatbelt，Linux 上是 bubblewrap（Codex 还加了 seccomp，并把 Landlock 保留为旧路径）（[Claude Code sandboxing](https://code.claude.com/docs/en/sandboxing)、[codex-linux-sandbox](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox)）。注意 Claude Code 的沙箱覆盖了什么：“只覆盖 shell 命令。Claude 的文件工具、MCP server 和 hooks 都在沙箱之外运行”。每个 harness 都有这样一条边界，要清楚你的边界在哪里。

### 网络出口与密钥

- **出口**：Claude Code 中被沙箱化的命令“没有直接通往网络的路径”；沙箱外的一个代理会对照允许和拒绝的域名检查每个主机名，而白名单一开始是空的。Codex 的 `workspace-write` 提供了一个 `network_access` 开关。正是阻断出口，才让一次密钥泄露从安全事故变成无关紧要的事。
- **密钥**：要让它们够不着，而不只是不出现在提示词里。Claude Code 的沙箱默认仍允许读取除某些被拒绝目录外的整台电脑，文档警告这“仍然允许读取凭据文件”；要为它们加上 `Read` deny 规则和沙箱读取限制。Codex 的 `shell_environment_policy.inherit`（`all`、`core`、`none`）控制子进程继承哪些环境变量。opencode 的基础策略在读取 `*.env` 文件前会询问。
- **harness 自身的凭据**（API key）应该放在父进程里，而不是放在 Agent 能读到的文件中。

### 审计

记录每一个权限决定，包括工具、对象、效果和原因，并放在会话日志中对应的工具调用旁边。这样，“Agent 为什么删了那个文件？”就有了答案，而且同样的记录还能用于[评估](/zh/agents/evaluating-agents)。Hooks 提供了另一个审计点：Claude Code 的 `PreToolUse` 和 `PermissionRequest` hooks 能在每次调用运行前看到它（[Hooks](https://code.claude.com/docs/en/hooks)）。

## 代码示例

来自 [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent) 的权限闸门：固定的 deny → ask → allow 优先级，可注入的审批者，以及在无人应答时失败关闭。

<<< @/../projects/07-mini-coding-agent/permissions.py#gate

demo 的配置。deny 规则阻止 Agent 通过“修改”测试来过关，也阻止它读取 `.env` 文件：

<<< @/../projects/07-mini-coding-agent/demo.py#gate_config

## 常见误区

::: warning "ask 模式是安全的，因为每一项我都会审批"
审批疲劳是真实存在的：弹到第二十次时，人们就会直接点“是”。提示越少越有用。对安全且频繁的操作使用 allow 规则，剩下的提示才有意义。
:::

::: warning "对 curl 设一条 deny 规则就能阻止网络访问"
它只会阻止文本匹配的命令。`python -c "import urllib…"`、`curl` 的完整路径或 `sh -c` 都能做同样的事。网络策略应该放在沙箱或网络层，而不是靠字符串匹配。
:::

::: warning "有了容器，bypass 模式就安全了"
容器能限制对宿主机的影响范围，但任何挂载进去的东西（你的仓库、你的 SSH agent、环境变量里的云凭据）仍然够得着。决定往容器里放什么，要和决定 Agent 在容器里能做什么一样谨慎。
:::

## 讨论问题

- 为一个可以运行测试、读取仓库、发起 pull request，但永远不能推送到 `main` 的 Agent 编写 deny / ask / allow 规则。其中哪些能被巧妙的命令绕过？
- 你的 CI 任务在无人在场的情况下运行一个 Agent。这时“ask”应该意味着什么？
- 你现在的密钥里，哪些仍能被沙箱中的 `cat` 读到？

## 参考资料

- Anthropic, [Configure permissions](https://code.claude.com/docs/en/permissions), [Sandboxing](https://code.claude.com/docs/en/sandboxing), [Hooks](https://code.claude.com/docs/en/hooks)
- OpenAI, [Agent approvals and security](https://developers.openai.com/codex/agent-approvals-security), [Sandboxing](https://developers.openai.com/codex/sandboxing), [Config reference](https://developers.openai.com/codex/config-reference)
- OpenAI, [codex-rs/linux-sandbox](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox) 和 [codex-rs/core](https://github.com/openai/codex/tree/main/codex-rs/core) README
- opencode, [Permissions](https://opencode.ai/docs/permissions/)
- Goose, [Permission modes](https://goose-docs.ai/docs/guides/managing-tools/goose-permissions)
- Pi, [README: Permissions & Containerization](https://github.com/earendil-works/pi)
- Anthropic, [sandbox-runtime](https://github.com/anthropics/sandbox-runtime)
