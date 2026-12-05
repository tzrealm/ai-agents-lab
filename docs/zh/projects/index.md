# 实践项目

每个学习主题都配有可运行的代码，位于仓库的 [`projects/`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects) 目录。

| 项目 | 分区 | 内容 | 依赖 |
|---|---|---|---|
| [从零实现梯度下降](./foundations-gradient-descent) | 预备知识 | NumPy 手写梯度下降拟合线性回归 | numpy |

## 如何运行

所有 Python 项目都用 [uv](https://docs.astral.sh/uv/) 管理，每个项目有自己独立的依赖：

```bash
cd projects/<项目目录>
uv sync          # 安装依赖
uv run pytest    # 运行测试
```

::: tip 国内加速
可以设置 `UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` 使用清华镜像。
:::
