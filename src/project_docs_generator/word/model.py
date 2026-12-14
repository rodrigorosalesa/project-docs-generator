"""Doc types (built-in YAML definitions) and content files (one per document, in the project).

A content file lives in <repo>/project-docs/word/, e.g. technical_design.yaml:

    type: technical_design
    version: "0.1"
    status: Draft
    diagram: diagrams/architecture.png   # optional, relative to project-docs/
    workflows: [incident]                # optional (product plan, support runbook): pworkflow drawings
    problem: >
      ...
    design:
      - title: API
        body: ...

Everything that can come from the project's context/ is filled automatically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from ..context.model import Pack, PackError, find_context_dir, load_pack, safe_date

FIELD_TYPES = ("text", "list", "table", "sections")
DEFAULT_DIAGRAM = "diagrams/architecture.png"   # relative to project-docs/; written by pdiagram
META_KEYS = ("type", "title", "version", "status", "author", "date", "diagram", "since", "project", "workflows")


@dataclass(frozen=True)
class Part:
    heading: str | None = None
    level: int = 2
    auto: str | None = None
    field: str | None = None
    type: str = "text"
    required: bool = False
    hint: str = ""
    columns: tuple[str, ...] = ()
    when: str | None = None
    render: bool = True


@dataclass(frozen=True)
class Section:
    title: str
    parts: tuple[Part, ...]
    when: str | None = None


@dataclass(frozen=True)
class DocType:
    name: str
    title: str
    description: str
    sections: tuple[Section, ...]
    meta_required: tuple[str, ...] = ()

    def field_parts(self) -> list[Part]:
        return [p for s in self.sections for p in s.parts if p.field]


def _part(raw: dict[str, Any]) -> Part:
    return Part(
        heading=raw.get("heading"),
        level=int(raw.get("level", 2)),
        auto=raw.get("auto"),
        field=raw.get("field"),
        type=raw.get("type", "text"),
        required=bool(raw.get("required", False)),
        hint=" ".join(str(raw.get("hint", "")).split()),
        columns=tuple(raw.get("columns") or ()),
        when=raw.get("when"),
        render=bool(raw.get("render", True)),
    )


def _types_dir():
    return resources.files("project_docs_generator.word") / "doc_types"


def list_types() -> list[str]:
    return sorted(p.name[:-5] for p in _types_dir().iterdir() if p.name.endswith(".yaml"))


@lru_cache(maxsize=16)
def load_type(name: str) -> DocType:
    path = _types_dir() / f"{name}.yaml"
    if not path.is_file():
        raise KeyError(f"Unknown doc type {name!r}. Available: {', '.join(list_types())}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    sections = tuple(
        Section(title=s["title"], when=s.get("when"), parts=tuple(_part(p) for p in s.get("parts", [])))
        for s in raw["sections"]
    )
    return DocType(raw["name"], raw["title"], raw.get("description", ""), sections,
                   tuple(raw.get("meta_required") or ()))


# --- Which optional parts apply ---------------------------------------------

def features(pack: Pack) -> set[str]:
    """Conditions that switch on optional parts: 'model', 'pipeline'."""
    kinds = {str(c.get("kind")) for c in pack.components}
    out = set()
    if "model" in kinds:
        out.add("model")
    if kinds & {"pipeline", "job"}:
        out.add("pipeline")
    return out


def active_sections(doctype: DocType, feats: set[str]) -> list[tuple[Section, list[Part]]]:
    out = []
    for s in doctype.sections:
        if s.when and s.when not in feats:
            continue
        parts = [p for p in s.parts if not p.when or p.when in feats]
        if parts:
            out.append((s, parts))
    return out


# --- Content files -----------------------------------------------------------

class ContentError(Exception):
    pass


@dataclass
class Content:
    path: Path
    data: dict[str, Any]
    doctype: DocType
    pack: Pack
    feats: set[str] = field(default_factory=set)

    @property
    def home(self) -> Path:
        """<repo>/project-docs; `diagram:` paths are relative to it."""
        return self.pack.home

    @property
    def diagram(self) -> str | None:
        """`diagram:` if set, else diagrams/architecture.png when pdiagram has drawn it."""
        if self.data.get("diagram"):
            return str(self.data["diagram"])
        return DEFAULT_DIAGRAM if (self.home / DEFAULT_DIAGRAM).is_file() else None

    @property
    def workflows(self) -> list[str]:
        """`workflows:` names (files in project-docs/workflows/), in the order listed."""
        value = self.data.get("workflows") or []
        names = value if isinstance(value, list) else [value]
        return [str(n).removesuffix(".yaml") for n in names]

    def workflow_file(self, name: str) -> Path:
        return self.home / "workflows" / f"{name}.yaml"

    @property
    def title(self) -> str:
        return str(self.data.get("title") or self.doctype.title)

    @property
    def doc_date(self) -> date:
        return safe_date(self.data.get("date")) or date.today()

    @property
    def author(self) -> str:
        return str(self.data.get("author") or self.pack.project.get("owner") or "")

    @property
    def since(self) -> date | None:
        return safe_date(self.data.get("since"))

    def value(self, name: str) -> Any:
        return self.data.get(name)

    def default_output(self) -> Path:
        stem = "-".join(self.pack.name.split()) + "-" + "-".join(self.title.split())
        if self.data.get("version"):
            stem += f"-v{self.data['version']}"
        return self.path.parent / f"{stem}.docx"


def _find_project(start: Path) -> Path:
    for folder in [start, *start.parents]:
        try:
            return find_context_dir(folder)
        except PackError:
            continue
    raise ContentError(f"No project-docs/context/project.yaml found above {start}")


def load_content(path: str | Path) -> Content:
    path = Path(path).resolve()
    if not path.is_file():
        raise ContentError(f"Content file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ContentError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ContentError(f"{path.name} must be a mapping")
    if "type" not in data:
        raise ContentError(f"{path.name} has no 'type' (one of {', '.join(list_types())})")
    try:
        doctype = load_type(str(data["type"]))
    except KeyError as exc:
        raise ContentError(str(exc)) from None
    project = (path.parent / data["project"]).resolve() if data.get("project") else _find_project(path.parent)
    try:
        pack = load_pack(project)
    except PackError as exc:
        raise ContentError(str(exc)) from None
    return Content(path, data, doctype, pack, features(pack))
