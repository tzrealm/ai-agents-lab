import type { DefaultTheme, LocaleSpecificConfig } from 'vitepress'
import { REPO } from './shared.mts'

export const en: LocaleSpecificConfig<DefaultTheme.Config> = {
  lang: 'en-US',
  title: 'AI Learning Lab',
  description: 'Learn AI together: notes plus runnable code',

  themeConfig: {
    nav: [
      { text: 'Home', link: '/' },
      { text: 'ML Basics', link: '/basics/' },
      { text: 'LLMs', link: '/llm/' },
      { text: 'AI Agents', link: '/agents/' },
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
      '/basics/': [
        {
          text: 'ML Basics',
          items: [{ text: 'Overview', link: '/basics/' }],
        },
      ],
      '/llm/': [
        {
          text: 'Large Language Models',
          items: [
            { text: 'Overview', link: '/llm/' },
            { text: 'Transformers and Attention', link: '/llm/transformer' },
          ],
        },
      ],
      '/agents/': [
        {
          text: 'AI Agents',
          items: [
            { text: 'Overview', link: '/agents/' },
            { text: 'Learning Roadmap', link: '/agents/roadmap' },
          ],
        },
      ],
      '/projects/': [
        {
          text: 'Projects',
          items: [
            { text: 'All projects', link: '/projects/' },
            { text: 'Gradient Descent in Practice', link: '/projects/basics-gradient-descent' },
          ],
        },
      ],
    },

    editLink: {
      pattern: `${REPO}/edit/main/docs/:path`,
      text: 'Edit this page on GitHub',
    },

    outline: { level: [2, 3] },

    footer: {
      message: 'Content licensed under CC BY-NC-SA 4.0',
      copyright: '© AI Learning Lab contributors',
    },
  },
}
