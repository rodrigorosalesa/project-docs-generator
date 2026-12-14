"""Slide data taken from the project context.

A slide in a deck file can say `context: <source>`; the source fills the slide's
fields, and anything written on the slide itself overrides them.

    - {type: status, title: Where we are, context: log}
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Callable

from ..context.model import Pack, safe_date

MAX_CARDS = 6
SKIP_KINDS = {"client", "gateway", "external"}


def _first_sentence(text: str, limit: int = 160) -> str:
    text = " ".join(str(text or "").split())
    first = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0]
    return first if len(first) <= limit else first[: limit - 1] + "…"


def _since(deck: dict, today: date) -> date:
    return safe_date(deck.get("since")) or today - timedelta(days=14)


def _closed_on(item: dict) -> date | None:
    return safe_date(item.get("closed")) or safe_date(item.get("date"))


def project(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    return {"title": pack.name, "subtitle": "Status update", "date": f"{today:%B %Y}"}


def state(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    return {"statement": _first_sentence(pack.project.get("state", ""))}


def log(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    since = _since(deck, today)
    done = [t for t in pack.log("todo") if t.get("status") == "done" and (_closed_on(t) or date.min) >= since]
    doing = [t for t in pack.log("todo") if t.get("status") == "doing"]
    todo = [t for t in pack.log("todo") if t.get("status") == "todo"]
    questions = pack.open_items("question")

    def items(rows: list[dict]) -> list[str]:
        return [str(r.get("text")) for r in rows[:5]] + ([f"+ {len(rows) - 5} more"] if len(rows) > 5 else []) \
            or ["None"]

    return {
        "summary": _first_sentence(pack.project.get("state", "")),
        "columns": [
            {"heading": "Done", "status": "done", "items": items(done)},
            {"heading": "In progress", "status": "in_progress", "items": items(doing)},
            {"heading": "Next", "status": "planned", "items": items(todo)},
            {"heading": "Open questions", "status": "waiting", "items": items(questions)},
        ],
    }


def stats(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    todos = pack.open_items("todo")
    questions = pack.open_items("question")
    since = _since(deck, today)
    decided = [d for d in pack.log("decision") if (safe_date(d.get("date")) or date.min) >= since]
    out = [
        {"value": str(len(todos)), "label": "Open todos", "items": [str(t.get("text")) for t in todos[:3]]},
        {"value": str(len(questions)), "label": "Open questions",
         "items": [str(q.get("text")) for q in questions[:3]]},
        {"value": str(len(decided)), "label": f"Decisions since {since:%d %b}",
         "items": [str(d.get("text")) for d in decided[-3:]]},
    ]
    gl = _go_live_rows(pack)
    if gl:
        met = sum(m for _, m, _ in gl)
        out.insert(0, {"value": f"{met} / {len(gl)}", "label": "Go-live criteria met",
                       "items": [c for c, m, _ in gl if not m][:3]})
    return {"stats": out[:4]}


def components(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    kinds = set(slide.get("kinds") or [])
    comps = [c for c in pack.components
             if (c.get("kind") in kinds if kinds else c.get("kind") not in SKIP_KINDS)]
    # Unfinished work first: that's what a status audience wants to see
    comps.sort(key=lambda c: {"in_progress": 0, "planned": 1}.get(str(c.get("status", "built")), 2))
    return {"cards": [{"title": str(c.get("name")),
                       "status": str(c.get("status", "built")),
                       "headline": str(c.get("runs_on") or c.get("kind")),
                       "items": [str(c["description"])] if c.get("description") else []}
                      for c in comps[:MAX_CARDS]],
            "_truncated": max(0, len(comps) - MAX_CARDS)}


def flows(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    """How it works: every flow as a numbered step (flow slide holds 12)."""
    names = {str(c.get("id")): str(c.get("name")) for c in pack.components}
    steps = []
    for f in pack.flows:
        text = str(f.get("label", ""))
        if f.get("status") in ("planned", "in_progress"):
            text += f" ({str(f['status']).replace('_', ' ')})"
        steps.append({"title": f"{names.get(str(f.get('from')), f.get('from'))} → "
                               f"{names.get(str(f.get('to')), f.get('to'))}",
                      "text": text})
    return {"steps": steps[:12], "_truncated": max(0, len(steps) - 12)}


def component_table(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    """Components in detail: every component with where it runs, what it does and its status."""
    kinds = set(slide.get("kinds") or [])
    comps = [c for c in pack.components if not kinds or c.get("kind") in kinds]
    rows = [[str(c.get("name")), str(c.get("runs_on") or c.get("kind") or ""), str(c.get("description") or ""),
             str(c.get("status", "built")).replace("_", " ")] for c in comps]
    return {"headers": ["Component", "Runs on", "What it does", "Status"], "widths": [2.3, 2.6, 6.2, 1.2],
            "status_column": "Status", "rows": rows[:12], "_truncated": max(0, len(rows) - 12)}


DIAGRAM = "diagrams/architecture.png"   # relative to project-docs/; written by pdiagram


def _story_lines(pack: Pack) -> list[str]:
    """The diagram's numbered story (layout.yaml), else one line per flow."""
    try:
        from ..diagrams.layout import load_layout
        from ..diagrams.render import steps

        return [f"{k}. {s.title}: {s.text}".rstrip(": ") for k, s in enumerate(steps(load_layout(pack.root)), 1)]
    except Exception:  # noqa: BLE001 - no layout yet: fall back to the flows
        names = {str(c.get("id")): str(c.get("name")) for c in pack.components}
        return [f"{k}. {names.get(str(f.get('from')), f.get('from'))} → {names.get(str(f.get('to')), f.get('to'))}: "
                f"{f.get('label', '')}" for k, f in enumerate(pack.flows, 1)]


def architecture(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    """The full architecture diagram (story panel included) as big as the slide allows; the
    talking points go to the speaker notes (how it works, step by step, and the key decisions)."""
    accepted = sorted((d for d in pack.log("decision") if d.get("status") == "accepted"),
                      key=lambda d: str(d.get("date") or ""))
    notes = ["How it works:", *_story_lines(pack)]
    if accepted:
        notes += ["", "Key decisions:", *(f"- {d.get('id')} {d.get('text')}" for d in accepted[-5:])]
    out: dict = {"notes": "\n".join(notes)}
    if (pack.home / DIAGRAM).is_file():
        out["image"] = str(pack.home / DIAGRAM)
    return out


def open_questions(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    rows = [[str(q.get("id")), str(q.get("text")), f"{(today - d).days}d" if (d := safe_date(q.get("date"))) else ""]
            for q in pack.open_items("question")]
    return {"headers": ["ID", "Question", "Open for"], "widths": [1, 8, 1.4], "rows": rows or [["", "None", ""]]}


def todos(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    items = sorted(pack.open_items("todo"), key=lambda t: t.get("status") != "doing")
    rows = [[str(t.get("id")), str(t.get("text")), str(t.get("status"))] for t in items]
    return {"headers": ["ID", "Task", "Status"], "widths": [1, 8, 1.4], "status_column": "Status",
            "rows": rows or [["", "None", ""]]}


def decisions(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    limit = int(slide.get("limit", 6))
    ds = sorted(pack.log("decision"), key=lambda d: str(d.get("date") or ""), reverse=True)[:limit]
    rows = [[str(d.get("id")), str(d.get("date")), str(d.get("text")), str(d.get("status"))] for d in ds]
    return {"headers": ["ID", "Date", "Decision", "Status"], "widths": [1, 1.6, 7, 1.6], "status_column": "Status",
            "rows": rows or [["", "", "None", ""]]}


def _go_live_rows(pack: Pack) -> list[tuple[str, bool, str]]:
    plan = pack.folder("word") / "product_plan.yaml"
    if not plan.is_file():
        return []
    from ..word.blocks import go_live_status
    from ..word.model import load_content

    try:
        return go_live_status(load_content(plan))
    except Exception:  # noqa: BLE001 - a broken plan should not break the deck; pword check reports it
        return []


def go_live(pack: Pack, deck: dict, slide: dict, today: date) -> dict:
    rows = _go_live_rows(pack)
    return {"headers": ["Criterion", "Linked item", "Status"], "widths": [7, 2, 1.5], "status_column": "Status",
            "rows": [[c, ref or "", "Met" if m else "Not met"] for c, m, ref in rows]}


# source name -> (function, slide type it fills)
SOURCES: dict[str, tuple[Callable[..., dict[str, Any]], str]] = {
    "project": (project, "title"),
    "state": (state, "statement"),
    "log": (log, "status"),
    "stats": (stats, "stats"),
    "components": (components, "cards"),
    "component_table": (component_table, "table"),
    "flows": (flows, "flow"),
    "architecture": (architecture, "showcase"),
    "open_questions": (open_questions, "table"),
    "todos": (todos, "table"),
    "decisions": (decisions, "table"),
    "go_live": (go_live, "table"),
}
