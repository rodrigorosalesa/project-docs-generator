"""Export slide PNGs through PowerPoint (Windows, via COM) for a quick visual check."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


def default_preview_dir(tool: str = "pslides") -> Path:
    return Path(tempfile.gettempdir()) / f"{tool}-preview"


def export_pngs(pptx: str | Path, out_dir: str | Path | None = None, width: int = 1600) -> list[Path]:
    """Render every slide to PNG with PowerPoint. Returns the PNG paths (empty if PowerPoint is unavailable)."""
    if os.name != "nt":
        return []
    pptx = Path(pptx).resolve()
    out_dir = Path(out_dir or default_preview_dir()).resolve() / pptx.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    height = round(width * 9 / 16)
    script = f"""
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject PowerPoint.Application
try {{
  $deck = $app.Presentations.Open('{pptx}', $true, $false, $false)
  $i = 1
  foreach ($s in $deck.Slides) {{ $s.Export(('{out_dir}\\slide-{{0:D2}}.png' -f $i), 'PNG', {width}, {height}); $i++ }}
  $deck.Close()
}} finally {{ if ($app.Presentations.Count -eq 0) {{ $app.Quit() }} }}
"""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"PowerPoint export failed: {result.stderr.strip()}")
    return sorted(out_dir.glob("slide-*.png"))
