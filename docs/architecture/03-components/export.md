# Export — `app/exporter/`

Read this if you are changing how audio leaves the library.

**Prerequisites:** [Components](README.md).

---

## Responsibility

Copy library audio back out to a folder the user owns, with **readable
filenames**, in **a format the destination device actually plays**, and with tags
taken from **the database** rather than from whatever happens to be inside the
file.

The library stores every track as Opus at a path derived from its id —
`mix/0001-0100/002A.opus` — which is fine for a program and useless to a person.
Export is the other direction.

---

## What it owns

```mermaid
flowchart LR
  vm["ExportViewModel<br/><i>snapshots on the UI thread</i>"]

  subgraph pkg["app/exporter/"]
    workers["workers.py<br/><i>the only module here that imports Qt</i>"]
    export["export.py<br/><i>the engine — no Qt, no SQLAlchemy</i>"]
    naming["naming.py<br/><i>pure, heavily tested</i>"]
    formats["formats.py<br/><i>the shared vocabulary</i>"]
    encode["encode.py<br/><i>ffmpeg → MP3</i>"]
    tagging["tagging.py<br/><i>ID3, and AVIF → JPEG</i>"]
  end

  src[("mix/&lt;shard&gt;/&lt;ID&gt;.opus")]
  dest[("a folder the user picked")]

  vm --> workers --> export
  export --> naming
  export --> formats
  export --> encode
  export --> tagging
  src --> export --> dest
```

| Module | Owns |
|---|---|
| `formats.py` | The two supported outputs and their shared vocabulary |
| `naming.py` | Filename sanitising and collision handling. Pure functions and one small class — no filesystem, no database |
| `encode.py` | The ffmpeg transcode to MP3. One function |
| `tagging.py` | ID3 frames, and converting the AVIF cover to JPEG |
| `export.py` | The engine that ties them together |
| `workers.py` | The Qt thread wrapper — **the only module here that imports Qt** |

That layering is deliberate and is the same one `app/backup/` uses: the engine is
free of Qt so it can be driven straight from a test, and free of SQLAlchemy so it
can be driven from a worker thread.

---

## Two rules

**The database is what gets written.** Both formats re-apply title, artist and
album from the snapshot, so a track whose file tags drifted from its library
record still exports correctly.

**Nothing half-written is ever visible.** Every file is built at a `.part` path
and moved into place with `os.replace()`, so a cancel, a crash or a full disk
leaves the destination holding only finished files.

---

## The snapshot

`ExportViewModel` does the database work **itself, on the UI thread**, before
handing off:

> That is one already-eager-loaded query, and it means the worker never touches
> the session — which matters, because the app shares a single SQLAlchemy session
> across everything.

Everything the engine needs about a track arrives as a frozen `ExportItem`. The
worker never sees an ORM object, and cannot lazily load one across a thread
boundary.

---

## Naming

`naming.py` is where the bugs live, so it is the part worth testing
exhaustively — hence pure functions and no I/O.

The rules are the **union of what every platform forbids**, not just the host's:

> the whole point of exporting is that the folder gets copied somewhere else — a
> phone, a USB stick formatted FAT32, a car stereo. A filename that only works on
> the machine that produced it has failed at its one job.

So `<>:"/\|?*` and control characters are stripped everywhere, Windows' reserved
device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`) are
avoided everywhere, and stems are capped at `MAX_STEM` (120) so a long
title plus a long path stays inside the shortest limit anyone is likely to hit.

`NameAllocator` hands out filenames inside one directory and **never reuses
one**, which is how two tracks with the same title and artist both come out
rather than one overwriting the other.

---

## Formats

`formats.py` exists so the engine, the settings façade, the view model and the
GUI's format picker all spell the formats the same way.

| Format | What happens |
|---|---|
| `opus` | a **file copy**. No ffmpeg needed, so this works with ffmpeg absent |
| `mp3` | ffmpeg transcode at `MP3_BITRATE` (320k), then ID3 tags written afterwards |

**Adding a third format means adding it here, teaching `export.py` how to write
it, and nothing else.**

Tags are stripped on the way out of ffmpeg (`-map_metadata -1`, the same as the
importer does) because ffmpeg's idea of how to carry Vorbis comments into ID3 is
not the one we want; `write_mp3_tags()` writes the frames afterwards from the
database.

**mutagen does the writing rather than ffmpeg's `-metadata` flags**, and the
deciding factor is the cover:

> the library stores it as AVIF, which almost nothing outside this app can read,
> so it has to be re-encoded to JPEG with Pillow anyway. Having gone that far,
> handing the text frames to ffmpeg as well would mean two programs writing into
> one tag block.

mutagen also lets the output be pinned to **ID3v2.3 with an ID3v1 fallback**,
which is the pair with the widest player support — and that is the entire point
of the feature.

---

## Threading

One `ExportWorker` on a `QThread`, following `own_worker()`. **One export at a
time**, and not as a simplification: the destination is usually a single external
drive or USB stick, where two concurrent writers make both slower and a second
run into the same folder would race the first for filenames.

**Cancellation is checked between tracks, not inside one:**

> A four-minute track transcodes in a couple of seconds, so killing ffmpeg
> mid-file would buy no responsiveness and cost the process-handle bookkeeping
> that `SeparationRunner` needs for its far longer jobs.

`shutdown()` is called from `persist_app_state()` because the worker writes into
a folder outside the vault, and a thread still doing that after the window is
gone would be indefensible.

`preflight()` checks the destination is writable by creating and removing a probe
file before any work starts, so a read-only drive fails immediately rather than
after two hundred tracks.

`CONSECUTIVE_FAILURE_LIMIT` stops a run that is failing every track rather than
grinding through the rest.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| The worker never touches the session | `ExportItem` being frozen and snapshotted on the UI thread | Concurrent access to the shared session |
| Every file is written via `.part` | `_write_one()` | Half-files that look finished |
| Filenames are portable, not host-valid | `sanitize_component()` | A folder that only works on the machine that made it |
| No two tracks claim one filename | `NameAllocator` | One track silently overwrites another |
| Tags come from the database | `_tag_opus()`, `_tag_mp3()` | A drifted file tag is exported instead of the library record |
| ffmpeg's metadata is dropped before tagging | `-map_metadata -1` | Two writers in one tag block |
| One export at a time | `ExportViewModel` | Two writers racing for filenames on one drive |
| Cancellation lands between tracks | `ExportWorker.run()` | A `.part` with no owner |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a format | `formats.py` — the constant, the label, the extension — then a branch in `_write_one()` in `app/exporter/export.py`, plus a tagger if it is not Opus or MP3 |
| Change the filename pattern | `track_filename()` in `app/exporter/naming.py`. It is pure, so the test is the specification |
| Change folder layout | `NameAllocator.allocate_folder()` and the caller in `export_tracks()` |
| Change MP3 quality | `MP3_BITRATE` in `app/exporter/formats.py` |
| Change which tags are written | `write_mp3_tags()` in `app/exporter/tagging.py`, and `_tag_opus()` in `app/exporter/export.py` for the Opus side |
| Change cover handling | `cover_jpeg()` in `app/exporter/tagging.py`. Remember the source is AVIF from `covers.db` |
| Export something other than tracks | Build the `ExportItem` list differently in `ExportViewModel._snapshot()`. The engine takes a list and does not care where it came from |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_export.py` | Naming rules, reserved names, stem capping, collisions, both formats, the `.part` discipline, and cancellation between tracks |

`naming.py` carries most of that weight, which is exactly why it is pure.
