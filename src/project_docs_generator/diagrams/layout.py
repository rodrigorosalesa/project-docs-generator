"""layout.yaml: HOW the diagram is drawn. WHAT is drawn comes from context/architecture.yaml.

    title: Notify Service - architecture
    subtitle: How an email request travels from a client app to SES
    columns:                       # left to right; each column = zones stacked top to bottom
      - [callers]
      - [edge]
      - [compute]
      - [data, monitoring]
    zones:
      callers: {label: Callers, contains: [client]}
      compute: {label: ECS on Fargate, contains: [api, worker], columns: 1}
    frames:                        # drawn around zones: aws, vpc, region, account, group
      - {type: aws, label: AWS account, around: [edge, compute, data, monitoring]}
    story:                         # left panel; flows = flow ids from architecture.yaml
      - {title: Request, text: "...", flows: [request, forward]}
    security: ["..."]              # optional red box
    assumptions: ["..."]           # optional amber box (default: open questions from the log)

Everything is placed on a grid automatically: same-size cards, aligned zones, frames
sized around their zones. No coordinates to maintain.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..context.model import Pack, PackError, find_context_dir, load_pack
from ..drawing.icons import CATEGORY_COLOR, category_of, guess_icon

NODE_W, NODE_H = 224, 64
ZONE_PAD_X, ZONE_PAD_TOP, ZONE_PAD_BOTTOM = 20, 42, 20
NODE_GAP = 20
ZONE_GAP_Y = 40
PANEL_X, PANEL_W = 20, 340
TOP = 100                      # below the title and subtitle
FRAME_PAD, FRAME_LABEL = 24, 30
FRAME_TYPES = ("aws", "vpc", "region", "account", "group")
GRID = 10


def snap(v: float) -> float:
    return round(v / GRID) * GRID


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def overlaps(self, other: "Box") -> bool:
        return not (self.right <= other.x or other.right <= self.x or self.bottom <= other.y or other.bottom <= self.y)


@dataclass
class Zone:
    id: str
    label: str
    members: list[str]
    category: str
    cols: int
    column: int = 0
    box: Box = field(default_factory=lambda: Box(0, 0, 0, 0))


@dataclass
class Frame:
    type: str
    label: str
    zones: list[str]
    depth: int = 0
    box: Box = field(default_factory=lambda: Box(0, 0, 0, 0))


@dataclass
class Layout:
    path: Path
    raw: dict[str, Any]
    pack: Pack
    zones: dict[str, Zone]
    columns: list[list[str]]
    frames: list[Frame]
    nodes: dict[str, Box]             # component id -> card
    node_zone: dict[str, str]
    col_gaps: list[float]             # x of the free channel right of each column
    top: float                        # y of the channel above all zones
    width: float = 0
    height: float = 0

    @property
    def components(self) -> dict[str, dict]:
        return {str(c.get("id")): c for c in self.pack.components}

    def node_column(self, cid: str) -> int:
        return self.zones[self.node_zone[cid]].column

    @property
    def title(self) -> str:
        return str(self.raw.get("title") or f"{self.pack.name} - architecture")

    @property
    def subtitle(self) -> str:
        return str(self.raw.get("subtitle") or "")


class LayoutError(Exception):
    pass


def layout_path(target: str | Path) -> Path:
    """Accepts the repo, project-docs/, diagrams/ or the layout.yaml itself."""
    p = Path(target).resolve()
    if p.is_file():
        return p
    for candidate in (p / "project-docs" / "diagrams" / "layout.yaml", p / "diagrams" / "layout.yaml",
                      p / "layout.yaml"):
        if candidate.is_file():
            return candidate
    raise LayoutError(f"No diagrams/layout.yaml found for {p}. Create one with `pdiagram new`.")


def _pack_for(path: Path) -> Pack:
    for folder in [path.parent, *path.parents]:
        try:
            return load_pack(find_context_dir(folder))
        except PackError:
            continue
    raise LayoutError(f"No project-docs/context/ found above {path}")


def read_layout(target: str | Path) -> tuple[Path, dict[str, Any], Pack]:
    path = layout_path(target)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise LayoutError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise LayoutError(f"{path.name} must be a mapping")
    return path, raw, _pack_for(path)


def compute(path: Path, raw: dict[str, Any], pack: Pack) -> Layout:
    """Place zones, cards and frames. Unknown ids are skipped here; `check` reports them."""
    comps = {str(c.get("id")): c for c in pack.components}
    columns = [[str(z) for z in col] for col in (raw.get("columns") or []) if isinstance(col, list)]

    zones: dict[str, Zone] = {}
    for zid, spec in (raw.get("zones") or {}).items():
        spec = spec or {}
        members = [str(m) for m in spec.get("contains") or [] if str(m) in comps]
        first = comps[members[0]] if members else {}
        category = spec.get("category") if spec.get("category") in CATEGORY_COLOR else \
            category_of(first, guess_icon(first)) if first else "external"
        cols = max(1, int(spec.get("columns", 1 if len(members) <= 4 else 2)))
        zones[str(zid)] = Zone(str(zid), str(spec.get("label", zid)), members, category, cols)

    frames = []
    for f in raw.get("frames") or []:
        if isinstance(f, dict):
            frames.append(Frame(str(f.get("type", "group")), str(f.get("label", "")),
                                [str(z) for z in f.get("around") or [] if str(z) in zones]))
    for f in frames:  # depth = how many other frames sit inside this one
        f.depth = sum(1 for g in frames if g is not f and set(g.zones) < set(f.zones))
    max_depth = max((f.depth for f in frames), default=-1) + 1
    max_pad = FRAME_PAD * max_depth
    col_gap = max(110, 2 * max_pad + 60)

    # room above the zones for frame labels plus a channel for arrows that skip columns
    y0 = snap(TOP + max_pad + (FRAME_LABEL if frames else 0) + 30)
    x = snap(PANEL_X + PANEL_W + 60 + max_pad)
    nodes: dict[str, Box] = {}
    node_zone: dict[str, str] = {}
    col_gaps: list[float] = []
    bottom = y0
    for ci, col in enumerate(columns):
        col_zones = [zones[z] for z in col if z in zones]
        width = max((z.cols * NODE_W + (z.cols - 1) * NODE_GAP + 2 * ZONE_PAD_X for z in col_zones),
                    default=NODE_W + 2 * ZONE_PAD_X)
        y = y0
        for z in col_zones:
            rows = max(1, -(-len(z.members) // z.cols))
            h = ZONE_PAD_TOP + rows * NODE_H + (rows - 1) * NODE_GAP + ZONE_PAD_BOTTOM
            z.column = ci
            z.box = Box(x, y, width, h)
            used = z.cols * NODE_W + (z.cols - 1) * NODE_GAP
            nx0 = snap(x + (width - used) / 2)
            for i, cid in enumerate(z.members):
                r, c = divmod(i, z.cols)
                nodes[cid] = Box(nx0 + c * (NODE_W + NODE_GAP), y + ZONE_PAD_TOP + r * (NODE_H + NODE_GAP),
                                 NODE_W, NODE_H)
                node_zone[cid] = z.id
            y = snap(y + h + ZONE_GAP_Y)
        bottom = max(bottom, y - ZONE_GAP_Y)
        col_gaps.append(x + width + col_gap / 2)
        x = snap(x + width + col_gap)

    for f in frames:
        boxes = [zones[z].box for z in f.zones]
        if not boxes:
            continue
        pad = FRAME_PAD * (f.depth + 1)
        left, top = min(b.x for b in boxes), min(b.y for b in boxes)
        right, low = max(b.right for b in boxes), max(b.bottom for b in boxes)
        f.box = Box(left - pad, top - pad - FRAME_LABEL, right - left + 2 * pad, low - top + 2 * pad + FRAME_LABEL)

    content_right = max([z.box.right for z in zones.values()] + [f.box.right for f in frames] + [900])
    lay = Layout(path, raw, pack, zones, columns, frames, nodes, node_zone, col_gaps,
                 top=y0 - 16)
    lay.width = snap(content_right + 40)
    lay.height = snap(max(bottom + max_pad + 20, *(f.box.bottom for f in frames), 400) + 70)
    return lay


def load_layout(target: str | Path) -> Layout:
    path, raw, pack = read_layout(target)
    return compute(path, raw, pack)
