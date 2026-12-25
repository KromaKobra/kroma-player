# Degradation

Read this if something is missing from the machine and you need to know what the
application will still do — or if you are adding a feature that depends on
something the app cannot guarantee is there.

**Prerequisites:** [Context](../01-context.md).

---

## The principle

**Every external dependency is optional, and the application always starts.**

There are exactly two exceptions, stated up front so the rest of the page can be
read as absolute.

**No vault.** Without one there is no library, and `main()` exits with 0 if the
user closes the setup window without choosing one. That is not a degraded mode;
it is the user declining to have a library.

**A vault this build cannot open.** `check_vault()` refuses a vault stamped with
a newer layout version and sends the user back to the picker with the reason.
This is the only place the application declines to proceed with something it
*could* open, and it earns it: the alternative is not a broken window but a
damaged library, because an older build would find a database ahead of its own
`SCHEMA_VERSION`, apply no migrations, and write into a layout it does not know.
See [versioning](versioning.md#the-vault-gate) and
[ADR 0011](../decisions/0011-the-vault-carries-a-layout-version.md).

Everything else follows one rule: **a missing dependency disables the feature
that needs it and nothing else.** Not the subsystem, not the tab, not the app.

---

## The matrix

| Condition | Still works | Does not work | How the user finds out |
|---|---|---|---|
| **No ffmpeg / ffprobe** | Everything about an existing library: browse, search the library, play, edit metadata, export as Opus, back up | Importing anything not already Opus — including audio a plugin fetched in another format — MP3 export, generating an instrumental, importing an instrumental, and the seek bar's **Bars** for a song that was not measured before: it is a plain line | Settings → Dependencies says *Not found*, with a re-check button. Otherwise: a clear message from `run_ffmpeg()` at the moment it is needed |
| **No plugins** | Everything local: the library, playback, editing, importing files and folders with their own embedded artwork, export, backup, lyrics | Everything online that a plugin would add: track sources and their pages on Search, matching imported files, CSV and link import, fetching audio, identifying artists and albums, refreshing metadata, finding an album's missing tracks | Nothing announces it — a plain install is a local player and says so by not offering the rest. A library that already holds ids no enabled plugin declares gets one notice, once, that downloading and matching moved to plugins; see `PluginsViewModel` |
| **A plugin turned off or uninstalled** | Everything, including every id it ever wrote — they stay on the rows and in the tags, unshown | What that plugin provided. Another enabled plugin providing the same kind takes over | The features vanish. An uninstalled plugin this vault still has enabled is listed in Settings → Plugins as *not installed on this computer* rather than silently dropped |
| **A program a plugin requires is missing** | The plugin starts, and everything it does without that program | Whatever the plugin needs it for — the plugin answers that call with `-32001` and the program's name | Settings → Dependencies lists every enabled plugin's `requires.programs` with *Not found* and which plugin needs it. Otherwise: `ProgramMissing`, worded *&lt;program&gt; is not installed*, relayed as a toast on the request that asked |
| **A required program older than the plugin's floor** | Everything, right up to the point the plugin runs it | Whatever the plugin needs it for — often every attempt, not some | Settings → Dependencies warns *before* anything is attempted, naming the version wanted. A version string that cannot be read is never called stale. What the failure looks like when it does happen is the plugin's to document |
| **A plugin keeps crashing** | Everything, including the plugin's other calls once it restarts | That plugin, while it backs off: calls fail fast with *keeps stopping*. Three failed starts in a row turn it off | The failing request reports it; after three, a notice names the plugin and the reason, which Settings → Plugins keeps showing |
| **A plugin inside Kroma is broken**, or made for another version | Everything, and every other plugin | All of that plugin, never half of it. One that keeps failing while Kroma runs loses its functions and events | Settings → Plugins names the file and line, or what is missing. While Kroma runs, a notice says so too |
| **Kroma did not finish starting last time**, with plugins inside it | Everything local, and every plugin that has nothing inside Kroma | The plugins with `inside/`, `interface/` or a page, until the user has chosen | A notice in the window, and one in Settings → Plugins, name them, with **Try again** and **Turn off** |
| **Safe mode** (`--safe-mode`, `KROMA_SAFE_MODE`) | Everything local | Every plugin, for this session only. No plugin process starts, nothing of a plugin runs inside Kroma and no setting changes | A banner in Settings → Plugins |
| **No internet** | The entire local library, including lyrics already stored | Everything a plugin does online, lyric fetch, and finding out whether a newer Kroma exists | The failing operation reports it. The **update check is the exception: it says nothing at all.** `fetch_latest_release()` returns `None` for offline, rate-limited, malformed and every other uninteresting outcome, and logs at debug — none of them is something the user can act on, and a check with nothing to report should not interrupt anyone |
| **Kroma is installed somewhere it does not own** | Everything, identically | Updating itself | Settings → System says which situation it is — running from source, installed by a package manager, a portable copy, or `KROMA_NO_UPDATE` — in a full sentence, and shows **no buttons**. A clear reason beats a control that cannot work. See `install_kind()` |
| **Every lyric provider unreachable or failing** | Everything, including lyrics already in the library | Finding lyrics for a track that has none | "No lyrics found for this track", as a plain notice. `lookup_lyrics()` never raises — a failed lookup is "no lyrics", and nothing else about the track changes |
| **No D-Bus session bus or Windows SMTC unavailable** | In-app playback | Hardware media keys, the system media widget, lock-screen controls, Bluetooth headset buttons | `app/main.py` catches `MediaControlsUnavailable` and logs it at debug level |
| **No separation interpreter configured** | Everything | Generating an instrumental. Importing one from a file still works — that is ffmpeg, not PyTorch | The backing-track tab is present and `canGenerate` is false; the device probe reports why |
| **A plugin's terms not agreed** | Everything else, including other plugins | That whole plugin: it is not started at all until the terms are agreed, and its audio fetches are refused again if the terms change | The plugin's own terms, shown once on the way to turning it on, and again when an upgrade changes them |
| **`covers.db` deleted** | Everything | Nothing permanently. Album art rebuilds from the Opus files; an artist portrait can be fetched again from the artist's external id, through a plugin with artist artwork | Blank artwork until it refills |
| **`loudness.db` deleted or corrupt** | Everything | Nothing. Each song is measured again: the next time it plays with the seek bar set to **Bars**, and in the background while volume leveling is on | A plain line for a moment, and then the bars. Songs play at their own loudness until they are measured |
| **`session.json` deleted or corrupt** | Queue, history, window | Nothing permanently. Where you were goes back to defaults; every preference is untouched | The app opens at its default size on its first page, with an empty queue |
| **`settings.json` deleted or corrupt** | Every preference | Nothing permanently. Accent, sort orders, column widths, export format, backup destination and the separation configuration go back to defaults. Every plugin is off, and one with terms asks for them again when it is turned back on | The app looks freshly installed and the library is intact |
| **`kord-config.json` missing or corrupt** | Everything, once a vault is chosen | Nothing permanently | Falls back to `~/Music/venomvault` if it exists; otherwise the first-run setup window |
| **The interface cannot be loaded** — a missing QML file, a broken import, no Quilt modules | Nothing — this is the one that exits | | Kroma stops with status 1. The log names the file it tried, Qt's reason, and for Quilt how to install it. The interface ships with the application, so this is a broken installation and there is no second interface to hide it behind |
| **Interfaces an older version left in `.data/gui/`** | Everything | Nothing | Nothing. They are not read, changed or removed |
| **Qt's cache of compiled QML deleted** | Everything | Nothing permanently | One slightly slower launch while the QML is compiled again |
| **The vault is stamped with a newer layout** | Nothing — the picker reappears | | A message naming the version and offering another vault |
| **The audio output device disappeared** | Everything else | Sound through *that* device | `audioOutputDeviceMissing` becomes true; playback falls back and the settings list updates itself, because devices come and go while the app runs and that is exactly when someone is plugging things in |

---

## Fetching audio is a permission, not a preference

This is the one entry in the matrix that is a *policy* rather than an
environmental fact, and it is shaped differently because of it.

A plugin can pull audio off the web, and there is no way for Kroma to know
whether the person driving it holds the rights to a given track. So a plugin
that can do that ships terms — the `consent` file its manifest names — and is
not run at all until the user agrees to them, in as many words. Kroma keeps a
record of them having agreed.

`PluginHost` in `app/plugins/host.py` is built around that distinction:

- **Agreement is recorded, not inferred.** `PluginHost.accept_consent()` stores
  the SHA-256 of the exact text shown and the time, and flushes the settings
  file immediately rather than at shutdown.
- **A record of agreeing to other text unlocks nothing.** `needs_consent()`
  compares the stored hash with the text the installed plugin ships now, so a
  plugin upgrade that revises its terms asks everyone again.
- **Every failure mode fails closed.** A missing key, a hand-edited value, a
  settings file the app could not read — all read as not agreed.
- **A GUI cannot reach it.** Consent lives in the settings store's `plugins`
  scope, and `settingsVM.setValue()` namespaces every key under
  `gui.nocturne.*`. The only route is `pluginsVM.acceptConsent()`, which
  records agreement to the text the host would show and to nothing else.
- **The gate is checked three times.** The host will not start a plugin that
  needs consent without it; `AudioSource.get()` checks again one line above the
  `audio.get` request, whatever has happened since the process started; and the
  SDK refuses `audio.get` unless `initialize` said the user agreed. Redundant on
  purpose — the first is policy, the second is the line that must never run
  unguarded however the code around it is rearranged, and the third holds even
  against a host that got the first two wrong.

**What the permission does not cover.** Reading what a public recording is
called — search, matching, metadata, artwork — is not obtaining it, and the
host's second gate and the SDK's third sit on `audio.get` alone. A plugin that
needs consent for anything at all is still not *started* without it, so in
practice a plugin with terms does nothing until they are agreed; the narrower
gates are what keep audio refused if the terms change under a running process.

None of this survives a user with a text editor and the settings file — no
client-side gate does. What it guarantees is that no action in the app, no GUI
package, and no code path in the core asks a plugin for a recording without a
recorded acceptance of that plugin's current terms behind it.

---

## A program a plugin needs, too old

Some programs do not degrade as they age; they stop. A downloader whose
upstream changes every few weeks fails outright once it falls behind, with an
error that says nothing about versions. A manifest can therefore give each
program it requires a `minVersion`, and `app/plugins/programs.py` reads the
installed version (`version_of()`) and compares it (`is_stale()`), so
Settings → Dependencies can say *too old* before anything is attempted.

Two rules keep the warning honest:

- **An unparseable version is never stale.** A nightly, a distro `-1`
  revision, a git build: `is_stale()` says no. A false "too old" sends someone
  updating something that was never the problem.
- **The highest floor wins.** Two plugins needing the same program get one row
  in `dependenciesVM.programs`, naming both, checked against the higher
  minimum.

What the failure looks like when it does happen is specific to the program and
the service, and so belongs to the plugin's own documentation, not here.

---

## How binaries are found

`app/utils/binaries.py` searches three locations in order of specificity:

1. `vendor/` inside the bundle — a build *can* ship its own copies. Only
   `vendor/` is consulted, never the build machine's `PATH`, so a release does
   not silently vary by who built it.
2. Beside the executable — for a user who cannot edit `PATH`.
3. `PATH`.

The same search finds the programs plugins require: `path_of()` in
`app/plugins/programs.py` is `resolve_program()` by another name, so a program
on `PATH` is found the same way for the core and for every plugin, and its path
is handed to the plugin in `initialize` rather than looked up again.

Every lookup returns `None` when the program cannot be found anywhere, so
**callers decide what a missing dependency means for them**. That is the whole
mechanism: there is no global "are we degraded" flag, and no feature consults one.

The most common support question about this has nothing to do with the code: on
Windows, PATH changes only reach programs started afterwards, and Explorer — which
launches the app — keeps the old PATH until it restarts. Signing out and back in
fixes it.

---

## Patterns to copy

Six shapes recur, and a new feature that depends on something absent should pick
one of them rather than inventing a seventh.

**Return `None`, let the caller decide.** `ffmpeg_path()`, `resolve_program()`,
`get_vault_path()`. No exception, no flag, no logging at the
lookup — the lookup does not know what absence means.

**Raise a named exception the caller swallows.** `MprisUnavailable`,
`PluginError`/`PluginCancelled`, `SeparationError`/`SeparationCancelled`,
`ExportError`/`ExportCancelled`, `BackupError`/`BackupCancelled`. Note the
convention: a **pair**, error and cancellation, for anything cancellable.

**Swallow it entirely, because the feature is a bonus.** `enrich_artist_refs()`
never fails a track: enrichment is a bonus on a path whose job is getting the
audio in, so every error is swallowed and the refs come back exactly as they
arrived. `fetch_bytes()` returns `None` on any failure because artwork must never
block a stash. `_retire_hashes()` logs and continues because a cache sweep must
never fail an edit. `first_artwork()` asks every artwork provider in turn and
returns `None` when none answers, for the same reason as `fetch_bytes()`.

**Degrade to the slow-but-correct path.** A missing or corrupt backup manifest is
not an error: it degrades to hashing everything, which is slower but correct, and
the dialog says so.

**Skip the candidate and try the next.** `PluginHost.discover()` — a broken
manifest or an incompatible API level is logged and stepped over, and the plugin
stays in the list with its error so the user can see why.

**Refuse, and say why.** The exception, not a pattern to copy: `check_vault()`
returns a sentence rather than a boolean precisely because the only acceptable
way to stop is to explain it to the user and offer them the way out.

**Be constructed inert.** `MprisService`, `BackingTrackViewModel` and
`PluginHost` all exist unconditionally and do nothing until asked — the host
with no plugins installed, or in safe mode, starts no process — so the registry has no conditional
branches and the GUI has no missing context properties to guard against.

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a core feature needing an external program | Resolve it through `app/utils/binaries.py`, returning `None` when absent; report it in `DependenciesViewModel` so the user learns before the failure; state the absent-behaviour in the matrix above |
| Add a plugin feature needing an external program | List it under `requires.programs` in the plugin's manifest, with a `minVersion` if it goes stale. Kroma finds it, reports it and passes its path in `initialize`; the plugin answers `-32001` when it is missing |
| Add something that obtains a recording | Go through `AudioSource.get()`, which checks consent immediately before the request — never `PluginHost.call()` directly. Copy `fetch_and_stash()` in `app/importer/fetch.py` |
| Add something that reads public metadata only | Do **not** add a gate. The permission guards obtaining a recording, not reading about one |
| Make a failure non-fatal | Pick one of the six patterns above rather than a new one, and say in a comment which of "the caller decides", "a bonus", or "slower but correct" applies |
| Add a new external system | Add a row to the table in [Context](../01-context.md#external-dependencies) and a row to the matrix here. Both are checked by review, not by a script |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_plugin_consent.py` | The recorded hash, changed terms asking again, the scope a GUI cannot write, and the gate at start and again before `audio.get` |
| `tests/test_plugin_process.py` | Crashes failing calls in flight, backoff failing fast, three failed starts disabling a plugin, safe mode starting nothing |
| `tests/test_import_no_plugins.py` | A plain install importing a folder with its own artwork and offering nothing online |
| `tests/test_download_cap.py` | That fetches run one at a time — specifically that a second worker is never *constructed*, and that the slot is freed when the **thread** has finished rather than when the work has |
| `tests/test_startup.py` | An interface that cannot load: the reason logged, status 1, and no half-open window |
| `tests/test_vault_version.py` | The one refusal: a newer vault is stopped with a message, and a read-only one still starts |
| `tests/test_mpris.py` | That the service is inert without a bus, and correct with one |
| `tests/test_audio_device.py` | `resolve_output_device()` when the saved device is gone |
