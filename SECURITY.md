# Spore Security Architecture

Spore is a Git-native, decentralised registry: publishers own their
repositories, the index pins an exact commit and a SHA-256 source-tree
checksum per version, releases may carry an Ed25519 signature over
(name, version, repository, commit, sha256), and admission is a
human-reviewed pull request — nothing auto-merges.

## Threat model (summary)
| Threat | Control |
|---|---|
| Tampered source after publish | commit pin + SHA-256 tree checksum verified by XPM |
| Forged/tampered index entry | Mandatory Ed25519 signature from a registered publisher, verified before download (XPM v0.1.8+, no opt-out); additive ML-DSA-65 leg must verify when present |
| Publisher impersonation | publisher must be the username owning the declared repository |
| Typosquatting / homoglyphs | ASCII-only names; confusable-skeleton names rejected; edit-distance similarity warns and requires extra review; reserved names blocked |
| Compromised signing key | `security/revocations.json`; revoked keys rejected by validator (version must be yanked) and refused by XPM even if signature verifies |
| Silent key replacement | key-change / unsigned-after-signed flagged SENSITIVE in PR classification; multiple keys warn in validator |
| Ownership/trust transfer | publisher/repository/trust_level changes flagged SENSITIVE, extra maintainer approval |
| History rewriting | published versions immutable in PR gate; hash-chained transparency log + Merkle snapshot (`scripts/transparency.py verify`) |
| Malicious package code | deterministic static scan (`scripts/scan_package.py`), never executes code; findings are review signals, not proof |
| Known vulnerabilities | offline advisory database `security/advisories.json`, checker `scripts/advisories.py`; XPM warns when advisories exist |
| CI compromise | least-privilege `permissions:` per workflow; validation runs read-only; review gate never checks out PR code with a write token |

## Key rotation and revocation
1. Generate a new key (`xpm keygen`), publish a new version signed
   with it; the PR is flagged SENSITIVE for maintainer verification
   through an out-of-band channel.
2. For compromise: add `{public_key, revoked_at, reason}` to
   `security/revocations.json`, yank affected versions with
   `yanked_reason`. Previously published versions signed by the key
   must be yanked, not silently kept; rollback to a revoked key is
   rejected.
3. Never commit private keys; CI never receives signing secrets.

## Transparency
`security/transparency-log.jsonl` is an append-only hash chain over
every accepted release (package, version, repository, commit,
checksum, key, yanked) with a Merkle root in `security/snapshot.json`.
Regenerate with `scripts/transparency.py build` after merging a
release; CI verifies. Honest limit: without independent mirrors/
witnesses this detects tampering against the committed log, it is
not a witnessed transparency service.

## Reporting / incident response
Report malicious packages or compromised keys to
aeoncorexbd@gmail.com. Response: yank affected versions, revoke key,
add advisory, note in transparency log, notify in release notes.

## What Spore cannot guarantee
Static analysis cannot prove a package safe; a legitimately signed
malicious release by its real publisher is possible; build
provenance/reproducibility (SLSA/in-toto) is not yet claimed — source
authenticity and integrity are verified, build provenance is future
work. Self-hosted registries must protect their own index branch,
reviewers, and revocation/advisory files the same way.
