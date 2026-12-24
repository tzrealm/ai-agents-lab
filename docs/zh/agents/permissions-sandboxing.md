# 权限、审批与沙箱

> **一句话总结**：工具的**能力**（capability）是它能做什么；**权限**（permission）是这一次调用能不能运行。Harness（运行时框架）用几层机制把两者分开：allow / ask / deny 规则由 Harness 检查；审批模式（approval mode）决定什么时候打断人；沙箱（sandbox）由操作系统（进程、容器或虚拟机）强制执行，即使规则或模型出了错也依然有效。此外，还要控制对外的网络访问（egress）；密钥不能只是不写进提示词，而是要让 Agent 根本拿不到；每一个决定都要记录下来，方便审计。

## 背景与动机

编程 Agent 需要 shell。而你的用户账号能做的事，shell 都能做：删除文件、读取 `~/.ssh`、推送到生产环境、用 `curl` 把 token 偷偷发出去。去掉这项能力，Agent 就没用了，所以需要单独加一层，对每次调用逐一决定是否允许。

不管模型是自己犯糊涂，还是被人操纵，这一层都要起作用。[提示词注入](/zh/agents/security)意味着 Agent 读到的任何文本（README、issue、网页、测试 fixture）都可能包含指令。Claude Code 的文档说得很直接：权限和沙箱要一起用，“实现多层防御（defense-in-depth），因为即使提示词注入绕过了 Claude 的判断，沙箱限制依然有效”（[Permissions](https://code.claude.com/docs/en/permissions)）。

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
    E --> S["沙箱<br/>（操作系统强制执行）"]
    S --> L[(审计日志)]
    X --> L
```

| 层 | 回答什么问题 | 由谁强制执行 | 模型犯糊涂时还有效吗？ | 模型被恶意操纵时还有效吗？ |
|---|---|---|---|---|
| 工具设计 | 这个工具到底能做什么？ | Harness 代码 | 是 | 部分有效 |
| 权限规则 | 这次调用能运行吗？ | Harness | 是 | 规则够严时基本有效 |
| 审批 | 人同意吗？ | 人 + Harness | 是 | 取决于人 |
| 沙箱 | 进程实际上能访问什么？ | 操作系统内核 / hypervisor | 是 | 是，但仅限沙箱范围内 |
| 提示词指令 | 模型应该尝试做什么？ | 没有强制机制 | 否 | 否 |

列出最后一行，是想说明：系统提示词或 CLAUDE.md 里的文字只能引导模型，不能真正限制它。Claude Code 的说法是：“权限规则由 Claude Code 强制执行，而不是由模型执行。”

### 规则：allow、ask、deny

大多数 Harness 最后都采用这三种结果，并用工具名加输入内容的模式来匹配：

| Harness | 语法示例 | 优先级 | 没有匹配时 |
|---|---|---|---|
| Claude Code | `Bash(npm run test *)`、`Read(./.env)` | deny → ask → allow，第一条匹配的规则生效；不看规则写得有多具体 | 取决于工具类型和模式 |
| opencode | `shell` 下的 `"git push *": "deny"` | 最后匹配的规则生效 | `ask` |
| Codex CLI | 沙箱模式 + 审批策略 + exec-policy 规则 | 见[深入 Codex CLI](/zh/agents/inside-codex-cli) | 按审批策略 |
| 我们的项目 | `run_command(pytest*)` | deny → ask → allow | `ask`，没有审批者时直接拒绝 |

Claude Code 的文档讲清楚了 deny 优先有什么用：“像 `Bash(aws *)` 这样宽泛的 deny 规则会阻止所有匹配的调用，即使这个调用同时匹配更具体的 allow 规则（如 `Bash(aws s3 ls)`）。”各个作用域的规则会合并，而且“只要工具在任何一层被拒绝，其他层都不能再允许它”。

用模式匹配命令字符串，并没有看上去那么可靠。Claude Code 提醒，同一个程序如果通过路径调用，或者放在 `sh -c` 里调用，deny 规则就“匹配不到”，并建议配合沙箱的网络白名单使用。这个道理是通用的：字符串规则能拦住无心之失，但只有沙箱能拦住有意绕过。

### 审批模式

规则没有覆盖到的情况，由模式决定默认怎么处理：

| 方式 | Claude Code | Codex CLI | Goose |
|---|---|---|---|
| 大多数操作都询问 | `default`（Manual） | `read-only` + `on-request` | Manual Approval |
| 只自动接受编辑 | `acceptEdits` | — | — |
| 计划 / 只读 | `plan` | `read-only` 沙箱 | — |
| 由分类器决定 | `auto` | `approvals_reviewer=auto_review` | Smart Approval |
| 从不询问，直接拒绝 | `dontAsk` | `-a never`（沙箱仍然生效） | — |
| 全部允许 | `bypassPermissions` | `--yolo` | Completely Autonomous |

Claude Code 和 Codex 的文档都要求，最后一行只能在隔离环境中使用。CI、定时任务运行时没人看着，所以要事先定好：遇到“ask”却没人回答时怎么办。安全的默认做法是直接拒绝并告诉模型（fail closed）。Claude Code 的 `dontAsk` 就是这样做的，我们项目的权限检查在没有审批者时也是如此。

### 最小权限怎么落地

最小权限（least privilege）是一条通用的安全原则，不是某个产品的功能。用到 Agent 上，就是：

- **专用工具好过万能工具。** 放行一个 `run_tests` 工具，比放行 `bash` 容易得多。在我们的项目里，`pytest` 这样的白名单名称对应一组由 Harness 定好的固定参数（argv），运行时不经过 shell，所以 `&&` 和 `|` 只是普通参数。
- **先解析路径，再限制范围。** 先解析出真实路径（处理 `..` 和符号链接），再检查它是否在工作区内，不要直接拿输入做字符串匹配。
- **保护用来约束 Agent 的配置。** Codex 的 Seatbelt 配置即使在 `workspace-write` 下也让 `.git` 和 `.codex` 保持只读（[codex-core README](https://github.com/openai/codex/tree/main/codex-rs/core)）。Claude Code 把 `.git` 和 `.claude` 视为受保护路径。Agent 如果能改自己的配置，就能给自己加权限。
- **别让 Agent 改判定标准。** 如果目标是“让测试通过”，就禁止编辑测试。我们的 demo 就是这么做的。

### 沙箱的层级

| 层级 | 示例 | 隔离程度 | 成本 |
|---|---|---|---|
| 进程内检查 | 路径限制、命令白名单 | 只能防失误 | 没有额外成本 |
| 操作系统进程沙箱 | macOS Seatbelt；Linux bubblewrap、seccomp、Landlock | 限制子进程的文件系统和网络 | 低；系统自带 |
| 容器 | Docker（OpenHands 的选项、Pi 的纯 Docker 模式） | 文件系统和进程命名空间独立，但共用内核 | 中等；需要镜像 |
| 虚拟机 / micro-VM | Pi 的 Gondolin micro-VM 扩展、云端沙箱 | 独立内核 | 较高；隔离最强 |

Claude Code 的 Bash 沙箱和 Codex CLI 都使用操作系统原生沙箱：macOS 上是 Seatbelt，Linux 上是 bubblewrap（Codex 还加了 seccomp，并保留了旧的 Landlock 实现）（[Claude Code sandboxing](https://code.claude.com/docs/en/sandboxing)、[codex-linux-sandbox](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox)）。注意 Claude Code 的沙箱管到哪里：“只覆盖 shell 命令。Claude 的文件工具、MCP 服务器和 Hooks 都在沙箱之外运行”。每个 Harness 的沙箱都有这样的边界，要弄清你用的那个边界在哪里。

### 网络出口与密钥

- **网络出口**：Claude Code 在沙箱里运行的命令“不能直接访问网络”；沙箱外有一个代理，会按允许和拒绝的域名检查每个主机名，白名单一开始是空的。Codex 的 `workspace-write` 提供了一个 `network_access` 开关。只要堵住网络出口，密钥就算泄露，也不会酿成安全事故。
- **密钥**：不能只是不写进提示词，而是要让 Agent 拿不到。Claude Code 的沙箱默认仍允许读取整台电脑上的文件，只有少数目录禁止访问，文档警告这“仍然允许读取凭据文件”；要给这些文件加上 `Read` deny 规则和沙箱读取限制。Codex 的 `shell_environment_policy.inherit`（`all`、`core`、`none`）控制子进程继承哪些环境变量。opencode 的基础策略会在读取 `*.env` 文件前询问。
- **Harness 自己用的凭据**（API key）应该放在父进程里，不要放在 Agent 能读到的文件中。

### 审计

每一个权限决定都要记录，包括工具、操作对象、结果和原因，并写在会话日志里对应的工具调用旁边。这样，“Agent 为什么删了那个文件？”就有据可查，这些记录还能用于[评估](/zh/agents/evaluating-agents)。Hooks 也可以用来审计：Claude Code 的 `PreToolUse` 和 `PermissionRequest` Hooks 能在每次调用运行前看到它（[Hooks](https://code.claude.com/docs/en/hooks)）。

## 代码示例

来自 [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent) 的权限检查：优先级固定为 deny → ask → allow，审批者可以从外部传入，没人回答时直接拒绝。

<<< @/../projects/07-mini-coding-agent/permissions.py#gate

demo 的配置。deny 规则防止 Agent 靠“修”测试来过关，也不让它读取 `.env` 文件：

<<< @/../projects/07-mini-coding-agent/demo.py#gate_config

## 常见误区

::: warning "ask 模式很安全，因为每一项我都会审批"
人真的会审批疲劳：确认弹出二十次之后，大家就会直接点“是”。确认越少，才越有用。安全又频繁的操作用 allow 规则放行，剩下的确认才有意义。
:::

::: warning "对 curl 设一条 deny 规则就能阻止网络访问"
它只能拦住文本匹配得上的命令。`python -c "import urllib…"`、`curl` 的完整路径或 `sh -c` 都能做同样的事。网络限制应该由沙箱或网络层来做，不能靠字符串匹配。
:::

::: warning "有了容器，bypass 模式就安全了"
容器能限制对宿主机的影响，但放进容器的东西（你的仓库、SSH agent、环境变量里的云凭据），Agent 仍然能访问。决定往容器里放什么，要和决定 Agent 在里面能做什么一样谨慎。
:::

## 讨论问题

- 假设一个 Agent 可以运行测试、读取仓库、发起 pull request，但绝不能推送到 `main`。请为它编写 deny / ask / allow 规则。其中哪些规则能用巧妙的命令绕过？
- 你的 CI 任务在没人看着的情况下运行一个 Agent。这时遇到“ask”该怎么处理？
- 你现在有哪些密钥，在沙箱里用 `cat` 仍然能读到？

## 参考资料

- Anthropic, [Configure permissions](https://code.claude.com/docs/en/permissions), [Sandboxing](https://code.claude.com/docs/en/sandboxing), [Hooks](https://code.claude.com/docs/en/hooks)
- OpenAI, [Agent approvals and security](https://developers.openai.com/codex/agent-approvals-security), [Sandboxing](https://developers.openai.com/codex/sandboxing), [Config reference](https://developers.openai.com/codex/config-reference)
- OpenAI, [codex-rs/linux-sandbox](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox) 和 [codex-rs/core](https://github.com/openai/codex/tree/main/codex-rs/core) README
- opencode, [Permissions](https://opencode.ai/docs/permissions/)
- Goose, [Permission modes](https://goose-docs.ai/docs/guides/managing-tools/goose-permissions)
- Pi, [README: Permissions & Containerization](https://github.com/earendil-works/pi)
- Anthropic, [sandbox-runtime](https://github.com/anthropics/sandbox-runtime)
