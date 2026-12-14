"""Workstreams, components or rules as cards with status pills."""

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN, grid

NAME = "cards"
LAYOUT = "Content"
DESCRIPTION = "2-6 cards (workstreams, components, rules), each with an optional status pill, headline and bullets"
FIELDS = {"title": "required", "cards": "required, 2-6 of {title, status, headline, items}"}
EXAMPLE = {
    "type": "cards",
    "title": "Component status",
    "cards": [
        {"title": "Notify API", "status": "done", "headline": "Validates, stores and queues requests",
         "items": ["FastAPI on Fargate, 2 tasks", "Max 10 recipients per email"]},
        {"title": "Sender worker", "status": "done", "headline": "Sends through SES with retries",
         "items": ["Skips duplicates", "DLQ after 3 failures"]},
        {"title": "SES domain", "status": "blocked", "headline": "Waiting on domain verification",
         "items": ["DNS records are in", "Platform verifies on 21 Nov"]},
        {"title": "Client auth", "status": "at_risk", "headline": "IAM or API key not decided",
         "items": ["Needed before production"]},
        {"title": "Retention job", "status": "planned", "headline": "Delete records after 90 days",
         "items": ["Decision D-006"]},
        {"title": "DLQ alarm", "status": "in_progress", "headline": "Routes to on-call via SNS",
         "items": ["Alarm in CDK stack"]},
    ],
}

GAP = 0.25


def build(slide, data, cv) -> None:
    cards = list(data.get("cards") or [])[:6]
    rows, cols = grid(len(cards))
    w = (BODY_W - GAP * (cols - 1)) / cols
    h = (BODY_BOTTOM - BODY_TOP - 0.1 - GAP * (rows - 1)) / rows
    accents = cv.ramp(len(cards))
    small = rows == 2
    for i, card in enumerate(cards):
        r, c = divmod(i, cols)
        x, y = MARGIN + c * (w + GAP), BODY_TOP + 0.1 + r * (h + GAP)
        cv.box(x, y, w, h, fill="panel", shape="round", radius=0.06)
        status = card.get("status")
        cv.box(x, y, w, 0.07, fill=cv.status_color(status) if status else accents[i])
        pill_w = 1.25 if status else 0
        cv.text(x + 0.2, y + 0.22, w - 0.45 - pill_w, 0.45, card.get("title", ""), size=15 if small else 17,
                bold=True, anchor="m", space_after=0)
        if status:
            cv.pill(x + w - pill_w - 0.2, y + 0.3, pill_w, 0.3, status)
        top = y + 0.75
        if card.get("headline"):
            cv.text(x + 0.2, top, w - 0.4, 0.55, card["headline"], size=12 if small else 14, color="muted",
                    bold=True, space_after=0)
            top += 0.55 if small else 0.65
        if card.get("items"):
            cv.text(x + 0.2, top, w - 0.4, y + h - top - 0.15, card["items"], size=11 if small else 13)
