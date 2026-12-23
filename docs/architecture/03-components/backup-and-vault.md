# Backup and vault — `app/backup/`, `app/vault/`, `app/config/`

Read this if you are changing where the library lives, how it is recognised, or
how it is copied.

**Prerequisites:** [Components](README.md) ·
[Persistence](../cross-cutting/persistence.md).

---

## Responsibility

Three related questions, answered by three packages:

| Question | Package |
|---|---|
| **Where** is the library? | `app/config/` — the one file outside the vault |
| **What** is a library, and is this folder one? | `app/vault/` |
| How do I make a **second copy** and keep it current? | `app/backup/` |

---

## What it owns

```mermaid
flowchart TB
  cfg[("kord-config.json<br/><i>outside the vault</i>")]

  subgraph vaultpkg["app/vault/"]
    loc["vault_locator.py<br/><i>pure filesystem logic</i>"]
    setup["vault_setup.py<br/><i>the first-run window</i>"]
  end

  subgraph bkp["app/backup/"]
    ident["identity.py<br/><i>vault.json</i>"]
    layout["layout.py<br/><i>what is in scope</i>"]
    blocator["locator.py<br/><i>what a backup is</i>"]
    manifest["manifest.py<br/><i>backup.json — the index</i>"]
    scan["scan.py<br/><i>build_plan — writes nothing</i>"]
    plan["plan.py<br/><i>frozen options, verdict, plan</i>"]
    apply["apply.py<br/><i>apply_plan — executes exactly that</i>"]
    hashing["hashing.py<br/><i>BLAKE2b, streaming</i>"]
    sqlite["sqlite_copy.py<br/><i>consistent WAL snapshot</i>"]
    bworkers["workers.py<br/><i>two workers, a pause between</i>"]
  end

  vault[("the vault")]
  target[("the backup folder")]

  cfg -.names.-> vault
  loc --> vault
  setup --> loc
  setup --> blocator
  ident --> vault
  scan --> layout
  scan --> manifest
  scan --> hashing
  scan --> plan
  plan --> apply
  apply --> sqlite
  apply --> target
  bworkers -.drive.-> scan
  bworkers -.drive.-> apply
```

---

## Where the library is

`app/config/kord_config.py` owns `kord-config.json` — covered in
[Persistence](../cross-cutting/persistence.md#kord-configjson--the-one-file-outside-the-vault).
The short version: everything else lives inside the vault, which is what makes it
portable, and that leaves exactly one thing with nowhere to go.

---

## What a vault is

**A folder containing a `.data` subfolder.** That is the whole test, in
`is_vault()`. `resolve_vault_folder()` also accepts the folder *above* a vault,
so pointing at `~/Music` when the vault is `~/Music/venomvault` works.

`app/vault/vault_locator.py` is pure filesystem logic with no Qt dependency;
`vault_setup.py` is a thin shell around it.

**The setup window is its own small QML window, not part of Nocturne**, for a
reason that cannot be worked around: Nocturne needs the backend, and every path
in the backend hangs off the vault. So it runs before
`create_service_registry()`, with an engine of its own.

The fallback order in `ensure_vault_ready()`:

1. the path in `kord-config.json`, if the folder still exists;
2. `~/Music/venomvault`, if it exists;
3. the setup window — open an existing vault, or create a new one.

Closing that window exits the app with 0. There is no library to open, and that
is the user's decision rather than a failure.

`VaultSetupController` has one wrinkle worth knowing: `pendingBackup`. Because a
finished backup **is** a valid vault, the picker can be pointed at one by
accident, so `describes_a_backup()` is consulted and the user is asked to
confirm. See [first-run-vault-setup](../04-workflows/first-run-vault-setup.md).

---

## What a vault's identity is

Every audio file in a vault is named by its track id and nothing else, so
`mix/0001-0100/0042.opus` exists in **every** vault that has ever held 66 tracks.
Two unrelated libraries collide from top to bottom. Without something that says
*which* library a folder came from, a sync cannot tell "your backup, 50 tracks
behind" from "someone else's library, about to be overwritten with yours".

So a vault carries an id:

```
<vault>/.data/vault.json   {"version": 1, "vault_id": "…", "created_at": …,
                            "vault_version": 1, "last_opened_by": "1.0.1"}
```

Two of those keys are versions and they are not the same thing: `version` is the
format of *this document*, `vault_version` is the layout of *the whole vault*
— see [versioning](../cross-cutting/versioning.md#two-numbers-in-one-file) and
[ADR 0011](../decisions/0011-the-vault-carries-a-layout-version.md). This module
writes both and interprets neither; the stamp belongs to
`app/vault/vault_version.py`, which checks it before the vault is opened at all.

The id is **copied into the backup** along with everything else, so a backup
carries its source's lineage. Two copies of one vault legitimately share an id;
that is precisely what makes them the same library rather than two libraries that
happen to look alike.

Written eagerly at startup rather than at first backup — see
[Containers](../02-containers.md#startup-ordering). Full reasoning:
[ADR 0004](../decisions/0004-vaults-carry-an-identity.md).

---

## How the layout changes

`migrate_vault()` in `app/vault/vault_version.py` owns the loop — read the stamp,
skip anything at or below it, apply the rest, and **restamp after every step**, so
an interrupted upgrade lands on the last layout that fully applied rather than
somewhere between two. `app/vault/migrations/` owns the list.

```
app/vault/migrations/__init__.py      the ordered tuple, and the rules
app/vault/migrations/m0002_<slug>.py  one module per step
app/vault/migrations/m0003_<slug>.py
```

Each module exposes `MIGRATION = VaultMigration(version=…, description=…,
apply=…)`, and `__init__.py` imports them **explicitly, in order** — not by
scanning the directory. An ordering that depends on filesystem iteration is an
ordering that can surprise you, and this is the one list in the application where
being surprised means writing into somebody's library in the wrong sequence.

The rules, which `tests/test_vault_migrations.py` enforces:

| Rule | Why |
|---|---|
| One step per module, numbered for the version it **produces** | Version 1 is the layout as it first shipped, so there is nothing to migrate *to* it and numbering starts at 2. The filename and `MIGRATION.version` must agree — a step written by copying the last one and keeping its number reads correctly and applies the wrong thing |
| A step inspects before it writes, and is safe to run twice | The stamp is an optimisation. What makes a migration safe is that re-running it does nothing, because an interrupted upgrade restarts the step it died inside |
| **Never renumber or edit a released step** | A vault in the wild has already recorded that it ran and will never run it again. Changing what it does changes it only for vaults that have not seen it, which is the worst of both outcomes |
| The module and `VAULT_VERSION` land in one commit | Otherwise there is a step nothing can reach, or a stamp claiming a layout no step produced |
| A release that raises `VAULT_VERSION` says so in its changelog highlights | Migrating is a one-way door, and the updater can only warn about what the release announced — see [versioning](../cross-cutting/versioning.md) and [ADR 0014](../decisions/0014-kroma-updates-itself.md) |

Most releases add nothing here, and that is correct rather than a gap.
`VAULT_VERSION` is the layout contract, not the release number: it rises only
when the arrangement of folders and files actually changes, and `migrate_vault()`
already handles a version bump with no migration behind it by stamping and moving
on.

---

## What a backup is

Deliberately shaped like the vault locator, which settled these questions first:

| Vault | Backup |
|---|---|
| `is_vault()` — has `.data/` | `is_backup()` — has `.data/backup.json` |
| `resolve_vault_folder()` | `candidate_backup_folders()` |
| `create_vault()` | `suggested_backup_name()` |

**A backup is identified by its marker file, never by its name.** The
`venombackup_YYYYMMDD` name is only ever a *suggestion at creation time*, so
syncing to the same backup a month later updates it in place instead of renaming
it or making a second one beside it. Renaming one to `venombackup_offsite` is
fine and it keeps that name forever; folders still carrying a date get restamped
to the day of their last successful sync.

**A finished backup is also a valid vault** — it has a `.data/` folder, so
`is_vault()` is true for it and the first-run picker can open it directly if the
main drive dies. **That is the whole recovery story, and it needs no code.** The
price is that a backup can be opened as a live library by accident, which is why
`describes_a_backup()` exists for the setup window to ask about.

---

## Two passes, and the pause between them

```mermaid
sequenceDiagram
    actor User
    participant VM as BackupViewModel
    participant Scan as BackupScanWorker
    participant Apply as BackupApplyWorker
    participant T as the backup folder

    User->>VM: scan()
    VM->>Scan: build_plan(options)
    Scan->>T: read sizes and mtimes, read backup.json
    Scan-->>VM: a frozen BackupPlan
    VM-->>User: "50 to add, 3 to update, 0 to delete — 210 MB"
    Note over VM,T: nothing has been written
    User->>VM: confirm()
    VM->>Apply: apply_plan(that exact plan)
    Apply->>T: copy audio → delete extras (only if asked) → write databases
    Apply-->>VM: a BackupResult
```

`build_plan()` reads both sides, decides every file's fate, and hands back a
**frozen** `BackupPlan` having written nothing at all. `apply_plan()` executes
exactly the plan it is handed and **re-decides nothing.**

They are separate because the destination is a folder the user picked, and the
filename collision above means nothing may be overwritten before someone has seen
what would be overwritten. The plan is frozen because it crosses two thread
boundaries — the scan worker builds it, the view model displays it, the apply
worker executes it — and, more importantly, because **the plan the user confirms
is the exact plan that runs.**

### The cheap comparison, and why it is not hashing

The obvious design is to hash a shard folder and only hash the tracks inside when
the folder digests disagree. **It does not work:** there is no way to hash a
folder except by hashing every file in it, so the outer tier costs exactly what
the inner tier costs and saves nothing.

What *is* genuinely cheap is `os.scandir()`, which reports size and modification
time straight off the directory entry. Combined with the manifest:

| Condition | Result | Hashes |
|---|---|---|
| absent from the backup | ADD | 0 |
| manifest agrees with both sides | skip | 0 |
| sizes differ | UPDATE | 0 |
| sizes match, anything else disagrees | hash both | 2 |
| absent from the vault | EXTRA | 0 |

**So adding 50 tracks to a library of 1000 costs two directory walks and no
hashing whatsoever.** Hashing happens only where the cheap signals genuinely
cannot settle the question — which is the case that matters, because a track
whose metadata was retagged keeps its size and gains a new mtime.

### The manifest, and why both sides are recorded

`<backup>/.data/backup.json` records, **per file, the size and modification time
of both sides** plus the content digest, as of the last successful sync.

Why not simply compare the two files directly:

> **It compares like with like.** Modification times do not survive a copy onto
> another filesystem cleanly — FAT32 stores them to two-second granularity, and
> some drives round. Comparing the source against the backup copy directly would
> report differences that are not differences. Recording what each side actually
> reported at the last sync, and comparing each side against its own recorded
> value, sidesteps that entirely: the numbers being compared came from the same
> filesystem both times.

> **The backup side is recorded too**, so a file edited directly on the backup
> drive is noticed rather than trusted.

Both comparisons are **exact**, deliberately. Allowing a tolerance — the obvious
move, and the one this originally made — is actively harmful:

> a two-second window means a track retagged within two seconds of a backup
> matches its recorded mtime, is skipped, and then goes on being skipped forever,
> because the recorded value never stops matching. A tolerance can only ever hide
> a real change. Being too strict costs one needless hash; being too loose loses
> data.

A missing or corrupt manifest is **not an error**: it degrades to hashing
everything, which is slower but correct, and the dialog says so.

Per-file values are four-element arrays rather than objects. At the 65 536-track
ceiling that is roughly a 4 MB file instead of a 13 MB one, and it is rewritten
at the end of every run.

### Writing

Two rules shape `apply.py`:

**Nothing half-written is ever visible.** Every file is built at a `.part` path
and moved into place with `os.replace()`. A cancel, a crash or a drive pulled out
mid-run leaves the backup holding only finished files, and the next run sweeps
stray `.part`s.

**The databases are written last.**

> Writing `tracks.db` first and then copying audio means an interruption leaves a
> backup whose database confidently describes tracks whose files were never
> written — broken in the silent way, and nothing later notices or repairs it.
> Copying audio first and the database last means an interruption leaves audio
> the database has not caught up with, which is harmless: the files are inert,
> and the next sync writes the database that names them.

Deletions sit between the two, and only happen when the user asked for them on
this particular run — they are the one irreversible thing here, which is why
`delete_extras` is chosen per run rather than remembered in settings.

`copy_and_hash()` hashes as the bytes pass through rather than reading the file
twice, which on a USB 2 drive is the difference between a five-minute sync and a
ten-minute one.

`CONSECUTIVE_FAILURE_LIMIT` stops a run that is failing every file — a full disk,
a disconnected drive — rather than grinding through a thousand more.

### Copying a database that is open

Both databases run WAL, under which committed transactions live in a `-wal`
sidecar until something checkpoints them. Copying `tracks.db` as a file produces
a database missing every recent write, or a torn one:

> It would look fine. It would open. It would be wrong, and nothing would say so.

`snapshot_database()` uses `sqlite3.Connection.backup()`, which copies page by
page while holding the right locks. Three details beyond calling it:

- the destination is switched to `journal_mode=DELETE` before closing, so the
  snapshot is one self-contained file rather than a database plus sidecars;
- any stale `-wal`/`-shm` left beside the destination by an earlier run is
  removed — left there, SQLite would treat the old WAL as belonging to the new
  database and recover it over the top, **turning a good backup into a corrupt
  one at the moment it is opened**;
- the write goes to a `.part` and is renamed into place.

---

## What is in scope

`layout.py` decides what a backup covers, and it is split out from the scan
because the writer needs the same answers.

```
<vault>/mix/<shard>/<ID>.opus      the audio
<vault>/bt/<shard>/<ID>.opus       instrumentals
<vault>/.data/tracks.db            the library
<vault>/.data/activity.db          the listening history
<vault>/.data/covers.db            the thumbnail cache
<vault>/.data/session.json         queue, history, window state
<vault>/.data/settings.json        preferences, the app's and Nocturne's
<vault>/.data/vault.json           the vault's identity and layout version
```

Excluded always: `loudness.db`, `mpris-art/` and any folder named `.cache` (all can
be made again), and anything ending `.part`, `-wal`, `-shm` or `-journal`. `backup.json`
and `backup.lock` are the backup's own bookkeeping and are never treated as
content.

**Interfaces are out of scope, on both sides.** Versions up to 1.4.0 installed
them in `.data/gui/` and could back them up. A new backup leaves the folder out.
An older backup that holds one keeps it: a sync neither updates it nor counts it
as something to delete.

Which parts a run covers is a `BackupOptions` choice: tracks, backing tracks,
listening history.

---

## Threading

Both passes run on `QThread` workers following `own_worker()`. **Cancellation is
checked between files, not inside one:**

> A track is a few megabytes, so stopping mid-copy would buy no responsiveness —
> and a copy abandoned at a file boundary leaves a `.part` that the next run
> sweeps, while one abandoned mid-`os.replace()` has nowhere good to land.

`BackupViewModel` depends on **no service**. It works off the filesystem and
takes its own consistent snapshot of the databases, so it neither needs nor may
borrow the shared session — which matters because a backup runs for minutes.

`shutdown()` is called from `persist_app_state()`, for two reasons: it writes
outside the vault, and it holds `backup.lock` inside the backup that nothing else
will clear.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| Nothing is written before the user sees the plan | The scan/apply split | A sync into the wrong folder overwrites song for song |
| The plan that runs is the plan that was confirmed | `BackupPlan` being frozen | The dialog stops meaning anything |
| A mismatched vault id is **refused**, not warned about | `check_identity()` | See above |
| Manifest comparisons are exact | `Manifest.is_unchanged()` | A file retagged near a backup is skipped forever |
| Databases are written last | `apply_plan()`'s ordering | A backup describing files that do not exist |
| Every write goes through `.part` | `_copy_one()`, `snapshot_database()` | Half-files that look finished |
| Stale `-wal` beside a snapshot is removed | `snapshot_database()` | A good backup corrupts itself when opened |
| A backup is recognised by its marker, not its name | `is_backup()` | Renaming one makes a second copy next to it |
| Deletion is opt-in per run | `BackupOptions.delete_extras` | The only irreversible action becomes a remembered default |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add something to the backup's scope | `DATA_FILES` or `selected_roots()` in `app/backup/layout.py`, and a `BackupOptions` flag if it should be optional |
| Exclude something | `EXCLUDED_DIRS`, `EXCLUDED_SUFFIXES` or `EXCLUDED_NAMES` in `app/backup/layout.py` |
| Change the comparison | `_diff()` in `app/backup/scan.py`. Read the tolerance note first — the exactness is load-bearing |
| Add a preflight check | `preflight()` in `app/backup/scan.py`, returning a warning on the plan rather than raising. `_check_separate()` and the free-space check are the patterns |
| Add a vault-level file | Follow `app/backup/identity.py`, write it atomically, and add it to `DATA_FILES` so backups carry it |
| Change the vault's layout | A new module under `app/vault/migrations/`, numbered for the version it produces, imported and listed in that package's `__init__.py`, with `VAULT_VERSION` raised in the same commit |
| Change what counts as a vault | `is_vault()` in `app/vault/vault_locator.py`. Everything else keys off it, including the backup's own validity |
| Change the backup naming | `suggested_backup_name()` and `has_generated_name()` in `app/backup/locator.py`. Recognition must stay by marker |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_backup.py` | Manifest round-trip, the diff table, identity refusal, WAL snapshotting, `.part` sweeping, and cancellation between files |
| `tests/test_vault_version.py` | The stamp, the gate, and restamping after each step |
| `tests/test_vault_migrations.py` | The migration list: contiguous from 2, sorted, no duplicates, nothing above `VAULT_VERSION`, and every module numbered for what it produces |

`tests/conftest.py`'s `isolated_library_root` fixture matters more here than
anywhere: this package writes real files, and a test without a pinned root would
write them next to the developer's actual library.
