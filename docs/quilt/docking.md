# Nocturne docking preview

Three sample panels in a window of their own, to try Quilt's docking without the player. It was built before the shipped [workspaces](shell/README.md), which replaced the fixed shell it was compared with. The preview uses temporary settings and library data. It writes no layout to disk.

## Try it on Linux

With Kroma's development environment active, run these from Kroma's root. [Native modules](native.md) explains where Quilt comes from.

```sh
python scripts/fetch-quilt
python scripts/preview-quilt --dock
```

- Drag the navigation edge or the far right edge. Ctrl+B toggles the rail, Ctrl+I toggles details. Escape cancels a sidebar drag. The footer shows when LiveResize is active. Use **Motion on** to turn off the spring.
- Press F6 or **Customize Layout**. Drag a tab to another group or choose **Group tabs** for a repeatable example. F6 locks again. Tab to a group, then use Left, Right, Home or End. Try resizing the split with the layout locked and hiding and reopening details.
- In edit mode, **Reset row** restores the starting arrangement with the current sidebar preferences. Closing the preview discards everything.

For a headless check, run `python scripts/preview-quilt --dock --capture /tmp/kroma-dock`. The four PNGs show the starting layout, open details, narrow edit mode and a locked group. Run `python -m pytest -q tests/test_quilt_docking.py` after staging the modules.

## Division of responsibility

[DockPreview.qml](../../gui/previews/DockPreview.qml) uses the App module’s Appearance singleton for the two materials. The toolbar and footer sit outside the dock.

- In the default row, Nocturne's existing SidebarResizeHandle drives each side panel's equal minimum and maximum widths. Quilt lays out the remaining space. The rail starts at 240 px, expands between 200 and 360, and collapses to 64 at a raw width of 140. Details start closed, remember 320, expand between 240 and 520, and close at 156. Both reopen after 64 px of travel. A toggle restores the remembered size. A completed opening drag sets a new preferred size. At 940 px the centre reserves 380, leaving 320 and 240 when the rail is pulled to its limit.
- The right grip stays reachable at zero width. Details leave the layout after the spring settles, allowing a drag to reverse. Reduced motion skips the spring. Quilt layout interpolation is off in the fixture. Quilt supplies the idle divider, with one column at each seam in the 1× software capture. The sidebar handles add drag and hover feedback only.
- Custom groups use Quilt splits. Rail collapse is available only in the default row. Hiding a grouped details tab keeps the custom widths, even when the remaining two panels resemble the default row. Ctrl+I uses the public open and close methods. Existing movable, closable, floatable and allowPopOut restrictions keep accidental rearrangement, close and detach out of locked mode. Editing enables movement only. No persistence or separate windows are involved.
- The fixture binds LiveResize.active to the two drag and animation states and DockArea.resizing. No polling or second width model is required. Tests cover release, Escape, touch cancellation, animation completion, narrow and wide widths, repeated lock cycles, keyboard navigation, locked pointer input, toggle and reset.

### Quilt changes

Quilt owns geometry, drop targets, keyboard focus and split grabs. A tabless CAD viewport needs the same coordination. Setting a global tab height to zero would hide groups as well. DockStyle.hideSingleTabs defaults to false. When true, a single panel uses the whole stack for content, height limits and hit testing. The former strip becomes a top split target. Multi-tab strips take one keyboard stop, draw focus on the current tab and transfer focus to the panel when the strip disappears.

A fixed dashboard can permit resize and forbid maximization. Panel movement and close restrictions still allowed double-click and menu maximization, so DockStyle.allowMaximize now controls those paths, the button and the method. It defaults to true. The existing internal resize flag is now a documented read-only property derived from the active split drag. Other clients can use it to defer expensive rendering. The layout format and default chrome are unchanged. Nocturne's thresholds and gestures need no new Quilt sizing API.

The sibling reference is in `../quilt/docs/reference/docking.md`, the example in `../quilt/examples/minimal.qml` (F6), and tests in `../quilt/tests/tst_dock_area.qml`. These changes are upstream in Quilt as of commit 72662a0, so Kroma no longer carries a patch for them: it installs a released Quilt with `scripts/fetch-quilt` ([native modules](native.md)).
