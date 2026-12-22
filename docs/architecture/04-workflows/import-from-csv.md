# Import from a CSV

Read this if you are changing how a spreadsheet of tracks becomes a library.

**Prerequisites:** [import-local-files](import-local-files.md) — this workflow is
a variation on it and assumes it.

---

## 1. Trigger

`gui/views/importing/ImportView.qml`:

```qml
onAccepted: importVM.analyzeCsv(selectedFile)
```

---

## 2. What is different

A CSV import is **just another source of `ProbedFile` candidates** — the same
objects the local-file importer produces — with two differences that change
everything downstream:

| | Local file | CSV row |
|---|---|---|
| Metadata comes from | audio tags | spreadsheet columns |
| Local audio | yes | **no** — `path is None` |
| How it is saved | **stashed** — transcode the file already here | **fetched** — by a plugin's audio source |

That second difference is what `is_download` marks on each row, and it is the
only distinction the saving code draws. It is also why **a CSV is only offered
while an audio source is enabled** (`pluginsVM.hasAudioSource`): with none,
every row would arrive `unavailable`.

```mermaid
flowchart LR
  csv(["a .csv"]) --> parse["parse_csv()<br/><i>column aliases + the plugins' id columns</i>"]
  parse --> probed["ProbedFile<br/><i>path = None</i>"]
  probed --> ident["identify, if a plugin can<br/><i>identical to a local file</i>"]
  ident --> row["a row with is_download = true"]
  row --> fw["FetchAudioWorker<br/><i>a plugin's audio, with CSV metadata applied</i>"]
  fw --> stash["finalize_and_stash()"]
```

Everything from `identify` onwards is the flow documented in
[import-local-files](import-local-files.md), except that `_pump_stash()` starts a
`FetchAudioWorker` rather than an `ImportStashWorker`.

---

## 3. Column resolution

`CSV_COLUMN_ALIASES` in `app/importer/csv_import.py` maps each canonical field to
an ordered list of accepted column names. **For each field the first alias that
exists in the header wins.**

Matching is case-insensitive and treats spaces and underscores as equivalent.

> To accept a new column name for an existing field, just add it to that field's
> alias list.

**Id columns are not in that list — they are the plugins'.** Each declared kind
with `csvColumns` adds one field, named for the kind, so a spreadsheet of one
service's ids is read by the plugin that understands them and by nothing else.
The view model hands `parse_csv()` the enabled declarations; with none, a CSV has
only its generic columns.

**A CSV must expose at least one of *title*, *artists* or a declared id
column** — otherwise there is nothing to identify a row by, and
`CsvColumnsMissingError` is raised and surfaced to the user as a popup naming
the columns that would do.

### Value normalisation

Several columns arrive in shapes a spreadsheet export chose rather than shapes
the database wants, so `csv_import.py` carries small parsers:

| Function | Accepts |
|---|---|
| a kind's own `parse` rules | a bare id or a link, as the plugin that declares the kind defines |
| `extract_spotify_id()` | a bare 22-character id, or a `track/…` or `track:…` URL |
| `parse_bpm()` | a number, possibly with decimals |
| `normalize_date()` | several date spellings → a `YYYYMMDD` integer |
| `normalize_key()` | a musical key string |

---

## 4. The metadata overlay

`csv_overlay_result()` builds the override dict handed to `fetch_and_stash()`.
The precedence there is:

1. what the audio source said it fetched, as the base;
2. **the CSV's value, wherever it is non-empty**;
3. `artist_refs` enrichment, after both.

So a CSV that carries a BPM and a musical key keeps them, and one that carries
only a title falls back to the source for everything else.

The empty-list trap applies here too: pass the override **only when non-empty**,
because `fetch_and_stash()` counts any non-empty value as a win and an empty
*list* passes that test.

---

## 5. Where state lands

Identical to [search-and-download](search-and-download.md#4-where-state-lands) —
the row, its ids, the artwork, the audio at `mix/<shard>/<ID>.opus`, and
`track.added`. The only difference is which fields came from where.

---

## 6. Failure modes

| What happens | What the user sees |
|---|---|
| No plugin can fetch audio | The CSV entry is not in the Import menu |
| No usable column | `CsvColumnsMissingError` → a popup naming what a CSV needs |
| The file parses to no usable rows | *"The CSV file contained no usable rows."* |
| A row matches nothing | The row lands as `unavailable` — it had only metadata to go on, and now has nothing |
| The plugin is turned off before Import all | Its rows reclassify as `unavailable`; pressing refuses with `download_blocked` and the reason |
| A row is already in the library | Never listed, and counted in `lastInDatabaseCount` |
| A row is already in the list | Skipped, and counted in `duplicatesSkipped` |

Everything else — cancellation, per-row failure, quitting mid-run — behaves
exactly as in [import-local-files](import-local-files.md#6-failure-modes).

---

## 7. Where to change what

| I want to… | Do this |
|---|---|
| Accept another column name | Add it to that field's list in `CSV_COLUMN_ALIASES`. **Nothing else** |
| Accept another id column | The plugin's `csvColumns` for that kind. Nothing in `app/` |
| Accept a new field entirely | An entry in `CSV_COLUMN_ALIASES`, a line in `_row_to_probed()`, and a key in `csv_overlay_result()` matching the canonical `track_info` name |
| Accept another date format | The relevant parser in `app/importer/csv_import.py`. They are pure functions, so the test is the specification |
| Change what the CSV overrides | `csv_overlay_result()`, and the precedence in `fetch_and_stash()` |
| Import a different tabular format | Produce `ProbedFile` objects the same way `parse_csv()` does. See [Add an import source](../../guides/add-an-import-source.md) |

---

## 8. Tests

| File | What it pins |
|---|---|
| `tests/test_import_mixed_list.py` | Download rows and stash rows in one list |
| `tests/test_import_states.py` | `download` versus `unavailable` for a row with no id |
| `tests/test_import_unmatched.py` | Rows nothing matched |
| `tests/test_csv_import.py` | The generic columns, the id columns arriving from the declarations, and the missing-columns message |
| `tests/test_download_cap.py` | Downloads running one at a time through the import queue |
| `tests/test_import_button.py` | CSV offered only with an audio source |
