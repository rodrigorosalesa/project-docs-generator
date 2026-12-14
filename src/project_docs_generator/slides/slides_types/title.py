"""Cover slide on the Title layout (or the other cover style with `cover: alt`)."""

NAME = "title"
LAYOUT = "Title"
DESCRIPTION = "Cover slide: title, subtitle and date; `cover: alt` uses the template's other cover style"
FIELDS = {"title": "required", "subtitle": "optional", "date": "optional", "cover": "optional: alt"}
EXAMPLE = {
    "type": "title",
    "title": "Notify Service",
    "subtitle": "Architecture and sprint check-in",
    "date": "November 2026",
}


def layout_for(data) -> str:
    return "Title Alt" if str(data.get("cover", "")).lower() == "alt" else LAYOUT


def build(slide, data, cv) -> None:
    lines = [str(v) for v in (data.get("subtitle"), data.get("date")) if v]
    for ph in slide.placeholders:
        if ph.placeholder_format.type.name in ("SUBTITLE", "BODY"):
            ph.text = "\n".join(lines)
            break
