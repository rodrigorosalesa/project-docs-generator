"""`pcontext export`: a branded Excel view of log.yaml to share with others.

Three tabs: To do, Questions, Decisions. Read-only snapshot: the context stays
the source of truth; regenerate to update.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

from ..brand import Brand, load_brand
from .model import LOG_TYPES, Pack

# tab title, log type, columns: (header, log field or callable, width)
TABS = [
    ("To do", "todo", [("ID", "id", 8), ("Task", "text", 60), ("Status", "status", 12),
                       ("Raised", "date", 12), ("Note", "note", 50)]),
    ("Questions", "question", [("ID", "id", 8), ("Question", "text", 60), ("Status", "status", 12),
                               ("Raised", "date", 12), ("Answer", "answer", 50)]),
    ("Decisions", "decision", [("ID", "id", 8), ("Decision", "text", 60), ("Status", "status", 12),
                               ("Date", "date", 12), ("Why", "why", 50)]),
]
STATUS_COL = 3

# Pill colours come from brand.yaml; closed items always use the grey "dropped" pill.
ACTIVE = {t: statuses | ({"accepted"} if t == "decision" else set()) for t, (_, _, statuses) in LOG_TYPES.items()}


def _value(item: dict, field: str) -> str:
    if field == "why" and item.get("superseded_by"):
        return f"Replaced by {item['superseded_by']}. {item.get('why') or ''}".strip()
    value = item.get(field)
    return "" if value is None else str(value)


def _ordered(items: list[dict], type_: str) -> list[dict]:
    """Active first ('doing' before 'todo'), closed last; newest first within each group."""
    newest_first = sorted(items, key=lambda i: str(i.get("date") or ""), reverse=True)
    return sorted(newest_first, key=lambda i: (i.get("status") not in ACTIVE[type_], i.get("status") != "doing"))


def _sheet(ws: Worksheet, pack: Pack, brand: Brand, today: date, type_: str, columns, show_state: bool) -> None:
    hexc = lambda key: brand.color(key).lstrip("#")  # noqa: E731
    font = brand.font("body")
    ws.sheet_view.showGridLines = False

    ws["A1"] = pack.name
    ws["A1"].font = Font(name=font, size=16, bold=True, color=hexc("primary"))
    row = 2
    if show_state and pack.project.get("state"):
        state = " ".join(str(pack.project["state"]).split())
        ws.cell(row=row, column=1, value=state).font = Font(name=font, size=10, color=hexc("text"))
        ws.cell(row=row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=len(columns))
        ws.row_dimensions[row].height = 15 * (len(state) // 150 + 1)
        row += 1
    note = ws.cell(row=row, column=1,
                   value=f"Generated {today} from the project context. Read-only: changes made here are not kept.")
    note.font = Font(name=font, size=9, italic=True, color=hexc("caption"))

    header = row + 2
    for col, (name, _, width) in enumerate(columns, 1):
        cell = ws.cell(row=header, column=col, value=name)
        cell.font = Font(name=font, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=hexc("table_header"))
        ws.column_dimensions[cell.column_letter].width = width

    line = Side(style="thin", color=hexc("line"))
    items = _ordered(pack.log(type_), type_)
    for r, item in enumerate(items, header + 1):
        closed = item.get("status") not in ACTIVE[type_]
        for col, (_, field, _) in enumerate(columns, 1):
            cell = ws.cell(row=r, column=col, value=_value(item, field))
            cell.font = Font(name=font, size=10, color=hexc("caption" if closed else "text"))
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = Border(bottom=line)
        pill = "dropped" if closed else str(item.get("status"))
        status = ws.cell(row=r, column=STATUS_COL)
        status.font = Font(name=font, size=10, bold=True, color="FFFFFF")
        status.fill = PatternFill("solid", fgColor=brand.status_color(pill).lstrip("#"))
        status.alignment = Alignment(horizontal="center", vertical="top")
    if not items:
        ws.cell(row=header + 1, column=2, value="None yet").font = Font(name=font, size=10, italic=True,
                                                                         color=hexc("caption"))

    last = header + max(len(items), 1)
    ws.auto_filter.ref = f"A{header}:{ws.cell(row=last, column=len(columns)).coordinate}"
    ws.freeze_panes = ws.cell(row=header + 1, column=1)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def to_xlsx(pack: Pack, output: str | Path, brand: Brand | None = None, today: date | None = None) -> Path:
    brand = brand or load_brand()
    today = today or date.today()
    wb = Workbook()
    wb.remove(wb.active)
    for n, (title, type_, columns) in enumerate(TABS):
        _sheet(wb.create_sheet(title), pack, brand, today, type_, columns, show_state=n == 0)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
    return output
