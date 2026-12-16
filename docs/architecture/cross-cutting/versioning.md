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
| Examples | `APP_VERSION`, a GUI's `gui.json` `version` | everything in the table below |

**Contract rule.** The producer stamps exactly one integer into the artifact.
The consumer declares the range it supports, `[MIN_X, X]`. They are compatible
iff `MIN_X <= stamped <= X`.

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
| GUI API (`api_version` in `gui.json`) | the GUI author | backend, at resolve | skip the GUI: *"needs GUI API v3, this build provides v2 — update Kroma Player"* | skip the GUI: *"targets v1, no longer supported"* |
| Vault layout (`vault_version` in `vault.json`) | the build that created or last migrated it | backend, at open | **refuse, return to the vault picker** | run `VAULT_MIGRATIONS`, restamp |
| DB schema (`PRAGMA user_version`) | backend | backend, at DB open | caught upstream by the vault check | migrate (`app/database/schema.py`) |
| `.kpi` format (`format` in `build.json`) | the compiler | backend, at inspect | skip: *"built by a newer Kroma Player"* | skip: *"rebuild it"* |
| Plugin API (`api` in `plugin.json`) | the plugin author | backend, at discovery and at install | list the plugin with the reason, never start it: *"needs plugin API level 14 … — update Kroma Player"* | the same: *"targets plugin API level 12, which this build no longer supports"* |
| `.kpp` format (`format` in `kpp.json`) | the plugin's build script | backend, before extracting | refuse the install: *"newer than this build reads — update Kroma Player"* | refuse the install |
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
APP_VERSION            = "1.2.0"

# Contracts — monotonic ints, range checks only
GUI_API_VERSION        = 15     MIN_GUI_API_VERSION    = 15
PLUGIN_API_VERSION     = 14     MIN_PLUGIN_API_VERSION = 13
VAULT_VERSION          = 1      MIN_VAULT_VERSION      = 1
KPI_FORMAT_VERSION     = 1      MIN_KPI_FORMAT_VERSION = 1
KPP_FORMAT_VERSION     = 1      MIN_KPP_FORMAT_VERSION = 1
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

## Two clocks, one package

A GUI's `version` and its `api_version` move independently, and that is the
point of having both.

- Nocturne 2.38.0 → 2.39.0 — new views, fixes, restyling — leaves
  `api_version: 2` alone. Its `build_id` changes, so it gets installed; nothing
  about compatibility is re-decided.
- `api_version` bumps **only** when a GUI starts depending on a backend contract
  that did not exist before. That is the GUI declaring a new *floor*, not
  announcing a release.
- `GUI_API_VERSION` **must** rise when the backend removes or renames something
  in `CONTEXT_PROPERTIES` (`app/main.py`), drops a model role name, or changes a
  slot signature. In practice it also rises on a purely additive change, and the
  distinction is worth being precise about: it is not the addition that moves the
  ceiling, it is the *official GUI depending on it*. A GUI cannot declare a floor
  the backend has not reached, so Nocturne shipping `api_version: 11` requires
  `GUI_API_VERSION >= 11`. Every bump from 3 to 12 was of that shape, and
  `MIN_GUI_API_VERSION` stayed at 2 throughout, which is what kept those
  additions compatible: a GUI stamped 2 still loaded against a backend at 12.
- **13 was the first removal, and the floor rose with it.** Everything online
  moved into plugins ([ADR 0015](../decisions/0015-online-features-are-out-of-process-plugins.md)),
  and every member that named one service went too — `downloadsVM`, the
  `youtubeId` roles, the YouTube slots on the editors. A GUI stamped 12 binds to
  names that no longer exist, so `MIN_GUI_API_VERSION` is 13 as well: there is
  no older contract left for it to keep working against. The comment above
  `GUI_API_VERSION` lists what went and what replaced it.

Net effect: a frontend can ship indefinitely without touching its API version,
and it is loadable exactly while
`MIN_GUI_API_VERSION <= api_version <= GUI_API_VERSION`.

**Plugins have their own level.** `PLUGIN_API_VERSION` and
`MIN_PLUGIN_API_VERSION` were once aliases of the GUI pair, on the argument that
a plugin's slots and a GUI's members are one surface seen from two sides. The
search rework at GUI API 15 showed the cost: it removed members a GUI binds and
left the plugin protocol exactly as it was, and as aliases the bump would have
refused every installed plugin for a change none of them is part of. So the
pairs move separately, and the plugin pair moves only when the protocol in
`docs/PLUGIN_API.md` does. `tests/test_versions.py` pins the plugin minimum. A
plugin declares the level it was written against as `api` in its manifest;
`initialize` tells it the level it is running under. The container a plugin arrives in, `.kpp`, has a
format number of its own — `KPP_FORMAT_VERSION`, checked by
`app/plugins/installer.py` before anything is extracted — for the same reason a
`.kpi` does: the zip's layout and the code inside it change on different clocks.

**Neither of them decides whether an installed bundle is replaced.** That is
`build_id`, a digest of the source — see
[gui-package](../03-components/gui-package.md#the-build-id). A version string
would have made a rebuilt-but-unbumped GUI invisible to the installer, which is
exactly the case a developer hits every time they edit a QML file.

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
that carries a migration (`updatesVM.willMigrateVault`, read from the release's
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
| `tests/test_versions.py` | Every contract range is non-empty; a GUI at each edge of the GUI API range gets the right verdict and message; `version_report()` names every version |
| `tests/test_vault_version.py` | Unstamped reads as 1 and gets stamped; a newer vault is refused with a reason; a current vault is not re-migrated; each migration is stamped as it lands |
| `tests/test_gui_bundle.py` | A `.kpi` from the future is rejected readably |
| `tests/test_plugin_manifest.py`, `tests/test_plugin_install.py` | A plugin at each edge of the API range, and a `.kpp` from the future, refused with a reason |

---

## See also

- [ADR 0010](../decisions/0010-guis-ship-as-compiled-kpi-bundles.md) — why a GUI is one compiled file
- [ADR 0011](../decisions/0011-the-vault-carries-a-layout-version.md) — why the vault refuses rather than degrades
- [persistence](persistence.md) — what is written where
- [degradation](degradation.md) — the general rule these contracts are an exception to
