# Versioning

Read this before adding a version number to anything, or when you are trying to
work out which of the existing ones you are looking at.

**Prerequisites:** none.

---

## Two kinds, and only two

Every version in Kroma Player is one of these. Which one it is determines its
type, how it is compared, and whether it can stop something from loading.

| | Identity | Contract |
|---|---|---|
| Shape | semver string — `"1.0.1"` | monotonic integer — `2` |
| Answers | "which release is this" | "what can this be read by" |
| Compared | ordered, for display and upgrade ordering | against a supported range |
| Gates anything | **never** | **always** |
| Examples | `APP_VERSION`, a plugin's `version` | everything in the table below |

**Contract rule.** The producer stamps exactly one integer into the artifact.
The consumer declares the range it supports, `[MIN_X, X]`. They are compatible
iff `MIN_X <= stamped <= X`. The plugin API supports one value and has no `MIN`.

- **Never renumber a released value.** Something in the wild has recorded it.
- **`MIN_X` rises only** when supporting the older contract genuinely becomes
  impossible — not when it becomes inconvenient.
- Purely additive changes do not bump anything. A consumer that ignores a new
  field is not broken by it.

The backend is the single authority. `app/versions.py` declares the
cross-cutting versions and `version_report()` gathers the rest.

---

## Who stamps what, and who checks it

| Contract | Stamped by | Checked by | Too new → | Too old → |
|---|---|---|---|---|
| Vault layout (`vault_version` in `vault.json`) | the build that created or last migrated it | backend, at open | **refuse, return to the vault picker** | run `VAULT_MIGRATIONS`, restamp |
| DB schema (`PRAGMA user_version`) | backend | backend, at DB open | caught upstream by the vault check | migrate (`app/database/schema.py`) |
| Plugin API (`api` in `plugin.json`) | the plugin author | backend, at discovery and at install | refuse the install, or list the installed plugin and never start it: *"Made for a different version of Kroma. Install a version made for this one."* | the same |
| settings · session · config · identity · backup manifest | each writer | each reader | discard and start on defaults | the same |

The last row is deliberately blunter than the rest. `app/settings/document.py`
treats a version it does not recognise as an empty document, which is how a
format change discards the old file without a migration step — correct for
things the app rebuilds by being used, and the reason `settings.json` and
`session.json` are separate files with separate blast radii
([ADR 0009](../decisions/0009-preferences-and-session-state-are-separate-files.md)).

---

## The registry

`app/versions.py`:

```python
# Identity — semver strings, ordered comparison only
APP_VERSION            = "1.5.1"

# Contracts — monotonic ints, range checks only
PLUGIN_API_VERSION     = 15
VAULT_VERSION          = 1      MIN_VAULT_VERSION      = 1
```

**`APP_VERSION` names the most recent release.** It is bumped in the same commit
that adds `docs/changelog/v<APP_VERSION>.md`, that commit lands on `main`, and
the tag `v<APP_VERSION>` is applied to it. `.github/workflows/release.yml`
refuses a tag that breaks any part of that chain, and `tests/test_versions.py`
checks the changelog half offline. The rule stopped being bookkeeping the day
the updater started comparing this constant against the tags on GitHub: a value
that trails them offers every user an update to the version they are already
running. See [ADR 0014](../decisions/0014-kroma-updates-itself.md).

The file-format versions stay in the modules that read and write those files:
`SCHEMA_VERSION`, `SESSION_VERSION`, `SETTINGS_VERSION`, `CONFIG_VERSION`,
`IDENTITY_VERSION`, `MANIFEST_VERSION`. That is where a
format change is made, so it is where forgetting to bump one would be noticed.
`version_report()` gathers all of them into one mapping for diagnostics and for
the backup manifest.

---

## Plugins have one number

`PLUGIN_API_VERSION` covers everything in `docs/PLUGIN_API.md`: the manifest, the
messages, the rows and the package. A plugin's `api` has to **equal** it, and is
checked before the rest of the manifest is read.

It moves only when existing plugins would stop working. A plugin refused for a
change it was never part of is a feature gone for nothing, so adding something new
does not move it. `tests/test_versions.py` pins it.

A compiled plugin also needs a build for the Python that Kroma ships, `RELEASE_PYTHON`, and
for its Qt. That is no version of the plugin's: the same one is built again. See
[Packages](../03-components/plugins.md#packages).

Up to 1.5.0 there was a range, and a second number for the `.kpp` file. Both went
when the plugin system was rebuilt: every plugin had to change then anyway, and one
number that must match needs no code for the versions in between.

---

## What has no version

**The interface and the view models it calls.** They ship together and change in
the same commit, so there is no range to check. Up to 1.4.0 they did have one:
the GUI API reached 18, and a compiled interface had a format number.
[ADR 0017](../decisions/0017-kroma-ships-one-interface.md) says why both are
gone. Their old numbers still appear in release notes and in older decisions.

One trace is left. A plugin's API level was once the same number as the GUI
API's, which is why it starts at 13.

---

## Two numbers in one file

`vault.json` carries both, and they are the easiest pair here to confuse:

```json
{ "version": 1, "vault_id": "…", "created_at": "…",
  "vault_version": 1, "last_opened_by": "1.0.1" }
```

- `version` — the format of **this document**. Owned by
  `app/backup/identity.py`, and it changes when the keys in this file change.
- `vault_version` — the layout of **the whole vault around it**. Owned by
  `app/vault/vault_version.py`, and it changes when the arrangement of folders
  and files inside the vault changes.

---

## The vault gate

The one contract that refuses rather than degrades. `check_vault()` runs between
`ensure_vault_ready()` and `set_library_root()`:

```python
vault = ensure_vault_ready()
while vault is not None:
    problem = check_vault(vault)
    if not problem:
        break
    vault = run_vault_setup(problem)      # the picker, with the reason shown
    ...
migrate_vault(vault)
set_library_root(vault)
```

A vault stamped newer than this build is not opened, because an older build
cannot be taught what a newer layout means and it would write into it either
way. The gap it closes was silent: the database's `user_version` was ahead of
`SCHEMA_VERSION`, so `migrate()` found nothing to apply and returned happily,
and the app then ran against columns and files it knew nothing about.

An unstamped vault is version 1 by definition — stamping began at 1, so a vault
that predates it is a vault at the layout that existed before it — and
`migrate_vault()` stamps it on first open.

`VAULT_MIGRATIONS` mirrors `MIGRATIONS` in `app/database/schema.py` deliberately,
down to restamping after each step so an interrupted upgrade lands on the last
version that fully applied. The two are the same problem at different scales. The
list itself lives in `app/vault/migrations/`, one module per step, numbered for
the layout version it produces — see
[backup-and-vault](../03-components/backup-and-vault.md).

**`VAULT_VERSION` may only rise in a release whose changelog says so in its
highlights.** Migrating is a one-way door: afterwards `check_vault()` refuses the
vault to every older build, with a message telling the user to update — which is
no help to somebody who was trying to go back. The updater warns before an update
that carries a migration (`updatesVM.willMigrate`, read from the release's
`release.json`), and it can only warn about what the release announced. A silent
bump is a silent one-way door. See
[ADR 0014](../decisions/0014-kroma-updates-itself.md).

See [ADR 0011](../decisions/0011-the-vault-carries-a-layout-version.md).

---

## Adding a version

| I am… | Do this |
|---|---|
| Adding a field to an artifact | Nothing. Additive changes do not bump a contract |
| Removing or renaming something a consumer reads | Bump that contract's current version. Leave its `MIN` alone unless you are also dropping support |
| Changing the vault's layout | Append a `VaultMigration` and raise `VAULT_VERSION` to match |
| Changing the database schema | Append a `Migration` in `app/database/schema.py`; `SCHEMA_VERSION` follows the last entry |
| Changing a JSON document's shape | Bump that module's own `*_VERSION`. Readers discard what they do not recognise, so check that losing the file is acceptable |
| Adding a whole new versioned artifact | Declare `X` and `MIN_X` in `app/versions.py` if it crosses module boundaries, add it to `version_report()`, and add a row to the table above |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_versions.py` | Every contract range is non-empty; `version_report()` names every version |
| `tests/test_vault_version.py` | Unstamped reads as 1 and gets stamped; a newer vault is refused with a reason; a current vault is not re-migrated; each migration is stamped as it lands |
| `tests/test_plugin_manifest.py`, `tests/test_plugin_install.py`, `tests/test_plugin_process.py` | A plugin with any other `api` is refused, and one already installed is listed with the reason |

---

## See also

- [ADR 0017](../decisions/0017-kroma-ships-one-interface.md) — why the interface has no version of its own
- [ADR 0011](../decisions/0011-the-vault-carries-a-layout-version.md) — why the vault refuses rather than degrades
- [persistence](persistence.md) — what is written where
- [degradation](degradation.md) — the general rule these contracts are an exception to
