# Add a settings toggle

Read this if you want to add something the user can change and the app
remembers.

**Prerequisites:**
[settings-and-session](../architecture/03-components/settings-and-session.md).

---

## First: whose setting is it?

This is the decision that matters most, and getting it wrong is the one mistake
worth avoiding.

```mermaid
flowchart TB
  q{"Would this still make sense<br/>if the frontend were a CLI?"}
  q -->|yes| backend["Backend policy<br/><i>a typed façade over the app scope</i>"]
  q -->|no| gui["GUI state<br/><i>settingsVM — the backend never learns what it means</i>"]
  backend --> perm{"Is it a permission<br/>rather than a preference?"}
  perm -->|yes| special["No setter, recorded,<br/>fails closed — see plugin consent"]
  perm -->|no| normal["A property pair on the façade"]
```

| Example | Whose | Why |
|---|---|---|
| "how long before a track counts as listened" | **backend** | It changes what the queue *does* |
| "skip tracks with no instrumental" | **backend** | Same |
| which interpreter runs separation | **backend** | Machine configuration — a GUI storing it would lose it on a switch |
| where the last export went | **backend** | Same, and re-picking a drive every time is a permanent irritation |
| whether imported rows leave the list | **backend** | It is about what the list *contains*, not how it is drawn |
| column widths, window geometry, accent colour | **GUI** | Presentation, owned outright |

---

## Second: how long should it last?

Both scopes are split across two files, and the question is the same on either
side of the first one: **session is where you were; settings is how you like it.**

| Document | Holds | The test |
|---|---|---|
| `settings.json` | how you like it | Would a user be annoyed to lose it? |
| `session.json` | where you were | Would a user *expect* to lose it on a reset? |

| Example | Which |
|---|---|
| accent, sort order, column widths | **settings** |
| export format, backup destination, separation interpreter | **settings** |
| the download agreement | **settings** — and written atomically |
| the queue and the history | **session** |
| window size, which page was open, which pane was showing | **session** |

The two files have separate blast radii, which is the whole reason they are two:
deleting `session.json` gives a fresh-looking launch with every preference intact,
and a torn write to the queue can no longer revoke the download agreement.

---

## Case A: GUI state

**Nothing to do in the backend.** From QML, picking the pair by the table above:

```qml
// how you like it → settings.json
settingsVM.setValue("panel.accent", "ember")
var accent = settingsVM.value("panel.accent", "aurora")

// where you were → session.json
settingsVM.setSessionValue("panel.rightWidth", 320)
var w = settingsVM.sessionValue("panel.rightWidth", 280)
```

The key is placed inside Nocturne's own subtree automatically, writes are
debounced by 750 ms, and the backend stores a value it never interprets.

From a QML `pragma Singleton` — a theme file, typically — `settingsVM` is out of
reach, because a singleton cannot see root-context properties. Use
`import Kroma.Settings 1.0` and the `SettingsStore` singleton, which has the same
slots over the same store. See
[`settingsVM`](../VIEWMODELS.md#settingsvm--persistence).

**Do not add a backend property for a GUI preference.** The whole point of the
store is that presentation left the backend without losing persistence, and the
module docstring is explicit: it *must never grow code that* knows what a key
means.

---

## Case B: backend policy

### 1. Pick a module

One per feature, in `app/settings/`. Adding to an existing feature means adding to
its module; a new feature means a new module, named for it:

> a settings module is named for the feature it configures, and importing is not
> downloading, exporting or backing up.

### 2. Add the key, the default, and a typed property

```python
# app/settings/playback.py
CROSSFADE_MS_KEY = "crossfade_ms"
DEFAULT_CROSSFADE_MS = 150

class PlaybackSettings:
    @property
    def crossfade_ms(self) -> int:
        return _as_int(self._store.app_get(CROSSFADE_MS_KEY), DEFAULT_CROSSFADE_MS)

    @crossfade_ms.setter
    def crossfade_ms(self, value: int) -> None:
        self._store.app_set(CROSSFADE_MS_KEY, max(0, min(2000, int(value))))
```

**Coercion and clamping happen here, once**, because the store keeps strings and
never interprets them. Every façade has `_as_bool`, `_as_int`, `_as_float`,
`_as_text` or `_as_choice` helpers — copy the one that fits.

### 3. Construct it, if the module is new

In `create_service_registry()`, **after `SettingsStore`** and before anything
that reads it. See
[Dependency injection](../architecture/cross-cutting/dependency-injection.md#3-settings-before-the-view-models).

### 4. Expose it to QML

A property pair on the view model that owns the feature:

```python
def _get_crossfade(self) -> int:
    return self._settings.crossfade_ms

def _set_crossfade(self, value: int) -> None:
    if value == self._settings.crossfade_ms:
        return
    self._settings.crossfade_ms = value
    self.playback_settings_changed.emit()

crossfadeMs = Property(int, _get_crossfade, _set_crossfade,
                       notify=playback_settings_changed)
```

**Do not route it through `settingsVM`.** That channel places every key inside
`gui.nocturne` and cannot reach the `app` scope — which is deliberate, and is
what stops QML granting itself the download permission.

### 5. Document it

`docs/VIEWMODELS.md`, in the section for that view model.

### 6. The GUI

A control in the relevant tab under `gui/views/settings/`.
`ToggleSwitch.qml` and `NumberSetting.qml` are the components. The
[settings component guide](../../gui/components/settings/README.md) lists the
others, and says which words go on the page and which go behind the info button.

---

## Case C: a permission, not a preference

If the setting gates something the app should not do without the user explicitly
agreeing, it is shaped differently. Plugin consent — `accept_consent()`,
`needs_consent()` and `has_consent()` on `PluginHost` in `app/plugins/host.py` —
is the pattern:

- **no plain setter** — an accept method that records *what* was agreed to (a
  hash of the exact text shown) and when, so consent is recorded rather than
  inferred, and flushed at once rather than at shutdown;
- **the check compares what was recorded** with what would be shown now, so
  revising the text re-asks everyone;
- **every malformed value reads as blocked** — missing keys, hand-edited strings,
  an unreadable settings file;
- **a GUI cannot write it** — it lives outside `gui.nocturne` (consent is in
  the store's own `plugins` scope), and the view model exposes an accept slot
  and read-only properties, so assigning it from QML is an error rather than a
  bypass;
- **the gate is checked more than once** in the code path it guards: at the top,
  and again immediately before the irreversible act — `AudioSource.get()` checks
  one line above the request.

---

## When to persist, and where

| It is | Store it |
|---|---|
| a remembered preference | in a façade over the `app` scope of `settings.json` |
| backend state the app rebuilds by being used | in the `app` scope of `session.json`, via `session_app_set()` |
| presentation | not at all — it is the GUI's |
| **irreversible on this run** | **not at all.** Ask per run |

That last row is a real decision, not a hypothetical.
`BackupOptions.delete_extras` is deliberately not stored:

> whether to delete files the library no longer has is the only irreversible
> action in the feature, so it is chosen per run rather than remembered.

---

## Tests

`tests/test_settings_tabs.py` — the default, the round-trip, the clamp, and what
a malformed stored value does. For a permission, follow
`tests/test_plugin_consent.py`, which tests the recorded hash, changed text
asking again, the scope a GUI cannot write, and every gate.

---

## Checklist

- [ ] Decided whose setting it is
- [ ] Key constant and default in the right `app/settings/` module
- [ ] Typed property with coercion and clamping
- [ ] Constructed in `create_service_registry()`, if the module is new
- [ ] Property pair on the owning view model
- [ ] `docs/VIEWMODELS.md`
- [ ] A control in the GUI's settings tab
- [ ] `tests/test_settings_tabs.py`
- [ ] `scripts/check-docs` passes
