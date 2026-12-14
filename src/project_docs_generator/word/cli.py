"""pword: branded Word documents built from a project's context.

    pword types                                  list document types
    pword show <type>                            sections, and what is filled automatically
    pword new <type> <project> [-o FILE]         create project-docs/word/<type>.yaml
    pword check <content.yaml>                   is it complete?
    pword build <content.yaml> [--preview]       write the .docx (and a PDF preview)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..context.checks import ERROR, exit_code
from ..context.model import PackError, load_pack
from .model import ContentError, active_sections, features, list_types, load_content, load_type


def cmd_types(_: argparse.Namespace) -> int:
    for name in list_types():
        dt = load_type(name)
        print(f"{name:<18} {dt.description}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    dt = load_type(args.type)
    print(f"{dt.title}: {dt.description}\n")
    for n, s in enumerate(dt.sections, 1):
        print(f"{n}. {s.title}" + (f"   (only if architecture has a {s.when})" if s.when else ""))
        for p in s.parts:
            where = f"auto: {p.auto}" if p.auto else f"field: {p.field} ({p.type}{', required' if p.required else ''})"
            cond = f"  [only if {p.when}]" if p.when else ""
            label = f"{p.heading} - " if p.heading else ""
            print(f"     {label}{where}{cond}")
    return 0


def _yaml_block(text: str, indent: int) -> str:
    pad = " " * indent
    return "|\n" + "\n".join(pad + line for line in text.splitlines())


def scaffold(type_name: str, project: Path) -> str:
    dt = load_type(type_name)
    pack = load_pack(project)
    feats = features(pack)
    lines = [
        f"# {dt.title} for {pack.name}.",
        "# Fill every TODO, then:  pword check <this file>  /  pword build <this file> --preview",
        "# Parts not listed here (summary, components, flows, decisions...) come from context/ automatically.",
        "# Text fields use | blocks: blank line = new paragraph, '- ' bullets, '1. ' steps, **bold**, `code`.",
        "",
        f"type: {dt.name}",
        'version: "TODO"' if "version" in dt.meta_required else 'version: "0.1"',
        "status: Draft            # Draft | In review | Approved",
    ]
    if "since" in dt.meta_required:
        lines.append("since: TODO              # previous release date, YYYY-MM-DD")
    lines += ["# author: defaults to the project owner", "# date: defaults to the build date"]
    if any(p.auto == "diagram" for s in dt.sections for p in s.parts):
        lines.append("# diagram: diagrams/architecture.png   # default; set only to use a different PNG (relative to project-docs/)")
    if any(p.auto == "workflows" for s in dt.sections for p in s.parts):
        lines.append("# workflows: [email-delivery]   # optional: workflows from project-docs/workflows/ (pworkflow), as figures")

    seen: set[str] = set()
    for n, (section, parts) in enumerate(active_sections(dt, feats), 1):
        fields = [p for p in parts if p.field and p.field not in seen]
        if not fields:
            continue
        lines += ["", f"# --- {n}. {section.title} " + "-" * max(3, 60 - len(section.title))]
        for p in fields:
            seen.add(p.field)
            label = f"{p.heading}: " if p.heading else ""
            lines.append(f"# {label}{p.hint}" + ("" if p.required else "  (optional)"))
            prefix = "" if p.required else "# "
            if p.type == "text":
                body = _yaml_block("TODO", 2)
                lines.append(f"{prefix}{p.field}: " + (body if p.required else '""'))
            elif p.type == "list":
                lines += [f"{p.field}:", "  - TODO"] if p.required else [f"# {p.field}: []"]
            elif p.type == "table":
                row = "{" + ", ".join(f"{c}: TODO" for c in p.columns) + "}"
                lines += [f"{p.field}:", f"  - {row}"] if p.required else [f"# {p.field}:", f"#   - {row}"]
            elif p.type == "sections":
                block = [f"{p.field}:", "  - title: TODO", "    body: |", "      TODO"]
                lines += block if p.required else [f"# {line}" for line in block]
    return "\n".join(lines) + "\n"


def cmd_new(args: argparse.Namespace) -> int:
    pack = load_pack(args.project)
    out = Path(args.output) if args.output else pack.folder("word") / f"{args.type}.yaml"
    if out.exists() and not args.force:
        print(f"{out} already exists; use --force to overwrite.", file=sys.stderr)
        return 1
    text = scaffold(args.type, pack.root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"Created {out}")
    return 0


def _print_findings(findings, label: str) -> None:
    for f in findings:
        print(f)
    errors = sum(f.level == ERROR for f in findings)
    print(f"{label}: {errors} errors, {len(findings) - errors} warnings")


def cmd_check(args: argparse.Namespace) -> int:
    from .checks import check_content

    content = load_content(args.content)
    findings = check_content(content)
    _print_findings(findings, content.path.name)
    return exit_code(findings)


def cmd_build(args: argparse.Namespace) -> int:
    from . import office as word
    from .checks import check_content
    from .render import build_docx

    content = load_content(args.content)
    findings = check_content(content)
    if any(f.level == ERROR for f in findings) and not args.force:
        _print_findings(findings, content.path.name)
        print("Not built: fix the errors above (or use --force for a draft).", file=sys.stderr)
        return 1
    for f in findings:
        print(f)
    out = build_docx(content, args.output or content.default_output())
    print(f"Document: {out}")
    if args.no_word or not word.word_available():
        print("Table of contents fills in when you open the file in Word and update fields (F9).")
        return 0
    pdf = word.default_preview_dir() / f"{out.stem}.pdf" if args.preview else None
    try:
        word.finish(out, pdf)
    except RuntimeError as exc:
        print(f"Word step skipped ({exc.splitlines()[0] if str(exc) else 'error'}). "
              "Open the file in Word and press F9 to build the table of contents.")
        return 0
    if pdf:
        print(f"Preview PDF: {pdf}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pword", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("types", help="List document types").set_defaults(func=cmd_types)

    p = sub.add_parser("show", help="Show a type's sections and what is filled automatically")
    p.add_argument("type")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("new", help="Create the content file for a document")
    p.add_argument("type")
    p.add_argument("project", help="Project folder (has project-docs/context/)")
    p.add_argument("-o", "--output", help="Content file path (default: <project>/project-docs/word/<type>.yaml)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("check", help="Check a content file is complete")
    p.add_argument("content")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("build", help="Build the .docx")
    p.add_argument("content")
    p.add_argument("-o", "--output", help="Output .docx (default: next to the content file)")
    p.add_argument("--preview", action="store_true", help="Also export a PDF preview via Word")
    p.add_argument("--no-word", action="store_true", help="Skip the Word step (table of contents stays unbuilt)")
    p.add_argument("--force", action="store_true", help="Build even if check finds errors")
    p.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ContentError, PackError, KeyError) as exc:
        print(f"error: {str(exc).strip(chr(39))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
