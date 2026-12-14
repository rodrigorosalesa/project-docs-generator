from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml
from pptx import Presentation

from project_docs_generator.context.checks import ERROR
from project_docs_generator.context.cli import main as pcontext
from project_docs_generator.slides.cli import main as pslides
from project_docs_generator.slides.deckfile import build_deck, check_deck, load_deck

TODAY = date(2026, 11, 20)


def write_yaml(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path, monkeypatch) -> Path:
    # Keep the real brand template untouched: build a private copy
    from project_docs_generator.brand import load_brand

    brand = load_brand()
    monkeypatch.setattr(type(brand), "template_path", property(lambda self: tmp_path / "template.pptx"))

    assert pcontext(["--today", "2026-11-20", "init", str(tmp_path), "--project", "Demo", "--owner", "Team A"]) == 0
    ctx = tmp_path / "project-docs" / "context"
    write_yaml(ctx / "architecture.yaml", {
        "components": [{"id": f"c{i}", "kind": "service", "name": f"Svc {i}", "status": s}
                       for i, s in enumerate(["built", "in_progress", "planned", "built", "built", "built", "built"])],
        "flows": [{"from": "c0", "to": "c1", "label": "call"}],
    })
    write_yaml(ctx / "log.yaml", {"items": [
        {"id": "D-001", "type": "decision", "date": "2026-11-18", "text": "Use X", "why": "y", "status": "accepted"},
        {"id": "Q-001", "type": "question", "date": "2026-11-10", "text": "Retention?", "status": "open"},
        {"id": "T-001", "type": "todo", "date": "2026-11-01", "text": "Old", "status": "done", "closed": "2026-11-15"},
        {"id": "T-002", "type": "todo", "date": "2026-11-12", "text": "Build it", "status": "doing"},
        {"id": "T-003", "type": "todo", "date": "2026-11-12", "text": "Later", "status": "todo"},
    ]})
    return tmp_path


def test_scaffold_builds_a_full_status_deck(project: Path):
    assert pslides(["new", str(project)]) == 0
    deck_path = next((project / "project-docs" / "slides").glob("status-*.yaml"))
    deck = load_deck(deck_path, TODAY)
    findings = check_deck(deck)
    assert not [f for f in findings if f.level == ERROR], findings

    out = build_deck(deck)
    assert out == deck_path.with_suffix(".pptx")
    prs = Presentation(str(out))
    # title, at a glance, where we are, how it works, components in detail, questions, decisions, closing
    assert len(prs.slides) == 8
    text = "\n".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
    assert "Demo" in text and "Build it" in text
    tables = "\n".join(c.text for s in prs.slides for sh in s.shapes if sh.has_table
                       for row in sh.table.rows for c in row.cells)
    assert "Retention?" in tables and "Use X" in tables


def test_context_fills_and_slide_overrides(project: Path):
    deck = load_deck(write_yaml(project / "project-docs" / "slides" / "d.yaml", {
        "deck": {"since": "2026-11-14"},
        "slides": [
            {"type": "status", "title": "Now", "context": "log"},
            {"type": "cards", "title": "Parts", "context": "components"},
            {"type": "title", "context": "project", "title": "Custom title"},
        ]}), TODAY)
    slides = {n: data for n, data, _ in deck.resolved()}
    status = {c["heading"]: c["items"] for c in slides[1]["columns"]}
    assert status["Done"] == ["Old"]                  # closed 11-15, after since
    assert status["In progress"] == ["Build it"]
    assert status["Open questions"] == ["Retention?"]
    assert slides[2]["cards"][0]["status"] == "in_progress"   # unfinished first
    assert slides[3]["title"] == "Custom title"               # slide value wins


def test_architecture_slides(project: Path):
    from project_docs_generator.slides.cli import scaffold

    deck = load_deck(write_yaml(project / "project-docs" / "slides" / "a.yaml", {"slides": [
        {"type": "flow", "title": "How it works", "context": "flows"},
        {"type": "table", "title": "Components in detail", "context": "component_table"},
        {"type": "showcase", "title": "Architecture", "context": "architecture"},
    ]}), TODAY)
    slides = {n: d for n, d, _ in deck.resolved()}
    assert slides[1]["steps"] == [{"title": "Svc 0 → Svc 1", "text": "call"}]
    assert len(slides[2]["rows"]) == 7 and slides[2]["rows"][1][3] == "in progress"
    assert "image" not in slides[3] and "points" not in slides[3]
    assert "How it works:" in slides[3]["notes"] and "- D-001 Use X" in slides[3]["notes"]
    assert "1. Svc 0 → Svc 1: call" in slides[3]["notes"]       # no layout.yaml yet: one line per flow
    assert "# - {type: showcase" in scaffold(project, TODAY)          # commented out: no diagram yet

    # Once pdiagram has drawn the PNG, the slide picks it up and the scaffold includes it
    from PIL import Image

    png = project / "project-docs" / "diagrams" / "architecture.png"
    Image.new("RGB", (900, 300), "white").save(png)     # architecture diagrams are wide (~3:1)
    slides = {n: d for n, d, _ in load_deck(deck.path, TODAY).resolved()}
    assert slides[3]["image"] == str(png)
    assert "\n  - {type: showcase, title: Architecture, context: architecture}" in scaffold(project, TODAY)
    assert not [f for f in check_deck(load_deck(deck.path, TODAY)) if f.level == ERROR]

    # The full diagram fills the slide; the talking points are speaker notes, not slide text
    prs = Presentation(str(build_deck(load_deck(deck.path, TODAY))))
    arch = prs.slides[2]
    assert "D-001 Use X" in arch.notes_slide.notes_text_frame.text
    pics = [s for s in arch.shapes if s.shape_type == 13]          # 13 = picture
    assert any(p.width.inches > 11 for p in pics)                   # diagram uses the full width
    assert not any("D-001" in s.text_frame.text for s in arch.shapes if s.has_text_frame)


def test_check_catches_problems(project: Path):
    deck = load_deck(write_yaml(project / "project-docs" / "slides" / "bad.yaml", {"slides": [
        {"type": "nope"},
        {"type": "cards", "title": "Too many", "cards": [{"title": str(i)} for i in range(8)]},
        {"type": "stats", "title": "x", "stats": [{"value": "TODO", "label": "a"}, {"value": "1", "label": "b"}]},
        {"type": "status", "title": "x", "context": "components"},
        {"type": "table", "title": "t", "headers": ["A", "B"], "rows": [["1"]], "status_column": "C"},
        {"type": "agenda"},
    ]}), TODAY)
    msgs = [f"{f.level}|{f.where}|{f.message}" for f in check_deck(deck)]
    assert any("unknown type 'nope'" in m for m in msgs)
    assert any("8 cards; this slide holds 2-6" in m and m.startswith("error") for m in msgs)
    assert any("still has TODO" in m for m in msgs)
    assert any("fills 'cards' slides, not 'status'" in m for m in msgs)
    assert any("row 1 should have 2 cells" in m for m in msgs)
    assert any("status_column 'C'" in m for m in msgs)
    assert any("slide 6 (agenda)|missing 'items'" in m for m in msgs)
    assert pslides(["build", str(deck.path)]) == 1


def test_deck_without_project_cannot_use_context(tmp_path: Path):
    deck = load_deck(write_yaml(tmp_path / "loose.yaml", {"slides": [{"type": "title", "context": "project"}]}))
    assert any("needs a project" in f.message for f in check_deck(deck))
