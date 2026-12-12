# Download counts for self-hosted publishers

Every package page on Spore shows a Downloads field. For
packages hosted on GitHub, GitLab, or Codeberg/Gitea/Forgejo,
publish your release archives as release assets on the host
and the count is shown automatically.

## Other hosts: declare a stats endpoint

If your package lives on another git host, serve one small
JSON file over HTTPS and declare it in your registry entry:

```toml
[package]
name = "mypackage"
repository = "https://git.example.org/me/mypackage"
stats_url = "https://git.example.org/me/mypackage/stats.json"
```

The endpoint must return JSON in exactly this shape:

```json
{
  "total": 1234,
  "recent90": 210,
  "by_tag": { "v0.1.0": 900, "v0.2.0": 334 }
}
```

- `total` (required, number) — all-time downloads.
- `recent90` (optional) — downloads in the last 90 days.
- `by_tag` (optional) — downloads per release tag.

Requirements:

- **HTTPS** — plain `http://` stats URLs are rejected.
- **CORS** — send `Access-Control-Allow-Origin: *`.
- Keep the file small and fast.

If no count is available for a package, the field shows `—`.
Publishing is never blocked for missing counts.

## Source browsing and downloads

Every package page has a **Code** tab that shows the source
tree of each published version at its pinned release commit —
the exact tree `xpm add` verifies against the registry
checksum. How it works depends on your host:

- **GitHub, GitLab, Codeberg/Gitea/Forgejo** (including
  self-hosted GitLab/Gitea/Forgejo whose hostname contains
  `gitlab`, `gitea`, or `forgejo`): nothing to configure. The
  Code tab reads the file tree and file contents live from
  your host's public API at the pinned commit, with file
  search, file sizes, and syntax highlighting. Your
  repository must be public for this to work.
- **Any other git host:** the package still installs normally
  with `xpm add` (git clone at the pinned commit, checksum
  verified), and the Code tab links readers to your
  repository at that commit instead of browsing in-site. To
  get in-site browsing, host the repository on one of the
  supported platforms above, or run Gitea/Forgejo/GitLab on a
  hostname that identifies the platform.

Downloads work the same way on every host: users install
with `xpm add <name>`, which clones your repository at the
pinned commit — Spore never hosts a copy of your source, so
there is nothing extra to upload. If you also publish
release archives on your host, their download counts feed
the Downloads field as described above.
