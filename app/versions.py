from __future__ import annotations

# ---------------------------------------------------------------------------
# Identity versions — semver strings, ordered comparison only
# ---------------------------------------------------------------------------

# The most recent release. Bumped in the same commit that adds
# ``docs/changelog/v<APP_VERSION>.md``; that commit lands on ``main``, and the
# tag ``v<APP_VERSION>`` is applied to it. The rule is not bookkeeping — the
# updater in :mod:`app.update` compares this against the newest tag on GitHub,
# so a value that trails the tags offers every user an update to the version
# they are already running. ``tests/test_versions.py`` enforces the changelog
# half of it, which is the half that can be checked offline.
APP_VERSION = "1.5.1"

# Everything a plugin can rely on, docs/PLUGIN_API.md: the manifest, the messages,
# the rows and the package. A plugin's `api` must equal it, so bump it when existing
# plugins would stop working and for nothing else. Adding something new does not.
PLUGIN_API_VERSION = 15

# The Python that releases ship. A compiled plugin only runs on the one it was compiled
# for, so changing this means a new build of every plugin.
RELEASE_PYTHON = "3.15"

VAULT_VERSION = 1
MIN_VAULT_VERSION = 1


def version_report() -> dict:
    """Return every version in the system as one flat mapping.

    Aggregated rather than centralised. The file-format versions gathered below
    stay in the modules that read and write those files: that is where a format
    change is made, and so it is where forgetting to bump one would be noticed.
    This exists so a diagnostics view or a backup manifest can report the whole
    set without knowing where each constant lives.

    The imports are inside the function deliberately. ``app.backup.manifest``
    and others here import this module themselves, and a release build reads
    ``APP_VERSION`` from it before anything is installed; pulling the settings,
    session, database and backup packages in at import time would turn this into
    a hub that most of the application transitively depends on.
    """
    from app.activity.schema import SCHEMA_VERSION as ACTIVITY_SCHEMA_VERSION
    from app.backup.identity import IDENTITY_VERSION
    from app.backup.manifest import MANIFEST_VERSION
    from app.config.kord_config import CONFIG_VERSION
    from app.database.schema import SCHEMA_VERSION
    from app.session import SESSION_VERSION
    from app.settings.file import SETTINGS_VERSION

    return {
        # Identity
        "app": APP_VERSION,
        # Contracts owned here
        "vault": VAULT_VERSION,
        "min_vault": MIN_VAULT_VERSION,
        "plugin_api": PLUGIN_API_VERSION,
        # File formats, owned by their readers and writers
        "schema": SCHEMA_VERSION,
        "activity_schema": ACTIVITY_SCHEMA_VERSION,
        "session": SESSION_VERSION,
        "settings": SETTINGS_VERSION,
        "config": CONFIG_VERSION,
        "identity": IDENTITY_VERSION,
        "backup_manifest": MANIFEST_VERSION,
    }
