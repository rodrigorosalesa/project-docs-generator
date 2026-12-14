"""Turn context and content fields into renderable blocks.

The renderer only knows how to draw blocks; everything document-specific happens here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable

from ..context.model import Pack, safe_date
from .model import Content, Part


@dataclass
class Prose:
    text: str  # light markup: blank-line paragraphs, "- " bullets, "1. " steps, **bold**, `code`


@dataclass
class Bullets:
    items: list[str]


@dataclass
class Steps:
    items: list[str]


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]
    pill_col: int | None = None  # column drawn as a coloured status pill
    weights: list[float] | None = None


@dataclass
class Image:
    path: Path
    caption: str


@dataclass
class Note:
    text: str  # grey italic hint, e.g. "No open questions."


@dataclass
class Heading:
    text: str
    level: int


Block = Prose | Bullets | Steps | Table | Image | Note | Heading

MET_STATUSES = {"done", "answered", "accepted"}


def _s(value: Any) -> str:
    return "" if value is None else " ".join(str(value).split())


def _names(pack: Pack) -> dict[str, str]:
    return {str(c.get("id")): str(c.get("name") or c.get("id")) for c in pack.components}


# --- auto parts ---------------------------------------------------------------

def _summary(c: Content) -> list[Block]:
    return [Prose(str(c.pack.project.get("summary") or ""))]


def _state(c: Content) -> list[Block]:
    return [Prose(str(c.pack.project.get("state") or ""))]


def _diagram(c: Content) -> list[Block]:
    rel = c.diagram
    if rel and (c.home / rel).is_file():
        return [Image(c.home / rel, f"Figure 1. {c.pack.name} architecture")]
    return [Note("Architecture diagram not drawn yet (pdiagram writes project-docs/diagrams/architecture.png).")]


def _workflows(c: Content) -> list[Block]:
    """Each workflow named in `workflows:` as a figure (title + summary as caption)."""
    from ..workflows.model import WorkflowError, load_workflow

    has_diagram = any(p.auto == "diagram" for s in c.doctype.sections for p in s.parts) and c.diagram
    out: list[Block] = []
    for n, name in enumerate(c.workflows, 2 if has_diagram else 1):
        path = c.workflow_file(name)
        try:
            wf = load_workflow(path)
        except WorkflowError:
            out.append(Note(f"Workflow '{name}' not found (project-docs/workflows/{name}.yaml)."))
            continue
        if not wf.png.is_file():
            out.append(Note(f"Workflow '{wf.title}' not drawn yet (pworkflow build {name})."))
            continue
        caption = f"Figure {n}. {wf.title}" + (f": {wf.summary}" if wf.summary else "")
        out.append(Image(wf.png, caption))
    return out


def _components(c: Content) -> list[Block]:
    rows = [[_s(x.get("name")), _s(x.get("kind")), _s(x.get("runs_on")), _s(x.get("status", "built")),
             _s(x.get("description"))] for x in c.pack.components]
    if not rows:
        return [Note("No components in architecture.yaml yet.")]
    return [Table(["Component", "Kind", "Runs on", "Status", "Description"], rows, pill_col=3,
                  weights=[2, 1, 1.8, 1, 4])]


def _components_brief(c: Content) -> list[Block]:
    rows = [[_s(x.get("name")), _s(x.get("runs_on")), _s(x.get("description"))] for x in c.pack.components]
    return [Table(["Component", "Runs on", "What it does"], rows, weights=[2, 2, 5])] if rows else []


def _flows(c: Content) -> list[Block]:
    names = _names(c.pack)
    steps = []
    for f in c.pack.flows:
        text = f"**{names.get(str(f.get('from')), f.get('from'))} → {names.get(str(f.get('to')), f.get('to'))}**: {_s(f.get('label'))}"
        if f.get("data"):
            text += f" (`{f['data']}`)"
        if f.get("status") in ("planned", "in_progress"):
            text += f" [{str(f['status']).replace('_', ' ')}]"
        steps.append(text)
    return [Steps(steps)] if steps else [Note("No flows in architecture.yaml yet.")]


def _datasets(c: Content) -> list[Block]:
    names = _names(c.pack)
    ds = c.pack.datasets
    if not ds:
        return [Note("No datasets in architecture.yaml yet.")]
    has_retention = any(d.get("retention") for d in ds)
    headers = ["Data", "Description", "Format", "Stored in", "Classification"] + (["Retention"] if has_retention else [])
    rows = []
    for d in ds:
        row = [_s(d.get("id")), _s(d.get("description")), _s(d.get("format")),
               ", ".join(names.get(str(s), str(s)) for s in d.get("stored_in") or []) or "—",
               _s(d.get("classification"))]
        if has_retention:
            row.append(_s(d.get("retention")))
        rows.append(row)
    return [Table(headers, rows, weights=[1.6, 3.4, 1.4, 2, 2] + ([1.4] if has_retention else []))]


def _by_kind(c: Content, kinds: set[str], headers: list[str], keys: list[str], weights: list[float]) -> list[Block]:
    rows = [[_s(x.get(k)) for k in keys] for x in c.pack.components if x.get("kind") in kinds]
    return [Table(headers, rows, weights=weights)] if rows else []


def _models(c: Content) -> list[Block]:
    return _by_kind(c, {"model"}, ["Component", "Runs on", "Model", "Prompt", "Purpose"],
                    ["name", "runs_on", "model", "prompt", "description"], [2, 1.6, 1.8, 1.6, 3])


def _pipelines(c: Content) -> list[Block]:
    return _by_kind(c, {"pipeline", "job"}, ["Pipeline / job", "Runs on", "Schedule", "What it does"],
                    ["name", "runs_on", "schedule", "description"], [2, 1.8, 1.4, 4])


def _open_items(c: Content) -> list[Block]:
    todos = sorted(c.pack.open_items("todo"), key=lambda i: i.get("status") != "doing")
    items = c.pack.open_items("question") + todos
    if not items:
        return [Note("No open questions or todos.")]
    rows = [[_s(i.get("id")), str(i.get("type")).title(), _s(i.get("text")), _s(i.get("status"))] for i in items]
    return [Table(["ID", "Type", "Item", "Status"], rows, pill_col=3, weights=[1, 1.2, 6, 1.1])]


def _open_questions(c: Content) -> list[Block]:
    qs = c.pack.open_items("question")
    if not qs:
        return [Note("No open questions.")]
    rows = [[_s(q.get("id")), _s(q.get("text")), _s(q.get("date"))] for q in qs]
    return [Table(["ID", "Question", "Raised"], rows, weights=[0.8, 7, 1.3])]


def _planned_components(c: Content) -> list[Block]:
    items = [f"**{_s(x.get('name'))}**" + (f" ({_s(x.get('runs_on'))})" if x.get("runs_on") else "")
             + (f": {_s(x.get('description'))}" if x.get("description") else "")
             for x in c.pack.components if x.get("status") == "planned"]
    return [Bullets(items)] if items else []


def _decision_rows(decisions: list[dict]) -> list[Block]:
    decisions = sorted(decisions, key=lambda d: str(d.get("date") or ""))
    if not decisions:
        return [Note("No decisions recorded.")]
    rows = []
    for d in decisions:
        why = _s(d.get("why"))
        if d.get("superseded_by"):
            why = f"Replaced by {d['superseded_by']}. {why}".strip()
        rows.append([_s(d.get("id")), _s(d.get("date")), _s(d.get("text")), why, _s(d.get("status"))])
    return [Table(["ID", "Date", "Decision", "Why", "Status"], rows, pill_col=4, weights=[1.1, 1.75, 3.4, 3.9, 1.6])]


def _decisions(c: Content) -> list[Block]:
    return _decision_rows(c.pack.log("decision"))


def _since(item: dict, since: date | None) -> bool:
    d = safe_date(item.get("closed")) or safe_date(item.get("date"))
    return since is None or (d is not None and d >= since)


def _decisions_since(c: Content) -> list[Block]:
    return _decision_rows([d for d in c.pack.log("decision") if _since(d, c.since)])


def _done_since(c: Content) -> list[Block]:
    done = [t for t in c.pack.log("todo") if t.get("status") == "done" and _since(t, c.since)]
    if not done:
        return [Note("No completed todos in the log for this period.")]
    return [Bullets([f"{_s(t.get('id'))}: {_s(t.get('text'))}" for t in done])]


def go_live_status(c: Content) -> list[tuple[str, bool, str]]:
    """(criterion, met, linked item text) for each go-live row."""
    log = {str(i.get("id")): i for i in c.pack.log()}
    out = []
    for row in c.data.get("go_live") or []:
        if not isinstance(row, dict):
            continue
        ref = str(row.get("ref") or "").strip()
        if ref and ref in log:
            item = log[ref]
            out.append((_s(row.get("criterion")), item.get("status") in MET_STATUSES,
                        f"{ref} ({item.get('status')})"))
        else:
            out.append((_s(row.get("criterion")), bool(row.get("met")), ref))
    return out


def _go_live(c: Content) -> list[Block]:
    rows = go_live_status(c)
    if not rows:
        return []
    met = sum(m for _, m, _ in rows)
    return [Prose(f"**{met} of {len(rows)} criteria met.**"),
            Table(["Criterion", "Status", "Linked item"],
                  [[crit, "Met" if m else "Not met", ref or "—"] for crit, m, ref in rows],
                  pill_col=1, weights=[6, 1.2, 1.8])]


AUTO: dict[str, Callable[[Content], list[Block]]] = {
    "summary": _summary, "state": _state, "diagram": _diagram, "workflows": _workflows,
    "components": _components, "components_brief": _components_brief, "flows": _flows,
    "datasets": _datasets, "models": _models, "pipelines": _pipelines,
    "open_items": _open_items, "open_questions": _open_questions,
    "planned_components": _planned_components, "decisions": _decisions,
    "decisions_since": _decisions_since, "done_since": _done_since, "go_live": _go_live,
}


# --- content fields -----------------------------------------------------------

def field_blocks(part: Part, value: Any) -> list[Block]:
    if value in (None, "", [], {}):
        return []
    if part.type == "text":
        return [Prose(str(value))]
    if part.type == "list":
        return [Bullets([str(v) for v in value])]
    if part.type == "table":
        cols = list(part.columns)
        rows = [[_s(r.get(col)) for col in cols] for r in value if isinstance(r, dict)]
        return [Table([col.replace("_", " ").capitalize() for col in cols], rows)]
    if part.type == "sections":
        level = part.level + 1 if part.heading else part.level
        out: list[Block] = []
        for s in value:
            if isinstance(s, dict):
                out += [Heading(_s(s.get("title")), level), Prose(str(s.get("body") or ""))]
        return out
    return []


def part_blocks(part: Part, content: Content) -> list[Block]:
    if part.auto:
        return AUTO[part.auto](content)
    return field_blocks(part, content.value(part.field or ""))
