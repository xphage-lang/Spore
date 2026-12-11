import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { parse } from 'smol-toml';

export interface Version { version:string; tag?:string; commit:string; docs_commit?:string; sha256:string; xphage_min?:string; yanked?:boolean; yanked_reason?:string }
export interface Pkg {
  name:string; description:string; repository:string; publisher?:string; license:string;
  keywords?:string[]; homepage?:string; trust_level?:string; stats_url?:string;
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
export function downloadsKey(p:Pkg):string|null{
  // A declared stats endpoint wins: it is the publisher's own
  // count for hosts whose API the site cannot read (guide:
  // guides/self-hosted-download-counts.md). Otherwise the host
  // API key; generic hosts resolve to null counts -> shown as —.
  if(p.stats_url) return 'stats:'+p.stats_url;
  return parseRepo(p.repository)?.dlKey ?? null;
}

// Any git host: see parseRepo above.
