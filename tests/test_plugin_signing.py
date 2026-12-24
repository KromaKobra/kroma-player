"""Who vouches for a package: Ed25519 signatures over its header, checked in plain Python.

The keys here are thrown away with the test. ``openssl`` makes and uses them, as it does
for a real package, so the two have to agree on what a signature is.
"""
from __future__ import annotations

import base64
import subprocess

import pytest

from app.plugins.package import open_package
from app.plugins.signing import KROMA_KEYS, Tampered, trust, verify
from tests.fakes.plugin_env import kroma_package, needs_openssl, write_plugin

# RFC 8032, section 7.1, tests 1 and 2: public key, message, signature.
VECTORS = [
    ("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd"
     "25bf5f0595bbe24655141438e7a100b"),
    ("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c"
     "387b2eaeb4302aeeb00d291612bb0c00"),
]
ORDER = 2**252 + 27742317777372353535851937790883648493


@pytest.fixture(params=VECTORS, ids=["test 1", "test 2"])
def vector(request):
    return tuple(bytes.fromhex(part) for part in request.param)


def test_a_signature_is_checked_as_the_standard_says(vector):
    key, message, signature = vector

    assert verify(key, message, signature)


def test_a_change_anywhere_is_seen(vector):
    key, message, signature = vector

    assert not verify(key, message + b"!", signature)
    for at in (0, 31, 32, 63):
        changed = bytearray(signature)
        changed[at] ^= 1
        assert not verify(key, message, bytes(changed)), at
    assert not verify(bytes([key[0] ^ 1]) + key[1:], message, signature)


def test_what_is_no_key_or_signature_does_not_fit(vector):
    key, message, signature = vector

    for bad_key in (b"", key[:-1], key + b"\0", b"\xff" * 32):
        assert not verify(bad_key, message, signature)
    for bad in (b"", signature[:-1], signature + b"\0", b"\xff" * 64):
        assert not verify(key, message, bad)
    # The same signature written another way, which the standard rules out.
    again = int.from_bytes(signature[32:], "little") + ORDER
    assert not verify(key, message, signature[:32] + again.to_bytes(32, "little"))


# -- on a package --------------------------------------------------------------


@pytest.fixture
def new_key(tmp_path):
    def make(name="key"):
        path = tmp_path / f"{name}.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", path], check=True)
        return path
    return make


@pytest.fixture
def kpp(tmp_path):
    return kroma_package.write_package(write_plugin(tmp_path, "test.signed", {"main.py": "x"}), tmp_path / "a.kpp")


def trusted(path, *keys):
    found = open_package(path)
    return trust(found.header, found.signatures, keys)


@needs_openssl
@pytest.mark.parametrize("roles, says", [
    ([], ""), (["made"], "made"), (["endorsed"], "endorsed"),
    (["made", "endorsed"], "made"), (["endorsed", "made"], "made"),
])
def test_a_signature_says_one_of_two_things(kpp, new_key, roles, says):
    key = new_key()
    public = kroma_package.public_key(key)

    for role in roles:
        kroma_package.sign_package(kpp, key, role)

    assert trusted(kpp, public) == says


@needs_openssl
def test_somebody_elses_signature_counts_for_nothing(kpp, new_key):
    ours = kroma_package.public_key(new_key("ours"))
    kroma_package.sign_package(kpp, new_key("theirs"), "made")

    assert trusted(kpp, ours) == ""
    kroma_package.sign_package(kpp, new_key("another"), "endorsed")
    assert trusted(kpp, ours) == ""


@needs_openssl
def test_a_package_changed_after_signing_is_seen(kpp, new_key):
    key = new_key()
    public = kroma_package.public_key(key)
    kroma_package.sign_package(kpp, key, "made")
    data = kpp.read_bytes()
    assert data.count(b"Test.Signed") == 1

    kpp.write_bytes(data.replace(b"Test.Signed", b"Test.Sinned"))

    with pytest.raises(Tampered):
        trusted(kpp, public)
    assert trusted(kpp) == ""                   # nobody it knows


@needs_openssl
def test_endorsed_cannot_be_turned_into_made(kpp, new_key):
    key = new_key()
    public = kroma_package.public_key(key)
    kroma_package.sign_package(kpp, key, "endorsed")
    found = open_package(kpp)

    with pytest.raises(Tampered):
        trust(found.header, [{**found.signatures[0], "role": "made"}], [public])


@needs_openssl
@pytest.mark.parametrize("changes", [
    {"signature": "not base64!"}, {"signature": 5}, {"signature": base64.b64encode(b"short").decode()},
    {"role": None}, {"role": "\ud800"},
])
def test_a_signature_that_makes_no_sense_does_not_fit(kpp, new_key, changes):
    key = new_key()
    public = kroma_package.public_key(key)
    kroma_package.sign_package(kpp, key, "made")
    found = open_package(kpp)

    with pytest.raises(Tampered):
        trust(found.header, [{**found.signatures[0], **changes}], [public])
    assert trust(found.header, [{"key": 5}, {}], [public]) == ""


@needs_openssl
def test_a_key_that_cannot_be_used_says_why(tmp_path, kpp):
    (tmp_path / "no.pem").write_text("nothing")

    with pytest.raises(kroma_package.SigningError):
        kroma_package.sign_package(kpp, tmp_path / "no.pem", "made")
    assert open_package(kpp).signatures == ()


@needs_openssl
def test_another_kind_of_key_is_refused(tmp_path, kpp):
    key = tmp_path / "rsa.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "rsa", "-out", key], check=True, capture_output=True)

    with pytest.raises(kroma_package.SigningError, match="Ed25519"):
        kroma_package.sign_package(kpp, key, "made")
    assert open_package(kpp).signatures == ()


def test_the_keys_kroma_trusts_are_keys():
    assert all(len(bytes.fromhex(key)) == 32 for key in KROMA_KEYS)
    assert len({key[:16] for key in KROMA_KEYS}) == len(KROMA_KEYS)
