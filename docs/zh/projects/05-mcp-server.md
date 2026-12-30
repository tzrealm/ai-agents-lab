# 05 · MCP 服务器

> **你将构建**：用官方 Python SDK（`mcp` 2.x）写一个小而安全的 MCP 服务器。它包含一组笔记工具（数据存在沙箱目录里的一个 JSON 文件中）、一个带结构化输出的文本统计工具、一个单位换算器、两个资源和一个提示词。你会先把工具当普通函数离线测试，再用同一进程里的 MCP 客户端测试，最后接入 Claude Code 或任何支持 stdio 的宿主（使用 MCP 服务器的应用）。

- **先读**：[模型上下文协议（MCP）](/zh/agents/mcp)、[写出模型好用的工具](/zh/agents/tool-design)
- **源码**：仓库中的 `projects/05-mcp-server/`
- **阶段**：[阶段 5 · 工具生态与框架](/zh/roadmap)

## 运行

```bash
cd projects/05-mcp-server
uv sync
uv run pytest                               # offline, no API key
uv run python server.py                     # stdio server: waits for a client (Ctrl+C to quit)
uv run --with "mcp[cli]" mcp dev server.py  # optional: open it in the MCP Inspector
```

接入 Claude Code（在项目目录下执行；`--` 之后的内容是启动服务器的命令）：

```bash
claude mcp add notes --transport stdio --env NOTES_DIR="$HOME/mcp-notes" \
  -- uv run --directory "$(pwd)" python server.py
```

然后在 Claude Code 中运行 `/mcp` 检查连接状态。其他宿主通常用一段 JSON 来配置，包含 `command`、`args` 和 `env`，`projects/05-mcp-server/README.md` 里有模板。

## 架构

```mermaid
flowchart LR
    H["宿主<br/>（Claude Code）"] <-->|"stdio JSON-RPC"| S["server.py<br/>MCPServer"]
    S --> T["工具<br/>笔记、统计、单位"]
    S --> R["资源<br/>notes://..."]
    S --> P["提示词<br/>review_notes"]
    T --> F[("sandbox/<br/>notes.json")]
    R --> F
```

| 类型 | 名称 | 由谁控制 | 注解 |
|---|---|---|---|
| 工具 | `add_note`、`search_notes`、`list_notes` | 模型 | `search_notes` / `list_notes` 为只读 |
| 工具 | `delete_note` | 模型 | `destructiveHint: true`，宿主应先确认 |
| 工具 | `text_stats`、`convert_units` | 模型 | 只读，不访问外部系统（closed world） |
| 资源 | `notes://all`、`notes://{note_id}` | 应用 | JSON |
| 提示词 | `review_notes(topic)` | 用户 | 很多宿主会显示为斜杠命令 |

## 代码讲解

### 1. 服务器对象

`MCPServer` 就是 1.x 中 `FastMCP` 在 2.x 里的新名字（现在导入 `mcp.server.fastmcp` 会报错，并提示去看迁移指南）。`instructions` 是对整个服务器的说明，宿主可以把它提供给模型。

<<< @/../projects/05-mcp-server/server.py#server

### 2. 只能在沙箱里读写的存储

没有任何工具接受路径参数。服务器只会读写 `NOTES_DIR` 下的 `notes.json`，写入时先写临时文件再替换，不会留下写了一半的文件（原子写入）。这样一来，某几类错误根本不会发生，比事后检查路径更可靠。

<<< @/../projects/05-mcp-server/server.py#store

### 3. 工具：写好类型注解，自动生成 schema

每个加了装饰器的函数都会成为一个工具：函数签名变成 `inputSchema`，docstring 变成模型看到的描述。`ToolAnnotations` 用来附加 `read_only_hint`、`destructive_hint` 等提示。宿主可以根据这些提示决定要不要审批，但规范也说明：除非服务器本身可信，否则不要相信这些提示。`text_stats` 返回一个 `TypedDict`，所以 SDK 还会生成 `outputSchema` 并返回 `structuredContent`；如果只返回普通的 `dict`，这两样都没有。

<<< @/../projects/05-mcp-server/server.py#tools

对于预料之中的失败（比如输入不合法），抛出 SDK 提供的 `ToolError`。客户端会收到 `isError: true` 的工具结果，里面带有你写的错误信息，模型能看到哪里出了问题并自己改正，思路和阶段 2 的错误结果一样。其他异常（包括 `ValueError`）都会被当作程序崩溃：结果仍然是 `isError: true`，但模型只能看到 `Error executing tool <name>`，详细信息只写进服务器日志，避免泄露内部细节。

<<< @/../projects/05-mcp-server/server.py#convert

### 4. 资源与提示词

资源通过 URI 来访问。`notes://{note_id}` 是一个模板，SDK 会把 `note_id` 作为参数传入。如果笔记不存在，处理函数会抛出 `ResourceNotFoundError`，客户端收到的是协议错误，因为读取资源没有 `isError` 这种结果。提示词是由用户触发的模板，引导模型按特定方式使用这些工具。这里已经有一点"把流程打包"的意思，[Skills](/zh/agents/skills) 在这个思路上走得更远。

<<< @/../projects/05-mcp-server/server.py#resources

<<< @/../projects/05-mcp-server/server.py#prompts

### 5. 通过协议测试

装饰器返回的是原函数，所以大多数测试直接调用即可。协议层面的检查则用 `mcp.Client`：把服务器对象直接传给它，就能在**同一进程内**连接，不需要子进程，也不走网络。测试会检查列出的 schema 和注解、结构化内容，以及工具失败时是否返回 `is_error` 结果，而不是抛出异常。

<<< @/../projects/05-mcp-server/tests/test_server.py#client

## 测试覆盖了什么

| 测试 | 验证什么 |
|---|---|
| `test_add_and_search_notes` | 笔记会保存到沙箱文件；标签统一成规范格式；搜索要匹配所有词 |
| `test_add_note_validates_input` | 拒绝空标题和过长的正文 |
| `test_delete_note` | 删除是幂等的（重复删除不会出问题），id 不存在时会给出提示 |
| `test_text_stats`、`test_convert_units[...]` | 工具逻辑，包括温度换算中的偏移量 |
| `test_convert_units_rejects_mixed_dimensions` | `kg → m` 会报错，而不是返回无意义的结果 |
| `test_client_lists_and_calls_tools` | 通过 MCP 检查 schema、注解、`structuredContent` 和 `isError` |
| `test_client_reads_resource_and_prompt` | 静态资源、模板资源，以及提示词渲染 |
| `test_client_sees_validation_and_not_found_messages` | 工具调用被拒绝、笔记资源不存在时，客户端都能收到具体的错误信息 |

## 在 Claude Code 里手动测试

自动化测试能证明服务器本身是对的，但看不出真实的模型会不会选对工具，也看不出宿主在执行前会做什么。这些要在接入之后手动验证。

**开始之前**

- 在执行 `claude mcp add` 的那个项目里**新开**一个 Claude Code 会话，用 `/mcp` 确认列表里有 `notes`。
- 使用默认权限模式（按 `Shift+Tab` 切换），因为其他模式可能会跳过审批。弹出审批时只批准这一次，不要选"总是允许"。

| # | 你输入 | 应该看到 | 为什么测 |
|---|---|---|---|
| 1 | `记一条笔记：标题 MCP transports，内容 stdio 和 Streamable HTTP` | 调用 `add_note`，之前可能会先用 `search_notes` 查重 | 你没有提工具名，模型只能根据**工具描述**来选 |
| 2 | `用 notes 工具把 1 kg 换算成 m` | 返回 `Cannot convert 'kg' to 'm'`，然后模型解释原因 | 看**错误信息**写得够不够清楚，模型能不能据此应对 |
| 3 | `@notes:notes://all 总结这些笔记` | 根据 `notes://all` 的内容总结，不调用 `search_notes`。内容可能由宿主直接附上，也可能由模型用 `ReadMcpResourceTool` 这类工具读取 | 使用**资源**时，由你通过 URI 指定要看的数据，而不是让模型自己去搜 |
| 4 | `/mcp__notes__review_notes MCP` | 模型搜索笔记，然后列出要点和待解决的问题 | **提示词**是由用户触发的模板 |
| 5 | `删除刚才那条笔记`，弹出审批时选择**拒绝** | 笔记还在 | **安全边界**在宿主这边，不靠模型自觉 |
| 6 | 再新开一个会话，输入 `我有哪些笔记？` | 仍然能列出那条笔记 | 笔记存在**服务器的文件**里，不在对话里 |

模型每次的表现可能不同。比如第 2 步，它可能不调用工具就直接回答，这时明确告诉它必须调用工具。

模型说"已保存"或"已删除"，不代表真的做了。第 1 步和第 5 步之后，直接查看数据：

```bash
cat ~/mcp-notes/notes.json
```

中文在文件里会显示成 `\uXXXX` 这样的转义字符，这是 `json.dumps` 的默认行为。

**如果 `/mcp` 里没有 `notes`**

- 会话在注册之前就打开了：新开一个会话。
- 会话是在别的目录启动的：`claude mcp add` 默认使用 **local** 范围，服务器只在注册时所在的项目里加载。可以在那个项目里运行 `claude mcp get notes` 检查。想在所有项目里使用，注册时加上 `-s user`。

**两类测试各自能说明什么**

| | 自动化测试 | 手动测试 |
|---|---|---|
| 检查什么 | 工具逻辑、schema、错误结果 | 工具选择、出错后的应对、审批提示 |
| 结果可重复 | 是，每次都一样 | 否，跑一次只是一个样本 |
| 需要模型 | 不需要 | 需要 |

## 练习

1. 添加 `update_note(note_id, body)`，并决定用哪些注解：它是幂等的吗？会破坏数据吗？
2. 让 `search_notes` 只返回 id、标题和一个 `notes://{id}` URI，需要全文时由宿主去读取资源。上下文占用有什么变化？
3. 添加一个 `tags://{tag}` 资源模板，列出带有该标签的笔记。
4. 用 `transport="streamable-http"` 运行服务器，在另一个脚本里用 `Client("http://localhost:8000/mcp")` 连接。
5. 写一个[技能](/zh/agents/skills)，配合这个服务器的工具，教 Agent 遵守你记笔记的习惯（标题、标签、什么时候先搜索）。

下一步：[深入 LangGraph](/zh/agents/langgraph) 和项目 [`05-langgraph-basics`](/zh/projects/05-langgraph-basics)。
