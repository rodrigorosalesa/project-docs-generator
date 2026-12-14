"""Workflow files: one YAML per process in <repo>/project-docs/workflows/.

    title: Email delivery
    summary: What happens when an app sends an email.
    lanes:
      - {id: app, name: Your app, icon: client}
      - {id: notify, name: Notify service, icon: cloud}
    steps:
      - {id: ask,  lane: app,    type: start, text: "App asks to send an email"}
      - {id: send, lane: notify, text: "Send it", after: ask}
      - {id: ok,   lane: notify, type: decision, text: "Delivered?", after: send}
      - {id: done, lane: app,    type: end, text: "Email arrives", after: ok, label: "Yes"}

The file says WHAT happens (who, in what order, where it branches). How it looks is fixed by
the tool and the brand: there are no positions, sizes or colours in it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..context.model import HOME, Pack, PackError, find_context_dir, load_pack

FOLDER = "workflows"
STEP_TYPES = ("step", "start", "end", "decision", "wait", "document")
LANE_KEYS = {"id", "name", "icon"}
STEP_KEYS = {"id", "lane", "text", "type", "after", "label", "next", "icon", "component", "log"}
TOP_KEYS = {"title", "summary", "source", "lanes", "steps"}


class WorkflowError(Exception):
    """The workflow cannot be read at all (missing file, invalid YAML, not a mapping)."""


def as_list(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


@dataclass
class Workflow:
    path: Path
    raw: dict[str, Any]
    pack: Pack | None = None   # the project's context, when there is one (for component: / log:)

    @property
    def name(self) -> str:
        return self.path.stem

    @property
    def title(self) -> str:
        return str(self.raw.get("title") or self.name.replace("-", " ").capitalize())

    @property
    def summary(self) -> str:
        return " ".join(str(self.raw.get("summary") or "").split())

    @property
    def lanes(self) -> list[dict[str, Any]]:
        value = self.raw.get("lanes") or []
        return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []

    @property
    def steps(self) -> list[dict[str, Any]]:
        value = self.raw.get("steps") or []
        return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []

    @property
    def png(self) -> Path:
        return self.path.with_suffix(".png")

    @property
    def drawio(self) -> Path:
        return self.path.with_suffix(".drawio")

    def component(self, cid: str) -> dict[str, Any] | None:
        if self.pack is None:
            return None
        return next((c for c in self.pack.components if str(c.get("id")) == cid), None)


@dataclass
class Edge:
    source: str
    target: str
    label: str = ""
    loop: bool = False          # a `next:` jump back to an earlier step


def edges(wf: Workflow) -> list[Edge]:
    """Every arrow: one per `after` entry (into the step), plus one per `next` (loop back)."""
    out: list[Edge] = []
    for s in wf.steps:
        sid = str(s.get("id"))
        for a in as_list(s.get("after")):
            out.append(Edge(a, sid, str(s.get("label") or "")))
        if s.get("next"):
            out.append(Edge(sid, str(s["next"]), "", loop=True))
    return out


def find_pack(start: Path) -> Pack | None:
    for folder in [start, *start.parents]:
        try:
            return load_pack(find_context_dir(folder))
        except PackError:
            continue
    return None


def workflows_dir(project: str | Path) -> Path:
    """<repo>/project-docs/workflows. Works with or without a project context."""
    p = Path(project).resolve()
    if p.name == FOLDER:
        return p
    if p.name == HOME:
        return p / FOLDER
    pack = find_pack(p)
    if pack is not None:
        return pack.home / FOLDER
    return p / HOME / FOLDER


def load_workflow(path: str | Path) -> Workflow:
    path = Path(path).resolve()
    if not path.is_file():
        raise WorkflowError(f"Workflow file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise WorkflowError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise WorkflowError(f"{path.name} must be a mapping with title, lanes and steps")
    return Workflow(path, raw, find_pack(path.parent))


def find_workflows(target: str | Path) -> list[Path]:
    """A workflow file, or every workflow of a project (its folder, project-docs/ or workflows/)."""
    p = Path(target).resolve()
    if p.is_file():
        return [p]
    folder = workflows_dir(p)
    return sorted(folder.glob("*.yaml")) if folder.is_dir() else []


def find_named(project_home: Path, name: str) -> Path:
    """project-docs/workflows/<name>.yaml (name with or without .yaml)."""
    stem = name[:-5] if name.endswith(".yaml") else name
    return project_home / FOLDER / f"{stem}.yaml"


@dataclass
class Summary:
    name: str
    title: str
    built: bool
    path: Path = field(repr=False)


def summaries(project: str | Path) -> list[Summary]:
    out = []
    for p in find_workflows(project):
        try:
            wf = load_workflow(p)
            out.append(Summary(wf.name, wf.title, wf.png.is_file(), p))
        except WorkflowError:
            out.append(Summary(p.stem, "(unreadable)", False, p))
    return out
