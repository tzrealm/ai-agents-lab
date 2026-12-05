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
        { text: 'Projects', link: '/projects/' },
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
