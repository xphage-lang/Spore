import { defineConfig } from 'astro/config';
// Spec section 6: Astro static generation -> GitHub Pages (docs/),
// Pagefind client-side search, zero backend, $0 hosting.
export default defineConfig({
  site: 'https://xphage-lang.github.io',
  base: '/Spore',
  outDir: '../docs',
  build: { format: 'file' },
});
