"""A workflow drawn by pworkflow, full width, with its summary as the caption."""

from __future__ import annotations

from pathlib import Path

from ..primitives import BODY_BOTTOM, BODY_TOP, BODY_W, MARGIN
from .showcase import _full

NAME = "workflow"
LAYOUT = "Content"
DESCRIPTION = ("A process workflow from project-docs/workflows/ (drawn with `pworkflow build`). Title and "
               "caption default to the workflow's title and summary")
FIELDS = {"workflow": "required (name of the file in project-docs/workflows/, e.g. email-delivery)",
          "title": "optional (default: the workflow's title)",
          "caption": "optional (default: the workflow's summary; \"\" for none)"}
EXAMPLE = {
    "type": "workflow",
    "workflow": "email-delivery",
    "title": "What happens when your app sends an email",
    "caption": "Support is alerted only after three failed tries; failed emails are resent once fixed.",
}


def workflows_folder(deck_dir: Path, home: Path | None = None) -> Path:
    """project-docs/workflows: from the project's context if known, else next to the slides folder."""
    if home is not None:
        return home / "workflows"
    return deck_dir.parent / "workflows" if deck_dir.name == "slides" else deck_dir / "workflows"


def fill(data: dict, folder: Path) -> tuple[dict, list[str], list[str]]:
    """Default title / caption from the workflow file; (data, errors, warnings)."""
    from ...workflows.model import WorkflowError, load_workflow

    name = str(data.get("workflow") or "").removesuffix(".yaml")
    if not name:
        return data, [], []
    path = folder / f"{name}.yaml"
    if not path.is_file():
        return data, [f"workflow '{name}' not found in {folder}"], []
    try:
        wf = load_workflow(path)
    except WorkflowError as exc:
        return data, [str(exc)], []
    data = dict(data)
    data.setdefault("title", wf.title)
    data.setdefault("caption", wf.summary)
    warnings = []
    if wf.png.is_file():
        data["_image"] = str(wf.png)
    else:
        warnings.append(f"workflow '{name}' is not drawn yet (run `pworkflow build {name}`); a placeholder is shown")
    return data, [], warnings


def build(slide, data, cv) -> None:
    image = data.get("_image")
    if image and Path(image).is_file():
        _full(data, cv, Path(image))
        return
    ph = cv.box(MARGIN, BODY_TOP + 0.1, BODY_W, BODY_BOTTOM - BODY_TOP - 0.2, fill="panel", line="caption",
                shape="round", radius=0.03, dash=True)
    cv.write(ph, f"Workflow '{data.get('workflow', '')}'\n\n(draw it with `pworkflow build`)", size=14,
             color="caption", align="c", anchor="m")
