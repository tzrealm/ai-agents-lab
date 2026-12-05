# Gradient Descent in Practice

> **TL;DR**: Take small steps against the gradient of the loss, and the parameters gradually approach the optimum.

Source: [`projects/foundations-gradient-descent`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/foundations-gradient-descent)

## Key formulas

For simple linear regression $\hat{y} = wx + b$, the mean squared error loss is:

$$
L(w, b) = \frac{1}{n} \sum_{i=1}^{n} (w x_i + b - y_i)^2
$$

Gradients:

$$
\frac{\partial L}{\partial w} = \frac{2}{n} \sum_{i=1}^{n} (w x_i + b - y_i)\, x_i, \qquad
\frac{\partial L}{\partial b} = \frac{2}{n} \sum_{i=1}^{n} (w x_i + b - y_i)
$$

Update rule ($\eta$ is the learning rate):

$$
w \leftarrow w - \eta \frac{\partial L}{\partial w}, \qquad b \leftarrow b - \eta \frac{\partial L}{\partial b}
$$

## Full code

<<< @/../projects/foundations-gradient-descent/gradient_descent.py

## Output

```text
w = 2.987, b = 0.492, final loss = 0.0104
```

## Discussion questions

- Why does training diverge when the learning rate $\eta$ is too large?
- What are the trade-offs between batch, stochastic, and mini-batch gradient descent?
