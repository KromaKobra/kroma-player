# Nocturne before Quilt

Kroma 55d3573, sibling Quilt b03f6a6 (unused). Linux 7.3.9-300.fc45.x86_64, Ryzen 5 7600X, repository .venv Python 3.15.3, PySide6 6.12.1, Fusion, Qt Quick software, offscreen, scale 1. Keep the same fonts, audio service and machine for comparisons.

## Reproduce

From Kroma with the development dependencies, pytest and FFmpeg with libopus on PATH, run

```sh
. .venv/bin/activate
python -m pytest -q tests/test_{sidebar,sidebar_elastic,right_sidebar,live_resize,tab_navigation,track_selection_qml,grid_selection_qml}.py
sh tests/capture-nocturne.sh
```

The script prints a fresh temporary output directory. Each process uses pytest's isolated vault and KROMA_TESTING guard. Keep the default offscreen setting. Qt Multimedia needs working local audio IPC even for silence. The opt-in capture exercises playback during scrolling, navigation and resizing. It requires advancing media time, the original track and no playing-state transitions after startup.

The shared db fixture supplies 1,200 tracks, 40 artists, 60 albums and five genres. The capture fixes creation dates, assigns one synthetic cover per album (PNG at both provider sizes), and generates 100 seconds of silent stereo Opus for track 1. Each run starts with populated SQLite thumbnails and empty process image caches. The launch preference opens Songs. The fixture dismisses the plugin upgrade prompt caused by its synthetic provider IDs and disables update checks.

## What owns the current behavior

- The [host](../../../app/main.py) registers QML types and the settings singleton, then builds the engine with providers and context ViewModels. The [resolver](https://github.com/KromaKobra/kroma-player/blob/55d3573/app/gui/resolver.py) mounts a versioned bundle. The host adds its import path and loads its entry URL with bundled fallback. GUI API 18 matches Nocturne 3.0.0 (host minimum 15). This probe uses the real registry and engine with source QML, as in the navigation tests. Bundle mounting, native window hooks and packaging are outside this measurement.
- [main.qml](https://github.com/KromaKobra/kroma-player/blob/55d3573/gui/nocturne/main.qml) keeps the backdrop, title, player, chrome, dialogs and overlays at window level. The center FocusScope fills the space between NavRail and infoPanel. Minimum window 940 × 600. Each handle has a 12 px hit area subject to scrollbar priority. The rail remembers 240 by default (200–360 expanded, 64 collapsed). Details remembers 320 (240–520 expanded, zero closed). Both maximums reserve 380 for content and account for the opposite edge.
- [SidebarResizeHandle at the baseline](https://github.com/KromaKobra/kroma-player/blob/55d3573/gui/nocturne/components/shell/SidebarResizeHandle.qml) previews against raw pointer travel, commits on release and restores on cancellation. Collapse at or below 140 left or 156 right. Reopen after 64 px from the collapsed origin, capped at 160 or 200 respectively. Early reversal uses hysteresis. Reduced motion skips springs. The window binds LiveResize.active to either drag or animation. CornerMask holds its allocation and SizeWhileVisible keeps hidden pages from following every move.
- On close the window writes GUI-scoped session keys window.width, window.height (normal size), window.maximized, window.sidebarWidth, window.sidebarCollapsed, window.infoWidth and window.infoOpen. Theme (`Theme.qml`, since replaced by [Session](../../../gui/App/Session.qml)) stores navIndex and libraryMode in session state. Preferences include themeMode, accent, followArtwork and reducedMotion. The current cover drives artworkPaletteVM and Theme's light/dark accent pair.
- The window owns selectTab, navigate, tab routes and NavigationHistory. In-memory pages stay alive. tabTops remembers the last view for each Library mode. Reselecting a tab returns to its root. Changing view index clears sidebarVM selection. The shared editVM, artistVM and albumVM retain drafts. Replacing a dirty entity or leaving via editor Back requires confirmation. Playlist identity lives with the playlist page and playlistTracksVM. Ctrl+1…6, Ctrl+B (rail), Ctrl+F (search), Ctrl+I (details) and Alt+arrows are window shortcuts. Content handles transport and Escape after focused fields, with retiming overrides. TrackTable and LibrarySelection mirror model selection by UID. Escape and unclaimed background clicks clear TrackSelection. Chrome consumes stray presses. Player state belongs to playerVM across routes.

## Reference frames

The first cold run supplies the PNGs. Dimensions are logical pixels. The title measures 64 high and the remaining bottom strip is 86 high in all three. Only the last frame uses reduced motion. The playhead, hover feedback and asynchronous image readiness can vary.

| Frame | Window | Navigation | Center | Details | Accent |
|---|---|---:|---|---:|---|
| [Dark Songs, idle](dark.png) | 1280 × 780 | 240 | 1040 × 630 | 0 | #7c6cff |
| [Dark Albums, follow artwork](artwork.png) | 1440 × 900 | 240 | 880 × 750 | 320 | #0c9d89 |
| [Light Albums, reduced motion](light.png) | 940 × 600 | 64 | 556 × 450 | 320 | #5a45e0 |

The offscreen software images show blank masked covers and lack full backdrop effects. Use them for shell layout, text and accent comparisons. The palette comes from real extraction on the generated track cover. Check artwork pixels, blur, native focus and GPU frame pacing separately on a desktop with permission.

## Measurement boundaries

See [the summary](measurements.md), [raw values](runs.json) and [loaded Qt and QML libraries](modules.txt). The runner writes the summary and combined JSON beside cold1 through warm5. To regenerate them from an existing output directory use `python tests/summarize_nocturne.py DIRECTORY`. Each run also writes its own module list, metrics and frames. Keep the reference files intact when comparing later work.

- Each pair uses a fresh QML disk cache followed by reuse in a second process. Filesystem caches remain uncontrolled. Launch runs from registry creation through the first observed frame swap with Songs visible, 1,200 entries and populated content. It includes dismissing the fixture's plugin migration notice before QML loads. It excludes Python imports, Qt application creation, fixture preparation and bundle resolution. RSS includes pytest and fixture allocations. Module names come from Linux process mappings at that point.
- Sample process CPU (100% means one core), end RSS and frameSwapped count over two seconds each at idle and playing. The 800 ms playback warmup precedes the playing sample. The track is silent. Playback position and state detect transport failures but cannot rule out audio underruns.
- While playing, set Songs contentY in 85 px steps, navigate to Albums and scroll in 20 px steps. Return the grid to the top and pull the closed details handle 360 px left in 6 px steps. Each action uses 60 steps with a 16 ms Qt event wait per step. Report consecutive swap gaps, nearest-rank p95 and gaps over 25 ms as a late-frame proxy. Offscreen swaps include playback updates and have no physical refresh deadline. Counts of increases in visual child count approximate delegate additions and miss pooled reuse. Provider calls include cache hits. Column changes cover the drag and 700 ms after release. Existing live-resize tests independently check deferred mask and hidden-page sizing.
- After the narrow capture, pause and toggle details closed then open ten times with Ctrl+I, waiting 100 ms per transition. Compare RSS after each pair, panel identity, descendants, running Timer objects and Connections objects. These counts cover the panel QObject tree only. Implicit bindings, backend subscriptions and timer wakeups outside that tree remain unmeasured. Hiding retains the single panel. Destruction, workspace switching and detachment have no equivalent in this shell.

## Observations

All ten runs agreed on the geometry and accents above. Cold and warm median launch times were 761.2 and 618.5 ms. Across runs the two-second playback sample advanced 1.96–2.00 seconds. Every drag changed the column count once during movement and zero times after release. Each details panel retained 127 descendants with unchanged observed Timer and Connections counts. Ten toggles cannot establish long-term memory stability.

Album scroll p95 ranged from 17.70 to 27.38 ms across the two sets. Repeat noisy scenarios before attributing changes to a new shell. The measurements describe this fixture and renderer only.
