"""Add typed slides to a presentation built on the brand template."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pptx import Presentation

from ..brand import Brand, load_brand
from .primitives import Canvas
from .slides_types import TYPES
from .template import apply_footer, build_template


def open_template(brand: Brand) -> Presentation:
    path = brand.template_path
    if not path.exists():
        build_template(path, brand)
    return Presentation(str(path))


def add_slide(prs, data: dict[str, Any], brand: Brand, base_dir: Path | None = None, footer: str | None = None):
    kind = str(data.get("type", ""))
    if kind not in TYPES:
        raise KeyError(f"Unknown slide type {kind!r}. Available: {', '.join(TYPES)}")
    module = TYPES[kind]
    layouts = {layout.name: layout for layout in prs.slide_layouts}
    name = module.layout_for(data) if hasattr(module, "layout_for") else module.LAYOUT
    if name not in layouts:
        name = module.LAYOUT    # optional layouts (e.g. Title Alt) fall back to the standard one
    if name not in layouts:
        raise KeyError(f"Template has no layout named {name!r} (needed by '{kind}' slides)")
    slide = prs.slides.add_slide(layouts[name])
    if slide.shapes.title is not None and data.get("title"):
        slide.shapes.title.text = str(data["title"])
    module.build(slide, data, Canvas(slide, brand, base_dir))
    apply_footer(slide, brand.footer if footer is None else footer)
    if data.get("notes"):
        slide.notes_slide.notes_text_frame.text = str(data["notes"])
    return slide


def build_catalog(output: str | Path, brand: Brand | None = None, base_dir: Path | None = None) -> Path:
    """A deck with one example slide per type: the visual reference for the template."""
    brand = brand or load_brand()
    prs = open_template(brand)
    for module in TYPES.values():
        add_slide(prs, dict(module.EXAMPLE), brand, base_dir)
    if "Title Alt" in {layout.name for layout in prs.slide_layouts}:   # show the other cover style last
        add_slide(prs, dict(TYPES["title"].EXAMPLE, cover="alt"), brand, base_dir)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output)
    return output
