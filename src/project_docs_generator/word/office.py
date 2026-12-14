"""Finish a .docx with Word (Windows, via COM): build the table of contents, optionally export a PDF."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def word_available() -> bool:
    return os.name == "nt" and shutil.which("powershell") is not None


def default_preview_dir() -> Path:
    return Path(tempfile.gettempdir()) / "pword-preview"


def finish(docx: str | Path, pdf: str | Path | None = None) -> None:
    """Update fields (table of contents, page numbers) and save; export a PDF if asked.

    Raises RuntimeError if Word is not installed or the file is open elsewhere.
    """
    docx = Path(docx).resolve()
    pdf_line = ""
    if pdf:
        pdf = Path(pdf).resolve()
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf_line = f"$d.ExportAsFixedFormat('{pdf}', 17)"
    script = f"""
$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {{
  $d = $w.Documents.Open('{docx}', $false, $false, $false)
  foreach ($t in $d.TablesOfContents) {{ $t.Update() }}
  $null = $d.Fields.Update()
  $d.Save()
  {pdf_line}
  $d.Close()
}} finally {{ $w.Quit() }}
"""
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Word automation failed")
