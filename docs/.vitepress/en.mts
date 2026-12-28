import type { DefaultTheme, LocaleSpecificConfig } from 'vitepress'
import { REPO } from './shared.mts'

export const en: LocaleSpecificConfig<DefaultTheme.Config> = {
  lang: 'en-US',
  title: 'AI Agents Lab',
  description: 'Learn to build AI agents together: notes plus runnable code',

  themeConfig: {
    nav: [
      { text: 'Home', link: '/' },
      { text: 'Roadmap', link: '/roadmap' },
      { text: 'Articles', link: '/agents/' },
      { text: 'Projects', link: '/projects/' },
      { text: 'Glossary', link: '/glossary' },
      { text: 'About', link: '/guide/about' },
    ],

    sidebar: {
      '/guide/': [
        {
          text: 'About',
          items: [
            { text: 'Introduction', link: '/guide/about' },
            { text: 'Contributing', link: '/guide/contributing' },
          ],
        },
      ],
      '/': [
        { text: 'Learning Roadmap', link: '/roadmap' },
        { text: 'Articles by Stage', link: '/agents/' },
        {
          text: 'Stage 1 · Core concepts',
          collapsed: false,
          items: [
            { text: 'What Is an Agent', link: '/agents/what-is-an-agent' },
            { text: 'Workflows vs Agents', link: '/agents/workflow-vs-agent' },
            { text: 'Core Components', link: '/agents/core-components' },
            { text: 'Why Demos Break', link: '/agents/why-demos-break' },
          ],
        },
        {
          text: 'Stage 2 · LLM APIs & tool calling',
          collapsed: true,
          items: [
            { text: 'Messages APIs and Structured Output', link: '/agents/messages-api-structured-output' },
            { text: 'Tool Calling End to End', link: '/agents/tool-calling' },
            { text: 'Writing Tools the Model Can Use Well', link: '/agents/tool-design' },
            { text: 'SDKs Compared', link: '/agents/sdk-comparison' },
            { text: 'Project: Tool-calling loop', link: '/projects/02-tool-calling-loop' },
          ],
        },
        {
          text: 'Stage 3 · Single agent: loop, context, memory',
          collapsed: true,
          items: [
            { text: 'The Agent Loop and ReAct', link: '/agents/agent-loop-react' },
            { text: 'Context, State, and Memory', link: '/agents/context-state-memory' },
            { text: 'Context Engineering', link: '/agents/context-engineering' },
            { text: 'Context Compaction', link: '/agents/context-compaction' },
            { text: 'Planning, Reflection, and Loop Engineering', link: '/agents/planning-reflection-loops' },
            { text: 'Project: ReAct agent', link: '/projects/03-react-agent' },
          ],
        },
        {
          text: 'Stage 4 · RAG & knowledge',
          collapsed: true,
          items: [
            { text: 'RAG Fundamentals', link: '/agents/rag-fundamentals' },
            { text: 'Advanced Retrieval', link: '/agents/advanced-retrieval' },
            { text: 'Agentic RAG and Memory', link: '/agents/agentic-rag-memory' },
            { text: 'Project: RAG pipeline', link: '/projects/04-rag-pipeline' },
          ],
        },
        {
          text: 'Stage 5 · Tool ecosystem & frameworks',
          collapsed: true,
          items: [
            { text: 'Model Context Protocol (MCP)', link: '/agents/mcp' },
            { text: 'Skills: Loading Knowledge on Demand', link: '/agents/skills' },
            { text: 'LangGraph in Depth', link: '/agents/langgraph' },
            { text: 'Framework Survey and How to Choose', link: '/agents/framework-survey' },
            { text: 'Project: MCP server', link: '/projects/05-mcp-server' },
            { text: 'Project: LangGraph basics', link: '/projects/05-langgraph-basics' },
          ],
        },
        {
          text: 'Stage 6 · Multi-agent & design patterns',
          collapsed: true,
          items: [
            { text: 'Single-Agent vs Multi-Agent', link: '/agents/single-vs-multi-agent' },
            { text: 'Workflow Patterns', link: '/agents/workflow-patterns' },
            { text: 'Orchestrator-Workers & Evaluator-Optimizer', link: '/agents/orchestrator-evaluator' },
            { text: 'Subagents and Context Isolation', link: '/agents/subagents' },
            { text: 'Agent Teams and Protocols', link: '/agents/agent-teams' },
            { text: 'Human-in-the-Loop', link: '/agents/human-in-the-loop' },
            { text: 'Project: Research assistant', link: '/projects/06-research-assistant' },
          ],
        },
        {
          text: 'Stage 7 · Coding agents & harness internals',
          collapsed: true,
          items: [
            { text: 'What Is a Harness', link: '/agents/what-is-a-harness' },
            { text: 'Inside Claude Code', link: '/agents/inside-claude-code' },
            { text: 'Inside OpenAI Codex CLI', link: '/agents/inside-codex-cli' },
            { text: 'Open-Source Harnesses Compared', link: '/agents/open-source-harnesses' },
            { text: 'Permissions, Approvals, and Sandboxing', link: '/agents/permissions-sandboxing' },
            { text: 'Session Logs, Resume, and Interrupts', link: '/agents/sessions-interrupts' },
            { text: 'Project: Mini coding agent', link: '/projects/07-mini-coding-agent' },
          ],
        },
        {
          text: 'Stage 8 · Production: evals, security, infra',
          collapsed: true,
          items: [
            { text: 'Evaluating Agents', link: '/agents/evaluating-agents' },
            { text: 'Eval-Driven Development', link: '/agents/eval-driven-development' },
            { text: 'Tracing, Cost, and Latency', link: '/agents/observability' },
            { text: 'Security: Prompt Injection and Trust Boundaries', link: '/agents/security' },
            { text: 'Fault Tolerance', link: '/agents/fault-tolerance' },
            { text: 'Async and Event-Driven Architecture', link: '/agents/async-architecture' },
            { text: 'Project: Agent evals', link: '/projects/08-agent-evals' },
          ],
        },
        {
          text: 'Stage 9 · Advanced topics',
          collapsed: true,
          items: [
            { text: 'Multimodal and Real-Time Agents', link: '/agents/multimodal-realtime' },
            { text: 'Agent Self-Evolution', link: '/agents/self-evolution' },
            { text: 'Agent Training: SFT and RL', link: '/agents/agent-training' },
            { text: 'Deep Research Agents', link: '/agents/deep-research' },
          ],
        },
        {
          text: 'Capstone',
          collapsed: true,
          items: [
            { text: 'Capstone Project Guide', link: '/agents/capstone' },
          ],
        },
        { text: 'All Projects', link: '/projects/' },
        { text: 'Run with a Local Model (Ollama)', link: '/projects/local-models' },
        { text: 'Glossary', link: '/glossary' },
      ],
    },

    editLink: {
      pattern: `${REPO}/edit/main/docs/:path`,
      text: 'Edit this page on GitHub',
    },

    outline: { level: [2, 3] },

    footer: {
      message: 'Content licensed under CC BY-NC-SA 4.0',
      copyright: '© AI Agents Lab contributors',
    },
  },
}
