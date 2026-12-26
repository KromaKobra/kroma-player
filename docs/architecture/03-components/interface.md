# The interface — `gui/` and `app/gui/`

Read this if you are changing how the window is found and loaded, or what Python
does for QML that QML cannot do itself.

**Prerequisites:** [Components](README.md) ·
[Containers](../02-containers.md#the-interface-ships-with-the-application).

For what the QML itself is made of, read
[`gui/README.md`](../../../gui/README.md). For what it can call,
[VIEWMODELS.md](../../VIEWMODELS.md).

---

## Responsibility

Kroma has one interface, Nocturne. It is a tree of QML files under `gui/` that
is part of the application: a checkout and a release both load it from their own
files. `app/gui/` finds it, and reaches the few things QML cannot: the native
window handle, the pointer, trackpad gestures and the wheel.

See [ADR 0017](../decisions/0017-kroma-ships-one-interface.md) for why it is one
interface and why it is plain files.

---

## What it owns

```mermaid
flowchart LR
  subgraph app["The application's files<br/><i>a checkout, or a release's _internal folder</i>"]
    qml["gui/<br/><i>main.qml, the App and Nocturne modules</i>"]
    quiltrt["quilt-runtime/<br/><i>native Quilt modules</i>"]
  end

  subgraph python["app/"]
    nocturne["gui/nocturne.py<br/><i>where gui/ is</i>"]
    quiltpy["gui/quilt.py<br/><i>where Quilt is</i>"]
    main["main.py<br/><i>builds the engine, loads the window</i>"]
    native["gui/native_window.py<br/><i>Windows frameless repair</i>"]
  end

  engine["QQmlApplicationEngine"]
  cache[("Qt's own cache folder<br/><i>compiled QML</i>")]

  nocturne --> main
  quiltpy --> main
  main -->|"import paths, then main.qml"| engine
  engine -->|reads| qml
  engine -->|imports| quiltrt
  main --> native
  engine -.saves.-> cache
```

| Module | Owns |
|---|---|
| `app/gui/nocturne.py` | `application_root()` and `gui_root()`: where the application's files are, frozen or not |
| `app/gui/loading_window.py` | `LoadingWindow`, which is there while Kroma starts |
| `app/gui/quilt.py` | `runtime_root()` for the native Quilt modules, and `add_import_path()` |
| `app/gui/native_window.py` | The Windows frameless repair — see [system-integration](system-integration.md#the-native-window-repair) |
| `app/gui/pointer.py` · `app/gui/scroll_gesture.py` · `app/gui/wheel_forwarder.py` | The `Pointer`, `ScrollGestureController` and `WheelForwarder` QML types |

---

## Loading

`_load_nocturne()` in `app/main.py` loads `gui/main.qml` through `_load_qml()`,
which the smoke test and `scripts/preview-quilt` also use for their own windows.

1. **`gui/` goes on the import path**, so `import App` and `import Nocturne`
   find the folders with a `qmldir`.
2. **Quilt's folder goes in front of it.** `addImportPath` prepends, so this has
   to be second. The native modules shipped with the application are then the
   ones found.
3. **The file is loaded from disk** as an absolute `file:` URL.
4. **A window has to exist afterwards.** If none was created, the QML errors are
   logged with the path, `main()` returns 1 and Kroma stops. When the errors
   mention Quilt, the log also says how to install it.
5. **The native window is repaired** on Windows.

The location comes from the application itself. The working directory, the vault
and the environment are never consulted, so nothing in them can change which
interface opens.

### The QML types come first

`_register_qml_types()` runs before *any* engine exists, the vault picker's
included. A type registered after that is not reliably picked up, and the error
names something else entirely. The function's docstring has the details.

### Compiled QML

Qt compiles each QML file to bytecode the first time it is used and saves the
result in the user's cache folder, keyed by path and checked against the file's
time. Kroma does not manage that cache, and Qt's own variables for it work.
Functions that run often are compiled further, to machine code, while the app
runs.

An AppImage is the exception. It is mounted at a new path on every launch, so
`packaging/AppRun` sets `QML_DISK_CACHE` to read compiled files but save none.

---

## The loading window

`open_loading_window()` in `app/gui/loading_window.py` puts a small window up before
`run.py` imports `app/main.py`. `LoadingWindow.step()` says how far the launch is,
and `LoadingWindow.finish()` lets go of it when Nocturne has drawn its first frame.

- **It loads nothing slow.** It is drawn with QPainter, and it and
  `app/application.py` import only QtCore, QtGui and a few small modules.
- **A step is drawn without processing events.** The services put work off until
  there is an interface to hear about it, and processing events would run it too
  early. So the bar stands still during a step. Loading the interface is the longest.
- **What is drawn has to be sent off by hand.** Wayland and X11 wait for the event
  loop to do it. Without that the bar never moves on Wayland, and no offscreen test
  can show it.
- **It hides for the vault picker**, and a smoke test never has it.

---

## The development loop

Edit a file under `gui/` and run `python run.py`. There is nothing to build.

`scripts/preview-quilt` opens a preview window without the application, and
`gui_engine()` in `tests/conftest.py` builds an engine set up the same way for
testing one component.

---

## What older versions left

Kroma used to load its interface from the vault. What that left in people's
vaults is ignored, and none of it is removed:

| Where | What |
|---|---|
| `<vault>/.data/gui/` | the installed interface, an index and compiled QML. New backups leave the folder out, and never delete one that an older backup holds |
| `selected_gui` in `session.json` | the chosen interface |
| `gui.<other name>` in `settings.json` and `session.json` | settings under any other interface's name |
| `backup_guis` in `settings.json` | whether backups included interfaces |
| nocturne.kpi and nocturne.kpi.json in a checkout's `gui/` | build products. Ignored by git, by the app and by packaging |

`gui.nocturne` is where Nocturne's own settings still live. It names data in
users' vaults, so it stays although there is nothing to tell it apart from.

---

## Threading

All main thread.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| The interface comes from the application's own files | `application_root()` | A stray folder decides what opens |
| The loading window is quick to appear | `tests/test_loading_window.py`, which lists what it may import | The wait it is there to cover comes first |
| Kroma says why it cannot start | `_load_qml()` collecting the engine's warnings | A process with no window and no reason |
| Quilt's shipped modules win | The order of the two import paths | A lookalike folder under `gui/` shadows them |
| A release holds every QML file | `kroma-player.spec`, checked by `scripts/smoke-quilt` against the files git tracks | A page that fails only in releases |
| File names match in case as well as spelling | The same comparison | Works on Windows, missing on Linux |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a QML file | Put it under `gui/`. A type in the `App` or `Nocturne` module also needs a line in that folder's `qmldir`. Track it in git, or the release check fails |
| Change where things are in the player | `place()` in `gui/components/playback/PlayerLayout.js`. It has every size and place, for all three layouts in both sizes. `between()` is how they move when a setting changes |
| Change what the seek bar draws | `gui/components/playback/SeekLine.js` for the line, the wave and the bars, and `SeekBar.qml` for their strokes and colours |
| Change the player in cover colours | `extract_panel()` in `app/artwork/palette.py` for the colours, and `NocturneCover.qml` and `NocturneCoverLight.qml` in `gui/Nocturne/` for where they go |
| Add a step to the loading window | `loading.step()` in `_main()` in `app/main.py`, with how much of the launch is done by then |
| Give QML something new to call | A property or slot on a view model — see [viewmodels](viewmodels.md) |
| Add a QML type written in Python | `_register_qml_types()` in `app/main.py`, beside the others |
| Change what is packaged | `in_the_interface()` in `kroma-player.spec`, and `compare_with_checkout()` in `scripts/smoke-quilt` with it |
| Change the pinned Quilt | `packaging/quilt/quilt.lock.json` — see [native modules](../../quilt/native.md) |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_nocturne_loads.py` | Every QML file finds its imports, and the window loads against the real backend without a warning |
| `tests/test_player_layout.py` · `tests/test_player_bar.py` | The player: its places and lines in numbers, and the real panel in every layout |
| `tests/test_startup.py` | The real `main()`: a fresh vault, everything older versions left, a missing file, a broken import, an edited file, and state kept over a restart |
| `tests/test_loading_window.py` | The loading window: there before the import, gone after the first frame, and out of the way of the vault picker |
| `tests/test_smoke_mode.py` | The `--smoke-test` run that CI makes of every frozen build |
| `tests/test_apprun.py` | The AppImage saves no compiled QML |
| `tests/test_native_window.py` | The frameless repair |
| `tests/test_native_scrolling.py` | Wheel and trackpad input reaching the right list |
