# Nocturne settings components

Settings live in `gui/views/settings/`, with one page per category in `tabs/`.
`SettingsView.qml` owns category selection, search, and navigation. Reusable
controls live beside this guide in `gui/components/settings/`.
Pages stay instantiated to retain their scroll position and backend signal
connections. Refresh expensive data only when a page's `active` property becomes
true.

## How a page looks

A page is one column of sections, up to 720 pixels wide, with a thin line between
sections. There are no cards, page titles, or introductions: the navigation
already says where you are.

- **A switch comes before its name.** All switches are one width, so the names
  still line up, and the switch is never far from its words.
- **A field comes after its name**, in a second column. On a narrow page it goes
  under the name.
- **Explanations are behind the info button.** It opens on hover and on keyboard
  focus. Give a setting an explanation only when its name is not enough.
- **`description` is always on the page.** Keep it for what must not be missed: a
  warning, a missing device, a program that is out of date.

## Add a setting

Place a control inside a `SettingsGroup` on the right page. Bind its value to the
owner and handle its intent signal:

```qml
import QtQuick
import "../../../components/settings"

SettingsGroup {
    width: parent.width
    label: "Queue"

    NumberSetting {
        width: parent.width
        label: "History length"
        info: "How many played tracks stay above the queue."
        keywords: "recent previous played"
        minimum: 10
        maximum: 1000
        step: 10
        value: playerVM.maxHistorySize
        onCommitted: function(value) { playerVM.maxHistorySize = value }
    }
}
```

Every setting and section has these, from `SettingItem`:

| Property | Meaning |
| --- | --- |
| `label` | Its name |
| `info` | The explanation behind the info button |
| `keywords` | Other words someone might search for |
| `available` | Whether it applies now |

Set `available`, not `visible`. A search hides settings too, and `SettingItem`
puts the two together. Something wrapped around a setting can read `shown`.

## Search

There is no search index to maintain. A search asks every page for the settings on
it, plugins and their own settings included, and `SettingsSearch.js` decides which
stay:

1. Names and `keywords` that contain every word typed. A word may also name the
   section or the category.
2. If there are none, explanations as well.
3. If a word is found nowhere, names that are close to it: typing slips, and
   abbreviations such as "plbk".

The results are the settings themselves. `SettingsView` moves each page's
sections into one column under the name of their category, hides the settings that
do not match, and puts everything back when the search ends. A setting can be
changed right there. What was typed is highlighted. When it was found in an
explanation or in `keywords`, a line under the name shows where.

A page that adds or removes settings while it is open has to emit
`contentsChanged()`, so that a search that is up is asked again.

To leave a page out of the results, hide the place its sections were moved to,
never the sections. See `results` in `SettingsPane.qml`.

## Control types

| Component | Value / options | User intent | Use |
| --- | --- | --- | --- |
| `ToggleSwitch` | `checked` | `toggled(bool)` | Independent on/off choice; `trailing: true` puts the switch at the far edge, for dialogs |
| `ChoiceSetting` | `options`, `currentIndex` | `selected(index)` | Dropdown; `segmented: true` for a few short choices |
| `NumberSetting` | `value`, `minimum`, `maximum`, `step`, `decimals`, `suffix` | `committed(value)` | Exact typed values with increment/decrement buttons |
| `SliderSetting` | Same numeric properties, `fineStep` | `committed(value)` | Continuous adjustment, with the value beside it. With a `fineStep` it stays on its steps until Ctrl is held |
| `TextSetting` | `text`, `placeholder` | `edited(text)` | Free text; emitted only for user edits |
| `PathSetting` | `path`, `placeholder`, `actionText`, `secondaryText` | `requested()`, `secondaryRequested()` | Selectable read-only path with picker/open/clear actions |
| `SettingButton` | `text`, `enabled` | `clicked()` | Keyboard-accessible settings actions |

`SettingRow` supplies the name, the info button, the disabled look, and the
placement of the editor. Its default child is the editor, and `controlWidth` sets
how wide that may be. `SettingsGroup` supplies the heading and the line above it.
Use these two for specialised settings without duplicating layout, and a plain
`SettingItem` for something of another shape.

Controls emit intent without overwriting their public value bindings. The
backend may accept, normalise, or reject a change; it remains authoritative.
Numeric editors support typing, Up/Down, bounds, and Escape to discard an edit.
Switches, buttons, choices, and sliders support native keyboard interaction, and
clicking a switch's name works the switch.
Explanations are also exposed to accessibility APIs. Setting transitions and
switch motion follow Quilt's reduced motion: durations from `theme.motion`,
and `S.Theme.reduceMotion` for movement that is not a duration.

Keep a restart requirement or prerequisite in the `description` of the setting it
affects. Do not add controls for behaviour the backend does not implement.
GUI-only preferences belong to the singletons in `App/`: `Appearance` for how the
app looks, `ViewPrefs` for how a collection is shown, `Session` for where you were.
Playback, import, plugins, and system settings go through their existing view
models.

## Verification

- `tests/test_settings_search.py`: what a search keeps and what it highlights.
- `tests/test_settings_controls.py`: keyboard edits, bounds, value ownership,
  explanations, and the narrow layout of a row.
- `tests/test_settings_tabs.py`: navigation, changing a setting from the results,
  and every page being drawn again after a search.

The import, plugin, update, and wheel-navigation tests cover the integrated
workflows.
