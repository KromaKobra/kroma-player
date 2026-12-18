# Native Quilt modules for Kroma

Nocturne defaults to the fixed layout. The [development shell](shell/README.md) uses Quilt when launched with `--quilt-shell`. A regular source launch requires no Quilt build. Build Quilt to run the integration probe, develop a GUI that imports Quilt or freeze Kroma. Nothing is installed into a user's vault by these build commands.

## Toolchain

| Target | Qt SDK and compiler | Runtime |
|---|---|---|
| Linux x86-64 | Qt 6.12.1 linux_gcc_64, GCC, Ninja | PySide6 6.12.1 wheel |
| Windows x64 | Qt 6.12.1 win64_msvc2022_64, MSVC x64 developer shell, Ninja | PySide6 6.12.1 wheel |

Install Git, CMake 3.21 or later, a C++17 compiler and Qt Quick, Quick Controls 2 and Shader Tools including qsb. Quilt requires at least Qt 6.8. The wrapper checks the SDK against the exact Qt version reported by the selected Python interpreter. Set CMAKE_PREFIX_PATH to the kit directory containing lib/cmake/Qt6. Keep SDK plugins and libraries off the runtime search path. The [CI action](../../.github/actions/quilt/action.yml) installs the SDK separately. CI uses Python 3.12. The alternative Nix shell uses the PySide6 and SDK pair from the same flake.lock revision, subject to the same configure check. That pairing is development-only and unverified.

## Build and try

Use an activated development environment at Kroma's root. On Windows run these commands in the x64 developer shell.

```sh
python -m pip install -r requirements.txt pytest pyinstaller==6.22.3
python scripts/build-gui
python scripts/build-quilt
python scripts/smoke-quilt
python -m pytest -q tests/test_quilt_runtime.py tests/test_gui_bundle.py tests/test_gui_packages.py tests/test_smoke_mode.py
python -m PyInstaller --noconfirm kroma-player.spec
python scripts/smoke-quilt dist/kroma-player
```

The default build fetches KromaKobra/quilt commit b03f6a6d582c2701155824df2fbef1dad1afad2e into a temporary directory, applies the [phase 04 docking patch](docking.md), and removes the checkout after staging. The pin lives in [app/gui/quilt.py](../../app/gui/quilt.py). For development, substitute `python scripts/build-quilt --source ../quilt` to use the working tree including edits. Rerun the default command before packaging. Close running instances first on Windows so DLLs can be replaced.

Both smoke commands use a temporary working directory, the application's disposable smoke vault and offscreen software rendering. They clear developer import paths and require successful quilt and quilt_theme stages in the JSON report. The second loads [Nocturne's theme preview](theme.md) from the official bundle. A source checkout without staged modules can still run the ordinary application smoke test. The explicit Quilt check and frozen smoke always require them.

## Deployment and diagnosis

- The [CMake wrapper](../../packaging/quilt/CMakeLists.txt) builds the four shared modules from Quilt's public subdirectory. Each installed directory contains its generated qmldir and qmltypes, plugin and backing library. QML, JavaScript and compiled shaders are resources. The Linux loader uses $ORIGIN for sibling dependencies.
- A distribution Qt 6.12.1 build of Quilt referenced Qt_6.12_PRIVATE_API in generated AOT code. The PySide6 wheel lacked those versioned symbols. The wrapper disables QML cache generation for these modules, leaving compilation to the running Qt. Shader Tools still builds the shader resources. The startup cost of runtime compilation has not been measured.
- The build replaces build/quilt-runtime only after compilation, installation and probe bundling. PyInstaller copies this tree at collection time, outside the replaceable GUI and without scanning a second Qt SDK. The host prepends this location after adding each bundle import path. It does not import Quilt on behalf of a GUI.
- The [probe](../../packaging/quilt/probe/main.qml) runs as a compiled .kpi in the real engine alongside Nocturne during smoke only. Its custom ThemeSpec styles a button. The check grabs a frame, checks an embedded shader, closes details and restores serialized JSON. The complete layout must match, with nav, main and details in one row.
- For a missing plugin or symbol, inspect the Qt error and reported runtime directory. Rebuild with matching tools or reinstall the packaged app. Leave the official GUI available for fallback. To return to a source-only checkout, move build/quilt-runtime aside while Kroma is closed. No GUI or session migration is required.

## Evidence and limits

On Fedora 45 x86-64 with GCC 16.2, Qt SDK 6.12.1, Python 3.15.3, PySide6 6.12.1 and PyInstaller 6.22.3, both the remote pin and local sibling built. The source and packaged reports had zero QML warnings. The restored row had weights 0.25, 0.50 and 0.25 with empty closed and windows arrays.

A separate copy of the Linux portable directory ran from a temporary folder. The dynamic loader trace (LD_DEBUG=libs) showed all four plugins, all four backing libraries and every loaded Qt 6 library inside that copy. There was one physical QtCore. With the Style plugin removed from that test copy the GUI stage passed and the Quilt stage failed with the missing plugin name and rebuild advice. The main tests cover import precedence, invalid binaries, missing plugins, retrying an existing GUI and failure with a window already loaded.

The [checks workflow](../../.github/workflows/checks.yml) builds both platforms on fresh runners. The [release workflow](../../.github/workflows/release.yml) applies the same checks before packaging installers. Neither workflow was dispatched here. Windows, clean hosted Linux, Nix, installer formats and hardware shader rendering remain unverified. The local Linux run used a distribution SDK. Verify both CI jobs before marking phase 02 complete.
