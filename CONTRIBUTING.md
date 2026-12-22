# Contributing to Kroma Player

## Report a problem

[Open an issue](https://github.com/KromaKobra/kroma-player/issues) with your
Kroma Player version, operating system, steps to reproduce, expected result and
actual result. On Linux, include your desktop and whether it runs on Wayland or X11.

For crashes and errors, use **Copy diagnostic report** in **Settings → System**
and paste the result. Read it first and remove anything you'd rather not share.

## Find the code

| Area | Start here |
| --- | --- |
| Interface | [gui](gui/), [component directory](gui/components/README.md) |
| What the interface can read and call | [viewmodels](app/viewmodels/), [view model reference](docs/VIEWMODELS.md) |
| Library, search and database | [services](app/services/), [search](app/search/), [repositories](app/repositories/) |
| Importing and exporting | [importer](app/importer/), [exporter](app/exporter/) |
| Playback | [audio](app/audio/), [queue](app/queue/), [C++ controller](native/playback/) |
| Plugins | [plugins](app/plugins/), [Plugin API](docs/PLUGIN_API.md) |

The [documentation](docs/README.md) has a guide for common changes, such as
[adding a feature](docs/guides/add-a-feature.md). Read
[Threading](docs/architecture/cross-cutting/threading.md) before changing
anything that runs in the background.

## Test a change

[Build the app](docs/building.md) and install pytest. Run these from the
repository root.

```sh
python -m pytest tests/test_track_query.py   # one file
python -m pytest -m "not gui"                # skip the slower interface tests
python scripts/test-gui                      # the interface tests, before you submit
```

Tests need no display and never touch your own library. Use the closest
[existing test](tests/) as a template for a regression test. A test that loads
the interface's QML builds its engine with `gui_engine` from `tests/conftest.py`,
which adds the interface and Quilt to the import path and sets Nocturne's theme.

The app loads the QML in `gui/` directly, so a change shows the next time you
start it. Check it in light and dark modes, with the window narrow and wide.

## Submit a pull request

Branch from `unstable` and open the pull request against it.

Keep the change focused. Describe the problem, the fix and how you tested it.
Include before and after screenshots for visible changes. If you change
something the [docs](docs/README.md) describe, update them and run
`python scripts/check-docs`. It already reports some older problems, so check
only that you haven't added any.

Contributions are released under the [MIT License](LICENSE).
