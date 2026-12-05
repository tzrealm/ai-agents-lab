# Transformer 与注意力机制

> **一句话总结**：Transformer 用自注意力（Self-Attention）让序列中的每个位置直接"看到"其他所有位置，取代了 RNN 的逐步传递，从而可以高度并行地训练。

## 背景与动机

在 Transformer（2017）之前，序列建模主要依赖 RNN / LSTM。它们按时间步依次计算，存在两个问题：

1. **难以并行**：第 $t$ 步必须等第 $t-1$ 步算完。
2. **长距离依赖弱**：信息要经过很多步传递，容易衰减。

## 核心概念

### 缩放点积注意力（Scaled Dot-Product Attention）

给定查询（Query）$Q$、键（Key）$K$、值（Value）$V$：

$$
\mathrm{Attention}(Q, K, V) = \mathrm{softmax}\left(\frac{QK^\top}{\sqrt{d_k}}\right) V
$$

- $QK^\top$：每个查询与所有键的相似度。
- 除以 $\sqrt{d_k}$：防止点积过大导致 softmax 梯度过小。
- softmax 后得到权重，再对 $V$ 加权求和。

### 整体结构

```mermaid
flowchart LR
    A[输入 Token] --> B[Embedding + 位置编码]
    B --> C[多头自注意力]
    C --> D[Add & LayerNorm]
    D --> E[前馈网络 FFN]
    E --> F[Add & LayerNorm]
    F --> G[输出]
```

## 代码示例

```python
import torch
import torch.nn.functional as F

def attention(q, k, v):
    d_k = q.size(-1)
    scores = q @ k.transpose(-2, -1) / d_k ** 0.5
    return F.softmax(scores, dim=-1) @ v
```

## 常见误区

::: warning 注意
"注意力权重" 不等于 "模型的解释"。高权重不一定意味着该位置对输出最重要。
:::

## 讨论问题

- 为什么需要多头（Multi-Head）而不是一个大的注意力头？
- 自注意力的计算复杂度是多少？长上下文模型是如何优化的？

## 参考资料

- Vaswani et al., *Attention Is All You Need*, 2017. [arXiv:1706.03762](https://arxiv.org/abs/1706.03762)
- Jay Alammar, [The Illustrated Transformer](https://jalammar.github.io/illustrated-transformer/)
