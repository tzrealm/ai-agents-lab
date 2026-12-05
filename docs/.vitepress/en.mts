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
      { text: 'Foundations', link: '/foundations/' },
      { text: 'Building Agents', link: '/agents/' },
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
        {
          text: 'Stage 0 · Foundations',
          collapsed: false,
          items: [
            { text: 'Overview', link: '/foundations/' },
            { text: 'Transformers and Attention', link: '/foundations/transformer' },
          ],
        },
        {
          text: 'Stages 1–5 · Building Agents',
          collapsed: false,
          items: [{ text: 'Overview', link: '/agents/' }],
        },
        {
          text: 'Projects',
          collapsed: false,
          items: [
            { text: 'All projects', link: '/projects/' },
            { text: 'Gradient Descent in Practice', link: '/projects/foundations-gradient-descent' },
          ],
        },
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
