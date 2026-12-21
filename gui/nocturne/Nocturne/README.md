# Nocturne for Quilt

The app and its previews use `Nocturne.qml`. The `Appearance` singleton
in `App/` owns the specs and installs the page theme on Quilt. Existing
components still use `Theme.qml`, a read-only map from the old names to
Quilt's active theme, and `Icons.qml` for legacy SVG images.

| To change | Edit |
| --- | --- |
| Presets shared with the appearance settings | `Accents.qml` |
| Mode colours and artwork adjustments | `NocturneDark.qml` and `NocturneLight.qml` |
| Shared and derived colours | `NocturneColors.qml` |
| Sizes, type, motion, font registration and icon grid | `Nocturne.qml` |
| Glyph geometry | `Icons.js` |
| Text styles and which file draws each part | `NocturneLook.qml` |
| Part states, sidebar gradient and artwork cross-fade | `look/` |

The spec takes an accent pair for each mode, the artwork URL and the ambient,
sidebar and window divider choices. The app owns these inputs. The palettes
use separate inputs for colours shared by several roles because Quilt emits a
single change signal for all built-in colour roles.

Run `scripts/test-gui tests/test_theme_parity.py` from the repository root
with the pinned Quilt runtime installed.
