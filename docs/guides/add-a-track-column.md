# Add a track column

Read this if you want a track list to be able to show something it cannot show
today.

**Prerequisites:** [library-core](../architecture/03-components/library-core.md).

---

## The short version

Append one `Field` to `FIELDS` in `app/library/fields.py`.

That is the whole change for a field that already exists as a column on `tracks`.
Roles, role names, the QML catalog and the cache all follow from it.

---

## The three cases

### A. The column already exists on `tracks`

```python
# app/library/fields.py — append, never insert
Field("copyright", "string", Tier.SCALAR, Track.copyright_text),
```

Done. `SCALAR` fields all arrive in one `SELECT`, so this costs nothing extra to
read.

**Declaration order fixes the role numbers, so only ever append.** Inserting
renumbers every field after it, and any GUI that cached numbers breaks silently.

### B. The column does not exist yet

Add it first — see
[data-access](../architecture/03-components/data-access.md#add-a-column-to-tracks):

1. the attribute on `Track` in `app/models/track.py`;
2. a `Migration` appended to `MIGRATIONS` in `app/database/schema.py`, using
   `add_column()`;
3. then case A.

`create_all()` handles a new **table** on its own. It will **not** add a column to
a table that already exists, so a model change without a migration means the
column appears on fresh vaults and nowhere else.

### C. The value is not a column at all

Pick a tier:

| The value is | Tier |
|---|---|
| supplied by the model itself, per row | `ROW` |
| a column on `tracks` | `SCALAR` |
| a join | a new `Tier` member |

A **new joined tier** is the only case that needs more than a line:

1. a `Tier` member in `app/library/fields.py`;
2. a branch in `TrackRowCache._fetch_tier()`;
3. a `fetch_*` method on `TrackRepository` returning `{track_id: value}`, chunked
   at `_ID_CHUNK` like the others;
4. `TIER_PROBE` picks up the first field of the tier automatically.

A `ROW` field needs nothing but the declaration — but note that only models whose
rows are *not* library tracks answer it. Add it to `row_value()` in whichever
model serves it, and remember `LOCAL_ROW_KEYS` is derived automatically.

---

## Making it sortable

```python
Field("copyright", "string", Tier.SCALAR, Track.copyright_text, sortable=True),
```

`_apply_sort()` in `app/repositories/track_repository.py` handles it
automatically for a `SCALAR` field: string columns are lowered so the sort is
case-insensitive, and `Track.id` is appended as a tiebreak **in the same
direction as the sort**.

That direction matters:

> Some fields are coarser than the rows they order — `stashedDate` is a whole
> day, so everything imported in one sitting shares a value — and there the
> tiebreak *is* the order the user sees.

A field needing a **join** to sort needs its own aliased join, as `artist` has.
Filters never join — each is a subquery of its own — so the sort's join is the
only one in the statement. Rows with no value sort last in both directions
(`sort_unknown_last()` in `app/repositories/track_filters.py`).

---

## Making it filterable

```python
Field("copyright", "string", Tier.SCALAR, Track.copyright_text, filterable=True),
```

plus three things:

1. a `_spec()` row in `_FIELD_LIST` in `app/search/search_query.py` — its key
   (the `field` a GUI sends), its kind (`text`, `number`, `seconds`, `date`,
   `choice`, `flag`…), the operators it takes, and `nullable=True` if a track
   can lack a value. That last one is not optional: it is what adds `known` /
   `unknown`, and what makes the page say how many tracks a comparison could
   not weigh;
2. a branch in `clause_expr()` in `app/repositories/track_filters.py` — for a
   plain column, add it to `_SCALARS` and to the matching branch — and to
   `known_expr()` if it can be missing;
3. its wording in `gui/nocturne/components/search/Filters.js`, which is where
   "is above" and "released after" live.

The operators a GUI offers come from the spec, through `libraryVM.filterFields`
and `operatorsFor()` — not from the `type` string, so a column's display type
and its filter vocabulary cannot drift apart.

A relationship filter is a subquery (`EXISTS` or `IN`), **never a join**: two
clauses on the same relationship then mean "credits both", rather than "credits
an artist who is somehow two people at once".

A filter-only field — one with no scalar for a delegate to read, like
`artistId` or `playlistId` — goes in `_FIELD_LIST` and **not** in `FIELDS`.

---

## The GUI side

Nothing in the backend names, labels, colours or measures a column. A GUI reads
the catalog from `libraryVM.fields` and decides for itself.

In Nocturne specifically: `gui/nocturne/components/TrackColumns.js` holds the
column definitions, and `gui/nocturne/components/TrackColumnLayout.qml` lays them
out. Add an entry there with a label and a width.

Roles are read **by name** through `roleNames()`. A GUI that hardcoded
`Qt.UserRole + 15` would break the day a field is inserted, which is the other
reason `FIELDS` is append-only.

---

## Editing it

If the track editor should be able to change it:

1. `_PARSERS` and `_FIELD_LABELS` in
   `app/viewmodels/track_edit_view_model.py`;
2. a `Property` pair reading and writing the working copy — copy any existing
   field;
3. `_FIELD_TO_TAG` in `app/services/track_service.py`, so the edit mirrors into
   the Opus file's Vorbis comments;
4. `docs/GUI_API.md`.

Skip step 3 only if the value genuinely has no place in an audio file.

---

## Tests

| Add to | For |
|---|---|
| `tests/test_row_cache.py` | a new tier, or a new fetch method |
| `tests/test_track_query.py` | sorting and filtering |
| `tests/test_track_edit.py` | the editor |
| `tests/test_artist_migration.py`'s pattern | a migration: build a database without the column, migrate, assert |

Use the `queries` fixture if you added a tier — the guarantee that a page read
costs one query per tier is only testable by counting.

---

## Checklist

- [ ] `Field` **appended** to `FIELDS` (never inserted)
- [ ] Column added to the model, if new
- [ ] `Migration` appended, if the column is new
- [ ] Tier branch and repository fetch, if a new tier
- [ ] `_FIELD_LIST` spec, `clause_expr()` branch and `Filters.js` wording, if filterable
- [ ] Sort join aliased, if sorting needs one
- [ ] `_FIELD_TO_TAG` and `_PARSERS`, if editable
- [ ] `docs/GUI_API.md`, if the editor changed
- [ ] Tests
- [ ] `scripts/check-docs` passes
