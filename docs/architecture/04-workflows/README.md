# Level 4 — Workflows

Read this if you know what the user did and want to know what the code does
about it.

**Prerequisites:** [Containers](../02-containers.md) ·
[Threading](../cross-cutting/threading.md).

---

## What these are

C4's Level 4 is normally exhaustive class diagrams. That is not useful here, so
it is reinterpreted as **vertical traces**: one document per user action,
followed from a QML click to disk and back.

This is the level that carries the goal of the whole set:

> A new contributor reads the top two levels and understands the shape of the
> application. They then read **one** workflow document and can add a feature to
> that workflow — without having read the other ten.

Each document follows the same template:

1. **Trigger** — the QML file and handler that starts it
2. **Sequence diagram** — QML → view model → service → repository or worker →
   disk, with thread lanes marked wherever more than one is involved
3. **Step by step** — for each hop: the file, the function, what it does, what it
   returns, what it emits
4. **Where state lands** — database rows, files, settings keys, events
5. **Failure modes** — cancellation, a missing dependency, a partial write, and
   what the user sees in each case
6. **Where to change what** — concrete edit points for the likeliest changes
7. **Tests** — which files pin this behaviour

Section 6 is what makes one document sufficient on its own.

---

## The fourteen

### Start here

| | |
|---|---|
| [**render-a-track-list**](render-a-track-list.md) | A GUI declares a list and rows appear. The hot path every contributor meets first, and everything else assumes it |
| [**play-a-track**](play-a-track.md) | Double-click to sound, and the three queue rules that decide what happens to everything else |

### Getting music in

| | |
|---|---|
| [**search-and-download**](search-and-download.md) | Find it through a plugin's source and end up owning it |
| [**import-local-files**](import-local-files.md) | The largest trace in the set: scan, match, stash, with a state machine of its own |
| [**import-from-csv**](import-from-csv.md) | Spreadsheet rows, matched and then *fetched* rather than stashed — offered only with an audio source |

### Changing what is there

| | |
|---|---|
| [**edit-track-metadata**](edit-track-metadata.md) | Staged edits, the retag, and the refresh-from-source offer |
| [**artist-identity**](artist-identity.md) | Identify, enrich, split, and the credit order now in the schema |
| [**generate-an-instrumental**](generate-an-instrumental.md) | Across the sidecar process boundary and back |
| [**find-lyrics-for-a-track**](find-lyrics-for-a-track.md) | Three ways lyrics reach the table, and the one place they are written |

### Getting music out

| | |
|---|---|
| [**back-up-the-vault**](back-up-the-vault.md) | Scan, review, apply — and why the pause is the feature |
| [**export-tracks**](export-tracks.md) | Out of the vault, under names a person can read |

### The application itself

| | |
|---|---|
| [**swap-the-gui**](swap-the-gui.md) | The application's most unusual property, end to end |
| [**first-run-vault-setup**](first-run-vault-setup.md) | What happens before the service registry exists |
| [**update-the-application**](update-the-application.md) | Kroma replacing itself: network, filesystem, process spawn and shutdown in one line |

---

## Which components each crosses

| Workflow | Crosses |
|---|---|
| render-a-track-list | [library-core](../03-components/library-core.md), [data-access](../03-components/data-access.md), [artwork](../03-components/artwork.md) |
| play-a-track | [viewmodels](../03-components/viewmodels.md), [services](../03-components/services.md), [system-integration](../03-components/system-integration.md) |
| search-and-download | [search](../03-components/search.md), [import](../03-components/import.md), [services](../03-components/services.md) |
| import-local-files | [import](../03-components/import.md), [search](../03-components/search.md), [artwork](../03-components/artwork.md) |
| import-from-csv | [import](../03-components/import.md), [search](../03-components/search.md) |
| edit-track-metadata | [services](../03-components/services.md), [data-access](../03-components/data-access.md), [artwork](../03-components/artwork.md) |
| artist-identity | [services](../03-components/services.md), [search](../03-components/search.md), [data-access](../03-components/data-access.md) |
| generate-an-instrumental | [separation](../03-components/separation.md), [services](../03-components/services.md) |
| find-lyrics-for-a-track | [viewmodels](../03-components/viewmodels.md), [services](../03-components/services.md), [data-access](../03-components/data-access.md) |
| back-up-the-vault | [backup-and-vault](../03-components/backup-and-vault.md), [data-access](../03-components/data-access.md) |
| export-tracks | [export](../03-components/export.md), [data-access](../03-components/data-access.md) |
| swap-the-gui | [gui-package](../03-components/gui-package.md), [settings-and-session](../03-components/settings-and-session.md) |
| first-run-vault-setup | [backup-and-vault](../03-components/backup-and-vault.md), [settings-and-session](../03-components/settings-and-session.md) |
| update-the-application | [system-integration](../03-components/system-integration.md), [viewmodels](../03-components/viewmodels.md), [settings-and-session](../03-components/settings-and-session.md) |

---

## A note on the QML side

Every trigger named in these documents is in `gui/nocturne/`, the official GUI.
That is the *default* interface, not the only one — the whole point of
[swap-the-gui](swap-the-gui.md) is that another package could trigger the same
flow from somewhere else entirely. What is fixed is the **view model call**; the
QML file is named so you can go and look at how the shipped GUI does it.

`gui/nocturne/README.md` documents Nocturne's own layout, keyboard map, import
states and selection model. Where a trace touches those, it links there rather
than restating them.
