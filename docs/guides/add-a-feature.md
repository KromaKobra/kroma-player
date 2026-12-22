# Add a feature

Read this if you are adding something the application does not do at all, and
want to know which layers you have to touch.

**Prerequisites:** [Containers](../architecture/02-containers.md).

The four narrower guides cover the common cases. This one is for when none of
them fits.

---

## Start by finding the smallest thing that works

Most "features" are smaller than they look. Work down this list and stop at the
first row that applies:

| If the feature is… | It is | Guide |
|---|---|---|
| another view of tracks | a `TrackQuery` in QML. **No backend change** | [render-a-track-list](../architecture/04-workflows/render-a-track-list.md) |
| another thing a track exposes | one `Field` | [Add a track column](add-a-track-column.md) |
| something the user configures | one settings key | [Add a settings toggle](add-a-settings-toggle.md) |
| another way music gets in | one parser | [Add an import source](add-an-import-source.md) |
| something QML needs to call | one view model | [Add a ViewModel](add-a-viewmodel.md) |
| purely visual | **Nocturne's**. Nothing in `app/` changes | `gui/README.md` |

If none fits, you are adding a subsystem. Read on.

---

## The shape of a subsystem

Every subsystem in this codebase has the same layering, and following it is what
makes the result testable:

```mermaid
flowchart TB
  vm["ViewModel<br/><i>Qt, main thread</i>"]
  workers["workers.py<br/><i>the ONLY module here that imports Qt</i>"]
  engine["the engine<br/><i>no Qt, no SQLAlchemy</i>"]
  pure["pure helpers<br/><i>no I/O — this is where the bugs live</i>"]
  svc["a Service<br/><i>if it changes the library</i>"]
  repo["a Repository"]

  vm --> workers --> engine --> pure
  vm --> svc --> repo
```

`app/exporter/` and `app/backup/` are both built exactly this way, and both say
so in their package docstrings:

> everything here is free of Qt and of SQLAlchemy so it can be driven from a test
> or from a worker thread, and `workers.py` is the only thing standing between it
> and the view model.

**Free of Qt** so it can be driven from a test without an event loop.
**Free of SQLAlchemy** so it can be driven from a worker thread without touching
the single shared session.

`naming.py` in the exporter is the archetype of the bottom layer:

> Pure functions and one small class, no filesystem writes and no database, which
> is deliberate: this is where the bugs live, so it is the part worth testing
> exhaustively.

---

## The order to build it in

### 1. The pure core

Whatever the feature *is*, with no I/O. Test it exhaustively here — it is
cheapest, and everything above depends on it being right.

### 2. The engine

Ties the pure parts together and does the I/O. Takes **frozen snapshots** rather
than ORM objects, so it can run on a worker thread. `ExportItem` and `BackupPlan`
are the models to copy — `BackupPlan` in particular, because it also crosses two
thread boundaries and is what the user confirms:

> the plan the user confirms is the exact plan that runs. Nothing is re-decided
> while files are being written.

### 3. The service, if the library changes

Only if the feature creates, edits or deletes library entities. Put it in
`app/services/`, emit an event after the commit, and add the event to
[the catalogue](../architecture/cross-cutting/events-and-invalidation.md) — the
checker fails until you do.

Not every feature needs one. Export and backup have no service at all: they read
the filesystem and write elsewhere.

### 4. The worker

`workers.py`, the only Qt in the package:

```python
class ThingWorker(QObject):
    stage = Signal(str)
    progress = Signal(int, int)
    finished = Signal(...)
    failed = Signal(str)
    cancelled = Signal(...)
    done = Signal()

    @Slot()
    def run(self):
        try:
            ...
        except ThingCancelled:
            self.cancelled.emit(...)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.done.emit()       # exactly once, last, on every path
```

Note the error-pair convention the codebase already follows:
`ExportError`/`ExportCancelled`, `SeparationError`/`SeparationCancelled`,
`BackupError`/`BackupCancelled`.

### 5. The view model

[Add a ViewModel](add-a-viewmodel.md). Use `own_worker()`. Release references in
`on_stopped`, never on `done`.

### 6. Wiring

`create_service_registry()`, **after everything it depends on**. If the ordering
is not obvious from the types, write the sentence saying why.

If it spawns a process or writes outside the vault, give it a `shutdown()` and
call it from `persist_app_state()`.

### 7. Settings

A module in `app/settings/`, named for the feature. See
[Add a settings toggle](add-a-settings-toggle.md).

### 8. The reference

`docs/VIEWMODELS.md`, and a section under
`docs/architecture/03-components/`. `scripts/check-docs` fails until the view
model is mentioned in both.

### 9. Documentation

A component document if it is a package, a workflow document if it is a user
action, an ADR if you made a choice whose reasoning would otherwise be lost.

---

## Decisions you will have to make, and the house answers

| Question | The answer here, and why |
|---|---|
| Can it run concurrently with itself? | **Almost certainly no.** Every subsystem serialises, and each has a reason — the shared session, one output drive, one GPU. See [the table](../architecture/cross-cutting/threading.md#concurrency-policy-per-subsystem) |
| Where does it stop when cancelled? | At a boundary where abandoning **leaves nothing behind**. Say which, and why, in a comment |
| What if a dependency is missing? | Pick one of the [six patterns](../architecture/cross-cutting/degradation.md#patterns-to-copy). Do not invent a seventh |
| Does the worker touch the database? | It must not touch the **shared session**. Snapshot first, or serialise the writers |
| Where does it persist? | [Persistence](../architecture/cross-cutting/persistence.md#where-to-change-what) |
| How does the UI learn something changed? | The event bus, from the service, after the commit |
| Does it write files? | `.part` then `os.replace()`. Always |

---

## Things that will bite you

**Releasing a worker reference on `done`.** The crash is intermittent and happens
when nobody is looking at the window. Read
[Threading](../architecture/cross-cutting/threading.md).

**A bus handler touching a Qt model.** The bus fires on whichever thread emitted.
Bounce through a signal.

**Assigning `Track.artists` without writing the order.** SQLAlchemy reads
`position` and can never write it. Flush, then `write_artist_order()`.

**Adding a model column without a migration.** It appears on fresh vaults and
nowhere else.

**Deleting a cover hash without counting all three tables.** You will delete
someone's artist portrait.

**Writing the database before the files it describes.** Backup writes databases
last for exactly this reason; the importer writes the row first and forbids
stopping between the two.

---

## Before you call it done

- [ ] `pytest` passes
- [ ] `scripts/check-docs` passes
- [ ] The new package has no Qt below `workers.py`
- [ ] The worker emits `done` on every path out of `run`
- [ ] References released in `on_stopped`
- [ ] Anything that outlives the window has a `shutdown()`
- [ ] New events are in the catalogue
- [ ] The view model is in `docs/VIEWMODELS.md` and in
      `docs/architecture/03-components/`
- [ ] A workflow document if this is a user action
- [ ] An ADR if you made a choice worth remembering
