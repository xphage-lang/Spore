// Static version badge per package, generated at site
// regeneration from the index (no badge server, no tracking).
// Publishers embed:
//   ![Spore](https://xphage-lang.github.io/Spore/badges/<name>.svg)
import { loadPackages, latest } from '../../lib/packages';

export function getStaticPaths() {
  return loadPackages().map(p => ({ params: { name: p.name }, props: { p } }));
}
export function GET({ props }: any) {
  const label = 'spore';
  const value = `v${latest(props.p).version}`;
  const lw = label.length * 7 + 12, vw = value.length * 7 + 12, w = lw + vw;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="20" role="img" aria-label="${label}: ${value}">
<linearGradient id="s" x2="0" y2="100%"><stop offset="0" stop-color="#bbb" stop-opacity=".1"/><stop offset="1" stop-opacity=".1"/></linearGradient>
<clipPath id="r"><rect width="${w}" height="20" rx="3"/></clipPath>
<g clip-path="url(#r)"><rect width="${lw}" height="20" fill="#14142B"/><rect x="${lw}" width="${vw}" height="20" fill="#6C63FF"/><rect width="${w}" height="20" fill="url(#s)"/></g>
<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,sans-serif" font-size="11">
<text x="${lw / 2}" y="14">${label}</text><text x="${lw + vw / 2}" y="14">${value}</text></g></svg>`;
  return new Response(svg, { headers: { 'Content-Type': 'image/svg+xml' } });
}
