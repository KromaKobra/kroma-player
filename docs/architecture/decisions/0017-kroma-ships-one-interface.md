# 0017. Kroma ships one interface, as plain QML

**Status:** Accepted, amended by [0025](0025-plugins-run-inside-kroma.md) — a plugin can put its
own files in the place of some of the interface · **Date:** 2026-12
**Supersedes:** [0001](0001-the-gui-is-loaded-from-disk.md) · [0010](0010-guis-ship-as-compiled-kpi-bundles.md)
**Affects:** `gui/`, `app/gui/`, `app/main.py`, `app/viewmodels/`, `kroma-player.spec`

---

## Context

[ADR 0001](0001-the-gui-is-loaded-from-disk.md) made the interface a package
anyone could replace, and [ADR 0010](0010-guis-ship-as-compiled-kpi-bundles.md)
made each package one compiled file. The promise was large: every property, slot
and role a view model shows to QML became a public contract with a version, a
supported range and a policy for changing it.

In the time that promise stood, the repository shipped one interface. Keeping
the promise for it meant six modules, a picker and a build script, 1,645 lines
before their tests, whose whole job was to agree with each other on every
release: which interface was chosen, whether the vault's copy was current,
whether its version was in range, where its compiled QML was cached, and what to
fall back to when any of that failed. Changing a view model meant deciding
whether it was a breaking change to interfaces nobody had written.

Meanwhile most of what a listener wants to change moved inside the interface.
Quilt gives Nocturne a theme that can be swapped as data, and workspaces give it
an arrangement that can be saved.

---

## Decision

**Nocturne is part of the application. It is loaded from the application's own
files, and nothing else can be loaded in its place.**

- The QML sits in `gui/`, one level up from where it was, and ships as it is at
  the same relative path. `gui_root()` in `app/gui/nocturne.py` finds it from the
  application's own location, never from the working directory, the vault or the
  environment.
- A checkout and a release load it the same way. There is no compile step, no
  manifest, no installed copy and no override.
- **If it cannot be loaded, Kroma says why and stops.** A missing file or a
  broken import is a broken installation, and there is no second interface to
  hide it behind.
- The view models are internal. QML and Python change together, in one commit,
  with no version number between them. [VIEWMODELS.md](../../VIEWMODELS.md)
  describes what they mean and no longer promises that they stay.
- **What older versions left behind is not touched.** Files in `.data/gui/`, the
  saved choice of interface and other interfaces' settings stay where they are.
  Nothing reads them, and new backups leave the folder out.
- Nocturne's own settings keep their place under `gui.nocturne`, so nobody's
  preferences or saved layout move.

Plugins are a separate system and are unaffected. They still declare what they
add, and their API keeps its own version.

---

## Consequences

**Nobody loses an interface, because nobody had made one.** Someone who wants a
different one now forks the repository, which is what ADR 0001 was written to
avoid.

**A view model can be changed by changing it.** Renaming a role is an edit to
Python and QML and a test run, rather than a version bump and a table of what
replaced what. What Nocturne does not use goes: the members and checks kept for
other interfaces were removed with the contract.

**The packaging has to be complete, because nothing catches a gap.** There is
no second copy to fall back to. So `kroma-player.spec` collects the whole tree,
and `scripts/smoke-quilt` compares every frozen build with the files git tracks,
name for name.

**Starting costs about what it did.** The bundles were never machine code: a
`.kpi` held the QML source, compressed, and Qt compiled it to bytecode on first
use and cached the result. It does the same with plain files, in its own cache
folder instead of the vault. An AppImage is mounted at a new path on every
launch and Qt's cache is keyed by path, so `packaging/AppRun` tells Qt not to
save one there.

---

## Alternatives considered

**Keep the contract and ship one interface anyway.** All of the cost stays and
the benefit is hypothetical.

**Keep the bundle and drop the choice.** The compiler, the build step and the
install would remain for one file that is only ever read by the application that
came with it.

**Compile the QML into the binary.** Qt's ahead-of-time compiler can turn QML
into C++, but only where it knows the types. Most of Nocturne reads Python view
models through context properties, which the compiler cannot see into: of the
9,200 bindings and functions measured, 37% would compile. The rest would run as
they do now, and every platform would need a C++ build.

**Delete what older versions left in the vault.** It is in the user's
folder, some of it may be their own work, and it takes little space.

---

## See also

- [interface](../03-components/interface.md) — how it is found and loaded
- [VIEWMODELS.md](../../VIEWMODELS.md) — what the view models mean
- [ADR 0009](0009-preferences-and-session-state-are-separate-files.md) — where its settings live
