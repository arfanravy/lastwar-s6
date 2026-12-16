// @ts-check
import { defineConfig } from 'astro/config';

import react from '@astrojs/react';
import localChat from './tools/local-chat/index.mjs';

export default defineConfig({
  // Ganti jika nanti memakai custom domain
  site: 'https://lastwar-s6.vercel.app',

  i18n: {
    defaultLocale: 'id',
    locales: ['id', 'en'],
    routing: {
      prefixDefaultLocale: true,
      redirectToDefaultLocale: false,
    },
  },

  // localChat: chat box answered by Claude Code on this computer (`npm run dev` only)
  integrations: [react(), localChat()],
});