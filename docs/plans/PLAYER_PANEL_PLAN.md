# A new player panel

> **Status: built (2026-12-23).** The layouts were changed after that: [Three layouts](#three-layouts-after-phase-6) says how, and phase 2 below still describes the first four. Left to do: a Windows release, 20 real covers, and listening to a few songs in Bars. [What turned out differently](#what-turned-out-differently) is at the end.

Read this if you are changing the panel at the bottom of the window, its settings, or the colours and loudness it shows.

**Prerequisites:** [Settings components](../../gui/components/settings/README.md) · [Add a settings toggle](../guides/add-a-settings-toggle.md) · [Threading](../architecture/cross-cutting/threading.md)

**The look:** open [the mockup](../../design/player-panel-mockup.html) in a browser and choose **Span**. Its Curve slider is Deck's arc here. *Inline* is the mockup's **Deck** layout with Panel set to Compact. Where the mockup and this plan differ, the plan wins.

## What it should do

### Settings

A new **Player** section in Settings → Appearance:

| Setting | Choices | Starts as | Key in `settings.json` |
| --- | --- | --- | --- |
| Layout | Deck, Edge, Inline | Deck | `playerLayout`: `deck`, `edge`, `inline` |
| Arc, for Deck only | On or off | On | `playerArc` |
| Arc size, while Arc is on | 20, 40, 60, 80 or 100 %. With Ctrl, anything between | 60 % | `playerArcAmount`: 20 to 100 |
| Compact | On or off | Off | `playerCompact` |
| Seek bar | Straight, Wave, Bars | Straight | `playerSeekBar`: `straight`, `wave`, `bars` |
| Cover colours | On or off | Off | `playerCoverColours` |

Any seek bar and Compact work with any layout. An unknown stored value counts as the starting one and is not overwritten.

### The panel

| Layout | The seek bar | Height | Compact |
| --- | --- | --- | --- |
| **Deck** | Over a centred row of Shuffle, Previous, Play, Next and Repeat. Flat, or in an arc of up to 42 px, or 25 px in Compact | 92 px, or 104 with a wave or bars | 66 px, or 72 |
| **Edge** | On the panel's top edge, from side to side. The times are at both ends of the centred row | 78 px, or 84 | 54 px, or 58 |
| **Inline** | In one row with everything else, after Previous, Play and Next | 68 px, or 76 | 50 px, or 54 |

- The panel before this plan was 86 px.
- Straight needs no room for bars, so the panel is lower with it.
- A change of any of these settings is animated, unless **Reduce motion** is on.
- Everything in it stays: cover, title, artist, private session, favorite, shuffle, repeat, backing track, times and volume. **The heart moves** from beside the title to the right-hand group, because the title is narrower now.

### The buttons

- Previous, Play and Next are domes: a slight gradient, a thin rim that is lighter at the top, and a plain dark shadow. **No coloured shadow.** Pressing one sinks it.
- Play has the accent colour. Its icon splits from a triangle into two bars.
- Shuffle, Repeat, the heart, the backing track and Mute keep today's flat look.

### The seek bar

| Style | Behaviour |
| --- | --- |
| Straight | A plain line with a handle |
| Wave | The played part ripples while music plays and goes flat when paused. It is decorative and does not follow the music |
| Bars | Each bar is as tall as the song is loud there. A thin upright line marks the position |

The bars need every song's loudness, which Kroma does not have. It measures a song the first time it plays with Bars on, in the background, and keeps the result. Until it is ready, or if it cannot be measured, the seek bar is Straight.

### Cover colours

The cover fades into the panel from the left, and the panel, Play and the seek bar take their colours from it. This is separate from *Follow the artwork*. It looks the same in light and dark mode. Without a cover, the panel looks as it does with the setting off.

### Not goals

Resizing the panel by dragging, switching to Compact automatically in a small window, moving buttons around, other play buttons or icon animations, and changing buttons outside the panel. The first two were in the mockup. Layout is now something you choose, so they would work against it.

### It has failed if

A control is lost or hard to hit, the panel uses noticeably more power than today, text is hard to read on any cover, or music stutters while a song is measured.

## What was tried

| Tried | Result |
| --- | --- |
| The positions below, at every width from 940 to 3840 px | Nothing overlaps. The line stays at least 8.9 px above the buttons |
| All three seek bars, drawn by Qt | They match the mockup. Still pictures only |
| A Quilt style with a gradient rim drawn by a `painter` | Works. A `scale` in the style shrinks the face and **not the rim**, so the whole face has to be scaled |
| Changing the panel's theme while it runs, with `ThemeScope.spec` | Works, with no reload |
| A click area that follows a line, with `containmentMask` | Works |
| Colours picked from 12 made-up covers by the rule in phase 4 | All usable. White text had a contrast of at least 6.5 to 1 |
| Measuring a 5-minute Opus file with ffmpeg and plain Python | 0.45 s, 400 bytes kept |

**Not tried:** the wave in motion with a real graphics card, loudness and colours with real music and covers. Phases 3, 4 and 5 each end with you looking at it.

## Approaches

| | For | Against |
| --- | --- | --- |
| **Positions from one function, drawn by QML (chosen)** | Four layouts are four sets of numbers. They can be tested at every width without a window | Positions are numbers and not anchors |
| Four QML files, one per layout | Each is easy to read alone | Four copies of every button and rule |
| Draw the seek bar with a shader | The cheapest wave | A build step for shaders, on three platforms. Worth it only if phase 3 measures too much |

For loudness, **ffmpeg (chosen)** is already needed for imports. Kroma does not ship it, so a computer without it gets the straight line. Qt's own decoder needs no extra program but takes more code around threads.

## Rules for every phase

- One phase at a time, in order. Each leaves the app working. **Stop after each phase so the user can look and commit. Never commit, and add no AI attribution.**
- Write the failing tests first and see them fail.
- After each phase run `python -m pytest -q -m "not gui"` and `python scripts/test-gui`. Note which tests fail before you begin.
- Tests run offscreen. Ask before using `KROMA_TEST_ONSCREEN=1`. Never test against a real vault.
- Python 3.12, and no new dependencies. There is no numpy.
- `tests/test_theme_guards.py` holds: colours only in the palette files, no `Text`, only declared style names, and nothing outside the theme reads `tokens`.
- In QML, do not name a property `top`, `bottom`, `left` or `right`. `Item` has them already, and the file will not load.
- Offscreen tests do not draw blurred or masked covers. Check those by eye.

**[Every panel can have a window of its own](WINDOWS_PLAN.md), phase 7, changes the same files.** Do this plan first. That phase then adds forms for windows narrower than 940 px to `place()`.

## Files

| File | Job | Phase |
| --- | --- | --- |
| `gui/Nocturne/look/DomeStyle.qml`, `DomeRim.qml` | How a dome looks | 1 |
| `gui/components/playback/PlayPauseGlyph.qml` | The icon that changes shape | 1 |
| `gui/components/playback/PlayerLayout.js` | Where everything goes | 2 |
| `gui/components/playback/SeekLine.js` | The line: points, nearest point, wave and bars | 2, 3, 5 |
| `gui/components/playback/SeekBar.qml` | Draws the line and handles the mouse | 2, 3, 5 |
| `gui/components/playback/PlayerBar.qml` | The panel, placed by `PlayerLayout.js` | 1 to 5 |
| `gui/App/Appearance.qml`, `gui/views/settings/tabs/AppearanceTab.qml` | The settings | 2 to 5 |
| `gui/Nocturne/NocturneCover.qml` | The palette made from a cover | 4 |
| `gui/components/playback/PlayerBackdrop.qml` | The cover fading into the panel | 4 |
| `app/artwork/palette.py`, `app/viewmodels/artwork_palette_view_model.py` | Picking the colours | 4 |
| `app/audio/loudness.py`, `app/audio/loudness_store.py`, `app/viewmodels/loudness_view_model.py` | Measuring and keeping loudness | 5 |

## The phases

| Phase | What you will notice |
| --- | --- |
| 1. Buttons | Domes and the new play icon, in today's panel |
| 2. Layouts | The new panel, with No arc, Half arc, Full arc and Compact |
| 3. Wave | The Seek bar setting, with Straight and Wave |
| 4. Cover colours | The Cover colours setting |
| 5. Bars | The third seek bar |
| 6. Finish | Nothing new |

Phases 3, 4 and 5 need phase 2 but not each other.

## Phase 1: Buttons

**Files:** create `DomeStyle.qml`, `DomeRim.qml` and `PlayPauseGlyph.qml`. Change `NocturneColors.qml`, `NocturneDark.qml`, `NocturneLight.qml`, `NocturneLook.qml` and `PlayerBar.qml`. Tests in `tests/test_player_bar.py`.

**Provides:** named kinds `playerKey` and `playerPlay`. `PlayPauseGlyph` with `playing: bool`, `ink: color`, `size: real`, and `progress: real`, where 0 is play and 1 is pause.

New colours in the palettes:

| Role | Dark | Light |
| --- | --- | --- |
| `keyTop`, `keyBottom` | foreground at 15 % and 5 % over `playerBar` | `#FFFFFF`, `#ECEFF5` |
| `rimTop`, `rimBottom` | white at 30 % and 5 % | white, and `#111318` at 12 % |
| `playRimTop`, `playRimBottom` | white at 55 % and 10 % | the same |
| `keyShadow` | black at 45 % | `#1E223C` at 22 % |
| `keyInset` | black at 40 % | the same |

- `DomeStyle` takes `faceTop`, `faceBottom`, `rimTop`, `rimBottom`, `rimWidth` and `ink`. At rest its elevation is 1 with a shadow 3 px down and 8 px of blur. Pressed is −0.7 with a dark inset 2 px down and 5 px of blur. Hovered is 13 % lighter, or 3 % darker for light keys. Focus shows the usual ring. `DomeRim` is its painter: a ring filled with a gradient from top to bottom.
- `playerKey` uses the key colours and a 1 px rim. `playerPlay` runs from the accent with 9 % white to the accent with 5 % black, has a 1.5 px rim, and uses `accentInk`.
- Each dome is scaled to 0.96 while pressed: its face, rim and icon, by the component and not the style. The button keeps its size, or a press at its edge ends outside it and does not count.
- The glyph is two four-point shapes on a 24 × 24 grid, filled and outlined in `ink` with a 2.6 px round outline. Each point moves in a straight line between its two places:

| Shape | Play | Pause |
| --- | --- | --- |
| Left | (6, 4.6) (12.8, 8.4) (12.8, 15.6) (6, 19.4) | (6.4, 4.8) (9.2, 4.8) (9.2, 19.2) (6.4, 19.2) |
| Right | (12.4, 8.2) (19.4, 12) (19.4, 12) (12.4, 15.8) | (14.8, 4.8) (17.6, 4.8) (17.6, 19.2) (14.8, 19.2) |

- [x] Write the failing tests:
  - `test_play_changes_shape_with_playback`: `progress` settles at 1 after playback starts and at 0 after it stops, also when a media key did it.
  - `test_the_icon_jumps_with_reduced_motion`: `progress` is 0 or 1 in the same frame.
  - `test_pressing_play_twice_quickly_ends_on_the_right_icon`.
  - `test_domes_have_no_coloured_shadow`: `keyShadow` is the only shadow colour, and it does not change with the accent.
- [x] See them fail.
- [x] Add the colours, `DomeStyle`, `DomeRim` and both named kinds.
- [x] Add the glyph. A `SpringAnimation` moves `progress` with a small overshoot, over about 0.3 s. It is limited to −0.12 to 1.12, and off with **Reduce motion**.
- [x] Use them in `PlayerBar.qml`. The existing names, tips and `Qt.TabFocus` stay. The glyph replaces `contentItem`, so check that a screen reader still hears "Play" or "Pause".
- [x] Run the tests and look at both modes with `scripts/preview-quilt`.

**Done when** the buttons match the mockup in light and dark mode, and album pages and tiles look as before.

## Phase 2: Layouts

**Files:** create `PlayerLayout.js` and `SeekLine.js`. Change `SeekBar.qml`, `PlayerBar.qml`, `VolumeControl.qml`, `Appearance.qml`, `AppearanceTab.qml` and `tests/js_library.py`. New tests in `tests/test_player_layout.py`. More in `tests/test_player_bar.py`, `tests/test_app_module.py` and `tests/test_settings_tabs.py`.

**Provides**

- `PlayerLayout.place(layout, width)` returns `height`, a `[x, y, w, h]` for every item, and `seek: { x0, x1, y, rise, amp, centred }`.
- `SeekLine.make(width, rise)`, and on what it returns: `length`, `at(s)` giving `{ x, y, nx, ny }` with the way out of the line, and `nearest(x, y)` giving 0 to 1. The line's ends are at y = 0 and its middle at −`rise`.
- `SeekBar` keeps `position`, `duration`, `interactive`, `seeked` and `scrubbing`, and gains `rise: 0` and `look: "straight"`. With those values it works on its own, as `gui/previews/QuiltPreview.qml` uses it.
- `Appearance.playerLayout`, `playerLayoutKeys` and `playerLayoutLabels`.

**Positions.** `W` is the width and `c` its half. `clamp(v, a, b)` limits `v`.

| | No arc, Half arc, Full arc | Compact |
| --- | --- | --- |
| Set first | `s = clamp(0.225 W, 238, 330)`, `rise` = 0, 21 or 42, `y = 25 + rise` | `M = clamp(0.17 W, 128, 250)`, `X = 70 + M` |
| Height | 104 | 54 |
| Cover | 18, 20, 64, 64 | 9, 8, 38, 38 |
| Text | 96, 26, s − 114, 52 | 58, 7, M, 40 |
| Shuffle | c − 126, 46, 36, 36 | W − 254, 12, 30, 30 |
| Previous | c − 79, 45, 38, 38 | X, 12, 30, 30 |
| Play | c − 27, 37, 54, 54 | X + 36, 8, 38, 38 |
| Next | c + 41, 45, 38, 38 | X + 80, 12, 30, 30 |
| Repeat | c + 90, 46, 36, 36 | W − 222, 12, 30, 30 |
| Seek bar | s to W − s, ends at y, bars 21 up | X + 162 to W − 312, at 27, bars 32 centred |
| Time played | s, y + 9, 44, 16, left | X + 110, 19, 44, 16, right |
| Length | W − s − 44, y + 9, 44, 16, right | W − 304, 19, 44, 16, left |
| Heart | W − 224, 34, 36, 36 | W − 190, 12, 30, 30 |
| Backing track | W − 186, 34, 36, 36 | W − 158, 12, 30, 30 |
| Mute | W − 148, 34, 36, 36 | W − 126, 12, 30, 30 |
| Volume | W − 108, 45, 88, 14 | W − 94, 20, 78, 14 |

- [x] Let `load()` in `tests/js_library.py` take a `folder`, with today's as the default.
- [x] Write the failing tests:
  - `test_nothing_overlaps_at_any_width`: the four layouts, from 940 to 3840 px in steps of 10. Every item is inside the panel, and none touches another.
  - `test_the_line_clears_the_buttons`: at least 8 px at those widths.
  - `test_the_line_goes_through_its_ends_and_middle`, for a rise of 0, 21 and 42.
  - `test_nearest_undoes_at`: for 0, 0.1 … 1, within 0.005.
  - `test_clicking_the_line_seeks_there`: real clicks at 10, 50 and 90 % of the line in each layout, within 1 % of the song.
  - `test_the_space_under_the_arc_does_not_seek`: a click between Shuffle and the line's end changes nothing.
  - `test_a_song_that_ends_during_a_drag_is_not_seeked`: the next song starts at its beginning.
  - `test_nothing_playing`: no handle, and clicks on the line do nothing.
  - `test_a_long_title_and_a_private_session`: at 940 px, in every layout, the text is cut off with "…" and nothing leaves the panel.
  - `test_the_layout_setting`: it changes the panel at once, lasts over a restart, and an unknown value gives Half arc without being overwritten.
  - `test_tab_order`: Shuffle, Previous, Play, Next, Repeat, heart, backing track, Mute in every layout, though Compact draws Shuffle elsewhere.
- [x] See them fail, then add the two scripts. The line is part of a circle through its ends and middle, and a straight line when `rise` is 0.
- [x] Rebuild `SeekBar`. The rail is 2.5 px, the played part 3.5 px in the accent gradient with a soft glow, and the handle 9 px, growing on hover. A `containmentMask` lets it take the mouse only from 8 px below the line to 4 px above the tallest bar. Hovering shows the time under the pointer in a tooltip.
- [x] Cancel a drag when the song changes. Today it would seek in the new one.
- [x] Place everything in `PlayerBar.qml` from `place()`. In Compact, "Private session" replaces the artist, because there is no third line. The volume slider gets a visible 11 px handle.
- [x] Changing the arc animates over `durationLayout`. Changing to or from Compact happens at once, so the pages above are laid out only once.
- [x] Add the **Player** section with **Layout**, segmented. Check that all four names fit, and widen the control if not.
- [x] Change `test_the_buttons_keep_clear_of_each_other_in_the_smallest_window`, which expects the old rows. It has to check the same things.
- [x] Run the tests. Look at each layout at 940, 1280 and 1920 px, in both modes.

**Done when** all four layouts work, and nothing that could be done from the old panel is missing.

## Phase 3: Wave

**Files:** `SeekLine.js`, `SeekBar.qml`, `PlayerBar.qml`, `Appearance.qml`, `AppearanceTab.qml`. Tests in `test_player_layout.py` and `test_player_bar.py`.

**Provides:** `SeekLine.wave(line, from, to, phase, strength)`, a list of points. `SeekBar.look: "wave"` and `SeekBar.playing`. `Appearance.playerSeekBar` and its keys and labels.

At distance `s` along the line, the wave is `5 × strength × sin(s / 4.6 − phase)` px away from it. It fades in over the first 16 px and out over the last 20 px before the handle. `phase` grows by 3.2 a second. `strength` goes from 0 to 1 in a quarter of a second when playback starts, and back when it stops.

- [x] Write the failing tests:
  - `test_the_wave_starts_and_ends_on_the_line`, and is never more than 5 px from it, for each arc.
  - `test_a_song_just_started`: no error and no spike with less than 36 px played.
  - `test_the_wave_rests`: nothing is animated when paused, with another seek bar, with **Reduce motion** on, or while the window is minimized or hidden.
  - `test_the_seek_bar_setting`: as for the layout.
- [x] See them fail and implement, with one `FrameAnimation`.
- [x] **Measure before going on.** Compare the processor use of a playing song with Straight and with Wave, for 60 s each, on the user's desktop. **Ask first, since it opens a window.** If Wave adds more than 3 % of one core, draw it 30 times a second and measure again. If that is not enough, stop and talk about the shader.
- [ ] The user looks at it in motion.

**Done when** the wave is smooth and within that limit.

## Phase 4: Cover colours

**Files:** create `NocturneCover.qml` and `PlayerBackdrop.qml`. Change `palette.py`, `artwork_palette_view_model.py`, `Nocturne.qml`, `Appearance.qml`, `main.qml`, `PlayerBar.qml`, `AppearanceTab.qml` and `gui/previews/QuiltShowcase.qml`. Tests in `tests/test_artwork_palette.py`, `tests/test_player_bar.py` and `tests/test_theme_guards.py`.

**Provides:** `extract_panel(data: bytes) -> dict[str, str]` with `deep`, `mid`, `hot` and `warm`, or `{}`. `artworkPaletteVM.panel`, a map that changes together with `palette`. `Appearance.playerCoverColours` and `Appearance.player`, the theme for the panel.

The rule that was tried. `_accent()` and `luminance()` are already in the file:

```python
def extract_panel(data):
    # Opened, shrunk and cleared of transparent pixels as in extract_palette().
    quantized = image.quantize(colors=16, method=Image.Quantize.FASTOCTREE, kmeans=2)
    # One entry per colour: share of the picture, hue, lightness, saturation,
    # chroma (largest channel minus smallest) and rgb.
    if max(c.chroma for c in colours if c.share > .004) < .08:      # a grey cover
        return dict(deep=_accent(0, 0, .008), mid=_accent(0, 0, .035),
                    hot=_accent(0, 0, .09), warm=_accent(0, 0, .78))
    main = max(colours, key=lambda c: c.share * c.chroma ** 1.5)
    near = [c for c in colours if c.chroma > .15 and c.share > .02 and gap(c.hue, main.hue) < .17]
    second = max(near, default=main,
                 key=lambda c: c.share * c.chroma * (.15 + 6 * gap(c.hue, main.hue)))
    light = max(colours, key=lambda c: luminance(c.rgb) * min(1, c.share / .01)
                                       * (1 if c.chroma > .05 else .8))
    light_saturation = min(light.saturation, .95) if light.chroma > .05 else 0
    if luminance(light.rgb) < .35:                                  # nothing light in it
        light, light_saturation = main, .7
    saturation = min(main.saturation, .75)
    return dict(deep=_accent(main.hue, saturation, .012),
                mid=_accent(main.hue, saturation, .055),
                hot=_accent(second.hue, min(second.saturation, .7), .13),
                warm=_accent(light.hue, light_saturation, .72))
```

`gap` is the shorter way round the colour circle, from 0 to 0.5. The third number of `_accent()` is a brightness, so the contrast does not depend on the cover.

| Part of the panel | Colour |
| --- | --- |
| Background | `deep` on the left to `mid` at 62 %, then to `mid` with 22 % `hot`. A soft glow of `hot` at 62 % comes from above the right side |
| Text | White, and white at 80 % and 75 % |
| Play, played part, lit buttons | `warm`, with `deep` for the play icon |
| Previous and Next | White at 22 % to 9 % over `mid`, with a rim of white at 42 % to 8 % |
| Cover | As tall as the panel and 2.4 times as wide, cropped. Solid to 14 % of its width, half gone at 34 %, gone at 60 % |
| Text position | 22 px further right, or 12 px in Compact, and that much narrower |

- [x] Write the failing tests:
  - `test_panel_colours_are_readable`: for plain red, blue, yellow, black, white and grey, and a cover of two colours. White on every step from `deep` to `hot` is at least 4.5 to 1, and `warm` on `deep` at least 7 to 1.
  - `test_the_main_colour_wins`: a red disc on cream gives a red `mid` and a cream `warm`.
  - `test_unusable_art_has_no_panel_colours`, and a late result does not replace the current cover's.
  - `test_the_accent_is_unchanged`: `extract_palette()` returns what it does now.
  - `test_cover_colours_do_not_need_follow_the_artwork`, and the rest of the app keeps its accent.
  - `test_a_song_without_a_cover_uses_the_normal_panel`, also going from one with a cover to one without and back.
  - `test_light_mode_looks_the_same_with_cover_colours`: the panel's text is white.
- [x] See them fail, then add `extract_panel()` and the `panel` map. One background job makes both maps.
- [x] In `main.qml`, ask for colours when `followArtwork` **or** `playerCoverColours` is on.
- [x] Add `NocturneCover.qml`, a `NocturneColors` built from the map. Add it to the files that may hold colours in `test_theme_guards.py`. `Appearance.player` is a `Nocturne` that uses it for both modes, or is `Appearance.shell` when the setting is off or there are no colours. `PlayerBar` sets `S.ThemeScope.spec: Appearance.player`, so every label and button follows. Check that tooltips and menus from the panel are still readable.
- [x] Add `PlayerBackdrop`, with the mask made as in `CoverArt.qml`. Clicking the cover still opens Lyrics. The colours fade over `durationSlow` when the song changes.
- [x] Add the **Cover colours** switch. Its explanation: "Fill the player with the colours of the playing track's cover."
- [ ] The user looks at it with 20 real covers, including a black and white one and a very bright one. Correct the rule here if some look wrong.

**Done when** the user is happy with those covers.

## Phase 5: Bars

**Files:** create `loudness.py`, `loudness_store.py` and `loudness_view_model.py`. Change `app/utils/proc.py`, `app/utils/library_paths.py`, `app/bootstrap.py`, `app/main.py`, `app/smoke.py`, `SeekLine.js`, `SeekBar.qml`, `PlayerBar.qml`, `Appearance.qml`, `AppearanceTab.qml` and `scripts/preview-quilt`. New tests in `tests/test_loudness.py`. More in `test_player_layout.py` and `test_player_bar.py`.

**Provides**

- `read_ffmpeg(command, cancelled: threading.Event | None = None, timeout=60) -> bytes` in `proc.py`. It returns what ffmpeg writes, and fails with the same errors as `run_ffmpeg()`. It ends ffmpeg when `cancelled` is set or the time is up.
- `measure(path: Path, cancelled=None) -> bytes`: 400 values, or `b""` if there is nothing to show.
- `LoudnessStore(db_path)` with `get(track_id, category, path) -> bytes | None`, `put(track_id, category, path, levels)` and `close()`.
- `loudnessVM` with `wanted: bool`, set by the panel, `levels: list`, 400 numbers from 0 to 1 or empty, and `shutdown()`, which sets `cancelled`.
- `SeekLine.bars(line, levels, step, amp, centred)`, a list of `[x1, y1, x2, y2]`.

**How it goes**

1. While `wanted` is true, a new song or a switch to its backing track asks for its levels. `levels` is emptied at once, so the last song's bars never show.
2. The store is asked first. It is `loudness.db` in the vault's `.data` folder, made like `covers.db`: one connection per thread, and safe to delete. A row counts only if the file's size and modified time are the same. That also covers a number reused by a new song.
3. Otherwise ffmpeg reads the file the player opened, `AudioImportService.resolve_track(track, category)`, as 4000 samples a second in one channel. This runs in a thread pool with one thread. A song that is no longer wanted is dropped before it starts, and its late result is stored but not shown.
4. The samples are cut into 400 equal parts, and each gives its RMS, using `math.sumprod`. The level is `min(1, (rms / loud) ** 1.5)`, where `loud` is the 95th percentile. One loud click then does not flatten the rest. Silence, or fewer than 400 samples, gives `b""`.

Bars are 3 px wide, one every 5 px, and at least 2 px tall. Each shows the loudest level in its part of the song. In the arc layouts they stand on the line and lean with it. In Compact they are centred on it.

- [x] Write the failing tests:
  - `test_a_loud_middle_gives_tall_bars_in_the_middle`: a made file, quiet, loud, quiet.
  - `test_silent_short_and_damaged_files`: `b""`, and no error reaches the player.
  - `test_without_ffmpeg`: the line is straight, and the setting stays on Bars.
  - `test_a_changed_file_is_measured_again`, and an unchanged one is not, also after a restart.
  - `test_skipping_quickly`: after 20 skips in a row, only the first and last songs are measured, and only the last one's bars show.
  - `test_the_backing_track_has_its_own_bars`.
  - `test_nothing_is_measured_unless_bars_are_chosen`.
  - `test_closing_while_measuring`: the app closes without waiting for ffmpeg, and no process is left.
  - `test_bars_follow_the_line`: each one starts on it, for each arc, and none leaves the panel.
- [x] See them fail, then build it from `proc.py` upwards. Shut the view model down in `app/bootstrap.py` with the others, and close the store in `_release_vault()`, or Windows cannot delete the smoke test's vault. Give the preview a stand-in for `loudnessVM`.
- [x] Draw the bars as two shapes, played and unplayed, rebuilt only when the position reaches the next bar.
- [x] Add **Bars** to the setting. If ffmpeg is missing, say so under it: "Bars need ffmpeg, which is not installed. The straight line is shown instead."
- [ ] The user listens to a quiet, a loud and a varied song. If loud songs look like a solid block, raise the power of 1.5.

**Done when** the bars match what is heard, and playback does not stutter while a song is measured.

## Phase 6: Finish

- [x] Update `gui/README.md`, `docs/VIEWMODELS.md` (`panel` and `loudnessVM`), `docs/architecture/cross-cutting/persistence.md` (`loudness.db`), `docs/architecture/cross-cutting/degradation.md` (no ffmpeg), `docs/architecture/03-components/interface.md` and `artwork.md`. The changelog has no file for the next version yet: its text is at the end of this plan.
- [x] Backups leave `loudness.db` out. Add a test that says so, since it can always be made again.
- [x] Run every test, the smoke test (`--smoke-test`), and `scripts/check-docs`, which must report nothing new.
- [x] Try each setting once in a release build on Linux. It has to include `QtQuick.Shapes`.
- [ ] The same on Windows.
- [x] Set the status at the top of this plan, and write down what turned out differently.

## Decided for you

Say so if you want any of these otherwise.

1. **Deck with an arc and Straight are what everyone starts with**, also people who update. The user chose these.
2. **The heart sits with the buttons on the right.**
3. **Only the panel's buttons become domes.** Play buttons on albums and pages stay as they are. The user may want the same look on other buttons later: `DomeStyle` takes its colours as properties, so that is a new named kind and not a new style.
4. **No dragging and no automatic Compact.** You choose both in settings.
5. ~~Changing the layout or Compact is instant.~~ The user wanted every change animated: see [Lower with Straight, and everything moves](#lower-with-straight-and-everything-moves).

## What turned out differently

**Phase 1**

- The face, rim and icon shrink, and not the button. A shrinking button slipped out from under a press at its edge, and the click was lost. `test_a_press_at_the_very_edge_of_a_button_counts` holds this.
- A `Shape` sizes itself to what it draws, which put the pause icon 2 px off centre. It sits in an item of a fixed size. The seek bar in phase 2 needs the same care.
- The Play button gets a visible focus ring, in the text colour. It had none before.
- This branch needs the local Quilt build (`scripts/build-quilt --source ../quilt`). The pinned release does not have `panelsPulledShut`, and the window does not load with it.

**Phase 2**

- The seek bar is drawn with strokes. Qt smooths a filled outline badly along an edge that is nearly level, and the half arc showed steps. A stroke has one colour, so the played line is 16 strips side by side, each a little nearer to the second accent.
- All of the line is drawn once, and a song that plays on only moves the edge it is cut off at.
- `place()` takes the height of the arc as a third value, which is how changing the arc animates.
- New windows open 800 px tall, not 780. The panel is 18 px taller than the old one, and the sidebar's last entry no longer fitted.

**Phase 3**

- The wave is not drawn anew as it drifts. Rebuilding its curves cost 4 to 5 % of a core at 30 times a second. Now one drawing of it slides along the line, or turns round the middle of the arc's circle, and only its two short ends are drawn again.
- What is left is the cost of redrawing the window at all, so it moves 24 times a second with a `Timer`, about 0.6 px at a time. A `FrameAnimation` would redraw at the screen's full rate.
- Measured in the real window, on a virtual desktop with the real graphics card, so no window opened on the user's: Straight 0.7 % of a core and Wave 3.7 % on a page where nothing else moves. Next to the song list, whose playing row is animated already, 5.9 % and 6.9 %.
- With **Reduce motion** the wave is there and stands still.
- `SeekLine.wave(s, reached, slide)` gives one distance from the line, and `SeekLine.path()` turns it into a drawing. `Appearance` offers Bars from phase 5.

**Phase 4**

- `artworkPaletteVM.panel` has a signal of its own, `panelChanged`. While a new cover is read `palette` is empty and `panel` still holds the last cover's colours. Emptying both made the whole player blink to its plain look between two songs.
- The seek handle's ring has a colour of its own, `handleRing`: the accent, or the cover's `deep`. A cream ring on a cream line could not be seen.
- In cover colours the whole left end of the panel opens Lyrics, and pointing at it shows a small arrow. The cover has no edge there.
- Tried with 12 made covers, among them black and white, bright yellow, white with a small red mark, neon on black, and a patchwork. Not with real ones.

**Phase 5**

- The store closes its connection after every song it is asked about, so `_release_vault()` did not have to change. Windows can always delete the vault.
- The loud level is the 95th percentile, or a tenth of the peak if that is more. In a song that is nearly all silence, the 95th percentile is the silence, and its noise filled the panel.
- A song with nothing to show is not kept in `loudness.db`. It is read again the next time, in case the file could not be read just then.
- An upright mark takes the place of the round handle, and there is no line under the bars, as in the mockup.
- The bars are drawn again only when the position reaches the next one. Dragging across all of them at 1920 px keeps the full frame rate, at 18 % of a core.
- `loudnessVM.available` says whether ffmpeg is there. The note under the setting uses it.

**Phase 6**

- Panels got windows of their own on `unstable` while this was built, and those can have a player too and be 320 px wide. Below 940 px, `place()` now leaves out what has no room, from the volume slider first to the heart last. The arc is a quarter as high there. The main window is never that narrow.
- The first Linux release build showed no bars. PyInstaller puts the app's own libraries in `LD_LIBRARY_PATH`, and a system ffmpeg of the same library version loads those and stops. `run_ffmpeg()`, which imports and MP3 export use, had the same fault before. Both now start ffmpeg without them. Plugins still get that variable.
- Every player sets `loudnessVM.wanted`. One that closes does not switch the bars off for the others.
- In a narrow window with an arc, the cover does not spill into the panel. The time is at the left end there, and could not be read on a white cover. The colours stay, and the cover is a small picture.
- A drag that leaves the seek bar goes on by where the pointer is across it. Measured from the middle of the arc's circle, a pointer 300 px below the line was at the end of the song.
- A drag is dropped when another song starts, and no longer when the details of this one are saved.
- After ffmpeg is installed, **Re-check** in Settings → Dependencies brings the bars at once.

### Three layouts, after phase 6

The user looked at the result and asked for three layouts, an arc that can be set, and Compact as a switch for all of them.

- *No arc*, *Half arc* and *Full arc* became **Deck** with **Arc** and **Arc size**. *Compact* became **Inline** with Compact on. **Edge** is new: it is the seek bar of the first round's Horizon mockup.
- Deck in its normal size has every position it had, at every width of the main window. The old Compact is within 2 px of Inline with Compact on.
- `place(layout, compact, width, arc, spilled)` takes the arc as a part from 0 to 1. `seek.hang` replaced `seek.centred`: it says how much of a bar is below the line. In Deck they stand on it, in Inline it is through their middle, and in Edge they hang from it, because over it is the page.
- Edge takes clicks from 4 px above its line to just below its bars, so the page keeps its own. The line runs into the window's sides, and the handle stops there.
- The middle one of the five arc sizes is 25 px high. *Half arc* was 21, which is 50 % and can be set with Ctrl.
- `SliderSetting` has `fineStep` for this. Quilt's slider has no such thing: it is told of a smaller step while Ctrl is held.
- The four old values of `playerLayout` were never in a release, so nothing converts them. They count as unknown, which gives Deck.

### Lower with Straight, and everything moves

Asked for after the three layouts: a lower panel while the seek bar is Straight, and an animation for every change of the player's settings.

- `place()` has a sixth value, `slim`. It only takes height off. Everything keeps its size and its place across, so changing the seek bar moves little.
- The height goes by the setting and not by what the song has. A song without bars would make the panel jump otherwise.
- `PlayerLayout.between(from, to, part)` is a place part of the way from one to another. `PlayerBar` keeps the place it was at when a setting changed, and moves from there to the new one in `durationSlow`, 0.34 s. A second change on the way starts from where things are.
- What only one of the two places has room for fades, which happens only in windows narrower than the main one gets.
- The window's width is not animated, so nothing lags behind while a window is resized.
- Bars sink into the line before it takes over. The loudness is let go of at once, so the seek bar keeps the last heights for it. A wave rises only as far as the bars have gone down.
- The panel's own colour no longer changes with the theme in cover colours. The cover's colours fade in over it, and out again. The colours of the buttons and the text still change in one step.
- The panel's real height moves, so the page above is laid out on every frame. Measured in the real window on a virtual desktop, 1600 and 2690 px wide, on three pages and with ten changes: 60 frames a second and none late. The dearest, Deck to Edge with bars, takes 11 ms of processor time a frame, or 16 in the wide window.
- The smallest height a window can have goes by the height the panel will have (`restingHeight`), so it changes once.

### The changelog

- No changelog is open for the version after 1.4.0, and its number is not decided here. This is for whoever writes it:

  > ### New player
  >
  > The panel at the bottom has been redrawn. The seek bar arches over raised buttons, and play turns into pause. Settings → Appearance → Player has three layouts: **Deck**, with an arc you can set, **Edge**, with the seek bar along the top of the panel, and **Inline**, with everything in one row. **Compact** makes any of them smaller, and everything moves to its new place when you change them. The seek bar can be a straight line, a wave that drifts while music plays, or bars that show how loud the song is along its length. **Cover colours** fills the player with the colours of what is playing.
