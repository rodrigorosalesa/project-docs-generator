"""pslides: branded PowerPoint decks.

    pslides types                          slide types, their fields, and context sources
    pslides new <project> [-o FILE]        status deck that fills itself from the context
    pslides check <deck.yaml>              is it valid and will it fit?
    pslides build <deck.yaml> [--preview]  write the .pptx next to the deck file
    pslides template [--preview]           regenerate the template + catalog of every slide type
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from ..brand import load_brand
from ..context.checks import ERROR, exit_code
from ..context.model import PackError, load_pack
from .slides_types import TYPES
from .sources import SOURCES
from .template import LAYOUT_NAMES, build_template


def _cmd_types(_: argparse.Namespace) -> int:
    for name, module in TYPES.items():
        print(f"{name:<10} [{module.LAYOUT} layout] {module.DESCRIPTION}")
        for fld, rule in module.FIELDS.items():
            print(f"{'':<12}{fld}: {rule}")
    print("\nContext sources (`context: <name>` on a slide):")
    for name, (fn, kind) in SOURCES.items():
        print(f"  {name:<15} fills a '{kind}' slide")
    return 0


def scaffold(project: Path, today: date) -> str:
    from .sources import DIAGRAM

    pack = load_pack(project)
    has_plan = (pack.folder("word") / "product_plan.yaml").is_file()
    has_diagram = (pack.home / DIAGRAM).is_file()
    lines = [
        f"# Status deck for {pack.name}.",
        "# Slides with `context:` fill themselves from project-docs/context/; anything you write on",
        "# a slide overrides the filled value. Add, remove or reorder slides freely.",
        "# Slide types and fields: `pslides types`.  Build: `pslides build <this file> --preview`",
        "",
        "deck:",
        f'  title: "{pack.name} - status {today:%d %b %Y}"',
        f"  since: {today - timedelta(days=14)}      # 'Done' and decisions since this date",
        "",
        "slides:",
        "  - {type: title, context: project, subtitle: Status update}",
        "  - {type: stats, title: At a glance, context: stats}",
        "  - {type: status, title: Where we are, context: log}",
        "",
        "  # Architecture",
        ("  - {type: showcase, title: Architecture, context: architecture}" if has_diagram else
         "  # - {type: showcase, title: Architecture, context: architecture}   "
         "# once pdiagram has drawn project-docs/diagrams/architecture.png"),
        "  - {type: flow, title: How it works, context: flows}",
        "  - {type: table, title: Components in detail, context: component_table}",
        "",
    ]
    wf_dir = pack.folder("workflows")
    workflows = sorted(wf_dir.glob("*.yaml")) if wf_dir.is_dir() else []
    if workflows:
        lines.append("  # Workflows (pworkflow): title and caption come from each workflow")
        for wf in workflows:
            if wf.with_suffix(".png").is_file():
                lines.append(f"  - {{type: workflow, workflow: {wf.stem}}}")
            else:
                lines.append(f"  # - {{type: workflow, workflow: {wf.stem}}}   # once `pworkflow build {wf.stem}` has drawn it")
        lines.append("")
    lines.append("  # Status")
    if has_plan:
        lines.append("  - {type: table, title: Go-live criteria, context: go_live}")
    lines += [
        "  - {type: table, title: Open questions, context: open_questions}",
        "  - {type: table, title: Recent decisions, context: decisions}",
        "  # Timeline: add a milestone slide by hand when dates are known, e.g.",
        "  # - type: milestone",
        "  #   title: Timeline",
        f"  #   today: {today}",
        "  #   lanes:",
        "  #     - {name: Build, items: [{label: API, start: 2026-11-01, end: 2026-11-20, status: done}]}",
        "  - {type: closing}",
    ]
    return "\n".join(lines) + "\n"


def _cmd_new(args: argparse.Namespace) -> int:
    today = date.today()
    pack = load_pack(args.project)
    out = Path(args.output) if args.output else pack.folder("slides") / f"status-{today}.yaml"
    if out.exists() and not args.force:
        print(f"{out} already exists; use --force to overwrite.", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(scaffold(pack.root, today), encoding="utf-8")
    print(f"Created {out}")
    return 0


def _print(findings, label: str) -> None:
    for f in findings:
        print(f)
    errors = sum(f.level == ERROR for f in findings)
    print(f"{label}: {errors} errors, {len(findings) - errors} warnings")


def _cmd_check(args: argparse.Namespace) -> int:
    from .deckfile import check_deck, load_deck

    deck = load_deck(args.deck)
    findings = check_deck(deck)
    _print(findings, deck.path.name)
    return exit_code(findings)


def _cmd_build(args: argparse.Namespace) -> int:
    from .deckfile import build_deck, check_deck, load_deck
    from .preview import export_pngs

    deck = load_deck(args.deck)
    findings = check_deck(deck)
    if any(f.level == ERROR for f in findings) and not args.force:
        _print(findings, deck.path.name)
        print("Not built: fix the errors above (or use --force).", file=sys.stderr)
        return 1
    for f in findings:
        print(f)
    out = build_deck(deck, args.output)
    print(f"Deck: {out}")
    if args.preview:
        pngs = export_pngs(out)
        print(f"Preview PNGs: {pngs[0].parent}" if pngs else "Preview skipped: PowerPoint is not available.")
    return 0


def _cmd_template(args: argparse.Namespace) -> int:
    from .deck import build_catalog
    from .preview import export_pngs

    brand = load_brand()
    path = build_template(args.output, brand)
    print(f"Template written: {path}")
    print(f"Layouts: {', '.join(LAYOUT_NAMES)}")
    catalog = Path(args.catalog or Path(path).with_name("slide-types.pptx"))
    build_catalog(catalog, brand)
    print(f"Catalog deck (one slide per type): {catalog}")
    if args.preview:
        pngs = export_pngs(catalog)
        print(f"Preview PNGs: {pngs[0].parent}" if pngs else "Preview skipped: PowerPoint is not available.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pslides", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("types", help="Slide types, fields and context sources").set_defaults(func=_cmd_types)

    p = sub.add_parser("new", help="Create a status deck file that fills itself from the context")
    p.add_argument("project", help="Project folder (has project-docs/)")
    p.add_argument("-o", "--output", help="Deck file (default: project-docs/slides/status-<date>.yaml)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=_cmd_new)

    p = sub.add_parser("check", help="Check a deck file")
    p.add_argument("deck")
    p.set_defaults(func=_cmd_check)

    p = sub.add_parser("build", help="Build the .pptx (next to the deck file)")
    p.add_argument("deck")
    p.add_argument("-o", "--output")
    p.add_argument("--preview", action="store_true", help="Also render PNGs via PowerPoint")
    p.add_argument("--force", action="store_true", help="Build even if check finds errors")
    p.set_defaults(func=_cmd_build)

    p = sub.add_parser("template", help="Regenerate the branded template and the slide-type catalog")
    p.add_argument("-o", "--output", help="Where to write the template (default: brand assets folder)")
    p.add_argument("--catalog", help="Where to write the catalog deck (default: next to the template)")
    p.add_argument("--preview", action="store_true", help="Render the catalog to PNGs via PowerPoint")
    p.set_defaults(func=_cmd_template)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except PackError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # DeckError and friends: show the message, not a traceback
        if type(exc).__name__ == "DeckError":
            print(f"error: {exc}", file=sys.stderr)
            return 1
        raise


if __name__ == "__main__":
    sys.exit(main())
