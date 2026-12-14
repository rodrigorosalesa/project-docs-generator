"""Draw a document as a branded .docx (python-docx)."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

from ..brand import Brand, images, load_brand
from ..markup import INLINE, parse_prose
from .blocks import Bullets, Heading, Image, Note, Prose, Steps, Table, part_blocks
from .model import Content, active_sections

CONTENT_WIDTH_IN = 6.5  # A4 with 2.2 cm margins


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def _set_style_font(style, name: str, size: float | None = None, color: str | None = None,
                    bold: bool | None = None) -> None:
    style.font.name = name
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        rfonts.attrib.pop(qn(attr), None)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), name)
    if size:
        style.font.size = Pt(size)
    if color:
        style.font.color.rgb = _rgb(color)
    if bold is not None:
        style.font.bold = bold


def _shade(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color.lstrip("#"))
    tcPr.append(shd)


def _field(paragraph, instr: str, placeholder: str = ""):
    runs = []
    for kind in ("begin", None, "separate", "text", "end"):
        run = paragraph.add_run(placeholder if kind == "text" else "")
        if kind in ("begin", "separate", "end"):
            fld = OxmlElement("w:fldChar")
            fld.set(qn("w:fldCharType"), kind)
            run._r.append(fld)
        elif kind is None:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = f" {instr} "
            run._r.append(it)
        runs.append(run)
    return runs


class Renderer:
    def __init__(self, content: Content, brand: Brand | None = None) -> None:
        self.c = content
        self.brand = brand or load_brand()
        self.doc = Document()
        self._abstract_num: str | None = None

    def color(self, key: str) -> str:
        return self.brand.color(key)

    # --- setup ---------------------------------------------------------------
    def _setup(self) -> None:
        sec = self.doc.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.2)
        sec.top_margin, sec.bottom_margin = Cm(2.4), Cm(2.2)
        sec.header_distance = sec.footer_distance = Cm(1.0)

        body, head = self.brand.font("body"), self.brand.font("heading")
        styles = self.doc.styles
        _set_style_font(styles["Normal"], body, 10, self.color("text"))
        styles["Normal"].paragraph_format.space_after = Pt(6)
        styles["Normal"].paragraph_format.line_spacing = 1.15
        for name, size, color in (("Heading 1", 16, "primary"), ("Heading 2", 12.5, "text"), ("Heading 3", 11, "muted")):
            st = styles[name]
            _set_style_font(st, head, size, self.color(color), bold=self.brand.heading_bold)
            st.font.italic = False
            pf = st.paragraph_format
            pf.space_before = Pt({"Heading 1": 20, "Heading 2": 14, "Heading 3": 10}[name])
            pf.space_after = Pt(6)
            pf.keep_with_next = True
        for name in ("List Bullet", "List Number"):
            styles[name].paragraph_format.space_after = Pt(3)

    # --- cover, toc, header/footer ---------------------------------------------
    def _cover(self) -> None:
        d, c = self.doc, self.c
        d.add_paragraph().add_run().add_picture(images.logo(self.brand, "wordmark"), height=Inches(0.5))
        d.paragraphs[-1].paragraph_format.space_after = Pt(0)

        p = d.add_paragraph()
        p.paragraph_format.space_before = Pt(170)
        r = p.add_run(c.title)
        r.font.size, r.font.bold, r.font.color.rgb = Pt(30), self.brand.heading_bold, _rgb(self.color("text"))
        r.font.name = self.brand.font("heading")
        p = d.add_paragraph()
        r = p.add_run(c.pack.name)
        r.font.size, r.font.color.rgb = Pt(17), _rgb(self.color("primary"))
        d.add_paragraph().add_run().add_picture(images.rule(self.brand),
                                                width=Inches(1.6), height=Inches(0.05))

        meta = [("Version", c.data.get("version")), ("Status", c.data.get("status")),
                ("Date", c.doc_date.isoformat()), ("Owner", c.author)]
        meta = [(k, str(v)) for k, v in meta if v]
        t = d.add_table(rows=len(meta), cols=2)
        for i, (k, v) in enumerate(meta):
            for j, text in enumerate((k, v)):
                cell = t.cell(i, j)
                cell.width = Inches(1.2 if j == 0 else 4)
                run = cell.paragraphs[0].add_run(text)
                run.font.size = Pt(10)
                run.font.color.rgb = _rgb(self.color("caption" if j == 0 else "text"))
                run.font.bold = j == 1
        p = d.add_paragraph()
        p.paragraph_format.space_before = Pt(150)
        r = p.add_run(self.brand.footer)
        r.font.size, r.font.color.rgb = Pt(8), _rgb(self.color("caption"))
        p.add_run().add_break(WD_BREAK.PAGE)

    def _toc(self) -> None:
        p = self.doc.add_paragraph()
        r = p.add_run("Contents")
        r.font.size, r.font.bold, r.font.color.rgb = Pt(16), self.brand.heading_bold, _rgb(self.color("primary"))
        r.font.name = self.brand.font("heading")
        p = self.doc.add_paragraph()
        _field(p, 'TOC \\o "1-2" \\h \\z \\u', "Open in Word and update fields (F9) to build the table of contents.")
        p.add_run().add_break(WD_BREAK.PAGE)

    def _header_footer(self) -> None:
        sec = self.doc.sections[0]
        sec.different_first_page_header_footer = True
        grey = _rgb(self.color("caption"))
        tab = Inches(CONTENT_WIDTH_IN)

        # The built-in Header/Footer styles have a centre tab at 3.25"; clear it so "\t" goes right.
        hp = sec.header.paragraphs[0]
        hp.paragraph_format.tab_stops.add_tab_stop(Inches(3.25), WD_TAB_ALIGNMENT.CLEAR)
        hp.paragraph_format.tab_stops.add_tab_stop(tab, WD_TAB_ALIGNMENT.RIGHT)
        r = hp.add_run(f"{self.c.title} · {self.c.pack.name}\t")
        r.font.size, r.font.color.rgb = Pt(8), grey
        hp.add_run().add_picture(images.logo(self.brand, "wordmark"), height=Inches(0.2))

        fp = sec.footer.paragraphs[0]
        fp.paragraph_format.tab_stops.add_tab_stop(Inches(3.25), WD_TAB_ALIGNMENT.CLEAR)
        fp.paragraph_format.tab_stops.add_tab_stop(tab, WD_TAB_ALIGNMENT.RIGHT)
        runs = [fp.add_run(f"{self.brand.footer}\tPage ")]
        runs += _field(fp, "PAGE", "1")
        runs.append(fp.add_run(" of "))
        runs += _field(fp, "NUMPAGES", "1")
        for run in runs:
            run.font.size, run.font.color.rgb = Pt(8), grey

    # --- blocks ---------------------------------------------------------------
    def _inline(self, paragraph, text: str) -> None:
        for piece in INLINE.split(text):
            if not piece:
                continue
            if piece.startswith("**") and piece.endswith("**"):
                paragraph.add_run(piece[2:-2]).bold = True
            elif piece.startswith("`") and piece.endswith("`"):
                run = paragraph.add_run(piece[1:-1])
                run.font.name = self.brand.font("code")
                run.font.size = Pt(9)
            else:
                paragraph.add_run(piece)

    def _new_list(self) -> int:
        """A numbering instance that restarts at 1 (python-docx 'List Number' never restarts)."""
        numbering = self.doc.part.numbering_part.element
        if self._abstract_num is None:
            style_num = self.doc.styles["List Number"].element.pPr.numPr.numId.val
            self._abstract_num = numbering.num_having_numId(style_num).abstractNumId.val
        num = numbering.add_num(self._abstract_num)
        num.add_lvlOverride(ilvl=0).add_startOverride(1)
        return num.numId

    def _step(self, text: str, num_id: int) -> None:
        p = self.doc.add_paragraph(style="List Number")
        numPr = p._p.get_or_add_pPr().get_or_add_numPr()
        numPr.get_or_add_ilvl().val = 0
        numPr.get_or_add_numId().val = num_id
        self._inline(p, text)

    parse_prose = staticmethod(parse_prose)

    def _prose(self, text: str) -> None:
        num_id: int | None = None
        for kind, value in self.parse_prose(text):
            if kind != "step":
                num_id = None
            if kind == "para":
                self._inline(self.doc.add_paragraph(), value)
            elif kind == "bullet":
                self._inline(self.doc.add_paragraph(style="List Bullet"), value)
            elif kind == "step":
                if num_id is None:
                    num_id = self._new_list()
                self._step(value, num_id)

    def _table(self, t: Table) -> None:
        cols = len(t.headers)
        weights = t.weights or [max(4, min(40, max([len(t.headers[i])] + [len(r[i]) for r in t.rows])))
                                for i in range(cols)]
        widths = [Inches(CONTENT_WIDTH_IN * w / sum(weights)) for w in weights]
        table = self.doc.add_table(rows=1, cols=cols)
        table.alignment = WD_TABLE_ALIGNMENT.LEFT
        tblPr = table._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{edge}")
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "4")
            el.set(qn("w:color"), self.color("line").lstrip("#"))
            borders.append(el)
        tblPr.append(borders)

        def fill(cell, text: str, width, *, bold=False, color="text", size=9, align=None):
            cell.width = width
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            if align:
                p.alignment = align
            if bold:
                p.add_run(text).bold = True
            else:
                self._inline(p, text)
            for run in p.runs:
                run.font.size = Pt(size)
                run.font.color.rgb = _rgb(self.color(color) if not color.startswith("#") else color)

        header = table.rows[0]
        trPr = header._tr.get_or_add_trPr()
        rep = OxmlElement("w:tblHeader")
        rep.set(qn("w:val"), "true")
        trPr.append(rep)
        for i, h in enumerate(t.headers):
            cell = header.cells[i]
            fill(cell, h, widths[i], bold=True, color="light")
            _shade(cell, self.color("table_header"))
        for n, row in enumerate(t.rows):
            tr = table.add_row()
            no_split = OxmlElement("w:cantSplit")  # keep each row on one page
            tr._tr.get_or_add_trPr().append(no_split)
            cells = tr.cells
            for i, text in enumerate(row):
                if t.pill_col == i and text:
                    fill(cells[i], text.replace("_", " "), widths[i], bold=True, color="light", size=8.5,
                         align=WD_ALIGN_PARAGRAPH.CENTER)
                    _shade(cells[i], self.brand.status_color(text))
                else:
                    fill(cells[i], text, widths[i])
                    if n % 2 == 1:
                        _shade(cells[i], self.color("panel"))
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def _block(self, b) -> None:
        if isinstance(b, Prose):
            self._prose(b.text)
        elif isinstance(b, Bullets):
            for item in b.items:
                self._inline(self.doc.add_paragraph(style="List Bullet"), item)
        elif isinstance(b, Steps):
            num_id = self._new_list()
            for item in b.items:
                self._step(item, num_id)
        elif isinstance(b, Table):
            self._table(b)
        elif isinstance(b, Image):
            self.doc.add_picture(str(b.path), width=Inches(CONTENT_WIDTH_IN))
            p = self.doc.add_paragraph()
            r = p.add_run(b.caption)
            r.italic, r.font.size, r.font.color.rgb = True, Pt(8.5), _rgb(self.color("caption"))
        elif isinstance(b, Note):
            r = self.doc.add_paragraph().add_run(b.text)
            r.italic, r.font.color.rgb = True, _rgb(self.color("caption"))
        elif isinstance(b, Heading):
            self.doc.add_heading(b.text, level=b.level)

    # --- build -----------------------------------------------------------------
    def build(self, output: str | Path) -> Path:
        self._setup()
        self._cover()
        self._toc()
        for n, (section, parts) in enumerate(active_sections(self.c.doctype, self.c.feats), 1):
            self.doc.add_heading(f"{n}. {section.title}", level=1)
            for part in parts:
                if not part.render:
                    continue
                blocks = part_blocks(part, self.c)
                if not blocks:
                    continue
                if part.heading:
                    self.doc.add_heading(part.heading, level=part.level)
                for b in blocks:
                    self._block(b)
        self._header_footer()
        props = self.doc.core_properties
        props.title = f"{self.c.title} - {self.c.pack.name}"
        props.author = self.c.author
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(output)
        return output


def build_docx(content: Content, output: str | Path) -> Path:
    return Renderer(content).build(output)
