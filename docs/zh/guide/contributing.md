# 如何参与

## 方式一：直接提交（会用 Git）

1. Fork 本仓库并 clone 到本地
2. 安装依赖并本地预览：

   ```bash
   pnpm install
   pnpm dev
   ```

3. 在 `docs/`（英文）和 `docs/zh/`（简体中文）下新增或修改 Markdown 文件，并在 `docs/.vitepress/en.mts` / `zh.mts` 的侧边栏中添加条目
4. 确认 `pnpm build` 通过后提交 Pull Request

文章结构：一句话总结 → 背景与动机 → 核心概念 → 代码示例 → 常见误区 → 讨论问题 → 参考资料。可以从[按阶段的文章](/zh/agents/)里挑一个未勾选的主题。

## 添加实践项目

1. 复制模板：`cp -r projects/_template projects/<阶段编号>-<主题>`（例如 `03-react-agent`）
2. 修改 `pyproject.toml` 的 `name`，用 `uv add` 添加依赖
3. 写代码和测试，确认 `uv run pytest` 通过
4. 在 `docs/projects/`（及 `docs/zh/projects/`）写一篇实践文章，用 `<<< @/../projects/...` 引用源码

## 方式二：页面在线编辑

每页底部有 "在 GitHub 上编辑此页" 链接，可直接在网页上修改并提交。

## 方式三：发给维护者

不熟悉 Git 也没关系，把你的笔记、想法或纠错直接发给维护者，由维护者整理合并。

## 写作约定

- 文档以英文为主，中文版保持同步（翻译可以后续 PR 补上）；中文版术语首次出现写"中文（English）"
- 代码的标识符、注释、docstring、输出文字使用英文
- 公式用 `$...$`，图用 Mermaid
- 附上参考资料，不确定的内容标注"待核实"
