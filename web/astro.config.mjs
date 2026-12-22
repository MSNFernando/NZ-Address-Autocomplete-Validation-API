// @ts-check
import { defineConfig } from 'astro/config';
import react from '@astrojs/react';

// The address API's public website: static, served from a vBase bucket. SITE sets the public address;
// PUBLIC_API_BASE (where the API answers) and PUBLIC_DEMO_KEY (the landing demo's site-restricted key) are read at build.
export default defineConfig({
  site: process.env.SITE ?? 'http://localhost:4321',
  trailingSlash: 'always',
  integrations: [react()],
});
