// Fetched documentation, rendered at build time.
//
// scripts/fetch-docs.mjs downloads each package's README and
// declared docs pages from the publisher's repository at the
// pinned commit during site regeneration and writes
// src/generated/docs.json (gitignored -- never stored in the
// registry repo). This module renders that markdown to HTML.
// micromark escapes raw HTML by default, so a package README
// cannot inject markup or scripts into the registry site.
import { micromark } from 'micromark';
import { gfm, gfmHtml } from 'micromark-extension-gfm';
// @ts-ignore -- generated at build time by scripts/fetch-docs.mjs
import data from '../generated/docs.json';

export interface DocPage { title: string; file: string; markdown: string }
export interface ApiEntry { file: string; signature: string }
export interface PkgDocs { version?: string; commit: string; readme: string | null; pages: DocPage[];
  dependencies?: { name: string; requirement: string }[]; api?: ApiEntry[];
  versions?: Record<string, PkgDocs> }
export function reverseDependencies(name: string): string[] {
  return Object.entries(data as Record<string, PkgDocs>)
    .filter(([, d]) => (d.dependencies ?? []).some(dep => dep.name === name))
    .map(([n]) => n).sort();
}

export function docsFor(name: string, version?: string): PkgDocs | null {
  const entry = (data as Record<string, PkgDocs>)[name] ?? null;
  if (!entry) return null;
  // Per-version docs fetched at that release's pinned commit;
  // no version (or unknown) falls back to the latest entry.
  if (version && entry.versions?.[version]) return entry.versions[version];
  return entry;
}
// Guides in guides/ link to each other by their repository
// filename (correct on GitHub), but on the site each guide is
// served under its own page name -- rewrite those links at
// render time so the guide sources stay valid in both places.
const GUIDE_PAGES: Record<string, string> = {
  'signing-releases.md': 'signing.html',
  'publisher-identity.md': 'publisher-identity.html',
  'self-hosted-download-counts.md': 'self-hosting.html',
  'writing-package-docs.md': 'writing-docs.html',
};
export function renderMarkdown(md: string): string {
  const html = micromark(md, { extensions: [gfm()], htmlExtensions: [gfmHtml()] });
  const base = import.meta.env.BASE_URL.replace(/\/?$/, '/');
  return html.replace(
    /href="(?:\.\/)?(signing-releases\.md|publisher-identity\.md|self-hosted-download-counts\.md|writing-package-docs\.md)(#[^"]*)?"/g,
    (_match, file: string, anchor = '') => `href="${base}${GUIDE_PAGES[file]}${anchor}"`,
  );
}
export function slugify(title: string): string {
  return title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}
