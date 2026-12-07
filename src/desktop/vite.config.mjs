import { resolve } from 'node:path';
import { defineConfig } from 'vite';

const root = resolve(import.meta.dirname, 'renderer');

export default defineConfig({
  root,
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: {
      input: Object.fromEntries(
        ['index', 'during', 'after_meeting', 'settings'].map((page) => [page, resolve(root, `${page}.html`)]),
      ),
    },
  },
});
