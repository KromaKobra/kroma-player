# Plugin API

Read this if you are **writing a plugin** — something that adds an online
source, a way to identify tracks, or a way to fetch audio to Kroma Player.

**Prerequisites:** none for writing one. For why plugins are shaped like this,
[ADR 0015](architecture/decisions/0015-online-features-are-out-of-process-plugins.md);
for how Kroma's side works, [plugins](architecture/03-components/plugins.md).

**API version 15.** A plugin's `api` has to equal `PLUGIN_API_VERSION` in
`app/versions.py`. Any other is refused when it is installed, and one that was
installed already is listed in Settings → Plugins with the reason and never
started. The number moves only when existing plugins would stop working.

---

## What a plugin is

A folder with a `plugin.json`, a `main.py`, and — usually — a `lib/`
folder of the pure-Python packages it needs. Kroma starts it as its own
process and talks to it in JSON-RPC 2.0 over stdin and stdout, one message per
line. A plugin never touches the library: it answers questions, returns rows
and writes files into folders it is handed, and Kroma does every database,
vault and tag write itself.

```
example-plugin/
  plugin.json          the manifest — everything Kroma can know without running it
  main.py              the backend; ends in plugin.run()
  agreement.md         terms the user agrees to before it can be turned on (optional)
  icons/source.svg     pictures the manifest names (optional)
  lib/                 vendored pure-Python dependencies (optional)
```

It runs under an interpreter that sees **the standard library, the SDK
(`kroma_plugin`), the plugin's folder and its `lib/`** — nothing else. From a
source checkout that is `python -I -S app/plugins/host_entry.py <dir>`; in a
release it is the `kroma-plugin-host` executable shipped beside Kroma. Both see
the same thing, so a plugin that works for its developer works for its users.
The packages Kroma itself uses are not importable, in either.
The working directory is the plugin's folder.

Distributed as a **`.kpp`**: a zip of that folder. Settings → Plugins → *Install
from file…* shows the user what the package declares, then installs it atomically
into `plugins/<id>/` in Kroma's per-machine folder, beside `kord-config.json` —
code is per computer, while which plugins are on, their settings and the user's
agreement live in the vault.
For development, point `KROMA_PLUGIN_DIR` at a checkout (several, separated by
the platform's path separator) and Kroma loads it in place.

---

## The manifest — `plugin.json`

An annotated example. Every key not marked *required* may be left out.

```jsonc
{
  "id": "example.music",              // required. lower case, at least one dot; permanent
  "name": "Example Music",            // required. what the user sees
  "version": "1.0.0",                 // required
  "api": 15,                          // required. the API version it was written for
  "author": "Someone",
  "description": "Search and fetch from Example Music.",
  "icon": "icons/source.svg",         // a file inside the plugin

  "requires": {
    "programs": [
      { "name": "ffmpeg", "versionArgs": ["-version"] },
      { "name": "fetcher", "minVersion": "2026.08.19",
        "purpose": "Fetches the audio.",
        "install": "winget install --id=Example.Fetcher -e" }
    ]
  },

  "consent": "agreement.md",          // terms shown before it can be turned on
  "declares": ["network", "runs-programs"],

  "externalIds": [
    { "entity": "track", "provider": "example", "kind": "song", "role": "recording",
      "label": "Example id or link", "sourceLabel": "Example Music",
      "url": "https://example.org/watch?v={value}",
      "parse": ["^([A-Za-z0-9_-]{11})$", "[?&]v=([A-Za-z0-9_-]{11})"],
      "tagScan": ["example\\.org/watch\\?v=([A-Za-z0-9_-]{11})"],
      "readTags": ["EXAMPLEID"], "writeTag": "EXAMPLEID",
      "csvColumns": ["example_id"],
      "icon": "icons/source.svg" }
  ],

  "provides": {
    "trackSources": [ { "id": "search", "query": true, "label": "Example Music", "icon": "globe" } ],
    "identity":  { "entities": ["track", "artist", "album"] },
    "metadata":  { "entities": ["track", "artist", "album"], "albumTracks": true },
    "artwork":   { "entities": ["artist", "album"] },
    "audio":     { "roles": ["recording", "instrumental"], "accepts": ["example:song"] }
  },

  "contributes": {
    "importSources": [
      { "id": "link", "label": "From an Example link", "input": "text",
        "prompt": "Paste a link to a song or an album." }
    ],
    "actions": [
      { "id": "open", "label": "Open on Example", "icon": "external", "on": ["track"],
        "openUrl": "https://example.org/watch?v={track/example/song}" },
      { "id": "copy-id", "label": "Copy Example ID", "icon": "copy", "on": ["track"],
        "copy": "{track/example/song}" }
    ],
    "settings": {
      "quality": { "type": "enum", "label": "Audio quality",
                   "values": ["best", "smaller"], "default": "best",
                   "description": "Smaller re-encodes to a lower bitrate." }
    }
  }
}
```

### Identity and compatibility

- **`id`** matches `^[a-z0-9]+(\.[a-z0-9-]+)+$` — `author.name`. It names the
  plugin's folder, its settings and every id it contributes, and the vault
  records which plugins are enabled by it, so it never changes.
- **`api`** is checked before anything else. When it is not Kroma's own number the
  rest is not read, so the plugin is listed by its id.

### `requires.programs`

Programs the plugin runs, each an object with a `name`, found on `PATH` by Kroma (or beside its executable).
Each is shown in Settings → System with whether it was found, its version, and
`install` as a copyable command when it was not. `minVersion` marks an older
copy *out of date*; a version string Kroma cannot read is never called stale.
The resolved paths arrive in `initialize` as `programs` — use those rather than
searching `PATH` yourself, so what runs is what the user was shown.

### `consent` and `declares`

`consent` names a Markdown file. With one, the plugin cannot be turned on until
the user has read and agreed to that text; agreement is recorded as a hash of
the file, so **changing a single character asks again**. `declares` is what the
install screen tells the user before anything is written — `network`,
`runs-programs`, `files-outside-vault`. It is a statement, not a sandbox.

### `externalIds`

The kinds of id the plugin understands, and everything the core needs to handle
them *without starting the plugin*.

| Key | Meaning |
|---|---|
| `entity`, `provider`, `kind` | Which id. `provider:kind` is its key everywhere (`example:song`). Lower case letters, digits, dots and dashes. |
| `role` | Tracks only: `recording` (the track itself) or `instrumental` (where its instrumental came from). |
| `label` | What a field holding it is called — the editors' hint text. |
| `sourceLabel` | What the source is called — "Identified on …", the SOURCE column, link buttons. |
| `url` | A link template with `{value}`. Drives the artwork click, the info panel and the editors. |
| `parse` | Regexes, each with exactly one group, read against what a user pastes. Tried as a full match, then as a search. Without them the field is read-only. |
| `tagScan` | Regexes run over a file's comment tags at import, to find an id inside a link. |
| `readTags` | Tag names whose whole value is an id (`EXAMPLEID`). |
| `writeTag` | Tracks only: the tag Kroma keeps this id in, inside the track's own file. Not one of Kroma's own tags. |
| `csvColumns` | CSV headers that hold this id. |

**Any kind can be declared**, and Kroma keeps ids of it with the track, artist or
album. An id of a kind the plugin did not declare is dropped from whatever it sends.

### `provides`

Which questions the plugin answers — each is a request below. `audio.accepts`
lists the keys a row must carry for the plugin to fetch it, and must be keys
`externalIds` declares. `instrumentals` is `{}`: it says the plugin can make a
backing track from a mix.

A `trackSources` entry has a `label`, which is what the Search page calls it, and may
have an `icon`, a name from Kroma's own icons. It also says **how Kroma should ask it**. Kroma assumes
nothing about what is behind a source — a catalogue across a network, a folder,
a list you keep — so the asking policy is yours to state, and each of these is
optional:

| Field | Default | Means |
|---|---|---|
| `minQuery` | 2 | Shorter queries are not sent (0–100) |
| `pageSize` | 20 | Rows asked for at a time — the `limit` of each request (1–500) |
| `maxRows` | 100 | The most a query is grown to, a page at a time; the last page asks only for what is left (1–10000) |
| `cacheSeconds` | 600 | How long Kroma reuses an answer for the same query; 0 never does (0–86400) |
| `searchAsYouType` | false | Ask as the query changes, rather than only when the user submits |

The defaults suit a source behind someone else's server: asked deliberately,
conservatively, with answers reused. A source that is cheap to ask can say so.
A value out of range refuses the manifest at install, so you hear about it.
When the source cannot be asked at all — no network, a refused request —
**raise** rather than answering `[]`: an empty answer reads as "found
nothing", and the user is not offered *Try again*. When two enabled plugins provide the same kind, the
user orders them in Settings → Plugins and the first is asked first.

### `contributes`

What the GUI draws for it. Write an `id` without the plugin's name: `link` becomes
`example.music/link`.

- **`importSources`** — Import menu entries. `input` is `text` (a line, with
  `prompt`) or `file` (a picked file, with `filters`).
- **`actions`** — rows in a track's context menu. Exactly one of `openUrl` (an
  http(s) URL) or `copy` (text), with `{entity/provider/kind}` placeholders. An
  action whose placeholders a row cannot fill is not shown for that row.
- **`settings`** — a form in Settings → Plugins. Types `bool`, `enum`
  (`values`; the default is the first if not given), `int` (`min`, `max`,
  clamped), `string`, and `file` (with `filters`) and `folder`, which are paths the
  user picks. Values arrive in `initialize` and in
  `settingsChanged`.

---

## The protocol

JSON-RPC 2.0, **one JSON object per line**, UTF-8, on the plugin's stdin
(Kroma → plugin) and stdout (plugin → Kroma). stderr is the plugin's log and is
kept by Kroma. Requests may arrive concurrently and be answered in any order;
the SDK runs each on its own thread.

**stdout belongs to the protocol.** One stray `print()` corrupts it. The SDK
moves the real stdout aside before your code runs and points file descriptor 1
at stderr, so libraries that print, and programs you start, cannot reach it.

### Lifecycle

| Message | Direction | |
|---|---|---|
| `initialize` | request → | `{api, hostVersion, dataDir, programs: {name: path or null}, settings, consented}`. Answer `{methods: [...]}`. Must answer within 15 s. |
| `ping` | request → | Answer anything. |
| `settingsChanged` | notification → | `{settings, consented}` — the user changed a setting, or agreed. |
| `cancel` | notification → | `{id}` — stop the request with that id; answer it with error `-32800`. |
| `shutdown` | request → | Answer, then exit. stdin closes after it; exit on EOF too. |
| `progress` | ← notification | `{id, stage, percent?}` — for a long request; leave `percent` out when it is unknown. |
| `log` | ← notification | `{level, message}` — optional; stderr works as well. |

Kroma starts a plugin on first use and stops it after five idle minutes. A
plugin that dies is restarted on the next call, after a short backoff; one that
fails to start three times in a row is turned off with the reason shown.
`dataDir` is the plugin's own persistent folder.

### Requests

Each is sent only to a plugin whose manifest `provides` it.

| Method | Params | Result |
|---|---|---|
| `trackSource.rows` | `{source, query, offset, limit}` | `{rows: [Row]}` |
| `identify` (a file) | `{entity: "track", file: File, options: {filenameFallback}}` | `{match: Row or null}` |
| `identify` (a row) | `{entity: "track", row: Row, options: {}}` | `{match: Row or null}` |
| `identify` (an artist or album) | `{entity, name, tracks: [Row]}` | `{external_ids: Ids}` — empty when unsure |
| `metadata.get` | `{entity, external_ids: Ids}` | `{row: Row or null}` — for an artist or album, `{name, artwork_urls, external_ids}` |
| `album.tracks` | `{external_ids: Ids}` | `{rows: [Row]}` in the release's order |
| `artwork.get` | `{entity, external_ids: Ids, outputDir}` | `{file}` inside `outputDir`, or `{urls: [url]}` best first |
| `audio.get` | `{row: Row, kind: "recording" or "instrumental", outputDir}` | `{file, row?: Row}` — the file inside `outputDir`; `row` if fetching taught you more |
| `importSource.resolve` | `{source, input}` | `{rows: [Row]}` |
| `instrumental.make` | `{input, duration, outputDir, track: {title, artist}}` | `{file}` inside `outputDir`, as long as `duration` says |
| `instrumental.status` | `{}` | `{ready, message}` — optional. Whether one could be made now, and if not, why |

`Ids` is `{"provider:kind": value}`, as in a row's `external_ids`. `source` is the local id from the manifest (`search`, `link`), without the
namespace. Timeouts: 45 s for `trackSource.rows`, 90 s for lookups, 150 s for
`instrumental.status`, none for `audio.get` and `instrumental.make` — the user
cancels those. Report progress on anything long.

A file you return must be **inside the `outputDir` you were given**, which
Kroma created for that request and deletes afterwards; a path anywhere else is
refused. Kroma transcodes, tags and files it — return whatever format the
source gave you.

`audio.get` is refused by the SDK, before your handler runs, unless the user
has agreed to the plugin's terms. Kroma checks the same thing before sending.

### The `Row`

The same row Kroma uses itself. Send what you know and leave the rest out.

```jsonc
{
  "title": "Song", "artist": "Artist, Featured", "album": "Album",
  "duration": 215,                       // seconds
  "release_date": "2024-05-01",          // or "2024". Kroma sends it as 20240501
  "external_ids":  { "example:song": "Xq7Lm2Pz9Ka" },       // "provider:kind": value
  "alternate_ids": { "example:song": ["Ab1Cd2Ef3Gh"] },
  "artwork_urls": [ "https://…/large.jpg", "https://…/small.jpg" ],   // best first
  "cover_url": "https://…/small.jpg",                                  // for a list
  "artist_refs": [ { "name": "Artist", "external_ids": { "example:artist": "UC…" } } ],
  "album_ref": { "name": "Album", "external_ids": { "example:release": "MPREb_…" } },
  "isrc": "…", "genres": "House, Garage", "bpm": 128, "musical_key": "C#m", "copyright_text": "…"
}
```

- **`artist`** is what is shown and written to the file. **`artist_refs`** names each
  artist, which keeps "Tyler, The Creator" one artist and carries their ids.
- **`alternate_ids`** are other ids for the same recording — the music-video upload
  of a song, say — so Kroma can recognise a track it already holds under either.
- Kroma fetches `artwork_urls` itself, best first, stopping at the first that works.
- What is left out means "not known here", never "there is none".
- An id of a kind your manifest does not declare for that entity is dropped, and so
  is anything that is not in this list.

A `File` (what `identify` gets for a local file) is
`{path, name, title, artist, album, duration, release_date, external_ids, from_csv}`.

### Errors

Standard JSON-RPC errors, plus:

| Code | Meaning | `data` |
|---|---|---|
| `-32800` | Cancelled | |
| `-32001` | A required program is missing | `{program}` — Kroma names it and points at Settings → System |
| `-32002` | Consent required | |
| `-32601` | Method not found | |

Any other error's `message` is shown to the user, so write it for them.

---

## The SDK — `kroma_plugin`

`sdk/python/kroma_plugin.py`, one file, standard library only, on the plugin's
path automatically.

```python
from kroma_plugin import Cancelled, Plugin, PluginError, ProgramMissing

plugin = Plugin()


@plugin.on_initialize
def started(p):
    # p.settings, p.programs, p.data_dir, p.consented, p.host_version
    ...


@plugin.handler("trackSource.rows")
def rows(request):
    query = request.params["query"]
    request.progress("searching")         # a percent too, when you know one
    request.check()                       # raises Cancelled if Kroma said stop
    return {"rows": [...]}


@plugin.handler("audio.get")
def fetch(request):
    path = plugin.program("fetcher")      # the resolved path, or raises ProgramMissing
    ...
    return {"file": str(produced)}


plugin.run()
```

- `request.stopped` says whether Kroma cancelled the request;
  `request.stopped_check` is the same as a callable, for libraries that take a
  `should_stop`; `request.cancelled` is the underlying `threading.Event`.
- `plugin.program(name)` is the path Kroma resolved, or raises
  `ProgramMissing(name)`.
- Raise `PluginError(message)` for a failure the user should read, and let
  `Cancelled` propagate.
- `plugin.log(message, level)` and `plugin.notify(method, params)` for the rest.

---

## Rules worth knowing before you start

- **Never write to the library.** Return rows; Kroma decides what to keep. An
  id Kroma already holds for a row is never replaced by one a plugin returns,
  and an id another row holds is never taken.
- **Return ids, not guesses.** For `identify` on an artist or album, an empty
  answer is right whenever you are not sure: an id written wrongly is wrong for
  good, and so is every picture fetched from it.
- **Vendor pure-Python dependencies into `lib/`.** Compiled extensions are tied
  to one Python and one platform, and the release's interpreter is not yours.
  Programs go in `requires.programs` for the user to install.
- **Changing your terms asks every user again.** That is the point of hashing
  them.

The Fetch Audio Online plugin (`kroma.fetch-audio`) is a complete, real example
of every part of this, in its own repository.
