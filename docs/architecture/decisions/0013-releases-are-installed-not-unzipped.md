# 0013. Releases are installed, not unzipped

**Status:** Accepted · **Date:** 2026-09
**Affects:** `packaging/kroma-player.iss`, `packaging/build-appimage`,
`packaging/AppRun`, `packaging/kroma-player.desktop`,
`.github/workflows/release.yml`, `.github/workflows/checks.yml`,
`scripts/release-manifest`, `kroma-player.spec`, `app/main.py`

---

## Context

Kroma Player shipped as a PyInstaller **onedir** bundle — `dist/kroma-player/`,
around 215 MB, unsigned — that the user unzipped and ran. There was no
installer, no CI, no published release asset, and no update mechanism of any
kind. Updating meant noticing a tag on GitHub and replacing a folder by hand, so
nobody did, and users sat on stale builds indefinitely.

A folder is also the *wrong* artifact to update from. A running program cannot
replace its own directory, so self-updating a onedir bundle means a detached
helper script, a rename window in which the application does not exist on disk,
a rollback branch for when the rename half-fails, and an executable spawning an
executable to overwrite an executable — which is what antivirus heuristics are
looking for.

Both platforms already solve this problem with mechanisms the operating system
provides. Using them is what makes [ADR 0014](0014-kroma-updates-itself.md)
small enough to be defensible.

---

## Decision

**Windows ships an Inno Setup installer. Linux ships an AppImage.** Both
platforms also get a portable archive that does not self-update.

```
KromaPlayerSetup-1.2.0-x86_64.exe            Windows installer
kroma-player-1.2.0-x86_64.AppImage           Linux, self-updating
kroma-player-1.2.0-linux-x86_64.tar.gz       Linux, portable
kroma-player-1.2.0-windows-x86_64.zip        Windows, portable
SHA256SUMS
release.json
```

**Windows — per-user, and that is the whole decision.** `DefaultDirName` is
`{autopf}` under `PrivilegesRequired=lowest`, which resolves to
`%LOCALAPPDATA%\Programs\Kroma Player` rather than `C:\Program Files`. A per-user
install needs no administrator rights, so there is **no UAC prompt on install and
none on update** — which is the difference between a self-update that works and
one the user abandons. `PrivilegesRequiredOverridesAllowed=dialog` still lets
somebody who wants a machine-wide install elevate and own that cost.

`CloseApplications=yes` and `RestartApplications=yes` put the Windows **Restart
Manager** in play: the installer closes whatever is holding the files it needs to
replace and brings it back. `AppMutex=KromaPlayerSingleInstance` is the cheap
half of the same detection, and `app/main.py` creates that mutex at startup so
the setting means something. Updating on Windows is just running the new
installer over the top; there is no other mechanism, and this design does not
invent one.

**`AppId` is frozen forever.** It is the identity Windows keys the uninstall
entry and every future upgrade on. Changing it does not upgrade the existing
install — it installs a second copy beside it, leaving two entries in
Settings → Apps and no way to tell them apart.
`app/update/install_kind.py` reads the registry key derived from it, so the two
must stay in step.

**Linux — an AppImage, because `os.replace()` over a running executable is
safe.** The kernel keeps the old inode alive for the running process, and for
the FUSE mount serving its own contents, until it exits. So the update is:
download, verify, `chmod`, `os.replace`, `os.execv`. No directory swap, no helper
process, and no window in which the application does not exist. `$APPIMAGE` gives
the path to replace, and `packaging/AppRun` must not shadow it.

**CI is what publishes, and only from a tag on `main`.**
`.github/workflows/release.yml` refuses a `v*` tag whose commit is not reachable
from `main`, whose version does not equal `APP_VERSION`, or which has no
`docs/changelog/v<version>.md`. That makes "releases live on `main`" a mechanism
rather than a discipline. The Linux job is pinned to **`ubuntu-22.04`, not
`ubuntu-latest`**: an AppImage links against the glibc it was built on and will
not start on anything older, so that line sets the oldest distribution the
release supports.

**NixOS is detected and deferred to, not served.** `flake.nix` exposes only
`devShells.default`; a `packages.default` with `buildPythonApplication`,
`wrapQtAppsHook` and the native Quilt modules is a separate deliverable.
`install_kind()` recognises `/nix/store` and the rest as `MANAGED` and says so.

---

## Consequences

**The exe is still unsigned, and SmartScreen still warns on first run.** An
installer does not change that. What it changes is that every release now comes
from one builder identity, which is the reputation signal SmartScreen actually
accumulates against. An EV certificate is the real fix and is a money decision;
this design does not work around its absence.

**The AppImage sets a glibc floor.** Built on Ubuntu 22.04, it will not start on
anything older. Raising the runner raises the floor for every user at once, which
is why the pin carries a comment rather than being left to `ubuntu-latest`.

**There is no automatic rollback.** Inno Setup does not keep the previous
version; MSI does, but WiX is a large amount of machinery for the benefit. Every
previous installer stays on the releases page, so downgrading is "download the
old one and run it" — with the caveat that a vault migrated by a newer build is
refused by `check_vault()` and no installer can undo that. What actually needs
protecting is the vault, and the safety net there is the backup prompt before a
migrating update, not a copy of the program files.

**Releases now require CI.** A build cannot be cut from a laptop and dropped on
the releases page: without `release.json`, `app/update/release.py` treats a
release as if it did not exist. That is deliberate — an update that cannot be
verified is not offered — and it means a broken workflow blocks shipping.

**Two sidecar files rather than one.** `SHA256SUMS` is the human-verifiable
artifact, in the format `sha256sum -c` already reads. `release.json` exists
because the GitHub API describes an asset's name, size and URL but **no hash**;
without it the updater would scrape a digest out of `SHA256SUMS` by
string-matching a filename, which is brittle in exactly the place brittleness is
unacceptable. It also carries `kind` — how the app picks the artifact matching
its own install rather than guessing from a file extension — and `vault_version`,
which has no other home and is what makes the migration warning possible. Both
are generated by `scripts/release-manifest` from `version_report()`, so they
cannot drift from the build.

**The portable archives are second-class on purpose.** They report themselves as
`PORTABLE` and offer a link to the releases page instead of a button. Swapping a
directory out from under a running process is the fragile mechanism this ADR
exists to avoid, and shipping it as a third path would reintroduce it.

**Delta updates are left on the table.** `appimagetool -u` with a published
`.zsync`, consumed by `AppImageUpdate`, is the ecosystem's answer to
re-downloading 215 MB for a point release. It needs update information baked in
at build time and a `.zsync` published beside the release; it is the obvious
later optimisation and is not in this change.

---

## Alternatives considered

**Keep the zip and have the app swap its own install directory.** The first
draft of this design. It needs a detached helper script, a rename window, a
rollback branch, an antivirus surface, and a `.old` sweep — all to reimplement
badly what the Restart Manager already does on Windows and what a single
`os.replace` already does on Linux.

**Install into `C:\Program Files`.** The conventional location, and it requires
administrator rights for *every update*. That is precisely the friction that kills
self-update: a UAC prompt on a background task is a task the user declines. VS
Code, Discord, Signal and Obsidian all default to per-user for this reason.

**Flatpak instead of AppImage.** Arguably more "standard" for desktop Linux
today, and disqualified on the merits twice over. The sandbox fights
[ADR 0012](0012-yt-dlp-is-the-users-to-install.md) — yt-dlp, ffmpeg and deno are
found on the user's `PATH`, outside it — and it fights a vault the user points
anywhere on disk. Flatpak would also own updates entirely, making the in-app
button permanently dead.

**A `.deb` or `.rpm` on the releases page.** The package manager owns updates,
which means hosting an apt or dnf repository or updates never arrive at all. A
bare package file on a releases page is a one-shot install with no update path,
which is the situation this ADR is trying to leave.

**MSI via WiX, for rollback.** A large amount of machinery for a feature whose
realistic use is "the new version has a bug". Keeping every past installer on the
releases page covers that, and the thing genuinely worth protecting — the vault —
is not what an MSI rollback restores.

---

## See also

- [0014](0014-kroma-updates-itself.md) — the feature this packaging exists to make possible
- [0011](0011-the-vault-carries-a-layout-version.md) — why a migrating update is a one-way door
- [0012](0012-yt-dlp-is-the-users-to-install.md) — the PATH lookups a sandbox would break
- [0007](0007-pyinstaller-prunes-qt-by-module-family.md) — how the bundle being packaged is built
- [system-integration](../03-components/system-integration.md) — `app/update/`, and the other two places Kroma shells out
- [update-the-application](../04-workflows/update-the-application.md) — the workflow end to end
