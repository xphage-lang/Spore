# Releasing Spore

Spore is the package index for XPhage, not a binary tool, so a release
is a versioned snapshot of the index and its tools — a known-good
state of the registry format, validator, and discovery site. Package
resolution never uses release archives: XPM consumes this repository
directly as its default git index.

The flow is the same changelog-first system as
[xphage-lang/XPhage](https://github.com/xphage-lang/XPhage):

1. **As you work**, add entries to `CHANGELOG.md` under `[Unreleased]`
   in the same commit as the change.
2. **Set the version**: write the new version (no leading `v`) into
   `VERSION`, commit, and push.
3. **Tag and push the tag**:

   ```sh
   git tag v0.1.0
   git push origin v0.1.0
   ```

   The tag must match `VERSION`, or preflight fails the run.
4. **CI does the rest** (`.github/workflows/release.yml`):
   - *Preflight* extracts the release notes from `[Unreleased]` via
     `scripts/cut-release.sh notes` — an empty `[Unreleased]` fails
     in seconds and nothing is published.
   - *Release* re-validates the whole index
     (`scripts/validate_package.py`), archives
     `spore-<version>.tar.gz` (packages/, tools/, docs/, scripts/,
     examples/, README/CHANGELOG/LICENSE*), writes `SHA256SUMS`, and
     creates the GitHub Release titled `Spore v<version>` with the
     changelog notes as its body.
   - *Update CHANGELOG.md* runs `scripts/cut-release.sh bump` and
     commits the emptied `[Unreleased]` back to the default branch
     as `github-actions[bot]`. Pull before your next push.

**Retry/repair:** if a release run fails after the tag exists, run
the Release workflow manually (`workflow_dispatch`) with the existing
tag as input; assets and notes are refreshed in place.

**Preview notes locally** without touching anything:

```sh
bash scripts/cut-release.sh notes v0.1.0
```

Always invoke the script via `bash` — the exec bit does not survive
zip uploads, and a release must not depend on it.
