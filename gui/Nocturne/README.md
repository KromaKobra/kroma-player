# Nocturne, a Quilt theme

This module is Kroma's look and nothing else: one Quilt `ThemeSpec`, its Look,
its colours, its fonts and its icons, laid out like Quilt's own themes
(`quilt/themes/Soft`). No component lives here.

`App/Appearance.qml` makes the specs from `Nocturne.qml` and hands them to
Quilt: one for the page, one for the window's shell and one for the sidebars.
Components never import this module. They read Quilt's roles through
`S.ThemeScope.instance`, and name a kind of part or a text style for anything
only Nocturne draws. Under another Quilt theme those names fall back to Quilt's
own, and `tests/test_theme_guards.py` loads the whole GUI under Soft and
Bauhaus to keep it that way.

## Where to change what

| To change | Open |
| --- | --- |
| A colour in dark mode | `NocturneDark.qml` |
| A colour in light mode | `NocturneLight.qml` |
| A colour of the player while it follows the cover | `NocturneCover.qml`, and `NocturneCoverLight.qml` for light mode |
| An accent preset, or add one | `Accents.qml` |
| A colour only Nocturne uses, and what it is for | `NocturneColors.qml` |
| The typeface, base font sizes, spacing, radii, control sizes, timings | `Nocturne.qml` |
| A text style: heading, caption, title… | `NocturneLook.qml`, under "Text styles" |
| How one kind of part looks in each state: every button, every field, the play button | `look/<Name>Style.qml` |
| The backdrop that follows the artwork, or the sidebars' material | `look/AmbientCanvas.qml`, `look/SidebarSurface.qml` |
| An icon, or add one | `Icons.js` |
| Add a kind of part or a text style | One line in `NocturneLook.qml`, plus a style file for a part |
| What the listener can choose, and how it is saved | `App/Appearance.qml`, outside this module |

The spec takes the accents for each mode, the artwork URL and the ambient,
sidebar and window divider choices; `Appearance` supplies them. The palettes
bind related roles to separate inputs (`primary`, `foreground`, `hairline`…)
because Quilt sends one change signal for all its colour roles, and a role
bound to another role would retrigger itself.

## Adding a kind

A kind is a surface whose look changes with its state: hovered, pressed,
checked, focused and so on.

1. Write `look/<Name>Style.qml`, an `S.PartStyle` with
   `required property S.Look look`. Set `radius` and the `rest` state, then only
   the states that differ. Read colours from `look.palette`, or from
   `look.tokens` for the ones only Nocturne has.
2. Add one line to `NocturneLook.qml` under "Named parts":
   `Parts.<Name>Style { name: "<name>"; look: themeLook }`.
3. Use it in a component as
   `S.Part { name: "<name>"; kind: S.Part.Button; theme: S.ThemeScope.instance }`.
   The `kind` is what another theme draws instead, so pick Quilt's nearest. The
   content takes its colour from the part's `ink`.

## Adding a text style

Add one line to `NocturneLook.qml` under "Text styles":
`S.TextStyle { name: "<name>"; size: …; color: themeLook.palette.<role>; weight: … }`.
Use it as `C.Label { textStyle: "<name>" }`. Add one only when the same size,
colour and weight appear in two or more files; otherwise use the nearest.

## Adding a colour

If Quilt has a role for it, give that role a value in both `NocturneDark.qml`
and `NocturneLight.qml`. If only Nocturne needs it, declare it in
`NocturneColors.qml` with a comment saying what it is for, give it a value in
both modes, and read it in a style file as `look.tokens.<name>`. A component
never reads it: it names the kind that draws it. Colour literals are allowed
only in `NocturneDark.qml`, `NocturneLight.qml`, `NocturneCover.qml`, `NocturneCoverLight.qml`,
`NocturneColors.qml` and `Accents.qml`.

## Adding an icon

Add the SVG markup to `glyphs` in `Icons.js`, on the 24-unit grid. Strokes take
the theme's stroke width; a solid shape says
`fill="currentColor" stroke="none"`. Use it as `S.Icon { name: "<name>" }`, or
as `iconName:` on a Quilt control.

## Checks

From the repository root, with the pinned Quilt runtime installed
(`scripts/fetch-quilt`):

- `scripts/test-gui tests/test_theme_guards.py` holds the rules above: every
  name used is declared, no component reads Nocturne directly, and the GUI loads
  under Soft and Bauhaus.
- `scripts/test-gui tests/test_quilt_showcase.py` checks that the showcase has
  every kind, text style and icon. To look at them, run
  `python scripts/preview-quilt --showcase`.
