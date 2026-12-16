# 0014. Kroma updates itself

**Status:** Accepted · **Date:** 2026-09
**Affects:** `app/update/install_kind.py`, `app/update/release.py`,
`app/update/download.py`, `app/update/apply.py`, `app/update/workers.py`,
`app/settings/updates.py`, `app/viewmodels/updates_view_model.py`,
`app/bootstrap.py`, `app/main.py`, `app/versions.py`

---

## Context

[ADR 0013](0013-releases-are-installed-not-unzipped.md) makes a release
something the operating system can install. This is the decision to have the
application ask for one.

The problem it solves is narrow and real: **nothing tells a user their Kroma is
old.** On Windows there is no package manager in the loop at all, so a build
installed in March is still the build running in September unless somebody
thinks to visit a releases page. That is not a hypothetical failure — it is the
default outcome, and it silently costs every fix and every feature shipped since.

The reason this needs an ADR rather than a commit is that
[ADR 0012](0012-yt-dlp-is-the-users-to-install.md) explicitly rejected both
halves of it, in two of its own "Alternatives considered". Those rejections were
right. This section argues that they do not extend here, and it has to do that
head-on rather than by not mentioning them.

---

## Decision

**Kroma checks for a newer release of itself, and installs one on request** —
where it owns the files, and nowhere else.

- `install_kind()` is the gate. `SOURCE`, `MANAGED` (`/nix/store`, `/usr`,
  `/opt`, `/snap`, a Flatpak root), and `PORTABLE` are all **ineligible**, with a
  sentence saying which and what to do instead. Only `WINDOWS_INSTALLER` and
  `APPIMAGE` proceed. `KROMA_NO_UPDATE` disables the feature entirely, in one
  line a packager can put in a derivation — mirroring `KROMA_NO_GUI_BUILD`.
- **Stable channel only.** A draft or prerelease is skipped. That one condition
  is the whole channel policy: nothing to configure, and no way to end up on a
  channel you did not choose.
- **Verified before anything runs.** `release.json` carries a SHA-256 per asset,
  published in the same release by the same builder; a download whose digest does
  not match raises and leaves nothing on disk, and the file is re-verified again
  before it is executed or renamed into place.
- **Two clicks, never zero.** A check reads a few kilobytes of JSON. Downloading
  needs a click; installing needs a second one.
- **Automatic checks are gated to once per 24 hours**, and a manual click
  bypasses the gate.
- **Strictly newer only.** `is_newer()` is `>` and there is no version picker.
- **A migrating update warns first.** `willMigrateVault` compares the release's
  `vault_version` against this build's, and the pane says the library will be
  upgraded and that older builds will not open it afterwards. It points at
  Settings → Backup; it does **not** take a backup on the user's behalf.

Checking on launch **defaults on**.

---

## Engaging ADR 0012

**0012 rejected auto-downloading and executing a binary on the user's behalf.**

> *"Downloading and executing a binary on the user's behalf, silently, is a much
> larger thing to be responsible for than the problem it solves — and their
> package manager already owns it on every platform where one installed it."*

Every clause of that is about a situation this is not. That was **a third
party's** binary, from **a third party's** feed, on a second trust root, fetched
**silently**, for a program the user's own package manager already maintains.
This downloads the same artifact, from the same publisher, whose application is
already running on the machine, at an explicit click, verified against a checksum
published in the same release. There is no third party and no second trust root.
The asymmetry is the argument — and the final clause survives intact as
`install_kind()`'s `MANAGED` branch, which is precisely "where a package manager
owns it, defer to the package manager".

**0012 rejected asking the network what the latest release is.**

> *"Turns opening a settings page into an HTTP request, and makes the warning
> depend on the network being up. A floor compiled into the app is offline,
> deterministic, and wrong only in the safe direction."*

That objection is about a **staleness floor**, and it is exactly right about one.
`MINIMUM_VERSION` is a constant that *can* be compiled in, so trading it for a
network dependency would be giving up something for nothing. The question here —
"is there a newer Kroma?" — **has no offline answer.** There is no constant that
could be compiled in, because the answer did not exist when the build was made.
0012 chose offline determinism because it could; here there is nothing to choose
between.

The concrete half of the objection is still honoured: `updatesVM.refresh()`,
which is what a settings page calls when it becomes visible, never touches the
network. Opening the page is still not an HTTP request.

**The settling asymmetry.** yt-dlp breaks on a scale of weeks, and its fix is one
command the user already has. Kroma breaks on Kroma's schedule, and there is no
such command — most acutely on Windows. 0012 pushed a dependency *out* to the
tool that owns it. Nothing owns Kroma's updates but Kroma, except where something
does, which is exactly what `MANAGED` exists to detect.

---

## Consequences

**`APP_VERSION` becomes load-bearing.** It was cosmetic drift when it trailed the
tags; an updater comparing against them makes a user on the real 1.1.0 offered
1.1.0 forever. Hence the rule in `app/versions.py` — `APP_VERSION` names the most
recent release, bumped in the commit that adds its changelog, tagged on `main` —
and `tests/test_versions.py`, which checks the half of it that can be checked
offline.

**Check-on-launch defaults on, and that is the contested part.** ADR 0012's
objection to network staleness checks is softened by an explicit click and not
softened at all by a check nobody asked for. What makes it defensible: the 24 h
gate, silent degradation when there is no network — every failure path returns
`None` and logs at debug — and nothing downloading without a click. It is one
toggle away, in Settings → System.

**A vault migration is a one-way door, and the updater is where users meet it.**
After migrating, `check_vault()` refuses the vault to every older build. So
`VAULT_VERSION` may only rise in a release whose changelog says so in its
highlights: the updater surfaces the warning, and it can only surface what the
release announced. A silent bump becomes a silent one-way door.

**Anonymous GitHub means a shared rate limit.** 60 requests an hour per IP.
Without the 24 h gate a shared-IP office trips it and every user there gets a
silent failure — which looks exactly like "there is no update", the worst
possible way for this to fail.

**`normalise_tag()` exists because `version_tuple()` is too permissive for
tags.** It strips non-digits per segment, so `BETA-v0.1.0` reads as `(0, 1, 0)`
and `1.2.0-beta.1` as `(1, 2, 0, 1)` — which sorts *above* the final `1.2.0`.
This repository carries two `BETA-*` tags today, so that is not hypothetical. The
answer is to refuse anything that is not plain digits and dots and to pad to
three components, rather than to write a second comparator or widen the one that
orders GUI packages.

**There is no rollback, and the backup is the real one.** `BackupViewModel` is
deliberately a two-pass user-reviewed flow, because a vault names its audio by
track id alone and a misaimed sync overwrites silently. Inheriting that risk to
save the user a click would be indefensible, so the updater links and does not
act.

**Delta updates are the obvious later optimisation.** A point release is
currently a 215 MB download. `appimagetool -u` with a published `.zsync` is the
AppImage ecosystem's answer; it needs update information baked in at build time.

**The GUI API moved to version 11.** `updatesVM` is additive, and
`MIN_GUI_API_VERSION` stays at 2. A GUI stamped 10 simply has no way to tell the
user their build is old.

---

## Alternatives considered

**Do nothing, and let users check GitHub.** The status quo, and it demonstrably
does not happen. It also makes every fix conditional on the user's curiosity,
which is not a property to design around.

**Notify only, never install.** A banner saying "1.3.0 is out" with a link. It
removes the two genuinely hard parts — verification and installation — and keeps
the rest, but it also leaves the user exactly where they were on Windows: at a
download page, with a folder to replace by hand. The link is what already fails.

**Update silently in the background, with no click.** The shape most users have
seen elsewhere, and the thing ADR 0012 refused. Downloading is a choice about
someone's bandwidth, and restarting is a choice about their evening. Both stay
theirs.

**Check on every settings-page visit rather than daily at launch.** Puts a
network request behind a UI interaction — the concrete half of 0012's objection —
and makes the answer depend on which page the user happened to open.

**Offer a version picker, including downgrades.** A migrated vault is refused by
every older build, so a downgrade would frequently produce an application that
starts and then cannot open the user's library. Offering it would be offering
something that does not work.

**Scrape the hashes out of `SHA256SUMS` instead of publishing
`release.json`.** String-matching a filename out of a text file, to obtain the
number that decides whether a binary is safe to execute. It also leaves
`vault_version` with nowhere to live, and `kind` unanswerable.

---

## See also

- [0013](0013-releases-are-installed-not-unzipped.md) — the packaging this rests on
- [0012](0012-yt-dlp-is-the-users-to-install.md) — the decision this has to argue with
- [0011](0011-the-vault-carries-a-layout-version.md) — the migration this warns about
- [Degradation](../cross-cutting/degradation.md) — no network, and an install Kroma does not own
- [Versioning](../cross-cutting/versioning.md) — the `APP_VERSION` ↔ tag ↔ changelog rule
- [update-the-application](../04-workflows/update-the-application.md) — the workflow end to end
- [GUI API](../../GUI_API.md) — `updatesVM`, and what changed in version 11
