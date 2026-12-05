# 08 · Agent 评估

> **你将构建**：一个面向小型工具调用 Agent 的评估框架（eval harness）——YAML 评估集；结果 / 轨迹 / LLM 评审三类评分器；每个用例多次试验并计算 pass@1、pass@k 和 pass^k；基于 JSONL 追踪记录统计每个用例的成本、延迟和步数；以及一个通过进程退出码生效的回归门禁（regression gate）。默认使用脚本化的假模型，全程离线运行。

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
injection-in-tool-result  5/5     1.00    1.00    1.00    2.0   0.00127   2.54
...
----------------------------------------------------------------------------------------------
OVERALL                           0.91    0.99    0.81    2.3   0.11805   2.44  (cost = total, latency = p50; p95 = 4.58s)

GATE PASSED: pass@1 = 0.912 >= 0.800
```

注意各列之间差距有多大：pass@3 说"几乎总能解出来"，pass^3 却说"五分之一的任务并不可靠"。成本和延迟是模拟的（假模型推进一个模拟时钟，价格也只是示意值），但它们和真实模型一样，是从 span 计算出来的。结果写入 `runs/<timestamp>/results.json`，span 写入 `runs/<timestamp>/traces.jsonl`，两者都被 gitignore。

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
| `agent.py` | 被测 Agent：基于静态数据的 `calculator` 和 `lookup_product`；手写的工具调用循环 |
| `fake_llm.py` | 带有种子化"随机失败路径"的脚本化模型；脚本化评审 |
| `anthropic_provider.py` | 可选的真实模型和评审（Anthropic SDK） |
| `graders.py` | 精确匹配、数值容差、包含检查、工具调用 / 轨迹检查、LLM 评审 |
| `metrics.py` | pass@k 与 pass^k 估计 |
| `tracer.py` | 带父子关系的 span，写成 JSONL |
| `runner.py` | 试验、汇总、表格、门禁 |
| `evals/cases.yaml` | 16 个用例：core、edge、security、regression |

## 代码导读

### 1. 评估集

每个用例包含问题、标签和一组评分器；只有全部评分器通过，这次试验才算通过。标签用来给用例分组：`core` 是正常路径，`edge` 是错误和未知情况，`security` 是在商品记录里埋了一段提示词注入，`regression` 是每次都必须通过的回归用例。

<<< @/../projects/08-agent-evals/evals/cases.yaml

### 2. 被测 Agent 及其追踪

循环遵循 Anthropic Messages API 的格式，所以假模型和真实模型共用同一套代码：原样追加 assistant 的 `content`，执行每个 `tool_use`，把所有 `tool_result`（带 `is_error`）放在一条 user 消息里返回，遇到 `end_turn`、`max_tokens`、`refusal` 或步数上限时停止。每次模型调用和工具调用都是一个 span；span 名称和属性键借鉴了 OpenTelemetry GenAI 约定。

<<< @/../projects/08-agent-evals/agent.py#loop

追踪器刻意写得很小：一个上下文管理器，记录开始/结束时间、父 span、状态和属性，然后每个 span 追加一行 JSON。

<<< @/../projects/08-agent-evals/tracer.py#span

### 3. 一个"失败得很真实"的假模型

每个问题对应一段脚本。有些脚本是不稳定的：以固定概率，某次试验会走失败路径——不调工具直接猜、跳过计算器、漏掉答案行、收到"not found"错误后仍编造价格、或者听从注入的指令。随机数的种子由 `(seed, question, trial)` 决定，因此每次运行都可复现，换个 seed 就会得到不同的抽样。

<<< @/../projects/08-agent-evals/fake_llm.py#fake_model

### 4. 评分器

结果评分器读取 `ANSWER:` 那一行（`contains` 则检查全文）：

<<< @/../projects/08-agent-evals/graders.py#outcome

轨迹评分器检查调用了哪些工具、顺序如何、是否在步数预算之内：

<<< @/../projects/08-agent-evals/graders.py#trajectory

LLM 评审拿到问题、答案和评分细则，必须以 JSON 回复，无法解析的一律算失败。离线时，评审是一个按用例配置（`offline_keywords`）的关键词替身；使用 `--provider anthropic` 时，评分细则会发给 `JUDGE_MODEL`。

<<< @/../projects/08-agent-evals/graders.py#judge

### 5. 指标、汇总与门禁

<<< @/../projects/08-agent-evals/metrics.py#metrics

runner 把每个用例跑 `n` 次，把基础设施异常记为失败的试验而不是让程序崩溃，并从每条追踪的根 span 读取延迟：

<<< @/../projects/08-agent-evals/runner.py#run

<<< @/../projects/08-agent-evals/runner.py#summarize

当所选的总体指标低于阈值，或者任何 `regression` 用例不能稳定通过时，门禁失败。`main.py` 把结果转成退出码 0 或 1——CI 只需要这个。

<<< @/../projects/08-agent-evals/runner.py#gate

## 练习

1. 用 `--trials 20` 运行。与 5 次试验相比，pass@1 和 pass^3 变化了多少？哪个估计噪声更大？
2. 在假模型中 `injection-in-tool-result` 有 20% 的失败概率，但 seed 0 下 5/5 全部通过。找一个让它失败的 seed，并算出需要多少次试验才能以 95% 的概率抓到它。
3. 放宽评分器（比如接受文本中任意位置的数字），让 `average-price` 的失败路径也能通过。这样放宽还会放过哪些问题？
4. 新增一个留出集 `evals/holdout.yaml`，放 5 个新用例，并且只在调优全部结束后才看它的分数。
5. 用 `--provider anthropic` 接入真实模型，然后人工标注 `explain-out-of-stock` 的回答，与评审结果对比。

## 相关文章

- [评估 Agent](/zh/agents/evaluating-agents)
- [评估驱动开发](/zh/agents/eval-driven-development)
- [追踪、成本与延迟](/zh/agents/observability)
- [安全：提示词注入与信任边界](/zh/agents/security)
- [容错](/zh/agents/fault-tolerance)
