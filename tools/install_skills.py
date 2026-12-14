"""Install project-docs-generator for your user, once, so it works in every repo.

    python tools/install_skills.py                     # CLI + every ready skill
    python tools/install_skills.py project-context     # CLI + only these skills
    python tools/install_skills.py --no-cli            # skills only

What it does:
1. `uv tool install --editable <this repo>` puts pcontext, pword, pslides, pdiagram and
   pbrand on PATH.
   Editable: code changes in this repo take effect without reinstalling.
2. Copies each skill folder from skills/ to ~/.claude/skills/<name>/ so Claude Code
   has it in every session. Re-run after changing a skill.

A skill is "ready" when its SKILL.md starts with front matter that has a name.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILLS = REPO / "skills"


def is_ready(skill_dir: Path) -> bool:
    md = skill_dir / "SKILL.md"
    if not md.is_file():
        return False
    text = md.read_text(encoding="utf-8").lstrip()
    if not text.startswith("---"):
        return False
    front = text.split("---", 2)[1] if text.count("---") >= 2 else ""
    return any(line.strip().startswith("name:") for line in front.splitlines())


def install_cli() -> bool:
    uv = shutil.which("uv")
    if not uv:
        print("uv not found; skipping the CLI. Install uv, then re-run.", file=sys.stderr)
        return False
    cmd = [uv, "tool", "install", "--editable", "--force", str(REPO)]
    pinned = REPO / ".python-version"
    if pinned.is_file():  # uv tool install ignores .python-version, so pass it explicitly
        cmd += ["--python", pinned.read_text(encoding="utf-8").strip()]
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("uv tool install failed.", file=sys.stderr)
        return False
    print("CLI installed: pcontext, pword, pslides, pdiagram, pworkflow, pbrand (run `uv tool update-shell` once if they are not found)")
    return True


def install_skills(names: list[str], target: Path) -> list[str]:
    available = {p.name: p for p in SKILLS.iterdir() if p.is_dir()}
    if names:
        missing = [n for n in names if n not in available]
        if missing:
            raise SystemExit(f"Unknown skill(s): {', '.join(missing)}. Available: {', '.join(sorted(available))}")
        chosen = [available[n] for n in names]
    else:
        chosen = [p for p in available.values() if is_ready(p)]
    target.mkdir(parents=True, exist_ok=True)
    done = []
    for src in sorted(chosen):
        if not is_ready(src):
            print(f"skip {src.name}: SKILL.md has no front matter with a name yet")
            continue
        dest = target / src.name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest)
        done.append(src.name)
        print(f"skill installed: {dest}")
    return done


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("skills", nargs="*", help="Skill folder names (default: every ready skill)")
    parser.add_argument("--target", default=str(Path.home() / ".claude" / "skills"),
                        help="Where Claude Code reads user skills (default: ~/.claude/skills)")
    parser.add_argument("--no-cli", action="store_true", help="Do not install the CLI tools")
    args = parser.parse_args(argv)

    ok = True
    if not args.no_cli:
        ok = install_cli()
    installed = install_skills(args.skills, Path(args.target))
    if installed:
        print("Start a new Claude Code session to pick up the skills.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
