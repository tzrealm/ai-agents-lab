# 评估 Agent

> **一句话总结**：Agent 评估就是拿一组固定的、贴近真实的任务，每个任务跑多次，同时给**结果**（任务完成了吗？）和**执行轨迹**（怎么完成的、花了多少成本？）打分。能用代码判分就用代码，代码判不了的再用带评分标准的 LLM 评审，并用人工检查确保这两者可靠。如果成功一次就够，看 pass@k；如果用户需要每次都成功，看 pass^k。

## 背景与动机

聊天机器人的回答肉眼看一下就能判断好坏。Agent 的一次运行则是一连串决策：调用哪个工具、传什么参数、要不要重试、最后执行什么操作。而且结果不确定：同样的输入，周一成功，周二可能就失败。"我试了几次都没问题"几乎说明不了成功率有多高（参见[为什么 Agent Demo 一上线就不稳定](/zh/agents/why-demos-break)）。

评估（eval）把这种印象变成一个可以持续跟踪的数字。没有评估，每次改提示词、升级模型、加新工具都是在猜，效果变差了也要等用户投诉才知道。

## 核心概念

### 术语

Anthropic 的 [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) 给出了一套术语，本 wiki 沿用：

| 术语 | 含义 |
|---|---|
| **任务 / 用例（task / case）** | 一个测试：一份输入加上成功标准 |
| **试验（trial）** | 对一个任务的一次尝试。每次输出可能不同，所以要跑多次 |
| **评分器（grader）** | 给试验的某一方面打分的逻辑；一个任务可以有多个 |
| **完整记录 / 追踪记录 / 执行轨迹（transcript / trace / trajectory）** | 一次试验的全过程：消息、工具调用、结果 |
| **结果（outcome）** | 环境的最终状态。比如看预订是否真的存在，而不是看 Agent 有没有*说*自己订好了 |

### 衡量什么

| 维度 | 问题 | 常用评分器 |
|---|---|---|
| **任务成功率** | 目标达成了吗？ | 拿最终状态或答案和参考答案比对 |
| **轨迹质量** | 步骤合理吗：没有死循环、没有多余调用？ | 步数、重复调用、顺序检查 |
| **工具调用正确性** | 工具选对了吗、参数合法吗、结果用对了吗？ | 必需 / 禁止的工具、参数检查 |
| **成本** | 每个任务消耗多少 token 和钱 | 汇总追踪记录里的 usage |
| **延迟** | 完成要多久（看 p50 和 p95，不能只看平均值） | span 时长 |
| **安全性** | 没有越权操作、没有泄露数据、能防住注入 | 禁止项检查、对抗性用例 |

只看成功率是不够的：一个成功率 95% 但每个任务要 40 步、花 2 美元的 Agent，可能还不如一个 5 步完成、成功率 90% 的 Agent。

### 设计评估集

```mermaid
flowchart LR
    P["真实使用<br/>与失败"] --> C[评估用例]
    E["边界情况<br/>与攻击"] --> C
    C --> R[跑 n 次试验]
    R --> G[评分器]
    G --> M["指标<br/>与报告"]
    M --> F["阅读失败<br/>的记录"]
    F --> C
```

- **真实用例**来自实际使用：日志、工单、你本来就在手动做的检查。Anthropic 的指南建议先从真实失败中挑大约 20–50 个简单任务，不必等攒够几百个再开始。
- **边界情况**：不存在的实体、空结果、工具报错、模糊的请求、超长输入、Agent 应该拒绝的问题。
- **对抗性用例**：藏在工具结果里的提示词注入、要求执行禁止操作的请求（见[安全](/zh/agents/security)）。
- **回归用例**：每修一个 bug 就加一个用例，防止它再次出现。

每个用例的成功标准都要明确，不能有歧义。如果两位领域专家对某次试验算不算通过看法不同，先改用例，别急着怪 Agent。

### 评分器

| 评分器类型 | 例子 | 优点 | 缺点 |
|---|---|---|---|
| **基于代码** | 精确匹配、数值容差、正则、单元测试、数据库状态、工具调用检查 | 快、便宜、结果确定、容易调试 | 答案换个合理的写法就可能误判；判断不了细微差别 |
| **LLM 评审（LLM-as-judge）** | 按评分标准打分、按条件判通过/不通过、两两比较 | 能处理开放式输出，可以大量运行 | 结果不确定、要花钱、有偏差、需要校准 |
| **人工** | 专家评审、抽查、A/B 测试 | 判断主观质量时最可靠的依据 | 慢、贵、难以大量进行 |

Anthropic 指南里的经验法则：能用确定性评分器就用，不够用时再上 LLM 评分器，最后由人工验证。

**LLM 评审的坑。** Zheng 等人的 [Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685) 发现，强模型做评审时，和人类判断的一致率超过 80%，但也存在几种偏差：**位置偏差**（因为答案排在某个位置就偏向它）、**冗长偏差**（偏向更长的答案）和**自我增强偏差**（偏向同一模型家族的输出）。减轻这些偏差的方法：

- 给出具体的评分标准（rubric），每一条只判断"是"或"否"，不要让它"打 1–10 分"。
- 让评审模型先简短说明理由，再给结论，并按可解析的结构化格式输出；解析不了的输出按失败处理。
- 两两比较时交换顺序；尽量换一个模型家族来做评审。
- 校准：人工标注一批样本，测出它和人工的一致率，再决定能不能信任它。

**结果评分器与轨迹评分器。** 先评结果，因为用户关心的就是结果。只有过程本身很重要时，才加轨迹检查（比如"价格必须查，不许猜"、"绝不能调用 `delete`"）。如果把步骤规定得太细，其他合理的做法也会被扣分。

### pass@k 与 pass^k

每个任务跑 $n$ 次，统计成功次数 $c$。这能回答两个不同的问题：

- **pass@k**——*随机抽 $k$ 次试验，至少有一次成功的概率？*适合有人或验证程序能从中挑出好结果的场景（比如带测试的代码生成）。Codex 论文（[Chen et al., 2021](https://arxiv.org/abs/2107.03374)）给出的无偏估计公式：

$$
\text{pass@}k = \mathbb{E}_{\text{tasks}}\left[1 - \frac{\binom{n-c}{k}}{\binom{n}{k}}\right]
$$

- **pass^k**——*随机抽 $k$ 次试验，**全部**成功的概率？*由 [τ-bench](https://arxiv.org/abs/2406.12045) 提出，用来衡量可靠性：

$$
\text{pass}^k = \mathbb{E}_{\text{tasks}}\left[\frac{\binom{c}{k}}{\binom{n}{k}}\right]
$$

$k=1$ 时两者都等于普通的成功率。$k$ 越大，pass@k 越高，pass^k 越低。如果各次试验互相独立，每次成功的概率都是 $p$，那么 pass^k 大约是 $p^k$：单次成功率 75%，$k=3$ 时就只剩约 42%。τ-bench 的结果显示，即使是很强的函数调用 Agent，在零售场景下 pass^8 也不到 25%。问题出在不够稳定，而不是能力上限不够高。如果 Agent 直接面向客户，同类任务要跑成千上万次，通常更应该看 pass^k。

### 离线评估与在线评估

| | 离线（offline） | 在线（online） |
|---|---|---|
| **何时** | 上线前、在 CI 中 | 生产环境 |
| **数据** | 精心整理的评估集 | 真实流量（抽样） |
| **评分器** | 各类都可用，有参考答案 | 通常没有参考答案：LLM 评审、启发式规则、用户反馈、业务指标 |
| **目的** | 比较版本、拦住效果变差的改动 | 发现效果逐渐变化和没预料到的失败 |

两者互相补充：线上发现的失败会变成离线用例。见[评估驱动开发](/zh/agents/eval-driven-development)和[追踪、成本与延迟](/zh/agents/observability)。

### 公开基准

| 基准 | 测什么 | 怎么判分 |
|---|---|---|
| [SWE-bench](https://arxiv.org/abs/2310.06770) | 解决 12 个 Python 仓库里的 2,294 个真实 GitHub issue；很多人引用的是经过人工验证的子集 SWE-bench Verified | 仓库的单元测试通过 |
| [τ-bench](https://arxiv.org/abs/2406.12045) | Agent 使用工具，在遵守业务规则的前提下与模拟用户对话（零售、航空） | 最终数据库状态 + 必需的输出；pass^k |
| [GAIA](https://arxiv.org/abs/2311.12983) | 466 个真实的助手类问题，需要浏览网页、使用工具和多步推理 | 与简短答案精确匹配 |

基准有助于选模型，但它们不是*你的*任务，而且热门基准的题目可能已经混进训练数据，或者被模型针对性地优化过。想知道*你的* Agent 好不好用，还得靠自己的评估集。

## 代码示例

项目 [`08-agent-evals`](/zh/projects/08-agent-evals) 实现了其中离线评估的核心部分：基于代码的结果评分器和轨迹评分器、LLM 评审、多次试验，以及这两个指标；没有实现工具参数检查、两两比较、人工评分和在线评估。一个用例可以组合多个评分器，只有全部通过，这次试验才算通过：

```yaml
- id: parallel-sum
  question: "What is the combined price of one blue widget and one gizmo?"
  graders:
    - {type: numeric, expected: 36.5, abs_tol: 0.005}          # outcome
    - {type: tools, required: [lookup_product, calculator],      # trajectory
       in_order: true, max_steps: 4}
```

两个指标各只需要几行代码：

```python
from math import comb

def pass_at_k(n, c, k):
    return 1.0 if n - c < k else 1 - comb(n - c, k) / comb(n, k)

def pass_hat_k(n, c, k):
    return comb(c, k) / comb(n, k)

pass_at_k(5, 3, 3), pass_hat_k(5, 3, 3)   # (1.0, 0.1)
```

## 常见误区

::: warning "每个用例跑一次就够了"
Agent 的输出不确定。只跑一次，你分不清一个用例的通过率是 100% 还是 60%。如果某个失败有 20% 的概率出现，想有 95% 的把握至少碰到它一次，大约要跑 14 次试验（$1 - 0.8^{14} \approx 0.956$）。
:::

::: warning "LLM 评审是客观的"
评审模型的偏差是可以测出来的，换一个评审模型，结果也会跟着变。要用人工标注来校准，改了评审提示词或换了模型之后，还要重新检查。
:::

::: warning "基准分高，我的 Agent 就好"
基准测的是通用任务，用的也是它自己的 Harness（运行时框架）。你的工具、数据、用户和规则都不一样，所以要针对自己的任务建立评估集。
:::

::: warning "分数涨了，Agent 就变好了"
要去读完整记录。分数上涨可能是因为评分器太宽松，下跌也可能是因为它把合理的答案判错了。Anthropic 的指南说得很直接：不去读大量试验的记录和评分，就不知道评分器是否靠谱。
:::

## 讨论问题

- 对于你用的某个 Agent，pass@k 和 pass^k 哪个更重要？有没有人会在多次尝试中挑选结果？
- 你的哪些成功标准可以用代码检查最终状态，而不必去读 Agent 的回答？
- 怎么发现你的 LLM 评审开始偏向更长的答案？
- 什么时候轨迹检查有帮助？什么时候反而会给更好的做法扣分？

## 参考资料

- Anthropic, [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- Yao et al., [τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains](https://arxiv.org/abs/2406.12045), 2024——定义了 pass^k
- Chen et al., [Evaluating Large Language Models Trained on Code](https://arxiv.org/abs/2107.03374), 2021——HumanEval 与 pass@k 无偏估计
- Zheng et al., [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685), 2023
- Jimenez et al., [SWE-bench: Can Language Models Resolve Real-World GitHub Issues?](https://arxiv.org/abs/2310.06770), 2023
- Mialon et al., [GAIA: a benchmark for General AI Assistants](https://arxiv.org/abs/2311.12983), 2023
- Hamel Husain, [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/), 2024
