# Skills: Loading Knowledge on Demand

> **TL;DR**: A skill is a folder of instructions, plus optional scripts and reference files, that an agent loads **only when a task needs it**. At startup the agent sees just each skill's name and description. When a request matches, it reads the full `SKILL.md`, and it opens bundled files or runs bundled scripts only if the instructions call for them. This **progressive disclosure** lets an agent carry dozens of specialties without filling its context.

## Background and motivation

As an agent takes on more work, its system prompt tends to grow: the house style for reports, the steps for a release, the quirks of the billing database, how to fill in the legal template. Putting all of it in the system prompt causes three problems:

1. **Cost and latency**: every request pays for every instruction, relevant or not.
2. **Attention**: the more unrelated guidance in context, the more likely the model follows the wrong piece or misses the right one (see [Context engineering](./context-engineering)).
3. **Maintenance**: one giant prompt is hard to own, review, version, and share.

Tools ([Writing tools the model can use well](./tool-design)) solve a different problem. They give the agent new *actions*. They don't teach it a *procedure*, such as "for a quarterly report, pull these three numbers, use this chart style, and check against last quarter."

Skills fill that gap. They are packaged **procedural knowledge** that stays on disk until needed.

## Core concepts

### Progressive disclosure

Anthropic's [Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) describes three levels of loading:

| Level | When loaded | Approximate cost (per Anthropic's docs) | Content |
|---|---|---|---|
| 1. Metadata | Always, at startup | ~100 tokens per skill | `name` and `description` from the frontmatter |
| 2. Instructions | When the skill is triggered | Under 5k tokens | The body of `SKILL.md` |
| 3. Resources and code | Only when referenced | Nothing until accessed | Extra Markdown files, schemas, templates. Scripts run, and only their output enters context |

```mermaid
flowchart LR
    S["Startup:<br/>names + descriptions"] --> R{"Request matches<br/>a description?"}
    R -->|no| N[Skill stays<br/>on disk]
    R -->|yes| I["Read SKILL.md"]
    I --> F{"Needs more?"}
    F -->|reference| D["Read FORMS.md"]
    F -->|deterministic step| X["Run script,<br/>read output"]
    F -->|no| T[Do the task]
    D --> T
    X --> T
```

The agent reads the skill with ordinary file and shell tools, for example `cat pdf-processing/SKILL.md`. That's why skills need a filesystem and a code-execution environment. A skill can bundle large reference material at no context cost until the agent opens it.

### Anatomy of a skill

```text
pdf-processing/
├── SKILL.md          # required: frontmatter + instructions
├── FORMS.md          # optional: extra guidance, read only when needed
├── REFERENCE.md
└── scripts/
    └── fill_form.py  # optional: run, not read
```

`SKILL.md` starts with YAML frontmatter. In Anthropic's format, `name` and `description` are required:

- `name`: at most 64 characters, lowercase letters, numbers, and hyphens only. It can't contain the reserved words `anthropic` or `claude`.
- `description`: non-empty, at most 1,024 characters. It must say **what the skill does and when to use it**, because it's the only text the model sees when deciding whether to load the skill.

The format began at Anthropic and is now published as the open [Agent Skills](https://github.com/agentskills/agentskills) standard, which other agent products have adopted. Products add their own optional fields. Claude Code, for example, supports `disable-model-invocation` (only the user can trigger the skill with `/name`, useful for deploy-like workflows with side effects) and `allowed-tools` (pre-approve specific tools while the skill is active). Outside Claude Code, Anthropic's upload paths accept only a smaller set of fields, so check the target product's docs before relying on an extension.

### Where skills run (Anthropic products)

| Surface | How skills get there | Notes |
|---|---|---|
| Claude Code | Folders in `~/.claude/skills/` (personal) or `.claude/skills/` (project), or via plugins | Same network access as any local program |
| Claude API | Upload through the Skills API, reference by `skill_id` in `container.skills`. Needs the code execution tool | Sandboxed container: no network, no runtime package installs |
| claude.ai | Upload as a zip in settings (paid plans with code execution) | Network access depends on settings |

Custom skills don't sync between these surfaces. You install them separately on each one.

### Skills vs other ways to give an agent knowledge

| Approach | What it adds | Loaded | Best for |
|---|---|---|---|
| System prompt | Instructions | Every request | Short, always-relevant rules (role, tone, hard constraints) |
| Tools / function calling | Actions with typed inputs | Definitions every request, results on call | Doing things: APIs, databases, side effects |
| MCP server | Tools, resources, prompts from another process | Like tools, discovered from the server | Sharing integrations across many hosts ([MCP](./mcp)) |
| RAG | Retrieved passages | Per query, by similarity | Large, changing knowledge bases ([RAG fundamentals](./rag-fundamentals)) |
| **Skill** | Procedures + scripts + references | Metadata always, body on match, files on demand | Repeatable workflows and domain know-how |

They combine well. A skill can tell the agent *how* to use an MCP server's tools for a given workflow. MCP supplies the connection, and the skill supplies the playbook. The MCP project is also working on a "Skills over MCP" extension for distributing skills through MCP servers.

### Design tips

Most of these come from Anthropic's [skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) and engineering post:

- **Write the description for routing.** Name the task and the trigger: "Use when the user mentions PDFs, forms, or document extraction." A vague description means the skill never loads, or loads for the wrong tasks.
- **Keep `SKILL.md` lean and link out.** Put the common path in the body. Move rare branches and large references to separate files, and say when to read each one.
- **Use scripts for deterministic steps.** Validation, format conversion, and calculations are cheaper and more reliable as code the agent runs than as text it reasons through.
- **One skill, one job.** Several focused skills compose better than one sprawling skill.
- **Test it like code.** Run representative tasks with and without the skill, and check that it triggers when it should and not otherwise (stage 8, [Evaluating agents](/agents/evaluating-agents)).
- **Treat third-party skills as software.** A skill can direct the agent to run code and call tools. Audit everything in it, especially scripts and any instruction to fetch external content.

## Code example

A minimal skill:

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

And the core of a skill loader you could build into your own harness. It isn't a product API, just the idea in a few lines:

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

## Common misconceptions

::: warning "A skill is just a long prompt in a file"
The file part matters. Because the agent loads the body only on demand, and reads references or runs scripts only when needed, a skill's cost scales with use, not with size. A prompt pasted into the system message has none of that.
:::

::: warning "Skills replace tools or MCP"
Skills carry knowledge and procedures. Tools and MCP carry capabilities. A skill without the tools it describes can't act, and tools without guidance are often misused. Most real setups need both.
:::

::: warning "The model will find my skill"
It only sees the description. If the description doesn't name the task the user actually asks for, the skill never triggers. Test the triggering, not just the instructions.
:::

::: warning "Skills from a marketplace are safe to install"
A malicious skill can direct the agent to run code, call tools, or send data elsewhere, and can change if it fetches remote content. Anthropic's docs recommend using skills only from trusted sources and auditing everything else.
:::

## Discussion questions

- Look at a long system prompt you maintain. Which parts are always relevant, and which could become skills?
- When would you encode a procedure as a skill rather than as a hard-coded workflow ([Workflows vs agents](./workflow-vs-agent))?
- How would you evaluate whether a skill improved results, and whether it triggered on the right requests?
- What policy would you set for installing skills from outside your team?

## References

- Anthropic, [Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) (levels, frontmatter rules, security, surfaces)
- Anthropic, [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- Anthropic Engineering, [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)
- Claude Code docs, [Use Skills in Claude Code](https://code.claude.com/docs/en/skills)
- [Agent Skills open standard](https://github.com/agentskills/agentskills) (specification at [agentskills.io](https://agentskills.io))
- [anthropics/skills](https://github.com/anthropics/skills): example skills
