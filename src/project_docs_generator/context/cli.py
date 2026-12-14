"""pcontext: the project context every other tool builds from.

    <repo>/project-docs/
      context/project.yaml       what it is, where it stands now
      context/architecture.yaml  components, datasets, flows
      context/log.yaml           decisions, questions, todos
      context/notes/             raw inputs: meeting notes, emails, chats
      word/ diagrams/ workflows/ slides/    deliverables built from the context
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from importlib import resources
from pathlib import Path

from .checks import check_pack, exit_code
from .model import FILES, HOME, SUBFOLDERS, PackError, load_pack
from .report import summary


def _today(args: argparse.Namespace) -> date:
    return date.fromisoformat(args.today) if args.today else date.today()


def cmd_init(args: argparse.Namespace) -> int:
    home = Path(args.project_dir).resolve() / HOME
    ctx = home / "context"
    existing = [f"{f}.yaml" for f in FILES if (ctx / f"{f}.yaml").exists()]
    if existing and not args.force:
        print(f"{ctx} already has {', '.join(existing)}; use --force to overwrite.", file=sys.stderr)
        return 1
    (ctx / "notes").mkdir(parents=True, exist_ok=True)
    for name in SUBFOLDERS:
        (home / name).mkdir(exist_ok=True)
    templates = resources.files("project_docs_generator.context") / "templates"
    values = {"{project}": args.project, "{owner}": args.owner, "{today}": _today(args).isoformat()}
    for stem in FILES:
        text = (templates / f"{stem}.yaml").read_text(encoding="utf-8")
        for key, val in values.items():
            text = text.replace(key, val)
        (ctx / f"{stem}.yaml").write_text(text, encoding="utf-8")
    print(f"Created {home}")
    print("  context/  project.yaml, architecture.yaml, log.yaml, notes/")
    print("  " + "  ".join(f"{name}/" for name in SUBFOLDERS))
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    since = date.fromisoformat(args.since) if args.since else None
    print(summary(load_pack(args.project_dir), _today(args), since))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    pack = load_pack(args.project_dir)
    findings = check_pack(pack, _today(args))
    for f in findings:
        print(f)
    errors = sum(f.level == "error" for f in findings)
    print(f"{pack.name}: {errors} errors, {len(findings) - errors} warnings")
    return exit_code(findings)


def cmd_notes(args: argparse.Namespace) -> int:
    pack = load_pack(args.project_dir)
    notes = pack.notes()
    if not notes:
        print(f"No notes in {pack.notes_dir}")
        return 0
    counts: dict[str, int] = {}
    for item in pack.log():
        src = str(item.get("source") or "")
        counts[src] = counts.get(src, 0) + 1
    for note in notes:
        n = counts.get(note, 0)
        print(f"{note:<45} {f'{n} log items' if n else 'NOT PROCESSED'}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    from .export import to_xlsx

    pack = load_pack(args.project_dir)
    out = args.xlsx or str(pack.home / f"{'-'.join(pack.name.split())}-Log.xlsx")
    print(f"Excel log: {to_xlsx(pack, out, today=_today(args))}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pcontext", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--today", help=argparse.SUPPRESS)  # fixed date for tests
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="Create <project-dir>/context/")
    p.add_argument("project_dir")
    p.add_argument("--project", required=True, help="Project name")
    p.add_argument("--owner", required=True, help="Owning team or person")
    p.add_argument("--force", action="store_true", help="Overwrite existing files")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("summary", help="One screen: state, architecture, open todos/questions, recent decisions")
    p.add_argument("project_dir", nargs="?", default=".")
    p.add_argument("--since", help="Instead of open items, list every log item dated on/after YYYY-MM-DD")
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser("check", help="Validate the pack; warn when it is stale or notes are unprocessed")
    p.add_argument("project_dir", nargs="?", default=".")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("notes", help="List notes and whether they have been processed into the log")
    p.add_argument("project_dir", nargs="?", default=".")
    p.set_defaults(func=cmd_notes)

    p = sub.add_parser("export", help="One-sheet Excel of todos, questions and decisions to share (read-only)")
    p.add_argument("project_dir", nargs="?", default=".")
    p.add_argument("--xlsx", help="Output file (default: project-docs/<Project-Name>-Log.xlsx, overwritten each time)")
    p.set_defaults(func=cmd_export)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except PackError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
