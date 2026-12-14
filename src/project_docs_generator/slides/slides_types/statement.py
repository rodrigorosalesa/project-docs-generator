"""One big takeaway."""

from ..primitives import SLIDE_W

NAME = "statement"
LAYOUT = "Blank"
DESCRIPTION = "High-impact single takeaway; **bold** words are highlighted in the brand's primary colour"
FIELDS = {"statement": "required", "subtext": "optional"}
EXAMPLE = {
    "type": "statement",
    "statement": "One API for every team that sends email, with **retries and tracking built in**.",
    "subtext": "No more per-team SES integrations.",
}


def build(slide, data, cv) -> None:
    x, w = 1.2, SLIDE_W - 2.4
    cv.rule(x, 2.0)
    cv.text(x, 2.25, w, 2.5, data.get("statement", ""), size=36, bold=True, color="text", emphasis="primary",
            space_after=0)
    if data.get("subtext"):
        cv.text(x, 4.95, w, 0.8, data["subtext"], size=18, color="muted")
