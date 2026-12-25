"""Level trims, in decibels, and the one place they become a multiplier.

Two trims set by the listener share this module. The instrumental trim
(:class:`~app.settings.backing_track.BackingTrackSettings`) is a blanket
correction for instrumentals tending to come out quieter than their mix, stored
in the settings; a track's own ``gain_db`` is a correction for how *one
recording* was mastered, stored on the row. They answer different questions and
a track can want both, so they stack — but the arithmetic and the bounds are the
same either way, and duplicating ``10 ** (db / 20)`` across the backend and the
editor is how the two would eventually disagree.

Volume leveling is the third part of the sum, and nobody types it in:
:func:`leveling_gain_db` works it out from how loud a song was measured to be.

All are playback-time trims. **Nothing here ever rewrites an audio file**, so
raising or lowering a value later costs nothing and loses nothing.
"""
from __future__ import annotations

# Bounds for a track's level trim, in decibels. Deliberately the same range as
# the instrumental trim: wide enough to rescue a recording mastered well below
# everything around it, narrow enough that a mistyped value cannot make the next
# track deafening.
MIN_GAIN_DB = -12.0
MAX_GAIN_DB = 12.0

# Zero means "play it as it was recorded", which is why it is the default: a
# correction is only right for the recording that needed it.
DEFAULT_GAIN_DB = 0.0

# What a loudness meter shows for a file with nothing to hear: the quietest it goes.
SILENT_LUFS = -70.0


def clamp_gain_db(value) -> float:
    """Coerce *value* to decibels within the allowed range.

    Anything unparseable is treated as absent rather than raising — a hand-edited
    database or a GUI sending nonsense should land on "no correction", not stop
    a track from playing.
    """
    try:
        return max(MIN_GAIN_DB, min(float(value), MAX_GAIN_DB))
    except (TypeError, ValueError):
        return DEFAULT_GAIN_DB


def db_to_linear(decibels) -> float:
    """Turn a decibel trim into the factor an audio output multiplies by.

    Unity on bad input, for the same reason :func:`clamp_gain_db` returns zero:
    the failure mode of a level control should be "no effect", never silence and
    never full scale.
    """
    try:
        return 10.0 ** (float(decibels) / 20.0)
    except (TypeError, ValueError):
        return 1.0


def leveling_gain_db(lufs: float, target: float) -> float:
    """What brings a song measured at *lufs* to *target*.

    A silent file has nothing to bring anywhere. A boost stops at the most a
    listener could ask for by hand, so a near-silent recording is not all hiss;
    turning a song down can go as far as it has to.
    """
    if lufs <= SILENT_LUFS:
        return DEFAULT_GAIN_DB
    return min(target - lufs, MAX_GAIN_DB)
