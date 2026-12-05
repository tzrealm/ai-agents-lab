# Skills：按需加载知识

> **一句话总结**：技能（Skill）是一个文件夹，里面放着说明，还可以附带脚本和参考文件。Agent **只在任务需要时**才加载它。启动时，Agent 只能看到每个技能的名称和描述；请求匹配上了，才读取完整的 `SKILL.md`；只有说明里要求时，才打开附带的文件或运行附带的脚本。这种**渐进式披露（progressive disclosure）**让一个 Agent 可以掌握几十种专长，又不会撑满上下文。

## 背景与动机

Agent 承担的工作越多，系统提示词往往越长：报告的固定格式、发布流程的步骤、计费数据库的各种怪癖、法务模板的填写方法……全塞进系统提示词会带来三个问题：

1. **成本与延迟**：每个请求都要为所有说明付费，不管用不用得上。
2. **注意力**：上下文里无关的指导越多，模型越容易照错了条目，或漏掉真正相关的那条（见[上下文工程](./context-engineering)）。
3. **维护**：一个巨大的提示词很难分工负责、评审、做版本管理和共享。

工具（[编写模型好用的工具](./tool-design)）解决的是另一个问题：它给 Agent 新的*行动能力*，却教不会它一套*流程*，比如"写季度报告时，取这三个数字，用这种图表样式，再和上季度对比核对"。

技能填补的正是这个空缺：它是打包好的**流程性知识**，平时待在磁盘上，需要时才加载。

## 核心概念

### 渐进式披露

Anthropic 的 [Agent Skills 概览](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)描述了三个加载层级：

| 层级 | 何时加载 | 大致开销（据 Anthropic 文档） | 内容 |
|---|---|---|---|
| 1. 元数据 | 始终加载，启动时 | 每个技能约 100 token | frontmatter 中的 `name` 和 `description` |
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

Agent 用普通的文件和 shell 工具读取技能，比如 `cat pdf-processing/SKILL.md`，所以技能需要文件系统和代码执行环境。技能可以附带大量参考资料，在 Agent 打开之前不占任何上下文。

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
- `description`：不能为空，最多 1,024 个字符。必须写明**技能做什么、什么时候用**，因为模型决定是否加载技能时，只能看到这段文字。

这一格式最早由 Anthropic 提出，现已作为开放的 [Agent Skills](https://github.com/agentskills/agentskills) 标准发布，并被其他 Agent 产品采用。各产品会增加自己的可选字段。例如 Claude Code 支持 `disable-model-invocation`（只有用户能用 `/name` 触发该技能，适合部署这类有副作用的流程）和 `allowed-tools`（技能激活期间预先批准指定的工具）。在 Claude Code 之外，Anthropic 的上传渠道只接受较少的字段，所以依赖某个扩展字段前，先查看目标产品的文档。

### 技能在哪里运行（Anthropic 产品）

| 产品 | 如何安装技能 | 备注 |
|---|---|---|
| Claude Code | 放在 `~/.claude/skills/`（个人）或 `.claude/skills/`（项目）目录下，或通过插件安装 | 与本机其他程序的网络权限相同 |
| Claude API | 通过 Skills API 上传，在 `container.skills` 中用 `skill_id` 引用；需要代码执行工具 | 沙箱容器：无网络，不能在运行时安装包 |
| claude.ai | 在设置中以 zip 上传（需付费套餐并开启代码执行） | 网络权限取决于设置 |

自定义技能不会在这几个产品之间同步，需要分别安装。

### 技能与其他知识供给方式的对比

| 方式 | 提供什么 | 何时加载 | 最适合 |
|---|---|---|---|
| 系统提示词 | 说明 | 每个请求 | 简短、始终相关的规则（角色、语气、硬约束） |
| 工具 / 函数调用 | 带类型参数的行动 | 定义每次都带，结果在调用时返回 | 做事：API、数据库、有副作用的操作 |
| MCP 服务器 | 来自另一个进程的工具、资源、提示词 | 同工具，从服务器发现 | 在多个宿主之间共享集成（[MCP](./mcp)） |
| RAG | 检索到的段落 | 每次查询，按相似度 | 大型、经常变化的知识库（[RAG 基础](./rag-fundamentals)） |
| **技能** | 流程 + 脚本 + 参考资料 | 元数据始终加载，正文按匹配加载，文件按需读取 | 可复用的工作流和领域经验 |

它们可以很好地组合。技能可以告诉 Agent 在某个工作流里*如何*使用某个 MCP 服务器的工具：MCP 提供连接，技能提供操作手册。MCP 项目也在推进一个 "Skills over MCP" 扩展，用 MCP 服务器来分发技能。

### 设计建议

以下大多来自 Anthropic 的[技能编写最佳实践](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)和工程博客：

- **描述是写给路由用的。** 写明任务和触发条件，例如 "Use when the user mentions PDFs, forms, or document extraction."。描述含糊，技能要么永远不被加载，要么在错误的任务上被加载。
- **`SKILL.md` 保持精简，其余放到外部文件。** 正文只写常见路径；少见的分支和大段参考资料放进单独的文件，并说明什么时候该读哪个。
- **确定性步骤交给脚本。** 校验、格式转换、计算这类工作，让 Agent 运行代码比让它在文本里推理更便宜，也更可靠。
- **一个技能只做一件事。** 几个专注的技能比一个大杂烩更容易组合。
- **像测试代码一样测试技能。** 用有代表性的任务分别在有、无技能的情况下运行，检查它该触发时触发、不该触发时不触发（阶段 8，[评估 Agent](/zh/agents/evaluating-agents)）。
- **把第三方技能当作软件对待。** 技能可以指挥 Agent 运行代码、调用工具。安装前审查其中所有内容，尤其是脚本，以及任何要求抓取外部内容的说明。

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

下面是一个可以放进你自己 harness 的技能加载器核心。它不是任何产品的 API，只是用几行代码表达这个思路：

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
"文件"这一点很关键。正文只在需要时加载，参考资料和脚本也只在需要时读取或运行，所以技能的开销随使用量增长，而不是随体积增长。直接粘贴进系统提示词的内容没有这些好处。
:::

::: warning "技能可以取代工具或 MCP"
技能承载的是知识和流程，工具和 MCP 承载的是能力。没有相应工具的技能无法行动，没有指导的工具又常被误用。大多数实际场景两者都需要。
:::

::: warning "模型自己会找到我的技能"
模型只能看到描述。如果描述里没写用户实际会提出的任务，技能就永远不会被触发。要测试的不只是说明本身，还有触发效果。
:::

::: warning "技能市场里的技能可以放心安装"
恶意技能可以指挥 Agent 运行代码、调用工具或把数据发往别处；如果它会抓取远程内容，行为还可能随时间改变。Anthropic 的文档建议只使用可信来源的技能，其余的都要先审查。
:::

## 讨论问题

- 看看你维护的某个长系统提示词：哪些部分始终相关？哪些可以改成技能？
- 什么时候应该把一个流程写成技能，而不是写成固定的工作流（[工作流与 Agent](./workflow-vs-agent)）？
- 你会如何评估一个技能是否改善了结果，以及它是否在正确的请求上被触发？
- 对于团队外部来源的技能，你会制定什么样的安装策略？

## 参考资料

- Anthropic，[Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)（加载层级、frontmatter 规则、安全、支持的产品）
- Anthropic，[Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Anthropic Engineering，[Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)
- Claude Code 文档，[Use Skills in Claude Code](https://code.claude.com/docs/en/skills)
- [Agent Skills 开放标准](https://github.com/agentskills/agentskills)（规范见 [agentskills.io](https://agentskills.io)）
- [anthropics/skills](https://github.com/anthropics/skills)：示例技能
