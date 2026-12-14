"""Headline numbers."""

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN

NAME = "stats"
LAYOUT = "Content"
DESCRIPTION = "2-4 headline metrics or KPIs, each with a label and supporting bullets"
FIELDS = {"title": "required", "stats": "required, 2-4 of {value, label, items}", "note": "optional"}
EXAMPLE = {
    "type": "stats",
    "title": "Where we are",
    "stats": [
        {"value": "12", "label": "Automated tests passing", "items": ["API, worker and SES request shape"]},
        {"value": "2 / 6", "label": "Go-live criteria met", "items": ["Alarm routing", "Retention agreed"]},
        {"value": "2", "label": "Open questions", "items": ["Client authentication", "Failed-email view"]},
    ],
    "note": "Source: project context, 20 Nov 2026",
}


def build(slide, data, cv) -> None:
    stats = list(data.get("stats") or [])[:4]
    n = max(len(stats), 1)
    col_w = BODY_W / n
    colors = cv.ramp(n)
    top = BODY_TOP + 0.35
    bottom = BODY_BOTTOM - (0.45 if data.get("note") else 0.1)
    for i, s in enumerate(stats):
        x = MARGIN + i * col_w
        if i:
            cv.box(x - 0.01, top, 0.02, bottom - top, fill="line")
        pad = 0.3 if i else 0
        cv.text(x + pad, top, col_w - pad - 0.3, 1.25, str(s.get("value", "")), size=54, bold=True,
                color=colors[i], space_after=0)
        cv.text(x + pad, top + 1.3, col_w - pad - 0.3, 0.7, s.get("label", ""), size=17, bold=True, space_after=0)
        if s.get("items"):
            cv.text(x + pad, top + 2.05, col_w - pad - 0.3, bottom - top - 2.05, s["items"], size=13, color="muted")
    if data.get("note"):
        cv.text(MARGIN, BODY_BOTTOM - 0.35, BODY_W, 0.3, data["note"], size=10, color="caption")
