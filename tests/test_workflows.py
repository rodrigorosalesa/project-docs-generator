from __future__ import annotations

import xml.etree.ElementTree as ET
from importlib import resources
from pathlib import Path

import pytest
import yaml

from project_docs_generator.context.checks import ERROR, WARNING
from project_docs_generator.context.cli import main as pcontext
from project_docs_generator.workflows.checks import check_workflow
from project_docs_generator.workflows.cli import main as pworkflow
from project_docs_generator.workflows.layout import compute
from project_docs_generator.workflows.model import load_workflow, workflows_dir
from project_docs_generator.workflows.render import build_drawing


def sample_text() -> str:
    return (resources.files("project_docs_generator.workflows") / "templates" / "sample.yaml").read_text(encoding="utf-8")


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return write(tmp_path / "project-docs" / "workflows" / "email-delivery.yaml", sample_text())


def messages(path: Path) -> list[str]:
    return [f"{f.level}|{f.where}|{f.message}" for f in check_workflow(load_workflow(path))]


def test_sample_is_clean(sample: Path):
    assert messages(sample) == []


def test_grid_never_overlaps_and_arrows_avoid_boxes(sample: Path):
    grid = compute(load_workflow(sample))
    cells = [(grid.lane_of[s], grid.col[s]) for s in grid.col]
    assert len(cells) == len(set(cells))                       # one step per lane and column
    wf = load_workflow(sample)
    for s in wf.steps:                                         # every step is right of what it follows
        for a in ([s["after"]] if isinstance(s.get("after"), str) else s.get("after") or []):
            assert grid.col[a] < grid.col[s["id"]]
    for r in grid.routes:                                      # waypoints never sit inside a box
        for x, y in r.points:
            for sid, b in grid.boxes.items():
                if sid in (r.edge.source, r.edge.target):
                    continue
                assert not (b.x < x < b.right and b.y < y < b.bottom), (r.edge, sid)


def test_drawing_uses_brand_and_aws_icons(sample: Path):
    from project_docs_generator.brand import load_brand

    brand = load_brand()
    xml = build_drawing(compute(load_workflow(sample)), brand).to_xml()
    root = ET.fromstring(xml)
    edges = [c for c in root.iter("mxCell") if c.get("edge") == "1"]
    assert len(edges) == 12                                    # 11 `after` arrows + 1 loop
    assert sum("dashed=1" in e.get("style") for e in edges) == 1
    assert "rhombus" in xml and "mxgraph.flowchart.delay" in xml and "shape=document" in xml
    assert "mxgraph.aws4.sqs" in xml and "mxgraph.aws4.simple_email_service" in xml
    assert brand.color("primary") in xml and brand.color("dark") in xml
    # business icons take the brand's primary colour, not an AWS one
    assert f"fillColor={brand.color('primary')};strokeColor=none;gradientColor=none;pointerEvents=1;" \
           "shape=mxgraph.office.concepts.clock;" in xml
    assert {e.get("value") for e in edges} >= {"Yes", "No"}


def test_checks_report_problems(tmp_path: Path):
    path = write(tmp_path / "project-docs" / "workflows" / "bad.yaml", {
        "title": "Bad", "colour": "red",
        "lanes": [{"id": "a", "name": "A"}, {"id": "a", "name": "Again", "icon": "spaceship"}],
        "steps": [
            {"id": "one", "lane": "a", "type": "start", "text": "Start"},
            {"id": "two", "lane": "nowhere", "text": "x" * 80, "after": "one"},
            {"id": "q", "lane": "a", "type": "decision", "text": "Ok?", "after": "two"},
            {"id": "yes", "lane": "a", "type": "end", "text": "Done", "after": ["q", "ghost"]},
            {"id": "odd", "lane": "a", "type": "shape", "text": "TODO"},
            {"id": "loop", "lane": "a", "text": "Again", "after": "q", "next": "missing"},
        ],
    })
    msgs = messages(path)
    assert any("lane a|duplicate lane id" in m for m in msgs)
    assert any("icon 'spaceship' is unknown" in m for m in msgs)
    assert any("lane 'nowhere' is not one of the lanes" in m for m in msgs)
    assert any(m.startswith(WARNING) and "80 characters" in m for m in msgs)
    assert any("after 'ghost': no step with that id" in m for m in msgs)
    assert any("type 'shape'" in m for m in msgs)
    assert any("step odd|still has TODO" in m for m in msgs)
    assert any("next 'missing'" in m for m in msgs)
    assert any("unknown key 'colour'" in m for m in msgs)
    assert any("decision branches need a `label`" in m for m in msgs)
    assert any("no `summary`" in m for m in msgs)


def test_cycles_and_forward_next_are_errors(tmp_path: Path):
    base = {"title": "T", "summary": "S", "lanes": [{"id": "a", "name": "A"}]}
    cyc = write(tmp_path / "w" / "cyc.yaml", {**base, "steps": [
        {"id": "x", "lane": "a", "text": "X", "after": "y"}, {"id": "y", "lane": "a", "text": "Y", "after": "x"}]})
    assert any("cycle" in m for m in messages(cyc))
    fwd = write(tmp_path / "w" / "fwd.yaml", {**base, "steps": [
        {"id": "x", "lane": "a", "type": "start", "text": "X", "next": "y"},
        {"id": "y", "lane": "a", "type": "end", "text": "Y", "after": "x"}]})
    assert any(m.startswith(ERROR) and "must be an earlier step" in m for m in messages(fwd))


def test_component_and_log_links(tmp_path: Path):
    assert pcontext(["--today", "2026-12-13", "init", str(tmp_path), "--project", "Demo", "--owner", "Team"]) == 0
    ctx = tmp_path / "project-docs" / "context"
    write(ctx / "architecture.yaml", {"components": [{"id": "queue", "kind": "queue", "name": "Jobs queue",
                                                       "runs_on": "Amazon SQS"}]})
    write(ctx / "log.yaml", {"items": [{"id": "D-001", "type": "decision", "date": "2026-12-01",
                                         "text": "Use a queue", "status": "accepted"}]})
    assert workflows_dir(tmp_path) == tmp_path / "project-docs" / "workflows"
    path = write(workflows_dir(tmp_path) / "jobs.yaml", {
        "title": "Jobs", "summary": "How a job runs.", "lanes": [{"id": "s", "name": "System"}],
        "steps": [{"id": "in", "lane": "s", "type": "start", "text": "Job arrives"},
                  {"id": "q", "lane": "s", "component": "queue", "log": "D-001", "after": "in"},
                  {"id": "bad", "lane": "s", "component": "ghost", "log": "D-999", "text": "x", "after": "q"},
                  {"id": "out", "lane": "s", "type": "end", "text": "Done", "after": "bad"}]})
    msgs = messages(path)
    assert any("component 'ghost' is not in architecture.yaml" in m for m in msgs)
    assert any("log 'D-999' is not in log.yaml" in m for m in msgs)
    assert not any("step q|" in m for m in msgs)
    xml = build_drawing(compute(load_workflow(path))).to_xml()
    assert "Jobs queue" in xml and "mxgraph.aws4.sqs" in xml   # name and icon from the component
    from project_docs_generator.context.model import load_pack
    from project_docs_generator.context.report import summary
    assert "WORKFLOWS jobs" in summary(load_pack(tmp_path))


def test_pcontext_check_and_status_deck_know_about_workflows(tmp_path: Path):
    from datetime import date

    from project_docs_generator.context.checks import check_pack
    from project_docs_generator.context.model import load_pack
    from project_docs_generator.slides.cli import scaffold

    assert pcontext(["--today", "2026-12-13", "init", str(tmp_path), "--project", "Demo", "--owner", "Team"]) == 0
    folder = tmp_path / "project-docs" / "workflows"
    assert folder.is_dir()                                     # init creates workflows/
    write(folder / "drawn.yaml", {"title": "Drawn", "lanes": [{"id": "a", "name": "A"}],
                                  "steps": [{"id": "x", "lane": "a", "component": "gone", "log": "D-404"}]})
    (folder / "drawn.png").write_bytes(b"png")
    write(folder / "draft.yaml", {"title": "Draft", "lanes": [], "steps": []})

    msgs = [f"{f.level}|{f.where}|{f.message}" for f in check_pack(load_pack(tmp_path))]
    assert any("workflows/drawn.yaml step x|component 'gone'" in m for m in msgs)
    assert any("log 'D-404' is not in log.yaml" in m for m in msgs)

    deck = scaffold(tmp_path, date(2026, 12, 13))
    assert "  - {type: workflow, workflow: drawn}" in deck
    assert "  # - {type: workflow, workflow: draft}" in deck
    assert yaml.safe_load(deck)["slides"]


def test_cli_new_list_check(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert pworkflow(["new", "incident"]) == 0
    path = tmp_path / "project-docs" / "workflows" / "incident.yaml"
    assert path.is_file() and 'title: "Incident"' in path.read_text(encoding="utf-8")
    assert pworkflow(["new", "incident"]) == 1                 # no overwrite without --force
    assert pworkflow(["new", "Bad Name"]) == 1
    assert pworkflow(["check", "incident"]) == 1               # template TODOs are errors
    assert pworkflow(["build", "incident"]) == 1               # errors block the build
    assert pworkflow(["list"]) == 0
    assert "incident" in capsys.readouterr().out
    assert pworkflow(["check", "nothing-here"]) == 1


def test_workflow_slide_and_word_figure(sample: Path, tmp_path: Path):
    from PIL import Image

    from project_docs_generator.slides.deckfile import build_deck, check_deck, load_deck

    deck = write(tmp_path / "project-docs" / "slides" / "deck.yaml",
                 {"slides": [{"type": "workflow", "workflow": "email-delivery"},
                             {"type": "workflow", "workflow": "ghost"}]})
    msgs = [f"{f.level}|{f.message}" for f in check_deck(load_deck(deck))]
    assert any(m.startswith(WARNING) and "not drawn yet" in m for m in msgs)
    assert any(m.startswith(ERROR) and "workflow 'ghost' not found" in m for m in msgs)

    Image.new("RGB", (1200, 300), "white").save(sample.with_suffix(".png"))   # stand-in for the drawing
    deck = write(deck, {"slides": [{"type": "workflow", "workflow": "email-delivery"}]})
    d = load_deck(deck)
    assert check_deck(d) == []
    _, data, _ = d.resolved()[0]
    assert data["title"] == "Email delivery" and data["caption"].startswith("What happens")
    out = build_deck(d)
    from pptx import Presentation
    slide = Presentation(str(out)).slides[0]
    assert any(s.shape_type == 13 for s in slide.shapes)        # the picture is on the slide
