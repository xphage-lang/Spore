# Publisher identity: username only

Every package in the Spore registry declares **who publishes
it**. That declaration is strict, and this guide explains
exactly what is accepted, what is rejected, and how to fix a
rejection.

## The rule in one sentence

`publisher` in your `xpm.toml` must be your **profile or
organisation username** on your git host — the account name in
your profile URL — and it must be the account that **owns the
declared repository**. A personal name or an organisation
display name is never accepted.

```toml
[package]
name       = "mypackage"
repository = "https://github.com/cybernahid-dev/mypackage"
publisher  = "cybernahid-dev"        # username: accepted
# publisher = "Nahid Hasan"          # display name: REJECTED
```

For an organisation, use the organisation username, exactly as
it appears in the repository URL:

```toml
repository = "https://github.com/AeonCoreX-Lab/cli"
publisher  = "AeonCoreX-Lab"         # organisation username: accepted
# publisher = "AeonCoreX Labs"       # organisation display name: REJECTED
```

## Username vs display name

Most git hosts show two different names for an account:

| | Username | Display name |
|---|---|---|
| Where it appears | In URLs: `github.com/<username>` | On the profile page, as a heading |
| Example | `cybernahid-dev`, `AeonCoreX-Lab` | "Nahid Hasan", "AeonCoreX Labs" |
| Spaces | Never | Often |
| Accepted as `publisher` | **Yes — required** | **No — validation fails** |

If you are not sure which one yours is, open your profile page
and read the URL: the segment after the host name is your
username. The same applies on GitLab, Codeberg, Gitea/Forgejo
and self-hosted instances — the first path segment of your
profile or group URL is the username.

## Format rules

A publisher username must be:

- 1–64 characters;
- letters (`a`–`z`, `A`–`Z`), digits, `-`, `_` or `.` only;
- starting and ending with a letter or digit;
- without two separators in a row (`--`, `..`, `.-`, …);
- **without spaces** — a space means it is a display name.

`publisher` is a **required** field in the registry entry.
Omitting it fails validation just like a wrong value does.

## The repository owner check

The validator also verifies your username against the declared
`repository` link, silently, on every submission:

- The owner is the first path segment of a host-based
  repository URL: `https://github.com/<owner>/<repo>`,
  `https://gitlab.com/<owner>/<repo>`,
  `git@codeberg.org:<owner>/<repo>`, and the same shapes on
  any self-hosted host.
- `publisher` must equal that owner. The comparison is
  case-insensitive, because git hosts treat usernames that way:
  `AeonCoreX-Lab` and `aeoncorex-lab` are the same account.
- If they differ, validation **fails** — for example,
  `publisher = "cybernahid-dev"` with
  `repository = "https://github.com/AeonCoreX-Lab/cli"` is
  rejected, because that repository belongs to the
  organisation, not the personal account. Publish it as the
  organisation, or move the repository under your own account.
- For GitLab groups with subgroups
  (`gitlab.com/<group>/<subgroup>/<repo>`), the publisher is
  the top-level group username.
- `file://` URLs and local paths name no host account, so
  there is nothing to verify against; the username format rule
  still applies. This covers private and local indexes.

`xpm publish` runs the same checks before writing anything,
so you see the error locally instead of in a failed pull
request. The registry CI then re-checks with both validators
(the canonical XPhage validator and its Python mirror), which
enforce identical rules.

## `authors` is not `publisher`

`authors` is free-form credit text and may contain display
names:

```toml
authors   = ["Nahid Hasan"]     # credit: display name is fine here
publisher = "cybernahid-dev"    # identity: username only
```

If `publisher` is omitted from `xpm.toml`, XPM falls back to
`authors[0]` — but only when that value is itself a valid
username. A display name in `authors[0]` does not become your
publisher; publishing then fails with a clear error. Set
`publisher` explicitly; it is one line and removes all doubt.
`xpm new` includes a commented `publisher` line in the
manifest template as a reminder.

## Common rejections and fixes

**`publisher 'Nahid Hasan' must be your profile or
organisation username … not a personal or organisation
display name`**
You used your display name. Replace it with the username from
your profile URL.

**`publisher 'cybernahid-dev' does not match the repository
owner 'AeonCoreX-Lab' …`**
The repository belongs to a different account than the
publisher you declared. Either set `publisher` to the
repository's owner username, or point `repository` at the
copy under your own account. Both must name the same account.

**`missing required field 'publisher'`**
The registry entry has no publisher. Add `publisher` to
`xpm.toml` and re-run `xpm publish` — never hand-edit the
registry entry.

**`refusing to publish: no publisher username`**
Neither `publisher` nor a username-shaped `authors[0]` was
found. Add the `publisher` line to `xpm.toml`.

## Changing username or transferring a repository

If you rename your account, or transfer the repository to an
organisation (or the reverse), update `publisher` and
`repository` **together** in `xpm.toml` before the next
release, so they still name the same account. The publisher
field lives at package level in the registry entry, so the
next publish updates it for the whole package; mention the
transfer in your pull request so the maintainer can review
the identity change. Signing keys are separate from this
identity: if you also rotate your Ed25519 key, see the
[signing guide](signing-releases.md).

## Checklist

- [ ] `publisher` is set in `xpm.toml`.
- [ ] It is my profile or organisation **username** (from the
      profile URL), not a display name.
- [ ] It has no spaces and matches the format rules above.
- [ ] It is the same account that owns the `repository` URL.
- [ ] `xpm publish` accepts it locally before I open the PR.
