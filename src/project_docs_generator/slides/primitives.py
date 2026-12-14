"""Drawing helpers shared by every slide type (16:9, inches)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from ..brand import Brand, hex_to_rgb, images
from ..markup import inline_pieces, parse_prose

SLIDE_W, SLIDE_H = 13.333, 7.5
MARGIN = 0.6
BODY_TOP = 1.65      # below the title and rule of the Content layout
BODY_BOTTOM = 6.8    # above the footer
BODY_W = SLIDE_W - 2 * MARGIN

ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
ANCHOR = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}
SHAPES = {"rect": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE, "oval": MSO_SHAPE.OVAL,
          "chevron": MSO_SHAPE.CHEVRON, "pentagon": MSO_SHAPE.PENTAGON}

Color = str | tuple[int, int, int]


class Canvas:
    """Draws on one slide using brand colours and fonts."""

    def __init__(self, slide, brand: Brand, base_dir: Path | None = None) -> None:
        self.slide = slide
        self.brand = brand
        self.base_dir = base_dir or Path.cwd()

    # --- colours ----------------------------------------------------------------
    def rgb(self, color: Color) -> RGBColor:
        if isinstance(color, tuple):
            return RGBColor(*color)
        return RGBColor.from_string(self.brand.color(color).lstrip("#"))

    def status_color(self, status: str) -> str:
        return self.brand.status_color(status)   # colours and aliases live in brand.yaml

    def ramp(self, n: int) -> list[tuple[int, int, int]]:
        """n colours for cards, columns and steps: the brand's `accents`, repeated if needed."""
        accents = [hex_to_rgb(c) for c in self.brand.accents]
        return [accents[i % len(accents)] for i in range(max(n, 1))]

    # --- shapes -------------------------------------------------------------------
    def box(self, x: float, y: float, w: float, h: float, fill: Color | None = None, line: Color | None = None,
            shape: str = "rect", radius: float = 0.12, line_w: float = 0.75, dash: bool = False):
        s = self.slide.shapes.add_shape(SHAPES[shape], Inches(x), Inches(y), Inches(w), Inches(h))
        if shape == "round":
            s.adjustments[0] = radius
        if fill is not None:
            s.fill.solid()
            s.fill.fore_color.rgb = self.rgb(fill)
        else:
            s.fill.background()
        if line is not None:
            s.line.color.rgb = self.rgb(line)
            s.line.width = Pt(line_w)
            if dash:
                ln = s.line._get_or_add_ln()
                prst = etree.SubElement(ln, qn("a:prstDash"))
                prst.set("val", "dash")
        else:
            s.line.fill.background()
        s.shadow.inherit = False
        return s

    def picture(self, image, x: float, y: float, w: float | None = None, h: float | None = None):
        if isinstance(image, BytesIO):
            image.seek(0)
        return self.slide.shapes.add_picture(
            image if not isinstance(image, Path) else str(image), Inches(x), Inches(y),
            Inches(w) if w else None, Inches(h) if h else None)

    def rule(self, x: float, y: float, w: float = 1.6, h: float = 0.06):
        return self.picture(images.rule(self.brand), x, y, w, h)

    # --- text -----------------------------------------------------------------------
    def write(self, target, text: Any, size: float = 14, color: Color = "text", bold: bool = False,
              align: str = "l", anchor: str = "t", emphasis: Color | None = None,
              margins: tuple[float, float] = (0.04, 0.02), space_after: float = 4, font: str | None = None):
        """Fill a shape/text frame. `text` is markup (str) or a list of bullet strings."""
        tf = target.text_frame if hasattr(target, "text_frame") else target
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.margin_left = tf.margin_right = Inches(margins[0])
        tf.margin_top = tf.margin_bottom = Inches(margins[1])
        tf.vertical_anchor = ANCHOR[anchor]
        if isinstance(text, (list, tuple)):
            items = [("bullet", str(t)) for t in text]
        else:
            items = [i for i in parse_prose("" if text is None else str(text)) if i[0] != "break"]
        if not items:
            items = [("para", "")]
        for n, (kind, value) in enumerate(items):
            p = tf.paragraphs[0] if n == 0 else tf.add_paragraph()
            p.alignment = ALIGN[align]
            p.space_after = Pt(space_after)
            if kind in ("bullet", "step"):
                self._bullet(p, size, numbered=kind == "step")
            for style, piece in inline_pieces(value):
                run = p.add_run()
                run.text = piece
                f = run.font
                f.size = Pt(size)
                f.bold = bold or style == "bold"
                f.name = self.brand.font("code") if style == "code" else (font or self.brand.font("body"))
                f.color.rgb = self.rgb(emphasis if (style == "bold" and emphasis) else color)
        return tf

    def _bullet(self, p, size: float, numbered: bool = False) -> None:
        indent = Inches(0.16 + size / 72 * 0.6)
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(int(indent)))
        pPr.set("indent", str(-int(indent)))
        clr = etree.SubElement(pPr, qn("a:buClr"))
        etree.SubElement(clr, qn("a:srgbClr")).set("val", self.brand.color("primary").lstrip("#"))
        if numbered:
            etree.SubElement(pPr, qn("a:buAutoNum")).set("type", "arabicPeriod")
        else:
            etree.SubElement(pPr, qn("a:buChar")).set("char", "•")

    def text(self, x: float, y: float, w: float, h: float, text: Any, **kw):
        box = self.slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        self.write(box, text, **kw)
        return box

    def pill(self, x: float, y: float, w: float, h: float, label: str, status: str | None = None, size: float = 10):
        s = self.box(x, y, w, h, fill=self.status_color(status or label), shape="round", radius=0.5)
        self.write(s, str(label).replace("_", " "), size=size, color="light", bold=True, align="c", anchor="m",
                   margins=(0.02, 0), space_after=0)
        return s

    def circle(self, x: float, y: float, d: float, fill: Color, label: str, size: float = 14):
        s = self.box(x, y, d, d, fill=fill, shape="oval")
        self.write(s, label, size=size, color="light", bold=True, align="c", anchor="m", margins=(0, 0), space_after=0)
        return s

    def resolve(self, path: str | None) -> Path | None:
        if not path:
            return None
        p = Path(path)
        p = p if p.is_absolute() else self.base_dir / p
        return p if p.is_file() else None


def grid(n: int, max_cols: int = 3) -> tuple[int, int]:
    """(rows, cols) for n tiles: one row up to max_cols, else two balanced rows."""
    if n <= max_cols:
        return 1, max(n, 1)
    cols = -(-n // 2)
    return 2, cols
