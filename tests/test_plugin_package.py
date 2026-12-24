"""The ``.kpp`` file: what the build writes, Kroma reads back, and nothing else gets in.

A package is somebody else's file, so every name, size and hash in it is hostile until
it has been checked. The names are checked before anything is written, and the contents
while they are.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import zipfile
import zlib

import pytest

from app.plugins import package
from app.plugins.manifest import MADE_FOR_ANOTHER
from app.plugins.package import PackageError, open_package, unpack
from app.versions import PLUGIN_API_VERSION
from tests.fakes.plugin_env import kroma_package, write_plugin

MANIFEST = {"id": "test.pack", "name": "Pack", "version": "1.2.0", "api": PLUGIN_API_VERSION}
FILES = {"main.py": b"print('hello')\n", "lib/empty.py": b"", "icons/a.svg": b"<svg/>" * 5000}


def described(files):
    return [{"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in files.items()]


def raw(path, files=FILES, *, header=None, body=None, manifest=MANIFEST, **changes):
    """A package written byte by byte, so that it can say what no build would."""
    if header is None:
        header = json.dumps({"manifest": manifest, "built_for": {}, "files": described(files), **changes}).encode()
    if body is None:
        body = zlib.compress(b"".join(files.values()))
    path.write_bytes(b"KROMAKPP" + struct.pack(">II", len(header), 2) + header + b"[]" + body)
    return path


@pytest.fixture
def kpp(tmp_path):
    return tmp_path / "test.kpp"


@pytest.fixture
def target(tmp_path):
    folder = tmp_path / "unpacked"
    folder.mkdir()
    return folder


def contents(folder):
    return {path.relative_to(folder).as_posix(): path.read_bytes()
            for path in folder.rglob("*") if path.is_file()}


# -- there and back ------------------------------------------------------------


def test_what_the_build_writes_is_read_back(tmp_path, kpp, target):
    folder = write_plugin(tmp_path, "test.pack", {
        "main.py": "x = 'é'\n", "lib/pack/__init__.py": "", "icons/a.svg": "<svg/>",
        "tests/test_it.py": "", "requirements.txt": "", ".hidden": "", "lib/__pycache__/x.pyc": "",
    }, description="Zoë's")

    kroma_package.write_package(folder, kpp, {"python": "3.12"})
    found = open_package(kpp)
    unpack(found, target)

    assert found.manifest.id == "test.pack" and found.manifest.description == "Zoë's"
    assert found.built_for == {"python": "3.12"} and found.signatures == ()
    assert found.header == kroma_package.read_header(kpp)
    assert [file.path for file in found.files] == ["icons/a.svg", "lib/pack/__init__.py", "main.py"]
    assert found.size == sum(file.size for file in found.files) == 6 + 0 + 9
    written = contents(target)
    assert json.loads(written.pop("plugin.json")) == json.loads((folder / "plugin.json").read_text("utf-8"))
    assert written == {name: (folder / name).read_bytes()
                       for name in ("icons/a.svg", "lib/pack/__init__.py", "main.py")}


@pytest.mark.skipif(os.name == "nt", reason="Windows has no executable bit")
def test_a_program_stays_one(tmp_path, kpp, target):
    folder = write_plugin(tmp_path, "test.pack", {"main.py": "", "bin/tool": "#!/bin/sh\n"})
    (folder / "bin/tool").chmod(0o755)

    unpack(open_package(kroma_package.write_package(folder, kpp)), target)

    assert os.access(target / "bin/tool", os.X_OK) and not os.access(target / "main.py", os.X_OK)


def test_the_same_folder_makes_the_same_file(tmp_path):
    folder = write_plugin(tmp_path, "test.pack", {"main.py": "x", "lib/a.py": "y"})

    one, two = (kroma_package.write_package(folder, tmp_path / name).read_bytes() for name in "ab")

    assert one == two


def test_a_signature_is_added_to_a_finished_file(tmp_path, kpp, target):
    folder = write_plugin(tmp_path, "test.pack", {"main.py": "x"})
    header = kroma_package.read_header(kroma_package.write_package(folder, kpp))
    signatures = [{"key": "aa", "role": "made", "signature": "bb"}, {"key": "cc"}]

    for signature in signatures:
        kroma_package.add_signature(kpp, signature)
    found = open_package(kpp)
    unpack(found, target)

    assert found.header == header and list(found.signatures) == signatures
    assert (target / "main.py").read_bytes() == b"x"


# -- not a package -------------------------------------------------------------


def test_the_old_kind_was_made_for_another_kroma(kpp):
    with zipfile.ZipFile(kpp, "w") as archive:
        archive.writestr("plugin.json", json.dumps(MANIFEST))

    with pytest.raises(PackageError) as refused:
        open_package(kpp)
    assert str(refused.value) == MADE_FOR_ANOTHER


@pytest.mark.parametrize("data", [b"", b"KROMA", b"KROMAKPP", b"KROMAKPP\0\0", b"\x7fELF" * 9, b"hello, plugin"])
def test_any_other_file_is_not_a_package(kpp, data):
    kpp.write_bytes(data)

    with pytest.raises(PackageError, match="Not a Kroma plugin package"):
        open_package(kpp)
    with pytest.raises(ValueError):
        kroma_package.read_header(kpp)


@pytest.mark.parametrize("header", [
    b"{", b"[]", b"\xff\xfe", b"{}", b"[" * 500_000, json.dumps({"manifest": MANIFEST}).encode(),
])
def test_a_header_that_makes_no_sense_is_refused(kpp, header):
    with pytest.raises(PackageError):
        open_package(raw(kpp, header=header))


@pytest.mark.parametrize("entry", [
    "main.py", {"path": "a"}, {"path": 5, "size": 1, "sha256": "0" * 64},
    {"path": "a", "size": -1, "sha256": "0" * 64}, {"path": "a", "size": True, "sha256": "0" * 64},
    {"path": "a", "size": 1, "sha256": "0"}, {"path": "a", "size": 1.5, "sha256": "0" * 64},
])
def test_so_is_a_file_described_badly(kpp, entry):
    with pytest.raises(PackageError):
        open_package(raw(kpp, files={}, header=json.dumps(
            {"manifest": MANIFEST, "built_for": {}, "files": [entry]}).encode()))


@pytest.mark.parametrize("built_for", [None, [], {"python": 3}, "3.12"])
def test_so_is_what_it_was_built_for(kpp, built_for):
    with pytest.raises(PackageError):
        open_package(raw(kpp, built_for=built_for))


def test_a_header_has_a_limit(kpp):
    kpp.write_bytes(b"KROMAKPP" + struct.pack(">II", 5 * 1024 * 1024, 2) + b"{}")

    with pytest.raises(PackageError, match="damaged"):
        open_package(kpp)


def test_a_package_for_a_later_kroma_says_so_before_anything_else(kpp):
    """Its header may hold things this Kroma has never heard of."""
    header = json.dumps({"manifest": {"api": PLUGIN_API_VERSION + 1, "id": 7}, "files": "elsewhere"})

    with pytest.raises(PackageError) as refused:
        open_package(raw(kpp, header=header.encode()))
    assert str(refused.value) == MADE_FOR_ANOTHER


# -- names ---------------------------------------------------------------------


@pytest.mark.parametrize("name", [
    "../evil.py", "lib/../../evil.py", "/etc/evil", "C:/evil.py", "lib\\evil.py", "..", ".", "",
    "lib//evil.py", "lib/./evil.py", "lib/", "a\0b", "a\nb", "\ud800.py",
    # On Windows these are main.py, and a second stream inside it.
    "main.py.", "main.py ", "lib/main.py:evil",
    # Kroma writes that one, from the header.
    "plugin.json", "Plugin.JSON",
])
def test_an_unsafe_name_is_refused_when_it_is_opened(kpp, name):
    with pytest.raises(PackageError):
        open_package(raw(kpp, {name: b"boom"}))


def test_a_name_twice_is_refused_even_in_different_case(kpp):
    with pytest.raises(PackageError, match="twice"):
        open_package(raw(kpp, {"main.py": b"a", "Main.py": b"b"}))


# -- limits --------------------------------------------------------------------


def test_too_many_files_is_refused(kpp, monkeypatch):
    monkeypatch.setattr(package, "MAX_FILES", 2)
    with pytest.raises(PackageError, match="more files"):
        open_package(raw(kpp))


@pytest.mark.parametrize("limit", ["MAX_TOTAL_BYTES", "MAX_FILE_BYTES"])
def test_too_many_bytes_is_refused(kpp, monkeypatch, limit):
    monkeypatch.setattr(package, limit, 1024)
    with pytest.raises(PackageError, match="larger"):
        open_package(raw(kpp))


# -- contents ------------------------------------------------------------------


def damaged(kpp, target):
    with pytest.raises(PackageError, match="damaged"):
        unpack(open_package(kpp), target)


def test_a_file_that_is_not_what_the_header_says_is_refused(kpp, target):
    files = described(FILES)
    files[0]["sha256"] = "0" * 64

    damaged(raw(kpp, header=json.dumps({"manifest": MANIFEST, "built_for": {}, "files": files}).encode()), target)


@pytest.mark.parametrize("by", [-1, 1])
def test_so_is_one_of_another_size(kpp, target, by):
    files = described({"main.py": b"hello"})
    files[0]["size"] += by

    damaged(raw(kpp, body=zlib.compress(b"hello"), header=json.dumps(
        {"manifest": MANIFEST, "built_for": {}, "files": files}).encode()), target)


@pytest.mark.parametrize("change", [
    lambda body: body[:-20], lambda body: b"", lambda body: body + b"more", lambda body: b"junk" + body,
    lambda body: body[:-1] + bytes([body[-1] ^ 1]),
])
def test_so_are_contents_that_end_early_or_go_on(kpp, target, change):
    damaged(raw(kpp, body=change(zlib.compress(b"".join(FILES.values())))), target)


def test_an_empty_plugin_has_empty_contents(kpp, target):
    unpack(open_package(raw(kpp, {})), target)

    assert list(contents(target)) == ["plugin.json"]


def test_a_manifest_may_hold_any_text(kpp, target):
    unpack(open_package(raw(kpp, {}, manifest={**MANIFEST, "description": "\ud800"})), target)

    assert json.loads((target / "plugin.json").read_text("utf-8"))["description"] == "\ud800"


def test_a_stream_that_swells_is_not_read_to_its_end(kpp, target, monkeypatch):
    """A few bytes can say "a gigabyte of zeroes". No more is made than was declared."""
    made = []
    real = zlib.decompressobj

    class Counting:
        def __init__(self):
            self._real = real()

        def decompress(self, data, limit):
            out = self._real.decompress(data, limit)
            made.append(len(out))
            return out

        def __getattr__(self, name):
            return getattr(self._real, name)

    monkeypatch.setattr(package.zlib, "decompressobj", Counting)
    damaged(raw(kpp, {"main.py": b"\0" * 10}, body=zlib.compress(b"\0" * 50_000_000)), target)

    assert sum(made) <= 11
