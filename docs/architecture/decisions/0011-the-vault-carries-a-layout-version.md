# 0011. The vault carries a layout version, and a newer one is refused

**Status:** Accepted · **Date:** 2026-09
**Affects:** `app/versions.py`, `app/vault/vault_version.py`, `app/backup/identity.py`, `app/backup/manifest.py`, `app/main.py`

---

## Context

A vault is a folder with a shape: `.data/tracks.db`, `.data/covers.db`,
`.data/gui/*.kpi`, `mix/<shard>/<id>.opus`, and a handful of JSON documents.
Every piece of it carried a version except the arrangement itself.

- the database had `PRAGMA user_version` and a migration ladder;
- `settings.json`, `session.json`, `vault.json`, `backup.json` and the kord
  config each had their own `version` key;
- but nothing said which *layout* the folder was.

That gap had a consequence, and it was silent. A build opening a vault written
by a newer build found a database whose `user_version` was **ahead** of its own
`SCHEMA_VERSION`. `migrate()` looked for pending migrations, found none — they
were in the future — and returned successfully. The application then ran against
columns it did not know about and files it did not expect, writing as it went.

The trigger is ordinary: two machines sharing a vault over a synced folder or an
external drive, one of them updated and the other not. Vaults are explicitly
portable — that is the point of them ([ADR 0004](0004-vaults-carry-an-identity.md))
— so this is a case the design invites.

---

## Decision

**The vault stamps its layout version in `vault.json`, it is checked before the
vault is opened, and a vault newer than this build refuses to open.**

```json
{ "version": 1, "vault_id": "…", "vault_version": 1, "last_opened_by": "1.0.1" }
```

- `check_vault()` runs between `ensure_vault_ready()` and `set_library_root()`.
  A vault out of range sends the user **back to the picker** with the reason
  shown — `run_vault_setup()` already renders an initial error, so this needed no
  new UI.
- `migrate_vault()` runs `VAULT_MIGRATIONS` and restamps after each step, so an
  interrupted upgrade lands on the last version that fully applied.
- An unstamped vault is version 1 **by definition** and is stamped on first open.
- The backup manifest records `vault_version` alongside `app_version`.

---

## Consequences

**The dangerous case now stops instead of proceeding.** It is the only contract
in the system that refuses rather than degrading — see
[degradation](../cross-cutting/degradation.md) — and it earns the exception,
because the alternative is not a broken window but a damaged library.

**`vault.json` now carries two version numbers that mean different things.**
`version` is the format of that document; `vault_version` is the layout of the
vault around it. Confusing them is the easiest mistake available here, so both
`app/versions.py` and `app/backup/identity.py` say so explicitly.

**The vault says what last wrote it.** `last_opened_by` costs a write only when
the application version actually moves, and it is the first thing worth knowing
when a vault turns up on another machine behaving oddly.

**There is a second migration ladder to keep in step.** `VAULT_MIGRATIONS` is
deliberately shaped like `MIGRATIONS` in `app/database/schema.py`: same
dataclass, same restamp-per-step discipline, same "never renumber a released
one" rule. Two ladders is a cost; two ladders that read identically is a small
one.

**A schema bump alone still does not gate anything.** The database check is
unchanged and stays where it is. The vault check sits in front of it, which is
what makes the ahead-of-us database unreachable rather than merely detected.

---

## Alternatives considered

**Refuse on `user_version > SCHEMA_VERSION` and nothing else.** Fixes the
specific bug in one line, and only that bug. It says nothing about a vault whose
*folder layout* changed — a renamed directory, a moved cache, a new required
file — which is a change the database cannot see.

**Open it read-only instead of refusing.** Attractive, and much more work than it
sounds: every write path in the application would need a mode to be off in, and a
music player that cannot import, retag, download or update play counts is not
usefully open. The picker is one click.

**Warn and continue.** The failure it is warning about is data loss in a library
somebody has spent years building, and a warning at startup is read once and
dismissed forever.

**Derive the layout version from `APP_VERSION`.** Ties two things that move at
different rates: most releases change nothing about the vault, and a release that
did would have to be remembered rather than declared. A contract version is
declared exactly when the contract changes.

---

## See also

- [versioning](../cross-cutting/versioning.md) — the two rules and the full matrix
- [backup-and-vault](../03-components/backup-and-vault.md) — what a vault is
- [ADR 0004](0004-vaults-carry-an-identity.md) — the other thing `vault.json` holds
- [ADR 0010](0010-guis-ship-as-compiled-kpi-bundles.md) — the other half of this change, since superseded
