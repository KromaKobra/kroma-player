# Update the application

Read this if you are changing how Kroma notices a newer release of itself, how it
verifies one, or how it installs it.

**Prerequisites:** [system-integration](../03-components/system-integration.md) ·
[Threading](../cross-cutting/threading.md) ·
[ADR 0013](../decisions/0013-releases-are-installed-not-unzipped.md) ·
[ADR 0014](../decisions/0014-kroma-updates-itself.md).

This is the only workflow that crosses the network, the filesystem, a process
spawn and the application's own shutdown in one line — which is why it has a
document rather than a paragraph.

---

## 1. Trigger

Three of them, and they are deliberately different in kind.

`gui/nocturne/main.qml` — the automatic one, four seconds after the window
appears:

```qml
Timer {
    interval: 4000
    running: typeof updatesVM !== "undefined"
    onTriggered: updatesVM.checkOnStartup()
}
```

`gui/nocturne/views/settings/SystemTab.qml` — the manual ones:

```qml
updatesVM.check()               // ignores the 24 h gate
updatesVM.download()            // the first click that costs bandwidth
updatesVM.installAndRestart()   // the second click, and the irreversible one
```

`onActiveChanged` on that tab calls `updatesVM.refresh()`, which re-reads
eligibility and the last-checked stamp and **never touches the network**. That
distinction is the concrete half of ADR 0012's objection, honoured.

---

## 2. The phases

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> checking: check() / checkOnStartup()
    checking --> up_to_date: nothing newer, or skipped
    checking --> available: a newer release
    available --> downloading: download()
    downloading --> ready: verified
    downloading --> available: failed / cancelled
    ready --> applying: installAndRestart()
    applying --> manual: could not install
    available --> up_to_date: skipThisVersion()
```

**The pause at `available` is the feature, not a nicety.**

> Nothing arrives on the user's disk until they have read what it is, and nothing
> is installed until they press a second button. That is most of what
> distinguishes this from the silent auto-updating
> [ADR 0012](../decisions/0012-yt-dlp-is-the-users-to-install.md) refused to do
> on yt-dlp's behalf — a refusal that still stands now that yt-dlp is a
> plugin's program rather than Kroma's.

`manual` is a *success* wearing a failure's clothes: the file is downloaded and
verified, and only the installation failed. The pane says where it is rather than
throwing away a good download.

---

## 3. Sequence

```mermaid
sequenceDiagram
    actor User
    participant QML as SystemTab.qml
    participant VM as UpdatesViewModel (main)
    participant CW as UpdateCheckWorker (thread)
    participant DW as UpdateDownloadWorker (thread)
    participant GH as GitHub
    participant FS as the filesystem
    participant OS as the installer / execv

    QML->>VM: check()
    VM->>VM: update_eligibility() — "" or a reason
    VM->>CW: fetch_latest_release()
    CW->>GH: GET /releases/latest
    CW->>GH: GET release.json (the hashes the API has not got)
    CW-->>VM: a Release, or None
    VM->>VM: is_newer()? skipped? an asset for this install kind?
    VM-->>User: version, size, notes, and the vault warning if it migrates

    User->>VM: download()
    VM->>DW: download_asset(asset)
    DW->>GH: GET the artifact, 256 KB at a time
    DW->>FS: write <name>.part, hashing as it goes
    DW->>DW: digest == the published one?
    DW->>FS: os.replace(.part, name) — the name without .part means verified
    DW-->>VM: the path

    User->>VM: installAndRestart()
    VM->>FS: verify() again — it has been sitting on disk
    alt Windows
        VM->>OS: Popen(setup.exe, /SILENT … /RELAUNCH), detached
        VM->>VM: QCoreApplication.quit()
        Note over OS: Restart Manager closes what is left, replaces {app}, relaunches
    else Linux
        VM->>VM: remember the path; quit()
        Note over VM: persist_app_state() writes the queue, settings, databases
        VM->>OS: chmod, os.replace over $APPIMAGE, os.execv
    end
```

---

## 4. Step by step

### Eligibility, first and always

`app/update/install_kind.py`. Nothing else runs until this answers.

`install_kind()` checks, in order: not `sys.frozen` → `SOURCE`; `$APPIMAGE`
points at a real file → `APPIMAGE`; the install root is under `/nix/store`,
`/usr`, `/opt`, `/snap`, `/var/lib/flatpak` or `/app` → `MANAGED`; Windows with
the Inno uninstall key present → `WINDOWS_INSTALLER`; anything else frozen →
`PORTABLE`.

Two of those orderings matter:

- **`$APPIMAGE` before the path.** An AppImage the user dropped in `/opt` is
  still one file they own. Reading the path first would refuse it as a
  distribution package.
- **The registry before the path, on Windows.** A portable zip extracted into
  `%LOCALAPPDATA%\Programs` sits exactly where an install sits.

`update_eligibility()` returns `""` or one of `disabled`, `source`, `managed`,
`portable`. `KROMA_NO_UPDATE` beats everything. Both are `functools.cache`d, in
the `app/utils/binaries.py` idiom, with a `clear_cache()` the tests need.

### Asking

`app/update/release.py`. Two anonymous requests, `TIMEOUT = 15`, capped at
`MAX_JSON_BYTES`, with a `User-Agent` naming the build — GitHub rejects a request
without one.

A **draft or prerelease is skipped**, and that single condition is the entire
stable-channel policy. A tag pushed for testing and published as a prerelease is
invisible to every copy of the application.

`normalise_tag()` accepts only `^v?\d+(\.\d+){1,2}$`. That strictness is doing
real work: `version_tuple()` strips non-digits per segment, so it reads
`BETA-v0.1.0` as `(0, 1, 0)` and `1.2.0-beta.1` as `(1, 2, 0, 1)` — which sorts
*above* the final `1.2.0`. This repository carries two `BETA-*` tags. `is_newer()`
pads both sides to three components and compares with `>`; there is no second
comparator anywhere.

A release with no `release.json` returns `None`. **An update that cannot be
verified is not offered**, so a release published without CI reaches nobody.

Every exception path — `URLError`, `HTTPError`, `TimeoutError`, `OSError`,
`JSONDecodeError` — returns `None` and logs at debug. This runs on a background
thread at launch; an exception escaping it takes the window with it.

### Deciding

`UpdatesViewModel._on_checked()`. In order: is there a release; is it newer than
`APP_VERSION`; was it skipped; does it ship an asset for `install_kind()`.

A release that exists but ships nothing for this system reports an error rather
than claiming "up to date" — saying up to date would be a lie, and the user can
act on the truth by opening the release page.

`willMigrateVault` is `release.vault_version > VAULT_VERSION`, read from
`release.json` because the GitHub API has nowhere to put it. The pane shows it
**above** the install button: after the update, `check_vault()` refuses the vault
to every older build.

### Fetching

`app/update/download.py`. Chunked at 256 KB, `sha256` updated as it goes,
`should_cancel()` checked once per chunk — so the chunk size is also the
resolution of the Cancel button. A hard cap of 1 GB stops a broken or hostile
server filling the disk.

The download goes to `<name>.part` and is renamed only once the digest matches,
the discipline `app/backup/apply.py` documents. **The name without `.part` on it
means verified.** A mismatch raises with both digests in the message and leaves
nothing behind.

`download_dir()` returns the directory holding `$APPIMAGE` for an AppImage, so
the final `os.replace()` is a rename within one filesystem — across devices it
raises, and the fallback would be copying 230 MB over the running executable
non-atomically. Anywhere else, the system temp directory.

### Installing

`app/update/apply.py`, dispatched on `install_kind()` after `verify()` has been
run a second time.

**Windows.** `Popen` with `/SILENT /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS
/NORESTART /RELAUNCH`, `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`, and a
working directory outside `{app}` — a process's cwd holds an open handle on it,
and the installer is about to replace files in there. Then
`QCoreApplication.quit()` rather than `os._exit()`, so `persist_app_state()` runs
and the databases close cleanly; the Restart Manager's wait absorbs the extra
200 ms. `/RELAUNCH` is checked by the `Check: WantsRelaunch` entry in
`packaging/kroma-player.iss`, and exists because the normal post-install launch
is flagged `skipifsilent`.

**Linux.** `chmod 0o755`, `os.replace` over `$APPIMAGE`, `os.execv`. The rename
is atomic and the running process keeps its old inode — as does the FUSE mount
serving its own contents — so there is no window with no application.

**`execv` unwinds nothing.** No `atexit`, no Qt teardown, no database close. So
the swap is deferred: `installAndRestart()` records the path and quits, and
`UpdatesViewModel.shutdown()` performs it — called **last** in
`persist_app_state()`, after the settings store has been flushed.

---

## 5. Where state lands

| What | Where |
|---|---|
| `updates_check_on_launch` | `settings.json`, app scope. Default **true** |
| `updates_last_checked` | `settings.json`, ISO-8601 **UTC**. The 24 h gate reads it |
| `updates_skipped_version` | `settings.json`. One version, not a set |
| The downloaded artifact | Beside `$APPIMAGE`, or `<temp>/kroma-update/` |
| Nothing else | The vault is untouched by every step above |

The user's data is safe here **by construction**, not by care: everything the
user owns lives in the vault, and the only file outside it is
`kord-config.json` under `app_data_root()/kord/`. The install directory contains
nothing the user owns, so replacing it preserves the library, the queue and the
window position without a single line of code arranging for that. The new build
reads the same `kord-config.json`, finds the same vault, and
`ensure_official_gui_installed()` reinstalls the new Nocturne on first launch.

---

## 6. Failure modes

| Situation | What happens |
|---|---|
| No network | `fetch_latest_release()` returns `None`, logs at debug. The pane says nothing. Offline is the ordinary state of a laptop |
| Rate limited (60/hour/IP, anonymous) | Same as offline. The 24 h gate is what keeps a shared-IP office out of this |
| Malformed JSON, a 404, an HTML error page | Same again. None of these is something the user can act on |
| A release with no `release.json` | Not offered. Verification is not optional |
| Checksum mismatch | `UpdateError` with both digests, the `.part` removed, phase back to `available` |
| Cancelled mid-download | `UpdateCancelled`, nothing left on disk, phase back to `available` |
| The file changed on disk between download and install | `verify()` fails, the path is dropped, and the user is asked to download it again |
| `Popen` refuses, or `os.replace` raises `PermissionError` | Phase → `manual`. The verified file is still there and `revealDownload()` opens the folder |
| Kroma is `SOURCE`, `MANAGED` or `PORTABLE` | No buttons at all, and a sentence saying which and what to do instead |
| The window is closed mid-download | `shutdown()` cancels and joins the thread with a 5 s bound |

---

## 7. Where to change what

| I want to… | Do this |
|---|---|
| Support a new install kind | `InstallKind` and the detection order in `app/update/install_kind.py`, an arm in `apply.py`, a `kind` in `scripts/release-manifest`, and a row in `classify()` |
| Change what a release publishes | `.github/workflows/release.yml`, and `classify()` in `scripts/release-manifest` so the app can find it |
| Add a field the updater reads | `scripts/release-manifest` (which reads `version_report()`), then `Release` in `app/update/release.py` |
| Change the installer's switches | `INSTALLER_ARGS` in `app/update/apply.py` **and** `packaging/kroma-player.iss`. `/RELAUNCH` exists in exactly those two places |
| Change how often it checks automatically | `CHECK_INTERVAL` in `app/settings/updates.py`. Read the rate-limit note first |
| Add a vault migration | `app/vault/migrations/`, `VAULT_VERSION`, and **the changelog highlights** — the updater can only warn about what the release announced |
| Move the pane somewhere else | `gui/nocturne/views/settings/SystemTab.qml`. Guard every reference with `typeof updatesVM !== "undefined"` |

---

## 8. Tests

| File | What it pins |
|---|---|
| `tests/test_install_kind.py` | Each kind from its condition, in order; the AppImage-in-`/opt` case; the registry-not-path distinction |
| `tests/test_update_release.py` | Tag parsing, version ordering, draft and prerelease skipping, and every malformed answer returning `None` without raising |
| `tests/test_update_download.py` | That a download either verifies or leaves nothing behind |
| `tests/test_update_apply.py` | The exact argv handed to `Popen`, and a real `os.replace` over a dummy file |
| `tests/test_updates_view_model.py` | The phase machine, the 24 h gate, and the three refusals |
| `tests/test_versions.py` | That `APP_VERSION` names the newest changelog |
| `tests/test_wiring.py` | That `updatesVM` resolves |

**No test here touches the network.** `urlopen` is monkeypatched to serve canned
bytes; a suite that reached out would fail on an aeroplane and start failing the
day somebody publishes a release.

## Rehearse a release before tagging

Run **Actions → release → Run workflow** on the candidate branch. Select the
commit you intend to ship by checking the run's SHA. A manual run builds both
platforms and generates the manifest. Only a tag push can publish.

- The Windows job checks a clean per-user install and a reinstall. It then
  installs the published v1.3.0 installer after verifying its SHA-256, starts
  the old copy and upgrades it with the candidate. Check the
  `windows-install-logs` artifact for both runs if either fails.
- The final job runs `scripts/smoke-upgrade` against the actual release files.
  The v1.3.0 client sees a simulated GitHub listing with local URLs. It must
  announce the update and migration for both eligible install types and verify
  both downloads. On Linux it replaces a temporary file and starts the new
  AppImage in extraction mode, checking Nocturne, Quilt and update eligibility.
- In the same job, v1.3.0 creates a sample database and settings. The candidate's
  startup code opens the vault twice. The check compares the original snapshot
  and the upgraded library, including playlist order and modification time.

For v1.4.0, schema 7 becomes 8. An older player cannot open the upgraded
database. The snapshot in `.data/upgrade-snapshots` covers the database and
settings. Keep a separate backup for audio files.

After publication, check that GitHub lists the tag as the latest stable release.
On a v1.3.0 installation with a disposable vault, use **Settings → System →
Check for updates** to bypass the daily interval. Confirm the offer names the
right version and shows the migration warning. After updating, check the vault,
queue and window state. On Windows, check that Installed apps lists one copy.
This last check covers live GitHub delivery and session restoration.
