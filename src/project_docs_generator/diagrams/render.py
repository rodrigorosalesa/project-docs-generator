"""Turn a computed Layout into a draw.io drawing in the standard diagram style."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from html import escape

from ..drawing.drawio import Drawing
from ..drawing.icons import CATEGORY_COLOR, ICONS, category_of, chip_text, guess_icon, icon_style, tint
from .layout import NODE_H, PANEL_W, PANEL_X, TOP, Box, Layout

INK, GREY, LINE = "#232F3E", "#5F6B7A", "#D5DBE1"
SECURITY = ("#DD344C", "#FDF0F2")
ASSUME = ("#B7791F", "#FFF8E6")
DASH = {"built": "", "in_progress": "dashed=1;dashPattern=8 4;", "planned": "dashed=1;dashPattern=2 4;"}
FRAME_STYLE = {
    "aws": ("group_aws_cloud_alt", INK, False),
    "account": ("group_account", "#E7157B", False),
    "region": ("group_region", "#00A4A6", True),
    "vpc": ("group_vpc2", "#7AA116", False),
}


@dataclass
class Step:
    title: str
    text: str
    flows: list[int]          # 1-based flow positions (resolved from names or numbers)
    color: str


def flow_refs(flows: list[dict]) -> dict[str, int]:
    """How a story may refer to a flow: by its `id` (preferred) or its position ("3")."""
    refs = {str(i): i for i in range(1, len(flows) + 1)}
    refs.update({str(f["id"]): i for i, f in enumerate(flows, 1) if f.get("id")})
    return refs


def resolve_flow(ref, refs: dict[str, int]) -> int | None:
    return refs.get(str(ref).strip())


def _status(item: dict) -> str:
    s = str(item.get("status", "built"))
    return s if s in DASH else "built"


def steps(lay: Layout) -> list[Step]:
    comps = lay.components
    flows = lay.pack.flows

    def color_of_flow(n: int) -> str:
        if 1 <= n <= len(flows):
            src = comps.get(str(flows[n - 1].get("from")), {})
            return CATEGORY_COLOR[category_of(src, guess_icon(src))]
        return INK

    story = lay.raw.get("story")
    if story:
        refs = flow_refs(flows)
        out = []
        for s in story:
            if isinstance(s, dict):
                nums = [n for n in (resolve_flow(r, refs) for r in s.get("flows") or []) if n is not None]
                out.append(Step(str(s.get("title", "")), str(s.get("text", "")), nums,
                                color_of_flow(nums[0]) if nums else INK))
        return out
    names = {cid: str(c.get("name", cid)) for cid, c in comps.items()}
    return [Step(f"{names.get(str(f.get('from')), f.get('from'))} → {names.get(str(f.get('to')), f.get('to'))}",
                 str(f.get("label", "")), [i], color_of_flow(i)) for i, f in enumerate(flows, 1)]


def flow_step(lay: Layout) -> dict[int, int]:
    """flow number -> step number."""
    out: dict[int, int] = {}
    for k, s in enumerate(steps(lay), 1):
        for n in s.flows:
            out.setdefault(n, k)
    return out


def _lines(text: str, per_line: int) -> int:
    return sum(max(1, math.ceil(len(part) / per_line)) for part in str(text).split("\n")) if text else 0


def _html(text: str) -> str:
    return escape(str(text)).replace("\n", "<br>")


# --- story panel ---------------------------------------------------------------------

def _panel(d: Drawing, lay: Layout, bottom_min: float) -> float:
    x, w = PANEL_X, PANEL_W
    y = TOP
    items: list[tuple[str, tuple]] = []
    header_h = 40
    items.append(("header", (y, header_h)))
    y += header_h + 10
    for k, s in enumerate(steps(lay), 1):
        h = max(48, 14 + 15 * _lines(s.title, 44) + 14 * _lines(s.text, 49) + 8)
        items.append(("step", (y, h, k, s)))
        y += h + 8
    security = [str(v) for v in lay.raw.get("security") or []]
    if "assumptions" in lay.raw:
        assumptions = [str(v) for v in lay.raw.get("assumptions") or []]
    else:
        assumptions = [str(q.get("text")) for q in lay.pack.open_items("question")]
    for title, lines_, colors in (("Security (applies throughout)", security, SECURITY),
                                   ("Assumptions to confirm", assumptions, ASSUME)):
        if lines_:
            h = 28 + sum(14 * _lines("• " + t, 53) for t in lines_) + 8
            items.append(("box", (y, h, title, lines_, colors)))
            y += h + 8

    panel_bottom = max(y + 6, bottom_min)
    d.vertex(x - 8, TOP - 8, w + 16, panel_bottom - TOP + 8, "",
             f"rounded=0;html=1;fillColor=#FFFFFF;strokeColor={LINE};strokeWidth=1;")
    for kind, data in items:
        if kind == "header":
            yy, h = data
            title = str(lay.raw.get("story_title") or "How it works")
            d.vertex(x, yy, w, h, f"<b>{_html(title)}</b>",
                     f"rounded=1;arcSize=8;html=1;fillColor={INK};strokeColor=none;fontColor=#FFFFFF;fontSize=13;")
        elif kind == "step":
            yy, h, k, s = data
            d.vertex(x, yy, w, h, "", f"rounded=1;arcSize=6;html=1;fillColor=#FFFFFF;strokeColor={s.color};strokeWidth=1.2;")
            d.vertex(x + 12, yy + h / 2 - 14, 28, 28, f"<b>{k}</b>",
                     f"ellipse;html=1;fillColor={s.color};strokeColor=none;fontColor=#FFFFFF;fontSize=12;")
            body = f"<b><font color='{s.color}'>{_html(s.title)}</font></b>"
            if s.text:
                body += f"<br>{_html(s.text)}"
            d.vertex(x + 50, yy + 6, w - 60, h - 12, body,
                     f"text;html=1;whiteSpace=wrap;align=left;verticalAlign=middle;fontSize=11;fontColor={INK};")
        else:
            yy, h, title, lines_, (stroke, fill) = data
            body = f"<b><font color='{stroke}'>{_html(title)}</font></b><br>" + "<br>".join(
                "• " + _html(t) for t in lines_)
            d.vertex(x, yy, w, h, body,
                     f"rounded=1;arcSize=4;html=1;whiteSpace=wrap;align=left;verticalAlign=top;spacingLeft=10;"
                     f"spacingTop=6;fillColor={fill};strokeColor={stroke};fontSize=10.5;fontColor={INK};")
    return panel_bottom


# --- routing ---------------------------------------------------------------------------

def _plan_routes(lay: Layout) -> list[dict]:
    """Decide sides and waypoints for every flow whose ends are on the diagram."""
    routes = []
    long_count = 0
    for n, f in enumerate(lay.pack.flows, 1):
        a, b = str(f.get("from")), str(f.get("to"))
        if a not in lay.nodes or b not in lay.nodes or a == b:
            continue
        ca, cb = lay.node_column(a), lay.node_column(b)
        ba, bb = lay.nodes[a], lay.nodes[b]
        r = {"n": n, "flow": f, "a": a, "b": b, "via": None}
        if cb == ca + 1:
            r.update(out="R", inn="L")
        elif cb == ca - 1:
            r.update(out="L", inn="R")
        elif cb == ca:
            between = [o for o, box in lay.nodes.items() if o not in (a, b) and lay.node_column(o) == ca
                       and box.x < max(ba.right, bb.right) and box.right > min(ba.x, bb.x)
                       and min(ba.y, bb.y) < box.y < max(ba.y, bb.y)]
            if abs(ba.x - bb.x) < 1 and not between:
                r.update(out="B", inn="T") if bb.y > ba.y else r.update(out="T", inn="B")
            else:
                r.update(out="R", inn="R", via="side")
        else:
            r.update(out="R" if cb > ca else "L", inn="L" if cb > ca else "R", via="channel", lane=long_count)
            long_count += 1
        routes.append(r)

    # Spread ports evenly along each side, ordered by where the other end is
    by_side: dict[tuple[str, str], list[tuple[float, dict, str]]] = defaultdict(list)
    for r in routes:
        other_b, other_a = lay.nodes[r["b"]], lay.nodes[r["a"]]
        key_a = other_b.cy if r["out"] in "LR" else other_b.cx
        key_b = other_a.cy if r["inn"] in "LR" else other_a.cx
        by_side[(r["a"], r["out"])].append((key_a, r, "exit"))
        by_side[(r["b"], r["inn"])].append((key_b, r, "entry"))
    for (_, _), lst in by_side.items():
        lst.sort(key=lambda t: t[0])
        for k, (_, r, which) in enumerate(lst):
            r[which] = (k + 1) / (len(lst) + 1)
    return routes


def _port(box: Box, side: str, frac: float) -> tuple[float, float]:
    """Point on a card's side where an arrow leaves or arrives."""
    if side == "R":
        return box.right, box.y + box.h * frac
    if side == "L":
        return box.x, box.y + box.h * frac
    if side == "T":
        return box.x + box.w * frac, box.y
    return box.x + box.w * frac, box.bottom


def _anchor(prefix: str, side: str, frac: float) -> str:
    if side in "LR":
        return f"{prefix}X={1 if side == 'R' else 0};{prefix}Y={frac:.3f};{prefix}Dx=0;{prefix}Dy=0;"
    return f"{prefix}X={frac:.3f};{prefix}Y={1 if side == 'B' else 0};{prefix}Dx=0;{prefix}Dy=0;"


# --- main ------------------------------------------------------------------------------

def build_drawing(lay: Layout) -> Drawing:
    comps = lay.components
    d = Drawing(lay.title, int(lay.width), int(lay.height))

    # Title
    d.vertex(PANEL_X, 18, 1400, 32, f"<b>{_html(lay.title)}</b>",
             f"text;html=1;align=left;verticalAlign=middle;fontSize=20;fontColor={INK};")
    if lay.subtitle:
        d.vertex(PANEL_X, 50, 1400, 22, _html(lay.subtitle),
                 f"text;html=1;align=left;verticalAlign=middle;fontSize=12;fontStyle=2;fontColor={GREY};")

    # Frames, outermost first so inner ones draw on top
    for f in sorted(lay.frames, key=lambda f: -f.depth):
        if not f.zones:
            continue
        b = f.box
        if f.type in FRAME_STYLE:
            gr, color, dashed = FRAME_STYLE[f.type]
            style = (f"shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.{gr};html=1;whiteSpace=wrap;fontSize=12;"
                     f"fontStyle=1;container=0;collapsible=0;strokeColor={color};fillColor=none;verticalAlign=top;"
                     f"align=left;spacingLeft=32;spacingTop=2;fontColor={color};dashed={1 if dashed else 0};"
                     "strokeWidth=1.2;")
        else:
            style = (f"rounded=1;arcSize=2;html=1;fillColor=none;strokeColor={GREY};dashed=1;dashPattern=6 4;"
                     f"verticalAlign=top;align=left;spacingLeft=12;spacingTop=6;fontStyle=1;fontColor={GREY};")
        d.vertex(b.x, b.y, b.w, b.h, _html(f.label), style)

    # Zones
    for z in lay.zones.values():
        if not z.members:
            continue
        color = CATEGORY_COLOR[z.category]
        b = z.box
        d.vertex(b.x, b.y, b.w, b.h, _html(z.label),
                 f"rounded=1;arcSize=3;html=1;fillColor={tint(color)};strokeColor={color};strokeWidth=1.2;"
                 f"dashed=1;dashPattern=6 4;verticalAlign=top;align=left;spacingLeft=12;spacingTop=8;"
                 f"fontStyle=1;fontSize=12;fontColor={color};")

    # Cards
    ids: dict[str, str] = {}
    for cid, b in lay.nodes.items():
        c = comps[cid]
        icon = guess_icon(c)
        if icon not in ICONS:
            icon = None
        color = CATEGORY_COLOR[category_of(c, icon)]
        sub = str(c.get("runs_on") or c.get("description") or "")
        if len(sub) > 42:
            sub = sub[:41] + "…"
        value = f"<b>{_html(c.get('name', cid))}</b>"
        if sub:
            value += f"<br><font style='font-size:10px' color='{GREY}'>{_html(sub)}</font>"
        ids[cid] = d.vertex(b.x, b.y, b.w, b.h, value,
                            f"rounded=1;arcSize=10;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor={color};"
                            f"strokeWidth=1.5;align=left;verticalAlign=middle;spacingLeft=62;spacingRight=8;"
                            f"fontSize=12;fontColor={INK};{DASH[_status(c)]}")
        if icon:
            d.vertex(b.x + 13, b.y + (NODE_H - 38) / 2, 38, 38, "", icon_style(icon, color))
        else:
            d.vertex(b.x + 10, b.y + (NODE_H - 22) / 2, 44, 22, f"<b>{_html(chip_text(c))}</b>",
                     f"rounded=1;arcSize=20;html=1;fillColor={INK};strokeColor=none;fontColor=#FFFFFF;fontSize=9;")

    # Arrows
    step_of = flow_step(lay)
    for r in _plan_routes(lay):
        f = r["flow"]
        src = comps[r["a"]]
        color = CATEGORY_COLOR[category_of(src, guess_icon(src))]
        label = str(step_of.get(r["n"], ""))
        style = (f"html=1;rounded=1;arcSize=10;strokeColor={color};strokeWidth=1.5;endArrow=blockThin;endFill=1;"
                 f"endSize=6;fontSize=12;fontStyle=1;fontColor={color};labelBackgroundColor=#FFFFFF;"
                 f"labelBorderColor={color};spacingLeft=4;spacingRight=4;spacingTop=1;spacingBottom=1;"
                 + DASH[_status(f)]
                 + _anchor("exit", r["out"], r["exit"]) + _anchor("entry", r["inn"], r["entry"]))
        points = None
        ba, bb = lay.nodes[r["a"]], lay.nodes[r["b"]]
        _, ay = _port(ba, r["out"], r["exit"])
        _, by = _port(bb, r["inn"], r["entry"])
        if r["via"] == "channel":
            ca, cb = lay.node_column(r["a"]), lay.node_column(r["b"])
            gx_a = lay.col_gaps[ca] if cb > ca else lay.col_gaps[ca - 1]
            gx_b = lay.col_gaps[cb - 1] if cb > ca else lay.col_gaps[cb]
            cy = lay.top - 6 * r["lane"]
            points = [(gx_a, ay), (gx_a, cy), (gx_b, cy), (gx_b, by)]
            style = "edgeStyle=none;" + style
        elif r["via"] == "side":
            gx = lay.col_gaps[lay.node_column(r["a"])] - 30
            points = [(gx, ay), (gx, by)]
            style = "edgeStyle=none;" + style
        else:
            style = "edgeStyle=orthogonalEdgeStyle;orthogonalLoop=1;jettySize=auto;" + style
        # Number near the start of the arrow: arrows leaving one card never stack their labels
        label_at = -0.8 if r["via"] == "channel" else (-0.5 if r["out"] in "LR" else 0)
        d.edge(ids[r["a"]], ids[r["b"]], label, style, points, label_at)

    # Story panel (left), sized to at least the diagram height
    panel_bottom = _panel(d, lay, lay.height - 90)
    d.height = int(max(lay.height, panel_bottom + 70))

    # Legend, bottom right
    lx, ly = lay.width - 3 * 120 - 20, d.height - 52
    for k, (label, status) in enumerate((("Built", "built"), ("In progress", "in_progress"),
                                         ("Planned", "planned"))):
        d.vertex(lx + k * 120, ly, 108, 30, label,
                 f"rounded=0;html=1;fillColor=#FFFFFF;strokeColor={INK};strokeWidth=1.2;fontSize=10;"
                 f"fontColor={INK};{DASH[status]}")
    return d
