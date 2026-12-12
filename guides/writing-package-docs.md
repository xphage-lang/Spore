# Writing package documentation for Spore

Your package page on Spore is built from your own repository:
at every site regeneration, Spore fetches your `README.md` and
your declared documentation pages from the exact commit pinned
in the registry entry, and renders them on the website — the
README on the package overview, the docs pages on its
Documentation tab. The registry stores no copy, so what readers
see always matches the release they would install. Write the
files below well and your page looks professional with no extra
work; skip them and the page is bare.

## 1. README.md — your overview page

Structure it like this (the seven official packages are working
examples):

```markdown
# mypackage

One or two sentences: what it does, for whom, in plain words.
This is the first thing a reader sees — no badges wall before it.

## Install

    xpm add mypackage

Requires XPhage 0.1.0 or later.

## Quick start

A complete, runnable example — the smallest program that does
something real with the package — followed by its exact output.

## What it does / Features

Short list of capabilities, each one line.

## Limitations

Honest limits. Readers trust packages that state them.

## Documentation

Link your docs/ pages.

## Licence

SPDX name, matching xpm.toml.
```

Rules that matter on the rendered page:

- **Every code example must actually run** against the release
  it ships with. Test examples in CI; broken examples are the
  fastest way to lose a user.
- Use fenced code blocks with a language tag (`xphage`, `toml`,
  `sh`). They render as code on the site.
- Relative links and images are rewritten to your repository at
  the pinned commit, so `docs/guide.md` and `assets/logo.png`
  keep working. Absolute URLs pass through unchanged.
- Raw HTML is escaped, not rendered — write Markdown, not HTML.
  (This is deliberate: a README must never inject markup into
  the registry site.)
- Keep it focused. The README sells and starts; depth belongs
  in `docs/`.

## 2. docs/ — your Documentation tab

Declare pages in `xpm.toml`; `xpm publish` carries the
declaration into the registry entry:

```toml
[docs]
path = "docs/"
pages = [
    { title = "Getting Started", file = "getting-started.md", order = 1 },
    { title = "API Reference",   file = "api-reference.md",   order = 2 },
    { title = "Examples",        file = "examples.md",        order = 3 },
]
```

The three-page shape above is the recommended minimum:

- **Getting Started** — install, link, first working program,
  the core concepts in the order a newcomer meets them, error
  handling, and how the package fits XPhage's architectures
  (single-file `.xp` first, tri-modular `.xh`/`.xp0` when it
  grows).
- **API Reference** — every public type and pulse: signature,
  parameters, return value, behaviour on bad input. Group by
  module. If it is public and undocumented, it does not exist
  for your users.
- **Examples** — complete programs with exact output, from
  beginner to realistic. Show both architectures where it fits.

Each page starts with one `#` title, then `##` sections. Pages
render in `order`, with a navigation bar of their titles.
Relative links between docs pages and into the repo are
rewritten to the pinned commit.

## 3. examples/ — code readers can copy

- `examples/beginner.xp` — the single-file on-ramp.
- `examples/tri-modular/` — the same program split `.xh` logic
  + `.xp0` execution, when the package suits it.
- Compile and run examples in CI so they can never rot.

## 4. Metadata — how readers find you

In `xpm.toml`, fill every field; the site renders all of them:

```toml
[package]
name = "mypackage"
version = "0.1.0"
description = "One clear sentence, shown on cards and search"
license = "AGPL-3.0"
keywords = ["three", "to", "five", "searchable", "words"]
homepage = "https://example.org/mypackage"
publisher = "your-username"
xphage_min = "0.1.0"
```

- `description` — one sentence, no marketing fluff; it is your
  search result.
- `keywords` — words a user would type, not categories.
- `publisher` — **required, username only**: your profile or
  organisation username on your git host (for example
  `cybernahid-dev` or `AeonCoreX-Lab`). A personal or
  organisation display name (anything with spaces, such as
  "Your Name" or "Your Org Name") is rejected by `xpm publish`
  and by the registry validator. The username must also be the
  account that owns the declared `repository` URL — the
  validator checks it against the repository owner and rejects
  a mismatch. See the
  [publisher identity guide](publisher-identity.md) for the
  full rules and examples.
- `stats_url` — if your git host exposes no download counts,
  declare one so your Downloads figure shows; see the
  [self-hosted download counts guide](self-hosted-download-counts.md).

## 5. Checklist before publishing

- [ ] README renders the story in 30 seconds: what, install,
      quick start with output, limitations, licence.
- [ ] `docs/` has Getting Started, API Reference, Examples,
      declared in `xpm.toml` `[docs]`.
- [ ] Every example compiles and runs in CI on the release tag.
- [ ] Metadata complete: description, keywords, licence,
      publisher, `xphage_min`.
- [ ] CHANGELOG entry for the release, Keep-a-Changelog style.
- [ ] No raw HTML, no dead relative links, images committed in
      the repo (they are served from your host at the pin).

Publish with `xpm publish`, and the next site regeneration
fetches the new README and docs at the new pinned commit
automatically.
