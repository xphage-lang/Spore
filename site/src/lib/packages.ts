import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { parse } from 'smol-toml';
import { createPublicKey, verify as cryptoVerify } from 'node:crypto';
import { execFileSync } from 'node:child_process';

export interface Version { version:string; tag?:string; commit:string; docs_commit?:string; sha256:string; xphage_min?:string; yanked?:boolean; yanked_reason?:string; public_key?:string; signature?:string }
export interface Pkg {
  name:string; description:string; repository:string; publisher?:string; license:string;
  keywords?:string[]; homepage?:string; trust_level?:string; stats_url?:string; pub_key?:string;
  docs?:{ path?:string; pages?:{title:string;file:string;order?:number}[] };
  versions:Version[];
}
const dir = join(process.cwd(), '..', 'packages');
export function loadPackages(): Pkg[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter(f=>f.endsWith('.toml')).sort().map(f=>{
    const raw:any = parse(readFileSync(join(dir,f),'utf8'));
    return { ...raw.package, docs: raw.docs, versions: raw.versions ?? [] } as Pkg;
  }).sort((a,b)=>a.name.localeCompare(b.name));
}
export function cmpVer(a:string,b:string){const pa=a.split('.').map(Number),pb=b.split('.').map(Number);for(let i=0;i<3;i++){if((pa[i]||0)!==(pb[i]||0))return (pa[i]||0)-(pb[i]||0)}return 0}
export function latest(p:Pkg):Version{const ok=p.versions.filter(v=>!v.yanked);const pool=ok.length?ok:p.versions;return [...pool].sort((x,y)=>cmpVer(y.version,x.version))[0]}
export function versionsDesc(p:Pkg){return [...p.versions].sort((x,y)=>cmpVer(y.version,x.version))}
export function repoBase(r:string){return r.replace(/\/$/,'').replace(/\.git$/,'')}


// --- Any-git-host support (ecosystem spec: Spore is git-based,
// not GitHub-based). A package repository may live on GitHub,
// GitLab (incl. subgroups and self-hosted), Codeberg/Gitea/
// Forgejo, or any other git host / self-hosted server, over
// https, ssh://, git:// or scp-style user@host:path URLs.
export type Platform = 'github'|'gitlab'|'gitea'|'generic';
export interface RepoInfo { host:string; path:string; web:string|null; platform:Platform; dlKey:string }
export function parseRepo(r:string):RepoInfo|null{
  let s=(r||'').trim().replace(/\/$/,'').replace(/\.git$/,'');
  if(!s) return null;
  let host='', path='';
  const scp=s.match(/^(?:[^@\/:]+)@([^\/:]+):(.+)$/);
  const url=s.match(/^(?:https?|git|ssh):\/\/(?:[^@\/]+@)?([^\/:]+)(?::\d+)?\/(.+)$/);
  if(scp){host=scp[1];path=scp[2]}
  else if(url){host=url[1];path=url[2]}
  else return null;
  path=path.replace(/^\/+/,'').replace(/\/$/,'').replace(/\.git$/,'');
  if(!host||!path) return null;
  const h=host.toLowerCase();
  const platform:Platform = h==='github.com' ? 'github'
    : (h==='gitlab.com'||h.includes('gitlab')) ? 'gitlab'
    : (h==='codeberg.org'||h.includes('gitea')||h.includes('forgejo')) ? 'gitea'
    : 'generic';
  return {host,path,web:`https://${host}/${path}`,platform,dlKey:`${platform}:${host}/${path}`};
}
export function repoWeb(p:Pkg):string|null{return parseRepo(p.repository)?.web ?? null}
export function commitUrl(p:Pkg,commit:string):string|null{
  const i=parseRepo(p.repository); if(!i?.web||!commit) return null;
  if(i.platform==='gitlab') return `${i.web}/-/commit/${commit}`;
  if(i.platform==='github'||i.platform==='gitea') return `${i.web}/commit/${commit}`;
  return null; // unknown host: don't fabricate a broken link
}
export function blobUrl(p:Pkg,commit:string,file:string):string|null{
  const i=parseRepo(p.repository); if(!i?.web||!commit) return null;
  if(i.platform==='gitlab') return `${i.web}/-/blob/${commit}/${file}`;
  if(i.platform==='github') return `${i.web}/blob/${commit}/${file}`;
  if(i.platform==='gitea') return `${i.web}/src/commit/${commit}/${file}`;
  return null;
}
// Source archive of one version at its pinned commit, served
// by the publisher's git host (Spore stores no copy). Null for
// unknown hosts: callers link to the repository instead of
// fabricating a download URL that may not exist.
export function archiveUrls(p:Pkg,commit:string):{zip:string;tar:string}|null{
  const i=parseRepo(p.repository); if(!i?.web||!commit) return null;
  if(i.platform==='github') return {
    zip:`https://codeload.github.com/${i.path}/zip/${commit}`,
    tar:`https://codeload.github.com/${i.path}/tar.gz/${commit}`};
  if(i.platform==='gitlab'){
    const name=i.path.split('/').pop();
    return {
      zip:`${i.web}/-/archive/${commit}/${name}-${commit}.zip`,
      tar:`${i.web}/-/archive/${commit}/${name}-${commit}.tar.gz`};}
  if(i.platform==='gitea') return {
    zip:`${i.web}/archive/${commit}.zip`,
    tar:`${i.web}/archive/${commit}.tar.gz`};
  return null;
}
export function downloadsKey(p:Pkg):string|null{
  // A declared stats endpoint wins: it is the publisher's own
  // count for hosts whose API the site cannot read (guide:
  // guides/self-hosted-download-counts.md). Otherwise the host
  // API key; generic hosts resolve to null counts -> shown as —.
  if(p.stats_url) return 'stats:'+p.stats_url;
  return parseRepo(p.repository)?.dlKey ?? null;
}

// Any git host: see parseRepo above.

// --- Ed25519 registry signatures (spec section 9) ---
// A version may carry public_key + signature signing the
// canonical payload below (byte-identical in XPM and both
// Spore validators). The site verifies cryptographically at
// build time with Node's built-in crypto, so the badge states
// a checked fact, not merely that fields are present:
//   'verified' -- signature present and valid for this entry
//   'invalid'  -- signature present but does NOT verify
//                 (the validator gate should have caught it;
//                 shown loudly rather than hidden)
//   'unsigned' -- no signature (legacy entries published
//                 before signing; honest migration state)
export type SignatureState = 'verified'|'invalid'|'unsigned';
function edHex(v:string|undefined, n:number):string|null{
  if(!v || !v.startsWith('ed25519:')) return null;
  const h=v.slice('ed25519:'.length);
  return h.length===n && /^[0-9a-f]+$/.test(h) ? h : null;
}
export function signatureState(p:Pkg, v:Version):SignatureState{
  const keyHex=edHex(v.public_key ?? p.pub_key, 64);
  const sigHex=edHex(v.signature, 128);
  if(!v.signature && !v.public_key && !p.pub_key) return 'unsigned';
  if(!keyHex || !sigHex) return 'invalid';
  const payload=`spore-entry-v1\nname=${p.name}\nversion=${v.version}\nrepository=${p.repository}\ncommit=${v.commit}\nsha256=${v.sha256}\n`;
  try{
    const key=createPublicKey({key:{kty:'OKP',crv:'Ed25519',
      x:Buffer.from(keyHex,'hex').toString('base64url')},format:'jwk'});
    return cryptoVerify(null, Buffer.from(payload,'utf8'), key,
      Buffer.from(sigHex,'hex')) ? 'verified' : 'invalid';
  }catch{ return 'invalid'; }
}
export function signatureLabel(state:SignatureState):string{
  return state==='verified' ? 'signed (Ed25519 verified)'
    : state==='invalid' ? 'signature INVALID'
    : 'unsigned';
}


// Date each package first entered the registry, from the index
// repository history (first commit that added packages/<name>.toml).
// Returns name -> ISO date; empty when history is unavailable
// (e.g. a shallow checkout), so callers can fall back gracefully.
export function addedDates(): Map<string,string> {
  const out = new Map<string,string>();
  try {
    const log = execFileSync('git', ['-C', join(process.cwd(),'..'), 'log',
      '--diff-filter=A', '--format=%cI', '--name-only', '--', 'packages/'],
      { encoding:'utf8', stdio:['ignore','pipe','ignore'] });
    let date = '';
    for (const line of log.split('\n')) {
      const t = line.trim();
      if (/^\d{4}-\d{2}-\d{2}T/.test(t)) date = t;
      const m = t.match(/^packages\/(.+)\.toml$/);
      // git log is newest-first; keep overwriting so the earliest
      // add wins if a file was ever removed and re-added.
      if (m && date) out.set(m[1], date);
    }
  } catch { /* no history: empty map */ }
  return out;
}


// Publishing date of every version: the date that version first
// appeared in the registry index history. Returns
// name -> version -> ISO date; empty when history is unavailable.
export function publishedDates(): Map<string, Map<string,string>> {
  const out = new Map<string, Map<string,string>>();
  try {
    const log = execFileSync('git', ['-C', join(process.cwd(),'..'), 'log',
      '--reverse', '--format=%cI', '-p', '-U0', '--', 'packages/'],
      { encoding:'utf8', maxBuffer: 64*1024*1024, stdio:['ignore','pipe','ignore'] });
    let date = '', pkg = '';
    for (const line of log.split('\n')) {
      if (/^\d{4}-\d{2}-\d{2}T/.test(line)) { date = line.trim(); continue; }
      const f = line.match(/^\+\+\+ b\/packages\/(.+)\.toml$/);
      if (f) { pkg = f[1]; continue; }
      const v = line.match(/^\+version\s*=\s*"([^"]+)"/);
      if (v && pkg && date) {
        if (!out.has(pkg)) out.set(pkg, new Map());
        if (!out.get(pkg)!.has(v[1])) out.get(pkg)!.set(v[1], date);
      }
    }
  } catch { /* no history: empty map */ }
  return out;
}
export function formatDate(iso:string|undefined): string|null {
  if (!iso) return null;
  return new Date(iso).toLocaleDateString('en-GB',
    { day:'numeric', month:'short', year:'numeric', timeZone:'UTC' });
}
