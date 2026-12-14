"""Closing slide: the message on the dark band, wordmark below."""

from ..primitives import SLIDE_W

NAME = "closing"
LAYOUT = "Closing"
DESCRIPTION = "Closing slide: message (default 'Thank you') and an optional line such as a contact"
FIELDS = {"title": "optional", "subtitle": "optional"}
EXAMPLE = {"type": "closing", "title": "Thank you", "subtitle": "Questions: Notify dev team"}


def build(slide, data, cv) -> None:
    if slide.shapes.title is not None and not data.get("title"):
        slide.shapes.title.text = "Thank you"
    if data.get("subtitle"):
        cv.text(1.0, 3.2, SLIDE_W - 2.0, 0.6, data["subtitle"], size=18, color="on_dark_muted", align="c")
