"""`pword check`: is the document complete and consistent with the context?"""

from __future__ import annotations

from datetime import date
from typing import Any

from ..context.checks import ERROR, WARNING, Finding, check_pack
from .blocks import AUTO
from .model import META_KEYS, Content, active_sections

PLACEHOLDERS = ("TODO", "TBD")


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, (str, list, dict)) and not (value.strip() if isinstance(value, str) else value))


def _type_problem(part, value: Any) -> str | None:
    if part.type == "text" and not isinstance(value, str):
        return "should be text"
    if part.type == "list" and (not isinstance(value, list) or any(isinstance(v, (dict, list)) for v in value)):
        return "should be a list of short lines"
    if part.type == "table":
        if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
            return f"should be a list of rows with {', '.join(part.columns)}"
    if part.type == "sections":
        if not isinstance(value, list) or not all(isinstance(s, dict) and s.get("title") for s in value):
            return "should be a list of {title, body}"
    return None


def check_content(content: Content, today: date | None = None) -> list[Finding]:
    out: list[Finding] = []
    name = content.path.name
    dt = content.doctype

    ctx = check_pack(content.pack, today)
    ctx_errors = sum(f.level == ERROR for f in ctx)
    if ctx_errors:
        out.append(Finding(ERROR, "context", f"{ctx_errors} errors in {content.pack.name}'s context; run pcontext check"))

    for key in dt.meta_required:
        if _empty(content.data.get(key)) or str(content.data.get(key)).startswith(PLACEHOLDERS):
            out.append(Finding(ERROR, name, f"'{key}' is required for {dt.title}"))
    if content.data.get("since") and content.since is None:
        out.append(Finding(ERROR, name, f"since '{content.data['since']}' is not a YYYY-MM-DD date"))

    active = [p for _, parts in active_sections(dt, content.feats) for p in parts]
    active_fields = {p.field for p in active if p.field}
    all_fields = {p.field for p in dt.field_parts()}

    for part in active:
        if part.auto and part.auto not in AUTO:
            out.append(Finding(ERROR, dt.name, f"unknown auto part '{part.auto}'"))
        if not part.field:
            continue
        label = part.heading or part.field
        value = content.data.get(part.field)
        if _empty(value):
            if part.required:
                out.append(Finding(ERROR, name, f"'{part.field}' is required ({label}): {part.hint}"))
            continue
        problem = _type_problem(part, value)
        if problem:
            out.append(Finding(ERROR, name, f"'{part.field}' {problem}"))
            continue
        if any(any(ph in s for ph in PLACEHOLDERS) for s in _strings(value)):
            out.append(Finding(ERROR, name, f"'{part.field}' still has TODO/TBD text"))
        if part.type == "table":
            for row in value:
                extra = set(row) - set(part.columns)
                if extra:
                    out.append(Finding(WARNING, name, f"'{part.field}' row has unknown columns: {', '.join(sorted(extra))}"))

    for key in content.data:
        if key in META_KEYS:
            continue
        if key not in all_fields:
            out.append(Finding(WARNING, name, f"unknown field '{key}' (not part of {dt.title})"))
        elif key not in active_fields:
            out.append(Finding(WARNING, name, f"'{key}' is ignored: architecture.yaml has no component that needs it"))

    if any(p.auto == "diagram" for p in active):
        rel = content.diagram
        if not rel:
            out.append(Finding(WARNING, name, "no architecture diagram yet (project-docs/diagrams/architecture.png)"))
        elif not (content.home / str(rel)).is_file():
            out.append(Finding(ERROR, name, f"diagram not found: project-docs/{rel}"))

    if content.data.get("workflows") not in (None, "", []):
        raw = content.data["workflows"]
        if not isinstance(raw, list) or any(isinstance(v, (dict, list)) for v in raw):
            out.append(Finding(ERROR, name, "'workflows' should be a list of workflow names, e.g. [incident]"))
        elif not any(p.auto == "workflows" for p in active):
            out.append(Finding(WARNING, name, f"'workflows' is ignored: {dt.title} has no place for workflows "
                                              "(product plan and support runbook do)"))
        else:
            for wname in content.workflows:
                path = content.workflow_file(wname)
                if not path.is_file():
                    out.append(Finding(ERROR, name, f"workflow '{wname}' not found: project-docs/workflows/{wname}.yaml"))
                elif not path.with_suffix(".png").is_file():
                    out.append(Finding(WARNING, name, f"workflow '{wname}' is not drawn yet (pworkflow build {wname})"))

    if "go_live" in active_fields:
        ids = {str(i.get("id")) for i in content.pack.log()}
        for row in content.data.get("go_live") or []:
            ref = str(row.get("ref") or "").strip() if isinstance(row, dict) else ""
            if ref and ref not in ids:
                out.append(Finding(ERROR, name, f"go_live ref {ref} is not in log.yaml"))
            if isinstance(row, dict) and not ref and "met" not in row:
                out.append(Finding(WARNING, name, f"go_live '{row.get('criterion')}' has no ref and no met: true/false"))

    if dt.name == "release_notes" and all(_empty(content.data.get(k)) for k in ("new", "changes", "fixes")):
        out.append(Finding(WARNING, name, "no entries under new, changes or fixes"))

    return sorted(out, key=lambda f: f.level != ERROR)
