"""`pdiagram icons` / `pworkflow icons`: every icon name rendered to one PNG sheet."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .drawio import Drawing, export_png
from .icons import CATEGORY_COLOR, ICONS, icon_style


def icon_sheet(folder: str | Path | None = None) -> Path:
    cols = 10
    names = list(ICONS)
    rows = -(-len(names) // cols)
    d = Drawing("icons", cols * 130 + 40, rows * 120 + 40)
    for i, n in enumerate(names):
        r, c = divmod(i, cols)
        x, y = 20 + c * 130, 20 + r * 120
        d.vertex(x + 41, y, 48, 48, "", icon_style(n, CATEGORY_COLOR[ICONS[n][2]]))
        d.vertex(x, y + 54, 130, 30, n, "text;html=1;align=center;verticalAlign=top;fontSize=11;")
    folder = Path(folder or Path(tempfile.gettempdir()) / "pdocs-icons")
    drawio = d.save(folder / "icons.drawio")
    return export_png(drawio, folder / "icons.png", scale=1)
