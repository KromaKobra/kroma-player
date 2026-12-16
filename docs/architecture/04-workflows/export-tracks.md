# Export tracks

Read this if you are changing how audio leaves the library.

**Prerequisites:** [export](../03-components/export.md).

---

## 1. Trigger

`gui/nocturne/components/ExportDialog.qml`:

```qml
exportVM.exportPlaylist(root._playlistId)
```

or, from a selection, `exportVM.exportTracks(ids)`.

Two slots, one engine — the view model takes both services because a GUI can
export a whole playlist or an arbitrary selection.

---

## 2. Sequence

```mermaid
sequenceDiagram
    participant QML as QML (main thread)
    participant VM as ExportViewModel (main)
    participant DB as tracks.db
    participant W as ExportWorker (QThread)
    participant FF as ffmpeg (child)
    participant Dest as the destination folder

    QML->>VM: exportPlaylist(7)
    VM->>DB: one eager-loaded query
    VM->>VM: _snapshot() → frozen ExportItem list
    Note over VM,W: the worker never touches the session
    VM->>W: start(ExportRequest)
    W->>Dest: preflight — writable?
    loop each item
        W->>W: allocate a filename, never reusing one
        alt format is opus
            W->>Dest: copy to <name>.part
        else format is mp3
            W->>FF: transcode, -map_metadata -1
            W->>Dest: to <name>.part
            W->>W: write ID3v2.3 + ID3v1, cover re-encoded to JPEG
        end
        W->>Dest: os.replace(.part → final)
        W-->>VM: progress(i, n)
    end
    W-->>VM: finished(exported, skipped, destination)
    VM-->>QML: export_finished
```

---

## 3. Step by step

### The snapshot

`ExportViewModel` does the database work **itself, on the UI thread**, before
handing off:

> That is one already-eager-loaded query, and it means the worker never touches
> the session — which matters, because the app shares a single SQLAlchemy session
> across everything.

Everything the engine needs arrives as a frozen `ExportItem`. The worker never
sees an ORM object and cannot lazily load one across a thread boundary.

### Preflight

The destination is checked by creating and removing `.kroma-export-check`, so a
read-only drive fails immediately rather than after two hundred tracks.

### Naming

`sanitize_component()` applies the **union of what every platform forbids**, not
just the host's:

> the whole point of exporting is that the folder gets copied somewhere else — a
> phone, a USB stick formatted FAT32, a car stereo. A filename that only works on
> the machine that produced it has failed at its one job.

So `<>:"/\|?*` and control characters go everywhere, Windows' reserved device
names are avoided everywhere, and stems are capped at `MAX_STEM` (120).

`NameAllocator` hands out names inside one directory and **never reuses one**,
which is how two tracks with the same title and artist both come out rather than
one overwriting the other.

### Writing

| Format | What happens |
|---|---|
| `opus` | a **file copy**. No ffmpeg — this works with ffmpeg absent |
| `mp3` | ffmpeg at `MP3_BITRATE` (320k), then tags written afterwards |

**Every file is built at a `.part` path and moved into place with
`os.replace()`**, so a cancel, a crash or a full disk leaves the destination
holding only finished files.

### Tagging

**The database is what gets written.** Both formats re-apply title, artist and
album from the snapshot, so a track whose file tags drifted from its library
record still exports correctly.

ffmpeg's own metadata is dropped (`-map_metadata -1`) and mutagen writes the
frames, because:

> the library stores the cover as AVIF, which almost nothing outside this app can
> read, so it has to be re-encoded to JPEG with Pillow anyway. Having gone that
> far, handing the text frames to ffmpeg as well would mean two programs writing
> into one tag block.

mutagen also lets the output be pinned to **ID3v2.3 with an ID3v1 fallback**,
which is the pair with the widest player support — and that is the entire point
of the feature.

The Opus path re-applies Vorbis comments the same way.

---

## 4. Where state lands

| Where | What |
|---|---|
| the destination folder | one file per track, tagged, with cover art |
| `export_format`, `export_directory` | in `settings.json`, `app` scope |

**Nothing in the vault is touched.** Export is purely a read.

---

## 5. Failure modes

| What happens | What the user sees |
|---|---|
| The destination is not writable | Refused at preflight, before any work |
| No ffmpeg, MP3 selected | `unavailableReason` says so and `canExport` is false |
| No ffmpeg, Opus selected | **Works** — Opus export is a file copy |
| A source file is missing | That track is skipped and counted; the run continues |
| A single track fails | Counted; three consecutive failures stop the run |
| The disk fills | The current `.part` fails; failures accumulate to the limit |
| Two tracks want one filename | `NameAllocator` gives the second a distinct one |
| Cancelled | Stops **at the next track boundary**; the count of what was written is reported |
| The window is closed mid-run | `persist_app_state()` calls `shutdown()` — a thread writing outside the vault after the window is gone would be indefensible |

Cancellation is between tracks, not inside one:

> A four-minute track transcodes in a couple of seconds, so killing ffmpeg
> mid-file would buy no responsiveness and cost the process-handle bookkeeping
> that `SeparationRunner` needs for its far longer jobs.

---

## 6. Where to change what

| I want to… | Do this |
|---|---|
| Add a format | `app/exporter/formats.py` — constant, label, extension — then a branch in `_write_one()`, plus a tagger if it is neither Opus nor MP3 |
| Change the filename pattern | `track_filename()` in `app/exporter/naming.py`. It is pure, so the test is the specification |
| Export into per-artist or per-album folders | `NameAllocator.allocate_folder()` and the caller in `export_tracks()` |
| Change which tags are written | `write_mp3_tags()` in `app/exporter/tagging.py`, and `_tag_opus()` in `app/exporter/export.py` |
| Change cover handling | `cover_jpeg()` in `app/exporter/tagging.py`. The source is AVIF from `covers.db` |
| Export something that is not a track | Build the `ExportItem` list differently in `ExportViewModel._snapshot()`. The engine takes a list and does not care where it came from |
| Run two exports at once | The destination is usually one drive, and a second run would race the first for filenames. The answer is no |

---

## 7. Tests

| File | What it pins |
|---|---|
| `tests/test_export.py` | Naming rules, reserved names, stem capping, collisions, both formats, the `.part` discipline, cancellation between tracks |

`naming.py` carries most of that weight, which is exactly why it is pure.
