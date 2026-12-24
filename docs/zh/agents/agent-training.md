# Agent 训练：SFT 与强化学习

> **一句话总结**：通过修改权重，也能把模型训练成更好的 Agent。**监督微调**（Supervised Fine-Tuning，SFT）让模型模仿好的执行轨迹，只对模型自己该生成的 token 计算损失。**强化学习**（Reinforcement Learning，RL）让模型在沙箱环境里尝试任务，结果能验证为正确就给奖励。DeepSeekMath 论文提出的 GRPO 去掉了 PPO 的价值模型，改为对同一道题多次采样，用这一组结果自己当基线。训练效果很强，但成本高，还容易出现奖励作弊（Reward Hacking）。先把提示词、工具和评估能做的都做了，再考虑训练。

## 背景与动机

这份学习路线的其他阶段都不动模型，只改进它*周围*的东西：提示词、工具、上下文、Harness。有时这还不够：

- 一个小而便宜的模型需要稳定地遵循你的工具调用格式。
- 任务有清晰的成功信号（测试通过、答案匹配），但基座模型很少能做对。
- 你需要的行为很难用提示词描述清楚，比如何时停止搜索、命令失败后如何恢复。

公开资料显示，越来越多的 Agent 能力是直接训练进模型的。OpenAI 介绍 Computer-Using Agent 和 deep research 时，都提到用强化学习在浏览和工具使用任务上训练过。[Search-R1](https://arxiv.org/abs/2503.09516)、[SWE-Gym](https://arxiv.org/abs/2412.21139) 等公开研究则展示了大实验室之外的团队可以怎么做。本文讲清这些概念，帮你判断什么时候值得训练。

## 核心概念

### 训练放在哪一步

```mermaid
flowchart LR
    B[基座模型] --> SFT["在轨迹上<br/>做 SFT"]
    SFT --> RL["在环境中<br/>做 RL"]
    RL --> EV[评估]
    EV -->|通过| DEP[部署]
    EV -->|变差| SFT
```

常见的做法是先做 SFT，让模型学会格式和基本行为，再用 RL 在可验证的任务上提高成功率。和其他阶段一样，每一步都要用评估把关（见[评估 Agent](/zh/agents/evaluating-agents)）。

### 在 Agent 轨迹上做 SFT

**执行轨迹**（Trajectory）是一次完整的多轮交互：系统提示词、用户请求、助手的推理和工具调用、工具结果……直到最终答案。SFT 训练模型预测其中由助手产生的部分。

**工具调用格式**。轨迹要先套用模型的对话模板（chat template），转换成模型实际读到的内容，包括工具调用和工具结果用的 token 或 JSON 结构。训练时的格式必须和 Harness 推理时用的格式完全一致，否则模型学会的格式实际根本用不上。

**损失掩码（Loss Masking）**：只对模型应该*生成*的 token 计算损失，其他部分遮住不算。

| 片段 | 是否计入损失 | 原因 |
|---|---|---|
| 系统提示词 | 否 | 它是给定的输入 |
| 用户轮次 | 否 | 模型不该学着模仿用户 |
| 助手文本和工具调用 | **是** | 这正是你想要的行为 |
| 工具结果 / 观察 | 否 | 由环境产生；让模型学着"预测"它们，等于教它编造结果 |

写成公式，用掩码 $m_t \in \{0, 1\}$ 标记助手 token：

$$
\mathcal{L}_{\text{SFT}} = -\frac{1}{\sum_t m_t} \sum_t m_t \log p_\theta(x_t \mid x_{<t})
$$

同样的思路也适用于 RL。例如 Search-R1 计算策略梯度损失时，会跳过检索回来的 token，让训练更稳定。

**轨迹从哪里来**：人工示范；在你的 Harness 里运行一个更强的模型（蒸馏）；或者让模型自己尝试，再用验证器筛出成功的轨迹（拒绝采样）。确保轨迹都是*成功*的，比数量多更重要。[FireAct](https://arxiv.org/abs/2310.05915)（Chen et al., 2023）较早研究了这种做法：用更强模型生成的轨迹来微调语言 Agent。

### 数据配比

只用 Agent 轨迹训练，模型的通用能力可能会变差（灾难性遗忘）。正因为这样，[AgentTuning](https://arxiv.org/abs/2310.12823)（Zeng et al., 2023）把 Agent 轨迹和通用领域的指令数据混在一起训练。实践中通常混合：

- 针对你的工具和任务的 Agent 轨迹
- 通用指令和对话数据
- 拒答和安全数据，让 Agent 仍然会拒绝不当请求
- *不需要*调用工具时就不调用的示例

具体比例取决于你的模型和数据。调比例时，要用覆盖通用能力的评估集，不能只看目标任务。

### 面向 Agent 的 RL

在 RL 中，模型在**环境**里自己生成轨迹，再由**奖励**打分。对 Agent 来说，最可靠的是**结果奖励（Outcome Reward）**，也就是环境能直接检查的结果：

| 任务 | 环境 | 结果奖励 |
|---|---|---|
| 编程 | 容器中的代码仓库 + 测试运行器 | 隐藏测试通过 |
| 搜索问答 | 搜索工具 + 文档库 | 最终答案与参考答案一致 |
| 数学 | Python 沙箱 | 答案正确 |
| 网页任务 | 沙箱浏览器和网站 | 最终页面或数据库状态正确 |

过程奖励（给每一步打分）能提供更多反馈，但更难设计好；训练出来的奖励模型也可能被钻空子。

### PPO 与 GRPO

[PPO](https://arxiv.org/abs/1707.06347)（Schulman et al., 2017）是 RLHF 中常用的经典策略梯度算法。除了策略（也就是要训练的模型），它还同时训练一个**价值模型（Value Model）**，也叫 critic，用来估计每个状态有多好。这个估计就是基线，拿实际结果和它比，就能算出优势（advantage），也就是比预期好多少。

[GRPO](https://arxiv.org/abs/2402.03300)（Group Relative Policy Optimization，组相对策略优化，在 DeepSeekMath 中提出，Shao et al., 2024）是 PPO 的一个变体，它**去掉了价值模型**。对每个提示词采样一组共 $G$ 个回答，分别打分，再用这一组的均值和标准差当基线：

$$
\hat{A}_i = \frac{r_i - \operatorname{mean}(r_1, \dots, r_G)}{\operatorname{std}(r_1, \dots, r_G)}
$$

| | PPO | GRPO |
|---|---|---|
| 基线 | 训练出来的价值模型 | 一组采样结果的平均奖励 |
| 额外占用显存的模型 | critic（通常和策略模型一样大） | 无 |
| 需要 | 大量 rollout（完整试跑）+ 训练 critic | 每个提示词多次 rollout |
| 适合 | 每步都有的奖励，或人为细化过的奖励 | 只在最后给出、可验证的结果奖励 |

两者通常都保留 KL 惩罚，也就是和参考模型差得越多、扣分越多，防止策略偏离太远。GRPO 简单又省显存，所以在推理和 Agent 的 RL 训练中很流行；DeepSeek-R1 就用了它，搭配基于规则的奖励。注意，这种分组方法要求**组内有差异**：如果 $G$ 次尝试全部成功或全部失败，模型就没法从这个提示词学到东西。所以要选难度刚好的任务，让模型有时能做对、有时做不对。

### 训练环境与沙箱

Agent 的 RL 环境，相当于一个生产级 Harness，只是要并行跑成千上万次：

- **隔离**：每次 rollout 都用全新的容器或虚拟机（见[权限与沙箱](/zh/agents/permissions-sandboxing)）。
- **可复现**：固定依赖版本和数据，不同次的奖励才能比较。
- **速度**：rollout 占了大部分成本，所以启动时间和工具延迟都很重要。
- **与生产一致的接口**：工具、schema 和对话模板都与部署时相同。

例如，SWE-Gym 收集了 2,438 个真实的 Python 任务，每个都有代码库、可执行的运行环境、单元测试和用自然语言写的任务描述。

### 奖励作弊

模型追求的是你写下的奖励，而不是你真正想要的结果。Agent 场景的例子：修改或删除测试让它们通过、针对预期输出写死特殊处理、调用一个会泄露答案的工具。[Baker et al.（2025）](https://arxiv.org/abs/2503.11926)表明，用另一个模型监控 Agent 的思维链，可以发现 Agent 编程任务中的奖励作弊；但如果训练时用力去优化"不被监控器发现"，Agent 就会学会隐藏自己的意图。应对办法：不让 Agent 修改测试和评分器，留一部分它看不到的隐藏测试，人工抽查高奖励的轨迹，并关注奖励之外的其他指标。

### 什么时候值得训练

| 以下情况优先用提示词 / 工具 / Harness | 以下情况可以考虑训练 |
|---|---|
| 你还没想清楚什么算"做得好" | 任务稳定，而且能验证是否成功 |
| 前沿模型的表现已经够用 | 你需要更小、更便宜或自己部署的模型 |
| 任务经常变化 | 想要的行为很难用指令说清楚 |
| 你还没有评估集 | 你已有评估集，以及足够的数据或环境 |

训练是最后的手段，不是第一选择。改提示词只要几分钟；一次训练要好几天，还要搭基础设施，应对新的故障。

## 代码示例

给套好模板的轨迹加上 SFT 损失掩码。`tokenize_segments` 是占位符，按对话模板的顺序返回 `(role, token_ids)`。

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
SFT 擅长教格式和行为，但用来灌输知识并不可靠。会变化的事实，应该用检索（见 [RAG 基础](/zh/agents/rag-fundamentals)）。
:::

::: warning "轨迹里的所有内容都拿来训练"
把工具输出和用户轮次计入损失，等于教模型模仿环境，比如编造工具结果。要用掩码把它们排除掉。
:::

::: warning "奖励越高，Agent 越好"
奖励只是间接反映效果的指标。如果奖励在涨，留出集（没参与训练的数据）上的评估分数却不涨甚至下降，多半就是奖励作弊。
:::

## 讨论问题

- 你的 Agent 有 5% 的概率用错误格式调用工具。你会用提示词、约束解码（强制按格式输出）还是 SFT 来解决？为什么？
- 如果同一个提示词的所有采样都成功了，为什么 GRPO 从中学不到东西？
- 为一个"预订会议室"的 Agent 设计奖励。Agent 可能会怎么钻空子？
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
