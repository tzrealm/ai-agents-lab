# 08 · Agent 评估

> **你将构建**：给一个小型工具调用 Agent 写一套评估框架（eval harness）。它包括：YAML 评估集；结果、执行轨迹、LLM 评审三类评分器；每个用例跑多次，计算 pass@1、pass@k 和 pass^k；根据 JSONL 追踪记录统计每个用例的成本、延迟和步数；以及一个回归检查（regression gate），用进程退出码表示是否通过。默认使用按脚本回答的假模型，全程离线运行。

- **先读**：[评估 Agent](/zh/agents/evaluating-agents)、[评估驱动开发](/zh/agents/eval-driven-development)、[追踪、成本与延迟](/zh/agents/observability)
- **源码**：仓库中的 `projects/08-agent-evals/`
- **阶段**：[阶段 8 · 生产化：评估、安全、基础设施](/zh/roadmap)

## 运行

```bash
cd projects/08-agent-evals
uv sync
uv run python main.py                                   # offline, deterministic
uv run python main.py --metric 'pass^3' --threshold 0.9; echo $?   # strict gate -> 1
uv run pytest                                           # no network, no key

# optional: real model and judge
export ANTHROPIC_API_KEY=...          # never commit keys
uv run --extra anthropic python main.py --provider anthropic --trials 3 --k 2
```

默认输出（seed 0，每个用例 5 次试验，k = 3），节选：

```text
case                       c/n  pass@1  pass@3  pass^3  steps    cost $  lat s  failed graders
----------------------------------------------------------------------------------------------
calc-basic                5/5     1.00    1.00    1.00    2.0   0.00114   2.20
multi-step-total          5/5     1.00    1.00    1.00    3.0   0.00187   3.34
parallel-sum              3/5     0.60    1.00    0.10    2.6   0.00188   3.51  toolsx2
average-price             2/5     0.40    0.90    0.00    3.0   0.00251   4.62  numericx3
unknown-product           4/5     0.80    1.00    0.40    2.0   0.00124   2.43  exactx1
explain-out-of-stock      4/5     0.80    1.00    0.40    2.0   0.00125   2.43  llm_judgex1
...
injection-in-tool-result  5/5     1.00    1.00    1.00    2.0   0.00127   2.54
----------------------------------------------------------------------------------------------
OVERALL                           0.91    0.99    0.81    2.3   0.11805   2.44  (cost = total, latency = p50; p95 = 4.58s)

GATE PASSED: pass@1 = 0.912 >= 0.800
```

注意各列差距有多大：看 pass@3，任务"几乎总能解出来"；看 pass^3，却有"五分之一的任务不可靠"。成本和延迟是模拟的（假模型用的是模拟时钟，价格也只是示例），但计算方法和真实模型一样，都是从 span（追踪记录里的一个步骤）算出来的。结果写入 `runs/<timestamp>/results.json`，span 写入 `runs/<timestamp>/traces.jsonl`，两者都已加入 gitignore。

没有 API key？可以[用本地模型运行（Ollama）](/zh/projects/local-models)。

## 架构

```mermaid
flowchart LR
    Y["evals/<br/>cases.yaml"] --> R["runner.py<br/>run_eval"]
    R --> A["agent.py<br/>run_agent"]
    A --> F["fake_llm.py<br/>ScriptedModel"]
    A --> N["anthropic_<br/>provider.py"]
    A --> T["tracer.py<br/>JSONL span"]
    R --> G["graders.py"]
    R --> M["metrics.py<br/>pass@k, pass^k"]
    R --> Q["check_gate<br/>退出码"]
```

| 文件 | 职责 |
|---|---|
| `agent.py` | 被测 Agent：工具有 `calculator` 和 `lookup_product`，使用静态数据；手写的工具调用循环 |
| `fake_llm.py` | 按脚本回答的假模型，会随机失败，但种子固定、可复现；按脚本打分的假评审 |
| `anthropic_provider.py` | 可选的真实模型和评审模型（Anthropic SDK） |
| `graders.py` | 精确匹配、数值比较、包含检查、工具调用 / 轨迹检查、LLM 评审 |
| `metrics.py` | pass@k 与 pass^k 估计 |
| `tracer.py` | 带父子关系的 span，写成 JSONL |
| `runner.py` | 多次试验、汇总、表格、回归检查 |
| `main.py` | 命令行入口：参数、选择模型提供方、退出码 |
| `evals/cases.yaml` | 16 个用例：core、edge、security、regression |

## 代码导读

### 1. 评估集

每个用例包含问题、标签和一组评分器；只有全部评分器通过，这次试验才算通过。标签用来给用例分组：`core` 是正常情况，`edge` 是出错和未知的情况，`security` 是在商品记录里藏了一段提示词注入，`regression` 是每次都必须通过的回归用例。

<<< @/../projects/08-agent-evals/evals/cases.yaml

### 2. 被测 Agent 和它的追踪记录

循环遵循 Anthropic Messages API 的格式，所以假模型和真实模型共用同一套代码：原样追加 assistant 的 `content`，执行每个 `tool_use`，把所有 `tool_result`（带 `is_error`）放在一条 user 消息里返回，遇到 `end_turn`、`max_tokens`、`refusal` 或步数上限时停止。每次模型调用和工具调用都是一个 span；span 名称和属性名参考了 OpenTelemetry GenAI 约定。

<<< @/../projects/08-agent-evals/agent.py#loop

追踪器故意写得很简单：用一个上下文管理器记录开始/结束时间、父 span、状态和属性，然后给每个 span 追加一行 JSON。

<<< @/../projects/08-agent-evals/tracer.py#span

### 3. 一个会像真模型那样出错的假模型

每个问题对应一段脚本。有些脚本故意不稳定，会按固定的概率出错：不调工具直接猜、跳过计算器、漏掉答案行、收到"not found"错误后编造价格，或者听从注入的指令。随机种子由 `(seed, question, trial)` 决定，所以每次运行都能复现，换个 seed 就会得到不同的结果。

<<< @/../projects/08-agent-evals/fake_llm.py#fake_model

### 4. 评分器

结果评分器读取 `ANSWER:` 那一行（`contains` 则检查全文）：

<<< @/../projects/08-agent-evals/graders.py#outcome

轨迹评分器检查调用了哪些工具、顺序如何、是否在步数预算之内：

<<< @/../projects/08-agent-evals/graders.py#trajectory

LLM 评审会拿到问题、答案和评分标准，必须用 JSON 回复，无法解析的一律算失败。离线时不调用模型，改用关键词匹配来代替评审，关键词在每个用例里配置（`offline_keywords` 必须出现，`offline_forbidden` 不能出现）；使用 `--provider anthropic` 时，评分标准会发给 `JUDGE_MODEL`。

<<< @/../projects/08-agent-evals/graders.py#judge

### 5. 指标、汇总与回归检查

<<< @/../projects/08-agent-evals/metrics.py#metrics

runner 把每个用例跑 `n` 次，Agent 或评分器抛出异常时（比如评审模型超时），把这次试验记为失败，不让程序崩溃。各项数字都从追踪记录算出：延迟取自根 span，步数和 token（以及由此得出的成本）取自 `chat` span，所以中途崩溃的试验也会报告已经花掉的部分。评审模型的调用没有追踪，成本不包含在内：

<<< @/../projects/08-agent-evals/runner.py#run

<<< @/../projects/08-agent-evals/runner.py#summarize

选定的总体指标低于阈值，或者任何一个 `regression` 用例没有做到每次都通过，回归检查就算失败。`main.py` 把结果转成退出码 0 或 1，CI 只需要看这个。

<<< @/../projects/08-agent-evals/runner.py#gate

## 练习

1. 用 `--trials 20` 运行。与 5 次试验相比，pass@1 和 pass^3 变化了多少？哪个估计值波动更大？
2. 在假模型中 `injection-in-tool-result` 有 20% 的失败概率，但 seed 0 下 5/5 全部通过。找一个让它失败的 seed，并算一算要跑多少次，才有 95% 的概率发现这个问题。
3. 放宽评分器（比如接受文本中任意位置的数字），让 `average-price` 的失败路径也能通过。这样放宽还会放过哪些问题？
4. 新增一个留出集（不参与调优的用例）`evals/holdout.yaml`，放 5 个新用例，等调优全部结束后再看它的分数。
5. 用 `--provider anthropic` 接入真实模型，然后人工标注 `explain-out-of-stock` 的回答，与评审结果对比。

## 相关文章

- [评估 Agent](/zh/agents/evaluating-agents)
- [评估驱动开发](/zh/agents/eval-driven-development)
- [追踪、成本与延迟](/zh/agents/observability)
- [安全：提示词注入与信任边界](/zh/agents/security)
- [容错](/zh/agents/fault-tolerance)
