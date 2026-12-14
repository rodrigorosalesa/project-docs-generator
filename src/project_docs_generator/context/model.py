"""Load a project context pack.

Everything about a project that isn't code lives in one folder in the repo:

    <repo>/project-docs/
      context/
        project.yaml       what it is and where it stands now (state)
        architecture.yaml  components, datasets and the flows between them
        log.yaml           decisions, questions and todos in one dated list
        notes/             raw inputs: meeting notes, emails, chats (YYYY-MM-DD-title.md)
      word/                pword content files + generated .docx
      diagrams/            pdiagram output (.drawio, .png)
      workflows/           pworkflow: one .yaml per process + .drawio, .png
      slides/              pslides decks
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

FILES = ("project", "architecture", "log")
HOME = "project-docs"                       # the one folder per repo
SUBFOLDERS = ("word", "diagrams", "workflows", "slides")  # deliverables, next to context/

COMPONENT_KINDS = frozenset({
    "client", "gateway", "service", "worker", "function", "pipeline", "job",
    "model", "store", "queue", "external",
})
BUILD_STATUS = frozenset({"built", "in_progress", "planned"})

# log item type -> (ID prefix, allowed statuses, statuses that count as open)
LOG_TYPES: dict[str, tuple[str, frozenset[str], frozenset[str]]] = {
    "decision": ("D", frozenset({"proposed", "accepted", "superseded", "rejected"}), frozenset({"proposed"})),
    "question": ("Q", frozenset({"open", "answered", "dropped"}), frozenset({"open"})),
    "todo": ("T", frozenset({"todo", "doing", "done", "dropped"}), frozenset({"todo", "doing"})),
}

SLUG = re.compile(r"^[a-z][a-z0-9_-]*$")
NOTE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[\w-]+$")


class PackError(Exception):
    """The pack cannot be read at all (missing folder, invalid YAML)."""


def to_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def safe_date(value: Any) -> date | None:
    try:
        return to_date(value)
    except ValueError:
        return None


@dataclass
class Pack:
    root: Path  # project folder (the repo); `sources:` are relative to it
    context_dir: Path  # <repo>/project-docs/context
    project: dict[str, Any]
    architecture: dict[str, Any]
    items: list[dict[str, Any]]
    load_errors: list[str] = field(default_factory=list)
    load_warnings: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return str(self.project.get("project") or self.root.name)

    @property
    def home(self) -> Path:
        """<repo>/project-docs: holds context/, word/, diagrams/, workflows/, slides/."""
        return self.context_dir.parent

    def folder(self, name: str) -> Path:
        """word, diagrams, workflows or slides folder (created by init, and on demand by the tools)."""
        return self.home / name

    @property
    def notes_dir(self) -> Path:
        return self.context_dir / "notes"

    def notes(self) -> list[str]:
        """Note names (file stems), oldest first."""
        if not self.notes_dir.is_dir():
            return []
        return sorted(p.stem for p in self.notes_dir.glob("*.md"))

    def _list(self, key: str) -> list[dict[str, Any]]:
        value = self.architecture.get(key) or []
        return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []

    @property
    def components(self) -> list[dict[str, Any]]:
        return self._list("components")

    @property
    def datasets(self) -> list[dict[str, Any]]:
        return self._list("datasets")

    @property
    def flows(self) -> list[dict[str, Any]]:
        return self._list("flows")

    def log(self, type_: str | None = None) -> list[dict[str, Any]]:
        return [i for i in self.items if isinstance(i, dict) and (type_ is None or i.get("type") == type_)]

    def open_items(self, type_: str) -> list[dict[str, Any]]:
        open_statuses = LOG_TYPES[type_][2]
        return [i for i in self.log(type_) if i.get("status") in open_statuses]

    def processed_notes(self) -> set[str]:
        return {str(i.get("source")) for i in self.log() if i.get("source")}


def find_context_dir(path: str | Path) -> Path:
    """Accepts the repo, its project-docs/ folder, or the context/ folder itself."""
    p = Path(path).resolve()
    for candidate in (p / HOME / "context", p / "context", p):
        if candidate.name == "context" and (candidate / "project.yaml").exists():
            return candidate
    raise PackError(f"No project context at {p} (expected {p / HOME / 'context' / 'project.yaml'}). "
                    "Run `pcontext init` first.")


def repo_root(context_dir: Path) -> Path:
    home = context_dir.parent
    return home.parent if home.name == HOME else home


def _read_yaml(path: Path) -> Any:
    try:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise PackError(f"{path.name}: invalid YAML: {exc}") from exc


def load_pack(path: str | Path) -> Pack:
    ctx = find_context_dir(path)
    errors: list[str] = []
    warnings: list[str] = []

    project = _read_yaml(ctx / "project.yaml") or {}
    if not isinstance(project, dict):
        raise PackError("project.yaml must be a mapping")

    architecture: dict[str, Any] = {}
    if (ctx / "architecture.yaml").exists():
        architecture = _read_yaml(ctx / "architecture.yaml") or {}
        if not isinstance(architecture, dict):
            errors.append("architecture.yaml must be a mapping")
            architecture = {}
    else:
        warnings.append("architecture.yaml is missing")

    items: list[dict[str, Any]] = []
    if (ctx / "log.yaml").exists():
        data = _read_yaml(ctx / "log.yaml") or {}
        raw = data.get("items") if isinstance(data, dict) else None
        if raw is None:
            raw = []
        if isinstance(raw, list):
            items = raw
        else:
            errors.append("log.yaml: 'items' must be a list")
    else:
        warnings.append("log.yaml is missing")

    return Pack(repo_root(ctx), ctx, project, architecture, items, errors, warnings)
