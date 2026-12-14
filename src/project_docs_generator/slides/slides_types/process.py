"""Sequential steps as chevrons."""

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN

NAME = "process"
LAYOUT = "Content"
DESCRIPTION = "3-6 sequential steps or workflow stages as chevrons, with a description under each"
FIELDS = {"title": "required", "steps": "required, 3-6 of {title, text}"}
EXAMPLE = {
    "type": "process",
    "title": "How an email is sent",
    "steps": [
        {"title": "Request", "text": "Client calls `POST /emails` through the load balancer."},
        {"title": "Store", "text": "API validates it and saves the record with status **queued**."},
        {"title": "Queue", "text": "Only the message id goes on SQS; the API returns 202."},
        {"title": "Send", "text": "Worker sends through SES and marks the record **sent**."},
        {"title": "Retry", "text": "Failures retry 3 times, then park in the DLQ and alert on-call."},
    ],
}

OVERLAP = 0.18


def build(slide, data, cv) -> None:
    steps = list(data.get("steps") or [])[:6]
    n = max(len(steps), 1)
    w = (BODY_W + OVERLAP * (n - 1)) / n
    h = 1.0
    y = BODY_TOP + 0.35
    colors = cv.ramp(n)
    for i, step in enumerate(steps):
        x = MARGIN + i * (w - OVERLAP)
        shape = cv.box(x, y, w, h, fill=colors[i], shape="pentagon" if i == 0 else "chevron")
        shape.adjustments[0] = 0.3
        label = f"{i + 1}  {step.get('title', '')}"
        cv.write(shape, label, size=16 if n <= 4 else 14, bold=True, color="light", align="c", anchor="m",
                 margins=(0.35 if i else 0.15, 0), space_after=0)
        cv.text(x + (0.25 if i else 0.05), y + h + 0.3, w - OVERLAP - 0.3, BODY_BOTTOM - y - h - 0.4,
                step.get("text", ""), size=14 if n <= 4 else 13)
