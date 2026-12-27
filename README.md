![Spore — the XPhage Package Registry](assets/spore-banner-readme.png)

# Spore — the XPhage Package Registry

[![Index validation](https://github.com/xphage-lang/Spore/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/xphage-lang/Spore/actions/workflows/validate.yml)
[![Website](https://github.com/xphage-lang/Spore/actions/workflows/pages.yml/badge.svg?branch=main)](https://xphage-lang.github.io/Spore)
[![License](https://img.shields.io/badge/license-AGPL--3.0-00B8D4?style=flat)](LICENSE)
[![Index data](https://img.shields.io/badge/index%20data-CC0-6C63FF?style=flat)](LICENSE-DATA)
[![Written in XPhage](https://img.shields.io/badge/written%20in-XPhage-E040FB?style=flat)](https://github.com/xphage-lang/XPhage)

Spore is the registry for the [XPhage](https://github.com/xphage-lang/XPhage)
programming language: a **sparse index** — one TOML file per package in a
git repository — plus the tooling that validates the index and generates
its discovery website. It is the second of the three ecosystem tools
(XPM → Spore → xforge) and its tools are **written in XPhage itself**.

> Status: **v0.1.0** — minimum viable, matching the first stable compiler
> release and XPM v0.1.0. See *Limitations* for what is deliberately not
> here yet.

## The three layers (ecosystem specification, Part I)

```
Layer 1 — Package Distribution
  Source code lives in publishers' own git repositories. Spore
  never stores code.

Layer 2 — Registry Index (this repository)
  packages/<name>.toml — name → repository, versions, commit
  pins and SHA-256 checksums. Consumed by `xpm` as a git
  repository; no API server, no database.

Layer 3 — Discovery Website
  Static HTML generated from Layer 2 into docs/, served by
  GitHub Pages. Entirely optional for the system to function:
  `xpm add` never touches it.
```

All XPhage ecosystem repositories live under the GitHub organisation
**`xphage-lang`**: `XPhage` (compiler), `XPM` (package manager), `Spore`
(this registry), `xforge` (toolchain manager). Web content is hosted
with **GitHub Pages, without a custom domain**, so this registry's
website is:

**https://xphage-lang.github.io/Spore**

(The specification was written against `spore.xphage.dev`; no domain
exists, and the Pages URL above is the honest current equivalent. The
index itself is consumed from the git repository —
`https://github.com/xphage-lang/Spore`, XPM's default registry — never
via the website.)


## Any git platform

Spore is **git-based, not GitHub-based** (ecosystem
specification). A package's `repository` may live on GitHub,
GitLab (including subgroups), Codeberg/Gitea/Forgejo, or any
self-hosted git server, over `https://`, `ssh://`, `git://` or
scp-style `user@host:path` URLs — XPM clones it with plain git
and verifies the commit pin and checksum the same way. The
index itself is likewise just a git repository: the default
index is hosted on GitHub, but `XPM_INDEX` / `--index` /
`[registries] default` may point at any git URL or local path,
so a private or self-hosted registry needs no GitHub account.
On the website, each package's README and declared
documentation pages are fetched at site-regeneration time from
the publisher's repository at the pinned commit (plain
`git fetch`, any host) and rendered on the package pages;
fetched copies are never stored in this repository. Commit and
documentation links use each host's own URL scheme. Download
counts are shown where available and as an em dash where not —
never a fabricated number. Only this repository's own CI and
website hosting currently run on GitHub; that is hosting, not
a protocol requirement.

## Repository layout

```
packages/            the index: one <name>.toml per package (canonical)
publishers/          publisher registry: one self-signed
                     <id>.toml identity record per publisher;
                     signing is mandatory and every version key
                     must match the registered key
sparse/              generated sharded mirror of packages/ (see below)
docs/                the generated discovery website (GitHub Pages source)
tools/               the registry tools, in XPhage:
  validate.xp          the index validator (the CI gate)
  gensite.xp           the website generator
  spore_toml.xh        a strict TOML parser with error reporting
  spore_index.xh       the entry schema + validation rules (shared)
  spore_util.xh        small shared helpers
scripts/
  validate_package.py  the validator's Python mirror, for CI (see below)
  gen_sparse_index.py  regenerates sparse/ from packages/ + security/
examples/
  example-package.toml a complete, clearly-marked example entry
tests/
  run_e2e.sh           the offline end-to-end suite
.github/workflows/
  validate.yml         the publishing gate (validation, read-only)
  review.yml           labels checked submissions, requests maintainer review
  pages.yml            regenerates docs/ when the index changes
  sparse-index.yml     regenerates sparse/ when the index changes
spore                  launcher: builds the tools on first use, then
                       dispatches `./spore validate` / `./spore gensite`
```

The specification prescribes **no index-level metadata file** beyond
`packages/*.toml` — the sparse index is self-describing — so this
repository adds none.

## Sparse index (`sparse/`)

`sparse/` is a generated, sharded mirror of the canonical
`packages/*.toml` entries, modelled on the crates.io sparse index
layout (studied from the rust-lang crates.io/cargo sources;
implemented here from scratch):

```
1-char name    sparse/1/<name>.toml
2-char name    sparse/2/<name>.toml
3-char name    sparse/3/<first>/<name>.toml
4+ char name   sparse/<first2>/<next2>/<name>.toml
```

plus `sparse/config.json` (format marker) and byte-identical copies
of `security/revocations.json` / `security/advisories.json` under
`sparse/security/`. Entry files are byte-identical to
`packages/<name>.toml`, so Ed25519 entry signatures verify exactly
as before.

Why: XPM used to clone this whole repository to read one entry.
With the sparse tree, XPM (v0.1.8+) fetches exactly one small file
over HTTPS per package — index cost stays O(1) as the registry
grows, with no server to run. Publishers never edit `sparse/`:
their PR touches only `packages/*.toml`, and after the maintainer
merges, `.github/workflows/sparse-index.yml` regenerates `sparse/`
and commits it back. Older XPM versions keep working through the
git-clone path, and non-GitHub indexes keep using plain git.

## The index format

This is the format `xpm publish` writes and `xpm add` reads (ecosystem
specification §12, as implemented by XPM v0.1.0 — the XPM implementation
is the contract; this repository validates and renders it):

```toml
[package]
name        = "greeter"
description = "Demo greeting library"
repository  = "file:///path/to/greeter"
publisher   = "xpm-e2e"
license     = "MIT"
keywords    = []
trust_level = "community"

# An optional [docs] section is carried from the publisher's
# xpm.toml unchanged (specification section 7):
#
# [docs]
# path  = "docs/"
# pages = [ { title = "Getting Started", file = "getting-started.md", order = 1 } ]

[[versions]]
version     = "0.1.0"
tag         = "v0.1.0"
commit      = "41a32c22b6cce80b1dbd2fa30ac3680c888858a8"
docs_commit = "41a32c22b6cce80b1dbd2fa30ac3680c888858a8"
sha256      = "6d2fc7eb3817a890e4434593368a69fb57231edd8142f66c32b8ca4a8d6504d1"
xphage_min  = "0.1.0"
yanked      = false
```

Versions are pinned by **commit hash**, never by tag alone (§9), and
`sha256` is XPM's tree checksum of the package source at that commit.
A version may be **yanked** (§9) — `yanked = true` plus a mandatory
`yanked_reason` — which keeps it installable for projects already
locked to it but excludes it from new resolutions.

The index starts **empty**. Real entries are generated by XPM, never
hand-written; `examples/example-package.toml` exists only as a format
reference and test fixture.

## Publishing

```
publisher:  xpm publish            (validates, builds, checksums,
                                    writes packages/<name>.toml into
                                    a local index working copy)
publisher:  open a PR against this repository with that file
CI:         .github/workflows/validate.yml validates the entry
review:     .github/workflows/review.yml labels the PR
            ready-for-maintainer-review with a summary and
            requests maintainer review when checks pass;
            failures are labelled changes-requested with the
            reason in a PR comment. Nothing is auto-merged
            (deviation from spec section 5, by maintainer
            direction): the maintainer approves and merges
            manually, new packages after a first-time
            security review
site:       after merge, pages.yml regenerates docs/ so the
            package appears on the discovery site
```

Full publisher guide: [CONTRIBUTING.md](CONTRIBUTING.md).

Yanking a version today is a hand-made PR that sets `yanked = true`
and adds `yanked_reason` in the version's `[[versions]]` block; the
same validation gate applies. (An `xpm yank` command is on the XPM
roadmap, not in v0.1.0.)

## Validation

Two implementations of **one rule set** (the rules live in
`tools/spore_index.xh`; both tools are exercised against the same
fixtures by `tests/run_e2e.sh`):

| Implementation | Run it | For |
|---|---|---|
| XPhage (canonical) | `./spore validate [INDEX_DIR]` | maintainers, local checks, the `validate-xphage` CI job |
| Python mirror | `python3 scripts/validate_package.py [PATH...]` | the fast CI gate; any environment with Python 3 and no XPhage toolchain |

The specification's example workflow (§5) validates with a Python
script; the mirror keeps that property (zero dependencies, runs on any
runner) while the XPhage tool remains the canonical artifact of this
repository. The `validate` workflow runs **both**, so drift between
them fails CI.

Every `packages/*.toml` is checked for:

- **Strict TOML syntax** — the subset registry entries use (the
  parser in `tools/spore_toml.xh`): sections and `[[versions]]`
  blocks, strings with validated escapes, integers, booleans,
  arrays, inline tables. Duplicate keys, duplicate `[package]`
  sections, dotted keys, multi-line strings, dates and
  non-decimal integers are errors — `xpm publish` never emits
  them, and the gate keeps the index in exactly the shape XPM
  reads. (XPM's own reader is lenient by design; a gate must not
  be.)
- **Required fields** — `[package]`: `name`, `description`,
  `repository`, `license`; per `[[versions]]`: `version`,
  `commit`, `sha256`. At least one `[[versions]]` block.
- **Name agreement** — `[package] name` must equal the file name,
  and must satisfy XPM's package-name rule (a lowercase letter,
  then lowercase letters, digits, `-` or `_`).
- **Version well-formedness** — dotted numerics (1–3 components,
  optional leading `v`, optional `-prerelease`/`+build`), and
  **no duplicate versions** (compared after normalisation, so
  `1.0` and `1.0.0` collide, as they do in XPM's resolver).
- **Pins and checksums** — `commit` (and `docs_commit` when
  present) must be a full 40-character lowercase hex git hash;
  `sha256` must be 64 lowercase hex characters. (The gate checks
  *form*; XPM verifies the checksum against the fetched source
  tree at install time.)
- **Repository URLs** — `repository` (and `homepage` when
  present) must be a well-formed URL (`http`, `https`, `git`,
  `ssh` or `file` scheme, an `git@host:path` SSH remote, or an
  absolute local path — the form a local git remote takes, which
  XPM publishes verbatim).
- **Trust level** — when present, one of `official`, `verified`,
  `community`, `experimental` (§9).
- **Yanked versions** — `yanked` must be a boolean, and a yanked
  version must carry a non-empty `yanked_reason` (§9).
- **Signatures** — a version's `public_key` + `signature`
  (§9, `ed25519:<hex>`) must appear together, be well-formed,
  and *cryptographically verify* over the canonical payload
  (name, version, repository, commit, sha256). Signing is
  **mandatory**: every version must be signed by a publisher
  registered in `publishers/` whose registered key matches;
  unsigned or unregistered entries are rejected. An additive
  ML-DSA-65 leg (`mldsa_signature`, FIPS 204) must verify
  when present and fails loud without an ML-DSA verifier —
  see `guides/signing-releases.md`.
- **Closed schema** — unknown fields in `[package]` and
  `[[versions]]` are errors: the entry schema is exactly
  specification §12 (plus the §9 signing fields above).
  One deliberate exception: `[docs]` is copied verbatim from the
  publisher's manifest by XPM, so the gate type-checks its known
  fields (`path`, and `pages` entries with non-empty `title` /
  `file` and integer `order`) but does not close its key set.
- **Stray files** — anything in `packages/` that is not a
  `<name>.toml` entry (dotfiles excepted) is an error.

Errors are reported per file with line numbers
(`packages/greeter.toml: error: line 12: ...`). Exit codes: `0`
valid, `1` validation errors, `2` the index could not be read.

## The discovery website

The official site is built exactly as the specification's Layer 3
(§6) prescribes: **Astro** static generation + **Pagefind**
client-side fuzzy search, served free by **GitHub Pages** from
`docs/` — no backend, no database, no CDN, no paid service.

```sh
cd site
npm ci
npm run build   # Astro -> ../docs, then Pagefind indexes it
```

The site (`site/`) reads `packages/*.toml` at build time and emits
a branded home page (hero, live package count, Pagefind search,
package cards, install/publish guides, honest empty-registry state)
plus one page per package (install snippet with copy button,
metadata, trust level, keywords, documentation links pinned to the
release commit, and the full version table with commit pins,
checksums and yank status). Design follows the XPhage brand:
dark `#0D0D1A`, gradient `#6C63FF -> #E040FB -> #00E5FF`, the
phage logo, responsive layout, skip link, focus rings and
reduced-motion support.

**GitHub Pages setup** (one-time, in this repository's settings):
Settings → Pages → *Deploy from a branch* → branch `main`, folder
`/docs`. The `pages.yml` workflow rebuilds the site with
Astro + Pagefind on every index or site change and commits `docs/`;
no deploy action is needed.

`tools/gensite.xp` remains as a dependency-free fallback generator
(written in XPhage): `./spore gensite [INDEX_DIR] [OUT_DIR]` emits
the same branded design with a small client-side search script and
`index.json`, needing no Node toolchain. The Astro site is the
official one; the fallback keeps the registry browsable anywhere.

### Substitutions vs. the specification's Layer 3 (§6, §7)

- **Regenerated on merge, not nightly.** Strictly fresher, same
  cost. (The nightly statistics fetching of §8/§10 — download
  and star counts — is not implemented; no statistics are shown.)
- **Documentation pages are linked, not rendered.** §7 renders a
  publisher's `docs/` Markdown into the site at build time. That
  needs the generator to fetch publisher repositories at build
  time; v0.1.0 instead links each declared page at its pinned
  `docs_commit` in the publisher's own repository (GitHub-style
  `/blob/<commit>/<path>` URLs for web repositories), which
  preserves §7's per-version documentation pinning property.
- **No custom domain.** `xphage-lang.github.io/Spore`, per the
  hosting plan (the spec's `spore.xphage.dev` does not exist).
- **One added dependency:** `smol-toml` parses registry entries in
  the Astro build (the spec's stack needs a TOML reader; this is
  the smallest maintained one). Astro, Pagefind and smol-toml are
  pinned by `site/package-lock.json` and installed with `npm ci`
  in CI; nothing is vendored and the published site is plain
  static files.

## Tools: building and running

The tools are XPhage sources; the `./spore` launcher compiles them
into `bin/` on first use (and when sources change), following the
same pattern as XPM's launcher. Compiler discovery, first match wins:

1. `$SPORE_XPHAGE`
2. `$XPHAGE_HOME/build/llvm/xphage`, then `$XPHAGE_HOME/build/std/xphage`
3. `xphage` on `$PATH` (with `$XPHAGE_HOME` set, for `library/`)

```sh
export XPHAGE_HOME=/path/to/XPhage     # the compiler tree
./spore validate .                     # validate this index
./spore gensite .                      # regenerate docs/
./spore version | help
```

## Limitations (v0.1.0, honestly)

- **Signing is mandatory.** Ed25519 signing (spec §9): every
  version of every package must carry `public_key` +
  `signature` over the canonical entry payload, from a
  publisher registered in `publishers/` (self-signed identity
  record) with that exact key; both validators verify
  cryptographically and unsigned/unregistered entries cannot
  merge. An additive ML-DSA-65 leg (`mldsa_signature` per
  version, `mldsa_public_key` in the publisher record) must
  verify when present, failing loud where no ML-DSA
  implementation is available. The Python mirror enforces
  the publisher registry; the XPhage validator enforces
  mandatory signing (registry input not yet wired there).
  See `guides/signing-releases.md`.
- **Known XPM round-trip caveat (XPM-side follow-up, not fixable
  here):** when `xpm publish` adds a version to an existing entry,
  it rewrites the file from the fields it models. It does not
  model `yanked_reason` (or a `docs_commit` distinct from
  `commit`), so re-publishing a package whose entry contains a
  yanked version would drop the reason and the entry would then
  fail this validation. Until XPM preserves those fields on
  rewrite, yank *after* the final publish of a package, or restore
  the `yanked_reason` line in the publish PR. This is reported
  here precisely rather than worked around: weakening the
  §9 rule to accommodate it would defeat the gate.
- The validator checks checksum *form*, not content — it cannot
  recompute a package's tree checksum without fetching the
  publisher's repository. XPM performs that verification at
  `add`/install time.
- No download counts, star counts or other statistics (§8/§10 are
  future work), no client-side search, no rendered documentation
  (see substitutions above).
- Namespace/typosquatting defence remains, as the specification
  itself states (§9), an open problem: the gate rejects duplicate
  *files* and name/file mismatches, and trust levels give a human
  signal, but nothing here detects a deliberately similar name.

## Tests

```sh
XPHAGE_HOME=/path/to/XPhage tests/run_e2e.sh
```

Fully offline (local clones and `file://` remotes): the pristine
index validates; a local clone accepts a real `xpm publish` of a
demo package and re-validates; three corruptions (bad checksum,
missing field, duplicate version) plus a name/file mismatch are
rejected by **both** validators; the generated site contains the
demo package; and a fresh project adds the demo package from this
index via XPM and runs it. Prints PASS/FAIL per step and exits
non-zero on failure. Requires the XPM binary at
`~/workspace/xpm/bin/xpm` (override with `$SPORE_XPM_BIN`).

## License

Spore is an official project of AeonCoreX and part of the XPhage
ecosystem. The Spore tools in this repository (validator, site
generator, workflows) are free software, licensed under the GNU
Affero General Public License v3.0 (AGPL-3.0). See [LICENSE](LICENSE)
for the full text.

The package index metadata under `packages/` is dedicated to the
public domain under CC0 1.0 — see [LICENSE-DATA](LICENSE-DATA).
