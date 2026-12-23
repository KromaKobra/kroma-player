# Artist identity

Read this if you are changing how an artist gets an id, a portrait, a name, or
a credit position.

**Prerequisites:** [services](../03-components/services.md) ·
[plugins](../03-components/plugins.md).

Sections 1 and 2 need a plugin: an artist's id and portrait come from whatever
catalogue the enabled plugins speak to. With none, artists arrive as names,
identify is not offered, and splitting and credit order — sections 3 and 4 —
work exactly the same.

This is the newest subsystem in the application. Four related things happen here,
and they are best read in order.

---

## The problem

An artist used to be a name on a track and nothing else. Three consequences:

- **no picture** — every artist page was a blank circle;
- **no identity** — "Skrillex" in your library and "Skrillex" on the internet
  were unrelated strings;
- **bad names** — a track imported as `person1/person2` left one artist called
  exactly that, and every later import matching that string joined it.

And a fourth, subtler one: **credit order was never stored**, so the read paths
fell back on `artists.id` — the order the artist joined the *library* — which put
whoever was imported first at the front of every track they appear on.

---

## 1. Enrichment — artists arrive with faces

**Trigger:** any download or identified import. Nothing the user does.

`enrich_artist_refs()` in `app/importer/artist_enrichment.py` runs on the import
or fetch worker, **before** the database transaction opens.

```mermaid
sequenceDiagram
    participant W as import / fetch worker
    participant DB as tracks.db (read only)
    participant P as a plugin's artwork provider
    participant CS as CoverService
    participant TS as TrackService

    W->>DB: does the library already have a picture for this artist?
    alt yes
        Note over W: reuse the hash. Free.
    else no, but the ref carries an id
        W->>P: artwork for that artist
        P-->>W: a file, or URLs best first
        W->>CS: ingest_source(bytes) → image_hash
    end
    W->>TS: create_track_with_relationships(track_info with enriched refs)
    TS->>DB: one write — artist row, its id and portrait together
```

**Why here and not inside `TrackService._resolve_artists()`**, which is the
tidier seam because it already holds the `Artist` row:

> it runs *mid-transaction*, with the new `Track` already added to the session and
> autoflush live. A network call from there would hold an open SQLite transaction
> across a fifteen-second socket timeout and an AVIF encode, on the one `Session`
> the whole application shares — including the UI thread, which would be reading
> through it the entire time. **Doing the network first and the write afterwards
> costs one extra query per track and cannot freeze anything.**

**What it costs:** one `SELECT` per track, plus one portrait fetch per artist the
library has never seen a picture for. Every track after the first by a given
artist is free, and **the memo is the database row itself**, so it survives a
restart and there is no cache to go stale.

**What it never does:** fail a track. Every error is swallowed and the refs come
back exactly as they arrived.

### Where the ids come from

A plugin's rows carry `artist_refs` — `[{"name", "external_ids"}]` — alongside
the flat `artist` string: a catalogue that knows which entry each credited
artist is should not have that flattened to a comma-joined string, after which
the only way to get it back is for someone to paste an id by hand.

`_resolve_artists()` prefers `refs` over the string because it **has not been
through a string**: no separator to guess at, so a group whose name contains a
comma survives.

Both the id and the portrait hash are written under a **fill-a-gap,
never-overwrite** rule — the id map's, `write()` with `fill_only` in
`app/plugins/external_ids.py`. An id already on a row was set by hand or
confirmed once; a passing search result is not grounds to overrule it. And an id
another artist already holds is skipped, which is how two similarly-named rows
avoid claiming the same entry.

---

## 2. Identification — working out an artist's id from their tracks

**Trigger:** `gui/views/editing/ArtistEditView.qml` →
`artistEditVM.identifyFromTracks()`, offered while `artistEditVM.canIdentify` — an
enabled identity provider for artists, and an artist with no id yet.

For artists that arrived before enrichment existed, or with no refs.

```mermaid
sequenceDiagram
    participant QML
    participant VM as ArtistEditViewModel (main)
    participant AS as ArtistService
    participant W as IdentifyWorker (thread)
    participant P as the plugin's identity provider

    QML->>VM: identifyFromTracks()
    VM->>AS: identify_sources(artist_id, limit=3)
    AS-->>VM: rows — title, artist, duration, external_ids — read on the UI thread
    VM->>W: start with the name and those rows
    W->>P: identify {entity: "artist", name, tracks}
    P-->>W: an id, or nothing
    W->>P: the portrait (metadata, then the artwork chain)
    W-->>VM: identified(ids, canonical_name, image_hash)
    VM->>AS: update(ids=…, image_hash=…)  on the UI thread
```

**The library already holds the answer:**

> A track credited to this artist carries an id of its own, and the catalogue
> behind it can say who is credited on that recording; the one whose name
> matches is theirs. Nobody has to recognise an id, and none of a name search's
> ambiguity survives — "which Skrillex" is not a question a recording the
> artist is actually on can leave open.

How the plugin matches is the plugin's, and its own tests pin it. What the core
holds it to:

- **An empty answer is a fine answer.** The worker reports "does not credit any
  of this artist's tracks to this name" rather than guessing. An id written
  wrongly is wrong permanently.
- **An answer of a kind the core cannot keep is dropped**, and so is one another
  artist already holds — `update()` refuses it before writing anything.

**The worker writes nothing.** It resolves the id, fetches the portrait and
encodes it, and hands both back for the UI thread to write:

> The application shares one SQLAlchemy `Session`, so a worker that wrote to the
> library would be racing every other reader in the process. `CoverService` is
> the one exception it is safe to call from here, because `CoverStore` opens a
> connection per thread.

It needs no audio source and no agreement to terms: reading who an artist is,
is not obtaining a recording.

`identify_sources()` returns empty when none of the artist's tracks carries an
id — the honest answer, which the view model turns into a refusal rather than a
silently useless lookup.

---

## 3. Splitting — repairing a badly-credited artist

**Trigger:** `gui/views/editing/ArtistEditView.qml` →
`artistEditVM.splitInto(names)`, offered when `looks_malformed()` matches a
separator.

`proposedSplit()` runs `propose_split()` over the name — splitting on `/`, `;`,
`|`, `feat`, `ft`, `vs`, `with`, `&`, `x` and `,` — and the **user confirms or
edits** the result before anything happens.

Then `ArtistService.split()`:

1. clean and de-duplicate the names, case-insensitively;
2. `get_or_create()` each — **names that already exist are reused**;
3. `reassign_tracks()` — one statement, not a round trip per track;
4. `sweep_orphans()`;
5. emit `artist.deleted` **only if the source row actually went**, then
   `artist.updated` per target.

Reuse is what quietly gives this the **merge** case as well:

> splitting `person1/person2` in a library that already knows `person1` folds into
> that artist and their catalogue comes out whole. It is also why renaming into an
> existing name is refused: split is the operation that is allowed to combine
> artists, because it is the one where the user named the targets.

Two subtleties:

- **The source is passed through when the user named it**, meaning "keep this one
  as well". Removing it because it happens to be the row being split would delete
  an artist they asked to keep.
- **The deletion is only announced if it happened**, because telling the open
  editor its artist had gone would close a page looking at a live row.

`reassign_tracks()` also rewrites `track_artists.position` for every affected
track, so a re-credited catalogue comes out in a sensible order rather than
inheriting the compound row's slot.

---

## 4. Credit order

`track_artists.position` is **a per-track fact, not a fact about the artist**:

> The same two names lead on one track and support on another, and a track's
> credit order is the one thing about it a global ordering can never express.

`Track.artists` is ordered by it, which is what makes `Track.artist` — and with
it the player bar, the details panel, MPRIS, the export filename and the file's
`ARTIST` tag — read the track's own order.

**SQLAlchemy can read that column and can never write it**, because
`Track.artists` is a `secondary` relationship. So every path that assigns artists
flushes and then calls `write_artist_positions()`. There are three:
`create_track_with_relationships()`, `update_track_metadata()` (both artist
branches), and `reassign_tracks()`. See
[data-access](../03-components/data-access.md#the-one-column-sqlalchemy-cannot-write).

### Who reads it, and the one place it is read across tracks

Everything named above reads `position` **within one track** — the credit line
under a title, a filename, a tag. There is one reader that crosses tracks, and it
is worth knowing about because it is the only place the column's order becomes
visible as a statement about something other than a recording.

`AlbumService.contributing_artists()` answers "who is on this album", which no
column records: `AlbumRepository.lead_artist_id()` sets out at length why an
album must never grow an artist of its own. So it is derived, every time, by
counting credits across the album's tracks —
`AlbumRepository.artist_credit_rows()` returns one row per (track, artist) pair
ordered by `track_albums.position` and then `track_artists.position`, and the
service counts them.

The count does the ordering. **The tie-break is the absence of one**: the rows
arrive in the order the record introduces people, a dict preserves insertion
order, and `list.sort` is stable — so sorting on the count alone leaves equal
counts standing in first-seen order. Adding a secondary key would not refine that
ordering, it would overwrite it, and the result would look fine. A split EP whose
two leads have a track each would start reading alphabetically instead of in the
order the record plays.

The one thing it decides rather than counts is `is_main`: an artist on strictly
more than half the record. It needs a second repository call,
`AlbumRepository.track_count()`, because the credit rows cannot see a track with
nobody on it — and that track still counts against everybody else's majority.
Strictly more than half also buys an ordering: a majority count beats every
other count, so ordering by the count alone already puts all the main artists
first. Nocturne's chips lean on that, and it is the reason a large face is never
drawn behind a small one.

It counts **every** track on the album, including one the album is not primary
for. That is the opposite of the rule the artwork code follows — see
[artwork](../03-components/artwork.md) — and deliberately: a cover is a claim
about a *file* that only the file's own album may make, while a credit is a fact
about the recording wherever it is filed. The track count the GUI draws beside
these names counts the visiting track too, and two numbers on one line
disagreeing would be worse than either rule alone.

Nocturne draws the result as chips in the album hero — the main artists half
again as large, which is what an overlapping strip has instead of an order you
can read — and re-reads on
`AlbumTracksViewModel.album_changed` — which is why `_persist_order()` emits that
signal after the write rather than leaning on Qt's `rowsMoved`. `rowsMoved` goes
out once per row *during* a drag, while `track_albums.position` still holds the
order the drag started from; anything asking a question about the album rather
than about a row must not be woken then.

### The migration that recovered it

The column was added by migration 2, and the data it needed had never been stored
— and was never quite lost either:

> every path that credits a track inserts its artists in the order the source
> gave them, so physical row order in `track_artists` *is* the credit order.
> Reading it back with `rowid` recovers what the reads were throwing away.

`artist_id` would have been the obvious thing to number by and is exactly wrong:
that is the order the artist joined the library, which is the ordering the
migration exists to stop using.

Guarded on `add_column()` returning `True`, so the backfill runs once and only on
a database that did not have the column — a second run must not renumber an order
the user has since arranged by hand.

---

## 5. Where state lands

| Where | What |
|---|---|
| the artist's external id | through the id map (today, the `artists.youtube_id` column), filled never overwritten |
| `artists.image_hash` | into `covers.db`, same rule |
| `artists.name` | canonicalised on identification, if it changed |
| `track_artists.position` | per-track credit order, written after every assignment |
| `covers.db` | the portrait — **shared with album art**, so an artist whose picture is one of their covers shares that row |
| event bus | `artist.updated`, `artist.deleted` (splits only) |

A portrait has **no copy embedded in a file on disk** — an artist is not a
recording. The artist's id is what it can be rebuilt from, through a plugin,
which is why deleting `covers.db` costs a network round trip for portraits, and
genuinely loses one set for an artist with no id.

---

## 6. Failure modes

| What happens | What the user sees |
|---|---|
| No plugin can identify artists | Identify is not offered |
| None of their tracks carries an id | Identify is refused, with the reason |
| The plugin credits none of them to this name | *… does not credit any of this artist's tracks to “name”* |
| The id is already another artist's | The id is not written — that is the fill-a-gap rule |
| A rename collides | Refused by name; staged text stays for correction |
| A split names only the source | *"That is the same artist — nothing to split"* |
| A portrait fetch fails during enrichment | The artist arrives identified but faceless. **Never fails the track** |
| A portrait fetch fails during identify | The id is still written; the portrait can be re-fetched |
| The open artist is deleted by a split | `artist.deleted` clears the editor |

---

## 7. Where to change what

| I want to… | Do this |
|---|---|
| Change how an artist is matched to an id | That is the plugin's. Keep its match whole-name — a looser one attaches a collaborator's id and nothing downstream catches it |
| Change which tracks are offered for identification | `identify_sources()` in `app/services/artist_service.py`, and `identifiable_tracks()` beneath it |
| Change what the core does with an answer | `IdentifyWorker` in `app/importer/import_workers.py`, and `_on_identified()` on the editor |
| Change the split separators | `_SPLIT_PATTERN` and `_SUSPECT_PATTERN` in `app/services/artist_service.py`. The user confirms the result, so a generous pattern is safer here than in `_resolve_artists()`, which splits on a bare comma only |
| Change what enrichment fetches | `_portrait_hash()` in `app/importer/artist_enrichment.py`. It must stay incapable of failing a track |
| Change credit ordering | `write_artist_positions()` in `app/repositories/track_repository.py`, and **every caller that assigns artists** |
| Change who counts as on an album, or in what order | `contributing_artists()` in `app/services/album_service.py`. The sort is deliberately keyed on the count alone — read the tie-break note above before adding a second key |
| Change what makes an artist a *main* one | The `is_main` line in `contributing_artists()`. Strictly more than half is what makes the main artists a leading run of the list, which `gui/components/chips/ContributorChips.qml` relies on to draw them larger |
| Give an artist another field | The model, a migration, `ArtistService.update()`, `ArtistEditViewModel`, `docs/VIEWMODELS.md` |
| Emit an event when the orphan sweep deletes | `sweep_orphans()`, per returned id — see [the known gap](../cross-cutting/events-and-invalidation.md#artist) |

---

## 8. Tests

| File | What it pins |
|---|---|
| `tests/test_artists.py` | Rename, conflict refusal, split, merge-by-split, orphan sweep |
| `tests/test_artist_identify.py` | Which tracks are offered, what the worker does with an answer and with none, and never writing an id another artist holds |
| `tests/test_artist_enrichment.py` | Portraits arriving with the track, the per-artist memo, and never failing a track |
| `tests/test_artist_artwork.py` | Portraits sharing the cover store, and retirement |
| `tests/test_artist_order.py` | Per-track credit order through every assignment path |
| `tests/test_album_contributors.py` | Counting credits across an album, both tie-breaks — the running order and, within one track, the credit order — and the majority rule, including that exactly half is not one |
| `tests/test_artist_migration.py` | The `position` backfill, including that it runs once |
| `tests/test_artist_edit.py` | The editor's staging, and the kept-source case |
| `tests/test_artists_grid.py`, `tests/test_artist_chips.py` | The list and the chip input |
