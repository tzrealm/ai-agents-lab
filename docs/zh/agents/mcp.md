# 模型上下文协议（MCP）

> **一句话总结**：MCP（Model Context Protocol）是一个开放协议，让任何 AI 应用（**宿主**）都能用同一套标准接口连接任何提供能力的程序（**服务器**）。服务器对外提供三类基本能力：**工具**（由模型调用）、**资源**（由应用加进上下文）和**提示词**（由用户选用）。消息格式是 JSON-RPC，通过 **stdio** 或 **Streamable HTTP** 传输。MCP 只统一了连接方式，并不保证服务器可信：审批和权限控制仍然由宿主负责。

## 背景与动机

在[工具调用全流程](./tool-calling)中，你在自己的 Agent 里定义了工具：名称、描述、schema，再加一个 Python 函数。但如果想在*另一个*应用里用同一个工具，这种做法就不够用了。为某个聊天应用写的 GitHub 集成，到了 IDE 里得重写一遍，到了命令行 Agent 里再写一遍，换个框架又得写一遍。

如果有 $N$ 个 AI 应用和 $M$ 个要接入的系统，两两单独对接，要写 $N \times M$ 份集成。有了共同的协议，就只要 $N + M$ 份：每个应用实现一次 MCP 客户端，每个系统提供一次 MCP 服务器，任意两者就都能对接。

```mermaid
flowchart LR
    subgraph Before["N × M 种集成"]
        A1[聊天应用] --- G1[GitHub]
        A1 --- D1[数据库]
        A2[IDE] --- G1
        A2 --- D1
    end
    subgraph After["MCP：N + M"]
        B1[聊天应用] --- P((MCP))
        B2[IDE] --- P
        P --- G2[GitHub 服务器]
        P --- D2[数据库服务器]
    end
```

规范提到，MCP 借鉴了[语言服务器协议（Language Server Protocol, LSP）](https://microsoft.github.io/language-server-protocol/)。LSP 解决的是编辑器支持各种编程语言的问题，思路一样：语言服务器写一次，所有支持 LSP 的编辑器都能用。

## 核心概念

### 架构：宿主、客户端、服务器

| 角色 | 是什么 | 例子 |
|---|---|---|
| **宿主（Host）** | 用户直接使用的 AI 应用。负责创建客户端、执行安全策略、征得用户同意、接入 LLM | Claude Code、IDE、桌面聊天应用、你自己的 Agent |
| **客户端（Client）** | 宿主内部的连接器。每个客户端**只**对接一个服务器 | 每个已配置的服务器对应一个 |
| **服务器（Server）** | 对外提供工具、资源和提示词的程序，可以是本地进程，也可以是远程服务 | 笔记服务器、GitHub 服务器、数据库服务器 |

```mermaid
flowchart LR
    subgraph Host["宿主（AI 应用）"]
        L[LLM]
        C1[客户端 1]
        C2[客户端 2]
    end
    C1 <-->|stdio| S1["本地服务器<br/>（文件、git）"]
    C2 <-->|Streamable HTTP| S2["远程服务器<br/>（SaaS API）"]
    L -.-> C1
    L -.-> C2
```

[架构文档](https://modelcontextprotocol.io/specification/2026-07-28/architecture)里有一条设计原则对安全很重要：服务器不应该能读到完整对话，也不应该能"看到"其他服务器的内容。对话保存在宿主里，每个服务器只能拿到发给它的请求里带的信息。

### 服务器原语

服务器提供的三种基本能力，规范里叫原语（primitives），按**由谁控制**来区分：

| 原语 | 控制方 | 是什么 | 常见界面 |
|---|---|---|---|
| **工具（Tools）** | 模型 | 模型可以调用的函数，用来执行操作或获取信息。每个工具都有名称、描述和 JSON Schema 格式的 `inputSchema`，还可以带 `outputSchema` | Agent 循环中的工具调用 |
| **资源（Resources）** | 应用 | 用 URI 标识的数据（`file:///...`、`notes://all`），由宿主读取后加进上下文。URI 模板可以带参数 | 文件选择器、"添加上下文"菜单 |
| **提示词（Prompts）** | 用户 | 带名称、可传参的消息模板 | 斜杠命令、菜单项 |

设计服务器时，这个划分很好用。"搜索我的笔记"是工具，因为由模型决定什么时候搜。"当前这条笔记"是资源，因为由应用或用户决定要不要加进来。"每周回顾"是提示词，因为是用户主动触发的。

工具还可以带**注解（annotations）**，如 `readOnlyHint`、`destructiveHint`、`idempotentHint`、`openWorldHint`，宿主可以据此决定哪些调用需要确认。规范指出：除非来自可信的服务器，否则应当把注解看作**不可信**的信息。

### 客户端特性

服务器有时也需要宿主这边帮忙。在当前修订版（`2026-07-28`）中：

- **征询（Elicitation）**：服务器请用户补充输入，比如确认某个操作，或填写缺少的字段。
- **采样（Sampling）**（服务器请宿主的 LLM 生成内容）和**根目录（Roots）**（宿主告诉服务器可以使用哪些目录）仍然可用，但自 `2026-07-28` 起已**弃用**。建议的迁移方式是：不用采样，直接调用 LLM 提供商的 API；不用根目录，改用工具参数或配置传入目录。

旧资料常把采样和根目录列为核心特性，这在 `2025-11-25` 及之前确实如此。

### 传输方式

| 传输方式 | 工作原理 | 适用场景 |
|---|---|---|
| **stdio** | 客户端把服务器作为子进程启动，通过 stdin/stdout 传输按行分隔的 JSON-RPC，日志写到 stderr | 用户本机上的本地工具 |
| **Streamable HTTP** | 每条消息都是一次 HTTP POST，发到同一个 MCP 端点。响应是一个 JSON 对象，或一个只服务于这次请求的 SSE 流 | 远程服务器、多人共用的服务器 |

较早的 **HTTP+SSE** 传输（来自 `2024-11-05`）已弃用，由 Streamable HTTP 取代。远程服务器用 OAuth 做授权，规范里有详细定义。

### 生命周期：从握手到无状态

在 `2025-11-25` 及之前的修订版中，连接以一个 `initialize` 请求开始：客户端和服务器交换协议版本和能力，然后客户端发送 `notifications/initialized`。Streamable HTTP 把这次连接当作一个会话，用 `Mcp-Session-Id` 请求头来跟踪。

[`2026-07-28` 修订版](https://modelcontextprotocol.io/specification/2026-07-28/changelog)让协议变成了**无状态**的：

- 取消 `initialize` 握手，每个请求都在 `_meta` 里带上协议版本和客户端能力。
- 服务器需要实现 `server/discover`，客户端可以事先查询它支持的版本和能力。
- 取消协议层的会话。服务器如果要跨调用保存状态，就明确返回一个句柄（handle，相当于状态的编号），之后作为普通的工具参数传递。
- 服务器向客户端发起的请求（征询，以及已弃用的采样和根目录）改用**多轮往返**（multi round-trip）模式：服务器返回一个 `input_required` 结果，客户端带上答案，把原请求再发一次。

这些细节 SDK 基本都替你处理了。官方 Python SDK 2.x 同时支持新旧两代协议：先用 `server/discover` 探测，遇到旧服务器再退回握手模式。不过，读日志或看旧教程时，还是要分清讲的是哪一代协议。

### 安全与审批边界

规范的核心原则有三条：用户同意与控制、数据隐私、工具安全。调用工具等于执行任意代码，所以宿主在调用任何工具前，都必须得到用户的明确同意。协议本身没法强制做到这些，只能靠实现者落实。

实际应用中，不同的风险要由不同的角色来防：

| 风险 | 由谁负责 |
|---|---|
| 工具删掉或发出了某些东西 | 宿主：审批提示、白名单、只读模式 |
| 工具结果里夹带了注入指令（"忽略之前的指令……"） | 宿主和模型：把工具输出当作数据（见[安全](/zh/agents/security)） |
| 服务器有恶意，或被人攻破 | 用户和宿主：只安装可信的服务器、锁定版本、审查它申请的权限 |
| 服务器读取了不该读的内容 | 服务器作者：最小权限、不接受任意路径、使用沙箱目录 |
| 远程服务器的凭证 | 双方：OAuth 流程、限定权限范围的令牌，绝不在工具参数里传令牌 |

阶段 7 的[权限、审批与沙箱](/zh/agents/permissions-sandboxing)会讲真实的 Harness 如何实现宿主这一侧。

### 生态

- 官方 SDK 覆盖多种语言。本阶段项目使用的是 [Python SDK](https://github.com/modelcontextprotocol/python-sdk)。
- **MCP Inspector** 是一个开发者工具，可以连接服务器，手动调用它的工具。
- 多数 Agent 框架都能把 MCP 服务器当作工具来源（见[框架概览](./framework-survey)），许多宿主（IDE、命令行 Agent、桌面应用）也都是 MCP 客户端。
- 可选的**扩展**（extensions）在核心协议之外增加功能，例如 Tasks（长时间运行的操作）、MCP Apps（交互式界面）以及 Skills over MCP。

## 代码示例

用 Python SDK 2.x 写一个最小的服务器。SDK 1.x 中这个类叫 `FastMCP`，位于 `mcp.server.fastmcp`；2.x 中改名为 `MCPServer`：

```python
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

mcp = MCPServer("demo")

@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def convert_km_to_miles(km: float) -> float:
    """Convert kilometres to miles."""         # becomes the tool description
    return km / 1.609344                        # type hints become the JSON Schema

@mcp.resource("notes://{note_id}")
def note(note_id: str) -> str:
    """Return one note by id."""
    return load_note(note_id)

@mcp.prompt()
def weekly_review(week: str) -> str:
    return f"Summarize my notes from week {week} and list open questions."

if __name__ == "__main__":
    mcp.run()          # stdio by default
```

同一个 SDK 也提供客户端。测试时可以直接在进程内连接服务器对象，不需要启动子进程：

```python
from mcp import Client

async with Client(mcp) as client:
    tools = await client.list_tools()
    result = await client.call_tool("convert_km_to_miles", {"km": 10})
```

完整项目见 [`05-mcp-server`](/zh/projects/05-mcp-server)，包含限制在沙箱目录里的笔记、注解、资源、提示词、测试，以及 Claude Code 的接入方法。

## 常见误区

::: warning "MCP 是一种新的工具调用方式"
模型做的仍然是普通的工具调用。MCP 统一的是*宿主*怎样发现和调用另一个进程里的工具。在模型看来，MCP 工具和工具列表里的其他工具没有区别。
:::

::: warning "只要是 MCP 服务器就是安全的"
MCP 只负责连接，不保证可信。服务器可能有 bug、权限过大，甚至有恶意；工具结果也可能夹带提示词注入。安装服务器要像安装软件一样谨慎，破坏性操作的审批要留在宿主里。
:::

::: warning "能找到的服务器都连上"
每连接一个工具，它的名称、描述和 schema 都会占用上下文，也会分散模型的注意力。相似的工具太多，模型反而更容易选错。只连接任务需要的服务器，工具宁可少而精（见[写出模型好用的工具](./tool-design)）。
:::

::: warning "资源和工具可以互换"
两者可以返回同样的数据，但控制方不同：工具由模型决定何时运行，资源由应用或用户决定何时加进上下文。选哪个，看"应该由谁来决定"。
:::

## 讨论问题

- 挑一个你常用的内部 API：哪些部分适合做成工具，哪些做成资源，哪些做成提示词？
- 你的宿主每次调用工具都弹出审批。怎样用注解和白名单减少弹窗，又不牺牲安全？
- 把一个 stdio 服务器改成 Streamable HTTP，给整个团队用，会有哪些变化：认证、多租户、限流、日志？
- `2026-07-28` 修订版去掉了协议层会话。现在每个用户的状态应该放在哪里？

## 参考资料

- [MCP 规范 2026-07-28 修订版](https://modelcontextprotocol.io/specification/2026-07-28)，包括[架构](https://modelcontextprotocol.io/specification/2026-07-28/architecture)、[服务器特性](https://modelcontextprotocol.io/specification/2026-07-28/server)、[传输](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)和[变更日志](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
- [已弃用特性列表](https://modelcontextprotocol.io/specification/2026-07-28/deprecated)（Sampling、Roots、Logging、HTTP+SSE）
- [GitHub 上的规范源码](https://github.com/modelcontextprotocol/modelcontextprotocol)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) 及其 [v1 → v2 迁移指南](https://py.sdk.modelcontextprotocol.io/migration/)
- Claude Code 文档，[Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp)
- Anthropic，[Introducing the Model Context Protocol](https://www.anthropic.com/news/model-context-protocol)，2024
