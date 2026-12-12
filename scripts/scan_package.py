#!/usr/bin/env python3
"""Deterministic static scan of a package source tree. Never executes
code. Findings are review signals, not proof of malice/safety."""
import os,re,sys
RULES=[
 ("high","secret-harvest",r"(?i)(aws_secret|private[_-]?key|BEGIN .*PRIVATE KEY|\.ssh/id_)"),
 ("high","shell-exec",r"(?i)\b(os_exec|system|popen|exec[lvp]*)\s*\("),
 ("medium","network",r"(?i)\b(http_get|http_post|tcp_connect|udp_send|curl|wget)\b"),
 ("medium","dynamic-exec",r"(?i)\b(eval|exec)\s*\("),
 ("medium","obfuscation",r"(?i)(base64_decode|fromhex|\\x[0-9a-f]{2}(\\x[0-9a-f]{2}){8,})"),
 ("low","filesystem-write",r"(?i)\b(file_write|fs_write|remove_file|os_remove)\b"),
]
def scan(root):
    findings=[]
    for dp,_,files in os.walk(root):
        if ".git" in dp: continue
        for fn in files:
            path=os.path.join(dp,fn); rel=os.path.relpath(path,root)
            data=open(path,"rb").read()
            if b"\x00" in data[:8192]:
                findings.append(("medium","binary-artifact",rel,0)); continue
            try: text=data.decode("utf-8")
            except UnicodeDecodeError: continue
            for i,line in enumerate(text.splitlines(),1):
                for sev,name,pat in RULES:
                    if re.search(pat,line): findings.append((sev,name,rel,i))
    return findings
if __name__=="__main__":
    strict="--strict" in sys.argv; root=[a for a in sys.argv[1:] if not a.startswith("-")][0]
    f=scan(root)
    for sev,name,rel,i in f: print("%s %s %s:%d"%(sev,name,rel,i))
    print("scan: %d finding(s)"%len(f))
    sys.exit(1 if strict and any(s=="high" for s,_,_,_ in f) else 0)
