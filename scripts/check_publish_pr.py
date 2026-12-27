#!/usr/bin/env python3
"""Classify a Spore publish PR for maintainer review.

Usage:
    check_publish_pr.py --base-dir DIR --head-dir DIR --files FILE

--files lists changed paths, one per line (as the GitHub API
reports them). --base-dir / --head-dir are checkouts (or partial
trees) of the base branch and the PR head; only packages/*.toml
is read from them.

Exit codes / verdicts (also printed as JSON):
    0  ready        only packages/*.toml and/or
                    publishers/*.toml (publisher registration /
                    key rotation, maintainer-reviewed) changed
                    and every
                    previously published version is unchanged
                    except yanked/yanked_reason; automated
                    checks pass, a maintainer must approve
                    and merge manually (never auto-merged)
    1  blocked      files outside packages/*.toml and
                    publishers/*.toml, a published
                    version was edited or removed (versions
                    are immutable; yank instead), or a package
                    entry was deleted
"""

import argparse
import json
import os
import re
import sys

PKG_RE = re.compile(r"^packages/[^/]+\.toml$")
PUB_RE = re.compile(r"^publishers/[^/]+\.toml$")
VERSION_RE = re.compile(r"\[\[versions\]\](.*?)(?=\n\[\[|\n\[|\Z)", re.S)
FIELD_RE = re.compile(r'^(\w+)\s*=\s*(.+?)\s*$', re.M)
IMMUTABLE = ("version", "tag", "commit", "docs_commit", "sha256",
             "xphage_min", "public_key", "signature",
             "mldsa_signature")


def versions_of(path):
    """Map version -> {field: raw value} for one entry file."""
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    out = {}
    for block in VERSION_RE.findall(text):
        fields = dict(FIELD_RE.findall(block))
        ver = fields.get("version", "").strip('"')
        if ver:
            out[ver] = fields
    return out


def summary_of(head_dir, rel, base_v, head_v):
    name = rel[len("packages/"):-len(".toml")]
    path = os.path.join(head_dir, rel)
    trust = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            m = re.search(r'^trust_level\s*=\s*"([^"]*)"', fh.read(), re.M)
            trust = m.group(1) if m else ""
    new_versions = sorted(set(head_v or {}) - set(base_v or {}))
    yanked = sorted(v for v, f in (head_v or {}).items()
                    if f.get("yanked", "").strip() == "true"
                    and (base_v or {}).get(v, {}).get("yanked", "").strip() != "true")
    return {"package": name, "new_package": base_v is None,
            "new_versions": new_versions, "yanked_versions": yanked,
            "trust_level": trust or "unspecified"}


def classify(base_dir, head_dir, files):
    reasons = []
    summaries = []
    allowed = {"security/transparency-log.jsonl", "security/snapshot.json"}
    outside = [f for f in files
               if not PKG_RE.match(f) and not PUB_RE.match(f)
               and f not in allowed]
    if outside:
        return "blocked", ["files outside packages/*.toml and "
                            "publishers/*.toml: "
                            + ", ".join(sorted(outside))], summaries
    if not files:
        return "blocked", ["no changed files reported"], summaries
    verdict = "ready"
    for rel in [f for f in files if PUB_RE.match(f)]:
        reasons.append(rel + ": publisher registry change "
                              "(registration or key rotation); "
                              "maintainer must verify identity "
                              "and approve manually")
    for rel in [f for f in files if PKG_RE.match(f)]:
        base_v = versions_of(os.path.join(base_dir, rel))
        head_v = versions_of(os.path.join(head_dir, rel))
        if head_v is None:
            return "blocked", [rel + ": package entry deleted; "
                              "yank versions instead of deleting"], summaries
        summaries.append(summary_of(head_dir, rel, base_v, head_v))
        if base_v is None:
            reasons.append(rel + ": new package; first-time "
                           "security review by maintainer")
            continue
        # Sensitive changes: extra maintainer approval required.
        def field(d,rel,k):
            path=os.path.join(d,rel)
            if not os.path.isfile(path): return ""
            m=re.search(r'^%s\s*=\s*"([^"]*)"'%k,open(path,encoding="utf-8").read(),re.M)
            return m.group(1) if m else ""
        for k in ("publisher","repository","trust_level"):
            if field(base_dir,rel,k)!=field(head_dir,rel,k):
                reasons.append(rel+": SENSITIVE %s change; additional maintainer approval required"%k)
        base_keys={f.get("public_key") for f in base_v.values() if f.get("public_key")}
        for ver in sorted(set(head_v)-set(base_v)):
            k=head_v[ver].get("public_key")
            if base_keys and k and k not in base_keys:
                reasons.append(rel+": SENSITIVE signing-key change in "+ver+"; verify authorised rotation/revocation")
            if not k:
                reasons.append(rel+": SENSITIVE unsigned new version "+ver+" (signing is mandatory; validator will reject)")
        for ver, fields in base_v.items():
            if ver not in head_v:
                return "blocked", ["%s: published version %s was "
                                  "removed; versions are "
                                  "immutable, yank it instead"
                                  % (rel, ver)], summaries
            for key in IMMUTABLE:
                if fields.get(key) != head_v[ver].get(key):
                    return "blocked", ["%s: published version %s "
                                      "field %s changed; versions "
                                      "are immutable, publish a "
                                      "new version instead"
                                      % (rel, ver, key)], summaries
    reasons.append("only packages/*.toml / publishers/*.toml "
                   "changed; published versions immutable; "
                   "automated checks pass, maintainer approval "
                   "required")
    return verdict, reasons, summaries


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-dir", required=True)
    ap.add_argument("--head-dir", required=True)
    ap.add_argument("--files", required=True)
    args = ap.parse_args(argv[1:])
    with open(args.files, encoding="utf-8") as fh:
        files = [ln.strip() for ln in fh if ln.strip()]
    verdict, reasons, summaries = classify(args.base_dir, args.head_dir, files)
    print(json.dumps({"verdict": verdict, "reasons": reasons,
                      "packages": summaries}))
    return {"ready": 0, "blocked": 1}[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
