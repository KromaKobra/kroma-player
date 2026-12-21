# Build guide

Read this if you want to run Kroma Player from a checkout.

**Prerequisites:** none. To use a ready-made build instead, see the
[install guide](install.md).

## What you need

- Python, with the packages in `requirements.txt`
- CMake 3.21+ and a C++17 compiler
- A Qt SDK with Qt Multimedia, from Qt 6.8 up to the version of PySide6 in `requirements.txt`
- [ffmpeg](install.md), to import audio
- [Quilt](https://github.com/KromaKobra/quilt), which the interface is built on. It is required, and `scripts/fetch-quilt` downloads it in the steps below

The Qt SDK is only needed to build. The app runs on the Qt that comes with PySide6. With Nix, `nix develop` provides all of this.

If CMake can't find Qt, set `CMAKE_PREFIX_PATH` to the kit folder containing `lib/cmake/Qt6`. For example, in PowerShell:

```powershell
$env:CMAKE_PREFIX_PATH = 'C:\Qt\6.8.3\msvc2022_64'
```

## Build and run

```sh
git clone https://github.com/KromaKobra/kroma-player.git
cd kroma-player
python -m pip install -r requirements.txt
python scripts/fetch-quilt
python scripts/build-playback
python scripts/build-gui
python run.py
```

| Script | Does | Run it again after |
| --- | --- | --- |
| `scripts/fetch-quilt` | downloads the pinned [Quilt](https://github.com/KromaKobra/quilt) release, which the app and its interface tests need | its pin or the Qt version changes |
| `scripts/build-playback` | compiles the C++ playback controller | changes in `native/playback/` |
| `scripts/build-gui` | compiles the interface | QML changes |

Run all three before the tests or PyInstaller.

## More

- [Native modules](quilt/native.md): build Quilt yourself, and package the app.
- [Workspaces](quilt/shell/README.md): panel layouts, the experimental `--quilt-windows` flag, and `--reset-layout` to open the default layout. The saved layout stays intact until you change the arrangement.
- [Testing](architecture/cross-cutting/testing.md): how the test suite runs.
