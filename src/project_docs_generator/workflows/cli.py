"""pworkflow: process workflows (draw.io + PNG) - who does what, in what order, where it branches.

    pworkflow new <name> [--project DIR] [--title T]   create project-docs/workflows/<name>.yaml
    pworkflow list [PROJECT]                           workflows of a project, and whether they are drawn
    pworkflow check [TARGET]                           check one workflow, or every workflow of a project
    pworkflow build [TARGET] [--open]                  draw <name>.drawio + <name>.png next to the YAML
    pworkflow sample [--output DIR] [--open]           the reference workflow: every shape, branch and loop
    pworkflow icons                                    every icon name on one PNG sheet

TARGET is a workflow name, a .yaml file or a project folder (default: the current folder).
Workflows live in <repo>/project-docs/workflows/ and need no project context.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from importlib import resources
from pathlib import Path

from ..context.checks import ERROR, exit_code
from ..context.model import SLUG
from .model import WorkflowError, find_workflows, load_workflow, summaries, workflows_dir


def _template(name: str) -> str:
    return (resources.files("project_docs_generator.workflows") / "templates" / name).read_text(encoding="utf-8")


def _targets(target: str | None) -> list[Path]:
    """A name (in the current project), a file, or a project folder."""
    t = target or "."
    p = Path(t)
    if not p.exists() and SLUG.match(t.removesuffix(".yaml")):
        named = workflows_dir(Path.cwd()) / f"{t.removesuffix('.yaml')}.yaml"
        if named.is_file():
            return [named]
        raise WorkflowError(f"No workflow '{t}' in {named.parent}")
    found = find_workflows(p)
    if not found:
        raise WorkflowError(f"No workflows in {workflows_dir(p)} (create one with `pworkflow new <name>`)")
    return found


def _print(findings, label: str) -> None:
    for f in findings:
        print(f)
    errors = sum(f.level == ERROR for f in findings)
    print(f"{label}: {errors} errors, {len(findings) - errors} warnings")


def cmd_new(args) -> int:
    name = args.name.removesuffix(".yaml")
    if not SLUG.match(name):
        print(f"error: '{name}' is not a valid name: lowercase letters, digits, - or _ (e.g. email-delivery)",
              file=sys.stderr)
        return 1
    out = workflows_dir(args.project) / f"{name}.yaml"
    if out.exists() and not args.force:
        print(f"{out} already exists; use --force to overwrite.", file=sys.stderr)
        return 1
    title = args.title or name.replace("-", " ").replace("_", " ").capitalize()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_template("workflow.yaml").format(name=name, title=title), encoding="utf-8")
    print(f"Created {out}")
    print("Fill in every TODO, then: pworkflow check / pworkflow build")
    return 0


def cmd_list(args) -> int:
    items = summaries(args.project or ".")
    if not items:
        print(f"No workflows in {workflows_dir(args.project or '.')}")
        return 0
    width = max(len(s.name) for s in items)
    for s in items:
        print(f"{s.name:<{width}}  {'drawn    ' if s.built else 'not drawn'}  {s.title}")
    return 0


def cmd_check(args) -> int:
    from .checks import check_workflow

    worst = 0
    for path in _targets(args.target):
        wf = load_workflow(path)
        findings = check_workflow(wf)
        _print(findings, path.name)
        worst = max(worst, exit_code(findings))
    return worst


def _build_one(path: Path, force: bool, open_png: bool) -> int:
    from ..drawing.drawio import export_png
    from .checks import check_workflow
    from .render import draw

    wf = load_workflow(path)
    findings = check_workflow(wf)
    if any(f.level == ERROR for f in findings) and not force:
        _print(findings, path.name)
        print(f"{path.name} not built: fix the errors above (or use --force).", file=sys.stderr)
        return 1
    for f in findings:
        print(f)
    drawio = draw(wf).save(wf.drawio)
    print(f"Drawing: {drawio}")
    try:
        png = export_png(drawio, wf.png)
    except RuntimeError as exc:
        print(f"PNG skipped: {exc}", file=sys.stderr)
        return 1
    print(f"PNG: {png}")
    if open_png and os.name == "nt":
        os.startfile(png)  # noqa: S606 - opens the PNG for the user
    return 0


def cmd_build(args) -> int:
    return max(_build_one(p, args.force, args.open) for p in _targets(args.target))


def cmd_sample(args) -> int:
    folder = Path(args.output or Path(tempfile.gettempdir()) / "pworkflow-sample")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "email-delivery.yaml"
    path.write_text(_template("sample.yaml"), encoding="utf-8")
    return _build_one(path, False, args.open)


def cmd_icons(args) -> int:
    from ..drawing.sheet import icon_sheet

    print(f"Icon sheet: {icon_sheet(args.output)}")
    print("Use a name with `icon:` on a lane or step.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pworkflow", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new", help="Create project-docs/workflows/<name>.yaml from the template")
    p.add_argument("name", help="File name, e.g. email-delivery or incident")
    p.add_argument("--project", default=".", help="Project folder (default: current folder)")
    p.add_argument("--title", help="Title (default: from the name)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("list", help="Workflows of a project")
    p.add_argument("project", nargs="?")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("check", help="Check workflows")
    p.add_argument("target", nargs="?", help="Name, .yaml file or project folder (default: current folder)")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("build", help="Draw .drawio and .png next to each workflow")
    p.add_argument("target", nargs="?", help="Name, .yaml file or project folder (default: current folder)")
    p.add_argument("--open", action="store_true", help="Open the PNG when done")
    p.add_argument("--force", action="store_true", help="Build even if check finds errors")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("sample", help="Draw the reference workflow (every shape) to look at")
    p.add_argument("-o", "--output", help="Folder (default: temp)")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_sample)

    p = sub.add_parser("icons", help="Render every icon name to a PNG sheet")
    p.add_argument("-o", "--output", help="Folder for icons.png (default: temp)")
    p.set_defaults(func=cmd_icons)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except WorkflowError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
