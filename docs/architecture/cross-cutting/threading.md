# Threading

Read this if you are about to write, change, or debug anything that runs off the
UI thread. **This is the most important page in the set** — more
new-contributor crashes come from getting this wrong than from everything else
combined.

**Prerequisites:** [Containers](../02-containers.md).

---

## The one rule

> **The last Python reference to a worker may only be dropped after its thread
> has finished.**

That is the whole rule. `own_worker()` in `app/viewmodels/worker_threads.py` is
that rule as four lines of wiring, and every long job in this application is
expected to use it.

---

## The shape every long job has

```mermaid
flowchart LR
  subgraph main["Main thread"]
    vm["ViewModel<br/><i>holds both references</i>"]
  end
  subgraph worker["Worker thread — QThread"]
    w["Worker<br/><i>QObject with a run slot</i>"]
  end

  vm -->|"moveToThread, then started → run"| w
  w -.->|"progress, finished, failed (queued)"| vm
  w -.->|"done, exactly once, last"| vm
```

A `QObject` worker with a `run` slot, moved onto a `QThread`, reporting back
through signals, with the view model holding a reference to both while they
live. `ImportStashWorker`, `TrackSourceWorker`, `FetchAudioWorker`, `ExportWorker`,
`BackupScanWorker`, `InstrumentalMakeWorker` — all the same shape.

Signals cross the boundary as **queued connections**, so a slot on the view model
runs on the main thread. That is what makes it safe to touch a Qt model from a
`finished` handler and unsafe to touch one from inside `run`.

---

## Why the rule exists

A worker is created **without a Qt parent**, so Python owns it and letting the
last reference go *is* a `delete`. Doing that from the main thread while the
worker's own thread is still alive — and still holding a `deleteLater` of its own
— is two threads deleting one object, which Qt ends the process over.

It is a race, so it does not happen every time. It happened often enough in the
import flow to be reported as *"cancelling sometimes crashes the app"*.

### The tempting mistake: releasing on `done`

`done` is when the work is over, so it looks like the place to drop the
references. It is the one place they must not be dropped: **`done` is emitted
from inside `run`**, so the thread is by definition still running.

What makes the difference between "usually fine" and "crashes" is only how much
the view model happens to do in between. A handler that rebuilds a model is often
delay enough for the worker to have deleted itself first. A *cancelled* run,
which reports no result at all, has no delay to offer — which is why cancelling
was where it showed up.

### The subtler mistake: assuming `finished` means gone

It does not, and assuming it did is what kept the crash alive:

```c
void QThreadPrivate::finish(...)
{
    ...
    emit thr->finished(QThread::QPrivateSignal());
    QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
    ...
}
```

Qt emits `finished` **before** it flushes the thread's deferred deletes — and
that flush is where the worker's own `deleteLater` finally runs. So at the
instant `finished` fires, the thread is still running and still owes exactly the
one delete this whole mechanism exists to serialise against.

The view model's `on_stopped` is queued to the main thread, so it can drop the
last reference — deleting the worker's C++ object from the *wrong* thread — while
the worker thread is a few instructions away from deleting it itself. Two
threads, one object, again.

That window is small and it is quiet. The main thread only wins the race when it
is free to run the queued slot immediately, which is exactly when nothing is
being drawn. It reads as **"the import crashes when you look away."**

```mermaid
sequenceDiagram
    participant Main as Main thread
    participant T as Worker thread

    T->>T: run() finishes its work
    T-->>Main: done  (queued — but run() has not returned)
    Note over T: still running
    T->>T: quit() → event loop exits
    T-->>Main: finished (queued)
    Note over T: deferred deletes NOT yet flushed
    rect rgb(120, 40, 40)
        Main->>Main: on_stopped drops the last reference → delete
        T->>T: sendPostedEvents(DeferredDelete) → delete
    end
    Note over Main,T: two threads, one object
```

---

## The fix, and why it is shaped that way

```python
def own_worker(thread, worker, on_stopped):
    worker.done.connect(thread.quit)
    worker.done.connect(worker.deleteLater)
    # Must stay first: nothing below may touch the worker or the thread
    # until the thread has finished unwinding.
    thread.finished.connect(thread.wait)
    thread.finished.connect(on_stopped)
    thread.finished.connect(thread.deleteLater)
```

`done` only stops the thread and asks the worker to delete itself — **both of
which happen inside the thread that owns it.** The view model's own teardown
hangs off `finished`.

`thread.wait()` sits on the front of `finished` and **must stay first**. It is a
bound method of the thread object, which lives on the view model's thread, so it
is queued like the two connections after it and runs before them. By the time
anything else touches either object, the thread is genuinely finished.

### The `on_stopped` contract

`on_stopped` must be a **bound method of a `QObject` living on the same thread as
the thread object** — every call site passes a view model's own slot. That is
what makes it, and the `wait` ahead of it, queued rather than direct. A plain
function would have no receiver to queue to and would run on the worker thread,
where waiting on itself is a no-op and the race is back.

It takes no arguments: `QThread.finished` carries none. A view model that needs
to know *which* job ended keeps that on the worker's own `done` signal, which
does.

### The worker contract

The worker must expose a `done` signal emitted **exactly once, last, on every
path out of `run`** — including the failure and the cancellation paths. Its
arguments, if any, are ignored by `own_worker()`. In practice that means:

```python
@Slot()
def run(self):
    try:
        ...
        self.finished.emit(result)
    except Exception as exc:
        self.failed.emit(str(exc))
    finally:
        self.done.emit()
```

Miss the `finally` on one path and the thread never quits, the view model never
learns the job ended, and the app leaks a thread per attempt.

---

## What goes on `done` and what goes on `finished`

| Do this | On which signal | Why |
|---|---|---|
| Drop a row's spinner, announce a result, update a model | `done` (or the worker's own `finished`/`failed`) | It has to happen **promptly** — the user is looking at it |
| Release the worker and thread references, clear the "a job is running" flag, start the next queued job | `on_stopped`, i.e. `QThread.finished` | Only safe once the thread has genuinely unwound |

Anything a view model needs to do promptly still belongs on `done`. Only the
references have to wait.

---

## Cancellation

Cancellation in this codebase is **cooperative and checked at boundaries**, never
by killing a thread. `CancellableWorker` in `app/importer/import_workers.py` is
the base: `cancel()` sets a flag, and `run` polls it between units of work.

Where each subsystem draws the boundary, and why:

| Subsystem | Checked between | Reason |
|---|---|---|
| Import search | files | One network match per file; stopping mid-request buys nothing |
| Import stash | phases, and **last just before `finalize_and_stash()`** | See below |
| Export | tracks | A four-minute track transcodes in a couple of seconds, so killing ffmpeg mid-file would buy no responsiveness and cost process-handle bookkeeping |
| Backup | files | A track is a few megabytes; a copy abandoned at a file boundary leaves a `.part` the next run sweeps, one abandoned mid-`os.replace()` has nowhere good to land |

The stash boundary is the one worth internalising, and `StopCheck` in
`app/importer/stash.py` documents it:

> Everything before `finalize_and_stash()` happens inside a temporary directory —
> the transcode, the artwork fetch, the metadata. Abandoning any of it leaves
> nothing behind. `finalize_and_stash()` is the other side of that line: it
> creates the track row and *then* moves the audio into the vault, so an
> interruption between those two writes leaves the library holding a track whose
> file does not exist — which no later import would notice or repair.

So the last check is the one immediately before it, and **once past, a stash
finishes whatever the user has clicked.** Stop at the next safe boundary, not at
the next instruction.

The same hazard in the other direction shapes `apply_plan()` in
`app/backup/apply.py`, which writes the databases **last**: an interruption then
leaves audio the database has not caught up with, which is harmless, rather than
a database describing files that were never written.

---

## Concurrency policy per subsystem

Nothing here runs two of itself at once, and in every case that is a decision
rather than a simplification.

| Subsystem | Policy | Why |
|---|---|---|
| Import stash | **one at a time**, through an internal queue in `ImportViewModel` | Concurrent writers on the one shared SQLAlchemy session |
| Cover prefetch | **runs beside a stash** | The one worker that writes nothing — it fetches bytes and hands them back, touching no model, no database and no service. What it buys is the overlap a serial queue otherwise gives up: a stash spends most of its time transcoding on the CPU, so the next row's artwork can come down the wire during it for free |
| Online search (a plugin's track source) | one, superseded by the next | A second query's results would race the first's into the model |
| Fetching audio | one at a time | Same session constraint |
| Plugin calls | **many at once, into one process** | A plugin answers each request on its own thread (the SDK's doing), so a thirty-second fetch never holds up an identify or an artwork lookup. Kroma's side is one `PluginProcess` per plugin, whose `call()` blocks only the worker that made it |
| Export | one at a time | The destination is usually one external drive or USB stick, where two writers make both slower and would race for filenames |
| Backup | one at a time | Same, plus they would race for the same manifest |
| Separation | **strictly one at a time** | It saturates whichever device it runs on. A second concurrent job would make both slower and could exhaust GPU memory outright |
| Lyric fetch | one at a time | Two searches for one track would race each other into the same row, and a user can click faster than a search returns. `LyricsViewModel.is_fetching` is the guard, and the mic button's disabled state |
| Lyric tag walk | one per session, and it runs beside everything | Like the cover prefetch it writes nothing at all: it opens files, reads a tag and hands batches back for the UI thread to store. It also only ever runs once per library, so there is nothing for a second one to do |
| Program versions | one at a time, and only once Settings is looked at | `ProgramVersions` runs ffmpeg and each plugin's programs to ask how old they are. Some take seconds to start, so the pages show the last answer and `changed` brings a new one. Reading `dependenciesVM.programs` or `pluginsVM.plugins` never runs anything: both are read while the window is being built |

---

## The database and threads

**One `Session`, created in `create_service_registry()` and shared by every
repository.** SQLAlchemy sessions are not thread-safe, so the rule is:

> A worker thread must not touch the shared session.

Two patterns satisfy it, and both are in use:

- **Snapshot on the UI thread, hand the snapshot over.** `ExportViewModel` does
  the database work itself, on the UI thread, before handing off — one
  already-eager-loaded query — and the worker receives frozen `ExportItem`
  values. `BackupPlan` is frozen for the same reason: the scan worker builds it,
  the view model displays it, the apply worker executes it.
- **Serialise the writers.** The stash and fetch workers *do* use the shared
  `TrackService`, and the view models run them one at a time so there is never a
  second writer.

`PRAGMA journal_mode=WAL` (see `_configure_sqlite()` in
`app/database/connection.py`) lets readers run while a write is in progress,
which is what makes it safe to read pages of rows as the user scrolls while a
fetched track commits.

`CoverStore` is the exception that proves the rule: it is written from workers
and read from Qt's own image-loading threads, so it gives **each thread its own
SQLite connection** via `threading.local`, because SQLite connections cannot be
shared across threads.

---

## Threads you do not create

Two exist without any of the machinery above, and both can surprise you.

**Qt's image-loading threads.** `CoverImageProvider` is registered with
`ForceAsynchronousImageLoading`, so Qt calls `requestImage()` on a worker thread
— which is why AVIF decoding never blocks the render thread. But this is Python:
the decode holds the GIL, and the thread it is taking it from is the one running
the list's `data()` calls and QML bindings. **A cover cache that cannot converge
therefore reads as scroll lag, not as slow artwork**, which is why the LRU in
`app/artwork/cover_provider.py` is bounded by *bytes* rather than by entries.

**The event bus fires on whoever emitted.** `EventBus.emit()` is a plain
synchronous loop over the subscriber list. A `track.added` emitted from a stash
worker therefore runs `TrackQuery._on_track_added()` **on the worker thread**.
That is exactly why `TrackQuery` bounces it through a Qt signal
(`_libraryChanged`) before touching the model:

```python
def _on_track_added(self, track) -> None:
    self._libraryChanged.emit("added", getattr(track, "id", 0) or 0)
```

Any new bus subscriber that touches a Qt model must do the same. See
[Events and invalidation](events-and-invalidation.md).

**A plugin's own threads.** Each `PluginProcess` runs three plain Python
threads — a writer fed from a queue, a reader that resolves each request's
future by id, and one draining the child's stderr into `logging`. None of them
touches Qt, and none is a `QThread`. What they produce reaches the rest of the
application two ways: the worker blocked in `call()` wakes with the answer, or
`PluginHost` emits a signal — a crash, a job's progress — from the reader
thread, which arrives queued on the UI thread.

`call()` **blocks**, so it refuses the UI thread outright with
`MainThreadCall`. Every provider call is made from a worker; see
[plugins](../03-components/plugins.md#threading).

---

## Shutdown

Four things own something that outlives the window unless stopped, and
`persist_app_state()` in `app/bootstrap.py` stops all four **before** anything
else:

- `PluginHost.shutdown()`, first — every plugin is a child process, often with
  children of its own. Shutting the host down fails every call in flight, so a
  worker blocked on a plugin wakes now and its thread can be joined; then each
  process is asked to stop, given about a second, and killed with its process
  group. The updater calls it too, before it replaces the application.
- `BackingTrackViewModel.shutdown()` — a separation runs in a child interpreter
  Kroma started, and closing the window must not leave it holding the GPU with
  nowhere to deliver its output.
- `ExportViewModel.shutdown()` — it writes into a folder outside the vault, and a
  thread still doing that after the window is gone would be indefensible.
- `BackupViewModel.shutdown()` — the same, twice over: it writes outside the
  vault *and* holds a lock file inside the backup that nothing else will clear.

A new subsystem that spawns a process or writes outside the vault needs the same
treatment, and the place to add it is the top of `persist_app_state()`.

---

## Symptoms and their causes

| What you see | What it usually is |
|---|---|
| Crash on cancelling, intermittently | References released on `done` instead of `on_stopped` |
| "Crashes when you look away" | `on_stopped` connected without `thread.wait()` in front of it |
| A thread leaks on every attempt | `done` not emitted on some path out of `run` — usually the exception path |
| `QObject: Cannot create children for a parent in a different thread` | A worker creating a `QTimer`/`QObject` parented to something on the main thread |
| Scroll stutters while artwork loads | The cover LRU is thrashing; see the GIL note above |
| A model updates from nowhere and then Qt complains | A bus handler touching a model directly instead of bouncing through a signal |
| `database is locked` | Two writers, or a worker using the shared session |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a long-running job | New `QObject` worker in the subsystem's `workers.py`, `done` emitted last on every path, `own_worker()` in the view model, references dropped only in `on_stopped`. Copy `ExportWorker` — it is the smallest complete example |
| Make a job cancellable | Subclass `CancellableWorker`, poll `self._cancelled` at a boundary where abandoning costs nothing, and document where that boundary is and why |
| Subscribe to the event bus from something Qt-backed | Bounce through a private `Signal` first, as `TrackQuery` does |
| Run two of something concurrently | Read the concurrency table above first. Each entry is a decision with a reason, and the reason is usually the single shared session |
| Add something that must stop at shutdown | Give it a `shutdown()` and call it from `persist_app_state()` |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_worker_threads.py` | `own_worker()` itself — and note *how*: one test pins the invariant (teardown really is deferred until the thread has stopped), and two more run the whole cycle many times over, because a regression here is a race rather than a mistake and **a test for it does not fail, it dies.** One of those deliberately holds the main thread off with a sleep in the pump, which is what keeps the race window open every cycle; it ran green over a crash that was live in the app for months |
| `tests/test_import_cancel.py`, `tests/test_import_abort.py` | Cancellation at the import boundaries |
| `tests/test_backup.py` | The scan/apply split and cancellation between files |
| `tests/test_plugin_process.py` | Concurrent and out-of-order replies, cancel and timeout, a crash failing every call in flight, `shutdown()` waking a blocked worker, and the main-thread guard |

The whole suite runs headless — see [Testing](testing.md) — which is possible
because the models never depend on an event loop to be correct: the coalescing
flush is exposed as `flush_now()` so a test can drive it directly.

## Activity writer

ActivityWriter owns its sqlite3 connection for activity.db on a dedicated Python
thread. The main-thread PlaybackTracker sends only boundaries and 30-second
checkpoints through a bounded nonblocking queue. Startup recovery, read-only library
reconciliation and retention run on the writer. No ORM objects cross that boundary.
Shutdown drains for at most two seconds before settings persistence.


Diagnostic reads run on ActivityWriter's owned connection as queued operations,
so copying a report can follow preceding updates without UI-thread SQLite I/O.
Results and clear acknowledgements cross ActivityViewModel's queued Qt signal
only after commit. New optional job collaborators never touch SQLite directly.


Activity history pages and JSON exports use owned, cancellable HistoryWorkers on
separate read-only connections. Page results carry generations; clears reject
old results and queue one new read. Exports stream records on the worker rather
than building a whole history document on the UI thread. Usage heartbeat work
is in-memory until a five-minute batch or lifecycle boundary.

Autoplay runs one SimilarWorker at a time, owned and cancellable in the same way. The
queue is only read and changed on the main thread: the worker gets a copy of what is
wanted, and QueueManager.add_similar() turns the answer down if the queue has moved on
to something else since.
