"""Write .drawio files and export them to PNG with draw.io desktop."""

from __future__ import annotations

import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


class Drawing:
    """One draw.io page made of vertices and edges (absolute coordinates)."""

    def __init__(self, name: str, width: int, height: int) -> None:
        self.name, self.width, self.height = name, width, height
        self.cells: list[ET.Element] = []
        self._next = 2

    def _id(self) -> str:
        self._next += 1
        return f"c{self._next}"

    def vertex(self, x: float, y: float, w: float, h: float, value: str = "", style: str = "") -> str:
        cid = self._id()
        cell = ET.Element("mxCell", id=cid, value=value, style=style, vertex="1", parent="1")
        ET.SubElement(cell, "mxGeometry", x=f"{x:.0f}", y=f"{y:.0f}", width=f"{w:.0f}", height=f"{h:.0f}",
                      attrib={"as": "geometry"})
        self.cells.append(cell)
        return cid

    def edge(self, source: str, target: str, value: str = "", style: str = "",
             points: list[tuple[float, float]] | None = None, label_at: float = 0) -> str:
        """label_at: where the label sits along the edge, -1 (start) .. 1 (end)."""
        cid = self._id()
        cell = ET.Element("mxCell", id=cid, value=value, style=style, edge="1", parent="1",
                          source=source, target=target)
        geo = ET.SubElement(cell, "mxGeometry", relative="1", attrib={"as": "geometry"})
        if label_at:
            geo.set("x", f"{label_at:.2f}")
        if points:
            arr = ET.SubElement(geo, "Array", attrib={"as": "points"})
            for px, py in points:
                ET.SubElement(arr, "mxPoint", x=f"{px:.0f}", y=f"{py:.0f}")
        self.cells.append(cell)
        return cid

    def to_xml(self) -> str:
        mxfile = ET.Element("mxfile", host="project-docs-generator")
        diagram = ET.SubElement(mxfile, "diagram", name=self.name, id="page-1")
        model = ET.SubElement(diagram, "mxGraphModel", dx="0", dy="0", grid="1", gridSize="10", guides="1",
                              tooltips="1", connect="1", arrows="1", fold="1", page="1", pageScale="1",
                              pageWidth=str(self.width), pageHeight=str(self.height), math="0", shadow="0",
                              background="#FFFFFF")
        root = ET.SubElement(model, "root")
        ET.SubElement(root, "mxCell", id="0")
        ET.SubElement(root, "mxCell", id="1", parent="0")
        root.extend(self.cells)
        ET.indent(mxfile)
        return ET.tostring(mxfile, encoding="unicode")

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_xml(), encoding="utf-8")
        return path


def find_drawio() -> str | None:
    """draw.io desktop executable, from DRAWIO_PATH, PATH or the usual install folders."""
    candidates = [os.environ.get("DRAWIO_PATH"), shutil.which("draw.io"), shutil.which("drawio")]
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA", "") + r"\Programs"):
            if base:
                candidates.append(str(Path(base) / "draw.io" / "draw.io.exe"))
    else:
        candidates.append("/Applications/draw.io.app/Contents/MacOS/draw.io")
    return next((c for c in candidates if c and Path(c).is_file()), None)


def export_png(drawio_file: str | Path, png_file: str | Path, scale: float = 2, border: int = 20) -> Path:
    exe = find_drawio()
    if not exe:
        raise RuntimeError("draw.io desktop not found; install it or set DRAWIO_PATH to draw.io.exe")
    png_file = Path(png_file).resolve()
    png_file.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [exe, "--export", "--format", "png", "--scale", str(scale), "--border", str(border),
         "--output", str(png_file), str(Path(drawio_file).resolve())],
        capture_output=True, text=True, timeout=180,
    )
    if result.returncode != 0 or not png_file.exists():
        raise RuntimeError(f"draw.io export failed: {result.stderr.strip() or result.stdout.strip()}")
    return png_file
