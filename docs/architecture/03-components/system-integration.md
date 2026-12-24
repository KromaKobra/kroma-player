# System integration — `app/system/`, `app/utils/`, `app/update/`, `app/gui/native_window.py`

Read this if you are changing how the application presents itself to the machine
it is running on.

**Prerequisites:** [Components](README.md) ·
[Degradation](../cross-cutting/degradation.md).

---

## Responsibility

Everything that talks to the machine rather than to the library: the session bus,
the audio server's client identity, the window manager, the external programs the
app shells out to, and how the application replaces itself.

**This is the only place that is allowed to fail because of the environment
instead of because of a bug.**

---

## What it owns

```mermaid
flowchart TB
  pvm["PlayerViewModel"]

  subgraph sys["app/system/"]
    smtc["smtc.py<br/><i>Windows media controls</i>"]
    mpris["mpris.py<br/><i>the D-Bus service</i>"]
    meta["mpris_metadata.py<br/><i>pure conversions — no Qt, no D-Bus, no I/O</i>"]
    art["mpris_art.py<br/><i>AVIF-in-SQLite → PNG files</i>"]
  end

  subgraph utils["app/utils/"]
    bins["binaries.py<br/><i>finding a program</i>"]
    proc["proc.py<br/><i>no console window</i>"]
    paths["library_paths.py<br/><i>the vault layout</i>"]
  end

  subgraph upd["app/update/"]
    kind["install_kind.py<br/><i>how this copy was installed</i>"]
    rel["release.py<br/><i>what exists upstream</i>"]
    dl["download.py<br/><i>fetch and verify</i>"]
    app["apply.py<br/><i>the installer, or the AppImage swap</i>"]
  end

  nw["app/gui/native_window.py<br/><i>Windows frameless repair</i>"]

  bus(["session bus"])
  covers[("covers.db")]
  cache[("&lt;vault&gt;/.data/mpris-art/")]
  ffmpeg(["ffmpeg, and programs plugins need"])
  win(["Win32"])

  pvm <--> mpris
  pvm <--> smtc
  smtc --> covers
  smtc -.registers via WinRT.-> win
  mpris --> meta
  mpris --> art
  art --> covers
  art --> cache
  mpris -.registers on.-> bus
  proc --> ffmpeg
  bins --> ffmpeg
  nw -.-> win
```

---

## The design contract for `app/system/`

**Optional, never load-bearing.** If registration fails, `app/main.py` catches
`MediaControlsUnavailable` and logs the reason at debug level.
**Playback must behave identically with the whole package inert.**

**The system is a mirror, not a source of truth.** State flows out of
`PlayerViewModel` and commands flow back into its existing slots. Nothing here
owns playback state or reimplements queue policy.

---

## Windows System Media Transport Controls

On Windows, `app/system/smtc.py` uses PyWinRT to bind SMTC to the main window's
native handle after QML loads. Button and seek callbacks arrive on Windows
threads. Queued Qt signals deliver them to the player on the GUI thread.
The queue model's count signal keeps Next available when a listener adds
another song during playback.

SMTC receives the timeline on track, duration, playback state and seek changes,
and every five seconds during playback. A Qt worker converts cached AVIF covers
to in-memory PNG streams. The service checks the cover hash before attaching
the result, so a slow conversion cannot replace the next song's artwork.

Shuffle and repeat are set once at the start and again on every change. The first
time matters: Windows sends no change request for a value it was never given.
On shutdown it disconnects the Qt signals, removes the WinRT event handlers
and disables the controls.

## MPRIS

Registering on the session bus is what makes the hardware media keys work:

> On a modern Linux desktop nothing delivers `XF86AudioPlay` to an application:
> the compositor or shell grabs it and forwards the intent to whichever MPRIS
> player is active. The same registration is what puts the track, its artwork and
> a working scrubber into the system media widget and the lock screen, and what
> lets `mpris-proxy` route Bluetooth headset buttons here.

So `mpris.py` writes **no key handling and no playback logic**. Every method maps
onto a slot `PlayerViewModel` already has, and every property reads state the
view model already publishes to QML. It is a second front-end onto the same view
model, spoken over D-Bus instead of QML.

Bus name: `org.mpris.MediaPlayer2.kromaplayer`. Two adaptors — `_RootAdaptor` for
`org.mpris.MediaPlayer2` (identity, `Raise`, `Quit`) and `_PlayerAdaptor` for
`org.mpris.MediaPlayer2.Player` (transport, position, metadata).

### Shuffle and repeat

`Shuffle` and `LoopStatus` read and write `PlayerViewModel.shuffle` and
`PlayerViewModel.repeatMode`, so a desktop widget and the player bar move the same
switch. Repeat off, one and all are `None`, `Track` and `Playlist`. A value outside
the specification is ignored. See
[ADR 0018](../decisions/0018-shuffle-and-repeat-are-modes-the-queue-holds.md).

### Deliberate omissions

`TrackList` and `Playlists` are not implemented, and `HasTrackList` is false
accordingly. Both are optional, and a control that silently does nothing is worse
than no control.

### Property change batching

MPRIS clients want `PropertiesChanged` when something moves, and playback moves
constantly. `_mark_dirty()` and `_flush_properties()` coalesce, so a position
update does not produce a D-Bus round trip per tick.

`Seeked` is emitted from `PlayerViewModel.seeked` rather than from
`position_changed`, and that is why the two signals exist separately:

> `position_changed` also fires several times a second as playback simply
> advances: a listener cannot tell a seek from normal progress by watching that
> one. Consumers that must react to discontinuities specifically — MPRIS's
> `Seeked` signal, a waveform view — want this instead.

### `mpris_metadata.py`

Deliberately free of Qt, D-Bus and I/O so the fiddly parts — microsecond
conversion, object-path escaping, partial dates — can be tested without a session
bus. The same reasoning that keeps `resolve_output_device()` testable without an
audio stack.

A track's MPRIS object path is `/org/kroma/kord/track/<id>`, and
`track_id_from_path()` is the inverse — needed because `SetPosition` names a
track by path and the app has to check it is still the current one.

### `mpris_art.py`

`mpris:artUrl` must be a URL some other process can open, and the cover store
holds AVIF blobs in a SQLite table — exactly the wrong shape. AVIF is also a poor
bet across arbitrary MPRIS consumers, so **the export is PNG**.

It is a **cache of a cache**: content-addressed like the store it reads from, so
a hash is decoded and written once no matter how many tracks share that album
cover, and the whole `mpris-art/` directory can be deleted at any time.
`app/backup/layout.py` excludes it for that reason.

---

## The audio identity

`_announce_audio_identity()` in `app/main.py` sets `PULSE_PROP_OVERRIDE` before
any Qt object exists.

Without it the stream is labelled from whatever the PulseAudio/PipeWire client
library can infer, which for a Python app is **the interpreter** — the mixer, the
per-app volume list and the volume OSD all show `python3` with a generic icon.

Three details, each load-bearing:

**`PULSE_PROP_OVERRIDE` rather than `PULSE_PROP`.** The former wins over what the
client sets; the latter only supplies defaults the client may replace. Qt
Multimedia sets `application.name` itself from `applicationName()` — which is
`"kord"` and must stay that way — so with plain `PULSE_PROP` the stream comes out
labelled "kord".

**Before the first `QGuiApplication`.** The client proplist is read once, when
the connection is opened, and Qt Multimedia opens it lazily off the back of the
application object. Setting it later has no effect.

**An existing value is left alone**, so a user or a wrapper script can override
it, and it is skipped off Linux where the variable means nothing.

Three names have to agree — the desktop entry basename, the Wayland `app_id`, and
what MPRIS advertises as `DesktopEntry` — because the shell matches them up to
find the app's icon. `DESKTOP_FILE_NAME` in `app/main.py` is all three.

---

## The native window repair

Nocturne says "I draw my own chrome" by asking for `Qt.FramelessWindowHint`. On
Windows that hint costs far more than the frame: Qt maps it onto a bare
`WS_POPUP`, and Windows keys its window management off exactly the style bits
that removes. The window quietly loses snapping, minimising by taskbar click,
Win+Arrow arrangement, and the shell's animations.

Qt then makes it worse — for a frameless window `showMaximized()` does not
maximise anything, it resizes the window to fill the screen and calls that
maximised, so there is no restore rectangle to restore to.

Both problems have one cause: **the window is not a real window as far as the
shell is concerned.** So rather than reimplementing the shell on top of a popup,
`native_window.py` makes the window ordinary again and removes the frame one
level lower down, where Qt cannot see it:

1. take `Qt.FramelessWindowHint` off, so Qt creates a normal overlapped window
   and drives maximise, restore and minimise natively;
2. answer `WM_NCCALCSIZE` with a client area covering the whole window, so the
   frame Qt just asked for is never given space to draw in;
3. answer `WM_NCHITTEST` with `HTCLIENT` always, so the outermost pixels do not
   hit-test as resize borders and swallow clicks meant for the GUI's own title
   bar.

QML sees the first step: the flag is gone from `Window.flags`. Quilt's `TitleBar`
takes that for a window with a system frame and hides its resize edges and rounded
corners, so `PlayerMenuBar` shows them whatever the flags say. Nothing in the GUI
should ask for the flag, or for Quilt's `frameless`, to decide what to draw.

While maximised the client area is set to the monitor's **work area** rather than
the window rectangle, which Windows deliberately oversizes by the frame width —
simpler and more correct than subtracting frame metrics, because it follows the
taskbar to whichever edge it is on and needs no DPI arithmetic.

**This belongs to the backend rather than to Nocturne** because QML cannot
reach the native handle. On X11 and Wayland the window manager
already drives frameless windows through `startSystemMove` and
`startSystemResize`, which is what Nocturne calls anyway, so **everywhere other than
Windows this module does nothing.**

---

## Child processes and binaries

### `binaries.py`

ffmpeg, and every program a plugin lists in its manifest, are separate
executables, not Python packages, so freezing the app does not bring them along.
`resolve_program()` searches three locations in order of specificity: `vendor/`
inside the bundle, beside the executable, then `PATH`. The plugin host resolves a
plugin's programs the same way and hands the paths over in `initialize`, so what
a plugin runs is what Settings → System showed — see
`app/plugins/programs.py`, which also judges a version stale against the floor
the plugin states (a version string that cannot be parsed is never called
stale: a false "too old" sends someone updating something that was never the
problem).

Only `vendor/` is consulted for a bundled copy — never the build machine's
`PATH` — **so a release does not silently vary by who built it.**

Every lookup returns `None` when the program cannot be found, so callers decide
what a missing dependency means for them.

### `proc.py`

Two halves that are only ever correct together: `no_window()` makes a child
process invisible on Windows, and `run_ffmpeg()` is the only reason most callers
spawn one.

> Every ffmpeg call in the app used to carry its own copy of the same
> `subprocess.run` wrapper, and none of them passed the Windows flags that keep a
> console window from appearing. That was tolerable while ffmpeg only ran during
> an import — one flash, buried under a progress bar — but export runs it once
> per track, on demand, so the flashing became impossible to ignore.

**Every ffmpeg invocation must go through `run_ffmpeg()`.**

### `library_paths.py`

The vault layout, resolved once per run. `set_library_root()` pins it at startup
so every later path lookup is a plain attribute read rather than a config file
read.

Audio is `{category}/{shard}/{ID}.opus` with a 256-track shard, ids as
zero-padded four-digit uppercase hex, capped at `0xFFFF`. `BACKING_CATEGORY`
(`bt`) mirrors `mix` exactly.

`_under_test()` is the guard described in
[Testing](../cross-cutting/testing.md#the-headless-convention).

---

## `app/update/` — replacing the application

One of the few things in the codebase that shells out to the operating system,
beside `binaries.py` and the plugin host — and the only one that hands over
control rather than reading a result back.

Five modules, in the order a check walks through them:

| Module | Answers |
|---|---|
| `install_kind.py` | How this copy got here, and therefore whether it may update itself at all |
| `release.py` | What exists upstream: GitHub's `/releases/latest`, plus the `release.json` published beside its assets |
| `download.py` | Fetch an asset, and refuse to hand back one whose SHA-256 does not match |
| `apply.py` | Run the Windows installer, or replace the running AppImage |
| `workers.py` | The two `QThread` workers, shaped like `app/backup/workers.py` |

**`install_kind()` is the gate, and its detection order is load-bearing in one
place:** `$APPIMAGE` is consulted before the install path, because an AppImage a
user dropped in `/opt` is still an AppImage — one file they own, exactly as safe
to replace as anywhere else. Reading the path first would refuse it as a
distribution package.

`SOURCE`, `MANAGED` (`/nix/store`, `/usr`, `/opt`, `/snap`, a Flatpak root) and
`PORTABLE` are ineligible; only `WINDOWS_INSTALLER` and `APPIMAGE` proceed.
`KROMA_NO_UPDATE` disables the feature entirely — one line for a packager to put
in a derivation.

**The Windows arm distinguishes an installed copy from an unzipped one by the
registry, not the path.** A portable zip extracted into
`%LOCALAPPDATA%\Programs` sits exactly where the installer puts an install, and
only the Inno uninstall key tells them apart. That key is derived from `AppId`
in `packaging/kroma-player.iss`, so the two must stay in step —
`tests/test_install_kind.py` checks that they do.

**Neither arm needs a helper process**, which is the whole reason the release
ships an installer and an AppImage rather than a zip ([ADR
0013](../decisions/0013-releases-are-installed-not-unzipped.md)):

- **Windows** — `run_installer()` launches the setup detached, with
  `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` and a working directory outside
  `{app}` (a process's cwd holds an open handle on it, and the installer is about
  to replace files in there). The Restart Manager does the rest.
- **Linux** — `replace_appimage()` is `chmod`, `os.replace`, `os.execv`. The
  rename is atomic and the running process keeps its old inode, so there is no
  moment with no application and no second process racing the first.

**`os.execv` unwinds nothing** — no `atexit`, no Qt teardown, no database close —
so the swap is deferred to `UpdatesViewModel.shutdown()`, called last in
`persist_app_state()` after the settings store has been flushed. Anything not on
disk by that line is gone.

Every failure falls back to *manual*: the file is verified and still on disk, so
the pane opens the folder and says what to do with it.

---

## Threading

| Component | Thread |
|---|---|
| `MprisService` | main. QtDBus dispatches on the thread the connection was made on |
| `mpris_art.export_cover()` | called from the main thread during a metadata rebuild |
| `run_ffmpeg()` | whichever worker called it — it blocks, so never the main thread for a long encode |
| `native_window` filter | main. It answers Win32 messages inline |
| `UpdateCheckWorker`, `UpdateDownloadWorker` | their own `QThread`. A check can hang for the full timeout on a captive-portal network, and a download is a couple of hundred megabytes |
| `run_installer()`, `replace_appimage()` | main, on the way out. Both are the last thing that happens |

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| Desktop controls are optional | `MediaControlsUnavailable` caught in `app/main.py` | The app fails to start without a desktop session |
| MPRIS owns no state | Every method delegating to `PlayerViewModel` | Two sources of truth for what is playing |
| `PULSE_PROP_OVERRIDE` is set before any Qt object | The call order in `main()` | The stream is labelled `python3` |
| `applicationName` stays `"kord"` | A comment, and this document | The config directory moves and orphans the vault path |
| The desktop entry, `app_id` and `DesktopEntry` agree | `DESKTOP_FILE_NAME` | No icon in the launcher or the media widget |
| Every ffmpeg call goes through `run_ffmpeg()` | Convention | Console windows flash on Windows |
| `native_window` is a no-op off Windows | `IS_WINDOWS` | Nothing — but the guard is what keeps it honest |
| `mpris_metadata` imports no Qt or D-Bus | Convention | It stops being testable without a bus |
| Nothing is executed or renamed into place before its hash is checked | `download_asset()` raises rather than returning; `installAndRestart()` re-verifies | An unverified binary runs on the user's machine |
| `AppId` in the `.iss` matches `UNINSTALL_KEY` | `tests/test_install_kind.py` | Every installed Windows copy reports itself as portable, and the update button disappears |
| The AppImage swap happens after `persist_app_state()` | The call order in `persist_app_state()` | `execv` takes the process with the queue and settings still in memory |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add an MPRIS property | A `Property` on the right adaptor, reading from `PlayerViewModel`. If it can change, add it to the dirty set so `PropertiesChanged` fires |
| Change what the desktop calls a repeat mode | `loop_status()` and `repeat_mode()` in `mpris_metadata.py`, and `_AUTO_REPEAT` in `smtc.py` |
| Change what the mixer shows | `_announce_audio_identity()` in `app/main.py`, and `IDENTITY` in `app/system/mpris.py`. Not `applicationName` |
| Add an external program Kroma itself needs | `app/utils/binaries.py`, returning `None` when absent, and report it in `DependenciesViewModel`. One a plugin needs is the plugin's to declare, under `requires.programs` |
| Spawn a child process | `no_window()` from `app/utils/proc.py`. For ffmpeg, `run_ffmpeg()` |
| Change the vault layout | `app/utils/library_paths.py`, and `app/backup/layout.py` so backups follow |
| Fix a window-manager problem | `app/gui/native_window.py` — and check first whether the platform's own WM already handles it, because everywhere but Windows it does |
| Support a new way of installing Kroma | `InstallKind` and the detection order in `app/update/install_kind.py`, an arm in `apply.py`, and a `kind` emitted by `scripts/release-manifest` |
| Change the installer's switches | `INSTALLER_ARGS` in `app/update/apply.py` **and** `packaging/kroma-player.iss`. `/RELAUNCH` is invented here and exists in exactly those two places |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_mpris.py` | Metadata conversion, object-path round-trip, the adaptors, shuffle and repeat set and read over the bus, and inertness without one |
| `tests/test_smtc.py` | Windows commands, shuffle and repeat, timeline, metadata, queue edits and cleanup |
| `tests/test_native_window.py` | The frameless repair, and that it is a no-op off Windows |
| `tests/test_install_kind.py` | Each install kind from its condition, in order, and what each may do |
| `tests/test_update_release.py` | Parsing GitHub's answer, and every malformed one returning `None` without raising |
| `tests/test_update_download.py` | That a download either verifies or leaves nothing behind |
| `tests/test_update_apply.py` | The exact argv handed to the installer, and a real `os.replace` over a running file |
| `tests/test_audio_device.py` | `resolve_output_device()` when the saved device is gone |
