"""Numbered running order."""

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN

NAME = "agenda"
LAYOUT = "Content"
DESCRIPTION = "Numbered running order, up to 9 items (two columns above 5)"
FIELDS = {"title": "optional (default Agenda)", "items": "required, 1-9"}
EXAMPLE = {
    "type": "agenda",
    "title": "Agenda",
    "items": ["Where we are", "Architecture", "Component status", "Timeline to go-live",
              "Risks and open questions", "Next steps"],
}


def build(slide, data, cv) -> None:
    if slide.shapes.title is not None and not data.get("title"):
        slide.shapes.title.text = "Agenda"
    items = list(data.get("items") or [])[:9]
    cols = 1 if len(items) <= 5 else 2
    rows = -(-len(items) // cols) if items else 1
    row_h = min(0.95, (BODY_BOTTOM - BODY_TOP - 0.2) / rows)
    col_w = BODY_W / cols
    d = min(0.6, row_h - 0.2)
    colors = cv.ramp(len(items))
    for i, item in enumerate(items):
        c, r = divmod(i, rows)
        x = MARGIN + c * col_w
        y = BODY_TOP + 0.2 + r * row_h
        cv.circle(x, y + (row_h - d) / 2, d, colors[i], str(i + 1), size=16)
        cv.text(x + d + 0.25, y, col_w - d - 0.5, row_h, item, size=20, anchor="m", space_after=0)
