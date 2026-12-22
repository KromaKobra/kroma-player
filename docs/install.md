# Install guide

Read this if you are installing, updating or removing Kroma Player.

**Prerequisites:** none. To run it from a checkout instead, see the
[build guide](building.md).

## Windows

The [releases page](https://github.com/KromaKobra/kroma-player/releases) has two downloads:

- **`KromaPlayerSetup-<version>-x86_64.exe`**, the installer. Use this one. It installs for your user only, so it needs no administrator rights. Installed copies update themselves.
- **`kroma-player-<version>-windows-x86_64.zip`**, a portable folder. Unzip it anywhere and run `kroma-player.exe`. A portable copy does not update itself: download the new zip and unpack it over the old folder.

The installer isn't code-signed yet, so Windows SmartScreen may say it "protected your PC". Click **More info**, then **Run anyway**.

### ffmpeg

Kroma Player uses [ffmpeg](https://ffmpeg.org) to read and convert audio, and it doesn't ship with it. Install it once:

```
winget install Gyan.FFmpeg
```

Then sign out of Windows and back in, so programs see the new `PATH`. If you can't change `PATH`, put `ffmpeg.exe` and `ffprobe.exe` next to `kroma-player.exe` instead. **Settings → System** shows whether it was found.

### Uninstall

Uninstall Kroma Player from **Settings → Apps** in Windows, like any other app. This removes the app only. Your vault and your settings stay where they are.

## Linux

Ubuntu, Fedora and Arch Linux use the same **x86_64 AppImage**. It includes Qt and Quilt.

1. Install ffmpeg. Skip this step if you already have `ffmpeg` and `ffprobe`.

   | Distribution | Command |
   | --- | --- |
   | Ubuntu | `sudo apt install ffmpeg` |
   | Fedora | `sudo dnf install ffmpeg-free` |
   | Arch Linux | `sudo pacman -S ffmpeg` |

2. Download `kroma-player-<version>-x86_64.AppImage` from the [latest release](https://github.com/KromaKobra/kroma-player/releases/latest). Save it in a folder you can write to, such as `~/Applications`, so it can update itself in place.
3. In the file's properties, allow execution as a program. Double-click the file to start Kroma Player. Run it as your regular user.

**Settings → System** shows whether ffmpeg was found.

If the AppImage reports a missing FUSE helper, install `fuse` on Fedora or `fuse2` on Arch. You can also start it without FUSE by running it with `--appimage-extract-and-run`.

To uninstall, delete the AppImage. Your vault and your settings stay where they are.

## Updates

Kroma Player checks for a new version once a day, and you can check yourself in **Settings → System**. When there is one, it asks first:

- **Back up first** opens the library backup.
- **Update and restart** downloads the update, checks it, installs it, and reopens the app.

When an update changes how your library is stored, Kroma Player first copies the library database aside. The last three copies are kept. They don't include your music, so they don't replace a backup.

## Coming from 1.4.0 or older

Kroma Player used to let you replace its whole interface with one made by someone else. Newer versions have one built-in interface and always open that one.

- **Your library, settings and saved layouts stay as they are.** There is nothing to convert.
- **An interface you installed yourself no longer loads.** You can still change the colors in **Settings → Appearance** and [arrange the panels](quilt/shell/README.md) the way you like.
- **Old interface files are not deleted.** They are in `.data/gui/` inside your vault. Kroma no longer reads that folder, so you can delete it if you don't want to keep anything in it.
- **New backups leave that folder out.** A backup you already have keeps its copy.

## Where things are

| What | Windows | Linux |
| --- | --- | --- |
| Your library: music, database, settings | the vault folder you chose, e.g. `Music\venomvault` | the vault folder you chose, e.g. `~/Music/venomvault` |
| Which vault to open | `%APPDATA%\kord\kord-config.json` | `~/.config/kord/kord-config.json` |
| Log files | `%LOCALAPPDATA%\kord\logs\` | none: start the AppImage from a terminal to see the log |
| Copies taken before a library upgrade | `<vault>\.data\upgrade-snapshots\` | `<vault>/.data/upgrade-snapshots/` |
| The app itself | `%LOCALAPPDATA%\Programs\Kroma Player` | wherever you saved the AppImage |
