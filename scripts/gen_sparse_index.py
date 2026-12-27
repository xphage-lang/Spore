#!/usr/bin/env python3
"""Generate the Spore sparse index tree (`sparse/`).

The canonical registry entries stay in `packages/<name>.toml`
(one TOML file per package, reviewed and merged by hand).
This script mirrors them into a sharded tree modelled on the
crates.io sparse index layout (studied from the rust-lang
crates.io / cargo sources; implemented here from scratch):

    1-char name    sparse/1/<name>.toml
    2-char name    sparse/2/<name>.toml
    3-char name    sparse/3/<first>/<name>.toml
    4+ char name   sparse/<first2>/<next2>/<name>.toml

plus `sparse/config.json` (format marker), byte-identical
copies of the security files XPM consults during resolution
(`sparse/security/revocations.json`, `advisories.json`), and
byte-identical copies of the publisher registry records
(`sparse/publishers/<id>.toml`, from `publishers/<id>.toml`)
so a sparse consumer can verify mandatory signing against
the registered publisher key without cloning the index.

Why: XPM used to clone this whole repository to read one
entry. With the sparse tree it fetches exactly one small file
over HTTPS (raw.githubusercontent.com) per package, so index
cost stays O(1) as the registry grows. Entry files are
byte-identical copies, so Ed25519 signatures over the entry
payload verify exactly as before.

Regeneration is automated: .github/workflows/sparse-index.yml
runs this script on every push to main that touches
packages/ or security/ and commits the result back. Run it
by hand after editing an entry locally:

    python3 scripts/gen_sparse_index.py           # write
    python3 scripts/gen_sparse_index.py --check   # verify only

Exit codes: 0 = generated / fresh, 1 = stale (--check),
2 = index root not found.
"""

import json
import os
import shutil
import sys

SECURITY_FILES = ("revocations.json", "advisories.json")
CONFIG = {
    "index-format": 1,
    "entry": "sparse/{shard}/{name}.toml",
    "publisher": "sparse/publishers/{id}.toml",
    "security": "sparse/security/{file}",
}


def shard_parts(name):
    """crates.io-style shard path parts for a package name."""
    n = name.lower()
    if len(n) == 1:
        return ["1"]
    if len(n) == 2:
        return ["2"]
    if len(n) == 3:
        return ["3", n[0]]
    return [n[0:2], n[2:4]]


def sparse_relpath(name):
    return os.path.join("sparse", *shard_parts(name), name + ".toml")


def expected_files(root):
    """Map of sparse-relative path -> source bytes."""
    out = {}
    pkg_dir = os.path.join(root, "packages")
    for fn in sorted(os.listdir(pkg_dir)):
        if not fn.endswith(".toml"):
            continue
        name = fn[: -len(".toml")]
        with open(os.path.join(pkg_dir, fn), "rb") as f:
            out[sparse_relpath(name)] = f.read()
    pub_dir = os.path.join(root, "publishers")
    if os.path.isdir(pub_dir):
        for fn in sorted(os.listdir(pub_dir)):
            if not fn.endswith(".toml"):
                continue
            with open(os.path.join(pub_dir, fn), "rb") as f:
                out[os.path.join("sparse", "publishers", fn)] = f.read()
    for fn in SECURITY_FILES:
        src = os.path.join(root, "security", fn)
        if os.path.isfile(src):
            with open(src, "rb") as f:
                out[os.path.join("sparse", "security", fn)] = f.read()
    out[os.path.join("sparse", "config.json")] = (
        json.dumps(CONFIG, indent=2, sort_keys=True) + "\n"
    ).encode()
    return out


def actual_files(root):
    out = {}
    sparse_dir = os.path.join(root, "sparse")
    for dirpath, _dirnames, filenames in os.walk(sparse_dir):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root)
            with open(full, "rb") as f:
                out[rel] = f.read()
    return out


def main(argv):
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    root = args[0] if args else "."
    if not os.path.isdir(os.path.join(root, "packages")):
        print(f"gen_sparse_index: no packages/ under {root}", file=sys.stderr)
        return 2
    expected = expected_files(root)
    if check:
        actual = actual_files(root)
        stale = sorted(
            p for p in set(expected) | set(actual)
            if expected.get(p) != actual.get(p)
        )
        if stale:
            print("sparse index is stale; run scripts/gen_sparse_index.py:")
            for p in stale:
                print(f"  {p}")
            return 1
        print(f"sparse index fresh ({len(expected)} files)")
        return 0
    sparse_dir = os.path.join(root, "sparse")
    if os.path.isdir(sparse_dir):
        shutil.rmtree(sparse_dir)
    for rel, data in sorted(expected.items()):
        dest = os.path.join(root, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)
    print(f"sparse index generated ({len(expected)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
