import type { DefaultTheme, LocaleSpecificConfig } from 'vitepress'
import { REPO } from './shared.mts'

export const zh: LocaleSpecificConfig<DefaultTheme.Config> = {
  lang: 'zh-CN',
  title: 'AI Agent 学习手册',
  description: '一起学习构建 AI Agent：笔记 + 可运行代码',

  themeConfig: {
    nav: [
      { text: '首页', link: '/zh/' },
      { text: '学习路线', link: '/zh/roadmap' },
      { text: '文章', link: '/zh/agents/' },
      { text: '实践项目', link: '/zh/projects/' },
      { text: '术语表', link: '/zh/glossary' },
      { text: '关于', link: '/zh/guide/about' },
    ],

    sidebar: {
      '/zh/guide/': [
        {
          text: '关于本站',
          items: [
            { text: '简介', link: '/zh/guide/about' },
            { text: '如何参与', link: '/zh/guide/contributing' },
          ],
        },
      ],
      '/zh/': [
        { text: '学习路线', link: '/zh/roadmap' },
        { text: '按阶段的文章', link: '/zh/agents/' },
        {
          text: '阶段 1 · 核心概念',
          collapsed: false,
          items: [
            { text: '什么是 Agent', link: '/zh/agents/what-is-an-agent' },
            { text: '工作流与 Agent 的区别', link: '/zh/agents/workflow-vs-agent' },
            { text: 'Agent 的核心组成', link: '/zh/agents/core-components' },
            { text: '为什么 Demo 一落地就不稳定', link: '/zh/agents/why-demos-break' },
          ],
        },
        {
          text: '阶段 2 · LLM API 与工具调用',
          collapsed: true,
          items: [
            { text: 'Messages API 与结构化输出', link: '/zh/agents/messages-api-structured-output' },
            { text: '工具调用全流程', link: '/zh/agents/tool-calling' },
            { text: '写出模型好用的工具', link: '/zh/agents/tool-design' },
            { text: 'SDK 对比', link: '/zh/agents/sdk-comparison' },
          ],
        },
        {
          text: '阶段 3 · 单 Agent：循环、上下文与记忆',
          collapsed: true,
          items: [
            { text: 'Agent 循环与 ReAct', link: '/zh/agents/agent-loop-react' },
            { text: '上下文、状态与记忆', link: '/zh/agents/context-state-memory' },
            { text: '上下文工程', link: '/zh/agents/context-engineering' },
            { text: '上下文压缩', link: '/zh/agents/context-compaction' },
            { text: '规划、反思与循环工程', link: '/zh/agents/planning-reflection-loops' },
          ],
        },
        {
          text: '阶段 4 · RAG 与知识',
          collapsed: true,
          items: [
            { text: 'RAG 基础', link: '/zh/agents/rag-fundamentals' },
            { text: '进阶检索', link: '/zh/agents/advanced-retrieval' },
            { text: 'Agentic RAG 与记忆架构', link: '/zh/agents/agentic-rag-memory' },
          ],
        },
        {
          text: '阶段 5 · 工具生态与框架',
          collapsed: true,
          items: [
            { text: '模型上下文协议（MCP）', link: '/zh/agents/mcp' },
            { text: 'Skills：按需加载知识', link: '/zh/agents/skills' },
            { text: '深入 LangGraph', link: '/zh/agents/langgraph' },
            { text: '框架概览与选型', link: '/zh/agents/framework-survey' },
          ],
        },
        {
          text: '阶段 6 · 多 Agent 与设计模式',
          collapsed: true,
          items: [
            { text: '单 Agent 与多 Agent', link: '/zh/agents/single-vs-multi-agent' },
            { text: '工作流模式：链式、路由、并行', link: '/zh/agents/workflow-patterns' },
            { text: '编排者-工作者与评估者-优化者', link: '/zh/agents/orchestrator-evaluator' },
            { text: '子 Agent 与上下文隔离', link: '/zh/agents/subagents' },
            { text: 'Agent 团队与通信协议', link: '/zh/agents/agent-teams' },
            { text: '人在回路', link: '/zh/agents/human-in-the-loop' },
          ],
        },
        {
          text: '阶段 7 · Coding Agent 与 Harness 剖析',
          collapsed: true,
          items: [
            { text: '什么是 Harness', link: '/zh/agents/what-is-a-harness' },
            { text: '深入 Claude Code', link: '/zh/agents/inside-claude-code' },
            { text: '深入 OpenAI Codex CLI', link: '/zh/agents/inside-codex-cli' },
            { text: '开源 Harness 对比', link: '/zh/agents/open-source-harnesses' },
            { text: '权限、审批与沙箱', link: '/zh/agents/permissions-sandboxing' },
            { text: '会话日志、恢复与中断', link: '/zh/agents/sessions-interrupts' },
          ],
        },
        {
          text: '阶段 8 · 生产化：评估、安全、基础设施',
          collapsed: true,
          items: [
            { text: '评估 Agent', link: '/zh/agents/evaluating-agents' },
            { text: '评估驱动开发', link: '/zh/agents/eval-driven-development' },
            { text: '追踪、成本与延迟', link: '/zh/agents/observability' },
            { text: '安全：提示词注入与信任边界', link: '/zh/agents/security' },
            { text: '容错', link: '/zh/agents/fault-tolerance' },
            { text: '异步与事件驱动的 Agent 架构', link: '/zh/agents/async-architecture' },
          ],
        },
        {
          text: '阶段 9 · 进阶专题',
          collapsed: true,
          items: [
            { text: '多模态与实时 Agent', link: '/zh/agents/multimodal-realtime' },
            { text: 'Agent 自我进化', link: '/zh/agents/self-evolution' },
            { text: 'Agent 训练：SFT 与强化学习', link: '/zh/agents/agent-training' },
            { text: '深度研究 Agent', link: '/zh/agents/deep-research' },
          ],
        },
        {
          text: '毕业项目',
          collapsed: true,
          items: [
            { text: '毕业项目指南', link: '/zh/agents/capstone' },
          ],
        },
        {
          text: '实践项目',
          collapsed: true,
          items: [
            { text: '概览', link: '/zh/projects/' },
            { text: '02 · 工具调用循环', link: '/zh/projects/02-tool-calling-loop' },
            { text: '03 · ReAct Agent', link: '/zh/projects/03-react-agent' },
            { text: '04 · RAG 流水线', link: '/zh/projects/04-rag-pipeline' },
            { text: '05 · MCP 服务器', link: '/zh/projects/05-mcp-server' },
            { text: '05 · LangGraph 入门', link: '/zh/projects/05-langgraph-basics' },
            { text: '06 · 研究助手', link: '/zh/projects/06-research-assistant' },
            { text: '07 · 迷你 Coding Agent', link: '/zh/projects/07-mini-coding-agent' },
            { text: '08 · Agent 评估', link: '/zh/projects/08-agent-evals' },
          ],
        },
        { text: '术语表', link: '/zh/glossary' },
      ],
    },

    editLink: {
      pattern: `${REPO}/edit/main/docs/:path`,
      text: '在 GitHub 上编辑此页',
    },

    outline: { level: [2, 3], label: '本页目录' },
    docFooter: { prev: '上一篇', next: '下一篇' },
    lastUpdated: { text: '最后更新' },
    returnToTopLabel: '回到顶部',
    sidebarMenuLabel: '菜单',
    darkModeSwitchLabel: '外观',
    lightModeSwitchTitle: '切换到浅色模式',
    darkModeSwitchTitle: '切换到深色模式',
    langMenuLabel: '切换语言',

    footer: {
      message: '内容采用 CC BY-NC-SA 4.0 协议共享',
      copyright: '© AI Agent 学习手册贡献者',
    },
  },
}

export const zhSearch = {
  translations: {
    button: { buttonText: '搜索', buttonAriaLabel: '搜索' },
    modal: {
      noResultsText: '没有找到相关结果',
      resetButtonTitle: '清除查询',
      footer: { selectText: '选择', navigateText: '切换', closeText: '关闭' },
    },
  },
}
