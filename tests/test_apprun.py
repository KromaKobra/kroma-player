"""``packaging/AppRun``, the shell script an AppImage starts with."""
import os
import subprocess
import sys

import pytest

from conftest import REPO_ROOT

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="AppImages are for Linux")


def run(tmp_path, *arguments, **env):
    """What the application is started with, from an image mounted at *tmp_path*."""
    program = tmp_path / "usr" / "bin" / "kroma-player"
    program.parent.mkdir(parents=True)
    program.write_text('#!/bin/sh\necho "$QML_DISK_CACHE"\nprintf "%s\\n" "$@"\n', encoding="utf-8")
    program.chmod(0o755)
    clean = {key: value for key, value in os.environ.items() if not key.startswith("QML_")}
    return subprocess.run(
        ["sh", REPO_ROOT / "packaging" / "AppRun", *arguments], check=True, capture_output=True,
        encoding="utf-8", env={**clean, "APPDIR": str(tmp_path), **env}).stdout.splitlines()


def test_an_appimage_saves_no_compiled_qml(tmp_path):
    """The mount point is new on every launch, and it is what Qt files them under. It still
    reads them, without which every plugin's interface would be a set of empty files."""
    assert run(tmp_path, "--reset-layout", "a b") == ["aot,qmlc-read", "--reset-layout", "a b"]


def test_a_cache_setting_of_the_users_own_wins(tmp_path):
    assert run(tmp_path, QML_DISK_CACHE="qmlc")[0] == "qmlc"
