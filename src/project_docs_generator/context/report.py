"""`pcontext summary`: one screen on where the project stands."""

from __future__ import annotations

import textwrap
from datetime import date, timedelta

from .checks import ERROR, check_pack
from .model import Pack, safe_date

WIDTH = 100
RECENT_DAYS = 14


def _short(text, width: int = 80) -> str:
    line = " ".join(str(text or "").split())
    return line if len(line) <= width else line[: width - 1] + "…"


def _wrap(label: str, text: str) -> list[str]:
    body = textwrap.wrap(" ".join(str(text or "").split()), WIDTH - 10) or [""]
    return [f"{label:<9} {body[0]}"] + [f"{'':<9} {line}" for line in body[1:]]


def _item(i: dict, today: date, show_age: bool = False) -> str:
    extra = ""
    if show_age and (d := safe_date(i.get("date"))):
        extra = f"  ({(today - d).days}d open)"
    return f"{i.get('id')} [{i.get('status')}] {_short(i.get('text'), 70)}{extra}"


def _section(out: list[str], label: str, lines: list[str]) -> None:
    if not lines:
        out.append(f"{label:<9} none")
        return
    out.append(f"{label:<9} {lines[0]}")
    out += [f"{'':<9} {line}" for line in lines[1:]]


def summary(pack: Pack, today: date | None = None, since: date | None = None) -> str:
    today = today or date.today()
    p = pack.project
    reviewed = safe_date(p.get("last_reviewed"))
    age = f"reviewed {reviewed} ({(today - reviewed).days}d ago)" if reviewed else "never reviewed"
    out = [f"{pack.name}  ·  {p.get('owner', '?')}  ·  {age}", ""]
    out += _wrap("STATE", p.get("state", ""))

    kinds: dict[str, int] = {}
    for c in pack.components:
        kinds[str(c.get("kind"))] = kinds.get(str(c.get("kind")), 0) + 1
    planned = sum(c.get("status") in ("planned", "in_progress") for c in pack.components)
    arch = f"{len(pack.components)} components ({', '.join(f'{n} {k}' for k, n in kinds.items())})" if kinds else "empty"
    arch += f" · {len(pack.flows)} flows · {len(pack.datasets)} datasets"
    if planned:
        arch += f" · {planned} not built yet"
    out += [""] + _wrap("ARCH", arch)

    if since:
        def when(i: dict) -> date:  # raised or closed, whichever is later
            return max(safe_date(i.get("date")) or date.min, safe_date(i.get("closed")) or date.min)

        changed = sorted((i for i in pack.log() if when(i) >= since), key=when)
        out.append("")
        _section(out, "SINCE", [f"{i.get('date')}  {i.get('type'):<8} {_item(i, today)}" for i in changed])
    else:
        todos = sorted(pack.open_items("todo"), key=lambda i: i.get("status") != "doing")
        out.append("")
        _section(out, "TODO", [_item(i, today) for i in todos])
        _section(out, "QUESTIONS", [_item(i, today, show_age=True) for i in pack.open_items("question")])
        recent = [i for i in pack.log("decision")
                  if (safe_date(i.get("date")) or date.min) >= today - timedelta(days=RECENT_DAYS)]
        _section(out, "DECIDED", [f"{_item(i, today)}  {i.get('date')}"
                                  for i in sorted(recent, key=lambda i: str(i.get("date")), reverse=True)])

    pending = sorted(set(pack.notes()) - pack.processed_notes())
    out.append("")
    out.append(f"{'NOTES':<9} {len(pack.notes())} notes"
               + (f" · not processed yet: {', '.join(pending)}" if pending else " · all processed"))

    wf_dir = pack.folder("workflows")
    flows = sorted(p.stem for p in wf_dir.glob("*.yaml")) if wf_dir.is_dir() else []
    if flows:
        out.append(f"{'WORKFLOWS':<9} {', '.join(flows)}  (project-docs/workflows/)")

    findings = check_pack(pack, today)
    errors = sum(f.level == ERROR for f in findings)
    status = "ok" if not findings else f"{errors} errors, {len(findings) - errors} warnings (run `pcontext check`)"
    out.append(f"{'CHECK':<9} {status}")
    return "\n".join(out)
