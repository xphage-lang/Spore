# Changelog

All notable changes to Spore are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/) — see
[RELEASING.md](RELEASING.md) for how a release is cut.

**How this file is used:** entries go under `[Unreleased]` *as the work
happens*. At release time `scripts/cut-release.sh` extracts
`[Unreleased]` as the GitHub release body and, after publishing, moves
it under the new version heading. An empty `[Unreleased]` at release
time means nothing gets published.

## [Unreleased]

### Fixed

- Guide cross-links on the site: guides link to each other by
  repository filename, which 404'd on the website. The site
  renderer now rewrites those links to the guides' site pages,
  so the guide sources stay valid on GitHub and on the site.

### Security

- **Mandatory signing**: every version must carry an Ed25519
  `public_key` + `signature` from a publisher registered in
  `publishers/` (self-signed identity record, maintainer
  review, key must match). Unsigned versions and unregistered
  publishers are rejected by the validator; the 7 official
  packages' 0.1.0 versions are now signed. Additive
  post-quantum hybrid leg: `mldsa_signature` (ML-DSA-65,
  FIPS 204) against a registered `mldsa_public_key` must
  verify when present and fails loud without an ML-DSA
  implementation. Sparse index mirrors `publishers/`.

### Added

- Sparse index tree (`sparse/`): a generated, crates.io-style
  sharded mirror of `packages/*.toml` (plus `config.json` and
  the security files XPM consults), regenerated automatically
  by CI after every merge. XPM v0.1.8+ fetches one entry file
  over HTTPS instead of cloning the whole registry; entry
  bytes are identical, so signatures verify unchanged, and
  older XPM versions keep using the git-clone path.

### Added

- Security hardening: namespace protection (confusable-skeleton
  rejection, typosquat warnings, reserved names), signing-key
  revocation (`security/revocations.json`), SENSITIVE PR flags for
  key/publisher/repository/trust changes, hash-chained transparency
  log with Merkle snapshot, offline vulnerability advisories,
  deterministic static package scan, security tests in CI, and
  `SECURITY.md` (threat model, rotation/revocation, incident
  response, honest limits).

### Added

- Code tab: browser caching of the pinned-commit file tree and
  file contents (repeat visits skip the publisher host API),
  retry with backoff on rate-limit/server errors, a Retry
  button on load failure, and a floating Download file button
  beside Copy that saves exactly the selected file.

### Added

- Publisher identity guide (`guides/publisher-identity.md`,
  also on the site): username-only rule, repository-owner
  verification, common rejections and fixes.


### Changed

- Publisher identity is now strict: `[package].publisher` is
  required and must be a profile or organisation username
  (letters, digits, `-`, `_` or `.`; no spaces). Personal or
  organisation display names are rejected by both validators,
  and the username must match the owner of the declared
  repository URL.


### Added

- Per-version source archive download (.zip / .tar.gz of the
  pinned commit, served by the publisher's git host) on the
  package page, Code tab, and Versions list.

### Added

- Markdown files in the Code tab open in a rendered reader
  (tables, task lists, highlighted code blocks, relative
  links and images resolved at the pinned commit), with a
  Raw toggle for the source text.

### Added

- Self-hosted publisher guide: source browsing (Code tab) and
  download behaviour per git host.

### Added

- Package Code tab: browse each version's source tree at its pinned
  release commit (file search, sizes, syntax highlighting, line links),
  fetched live from the publisher's git host.

### Added

- A "News" box on the homepage showing the latest posts from
  the XPhage blog, with a link to all posts.

### Fixed

- Code viewer download button is now a compact symbol
  below the Copy button instead of a wide labelled button
  covering the code.
- Code tab syntax highlighting no longer leaks markup text
  into comment lines (single-pass tokenizer).
- Documentation tables keep readable column widths on mobile
  and scroll horizontally instead of breaking words mid-column.
- News box post dates are spaced and styled correctly
  (the styles are global so they reach the dynamically
  rendered list items).
- Homepage lists stack in a single column on mobile again
  (a stray CSS fragment had disabled the narrow-screen rule),
  and the signed badge stays on one line.

### Added

- "Most searched" homepage list, ordered by how often each
  package is opened from search and refreshed live.

### Changed

- Package search now runs on Orama in the browser over a
  generated index, replacing Pagefind.

### Changed

- The homepage lists are live: "New packages" is ordered by
  the date each package first entered the registry (shown on
  the card), and "Most downloaded" is ordered by XPM installs
  and refreshes every minute without a page reload.
- Package pages show the publishing date of the version being
  viewed, and the versions list shows every version's
  publishing date.

### Fixed

- Documentation tables no longer overflow the viewport on
  mobile: the wide-table minimum width now applies only
  inside scrollable table wrappers, and Markdown tables
  scroll/wrap within the page width.
- The Versions tab no longer jumps to the latest release:
  from an old version's overview/docs it opens that version's
  own versions page (header and tabs stay on the version being
  viewed, marked "viewing" in the list); the latest release is
  reached only by explicitly clicking it in the list.
- Old-version overview and documentation are readable again:
  every published version now gets its own overview and docs
  pages (README and declared docs fetched at that release's
  pinned commit), linked from the versions list. Previously
  only the latest release's overview/docs existed.

### Added

- A floating copy button in the corner of every code/link
  box on the site (install commands, `~link` lines, badge
  markdown, documentation code blocks), replacing the old
  side button on install boxes.
- Signed-package discovery on the site: a "Signed only"
  filter over the package lists, a signed-releases count in
  the registry stats, and `latest_signature` in
  `index.json` for machine consumers. Platform note: the
  registry/site are platform-neutral; the tools that install
  from it publish macOS arm64 only (Intel Macs dropped,
  runners retired) and no Android archive yet.

### Security

- Ed25519 registry signing is live end to end: per-version
  `public_key` + `signature` over the canonical entry payload
  (name, version, repository, commit, sha256); both validators
  (XPhage + Python mirror) format-check and cryptographically
  verify signatures, so a tampered entry cannot merge; the
  site shows a build-time-verified "signed" badge or an honest
  "unsigned" state; `public_key` joins the immutable version
  fields in the publish-PR gate. Existing unsigned entries
  (including the 7 official packages) stay valid and sign from
  their next release — see `guides/signing-releases.md`.

The first release of Spore, the package registry for the
[XPhage](https://github.com/xphage-lang/XPhage) programming
language. Spore is a **sparse index**: one TOML file per
package in this git repository (`packages/<name>.toml`),
recording the package's repository, versions, exact commit
pins, and SHA-256 checksums. Package source code never lives
here — it stays in publishers' own repositories. The registry
tools are **written in XPhage itself**.

### Fixed

- Mobile alignment on package and documentation pages: long
  code lines no longer widen the layout beyond the viewport, so
  the title card, tab bar, content and sidebar share one column
  width; tabs and documentation navigation scroll horizontally
  instead of wrapping.

### Changed

- Website redesigned in the layout tradition of established
  package registries (centred search band, pill calls to action,
  registry statistics, three-column package lists, sidebar
  package pages) with original Spore branding and content.
- Package pages split into an overview (title card, keyword
  tags, tab bar, metadata/install sidebar, documentation,
  latest release) and a separate versions page (full version
  history with commit pins, checksums, and yanked reasons), so
  no single page is crowded; the `gensite` fallback mirrors
  the same two-page structure.

### Added

- Registry features adapted to the decentralised architecture
  (guides/registry-features.md): keyword browse pages,
  dependencies and reverse dependencies computed from pinned
  manifests, an extracted API index on the Documentation tab,
  static per-package version badges, and a static index.json
  summary. Deferred with reasons: accounts/owners, daily
  download charts, category taxonomy, full compiler-emitted
  API docs.

- Official documentation writing guide for publishers
  (guides/writing-package-docs.md, rendered at
  /writing-docs.html, linked from the site publish section and
  CONTRIBUTING): README structure, docs/ pages, examples and
  metadata for a professional package page.

- Self-hosted download counts: the Downloads field is now
  mandatory display on every package; publishers on hosts
  without a count API can declare `stats_url` (https JSON:
  total/recent90/by_tag, validated) and the site reads it live.
  Guide: guides/self-hosted-download-counts.md, also rendered
  at /self-hosting.html. Unknown counts show —, never invented.

- Build-time documentation fetch: on every site regeneration the
  README and declared docs pages of each package are fetched from
  the publisher's own git repository (any git host, plain
  `git fetch`) at the exact commit pinned in the registry entry,
  and rendered on the package overview (README) and a dedicated
  Documentation page. Fetched copies are never stored in this
  repository (`site/src/generated/` is gitignored); if a host is
  unreachable the page links out instead of failing the build.

- Any-git-platform support made explicit end to end: package
  repositories on GitLab, Codeberg/Gitea/Forgejo and
  self-hosted servers (https/ssh/git/scp-style URLs) get
  host-correct commit/documentation links and live download
  counts where the host exposes them, with an honest em dash
  where it does not; validators accept scp-style remotes for
  any user, not only `git@`.

- Registry statistics like established registries: total
  packages, published versions and total downloads on the
  homepage, per-package download counts on cards and package
  pages, and a Most downloaded list. Counts are live GitHub
  release-asset downloads from each publisher's own
  repository (fetched client-side from the GitHub API) —
  honestly labelled, since the decentralised registry has no
  central download server and `xpm add` git installs are not
  counted.

- The official discovery website, built per specification §6:
  Astro static generation + Pagefind client-side search on
  GitHub Pages, XPhage-branded dark design, package cards and
  per-package pages, install/publish guides, and an honest
  empty-registry state. `tools/gensite.xp` remains as a
  dependency-free XPhage-written fallback generator with the
  same design.

- The index itself, seeded **empty but valid**: no packages
  yet, and the format, validator, and site all work from day
  one. [XPM](https://github.com/xphage-lang/XPM) consumes the
  index as a git repository (its default registry is this
  repo); package resolution never depends on the website.
- A canonical validator in XPhage (`tools/validate.xp`, strict
  TOML parsing plus schema rules including the yanked-reason
  rule) and a byte-identical zero-dependency Python mirror
  (`scripts/validate_package.py`) for fast CI.
- Registry CI (`.github/workflows/validate.yml`): every
  submission is validated by both validators, and pull
  requests are checked automatically, then labelled
  ready-for-maintainer-review; a maintainer approves and
  merges manually (nothing is auto-merged).
- A static discovery site generated by `tools/gensite.xp`
  into `docs/`, served by GitHub Pages at
  https://xphage-lang.github.io/Spore and regenerated
  automatically when the index changes.

### Known gaps

- **No package signatures yet** (Ed25519 signing awaits a real
  stdlib `crypt` module); integrity rests on SHA-256
  checksums and commit pins, enforced by the validator.
- The index is empty at v0.1.0 — the first packages arrive
  with the first `xpm publish` submissions.
- No custom domain yet; the GitHub Pages URL above is the
  honest current home.
