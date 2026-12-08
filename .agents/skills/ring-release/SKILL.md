---
name: ring-release
description: Review ring changes, docs, and changelog notes since the last release, then build the signed archive with `just package`.
---

# ring release

`RELEASING.md` is the canonical procedure; read it before packaging. There is no release pipeline: no
`just release`, no update feed, no Homebrew cask. A release is a reviewed changelog section and a signed,
notarized `dist/ring.app.zip`.

## Readiness

Review the delta since the last ring release. ring has not been released yet, and the `v*` tags in the
repository are upstream dinky's, so for the first release the delta is everything `## Unreleased` covers.
Once a ring release is tagged (the first release settles the tag name with the user), review from that tag:

```bash
git log --format='%h %s%n%b' <last ring release>..HEAD
git diff --stat <last ring release>..HEAD
```

Include local commits that are not yet pushed, and ask before pushing them.

Review the documentation against the delta, not just the changelog. For every changed behavior,
command, flag, config directive, default, and error, search `docs/index.md`, `docs/concepts.md`,
`docs/commands.md`, `docs/configuration.md`, `docs/layouts.md` and `README.md`, and fix stale pages before
release. A changed default must agree with `Sources/RingLang/DefaultConfig.swift`. Removed or renamed
config must be documented with what to write instead. When the design changed, `ARCHITECTURE.md` changes
with it.

Docs come before the changelog and before approval: don't draft release notes for a change the manual
doesn't describe yet. Commit doc fixes along with the changelog, and in the approval question list
each doc page you checked and what you changed on it (or "no change needed"), so the review is visible.

Run `just test`. For changes to windows, Spaces, displays, focus or overlays also run `just test-live`,
`just live-check` and `just soak`. The live ones take over the desktop for about a minute each, so run
them only when the user is away from the keyboard or has agreed.

## Changelog

`CHANGELOG.md` must have an accurate `## Unreleased` section for the delta. Write it as end-user
release notes: user-visible effects from the user's viewpoint, no implementation details, nothing
purely internal (release tooling, refactors, tests, manual reorganizations). Bullets may accumulate
during development; before approval, consolidate them into short, direct `###` sections grouped by
user-facing area, with fixes last under `### Fixes`. Put a plain upgrade warning first when existing
configs, hooks, or scripts may break, saying exactly what to change.

## Approval

Show the final `## Unreleased` section verbatim with the version it will ship as, and get approval for
that concrete release unless it was already given in this conversation for the same version and notes.
Ask again only if the version or notes materially change. Put the notes in the approval question itself
(the question text or an option's preview), since text before the question may not be visible while the
user answers. A readiness review alone does not authorize packaging or publishing.

## Package

```bash
just package X.Y
```

This builds a universal `ring.app`, signs it with a Developer ID and the hardened runtime, notarizes,
staples and zips it to `dist/ring.app.zip` (`scripts/package-release.sh`). It needs `NOTARYTOOL_PROFILE`
and a Developer ID Application identity in the local keychain, so run it on the release Mac.

Nothing after the archive is automated. Turning `## Unreleased` into `## X.Y`, setting `version:` in
`docs/_config.yml`, tagging, and publishing a GitHub release are done by hand, and each of the outward
steps (push, tag, release) needs the user's go-ahead.
