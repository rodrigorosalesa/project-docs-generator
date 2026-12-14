"""Divider between parts of a deck."""

NAME = "section"
LAYOUT = "Section"
DESCRIPTION = "Section divider on the dark background: optional number, title, subtitle"
FIELDS = {"title": "required", "number": "optional", "subtitle": "optional"}
EXAMPLE = {
    "type": "section",
    "number": "01",
    "title": "Architecture",
    "subtitle": "How an email request flows from the API to SES",
}


def build(slide, data, cv) -> None:
    if data.get("number") and slide.shapes.title is not None:
        slide.shapes.title.text = f"{data['number']}  {data.get('title', '')}"
    for ph in slide.placeholders:
        if ph.placeholder_format.type.name == "BODY":
            ph.text = str(data.get("subtitle") or "")
