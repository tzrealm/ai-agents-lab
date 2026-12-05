# 05 · MCP 服务器

> **你将构建**：用官方 Python SDK（`mcp` 2.x）写一个小巧、安全的 MCP 服务器。它包含基于沙箱目录中单个 JSON 文件的笔记工具、一个带结构化输出的文本统计工具、一个单位换算器、两个资源和一个提示词。你会先把它当普通函数离线测试，再通过进程内的 MCP 客户端测试，最后把它接入 Claude Code 或任何支持 stdio 的宿主。

- **先读**：[模型上下文协议（MCP）](/zh/agents/mcp)、[编写模型好用的工具](/zh/agents/tool-design)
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
claude mcp add --transport stdio --env NOTES_DIR="$HOME/mcp-notes" notes \
  -- uv run --directory "$(pwd)" python server.py
```

然后在 Claude Code 中运行 `/mcp` 检查连接状态。其他宿主通常接受一段包含 `command`、`args`、`env` 的 JSON 配置，`projects/05-mcp-server/README.md` 里有模板。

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

| 原语 | 名称 | 控制方 | 注解 |
|---|---|---|---|
| 工具 | `add_note`、`search_notes`、`list_notes` | 模型 | `search_notes` / `list_notes` 为只读 |
| 工具 | `delete_note` | 模型 | `destructiveHint: true`，宿主应先确认 |
| 工具 | `text_stats`、`convert_units` | 模型 | 只读，封闭世界（closed world） |
| 资源 | `notes://all`、`notes://{note_id}` | 应用 | JSON |
| 提示词 | `review_notes(topic)` | 用户 | 很多宿主会显示为斜杠命令 |

## 代码讲解

### 1. 服务器对象

`MCPServer` 就是 1.x 中 `FastMCP` 在 2.x 里的新名字（现在导入 `mcp.server.fastmcp` 会报错，并提示去看迁移指南）。`instructions` 是服务器级别的提示，宿主可以把它展示给模型。

<<< @/../projects/05-mcp-server/server.py#server

### 2. 逃不出沙箱的存储

没有任何工具接受路径参数。服务器唯一会碰的文件是 `NOTES_DIR` 下的 `notes.json`，并通过临时文件原子写入。这样从设计上消除一整类错误，比事后校验路径更可靠。

<<< @/../projects/05-mcp-server/server.py#store

### 3. 工具：类型注解进，schema 出

每个被装饰的函数都会成为一个工具：函数签名变成 `inputSchema`，docstring 变成模型读到的描述。`ToolAnnotations` 用来附加 `read_only_hint`、`destructive_hint` 等提示。宿主可以据此做审批决策，但规范要求：除非服务器可信，否则应把它们视为不可信。`text_stats` 返回一个 `TypedDict`，所以 SDK 还会生成 `outputSchema` 并返回 `structuredContent`；如果只返回裸 `dict`，这两样都没有。

<<< @/../projects/05-mcp-server/server.py#tools

错误就是普通的异常。SDK 会把它转换成 `isError: true` 的工具结果，模型能看到错误信息并自行恢复，思路和阶段 2 的错误结果一样。

<<< @/../projects/05-mcp-server/server.py#convert

### 4. 资源与提示词

资源用 URI 寻址。`notes://{note_id}` 是一个模板，SDK 会把 `note_id` 作为参数传入。提示词是由用户触发的模板，引导模型以特定方式使用这些工具，算是对[技能](/zh/agents/skills)那种"打包流程"思路的一次小尝试。

<<< @/../projects/05-mcp-server/server.py#resources

<<< @/../projects/05-mcp-server/server.py#prompts

### 5. 通过协议进行测试

装饰器返回的是原函数，所以大多数测试直接调用即可。协议层面的检查则用 `mcp.Client`：它可以直接接收服务器对象，在**进程内**连接，不需要子进程，也不走网络。测试会检查列出的 schema 和注解、结构化内容，以及失败的工具以 `is_error` 结果返回，而不是抛出异常。

<<< @/../projects/05-mcp-server/tests/test_server.py#client

## 测试覆盖了什么

| 测试 | 验证的性质 |
|---|---|
| `test_add_and_search_notes` | 笔记持久化到沙箱文件；标签被规范化；搜索要求匹配所有词 |
| `test_add_note_validates_input` | 拒绝空标题和过长的正文 |
| `test_delete_note` | 删除是幂等的，id 不存在时会给出提示 |
| `test_text_stats`、`test_convert_units[...]` | 工具逻辑，包括温度的偏移换算 |
| `test_convert_units_rejects_mixed_dimensions` | `kg → m` 会报错，而不是返回无意义的结果 |
| `test_client_lists_and_calls_tools` | 通过 MCP 检查 schema、注解、`structuredContent` 和 `isError` |
| `test_client_reads_resource_and_prompt` | 静态资源、模板资源，以及提示词渲染 |

## 练习

1. 添加 `update_note(note_id, body)`，并为它选择注解：它是幂等的吗？是破坏性的吗？
2. 让 `search_notes` 只返回 id、标题和一个 `notes://{id}` URI，由宿主读取资源获得全文。上下文占用有什么变化？
3. 添加一个 `tags://{tag}` 资源模板，列出带有该标签的笔记。
4. 用 `transport="streamable-http"` 运行服务器，在另一个脚本里用 `Client("http://localhost:8000/mcp")` 连接。
5. 写一个[技能](/zh/agents/skills)，在这个服务器的工具之上，教 Agent 你的笔记规范（标题、标签、什么时候先搜索）。

下一步：[深入 LangGraph](/zh/agents/langgraph) 和项目 [`05-langgraph-basics`](/zh/projects/05-langgraph-basics)。
