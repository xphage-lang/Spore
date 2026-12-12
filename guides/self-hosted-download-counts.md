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
