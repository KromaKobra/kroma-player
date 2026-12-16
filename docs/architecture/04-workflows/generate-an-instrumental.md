# Generate an instrumental

Read this if you are changing vocal removal, or anything that crosses the sidecar
process boundary.

**Prerequisites:** [separation](../03-components/separation.md) ·
[Threading](../cross-cutting/threading.md).

---

## 1. Trigger

`gui/nocturne/main.qml` enqueues from a track selection:

```qml
backingVM.enqueue(ids)
```

and `gui/nocturne/views/BackingTrackView.qml` starts the batch:

```qml
onClicked: backingVM.generate()
```

Settings for it live in `gui/nocturne/views/settings/BackingTab.qml`: which
interpreter, which model, which device.

---

## 2. Sequence

```mermaid
sequenceDiagram
    participant QML as QML (main)
    participant VM as BackingTrackViewModel (main)
    participant W as SeparationWorker (QThread)
    participant R as SeparationRunner
    participant FF as ffmpeg (child)
    participant P as sidecar (the user's python)
    participant BTS as BackingTrackService
    participant Bus as EventBus

    QML->>VM: enqueue([42, 43])
    QML->>VM: generate()
    VM->>W: start job for 42
    W->>R: generate(track 42, model, device)
    R->>FF: mix/…/002A.opus → temp/in.wav
    R->>P: spawn: <python> separate.py --input … --model …
    loop until the process ends
        P-->>R: KROMA_STAGE / KROMA_PROGRESS
        R-->>W: callback
        W-->>VM: stage / progress (queued)
        VM-->>QML: running_changed
    end
    P-->>R: KROMA_OUTPUT temp/out.wav
    R->>FF: out.wav → opus, padded then cut to the mix's exact length
    R->>R: install at bt/<shard>/002A.opus
    W-->>VM: finished(42)
    VM->>BTS: mark_available(42)
    BTS-->>Bus: backing_track.added
    Note over Bus: PlayerViewModel lights the toggle if 42 is playing
    W-->>VM: done → finished → on_stopped → next job
```

---

## 3. Step by step

### Before anything runs

`canGenerate` is false unless three things are configured: a Python interpreter,
a usable model, and a device. The device list comes from
`DeviceProbeWorker`, which runs the sidecar with a probe flag and reads
`KROMA_DEVICES` and `KROMA_BACKEND`. `PROBE_TIMEOUT_SECONDS` is 120, because
importing PyTorch and enumerating accelerators is slow on a cold cache; the
answer is cached for the session and `probeDevicesIfNeeded()` is the entry point
that respects that cache.

`KROMA_BACKEND_ERROR` is **not fatal to a probe** — it is the sentence the
settings tab shows explaining why no backend was found.

A usable model is a `.ckpt` **with a `.yaml`**, paired by `usable_models()` — see
[separation](../03-components/separation.md#models) for why the pairing does not
require matching names.

### The queue

`BackingTrackViewModel` is a `QAbstractListModel` of **jobs**, not of library
tracks, because what the tab shows is per-job state — queued, running, done,
failed, cancelled — which no track list has a place for.

`_pump()` runs them **strictly one at a time**:

> separation saturates whichever device it runs on, so a second concurrent job
> would make both slower and could exhaust GPU memory outright.

### Decode

`to_wav()` — ffmpeg, into a temporary directory. WAV because that is what the
model libraries read and write.

### The sidecar

`SeparationRunner._run_sidecar()` spawns the user's interpreter with
`app/separation/sidecar/separate.py` as a **file path**, and reads its stdout
line by line. Only `KROMA_*` lines are parsed; everything else, and all of
stderr, is captured and logged.

The sidecar picks a backend (`audio-separator` or MSST), stages the model, runs
the separation, and prints the output path. It **imports nothing from `app`**,
because it runs under a foreign interpreter.

Progress inside the model is scraped from the chunk loop into
`_SEPARATION_START`–`_SEPARATION_END` (20–92), with the ends reserved for load
and encode — so the bar moves during the parts that are not the model.

### Encode, exactly

`to_opus_exact()` is where the **seamlessness guarantee** is enforced:

> A model returns however many samples its windowing happened to produce, which
> is usually the input length and occasionally a few milliseconds off. Rather
> than measure and hope, the output is padded with silence and then cut to the
> mix's exact duration, so it comes out the right length by construction.

That matters because `BackingTrackService.duration_matches()` refuses anything
outside `DURATION_TOLERANCE_SECONDS` (0.05 s), read off the **actual files** —
`Track.duration_seconds` is an integer and carries up to a second of slop.

### Install

`BackingTrackService.install()` moves the file to `bt/<shard>/<ID>.opus`. The
tree mirrors `mix/` exactly, so no bookkeeping is needed to find it later.

Then `mark_available()` → `backing_track.added` → `PlayerViewModel` lights the
toggle up:

> An instrumental appearing for the playing track has to light the toggle up
> without the user touching anything — that is the whole payoff of generating one
> while it plays.

### Hearing it

`playerVM.toggleBackingTrack()` calls `QtMultimediaBackend.crossfade_to()`, which
is why there are **two decks**: the replacement is already playing, in sync and
silent, before anything is taken away from the listener. See
[play-a-track](play-a-track.md#two-decks-and-why).

---

## 4. Where state lands

| Where | What |
|---|---|
| `bt/<shard>/<ID>.opus` | the instrumental |
| `BackingTrackService._available` | an in-memory set. **Not a database column** — the file is the truth |
| event bus | `backing_track.added` |
| `backing_track_*` in `settings.json`, `app` scope | interpreter path, MSST path, model file, device, enabled, missing-behaviour, gain |

Nothing in `tracks.db` records that an instrumental exists. `has()` re-checks the
disk whenever the cache says no, so a stale entry costs one failed open rather
than a wrong answer.

---

## 5. Failure modes

| What happens | What the user sees |
|---|---|
| No interpreter configured | `canGenerate` is false; the tab says what to set |
| The interpreter has neither backend | `KROMA_BACKEND_ERROR` in the settings tab, naming what to install |
| No usable model | The model list is empty, and `_why_unusable()` says which file to rename |
| The probe times out | The device list stays empty and `deviceError` says so |
| The model runs out of memory | `KROMA_ERROR`; the job is marked failed and **the batch continues** |
| ffmpeg is missing | The decode fails before the sidecar is spawned |
| The output length is off | It cannot be — `to_opus_exact()` makes it right by construction |
| The user cancels | The child process is terminated; the job is marked cancelled; the temp directory goes |
| The window is closed mid-run | `persist_app_state()` calls `shutdown()` **first**, so the child does not survive holding the GPU |
| The track is deleted mid-run | The install fails; the job is marked failed |

---

## 6. Where to change what

| I want to… | Do this |
|---|---|
| Add a backend | A branch in `choose_backend()` and a `run_*` function in `app/separation/sidecar/separate.py`. **Nothing on Kroma's side changes** — the protocol is the seam |
| Add a protocol line | Document it in the sidecar's docstring, emit with `say()`, parse in `SeparationRunner._drain()`. Unknown lines are ignored, so versions interoperate |
| Change model discovery | `available_models()` and `_pair()` in `app/separation/models.py` |
| Change the progress mapping | `_SEPARATION_START`/`_SEPARATION_END` and `_install_chunk_progress()` in the sidecar |
| Change the output format or location | `to_opus_exact()` in `app/separation/encode.py`, and `BACKING_CATEGORY` in `app/utils/library_paths.py` if the path moves |
| Add a device kind | `DEVICES` in `app/settings/backing_track.py` and the probe branch in the sidecar |
| Generate something other than an instrumental | The sidecar already picks an output stem by name (`_INSTRUMENTAL_NAMES`). A second stem would need a second category beside `bt/`, and `BackingTrackService` assumes one |

---

## 7. Tests

| File | What it pins |
|---|---|
| `tests/test_separation_backend.py` | Backend detection, the protocol parse, model pairing, the "no usable backend" report |
| `tests/test_instrumental_import.py` | The other route into `bt/`, and the duration check both share |

The sidecar is exercised through `SeparationRunner` with a **stub script** rather
than a real model, so the suite needs no PyTorch and no GPU.
