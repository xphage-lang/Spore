// Sitemap, regenerated with the site so new packages, versions
// and keywords are included automatically.
import { loadPackages } from '../lib/packages';

const ORIGIN = 'https://xphage-lang.github.io/Spore';

function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

export function GET() {
  const paths = new Set<string>([
    '/',
    '/docs.html',
    '/keywords.html',
    '/publisher-identity.html',
    '/self-hosting.html',
    '/signing.html',
    '/writing-docs.html',
  ]);
  const packages = loadPackages();
  for (const keyword of new Set(packages.flatMap(p => p.keywords ?? []))) {
    paths.add(`/keywords/${encodeURIComponent(keyword)}.html`);
  }
  for (const p of packages) {
    const name = encodeURIComponent(p.name);
    paths.add(`/packages/${name}.html`);
    paths.add(`/packages/${name}/code.html`);
    paths.add(`/packages/${name}/docs.html`);
    paths.add(`/packages/${name}/versions.html`);
    for (const v of p.versions) {
      const version = encodeURIComponent(v.version);
      paths.add(`/packages/${name}/${version}.html`);
      paths.add(`/packages/${name}/${version}/code.html`);
      paths.add(`/packages/${name}/${version}/docs.html`);
      paths.add(`/packages/${name}/${version}/versions.html`);
    }
  }
  const urls = [...paths].sort()
    .map(path => `  <url><loc>${esc(ORIGIN + path)}</loc></url>`)
    .join('\n');
  const body = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;
  return new Response(body, { headers: { 'Content-Type': 'application/xml' } });
}
