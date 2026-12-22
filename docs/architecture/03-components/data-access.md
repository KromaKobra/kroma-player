# Data access — `app/database/`, `app/models/`, `app/repositories/`

Read this if you are changing the schema, adding a query, or wondering who is
allowed to touch the session.

**Prerequisites:** [Components](README.md) ·
[Persistence](../cross-cutting/persistence.md).

---

## Responsibility

Own `tracks.db`: its schema, its evolution, and every statement issued against
it. Nothing above this layer writes SQL, and nothing below it knows what a view
model is.

---

## What it owns

| Module | Owns |
|---|---|
| `app/models/track.py` | `Track`, `Artist`, `Genre`, `VersionType`, `TrackLyrics`, and the three association tables. **The source of truth for the schema** |
| `app/models/playlist.py` | `Playlist`, `PlaylistTrack` — attached to the same declarative `Base` |
| `app/models/track_feedback.py` | `TrackFeedback` — a favorite, or a song to suggest less. Same `Base` |
| `app/database/connection.py` | `DatabaseManager` — the engine, the pragmas, the session factory |
| `app/database/schema.py` | `create_schema()`, `migrate()`, and the `MIGRATIONS` tuple |
| `app/repositories/base_repository.py` | Generic CRUD, `BaseRepository[T]` |
| `app/repositories/track_repository.py` | Windowed reads, the filter/sort compiler, artist-order writes |
| `app/repositories/artist_repository.py` | Name resolution, search, reassignment, orphan sweeps |
| `app/repositories/genre_repository.py` | `get_or_create()` |
| `app/repositories/playlist_repository.py` | Ordered membership and position bookkeeping |
| `app/repositories/lyrics_repository.py` | One lyric document per track, and which tracks have none |

---

## The entity graph

```mermaid
erDiagram
    tracks ||--o{ track_artists : "credits"
    artists ||--o{ track_artists : "credited on"
    tracks ||--o{ track_genres : ""
    genres ||--o{ track_genres : ""
    tracks ||--o{ track_versions : ""
    version_types ||--o{ track_versions : ""
    playlists ||--o{ playlist_tracks : "contains"
    tracks ||--o{ playlist_tracks : "appears in"
    tracks ||--o| track_feedback : "opinion of"

    tracks {
        int id PK "names the file: mix/shard/ID.opus"
        string title "not null"
        string album
        int release_date "YYYYMMDD"
        int duration_seconds "not null"
        string musical_key
        int bpm
        string copyright_text
        string youtube_id
        string spotify_id
        string isrc
        string cover_hash "into covers.db"
        int created_at "YYYYMMDD"
    }
    artists {
        int id PK
        string name "UNIQUE, not null"
        string youtube_id "YT Music channel/browse id"
        string image_hash "into covers.db"
    }
    genres {
        int id PK
        string name "UNIQUE, not null"
    }
    version_types {
        int id PK
        string name "UNIQUE, not null"
    }
    track_artists {
        int track_id PK
        int artist_id PK
        int position "credit order for THIS track, 0 first"
    }
    playlists {
        int id PK
        string name "not null"
        string description
        string cover_hash
        int created_at
        int updated_at
    }
    playlist_tracks {
        int id PK
        int playlist_id FK "ON DELETE CASCADE"
        int track_id FK "ON DELETE CASCADE"
        int position "explicit ordering"
    }
```

Three things about that graph are worth stating explicitly.

**A track's `id` names its file.** `mix/0001-0100/002A.opus`. There is no path
column; `track_path()` in `app/utils/library_paths.py` derives it. The
instrumental mirrors the tree exactly under `bt/`, same shard math, same id, so
it is found by id alone with no extra bookkeeping. The ceiling is `0xFFFF` —
65 536 tracks — baked into `_coerce_local_id()`.

**`track_artists.position` is a per-track fact, not a fact about the artist.**
The same two names lead on one track and support on another, and a track's credit
order is the one thing about it a global ordering can never express. Before that
column the read paths fell back on `artists.id` — the order the artist joined the
*library* — which put whoever was imported first at the front of every track they
appear on.

**`playlist_tracks` is a first-class table, not a bare association table**,
because it carries an explicit `position` and lets a track sit at a known spot
without gap-shuffling tricks. A playlist holds a track once: `add_track()`
refuses a second copy. New tracks go to `max(position)+1`, removals
leave gaps, and `set_order()` renumbers the block densely.

---

## The one column SQLAlchemy cannot write

`Track.artists` is a `secondary` relationship, ordered by
`track_artists.position`:

```python
artists = relationship(
    'Artist',
    secondary=track_artists_association,
    back_populates='tracks',
    order_by=track_artists_association.c.position,
)
```

That `order_by` **reads** the column. Nothing can make the relationship **write**
it: assigning the collection writes `(track_id, artist_id)` pairs and nothing
else. So every path that arranges artists flushes the collection and then calls
`write_artist_positions()` explicitly.

```mermaid
sequenceDiagram
    participant Svc as TrackService
    participant Sess as Session
    participant Repo as TrackRepository

    Svc->>Sess: track.artists.extend(credited)
    Note over Svc: `credited` is still a plain Python list —<br/>the only place the intended order exists
    Svc->>Sess: flush()
    Note over Sess: association rows now exist,<br/>all with position = 0
    Svc->>Repo: write_artist_order(track.id, [a.id for a in track.artists])
    Repo->>Sess: one executemany UPDATE
    Svc->>Sess: commit()
```

The ordering of those three steps is the whole trick, and
`TrackService._write_artist_order()` states why:

> The collection is a plain Python list until it is loaded back, so right after
> an assignment it still holds the order the caller meant — and this is the only
> moment that order exists anywhere. Read it here, before the session has any
> reason to refresh from the database and re-sort by the column that has not been
> written yet.

`write_artist_positions()` is a **module-level function** rather than a method
because two repositories arrange credits: `TrackRepository` when a track's
artists are set, `ArtistRepository` when a split re-credits a whole catalogue at
once. One `executemany` for the lot, which is what keeps a split from being a
round trip per track. A pair not actually in the table is simply not matched, so
a stale list narrows what gets renumbered rather than corrupting it.

**Every new path that assigns artists must call it.** There are currently three:
`create_track_with_relationships()`, `update_track_metadata()` (both the
`artists` and the `artist_ids` branches), and `ArtistRepository.reassign_tracks()`.

---

## Schema evolution

Two mechanisms, because they answer different questions.

**`Base.metadata.create_all()`** creates any table that does not exist yet. That
is the whole story for a new vault, and it is why adding a *table* has never
needed anything else.

**`MIGRATIONS`** evolves tables that already exist. `create_all` will not touch
one — it checks for the table, finds it, and moves on — so **a column added to a
model simply never appears in anybody's existing library.** Every schema change
that is not a brand-new table goes in `MIGRATIONS`.

| Version | What it did |
|---|---|
| 1 | `artists.youtube_id`, `artists.image_hash`, and the two lookup indexes |
| 2 | `track_artists.position`, backfilled from physical row order |
| 3 | `tracks.gain_db`, defaulted to zero — "play it as it was recorded" |
| 4 | `albums` and `track_albums` filled from the old `tracks.album` string, and that column dropped |
| 5 | `albums.is_complete`, defaulted to false — nothing to backfill, the answer lives on YouTube Music |
| 6 | `tracks.instrumental_youtube_id`, nullable — nothing to backfill, no existing instrumental came from a video |

**Why `PRAGMA user_version` rather than a migrations table.** It is a single
integer in the database header, costs nothing to read, and needs no table of its
own to bootstrap. SQLite has carried it for exactly this purpose since forever.

**Why each step is also individually idempotent.** A freshly created database
gets its columns from `create_all`, so the `ALTER` that would add them must be a
no-op there regardless of what `user_version` says. Correctness must not depend
on the stamp being right — the stamp is an optimisation that lets an up-to-date
database skip the inspection, not the thing that makes the migration safe.
`add_column()` inspects `PRAGMA table_info` first, because SQLite's `ADD COLUMN`
raises "duplicate column name" rather than being a no-op.

**Each step runs in its own transaction with its own stamp**, so an interrupted
run leaves the database on the last version that fully landed rather than
half-way through one. A connection of its own per step, too: SQLAlchemy 2.0
autobegins on the first execute, so a connection that has already answered "what
version is this?" is inside a transaction and cannot start another.

**`ADD COLUMN` cannot express `UNIQUE` or a non-constant default.** That is why
`artists.name` is declared unique in the model but *enforced in `ArtistService`*
— an existing library could never have acquired the constraint.

Version 2 is the one worth reading as a pattern, because the data it needed had
never been stored and was never quite lost either:

> every path that credits a track inserts its artists in the order the source
> gave them, so physical row order in `track_artists` *is* the credit order.
> Reading it back with `rowid` recovers what the reads were throwing away.

It is guarded on `add_column()` returning `True`, so the backfill runs once and
only on a database that did not have the column — a second run must not renumber
an order the user has since arranged by hand.

**Never renumber or edit a released migration.** A library in the wild has
already recorded it.

---

## Connection configuration

`_configure_sqlite()` sets two pragmas on every connection:

| Pragma | Why |
|---|---|
| `foreign_keys=ON` | The playlist tables rely on `ON DELETE CASCADE` — deleting a playlist removes its entries, deleting a track removes it from every playlist. SQLite does not enforce foreign keys unless asked |
| `journal_mode=WAL` | Lets readers run while a write is in progress. Track lists read pages as the user scrolls; without WAL a download committing mid-scroll would block them |

WAL is a property of the database file, so setting it per connection only has to
take once — but doing it every time is harmless and self-healing.

It also has a consequence for backup: copying a WAL database as a file produces a
snapshot missing every recent write, or a torn one. See
`app/backup/sqlite_copy.py`.

---

## The single shared session

`create_service_registry()` creates **one** `Session` and hands it to all four
repositories. Everything above them shares it, including the UI thread.

```mermaid
flowchart TB
  ui["Main thread<br/><i>view models, list models</i>"]
  session[("one Session")]
  repos["four repositories"]
  worker["Worker threads"]
  snapshot["frozen snapshots<br/><i>ExportItem, BackupPlan</i>"]
  own[("own connection<br/><i>sqlite3.backup()</i>")]

  ui --> repos --> session
  worker -.must not touch.-> session
  ui -->|"snapshot before handing off"| snapshot --> worker
  worker --> own
```

**The rule: a worker thread must not touch the shared session.** Two patterns
satisfy it and both are in use — snapshot on the UI thread and hand the snapshot
over (`ExportViewModel`, `BackupViewModel`), or serialise the writers (the import
and download workers do use the shared `TrackService`, and their view models run
them one at a time).

`BackupViewModel` is the clearest statement of the rule, because it is the one
that could most plausibly have borrowed the session and deliberately does not:

> it works off the filesystem and takes its own consistent snapshot of the
> databases, so it neither needs nor may borrow the shared session.

`expire_on_commit=False` on the session factory, so an ORM object stays usable
after a commit — which matters because `track.updated` carries the `Track`
object itself.

`session_scope()` exists on `DatabaseManager` for transactional multi-step work
and is currently unused by the application: the services commit explicitly. It is
the right tool if you add an operation that must be all-or-nothing.

---

## The repositories

### `BaseRepository[T]`

`get_by_id`, `get_all`, `create`, `update`, `delete`, `count`. Generic over any
model. Business logic goes in services, not here.

### `TrackRepository`

The one with real design in it. Three groups of methods:

**Id queries** — `query_ids()`, `count_ids()`. One column, no joins beyond what
the sort needs, and no row data. This is what lets a list of 10 000 tracks be
structurally complete before a single field has been read.

**Page fetches** — `fetch_scalar_rows()`, `fetch_artists()`, `fetch_genres()`,
`fetch_durations()`. One per cache tier, each taking a list of ids. Ids are
chunked at `_ID_CHUNK` (500) because SQLite has a limit on `IN (...)`
parameters — which is why the test fixture seeds 1 200 tracks, so an ordinary
full-library fetch exercises the chunking. `fetch_likeness()` is chunked the same
way but fills no cache: it reads what a shuffle goes by to tell that two tracks
are alike.

**Writes** — `create_entry()`, `write_artist_order()`.

**The search corpus** — `search_corpus()` reads the text a library search
compares against: every track's title, release date, artists in credit order,
albums with the primary first, and genres. It exists because matching cannot
happen in SQL — SQLite folds ASCII and nothing else — so the text is read once
and folded in Python by the [search index](search.md#the-index). Four selects
whatever the library's size, rather than a join returning a row per credit per
album per genre; with ids, the same four restricted and chunked, which is what
patching the index after an edit costs. `value_counts()` answers a filter
picker: the keys and genres actually in the library, commonest first.

#### The filter and sort compiler

`query_ids()` ANDs one `WHERE` term per `Clause`, each built by `clause_expr()`
in `app/repositories/track_filters.py`. The vocabulary — which fields, which
operators, what a value may look like — is [search](search.md#filters-one-vocabulary-hard-constraints);
this is only what a clause *means* in SQL, and three rules shape every branch:

| Rule | Why |
|---|---|
| **No joins.** A clause about a relationship — artists, albums, genres, playlists — is an `EXISTS` or an `IN (subquery)` | A join multiplies a row out once per credit and has to be collapsed again, and two joined clauses on one table quietly narrow each other. As subqueries, two `artistId` clauses mean "credits both" |
| **Unknown never matches a comparison.** `known_expr()` is what "has a value" means per field — for tempo and dates, not NULL and not 0 | `bpm < 100` must not let in a track whose tempo was never measured. `unknown_expr()` is how a caller counts what was left out |
| **A date matches only when it is certain to.** `_span()` turns a stored `yyyymmdd` with zeros into its first and last possible day | `20240000` is some day in 2024: in "after 2023", not in "after 15 June 2024". `imprecise_expr()` counts the second kind |

Text patterns go through `_like()`, which escapes `%` and `_` so they mean
themselves. `artistId`, `albumId` and `playlistId` are filter-only and absent
from the field catalog: a track credits a *set* of artists, so there is no
scalar for a delegate to read. They exist so a GUI can ask for one artist's
catalogue with an ordinary `TrackQuery` — which is exactly what
`gui/views/library/ArtistView.qml` does.

`_apply_sort()` lowers string columns so sorting is case-insensitive, puts rows
with no value **last in both directions** (`sort_unknown_last()`), and appends
`Track.id` as a tiebreak **in the same direction as the sort**:

> Some fields are coarser than the rows they order — `stashedDate` is a whole
> day, so everything imported in one sitting shares a value — and there the
> tiebreak *is* the order the user sees. Newest first followed by that day walked
> forwards reads as a broken sort, not as a tiebreak.

Sorting by `artist` uses `min(lower(name))` with a `GROUP BY` over its own
alias, `sort_artists`, so a track with several artists sorts under its
alphabetically first one rather than appearing once per credit.

### `ArtistRepository`

Name resolution (`get_or_create()`, `get_by_name_insensitive()`), the artist
list with its sort fields (`trackCount`, `name`, `dateAdded`), `search()` for
the editors' typeahead — ranked by `rank_names()` over folded names, the same
rule as the Search page, so `avo` finds *AVØ* in both — `name_rows()` for the
search index, and the repair operations: `reassign_tracks()`, `orphan_ids()`,
`delete_orphans()`. Looking an artist up *by an external id* is not here: that
goes through `lookup()` in `app/plugins/external_ids.py`, the one module that
knows which column an id lives in.

`identifiable_tracks()` answers "which of this artist's tracks carry an id of
their own", which is what makes identifying an artist through a plugin possible
without anyone typing one.

### `AlbumRepository`

Mirrors `ArtistRepository` deliberately — the same name resolution, the same
three sort fields, the same repair operations — and differs in one thing, which
is ordering. An artist's tracks have no order of their own, so
`ArtistRepository.track_ids()` sorts by id and leaves it there; an album's
running order is a fact about the album, stored in `track_albums.position`, and
every read here honours it.

Two reads answer questions the schema does not store, and both are derivations
rather than columns on purpose. `lead_artist_id()` is the artist an album is
credited to — the first-credited artist of its first track — and its docstring
says why an album must never grow a column for it: a third copy of a fact the
tracks already carry, stale the moment one is re-credited.
`artist_credit_rows()` is the general form, one row per (track, artist) pair in
the order the record makes them, which
[`AlbumService.contributing_artists()`](../04-workflows/artist-identity.md#who-reads-it-and-the-one-place-it-is-read-across-tracks)
counts into "who is on this album". Neither aggregates here, for the reason
`cover_rows()` leaves its grouping to the service: a repository answers what is
stored, and the shape a panel wants is not that.

### `PlaylistRepository`

Owns position bookkeeping so callers never think about it. `get_summaries()`
derives track count, total duration and leading cover hashes in three batched
queries. The service resolves generated artwork from those hashes; the repository
does no image work. Single-playlist artwork reads fetch at most four ordered hashes.

---

## Threading

The session is single-threaded (see above). `CoverStore` is the counter-example
and lives in a different package for that reason: it is written from workers and
read from Qt's image threads, so it gives each thread its own SQLite connection
via `threading.local`.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| The models are the source of truth for the schema | `create_schema()` calling `create_all` | A column added by raw SQL vanishes on a fresh vault |
| Every non-table schema change has a migration | Convention | The column exists on new vaults and nowhere else |
| Released migrations are never edited or renumbered | Convention | Libraries in the wild have recorded the old version |
| Every step is idempotent independently of the stamp | `add_column()` inspecting first | A fresh database re-runs an `ALTER` that already happened |
| Only the main thread touches the shared session | Convention, and the snapshot pattern | `database is locked`, or worse, silent corruption |
| Every artist assignment is followed by an order write | Convention | Credit order silently reverts to `artists.id` order |
| `artists.name` is unique | `ArtistService`, **not** the database on existing libraries | Duplicate artists, split catalogues |
| `foreign_keys=ON` | `_configure_sqlite()` | Playlist entries survive their playlist |

---

## Where to change what

### Add a column to `tracks`

1. Add it to the `Track` model in `app/models/track.py`.
2. Append a `Migration` to `MIGRATIONS` in `app/database/schema.py` with the next
   version number, using `add_column()`.
3. If a list should show it, append a `Field` to `FIELDS` in
   `app/library/fields.py` — see [library-core](library-core.md).
4. If the editor should write it, add it to `_FIELD_TO_TAG` in
   `app/services/track_service.py` so the edit mirrors into the Opus file, and to
   `_PARSERS` in `app/viewmodels/track_edit_view_model.py`.
5. Add a test to `tests/test_artist_migration.py`'s pattern: build a database
   without the column, migrate, assert.

### Add a table

Define the model on the same `Base` and import it somewhere `create_schema()` can
see — `app/database/schema.py` imports `app.models.playlist` purely for that side
effect. **No migration needed**; `create_all` handles it.

### Add a query

Put it on the repository for the entity it is about. If it returns rows for a
list, return **ids** and let the row cache fill the fields; if it returns rows
for ranking or display, say in the docstring why it is not returning ids.

### Add a filterable field

A spec in `_FIELD_LIST` in `app/search/search_query.py`, a branch in
`clause_expr()` (and `known_expr()` if the field can be missing), and
`filterable=True` on the `Field` if it is also a column. A relationship is a
subquery, never a join — see the table above.

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_artist_migration.py` | Migration against a database that predates the column, including the backfill |
| `tests/test_artist_order.py` | Per-track credit order, written and read back |
| `tests/test_album_contributors.py` | `artist_credit_rows()` in running-then-credit order, and what the service counts out of it |
| `tests/test_track_query.py` | The filter and sort compiler through its public surface |
| `tests/test_search_filters.py` | What each clause selects, the date spans, and the unknown counts, against plain SQL |
| `tests/test_row_cache.py` | The page fetches and the chunking |
| `tests/test_playlist_ordering.py` | Position bookkeeping and the reorder round-trip |
| `tests/test_artists.py` | Reassignment and the orphan sweep |
| `tests/test_search_index.py` | `search_corpus()`, and what patching the index after an edit costs |
