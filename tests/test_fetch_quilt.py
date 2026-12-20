"""scripts/fetch-quilt: what it accepts into build/quilt-runtime, and how it pins a release.

No network: the zips are made here, and --update's parsing is tested on its own.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_script():
    path = ROOT / "scripts" / "fetch-quilt"
    loader = importlib.machinery.SourceFileLoader("fetch_quilt", str(path))
    spec = importlib.util.spec_from_loader("fetch_quilt", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


fq = load_script()
QT, KEY, COMMIT = "6.12.1", "linux-x86_64", "a" * 40


def make_zip(path, *, qt=QT, key=KEY, extra=None):
    """A Quilt package: libraries for C++ applications, and the qml/ folder Kroma takes."""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("quilt-1.0.0/quilt-build.json", json.dumps({"quilt": "1.0.0", "qt": qt, "platform": key}))
        zf.writestr("quilt-1.0.0/LICENSE", "MIT")
        zf.writestr("quilt-1.0.0/lib/libquilt.a", "for linking")
        zf.writestr("quilt-1.0.0/qml/Quilt/qmldir", "module Quilt\n")
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lock_for(name, digest):
    return {"repository": "KromaKobra/quilt", "tag": "v1.0.0", "commit": COMMIT,
            "assets": {QT: {KEY: {"file": name, "sha256": digest}}}}


@pytest.fixture
def no_probe(monkeypatch):
    """The probe bundle is Kroma's own and has its own tests; stand in for it."""
    import app.gui.compiler
    monkeypatch.setattr(app.gui.compiler, "build_bundle", lambda src, out: out.write_bytes(b"probe"))


def install(archive, lock, dest, **kwargs):
    return fq.install(archive, lock=lock, qt=QT, key=KEY, dest=dest, **kwargs)


def test_a_pinned_zip_is_installed_with_its_hash(tmp_path, no_probe):
    archive = tmp_path / "q.zip"
    digest = make_zip(archive)
    dest = tmp_path / "build" / "quilt-runtime"
    install(archive, lock_for("q.zip", digest), dest)
    manifest = json.loads((dest / "quilt-build.json").read_text())
    assert manifest["sha256"] == digest and (dest / "Quilt" / "qmldir").is_file()
    assert (dest / "probe.kpi").is_file()
    assert not list(dest.rglob("libquilt.a"))
    assert (dest / "LICENSE").read_text() == "MIT"
    # The same again is nothing to do.
    assert "installed already" in install(archive, lock_for("q.zip", digest), dest)


def test_a_zip_that_is_not_the_pinned_one_changes_nothing(tmp_path, no_probe):
    archive = tmp_path / "q.zip"
    make_zip(archive)
    dest = tmp_path / "build" / "quilt-runtime"
    dest.mkdir(parents=True)
    (dest / "keep").write_text("old")
    with pytest.raises(fq.FetchError, match="SHA-256"):
        install(archive, lock_for("q.zip", "0" * 64), dest)
    assert (dest / "keep").read_text() == "old"


@pytest.mark.parametrize("change, message", [
    (dict(qt="6.11.0"), "Qt 6.11.0"),
    (dict(key="windows-x64"), "windows-x64"),
])
def test_the_package_must_be_for_this_qt_and_platform(tmp_path, no_probe, change, message):
    archive = tmp_path / "q.zip"
    digest = make_zip(archive, **change)
    with pytest.raises(fq.FetchError, match=message):
        install(archive, lock_for("q.zip", digest), tmp_path / "build" / "quilt-runtime")


def test_a_zip_that_is_not_a_quilt_package_is_refused(tmp_path, no_probe):
    archive = tmp_path / "q.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("something/else.txt", "x")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    with pytest.raises(fq.FetchError, match="is it a Quilt package"):
        install(archive, lock_for("q.zip", digest), tmp_path / "build" / "quilt-runtime")


def test_a_path_outside_the_folder_is_refused(tmp_path, no_probe):
    archive = tmp_path / "q.zip"
    digest = make_zip(archive, extra={"../escaped.txt": "x"})
    with pytest.raises(fq.FetchError, match="unsafe path"):
        install(archive, lock_for("q.zip", digest), tmp_path / "build" / "quilt-runtime")
    assert not (tmp_path / "build" / "escaped.txt").exists()


def test_an_unpinned_zip_still_has_to_be_for_this_qt(tmp_path, no_probe):
    archive = tmp_path / "q.zip"
    make_zip(archive)
    empty = {"repository": "KromaKobra/quilt", "tag": None, "commit": None, "assets": {}}
    dest = tmp_path / "build" / "quilt-runtime"
    assert "unpinned" in install(archive, empty, dest, unpinned=True)
    make_zip(archive, qt="6.11.0")
    with pytest.raises(fq.FetchError, match="Qt 6.11.0"):
        install(archive, empty, dest, unpinned=True, force=True)


def test_nothing_pinned_or_nothing_for_this_qt_says_what_to_do():
    with pytest.raises(fq.FetchError, match="--update"):
        fq.pinned({"tag": None, "assets": {}}, QT, KEY)
    with pytest.raises(fq.FetchError, match="has no build for Qt 6.13.0"):
        fq.pinned(lock_for("q.zip", "0" * 64), "6.13.0", KEY)


def test_a_lock_is_made_from_the_release_sums():
    win = f"quilt-1.0.0-qt{QT}-windows-x64.zip"
    linux = f"quilt-1.0.0-qt{QT}-linux-x86_64.zip"
    sums = f"{'1' * 64}  {linux}\n{'2' * 64} *{win}\n{'3' * 64}  notes.txt\n"
    lock = fq.lock_from_release("KromaKobra/quilt", "v1.0.0", sums, {win, linux, "SHA256SUMS"}, COMMIT)
    assert lock == {"repository": "KromaKobra/quilt", "tag": "v1.0.0", "commit": COMMIT, "assets": {
        QT: {"linux-x86_64": {"file": linux, "sha256": "1" * 64},
             "windows-x64": {"file": win, "sha256": "2" * 64}}}}
    # A line for a zip the release doesn't have is left out.
    assert list(fq.lock_from_release("KromaKobra/quilt", "v1.0.0", sums, {linux}, COMMIT)["assets"][QT]) == [
        "linux-x86_64"]


def test_a_release_whose_zips_are_another_version_is_refused():
    name = f"quilt-0.9.0-qt{QT}-linux-x86_64.zip"
    with pytest.raises(fq.FetchError, match="not version 1.0.0"):
        fq.lock_from_release("KromaKobra/quilt", "v1.0.0", f"{'1' * 64}  {name}\n", {name}, COMMIT)


def test_a_prerelease_tag_is_pinned():
    name = f"quilt-1.1.0-rc.1-qt{QT}-linux-x86_64.zip"
    lock = fq.lock_from_release("KromaKobra/quilt", "v1.1.0-rc.1", f"{'1' * 64}  {name}\n", {name}, COMMIT)
    assert lock["assets"][QT]["linux-x86_64"]["file"] == name


def test_a_draft_release_says_to_publish_it(monkeypatch):
    def not_found(url, *, api=False):
        raise fq.urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    monkeypatch.setattr(fq, "http_get", not_found)
    with pytest.raises(fq.FetchError, match="still a draft"):
        fq.update("v1.0.0", {"repository": "KromaKobra/quilt"})


def test_an_actions_download_says_to_unpack_it(tmp_path):
    archive = tmp_path / "release-preview.zip"
    inner = f"quilt-1.0.0-qt{QT}-linux-x86_64.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("RELEASE.md", "notes")
        zf.writestr(inner, "a zip")
    with pytest.raises(fq.FetchError, match=inner):
        fq.read_package(archive)
