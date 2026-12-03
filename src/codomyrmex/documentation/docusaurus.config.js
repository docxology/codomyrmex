const createReadmeLinkResolver = require('./scripts/resolve-repository-readme.cjs');

/** @type {import('@docusaurus/types').Config} */
const config = {
  title: 'Codomyrmex Documentation',
  tagline: 'Modular, Extensible Coding Workspace',
  favicon: 'img/logo.svg',

  url: 'https://docxology.github.io',
  baseUrl: '/codomyrmex/',

  organizationName: 'docxology',
  projectName: 'codomyrmex',

  onBrokenLinks: 'warn',
  markdown: {
    hooks: {
      onBrokenMarkdownLinks: createReadmeLinkResolver(__dirname),
    },
  },

  i18n: {
    defaultLocale: 'en',
    locales: ['en'],
  },

  presets: [
    [
      'classic',
      /** @type {import('@docusaurus/preset-classic').Options} */
      ({
        docs: {
          sidebarPath: './sidebars.js',
          editUrl: 'https://github.com/docxology/codomyrmex/tree/main/src/codomyrmex/documentation/',
          routeBasePath: '/',
        },
        blog: false,
        theme: {
          customCss: './src/css/custom.css',
        },
      }),
    ],
  ],

  themeConfig:
    /** @type {import('@docusaurus/preset-classic').ThemeConfig} */
    ({
      navbar: {
        title: 'Codomyrmex',
        logo: {
          alt: 'Codomyrmex Project Logo',
          src: 'img/logo.svg',
        },
        items: [
          {
            type: 'docSidebar',
            sidebarId: 'tutorialSidebar',
            position: 'left',
            label: 'Documentation',
          },
          {
            href: 'https://github.com/docxology/codomyrmex',
            label: 'GitHub',
            position: 'right',
          },
        ],
      },
      footer: {
        style: 'dark',
        links: [
          {
            title: 'Documentation',
            items: [
              {
                label: 'Introduction',
                to: '/',
              },
            ],
          },
          {
            title: 'More',
            items: [
              {
                label: 'GitHub',
                href: 'https://github.com/docxology/codomyrmex',
              },
            ],
          },
        ],
        copyright: `Copyright © ${new Date().getFullYear()} Codomyrmex Project. Built with Docusaurus.`,
      },
      prism: {
        theme: require('prism-react-renderer').themes.github,
        darkTheme: require('prism-react-renderer').themes.dracula,
      },
    }),
};

module.exports = config;
