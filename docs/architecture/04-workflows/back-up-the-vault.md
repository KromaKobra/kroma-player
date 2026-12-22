# Back up the vault

Read this if you are changing what a backup copies, how it decides, or what it
refuses.

**Prerequisites:** [backup-and-vault](../03-components/backup-and-vault.md) ·
[Persistence](../cross-cutting/persistence.md).

---

## 1. Trigger

`gui/components/dialogs/BackupDialog.qml`:

```qml
backupVM.scan()      // pass 1 — reads both sides, writes nothing
backupVM.confirm()   // pass 2 — executes exactly the plan shown
```

---

## 2. The phases

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> scanning: scan()
    scanning --> review: a plan
    scanning --> idle: failed / cancelled
    review --> applying: confirm()
    review --> idle: reset()
    applying --> done: a result
    applying --> idle: failed / cancelled
    done --> idle: reset()
```

**The pause at `review` is the safety property, not a nicety.**

> A vault names its audio by track id alone, so two unrelated libraries collide
> from top to bottom and a sync pointed at the wrong folder would overwrite it
> silently. Nothing is written until somebody has read what would be written.

---

## 3. Sequence

```mermaid
sequenceDiagram
    actor User
    participant VM as BackupViewModel (main)
    participant SW as BackupScanWorker (thread)
    participant AW as BackupApplyWorker (thread)
    participant V as the vault
    participant T as the backup folder

    User->>VM: choose a folder
    VM->>VM: suggest_destination() / is_backup()
    User->>VM: scan()
    VM->>SW: build_plan(options)
    SW->>T: preflight — writable? not inside the vault? not locked?
    SW->>T: read backup.json, and this backup's recorded vault id
    SW->>V: walk mix/, bt/, .data/ — size and mtime from scandir
    SW->>T: the same walk
    SW->>SW: diff, hashing only where the cheap signals cannot settle it
    SW-->>VM: a frozen BackupPlan
    VM-->>User: counts, megabytes, free space, warnings, identity verdict

    User->>VM: confirm()
    VM->>AW: apply_plan(that exact plan)
    AW->>T: take backup.lock
    AW->>T: copy audio, each to .part then os.replace
    AW->>T: delete extras — only if asked on this run
    AW->>T: snapshot tracks.db and covers.db — last
    AW->>T: write backup.json, restamp the folder name, release the lock
    AW-->>VM: a BackupResult
```

---

## 4. Step by step

### Choosing a destination

`suggest_destination()` looks for an existing backup on the chosen drive. **A
backup is recognised by its marker file, `.data/backup.json`, never by its
name** — so syncing to the same one a month later updates it in place instead of
making a second beside it.

If there is none, `suggested_backup_name()` proposes `venombackup_YYYYMMDD`
inside the chosen folder. That name is only ever a suggestion at creation time;
renaming one to `venombackup_offsite` is fine and it keeps that name forever,
while folders still carrying a date get restamped to the day of their last
successful sync.

### Preflight

Before the walk: the destination must be writable (checked by creating and
removing `.kroma-backup-check`), must **not be inside the vault**, and must not
be locked by another run.

### Identity

`check_identity()` compares the backup's recorded vault id against
`<vault>/.data/vault.json`:

| Verdict | Meaning |
|---|---|
| match | this is a backup of this library |
| mismatch | **refused** — `canConfirm` is false unless the user sets `overrideMismatch` |
| unverified | a new folder, or one from before ids existed |

**Refused rather than warned about**, because every audio file is named only by
its track id and a sync into the wrong folder would overwrite it song for song
with nothing looking wrong. See
[ADR 0004](../decisions/0004-vaults-carry-an-identity.md).

### The diff

`os.scandir()` reports size and mtime straight off the directory entry, and the
manifest records what **both sides** looked like at the last sync:

| Condition | Result | Hashes |
|---|---|---|
| absent from the backup | ADD | 0 |
| manifest agrees with both sides | skip | 0 |
| sizes differ | UPDATE | 0 |
| sizes match, anything else disagrees | hash both | 2 |
| absent from the vault | EXTRA | 0 |

**Adding 50 tracks to a library of 1000 costs two directory walks and no hashing
whatsoever.** Hashing happens only where the cheap signals genuinely cannot
settle it — which is the case that matters, because a track whose metadata was
retagged keeps its size and gains a new mtime.

The obvious optimisation — hash a shard folder first, descend only if it differs
— does not work: there is no way to hash a folder except by hashing every file in
it, so the outer tier costs exactly what the inner tier costs.

Comparisons are **exact**, and a tolerance would be actively harmful:

> a two-second window means a track retagged within two seconds of a backup
> matches its recorded mtime, is skipped, and then goes on being skipped forever,
> because the recorded value never stops matching. A tolerance can only ever hide
> a real change.

A missing or corrupt manifest is **not an error**: it degrades to hashing
everything, and `fullVerify` tells the dialog to say so.

### Warnings

Attached to the plan rather than raised: not enough free space
(`FREE_SPACE_MARGIN`), high churn (`CHURN_WARNING` — more than half the backup
changing is worth a second look), an interrupted previous run, an unverified
identity.

### Applying

`apply_plan()` executes **exactly the plan it was handed** and re-decides
nothing. Two rules:

**Nothing half-written is ever visible.** Every file is built at a `.part` path
and moved into place with `os.replace()`. `_sweep_partials()` clears strays from
an earlier run.

**The databases are written last.**

> Writing `tracks.db` first and then copying audio means an interruption leaves a
> backup whose database confidently describes tracks whose files were never
> written — broken in the silent way, and nothing later notices or repairs it.
> Copying audio first and the database last means an interruption leaves audio
> the database has not caught up with, which is harmless.

Deletions sit between the two and only happen when the user ticked the box **on
this run** — the only irreversible action in the feature, which is why it is not
a remembered setting.

`copy_and_hash()` hashes as the bytes pass through rather than reading each file
twice — on a USB 2 drive that is the difference between a five-minute sync and a
ten-minute one.

`CONSECUTIVE_FAILURE_LIMIT` (3) stops a run that is failing every file rather
than grinding through a thousand more.

### The databases

`snapshot_database()`, not a file copy. Under WAL, committed transactions live in
a `-wal` sidecar:

> So copying `tracks.db` as a file produces a database missing every recent
> write, or — if a checkpoint happens to land mid-copy — a torn one. It would
> look fine. It would open. It would be wrong, and nothing would say so.

`sqlite3.Connection.backup()` copies page by page while holding the right locks.
Plus: the destination is switched to `journal_mode=DELETE` so the snapshot is one
self-contained file, and **any stale `-wal`/`-shm` beside it is removed** —
otherwise SQLite would treat the old WAL as belonging to the new database and
recover it over the top, turning a good backup into a corrupt one at the moment
it is opened.

---

## 5. Where state lands

| Where | What |
|---|---|
| `<backup>/mix/`, `bt/` | copied audio |
| `<backup>/.data/tracks.db`, `covers.db` | consistent snapshots |
| `<backup>/.data/session.json`, `settings.json`, `vault.json` | copied, so the backup is a usable vault |
| `<backup>/.data/activity.db` | the listening history, if included |
| `<backup>/.data/backup.json` | the manifest, rewritten at the end of every run |
| `<backup>/.data/backup.lock` | held for the duration |
| `backup_*` in `settings.json`, `app` scope | destination and scope |

**`delete_extras` is deliberately not stored.**

---

## 6. Failure modes

| What happens | What the user sees |
|---|---|
| The folder is another library's backup | **Refused.** `identityMismatch`, and `canConfirm` is false until overridden |
| The folder is inside the vault | Refused at preflight |
| The folder is not writable | Refused at preflight |
| Another run holds the lock | Refused, naming the lock |
| Not enough free space | A warning on the plan. The user may still proceed |
| More than half the backup would change | A churn warning |
| The previous run was interrupted | A warning; the manifest's `interrupted` flag |
| The manifest is missing or corrupt | Everything is hashed. Slower, correct, and `fullVerify` says so |
| A file fails to copy | Counted; three consecutive failures stop the run |
| Cancelled mid-run | Stops **at the next file boundary**; `.part` files are swept next time |
| The window is closed mid-run | `persist_app_state()` calls `shutdown()`, releasing the lock |
| The source drive dies later | Point the app at the backup. **It is a valid vault** — there is no restore step |

---

## 7. Where to change what

| I want to… | Do this |
|---|---|
| Include something new | `DATA_FILES` or `selected_roots()` in `app/backup/layout.py`, plus a `BackupOptions` flag if optional, plus a checkbox |
| Exclude something | `EXCLUDED_DIRS`, `EXCLUDED_SUFFIXES` or `EXCLUDED_NAMES` in the same file |
| Change the comparison | `_diff()` in `app/backup/scan.py`. **Read the tolerance note first** |
| Add a preflight check | `preflight()`, returning a warning on the plan rather than raising |
| Add a plan figure | A property on `BackupPlan`, a property on `BackupViewModel`, a line in the dialog |
| Change the write order | Don't, without reading why the databases are last |
| Support a second concurrent backup | The destination is usually one drive, where two writers race for the same manifest. The answer is no |

---

## 8. Tests

| File | What it pins |
|---|---|
| `tests/test_backup.py` | Manifest round-trip, the diff table, identity refusal, the WAL snapshot, `.part` sweeping, and cancellation between files |

`tests/conftest.py`'s `isolated_library_root` fixture matters more here than
anywhere else: this workflow writes real files.
