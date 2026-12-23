"""Extract a cover's colours, and make readable ones for the theme and the player."""
from __future__ import annotations

import colorsys
import io
import re
from typing import NamedTuple

from PIL import Image


def luminance(rgb: tuple[float, float, float]) -> float:
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in rgb]
    return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def _hex(rgb: tuple[float, ...]) -> str:
    return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)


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
    return _hex(rgb)


def _rgb(colour: str) -> tuple[float, ...]:
    return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _moved(colour: str, target: float) -> str:
    """*colour*, lighter or darker, at luminance *target*."""
    rgb = _rgb(colour)
    if luminance(rgb) < target:
        hue, _, saturation = colorsys.rgb_to_hls(*rgb)
        # Almost black is fully saturated on paper. Nobody sees that, so it goes grey.
        return _accent(hue, saturation * min(1, (max(rgb) - min(rgb)) / .12), target)
    low, high = 0.0, 1.0
    for _ in range(24):
        share = (low + high) / 2
        if luminance(tuple(c * share for c in rgb)) < target:
            low = share
        else:
            high = share
    return _hex(tuple(c * share for c in rgb))


def _pair(colour: str, least: float, most: float) -> tuple[str, str]:
    """*colour* as it is, or moved just inside the limits, and a lighter second one."""
    light = luminance(_rgb(colour))
    within = min(max(light, least), most)
    first = colour if within == light else _moved(colour, within)
    # Short of white, or the pair of a bright colour would end in it.
    second = min(within * 1.5, most, .8)
    return first, _moved(first, second) if second > within else first


def accent_palette(colour: str) -> dict[str, str]:
    """The accents for a colour the listener picked, `#rrggbb`, or nothing for other text.

    The keys are those of `extract_palette()`. That one sets the brightness itself.
    Here the colour stays exactly as picked wherever it can be read.
    """
    if not isinstance(colour, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
        return {}
    colour = colour.lower()
    a, b = _pair(colour, .22, 1)            # as dark as Aurora, the darkest preset
    la, lb = _pair(colour, .21, .47)        # dark ink is readable on it, and white is not too near
    ia, ib = _pair(colour, 0, .14)          # readable on the page and in a field
    return {"a": a, "b": b, "la": la, "lb": lb, "ia": ia, "ib": ib}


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
