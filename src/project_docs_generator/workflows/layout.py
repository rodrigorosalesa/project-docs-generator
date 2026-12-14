"""Place a workflow on a fixed grid: lanes are rows, steps fall into columns in order.

A step's column is one more than the furthest step it comes `after`; if its lane already has a
step in that column it moves right. Arrows only run through column gaps and lane boundaries,
never through a box, so every workflow is drawn the same way.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .model import Edge, Workflow, as_list, edges

# Grid (draw.io pixels)
MARGIN = 40
HEADER_W = 170          # lane name column
COL_W = 190             # column pitch: box + gap
BOX_W, BOX_H = 150, 64
LANE_H = 136
TITLE_H = 64            # title + summary band
SIZES = {               # type -> (width, height)
    "step": (BOX_W, BOX_H), "start": (BOX_W, 50), "end": (BOX_W, 50),
    "decision": (150, 92), "wait": (150, 56), "document": (150, 66),
}


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


@dataclass
class Route:
    edge: Edge
    exit: str                    # side of the source: R, L, T, B
    entry: str                   # side of the target
    points: list[tuple[float, float]] = field(default_factory=list)


@dataclass
class Grid:
    wf: Workflow
    col: dict[str, int]
    lane_of: dict[str, int]
    boxes: dict[str, Box]
    lane_names: list[str]
    columns: int
    width: float
    height: float
    top: float                   # y of the first lane
    routes: list[Route]
    problems: list[str] = field(default_factory=list)   # layout problems (cycles, unknown refs)

    def lane_top(self, i: int) -> float:
        return self.top + i * LANE_H

    def gap_after(self, c: int) -> float:
        """x in the middle of the gap right of column c (c = -1: left of the first column)."""
        return col_x(c) + BOX_W + (COL_W - BOX_W) / 2


def col_x(c: int) -> float:
    return MARGIN + HEADER_W + 30 + c * COL_W


def order(wf: Workflow, problems: list[str]) -> list[str]:
    """Steps in dependency order (`after` before the step), file order where free."""
    ids = [str(s.get("id")) for s in wf.steps]
    known = set(ids)
    preds = {sid: [a for a in as_list(s.get("after")) if a in known and a != sid]
             for sid, s in zip(ids, wf.steps)}
    done: list[str] = []
    placed: set[str] = set()
    remaining = list(dict.fromkeys(ids))
    while remaining:
        ready = [s for s in remaining if all(p in placed for p in preds[s])]
        if not ready:
            problems.append("steps form a cycle through `after`: " + ", ".join(remaining)
                            + " (use `next:` for a loop back)")
            ready = remaining[:1]
        s = ready[0]
        done.append(s)
        placed.add(s)
        remaining.remove(s)
    return done


def compute(wf: Workflow) -> Grid:
    problems: list[str] = []
    lane_ids = [str(lane.get("id")) for lane in wf.lanes]
    lane_index = {lid: i for i, lid in enumerate(lane_ids)}
    steps = {str(s.get("id")): s for s in wf.steps}

    col: dict[str, int] = {}
    lane_of: dict[str, int] = {}
    taken: set[tuple[int, int]] = set()
    for sid in order(wf, problems):
        s = steps[sid]
        lane = lane_index.get(str(s.get("lane")), 0)
        c = max((col[a] + 1 for a in as_list(s.get("after")) if a in col), default=0)
        while (lane, c) in taken:
            c += 1
        col[sid], lane_of[sid] = c, lane
        taken.add((lane, c))

    columns = max(col.values(), default=-1) + 1
    top = MARGIN + TITLE_H + (22 if wf.summary else 0)
    boxes = {}
    for sid, c in col.items():
        w, h = SIZES.get(str(steps[sid].get("type") or "step"), SIZES["step"])
        lt = top + lane_of[sid] * LANE_H
        boxes[sid] = Box(col_x(c) + (BOX_W - w) / 2, lt + (LANE_H - 18 - h) / 2, w, h)

    grid = Grid(wf, col, lane_of, boxes, [str(lane.get("name") or lane.get("id")) for lane in wf.lanes],
                columns, col_x(max(columns, 1) - 1) + BOX_W + 30 + MARGIN,
                top + max(len(lane_ids), 1) * LANE_H + MARGIN, top, [], problems)
    grid.routes = _routes(grid, taken)
    return grid


def _free(taken: set[tuple[int, int]], lane: int, cols) -> bool:
    return all((lane, c) not in taken for c in cols)


def _routes(g: Grid, taken: set[tuple[int, int]]) -> list[Route]:
    out: list[Route] = []
    boundary_use: dict[float, int] = defaultdict(int)   # spread arrows that share a lane boundary
    loop_use: dict[int, int] = defaultdict(int)
    types = {str(s.get("id")): str(s.get("type") or "step") for s in g.wf.steps}

    for e in edges(g.wf):
        if e.source not in g.boxes or e.target not in g.boxes or e.source == e.target:
            continue
        a, b = g.boxes[e.source], g.boxes[e.target]
        ca, cb = g.col[e.source], g.col[e.target]
        la, lb = g.lane_of[e.source], g.lane_of[e.target]

        if e.loop or cb <= ca:
            # Loop back: down to a channel under the lower lane, along it, up into the target
            low = max(la, lb)
            k = loop_use[low]
            loop_use[low] += 1
            y = g.lane_top(low) + LANE_H - 12 - 6 * k
            out.append(Route(e, "B", "B", [(a.cx, y), (b.cx, y)]))
            continue

        between = range(ca + 1, cb)
        if la == lb:
            if _free(taken, la, between):
                out.append(Route(e, "R", "L"))
            else:
                out.append(_boundary(g, e, a, b, ca, cb, la, lb, boundary_use))
            continue

        down = lb > la
        lanes_between = range(min(la, lb) + 1, max(la, lb))
        if types.get(e.source) == "decision" and all((lane, ca) not in taken for lane in lanes_between) \
                and _free(taken, lb, range(ca, cb)):
            # From a decision: straight down (or up) out of the diamond, then across
            out.append(Route(e, "B" if down else "T", "L", [(a.cx, b.cy)]))
        elif _free(taken, la, between):
            gx = g.gap_after(cb - 1)
            out.append(Route(e, "R", "L", [(gx, a.cy), (gx, b.cy)]))
        elif _free(taken, lb, between):
            gx = g.gap_after(ca)
            out.append(Route(e, "R", "L", [(gx, a.cy), (gx, b.cy)]))
        else:
            out.append(_boundary(g, e, a, b, ca, cb, la, lb, boundary_use))
    return out


def _boundary(g: Grid, e: Edge, a: Box, b: Box, ca: int, cb: int, la: int, lb: int,
              use: dict[float, int]) -> Route:
    """Out to the gap, along the lane boundary (where there are never boxes), in from the gap."""
    if lb > la or (lb == la and la < len(g.lane_names) - 1):
        y = g.lane_top(la + 1)
    else:
        y = g.lane_top(la)
    k = use[y]
    use[y] += 1
    y += -5 + 6 * k
    g1, g2 = g.gap_after(ca), g.gap_after(cb - 1)
    return Route(e, "R", "L", [(g1, a.cy), (g1, y), (g2, y), (g2, b.cy)])
