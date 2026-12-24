# Plugins that run inside Kroma

Read this if you are about to **plan or build** the new plugin system. It says
what is being built and why. It is not the plan and it is not the API reference.

**Prerequisites:** [ADR 0015](../../architecture/decisions/0015-online-features-are-out-of-process-plugins.md) ·
[ADR 0017](../../architecture/decisions/0017-kroma-ships-one-interface.md) ·
[plugins](../../architecture/03-components/plugins.md)

**Status:** approved 2026-12-24 · **Plan:** [the phases](../plans/2026-12-24-plugins-inside-kroma.md)

---

## Why

A plugin today can answer seven kinds of question and add a few menu rows. The
owner wants plugins that can do almost anything, **without Kroma having to
anticipate them**. The ideas that set the bar:

- fetch audio, fetch metadata
- an equaliser on playback
- lyric lines that light up character by character
- a little puppet on the player bar that moves to the beat

They also want plugins that feel as fast as Kroma, and a `.kpp` that is not just
a zip of source code. Plugins are mostly the owner's for now, but other people
must be able to write and share them.

### Goals

1. A plugin can add to, change or hide any part of the interface, and change what
   any of Kroma's Python functions does.
2. Nothing in Kroma has to be prepared for a particular plugin.
3. A plugin that is broken, or made for another version, never stops Kroma from
   starting.
4. A `.kpp` holds no readable source unless its author wants it to.
5. The install screen says who vouches for a plugin and what it changes.

### Not goals

- **A sandbox.** A plugin has the user's permissions, as it does today.
- **Keeping a determined person from the code.** Bytecode can be decompiled.
- **A stable internal API.** Kroma's functions and QML files stay free to change.
- **Keeping today's plugins working.** The owner chose a clean break on 2026-12-24,
  for less code. See [A clean break](#a-clean-break).
- **A plugin store, or automatic plugin updates.**
- **Changing the sound, for now.** An equaliser needs a change to the player, and the
  owner chose to leave it for later. Moving to the beat only needs to hear the sound,
  which works without one. See [Sound can wait](#sound-can-wait).

### What would make this a failure

- Kroma slows down, changes shape or gains rules to suit plugins nobody has written.
- Turning a plugin off leaves something of it behind.
- A user cannot get back to a working Kroma without help.

---

## Approaches

| | What it is | Trade-off |
|---|---|---|
| **A. Inside Kroma, open** (picked) | Plugins replace or wrap any interface file and any function. Slow or risky work stays in a background process | Does everything on the list. A bad plugin can crash Kroma, and an update can break a plugin |
| B. Extend today's system | Plugins stay outside, and Kroma gains more slots | Safest. Every new idea needs a new slot in Kroma first, and nothing can be replaced |
| C. C++ only | Plugins are Qt libraries | Hardest to read back. Fetch Audio would be rewritten, and each plugin built per platform |

The owner picked A on 2026-12-24, along with **add, change and hide, but never
delete**: the original always stays underneath and returns when the plugin is off.
They also dropped machine code as a requirement.

This reverses the "in-process plugins" part of ADR 0015, and ends the promise in
ADR 0017 that nothing hooks into the interface. A new ADR records both.

---

## What a plugin is

A folder. Which subfolders it has says what it does.

```
beat-puppet/
  plugin.json      the manifest
  inside/          Python that runs in Kroma. Has `activate`
  interface/       files that take the place of Kroma's, at the same paths as in gui/
  pages/           QML of its own: pages, and parts its other files use
  main.py  lib/    the background part, a separate process as today
  icons/  agreement.md
```

Every part is optional. Fetch Audio and Vocal Remover have only a background part.

### Changing the interface

A file in `interface/` is used in place of the one at the same path in `gui/`. It
usually wraps the original rather than copying it:

```qml
// interface/components/playback/PlayerBar.qml
import QtQuick
import "@kroma/components/playback" as Kroma
import "../../../pages"                      // Puppet.qml

Kroma.PlayerBar {
    Puppet { anchors.horizontalCenter: parent.horizontalCenter }
}
```

- `@kroma/` means "what would be here without me". With two plugins on one file,
  the upper one gets the lower one's version, and the lowest gets Kroma's. A
  plugin's own pages use it too, to build with Kroma's parts.
- `.js` files and theme files can be replaced in the same way, so a theme is a
  plugin that replaces a file in `gui/Nocturne/`.
- A path that matches nothing in `gui/` is an error, which catches typing mistakes
  and files that Kroma has since renamed.
- Plugins stack in order of id. When two change the same file, Settings says so.

Kroma does this with a Qt URL interceptor on the QML engine. It is only installed
when an enabled plugin replaces something or has a page.

### Changing a function

The manifest names the function and what goes around it:

```json
"functions": {
  "app.queue.queue_manager:QueueManager.advance": "hooks:advance"
}
```

```python
# inside/hooks.py
def advance(original, self, *args, **kwargs):
    ...                                   # before
    result = original(self, *args, **kwargs)
    ...                                   # after, or never call it at all
    return result
```

- Methods, slots, properties and module functions all work. A module function is
  replaced in every `app` module that imported it by name.
- Wrapping happens **before Kroma builds its services**, because a signal connected
  earlier keeps calling the old function.
- A wrapper has a switch. Switched off, it only calls the original.
- If a wrapper raises, the error is logged against the plugin and the caller gets
  the original's result. If the original had not run yet it runs then, and never twice.

### The `kroma` object

`activate(kroma)` in `inside/` is called once the services exist and before the
window loads.

| Member | What it does |
|---|---|
| `kroma.settings` | The plugin's settings, and a signal when they change |
| `kroma.on(event, function)` | Listens on the event bus. Undone when the plugin goes off |
| `kroma.call(method, params, done)` | Asks its own background part, without blocking the window |
| `kroma.expose(object)` | Makes a `QObject` reachable from its QML, as `pluginsVM.part("<id>")` |
| `kroma.service(name)` | Any object in Kroma's service registry |
| `kroma.on_window(function)` | Called with the main window once it is up |
| `kroma.data_dir`, `kroma.log` | Its own folder, and its own log |

`inside/` runs on the main thread. Slow work belongs in the background part. A
package that Kroma does not ship goes there too, because two plugins inside one
process cannot each have their own version of it.

### Shortcuts for common things

These are declared in the manifest and need no replaced file:

- **Pages.** A QML file with a title, an icon and a section of the sidebar. It
  behaves like Kroma's own pages: any panel, its own window, and in saved layouts.
  Two plugin pages can be open at once. When the plugin is gone, a saved layout
  puts something else there.
- **Menu commands.** `actions` gains `run`, a function in `inside/`, beside today's
  `openUrl` and `copy`.
- **Hidden pages.** `"hides": {"pages": ["import"]}` takes a page out of the
  sidebar. Settings cannot be hidden.
- **Settings**, as today.

### What stays the same between versions

Promised: the manifest, the `kroma` object, `@kroma/`, the rows a plugin sends and
gets, and the package format. One number, `PLUGIN_API_VERSION`, covers all of them.
It becomes 15, and a plugin's `api` must **equal** it.

It moves only when existing plugins would stop working. Adding something new does not
move it, so plugins are not refused for a change that never touched them.

Not promised: anything reached through `kroma.service` or `kroma.on_window`, any
replaced file and any wrapped function. If one that a plugin changes is gone, the
plugin is not loaded and Settings names it.

---

## When a restart is needed

**The plugin is not asked. Kroma reads it from the package before running anything.**

| The plugin… | Takes effect |
|---|---|
| has a background part, settings, menu commands, pages or hidden pages | at once |
| listens to events or exposes an object | at once |
| has a file in `interface/` | after a restart: Qt has already loaded the original |
| lists anything under `functions` | after a restart: Kroma's parts are already connected to the original |
| is updated or removed after its `inside/` code ran | after a restart: Python keeps the old code |
| is updated or removed after one of its pages was open | after a restart: Qt keeps the old page |

Interface files show in the package's file list and functions in its manifest, which
is also why the install screen can say "Starts after a restart" up front. For the
last two rows, Kroma knows what it has loaded itself.

- Kroma remembers what it loaded at launch and compares that with what is switched
  on now. Turning a plugin on and off again therefore clears the message.
- Until the restart, such a plugin stays entirely as it was, so it is never half on.
- Settings shows **Restart now**, which quits normally and starts Kroma again. The
  queue is restored as on any launch.
- Code that goes around all this, by assigning to one of Kroma's classes itself,
  cannot be noticed. The guide tells authors not to, or to set `"restart": true`.

---

## When something goes wrong

| What | What Kroma does |
|---|---|
| A function or file it changes is not in this Kroma | The plugin is not loaded. Settings names what is missing |
| `inside/` cannot be imported, or `activate` raises | Everything of that plugin is switched off for this launch, with the reason |
| A replaced file does not compile | Found before the window loads, by compiling each one by itself. The whole plugin is left out |
| The window still does not load | It is loaded again without any replaced files |
| A plugin raises while running | Logged. After three in one session its functions and events are switched off, and a toast says so |
| Kroma crashes or freezes while starting | The next launch leaves every inside part out and says which ones were on, with **Try again** and **Turn off** |

The last row uses a small file in the plugins folder. It is written before the first
inside part runs and removed a few seconds after the window is up. It holds the
process id, so a second copy of Kroma is not mistaken for a crash.

`--safe-mode` keeps working and covers inside parts too.

A plugin cannot replace the Plugins tab, the consent dialog or anything in
`app/plugins/`. That keeps the off switch within reach. It is a guard rail and not
security, since code running inside Kroma could get around it.

---

## The package

`.kpp` becomes a container of Kroma's own:

| Part | Contents |
|---|---|
| Magic and header length | Tells a `.kpp` from any other file |
| Header (JSON) | The whole manifest with its `api` number, what it was built for, and the path, size and SHA-256 of each file |
| Signatures (JSON) | None, one or several |
| Contents | All files, compressed together |

The header is readable without unpacking, so the install screen runs nothing. The
size limits, path checks and atomic install in `app/plugins/installer.py` stay.

### Compiled by default

- Python becomes bytecode. The plugin's own code loses its docstrings and comments.
- QML and `.js` become Qt's compiled form beside an **empty** file of the same
  name, which Qt accepts.
- One file works on Windows and Linux. No compiler is needed.

What stays visible: names of functions and properties, text and web addresses.

The cost is that a compiled plugin fits one Python version, and one Qt version if
it has QML. The header says which, and Kroma checks on install and at every launch.
A mismatch reads "Needs a build for this version of Kroma". Fetch Audio has no QML,
so only a new Python version affects it.

### With source, if the author prefers

`build-kpp --with-source` puts the source in instead. Such a plugin is never tied
to a Python or Qt version. It suits people with nothing to hide.

### Speed

Loading Fetch Audio's code took 139 ms from source the first time, 63 ms after
that, and 62 ms precompiled. Once loaded there is no difference.

---

## Signing

Cheap enough to include: checking takes about 35 lines of standard Python and 3 ms,
and signing needs only the `openssl` command. No new dependency.

- Kroma ships a short list of public keys it trusts, which at first is the owner's.
- A `sign-kpp` script in the plugins repository adds a signature to a finished
  package. It covers the header, and through it every file.
- A signature says one of two things: **made by** Kroma, or **endorsed by** Kroma.
  Endorsing someone else's plugin does not need their source or a rebuild.
- It covers one exact file, so each new version is signed again.
- A package changed after signing is refused.
- Ids that start with `kroma.` can only be installed when signed as made by Kroma.
- The private key stays out of both repositories. If it is lost or leaked, a Kroma
  release replaces the public one.

---

## What the user sees

Installing a plugin nobody vouches for:

```
Install Beat Puppet?
Version 1.0.0  ·  by Someone
A puppet that bounces on the player bar.

⚠ Not checked by Kroma
  It runs inside Kroma and can reach your files and your
  library. Only install it if you trust who made it.

It changes
  • 1 part of the interface: PlayerBar
  • 1 function: QueueManager.advance
Starts after a restart

                                    [ Cancel ]  [ Install ]
```

With a signature, the warning gives way to one line: "Made by Kroma" or "Endorsed
by Kroma". What it changes is always worked out from the package, never taken from
its description.

In Settings → Plugins:

```
[on ]  Beat Puppet                 Endorsed by Kroma    🗑
       Restart Kroma to turn this on.   [ Restart now ]

[on ]  Night Player                Not checked          🗑
       Also changes the player bar: Beat Puppet
```

---

## A clean break

Today's plugins stop working, installed or not. The two official ones are updated and
released together with the Kroma that needs them.

**What the user sees.** Settings lists the old plugin by its id, with "Made for a
different version of Kroma. Install a version made for this one." Whether it was on,
its settings, its accepted terms and every id it gave to tracks stay in the library,
so installing the new version carries on where the old one stopped.

**What it saves:**

| Goes | Because |
|---|---|
| Translating rows both ways in `app/plugins/providers.py`, about 100 lines, and its mirror image in Fetch Audio | Rows were respelled so that plugins in any language could write them. Plugins are Python, so they now use the row Kroma uses itself. Kroma still checks each one and drops ids the plugin did not declare |
| `MIN_PLUGIN_API_VERSION`, `KPP_FORMAT_VERSION` and `MIN_KPP_FORMAT_VERSION`, with their range checks and messages | One number that must match |
| `is_compatible` and `incompatibility_reason` | `api` is checked first, and a wrong one is an unreadable manifest like any other |
| `backend` in the manifest | Python was the only choice, and the file is always `main.py` |
| `contributes.pages` as it is today | It only gave a search source its title and icon, which move to the source. "Page" then means one thing |
| `provides.importSources` | The same sources are listed under `contributes` |
| Ids written as `<plugin>/<name>`, and programs written as a bare name | One spelling each |
| `homepage` | Nothing shows it |

The process, the messages and the crash handling stay. They are not there for old
plugins: they keep a slow or crashing plugin from taking Kroma with it.

**Also part of moving over:**

- The code that writes a `.kpp` goes into Kroma's `sdk/` folder, so Kroma's tests
  can write and read packages. `build-kpp` in the plugins repository calls it.
- Releases include the whole Python standard library, as `kroma-plugin-host` does
  now, so `inside/` can import any of it.
- `app/versions.py` names the Python version that releases use, and a test keeps
  the release workflow in step with it.

Documents to change: a new ADR, [PLUGIN_API.md](../../PLUGIN_API.md), the component
page and [the simple explanation](../../systems/plugins.md). The first two are out of
date already: they say Kroma refuses unknown kinds of id, which it now keeps, and
PLUGIN_API.md leaves out `instrumentals`, `writeTag` and `file` and `folder` settings.
[Versioning](../../architecture/cross-cutting/versioning.md) lists the numbers that go.

---

## Order of work

The plan has a phase for each step, and one before them for the clean break.

1. **Inside Kroma.** After the clean break, so that nothing new is built on what goes.
   Interface files, functions, the `kroma` object, restart and recovery. *Done when* a
   puppet loaded from a folder with `KROMA_PLUGIN_DIR` sits on the player bar and moves
   to the beat, and a broken one leaves Kroma running.
2. **The package.** The new container, compiling, signing and the install screen. *Done
   when* a signed, compiled puppet installs in a release build on Windows and Linux.
3. **Shortcuts.** Pages, menu commands and hidden pages. *Done when* a plugin page
   opens in a panel and a window, and survives a restart.

Release Kroma after step 2, not between 1 and 2. Otherwise users have to replace their
plugins twice.

### Sound can wait

Nothing in the three steps depends on it, and adding it later changes none of them.

**Hearing the sound works already.** A plugin takes the players from
`kroma.service("audio_backend")` and gives each one a `QAudioBufferOutput`. Kroma has
two players and swaps them when vocals are switched, so a plugin must listen to both.

**Changing the sound needs a new stage in the player.** Qt's own output offers volume,
mute and device, and nothing that alters what is heard. The stage goes in
`native/playback/`, between Qt's decoder and the speaker, and Kroma would then send its
own sound through it. The work is keeping crossfades, seeking, pausing and device
changes right. Python only gives that file orders such as load, seek and set volume, so
the change stays inside it. It would get its own design, which also settles how a
package carries a native library.

---

## What was tested, and what was not

Tried in throwaway code against the real interface, offscreen on Linux:

| Claim | Result |
|---|---|
| Two plugins stacked on the player bar, compiled, no source present | Both drawn, no warnings |
| A replaced `.js` file, and a replaced theme file | Both took effect |
| A plugin that does not compile, beside a good one | Refused before loading. The good one worked |
| A plugin's page added while Kroma runs, built with Kroma's player bar | Drawn, no warnings |
| Wrapping a slot and a property that QML uses | Works, on existing objects too |
| Wrapping after signals are connected | Keeps the old function, hence "before the services" |
| Fetch Audio from bytecode alone | Starts and answers |
| A plugin sending Kroma's own row, checked in 31 lines instead of 148 | Same result for one full row, and an undeclared id was dropped. Files and artist or album answers add a little more |
| Listening to Kroma's player, muted, through a vocals switch and a seek | Sound arrives every 20 ms, and every beat of a test track was found |
| Sending sound through our own code before the speaker | Keeps time. A rough version dropped out once in 6 seconds |
| Loading the window again after a replaced file broke it | Works with the same engine, once the swap is off. A new engine fails |
| Cost at launch | About 50 to 80 ms, plus 30 to 115 ms to check the files |
| A signature made by `openssl`, checked in Python | Accepted. One changed byte is refused |

**Not tested:** Windows, a release build and an AppImage. Step 2 adds a plugin to the
smoke test that every release build runs, which covers all three. The AppImage
launcher must keep `qmlc-read` in `QML_DISK_CACHE`, or compiled QML stops loading.

### Tests to write

- Stacking order, `@kroma/` from each level, and a path that does not exist.
- Wrapping each kind of function, a wrapper that raises before and after calling the
  original, and switching one off.
- Every row of the two tables above, for restarts and for failures.
- Turning a plugin off, restarting, and finding nothing of it left.
- Packages: written and read back, changed after signing, wrong key, wrong Python,
  hostile paths, and no source text in a compiled one.

---

## Left to the builder

- How plugin pages get their place in `gui/components/docking/Workspace.js`, where a
  page is a position in a list. What is saved must be the plugin page's id, never a
  position that moves when plugins change.
- How Kroma starts itself again on each platform. `handoff_environment` in
  `app/update/apply.py` already prepares the environment.
- Exact wording, and how long after the window appears a launch counts as good.
