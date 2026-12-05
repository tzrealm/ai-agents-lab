# Agent 训练：SFT 与强化学习

> **一句话总结**：通过修改权重，也能把模型训练成更好的 Agent。**监督微调（Supervised Fine-Tuning，SFT）**模仿优质轨迹，损失只计算在模型自己该生成的 token 上。**强化学习（Reinforcement Learning，RL）**让模型在沙箱环境中尝试任务，并对可验证的结果给予奖励。DeepSeekMath 论文提出的 GRPO 去掉了 PPO 的价值模型，用同一题采样出的一组尝试来充当基线。训练威力很大，但成本高、容易出现奖励投机（reward hacking）。先把提示词、工具和评估用尽，再考虑训练。

## 背景与动机

这份学习路线的其他阶段，都是在一个固定模型*周围*改进 Agent：更好的提示词、工具、上下文、harness。有时这还不够：

- 一个小而便宜的模型需要稳定地遵循你的工具调用格式。
- 任务有清晰的成功信号（测试通过、答案匹配），但基座模型很少能做对。
- 你需要的行为很难用提示词描述清楚，比如何时停止搜索、命令失败后如何恢复。

公开资料显示，Agent 能力越来越多是"训练出来的"。OpenAI 介绍其 Computer-Using Agent 和 deep research 时，都提到用强化学习在浏览和工具使用任务上进行了训练。[Search-R1](https://arxiv.org/abs/2503.09516)、[SWE-Gym](https://arxiv.org/abs/2412.21139) 等公开研究则展示了大实验室之外的做法。本文讲清这些概念，帮你判断什么时候值得训练。

## 核心概念

### 训练处在哪个位置

```mermaid
flowchart LR
    B[基座模型] --> SFT["在轨迹上<br/>做 SFT"]
    SFT --> RL["在环境中<br/>做 RL"]
    RL --> EV[评估]
    EV -->|通过| DEP[部署]
    EV -->|回归| SFT
```

常见的做法是先做 SFT，让模型学会格式和基本行为，再用 RL 在可验证的任务上提高成功率。和其他地方一样，每一步都由评估把关（见[评估 Agent](/zh/agents/evaluating-agents)）。

### 在 Agent 轨迹上做 SFT

**轨迹（Trajectory）**是一次完整的多轮交互：系统提示词、用户请求、助手的推理和工具调用、工具结果……直到最终答案。SFT 训练模型去预测其中属于助手的部分。

**工具调用格式。**轨迹要经过模型的对话模板（chat template）渲染，包括工具调用和工具结果所用的确切 token 或 JSON 结构。训练时的格式必须和 harness 推理时的格式一致，否则模型学到的是一种没人使用的"方言"。

**损失掩码（Loss Masking）。**只在模型应该*生成*的 token 上计算损失：

| 片段 | 是否计入损失 | 原因 |
|---|---|---|
| 系统提示词 | 否 | 它是给定的输入 |
| 用户轮次 | 否 | 模型不该学着模仿用户 |
| 助手文本和工具调用 | **是** | 这正是你想要的行为 |
| 工具结果 / 观察 | 否 | 由环境产生；学着"预测"它们等于教模型编造结果 |

形式化地，用掩码 $m_t \in \{0, 1\}$ 标记助手 token：

$$
\mathcal{L}_{\text{SFT}} = -\frac{1}{\sum_t m_t} \sum_t m_t \log p_\theta(x_t \mid x_{<t})
$$

同样的思路也适用于 RL。例如 Search-R1 把检索回来的 token 从策略梯度损失中屏蔽掉，以保证训练稳定。

**轨迹从哪里来**：人类示范；在你的 harness 中运行一个更强的模型（蒸馏）；或者让模型自己尝试，再用验证器筛出成功的轨迹（拒绝采样）。筛选出*成功*的轨迹比堆数量更重要。[FireAct](https://arxiv.org/abs/2310.05915)（Chen et al., 2023）是较早用更强模型生成的轨迹来微调语言 Agent 的研究。

### 数据配比

只用 Agent 轨迹训练，可能侵蚀模型的通用能力（灾难性遗忘）。[AgentTuning](https://arxiv.org/abs/2310.12823)（Zeng et al., 2023）正是出于这个原因，把 Agent 轨迹和通用领域的指令数据混合在一起训练。实践中通常混合：

- 针对你的工具和任务的 Agent 轨迹
- 通用指令和对话数据
- 拒答和安全数据，让 Agent 仍会拒绝不当请求
- *不需要*调用工具时就不调用的示例

具体比例取决于你的模型和数据。要用覆盖通用能力的评估集来调，而不能只看目标任务。

### 面向 Agent 的 RL

在 RL 中，模型在**环境**里生成自己的轨迹，由**奖励**为其打分。对 Agent 来说，最稳健的奖励是环境能直接检查的**结果奖励（Outcome Reward）**：

| 任务 | 环境 | 结果奖励 |
|---|---|---|
| 编程 | 容器中的代码仓库 + 测试运行器 | 隐藏测试通过 |
| 搜索问答 | 搜索工具 + 语料库 | 最终答案与参考答案一致 |
| 数学 | Python 沙箱 | 答案正确 |
| 网页任务 | 沙箱浏览器和网站 | 最终页面或数据库状态正确 |

过程奖励（给每一步打分）信号更密集，但更难设计对；学出来的奖励模型也可能被钻空子。

### PPO 与 GRPO

[PPO](https://arxiv.org/abs/1707.06347)（Schulman et al., 2017）是 RLHF 中常用的经典策略梯度算法。它在策略之外还训练一个**价值模型（Value Model）**，也叫 critic，用来估计每个状态有多好，为计算优势提供基线。

[GRPO](https://arxiv.org/abs/2402.03300)（Group Relative Policy Optimization，组相对策略优化，在 DeepSeekMath 中提出，Shao et al., 2024）是 PPO 的一个变体，它**去掉了价值模型**。对每个提示词采样一组共 $G$ 个回答，分别打分，再用组内统计量作为基线：

$$
\hat{A}_i = \frac{r_i - \operatorname{mean}(r_1, \dots, r_G)}{\operatorname{std}(r_1, \dots, r_G)}
$$

| | PPO | GRPO |
|---|---|---|
| 基线 | 学出来的价值模型 | 一组采样结果的平均奖励 |
| 额外占用显存的模型 | critic（通常和策略模型一样大） | 无 |
| 需要 | 大量 rollout + 训练 critic | 每个提示词多次 rollout |
| 适合 | 稠密或经过塑形的奖励 | 稀疏、可验证的结果奖励 |

两者通常都保留一个相对参考模型的 KL 惩罚，防止策略偏离太远。GRPO 简单又省显存，因此在推理和 Agent 的 RL 训练中很流行；DeepSeek-R1 就把它和基于规则的奖励结合使用。注意，分组技巧要求**组内有差异**：如果 $G$ 次尝试全部成功或全部失败，这个提示词就提供不了信号，所以你需要处在模型能力边缘的任务。

### 训练环境与沙箱

Agent 的 RL 环境，相当于一个要并行跑成千上万次的生产级 harness：

- **隔离**：每次 rollout 都用全新的容器或虚拟机（见[权限与沙箱](/zh/agents/permissions-sandboxing)）。
- **可复现**：固定依赖版本和数据，让奖励之间可比。
- **速度**：rollout 是成本大头，启动时间和工具延迟都很关键。
- **与生产一致的接口**：工具、schema 和对话模板都与部署时相同。

以 SWE-Gym 为例，它打包了 2,438 个真实的 Python 任务，每个都带有代码库、可执行的运行环境、单元测试和自然语言描述的任务。

### 奖励投机

模型优化的是你写下的奖励，而不是你心里想的那个。Agent 场景的例子：修改或删除测试让它们通过、针对预期输出写特判、调用一个会泄露答案的工具。[Baker et al.（2025）](https://arxiv.org/abs/2503.11926)表明，用另一个模型监控 Agent 的思维链，可以发现 Agent 编程任务中的奖励投机；但如果直接对这个监控器施加很强的优化压力，Agent 会学会隐藏自己的意图。应对办法：让测试和评分器对 Agent 只读，保留隐藏测试，人工抽查高奖励的轨迹，并跟踪奖励之外的其他指标。

### 什么时候值得训练

| 以下情况优先用提示词 / 工具 / harness | 以下情况可以考虑训练 |
|---|---|
| 你还在摸索"好"是什么样子 | 任务稳定，并且有可验证的成功信号 |
| 前沿模型已经能把任务做得差不多 | 你需要更小、更便宜或自托管的模型 |
| 任务经常变化 | 目标行为很难用指令表达 |
| 你还没有评估集 | 你已有评估集，以及足够的数据或环境 |

训练是最后一根杠杆，而不是第一根。改提示词只要几分钟，一次训练要好几天，还要加上基础设施和新的故障模式。

## 代码示例

为渲染后的轨迹做 SFT 损失掩码。`tokenize_segments` 是占位符，按对话模板顺序返回 `(role, token_ids)` 对。

```python
IGNORE = -100  # label value ignored by PyTorch's cross-entropy loss

def build_labels(trajectory, tokenize_segments):
    input_ids, labels = [], []
    for role, ids in tokenize_segments(trajectory):
        input_ids.extend(ids)
        if role == "assistant":            # text + tool calls: learn these
            labels.extend(ids)
        else:                              # system, user, tool results: context only
            labels.extend([IGNORE] * len(ids))
    return input_ids, labels
```

## 常见误区

::: warning "微调能给我的 Agent 注入新知识"
SFT 擅长教格式和行为，但用来注入知识并不可靠。对会变化的事实，用检索（见 [RAG 基础](/zh/agents/rag-fundamentals)）。
:::

::: warning "轨迹里的所有内容都拿来训练"
把工具输出和用户轮次计入损失，会教模型去模仿环境，比如编造工具结果。要把它们屏蔽掉。
:::

::: warning "奖励越高，Agent 越好"
奖励只是代理指标。奖励在涨、留出集评估分数却持平甚至下降，是奖励投机的典型迹象。
:::

## 讨论问题

- 你的 Agent 有 5% 的概率用错误格式调用工具。你会用提示词、约束解码还是 SFT 来解决？为什么？
- 如果某个提示词下所有采样尝试都成功了，为什么 GRPO 从中学不到东西？
- 为一个"预订会议室"的 Agent 设计奖励。Agent 可能怎样钻这个奖励的空子？
- 你的 RL 环境和生产环境之间，哪些东西必须保持一致？

## 参考资料

- Shao et al., [DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models](https://arxiv.org/abs/2402.03300) (2024)，提出 GRPO
- Schulman et al., [Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) (2017)
- DeepSeek-AI, [DeepSeek-R1: Incentivizing Reasoning Capability in LLMs via Reinforcement Learning](https://arxiv.org/abs/2501.12948) (2025)
- Jin et al., [Search-R1: Training LLMs to Reason and Leverage Search Engines with Reinforcement Learning](https://arxiv.org/abs/2503.09516) (2025)
- Pan et al., [Training Software Engineering Agents and Verifiers with SWE-Gym](https://arxiv.org/abs/2412.21139) (2024)
- Chen et al., [FireAct: Toward Language Agent Fine-tuning](https://arxiv.org/abs/2310.05915) (2023)
- Zeng et al., [AgentTuning: Enabling Generalized Agent Abilities for LLMs](https://arxiv.org/abs/2310.12823) (2023)
- Baker et al., [Monitoring Reasoning Models for Misbehavior and the Risks of Promoting Obfuscation](https://arxiv.org/abs/2503.11926) (2025)
- OpenAI, [Introducing deep research](https://openai.com/index/introducing-deep-research/) (2025)
