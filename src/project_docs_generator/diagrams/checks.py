"""`pdiagram check`: is the layout consistent with the context, and will the drawing be clean?"""

from __future__ import annotations

from ..context.checks import ERROR, WARNING, Finding, check_pack
from ..drawing.icons import CATEGORY_COLOR, ICONS
from .layout import FRAME_TYPES, Layout
from .render import flow_refs, resolve_flow, steps

KNOWN_KEYS = {"title", "subtitle", "columns", "zones", "frames", "story", "story_title", "security", "assumptions"}


def check_layout(lay: Layout) -> list[Finding]:
    out: list[Finding] = []
    raw, name = lay.raw, lay.path.name
    comps = lay.components

    ctx_errors = sum(f.level == ERROR for f in check_pack(lay.pack))
    if ctx_errors:
        out.append(Finding(ERROR, "context", f"{ctx_errors} errors in the context; run pcontext check"))

    for key in raw:
        if key not in KNOWN_KEYS:
            out.append(Finding(WARNING, name, f"unknown key '{key}'"))

    # zones and columns
    zone_specs = raw.get("zones") or {}
    placed_in: dict[str, list[str]] = {}
    for zid, spec in zone_specs.items():
        spec = spec or {}
        for m in spec.get("contains") or []:
            if str(m) not in comps:
                out.append(Finding(ERROR, f"zone {zid}", f"'{m}' is not a component in architecture.yaml"))
            placed_in.setdefault(str(m), []).append(str(zid))
        if spec.get("category") and spec["category"] not in CATEGORY_COLOR:
            out.append(Finding(ERROR, f"zone {zid}", f"category '{spec['category']}' is not one of "
                                                     f"{', '.join(CATEGORY_COLOR)}"))
        if not spec.get("contains"):
            out.append(Finding(WARNING, f"zone {zid}", "is empty"))
    for cid, zs in placed_in.items():
        if len(zs) > 1:
            out.append(Finding(ERROR, name, f"'{cid}' is in more than one zone: {', '.join(zs)}"))
    for cid in comps:
        if cid not in placed_in:
            out.append(Finding(WARNING, name, f"component '{cid}' is not on the diagram (add it to a zone)"))

    in_columns: dict[str, int] = {}
    for ci, col in enumerate(raw.get("columns") or [], 1):
        for z in col if isinstance(col, list) else []:
            if str(z) not in zone_specs:
                out.append(Finding(ERROR, f"columns {ci}", f"unknown zone '{z}'"))
            if str(z) in in_columns:
                out.append(Finding(ERROR, f"columns {ci}", f"zone '{z}' is already in column {in_columns[str(z)]}"))
            in_columns[str(z)] = ci
    for zid in zone_specs:
        if str(zid) not in in_columns:
            out.append(Finding(ERROR, f"zone {zid}", "is not in any column"))

    # frames
    for i, f in enumerate(raw.get("frames") or [], 1):
        if not isinstance(f, dict):
            out.append(Finding(ERROR, f"frame {i}", "must be a mapping"))
            continue
        if f.get("type", "group") not in FRAME_TYPES:
            out.append(Finding(ERROR, f"frame {i}", f"type '{f.get('type')}' is not one of {', '.join(FRAME_TYPES)}"))
        for z in f.get("around") or []:
            if str(z) not in zone_specs:
                out.append(Finding(ERROR, f"frame {i}", f"unknown zone '{z}'"))
    for f in lay.frames:
        for z in lay.zones.values():
            if z.id not in f.zones and z.members and f.box.overlaps(z.box):
                out.append(Finding(WARNING, f"frame '{f.label}'", f"also covers zone '{z.id}'; reorder columns "
                                                                  "or add it to the frame"))

    # story: flows are referred to by id (preferred) or position
    flows = lay.pack.flows
    refs = flow_refs(flows)
    label = {i: str(f.get("id") or i) for i, f in enumerate(flows, 1)}
    seen: dict[int, int] = {}
    by_number = []
    for k, s in enumerate(raw.get("story") or [], 1):
        if not isinstance(s, dict) or not s.get("title"):
            out.append(Finding(ERROR, f"story {k}", "needs a title"))
            continue
        for ref in s.get("flows") or []:
            n = resolve_flow(ref, refs)
            if n is None:
                known = ", ".join(str(f["id"]) for f in flows if f.get("id")) or f"1-{len(flows)}"
                out.append(Finding(ERROR, f"story {k}", f"flow '{ref}' does not exist (known: {known})"))
            elif n in seen:
                out.append(Finding(ERROR, f"story {k}", f"flow '{ref}' is already in step {seen[n]}"))
            else:
                seen[n] = k
                if str(ref).strip().isdigit() and flows[n - 1].get("id"):
                    by_number.append(f"{ref} -> {flows[n - 1]['id']}")
    if by_number:
        out.append(Finding(WARNING, name, "story refers to flows by number, which breaks when flows are "
                                          f"reordered; use their ids: {', '.join(by_number)}"))
    if raw.get("story"):
        missing = [label[n] for n in range(1, len(flows) + 1) if n not in seen]
        if missing:
            out.append(Finding(WARNING, name, f"flows not in any story step (no number on the arrow): "
                                              f"{', '.join(missing)}"))
    if len(steps(lay)) > 12:
        out.append(Finding(WARNING, name, f"{len(steps(lay))} story steps; group flows into 12 or fewer"))

    # cards
    for cid, c in comps.items():
        if c.get("icon") and str(c["icon"]) not in ICONS:
            out.append(Finding(ERROR, f"component {cid}", f"icon '{c['icon']}' is unknown (see `pdiagram icons`)"))
        if len(str(c.get("name", ""))) > 28:
            out.append(Finding(WARNING, f"component {cid}", "name is long for a card; shorten it to ~28 characters"))
    for i, f in enumerate(lay.pack.flows, 1):
        if str(f.get("from")) in comps and str(f.get("from")) not in lay.nodes or \
                str(f.get("to")) in comps and str(f.get("to")) not in lay.nodes:
            out.append(Finding(WARNING, f"flow {i}", "is not drawn: one end is not on the diagram"))

    return sorted(out, key=lambda f: f.level != ERROR)
