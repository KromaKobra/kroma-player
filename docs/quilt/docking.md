# Nocturne docking preview

Phase 04 runs three sample panels from a compiled Nocturne bundle. The ordinary player still uses its fixed shell. The preview uses temporary settings and library data. It writes no layout to disk.

## Try it on Linux

With the [native toolchain](native.md) and Kroma's development environment active, run these from Kroma's root.

```sh
python scripts/build-quilt
python scripts/preview-quilt --dock
```

- Drag the navigation edge or the far right edge. Ctrl+B toggles the rail, Ctrl+I toggles details. Escape cancels a sidebar drag. The footer shows when LiveResize is active. Use **Motion on** to turn off the spring.
- Press F6 or **Customize Layout**. Drag a tab to another group or choose **Group tabs** for a repeatable example. F6 locks again. Tab to a group, then use Left, Right, Home or End. Try resizing the split with the layout locked and hiding and reopening details.
- In edit mode, **Reset row** restores the starting arrangement with the current sidebar preferences. Closing the preview discards everything.

For a headless check, run `python scripts/preview-quilt --dock --capture /tmp/kroma-dock`. The four PNGs show the starting layout, open details, narrow edit mode and a locked group. Run `python -m pytest -q tests/test_quilt_docking.py` after staging the modules.

## Division of responsibility

[DockPreview.qml](../../gui/nocturne/previews/DockPreview.qml) uses the phase 03 QuiltBridge singleton for the two materials. The toolbar and footer sit outside the dock. The public host contract remains API 18.

- In the default row, Nocturne's existing SidebarResizeHandle drives each side panel's equal minimum and maximum widths. Quilt lays out the remaining space. The rail starts at 240 px, expands between 200 and 360, and collapses to 64 at a raw width of 140. Details start closed, remember 320, expand between 240 and 520, and close at 156. Both reopen after 64 px of travel. A toggle restores the remembered size. A completed opening drag sets a new preferred size. At 940 px the centre reserves 380, leaving 320 and 240 when the rail is pulled to its limit.
- The right grip stays reachable at zero width. Details leave the layout after the spring settles, allowing a drag to reverse. Reduced motion skips the spring. Quilt layout interpolation is off in the fixture. Quilt supplies the idle divider, with one column at each seam in the 1× software capture. The sidebar handles add drag and hover feedback only.
- Custom groups use Quilt splits. Rail collapse is available only in the default row. Hiding a grouped details tab keeps the custom widths, even when the remaining two panels resemble the default row. Ctrl+I uses the public open and close methods. Existing movable, closable, floatable and allowPopOut restrictions keep accidental rearrangement, close and detach out of locked mode. Editing enables movement only. No persistence or separate windows are involved.
- The fixture binds LiveResize.active to the two drag and animation states and DockArea.resizing. No polling or second width model is required. Tests cover release, Escape, touch cancellation, animation completion, narrow and wide widths, repeated lock cycles, keyboard navigation, locked pointer input, toggle and reset.

### Quilt changes

Quilt owns geometry, drop targets, keyboard focus and split grabs. A tabless CAD viewport needs the same coordination. Setting a global tab height to zero would hide groups as well. DockStyle.hideSingleTabs defaults to false. When true, a single panel uses the whole stack for content, height limits and hit testing. The former strip becomes a top split target. Multi-tab strips take one keyboard stop, draw focus on the current tab and transfer focus to the panel when the strip disappears.

A fixed dashboard can permit resize and forbid maximization. Panel movement and close restrictions still allowed double-click and menu maximization, so DockStyle.allowMaximize now controls those paths, the button and the method. It defaults to true. The existing internal resize flag is now a documented read-only property derived from the active split drag. Other clients can use it to defer expensive rendering. The layout format and default chrome are unchanged. Nocturne's thresholds and gestures need no new Quilt sizing API.

The sibling reference is in `../quilt/docs/reference/docking.md`, the example in `../quilt/examples/minimal.qml` (F6), and tests in `../quilt/tests/tst_dock_area.qml`. The sibling edits are uncommitted. [docking.patch](../../packaging/quilt/docking.patch) contains the runtime changes against b03f6a6. The default build applies it in a temporary checkout. The local override uses the sibling as supplied. Check parity with `git -C ../quilt -c diff.suppressBlankEmpty=true diff b03f6a6 -- Quilt | cmp - packaging/quilt/docking.patch`. When the changes are available upstream, update REVISION, remove the patch and its apply step together, rebuild and rerun the tests.

## Cost on Linux

[quilt_dock_cost.py](../../tests/quilt_dock_cost.py) uses the system Python and matching Fedora 45 Qt and PySide6 6.12.1 SDK builds. Build the sibling and a separate b03f6a6 checkout with identical Ninja settings in each one's build/quilt directory. From Kroma run these commands five times, with ORIGINAL pointing to the unchanged checkout.

```sh
python tests/quilt_dock_cost.py "$ORIGINAL"
python tests/quilt_dock_cost.py ../quilt
python tests/quilt_dock_cost.py ../quilt --hide
```

Each fresh process loads the same 1200 × 760 minimal example at scale 1 with software rendering offscreen, four panels, no library or artwork. Launch measures engine load through first grab with warm filesystem caches. After settling, measure 500 ms idle, then 60 pointer moves of 2 px with a 16 ms wait per move. Verify the Outliner actually resized. Frame intervals use frameSwapped. CPU is process time. RSS is sampled after release.

The first five runs per condition gave median drag CPU times of 6573, 6728 and 6654 ms respectively. The modified runs had a wider spread, including a 155.5 ms p95 outlier. I repeated the comparison in interleaved order against a fresh build of the original revision. Some repeat runs overlapped the Kroma tests. Each cell below gives the median of five repeats and the minimum–maximum range. Every run showed zero idle swaps and 90 swaps during the drag.

| Measurement | b03f6a6 | Modified, defaults | Modified, single strips hidden |
|---|---|---|---|
| Launch ms | 695.6 (685.5–720.3) | 699.9 (687.3–734.9) | 691.5 (685.0–715.2) |
| Idle CPU ms | 0.39 (0.37–0.55) | 0.40 (0.32–0.45) | 0.45 (0.39–0.50) |
| Drag CPU ms | 6684 (6520–6978) | 6613 (6579–7070) | 6704 (6520–7060) |
| Median interval ms | 109.5 (108.6–113.0) | 109.6 (108.9–113.9) | 110.7 (108.2–111.4) |
| p95 interval ms | 138.3 (135.8–156.3) | 139.3 (136.6–160.3) | 139.9 (135.6–158.9) |
| RSS KiB | 159472 (159396–160052) | 159560 (159460–159780) | 160252 (159852–160432) |

The initial default-mode CPU increase did not repeat. The hidden strips expose more content and median RSS rose by 780 KiB versus the original on repeat (308 KiB initially). A single sample after release cannot establish retention. The software renderer was slow in all three configurations. These results cover the example only. GPU frame pacing, native tab dragging, playback, library grids and long sessions still need separate checks.
