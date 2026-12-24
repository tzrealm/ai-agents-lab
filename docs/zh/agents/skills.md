# Skills：按需加载知识

> **一句话总结**：技能（Skill）是一个文件夹，里面放着说明，还可以附带脚本和参考文件。Agent **只在任务需要时**才加载它。启动时，Agent 只能看到每个技能的名称和描述；用户的请求和描述对得上，才读取完整的 `SKILL.md`；说明里要求时，才打开附带的文件或运行附带的脚本。有了这种**渐进式加载**（progressive disclosure），一个 Agent 可以掌握几十种专长，又不会撑满上下文。

## 背景与动机

Agent 承担的工作越多，系统提示词往往越长：报告的固定格式、发布流程的步骤、计费数据库的各种特殊情况、法务模板的填写方法……全塞进系统提示词会带来三个问题：

1. **成本与延迟**：每个请求都要为所有说明付费，不管用不用得上。
2. **注意力**：上下文里无关的说明越多，模型越容易照着错的那条做，或漏掉真正相关的那条（见[上下文工程](./context-engineering)）。
3. **维护**：提示词太大，很难明确由谁负责，也不方便评审、管理版本和共享。

工具（[写出模型好用的工具](./tool-design)）解决的是另一个问题：它让 Agent 能做新的*操作*，却教不会它一套*流程*，比如"写季度报告时，取这三个数字，用这种图表样式，再和上季度核对"。

技能补上的正是这一块：它是打包好的**流程知识**，平时放在磁盘上，需要时才加载。

## 核心概念

### 渐进式加载

Anthropic 的 [Agent Skills 概览](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)描述了三个加载层级：

| 层级 | 何时加载 | 大致开销（据 Anthropic 文档） | 内容 |
|---|---|---|---|
| 1. 元数据 | 启动时，始终加载 | 每个技能约 100 token | frontmatter 中的 `name` 和 `description` |
| 2. 说明 | 技能被触发时 | 少于 5k token | `SKILL.md` 正文 |
| 3. 资源与代码 | 仅在被引用时 | 访问前为零 | 其他 Markdown 文件、schema、模板；脚本直接运行，只有输出进入上下文 |

```mermaid
flowchart LR
    S["启动：<br/>名称 + 描述"] --> R{"请求匹配<br/>某个描述？"}
    R -->|否| N[技能留在<br/>磁盘上]
    R -->|是| I["读取 SKILL.md"]
    I --> F{"还需要更多？"}
    F -->|参考资料| D["读取 FORMS.md"]
    F -->|确定性步骤| X["运行脚本，<br/>读取输出"]
    F -->|否| T[执行任务]
    D --> T
    X --> T
```

Agent 用普通的文件和 shell 工具读取技能，比如 `cat pdf-processing/SKILL.md`，所以技能需要文件系统和代码执行环境。技能可以附带大量参考资料，Agent 不打开，就不占任何上下文。

### 技能的结构

```text
pdf-processing/
├── SKILL.md          # required: frontmatter + instructions
├── FORMS.md          # optional: extra guidance, read only when needed
├── REFERENCE.md
└── scripts/
    └── fill_form.py  # optional: run, not read
```

`SKILL.md` 以 YAML frontmatter 开头。在 Anthropic 的格式中，`name` 和 `description` 是必填项：

- `name`：最多 64 个字符，只能包含小写字母、数字和连字符，不能包含保留词 `anthropic` 或 `claude`。
- `description`：不能为空，最多 1,024 个字符。必须写明**技能做什么、什么时候用**，因为模型在决定要不要加载技能时，只能看到这段文字。

这个格式最早由 Anthropic 提出，现在已经发布为开放标准 [Agent Skills](https://github.com/agentskills/agentskills)，其他 Agent 产品也在采用。各产品会增加自己的可选字段。例如 Claude Code 支持 `disable-model-invocation`（只有用户能用 `/name` 触发该技能，适合部署这类有副作用的流程）和 `allowed-tools`（技能激活期间预先批准指定的工具）。除了 Claude Code，Anthropic 的其他上传渠道只接受较少的字段，所以要用某个扩展字段之前，先查一下目标产品的文档。

### 技能在哪里运行（Anthropic 产品）

| 产品 | 如何安装技能 | 备注 |
|---|---|---|
| Claude Code | 放在 `~/.claude/skills/`（个人）或 `.claude/skills/`（项目）目录下，或通过插件安装 | 网络权限和本机其他程序相同 |
| Claude API | 通过 Skills API 上传，在 `container.skills` 中用 `skill_id` 引用；需要代码执行工具 | 沙箱容器：无网络，不能在运行时安装包 |
| claude.ai | 在设置中上传 zip 文件（需要付费套餐并开启代码执行） | 网络权限取决于设置 |

自定义技能不会在这几个产品之间同步，需要分别安装。

### 技能与其他提供知识的方式对比

| 方式 | 提供什么 | 何时加载 | 最适合 |
|---|---|---|---|
| 系统提示词 | 说明 | 每个请求 | 简短、始终用得上的规则（角色、语气、硬性要求） |
| 工具 / 函数调用 | 可以执行的操作，参数带类型 | 定义每次请求都带，结果在调用时返回 | 实际做事：API、数据库、有副作用的操作 |
| MCP 服务器 | 来自另一个进程的工具、资源、提示词 | 和工具一样，从服务器获取列表 | 在多个宿主之间共享集成（[MCP](./mcp)） |
| RAG | 检索到的段落 | 每次查询时，按相似度检索 | 大型、经常变化的知识库（[RAG 基础](./rag-fundamentals)） |
| **技能** | 流程 + 脚本 + 参考资料 | 元数据始终加载，正文匹配时加载，文件按需读取 | 可重复使用的工作流和领域经验 |

这些方式可以搭配使用。比如，技能可以告诉 Agent 在某个工作流里*怎样*使用某个 MCP 服务器的工具：MCP 提供连接，技能提供操作手册。MCP 项目也在推进一个 "Skills over MCP" 扩展，用 MCP 服务器来分发技能。

### 设计建议

以下大多来自 Anthropic 的[技能编写最佳实践](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)和工程博客：

- **描述要方便模型判断该不该用。** 写明任务和触发条件，例如 "Use when the user mentions PDFs, forms, or document extraction."。描述含糊，技能要么一直不加载，要么在不该用的任务上加载。
- **`SKILL.md` 保持精简，其余放到外部文件。** 正文只写常见情况；少见的分支和大段参考资料放进单独的文件，并说明什么时候该读哪个。
- **确定性步骤交给脚本。** 校验、格式转换、计算这类工作，让 Agent 运行代码，比让它自己推算更便宜，也更可靠。
- **一个技能只做一件事。** 几个专注的技能，比一个什么都管的技能更容易组合。
- **像测试代码一样测试技能。** 挑有代表性的任务，用技能和不用技能各跑一遍，并检查它该触发时会触发、不该触发时不触发（阶段 8，[评估 Agent](/zh/agents/evaluating-agents)）。
- **把第三方技能当作软件对待。** 技能可以指挥 Agent 运行代码、调用工具。安装前要审查里面的所有内容，尤其是脚本，以及要求抓取外部内容的说明。

## 代码示例

一个最小的技能：

```markdown
---
name: release-notes
description: Draft release notes from merged pull requests in this repo's house style. Use when the user asks for release notes, a changelog entry, or "what shipped".
---

# Release notes

1. Run `python scripts/list_merged_prs.py --since <last tag>` and read its JSON output.
2. Group items into Features, Fixes, and Internal. Drop Internal unless asked.
3. One line per item, past tense, link the PR number.
4. For breaking changes, follow `BREAKING.md` (read it only if there are any).
```

下面是技能加载器的核心代码，可以放进你自己的 Harness。它不是哪个产品的 API，只是用几行代码演示这个思路：

```python
from pathlib import Path
import yaml  # PyYAML

def load_skill_index(root: Path) -> list[dict]:
    """Level 1: read only the frontmatter of every SKILL.md."""
    index = []
    for path in root.glob("*/SKILL.md"):
        _, front, _body = path.read_text().split("---", 2)
        meta = yaml.safe_load(front)
        index.append({"name": meta["name"], "description": meta["description"], "path": str(path)})
    return index

def skills_prompt(index: list[dict]) -> str:
    lines = [f"- {s['name']}: {s['description']} (read {s['path']} before using)" for s in index]
    return "Available skills. Read a skill's file only when the task matches:\n" + "\n".join(lines)

# Level 2 and 3 need no special code: the agent reads SKILL.md and referenced
# files with its ordinary read_file / bash tools when it decides to.
```

## 常见误区

::: warning "技能就是放在文件里的长提示词"
"文件"这一点很关键。正文只在需要时加载，参考资料和脚本也只在需要时读取或运行，所以技能的开销取决于用了多少，而不是文件有多大。直接粘贴进系统提示词就没有这些好处。
:::

::: warning "技能可以取代工具或 MCP"
技能提供知识和流程，工具和 MCP 提供能力。只有技能、没有对应的工具，Agent 什么也做不了；只有工具、没有说明，又常常用错。大多数实际场景两者都需要。
:::

::: warning "模型自己会找到我的技能"
模型只能看到描述。如果描述里没写到用户实际会提的任务，技能就永远不会触发。所以不仅要测试说明写得好不好，还要测试该触发时会不会触发。
:::

::: warning "技能市场里的技能可以放心安装"
恶意技能可以指挥 Agent 运行代码、调用工具或把数据发往别处；如果它会抓取远程内容，行为以后还可能变化。Anthropic 的文档建议只使用可信来源的技能，其余的都要先审查。
:::

## 讨论问题

- 看看你维护的某个长系统提示词：哪些部分始终用得上？哪些可以改成技能？
- 什么时候应该把一个流程写成技能，而不是写成固定的工作流（[工作流与 Agent](./workflow-vs-agent)）？
- 怎样评估一个技能是否改善了结果，又是否在该触发的请求上触发？
- 安装团队以外的技能，你会定什么样的规矩？

## 参考资料

- Anthropic，[Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)（加载层级、frontmatter 规则、安全、支持的产品）
- Anthropic，[Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Anthropic Engineering，[Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)
- Claude Code 文档，[Use Skills in Claude Code](https://code.claude.com/docs/en/skills)
- [Agent Skills 开放标准](https://github.com/agentskills/agentskills)（规范见 [agentskills.io](https://agentskills.io)）
- [anthropics/skills](https://github.com/anthropics/skills)：示例技能
