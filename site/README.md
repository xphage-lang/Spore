# Spore official site

Astro + Pagefind static site (ecosystem specification section 6),
served free by GitHub Pages from `../docs`.

```sh
npm ci
npm run build   # astro build -> ../docs, then pagefind --site ../docs
npm run dev     # local preview (Pagefind UI needs a production build)
```

Data comes from `../packages/*.toml` at build time. Dependencies
(astro, pagefind, smol-toml) are pinned in `package-lock.json`;
`node_modules/` is never committed and the published site is
plain static files with no backend or paid service.
