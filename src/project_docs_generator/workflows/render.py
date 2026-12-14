"""Draw a workflow grid in the brand's colours and fonts.

Everything visual is decided here: lanes alternate white and the brand's panel colour, lane names
sit on the brand's dark colour, steps are outlined in the primary colour, decisions are filled with
the lightest stripe colour. AWS colours appear only inside AWS icons; business icons (email,
approve, clock...) use the primary colour.
"""

from __future__ import annotations

from html import escape

from ..brand import Brand, load_brand
from ..drawing.drawio import Drawing
from ..drawing.icons import CATEGORY_COLOR, ICONS, guess_icon, icon_style
from .layout import HEADER_W, LANE_H, MARGIN, Grid, compute
from .model import Workflow

ICON = 28


def _html(text: str) -> str:
    return escape(str(text)).replace("\n", "<br>")


def _anchor(prefix: str, side: str) -> str:
    x, y = {"R": (1, 0.5), "L": (0, 0.5), "T": (0.5, 0), "B": (0.5, 1)}[side]
    return f"{prefix}X={x};{prefix}Y={y};{prefix}Dx=0;{prefix}Dy=0;"


def step_icon(wf: Workflow, step: dict) -> str | None:
    """`icon:` on the step, else the icon of its `component:` from architecture.yaml."""
    if step.get("icon"):
        name = str(step["icon"])
        return name if name in ICONS else None
    if step.get("component"):
        comp = wf.component(str(step["component"]))
        name = guess_icon(comp) if comp else None
        return name if name in ICONS else None
    return None


def step_text(wf: Workflow, step: dict) -> str:
    if step.get("text"):
        return str(step["text"])
    comp = wf.component(str(step.get("component") or ""))
    return str(comp.get("name")) if comp else str(step.get("id"))


def build_drawing(grid: Grid, brand: Brand | None = None) -> Drawing:
    brand = brand or load_brand()
    c = brand.color
    wf = grid.wf
    heading, body = brand.font("heading"), brand.font("body")
    light_stripe = brand.stripes[0] if brand.stripes else c("panel")
    d = Drawing(wf.title, int(grid.width), int(grid.height))
    font = f"fontFamily={body};"

    # Title, summary and a short rule in the primary colour
    d.vertex(MARGIN, MARGIN - 6, grid.width - 2 * MARGIN, 34, _html(wf.title),
             f"text;html=1;align=left;verticalAlign=middle;fontSize=22;fontFamily={heading};"
             f"fontColor={c('text')};fontStyle={1 if brand.heading_bold else 0};")
    y = MARGIN + 30
    if wf.summary:
        d.vertex(MARGIN, y, grid.width - 2 * MARGIN, 22, _html(wf.summary),
                 f"text;html=1;align=left;verticalAlign=middle;fontSize=13;{font}fontColor={c('muted')};")
        y += 22
    d.vertex(MARGIN, y + 10, 56, 4, "", f"rounded=0;html=1;fillColor={c('primary')};strokeColor=none;")

    # Lanes: header on the dark colour, body alternating white / panel
    body_w = grid.width - 2 * MARGIN
    for i, lane in enumerate(wf.lanes):
        top = grid.lane_top(i)
        d.vertex(MARGIN, top, body_w, LANE_H, "",
                 f"rounded=0;html=1;fillColor={c('light') if i % 2 == 0 else c('panel')};"
                 f"strokeColor={c('line')};strokeWidth=1;")
        d.vertex(MARGIN, top, HEADER_W, LANE_H, "",
                 f"rounded=0;html=1;fillColor={c('dark')};strokeColor={c('line')};strokeWidth=1;")
        icon = str(lane.get("icon") or "")
        has_icon = icon in ICONS
        if has_icon:
            kind = ICONS[icon][0]
            color = light_stripe if kind != "res" else CATEGORY_COLOR[ICONS[icon][2]]
            d.vertex(MARGIN + 14, top + LANE_H / 2 - ICON / 2, ICON, ICON, "", icon_style(icon, color))
        d.vertex(MARGIN + (52 if has_icon else 14), top + 8, HEADER_W - (60 if has_icon else 24), LANE_H - 16,
                 f"<b>{_html(lane.get('name') or lane.get('id'))}</b>",
                 f"text;html=1;whiteSpace=wrap;align=left;verticalAlign=middle;fontSize=13;{font}"
                 f"fontColor={c('light')};")

    # Steps
    ids: dict[str, str] = {}
    steps = {str(s.get("id")): s for s in wf.steps}
    for sid, b in grid.boxes.items():
        s = steps[sid]
        kind = str(s.get("type") or "step")
        text = _html(step_text(wf, s))
        base = f"html=1;whiteSpace=wrap;fontSize=12;{font}fontColor={c('text')};strokeWidth=1.5;"
        if kind == "start":
            style = base + (f"rounded=1;arcSize=50;fillColor={c('primary')};strokeColor={c('primary')};"
                            f"fontColor={c('light')};fontStyle=1;")
        elif kind == "end":
            style = base + (f"rounded=1;arcSize=50;fillColor={c('dark')};strokeColor={c('dark')};"
                            f"fontColor={c('light')};fontStyle=1;")
        elif kind == "decision":
            style = base + f"rhombus;fillColor={light_stripe};strokeColor={c('primary')};fontSize=11;"
        elif kind == "wait":
            style = base + (f"shape=mxgraph.flowchart.delay;fillColor={c('panel')};strokeColor={c('muted')};"
                            "dashed=1;dashPattern=4 3;")
        elif kind == "document":
            style = base + f"shape=document;boundedLbl=1;size=0.18;fillColor={c('light')};strokeColor={c('muted')};"
        else:
            style = base + f"rounded=1;arcSize=12;fillColor={c('light')};strokeColor={c('primary')};"
        icon = step_icon(wf, s) if kind in ("step", "wait", "document") else None
        if icon:
            style += "align=left;spacingLeft=44;spacingRight=6;"
        ids[sid] = d.vertex(b.x, b.y, b.w, b.h, text, style)
        if icon:
            category = ICONS[icon][2]
            color = c("primary") if category == "business" else CATEGORY_COLOR[category]
            d.vertex(b.x + 9, b.cy - ICON / 2, ICON, ICON, "", icon_style(icon, color))

    # Arrows
    for r in grid.routes:
        e = r.edge
        style = (f"html=1;rounded=1;arcSize=12;edgeStyle=none;strokeColor={c('muted')};strokeWidth=1.5;"
                 f"endArrow=block;endFill=1;endSize=6;fontSize=11;fontStyle=1;{font}fontColor={c('primary')};"
                 f"labelBackgroundColor={c('light')};"
                 + _anchor("exit", r.exit) + _anchor("entry", r.entry))
        if e.loop:
            style += "dashed=1;dashPattern=6 4;"
        d.edge(ids[e.source], ids[e.target], _html(e.label), style, r.points or None,
               label_at=-0.6 if e.label else 0)
    return d


def draw(wf: Workflow, brand: Brand | None = None) -> Drawing:
    return build_drawing(compute(wf), brand)
