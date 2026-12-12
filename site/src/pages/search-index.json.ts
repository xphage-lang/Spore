// Static package search index, regenerated with the site and
// searched entirely in the browser.
import { loadPackages, latest } from '../lib/packages';

export function GET() {
  const packages = loadPackages().map(p => ({
    name: p.name,
    description: p.description,
    keywords: (p.keywords ?? []).join(' '),
    publisher: p.publisher ?? '',
    version: latest(p).version,
  }));
  return new Response(JSON.stringify({ packages }),
    { headers: { 'Content-Type': 'application/json' } });
}
