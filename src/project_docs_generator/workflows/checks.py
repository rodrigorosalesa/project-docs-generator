"""`pworkflow check`: is the workflow complete, connected and drawable?"""

from __future__ import annotations

from collections import defaultdict

from ..context.checks import ERROR, WARNING, Finding
from ..context.model import SLUG
from ..drawing.icons import ICONS
from .layout import compute
from .model import LANE_KEYS, STEP_KEYS, STEP_TYPES, TOP_KEYS, Workflow, as_list, edges

PLACEHOLDERS = ("TODO", "TBD")
MAX_TEXT = 60
MAX_LANES = 6
MAX_COLUMNS = 12


def _placeholder(value) -> bool:
    return isinstance(value, str) and any(p in value for p in PLACEHOLDERS)


def check_workflow(wf: Workflow) -> list[Finding]:
    out: list[Finding] = []
    name = wf.path.name
    raw = wf.raw

    def err(where: str, msg: str) -> None:
        out.append(Finding(ERROR, where, msg))

    def warn(where: str, msg: str) -> None:
        out.append(Finding(WARNING, where, msg))

    if not raw.get("title") or _placeholder(raw.get("title")):
        err(name, "needs a `title`")
    if not raw.get("summary"):
        warn(name, "no `summary` (one sentence; it becomes the caption in slides and documents)")
    elif _placeholder(raw.get("summary")):
        err(name, "summary still has TODO/TBD text")
    for key in raw:
        if key not in TOP_KEYS:
            warn(name, f"unknown key '{key}' (expected {', '.join(sorted(TOP_KEYS))})")
    for key in ("lanes", "steps"):
        if not isinstance(raw.get(key), list) or not raw.get(key):
            err(name, f"`{key}` must be a non-empty list")

    # Lanes
    lane_ids: set[str] = set()
    for i, lane in enumerate(raw.get("lanes") or [], 1):
        if not isinstance(lane, dict):
            err(f"lane #{i}", "must be a mapping like {id: oncall, name: On-call engineer}")
            continue
        lid = str(lane.get("id") or "")
        where = f"lane {lid or f'#{i}'}"
        if not SLUG.match(lid):
            err(where, "needs an `id`: lowercase letters, digits, - or _")
        elif lid in lane_ids:
            err(where, "duplicate lane id")
        lane_ids.add(lid)
        if not lane.get("name"):
            err(where, "needs a `name` (who or what does the work)")
        if lane.get("icon") and str(lane["icon"]) not in ICONS:
            err(where, f"icon '{lane['icon']}' is unknown (see `pworkflow icons`)")
        for key in lane:
            if key not in LANE_KEYS:
                warn(where, f"unknown key '{key}'")
    if len(lane_ids) > MAX_LANES:
        warn(name, f"{len(lane_ids)} lanes; more than {MAX_LANES} gets hard to read (split the workflow)")

    # Steps
    step_ids: list[str] = []
    for i, s in enumerate(raw.get("steps") or [], 1):
        if not isinstance(s, dict):
            err(f"step #{i}", "must be a mapping like {id: check, lane: oncall, text: ..., after: alert}")
            continue
        sid = str(s.get("id") or "")
        where = f"step {sid or f'#{i}'}"
        if not SLUG.match(sid):
            err(where, "needs an `id`: lowercase letters, digits, - or _")
        elif sid in step_ids:
            err(where, "duplicate step id")
        step_ids.append(sid)
        if str(s.get("lane")) not in lane_ids:
            err(where, f"lane '{s.get('lane')}' is not one of the lanes ({', '.join(sorted(lane_ids))})")
        kind = str(s.get("type") or "step")
        if kind not in STEP_TYPES:
            err(where, f"type '{kind}' is not one of {', '.join(STEP_TYPES)}")
        text = s.get("text")
        if not text and not s.get("component"):
            err(where, "needs `text` (what happens, in a few words)")
        elif _placeholder(text):
            err(where, "still has TODO/TBD text")
        elif text and len(str(text)) > MAX_TEXT:
            warn(where, f"text is {len(str(text))} characters; keep it under ~{MAX_TEXT} so it fits the box")
        if s.get("icon") and str(s["icon"]) not in ICONS:
            err(where, f"icon '{s['icon']}' is unknown (see `pworkflow icons`)")
        if s.get("icon") and kind in ("start", "end", "decision"):
            warn(where, f"icons are not drawn on {kind} steps")
        if s.get("component"):
            if wf.pack is None:
                warn(where, f"component '{s['component']}' cannot be checked: no project-docs/context/ found")
            elif wf.component(str(s["component"])) is None:
                err(where, f"component '{s['component']}' is not in architecture.yaml")
        if s.get("log"):
            if wf.pack is None:
                warn(where, f"log '{s['log']}' cannot be checked: no project-docs/context/ found")
            elif str(s["log"]) not in {str(i.get("id")) for i in wf.pack.log()}:
                err(where, f"log '{s['log']}' is not in log.yaml")
        for key in s:
            if key not in STEP_KEYS:
                warn(where, f"unknown key '{key}' (expected {', '.join(sorted(STEP_KEYS))})")

    known = set(step_ids)
    types = {str(s.get("id")): str(s.get("type") or "step") for s in wf.steps}
    for s in wf.steps:
        sid = str(s.get("id"))
        where = f"step {sid}"
        for a in as_list(s.get("after")):
            if a == sid:
                err(where, "comes `after` itself")
            elif a not in known:
                err(where, f"after '{a}': no step with that id")
            elif types.get(a) == "end":
                warn(where, f"comes after '{a}', which is an end step")
        if s.get("next") and str(s["next"]) not in known:
            err(where, f"next '{s['next']}': no step with that id")
        if s.get("after") and types.get(sid) == "start":
            warn(where, "a start step should not come `after` anything")
        if s.get("label") and not any(types.get(a) == "decision" for a in as_list(s.get("after"))):
            warn(where, "`label` is meant for arrows leaving a decision (Yes / No)")

    # Connections
    outgoing: dict[str, list] = defaultdict(list)
    incoming: dict[str, int] = defaultdict(int)
    for e in edges(wf):
        outgoing[e.source].append(e)
        incoming[e.target] += 1
    for sid in step_ids:
        kind = types.get(sid)
        where = f"step {sid}"
        if kind == "decision":
            branches = outgoing[sid]
            if len(branches) < 2:
                warn(where, f"decision has {len(branches)} branch(es); give each outcome a step with `after: {sid}`")
            elif any(not e.label and not e.loop for e in branches):
                warn(where, "decision branches need a `label` (Yes / No) on the steps that follow it")
        if not incoming[sid] and kind != "start" and sid != (step_ids[0] if step_ids else None):
            warn(where, "nothing leads to it: add `after:`, or make it `type: start`")
        if not outgoing[sid] and kind not in ("end", "document") and len(step_ids) > 1:
            warn(where, "nothing follows it: add a step `after` it, or make it `type: end`")

    # Layout
    if not any(f.level == ERROR for f in out):
        grid = compute(wf)
        for p in grid.problems:
            err(name, p)
        for s in wf.steps:
            if s.get("next") and str(s["next"]) in grid.col and grid.col[str(s["next"])] >= grid.col[str(s["id"])]:
                err(f"step {s['id']}", f"next '{s['next']}' must be an earlier step (it is a loop back); "
                                       "use `after:` on the later step instead")
        if grid.columns > MAX_COLUMNS:
            warn(name, f"{grid.columns} columns wide; more than {MAX_COLUMNS} is hard to read on a slide "
                       "(split the workflow or merge small steps)")
    return sorted(out, key=lambda f: f.level != ERROR)
