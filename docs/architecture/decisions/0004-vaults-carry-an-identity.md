# 0004. Vaults carry an identity, so a mismatched backup is refused

**Status:** Accepted · **Date:** 2025-08
**Affects:** `app/backup/identity.py`, `app/backup/scan.py`,
`app/viewmodels/backup_view_model.py`, `app/main.py`

---

## Context

Every audio file in a vault is named by its track id and nothing else:

```
mix/0001-0100/0042.opus
```

There is no artist in the path, no album, no title. That is deliberate — it makes
the library rename-safe and the paths a pure function of the id — and it has one
large consequence:

> `mix/0001-0100/0042.opus` exists in **every** vault that has ever held 66
> tracks. Two unrelated libraries collide from top to bottom.

The backup feature copies a vault into a folder the user picked. If that folder
happens to be someone else's library — a shared drive, a wrong click, a second
vault the same user made deliberately — a sync would overwrite it **song for
song, with nothing looking wrong.** Every filename would match. Every copy would
succeed. The result would be one library's metadata describing another library's
audio.

Nothing about that failure is visible at the moment it happens.

---

## Decision

**A vault carries an id of its own:**

```
<vault>/.data/vault.json   {"version": 1, "vault_id": "…", "created_at": …}
```

*(Since [ADR 0011](0011-the-vault-carries-a-layout-version.md) the same file also
carries `vault_version` and `last_opened_by`. The identity decision below is
unaffected — they are different questions sharing a document.)*

- Written by `ensure_vault_id()` from `app/main.py`, **eagerly at startup**, not
  when the first backup runs.
- A backup records the id it was made from.
- **A mismatch is refused, not warned about**: `canConfirm` is false, and the
  user must explicitly set `overrideMismatch` to proceed.
- **Copying a vault copies its id**, which is what makes a copy recognisable as
  the same library.

---

## Consequences

**Refusal rather than a warning, and the difference is the whole point.** A
warning about an irreversible, invisible, total data loss is not a safety
measure. `identityMismatch` blocks confirmation.

**Eager assignment is load-bearing.** From `app/main.py`:

> An id assigned now is inherited by every copy of the vault made afterwards,
> which is what lets a backup and its source recognise each other. Two copies
> that were both made before the id existed would each invent a different one and
> then refuse to sync.

Assigning it lazily at first backup would mean the vault and the copy someone
made last month can never agree.

**Two copies of one vault legitimately share an id.** That is not a collision —
it is precisely what makes them the same library rather than two libraries that
happen to look alike.

**A third verdict was needed.** `Identity` has `match`, `mismatch` and
`unverified` — the last for a new folder, or one made before ids existed. Treating
"unknown" as "mismatch" would refuse every first backup; treating it as "match"
would defeat the point. It is surfaced as a warning the user can proceed past.

**It is a file, not a column.** `app/backup/identity.py` is explicit that the
original reason has lapsed and the file is still right:

> When this was written `app.database.schema` was `create_all()` and nothing
> else, so a new column could not reach a database that already existed; there is
> a migration step now, so the constraint has lifted, but the file is still the
> better home. **The id has to be readable *before* deciding whether a folder is
> a library worth opening** — which is exactly the moment its database has not
> been opened yet.

**Written atomically.** `write_json_atomic()`, because a torn `vault.json` would
make a library unrecognisable to its own backups.

**Recognition is by marker, not by name.** The same reasoning gives a backup
`.data/backup.json` rather than trusting the `venombackup_` prefix — so renaming
one to `venombackup_offsite` is fine and syncing to it a month later updates it
in place.

---

## Alternatives considered

**Put the artist and title in the path.** Would make collisions unlikely rather
than certain — and would make the library rename-unsafe, break the pure
id→path function every part of the app relies on, and reintroduce every filename
portability problem `app/exporter/naming.py` exists to solve.

**Warn instead of refusing.** A warning about total, silent, irreversible data
loss is not proportionate to the failure.

**Compare content instead of identity.** A new backup is legitimately empty, so
"the contents differ" cannot distinguish "your backup, out of date" from
"someone else's library". Only a stable id can.

**Store the id in `tracks.db`.** See above: it has to be readable before the
database is opened.

**Refuse without an override.** Rejected — a user restoring from a backup made
before ids existed, or deliberately re-pointing a backup, has a legitimate reason.
The override is explicit and per run.

---

## See also

- [backup-and-vault](../03-components/backup-and-vault.md)
- [back-up-the-vault](../04-workflows/back-up-the-vault.md)
- [Persistence](../cross-cutting/persistence.md#vaultjson--identity)
