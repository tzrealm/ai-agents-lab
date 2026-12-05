# Transformers and Attention

> **TL;DR**: Transformers use self-attention so every position in a sequence can directly "see" every other position. This replaces the step-by-step recurrence of RNNs and makes training highly parallel.

## Background and motivation

Before the Transformer (2017), sequence modeling relied mainly on RNNs / LSTMs. They compute one time step after another, which causes two problems:

1. **Hard to parallelize**: step $t$ has to wait for step $t-1$.
2. **Weak long-range dependencies**: information has to pass through many steps and tends to fade.

## Core concepts

### Scaled dot-product attention

Given queries $Q$, keys $K$, and values $V$:

$$
\mathrm{Attention}(Q, K, V) = \mathrm{softmax}\left(\frac{QK^\top}{\sqrt{d_k}}\right) V
$$

- $QK^\top$: similarity between each query and every key.
- Dividing by $\sqrt{d_k}$: keeps dot products from growing so large that softmax gradients vanish.
- The softmax output gives weights used to take a weighted sum of $V$.

### Overall architecture

```mermaid
flowchart LR
    A[Input tokens] --> B[Embedding + positional encoding]
    B --> C[Multi-head self-attention]
    C --> D[Add & LayerNorm]
    D --> E[Feed-forward network]
    E --> F[Add & LayerNorm]
    F --> G[Output]
```

## Code example

```python
import torch
import torch.nn.functional as F

def attention(q, k, v):
    d_k = q.size(-1)
    scores = q @ k.transpose(-2, -1) / d_k ** 0.5
    return F.softmax(scores, dim=-1) @ v
```

## Common misconceptions

::: warning
Attention weights are not an explanation of the model. A high weight doesn't necessarily mean that position matters most for the output.
:::

## Discussion questions

- Why use multiple attention heads instead of one large head?
- What is the computational complexity of self-attention, and how do long-context models reduce it?

## References

- Vaswani et al., *Attention Is All You Need*, 2017. [arXiv:1706.03762](https://arxiv.org/abs/1706.03762)
- Jay Alammar, [The Illustrated Transformer](https://jalammar.github.io/illustrated-transformer/)
