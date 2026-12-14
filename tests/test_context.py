from __future__ import annotations

import os
import time
from datetime import date
from pathlib import Path

import pytest
import yaml

from project_docs_generator.context.checks import check_pack, exit_code
from project_docs_generator.context.cli import main
from project_docs_generator.context.model import PackError, load_pack
from project_docs_generator.context.report import summary

TODAY = date(2026, 11, 20)


def read(ctx: Path, stem: str) -> dict:
    return yaml.safe_load((ctx / f"{stem}.yaml").read_text(encoding="utf-8"))


def write(ctx: Path, stem: str, data) -> None:
    (ctx / f"{stem}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def messages(pack) -> list[str]:
    return [f"{f.level}|{f.where}|{f.message}" for f in check_pack(pack, TODAY)]


def has(found: list[str], text: str) -> bool:
    return any(text in m for m in found)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    assert main(["--today", "2026-11-20", "init", str(tmp_path), "--project", "Demo", "--owner", "Team A"]) == 0
    return tmp_path


@pytest.fixture
def ctx(project: Path) -> Path:
    return project / "project-docs" / "context"


def test_init_creates_clean_pack(project: Path, ctx: Path):
    assert sorted(p.name for p in ctx.iterdir()) == ["architecture.yaml", "log.yaml", "notes", "project.yaml"]
    assert sorted(p.name for p in (project / "project-docs").iterdir()) == ["context", "diagrams", "slides", "word", "workflows"]
    pack = load_pack(project)
    assert pack.name == "Demo"
    assert pack.root == project.resolve()          # sources are relative to the repo
    for path in (project / "project-docs", ctx):    # any of the three folders can be passed
        assert load_pack(path).root == project.resolve()
    assert check_pack(pack, TODAY) == []


def test_init_refuses_overwrite(project: Path):
    assert main(["init", str(project), "--project", "X", "--owner", "Y"]) == 1


def test_missing_pack(tmp_path: Path):
    with pytest.raises(PackError):
        load_pack(tmp_path)


def test_architecture_checks(project: Path, ctx: Path):
    write(ctx, "architecture", {
        "components": [
            {"id": "api", "kind": "service", "name": "API"},
            {"id": "api", "kind": "service", "name": "Dup"},
            {"id": "Bad Id", "kind": "spaceship", "name": "X"},
            {"id": "db", "kind": "store", "name": "DB", "status": "someday"},
        ],
        "datasets": [{"id": "rows", "stored_in": ["db", "nowhere"]}],
        "flows": [
            {"from": "api", "to": "db", "label": "write", "data": "rows"},
            {"from": "api", "to": "ghost", "label": "call", "data": "nope"},
            {"from": "api", "to": "db"},
        ],
    })
    found = messages(load_pack(project))
    assert has(found, "component api|duplicate id")
    assert has(found, "id must be lowercase")
    assert has(found, "kind 'spaceship'")
    assert has(found, "status 'someday'")
    assert has(found, "stored_in unknown component 'nowhere'")
    assert has(found, "flow 2|'to' is unknown component 'ghost'")
    assert has(found, "data 'nope' is not a dataset")
    assert has(found, "flow 3|missing 'label'")
    assert not any(m.startswith("error|architecture.yaml flow 1|") for m in found)   # valid flow: no errors
    assert has(found, "warning|architecture.yaml flow 1|has no 'id'")


def test_log_checks(project: Path, ctx: Path):
    (ctx / "notes" / "2026-11-12-review.md").write_text("notes")
    write(ctx, "log", {"items": [
        {"id": "D-001", "type": "decision", "date": "2026-11-12", "text": "Use SQS", "status": "superseded",
         "source": "2026-11-12-review"},
        {"id": "Q-001", "type": "question", "date": "2026-11-12", "text": "Retention?", "status": "answered",
         "source": "2026-11-12-review"},
        {"id": "T-001", "type": "todo", "date": "2026-11-12", "text": "Do it", "status": "closed"},
        {"id": "D-002", "type": "todo", "date": "2026-11-12", "text": "Wrong prefix", "status": "todo"},
        {"id": "T-001", "type": "todo", "date": "soon", "text": "Dup", "status": "todo"},
        {"id": "T-003", "type": "chore", "date": "2026-11-12", "text": "x", "status": "todo"},
        {"id": "T-004", "type": "todo", "date": "2026-11-12", "text": "From missing note, see Q-009",
         "status": "todo", "source": "2026-11-13-standup"},
    ]})
    found = messages(load_pack(project))
    assert has(found, "D-001|superseded but no superseded_by")
    assert has(found, "Q-001|answered but no answer")
    assert has(found, "status 'closed'")
    assert has(found, "a todo id looks like T-001")
    assert has(found, "T-001|duplicate id")
    assert has(found, "date 'soon'")
    assert has(found, "type 'chore'")
    assert has(found, "source note not found: notes/2026-11-13-standup.md")
    assert has(found, "mentions unknown id Q-009")
    assert not has(found, "2026-11-12-review.md")  # processed: items point at it


def test_freshness_and_unprocessed_notes(project: Path, ctx: Path):
    p = read(ctx, "project")
    p["last_reviewed"] = "2026-10-01"
    p["sources"] = ["app"]
    write(ctx, "project", p)
    (project / "app").mkdir()
    code = project / "app" / "main.py"
    code.write_text("print('hi')")
    ts = time.mktime((2026, 11, 15, 12, 0, 0, 0, 0, -1))
    os.utime(code, (ts, ts))
    (ctx / "notes" / "2026-11-19-standup.md").write_text("notes")

    pack = load_pack(project)
    found = messages(pack)
    assert has(found, "last reviewed 50 days ago")
    assert has(found, "main.py changed on 2026-11-15, after the last review")
    assert has(found, "2026-11-19-standup.md|not processed yet")
    assert exit_code(check_pack(pack, TODAY)) == 2


def test_summary(project: Path, ctx: Path):
    write(ctx, "architecture", {
        "components": [{"id": "api", "kind": "service", "name": "API"},
                       {"id": "db", "kind": "store", "name": "DB", "status": "planned"}],
        "flows": [{"id": "write", "from": "api", "to": "db", "label": "write"}],
    })
    write(ctx, "log", {"items": [
        {"id": "D-001", "type": "decision", "date": "2026-11-18", "text": "Use DynamoDB", "why": "simple",
         "status": "accepted"},
        {"id": "D-002", "type": "decision", "date": "2026-09-01", "text": "Old decision", "status": "accepted"},
        {"id": "Q-001", "type": "question", "date": "2026-11-10", "text": "Retention?", "status": "open"},
        {"id": "T-001", "type": "todo", "date": "2026-11-19", "text": "Build API", "status": "doing"},
        {"id": "T-002", "type": "todo", "date": "2026-11-19", "text": "Finished", "status": "done"},
    ]})
    pack = load_pack(project)
    text = summary(pack, TODAY)
    assert "2 components (1 service, 1 store) · 1 flows · 0 datasets · 1 not built yet" in text
    assert "T-001 [doing] Build API" in text
    assert "T-002" not in text
    assert "Q-001 [open] Retention?  (10d open)" in text
    assert "D-001" in text and "Old decision" not in text
    assert "CHECK     ok" in text

    since = summary(pack, TODAY, since=date(2026, 11, 18))
    assert "T-002" in since and "D-001" in since and "Q-001" not in since


def test_export_xlsx(project: Path, ctx: Path, tmp_path: Path):
    from openpyxl import load_workbook

    write(ctx, "log", {"items": [
        {"id": "D-001", "type": "decision", "date": "2026-11-01", "text": "Old way", "status": "superseded",
         "superseded_by": "D-002"},
        {"id": "D-002", "type": "decision", "date": "2026-11-12", "text": "New way", "why": "faster",
         "status": "accepted"},
        {"id": "Q-001", "type": "question", "date": "2026-11-10", "text": "Retention?", "status": "open"},
        {"id": "T-001", "type": "todo", "date": "2026-11-11", "text": "Old task", "status": "done"},
        {"id": "T-002", "type": "todo", "date": "2026-11-19", "text": "Build it", "status": "doing"},
    ]})
    assert main(["--today", "2026-11-20", "export", str(project)]) == 0
    out = project / "project-docs" / "Demo-Log.xlsx"   # default location: top of project-docs
    wb = load_workbook(out)
    assert wb.sheetnames == ["To do", "Questions", "Decisions"]

    def rows(ws):
        header = next(r for r in range(1, 10) if ws.cell(row=r, column=1).value == "ID")
        return [[c.value for c in row] for row in ws.iter_rows(min_row=header + 1) if row[0].value]

    todo = wb["To do"]
    assert todo["A1"].value == "Demo"
    assert [r[0] for r in rows(todo)] == ["T-002", "T-001"]          # active first, done last
    assert [r[0] for r in rows(wb["Questions"])] == ["Q-001"]
    decisions = rows(wb["Decisions"])
    assert [r[0] for r in decisions] == ["D-002", "D-001"]           # in force first, superseded last
    assert decisions[0][4] == "faster"
    assert decisions[1][4] == "Replaced by D-002."


def test_cli_check_exit_codes(project: Path, ctx: Path):
    assert main(["--today", "2026-11-20", "check", str(project)]) == 0
    write(ctx, "log", {"items": [{"id": "X", "type": "todo"}]})
    assert main(["--today", "2026-11-20", "check", str(project)]) == 1
