# Plugin API

Read this if you are **writing a plugin** for Kroma Player: something that finds or
fetches music, or that changes how Kroma looks and works.

**Prerequisites:** none for writing one. For why plugins are shaped like this,
[ADR 0015](architecture/decisions/0015-online-features-are-out-of-process-plugins.md) and
[ADR 0025](architecture/decisions/0025-plugins-run-inside-kroma.md);
for how Kroma's side works, [plugins](architecture/03-components/plugins.md).

**API version 15.** A plugin's `api` has to equal `PLUGIN_API_VERSION` in
`app/versions.py`. Any other is refused when it is installed, and one that was
installed already is listed in Settings → Plugins with the reason and never
started. The number moves only when existing plugins would stop working.

---

## What a plugin is

A folder with a `plugin.json`, and whichever of these parts it needs:

```
example-plugin/
  plugin.json          the manifest — everything Kroma can know without running it

  main.py              the background part: a process of its own; ends in plugin.run()
  lib/                 the pure-Python packages it needs

  inside/__init__.py   code that runs in Kroma; has activate(kroma)
  interface/           files that take the place of Kroma's, at the same paths as in gui/
  pages/               QML of its own: pages, and what the files in interface/ use

  agreement.md         terms the user agrees to before it can be turned on
  icons/source.svg     pictures the manifest names
```

| You want to | Write |
|---|---|
| Find, identify or fetch music, or make instrumentals | [the background part](#the-background-part) |
| Run a program, use a package Kroma does not ship, or do anything slow | the background part |
| Add a page, or hide one of Kroma's | [a page](#a-page-of-your-own) |
| Change what is on the screen | [`interface/`](#changing-the-interface) |
| Add a command to a song's menu | [an action](#contributes) |
| Change what Kroma does, or react to it | [`inside/`](#code-inside-kroma) |

One plugin can do all of it. Whatever it does, **it adds, changes or hides, and never
deletes**: Kroma's own files and functions stay underneath, and are back when it is off.

---

## The background part

Kroma starts `main.py` as its own process and talks to it in JSON-RPC 2.0 over stdin
and stdout, one message per line. It never touches the library: it answers questions,
returns rows and writes files into folders it is handed, and Kroma does every database,
vault and tag write itself.

It runs under an interpreter that sees **the standard library, the SDK
(`kroma_plugin`), the plugin's folder and its `lib/`** — nothing else. From a
source checkout that is `python -I -S app/plugins/host_entry.py <dir>`; in a
release it is the `kroma-plugin-host` executable shipped beside Kroma. Both see
the same thing, so a plugin that works for its developer works for its users.
The packages Kroma itself uses are not importable, in either.
The working directory is the plugin's folder.

The questions are in [the protocol](#the-protocol), and the Python side of it is
[the SDK](#the-sdk--kroma_plugin).

---

## Changing the interface

A file in `interface/` is used in place of the one at the same path in `gui/`. Rather
than copy the original, put yourself around it:

```qml
// interface/components/playback/PlayerBar.qml
import QtQuick
import "@kroma/components/playback" as Kroma
import "../../../pages"                        // your own Puppet.qml

Kroma.PlayerBar {
    Puppet { anchors.bottom: parent.top }
}
```

- **`@kroma/`** is `gui/` as it would be without you. If another plugin changes the same
  file, you get its version, and it gets Kroma's. Use it for any of Kroma's parts, in
  `pages/` as well.
- **`.js` files and the theme** in `gui/Nocturne/` are replaced in the same way.
- **To hide something**, wrap it and set `visible: false`, and its height or width to 0 if
  it keeps its place. An empty `Item` does not do: Kroma sets properties on the original,
  and a window that finds them missing does not open.
- A file whose path matches nothing in `gui/` keeps the plugin from loading. That catches
  a typing mistake, and a file Kroma has renamed.
- Plugins go in order of id, and the last one is on top. Settings says so when two
  change the same file.
- `PluginsTab.qml` and `ConsentDialog.qml` cannot be replaced.

Kroma's files are its own and change with any version. The less of one you rely on, the
longer your plugin works.

### A page of your own

Name a QML file in the manifest, and it is a page like Kroma's: in the sidebar, in a panel
beside others, in a window of its own, in saved workspaces, and there again after a restart.

```json
"contributes": {
  "pages": [
    { "id": "dance-floor", "title": "Dance floor", "icon": "disc",
      "section": "Now playing", "file": "pages/DanceFloor.qml" }
  ]
}
```

```qml
// pages/DanceFloor.qml
import QtQuick
import Quilt.Controls as C
import "@kroma/components/artwork" as Kroma

Item {
    Kroma.CoverArt {
        id: cover
        anchors.centerIn: parent
        width: 200; height: 200; tier: 512
        hash: playerVM.current_track_cover_hash
    }
    C.Label {
        anchors { top: cover.bottom; topMargin: 16; horizontalCenter: parent.horizontalCenter }
        text: playerVM.is_playing ? "Dancing" : "Play something"
    }
}
```

- **It gets the size of its panel**, which can be as narrow as 220. Kroma draws the title.
- **`section`** is where it stands in the sidebar: `Library`, `Now playing` or `Tools`, which
  is the default. With several panels, one in `Now playing` opens where the queue and the
  lyrics do, and any other where the library is.
- **`icon`** is a name from Kroma's own icons.
- **It is built when it is first opened**, and keeps its state while it is out of sight. When
  the plugin is turned off it goes at once, and the panel shows the page before it.
- It has [Kroma's view models](VIEWMODELS.md), and your own object from
  `pluginsVM.part("<your id>")`.
- **Do not load a file by its address later on**, as `Loader { source: "More.qml" }` does,
  unless a click does it. Qt then waits for a thread that needs Python, and if Python is
  waiting for the page, Kroma stands still. Write `Loader { sourceComponent: More { } }`: the
  file is then loaded with the page, and built when it is needed.

### Hiding a page of Kroma's

```json
"hides": { "pages": ["statistics"] }
```

takes a page out of the sidebar and the menu of pages. What leads to it from somewhere else
still does: with `import` hidden, *Import* on an album works. Every page can be hidden but
Settings: `home`, `search`, `songs`, `albums`, `artists`, `playlists`, `statistics`, `queue`,
`lyrics`, `details`, `artwork` and `import`.

---

## Code inside Kroma

`inside/` is a Python package that Kroma imports. It has PySide6, everything else Kroma
ships and all of `app`. **It runs on the main thread, so anything slow freezes the
window**: do that in the background part, and ask for it with `kroma.call`. Only a function
you name under [`functions`](#functions) may run on another thread.

A release of Kroma has the parts of Qt that Kroma uses and not all of PySide6. Charts, Graphs,
Quick 3D, Pdf and WebEngine are among those that are missing, though you may have them while
you work on the plugin. The list is `excludes` in `kroma-player.spec`.

Import your own modules with a dot: `from . import hooks`. What is in `lib/` is only for
the background part, because two plugins in one process cannot each have their own
version of a package.

### `activate(kroma)`

Called when the plugin starts. At a launch that is once Kroma's services exist and before
the window does. A plugin that goes on without a restart is started in the open window, and
once more each time the user turns it on again. Its modules are only imported the first time,
so what they hold is still there.

```python
from PySide6.QtCore import QObject, Signal


class Puppet(QObject):
    jumped = Signal()


def activate(kroma):
    puppet = Puppet()
    kroma.expose(puppet)
    kroma.on("track.added", lambda *_: puppet.jumped.emit())
```

| Member | |
|---|---|
| `kroma.settings` | `.get(key, default)` reads one of your settings; `.changed` is a signal |
| `kroma.on(event, function)` | Listens on Kroma's event bus. The [events](architecture/cross-cutting/events-and-invalidation.md) are its own, and so is what they carry. Of a track or an album take only the `id`, and look it up with a service: it may come from an import that is still at work on it |
| `kroma.expose(object)` | What your QML gets from `pluginsVM.part("<your id>")`. One `QObject` |
| `kroma.call(method, params, done)` | Asks your own `main.py`. `done(result, error)` comes back on the main thread: `error` is `""`, or what went wrong and `result` is `None`. There is no time limit |
| `kroma.service(name)` | One of Kroma's own objects, by its name in `app/bootstrap.py` |
| `kroma.on_window(function)` | Calls it with the main window once that is up |
| `kroma.on_off(function)` | Calls it when the plugin is turned off, or Kroma closes |
| `kroma.data_dir` | A folder of your own on this computer, as a `Path` |
| `kroma.log` | A logger, in Kroma's log under `plugin.<your id>` |

Whatever you ask for here is taken back when the plugin is turned off, so there is
nothing to clean up. **What you do through `kroma.service` or `kroma.on_window` is not.** Say
how to undo it, or your plugin goes on when it is off, and does it twice when it is on again:

```python
def activate(kroma):
    player = kroma.service("player_view_model")
    player.is_playing_changed.connect(dance)
    kroma.on_off(lambda: player.is_playing_changed.disconnect(dance))
```

### `functions`

To go around one of Kroma's functions, name it in the manifest with yours:

```json
"functions": {
  "app.queue.queue_manager:QueueManager.advance": "hooks:advance"
}
```

```python
# inside/hooks.py
def advance(original, self, *args, **kwargs):
    ...                                        # before
    result = original(self, *args, **kwargs)
    ...                                        # after, or never call it at all
    return result
```

It is `module:function` or `module:Class.method`. Methods, slots and properties work, and
so do functions of a module, wherever Kroma has imported them. Nothing in `app.plugins`
can be named.

If your function raises, whoever called it gets the original's result, and the original
never runs twice. If the function you name is not in this Kroma, the plugin is not loaded
and Settings says what is missing.

**Your function runs on the thread that called Kroma's**, and that is not always the main one:
an import adds its tracks from a thread of its own. If it may be, touch nothing of Qt's there
but a signal of a `QObject` that you made in `activate`. Emitting one is safe from any thread,
and what is connected to it runs on the main one.

**Do not assign to Kroma's classes yourself** (`QueueManager.advance = mine`). Kroma cannot
see it, so it would not be undone, and the user would not be told to restart. If there is
no other way, put `"restart": true` in the manifest.

### When Kroma has to restart

You do not have to say. Kroma sees it from what the plugin has, and offers **Restart now**.

| The plugin | Goes on and off |
|---|---|
| has only a background part, settings, pages, or code in `inside/` | at once |
| has a file in `interface/`, names `functions`, or says `"restart": true` | when Kroma restarts |

Updating or removing a plugin waits for a restart as well if its `interface/` or `inside/`
was loaded, or one of its pages was opened.

### When something goes wrong

| | |
|---|---|
| `inside/` cannot be imported, `activate` raises, or a file in `interface/` does not compile | All of the plugin is left out, and Settings says why |
| It raises three times while Kroma runs | Its functions, events, commands and pages are switched off, and the user is told |
| A page does not compile | Its panel says that it could not be opened, and Kroma's log says why |
| Kroma crashes or freezes while it starts | The next launch leaves out every plugin with `inside/`, `interface/` or a page, and asks |

---

## While you work on it

Point `KROMA_PLUGIN_DIR` at the plugin's folder, or at a folder of plugins, and Kroma runs
it from there. Several are separated by the platform's path separator. A change to
`interface/`, `pages/` or `inside/` shows after a restart, and one to the background part
when the plugin is turned off and on.

Nothing has to be built or signed for this, whatever its `id`.

---

## Making a `.kpp`

A plugin is handed out as one file. `build-kpp`, in the
[plugins repository](https://github.com/KromaKobra/kroma-player-plugins), makes it from any
folder:

```bash
scripts/build-kpp path/to/example-plugin      # → dist/<id>-<version>.kpp
```

A `.kpp` is a file format of Kroma's own: the manifest, a list of files with their sizes
and hashes, any signatures, and the contents, compressed together. Everything in the folder
goes in, except `tests/`, `requirements.txt`, dotfiles and Python's caches.

### It is compiled

The package holds no source, unless you ask for it with `--with-source`.

| In your folder | In the package |
|---|---|
| Python, in `inside/`, `main.py` and the modules beside it | Bytecode, **without docstrings and without `assert`** |
| Python in `lib/` | Bytecode that keeps both, since some packages use them |
| QML and JavaScript | Qt's bytecode, beside an empty file of the same name |
| `sidecar/` | As it is. It is for code that another Python runs, one that the user has |
| Everything else | As it is |

- **Do not rely on `assert`** for anything your plugin needs. Python leaves them out when it
  compiles like this.
- Compiling makes your source hard to get back, not secret. The names of functions and
  properties, texts and web addresses can still be read, so never put a password or a
  private key in a plugin.
- **Bytecode fits one version.** Python's fits the one Kroma's releases run, which is
  `RELEASE_PYTHON` in `app/versions.py`, and QML's the same `6.x` of Qt. When Kroma moves on,
  build the plugin again. A plugin without QML does not depend on Qt.
- With `--with-source` it runs on any version. Its code can then be read by anyone, and the
  first start after installing it is a little slower.

### What is refused

| Kroma says | Why |
|---|---|
| Made for a different version of Kroma. Install a version made for this one. | Its `api` is not Kroma's, or it is from before the format changed |
| Needs a build for this version of Kroma. | It is compiled for another Python or Qt. This is checked at every launch too, so an update of Kroma can turn a plugin off until there is a new build |
| This plugin was changed after it was signed. | A file or the manifest is not what was signed |
| Only Kroma can sign plugins whose id starts with "kroma." | Choose an `id` of your own |

A package that is damaged, or has a file name that could lead out of its folder, is refused
as well. The limits are 10,000 files, 256 MiB for one and 512 MiB together.

### What the user is shown

Before it is installed, Kroma lists what the plugin changes: how many parts of the
interface and which, which functions, the pages it adds and hides, and whether it starts
after a restart. **It works this out from the package.** Only `declares` is taken from you, and is introduced with "It
says it".

Above that stands who vouches for it:

| | |
|---|---|
| **Not checked by Kroma** | With a warning. Every plugin starts out like this, and it works all the same |
| **Endorsed by Kroma** | Kroma's owner has looked at this very file and signed it |
| **Made by Kroma** | It is one of Kroma's own |

A signature covers one file, so a new version is unsigned until it is signed as well.

---

## The manifest — `plugin.json`

An annotated example. Every key not marked *required* may be left out.

```jsonc
{
  "id": "example.music",              // required. lower case, at least one dot; permanent
  "name": "Example Music",            // required. what the user sees
  "version": "1.0.0",                 // required
  "api": 15,                          // required. the API version it was written for
  "author": "Someone",
  "description": "Search and fetch from Example Music.",
  "icon": "icons/source.svg",         // a file inside the plugin

  "requires": {
    "programs": [
      { "name": "ffmpeg", "versionArgs": ["-version"] },
      { "name": "fetcher", "minVersion": "2026.08.19",
        "purpose": "Fetches the audio.",
        "install": "winget install --id=Example.Fetcher -e" }
    ]
  },

  "functions": { "app.module:Class.method": "hooks:name" },   // see Code inside Kroma
  "hides": { "pages": ["statistics"] },                       // see Hiding a page of Kroma's
  "restart": true,                    // only if you change Kroma in a way it cannot see

  "consent": "agreement.md",          // terms shown before it can be turned on
  "declares": ["network", "runs-programs"],

  "externalIds": [
    { "entity": "track", "provider": "example", "kind": "song", "role": "recording",
      "label": "Example id or link", "sourceLabel": "Example Music",
      "url": "https://example.org/watch?v={value}",
      "parse": ["^([A-Za-z0-9_-]{11})$", "[?&]v=([A-Za-z0-9_-]{11})"],
      "tagScan": ["example\\.org/watch\\?v=([A-Za-z0-9_-]{11})"],
      "readTags": ["EXAMPLEID"], "writeTag": "EXAMPLEID",
      "csvColumns": ["example_id"],
      "icon": "icons/source.svg" }
  ],

  "provides": {
    "trackSources": [ { "id": "search", "query": true, "label": "Example Music", "icon": "globe" } ],
    "identity":  { "entities": ["track", "artist", "album"] },
    "metadata":  { "entities": ["track", "artist", "album"], "albumTracks": true },
    "artwork":   { "entities": ["artist", "album"] },
    "audio":     { "roles": ["recording", "instrumental"], "accepts": ["example:song"] }
  },

  "contributes": {
    "importSources": [
      { "id": "link", "label": "From an Example link", "input": "text",
        "prompt": "Paste a link to a song or an album." }
    ],
    "actions": [
      { "id": "open", "label": "Open on Example", "icon": "external", "on": ["track"],
        "openUrl": "https://example.org/watch?v={track/example/song}" },
      { "id": "copy-id", "label": "Copy Example ID", "icon": "copy", "on": ["track"],
        "copy": "{track/example/song}" },
      { "id": "shake", "label": "Shake it", "icon": "disc", "on": ["track"],
        "run": "moves:shake" }
    ],
    "pages": [
      { "id": "dance-floor", "title": "Dance floor", "icon": "disc",
        "section": "Now playing", "file": "pages/DanceFloor.qml" }
    ],
    "settings": {
      "quality": { "type": "enum", "label": "Audio quality",
                   "values": ["best", "smaller"], "default": "best",
                   "description": "Smaller re-encodes to a lower bitrate." }
    }
  }
}
```

### Identity and compatibility

- **`id`** matches `^[a-z0-9]+(\.[a-z0-9-]+)+$` — `author.name`. It names the
  plugin's folder, its settings and every id it contributes, and the vault
  records which plugins are enabled by it, so it never changes. Ids that start with
  `kroma.` are for plugins made by Kroma.
- **`api`** is checked before anything else. When it is not Kroma's own number the
  rest is not read, so the plugin is listed by its id.

### `requires.programs`

Programs the plugin runs, each an object with a `name`, found on `PATH` by Kroma (or beside its executable).
Each is shown in Settings → System with whether it was found, its version, and
`install` as a copyable command when it was not. `minVersion` marks an older
copy *out of date*; a version string Kroma cannot read is never called stale.
The resolved paths arrive in `initialize` as `programs` — use those rather than
searching `PATH` yourself, so what runs is what the user was shown.

### `consent` and `declares`

`consent` names a Markdown file. With one, the plugin cannot be turned on until
the user has read and agreed to that text; agreement is recorded as a hash of
the file, so **changing a single character asks again**. `declares` is what the
install screen tells the user before anything is written — `network`,
`runs-programs`, `files-outside-vault`. It is a statement, not a sandbox.

### `externalIds`

The kinds of id the plugin understands, and everything the core needs to handle
them *without starting the plugin*.

| Key | Meaning |
|---|---|
| `entity`, `provider`, `kind` | Which id. `provider:kind` is its key everywhere (`example:song`). Lower case letters, digits, dots and dashes. |
| `role` | Tracks only: `recording` (the track itself) or `instrumental` (where its instrumental came from). |
| `label` | What a field holding it is called — the editors' hint text. |
| `sourceLabel` | What the source is called — "Identified on …", the SOURCE column, link buttons. |
| `url` | A link template with `{value}`. Drives the artwork click, the info panel and the editors. |
| `parse` | Regexes, each with exactly one group, read against what a user pastes. Tried as a full match, then as a search. Without them the field is read-only. |
| `tagScan` | Regexes run over a file's comment tags at import, to find an id inside a link. |
| `readTags` | Tag names whose whole value is an id (`EXAMPLEID`). |
| `writeTag` | Tracks only: the tag Kroma keeps this id in, inside the track's own file. Not one of Kroma's own tags. |
| `csvColumns` | CSV headers that hold this id. |

**Any kind can be declared**, and Kroma keeps ids of it with the track, artist or
album. An id of a kind the plugin did not declare is dropped from whatever it sends.

### `provides`

Which questions the plugin answers — each is a request below. `audio.accepts`
lists the keys a row must carry for the plugin to fetch it, and must be keys
`externalIds` declares. `instrumentals` is `{}`: it says the plugin can make a
backing track from a mix.

A `trackSources` entry has a `label`, which is what the Search page calls it, and may
have an `icon`, a name from Kroma's own icons. It also says **how Kroma should ask it**. Kroma assumes
nothing about what is behind a source — a catalogue across a network, a folder,
a list you keep — so the asking policy is yours to state, and each of these is
optional:

| Field | Default | Means |
|---|---|---|
| `minQuery` | 2 | Shorter queries are not sent (0–100) |
| `pageSize` | 20 | Rows asked for at a time — the `limit` of each request (1–500) |
| `maxRows` | 100 | The most a query is grown to, a page at a time; the last page asks only for what is left (1–10000) |
| `cacheSeconds` | 600 | How long Kroma reuses an answer for the same query; 0 never does (0–86400) |
| `searchAsYouType` | false | Ask as the query changes, rather than only when the user submits |

The defaults suit a source behind someone else's server: asked deliberately,
conservatively, with answers reused. A source that is cheap to ask can say so.
A value out of range refuses the manifest at install, so you hear about it.
When the source cannot be asked at all — no network, a refused request —
**raise** rather than answering `[]`: an empty answer reads as "found
nothing", and the user is not offered *Try again*. When two enabled plugins provide the same kind, the
user orders them in Settings → Plugins and the first is asked first.

### `contributes`

What the GUI draws for it. Write an `id` without the plugin's name: `link` becomes
`example.music/link`.

- **`importSources`** — Import menu entries. `input` is `text` (a line, with
  `prompt`) or `file` (a picked file, with `filters`).
- **`actions`** — rows in a track's context menu, for one track at a time. Each has exactly
  one of these:
  - `openUrl` (an http(s) URL) or `copy` (text), with `{entity/provider/kind}`
    placeholders. It is not shown for a row that cannot fill them.
  - `run`, a function of yours in `inside/`, written `module:function`. It is shown for every
    track in the library.

    ```python
    # inside/moves.py
    def shake(kroma, item):                    # item is {"context": "track", "id": 42}
        track = kroma.service("track_service").get_track_by_id(item["id"])
        kroma.log.info("Shaking %s", track.title)
    ```

    `kroma` is what `activate` was given. It runs on the main thread, so leave anything slow
    to `kroma.call`. If the function does not exist, the plugin is not loaded.
- **`pages`** — see [A page of your own](#a-page-of-your-own).
- **`settings`** — a form in Settings → Plugins. Types `bool`, `enum`
  (`values`; the default is the first if not given), `int` (`min`, `max`,
  clamped), `string`, and `file` (with `filters`) and `folder`, which are paths the
  user picks. Values arrive in `initialize` and in
  `settingsChanged`.

---

## The protocol

JSON-RPC 2.0, **one JSON object per line**, UTF-8, on the plugin's stdin
(Kroma → plugin) and stdout (plugin → Kroma). stderr is the plugin's log and is
kept by Kroma. Requests may arrive concurrently and be answered in any order;
the SDK runs each on its own thread.

**stdout belongs to the protocol.** One stray `print()` corrupts it. The SDK
moves the real stdout aside before your code runs and points file descriptor 1
at stderr, so libraries that print, and programs you start, cannot reach it.

### Lifecycle

| Message | Direction | |
|---|---|---|
| `initialize` | request → | `{api, hostVersion, dataDir, programs: {name: path or null}, settings, consented}`. Answer `{methods: [...]}`. Must answer within 15 s. |
| `ping` | request → | Answer anything. |
| `settingsChanged` | notification → | `{settings, consented}` — the user changed a setting, or agreed. |
| `cancel` | notification → | `{id}` — stop the request with that id; answer it with error `-32800`. |
| `shutdown` | request → | Answer, then exit. stdin closes after it; exit on EOF too. |
| `progress` | ← notification | `{id, stage, percent?}` — for a long request; leave `percent` out when it is unknown. |
| `log` | ← notification | `{level, message}` — optional; stderr works as well. |

Kroma starts a plugin on first use and stops it after five idle minutes. A
plugin that dies is restarted on the next call, after a short backoff; one that
fails to start three times in a row is turned off with the reason shown.
`dataDir` is the plugin's own persistent folder.

### Requests

Each is sent only to a plugin whose manifest `provides` it.

| Method | Params | Result |
|---|---|---|
| `trackSource.rows` | `{source, query, offset, limit}` | `{rows: [Row]}` |
| `identify` (a file) | `{entity: "track", file: File, options: {filenameFallback}}` | `{match: Row or null}` |
| `identify` (a row) | `{entity: "track", row: Row, options: {}}` | `{match: Row or null}` |
| `identify` (an artist or album) | `{entity, name, tracks: [Row]}` | `{external_ids: Ids}` — empty when unsure |
| `metadata.get` | `{entity, external_ids: Ids}` | `{row: Row or null}` — for an artist or album, `{name, artwork_urls, external_ids}` |
| `album.tracks` | `{external_ids: Ids}` | `{rows: [Row]}` in the release's order |
| `artwork.get` | `{entity, external_ids: Ids, outputDir}` | `{file}` inside `outputDir`, or `{urls: [url]}` best first |
| `audio.get` | `{row: Row, kind: "recording" or "instrumental", outputDir}` | `{file, row?: Row}` — the file inside `outputDir`; `row` if fetching taught you more |
| `importSource.resolve` | `{source, input}` | `{rows: [Row]}` |
| `instrumental.make` | `{input, duration, outputDir, track: {title, artist}}` | `{file}` inside `outputDir`, as long as `duration` says |
| `instrumental.status` | `{}` | `{ready, message}` — optional. Whether one could be made now, and if not, why |

`Ids` is `{"provider:kind": value}`, as in a row's `external_ids`. `source` is the local id from the manifest (`search`, `link`), without the
namespace. Timeouts: 45 s for `trackSource.rows`, 90 s for lookups, 150 s for
`instrumental.status`, none for `audio.get` and `instrumental.make` — the user
cancels those. Report progress on anything long.

A file you return must be **inside the `outputDir` you were given**, which
Kroma created for that request and deletes afterwards; a path anywhere else is
refused. Kroma transcodes, tags and files it — return whatever format the
source gave you.

`audio.get` is refused by the SDK, before your handler runs, unless the user
has agreed to the plugin's terms. Kroma checks the same thing before sending.

### The `Row`

The same row Kroma uses itself. Send what you know and leave the rest out.

```jsonc
{
  "title": "Song", "artist": "Artist, Featured", "album": "Album",
  "duration": 215,                       // seconds
  "release_date": "2024-05-01",          // or "2024". Kroma sends it as 20240501
  "external_ids":  { "example:song": "Xq7Lm2Pz9Ka" },       // "provider:kind": value
  "alternate_ids": { "example:song": ["Ab1Cd2Ef3Gh"] },
  "artwork_urls": [ "https://…/large.jpg", "https://…/small.jpg" ],   // best first
  "cover_url": "https://…/small.jpg",                                  // for a list
  "artist_refs": [ { "name": "Artist", "external_ids": { "example:artist": "UC…" } } ],
  "album_ref": { "name": "Album", "external_ids": { "example:release": "MPREb_…" } },
  "isrc": "…", "genres": "House, Garage", "bpm": 128, "musical_key": "C#m", "copyright_text": "…"
}
```

- **`artist`** is what is shown and written to the file. **`artist_refs`** names each
  artist, which keeps "Tyler, The Creator" one artist and carries their ids.
- **`alternate_ids`** are other ids for the same recording — the music-video upload
  of a song, say — so Kroma can recognise a track it already holds under either.
- Kroma fetches `artwork_urls` itself, best first, stopping at the first that works.
- What is left out means "not known here", never "there is none".
- An id of a kind your manifest does not declare for that entity is dropped, and so
  is anything that is not in this list.

A `File` (what `identify` gets for a local file) is
`{path, name, title, artist, album, duration, release_date, external_ids, from_csv}`.

### Errors

Standard JSON-RPC errors, plus:

| Code | Meaning | `data` |
|---|---|---|
| `-32800` | Cancelled | |
| `-32001` | A required program is missing | `{program}` — Kroma names it and points at Settings → System |
| `-32002` | Consent required | |
| `-32601` | Method not found | |

Any other error's `message` is shown to the user, so write it for them.

---

## The SDK — `kroma_plugin`

`sdk/python/kroma_plugin.py`, one file, standard library only, on the plugin's
path automatically.

```python
from kroma_plugin import Cancelled, Plugin, PluginError, ProgramMissing

plugin = Plugin()


@plugin.on_initialize
def started(p):
    # p.settings, p.programs, p.data_dir, p.consented, p.host_version
    ...


@plugin.handler("trackSource.rows")
def rows(request):
    query = request.params["query"]
    request.progress("searching")         # a percent too, when you know one
    request.check()                       # raises Cancelled if Kroma said stop
    return {"rows": [...]}


@plugin.handler("audio.get")
def fetch(request):
    path = plugin.program("fetcher")      # the resolved path, or raises ProgramMissing
    ...
    return {"file": str(produced)}


plugin.run()
```

- `request.stopped` says whether Kroma cancelled the request;
  `request.stopped_check` is the same as a callable, for libraries that take a
  `should_stop`; `request.cancelled` is the underlying `threading.Event`.
- `plugin.program(name)` is the path Kroma resolved, or raises
  `ProgramMissing(name)`.
- Raise `PluginError(message)` for a failure the user should read, and let
  `Cancelled` propagate.
- `plugin.log(message, level)` and `plugin.notify(method, params)` for the rest.

---

## Rules worth knowing before you start

- **Never write to the library** from the background part. Return rows; Kroma decides
  what to keep. An id Kroma already holds for a row is never replaced by one a plugin returns,
  and an id another row holds is never taken.
- **Return ids, not guesses.** For `identify` on an artist or album, an empty
  answer is right whenever you are not sure: an id written wrongly is wrong for
  good, and so is every picture fetched from it.
- **Inside Kroma, go through its services**, on the main thread. The library has one
  database session for the whole application, and two threads that use it at once damage
  what is being saved.
- **Vendor pure-Python dependencies into `lib/`.** Compiled extensions are tied
  to one Python and one platform, and the release's interpreter is not yours.
  Programs go in `requires.programs` for the user to install.
- **Changing your terms asks every user again.** That is the point of hashing
  them.

Two complete, real examples are in the
[plugins repository](https://github.com/KromaKobra/kroma-player-plugins): Fetch Audio
Online (`kroma.fetch-audio`) for the background part, and Beat Puppet
(`kroma.beat-puppet`) for the parts inside Kroma.
