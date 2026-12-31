import { defineConfig } from 'vitepress'
import { withMermaid } from 'vitepress-plugin-mermaid'
import cjkFriendly from 'markdown-it-cjk-friendly'
import { en } from './en.mts'
import { zh, zhSearch } from './zh.mts'
import { REPO } from './shared.mts'

// GitHub Pages project sites live under /<repo>/. Set BASE=/ when using a custom domain.
const base = (process.env.BASE ?? '/ai-agents-lab/') as `/${string}/` | '/'

export default withMermaid(
  defineConfig({
    base,
    cleanUrls: true,
    lastUpdated: true,

    head: [['link', { rel: 'icon', href: `${base}logo.svg` }]],

    markdown: {
      math: true,
      lineNumbers: true,
      // Let **bold** work next to CJK punctuation, e.g. `在**工作流（Workflow）**中`
      config: (md) => {
        md.use(cjkFriendly)
      },
    },

    // English is the default locale (served at /), Simplified Chinese under /zh/
    locales: {
      root: { label: 'English', ...en },
      zh: { label: '简体中文', ...zh },
    },

    themeConfig: {
      logo: '/logo.svg',
      socialLinks: [{ icon: 'github', link: REPO }],
      search: {
        provider: 'local',
        options: { locales: { zh: zhSearch } },
      },
    },

    mermaid: {},

    // Pre-bundle Mermaid so its CommonJS dependencies (e.g. dayjs) get a default
    // export in `pnpm dev`; without this every page is blank.
    vite: {
      optimizeDeps: { include: ['mermaid'] },
    },
  }),
)
