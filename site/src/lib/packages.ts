import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { parse } from 'smol-toml';

export interface Version { version:string; tag?:string; commit:string; docs_commit?:string; sha256:string; xphage_min?:string; yanked?:boolean; yanked_reason?:string }
export interface Pkg {
  name:string; description:string; repository:string; publisher?:string; license:string;
  keywords?:string[]; homepage?:string; trust_level?:string;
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

export function githubRepo(p:Pkg):string|null{const m=repoBase(p.repository).match(/^https?:\/\/github\.com\/([^\/]+)\/([^\/]+)$/);return m?`${m[1]}/${m[2]}`:null}
