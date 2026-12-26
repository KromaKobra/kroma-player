# 0005. `applicationName` is frozen at `"kord"`

**Status:** Accepted · **Date:** 2025-07
**Affects:** `app/main.py`, `app/config/kord_config.py`, `packaging/`

---

## Context

The application is called **Kroma Player**. Its Qt application name is `"kord"`,
which is not the display name and looks like something nobody got round to
changing.

It is not. `kord_dir()` in `app/config/kord_config.py` derives the per-user
configuration directory from `QGuiApplication.applicationName()`:

| Platform | Path |
|---|---|
| Windows | `%APPDATA%\kord\kord-config.json` |
| macOS | `~/Library/Application Support/kord/kord-config.json` |
| Linux | `~/.config/kord/kord-config.json` |

That file holds **the one thing that cannot live inside the vault: where the
vault is.** Everything else the application writes lives inside the library
folder, which is what makes it portable.

---

## Decision

**`app.setApplicationName("kord")` is frozen.** The human-readable name is set
independently, in three other places:

| Where | What it sets |
|---|---|
| `packaging/kroma-player.desktop` | the launcher entry |
| `app.setDesktopFileName(DESKTOP_FILE_NAME)` | the Wayland `app_id`, and how Qt resolves the themed icon |
| `PULSE_PROP_OVERRIDE` in `_announce_audio_identity()` | what the mixer and volume OSD show |

`app/main.py` carries an explicit warning above the call.

---

## Consequences

**Renaming it orphans every existing library.** The config directory moves, the
recorded `vault_path` is not found, and the user is sent back through vault setup
**with an apparently empty library.** Their music is still there; the app simply
no longer knows where.

That failure is quiet, total from the user's point of view, and looks like data
loss.

**`PULSE_PROP_OVERRIDE` rather than `PULSE_PROP` follows from this.** Qt
Multimedia sets `application.name` itself, from `applicationName()`, so with
plain `PULSE_PROP` the audio stream would come out labelled **"kord"** in the
mixer. The `_OVERRIDE` variant wins over what the client sets; the plain one only
supplies defaults the client may replace.

**Three names have to agree**, and none of them is `applicationName`: the desktop
entry basename, the Wayland `app_id`, and what MPRIS advertises as
`DesktopEntry`. The shell matches them up to find the app's icon, so
`DESKTOP_FILE_NAME` in `app/application.py` is all three.

**`kord_dir()` reads the live value rather than a constant**, so it always agrees
with what was actually passed to Qt, and falls back to the literal `"kord"` for
contexts with no `QGuiApplication` — tests and tooling.

**If it ever must change**, the change is a migration, not a rename: read the old
directory, write the new one, and keep reading the old one for several releases.
Nothing in the codebase does that today.

---

## Alternatives considered

**Rename it to `"kroma-player"` and accept the break.** Every existing user
re-selects their vault. Recoverable, but it looks exactly like the app lost their
library, and it is a support cost paid forever for a name nobody sees.

**Derive the config directory from a constant instead of `applicationName()`.**
This would decouple them and make the rename safe — and it introduces a second
place the name can be wrong, silently. Reading the live value means the directory
always matches what Qt was told. If the rename ever happens, this is the change
to make *first*, in a release before it.

**Store the vault path inside the vault.** Impossible by construction; that is
the whole reason this file exists.

**Use `QStandardPaths` with the organisation name instead.** Same class of
coupling with an extra layer, and `organizationName` is `"kroma"` — so nothing
would be gained and the same warning would be needed on a different line.

---

## See also

- [Persistence](../cross-cutting/persistence.md#kord-configjson--the-one-file-outside-the-vault)
- [first-run-vault-setup](../04-workflows/first-run-vault-setup.md)
- [system-integration](../03-components/system-integration.md#the-audio-identity)
