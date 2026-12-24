# Decisions

Read this if you want to know **why** something is the way it is, rather than
what it is.

**Prerequisites:** none, though most of these make more sense after
[Containers](../02-containers.md).

---

## What these are

Short records of choices whose reasoning currently exists only as source comments
— and would otherwise be lost to a refactor. One decision each.

They record *why*, not *how*. The how lives in the
[component](../03-components/README.md) and
[workflow](../04-workflows/README.md) documents, which these link to.

An ADR is not a rule. If one of these turns out to be wrong, the right move is to
write the next one saying so and marking this one superseded — not to edit the
old one into agreeing with the new code.

---

## The record

| # | Decision | Status |
|---|---|---|
| [0001](0001-the-gui-is-loaded-from-disk.md) | The GUI is loaded from disk, not compiled in | Superseded by [0017](0017-kroma-ships-one-interface.md) |
| [0002](0002-two-databases.md) | Two databases: one durable library, one disposable cache | Accepted |
| [0003](0003-separation-runs-in-a-sidecar.md) | Separation runs in a sidecar interpreter | Superseded by [0015](0015-online-features-are-out-of-process-plugins.md) |
| [0004](0004-vaults-carry-an-identity.md) | Vaults carry an identity, and a mismatched backup is refused | Accepted |
| [0005](0005-applicationname-is-frozen.md) | `applicationName` is frozen at `"kord"` | Accepted |
| [0006](0006-mpris-omits-shuffle-and-repeat.md) | MPRIS deliberately does not advertise shuffle or repeat | Superseded by [0018](0018-shuffle-and-repeat-are-modes-the-queue-holds.md) |
| [0007](0007-pyinstaller-prunes-qt-by-module-family.md) | PyInstaller prunes Qt by module family, and `PySide6-Essentials` is a trap | Accepted |
| [0008](0008-lyrics-are-mirrored-into-the-database.md) | Lyrics are mirrored into the database, and the file stays the carrier | Accepted |
| [0009](0009-preferences-and-session-state-are-separate-files.md) | Preferences and session state are separate files, and a GUI keeps none of its own | Accepted |
| [0010](0010-guis-ship-as-compiled-kpi-bundles.md) | GUIs ship as compiled `.kpi` bundles | Superseded by [0017](0017-kroma-ships-one-interface.md) |
| [0011](0011-the-vault-carries-a-layout-version.md) | The vault carries a layout version, and a newer one is refused | Accepted |
| [0012](0012-yt-dlp-is-the-users-to-install.md) | yt-dlp is the user's to install, and to keep updated | Superseded by [0015](0015-online-features-are-out-of-process-plugins.md) |
| [0013](0013-releases-are-installed-not-unzipped.md) | Releases are installed, not unzipped | Accepted |
| [0014](0014-kroma-updates-itself.md) | Kroma updates itself | Accepted |
| [0015](0015-online-features-are-out-of-process-plugins.md) | Online features are out-of-process plugins | Accepted, amended by [0025](0025-plugins-run-inside-kroma.md) |
| [0016](0016-activity-history-is-its-own-database.md) | Listening history owns a separate database | Accepted |
| [0017](0017-kroma-ships-one-interface.md) | Kroma ships one interface, as plain QML | Accepted, amended by [0025](0025-plugins-run-inside-kroma.md) |
| [0018](0018-shuffle-and-repeat-are-modes-the-queue-holds.md) | Shuffle and repeat are modes the queue holds, and the desktop shows them | Accepted |
| [0019](0019-panels-are-places.md) | Panels are places, and none is the main one | Accepted |
| [0020](0020-back-is-for-the-whole-window.md) | Back is for the whole window, and undo is separate | Superseded in part by [0021](0021-closing-a-panel-is-a-step-of-back.md) and [0022](0022-every-panel-can-have-a-window.md) |
| [0020](0020-back-is-for-the-whole-window.md) | Back is for the whole window, and undo is separate | Superseded in part by [0021](0021-closing-a-panel-is-a-step-of-back.md) and [0022](0022-every-panel-can-have-a-window.md) |
| [0021](0021-closing-a-panel-is-a-step-of-back.md) | Closing a panel is a step of Back | Accepted |
| [0022](0022-every-panel-can-have-a-window.md) | Every panel can have a window, with a Back of its own | Accepted |
| [0023](0023-the-way-a-drag-goes-decides.md) | The way a drag goes decides what it does | Accepted |
| [0024](0024-editing-happens-over-the-page.md) | Editing happens over the page | Accepted |
| [0025](0025-plugins-run-inside-kroma.md) | Plugins can run inside Kroma | Accepted |

---

## Format

Each one is:

```markdown
# NNNN. Title

**Status:** Accepted · **Date:** YYYY-MM
**Affects:** the files this decision constrains

## Context      — what was true that made this a question
## Decision     — what was chosen
## Consequences — what follows, good and bad
## Alternatives — what was not chosen, and why
```

Numbers are never reused. A superseded decision keeps its number and gains a
status line pointing at the one that replaced it.
