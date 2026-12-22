# 0010. GUIs ship as compiled `.kpi` bundles

**Status:** Superseded by [0017](0017-kroma-ships-one-interface.md) · **Date:** 2026-09
**Amends:** [0001](0001-the-gui-is-loaded-from-disk.md)
**Affects:** `app/gui/`, `app/main.py`, scripts/build-gui, `kroma-player.spec`, docs/GUI_API.md

> **Superseded (2026-12).** With one interface there is nothing to package: the
> QML ships as plain files inside the application
> ([ADR 0017](0017-kroma-ships-one-interface.md)), and nothing builds, installs
> or reads a `.kpi` any more. The files and functions named below no longer
> exist and are left as plain text.

---

## Context

[ADR 0001](0001-the-gui-is-loaded-from-disk.md) made the interface a folder of
QML resolved from the vault, and copied the official GUI out of the application
into that folder **as loose source** — so it would sit beside third-party
packages as an ordinary, readable, forkable directory, the worked example
everyone starts from.

Three years of that produced two problems and one reconsidered premise.

**The staleness check cost more than the thing it was checking.**
ensure_official_gui_installed() read every byte of both trees on every launch —
81 files and 812 KB, twice — to decide whether to refresh. Version strings could
not be used instead, because editing the official GUI without bumping its version
is what developing it *is*, and a same-version installed copy that never
refreshes shadows the source tree.

**The folder had to be defended.** Because a user was invited to fork it in
place, an update could not simply overwrite it. That produced an
edited/pristine/legacy ladder — an install record, a user-modified check, a
carry-across of every unshipped file, a legacy sweep — and one outright bug: a
GUI wrote its own state inside its own package, so the folder stopped matching
the bundle the first time anyone changed a setting, which read as a hand-edited
package, which is one the installer refuses to touch. **No GUI update ever
reached anyone who had used the app.**

**And the premise had moved.** "Readable, forkable copy on your disk" was a
product decision, not a technical one. The source is on GitHub; the copy in the
vault is a build product that happens to be legible. Keeping it legible was
costing a hash of the whole tree on every launch and an entire class of upgrade
bug.

---

## Decision

**A GUI is one compiled file. `.kpi` — *Kroma Player Interface* — is a public
format, and every GUI, official or third party, is distributed as one.
Loose-directory loading is dropped entirely.**

- A `.kpi` is `rcc --binary` output at prefix `/`, holding the source tree
  verbatim plus a compiler-written `build.json`.
- It mounts at `/kroma/gui/<name>/<build_id>` and loads from
  `qrc:/kroma/gui/<name>/<build_id>/<entry>`.
- Staleness is one `build_id` comparison — a digest of every source path and its
  contents, plus the Qt minor version and the rcc options.
- The vault holds `<name>.kpi`, an `index.json`, and `.cache/<build_id>/` for
  compiled QML. Nothing loose.
- **Frozen builds never compile.** They ship a prebuilt bundle and never fall
  back to source. A checkout rebuilds automatically when its QML changes;
  scripts/build-gui does it deliberately, and `KROMA_NO_GUI_BUILD=1` opts out.

---

## Consequences

**An unchanged install costs two small JSON reads** — the sidecar beside the
shipped bundle and the vault's index — instead of 2 MB of hashing. A changed one
costs a 418 KB atomic file replacement.

**The entire edited/pristine mechanism could be deleted.** A Qt resource is
read-only: there is nowhere inside a package for a GUI to write, so there is
nothing to preserve and nothing to mistake for a user's edit. `installer.py` went
from 291 lines to about 90, and the class of bug it was built to work around
cannot recur.

**Distribution got simpler for everyone else too.** A GUI is one file to
download, one file to copy, and one file that either mounted or did not. There is
no half-unzipped package.

**QML compiles once per build, not once per launch.** `QML_DISK_CACHE_PATH`
points at `.cache/<build_id>/` in the vault, so the bytecode survives restarts
and is swept when the build id it belongs to stops being installed.

**The official GUI stops being a readable example on disk.** This is the real
cost. It is mitigated by shipping the source in the repository and by the fact
that a fork now starts from a checkout rather than from a folder in the vault —
which is where a fork that intends to survive should start anyway.

**A bundle is tied to a Qt minor version.** The resource format and the bytecode
cache both depend on it, so the Qt version is part of the build id and a Qt
upgrade rebuilds every bundle. Correct, and it has to be remembered when
packaging.

**The build needs `rcc`.** Not on `PATH` in several common layouts — the PySide6
wheel hides it inside the package, Nix keeps it in qtbase's `libexec` — so
find_rcc() searches five places and `flake.nix` puts it on the dev shell's
`PATH`. A release does not need it at all.

---

## Alternatives considered

**Keep loose folders, cache the tree digest.** Fixes the cost, keeps the
defensive ladder and the "no update ever arrives" bug class, and still leaves the
GUI as a directory that a half-finished copy can corrupt. It treats the symptom.

**Keep loose folders, compare only versions.** Cheap, and it breaks development
of the official GUI outright: edits to the source are shadowed by a same-version
installed copy. That is precisely why the tree hash existed.

**Compile into the application binary rather than the vault.** ADR 0001 rejected
this and it stays rejected — it is the one thing that would make the interface
unreplaceable. Note what changed and what did not: the GUI is still resolved from
the vault, still swappable, still third-party-authorable. Only its *packaging*
became a build product.

**Ship both, compiled and loose, and prefer the compiled one.** Two code paths
for one thing, and the loose copy goes stale in a way nobody notices, because
nothing loads it. A worked example that is never executed is not a worked
example.

**Zip rather than a Qt resource.** Would need unpacking, or a custom QML URL
handler. `rcc` output is what the QML engine already resolves natively, and it
brought the disk cache and the mount-point machinery with it.

---

## See also

- [ADR 0017](0017-kroma-ships-one-interface.md) — what replaced this
- [ADR 0011](0011-the-vault-carries-a-layout-version.md) — the other half of this change
