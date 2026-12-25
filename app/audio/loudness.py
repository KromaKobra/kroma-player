"""How loud a song is: along its length, for the bars on the seek bar, and as a whole."""
from __future__ import annotations

import array
import math
import sys
import threading
from pathlib import Path

from app.audio.gain import SILENT_LUFS
from app.utils.binaries import ffmpeg_path
from app.utils.proc import read_ffmpeg

# Enough for a seek bar of 2000 px, and one byte each. On a wider one some neighbours
# are the same height.
BARS = 400

# Enough to hear loudness by, and a tenth of the work of the full rate.
RATE = 4000

# Below this, of 32768, a song is silent and has nothing to show.
SILENCE = 8


def measure(path: Path, cancelled: threading.Event | None = None) -> bytes:
    """`BARS` levels from 0 to 255 along the song in *path*.

    Empty when there is nothing to show: a silent or very short file, or one
    that cannot be read. Setting *cancelled* ends it early, and that is empty too.
    """
    try:
        raw = read_ffmpeg([
            ffmpeg_path() or "ffmpeg", "-v", "error", "-nostdin", "-i", str(path),
            "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-",
        ], cancelled)
    except RuntimeError:
        return b""
    samples = array.array("h")
    samples.frombytes(raw[:len(raw) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    return _levels(samples)


def integrated_loudness(path: Path, cancelled: threading.Event | None = None) -> float | None:
    """How loud the whole song in *path* is, in LUFS (EBU R 128).

    That is loudness as it is heard, with the quiet passages left out, and what
    streaming services level by. `SILENT_LUFS` for silence, and None for a file that
    cannot be read or is too short to say. Setting *cancelled* ends it early, with None.

    Runs at low priority and on one thread: a whole library is measured this way
    behind whatever the computer is being used for.
    """
    try:
        # The meter writes its reading so far ten times a second. The last one is of
        # the whole song.
        said = read_ffmpeg([
            ffmpeg_path() or "ffmpeg", "-v", "error", "-nostdin", "-threads", "1", "-i", str(path),
            "-map", "0:a:0", "-af",
            "ebur128=metadata=1,ametadata=mode=print:key=lavfi.r128.I:file=-",
            "-f", "null", "-",
        ], cancelled, timeout=600, background=True)
        lufs = float(said.rpartition(b"lavfi.r128.I=")[2])
    except (RuntimeError, ValueError):
        return None
    return max(lufs, SILENT_LUFS) if math.isfinite(lufs) else SILENT_LUFS


def _levels(samples: array.array) -> bytes:
    count = len(samples)
    if count < BARS:
        return b""
    heard = []
    for i in range(BARS):
        part = samples[i * count // BARS:(i + 1) * count // BARS]
        heard.append(math.sqrt(math.sumprod(part, part) / len(part)))
    peak = max(heard)
    if peak < SILENCE:
        return b""
    # Nearly the loudest, so one click does not flatten the rest. In a song that is
    # nearly all silence that would be the silence, hence the tenth of the peak.
    loud = max(sorted(heard)[BARS * 95 // 100], peak / 10)
    return bytes(round(255 * min(1, (level / loud) ** 1.5)) for level in heard)
