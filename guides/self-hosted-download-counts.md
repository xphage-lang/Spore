# Reliable download counts for self-hosted publishers

Spore is decentralised: there is no central download server, so
download counts come from the publisher's own git host. The
registry website **always shows a Downloads field** for every
package. Where the host exposes counts, the real number is shown
live; where it does not, the site shows `—` — never an invented
number. This guide is how a self-hosted publisher makes sure
their real count is the one displayed.

## Option 1 — use a host that already exposes counts (easiest)

These work with no extra setup; the site reads them live:

- **GitHub** — release asset `download_count` via the REST API.
- **GitLab** (gitlab.com or self-hosted with `gitlab` in the
  hostname) — release asset link download counts via API v4.
- **Codeberg / Gitea / Forgejo** (hostname containing `gitea` or
  `forgejo`, or codeberg.org) — release asset `download_count`
  via API v1.

Publish release archives as release assets on that host and the
count appears automatically, per version and in total.

## Option 2 — declare a stats endpoint (`stats_url`)

If your host exposes no count API (plain git server, custom
domain the site cannot recognise, cgit, …), serve one small JSON
file over HTTPS and declare it in your registry entry:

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

- `total` (required, number) — all-time release-asset downloads.
- `recent90` (optional) — downloads of releases published in the
  last 90 days.
- `by_tag` (optional) — downloads per release tag, shown on the
  versions page.

Requirements for the site to read it from the visitor's browser:

- **HTTPS** (the validator rejects plain `http://` stats URLs).
- **CORS**: send `Access-Control-Allow-Origin: *` — the fetch
  happens client-side on the registry site.
- **Cache**: `Cache-Control: public, max-age=600` is plenty; the
  site also caches for 10 minutes per visitor.
- Keep it small and fast; it is fetched once per page view.

### Counting downloads yourself

Count completed downloads of your release archives, not page
views. The simplest reliable source is your reverse-proxy access
log. Example with nginx:

```nginx
location /releases/ {
    access_log /var/log/nginx/downloads.log combined;
    try_files $uri =404;
}
```

Then aggregate successful (`200`/`206`) archive requests per tag
with a scheduled job and write `stats.json`:

```sh
awk '$9 ~ /^20[06]$/ && $7 ~ /\.tar\.gz$/ {n++} END {print n}' \
  /var/log/nginx/downloads.log
```

Filter obvious bots by user-agent if you can, and say so in your
README — the number is yours to stand behind. Do not count
`xpm add` git clones here: the site labels the figure "release
assets", and mixing clone counts in would mislead readers.

## What "mandatory" means on Spore

- The Downloads field is mandatory **display**: every package
  card, sidebar and version row shows it.
- A real number is shown whenever the host exposes one or a
  `stats_url` is declared.
- `—` means "this host exposes no counts", with a link to this
  guide — it is a prompt to fix the setup, not a zero.
- Publishing is never blocked for missing counts: a plain git
  server is a valid Spore home. But a package whose count shows
  `—` is leaving its popularity invisible, so self-hosted
  publishers should use Option 1 or 2.
