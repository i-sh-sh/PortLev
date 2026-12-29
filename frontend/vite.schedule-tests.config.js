import { fileURLToPath } from 'node:url';
import { defineConfig, mergeConfig } from 'vite';
import appConfig from './vite.config.js';

// Only the dedicated test server replaces auth and HTTP. Production keeps using
// vite.config.js, and the actual calendar, lesson cards and shell are unchanged.
export default mergeConfig(appConfig, defineConfig({
  cacheDir: 'node_modules/.vite-schedule-tests',
  optimizeDeps: { entries: ['tests/browser/schedule.html'] },
  plugins: [{
    name: 'schedule-test-boundaries',
    enforce: 'pre',
    resolveId(source, importer) {
      if (!importer?.replaceAll('\\', '/').includes('/src/')) return;
      if (/(^|\/)session\.svelte\.js$/.test(source)) {
        return fileURLToPath(new URL('./tests/fixtures/scheduleDisplay.js', import.meta.url));
      }
      if (/(^|\/)api\.js$/.test(source)) {
        return fileURLToPath(new URL('./tests/fixtures/scheduleApi.js', import.meta.url));
      }
    },
  }],
  server: { host: '127.0.0.1', port: 5174, strictPort: true, open: false },
}));
