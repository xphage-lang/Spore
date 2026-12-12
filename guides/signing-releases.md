# Signing releases with Ed25519

Spore entries can carry an Ed25519 signature per version, so
consumers can authenticate *who published* a release — not just
that the downloaded tree matches a checksum recorded in the
index. Signing is done by XPM; verification happens in three
places: `xpm add`/install (before anything is downloaded), the
registry validator gate (both the XPhage validator and its
Python mirror, cryptographically — a signature that does not
verify cannot merge), and this website (the "signed (Ed25519
verified)" badge is checked when the site is built).

All cryptography is OpenSSL's, via the XPhage `crypt` module.
Nothing is hand-rolled.

## For publishers: sign your releases

One-time setup — create a signing key:

```sh
xpm keygen
```

This writes `~/.config/xpm/signing.key` (mode `0600`, owner
read/write only) plus a `signing.key.pub` file with the public
half. **The private key file is a secret**: never commit it,
never share it, never paste it anywhere. Back it up somewhere
safe — if you lose it, future releases sign with a new key
(that works; see *Key rotation* below), but nobody can sign as
the old key again.

Then publish as usual:

```sh
xpm publish
```

When a signing key exists, the new version in the registry
entry gains two fields:

```toml
[[versions]]
version = "0.2.0"
# ... tag / commit / docs_commit / sha256 / xphage_min / yanked ...
public_key = "ed25519:<64 lowercase hex characters>"
signature  = "ed25519:<128 lowercase hex characters>"
```

The signature covers a canonical payload (version 1) — exactly
these bytes, newline-terminated lines:

```text
spore-entry-v1
name=<package name>
version=<version>
repository=<repository URL>
commit=<pinned commit>
sha256=<tree checksum>
```

So a signature binds the publisher's key to that exact name,
version, repository, commit pin and checksum. Changing any of
them afterwards breaks verification everywhere.

Options and configuration:

- `xpm keygen [path] [--force]` — write the key somewhere else,
  or deliberately replace an existing key. Without `--force`,
  keygen refuses to overwrite.
- `xpm publish --signing-key=<path>` or `$XPM_SIGNING_KEY`, or
  `signing_key = "..."` in `~/.config/xpm/config.toml` — use a
  key outside the default location. If you configure a key
  explicitly and it is missing or malformed, publish *fails*
  rather than silently publishing unsigned.
- `xpm publish --unsigned` — publish without signing,
  deliberately. With no key at the default location and no
  `--unsigned`, publish still works but warns clearly that the
  entry is unsigned (the migration path, below).

## For consumers: what verification means

`xpm add <name>` (and any resolution or lock re-fetch) verifies
the chosen version's signature **before downloading**:

- **Signed and valid** — `Verified Ed25519 signature for <name>
  v<version>` on stderr, then the usual commit-pin and SHA-256
  checksum verification of the fetched tree.
- **Signed but invalid, malformed, or incomplete** (only one of
  `public_key`/`signature` present) — a hard error. XPM refuses
  to install. There is no flag to override this.
- **Unsigned** — a clear warning that the entry predates
  signing (or was published without a key); the commit pin and
  checksum are still verified, but the publisher is not
  authenticated. To refuse unsigned entries entirely:

  ```toml
  # ~/.config/xpm/config.toml
  require_signatures = true
  ```

  or `XPM_REQUIRE_SIGNATURES=1`, or `--require-signatures` on
  the command line.

A signature proves the entry was produced by whoever holds the
private key matching `public_key`. It does not, by itself,
prove that key belongs to a particular person — that trust
comes from continuity (the same key signing release after
release), the registry's `trust_level`, and maintainer review
of publish pull requests. A first release signed with a brand
new key, or a key change, deserves the same scrutiny as a new
publisher.

## Migration: existing unsigned packages

Entries published before signing existed are unsigned. The
seven official packages (`cli`, `test`, `log`, `json`, `http`,
`toml`, `rand`) signed their 0.1.1 releases with Ed25519; only
their pre-signing 0.1.0 versions remain unsigned.
Nobody can sign those versions after the fact: only the
publisher's key can produce a valid signature, and registry
versions are immutable, so back-dating a signature into an old
version is neither possible nor allowed.

The migration path is simply: **the publisher runs
`xpm keygen` once, and their next published version is
signed.** Old versions stay honestly labelled "unsigned" on
this site and warn (or are refused, with
`require_signatures`) in XPM. No flag day, no forged history.

## Key rotation and loss

`public_key` is recorded **per version**, so rotating keys
never invalidates older releases: publish the next version
with the new key (`xpm keygen --force`, or point
`--signing-key` at the new key) and XPM warns that the signing
key changed, so the rotation is visible rather than silent.
Consumers verify each version against its own recorded key.

If a private key is compromised, rotate immediately and tell
the registry maintainers: versions already signed with the old
key remain verifiable (that is what immutability means), so a
compromised key is handled by yanking affected versions and
publishing a new signed release, not by rewriting history.

## Legacy `pub_key`

Early schema drafts reserved a package-level `pub_key` field.
It is still accepted — strictly format-checked — and used as
the verification key when a version carries a `signature` but
no per-version `public_key`. New signatures always carry their
own per-version `public_key`; `xpm publish` preserves a legacy
`pub_key` on rewrite but never creates one.
