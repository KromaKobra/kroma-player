"""Writing a ``.kpp``: a plugin's folder as one file.

For whoever builds plugins. Kroma has its own half, ``app/plugins/package.py``, which
trusts nothing in the file. Standard library only.

    KROMAKPP            8 bytes, so that it cannot be taken for anything else
    two lengths         of the header and the signatures, 32 bits each, big-endian
    header              JSON: the manifest, what it was built for, and every file with
                        its size and SHA-256
    signatures          JSON: a list, empty until somebody signs it
    contents            the files one after another, compressed as one

The header can be read without unpacking anything, and it stands for every file, so a
signature over the header covers the whole package.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path
from typing import Any, Mapping

MAGIC = b"KROMAKPP"
LENGTHS = struct.Struct(">II")
MANIFEST = "plugin.json"

# Never packaged, at the top of a plugin's folder: they are for building and testing it,
# not for running it.
EXCLUDED_TOP = {"tests", "requirements.txt"}


def package_files(folder: Path) -> list[str]:
    """What of *folder* goes in a package, as paths with ``/``.

    Everything but the tests, ``requirements.txt``, dotfiles and Python's cache. A
    plugin's tests use it to check that every file its manifest names is in here.
    """
    found = []
    for path in sorted(Path(folder).rglob("*")):
        relative = path.relative_to(folder)
        if relative.parts[0] in EXCLUDED_TOP or path.is_dir():
            continue
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        found.append(relative.as_posix())
    return found


class CompileError(Exception):
    """A mistake in a plugin's source. The text says where."""


# Run by the Python that the plugin is compiled for, which need not be this one.
_COMPILE = """
import json, py_compile, sys
try:
    for source, target, name, optimize in json.load(sys.stdin):
        py_compile.compile(source, target, name, True, optimize,
                           py_compile.PycInvalidationMode.UNCHECKED_HASH)
except py_compile.PyCompileError as error:
    sys.exit(error.msg)
print("{}.{}".format(*sys.version_info))
"""
_QML = (".qml", ".js", ".mjs")


def _run(command: list, **options: Any) -> str:
    # Without a console window, as on a build server, Qt's tools on Windows say their version
    # in a message box, and wait for a click. This makes them print it.
    env = {**os.environ, "QT_COMMAND_LINE_PARSER_NO_GUI_MESSAGE_BOXES": "1"}
    done = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", env=env, **options)
    if done.returncode:
        raise CompileError((done.stderr or done.stdout).strip())
    return done.stdout.strip()


def compile_folder(source: Path, target: Path, *, python: str, qmlcachegen: str) -> dict[str, str]:
    """Write what is packaged of *source* to the new folder *target*, without its source.

    Python becomes bytecode for the interpreter *python*. The plugin's own code loses its
    docstrings and every ``assert``; the packages in ``lib/`` keep theirs, since some read
    them. QML and JavaScript become bytecode for the Qt of *qmlcachegen*, beside an empty
    file of the same name, which Qt wants to see. ``sidecar/`` stays as it is: it is for
    code that another Python runs, one that the user has.

    Returns what the result runs on: ``{"python": "3.15", "qt": "6.12"}``, or less.
    """
    source, target = Path(source).resolve(), Path(target).resolve()
    modules, built_for = [], {}
    for name in package_files(source):
        made = target / name
        made.parent.mkdir(parents=True, exist_ok=True)
        vendored = name.startswith("lib/")
        if name.startswith("sidecar/"):
            shutil.copy(source / name, made)
        elif made.suffix == ".py":
            modules.append((str(source / name), f"{made}c", name, 0 if vendored else 2))
        elif made.suffix in _QML and not vendored:
            # From the plugin's own folder: the name it is given ends up in the result.
            _run([qmlcachegen, "--only-bytecode", "-o", f"{made}c", name], cwd=source)
            Path(f"{made}c.aotstats").unlink(missing_ok=True)
            made.touch()
            built_for["qt"] = ""
        else:
            shutil.copy(source / name, made)
    if modules:
        built_for["python"] = _run([python, "-I", "-c", _COMPILE], input=json.dumps(modules))
    if "qt" in built_for:                       # "qmlcachegen 6.12.1"
        built_for["qt"] = ".".join(_run([qmlcachegen, "--version"]).split()[-1].split(".")[:2])
    return built_for


def _json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def write_package(folder: Path, target: Path, built_for: Mapping[str, str] = {}) -> Path:
    """Write *folder* to the file *target*. *built_for* is what `compile_folder` returned,
    and nothing for a folder with its source in it."""
    folder, target = Path(folder), Path(target)
    files, contents = [], zlib.compressobj(9)
    packed = []
    for name in package_files(folder):
        if name == MANIFEST:                    # the header has it
            continue
        path = folder / name
        data = path.read_bytes()
        entry = {"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if path.stat().st_mode & 0o111:
            entry["exec"] = True
        files.append(entry)
        packed.append(contents.compress(data))
    header = _json({
        "manifest": json.loads((folder / MANIFEST).read_text(encoding="utf-8")),
        "built_for": dict(built_for), "files": files,
    })
    _write(target, header, [], b"".join([*packed, contents.flush()]))
    return target


def _write(path: Path, header: bytes, signatures: list, contents: bytes) -> None:
    signed = _json(signatures)
    path.write_bytes(b"".join((MAGIC, LENGTHS.pack(len(header), len(signed)), header, signed, contents)))


def _read(path: Path) -> tuple[bytes, list, bytes]:
    data = Path(path).read_bytes()
    start = len(MAGIC) + LENGTHS.size
    if len(data) < start or not data.startswith(MAGIC):
        raise ValueError(f"{path} is not a Kroma plugin package")
    header, signed = LENGTHS.unpack_from(data, len(MAGIC))
    middle = start + header
    end = middle + signed
    return data[start:middle], json.loads(data[middle:end]), data[end:]


def read_header(path: Path) -> bytes:
    """What a signature is made over, as it is in the file."""
    return _read(path)[0]


def add_signature(path: Path, signature: Mapping[str, str]) -> None:
    """Add *signature* to a finished package. Nothing else in it changes."""
    header, signatures, contents = _read(path)
    _write(Path(path), header, [*signatures, dict(signature)], contents)


class SigningError(Exception):
    """The key cannot be used. The text says why."""


def _openssl(*arguments: Any) -> bytes:
    # Only what it says is kept: it asks for the key's password on the terminal.
    done = subprocess.run(["openssl", *map(str, arguments)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode:
        raise SigningError(done.stderr.decode("utf-8", "replace").strip())
    return done.stdout


def public_key(key: Path) -> str:
    """The public half of the Ed25519 private key in the file *key*, in hex."""
    return _openssl("pkey", "-in", key, "-pubout", "-outform", "DER")[-32:].hex()


def sign_package(path: Path, key: Path, role: str) -> None:
    """Sign a finished package with the private key in the file *key*.

    *role* is ``"made"`` or ``"endorsed"``, and is signed along with the header, so one
    cannot be turned into the other.
    """
    with tempfile.TemporaryDirectory() as folder:
        message = Path(folder) / "message"      # openssl wants a file for this kind of key
        message.write_bytes(b"kroma-kpp " + role.encode("utf-8") + b"\n" + read_header(path))
        signature = _openssl("pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", message)
    if len(signature) != 64:
        raise SigningError(f"{key} is not an Ed25519 key")
    add_signature(path, {"key": public_key(key)[:16], "role": role,
                         "signature": base64.b64encode(signature).decode("ascii")})
