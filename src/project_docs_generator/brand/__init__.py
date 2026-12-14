"""The brand: one folder with brand.yaml, logos and the PowerPoint template.

`load_brand()` reads the `brand/` folder at the top of this repo: whatever is in it IS the brand.
To switch brand, replace the files in `brand/`. `brand-template/` is a spare copy of the default
(RR) brand: copy it back into `brand/` to return to it, or start a new brand from it.

Code asks for colours by ROLE (text, primary, panel, ...), never by palette name, so any brand
works by remapping `roles:` in brand.yaml.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

# src/project_docs_generator/brand/__init__.py -> repo root
REPO_DIR = Path(__file__).resolve().parents[3]
BRAND_DIR = REPO_DIR / "brand"                 # the active brand
TEMPLATE_DIR = REPO_DIR / "brand-template"     # spare copy of the default brand / starting point

ROLES = ("text", "muted", "caption", "line", "panel", "primary", "table_header", "dark", "on_dark_muted",
         "highlight", "light")
STATUS_KEYS = ("done", "in_progress", "planned", "open", "blocked")
LOGOS = ("wordmark", "symbol")


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    v = value.lstrip("#")
    if len(v) != 6:
        raise ValueError(f"Expected a #RRGGBB colour, got {value!r}")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


@dataclass(frozen=True)
class Brand:
    data: dict[str, Any]
    root: Path   # the brand folder

    @property
    def name(self) -> str:
        return self.data["name"]

    @property
    def owner(self) -> str:
        return self.data.get("owner", self.name)

    @property
    def footer(self) -> str:
        return self.data.get("footer", "")

    def color(self, key: str) -> str:
        """Hex value for a role, a palette name, or a literal #RRGGBB."""
        seen = []
        while not key.startswith("#"):
            if key in seen:
                raise KeyError(f"Colour loop in brand.yaml: {' -> '.join(seen + [key])}")
            seen.append(key)
            roles, colors = self.data.get("roles", {}), self.data.get("colors", {})
            if key in roles:
                key = roles[key]
            elif key in colors:
                key = colors[key]
            else:
                raise KeyError(f"Unknown brand colour {key!r} (not in roles: or colors: of brand.yaml)")
        return key.upper()

    def rgb(self, key: str) -> tuple[int, int, int]:
        return hex_to_rgb(self.color(key))

    def status_key(self, status: str) -> str:
        """Normalise any status word ("Not met", "built", "in-progress") to a key of `status:`."""
        key = str(status or "").strip().lower().replace(" ", "_").replace("-", "_")
        return str(self.data.get("status_aliases", {}).get(key, key))

    def status_color(self, status: str) -> str:
        """Colour for a status value; unknown values get the caption colour."""
        return self.color(self.data.get("status", {}).get(self.status_key(status), "caption"))

    @property
    def accents(self) -> list[str]:
        return [self.color(k) for k in self.data.get("accents", ["primary"])]

    @property
    def rule_stops(self) -> list[tuple[float, str]]:
        """The `rule:` colours as (position, colour) stops; a single colour gives a flat rule."""
        keys = self.data.get("rule", ["primary"])
        keys = [keys] if isinstance(keys, str) else list(keys)
        if len(keys) == 1:
            keys = keys * 2
        return [(i / (len(keys) - 1), self.color(k)) for i, k in enumerate(keys)]

    @property
    def stripes(self) -> list[str]:
        return [self.color(k) for k in self.slides.get("stripes", ["primary"])]

    def font(self, role: str) -> str:
        return self.data["fonts"][role]

    @property
    def heading_bold(self) -> bool:
        return bool(self.data.get("fonts", {}).get("heading_bold", True))

    def has_asset(self, key: str) -> bool:
        name = self.data.get("logos", {}).get(key)
        return bool(name) and (self.root / name).is_file()

    def asset(self, key: str) -> Path:
        """Path of a logo named in brand.yaml (`logos:`), or of any file in the brand folder."""
        name = self.data.get("logos", {}).get(key, key)
        path = self.root / name
        if not path.is_file():
            raise FileNotFoundError(f"Brand file {key!r} not found at {path}")
        return path

    @property
    def slides(self) -> dict[str, Any]:
        return self.data.get("slides", {})

    @property
    def template_path(self) -> Path:
        return self.root / self.slides.get("template", "template.pptx")


def brand_dir(path: str | os.PathLike[str] | None = None) -> Path:
    """The brand folder to read: the argument (any brand folder, e.g. to check one), else brand/."""
    p = Path(path or BRAND_DIR)
    return p.parent if p.suffix in (".yaml", ".yml") else p


@lru_cache(maxsize=4)
def _load(folder: Path) -> Brand:
    file = folder / "brand.yaml"
    if not file.is_file():
        raise FileNotFoundError(f"No brand.yaml in {folder} (copy brand-template/ into brand/ to restore it)")
    with open(file, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return Brand(data=data, root=folder)


def load_brand(path: str | os.PathLike[str] | None = None) -> Brand:
    return _load(brand_dir(path).resolve())


load_brand.cache_clear = _load.cache_clear  # type: ignore[attr-defined]
