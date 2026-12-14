"""Generate the brand's PowerPoint template from brand.yaml and its logos.

`pslides build` looks layouts up by these names, so a company template can replace the
generated one as long as it keeps the six required layout names:

    Title       cover: white top with title and subtitle; stripes or blocks in a dark band below
    Section     dark divider with a light title, stripes along the bottom
    Content     title + rule + small symbol; body area is free for slide builders
    Text        title + bulleted body placeholder (for hand-made slides)
    Blank       footer branding only
    Closing     mirror of the cover: dark top with the message, wordmark on white below

The generated template also has `Title Alt`, the other cover style (optional in other templates).
"""

from __future__ import annotations

import copy
from io import BytesIO
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.oxml.shapes.picture import CT_Picture
from pptx.slide import SlideLayout
from pptx.util import Emu, Inches, Pt

from ..brand import Brand, load_brand
from ..brand import images

LAYOUT_NAMES = ("Title", "Section", "Content", "Text", "Blank", "Closing")   # required
ALL_LAYOUTS = LAYOUT_NAMES + ("Title Alt",)                                     # generated

# Source layouts in python-pptx's default template, by index
_DEFAULT = {"title": 0, "text": 1, "section": 2, "two": 3, "comparison": 4, "title_only": 5, "blank": 6}

A = "http://schemas.openxmlformats.org/drawingml/2006/main"


# --- XML helpers -------------------------------------------------------------


def _sub(parent, tag: str, **attrs):
    el = etree.SubElement(parent, qn(tag))
    for k, v in attrs.items():
        el.set(k, str(v))
    return el


def _solid(parent, hex_color: str):
    fill = _sub(parent, "a:solidFill")
    _sub(fill, "a:srgbClr", val=hex_color.lstrip("#"))
    return fill


def style_placeholder(
    ph,
    *,
    size: float,
    color: str,
    bold: bool = False,
    font: str | None = None,
    align: str | None = None,  # l | ctr | r
    anchor: str | None = None,  # t | ctr | b
    bullets: bool | None = None,
) -> None:
    """Set the level-1 text style of a layout placeholder via its lstStyle."""
    sp = ph._element
    txBody = sp.find(qn("p:txBody"))
    if txBody is None:
        txBody = _sub(sp, "p:txBody")
        _sub(txBody, "a:bodyPr")
        _sub(_sub(txBody, "a:p"), "a:endParaRPr")
    bodyPr = txBody.find(qn("a:bodyPr"))
    # Zero side insets so text lines up with logos and rules at the page margin
    bodyPr.set("lIns", "0")
    bodyPr.set("rIns", "0")
    if anchor:
        bodyPr.set("anchor", anchor)
    old = txBody.find(qn("a:lstStyle"))
    if old is not None:
        txBody.remove(old)
    lst = etree.Element(qn("a:lstStyle"))
    bodyPr.addnext(lst)
    lvl1 = _sub(lst, "a:lvl1pPr")
    if align:
        lvl1.set("algn", align)
    if bullets is False:
        lvl1.set("marL", "0")
        lvl1.set("indent", "0")
        _sub(lvl1, "a:buNone")
    rpr = _sub(lvl1, "a:defRPr", sz=int(size * 100), b=1 if bold else 0)
    _solid(rpr, color)
    if font:
        _sub(rpr, "a:latin", typeface=font)


def place(shape, left: float, top: float, width: float, height: float) -> None:
    shape.left, shape.top, shape.width, shape.height = Inches(left), Inches(top), Inches(width), Inches(height)


def _ph_name(ph) -> str:
    return ph.placeholder_format.type.name  # TITLE, CENTER_TITLE, SUBTITLE, BODY, OBJECT, FOOTER, ...


def placeholder(layout: SlideLayout, ph_type: str):
    """First placeholder on the layout of the given PP_PLACEHOLDER name, or None."""
    return next((ph for ph in layout.placeholders if _ph_name(ph) == ph_type), None)


def drop_placeholders(layout: SlideLayout, *types: str) -> None:
    for ph in list(layout.placeholders):
        if _ph_name(ph) in types:
            ph._element.getparent().remove(ph._element)


def apply_footer(slide, text: str, slide_number: bool = True) -> None:
    """Copy the layout's footer / slide-number placeholders onto a slide and fill them.

    python-pptx does not clone these when adding a slide. The slide number is a
    live field, so it stays right when slides are reordered in PowerPoint.
    """
    spTree = slide.shapes._spTree
    next_id = max([int(x) for x in spTree.xpath(".//p:cNvPr/@id")] + [1]) + 1
    for ph in slide.slide_layout.placeholders:
        kind = _ph_name(ph)
        if kind not in ("FOOTER", "SLIDE_NUMBER") or (kind == "SLIDE_NUMBER" and not slide_number):
            continue
        sp = copy.deepcopy(ph._element)
        sp.find(".//" + qn("p:cNvPr")).set("id", str(next_id))
        next_id += 1
        txBody = sp.find(qn("p:txBody"))
        for p in txBody.findall(qn("a:p")):
            txBody.remove(p)
        p = _sub(txBody, "a:p")
        if kind == "FOOTER":
            _sub(_sub(p, "a:r"), "a:t").text = text
        else:
            fld = _sub(p, "a:fld", id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}", type="slidenum")
            _sub(fld, "a:t").text = "‹#›"
        spTree.append(sp)


def add_picture(layout_or_master, image: BytesIO, left: float, top: float, width: float, height: float,
                name: str, behind: bool = True) -> None:
    """Add a decorative picture to a layout or master (python-pptx only supports this on slides)."""
    image.seek(0)
    _, rId = layout_or_master.part.get_or_add_image_part(image)
    spTree = layout_or_master.shapes._spTree
    shape_id = max([int(x) for x in spTree.xpath("//p:cNvPr/@id")] + [1]) + 1
    pic = CT_Picture.new_pic(shape_id, name, name, rId,
                             Inches(left), Inches(top), Inches(width), Inches(height))
    if behind:
        # Behind the placeholders but in front of earlier decorations, so drawing order is kept
        first_ph = next((el for el in spTree.iterchildren() if el.find(".//" + qn("p:ph")) is not None), None)
        if first_ph is not None:
            first_ph.addprevious(pic)
        else:
            spTree.append(pic)
    else:
        spTree.append(pic)


# --- Theme -------------------------------------------------------------------


def _apply_theme(prs, brand: Brand) -> None:
    master = prs.slide_masters[0]
    theme_part = master.part.part_related_by(RT.THEME)
    root = etree.fromstring(theme_part.blob)
    ns = {"a": A}
    root.set("name", brand.name)
    scheme = root.find(".//a:clrScheme", ns)
    scheme.set("name", brand.name)
    accents = (brand.accents + brand.stripes + [brand.color("primary")] * 6)[:6]
    colours = {"dk1": brand.color("text"), "lt1": brand.color("light"), "dk2": brand.color("dark"),
               "lt2": brand.color("panel"), "hlink": brand.color("primary"), "folHlink": brand.color("muted")}
    colours.update({f"accent{i + 1}": c for i, c in enumerate(accents)})
    for slot, hex_color in colours.items():
        el = scheme.find(f"a:{slot}", ns)
        for child in list(el):
            el.remove(child)
        etree.SubElement(el, f"{{{A}}}srgbClr", val=hex_color.lstrip("#"))
    fonts = root.find(".//a:fontScheme", ns)
    fonts.set("name", brand.name)
    for which, role in (("majorFont", "heading"), ("minorFont", "body")):
        fonts.find(f"a:{which}/a:latin", ns).set("typeface", brand.font(role))
    theme_part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _style_master(prs, brand: Brand) -> None:
    master = prs.slide_masters[0]
    styles = master._element.find(qn("p:txStyles"))
    for tag in ("p:titleStyle", "p:bodyStyle", "p:otherStyle"):
        style = styles.find(qn(tag))
        for lvl in style:
            rpr = lvl.find(qn("a:defRPr"))
            if rpr is None:
                continue
            for fill in rpr.findall(qn("a:solidFill")):
                rpr.remove(fill)
            fill = etree.Element(qn("a:solidFill"))
            _sub(fill, "a:srgbClr", val=brand.color("text").lstrip("#"))
            # solidFill must precede latin/ea/cs
            first_font = next((c for c in rpr if c.tag in {qn("a:latin"), qn("a:ea"), qn("a:cs")}), None)
            if first_font is not None:
                first_font.addprevious(fill)
            else:
                rpr.append(fill)
            if tag == "p:titleStyle":
                rpr.set("b", "1" if brand.heading_bold else "0")


# --- Layouts -----------------------------------------------------------------


class _Geometry:
    def __init__(self, brand: Brand) -> None:
        self.w = float(brand.slides.get("width_in", 13.333))
        self.h = float(brand.slides.get("height_in", 7.5))
        self.margin = 0.6


def _block(layout, color: str, left: float, top: float, width: float, height: float, name: str) -> None:
    """A flat colour block (layouts only hold pictures and placeholders, so blocks are tiny PNGs)."""
    add_picture(layout, images.solid(color), left, top, width, height, name)


def _stripes(layout, brand: Brand, g: _Geometry, top: float, heights: list[float], reverse: bool = False) -> float:
    """Full-width stripes in the brand's stripe colours (light to dark, or dark to light). Returns the bottom."""
    colors = brand.stripes[::-1] if reverse else brand.stripes
    for i, (c, h) in enumerate(zip(colors, heights)):
        _block(layout, c, 0, top, g.w, h, f"Brand stripe {i + 1}")
        top += h
    return top


def _wordmark(layout, brand: Brand, left: float, top: float, height: float, white: bool, name: str,
              centre_in: float | None = None) -> None:
    key = "wordmark_white" if white and brand.has_asset("wordmark_white") else "wordmark"
    image = images.logo_white(brand) if white else images.logo(brand, "wordmark")
    width = height * images.logo_aspect(brand, key)
    if centre_in is not None:
        left = (centre_in - width) / 2
    add_picture(layout, image, left, top, width, height, name, behind=False)


def _footer(layout: SlideLayout, brand: Brand, g: _Geometry, dark: bool = False) -> None:
    text_color = brand.color("on_dark_muted" if dark else "caption")
    ftr = placeholder(layout, "FOOTER")
    if ftr is not None:
        place(ftr, g.margin, g.h - 0.5, 8.0, 0.3)
        style_placeholder(ftr, size=9, color=text_color, align="l", anchor="ctr")
    num = placeholder(layout, "SLIDE_NUMBER")
    if num is not None:
        place(num, g.w - g.margin - 1.0, g.h - 0.5, 1.0, 0.3)
        style_placeholder(num, size=9, color=text_color, align="r", anchor="ctr")
    drop_placeholders(layout, "DATE")


def _heading(ph, brand: Brand, size: float, color: str, **kw) -> None:
    style_placeholder(ph, size=size, color=brand.color(color), bold=brand.heading_bold, font=brand.font("heading"),
                      **kw)


def _content_chrome(layout: SlideLayout, brand: Brand, g: _Geometry) -> None:
    """Title, rule, small symbol and the thin stripe footer shared by Content/Text/Blank."""
    title = placeholder(layout, "TITLE")
    if title is not None:
        place(title, g.margin, 0.35, g.w - 2 * g.margin - 0.9, 0.85)
        _heading(title, brand, 28, "text", align="l", anchor="b")
        add_picture(layout, images.rule(brand), g.margin, 1.28, 1.2, 0.05,
                    "Brand rule")
    add_picture(layout, images.logo(brand, "symbol"), g.w - g.margin - 0.5, 0.45, 0.5, 0.5, "Brand symbol")
    _stripes(layout, brand, g, g.h - 0.12, [0.04, 0.04, 0.04])
    _footer(layout, brand, g)


def _cover_text(layout: SlideLayout, brand: Brand, g: _Geometry, sub_type: str) -> None:
    """Title, rule and subtitle on the white top of both covers."""
    title = placeholder(layout, "CENTER_TITLE") or placeholder(layout, "TITLE")
    place(title, 0.9, 1.2, 10.5, 1.9)
    _heading(title, brand, 44, "text", align="l", anchor="b")
    add_picture(layout, images.rule(brand), 0.9, 3.28, 1.2, 0.06, "Brand rule")
    sub = placeholder(layout, sub_type)
    place(sub, 0.9, 3.5, 10.5, 1.0)
    style_placeholder(sub, size=20, color=brand.color("muted"), align="l", anchor="t", bullets=False)


def _build_cover_stripes(layout: SlideLayout, brand: Brand, g: _Geometry, sub_type: str = "SUBTITLE") -> None:
    """White top; thin stripes light -> dark flowing into a dark band with the white wordmark."""
    _cover_text(layout, brand, g, sub_type)
    band_top = _stripes(layout, brand, g, 4.95, [0.14, 0.18, 0.26])
    _block(layout, brand.color("dark"), 0, band_top, g.w, g.h - band_top, "Brand band")
    _wordmark(layout, brand, 0.9, band_top + (g.h - band_top - 0.6) / 2, 0.6, True, "Wordmark white")
    drop_placeholders(layout, "DATE", "FOOTER", "SLIDE_NUMBER")


def _build_cover_blocks(layout: SlideLayout, brand: Brand, g: _Geometry, sub_type: str = "SUBTITLE") -> None:
    """White top; a dark band that ends in one block per stripe colour (dark -> light)."""
    _cover_text(layout, brand, g, sub_type)
    band_top, block_w = 5.25, 1.1
    _block(layout, brand.color("dark"), 0, band_top, g.w, g.h - band_top, "Brand band")
    colors = brand.stripes[::-1]
    for i, c in enumerate(colors):
        _block(layout, c, g.w - block_w * (len(colors) - i), band_top, block_w, g.h - band_top, f"Brand block {i + 1}")
    _wordmark(layout, brand, 0.9, band_top + (g.h - band_top - 0.6) / 2, 0.6, True, "Wordmark white")
    drop_placeholders(layout, "DATE", "FOOTER", "SLIDE_NUMBER")


def _build_title(layout: SlideLayout, brand: Brand, g: _Geometry) -> None:
    cover = brand.slides.get("cover", "stripes")
    (_build_cover_blocks if cover == "blocks" else _build_cover_stripes)(layout, brand, g)


def _build_title_alt(layout: SlideLayout, brand: Brand, g: _Geometry) -> None:
    """The other cover style, so both can be compared (`layout: Title Alt` on a title slide)."""
    bodies = [ph for ph in layout.placeholders if _ph_name(ph) in ("BODY", "OBJECT")]
    for ph in bodies[1:]:
        ph._element.getparent().remove(ph._element)
    cover = brand.slides.get("cover", "stripes")
    (_build_cover_stripes if cover == "blocks" else _build_cover_blocks)(layout, brand, g, sub_type="BODY")


def _build_section(layout: SlideLayout, brand: Brand, g: _Geometry) -> None:
    _block(layout, brand.color("dark"), 0, 0, g.w, g.h, "Brand background")
    _stripes(layout, brand, g, g.h - 0.3, [0.1, 0.1, 0.1])
    title = placeholder(layout, "TITLE")
    place(title, 0.9, 2.4, g.w - 1.8, 1.6)
    _heading(title, brand, 40, "light", align="l", anchor="b")
    on_dark = brand.stripes[len(brand.stripes) // 2] if brand.stripes else brand.color("primary")
    _block(layout, on_dark, 0.9, 4.15, 1.2, 0.06, "Brand rule")
    body = placeholder(layout, "BODY")
    if body is not None:
        place(body, 0.9, 4.35, g.w - 1.8, 1.0)
        style_placeholder(body, size=20, color=brand.color("on_dark_muted"), align="l", anchor="t", bullets=False)
    _wordmark(layout, brand, 0.9, g.h - 1.05, 0.4, True, "Wordmark white")
    drop_placeholders(layout, "DATE", "FOOTER", "SLIDE_NUMBER")


def _build_text(layout: SlideLayout, brand: Brand, g: _Geometry) -> None:
    _content_chrome(layout, brand, g)
    body = placeholder(layout, "OBJECT") or placeholder(layout, "BODY")
    if body is not None:
        place(body, g.margin, 1.6, g.w - 2 * g.margin, g.h - 2.4)
        style_placeholder(body, size=18, color=brand.color("text"))


def _build_closing(layout: SlideLayout, brand: Brand, g: _Geometry) -> None:
    """Mirror of the cover: dark top with the message, stripes dark -> light, white bottom with the wordmark."""
    drop_placeholders(layout, "OBJECT", "BODY", "DATE", "FOOTER", "SLIDE_NUMBER")
    band_bottom = 4.55
    _block(layout, brand.color("dark"), 0, 0, g.w, band_bottom, "Brand band")
    _stripes(layout, brand, g, band_bottom, [0.26, 0.18, 0.14], reverse=True)
    title = placeholder(layout, "TITLE")
    place(title, 1.0, 1.4, g.w - 2.0, 1.6)
    _heading(title, brand, 44, "light", align="ctr", anchor="b")
    _wordmark(layout, brand, 0, 5.85, 0.7, False, "Wordmark", centre_in=g.w)


def _rename(layout: SlideLayout, name: str) -> None:
    layout._element.cSld.set("name", name)


def build_template(output: str | Path | None = None, brand: Brand | None = None) -> Path:
    """Write the branded template and return its path."""
    brand = brand or load_brand()
    output = Path(output or brand.template_path)
    g = _Geometry(brand)

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(g.w), Inches(g.h)
    _apply_theme(prs, brand)
    _style_master(prs, brand)

    # Re-position master placeholders for 16:9 so inheritance is sane
    master = prs.slide_masters[0]
    for ph in master.placeholders:
        ph.left = Emu(int(ph.left * g.w / 10))
        ph.width = Emu(int(ph.width * g.w / 10))

    layouts = list(master.slide_layouts)
    keep = {
        "Title": (layouts[_DEFAULT["title"]], _build_title),
        "Section": (layouts[_DEFAULT["section"]], _build_section),
        "Content": (layouts[_DEFAULT["title_only"]], _content_chrome),
        "Text": (layouts[_DEFAULT["text"]], _build_text),
        "Blank": (layouts[_DEFAULT["blank"]], _content_chrome),
        "Closing": (layouts[_DEFAULT["two"]], _build_closing),
        "Title Alt": (layouts[_DEFAULT["comparison"]], _build_title_alt),
    }
    kept = {id(layout) for layout, _ in keep.values()}
    for layout in layouts:
        if id(layout) not in kept:
            master.slide_layouts.remove(layout)
    for name, (layout, builder) in keep.items():
        _rename(layout, name)
        builder(layout, brand, g)

    # Order layouts as listed in ALL_LAYOUTS
    id_lst = master._element.find(qn("p:sldLayoutIdLst"))
    by_rid = {el.get(qn("r:id")): el for el in id_lst}
    order = [master.part.relate_to(keep[n][0].part, RT.SLIDE_LAYOUT) for n in ALL_LAYOUTS]
    for rid in order:
        el = by_rid[rid]
        id_lst.remove(el)
        id_lst.append(el)

    prs.core_properties.title = f"{brand.name} template"
    prs.core_properties.author = brand.owner
    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output)
    return output


def build_sample(template: str | Path, output: str | Path, brand: Brand | None = None) -> Path:
    """A deck with one slide per layout, to eyeball the template."""
    brand = brand or load_brand()
    prs = Presentation(str(template))
    layouts = {layout.name: layout for layout in prs.slide_layouts}
    content = {
        "Title": ("Notify Service", "Architecture and sprint check-in\nNovember 2026"),
        "Title Alt": ("Notify Service", "Architecture and sprint check-in\nNovember 2026"),
        "Section": ("01  Architecture", "How email requests flow from the API to SES"),
        "Content": ("Content layout", None),
        "Text": ("Text layout", "First point\nSecond point\nThird point"),
        "Blank": ("Blank layout", None),
        "Closing": ("Thank you", None),
    }
    for name in [n for n in ALL_LAYOUTS if n in layouts]:
        slide = prs.slides.add_slide(layouts[name])
        title, body = content[name]
        if slide.shapes.title is not None:
            slide.shapes.title.text = title
        for ph in slide.placeholders:
            if ph.placeholder_format.idx != 0 and body:
                ph.text = body
        apply_footer(slide, brand.footer)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output)
    return output


__all__ = ["ALL_LAYOUTS", "LAYOUT_NAMES", "add_picture", "apply_footer", "build_sample", "build_template", "style_placeholder"]
