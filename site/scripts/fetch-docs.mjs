// Build-time documentation fetch (ecosystem spec section 7).
//
// On every site regeneration this fetches each package's README
// and declared docs pages from the publisher's own git repository
// at the exact commit pinned in the registry entry
// (docs_commit, falling back to the release commit), and writes
// them to src/generated/docs.json for the Astro build to render.
//
// Nothing fetched here is stored in the registry repository:
// src/generated/ is gitignored, and the registry keeps only the
// sparse index (packages/*.toml). The generated HTML in docs/
// is the published website, regenerated from source each time.
//
// Any git host works: the primary path is plain `git fetch` of
// the pinned commit (GitHub, GitLab, Codeberg/Gitea/Forgejo and
// self-hosted servers alike). If a host refuses fetching by SHA,
// raw-file URLs for known hosts are tried as a fallback. If both
// fail the package simply renders without fetched docs and the
// site links out to the repository instead -- the build never
// fails because one publisher's host is unreachable.
import { readdirSync, readFileSync, writeFileSync, mkdirSync, existsSync, rmSync } from 'node:fs';
import { join, dirname, posix } from 'node:path';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { parse } from 'smol-toml';

const root = process.cwd();
const pkgDir = join(root, '..', 'packages');
const outDir = join(root, 'src', 'generated');
const MAX_BYTES = 512 * 1024; // per file; docs, not datasets

function parseRepo(r) {
  let s = (r || '').trim().replace(/\/$/, '').replace(/\.git$/, '');
  const scp = s.match(/^(?:[^@\/:]+)@([^\/:]+):(.+)$/);
  const url = s.match(/^(?:https?|git|ssh):\/\/(?:[^@\/]+@)?([^\/:]+)(?::\d+)?\/(.+)$/);
  let host, path;
  if (scp) { host = scp[1]; path = scp[2]; }
  else if (url) { host = url[1]; path = url[2]; }
  else return null;
  path = path.replace(/^\/+/, '').replace(/\/$/, '').replace(/\.git$/, '');
  const h = host.toLowerCase();
  const platform = h === 'github.com' ? 'github'
    : (h === 'gitlab.com' || h.includes('gitlab')) ? 'gitlab'
    : (h === 'codeberg.org' || h.includes('gitea') || h.includes('forgejo')) ? 'gitea'
    : 'generic';
  return { host, path, platform, web: `https://${host}/${path}` };
}
function blobUrl(info, commit, file) {
  if (!info) return null;
  if (info.platform === 'gitlab') return `${info.web}/-/blob/${commit}/${file}`;
  if (info.platform === 'github') return `${info.web}/blob/${commit}/${file}`;
  if (info.platform === 'gitea') return `${info.web}/src/commit/${commit}/${file}`;
  return null;
}
function rawUrl(info, commit, file) {
  if (!info) return null;
  if (info.platform === 'github') return `https://raw.githubusercontent.com/${info.path}/${commit}/${file}`;
  if (info.platform === 'gitlab') return `${info.web}/-/raw/${commit}/${file}`;
  if (info.platform === 'gitea') return `${info.web}/raw/commit/${commit}/${file}`;
  return null;
}
// Rewrite relative links/images in fetched markdown so they keep
// working on the registry site: files point at the publisher's
// blob view at the pinned commit, images at the raw file.
function rewriteLinks(md, info, commit, fileDir) {
  return md.replace(/(!?\[[^\]]*\]\()([^)\s]+)((?:\s+"[^"]*")?\))/g, (m, pre, href, post) => {
    if (/^(https?:|mailto:|#|\/)/.test(href)) return m;
    const [target, anchor] = href.split('#');
    if (!target) return m;
    const resolved = posix.normalize(posix.join(fileDir, target));
    if (resolved.startsWith('..')) return m;
    const isImg = pre.startsWith('!');
    const url = isImg ? rawUrl(info, commit, resolved) : blobUrl(info, commit, resolved);
    return url ? `${pre}${url}${anchor ? '#' + anchor : ''}${post}` : m;
  });
}
function gitFetchFiles(repo, commit, files) {
  const dir = join(tmpdir(), `spore-docs-${process.pid}-${Math.random().toString(36).slice(2)}`);
  try {
    mkdirSync(dir, { recursive: true });
    const git = (args) => execFileSync('git', args, { cwd: dir, stdio: 'pipe', timeout: 60000 });
    git(['init', '-q']);
    git(['remote', 'add', 'origin', repo]);
    try {
      git(['fetch', '-q', '--depth', '1', 'origin', commit]);
    } catch {
      // Host refuses fetch-by-SHA: full clone, then check the pin.
      git(['fetch', '-q', 'origin']);
    }
    git(['checkout', '-q', commit]);
    const out = {};
    // docs.rs-style API index, adapted: extract public pulse/forge
    // signatures from the pinned source tree. Internal helpers
    // (name containing 'x_' after the package prefix) are skipped.
    try {
      const tree = execFileSync('git', ['ls-tree', '-r', '--name-only', commit],
        { cwd: dir, encoding: 'utf8', timeout: 30000 }).split('\n');
      const api = [];
      for (const f of tree.filter(f => f.startsWith('src/') && f.endsWith('.xh'))) {
        const text = readFileSync(join(dir, f), 'utf8');
        for (const line of text.split('\n')) {
          const m = line.match(/^(pulse\s+([A-Za-z_]\w*)\s*\([^)]*\)(?:\s*->\s*[^{]+)?|forge\s+([A-Za-z_]\w*))\s*\{/);
          if (!m) continue;
          const name = m[2] || m[3];
          if (/^[a-z]+x_/.test(name)) continue;
          api.push({ file: f, signature: m[1].trim() });
        }
      }
      out['__api'] = JSON.stringify(api);
    } catch { /* API index is best-effort */ }
    for (const f of files) {
      const p = join(dir, f);
      if (existsSync(p)) {
        const text = readFileSync(p, 'utf8');
        if (text.length <= MAX_BYTES) out[f] = text;
      }
    }
    return out;
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
async function rawFetchFiles(info, commit, files) {
  const out = {};
  for (const f of files) {
    const url = rawUrl(info, commit, f);
    if (!url) continue;
    try {
      const r = await fetch(url, { signal: AbortSignal.timeout(20000) });
      if (r.ok) {
        const text = await r.text();
        if (text.length <= MAX_BYTES) out[f] = text;
      }
    } catch { /* fall through: package renders without docs */ }
  }
  return out;
}
function cmpVer(a, b) {
  const pa = a.split('.').map(Number), pb = b.split('.').map(Number);
  for (let i = 0; i < 3; i++) if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
  return 0;
}

const result = {};
const entries = existsSync(pkgDir)
  ? readdirSync(pkgDir).filter(f => f.endsWith('.toml')).sort() : [];
for (const file of entries) {
  const raw = parse(readFileSync(join(pkgDir, file), 'utf8'));
  const p = raw.package;
  const versions = raw.versions ?? [];
  const ok = versions.filter(v => !v.yanked);
  const latest = [...(ok.length ? ok : versions)].sort((x, y) => cmpVer(y.version, x.version))[0];
  if (!latest) continue;
  // Every published version gets its own overview/docs pages, so
  // fetch README + docs at EACH version's pinned commit, not
  // only the latest -- old-version docs must stay readable.
  const byVersion = {};
  for (const ver of [...versions].sort((x, y) => cmpVer(y.version, x.version))) {
  const commit = ver.docs_commit || ver.commit;
  const docsPath = (raw.docs?.path ?? 'docs/').replace(/\/?$/, '/');
  const pages = [...(raw.docs?.pages ?? [])].sort((a, b) => (a.order ?? 99) - (b.order ?? 99));
  const wanted = ['README.md', 'xpm.toml', ...pages.map(pg => docsPath + pg.file)];
  const info = parseRepo(p.repository);
  let files = {};
  try {
    files = gitFetchFiles(p.repository, commit, wanted);
  } catch (e) {
    console.warn(`[fetch-docs] ${p.name}: git fetch failed (${e.message.split('\n')[0]}), trying raw URLs`);
  }
  if (!Object.keys(files).length) files = await rawFetchFiles(info, commit, wanted);
  const entry = { version: ver.version, commit, readme: null, pages: [], dependencies: [], api: [] };
  if (files['__api']) { try { entry.api = JSON.parse(files['__api']); } catch {} }
  if (files['xpm.toml']) {
    try {
      const manifest = parse(files['xpm.toml']);
      const deps = manifest.dependencies ?? {};
      entry.dependencies = Object.entries(deps).map(([name, v]) =>
        ({ name, requirement: typeof v === 'string' ? v : (v.version ?? '') }));
    } catch { /* manifest parse is best-effort */ }
  }
  if (files['README.md']) entry.readme = rewriteLinks(files['README.md'], info, commit, '.');
  for (const pg of pages) {
    const text = files[docsPath + pg.file];
    if (text) entry.pages.push({
      title: pg.title, file: pg.file,
      markdown: rewriteLinks(text, info, commit, dirname(docsPath + pg.file)),
    });
  }
  byVersion[ver.version] = entry;
  console.log(`[fetch-docs] ${p.name} ${ver.version}@${commit.slice(0, 10)}: README ${entry.readme ? 'yes' : 'no'}, ${entry.pages.length}/${pages.length} docs pages`);
  }
  // Top level stays the latest entry (existing consumers);
  // `versions` carries every release for per-version pages.
  result[p.name] = { ...byVersion[latest.version], versions: byVersion };
}
mkdirSync(outDir, { recursive: true });
writeFileSync(join(outDir, 'docs.json'), JSON.stringify(result));
console.log(`[fetch-docs] wrote src/generated/docs.json (${Object.keys(result).length} packages)`);
