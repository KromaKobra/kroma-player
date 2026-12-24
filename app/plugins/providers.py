"""Providers — the questions the core can ask, and the one object that asks them.

Nothing outside :mod:`app.plugins` speaks the protocol. A view model or a worker
is handed a :class:`ProviderRegistry` and asks it for a *capability* — "is there
an audio source for this row", "who can identify an artist" — and gets back an
object with ordinary methods, or ``None``. "None" is an ordinary answer: it is
what a plain install says to every question here, and every caller has a path
for it.

Each provider is a typed façade over JSON-RPC calls to one plugin. Rows go over
the wire as the dicts the import list and the search results use, with ids as
``{"provider:kind": value}`` maps — the shape :mod:`app.plugins.external_ids`
reads — so nothing is translated.

A row that comes back is checked: :func:`checked_row` keeps what a row holds and
only the kinds of id its plugin declares. The id tables keep any key they are
given, so this is the one place that stands between a plugin and the library.

Tests replace the registry with in-process fakes (``tests/fakes/providers.py``)
— subclasses of the classes here that answer from dicts — so everything above
this layer is exercised without a process anywhere.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from PySide6.QtCore import QObject, Signal

from app.plugins import external_ids
from app.plugins.manifest import (
    IdKind,
    ImportSourceDecl,
    PluginManifest,
    TrackSourceDecl,
)
from app.plugins.process import (
    ERROR_CONSENT_REQUIRED,
    ERROR_METHOD_NOT_FOUND,
    PluginError,
    ProgressCallback,
    StopCheck,
)

logger = logging.getLogger(__name__)

#: How long each kind of question may take. Generous: these are network round
#: trips through a program that may itself be starting a child process.
TIMEOUT_QUERY = 45.0
TIMEOUT_LOOKUP = 90.0
#: Audio has no deadline — a long recording on a slow line is not a hang — and
#: is cancelled by the user rather than by the clock.
TIMEOUT_AUDIO: Optional[float] = None
#: Nor does making an instrumental, which can take minutes for one song.
TIMEOUT_MAKE: Optional[float] = None
#: A status answer may need a program of the plugin's own to start and look
#: around, which is slow from a cold cache in a way that means nothing is wrong.
TIMEOUT_STATUS = 150.0


class ConsentRequired(PluginError):
    """The plugin's terms have not been agreed to. Gate two of three."""

    def __init__(self, name: str) -> None:
        super().__init__(f"{name} needs you to agree to its terms first", ERROR_CONSENT_REQUIRED)


class UnsafeOutput(PluginError):
    """A plugin returned a file outside the folder it was given."""


# ----------------------------------------------------------------------
# Rows
# ----------------------------------------------------------------------

def _text(value: Any) -> str:
    return str(value).strip() if isinstance(value, (str, int)) else ""


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def _date(value: Any) -> Optional[int]:
    """A release date as ``YYYYMMDD``, padding a year or a year-month with zeros."""
    digits = "".join(ch for ch in _text(value) if ch.isdigit())
    return int(digits.ljust(8, "0")[:8]) if digits else None


def _str_list(value: Any) -> List[str]:
    return [v for v in value if isinstance(v, str) and v.strip()] if isinstance(value, (list, tuple)) else []


def _declared(ids: Any, manifest: PluginManifest, entity: str) -> Dict[str, Any]:
    """The part of *ids* whose kinds *manifest* declares for *entity*.

    This is the trust boundary for ids. Nothing after it checks again, and the
    tables keep whatever key they are handed.
    """
    kinds = manifest.declared_keys(entity)
    return {key: held for key, held in ids.items() if key in kinds} if isinstance(ids, Mapping) else {}


def checked_ids(ids: Any, manifest: PluginManifest, entity: str) -> Dict[str, str]:
    held = {key: _text(value) for key, value in _declared(ids, manifest, entity).items()}
    return {key: value for key, value in held.items() if value}


def checked_ref(ref: Any, manifest: PluginManifest, entity: str) -> Dict[str, Any]:
    """``{"name", "external_ids"}``, or ``{}`` for what names nobody."""
    name = _text(ref.get("name")) if isinstance(ref, Mapping) else ""
    return {"name": name, "external_ids": checked_ids(ref.get("external_ids"), manifest, entity)} if name else {}


def checked_row(row: Mapping[str, Any], manifest: PluginManifest) -> Dict[str, Any]:
    """A row a plugin sent, with only what a row holds and only ids of kinds it declares.

    ``artist`` is the credits joined with ", ", which is what tags, MPRIS and the
    display want; ``artist_refs`` is the structured form, which is what keeps a
    group with a comma in its name intact and carries each artist's identity.
    Empty lists and dicts mean "not known here", never "there are none".
    docs/PLUGIN_API.md lists every key.
    """
    urls, refs = _str_list(row.get("artwork_urls")), row.get("artist_refs")
    refs = [checked_ref(ref, manifest, external_ids.ARTIST) for ref in refs] if isinstance(refs, list) else []
    others = _declared(row.get("alternate_ids"), manifest, external_ids.TRACK)
    checked: Dict[str, Any] = {
        "title": _text(row.get("title")),
        "artist": _text(row.get("artist")),
        "album": _text(row.get("album")),
        "duration": _int(row.get("duration")),
        "release_date": _date(row.get("release_date")),
        "external_ids": checked_ids(row.get("external_ids"), manifest, external_ids.TRACK),
        "alternate_ids": {key: _str_list(values) for key, values in others.items() if _str_list(values)},
        "artwork_urls": urls,
        "cover_url": _text(row.get("cover_url")) or (urls[-1] if urls else ""),
        "artist_refs": [ref for ref in refs if ref],
        "album_ref": checked_ref(row.get("album_ref"), manifest, external_ids.ALBUM),
        "source_path": None,
        "provider": manifest.id,
    }
    # Only present when given, so a row that never had them cannot blank a stored value.
    for key in ("isrc", "genres", "bpm", "musical_key", "copyright_text"):
        value = ", ".join(_str_list(row[key])) if isinstance(row.get(key), list) else row.get(key)
        if value and isinstance(value, (str, int, float)):
            checked[key] = value
    return checked


def checked_entity(answer: Mapping[str, Any], manifest: PluginManifest, entity: str) -> Dict[str, Any]:
    """An artist or album answer: ``{"name", "artwork_urls", "external_ids", "provider"}``."""
    return {
        "name": _text(answer.get("name")),
        "artwork_urls": _str_list(answer.get("artwork_urls")),
        "external_ids": checked_ids(answer.get("external_ids"), manifest, entity),
        "provider": manifest.id,
    }


_SENT = ("title", "artist", "album", "duration", "release_date", "external_ids", "alternate_ids", "artwork_urls")


def sent_row(row: Mapping[str, Any]) -> Dict[str, Any]:
    """What of a core row a plugin is told. What is not known is left out."""
    def ref(of: Mapping[str, Any]) -> Dict[str, Any]:
        return {"name": of.get("name") or "", "external_ids": dict(of.get("external_ids") or {})}

    sent = {key: row[key] for key in _SENT if row.get(key)}
    if row.get("artist_refs"):
        sent["artist_refs"] = [ref(one) for one in row["artist_refs"]]
    if row.get("album_ref"):
        sent["album_ref"] = ref(row["album_ref"])
    return sent


def sent_file(probed: Any) -> Dict[str, Any]:
    """What a probed file — or a CSV row — tells an identity provider about itself."""
    path = getattr(probed, "path", None)
    return {
        "path": str(path) if path else None,
        "name": path.stem if path else "",
        "title": getattr(probed, "title", "") or "",
        "artist": getattr(probed, "artist", "") or "",
        "album": getattr(probed, "album", "") or "",
        "duration": _int(getattr(probed, "duration", 0)),
        "release_date": getattr(probed, "release_date", None),
        "external_ids": dict(getattr(probed, "external_ids", None) or {}),
        "from_csv": bool(getattr(probed, "from_csv", False)),
    }


def returned_file(raw: Any, output_dir: Path) -> Path:
    """A path a plugin returned, checked to be a file inside *output_dir*.

    The host made that folder for this one request and will delete it; a file
    anywhere else is either a plugin bug or a plugin trying to make the host
    move something it should not, and both are refused the same way.
    """
    if not isinstance(raw, str) or not raw:
        raise UnsafeOutput("The plugin returned no file")
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = output_dir / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(output_dir.resolve()):
        raise UnsafeOutput("The plugin returned a file outside the folder it was given")
    if not resolved.is_file():
        raise UnsafeOutput("The plugin returned a file that does not exist")
    return resolved


# ----------------------------------------------------------------------
# Providers
# ----------------------------------------------------------------------

class Provider:
    """One plugin, seen as one kind of answer."""

    def __init__(self, host: Any, manifest: PluginManifest) -> None:
        self.host = host
        self.manifest = manifest

    @property
    def plugin_id(self) -> str:
        return self.manifest.id

    @property
    def name(self) -> str:
        return self.manifest.name

    def _rows(self, result: Mapping[str, Any]) -> List[Dict[str, Any]]:
        rows = result.get("rows")
        return [checked_row(row, self.manifest) for row in rows
                if isinstance(row, Mapping)] if isinstance(rows, list) else []

    def _call(self, method: str, params: Mapping[str, Any], *, timeout: Optional[float],
              should_stop: StopCheck = None, on_progress: ProgressCallback = None,
              job_label: str = "") -> Any:
        return self.host.call(
            self.plugin_id, method, params, timeout=timeout,
            should_stop=should_stop, on_progress=on_progress, job_label=job_label,
        )


class TrackSourceProvider(Provider):
    """Rows for the Search page, and how the plugin wants them asked for."""

    def __init__(self, host: Any, manifest: PluginManifest, source: TrackSourceDecl) -> None:
        super().__init__(host, manifest)
        self.source = source

    @property
    def key(self) -> str:
        return f"{self.plugin_id}/{self.source.id}"

    @property
    def label(self) -> str:
        return self.source.label

    @property
    def icon(self) -> str:
        return self.source.icon

    def rows(self, query: str, *, offset: int = 0, limit: int = 20,
             should_stop: StopCheck = None) -> List[Dict[str, Any]]:
        result = self._call("trackSource.rows", {
            "source": self.source.id, "query": query, "offset": offset, "limit": limit,
        }, timeout=TIMEOUT_QUERY, should_stop=should_stop) or {}
        return self._rows(result)


class IdentityProvider(Provider):
    """"Which recording is this?" — and which artist, and which album."""

    @property
    def entities(self) -> Tuple[str, ...]:
        return self.manifest.entities_for("identity") or (external_ids.TRACK,)

    def identify_file(self, probed: Any, *, filename_fallback: bool = False,
                      should_stop: StopCheck = None) -> Optional[Dict[str, Any]]:
        result = self._call("identify", {
            "entity": "track",
            "file": sent_file(probed),
            "options": {"filenameFallback": bool(filename_fallback)},
        }, timeout=TIMEOUT_LOOKUP, should_stop=should_stop) or {}
        match = result.get("match")
        return checked_row(match, self.manifest) if isinstance(match, Mapping) else None

    def identify_row(self, row: Mapping[str, Any], *,
                     should_stop: StopCheck = None) -> Optional[Dict[str, Any]]:
        result = self._call("identify", {
            "entity": "track", "row": sent_row(row), "options": {},
        }, timeout=TIMEOUT_LOOKUP, should_stop=should_stop) or {}
        match = result.get("match")
        return checked_row(match, self.manifest) if isinstance(match, Mapping) else None

    def identify_entity(self, entity: str, name: str, tracks: Sequence[Mapping[str, Any]], *,
                        should_stop: StopCheck = None) -> Dict[str, str]:
        """``{"provider:kind": value}`` naming this artist or album, or ``{}``."""
        result = self._call("identify", {
            "entity": entity, "name": name,
            "tracks": [sent_row(t) for t in tracks],
        }, timeout=TIMEOUT_LOOKUP, should_stop=should_stop) or {}
        return checked_ids(result.get("external_ids"), self.manifest, entity)


class MetadataProvider(Provider):
    """What a track, artist or album is called — and what is on an album."""

    @property
    def entities(self) -> Tuple[str, ...]:
        return self.manifest.entities_for("metadata")

    @property
    def album_tracks_supported(self) -> bool:
        return self.manifest.album_tracks

    def get(self, entity: str, ids: Mapping[str, str], *,
            should_stop: StopCheck = None) -> Optional[Dict[str, Any]]:
        result = self._call("metadata.get", {
            "entity": entity, "external_ids": dict(ids),
        }, timeout=TIMEOUT_LOOKUP, should_stop=should_stop) or {}
        row = result.get("row")
        if not isinstance(row, Mapping):
            return None
        if entity == external_ids.TRACK:
            return checked_row(row, self.manifest)
        return checked_entity(row, self.manifest, entity)

    def album_tracks(self, ids: Mapping[str, str], *,
                     should_stop: StopCheck = None) -> List[Dict[str, Any]]:
        """Every track on the release, **in its running order**. Nothing here may sort."""
        result = self._call("album.tracks", {
            "external_ids": dict(ids),
        }, timeout=TIMEOUT_LOOKUP, should_stop=should_stop) or {}
        return self._rows(result)


class ArtworkProvider(Provider):
    """Where a cover or a portrait can be fetched from."""

    @property
    def entities(self) -> Tuple[str, ...]:
        return self.manifest.entities_for("artwork")

    def get(self, entity: str, ids: Mapping[str, str], output_dir: Path, *,
            should_stop: StopCheck = None) -> Dict[str, Any]:
        """``{"urls": [...]}`` to walk, or ``{"file": Path}`` already fetched."""
        result = self._call("artwork.get", {
            "entity": entity, "external_ids": dict(ids),
            "outputDir": str(output_dir),
        }, timeout=TIMEOUT_LOOKUP, should_stop=should_stop) or {}
        if result.get("file"):
            return {"file": returned_file(result["file"], output_dir), "urls": []}
        return {"urls": _str_list(result.get("urls"))}


class AudioSource(Provider):
    """"Get audio for this track." The one provider that obtains a recording."""

    @property
    def roles(self) -> Tuple[str, ...]:
        return self.manifest.audio_roles

    @property
    def accepts(self) -> Tuple[str, ...]:
        return self.manifest.audio_accepts

    def accepts_row(self, row: Mapping[str, Any], role: str = "recording") -> bool:
        """Whether this source can fetch *row* — it holds a kind this source takes."""
        if role not in self.roles:
            return False
        ids = row.get("external_ids") or {}
        return any(ids.get(key) for key in self.accepts)

    def get(self, row: Mapping[str, Any], output_dir: Path, *, kind: str = "recording",
            should_stop: StopCheck = None, on_progress: ProgressCallback = None,
            job_label: str = "") -> Tuple[Path, Dict[str, Any]]:
        """Fetch the audio into *output_dir*. Returns ``(file, row describing it)``.

        The second consent gate is here, one line above the request: whatever
        happened since the plugin was started — terms changed by an upgrade,
        consent withdrawn — the request is not sent without it.
        """
        if not self.host.has_consent(self.plugin_id):
            raise ConsentRequired(self.name)
        result = self._call("audio.get", {
            "row": sent_row(row), "kind": kind, "outputDir": str(output_dir),
        }, timeout=TIMEOUT_AUDIO, should_stop=should_stop, on_progress=on_progress,
            job_label=job_label or f"Fetching {row.get('title') or 'audio'}") or {}
        path = returned_file(result.get("file"), output_dir)
        described = result.get("row")
        return path, (checked_row(described, self.manifest) if isinstance(described, Mapping) else {})


class InstrumentalMaker(Provider):
    """"Make this track's instrumental from its mix." How is the plugin's business.

    The plugin is handed a copy of the mix, never the vault's own file, and
    writes its answer into a folder made for the request — the same rule as
    every other file a plugin returns. Installing it is the host's job, under
    the host's length check.
    """

    def make(self, input_file: Path, duration: float, output_dir: Path, *,
             title: str = "", artist: str = "",
             should_stop: StopCheck = None, on_progress: ProgressCallback = None) -> Path:
        """Ask for an instrumental of *input_file*, written into *output_dir*. Returns it.

        *duration* is the mix's exact length in seconds, read off the file: the
        length the result must have for the mid-playback toggle to be seamless,
        and the one it is checked against before it is installed. The title and
        artist are for the plugin to show or log, and nothing else.
        """
        result = self._call("instrumental.make", {
            "input": str(input_file), "duration": float(duration),
            "outputDir": str(output_dir),
            "track": {"title": title, "artist": artist},
        }, timeout=TIMEOUT_MAKE, should_stop=should_stop, on_progress=on_progress,
            job_label=f"Making a backing track of {title or 'a track'}") or {}
        return returned_file(result.get("file"), output_dir)

    def status(self, *, should_stop: StopCheck = None) -> Tuple[bool, str]:
        """``(ready, message)``: whether a job could start now, in the plugin's words.

        The method is optional. A plugin without it has nothing to report, which
        is read as ready with nothing to say.
        """
        try:
            result = self._call("instrumental.status", {}, timeout=TIMEOUT_STATUS,
                                should_stop=should_stop) or {}
        except PluginError as exc:
            if exc.code == ERROR_METHOD_NOT_FOUND:
                return True, ""
            raise
        return bool(result.get("ready")), str(result.get("message") or "")


class ImportSourceProvider(Provider):
    """Rows for the import list from something the user typed or picked."""

    @property
    def sources(self) -> Tuple[ImportSourceDecl, ...]:
        return self.manifest.import_sources

    def resolve(self, source: ImportSourceDecl, text: str, *,
                should_stop: StopCheck = None) -> List[Dict[str, Any]]:
        result = self._call("importSource.resolve", {
            "source": source.local_id, "input": text,
        }, timeout=TIMEOUT_LOOKUP, should_stop=should_stop) or {}
        return self._rows(result)


# ----------------------------------------------------------------------
# The registry
# ----------------------------------------------------------------------

class ProviderRegistry(QObject):
    """Every capability the enabled plugins offer, asked for by kind.

    Built from the host's manifests on every question rather than cached, so
    turning a plugin off takes its providers away at once — there is no second
    list to keep in step. Asking costs a walk over a handful of manifests.

    ``changed`` fires whenever the answer to any question here may have moved:
    a plugin enabled, disabled, installed, removed or given consent. A view
    model holding something derived — the Search page's list of sources —
    re-reads on it.
    """

    changed = Signal()

    def __init__(self, host: Any = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.host = host
        if host is not None and hasattr(host, "plugins_changed"):
            host.plugins_changed.connect(self.changed)

    # -- what is on ------------------------------------------------------

    def _providers(self, kind: str) -> List[PluginManifest]:
        if self.host is None:
            return []
        return list(self.host.providers(kind))

    def declarations(self, entity: Optional[str] = None) -> List[IdKind]:
        """The id kinds enabled plugins declare — what editors, probes and CSVs know of."""
        if self.host is None:
            return []
        return list(self.host.declarations(entity))

    def declaration(self, entity: str, key: str) -> Optional[IdKind]:
        return next((k for k in self.declarations(entity) if k.key == key), None)

    # -- track sources ---------------------------------------------------

    def track_sources(self) -> List[TrackSourceProvider]:
        """Track sources a GUI can put a query to."""
        return [TrackSourceProvider(self.host, manifest, source)
                for manifest in self._providers("trackSources")
                for source in manifest.track_sources if source.query]

    def track_source(self, key: str) -> Optional[TrackSourceProvider]:
        return next((s for s in self.track_sources() if s.key == key), None)

    def unavailable_track_sources(self) -> List[Dict[str, Any]]:
        """Sources an installed plugin *would* offer, were it usable, and why not.

        ``[{key, label, plugin, pluginName, reason, enabled, needsConsent}]``.
        A plugin that is turned off, waiting on its terms or stopped after
        crashing still has a manifest saying what it provides, so a GUI can show
        the source with the reason beside it rather than have it vanish — which
        reads as the feature being gone, when it is one switch away.

        ``enabled`` tells the two apart: false is a plugin its owner turned
        off, which a GUI may reasonably leave unmentioned; true is one that is
        meant to be working and is not.

        A plugin that is not on this computer, or was made for another version of
        Kroma, is not listed: with no manifest there is nothing to say what it
        offered. Settings → Plugins lists those.
        """
        host = self.host
        if host is None or not hasattr(host, "records"):
            return []
        found: List[Dict[str, Any]] = []
        for record in host.records():
            manifest = record.manifest
            if manifest is None or host.usable(record.id):
                continue
            for source in manifest.track_sources:
                if not source.query:
                    continue
                found.append({
                    "key": f"{manifest.id}/{source.id}",
                    "label": source.label,
                    "plugin": manifest.id,
                    "pluginName": manifest.name,
                    "reason": host.unusable_reason(record.id),
                    "enabled": bool(host.is_enabled(record.id)),
                    "needsConsent": bool(
                        host.is_enabled(record.id) and host.needs_consent(record.id)
                    ),
                })
        return found

    # -- identity, metadata, artwork --------------------------------------

    def identity(self, entity: str = external_ids.TRACK) -> Optional[IdentityProvider]:
        for manifest in self._providers("identity"):
            provider = IdentityProvider(self.host, manifest)
            if entity in provider.entities:
                return provider
        return None

    def has_identity(self, entity: str = external_ids.TRACK) -> bool:
        return self.identity(entity) is not None

    def metadata(self, entity: str = external_ids.TRACK) -> Optional[MetadataProvider]:
        for manifest in self._providers("metadata"):
            provider = MetadataProvider(self.host, manifest)
            if entity in provider.entities:
                return provider
        return None

    def album_tracks(self) -> Optional[MetadataProvider]:
        for manifest in self._providers("metadata"):
            provider = MetadataProvider(self.host, manifest)
            if provider.album_tracks_supported:
                return provider
        return None

    def artwork(self, entity: str) -> List[ArtworkProvider]:
        """Every artwork provider for *entity*, in priority order — a fallback chain."""
        return [
            provider for provider in (ArtworkProvider(self.host, m) for m in self._providers("artwork"))
            if entity in provider.entities
        ]

    # -- audio -----------------------------------------------------------

    def audio_sources(self, role: str = "recording") -> List[AudioSource]:
        return [
            source for source in (AudioSource(self.host, m) for m in self._providers("audio"))
            if role in source.roles
        ]

    def has_audio_source(self, role: str = "recording") -> bool:
        return bool(self.audio_sources(role))

    def audio_source_for(self, row: Mapping[str, Any], role: str = "recording") -> Optional[AudioSource]:
        """The first source, in priority order, that can fetch *row*."""
        return next((s for s in self.audio_sources(role) if s.accepts_row(row, role)), None)

    def audio_keys(self, role: str = "recording") -> List[str]:
        """Every track key some enabled source can fetch audio by."""
        keys: List[str] = []
        for source in self.audio_sources(role):
            for key in source.accepts:
                if key not in keys:
                    keys.append(key)
        return keys

    # -- import sources --------------------------------------------------

    def import_sources(self) -> List[Tuple[ImportSourceProvider, ImportSourceDecl]]:
        found = []
        for manifest in self._providers("importSources"):
            provider = ImportSourceProvider(self.host, manifest)
            found.extend((provider, decl) for decl in provider.sources)
        return found

    def import_source(self, key: str) -> Optional[Tuple[ImportSourceProvider, ImportSourceDecl]]:
        return next(((p, d) for p, d in self.import_sources() if d.id == key), None)

    # -- instrumentals ---------------------------------------------------

    def instrumental_makers(self) -> List[InstrumentalMaker]:
        return [InstrumentalMaker(self.host, m) for m in self._providers("instrumentals")]

    def instrumental_maker(self) -> Optional[InstrumentalMaker]:
        """The first in the user's priority order, or ``None``."""
        return next(iter(self.instrumental_makers()), None)

    def has_instrumental_maker(self) -> bool:
        return bool(self.instrumental_makers())

    # -- consent ---------------------------------------------------------

    def has_consent(self, plugin_id: str) -> bool:
        return bool(self.host is not None and self.host.has_consent(plugin_id))


def first_artwork(
    registry: ProviderRegistry,
    entity: str,
    ids: Mapping[str, str],
    output_dir: Path,
    fetch_urls: Callable[[Iterable[str]], Optional[bytes]],
    *,
    should_stop: StopCheck = None,
) -> Optional[bytes]:
    """The first picture any artwork provider can supply, as bytes. ``None`` if none can.

    A fallback chain, first answer wins: each provider in priority order is
    asked, its URLs are walked with *fetch_urls*, and a provider that answers
    nothing — or fails — hands over to the next. Never raises, because artwork
    is a bonus on every path that asks for it.
    """
    if not ids:
        return None
    for provider in registry.artwork(entity):
        if should_stop is not None and should_stop():
            return None
        try:
            answer = provider.get(entity, ids, output_dir, should_stop=should_stop)
        except PluginError as exc:
            logger.debug("Artwork from %s failed: %s", provider.plugin_id, exc)
            continue
        if answer.get("file"):
            try:
                return Path(answer["file"]).read_bytes()
            except OSError:
                continue
        found = fetch_urls(answer.get("urls") or [])
        if found:
            return found
    return None
