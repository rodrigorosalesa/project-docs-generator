from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml
from PIL import Image
from pptx import Presentation

from project_docs_generator.brand import BRAND_DIR, TEMPLATE_DIR, hex_to_rgb, load_brand
from project_docs_generator.brand import images
from project_docs_generator.brand.cli import check_brand
from project_docs_generator.slides.template import ALL_LAYOUTS, LAYOUT_NAMES, build_sample, build_template


def test_brand_tokens():
    brand = load_brand()
    assert brand.root == BRAND_DIR.resolve()
    assert brand.name == "RR"
    # roles resolve through the palette
    assert brand.color("primary") == brand.color("pine") == "#1B5E45"
    assert brand.color("text") == "#111111"
    assert brand.rgb("panel") == hex_to_rgb("#F2F2F2")
    assert brand.status_color("blocked") == brand.color("red")
    assert brand.status_color("unknown-status") == brand.color("caption")
    # aliases and spelling variants all resolve through brand.yaml
    assert brand.status_color("built") == brand.status_color("Done") == brand.color("green")
    assert brand.status_color("Not met") == brand.status_color("not-met") == brand.color("amber")
    assert brand.status_color("doing") == brand.status_color("In progress") == brand.color("blue")
    assert brand.stripes == ["#DDEEE4", "#6FAE8C", "#1B5E45"]
    for key in ("wordmark", "wordmark_white", "symbol"):
        assert brand.asset(key).exists()
    with pytest.raises(KeyError):
        brand.color("no_such_colour")


def test_default_brand_is_clean():
    assert [p for p in check_brand() if p.startswith("error")] == []


def test_brand_images():
    brand = load_brand()
    rule = Image.open(images.rule(brand, 300, 10))
    assert rule.getpixel((0, 0)) == rule.getpixel((299, 0)) == hex_to_rgb(brand.color("primary"))
    white = Image.open(images.logo_white(brand))
    assert white.mode == "RGBA"
    assert 2.5 < images.logo_aspect(brand, "wordmark") < 6
    assert 0.9 < images.logo_aspect(brand, "symbol") < 1.1


def test_brand_template_is_a_copy_of_rra():
    assert TEMPLATE_DIR.is_dir()
    assert (TEMPLATE_DIR / "brand.yaml").read_bytes() == (BRAND_DIR / "brand.yaml").read_bytes()
    assert {p.name for p in TEMPLATE_DIR.iterdir()} >= {"brand.yaml", "wordmark.png", "wordmark-white.png",
                                                        "symbol.png", "template.pptx"}
    assert [p for p in check_brand(TEMPLATE_DIR) if p.startswith("error")] == []


def test_brand_folder_can_be_swapped(tmp_path: Path, monkeypatch):
    import project_docs_generator.brand as brand_module

    other = tmp_path / "brand"                     # stands in for a replaced brand/ folder
    shutil.copytree(TEMPLATE_DIR, other, ignore=shutil.ignore_patterns("*.pptx"))
    data = yaml.safe_load((other / "brand.yaml").read_text(encoding="utf-8"))
    data["name"] = "ACME"
    data["roles"]["primary"] = "#FF0000"
    (other / "brand.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setattr(brand_module, "BRAND_DIR", other)
    brand = load_brand()
    assert brand.name == "ACME" and brand.color("primary") == "#FF0000"
    assert brand.template_path == other.resolve() / "template.pptx"
    problems = check_brand()
    assert any("no template.pptx" in p for p in problems) and not any(p.startswith("error") for p in problems)


def test_broken_brand_is_reported(tmp_path: Path):
    (tmp_path / "brand.yaml").write_text(yaml.safe_dump({"name": "X", "colors": {"a": "red"},
                                                         "roles": {"text": "missing"}}), encoding="utf-8")
    problems = check_brand(tmp_path)
    assert any("role 'primary'" in p for p in problems)
    assert any("colour 'a' is not #RRGGBB" in p for p in problems)
    assert any("logo 'symbol' missing" in p for p in problems)


def test_both_covers_in_template(tmp_path: Path):
    prs = Presentation(str(build_template(tmp_path / "t.pptx")))
    layouts = {layout.name: layout for layout in prs.slide_layouts}
    assert list(layouts) == list(ALL_LAYOUTS)
    stripes = [s.name for s in layouts["Title"].shapes if s.name.startswith("Brand stripe")]
    blocks = [s.name for s in layouts["Title Alt"].shapes if s.name.startswith("Brand block")]
    assert len(stripes) == 3 and len(blocks) == 3
    for layout in layouts.values():   # every decoration stays on the slide
        for s in layout.shapes:
            assert s.left >= 0 and s.top >= 0
            assert s.left + s.width <= prs.slide_width + 10 and s.top + s.height <= prs.slide_height + 10


def test_catalog_has_one_slide_per_type(tmp_path: Path, monkeypatch):
    from project_docs_generator.slides import deck
    from project_docs_generator.slides.slides_types import TYPES

    brand = load_brand()
    monkeypatch.setattr(type(brand), "template_path", property(lambda self: tmp_path / "t.pptx"))
    out = deck.build_catalog(tmp_path / "catalog.pptx", brand)
    prs = Presentation(str(out))
    assert len(TYPES) == 14 and len(prs.slides) == 15      # + the other cover style
    layouts = [s.slide_layout.name for s in prs.slides]
    assert layouts == [m.LAYOUT for m in TYPES.values()] + ["Title Alt"]
    text = "\n".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
    assert "Timeline to go-live" in text and "Today" in text and "Component status" in text


def test_unknown_slide_type(tmp_path: Path):
    from pptx import Presentation as P

    from project_docs_generator.slides.deck import add_slide

    prs = P(str(build_template(tmp_path / "t.pptx")))
    with pytest.raises(KeyError):
        add_slide(prs, {"type": "nope"}, load_brand())


def test_milestone_dates():
    from datetime import date

    from project_docs_generator.slides.slides_types.milestone import _date

    assert _date("2026-11") == date(2026, 11, 1)
    assert _date("2026-12", end=True) == date(2026, 12, 31)
    assert _date("2026-02-14") == date(2026, 2, 14)


def test_template_layouts_and_sample(tmp_path: Path):
    template = build_template(tmp_path / "t.pptx")
    prs = Presentation(str(template))
    assert [layout.name for layout in prs.slide_layouts][:len(LAYOUT_NAMES)] == list(LAYOUT_NAMES)
    assert round(prs.slide_width.inches, 2) == 13.33
    assert len(prs.slides) == 0

    sample = Presentation(str(build_sample(template, tmp_path / "s.pptx")))
    assert len(sample.slides) == len(ALL_LAYOUTS)
    footers = [sh.text_frame.text for sh in sample.slides[2].shapes if sh.has_text_frame]
    assert load_brand().footer in footers
