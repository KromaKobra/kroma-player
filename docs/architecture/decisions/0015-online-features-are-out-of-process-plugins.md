# 0015. Online features are out-of-process plugins

**Status:** Accepted, amended by [0025](0025-plugins-run-inside-kroma.md) — a plugin can also
have a part that runs inside Kroma · **Date:** 2026-10
**Affects:** `app/plugins/`, `sdk/python/kroma_plugin.py`, `app/importer/`,
`app/plugins/source_worker.py`, `app/viewmodels/plugins_view_model.py`,
`app/viewmodels/import_view_model.py`, `app/viewmodels/search_view_model.py`,
the three editor view models, `kroma-player.spec`, `requirements.txt`,
`flake.nix`, `gui/`
**Supersedes:** [0012](0012-yt-dlp-is-the-users-to-install.md), whose reasoning
now lives in the Fetch Audio Online plugin
**Amends:** [0001](0001-the-gui-is-loaded-from-disk.md) — a plugin's UI is
declared, and drawn by whichever GUI is loaded. Since
[0017](0017-kroma-ships-one-interface.md) that is always Nocturne

---

## Context

Through v1.2 Kroma Player knew one online service by name. YouTube Music search,
yt-dlp downloads, matching local files against YouTube, artist and album
identity, thumbnails, CSV and link import: all of it was core code, with
`youtube_id` columns, `YOUTUBEID` tags, a download agreement in the settings,
and deno and yt-dlp rows in Settings → Dependencies.

That had three costs, all growing:

- **The library was coupled to one catalogue.** Every feature that touched an
  identity — "is this file already in the library", "which artist is this",
  "what order does this album go in" — was written against YouTube's ids, so
  there was no way to add a second source without touching all of them.
- **The riskiest code shipped in the core.** Downloading is the part of the
  application with a third party's terms behind it, a fast-moving upstream, and
  the most ways to break. It was also the part every user received whether they
  used it or not.
- **Release cadence was its ceiling.** ADR 0012 moved yt-dlp out of the
  bundle for exactly this reason, but the code that drove it — the argv, the
  output parsing, the thumbnail tiers — was still Kroma's, and still needed a
  Kroma release to change.

---

## Decision

**Everything online is a plugin.** The core is a library: it keeps, plays,
edits, imports files and exports. A plugin adds the rest through a small set of
provider kinds — track sources, identity, metadata, artwork, audio, import
sources — and the core calls whichever enabled plugins provide them.

- **Out of process.** A plugin is its own program, spoken to over JSON-RPC 2.0
  on stdin and stdout, one message per line ([the protocol](../../PLUGIN_API.md)).
  A crash, a hang, a leaked thread or a library that prints to stdout is the
  plugin's problem, contained by a process boundary. Kroma's side is
  `PluginProcess` and `PluginHost` in `app/plugins/`.
- **The host does every write.** A plugin returns rows; it never touches the
  database, the vault or a file's tags. Every id it returns is written by
  `app/plugins/external_ids.py`, under three rules: a provider never clears an
  id, a unique id belongs to one row, and ingestion fills a gap rather than
  overwriting.
- **No schema migration, no vault bump.** External ids are `provider:kind`
  keys (`youtube:video`) that the id map places on the columns the library
  already had. A kind with nowhere to keep it is refused at install, rather
  than accepted and silently dropped.
- **The UI comes from slots.** A plugin declares what it adds in its manifest
  — id kinds with parse rules and link templates, import sources, row actions,
  search pages, settings — and the GUI draws those. Nothing in `gui/` or
  `app/` outside the id map names a service.
- **Consent belongs to the plugin.** A plugin with terms ships them; turning it
  on shows them, and agreement is recorded as a hash of that exact text. It is
  checked three times: the host will not start the plugin without it, the audio
  source re-checks before every fetch, and the SDK refuses `audio.get` unless
  `initialize` said the user agreed.
- **Python plugins, packaged as `.kpp`.** A zip with the plugin's code and its
  pure-Python dependencies in `lib/`, installed atomically, run under an
  interpreter with nothing but the standard library and the SDK on its path —
  `python -I -S` from source, the `kroma-plugin-host` executable in a release.
- **YouTube moved, whole, into Fetch Audio Online** (`kroma.fetch-audio`), a
  separate repository and the first plugin. With it uninstalled, Kroma has no
  YouTube code at all; `tests/test_no_youtube_in_core.py` keeps it that way.

---

## Consequences

**A plain install does less, and says so honestly.** No source picker in
Browse, no CSV or link import, no matching options, no Download buttons. A
folder still imports — and imports better than before: an unmatched file used to
lose its embedded artwork, and now nothing matching is the ordinary case, so the
stash reads the cover from the file.

**Turning a plugin off loses nothing.** Its ids stay on every row and in every
file's tags, invisible while nothing declares them and back the moment
something does. The editors stage every legacy kind whether or not a plugin
declares it and send only the kinds the user changed, so saving a rename with a
plugin off cannot clear an id it cannot see.
`tests/test_plugin_toggle_preserves_data.py` is the end-to-end proof.

**GUI API 13, and the floor rose to it.** Every `youtube*` member is gone or
renamed (`externalIds`, `externalUrl`, `sourceLabel`, `downloadRow(uid)`,
`refreshFromSource`, `findAlbumTracks`, `importFromSource`), so a GUI written
for 12 cannot work against 13. Nocturne moved with it.

**Upgrading users meet a notice.** A library from before plugins, opened with
none installed, holds ids nothing declares. Kroma says, once, that downloading
and matching moved to plugins and that nothing was deleted.

**A process per plugin costs a start-up.** A Python interpreter and the
plugin's imports, a second or so, paid lazily on first use; an idle plugin is
stopped after five minutes. Three failed starts in a row disable it with the
reason shown.

**Plugins run with the user's permissions.** There is no sandbox. What is
bounded is what a plugin can *do to the library* — nothing, except through the
host — and what it can claim at install: the trust screen shows what it
declares (network, running programs, files outside the vault) before anything
is written.

---

## Deferred

The design this follows goes further. These parts were left out of the first
version on purpose, and each can be added without changing what is here:

- **Themes, swappable shells, and core features as built-in plugins.** Swappable
  shells are now ruled out by [0017](0017-kroma-ships-one-interface.md). The
  core's own features are still core code; only online features are plugins.
- **More slots.** Navigation pages, badges, info rows, a Now Playing panel, and
  plugins shipping QML of their own. Today's slots are id fields, import
  sources, row actions, search sources and a settings form.
- **Conditions on actions.** An action is hidden when one of its `{placeholder}`
  ids is missing, and that is the only condition there is.
- **Opaque `call` actions.** Actions are `openUrl` and `copy`, resolved by the
  host without starting the plugin.
- **Per-field metadata priority and provenance.** Which provider a value came
  from, and which wins, needs columns the library does not have.
- **A plugin catalogue and signed official plugins.** A plugin is installed
  from a `.kpp` the user chose, after a trust screen.
- **A visible shared task list.** The job protocol — progress and cancel — is
  implemented and `pluginsVM.jobs` exposes it; nothing draws it as one list yet.
- **A second provider.** MusicBrainz is the obvious one. A new kind of id
  needs a column and a slot in the id map first.

---

## Alternatives considered

**Keep YouTube in the core, behind an interface.** Removes the coupling but
none of the other costs: the riskiest code still ships to everyone and still
moves at Kroma's pace.

**In-process plugins (import a Python module).** Simpler to call, and one
misbehaving plugin takes the application with it — a crash, a blocked thread
holding the GIL, a C extension built for a different Python, or `print()` in a
library. A frozen build also has no interpreter to import a plugin's
dependencies into. The process boundary is what makes those the plugin's
problem.

**Plugins write to the database themselves.** Faster to write a plugin, and
every rule the id map enforces — never clear, never take another row's id, fill
rather than overwrite — would become every plugin's to get right, against a
schema that would then be a public API.

**A schema migration to a generic `external_ids` table.** Cleaner storage, and
a vault layout bump that every user's library pays for, with a downgrade that
cannot open it. Mapping kinds onto the columns that already exist gets the same
behaviour with neither; a new kind of id can be given a table when one is
actually wanted.

**HTTP or a socket instead of stdio.** A port to allocate, a listener to
secure, and a lifecycle that does not end when the parent does. Pipes are
private to the two processes and close when either goes.

---

## See also

- [plugins](../03-components/plugins.md) — the host, the process, the id map and the providers
- [Plugin API](../../PLUGIN_API.md) — the manifest and the protocol, for plugin authors
- [VIEWMODELS.md](../../VIEWMODELS.md) — `pluginsVM`
- [Degradation](../cross-cutting/degradation.md) — what each missing plugin capability disables
