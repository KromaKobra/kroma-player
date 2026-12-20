# Native Quilt modules for Kroma

Nocturne uses the [Quilt dock shell](shell/README.md) by default. Install the native runtime and build the GUI before launching or packaging. A failed dock import falls back to the deprecated fixed shell. Use `python run.py --fixed-shell` for explicit recovery.

## Where Quilt comes from

Quilt publishes prebuilt modules with each [release](https://github.com/KromaKobra/quilt/releases): one zip per platform and Qt version, built and tested by Quilt's release workflow. Quilt is a C++ library and its packages are made for C++ applications; Kroma uses only the `qml/` folder in them, the loadable plugins. Kroma pins one release in [packaging/quilt/quilt.lock.json](../../packaging/quilt/quilt.lock.json): the tag, the commit it names, and each zip's SHA-256.

| Script | Needs | Use it to |
|---|---|---|
| `scripts/fetch-quilt` | Python and PySide6 | install the pinned release for this platform and PySide6's Qt into `build/quilt-runtime`. CI and packaging use this. |
| `scripts/fetch-quilt --update vX.Y.Z` | network access to GitHub | pin another release: rewrites the lock from its `SHA256SUMS` and tag. Review the diff. |
| `scripts/fetch-quilt --file ZIP --unpinned` | a Quilt package zip | try a build the lock doesn't list, such as one from a draft release. Nothing checks its hash. |
| `scripts/build-quilt --source ../quilt` | the Qt SDK below, CMake, Ninja, a C++ compiler | build a Quilt checkout, edits included, with Quilt's own CMake. |

`fetch-quilt` checks the zip against the lock, then checks its `quilt-build.json` names PySide6's Qt and this platform before it replaces `build/quilt-runtime`. It does nothing if that build is installed already. Run it again after `build-quilt` to go back to the release. Quilt's licence is installed with the modules, because Kroma's packages include them.

### Move to a new Quilt release

Quilt's [release process](https://github.com/KromaKobra/quilt/blob/main/docs/releasing.md) tests its packages with C++ applications, not with PySide6, so check them here before they are published:

1. Download `release-preview` from Quilt's rehearsal run and unpack it. Run `scripts/fetch-quilt --file` on the zip inside for this platform, with `--unpinned`, then `scripts/smoke-quilt --shell`.
2. Publish the release. A version tag only creates a draft, which `--update` can't see.
3. Run `scripts/fetch-quilt --update vX.Y.Z`, then `scripts/fetch-quilt`, and commit the lock. The tag rebuilds the packages, so their hashes differ from the rehearsal's.

A published release never changes. When PySide6's pin moves to a new Qt, Quilt first needs a new release built for that Qt.

## Toolchain for source builds

| Target | Qt SDK and compiler | Runtime |
|---|---|---|
| Linux x86-64 | Qt 6.12.1 linux_gcc_64, GCC, Ninja | PySide6 6.12.1 wheel |
| Windows x64 | Qt 6.12.1 win64_msvc2022_64, MSVC x64 developer shell, Ninja | PySide6 6.12.1 wheel |

Only `build-quilt` needs this. Install Git, CMake 3.21 or later, a C++17 compiler and Qt Quick, Quick Controls 2 and Shader Tools including qsb. Quilt requires at least Qt 6.8. The build checks the SDK against the exact Qt version reported by the selected Python interpreter. Set CMAKE_PREFIX_PATH to the kit directory containing lib/cmake/Qt6. Keep SDK plugins and libraries off the runtime search path. aqtinstall 3.3.0 cannot install Qt 6.12 for Windows, whose repository moved to one folder per compiler; Qt's own installer can, and so can the CMake script Quilt's release workflow uses, [.github/install-qt.cmake](https://github.com/KromaKobra/quilt/blob/main/.github/install-qt.cmake). The alternative Nix shell uses the PySide6 and SDK pair from the same flake.lock revision, subject to the same configure check. That pairing is development-only and unverified.

## Build and try

Use an activated development environment at Kroma's root.

```sh
python -m pip install -r requirements.txt pytest pyinstaller==6.22.3
python scripts/build-gui
python scripts/fetch-quilt
python scripts/smoke-quilt --shell
python -m pytest -q tests/test_quilt_runtime.py tests/test_fetch_quilt.py tests/test_gui_bundle.py tests/test_gui_packages.py tests/test_smoke_mode.py
python -m PyInstaller --noconfirm kroma-player.spec
python scripts/smoke-quilt dist/kroma-player
```

A running Kroma keeps the Quilt it has loaded until it is restarted. Run `fetch-quilt` before packaging if `build/quilt-runtime` holds a source build.

Both smoke commands use a temporary working directory, the application's disposable smoke vault and offscreen software rendering. They clear developer import paths and require successful quilt and quilt_theme stages in the JSON report. The second loads [Nocturne's theme preview](theme.md) from the official bundle. A source checkout without staged modules can still run the ordinary application smoke test. The explicit Quilt check and frozen smoke always require them.

## Deployment and diagnosis

- Quilt's [packaging/install.cmake](https://github.com/KromaKobra/quilt/blob/main/packaging/install.cmake) installs the modules. Each folder has its generated qmldir and qmltypes and one library, which is both the module and its plugin. QML, JavaScript and compiled shaders are resources inside it. It depends on Qt only, so neither Linux nor Windows has a sibling library to find. Quilt's own themes come along; Nocturne doesn't import them.
- A distribution Qt 6.12.1 build of Quilt referenced Qt_6.12_PRIVATE_API in generated AOT code. The PySide6 wheel lacked those versioned symbols. The build disables QML cache generation for these modules, leaving compilation to the running Qt. Shader Tools still builds the shader resources. The startup cost of runtime compilation has not been measured.
- Both scripts replace build/quilt-runtime only after the modules are staged and the probe is bundled. PyInstaller copies this tree at collection time, outside the replaceable GUI and without scanning a second Qt SDK. The host prepends this location after adding each bundle import path. It does not import Quilt on behalf of a GUI.
- The [probe](../../packaging/quilt/probe/main.qml) runs as a compiled .kpi in the real engine alongside Nocturne during smoke only. Its custom ThemeSpec styles a button. The check grabs a frame, checks an embedded shader, closes details and restores serialized JSON. The complete layout must match, with nav, main and details in one row.
- For a missing plugin or symbol, inspect the Qt error and reported runtime directory. Run `scripts/fetch-quilt --force`, rebuild with matching tools, or reinstall the packaged app. Leave the official GUI available for fallback. To return to a source-only checkout, move build/quilt-runtime aside while Kroma is closed. No GUI or session migration is required.

## Evidence and limits

On Fedora 45 x86-64 with GCC 16.2, Qt SDK 6.12.1, Python 3.15.3, PySide6 6.12.1 and PyInstaller 6.22.3, both the remote pin and local sibling built. The source and packaged reports had zero QML warnings. The restored row had weights 0.25, 0.50 and 0.25 with empty closed and windows arrays.

A separate copy of the Linux portable directory ran from a temporary folder. The dynamic loader trace (LD_DEBUG=libs) showed all four plugins, all four backing libraries and every loaded Qt 6 library inside that copy. There was one physical QtCore. With the Style plugin removed from that test copy the GUI stage passed and the Quilt stage failed with the missing plugin name and rebuild advice. The main tests cover import precedence, invalid binaries, missing plugins, retrying an existing GUI and failure with a window already loaded.

The [checks workflow](../../.github/workflows/checks.yml) builds both platforms on fresh runners. The [release workflow](../../.github/workflows/release.yml) applies the same checks before packaging installers. Neither workflow was dispatched here. Windows, clean hosted Linux, Nix, installer formats and hardware shader rendering remain unverified. The local Linux run used a distribution SDK. Verify both CI jobs before marking phase 02 complete.
