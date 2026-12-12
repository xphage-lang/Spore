# Registry features: adapted, not copied

Central registries (crates.io/docs.rs, npm, PyPI) run servers,
accounts and databases. Spore deliberately does not: the index
is a git repository, packages live in publishers' repositories,
and the website is static files regenerated on merge. Features
are therefore adopted only where they can be rebuilt honestly
on that architecture — generated from the index and the pinned
source trees, never from a central service we do not run.

## Adapted and live

- **README on the package page** — fetched at regeneration from
  the publisher's repository at the pinned commit (any git
  host), rendered on the overview. No copy stored in the index.
- **Documentation tab** — declared docs pages fetched and
  rendered the same way, plus an **API index**: public pulse and
  forge signatures extracted from the pinned `src/*.xh` tree.
  This is the decentralised analogue of docs.rs; the written
  API reference stays authoritative until the compiler can emit
  structured doc comments.
- **Download counts** — always displayed; read live from the
  publisher's host (GitHub/GitLab/Gitea APIs) or a declared
  `stats_url`. Unknown shows `—`, never an invented number,
  and there is no fake daily chart: hosts do not expose daily
  series, so none is drawn.
- **Keyword browse** — `/keywords.html` and per-keyword pages,
  generated from manifest keywords. No imposed category
  taxonomy: publishers describe their own packages.
- **Dependencies and reverse dependencies** — computed at
  regeneration from each pinned `xpm.toml`, shown in the
  sidebar ("Dependencies" / "Used by"). Real data, no server.
- **Badges** — static SVG per package at
  `/badges/<name>.svg`, regenerated with the site; embed
  snippet on every package page. No badge service, no tracking.
- **Machine-readable summary** — `/index.json`, a static file
  regenerated with the site (the decentralised analogue of a
  summary API). The authoritative index remains
  `packages/*.toml` in git, which `xpm` reads directly.
- **Search** — Pagefind over the generated pages, client-side.
- **Signed releases** — `xpm keygen` + `xpm publish` sign each
  version's canonical entry payload with Ed25519; XPM verifies
  before downloading, both registry validators verify
  cryptographically at the merge gate, and the site badge is
  checked at build time. Unsigned legacy entries stay honestly
  labelled; see `guides/signing-releases.md`.

## Deferred, with reasons

- **Accounts, owners, teams** — publishing is a reviewed pull
  request against the index; identity is the git host's. A
  Spore account system would re-centralise what the design
  keeps distributed.
- **Daily download charts** — no host exposes a daily series
  for release assets; drawing one would require a central
  counting server (or fabrication). Revisit only if a
  decentralised counting method appears.
- **Category taxonomy** — crates.io-style curated categories
  need central curation. Keywords cover discovery now; a
  taxonomy can be layered later as index data if the ecosystem
  wants one.
- **Full docs.rs-style type documentation** — needs the
  compiler to emit structured documentation (doc comments,
  types, examples) as data. The extracted API index is the
  honest interim step.
- **Features/flags, crate size, build status** — XPhage has no
  feature-flag system yet; size and CI status live on the
  publisher's host and are linked, not mirrored.
