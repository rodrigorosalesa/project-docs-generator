"""Screenshot, code snippet or diagram, with or without talking points."""

from PIL import Image

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN, SLIDE_W

NAME = "showcase"
LAYOUT = "Content"
DESCRIPTION = ("Screenshot, code snippet or architecture diagram. With `points` they sit beside it (or under "
               "a wide image); without points the image fills the slide. Put talking points in `notes` to "
               "keep the image big")
FIELDS = {"title": "required", "image": "optional path (relative to the deck file)", "caption": "optional",
          "points": "optional list (use **bold** for the lead words)"}
EXAMPLE = {
    "type": "showcase",
    "title": "Architecture",
    "image": "../diagrams/architecture.png",
    "caption": "Figure: request flow from client to SES",
    "points": [
        "**API never calls SES**: latency stays flat when SES throttles",
        "**Only the message id** travels on the queue",
        "**3 retries**, then the dead-letter queue alerts on-call",
        "**One image** for API and worker",
    ],
}

IMG_W, IMG_H = 7.3, 4.75


def _size(path) -> tuple[int, int]:
    with Image.open(path) as im:
        return im.size


def _fit(cv, path, x: float, y: float, w: float, h: float) -> float:
    """Place the image as large as fits in the box, centred; returns its bottom."""
    iw, ih = _size(path)
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    top = y + (h - ph) / 2
    cv.picture(path, x + (w - pw) / 2, top, pw, ph)
    return top + ph


def _full(data, cv, path) -> None:
    """No points: the image takes the whole content area."""
    caption_h = 0.3 if data.get("caption") else 0
    bottom = _fit(cv, path, MARGIN, BODY_TOP, BODY_W, BODY_BOTTOM - BODY_TOP - caption_h)
    if data.get("caption"):
        cv.text(MARGIN, bottom + 0.04, BODY_W, 0.26, data["caption"], size=10, color="caption", align="c",
                space_after=0)


def _wide(data, cv, path, points: list) -> None:
    """Wide image with points: image full width, points in two columns underneath."""
    text_h = 1.15
    box_h = BODY_BOTTOM - BODY_TOP - 0.1 - text_h - (0.3 if data.get("caption") else 0)
    y = _fit(cv, path, MARGIN, BODY_TOP + 0.05, BODY_W, box_h) + 0.05
    if data.get("caption"):
        cv.text(MARGIN, y, BODY_W, 0.28, data["caption"], size=10, color="caption", space_after=0)
        y += 0.3
    half = (len(points) + 1) // 2
    for i, chunk in enumerate((points[:half], points[half:])):
        if chunk:
            cv.text(MARGIN + i * BODY_W / 2, y, BODY_W / 2 - 0.2, BODY_BOTTOM - y, chunk, size=13,
                    emphasis="primary", space_after=4)


def build(slide, data, cv) -> None:
    x, y = MARGIN, BODY_TOP + 0.1
    path = cv.resolve(data.get("image"))
    points = list(data.get("points") or [])
    if path and not points:
        _full(data, cv, path)
        return
    if path:
        iw, ih = _size(path)
        if iw / ih > 2.0:
            _wide(data, cv, path, points)
            return
        _fit(cv, path, x, y, IMG_W, IMG_H)
    else:
        ph = cv.box(x, y, IMG_W, IMG_H, fill="panel", line="caption", shape="round", radius=0.03, dash=True)
        cv.write(ph, "Screenshot, code snippet or diagram\n\n(set `image:` on this slide)", size=14, color="caption",
                 align="c", anchor="m")
    if data.get("caption"):
        cv.text(x, y + IMG_H + 0.08, IMG_W, 0.3, data["caption"], size=10, color="caption", space_after=0)
    px = x + IMG_W + 0.45
    cv.text(px, y, SLIDE_W - MARGIN - px, BODY_BOTTOM - y, points, size=16, emphasis="primary", space_after=12)
