"""How it works: numbered walk-through of a request or batch (more steps than chevrons can hold)."""

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN

NAME = "flow"
LAYOUT = "Content"
DESCRIPTION = ("How it works: numbered steps of how a request or batch moves through the system "
               "(up to 12; two columns above 6)")
FIELDS = {"title": "required", "steps": "required, 1-12 of {title, text}"}
EXAMPLE = {
    "type": "flow",
    "title": "How it works",
    "steps": [
        {"title": "Client applications → Load balancer", "text": "POST /emails over HTTPS"},
        {"title": "Load balancer → Notify API", "text": "Forward request"},
        {"title": "Notify API → Messages table", "text": "Store record (status queued)"},
        {"title": "Notify API → Jobs queue", "text": "Queue message id"},
        {"title": "Jobs queue → Sender worker", "text": "Long-poll batch of jobs"},
        {"title": "Sender worker → Amazon SES", "text": "SendEmail"},
        {"title": "Sender worker → Messages table", "text": "Update status (sent / failed)"},
        {"title": "Jobs queue → Dead-letter queue", "text": "After 3 failed attempts"},
        {"title": "Dead-letter queue → DLQ alarm", "text": "Messages visible > 0"},
    ],
}


def build(slide, data, cv) -> None:
    steps = list(data.get("steps") or [])[:12]
    n = max(len(steps), 1)
    cols = 1 if n <= 6 else 2
    rows = -(-n // cols)
    gap = 0.4
    col_w = (BODY_W - gap * (cols - 1)) / cols
    row_h = min(0.78, (BODY_BOTTOM - BODY_TOP - 0.15) / rows)
    d = min(0.46, row_h - 0.16)
    colors = cv.ramp(n)
    size = 16 if cols == 1 else 14
    for i, step in enumerate(steps):
        c, r = divmod(i, rows)
        x = MARGIN + c * (col_w + gap)
        y = BODY_TOP + 0.15 + r * row_h
        cv.circle(x, y + (row_h - d) / 2, d, colors[i], str(i + 1), size=13)
        if isinstance(step, dict):
            # title and description as two paragraphs, so every step reads the same way
            text = f"**{step.get('title', '')}**" + (f"\n\n{step['text']}" if step.get("text") else "")
        else:
            text = str(step)
        cv.text(x + d + 0.2, y, col_w - d - 0.25, row_h, text, size=size, anchor="m", space_after=0)
