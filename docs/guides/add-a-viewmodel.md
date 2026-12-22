# Add a ViewModel

Read this if QML needs something the existing view models cannot give it.

**Prerequisites:**
[viewmodels](../architecture/03-components/viewmodels.md) ·
[Dependency injection](../architecture/cross-cutting/dependency-injection.md).

View models are internal. Python and the QML that uses it change in the same
commit, with no version number between them.

---

## First: do you need one?

| You want | Use instead |
|---|---|
| another list of library tracks | a `TrackQuery` declared in QML. **No backend change** |
| to remember GUI state | `settingsVM.setValue()` |
| another property on an existing feature | a property on that feature's view model |
| a whole new feature with its own state and actions | read on |

---

## 1. Pick a shape

Almost every view model is one of five things, and picking decides most of the
rest.

| Shape | Base class | Copy |
|---|---|---|
| **Track list** — rows are library tracks | `TrackListModel` | `PlaylistTracksViewModel` |
| **Bespoke list** — rows are something else, and there are few of them | `QAbstractListModel` | `ArtistsViewModel` |
| **Editor** — one entity, staged | `QObject` | `TrackEditViewModel` |
| **Job runner** — a worker, progress, cancel | `QObject` | `ExportViewModel` |
| **State object** — properties over a service | `QObject` | `DependenciesViewModel` |

Subclassing `TrackListModel` gets you demand-driven loading, the shared row
cache, selection and `totalDuration` for free. A bespoke list is the right answer
when the rows are **bounded by the library rather than by anything a user types**
— `ArtistsViewModel` says why it does not page.

---

## 2. Write it

```python
"""Widget ViewModel — one sentence saying what a GUI uses this for.

Then the paragraph that is worth reading: what is non-obvious about it, and why
it is shaped this way rather than another way.
"""
from PySide6.QtCore import Property, QObject, Signal, Slot


class WidgetViewModel(QObject):
    """Holds the widget state a GUI binds to."""

    changed = Signal()
    error_occurred = Signal(str)

    def __init__(self, widget_service, event_bus) -> None:
        super().__init__()
        self._service = widget_service
        self._value = 0
        event_bus.subscribe("widget.updated", self._on_widget_updated)

    @Property(int, notify=changed)
    def value(self) -> int:
        return self._value

    @Slot(int)
    def setValue(self, value: int) -> None:   # noqa: N802 — QML naming
        ...
```

Rules that are not negotiable:

- **Take collaborators as constructor arguments.** Never call
  `registry.get_service()` — the registry is dependency injection, not a service
  locator.
- **No SQL.** That is a repository's job.
- **No business rules that would survive a CLI.** Those belong in a service or in
  `app/settings/`.
- **Long work goes on a worker.** A synchronous network call in a slot freezes
  the window.
- **A bus handler that touches a Qt model must bounce through a signal first**,
  because the bus fires on whichever thread emitted. `TrackQuery` is the
  reference implementation.

---

## 3. Register it

```python
# app/bootstrap.py, in create_service_registry(),
# after everything it depends on
widget_vm = WidgetViewModel(widget_service, event_bus)
registry.register('widget_view_model', widget_vm)
```

If the ordering is not obvious from the types, **write the sentence saying why**.
Every non-obvious ordering in that function already carries one.

```python
# app/main.py
CONTEXT_PROPERTIES = {
    ...
    "widgetVM": "widget_view_model",
}
```

---

## 4. Document it

`scripts/check-docs` **fails** until `widgetVM` appears somewhere under
`docs/architecture/03-components/` and in `docs/VIEWMODELS.md`. That is
deliberate — QML finds a view model by name while it runs, so nothing else would
tell the next person it exists.

- add a row to the table in
  `docs/architecture/03-components/viewmodels.md`;
- add a section to `docs/VIEWMODELS.md` saying what its members mean.

---

## 5. If it owns a worker

```python
thread = QThread(self)
worker = WidgetWorker(...)
worker.moveToThread(thread)
thread.started.connect(worker.run)
worker.finished.connect(self._on_finished)
worker.failed.connect(self._on_failed)
own_worker(thread, worker, self._on_stopped)
self._thread, self._worker = thread, worker
thread.start()
```

**Release the references in `_on_stopped`, never in a `done` handler.** Read
[Threading](../architecture/cross-cutting/threading.md) before writing this —
getting it wrong produces a crash that only happens sometimes, and only when
nobody is looking at the window.

The worker must emit `done` **exactly once, last, on every path out of `run`**,
including failure and cancellation. A `finally:` block.

---

## 6. If it spawns a process or writes outside the vault

Give it a `shutdown()` and call it from the top of `persist_app_state()`, beside
`backingVM`, `exportVM` and `backupVM`.

---

## 7. Tests

`tests/test_wiring.py` fails until the context property resolves to a registered
service — that is the first test to run.

Then behaviour tests in a file named for the feature. If it owns a worker, make
sure the test **joins the thread**: a test that drops a view model with a live
thread under it crashes the runner rather than failing.

---

## Checklist

- [ ] Checked it is not really a `TrackQuery` or a `settingsVM` key
- [ ] Picked one of the five shapes
- [ ] Collaborators passed in, not looked up
- [ ] Constructed in `create_service_registry()` after its dependencies
- [ ] Registered under a snake_case name
- [ ] Added to `CONTEXT_PROPERTIES`
- [ ] Documented in `docs/architecture/03-components/viewmodels.md`
- [ ] Documented in `docs/VIEWMODELS.md`
- [ ] `own_worker()` used, references released in `on_stopped`
- [ ] `shutdown()` wired into `persist_app_state()`, if applicable
- [ ] `tests/test_wiring.py` passes
- [ ] `scripts/check-docs` passes
