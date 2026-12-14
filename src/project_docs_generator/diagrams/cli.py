"""pdiagram: architecture diagrams (draw.io + PNG).

    pdiagram new <project>               draft project-docs/diagrams/layout.yaml from the context
    pdiagram check <project>             is the layout consistent with the context?
    pdiagram build <project> [--open]    write diagrams/architecture.drawio + architecture.png
    pdiagram icons                       render every icon name to a PNG sheet

What is drawn (boxes, arrows, status) comes from project-docs/context/architecture.yaml;
how it is arranged (zones, columns, frames, story) comes from diagrams/layout.yaml.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from ..context.checks import ERROR, exit_code
from ..context.model import PackError, load_pack

OUTPUT = "architecture"   # diagrams/architecture.drawio / .png (Word documents and slides pick up the PNG)

DRAFT_ZONES = [  # (zone id, label, kinds), in left-to-right order
    ("callers", "Callers", {"client"}),
    ("edge", "Edge", {"gateway"}),
    ("compute", "Compute", {"service", "worker", "function", "job"}),
    ("ai", "AI", {"model"}),
    ("data", "Data and messaging", {"store", "queue", "pipeline"}),
    ("external", "External systems", {"external"}),
]


def draft(project: Path) -> str:
    pack = load_pack(project)
    zones: dict[str, list[str]] = {z: [] for z, _, _ in DRAFT_ZONES}
    for c in pack.components:
        kind = str(c.get("kind"))
        target = next((z for z, _, kinds in DRAFT_ZONES if kind in kinds), "compute")
        zones[target].append(str(c.get("id")))
    used = [(z, label) for z, label, _ in DRAFT_ZONES if zones[z]]
    # AI sits under compute in the same column to keep the drawing compact
    columns = []
    for z, _ in used:
        if z == "ai" and zones["compute"]:
            columns[-1].append("ai")
        else:
            columns.append([z])
    inside = [z for z, _ in used if z not in ("callers", "external")]
    names = {str(c.get("id")): str(c.get("name")) for c in pack.components}

    lines = [
        f"# Diagram layout for {pack.name}: HOW the diagram is arranged.",
        "# WHAT is drawn (boxes, arrows, status) comes from project-docs/context/architecture.yaml.",
        "# Draft written by `pdiagram new`; rearrange zones and steps, then `pdiagram build`.",
        "",
        f'title: "{pack.name} - architecture"',
        'subtitle: ""                       # one line under the title',
        "",
        "# Left to right. Each column is a list of zones stacked top to bottom.",
        "columns:",
        *[f"  - [{', '.join(col)}]" for col in columns],
        "",
        "# Zones group cards. `columns: 2` puts the cards side by side; `category` sets the colour.",
        "zones:",
    ]
    for z, label in used:
        lines.append(f"  {z}:")
        lines.append(f"    label: {label}")
        lines.append(f"    contains: [{', '.join(zones[z])}]")
    lines += [
        "",
        "# Frames are drawn around zones: aws (AWS account/cloud), vpc, region, account, group.",
        "frames:",
        (f"  - {{type: aws, label: AWS, around: [{', '.join(inside)}]}}" if inside else "  []"),
        "",
        "# The numbered story on the left. `flows` lists flow ids from architecture.yaml.",
        "# Group flows that belong together into one step; arrows show the step number.",
        "story:",
    ]
    for i, f in enumerate(pack.flows, 1):
        title = f"{names.get(str(f.get('from')), f.get('from'))} to {names.get(str(f.get('to')), f.get('to'))}"
        ref = f.get("id") or i   # flows without an id fall back to their position
        lines.append(f'  - {{title: "{title}", text: "{f.get("label", "")}", flows: [{ref}]}}')
    if not pack.flows:
        lines.append("  []")
    lines += [
        "",
        "# Red box: security that applies to the whole flow (authentication, encryption...).",
        "security: []",
        "",
        "# Amber box. Leave this line out to list the open questions from the log instead.",
        "# assumptions: []",
    ]
    return "\n".join(lines) + "\n"


def cmd_new(args) -> int:
    pack = load_pack(args.project)
    out = pack.folder("diagrams") / "layout.yaml"
    if out.exists() and not args.force:
        print(f"{out} already exists; use --force to overwrite.", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(draft(pack.root), encoding="utf-8")
    print(f"Created {out}")
    return 0


def _print(findings, label) -> None:
    for f in findings:
        print(f)
    errors = sum(f.level == ERROR for f in findings)
    print(f"{label}: {errors} errors, {len(findings) - errors} warnings")


def cmd_check(args) -> int:
    from .checks import check_layout
    from .layout import load_layout

    lay = load_layout(args.project)
    findings = check_layout(lay)
    _print(findings, lay.path.name)
    return exit_code(findings)


def cmd_build(args) -> int:
    from .checks import check_layout
    from ..drawing.drawio import export_png
    from .layout import load_layout
    from .render import build_drawing

    lay = load_layout(args.project)
    findings = check_layout(lay)
    if any(f.level == ERROR for f in findings) and not args.force:
        _print(findings, lay.path.name)
        print("Not built: fix the errors above (or use --force).", file=sys.stderr)
        return 1
    for f in findings:
        print(f)
    folder = lay.path.parent
    drawio = build_drawing(lay).save(folder / f"{OUTPUT}.drawio")
    print(f"Drawing: {drawio}")
    try:
        png = export_png(drawio, folder / f"{OUTPUT}.png")
        print(f"PNG: {png}")
    except RuntimeError as exc:
        print(f"PNG skipped: {exc}", file=sys.stderr)
        return 1
    if args.open and os.name == "nt":
        os.startfile(png)  # noqa: S606 - opens the PNG for the user
    return 0


def cmd_icons(args) -> int:
    from ..drawing.sheet import icon_sheet

    png = icon_sheet(args.output)
    print(f"Icon sheet: {png}")
    print("Use a name with `icon:` on a component in architecture.yaml to override the guess.")
    return 0


def main(argv: list[str] | None = None) -> int:
    from .layout import LayoutError

    parser = argparse.ArgumentParser(prog="pdiagram", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new", help="Draft diagrams/layout.yaml from the context")
    p.add_argument("project")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("check", help="Check the layout against the context")
    p.add_argument("project", help="Project folder (or the layout.yaml)")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("build", help="Write architecture.drawio and architecture.png in diagrams/")
    p.add_argument("project", help="Project folder (or the layout.yaml)")
    p.add_argument("--open", action="store_true", help="Open the PNG when done")
    p.add_argument("--force", action="store_true", help="Build even if check finds errors")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("icons", help="Render every icon name to a PNG sheet")
    p.add_argument("-o", "--output", help="Folder for icons.png (default: temp)")
    p.set_defaults(func=cmd_icons)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (PackError, LayoutError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
