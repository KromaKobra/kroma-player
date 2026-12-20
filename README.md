<div align="center">

<img src="assets/icon.png" width="120" alt="Kroma Player logo">

# Kroma Player

### A library and player for the music you own

**Import, organize and play** your local files.<br>
The whole app takes its color from the cover art.

[![Latest release](https://img.shields.io/github/v/release/KromaKobra/kroma-player?style=for-the-badge&label=Release&labelColor=black&color=6654E4)](https://github.com/KromaKobra/kroma-player/releases/latest)&nbsp;&nbsp;
![Windows and Linux](https://img.shields.io/badge/Windows_%26_Linux-x86__64-6654E4?style=for-the-badge&labelColor=black)&nbsp;&nbsp;
[![Discord](https://img.shields.io/badge/Discord-Join-6654E4?style=for-the-badge&logo=discord&logoColor=white&labelColor=black)](https://discord.gg/sGgZGGggmE)&nbsp;&nbsp;
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Donate-6654E4?style=for-the-badge&logo=kofi&logoColor=white&labelColor=black)](https://ko-fi.com/kromakobra)

[**Install**](#install) &nbsp;·&nbsp; [**Features**](#features) &nbsp;·&nbsp; [**Releases**](https://github.com/KromaKobra/kroma-player/releases) &nbsp;·&nbsp; [**Documentation**](docs/README.md)

<br>

<img src="docs/img/screenshot.webp" width="840" alt="Kroma Player showing a grid of album covers, with synced lyrics for the playing song in a panel beside it">

<sub>Albums on the left, synced lyrics on the right. Drag panels wherever you want them.</sub>

</div>

## What is Kroma Player?

Kroma Player is a desktop app for people who keep their own music. Import your files, and browse them by song, album, artist or playlist. There is no account to make.

Your library lives in one folder, called a vault. Imported songs are copied there as Opus, and your original files are left alone.

## Features

- **Panels:** keep lyrics, the queue or artwork beside your library, and [save the layout as a workspace](docs/quilt/shell/README.md). Built with [Quilt](https://github.com/KromaKobra/quilt).
- **Search:** results as you type, with filters such as `bpm>120`.
- **Lyrics:** find them online or write your own. Click a synced line to jump to it.
- **Home page:** made from your listening history, which stays on your computer.
- **Backup and export:** back up the whole vault, or export songs as MP3 or Opus.
- **Plugins:** add online sources and tools, or [write your own](docs/PLUGIN_API.md).

## Colors

The interface follows the cover art of the playing track, in dark or light mode. You can also pick one accent color, or [replace the interface entirely](docs/GUI_API.md).

| Sunset cover | Teal cover | Forest cover, light mode |
| :---: | :---: | :---: |
| ![Kroma Player tinted deep red by a sunset cover](docs/img/color-sunset.webp) | ![Kroma Player tinted teal by a cover of green waves](docs/img/color-tide.webp) | ![Kroma Player in light mode, tinted green by a forest cover](docs/img/color-forest.webp) |

## Install

Install [ffmpeg](https://ffmpeg.org), which Kroma Player uses to convert audio, then get the app from the [latest release](https://github.com/KromaKobra/kroma-player/releases/latest).

| System | Install ffmpeg | Download |
| --- | --- | --- |
| Windows | `winget install Gyan.FFmpeg` | `KromaPlayerSetup-<version>-x86_64.exe` |
| Ubuntu | `sudo apt install ffmpeg` | `kroma-player-<version>-x86_64.AppImage` |
| Fedora | `sudo dnf install ffmpeg-free` | `kroma-player-<version>-x86_64.AppImage` |
| Arch Linux | `sudo pacman -S ffmpeg` | `kroma-player-<version>-x86_64.AppImage` |

On Linux, allow the AppImage to run as a program, then open it.

> [!NOTE]
> The Windows installer isn't code-signed yet. If SmartScreen stops it, click **More info**, then **Run anyway**.

Stuck? See the [install guide](docs/install.md).

## Where to go next

| I want to… | Go to |
| --- | --- |
| Update, uninstall or find my files | [Install guide](docs/install.md) |
| Arrange panels and save workspaces | [Workspace guide](docs/quilt/shell/README.md) |
| Write a plugin | [Plugin API](docs/PLUGIN_API.md) |
| Make my own interface | [GUI API](docs/GUI_API.md) |
| Build it from source | [Build guide](docs/building.md) |
| Understand the code | [Documentation](docs/README.md) |
| Report a bug or request a feature | [Issues](https://github.com/KromaKobra/kroma-player/issues) |
| Ask a question | [Discord](https://discord.gg/sGgZGGggmE) |

## Contributing

Bug reports and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) shows where the code lives and how to run the tests.

## License

Kroma Player's code is open source under the [MIT License](LICENSE). The downloads also include libraries with their own licenses, such as [mutagen](https://github.com/quodlibet/mutagen) (GPL) and [Qt](https://www.qt.io/licensing/open-source-lgpl-obligations) (LGPL).
