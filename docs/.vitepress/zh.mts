import type { DefaultTheme, LocaleSpecificConfig } from 'vitepress'
import { REPO } from './shared.mts'

export const zh: LocaleSpecificConfig<DefaultTheme.Config> = {
  lang: 'zh-CN',
  title: 'AI 学习实验室',
  description: '一起学习人工智能：中文笔记 + 可运行代码',

  themeConfig: {
    nav: [
      { text: '首页', link: '/zh/' },
      { text: '机器学习基础', link: '/zh/basics/' },
      { text: '大语言模型', link: '/zh/llm/' },
      { text: 'AI Agent', link: '/zh/agents/' },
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
      '/zh/basics/': [
        {
          text: '机器学习基础',
          items: [{ text: '概览', link: '/zh/basics/' }],
        },
      ],
      '/zh/llm/': [
        {
          text: '大语言模型',
          items: [
            { text: '概览', link: '/zh/llm/' },
            { text: 'Transformer 与注意力机制', link: '/zh/llm/transformer' },
          ],
        },
      ],
      '/zh/agents/': [
        {
          text: 'AI Agent',
          items: [
            { text: '概览', link: '/zh/agents/' },
            { text: '学习路线', link: '/zh/agents/roadmap' },
          ],
        },
      ],
      '/zh/projects/': [
        {
          text: '实践项目',
          items: [
            { text: '总览', link: '/zh/projects/' },
            { text: '梯度下降实践', link: '/zh/projects/basics-gradient-descent' },
          ],
        },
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
      copyright: '© AI 学习实验室贡献者',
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
