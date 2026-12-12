#!/usr/bin/env python3
"""Append-only hash-chained transparency log for registry releases.
Each entry binds package/version/repository/commit/sha256/key.
`build` regenerates from packages/*.toml deterministically;
`verify` recomputes chain + Merkle root and compares snapshot.
Honest limit: this detects tampering vs the committed log; it is
not a witnessed transparency service without independent mirrors."""
import hashlib, json, os, re, sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def entries():
    out=[]
    for fn in sorted(os.listdir(os.path.join(ROOT,"packages"))):
        if not fn.endswith(".toml"): continue
        text=open(os.path.join(ROOT,"packages",fn),encoding="utf-8").read()
        name=fn[:-5]; repo=re.search(r'repository\s*=\s*"([^"]+)"',text).group(1)
        for block in re.split(r"\[\[versions\]\]",text)[1:]:
            g=lambda k:(re.search(k+r'\s*=\s*"([^"]+)"',block) or [None,""])[1]
            out.append({"package":name,"version":g("version"),"repository":repo,
              "commit":g("commit"),"sha256":g("sha256"),
              "public_key":g("public_key"),"yanked":bool(re.search(r'yanked\s*=\s*true',block))})
    return sorted(out,key=lambda e:(e["package"],e["version"]))
def chain(es):
    prev="0"*64; lines=[]
    for e in es:
        canon=json.dumps(e,sort_keys=True,separators=(",",":"))
        h=hashlib.sha256((prev+canon).encode()).hexdigest()
        lines.append(dict(e,prev=prev,entry_hash=h)); prev=h
    return lines,prev
def merkle(hashes):
    if not hashes: return "0"*64
    cur=[bytes.fromhex(h) for h in hashes]
    while len(cur)>1:
        cur=[hashlib.sha256(cur[i]+(cur[i+1] if i+1<len(cur) else cur[i])).digest() for i in range(0,len(cur),2)]
    return cur[0].hex()
def build():
    lines,head=chain(entries())
    with open(os.path.join(ROOT,"security/transparency-log.jsonl"),"w") as fh:
        for l in lines: fh.write(json.dumps(l,sort_keys=True)+"\n")
    snap={"entries":len(lines),"head":head,"merkle_root":merkle([l["entry_hash"] for l in lines])}
    json.dump(snap,open(os.path.join(ROOT,"security/snapshot.json"),"w"),indent=2)
    print(json.dumps(snap)); return 0
def verify():
    lines,head=chain(entries())
    stored=[json.loads(l) for l in open(os.path.join(ROOT,"security/transparency-log.jsonl")) if l.strip()]
    snap=json.load(open(os.path.join(ROOT,"security/snapshot.json")))
    ok = stored==lines and snap["head"]==head and snap["merkle_root"]==merkle([l["entry_hash"] for l in lines])
    print("transparency: %s (%d entries)"%("OK" if ok else "MISMATCH",len(lines)))
    return 0 if ok else 1
if __name__=="__main__":
    sys.exit(build() if len(sys.argv)>1 and sys.argv[1]=="build" else verify())
