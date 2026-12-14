"""Generate simple monogram logos for a brand folder (`pbrand logo`).

    symbol.png          square: initials on the dark colour, thin accent line under them
    wordmark.png        initials | full name, for white backgrounds
    wordmark-white.png  the same for dark backgrounds

Fonts come from the brand's heading (initials) and body (name) fonts when their files can be
found in the Windows font folder; otherwise a default font is used.
"""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import Brand, hex_to_rgb

FONT_FILES = {
    "georgia": "georgia.ttf", "calibri": "calibri.ttf", "segoe ui": "segoeui.ttf", "arial": "arial.ttf",
    "cambria": "cambria.ttc", "garamond": "GARA.TTF", "times new roman": "times.ttf", "consolas": "consola.ttf",
}


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    folder = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    file = FONT_FILES.get(name.lower(), f"{name}.ttf")
    for candidate in (folder / file, Path(file)):
        try:
            return ImageFont.truetype(str(candidate), size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _spaced(draw: ImageDraw.ImageDraw, xy, text: str, font, fill, spacing: float) -> None:
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill, anchor="ls")
        x += draw.textlength(ch, font=font) + spacing


def _spaced_width(draw: ImageDraw.ImageDraw, text: str, font, spacing: float) -> float:
    return sum(draw.textlength(ch, font=font) for ch in text) + spacing * (len(text) - 1)


def _trim(im: Image.Image, pad: int = 0) -> Image.Image:
    box = im.getchannel("A").getbbox()
    if not box:
        return im
    l, t, r, b = box
    return im.crop((max(l - pad, 0), max(t - pad, 0), min(r + pad, im.width), min(b + pad, im.height)))


def symbol(initials: str, bg: str, fg: str, line: str, heading_font: str, size: int = 1200) -> Image.Image:
    im = Image.new("RGBA", (size, size), hex_to_rgb(bg) + (255,))
    d = ImageDraw.Draw(im)
    font = _font(heading_font, int(size * 0.30))
    spacing = size * 0.02
    w = _spaced_width(d, initials, font, spacing)
    base = size * 0.58
    _spaced(d, ((size - w) / 2, base), initials, font, hex_to_rgb(fg), spacing)
    lw, lh = size * 0.36, max(int(size * 0.016), 2)
    top = base + size * 0.09
    d.rectangle([(size - lw) / 2, top, (size + lw) / 2, top + lh], fill=hex_to_rgb(line))
    return im


def wordmark(initials: str, name: str, ink: str, rule: str, name_color: str, heading_font: str, body_font: str,
             height: int = 600) -> Image.Image:
    im = Image.new("RGBA", (height * 6, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    big = _font(heading_font, int(height * 0.62))
    small = _font(body_font, int(height * 0.21))
    spacing = height * 0.035
    base = height * 0.74
    _spaced(d, (0, base), initials, big, hex_to_rgb(ink), spacing)
    x = _spaced_width(d, initials, big, spacing) + height * 0.16
    d.rectangle([x, height * 0.18, x + max(height * 0.018, 2), height * 0.80], fill=hex_to_rgb(rule))
    x += height * 0.16
    words = name.split()
    lines = [" ".join(words[:-1]), words[-1]] if len(words) > 2 else [name]
    if len(lines) == 2:
        d.text((x, height * 0.45), lines[0], font=small, fill=hex_to_rgb(name_color), anchor="ls")
        d.text((x, height * 0.74), lines[1], font=small, fill=hex_to_rgb(name_color), anchor="ls")
    else:
        d.text((x, height * 0.60), lines[0], font=small, fill=hex_to_rgb(name_color), anchor="ls")
    return _trim(im, pad=4)


def make_logos(brand: Brand, folder: Path | None = None, initials: str | None = None,
               name: str | None = None) -> list[Path]:
    """Write symbol.png, wordmark.png and wordmark-white.png into the brand folder."""
    folder = Path(folder or brand.root)
    initials = initials or brand.name
    name = name or brand.owner
    head, body = brand.font("heading"), brand.font("body")
    accent_light = brand.stripes[len(brand.stripes) // 2] if brand.stripes else brand.color("primary")
    out = {
        "symbol.png": symbol(initials, brand.color("dark"), brand.color("light"), accent_light, head),
        "wordmark.png": wordmark(initials, name, brand.color("text"), brand.color("primary"), brand.color("muted"),
                                 head, body),
        "wordmark-white.png": wordmark(initials, name, brand.color("light"), accent_light, brand.color("line"),
                                       head, body),
    }
    paths = []
    for file, im in out.items():
        path = folder / file
        im.save(path, optimize=True)
        paths.append(path)
    return paths
