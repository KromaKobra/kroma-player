"""Backend-owned playback policy, read and written through the settings store.

These are not presentation. "How long must a track play before it counts as
listened" changes what the queue *does*, so it belongs to the backend and would
still make sense if the frontend were a CLI — unlike a column width, which the
GUI owns outright. They live in the ``app`` scope of ``settings.json``, through
:class:`~app.settings.store.SettingsStore`.

The store keeps strings and never interprets them, so coercion and clamping
happen here, once, rather than at every reader.
"""
from __future__ import annotations

from typing import Optional

from app.queue.queue_manager import REPEAT_MODES
from app.settings.store import SettingsStore

# Keys, and the values used when the store has nothing to say.
LISTENED_THRESHOLD_KEY = "listened_threshold_seconds"
MAX_HISTORY_KEY = "max_history_size"
QUEUE_LIMIT_KEY = "persisted_queue_limit"
VOLUME_KEY = "volume"
SHUFFLE_KEY = "shuffle"
REPEAT_MODE_KEY = "repeat_mode"
AUTOPLAY_KEY = "autoplay"
ADAPTIVE_KEY = "adaptive"
LEVELING_KEY = "volume_leveling"
LEVELING_TARGET_KEY = "volume_leveling_target"
OUTPUT_DEVICE_KEY = "audio_output_device"
OUTPUT_DEVICE_NAME_KEY = "audio_output_device_name"

DEFAULT_LISTENED_THRESHOLD = 3.0
DEFAULT_MAX_HISTORY = 100
DEFAULT_QUEUE_LIMIT = 500
DEFAULT_VOLUME = 0.2
DEFAULT_REPEAT_MODE = "off"
# In LUFS. About what streaming services play at: most music is mastered louder, so
# songs are mostly turned down to it, which always works. Turning one up needs room
# above the player's volume.
DEFAULT_LEVELING_TARGET = -14.0
MIN_LEVELING_TARGET = -24.0
MAX_LEVELING_TARGET = -8.0
# Empty = follow whatever the system is using. Not a device id, so it can never
# collide with one.
DEFAULT_OUTPUT_DEVICE = ""
DEFAULT_OUTPUT_DEVICE_NAME = ""


def _as_float(value, default: float, minimum: float, maximum: float) -> float:
    try:
        return max(minimum, min(float(value), maximum))
    except (TypeError, ValueError):
        return default


def _as_int(value, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(int(value), maximum))
    except (TypeError, ValueError):
        return default


def _as_str(value) -> str:
    """Coerce to text, treating absence as the empty string.

    No default parameter because every string key here defaults to empty and
    means the same thing by it: nothing was chosen.
    """
    return "" if value is None else str(value)


class PlaybackSettings:
    """Typed accessors over the playback keys.

    Constructed with ``None`` it simply serves the defaults, so anything that
    builds a :class:`~app.viewmodels.player_view_model.PlayerViewModel` without
    a session — a test, a script — still gets the documented behaviour.
    """

    def __init__(self, store: Optional[SettingsStore]) -> None:
        self._store = store

    # -- listen threshold ----------------------------------------------

    @property
    def listened_threshold_seconds(self) -> float:
        if self._store is None:
            return DEFAULT_LISTENED_THRESHOLD
        return _as_float(
            self._store.app_get(LISTENED_THRESHOLD_KEY, DEFAULT_LISTENED_THRESHOLD),
            DEFAULT_LISTENED_THRESHOLD, 0.0, 60.0,
        )

    @listened_threshold_seconds.setter
    def listened_threshold_seconds(self, value: float) -> None:
        if self._store is not None:
            self._store.app_set(
                LISTENED_THRESHOLD_KEY,
                _as_float(value, DEFAULT_LISTENED_THRESHOLD, 0.0, 60.0),
            )

    # -- history cap ----------------------------------------------------

    @property
    def max_history_size(self) -> int:
        if self._store is None:
            return DEFAULT_MAX_HISTORY
        return _as_int(
            self._store.app_get(MAX_HISTORY_KEY, DEFAULT_MAX_HISTORY),
            DEFAULT_MAX_HISTORY, 1, 10_000,
        )

    @max_history_size.setter
    def max_history_size(self, value: int) -> None:
        if self._store is not None:
            self._store.app_set(
                MAX_HISTORY_KEY, _as_int(value, DEFAULT_MAX_HISTORY, 1, 10_000)
            )

    # -- keeping the queue ------------------------------------------------
    #
    # One question for the user, on or off, over a key that holds a number. The
    # queue is saved whole now, but earlier versions capped it here and read 0
    # as "do not save it". Keeping their key keeps every version of Kroma in
    # agreement about this vault, and the number still caps the lists written
    # for them.

    @property
    def remember_queue(self) -> bool:
        return self.persisted_queue_limit > 0

    @remember_queue.setter
    def remember_queue(self, value: bool) -> None:
        if bool(value) != self.remember_queue:
            self.persisted_queue_limit = DEFAULT_QUEUE_LIMIT if value else 0

    @property
    def persisted_queue_limit(self) -> int:
        if self._store is None:
            return DEFAULT_QUEUE_LIMIT
        return _as_int(
            self._store.app_get(QUEUE_LIMIT_KEY, DEFAULT_QUEUE_LIMIT),
            DEFAULT_QUEUE_LIMIT, 0, 100_000,
        )

    @persisted_queue_limit.setter
    def persisted_queue_limit(self, value: int) -> None:
        if self._store is not None:
            self._store.app_set(
                QUEUE_LIMIT_KEY, _as_int(value, DEFAULT_QUEUE_LIMIT, 0, 100_000)
            )

    # -- shuffle, repeat and autoplay -----------------------------------
    #
    # How you listen rather than where you were, so they are kept even when the
    # queue is not.

    @property
    def shuffle(self) -> bool:
        return self._store is not None and self._store.app_get(SHUFFLE_KEY, False) is True

    @shuffle.setter
    def shuffle(self, value: bool) -> None:
        if self._store is not None:
            self._store.app_set(SHUFFLE_KEY, bool(value))

    @property
    def repeat_mode(self) -> str:
        """One of ``REPEAT_MODES``. Anything else in the file reads as off."""
        value = None if self._store is None else self._store.app_get(REPEAT_MODE_KEY)
        return value if value in REPEAT_MODES else DEFAULT_REPEAT_MODE

    @repeat_mode.setter
    def repeat_mode(self, value: str) -> None:
        if self._store is not None and value in REPEAT_MODES:
            self._store.app_set(REPEAT_MODE_KEY, value)

    @property
    def autoplay(self) -> bool:
        return self._store is not None and self._store.app_get(AUTOPLAY_KEY, False) is True

    @autoplay.setter
    def autoplay(self, value: bool) -> None:
        if self._store is not None:
            self._store.app_set(AUTOPLAY_KEY, bool(value))

    @property
    def adaptive(self) -> bool:
        """Whether shuffle and Autoplay lean toward what is liked. Only a no is a no."""
        return self._store is None or self._store.app_get(ADAPTIVE_KEY, True) is not False

    @adaptive.setter
    def adaptive(self, value: bool) -> None:
        if self._store is not None:
            self._store.app_set(ADAPTIVE_KEY, bool(value))

    # -- output level ---------------------------------------------------
    #
    # Backend state rather than a GUI preference: the level the audio comes out
    # at is what the player *does*, and a second GUI should inherit it rather
    # than start over at a default. Zero is a real saved value — muting and
    # closing has to come back muted, or the setting is only half remembered.

    @property
    def volume(self) -> float:
        if self._store is None:
            return DEFAULT_VOLUME
        return _as_float(
            self._store.app_get(VOLUME_KEY, DEFAULT_VOLUME), DEFAULT_VOLUME, 0.0, 1.0
        )

    @volume.setter
    def volume(self, value: float) -> None:
        if self._store is not None:
            self._store.app_set(VOLUME_KEY, _as_float(value, DEFAULT_VOLUME, 0.0, 1.0))

    # -- volume leveling ------------------------------------------------

    @property
    def leveling(self) -> bool:
        """Whether every song is brought to one loudness. Only a yes is a yes."""
        return self._store is not None and self._store.app_get(LEVELING_KEY, False) is True

    @leveling.setter
    def leveling(self, value: bool) -> None:
        if self._store is not None:
            self._store.app_set(LEVELING_KEY, bool(value))

    @property
    def leveling_target_lufs(self) -> float:
        if self._store is None:
            return DEFAULT_LEVELING_TARGET
        return _as_float(
            self._store.app_get(LEVELING_TARGET_KEY, DEFAULT_LEVELING_TARGET),
            DEFAULT_LEVELING_TARGET, MIN_LEVELING_TARGET, MAX_LEVELING_TARGET,
        )

    @leveling_target_lufs.setter
    def leveling_target_lufs(self, value: float) -> None:
        if self._store is not None:
            self._store.app_set(LEVELING_TARGET_KEY, _as_float(
                value, DEFAULT_LEVELING_TARGET, MIN_LEVELING_TARGET, MAX_LEVELING_TARGET))

    # -- output device --------------------------------------------------
    #
    # Same reasoning as the level: which speaker the audio comes out of is what
    # the player does, not how a GUI draws it. Empty means "follow the system
    # default", which is both the shipped behaviour and what an unrecognised
    # value degrades to.
    #
    # The description is stored beside the id because a Bluetooth id embeds the
    # profile the device connected under, and that changes when it reconnects.
    # Without the name, a pair of headphones would be a different device every
    # time it was switched on.

    @property
    def output_device(self) -> str:
        if self._store is None:
            return DEFAULT_OUTPUT_DEVICE
        return _as_str(self._store.app_get(OUTPUT_DEVICE_KEY, DEFAULT_OUTPUT_DEVICE))

    @output_device.setter
    def output_device(self, value: str) -> None:
        if self._store is not None:
            self._store.app_set(OUTPUT_DEVICE_KEY, _as_str(value))

    @property
    def output_device_name(self) -> str:
        if self._store is None:
            return DEFAULT_OUTPUT_DEVICE_NAME
        return _as_str(
            self._store.app_get(OUTPUT_DEVICE_NAME_KEY, DEFAULT_OUTPUT_DEVICE_NAME)
        )

    @output_device_name.setter
    def output_device_name(self, value: str) -> None:
        if self._store is not None:
            self._store.app_set(OUTPUT_DEVICE_NAME_KEY, _as_str(value))
