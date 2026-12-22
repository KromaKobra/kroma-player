# Add an import source

Read this if you want the app to accept music from somewhere it does not accept
it from today.

**Prerequisites:**
[import](../architecture/03-components/import.md) ·
[import-local-files](../architecture/04-workflows/import-local-files.md).

---

## First: is your source online?

Then it is not a core import source — it is a plugin's. Anything that needs the
network to turn what the user gave into rows belongs in a plugin
([ADR 0015](../architecture/decisions/0015-online-features-are-out-of-process-plugins.md)):
declare it under `contributes.importSources` in the manifest and answer
`importSource.resolve` with rows. Kroma already draws the menu entry, asks for
the text or the file, calls the plugin through `ImportSourceWorker`, and puts
the rows into the list through the same merge path as everything below. The
[Plugin API](../PLUGIN_API.md) has the details; nothing in `app/` changes.

The rest of this guide is for a source the core reads by itself — a file
format, a folder layout, a playlist export.

---

## The seam

Every core import source produces the same thing:

```python
ProbedFile(path=..., external_ids={...}, title=..., artist=..., album=..., ...)
```

A local file produces one from its tags. A CSV row produces one from spreadsheet
columns, with `path=None`. `external_ids` is keyed `provider:kind`, the shape
`app/plugins/external_ids.py` reads; which tags and columns fill it comes from
the enabled plugins' declarations, not from the parser.

**Everything after that is shared** — identifying, the state classifier, the
list, the save queue, the workers. So adding a source is: **produce `ProbedFile`
objects and hand them to the existing flow.**

```mermaid
flowchart LR
  a(["local files"]) --> P
  b(["a CSV"]) --> P
  d(["your source"]) --> P
  P["ProbedFile"] --> M["identify<br/><i>an identity provider, or skipped</i>"] --> L["the import list"] --> S["stash or fetch"]
```

---

## 1. Decide: stash or fetch?

This is the only real decision, and it is the flag `is_download` on each row.

| Your source gives you | Rows are | Saved by |
|---|---|---|
| **audio already on the machine** | stash rows (`path` set) | `ImportStashWorker` — transcode and file it |
| **an identifier and nothing else** | download rows (`is_download=True`) | `FetchAudioWorker` — an enabled audio source fetches it |

From `ImportViewModel`'s docstring:

> A local file is *stashed* — it is already on the machine and only has to be
> transcoded and filed. A CSV row and a row from a plugin's import source are
> *downloaded*, because nothing but an id is known about them. **Where a
> downloaded row came from stops mattering the moment it is in the list**, which
> is why the flag says what happens to it rather than who sent it.

Both kinds can sit in **one list** — a folder, a CSV and a plugin's rows can be
gathered and taken in one batch.

A download row is only worth offering when something can fetch it. A row whose
ids no enabled audio source accepts classifies as `unavailable`, and the CSV
source is not offered at all without one — check `pluginsVM.hasAudioSource` the
same way if your rows are downloads.

---

## 2. Write the parser

A module in `app/importer/`, pure and Qt-free so it can be tested directly.
`app/importer/csv_import.py` is the worked example.

```python
def parse_thing(path: Path) -> list[ProbedFile]:
    """Turn a <thing> into import candidates.

    Raises:
        ThingColumnsMissingError: when there is nothing to match a row on.
    """
```

Three conventions worth copying from the CSV parser:

**Aliases, not exact names.** `CSV_COLUMN_ALIASES` maps each canonical field to
an ordered list of accepted names; the first present wins, matched
case-insensitively with spaces and underscores equivalent. Accepting a new
spelling is then one list entry.

**Normalisers as pure functions.** `extract_spotify_id()`, `parse_bpm()`,
`normalize_date()`, `normalize_key()` — each accepts the several shapes a real
export produces, and each is testable on its own.

**Refuse honestly.** A source with nothing to match on raises a named exception
the view model surfaces as a message. Silently importing nothing is worse.

---

## 3. Add the entry point

A slot on `ImportViewModel`. Copy `analyzeCsv()` — it is the closest existing
shape, and the order of these lines matters:

```python
@Slot(QUrl)
@Slot(str)
def analyzeThing(self, source) -> None:
    # Emits its own message — do not emit another.
    if not self._can_start():
        return

    paths = self._to_local_paths([source])
    if not paths:
        self.error_occurred.emit("No file was selected.")
        return

    self._reset_flow_state()
    # Stamps is_download on every row this run brings. Omit it and your
    # rows will be treated as local files with no audio behind them.
    self._set_download_mode(True)

    try:
        files = parse_thing(Path(paths[0]))
    except ThingColumnsMissingError as exc:
        self.error_occurred.emit(str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("Thing parse failed")
        self.error_occurred.emit(f"Could not read that file: {exc}")
        return

    if not files:
        self.error_occurred.emit("That file contained no usable rows.")
        return

    self._candidates = files
    self._use_filename_fallback = False
    self._start_search(files)
```

Four things that are easy to get wrong:

- **`_can_start()` complains for you.** It emits `_busy_message()` itself and
  returns `False`; emitting a second message double-reports.
- **`_set_download_mode(True)` is what makes these download rows.**
  `_on_search_finished()` stamps `is_download` from `_download_mode`, so without
  this line the rows classify as stash candidates with no audio behind them. A
  source whose rows *are* local files leaves it alone.
- **Pass the parsed list to `_start_search()` unfiltered.** It calls
  `_without_listed()` itself — which returns a `(kept, skipped)` **tuple**, not a
  list — and reports the "already in the import list" case with its own message.
- **`_reset_flow_state()` before parsing**, so a previous run's counts and its
  analysis do not leak into this one.

---

## 4. If your rows need a metadata overlay

Download rows can carry metadata that beats what the audio source will report.
`csv_overlay_result()` builds that dict, and the precedence in
`fetch_and_stash()` (`app/importer/fetch.py`) is:

1. the row the audio source returned with the file, as the base;
2. **your override, wherever non-empty**;
3. `artist_refs` enrichment, after both.

Keys use the canonical `track_info` names: `title`, `artists`, `album`,
`release_date`, `bpm`, `musical_key`, `genres`, `spotify_id`, `isrc`,
`copyright_text`, `artist_refs`.

**Pass the override only when non-empty.** The "any non-empty value wins" test
lets an empty *list* through, so `[]` for `artist_refs` would erase what the
source supplied.

---

## 5. If your source is slow

If parsing takes noticeable time, it belongs on a worker. Copy
`ImportAnalyzeWorker`: subclass `CancellableWorker`, wrap `run` in
try/except/finally, emit `done` **last on every path**, and wire it with
`own_worker()`.

Pick your cancellation boundary deliberately and say why in a comment. The rule
is **stop at the next safe boundary, not the next instruction** — see
[Threading](../architecture/cross-cutting/threading.md#cancellation).

---

## 6. The GUI

A menu entry and a file dialog in `gui/views/importing/ImportView.qml`, calling
your new slot. `gui/components/importing/ImportSources.js` holds the source
list.

---

## What you do **not** have to write

| | Because |
|---|---|
| identifying | `ImportSearchWorker` hands each `ProbedFile` to the identity provider, if one is enabled, and marks every row `skipped` if not |
| the adequacy check | The identity provider's — a weak match comes back as no match, and the row as `unmatched` |
| duplicate detection | `_identities()` compares source path and every external id, called for you inside `_start_search()` |
| the state classifier | `_state()` reads the row, not the run |
| the list, counts, selection, removal | `ImportViewModel` |
| transcode, artwork, tagging, the row, the move | `stash.py` |
| artist identification and portraits | `enrich_artist_refs()` |
| fetching the audio | `fetch_and_stash()`, through whichever audio source accepts the row's ids |
| one-at-a-time serialisation | `_pump_stash()` |
| cover prefetch overlap | `CoverPrefetchWorker` |

---

## Tests

| Test | Where |
|---|---|
| The parser, on real-world shapes | a new file under `tests/`, named for the source |
| Rows classifying correctly | `tests/test_import_states.py` |
| Mixing with other sources in one list | `tests/test_import_mixed_list.py` |
| With no plugin at all | `tests/test_import_no_plugins.py` |

`tests/conftest.py`'s `no_cover_network` fixture is autouse and will keep your
tests off the network. Read
[Testing](../architecture/cross-cutting/testing.md#no_cover_network) before
disabling it — the reason is a hard crash, not slowness.

---

## Checklist

- [ ] Not an online source — those are a plugin's `importSources`
- [ ] Decided stash or fetch
- [ ] Parser in `app/importer/`, pure and Qt-free
- [ ] Aliases rather than exact field names
- [ ] Normalisers as separate pure functions
- [ ] A named exception when there is nothing to match on
- [ ] Slot on `ImportViewModel`, in the order `analyzeCsv()` uses
- [ ] `_set_download_mode(True)` if the rows are downloads, and the source hidden without `hasAudioSource`
- [ ] `_start_search()` given the unfiltered list — it filters for you
- [ ] Overlay dict passed only when non-empty
- [ ] Worker with `own_worker()`, if slow
- [ ] Menu entry in the GUI
- [ ] Tests
- [ ] `docs/VIEWMODELS.md` for the new slot
- [ ] `scripts/check-docs` passes
