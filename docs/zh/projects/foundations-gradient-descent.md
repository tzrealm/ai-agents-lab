# 梯度下降实践

> **一句话总结**：沿着损失函数梯度的反方向一小步一小步地更新参数，就能逐渐逼近最优解。

源码：[`projects/foundations-gradient-descent`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/foundations-gradient-descent)

## 核心公式

对一元线性回归 $\hat{y} = wx + b$，均方误差损失为：

$$
L(w, b) = \frac{1}{n} \sum_{i=1}^{n} (w x_i + b - y_i)^2
$$

梯度：

$$
\frac{\partial L}{\partial w} = \frac{2}{n} \sum_{i=1}^{n} (w x_i + b - y_i)\, x_i, \qquad
\frac{\partial L}{\partial b} = \frac{2}{n} \sum_{i=1}^{n} (w x_i + b - y_i)
$$

更新规则（$\eta$ 为学习率）：

$$
w \leftarrow w - \eta \frac{\partial L}{\partial w}, \qquad b \leftarrow b - \eta \frac{\partial L}{\partial b}
$$

## 完整代码

<<< @/../projects/foundations-gradient-descent/gradient_descent.py

## 运行结果

```text
w = 2.987, b = 0.492, final loss = 0.0104
```

## 讨论问题

- 学习率 $\eta$ 过大时为什么会发散？
- 批量梯度下降、随机梯度下降、小批量梯度下降各有什么优缺点？
