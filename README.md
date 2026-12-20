<h1 align=center>Kroma Player</h1>

<div align=center>

![GitHub last commit](https://img.shields.io/github/last-commit/KromaKobra/kroma-player?style=for-the-badge&labelColor=101418&color=9ccbfb)
![GitHub Repo stars](https://img.shields.io/github/stars/KromaKobra/kroma-player?style=for-the-badge&labelColor=101418&color=b9c8da)
![GitHub repo size](https://img.shields.io/github/repo-size/KromaKobra/kroma-player?style=for-the-badge&labelColor=101418&color=d3bfe6)
[![Ko-Fi donate](https://img.shields.io/badge/donate-kofi?style=for-the-badge&logo=ko-fi&logoColor=ffffff&label=ko-fi&labelColor=101418&color=f16061&link=https%3A%2F%2Fko-fi.com%2Fkromakobra)](https://ko-fi.com/kromakobra)
[![Discord invite](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fdiscordapp.com%2Fapi%2Finvites%2FsGgZGGggmE%3Fwith_counts%3Dtrue&query=approximate_member_count&style=for-the-badge&logo=discord&logoColor=ffffff&label=discord&labelColor=101418&color=96f1f1&link=https%3A%2F%2Fdiscord.gg%2sGgZGGggmE)](https://discord.gg/sGgZGGggmE)

</div>

A desktop library manager for the music you have locally.

Image comming soon!

<img width="1920" height="1032" alt="Image" src="" />

---

This README is intentially bare for now. Kroma Player is undergoing a major generation overhaul.

## Install

### Windows

Download from the [releases page](https://github.com/KromaKobra/kroma-player/releases). There are two downloads:

- **`KromaPlayerSetup-<version>-x86_64.exe`**, the installer. Use this one. It installs for your user only, into `%LOCALAPPDATA%\Programs\Kroma Player`, so it needs no administrator rights. Installed copies update themselves.
- **`kroma-player-<version>-windows-x86_64.zip`**, a portable folder. Unzip it anywhere and run `kroma-player.exe`. A portable copy does not update itself: download the new zip and unpack it over the old folder.

The installer isn't code-signed yet, so Windows SmartScreen may say it "protected your PC". Click **More info**, then **Run anyway**.

#### ffmpeg

Kroma Player uses [ffmpeg](https://ffmpeg.org) to read and convert audio, and it doesn't ship with it. Install it once:

```
winget install Gyan.FFmpeg
```

Then sign out of Windows and back in, so programs see the new `PATH`. If you can't change `PATH`, put `ffmpeg.exe` and `ffprobe.exe` next to `kroma-player.exe` instead. Settings → System shows whether it was found.

#### Updates

Kroma Player checks for a new version once a day, and you can check yourself in Settings → System. When there is one, it asks first. **Back up first** opens the library backup. **Update and restart** downloads the update, checks it, installs it, and reopens the app.

When an update changes how your library is stored, Kroma Player first copies the library database aside. The copy is in `.data\upgrade-snapshots\` inside your vault, and the last three are kept. The copy doesn't include your music, so it doesn't replace a backup.

#### Where things are

| What | Where |
| --- | --- |
| Your library: music, database, settings | the vault folder you chose, e.g. `Music\venomvault` |
| Which vault to open | `%APPDATA%\kord\kord-config.json` |
| Log files | `%LOCALAPPDATA%\kord\logs\` |
| Copies taken before a library upgrade | `<vault>\.data\upgrade-snapshots\` |
| The app itself | `%LOCALAPPDATA%\Programs\Kroma Player` |

#### Uninstall

Uninstall Kroma Player from **Settings → Apps**, like any other app. This removes the app only. Your vault and your settings stay where they are.

### Linux

Ubuntu, Fedora and Arch Linux use the same **x86_64 AppImage**. It includes Qt and Quilt.

1. Install FFmpeg for audio conversion. Skip this step if you already have `ffmpeg` and `ffprobe`.

   | Distribution | Command |
   | --- | --- |
   | Ubuntu | `sudo apt install ffmpeg` |
   | Fedora | `sudo dnf install ffmpeg-free` |
   | Arch Linux | `sudo pacman -S ffmpeg` |

2. Download `kroma-player-<version>-x86_64.AppImage` from the [latest release](https://github.com/KromaKobra/kroma-player/releases/latest). Save it in a folder you can write to, such as `~/Applications`, so **Update and restart** can replace it in place.
3. In the file's properties, allow execution as a program. Double-click the file to start Kroma Player. Run it as your regular user.

If the AppImage reports a missing FUSE helper, install `fuse` on Fedora or `fuse2` on Arch. You can also run the AppImage with `--appimage-extract-and-run` to start it without FUSE. In **Settings → System**, check that Kroma Player found FFmpeg and check for updates.


## Build and run from source

Install the Python dependencies, CMake 3.21+, a C++17 compiler and a Qt 6 SDK with Qt Multimedia. Use Qt 6.8 or later up to PySide6's Qt version. Set `CMAKE_PREFIX_PATH` to the kit directory containing `lib/cmake/Qt6`. For example, in PowerShell with the MSVC kit installed, use `$env:CMAKE_PREFIX_PATH = 'C:\Qt\6.8.3\msvc2022_64'`. The Nix development shell includes the build dependencies.

Run these commands from the repository root.

```sh
python scripts/fetch-quilt
python scripts/build-playback
python scripts/build-gui
python run.py
```

Build playback before running the tests or PyInstaller, and rebuild it after changing `native/playback/`. The plugin uses PySide6's Qt runtime. The Qt SDK is only needed at build time.

`fetch-quilt` downloads the pinned Quilt release. See the [native build guide](docs/quilt/native.md) to build Quilt yourself.

Rebuild the GUI after QML changes. Run `fetch-quilt` again when its pin or the Qt version changes. See [workspaces and layout recovery](docs/quilt/shell/README.md). Detached windows remain experimental behind `--quilt-windows`. Use `--fixed-shell` for the deprecated layout if needed.
