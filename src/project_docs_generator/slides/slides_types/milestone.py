"""Multi-lane timeline with done / in progress / planned bars."""

from datetime import date, timedelta

from ..primitives import BODY_BOTTOM, BODY_TOP, MARGIN, SLIDE_W

NAME = "milestone"
LAYOUT = "Content"
DESCRIPTION = ("Timeline with swimlanes; bars are done (green), in progress (blue) or planned (grey); "
               "optional 'today' line")
FIELDS = {"title": "required", "lanes": "required, list of {name, items: [{label, start, end, status}]}",
          "today": "optional YYYY-MM-DD"}
EXAMPLE = {
    "type": "milestone",
    "title": "Timeline to go-live",
    "today": "2026-11-20",
    "lanes": [
        {"name": "Build", "items": [
            {"label": "API + worker", "start": "2026-11-01", "end": "2026-11-18", "status": "done"},
            {"label": "Retention job", "start": "2026-12-01", "end": "2026-12-12", "status": "planned"}]},
        {"name": "Platform", "items": [
            {"label": "SES domain", "start": "2026-11-12", "end": "2026-11-25", "status": "in_progress"},
            {"label": "First AWS deploy", "start": "2026-11-26", "end": "2026-12-05", "status": "planned"}]},
        {"name": "Security", "items": [
            {"label": "Client auth decision", "start": "2026-11-20", "end": "2026-12-03", "status": "in_progress"},
            {"label": "Threat-model review", "start": "2026-12-04", "end": "2026-12-18", "status": "planned"}]},
        {"name": "Go-live", "items": [
            {"label": "Production", "start": "2027-01-11", "end": "2027-01-22", "status": "planned"}]},
    ],
}

LABEL_W = 1.9


def _date(value, end: bool = False) -> date:
    s = str(value)
    if len(s) == 7:  # YYYY-MM
        y, m = (int(p) for p in s.split("-"))
        first = date(y, m, 1)
        if not end:
            return first
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        return nxt - timedelta(days=1)
    return date.fromisoformat(s[:10])


def _months(start: date, end: date) -> list[date]:
    out, d = [], date(start.year, start.month, 1)
    while d <= end:
        out.append(d)
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


def build(slide, data, cv) -> None:
    lanes = list(data.get("lanes") or [])[:7]
    items = [it for lane in lanes for it in lane.get("items") or []]
    if not items:
        return
    start = min(_date(i["start"]) for i in items)
    end = max(_date(i["end"], True) for i in items)
    months = _months(start, end)
    t0 = months[0]
    t1 = _date(f"{months[-1]:%Y-%m}", True) + timedelta(days=1)
    span = (t1 - t0).days
    x0, x1 = MARGIN + LABEL_W, SLIDE_W - MARGIN

    def X(d: date) -> float:
        return x0 + (x1 - x0) * (d - t0).days / span

    header_y, header_h = BODY_TOP + 0.05, 0.36
    top = header_y + header_h + 0.06
    legend_h = 0.4
    lane_h = min(1.0, (BODY_BOTTOM - legend_h - top) / max(len(lanes), 1))
    bottom = top + lane_h * len(lanes)

    for i in range(len(lanes)):
        if i % 2 == 0:
            cv.box(MARGIN, top + i * lane_h, x1 - MARGIN, lane_h, fill="panel")
    for m in months:
        nxt = _date(f"{m:%Y-%m}", True) + timedelta(days=1)
        mx, mw = X(m), X(nxt) - X(m)
        cv.box(mx, header_y, mw - 0.03, header_h, fill="table_header")
        cv.text(mx, header_y, mw, header_h, f"{m:%b %Y}", size=11, bold=True, color="light", align="c",
                anchor="m", space_after=0)
        cv.box(mx, top, 0.012, bottom - top, fill="line")

    # Today line first, so bars and labels sit on top of it
    if data.get("today"):
        tx = X(_date(data["today"]))
        if x0 <= tx <= x1:
            cv.box(tx - 0.012, header_y + header_h, 0.024, bottom - header_y - header_h + 0.05, fill="highlight")
            cv.text(tx - 0.5, bottom + 0.03, 1.0, 0.25, "Today", size=9, bold=True, color="highlight", align="c",
                    space_after=0)

    for i, lane in enumerate(lanes):
        y = top + i * lane_h
        cv.text(MARGIN + 0.1, y, LABEL_W - 0.2, lane_h, lane.get("name", ""), size=13, bold=True, anchor="m",
                space_after=0)
        bar_h = min(0.36, lane_h * 0.4)
        by = y + lane_h - bar_h - min(0.18, lane_h * 0.15)   # bar in the lower part, label room above
        for it in lane.get("items") or []:
            bx = X(_date(it["start"]))
            bw = max(0.12, X(_date(it["end"], True) + timedelta(days=1)) - bx)
            status = str(it.get("status", "planned"))   # colour (and aliases) from brand.yaml
            cv.box(bx, by, bw, bar_h, fill=cv.status_color(status), shape="round", radius=0.3)
            label = str(it.get("label", ""))
            if bw >= len(label) * 0.085 + 0.25:
                cv.text(bx, by, bw, bar_h, label, size=10, bold=True, color="light", align="c", anchor="m",
                        margins=(0.03, 0), space_after=0)
            else:  # too narrow: label just above the bar, left-aligned with it
                cv.text(bx, by - 0.3, max(bw, 2.6), 0.28, label, size=10, bold=True, anchor="b",
                        margins=(0.02, 0), space_after=0)

    ly = BODY_BOTTOM - 0.3
    for n, (label, key) in enumerate((("Done", "done"), ("In progress", "in_progress"), ("Planned", "planned"))):
        cv.pill(x1 - 3.9 + n * 1.32, ly, 1.22, 0.26, label, key, size=9)
