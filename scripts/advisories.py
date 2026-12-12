#!/usr/bin/env python3
"""Check name@version against security/advisories.json (offline)."""
import json,os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def vt(v): return tuple(int(x) for x in v.split("-")[0].split("."))
def in_range(v,rng):
    for part in rng.split(","):
        part=part.strip()
        for op in (">=","<=",">","<","="):
            if part.startswith(op):
                t=vt(part[len(op):]); c=(vt(v)>t)-(vt(v)<t)
                if not {">=":c>=0,"<=":c<=0,">":c>0,"<":c<0,"=":c==0}[op]: return False
                break
    return True
def check(name,version,path=None):
    data=json.load(open(path or os.path.join(ROOT,"security/advisories.json")))
    return [a for a in data.get("advisories",[]) if a["package"]==name and in_range(version,a["affected"])]
if __name__=="__main__":
    name,version=sys.argv[1].rsplit("@",1); hits=check(name,version)
    for a in hits: print("%s %s: %s fixed=%s %s"%(a["id"],a["severity"],a["summary"],a.get("fixed",""),a.get("url","")))
    print("advisories: %d match(es)"%len(hits)); sys.exit(1 if hits else 0)
