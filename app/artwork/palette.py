"""Extract a cover's colours, and make readable ones for the theme and the player."""
from __future__ import annotations

import colorsys
import io
from typing import NamedTuple

from PIL import Image


def luminance(rgb: tuple[float, float, float]) -> float:
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in rgb]
    return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def _accent(hue: float, saturation: float, target: float) -> str:
    # Keep the artwork's hue; solve for lightness at a readable luminance.
    low, high = 0.0, 1.0
    for _ in range(24):
        lightness = (low + high) / 2
        rgb = colorsys.hls_to_rgb(hue, lightness, saturation)
        if luminance(rgb) < target:
            low = lightness
        else:
            high = lightness
    return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)


def _pixels(data: bytes) -> Image.Image | None:
    """A cover's pixels in one row, from a small copy and without transparent ones."""
    with Image.open(io.BytesIO(data)) as source:
        source.thumbnail((64, 64))
        pixels = [rgb[:3] for rgb in source.convert("RGBA").get_flattened_data()
                  if rgb[3] >= 128]
    if not pixels:
        return None
    sample = Image.new("RGB", (len(pixels), 1))
    sample.putdata(pixels)
    return sample


def extract_palette(data: bytes) -> dict[str, str]:
    """Quantize a small image, preferring sizeable colourful regions.

    `a` and `b` are for dark mode. Light mode has `la` and `lb` for fills, which take
    dark ink, and `ia` and `ib` for words and icons, which are readable on the page.

    Transparent pixels are excluded. Neutral covers retain a neutral accent;
    empty or unreadable art returns no palette so the GUI can use its preset.
    """
    try:
        sample = _pixels(data)
        if sample is None:
            return {}
        quantized = sample.quantize(colors=12, method=Image.Quantize.MEDIANCUT)
        palette = quantized.getpalette()
        candidates = []
        for count, index in quantized.getcolors():
            rgb = tuple(c / 255 for c in palette[index * 3:index * 3 + 3])
            hue, lightness, saturation = colorsys.rgb_to_hls(*rgb)
            # Black/white borders should not bury the cover's colourful areas.
            score = count * (0.15 + saturation) * (0.25 if lightness < .08 or lightness > .92 else 1)
            candidates.append((score, hue, saturation))
        _, hue, saturation = max(candidates)
        return {
            "a": _accent(hue, saturation, .26),
            "b": _accent(hue, saturation, .40),
            "la": _accent(hue, saturation, .36),
            "lb": _accent(hue, saturation, .42),
            "ia": _accent(hue, saturation, .10),
            "ib": _accent(hue, saturation, .13),
        }
    except (OSError, ValueError):
        return {}


class _Colour(NamedTuple):
    share: float        # of the picture
    hue: float
    saturation: float
    chroma: float       # the largest channel minus the smallest
    light: float


def _colours(sample: Image.Image) -> list[_Colour]:
    quantized = sample.quantize(colors=16, method=Image.Quantize.FASTOCTREE, kmeans=2)
    palette = quantized.getpalette()
    found = []
    for count, index in quantized.getcolors():
        rgb = tuple(c / 255 for c in palette[index * 3:index * 3 + 3])
        hue, _, saturation = colorsys.rgb_to_hls(*rgb)
        found.append(_Colour(count / sample.width, hue, saturation, max(rgb) - min(rgb), luminance(rgb)))
    return found


def _apart(one: float, other: float) -> float:
    """How far two hues are apart, the shorter way round: 0 to 0.5."""
    gap = abs(one - other)
    return min(gap, 1 - gap)


def _light_panel(hue: float, saturation: float, second_hue: float, second_saturation: float) -> dict[str, str]:
    """`extract_panel()` for light mode: a pale background, for black text."""
    pale = min(saturation, .75)
    return {"deep": _accent(hue, pale, .84),
            "mid": _accent(hue, pale, .72),
            "hot": _accent(second_hue, min(second_saturation, .8), .60),
            "warm": _accent(hue, min(saturation * 1.25, .95), .34),
            "ink": _accent(hue, pale, .07)}


def extract_panel(data: bytes) -> dict[str, str | dict[str, str]]:
    """The player's colours for a cover, or nothing for one that cannot be read.

    `deep`, `mid` and `hot` are its background, from the dark side to the bright
    one, and `warm` is what is lit on it. The hues are the cover's and the
    brightness is always the same, so white text is readable on every cover.
    `light` has the same four for light mode, where black text is, and `ink` for
    words and icons that are lit.
    """
    try:
        sample = _pixels(data)
        if sample is None:
            return {}
        colours = _colours(sample)
    except (OSError, ValueError):
        return {}

    # A few stray coloured pixels do not make a grey cover colourful.
    if max((c.chroma for c in colours if c.share > .004), default=0) < .08:
        return {"deep": _accent(0, 0, .008), "mid": _accent(0, 0, .035),
                "hot": _accent(0, 0, .09), "warm": _accent(0, 0, .78),
                "light": _light_panel(0, 0, 0, 0)}

    main = max(colours, key=lambda c: c.share * c.chroma ** 1.5)
    # Next to the main colour, the one furthest from it that still goes with it.
    near = [c for c in colours if c.chroma > .15 and c.share > .02 and _apart(c.hue, main.hue) < .17]
    second = max(near, default=main,
                 key=lambda c: c.share * c.chroma * (.15 + 6 * _apart(c.hue, main.hue)))
    light = max(colours, key=lambda c: c.light * min(1, c.share / .01) * (1 if c.chroma > .05 else .8))
    if light.light < .35:       # Nothing light in it: a light shade of the main colour.
        light_hue, light_saturation = main.hue, .7
    else:
        light_hue, light_saturation = light.hue, min(light.saturation, .95) if light.chroma > .05 else 0

    saturation = min(main.saturation, .75)
    return {"deep": _accent(main.hue, saturation, .012),
            "mid": _accent(main.hue, saturation, .055),
            "hot": _accent(second.hue, min(second.saturation, .7), .13),
            "warm": _accent(light_hue, light_saturation, .72),
            "light": _light_panel(main.hue, main.saturation, second.hue, second.saturation)}
