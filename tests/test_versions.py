"""The rules the version registry is supposed to follow.

Two of them, and they are the whole model:

- a contract's supported range is never empty and never inverted, so
  ``MIN_X <= X`` for every one of them;
- a plugin is loadable exactly when its ``api`` is this one.
  ``test_plugin_manifest`` holds what it is told when it is not.

Both are the kind of thing that is obviously true right up until somebody bumps
one constant and not the other.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.versions import (  # noqa: E402
    APP_VERSION,
    MIN_VAULT_VERSION,
    PLUGIN_API_VERSION,
    RELEASE_PYTHON,
    VAULT_VERSION,
    version_report,
)

CONTRACTS = (
    ("vault layout", MIN_VAULT_VERSION, VAULT_VERSION),
)


@pytest.mark.parametrize("label,minimum,current", CONTRACTS)
def test_every_contract_supports_a_non_empty_range(label, minimum, current):
    assert minimum <= current, f"{label}: MIN ({minimum}) is above current ({current})"


@pytest.mark.parametrize("label,minimum,current", CONTRACTS)
def test_every_contract_is_a_positive_integer(label, minimum, current):
    """Contract versions are monotonic ints, never strings and never zero."""
    for value in (minimum, current):
        assert isinstance(value, int) and not isinstance(value, bool), label
        assert value >= 1, label


def test_the_app_version_is_a_semver_string():
    """Identity versions are strings and are only ever ordered, never compared
    against a supported range."""
    from app.update.release import version_tuple

    assert isinstance(APP_VERSION, str)
    assert len(version_tuple(APP_VERSION)) >= 2


@pytest.mark.parametrize("workflow", ["release.yml", "checks.yml"])
def test_releases_are_tested_and_built_with_the_python_that_plugins_are_compiled_for(workflow):
    import re

    text = (REPO_ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8")
    assert set(re.findall(r"python-version: *'?\"?([0-9.]+)", text)) == {RELEASE_PYTHON}


CHANGELOG_DIR = REPO_ROOT / "docs" / "changelog"


def _released_versions() -> list[str]:
    """Every version ``docs/changelog/`` has an entry for, newest last."""
    from app.update.release import version_tuple

    names = [path.stem.lstrip("v") for path in CHANGELOG_DIR.glob("v*.md")]
    return sorted(names, key=version_tuple)


def test_the_app_version_has_a_changelog():
    """``APP_VERSION`` names a release, and a release has an entry.

    The rule this enforces: ``APP_VERSION`` is bumped in the same commit that
    adds ``docs/changelog/v<APP_VERSION>.md``, and the tag goes on that commit.
    """
    entry = CHANGELOG_DIR / f"v{APP_VERSION}.md"
    assert entry.is_file(), (
        f"APP_VERSION is {APP_VERSION} but {entry.relative_to(REPO_ROOT)} does "
        "not exist — bump the version and write the changelog together"
    )


def test_no_changelog_is_newer_than_the_app_version():
    """``APP_VERSION`` names the *most recent* release, not merely a real one.

    This is the half that catches the drift: a changelog written for the next
    release and left in the tree while the constant trails behind reads, to the
    updater, as a build older than its own tag — so every user would be offered
    the version they are already running, forever.
    """
    from app.update.release import version_tuple

    released = _released_versions()
    assert released, "docs/changelog/ has no entries at all"
    assert version_tuple(released[-1]) <= version_tuple(APP_VERSION), (
        f"docs/changelog/v{released[-1]}.md is newer than APP_VERSION "
        f"({APP_VERSION})"
    )


def test_the_report_names_every_version_in_the_system():
    """The registry has to keep gathering the versions that live elsewhere.

    A file format that grows a version constant and is never added here is
    invisible to diagnostics and to the backup manifest, which is exactly when
    somebody needs to see it.
    """
    report = version_report()

    for key in (
        "app", "vault", "min_vault", "schema", "session", "settings",
        "config", "identity", "backup_manifest", "activity_schema",
        "plugin_api",
    ):
        assert key in report, f"version_report() is missing '{key}'"

    # One number covers everything a plugin relies on, its package included.
    assert not {"min_plugin_api", "kpp_format", "min_kpp_format"} & set(report)

    # The interface is part of the app, so it has no version of its own.
    assert not [key for key in report if "gui" in key or "kpi" in key]

    assert report["app"] == APP_VERSION
    assert report["vault"] == VAULT_VERSION
    assert all(
        isinstance(value, (int, str)) for value in report.values()
    ), "the report has to be JSON-serialisable — it is stamped into backups"


def test_the_plugin_api_only_moves_when_plugins_would_stop_working():
    """Raising it refuses every plugin there is. Adding something new does not raise it."""
    assert PLUGIN_API_VERSION == 15
