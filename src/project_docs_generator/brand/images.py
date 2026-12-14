"""Brand images generated on the fly from brand.yaml and the logo files.

All functions return PNG bytes in a BytesIO, ready for python-pptx / python-docx.
"""

from __future__ import annotations

from functools import lru_cache
from io import BytesIO

from PIL import Image

from . import Brand, hex_to_rgb


def _png(im: Image.Image) -> BytesIO:
    buf = BytesIO()
    im.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))  # type: ignore[return-value]


def gradient_row(stops: list[tuple[float, str]], width: int) -> list[tuple[int, int, int]]:
    pts = [(pos, hex_to_rgb(c)) for pos, c in stops]
    row = []
    for x in range(width):
        t = x / max(width - 1, 1)
        for (p0, c0), (p1, c1) in zip(pts, pts[1:]):
            if p0 <= t <= p1:
                row.append(_lerp(c0, c1, (t - p0) / ((p1 - p0) or 1)))
                break
        else:
            row.append(pts[-1][1])
    return row


def rule(brand: Brand, width: int = 400, height: int = 8) -> BytesIO:
    """The short rule under titles: the brand's `rule:` colour (several colours blend left to right)."""
    row = Image.new("RGB", (width, 1))
    row.putdata(gradient_row(brand.rule_stops, width))
    return _png(row.resize((width, height), Image.NEAREST))


def _trim(im: Image.Image) -> Image.Image:
    bbox = im.getchannel("A").getbbox() if im.mode == "RGBA" else im.getbbox()
    return im.crop(bbox) if bbox else im


@lru_cache(maxsize=8)
def _logo_rgba(path: str) -> Image.Image:
    im = Image.open(path)
    if im.mode in ("P", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA")
    if im.mode != "RGBA":
        # Flat images (e.g. JPG on white): use darkness as alpha
        grey = im.convert("L")
        alpha = grey.point(lambda v: 255 - v)
        im = im.convert("RGB")
        im.putalpha(alpha)
    return _trim(im)


def logo(brand: Brand, key: str) -> BytesIO:
    """Logo trimmed to its visible pixels."""
    return _png(_logo_rgba(str(brand.asset(key))))


def solid(color: str, width: int = 16, height: int = 16) -> BytesIO:
    """A flat colour block (for rules and bands drawn as pictures on layouts)."""
    return _png(Image.new("RGB", (width, height), hex_to_rgb(color)))


def logo_white(brand: Brand, key: str = "wordmark") -> BytesIO:
    """White version of a logo for dark backgrounds: `<key>_white` from brand.yaml if the brand
    has one, else the logo recoloured to plain white."""
    if brand.has_asset(f"{key}_white"):
        return logo(brand, f"{key}_white")
    src = _logo_rgba(str(brand.asset(key)))
    white = Image.new("RGBA", src.size, (255, 255, 255, 0))
    white.putalpha(src.getchannel("A"))
    return _png(white)


def logo_aspect(brand: Brand, key: str) -> float:
    """Width / height of the trimmed logo."""
    im = _logo_rgba(str(brand.asset(key)))
    return im.width / im.height
