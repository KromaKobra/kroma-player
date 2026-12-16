# Plugins, explained simply

Read this if you want to understand what installing, enabling, and removing a Kroma Player plugin actually does.

**Prerequisites:** none.

**Implementation reviewed:** commit `c2766f3`, on 2026-10-10. File references below are relative to the repository root. Its plugin API is **13** and its `.kpp` package format is **1**.

## What is a plugin?

Kroma Player is a desktop music player and library manager. Your music, library database, and preferences live in a folder called a **vault**.

A plugin adds capabilities such as searching an online catalogue, identifying a song, fetching artwork, or downloading audio. It has two main parts:

- **A description:** `plugin.json` tells Kroma its name, capabilities, settings, and menu entries. This file is called the *manifest*.
- **A small program:** Python code that Kroma starts when it needs an answer from the plugin.

Think of the plugin as a helper Kroma can ask for information or files. Kroma displays the results and handles the normal library changes itself.

```mermaid
flowchart LR
    user["You<br/><i>choose a feature</i>"]
    core["Kroma Player<br/><i>manages the library and interface</i>"]
    plugin["Plugin<br/><i>a separate helper program</i>"]
    vault[("Your vault<br/><i>music and library data</i>")]
    user --> core
    core -->|"Ask for information or audio"| plugin
    plugin -->|"Return results or a temporary file"| core
    core -->|"Save accepted results"| vault
```

This diagram shows the intended workflow. It is **not a security boundary**: plugins run with your operating-system permissions. The security section explains that distinction.

## What happens when I install a `.kpp` file?

A `.kpp` is a ZIP archive with a different extension. It contains the plugin's files plus a small package record named `kpp.json`.

For example, the contents of `example-music.kpp` might be:

```text
example-music.kpp
├── kpp.json                 Package format information
├── plugin.json              Plugin ID, version, capabilities, and settings
├── main.py                  Plugin's program
├── agreement.md             Optional terms
├── icons/
│   └── source.svg
└── lib/                     Optional bundled Python dependencies
    └── some_package/
```

These files must be at the archive root as shown. An extra enclosing `example-music/` folder would hide the required manifest from the installer.

### The installation steps

1. In **Settings → Plugins → Install from file…**, you choose the package.
2. Kroma reads the archive and manifest without running the plugin backend. It checks the package format, file names, size limits, and manifest structure.
3. A confirmation screen shows the name, author, version, declared activities, required programs, and whether it replaces an installed version. These are the package author's claims, not verified publisher information.
4. After confirmation, Kroma extracts the files into a temporary staging folder beside the installed plugins.
5. It removes `kpp.json` from the extracted copy. That record is for the package reader; it is not needed to run the plugin.
6. It checks the extracted manifest and that the named backend and agreement files exist.
7. If this replaces an existing plugin, Kroma stops its running process, moves the old folder aside, and moves the new folder into place.
8. After a successful replacement, it deletes the old folder and refreshes the plugin list.

**The original `.kpp` stays where you selected it.** Kroma reads and extracts it; it does not move or delete your download. You can delete that archive afterward without uninstalling the plugin, or keep it for reinstalling later.

### Where does it go?

Installed code goes in the current user's Kroma configuration folder, beside `kord-config.json`. Despite the app's name, this folder is called `kord`.

| Operating system | Installed plugin folder |
|---|---|
| Linux | `~/.config/kord/plugins/<plugin-id>/` |
| Linux with `XDG_CONFIG_HOME` set | `$XDG_CONFIG_HOME/kord/plugins/<plugin-id>/` |
| Windows | `%APPDATA%\kord\plugins\<plugin-id>\` |
| macOS | `~/Library/Application Support/kord/plugins/<plugin-id>/` |

This is per user on that computer. It is not inside the application executable, the source checkout, or the vault.

The permanent folder name comes from the `id` in **`plugin.json`**, such as `example.music`. Renaming the downloaded `.kpp` does not change the plugin's identity.

After installation, and later use, the layout looks like this:

```text
<Kroma configuration folder>/
├── kord-config.json
├── plugins/
│   └── example.music/
│       ├── plugin.json
│       ├── main.py
│       ├── agreement.md
│       ├── icons/
│       │   └── source.svg
│       └── lib/
│           └── some_package/
└── plugin-data/
    └── example.music/       Created when needed; caches, cookies, etc.

<your vault>/
└── .data/
    └── settings.json        Remembers enabled state, settings, and agreement
```

The internal folders are preserved. Files are **not flattened**, mixed into other plugins, or copied into Kroma's own code. Only the extracted `kpp.json` is deliberately removed.

Temporary downloads and artwork use separate request folders under the system temporary directory, beneath `kroma-plugins-<Kroma-process-id>/`. Kroma normally removes request folders afterward and sweeps stale process folders on startup.

### What does installation check?

It rejects unsafe archive paths, symbolic links, duplicate entry names including case-only duplicates, malformed manifests, and unsupported package formats. Limits are 10,000 files, 256 MiB per file, and 512 MiB total uncompressed file data.

The current Settings interface also blocks installation of a plugin with an incompatible API version. If an incompatible plugin is already present on disk, discovery lists it with a reason and does not make it usable.

These checks catch bad packages and common extraction attacks. They do not inspect the Python program for malicious behavior or authenticate its author.

## Exactly what happens to the code?

**Installation copies plugin code into its own folder. It does not rewrite Kroma Player.**

| Part | What changes? |
|---|---|
| Kroma's Python files, executable, and GUI files | The plugin installer does not modify them. |
| The plugin's files | Extracted into its own folder, retaining their contents and relative layout. |
| An older copy with the same plugin ID | Its whole code folder is replaced. Files absent from the new package do not survive there. |
| Python dependencies | Packages already bundled under the plugin's `lib/` are extracted with it. The installer does not run `pip`. |
| Plugin preferences | Enabling, agreement, and setting changes are stored separately in the vault. Installation preserves existing preferences. |
| Library data and audio files | Installation itself does not change them. Later import, identify, refresh, or download operations can change them through Kroma. |

There is no source-code patching, build step, or merging of plugin functions into Kroma's functions. Normal Python execution may later create bytecode caches, but that is different from changing the application's source.

Each plugin runs in its own Python process. From a source checkout, Kroma launches its isolated Python entry point; packaged releases use the supplied `kroma-plugin-host` executable. The normal import path exposes the standard library, the plugin SDK, the plugin folder, and its bundled `lib/` dependencies.

This separates plugins' normal Python dependencies. It does not make their processes unable to read other files or change their own import paths.

## Installed, enabled, active, and running are different

| Word | Meaning |
|---|---|
| **Installed** | Its code exists on this computer. |
| **Enabled** | This vault remembers that you want to use it. |
| **Active** | It is enabled, valid, compatible, has the required agreement, and is allowed in this session. Its features are available. |
| **Running** | Its helper process is currently alive. |

An active plugin can be idle with no running process. An enabled plugin can be unavailable because its code is missing, its terms changed, or Kroma is in safe mode.

**A first installation is off by default.** However, upgrading or reinstalling a known plugin preserves the vault's previous enabled state. If it was enabled and the other checks still pass, its features become available again without another toggle.

## What happens when I enable a plugin?

1. Kroma checks that it is installed and compatible.
2. If it has terms you have not accepted, Kroma shows them. Declining leaves it unavailable.
3. Kroma saves the enabled preference. Agreement is recorded as a fingerprint of the exact agreement file plus the acceptance time.
4. Kroma refreshes the available features: search sources, import entries, actions, ID fields, and provider choices.
5. **Its backend starts only when a feature needs it.** Turning the switch on does not, by itself, start the Python program.

Kroma can build menus and fields from the manifest without running the backend. Opening a declared website link or copying an ID also needs no backend call.

When a backend is first needed, Kroma starts it and sends its settings, data-folder path, resolved external-program paths, host version, and agreement status. Then it sends the actual request.

They exchange small JSON messages through private input/output pipes: effectively, “search for this” followed by “here are the results.” Plugin calls run from workers rather than blocking the main interface thread.

No app restart is normally needed to install, enable, disable, or replace a plugin.

## What happens when I disable it?

Kroma saves the disabled preference, stops using its capabilities, and asks its running process to shut down. Pending requests fail promptly. The process gets about one second to exit normally before Kroma attempts to force-stop it and its associated child processes.

The interface reacts to the change. Its search source disappears; if you were viewing that source, Browse switches back to the local library. Plugin-specific actions and ID fields disappear where no other active plugin supplies them.

**Disabling does not delete your downloaded music, metadata, saved artwork, external IDs, plugin settings, agreement, or plugin cache.** An external ID is simply a catalogue's identifier for a track, artist, or album.

Turning it on again makes the supported features available again. Its process starts afresh on the next request, so unsaved information held only in the old process's memory is gone.

### What if it was halfway through a job?

An outstanding request to that plugin is interrupted; it is not saved for automatic resumption. Completed library changes remain. If Kroma has already received the result and moved on to its own processing, disabling the plugin is not a guaranteed cancellation or rollback of that later work.

Disabling a plugin also cannot undo information it already sent to an online service.

### What if I only cancel one download?

Cancel sends a cancellation message for that request and stops Kroma waiting for it. The plugin must cooperate to stop the actual work. It does not automatically kill the entire plugin process. Disabling the plugin is the stronger stop operation.

### Does it run forever in the background?

No. Kroma stops an idle process after roughly five minutes without outstanding work; the idle check runs every 30 seconds. The plugin stays enabled and starts again when needed. Kroma also stops plugins on normal application shutdown and before applying an app update.

## What happens when plugins conflict?

There is no single “plugin conflict” dialog or universal winner. The rule depends on what overlaps.

### Two plugins offer the same feature

Settings → Plugins shows a priority section when multiple active plugins offer the same capability. You can order them separately for identification, metadata, artwork, audio, search, and import sources.

Plugins explicitly ordered by you come first. Remaining plugins follow by plugin ID in alphabetical order, not installation time.

| Overlap | What actually happens |
|---|---|
| Identify a track, artist, or album | Kroma picks the first provider that supports that type. It does not automatically ask every other provider if the chosen one fails or finds nothing. |
| Fetch metadata or an album's track list | Kroma selects the first suitable provider. There is no general automatic fallback chain. |
| Fetch audio | Kroma selects the first provider that accepts an ID on that row and the requested audio role. A failure does not automatically try the next plugin. |
| Fetch artwork through the artwork-provider chain | Providers are tried in order until one supplies usable artwork. An empty answer or handled plugin error allows the next provider to try. |
| Search sources or import entries | They coexist as separate choices. You choose the source; their results are not automatically combined. |

For example, if A and B both fetch the same kind of audio and A has priority, a failure in A can mean you need to move B above A and retry. “First priority” does **not** mean “automatic fallback for everything.”

### Two plugins use the same names or identifiers

- **Same displayed name:** their permanent plugin IDs still distinguish them.
- **Same plugin ID:** installation replaces the existing plugin. Two installed versions with that ID do not run side by side. The package's claimed ID is not authenticated, so an unrelated package claiming that ID can replace it after confirmation.
- **Same local action or source name:** Kroma prefixes it with the plugin ID. Two entries named `search` can become `example.one/search` and `example.two/search` without colliding.
- **Same external-ID declaration:** for the same entity and `provider:kind` key, the first active plugin in alphabetical plugin-ID order supplies the shared declaration used for fields, labels, and parsing. This is separate from the provider-priority setting.

A development copy selected through `KROMA_PLUGIN_DIR` takes precedence over an installed copy with the same ID. If several development locations supply that ID, later discoveries replace earlier ones.

### Two results disagree about the library

The core controls normal database writes. Routine ingestion fills missing IDs rather than replacing existing ones. A deliberate identify or edit operation can replace an ID; this protection is not a blanket ban on changes.

For a unique ID kind, Kroma refuses to assign an ID already held by another library row. Ingestion skips that conflicting write; an editor can explain which other item owns it. Instrumental-source IDs are the exception: multiple tracks can use the same instrumental source.

An empty plugin answer does not clear an existing ID. Disabling or uninstalling does not clear one either.

There is no general system for merging competing metadata field by field, explaining each field's provider, or detecting every clash in custom tag names, matching rules, external tools, or files. Separate plugin folders do not prevent every behavioral conflict.

## What can plugins do?

Through the current supported API, a plugin can:

| Capability | Plain-language example |
|---|---|
| Search sources | Add an online catalogue to Browse and return search results. |
| Identification | Suggest which recording a local file represents, or identify an artist or album. |
| Metadata | Return names, dates, catalogue IDs, and album track lists. |
| Artwork | Return image URLs or an image file for Kroma to use. |
| Audio | Fetch a recording or instrumental into a temporary folder. Kroma handles conversion, tagging, and storage. |
| Import sources | Turn a link, text input, or selected file into rows for the import workflow. |
| Catalogue ID support | Define ID fields, link parsing, tag reading, CSV columns, and optional custom ID tags written by Kroma. |
| Small interface additions | Declare search pages, settings forms, icons, and context-menu entries that open a web URL or copy text. |
| Its own working data | Keep caches, cookies, or other persistent files in its supplied data folder. |
| External services and programs | Contact services or run tools needed to answer requests, using your machine's permissions. |

**New catalogue ID kinds are supported.** The reviewed implementation stores IDs in generic tables for tracks, artists, and albums. A plugin does not need a new database column for each new catalogue.

Some older project documentation describes a fixed list of YouTube ID columns. That description is outdated for this checkout. The current manifest parser, ID storage code, and `test_any_catalogue_can_be_declared()` demonstrate the broader support.

## What can't plugins do through the supported API?

- Replace the whole interface, load arbitrary plugin-supplied QML pages, or act as a theme. GUI packages are a separate system. A plugin's “page” here is a declared search-source presentation.
- Replace the playback engine, intercept every app function, or add arbitrary new core features. There are only the supported capability types listed above.
- Add arbitrary database tables, columns, or new entity types. Custom IDs are supported for tracks, artists, and albums; that does not make the entire schema extensible.
- Turn a context-menu action into an arbitrary backend command. Current actions are website links or copied text.
- Directly call library database, vault-write, or tag-editing methods through the plugin protocol. It returns results and Kroma applies its rules.
- Hand Kroma any file path and ask it to import it as a download result. Returned audio and artwork files must resolve inside the output folder Kroma provided.
- Use the custom ID-tag declaration to overwrite reserved core tags such as the title, lyrics, or Kroma's local track ID.
- Assume that Python packages installed in your personal environment are available. Dependencies should be bundled as compatible pure-Python packages; native extensions are not a portable dependency strategy.

These are **API limits**. They are not a promise that a malicious Python program is physically prevented from doing those things outside the API.

## Is it sandboxed? Can a plugin damage or leak my files?

**It is not sandboxed. A running plugin has your user's permissions.**

A malicious or badly written plugin can read, change, or delete files your account can access, contact the network, inspect inherited environment variables, or launch other programs. That includes the vault, other plugin folders, and application files where your account has write access.

The manifest's `network`, `runs-programs`, and `files-outside-vault` declarations tell you what the author says the plugin does. They are **not enforced permission switches**. Leaving a declaration out does not remove the corresponding operating-system access.

Likewise, “Kroma does the library writes” describes the supported design. It does not mean the operating system blocks a plugin from opening the library database itself.

Separate processes help contain crashes and dependency problems. They do not prevent excessive CPU or memory use, malicious file access, or every possible application failure. Some manifest data, including parsing patterns, is also handled inside Kroma itself.

The installer currently has no publisher-signature verification. The agreement fingerprint only records which text you accepted; it does not verify the plugin code. Treat installing and enabling a plugin as trusting another desktop program.

## Updates, uninstalling, and moving computers

### How do updates work?

Install another `.kpp` with the same plugin ID. Kroma replaces the whole code folder, stops the old process, and reloads the manifest. There is no plugin catalogue or automatic plugin-update mechanism in this implementation.

The code installer does not require the replacement version number to be higher. An older compatible package can replace a newer one, but compatibility of the plugin's private data with that older version is the plugin author's responsibility.

Settings and private plugin data stay. The previous enabled preference stays. If the agreement file changes by even one byte, the previous agreement no longer matches and the plugin becomes unavailable until you accept the new text. Changed code with unchanged terms does not itself require new agreement.

### What if an update fails?

Extraction and validation happen before the old installed folder is replaced. If moving the new folder into place fails normally, the installer attempts to restore the old folder. This avoids deliberately leaving a mixture of old and new files.

However, this is not a complete power-loss recovery system: replacing an existing plugin uses two folder moves, and startup cleanup deletes leftover staging/backup folders. A sudden termination between moves is a weaker case than an ordinary caught error. Keeping the original packages makes manual reinstall possible.

The old code may remain after a failed replacement, but its process may already have been stopped and an in-progress job interrupted.

### What does Uninstall remove?

It stops the plugin and removes its **installed code folder**. Internally, Kroma first renames that folder out of the discoverable plugin locations, then deletes it.

It preserves library data, the vault's enabled preference, settings, agreement, and the separate `plugin-data/<id>/` folder. There is no complete “erase all plugin data” operation in this uninstall path.

Consequently, an uninstalled plugin that was enabled can appear as **missing**. Reinstalling the same ID can restore availability immediately if its agreement and compatibility checks still pass. Reinstalling is not a factory reset.

### Does moving or backing up the vault include plugins?

The vault carries its plugin preferences and library data. Installed plugin code and private caches/cookies live outside the vault, so copying the vault alone does not copy them.

On another computer, Kroma can show which enabled plugins are missing. Install compatible packages and any required external programs there. If the vault's stored agreement still matches the plugin's terms, it remains accepted.

Several vaults used by the same operating-system user share the installed plugin code and its private data folder, but have their own enabled preferences and settings. Updating that shared installed copy therefore affects what those vaults will load.

## Common practical questions

**Can I use Kroma without plugins?** Yes. Local playback and the core library features do not require these plugins. Features requiring an online provider are unavailable when none is active. This does not mean the whole app is offline: other built-in features, such as its updater and lyrics lookup, may access the network independently.

**Do I need to install Python?** Packaged releases supply the plugin host. Running Kroma from source already requires the application's Python environment. A plugin may separately need external programs.

**Does installing a plugin install those programs too?** No. Kroma finds declared programs, shows availability/version information in Settings, and passes their paths to the plugin. A suggested install command is information for you; the plugin installer does not execute it. Missing programs can make particular operations fail even while the plugin is enabled. An “out of date” warning is not a universal startup block.

**Can a disabled plugin still appear in Settings?** Yes. Kroma reads its manifest to show its name, preferences, and requirements. That does not start its backend. Dependency status checks can separately run an external program's version command.

**What happens if it crashes?** Pending requests fail with an error. A later request can restart it. Repeated crashes cause increasing retry delays, capped at 30 seconds. Three consecutive failed starts switch it off with a reason; this is specifically startup failure, not every three ordinary request errors.

**What happens if it hangs?** Initialization has a 15-second limit, searches normally 45 seconds, and lookups normally 90 seconds. Audio fetching has no automatic request timeout; the user cancels it. A normal request timeout stops waiting and sends cancellation, so cooperation still matters. A startup timeout triggers process termination.

**How do I recover from a troublesome plugin?** Disable it in Settings. You can also launch Kroma with `--safe-mode` or `KROMA_SAFE_MODE=1` to make all plugins unavailable for that session without erasing enabled preferences. Restart normally to leave safe mode.

**What happens when I change a plugin setting?** Kroma stores the value and notifies a running plugin. If it is stopped, it receives the current values on its next start. How the plugin applies that setting is up to its implementation.

**Can a developer load a folder directly?** Yes. `KROMA_PLUGIN_DIR` can name a plugin folder, or a parent holding plugin folders. Multiple locations use the platform's path separator. Kroma runs those copies in place. “Check again” rereads manifests; it is not guaranteed to reload changed Python code when the manifest and path are unchanged. Stop and restart the plugin to reload its backend.

## Is this a good or bad system?

**It is a sound design for trusted music-provider plugins, with incomplete protection against untrusted code.**

The useful choices are concrete: plugin installation does not patch the application, each plugin has its own code and normal dependency environment, backend crashes are separated from Kroma's process, and the core remains responsible for ordinary library writes. Disabling and uninstalling preserve your library. Features can appear and disappear without restarting the app, and plugins can be released separately from Kroma.

The tradeoffs are also concrete: each running plugin costs another process, the extension points are deliberately limited, most provider types lack automatic fallback, and overlapping declarations have rules that may surprise users. Installation rollback handles ordinary errors better than sudden interruption.

The largest weakness is trust. A consent screen and a separate process are not substitutes for a sandbox. If the goal is accepting arbitrary third-party plugins safely, further work would include enforced file/network permissions, publisher verification, resource limits, and stronger recovery from interrupted installation. Clearer conflict reporting and broader provider fallback would improve everyday usability too.

## Where these answers come from

These are the main implementation files checked, rather than assumptions about how plugin systems usually work:

| Topic | Source |
|---|---|
| Package inspection, extraction, replacement, and removal | `app/plugins/installer.py`: `inspect()`, `install()`, `uninstall()`, `sweep_leftovers()` |
| Code, data, and temporary-folder locations | `app/plugins/paths.py`; `app/config/kord_config.py` |
| Manifest rules and supported features | `app/plugins/manifest.py`; `app/versions.py` |
| Discovery, consent, toggles, idle shutdown, ordering, and recovery | `app/plugins/host.py`: `PluginHost` |
| Process startup, messages, cancellation, and shutdown | `app/plugins/process.py`; `app/plugins/host_entry.py`; `sdk/python/kroma_plugin.py` |
| Provider selection and artwork fallback | `app/plugins/providers.py`: `ProviderRegistry`, `first_artwork()`; `app/importer/fetch.py` |
| External-ID storage and conflict rules | `app/plugins/external_ids.py`: `write()`, `conflict()`; `app/models/track.py` |
| Settings persistence | `app/settings/file.py`; `app/settings/store.py` |
| Settings interface and live source changes | `app/viewmodels/plugins_view_model.py`; `app/viewmodels/search_view_model.py`; `gui/nocturne/views/settings/PluginsTab.qml` |
| Existing regression coverage | `tests/test_plugin_install.py`, `tests/test_plugin_manifest.py`, `tests/test_plugin_process.py`, `tests/test_plugin_consent.py`, `tests/test_plugin_toggle_preserves_data.py`, `tests/test_external_ids.py` |

The existing `docs/PLUGIN_API.md` and architecture documents provide additional author-facing details, but their fixed-column ID-storage descriptions lag behind the implementation reviewed here.
