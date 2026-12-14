from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml
from docx import Document

from project_docs_generator.context.cli import main as pcontext
from project_docs_generator.context.checks import ERROR
from project_docs_generator.word.blocks import go_live_status
from project_docs_generator.word.checks import check_content
from project_docs_generator.word.cli import main as pword
from project_docs_generator.word.cli import scaffold
from project_docs_generator.word.model import list_types, load_content
from project_docs_generator.word.render import build_docx

TODAY = date(2026, 11, 20)


def write_yaml(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    assert pcontext(["--today", "2026-11-20", "init", str(tmp_path), "--project", "Demo Service", "--owner", "Team A"]) == 0
    ctx = tmp_path / "project-docs" / "context"
    write_yaml(ctx / "architecture.yaml", {
        "components": [
            {"id": "api", "kind": "service", "name": "Demo API", "runs_on": "ECS Fargate", "description": "Takes requests"},
            {"id": "db", "kind": "store", "name": "Records", "runs_on": "DynamoDB"},
            {"id": "search", "kind": "service", "name": "Search", "status": "planned", "description": "Later"},
        ],
        "datasets": [{"id": "record", "description": "A request", "classification": "internal", "stored_in": ["db"]}],
        "flows": [{"from": "api", "to": "db", "label": "Store record", "data": "record"}],
    })
    write_yaml(ctx / "log.yaml", {"items": [
        {"id": "D-001", "type": "decision", "date": "2026-11-01", "text": "Old way", "status": "superseded",
         "superseded_by": "D-002"},
        {"id": "D-002", "type": "decision", "date": "2026-11-15", "text": "Use DynamoDB", "why": "Simple", "status": "accepted"},
        {"id": "Q-001", "type": "question", "date": "2026-11-10", "text": "Retention?", "status": "open"},
        {"id": "T-001", "type": "todo", "date": "2026-11-01", "text": "Old task", "status": "done", "closed": "2026-11-18"},
        {"id": "T-002", "type": "todo", "date": "2026-11-12", "text": "Build API", "status": "doing"},
    ]})
    return tmp_path


TECH = {
    "type": "technical_design", "version": "0.1", "status": "Draft",
    "problem": "Teams need one way to do things.",
    "design": [{"title": "API", "body": "It validates.\n\n1. Receive\n2. Store"},
               {"title": "Retries", "body": "- one\n- two\n\n1. Again\n2. And again"}],
    "security": "IAM everywhere.",
    "summary": "Ready for review.",
}


def headings(docx: Path) -> list[str]:
    return [p.text for p in Document(str(docx)).paragraphs if p.style.name.startswith("Heading")]


def test_four_types():
    assert list_types() == ["product_plan", "release_notes", "support_runbook", "technical_design"]


@pytest.mark.parametrize("type_name", ["technical_design", "product_plan", "support_runbook", "release_notes"])
def test_scaffold_is_valid_yaml_but_fails_check(project: Path, type_name: str):
    path = project / "project-docs" / "word" / f"{type_name}.yaml"
    assert pword(["new", type_name, str(project)]) == 0
    yaml.safe_load(path.read_text(encoding="utf-8"))
    findings = check_content(load_content(path), TODAY)
    assert any(f.level == ERROR and "TODO" in f.message for f in findings)
    assert pword(["check", str(path)]) == 1


def test_technical_design_builds_without_optional_sections(project: Path, tmp_path: Path):
    content = load_content(write_yaml(project / "project-docs" / "word" / "technical_design.yaml", TECH))
    findings = check_content(content, TODAY)
    assert not [f for f in findings if f.level == ERROR], findings
    assert any("no architecture diagram" in f.message for f in findings)

    out = build_docx(content, tmp_path / "out" / "td.docx")
    h = headings(out)
    assert h[:1] == ["1. Overview"]
    assert "4. Detailed Design" in h and "API" in h and "Retries" in h
    assert "AI / Model" not in h and "Data Pipeline" not in h
    assert "9. Appendix" in h and "Decision log" in h

    text = "\n".join(p.text for p in Document(str(out)).paragraphs)
    assert "Search" in text  # planned component listed under future enhancements


def test_diagram_is_picked_up_automatically(project: Path, tmp_path: Path):
    from PIL import Image

    png = project / "project-docs" / "diagrams" / "architecture.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (400, 200), "white").save(png)
    content = load_content(write_yaml(project / "project-docs" / "word" / "technical_design.yaml", TECH))
    assert content.diagram == "diagrams/architecture.png"
    assert not any("diagram" in f.message for f in check_content(content, TODAY))
    doc = Document(str(build_docx(content, tmp_path / "td.docx")))
    assert len(doc.inline_shapes) >= 1  # the diagram picture (header images are not inline shapes of the body)


RUNBOOK = {
    "type": "support_runbook", "version": "0.1", "status": "Draft",
    "health": "GET /health returns 200.",
    "alarms": [{"alarm": "DLQ not empty", "meaning": "Emails failed", "action": "Check the DLQ"}],
    "troubleshooting": [{"title": "Emails not arriving", "body": "1. Check the DLQ"}],
    "escalation": [{"situation": "Anything else", "contact": "Team A"}],
}


def test_workflows_become_figures_in_the_runbook(project: Path, tmp_path: Path):
    from PIL import Image

    wf = write_yaml(project / "project-docs" / "workflows" / "incident.yaml", {
        "title": "Incident handling", "summary": "From alarm to fix.",
        "lanes": [{"id": "ops", "name": "On-call"}],
        "steps": [{"id": "a", "lane": "ops", "type": "start", "text": "Alarm"},
                  {"id": "b", "lane": "ops", "type": "end", "text": "Fixed", "after": "a"}]})
    path = project / "project-docs" / "word" / "runbook.yaml"

    content = load_content(write_yaml(path, {**RUNBOOK, "workflows": ["incident", "ghost"]}))
    msgs = [f"{f.level}|{f.message}" for f in check_content(content, TODAY)]
    assert any(m.startswith("error") and "workflow 'ghost' not found" in m for m in msgs)
    assert any("workflow 'incident' is not drawn yet" in m for m in msgs)

    Image.new("RGB", (900, 300), "white").save(wf.with_suffix(".png"))
    content = load_content(write_yaml(path, {**RUNBOOK, "workflows": ["incident"]}))
    assert not [f for f in check_content(content, TODAY) if "workflow" in f.message]
    out = build_docx(content, tmp_path / "rb.docx")
    doc = Document(str(out))
    assert "Workflows" in headings(out)
    assert any(p.text == "Figure 1. Incident handling: From alarm to fix." for p in doc.paragraphs)

    # Without `workflows:` nothing is added; on a technical design the key is ignored with a warning
    out2 = build_docx(load_content(write_yaml(path, RUNBOOK)), tmp_path / "rb2.docx")
    assert "Workflows" not in headings(out2)
    assert len(Document(str(out2)).inline_shapes) == len(doc.inline_shapes) - 1
    td = load_content(write_yaml(project / "project-docs" / "word" / "td.yaml", {**TECH, "workflows": ["incident"]}))
    assert any("'workflows' is ignored" in f.message for f in check_content(td, TODAY))


def test_numbered_lists_restart(project: Path, tmp_path: Path):
    content = load_content(write_yaml(project / "project-docs" / "word" / "technical_design.yaml", TECH))
    doc = Document(str(build_docx(content, tmp_path / "td.docx")))
    num_ids = []
    for p in doc.paragraphs:
        numPr = p._p.pPr.numPr if p._p.pPr is not None else None
        if p.style.name == "List Number" and numPr is not None:
            num_ids.append(numPr.numId.val)
    # flows (1 list) + API steps + Retries steps = 3 separate lists
    assert len(set(num_ids)) == 3


def test_prose_bullets_can_wrap_lines():
    from project_docs_generator.word.render import Renderer

    items = Renderer.parse_prose("Intro line\ncontinues here.\n\n- first bullet\n  wraps here\n- second\n1. step\n   more")
    assert items == [("para", "Intro line continues here."), ("break", ""),
                     ("bullet", "first bullet wraps here"), ("bullet", "second"), ("step", "step more")]


def test_ai_sections_appear_when_architecture_has_a_model(project: Path):
    arch_path = project / "project-docs" / "context" / "architecture.yaml"
    arch = yaml.safe_load(arch_path.read_text(encoding="utf-8"))
    arch["components"].append({"id": "llm", "kind": "model", "name": "Summariser", "runs_on": "Bedrock",
                               "model": "claude-sonnet-5-5"})
    write_yaml(arch_path, arch)

    text = scaffold("technical_design", project)
    assert "ai_data:" in text and "ai_evaluation:" in text and "pipeline_quality" not in text

    content = load_content(write_yaml(project / "project-docs" / "word" / "technical_design.yaml", TECH))
    msgs = [f.message for f in check_content(content, TODAY) if f.level == ERROR]
    assert any("'ai_data' is required" in m for m in msgs)
    assert any("'ai_guardrails' is required" in m for m in msgs)
    assert not any("ai_human_review" in m for m in msgs)  # optional


def test_fields_for_absent_features_are_flagged(project: Path):
    content = load_content(write_yaml(project / "project-docs" / "word" / "technical_design.yaml",
                                      {**TECH, "ai_data": "x", "colour": "blue"}))
    msgs = [f.message for f in check_content(content, TODAY)]
    assert any("'ai_data' is ignored" in m for m in msgs)
    assert any("unknown field 'colour'" in m for m in msgs)


def test_product_plan_go_live(project: Path, tmp_path: Path):
    data = {"type": "product_plan", "problem": "p", "users": "u",
            "capabilities": [{"capability": "Send", "description": "Sends"}],
            "go_live": [{"criterion": "Old task finished", "ref": "T-001"},
                        {"criterion": "API built", "ref": "T-002"},
                        {"criterion": "Sign-off", "met": True},
                        {"criterion": "Ghost", "ref": "T-999"}]}
    content = load_content(write_yaml(project / "project-docs" / "word" / "product_plan.yaml", data))
    status = go_live_status(content)
    assert [m for _, m, _ in status] == [True, False, True, False]
    assert any("go_live ref T-999" in f.message for f in check_content(content, TODAY))

    data["go_live"].pop()
    content = load_content(write_yaml(project / "project-docs" / "word" / "product_plan.yaml", data))
    out = build_docx(content, tmp_path / "pp.docx")
    assert "2 of 3 criteria met." in "\n".join(p.text for p in Document(str(out)).paragraphs)


def test_release_notes_since(project: Path, tmp_path: Path):
    data = {"type": "release_notes", "version": "1.0.0", "since": "2026-11-14",
            "summary": "First release.", "new": ["Sending email"]}
    content = load_content(write_yaml(project / "project-docs" / "word" / "release-1.0.0.yaml", data))
    assert not [f for f in check_content(content, TODAY) if f.level == ERROR]
    doc = Document(str(build_docx(content, tmp_path / "rn.docx")))
    body = "\n".join(p.text for p in doc.paragraphs)
    tables = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "T-001: Old task" in body          # closed 11-18, after since
    assert "D-002" in tables and "D-001" not in tables

    missing = load_content(write_yaml(project / "project-docs" / "word" / "r2.yaml", {"type": "release_notes", "summary": "x"}))
    msgs = [f.message for f in check_content(missing, TODAY) if f.level == ERROR]
    assert any("'version' is required" in m for m in msgs) and any("'since' is required" in m for m in msgs)


def test_build_refuses_with_errors(project: Path):
    path = project / "project-docs" / "word" / "technical_design.yaml"
    pword(["new", "technical_design", str(project)])
    assert pword(["build", str(path), "--no-word"]) == 1
    assert not list((project / "project-docs" / "word").glob("*.docx"))
