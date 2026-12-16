# First-run vault setup

Read this if you are changing how the application finds — or asks for — the
library.

**Prerequisites:** [backup-and-vault](../03-components/backup-and-vault.md) ·
[Containers](../02-containers.md#startup-ordering).

This is the one workflow that runs **before the service registry exists.**

---

## 1. Trigger

`app/main.py`, before anything else is built:

```python
vault = ensure_vault_ready()
if vault is None:
    logger.info("No vault selected — exiting.")
    return 0
set_library_root(vault)
ensure_vault_id(vault)
```

> Locate the vault before anything else. The databases, the artwork cache and the
> installed GUI packages all live inside it, so nothing below can be built until
> it is known.

Which is also why **the setup window is built into the application** rather than
shipped in a GUI package: a GUI package is installed *inside* the vault, so it
cannot be the thing that asks for it.

---

## 2. Sequence

```mermaid
sequenceDiagram
    actor User
    participant Main as app/main.py
    participant VS as ensure_vault_ready()
    participant Cfg as kord-config.json
    participant Win as VaultSetup.qml
    participant FS as the filesystem

    Main->>VS: ensure_vault_ready()
    VS->>Cfg: get_vault_path()
    alt recorded, and the folder is a vault
        VS-->>Main: that path
    else ~/Music/venomvault exists
        VS->>Cfg: remember it
        VS-->>Main: that path
    else
        VS->>Win: run_vault_setup(initial_error)
        User->>Win: open an existing folder
        Win->>FS: resolve_vault_folder(path)
        alt the folder is a backup of a library
            Win-->>User: "this is a backup — open it anyway?"
            User->>Win: confirm or dismiss
        end
        opt create instead
            User->>Win: choose where to put it
            Win->>FS: create_vault(location)
        end
        Win-->>VS: a path, or None
        VS->>Cfg: remember it
        VS-->>Main: that path, or None → exit 0
    end
    Main->>Main: set_library_root(vault)
    Main->>FS: ensure_vault_id(vault)
```

---

## 3. Step by step

### The fallback order

`ensure_vault_ready()`:

1. **the vault recorded in `kord-config.json`**, via `configured_vault()`, which
   returns it only if the folder is still a vault;
2. **`~/Music/venomvault`, if it already exists** — which
   > adopts the library of anyone upgrading from a build that had no config;
3. **the setup window.**

Whatever is settled on is written back to the config with `remember_vault()`.

A **recorded-but-missing** vault is distinguished from a genuine first run:
`_MISSING_VAULT_MESSAGE` is passed into the window as an initial error, because
that case is worth explaining rather than silently presenting a first-run screen.

### What counts as a vault

`is_vault(path)` — the folder contains a `.data` subfolder. That is the whole
test, and everything keys off it, including whether a backup is a usable library.

`resolve_vault_folder()` accepts **either the vault itself or a folder containing
one**:

> so picking `~/Music` when the vault is `~/Music/venomvault` does the right thing
> rather than failing on a technicality.

### Creating one

`create_vault(location)` creates `location/venomvault` — unless the chosen folder
already is a vault, or is already named `venomvault`, in which case it is used
directly rather than nesting a second one inside it.

It creates the `.data` subfolder and nothing else. Both databases, the session
file and the GUI folder are created on demand by the code that owns them.

### The backup confirmation

Because a finished backup **is** a valid vault — it has a `.data/` folder —
the picker can be pointed at one by accident. `describes_a_backup()` detects
that, and `VaultSetupController` exposes `pendingBackup` so the window can ask:

- `confirmBackup()` — open it anyway. This is the whole recovery story: if the
  original drive dies you point the app at the backup and carry on. **There is no
  separate restore step and no code implementing one.**
- `dismissBackup()` — go back and pick something else.

### The layout check, before anything is opened

`check_vault(vault)` runs between `ensure_vault_ready()` and
`set_library_root()`, and it is the one place the application declines to open
something it could have opened. A vault stamped with a layout version newer than
this build understands goes **back to the picker**, carrying the reason —
`run_vault_setup()` already renders an initial error, so this needed no new
window. The loop is genuinely a loop: the user can pick another vault, and that
one is checked too.

If it passes, `migrate_vault(vault)` brings the layout forward and stamps it. An
unstamped vault is version 1 by definition and is stamped on first open.

The failure this prevents was silent: an older build opening a newer vault found
a database whose `user_version` was ahead of its own `SCHEMA_VERSION`, applied no
migrations, and then wrote into a layout it did not know. See
[ADR 0011](../decisions/0011-the-vault-carries-a-layout-version.md).

### Identity, immediately after

`ensure_vault_id(vault)` runs in `main()`, **eagerly**, not when the first backup
runs:

> An id assigned now is inherited by every copy of the vault made afterwards,
> which is what lets a backup and its source recognise each other. Two copies
> that were both made before the id existed would each invent a different one and
> then refuse to sync.

Written atomically to `<vault>/.data/vault.json`, merged into whatever is already
there — the layout stamp above was written moments earlier and must survive. See
[ADR 0004](../decisions/0004-vaults-carry-an-identity.md).

### Pinning the root

`set_library_root(vault)` pins it for the run, so every later path lookup is a
plain attribute read rather than a config file read:

```python
_library_root: Path | None = None   # resolved once per run
```

**Under test, the fallback that reads the config is a hard error** rather than a
convenience — see [Testing](../cross-cutting/testing.md#the-headless-convention).

---

## 4. The window itself

`VaultSetup.qml`, loaded by `run_vault_setup()` with its own short-lived
`QQmlApplicationEngine` — the main one does not exist yet.

`VaultSetupController` exposes: `errorMessage`, `musicFolderUrl`,
`defaultVaultPath`, `pendingBackup`, and the slots `openExisting()`,
`createNew()`, `confirmBackup()`, `dismissBackup()`, `cancel()`.

**Closing the window exits the app**, with status 0. There is no library to open,
and that is the user's decision rather than a failure.

---

## 5. Where state lands

| Where | What |
|---|---|
| `kord-config.json` | `vault_path`, and `version` |
| `<vault>/.data/` | created if new |
| `<vault>/.data/vault.json` | the id, written once |

Everything else — `tracks.db`, `covers.db`, `session.json`, `settings.json`,
`gui/nocturne/` — is
created later by whatever owns it: `DatabaseManager.from_path()`, `CoverStore`,
`SettingsStore.flush()`, `ensure_official_gui_installed()`.

---

## 6. Failure modes

| What happens | What the user sees |
|---|---|
| The config is corrupt | Treated as absent. `load_config()` returns `{}` on any error, and the worst case is being asked again |
| The recorded folder has gone | The setup window, with *"The vault recorded in your settings could not be found — it may have been moved or deleted."* |
| The chosen folder is not a vault and has no `venomvault` inside | An error in the window; nothing is recorded |
| The chosen folder is a backup | A confirmation. Opening it is legitimate — that is the recovery path |
| Creating fails (permissions, full disk) | The `OSError` message in the window |
| The window is closed | The app exits 0 |
| The config cannot be written | A warning; the app still runs, and asks again next launch |
| `applicationName` was changed from `"kord"` | **The config directory moves.** The stored path is orphaned and the user is sent back through setup with an apparently empty library — see [ADR 0005](../decisions/0005-applicationname-is-frozen.md) |

That last row is why `app/main.py` carries an explicit warning against renaming
`"kord"` to the display name.

---

## 7. Where to change what

| I want to… | Do this |
|---|---|
| Change the fallback order | `ensure_vault_ready()` in `app/vault/vault_setup.py` |
| Change what counts as a vault | `is_vault()` in `app/vault/vault_locator.py`. **Everything keys off it**, including whether a backup is openable |
| Change what a new vault contains | `create_vault()`. Keep it minimal — everything else is created on demand by its owner |
| Move where the config lives | `kord_dir()` in `app/config/kord_config.py`. Read the `applicationName` warning first |
| Add a key to the config | `save_config()` merges, so a new key is additive and older builds preserve it |
| Add something to the setup window | `VaultSetupController` and `VaultSetup.qml`. It is deliberately not a GUI package's concern |
| Support several vaults at once | A large change: `library_root()` is a module global pinned once per run, on purpose, so that every path lookup is free |

---

## 8. Tests

| File | What it pins |
|---|---|
| `tests/test_backup.py` | `is_vault()`, `is_backup()`, identity writing and reading |
| `tests/test_gui_packages.py` | That the gui folder is created under the resolved root |

`tests/conftest.py`'s `isolated_library_root` fixture is the test-side
counterpart of this whole workflow: it pins a throwaway root for every test, and
`KROMA_TESTING=1` turns the config fallback into a hard error so an unset root can
never quietly resolve to the developer's real music library.
