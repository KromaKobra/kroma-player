# 0012. yt-dlp is the user's to install, and to keep updated

**Status:** Superseded by [0015](0015-online-features-are-out-of-process-plugins.md) · **Date:** 2026-09
**Affects:** app/utils/ytdl.py, `app/utils/binaries.py`,
app/download/downloader.py, `app/importer/import_workers.py`,
`app/viewmodels/dependencies_view_model.py`, `kroma-player.spec`,
`requirements.txt`, `flake.nix`

> **Superseded (2026-10).** yt-dlp is still the user's to install and to keep
> updated, for every reason below — but it is no longer Kroma's to run. All of
> YouTube moved into the Fetch Audio Online plugin
> ([ADR 0015](0015-online-features-are-out-of-process-plugins.md)), and so did
> the runner, the argv and the version floor this record describes; the
> plugin's README carries this reasoning now. What remains in the core is
> generic: a plugin lists the programs it needs in its manifest
> (`requires.programs`, each with an optional `minVersion`), and
> `app/plugins/programs.py` finds and reports them the way this record found
> yt-dlp — including the rule that an unparseable version is never stale. The
> files and functions named below no longer exist in this repository and are
> left as plain text.

---

## Context

yt-dlp used to be a Python package frozen into the release: pinned in
`requirements.txt`, its data files and hidden imports collected by
`kroma-player.spec`, and driven in-process through `YoutubeDL(...)`. ffmpeg and
deno were already the user's to install; yt-dlp was the odd one out.

The problem is not that bundling is difficult — it worked. The problem is the
clock it runs on. **YouTube's extractor churn breaks yt-dlp on a scale of
weeks.** Bundled, the only fix is a new Kroma release, so every user waits on a
build for a problem their own `yt-dlp -U` already solves, and Kroma's release
cadence becomes the ceiling on whether downloading works at all.

What that failure looks like from the outside makes it worse: a stale yt-dlp
does not degrade, it stops, and every download comes back
`HTTP Error 403: Forbidden` — which reads like a network or permissions problem
and is neither.

---

## Decision

**yt-dlp is a third external program**, found and reported exactly the way ffmpeg
and deno are.

- binaries.ytdlp_path() resolved it: `vendor/` inside the bundle, then beside
  the executable, then `PATH`.
- It is **run as a subprocess and never imported.** app/utils/ytdl.py builds
  the shared argv (base_ytdlp_args()) and owns the only runner
  (run_ytdlp_json()). Nothing in `app/` imports `yt_dlp`.
- Downloading is **one invocation**: `-J --no-simulate` fetches the audio *and*
  prints the info JSON, so the metadata describes the same extraction the audio
  came from and YouTube's challenge is solved once.
- It leaves `requirements.txt` and the Nix `pythonEnv` entirely, so running from
  source and running a release take the same code path with no `if frozen`
  branch.
- Settings → Dependencies gains a third row, plus a **version floor**
  (`MINIMUM_VERSION`) and a staleness warning — because "installed but eight
  months old" is the failure mode that replaces "missing".

---

## Consequences

**Downloading no longer works out of the box.** This is the real cost, and it is
the point: a fresh install with no yt-dlp toasts *yt-dlp is not installed* rather
than downloading. The README and the Dependencies pane carry the install command
per platform.

**The user can fix a broken downloader in a minute.** `yt-dlp -U`, `winget
upgrade`, or their package manager — no Kroma release involved. That is the whole
trade.

**"Missing" needed a warning that "stale" did not.** A missing program is a
visible *Not found*; a stale one looks perfectly healthy. `ytDlpStale` is the
only thing standing between the user and a 403 they will read as a network fault.
A version string the floor check cannot parse — a nightly, a distro `-1`
revision, a git build — is **never** reported stale: a false "your yt-dlp is too
old" sends someone updating something that was never the problem.

**`--ignore-config` became load-bearing.** The binary is the user's, and so is
any `~/.config/yt-dlp/config` beside it. An `--audio-format mp3`, an
`--embed-thumbnail` or an `-o` template in there would silently change what
Kroma produces, and the resulting bug reproduces on no other machine. The cost is
that cookie and proxy users cannot configure Kroma's downloads through yt-dlp's
config — which was equally true while it was driven through the Python API.

**Encoding had to be forced twice.** `--encoding utf-8` on the argv *and*
`encoding="utf-8"` on the pipe. Neither alone is enough: the locale encoding
mangles non-ASCII titles on Windows, the official Windows yt-dlp is itself frozen
and need not honour `PYTHONIOENCODING`, and yt-dlp's own string writer encodes
with errors ignored — so a cp1252 pipe *silently drops* the characters instead
of raising. A mangled title, no error anywhere, on one platform.

**The output file is now yt-dlp's answer rather than a guess.**
`info["requested_downloads"][0]["filepath"]` is rewritten by the postprocessor
chain to the *converted* path, so it names the `.opus` — strictly better than
deriving it from the output template and hoping about the extension. Globbing the
single-use temp directory is the fallback.

**A build can still be self-contained.** `vendor/yt-dlp.exe` is bundled if it is
there, the same escape hatch ffmpeg and deno have. Releases ship nothing.

**The GUI API moved to version 10.** `ytDlpAvailable`, `ytDlpStale` and
`ytDlpMinimumVersion` are additive, and `MIN_GUI_API_VERSION` stays at 2 — but
`ytDlpPath` changed *meaning*, from the directory the package was imported from
to the path of the executable, without changing name or type.

---

## Alternatives considered

**Keep bundling it and release more often.** Ties the fix for a third party's
weekly churn to Kroma's build and publish cycle, which is the thing that made
this a problem. It also puts Kroma in the position of shipping the audio
extractor, which is not a responsibility worth holding.

**Bundle it *and* let a user-installed copy override.** Two code paths, and the
one that runs is the one nobody debugged — the bundled copy would be the default
and would be the stale one. It also keeps every argument above about release
cadence, while adding an "am I running what I think I am?" question.

**Import `yt_dlp` from whatever Python environment has it.** A frozen build has
no interpreter to look in, and from source the module on `sys.path` need not be
the one the user keeps updated. Importing a foreign Python's package into this
process is also a version-compatibility surface with no upside over an argv.

**Auto-update yt-dlp from inside Kroma.** Downloading and executing a binary on
the user's behalf, silently, is a much larger thing to be responsible for than
the problem it solves — and their package manager already owns it on every
platform where one installed it.

**Warn about staleness by asking the network what the latest release is.** Turns
opening a settings page into an HTTP request, and makes the warning depend on the
network being up. A floor compiled into the app is offline, deterministic, and
wrong only in the safe direction.

---

## See also

- [ADR 0015](0015-online-features-are-out-of-process-plugins.md) — what replaced this
- [system-integration](../03-components/system-integration.md) — `binaries.py`
- [Degradation](../cross-cutting/degradation.md) — what "no yt-dlp" and "a yt-dlp too old" each disable
- [search-and-download](../04-workflows/search-and-download.md) — the path an invocation sits on
- [GUI API](../../GUI_API.md) — `dependenciesVM`, and what changed in version 10
