"""`pcontext check`: is the pack valid, consistent and up to date?"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .model import BUILD_STATUS, COMPONENT_KINDS, LOG_TYPES, NOTE_NAME, SLUG, Pack, safe_date, to_date

ERROR, WARNING = "error", "warning"
LOG_REF = re.compile(r"\b[DQT]-\d{3,}\b")


@dataclass(frozen=True)
class Finding:
    level: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.where}: {self.message}"


def _bad_date(value) -> bool:
    try:
        to_date(value)
        return False
    except ValueError:
        return True


def check_project(pack: Pack) -> list[Finding]:
    out = []
    p = pack.project
    for f in ("project", "owner", "summary", "state", "last_reviewed"):
        if p.get(f) in (None, ""):
            out.append(Finding(ERROR, "project.yaml", f"missing required field '{f}'"))
    if p.get("last_reviewed") and _bad_date(p["last_reviewed"]):
        out.append(Finding(ERROR, "project.yaml", f"last_reviewed '{p['last_reviewed']}' is not a YYYY-MM-DD date"))
    for src in p.get("sources") or []:
        if not (pack.root / str(src)).exists():
            out.append(Finding(WARNING, "project.yaml", f"source path not found: {src}"))
    return out


def check_architecture(pack: Pack) -> list[Finding]:
    out: list[Finding] = []
    ids: set[str] = set()
    for n, c in enumerate(pack.components, 1):
        cid = str(c.get("id") or "")
        where = f"architecture.yaml component {cid or f'#{n}'}"
        if not cid:
            out.append(Finding(ERROR, where, "missing 'id'"))
        elif not SLUG.match(cid):
            out.append(Finding(ERROR, where, "id must be lowercase letters, digits, '-' or '_' (e.g. api, raw_store)"))
        elif cid in ids:
            out.append(Finding(ERROR, where, "duplicate id"))
        ids.add(cid)
        if not c.get("name"):
            out.append(Finding(ERROR, where, "missing 'name'"))
        if c.get("kind") not in COMPONENT_KINDS:
            out.append(Finding(ERROR, where, f"kind '{c.get('kind')}' is not one of {', '.join(sorted(COMPONENT_KINDS))}"))
        if c.get("status", "built") not in BUILD_STATUS:
            out.append(Finding(ERROR, where, f"status '{c.get('status')}' is not one of {', '.join(sorted(BUILD_STATUS))}"))

    dataset_ids: set[str] = set()
    for n, d in enumerate(pack.datasets, 1):
        did = str(d.get("id") or "")
        where = f"architecture.yaml dataset {did or f'#{n}'}"
        if not did or not SLUG.match(did):
            out.append(Finding(ERROR, where, "missing or invalid 'id'"))
        elif did in dataset_ids or did in ids:
            out.append(Finding(ERROR, where, "id already used"))
        dataset_ids.add(did)
        for store in d.get("stored_in") or []:
            if store not in ids:
                out.append(Finding(ERROR, where, f"stored_in unknown component '{store}'"))

    flow_ids: set[str] = set()
    for n, f in enumerate(pack.flows, 1):
        fid = str(f.get("id") or "")
        where = f"architecture.yaml flow {fid or n}"
        if not fid:
            out.append(Finding(WARNING, where, "has no 'id'; give it a short name (e.g. id: store_record) "
                                               "so the diagram story can refer to it"))
        elif not SLUG.match(fid):
            out.append(Finding(ERROR, where, "id must be lowercase letters, digits, '-' or '_'"))
        elif fid in flow_ids:
            out.append(Finding(ERROR, where, "duplicate flow id"))
        flow_ids.add(fid)
        for end in ("from", "to"):
            if f.get(end) not in ids:
                out.append(Finding(ERROR, where, f"'{end}' is unknown component '{f.get(end)}'"))
        if not f.get("label"):
            out.append(Finding(ERROR, where, "missing 'label'"))
        if f.get("data") and f["data"] not in dataset_ids:
            out.append(Finding(ERROR, where, f"data '{f['data']}' is not a dataset"))
        if f.get("status", "built") not in BUILD_STATUS:
            out.append(Finding(ERROR, where, f"status '{f.get('status')}' is not one of {', '.join(sorted(BUILD_STATUS))}"))
    return out


def check_log(pack: Pack) -> list[Finding]:
    out: list[Finding] = []
    seen: set[str] = set()
    all_ids = {str(i.get("id")) for i in pack.log()}
    notes = set(pack.notes())

    for n, item in enumerate(pack.items, 1):
        if not isinstance(item, dict):
            out.append(Finding(ERROR, f"log.yaml #{n}", "entry must be a mapping"))
            continue
        iid = str(item.get("id") or "")
        where = f"log.yaml {iid or f'#{n}'}"
        type_ = item.get("type")
        if type_ not in LOG_TYPES:
            out.append(Finding(ERROR, where, f"type '{type_}' is not one of {', '.join(LOG_TYPES)}"))
            continue
        prefix, statuses, _ = LOG_TYPES[type_]
        if not re.match(rf"^{prefix}-\d{{3,}}$", iid):
            out.append(Finding(ERROR, where, f"a {type_} id looks like {prefix}-001"))
        if iid in seen:
            out.append(Finding(ERROR, where, "duplicate id"))
        seen.add(iid)
        for f in ("text", "date", "status"):
            if item.get(f) in (None, ""):
                out.append(Finding(ERROR, where, f"missing required field '{f}'"))
        for f in ("date", "closed"):
            if item.get(f) and _bad_date(item[f]):
                out.append(Finding(ERROR, where, f"{f} '{item[f]}' is not a YYYY-MM-DD date"))
        if item.get("status") and item["status"] not in statuses:
            out.append(Finding(ERROR, where, f"status '{item['status']}' is not one of {', '.join(sorted(statuses))}"))

        if type_ == "decision" and item.get("status") == "superseded":
            by = item.get("superseded_by")
            if not by:
                out.append(Finding(WARNING, where, "superseded but no superseded_by"))
            elif str(by) not in all_ids:
                out.append(Finding(ERROR, where, f"superseded_by unknown id {by}"))
        if type_ == "question" and item.get("status") == "answered" and not item.get("answer"):
            out.append(Finding(WARNING, where, "answered but no answer recorded"))

        source = item.get("source")
        if source and NOTE_NAME.match(str(source)) and str(source) not in notes:
            out.append(Finding(ERROR, where, f"source note not found: notes/{source}.md"))
        for ref in LOG_REF.findall(str(item.get("text", ""))):
            if ref not in all_ids:
                out.append(Finding(WARNING, where, f"mentions unknown id {ref}"))
    return out


def _newest_change(root: Path, sources: list[str]) -> tuple[date, Path] | None:
    newest: tuple[float, Path] | None = None
    for rel in sources:
        base = root / rel
        files = [base] if base.is_file() else base.rglob("*") if base.is_dir() else []
        for f in files:
            if f.is_file() and "__pycache__" not in f.parts:
                m = f.stat().st_mtime
                if newest is None or m > newest[0]:
                    newest = (m, f)
    return (date.fromtimestamp(newest[0]), newest[1]) if newest else None


def check_freshness(pack: Pack, today: date) -> list[Finding]:
    out = []
    p = pack.project
    reviewed = safe_date(p.get("last_reviewed"))
    if reviewed:
        limit = int(p.get("stale_after_days", 14))
        if (today - reviewed).days > limit:
            out.append(Finding(WARNING, "project.yaml", f"last reviewed {(today - reviewed).days} days ago (limit {limit})"))
        changed = _newest_change(pack.root, [str(s) for s in p.get("sources") or []])
        if changed and changed[0] > reviewed:
            out.append(Finding(WARNING, "project.yaml",
                               f"{changed[1].relative_to(pack.root)} changed on {changed[0]}, after the last review "
                               f"({reviewed}); refresh architecture.yaml and state"))
    for note in sorted(set(pack.notes()) - pack.processed_notes()):
        out.append(Finding(WARNING, f"notes/{note}.md", "not processed yet (no log item has it as source)"))
    return out


def check_workflow_links(pack: Pack) -> list[Finding]:
    """Workflows that point at a component or log item which no longer exists (renamed or removed)."""
    import yaml

    folder = pack.folder("workflows")
    if not folder.is_dir():
        return []
    comps = {str(c.get("id")) for c in pack.components}
    items = {str(i.get("id")) for i in pack.log()}
    out = []
    for path in sorted(folder.glob("*.yaml")):
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            out.append(Finding(WARNING, f"workflows/{path.name}", "invalid YAML (run pworkflow check)"))
            continue
        steps = raw.get("steps") if isinstance(raw, dict) else None
        for s in steps if isinstance(steps, list) else []:
            if not isinstance(s, dict):
                continue
            where = f"workflows/{path.name} step {s.get('id')}"
            if s.get("component") and str(s["component"]) not in comps:
                out.append(Finding(WARNING, where, f"component '{s['component']}' is not in architecture.yaml "
                                                   "(renamed or removed? update the workflow)"))
            if s.get("log") and str(s["log"]) not in items:
                out.append(Finding(WARNING, where, f"log '{s['log']}' is not in log.yaml"))
    return out


def check_pack(pack: Pack, today: date | None = None) -> list[Finding]:
    today = today or date.today()
    findings = [Finding(ERROR, "pack", m) for m in pack.load_errors]
    findings += [Finding(WARNING, "pack", m) for m in pack.load_warnings]
    findings += check_project(pack) + check_architecture(pack) + check_log(pack) + check_freshness(pack, today)
    findings += check_workflow_links(pack)
    return sorted(findings, key=lambda f: (f.level != ERROR, f.where))


def exit_code(findings: list[Finding]) -> int:
    if any(f.level == ERROR for f in findings):
        return 1
    return 2 if findings else 0
