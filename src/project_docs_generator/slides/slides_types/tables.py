"""Brand-styled table, optionally with a status column drawn as pills."""

from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches

from ..primitives import BODY_TOP, BODY_W, MARGIN

NAME = "table"
LAYOUT = "Content"
DESCRIPTION = "Structured table (up to ~10 rows); `status_column` colours that column as status pills"
FIELDS = {"title": "required", "headers": "required", "rows": "required (lists)",
          "status_column": "optional header name", "widths": "optional relative widths"}
EXAMPLE = {
    "type": "table",
    "title": "Go-live criteria",
    "headers": ["Criterion", "Owner", "Status"],
    "status_column": "Status",
    "widths": [6, 2.5, 1.5],
    "rows": [
        ["Sending domain verified, SES out of sandbox", "Platform team", "Waiting"],
        ["Client authentication decided and implemented", "Security architecture", "Open"],
        ["Records deleted after 90 days", "Notify dev team", "Planned"],
        ["Threat-model review approved", "Security team", "Planned"],
        ["Failed emails alert on-call", "Notify dev team", "Done"],
        ["Retention agreed with data governance", "Data governance", "Done"],
    ],
}


def _fill(cell, color) -> None:
    cell.fill.solid()
    cell.fill.fore_color.rgb = color


def build(slide, data, cv) -> None:
    headers = [str(h) for h in data.get("headers") or []]
    rows = [[str(c) for c in r] for r in data.get("rows") or []]
    if not headers:
        return
    status_idx = headers.index(data["status_column"]) if data.get("status_column") in headers else None
    weights = data.get("widths") or [1] * len(headers)
    size = 13 if len(rows) <= 7 else 11
    row_h = 0.45 if len(rows) <= 7 else 0.36
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(MARGIN), Inches(BODY_TOP + 0.15),
                                   Inches(BODY_W), Inches(row_h * (len(rows) + 1)))
    table = shape.table
    for i, wgt in enumerate(weights[: len(headers)]):
        table.columns[i].width = Inches(BODY_W * wgt / sum(weights[: len(headers)]))
    for r in range(len(rows) + 1):
        table.rows[r].height = Inches(row_h)
        for c in range(len(headers)):
            cell = table.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            text = headers[c] if r == 0 else (rows[r - 1][c] if c < len(rows[r - 1]) else "")
            if r == 0:
                _fill(cell, cv.rgb("table_header"))
                cv.write(cell.text_frame, text, size=size, bold=True, color="light", anchor="m", space_after=0)
            elif c == status_idx and text:
                _fill(cell, cv.rgb(cv.status_color(text)))
                cv.write(cell.text_frame, text, size=size - 1, bold=True, color="light", align="c", anchor="m",
                         space_after=0)
            else:
                _fill(cell, cv.rgb("panel" if r % 2 == 0 else "light"))
                cv.write(cell.text_frame, text, size=size, anchor="m", space_after=0)
