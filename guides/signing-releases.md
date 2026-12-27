# Signing releases with Ed25519 (mandatory)

Every version of every Spore package **must** carry an
Ed25519 signature, so consumers can authenticate *who
published* a release — not just that the downloaded tree
matches a checksum recorded in the index. Unsigned versions
are rejected by the registry validator; there is no unsigned
migration path. Signing is done by XPM; verification happens
in three places: `xpm add`/install (before anything is
downloaded), the registry validator gate (both the XPhage
validator and its Python mirror, cryptographically — a
signature that does not verify cannot merge), and this
website (the "signed (Ed25519 verified)" badge is checked
when the site is built).

## Publisher registration (`publishers/`)

Before publishing, a publisher registers a self-signed
identity record at `publishers/<id>.toml` (`<id>` is the
lowercase profile/organisation username), merged only after
maintainer review:

```toml
[publisher]
id = "aeoncorex-lab"
name = "AeonCoreX-Lab"
identity_url = "https://github.com/AeonCoreX-Lab"
public_key = "ed25519:<64 lowercase hex characters>"
trust_level = "official"
identity_signature = "ed25519:<128 lowercase hex characters>"
# mldsa_public_key = "mldsa65:<3904 lowercase hex characters>"
```

`identity_signature` is the registered key signing the
canonical identity payload (`spore-publisher-v1` followed by
`id=`/`name=`/`identity_url=`/`public_key=`/`trust_level=`
lines, plus `mldsa_public_key=` when present). The validator
enforces: the package `publisher` is registered, every
version's `public_key` equals the registered key, the
identity signature verifies, and a package cannot claim a
higher `trust_level` than its publisher record. Key rotation
means updating the record first (maintainer-reviewed), then
publishing with the new key. Records are mirrored to
`sparse/publishers/<id>.toml` for sparse-index consumers.

## ML-DSA-65 leg (additive, post-quantum)

A publisher may additionally register `mldsa_public_key`
(`mldsa65:` + 3904 hex) and sign versions with
`mldsa_signature` (`mldsa65:` + 6618 hex) over the same
canonical entry payload. The leg is additive — Ed25519
remains mandatory — but when `mldsa_signature` is present it
must be well-formed and must verify against the registered
ML-DSA key. Verification uses the `cryptography` package's
ML-DSA support; where no ML-DSA implementation is available
the validator **fails loud** instead of accepting the leg
unverified.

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
- Publishing without a signing key cannot produce a valid
  registry entry any more: the validator rejects unsigned
  versions, and the publisher must be registered in
  `publishers/` with the signing key.

## For consumers: what verification means

`xpm add <name>` (and any resolution or lock re-fetch) verifies
the chosen version's signature **before downloading**:

- **Signed and valid** — `Verified Ed25519 signature for <name>
  v<version>` on stderr, then the usual commit-pin and SHA-256
  checksum verification of the fetched tree.
- **Signed but invalid, malformed, or incomplete** (only one of
  `public_key`/`signature` present) — a hard error. XPM refuses
  to install. There is no flag to override this.
- **Unsigned** — invalid. The registry validator rejects
  unsigned versions outright, and XPM v0.1.8+ refuses to
  install them by default; there is no opt-out. (Older XPM
  needed `require_signatures = true` for this.)

A signature proves the entry was produced by whoever holds the
private key matching `public_key`, and registration binds
that key to a publisher identity record (self-signed,
maintainer-reviewed at registration and at every rotation).
That trust comes from the registry record, continuity (the
same key signing release after release), the registry's
`trust_level`, and maintainer review of publish pull
requests. A first release from a newly registered publisher,
or a key change, deserves the same scrutiny as a new
publisher.

## Migration: existing unsigned packages

Signing is now mandatory for **every** version, with no
unsigned legacy carve-out. The seven official packages
(`cli`, `test`, `log`, `json`, `http`, `toml`, `rand`) are
signed for all versions including 0.1.0, by their registered
publisher (`publishers/aeoncorex-lab.toml`). Any other
pre-signing entry must be signed by its publisher's
registered key before it can validate; a version nobody can
sign cannot remain in the index.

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
It is still format-checked (and must match the registered
key when present), but it no longer satisfies the mandatory
signing rule: every version must carry its own `public_key`
+ `signature`. `xpm publish` preserves a legacy `pub_key` on
rewrite but never creates one.
