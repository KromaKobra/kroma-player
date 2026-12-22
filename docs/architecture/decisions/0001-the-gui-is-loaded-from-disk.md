# 0001. The GUI is loaded from disk, not compiled in

**Status:** Superseded by [0017](0017-kroma-ships-one-interface.md) · **Date:** 2025-08
**Affects:** `app/gui/`, `app/main.py`, `app/viewmodels/`, docs/GUI_API.md

> **Superseded (2026-12).** Kroma ships one interface now, as part of the
> application ([ADR 0017](0017-kroma-ships-one-interface.md)). Packages,
> resolution, the fallback and the versioned contract are gone. What outlived
> them: the backend still does not decide which views exist, `TrackQuery` is
> still how a view declares its list, `SettingsStore` still keeps values it does
> not interpret, and `app/gui/native_window.py` still repairs the frameless
> window. The files and functions named below that no longer exist are left as
> plain text.

> **Amendment (2026-09).** The decision below stands: the interface is still
> resolved from the vault at startup, still swappable, still authorable by
> anyone. What changed is its *packaging*. A GUI is a single compiled `.kpi`
> bundle rather than a folder of loose QML, and the official one is no longer
> copied out as a readable, forkable directory — the passages that promise that
> are marked below. See
> [ADR 0010](0010-guis-ship-as-compiled-kpi-bundles.md).
>
> **Amendment (2026-10).** Plugins arrived
> ([ADR 0015](0015-online-features-are-out-of-process-plugins.md)), and they do
> not hook into the interface — the alternative rejected below stays rejected. A
> plugin *declares* what it adds (import sources, row actions, search sources,
> id fields, settings) in its manifest, and the GUI decides whether and where to
> draw each one, through `pluginsVM` and the generic members the
> GUI API gained in version 13. A GUI that ignores them still
> works; it just offers nothing online. Plugins share the GUI API's version
> number rather than having one of their own. And the security boundary named
> under *Consequences* moved with the permission it protected: consent to a
> plugin's terms lives in the settings store's `plugins` scope, which
> `settingsVM` cannot reach either.

---

## Context

A desktop music player's interface is the part people most want to change and are
least able to. Compiled into the binary, it can only be changed by someone who
can build the application — which means forking, which means diverging, which
means the fork never gets the backend's bug fixes.

The application is Qt Quick, so the interface is already a tree of QML files
loaded at runtime. Making them loadable from *anywhere* rather than from a
resource bundle is a small change to the loading code and a large change to what
the project is.

---

## Decision

**The interface is a QML package resolved from inside the vault at startup.**

- Packages live in `<vault>/.data/gui/`, each with a `gui.json` manifest.
  *(Amended by 0010: `<name>/` as a folder, now `<name>.kpi` as one file.)*
- resolve_gui() picks one: `KROMA_GUI_DIR`, then `KROMA_GUI`, then the
  `selected_gui` key in `session.json`, then the official package, then the copy bundled
  inside the application.
- The boundary is a **versioned contract** — the twenty-one context properties in
  `CONTEXT_PROPERTIES`, the `TrackQuery` QML type, two image providers, and
  `settingsVM` — documented in docs/GUI_API.md and versioned by
  `GUI_API_VERSION`.
- **The official GUI is installed into that same folder**, so it sits beside
  third-party packages and is loaded by exactly the same path.
  *(Amended by 0010: it was copied out as readable, forkable source; it is
  installed as a compiled bundle now, and the source lives in the repository.)*

---

## Consequences

**The backend stops deciding which views exist.** `TrackQuery` is registered as a
QML-instantiable type, so a GUI wanting three browse panes, an album grid or an
audiobook shelf declares three of them and no backend change is needed. That one
consequence shaped the whole of
[library-core](../03-components/library-core.md): the field catalog carries no
labels, no colours, no widths and no notion of a column, because those are the
GUI's business.

**The official GUI becomes the worked example.** Anyone who wants to write one
starts by copying a package that already works. *(Amended by 0010: from the
repository rather than from their own vault.)*

**Nothing may be load-bearing.** A third-party package that fails must not leave
the user with a dead window, so `app/main.py` checks whether a window was
actually created and falls back to the bundled copy. Every resolution step
degrades rather than crashes.

**Persistence had to be generalised.** A GUI needs to remember column widths and
window geometry, and only the backend knows where the vault is. Hence
`SettingsStore` — a key/value store the backend persists **without
interpreting** — and the `gui.<package>.*` namespace. That namespace turned out
to be a security boundary too: a GUI cannot reach `app.*`, which is where the
download permission lives.

**Upgrading the official GUI became a real problem.** The app owns that folder
and must refresh it without discarding anyone's edits — and a GUI writes its own
state inside its own package, so the folder stopped matching the bundle the first
time a user changed a setting. Comparing whole trees made every install look
hand-edited, and a hand-edited package is one the installer will not touch: **no
GUI update ever reached anyone who had used the app.** *(Amended by 0010: this
whole problem is gone. A compiled bundle is read-only, so there is nothing inside
a package to preserve and nothing to mistake for an edit.)*

**Names became untrusted input.** They arrive from the environment and from
`session.json`, so is_valid_gui_name() and _validate_entry() exist to stop
anything escaping the gui folder.

**Frameless windows became the backend's problem.** A GUI that draws its own
title bar asks for `Qt.FramelessWindowHint`, which on Windows costs it snapping
and taskbar minimising — and QML cannot reach the native handle to get them back.
Hence `app/gui/native_window.py`.

---

## Alternatives considered

**Compile the QML into a Qt resource *inside the application binary*.** Smaller,
faster to load, and impossible to replace. Rejected outright — this decision *is*
the feature. *(Amended by 0010: a GUI is a Qt resource now, but one that lives in
the vault and is replaceable by anyone. What was rejected here — baking it into
the executable — stays rejected.)*

**Load the GUI from beside the executable.** Simpler than reaching into the
vault, but it makes the interface part of the *installation* rather than part of
the *library*. Putting it in the vault means a library carried to another machine
carries its interface, and an installation is disposable.

**A plugin API with hooks into the existing interface.** More conventional, much
narrower: it lets someone change a colour, not build a different application. The
extension point here is a whole interface, which is a bigger promise and a
simpler mechanism.

**No fallback — fail loudly if the chosen GUI is broken.** Rejected because the
failure lands on the user, not on the package author. The bundled copy is a small
cost for never being unable to start.

---

## See also

- [ADR 0017](0017-kroma-ships-one-interface.md) — what replaced this
- [interface](../03-components/interface.md) — how the interface is loaded now
