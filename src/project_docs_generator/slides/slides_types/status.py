"""Multi-column status update (done / in progress / next / blocked...)."""

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN

NAME = "status"
LAYOUT = "Content"
DESCRIPTION = "Detailed update in 2-4 columns (e.g. Done, In progress, Next, Blocked) with bullets or steps"
FIELDS = {"title": "required", "summary": "optional one line",
          "columns": "required, 2-4 of {heading, status, items, numbered}"}
EXAMPLE = {
    "type": "status",
    "title": "Sprint update",
    "summary": "Built and tested locally; first AWS deployment waits on SES domain verification.",
    "columns": [
        {"heading": "Done", "status": "done", "items": ["Recipient limit (10)", "DLQ alarm routed to on-call",
                                                         "Retention agreed: 90 days"]},
        {"heading": "In progress", "status": "in_progress", "items": ["SES domain verification",
                                                                       "Client auth decision"]},
        {"heading": "Next", "status": "planned", "numbered": True,
         "items": ["Technical design", "Threat-model review", "First AWS deploy"]},
        {"heading": "Blocked", "status": "blocked", "items": ["Production go-live until auth is in place"]},
    ],
}

GAP = 0.25


def build(slide, data, cv) -> None:
    cols = list(data.get("columns") or [])[:4]
    n = max(len(cols), 1)
    top = BODY_TOP + 0.1
    if data.get("summary"):
        lines = 1 if len(str(data["summary"])) <= 105 else 2   # ~105 characters per line at 16pt
        height = 0.38 * lines
        cv.text(MARGIN, top, BODY_W, height, data["summary"], size=16, color="muted", space_after=0)
        top += height + 0.22
    w = (BODY_W - GAP * (n - 1)) / n
    colors = cv.ramp(n)
    for i, col in enumerate(cols):
        x = MARGIN + i * (w + GAP)
        fill = cv.status_color(col["status"]) if col.get("status") else colors[i]
        head = cv.box(x, top, w, 0.5, fill=fill)
        cv.write(head, col.get("heading", ""), size=16, bold=True, color="light", anchor="m",
                 margins=(0.15, 0), space_after=0)
        cv.box(x, top + 0.5, w, BODY_BOTTOM - top - 0.5, fill="panel")
        items = [str(t) for t in col.get("items") or []]
        text = "\n".join(f"{k + 1}. {t}" for k, t in enumerate(items)) if col.get("numbered") else items
        cv.text(x + 0.15, top + 0.65, w - 0.3, BODY_BOTTOM - top - 0.8, text, size=14, space_after=8)
