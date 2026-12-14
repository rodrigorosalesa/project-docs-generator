"""Light text markup shared by documents and slides.

    blank line      new paragraph
    - item          bullet (may wrap onto the following lines)
    1. item         numbered step
    **bold**        bold (slides may also colour it)
    `code`          monospace
"""

from __future__ import annotations

import re

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def parse_prose(text: str) -> list[tuple[str, str]]:
    """Split text into (kind, text) items: para | bullet | step | break."""
    items: list[tuple[str, str]] = []
    for line in str(text).strip().splitlines():
        s = line.strip()
        bullet = re.match(r"^[-*•]\s+(.*)", s)
        step = re.match(r"^\d+[.)]\s+(.*)", s)
        if not s:
            items.append(("break", ""))
        elif bullet:
            items.append(("bullet", bullet[1]))
        elif step:
            items.append(("step", step[1]))
        elif items and items[-1][0] != "break":
            kind, prev = items[-1]
            items[-1] = (kind, f"{prev} {s}")
        else:
            items.append(("para", s))
    return items


def inline_pieces(text: str) -> list[tuple[str, str]]:
    """Split a line into (style, text) pieces: text | bold | code."""
    out = []
    for piece in INLINE.split(str(text)):
        if not piece:
            continue
        if piece.startswith("**") and piece.endswith("**") and len(piece) > 4:
            out.append(("bold", piece[2:-2]))
        elif piece.startswith("`") and piece.endswith("`") and len(piece) > 2:
            out.append(("code", piece[1:-1]))
        else:
            out.append(("text", piece))
    return out
