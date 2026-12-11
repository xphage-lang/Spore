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
export interface PkgDocs { commit: string; readme: string | null; pages: DocPage[];
  dependencies?: { name: string; requirement: string }[]; api?: ApiEntry[] }
export function reverseDependencies(name: string): string[] {
  return Object.entries(data as Record<string, PkgDocs>)
    .filter(([, d]) => (d.dependencies ?? []).some(dep => dep.name === name))
    .map(([n]) => n).sort();
}

export function docsFor(name: string): PkgDocs | null {
  return (data as Record<string, PkgDocs>)[name] ?? null;
}
export function renderMarkdown(md: string): string {
  return micromark(md, { extensions: [gfm()], htmlExtensions: [gfmHtml()] });
}
export function slugify(title: string): string {
  return title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}
