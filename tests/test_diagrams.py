from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from project_docs_generator.context.checks import ERROR
from project_docs_generator.context.cli import main as pcontext
from project_docs_generator.diagrams.checks import check_layout
from project_docs_generator.diagrams.cli import main as pdiagram
from project_docs_generator.drawing.icons import ICONS, category_of, chip_text, guess_icon, tint
from project_docs_generator.diagrams.layout import compute, load_layout, read_layout
from project_docs_generator.diagrams.render import build_drawing, steps


def write_yaml(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    assert pcontext(["--today", "2026-11-20", "init", str(tmp_path), "--project", "Demo", "--owner", "Team"]) == 0
    write_yaml(tmp_path / "project-docs" / "context" / "architecture.yaml", {
        "components": [
            {"id": "users", "kind": "client", "name": "Users"},
            {"id": "lb", "kind": "gateway", "name": "Load balancer", "runs_on": "AWS ALB"},
            {"id": "api", "kind": "service", "name": "API", "runs_on": "ECS Fargate"},
            {"id": "db", "kind": "store", "name": "Table", "runs_on": "DynamoDB"},
            {"id": "llm", "kind": "model", "name": "Summariser", "runs_on": "Amazon Bedrock", "status": "planned"},
            {"id": "crm", "kind": "external", "name": "Sales Force CRM"},
        ],
        "flows": [
            {"from": "users", "to": "lb", "label": "HTTPS"},
            {"from": "lb", "to": "api", "label": "forward"},
            {"from": "api", "to": "db", "label": "store"},
            {"from": "api", "to": "crm", "label": "notify"},
            {"from": "api", "to": "llm", "label": "summarise", "status": "planned"},
        ],
    })
    return tmp_path


def layout_file(project: Path) -> Path:
    return project / "project-docs" / "diagrams" / "layout.yaml"


def test_icons():
    assert guess_icon({"runs_on": "ECS Fargate (2 tasks)"}) == "fargate"
    assert guess_icon({"runs_on": "DynamoDB (on-demand)"}) == "dynamodb"
    assert guess_icon({"runs_on": "CloudWatch Alarm"}) == "alarm"
    assert guess_icon({"kind": "external", "name": "Sales Force CRM"}) is None
    assert guess_icon({"icon": "s3", "runs_on": "DynamoDB"}) == "s3"
    assert chip_text({"name": "Sales Force CRM"}) == "SFC" and chip_text({"name": "ServiceNow", "chip": "snow"}) == "SNOW"
    assert category_of({"kind": "external", "runs_on": "SES"}, "ses") == "external"
    assert tint("#000000") == "#EDEDED"
    assert all(kind in ("res", "shape", "stencil") for kind, _, _ in ICONS.values())
    business = {n for n, (_, _, cat) in ICONS.items() if cat == "business"}
    assert business == {"email", "approve", "reject", "clock", "calendar", "ticket", "chat", "form", "payment",
                        "team", "support"}


def test_draft_is_clean_and_complete(project: Path):
    assert pdiagram(["new", str(project)]) == 0
    lay = load_layout(project)
    assert check_layout(lay) == []
    assert set(lay.nodes) == {"users", "lb", "api", "db", "llm", "crm"}
    # AI zone stacks under compute in the same column
    assert lay.node_column("llm") == lay.node_column("api")
    # nothing overlaps, every card sits inside its zone, every frame encloses its zones
    boxes = list(lay.nodes.values())
    assert not any(a.overlaps(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    for cid, b in lay.nodes.items():
        z = lay.zones[lay.node_zone[cid]].box
        assert z.x <= b.x and b.right <= z.right and z.y <= b.y and b.bottom <= z.bottom
    for f in lay.frames:
        for zid in f.zones:
            z = lay.zones[zid].box
            assert f.box.x < z.x and z.right < f.box.right and f.box.y < z.y and z.bottom < f.box.bottom


def test_drawing_has_every_flow_and_routes_long_arrows(project: Path):
    pdiagram(["new", str(project)])
    lay = load_layout(project)
    xml = build_drawing(lay).to_xml()
    root = ET.fromstring(xml)
    edges = [c for c in root.iter("mxCell") if c.get("edge") == "1"]
    assert len(edges) == 5
    # api (compute) -> crm (external) skips the data column: routed through the channel with waypoints
    to_crm = [e for e in edges if e.find("mxGeometry/Array") is not None]
    assert to_crm and "edgeStyle=none" in to_crm[0].get("style")
    planned = [e for e in edges if "dashPattern=2 4" in e.get("style")]
    assert len(planned) == 1                      # the planned flow is dotted
    assert "mxgraph.aws4.fargate" in xml and "mxgraph.aws4.bedrock" in xml


def test_story_grouping_and_checks(project: Path):
    pdiagram(["new", str(project)])
    path = layout_file(project)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["story"] = [{"title": "In", "text": "x", "flows": [1, 2]}, {"title": "Work", "flows": [3, 9]},
                    {"title": "Again", "flows": [3]}]
    raw["zones"]["compute"]["contains"].append("ghost")
    raw["zones"]["data"]["contains"].append("api")
    raw["columns"].append(["nowhere"])
    raw["frames"].append({"type": "castle", "around": ["edge"]})
    write_yaml(path, raw)
    lay = load_layout(project)
    msgs = [f"{f.level}|{f.where}|{f.message}" for f in check_layout(lay)]
    assert any("'ghost' is not a component" in m for m in msgs)
    assert any("'api' is in more than one zone" in m for m in msgs)
    assert any("unknown zone 'nowhere'" in m for m in msgs)
    assert any("type 'castle'" in m for m in msgs)
    assert any("flow '9' does not exist" in m for m in msgs)
    assert any("flow '3' is already in step 2" in m for m in msgs)
    assert any("flows not in any story step" in m and "4, 5" in m for m in msgs)
    assert [s.title for s in steps(lay)] == ["In", "Work", "Again"]
    assert pdiagram(["build", str(project)]) == 1     # errors block the build


def test_story_by_flow_id_survives_reordering(project: Path):
    arch_path = project / "project-docs" / "context" / "architecture.yaml"
    arch = yaml.safe_load(arch_path.read_text(encoding="utf-8"))
    for f, fid in zip(arch["flows"], ["https", "forward", "store", "notify", "summarise"]):
        f["id"] = fid
    write_yaml(arch_path, arch)
    assert pdiagram(["new", str(project)]) == 0
    assert "flows: [https]" in layout_file(project).read_text(encoding="utf-8")   # draft uses ids

    path = layout_file(project)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["story"] = [{"title": "In", "flows": ["https", "forward"]},
                    {"title": "Work", "flows": ["store", "notify", "summarise"]}]
    write_yaml(path, raw)
    before = {(s.title, tuple(load_layout(project).pack.flows[n - 1]["id"] for n in s.flows))
              for s in steps(load_layout(project))}
    assert check_layout(load_layout(project)) == []

    # Insert a new flow at the top: positions shift, the story must not
    arch["components"].append({"id": "waf", "kind": "gateway", "name": "WAF", "runs_on": "AWS WAF"})
    arch["flows"].insert(0, {"id": "filter", "from": "users", "to": "waf", "label": "filter"})
    raw["zones"]["edge"]["contains"].append("waf")
    write_yaml(arch_path, arch)
    write_yaml(path, raw)
    lay = load_layout(project)
    after = {(s.title, tuple(lay.pack.flows[n - 1]["id"] for n in s.flows)) for s in steps(lay)}
    assert after == before
    msgs = [f.message for f in check_layout(lay)]
    assert any("flows not in any story step" in m and "filter" in m for m in msgs)

    # Unknown names and numbers-instead-of-ids are reported
    raw["story"].append({"title": "Typo", "flows": ["sumarise", 1]})
    write_yaml(path, raw)
    msgs = [f.message for f in check_layout(load_layout(project))]
    assert any("flow 'sumarise' does not exist" in m for m in msgs)
    assert any("refers to flows by number" in m and "1 -> filter" in m for m in msgs)


def test_flow_ids_are_validated_by_pcontext(project: Path):
    from project_docs_generator.context.checks import check_pack
    from project_docs_generator.context.model import load_pack

    arch_path = project / "project-docs" / "context" / "architecture.yaml"
    arch = yaml.safe_load(arch_path.read_text(encoding="utf-8"))
    arch["flows"][0]["id"] = "dup"
    arch["flows"][1]["id"] = "dup"
    arch["flows"][2]["id"] = "Bad Id"
    write_yaml(arch_path, arch)
    msgs = [f"{f.level}|{f.where}|{f.message}" for f in check_pack(load_pack(project))]
    assert any("flow dup|duplicate flow id" in m for m in msgs)
    assert any("flow Bad Id|id must be lowercase" in m for m in msgs)
    assert any(m.startswith("warning") and "has no 'id'" in m for m in msgs)   # flows 4 and 5


def test_unknown_icon_is_an_error(project: Path):
    arch = project / "project-docs" / "context" / "architecture.yaml"
    data = yaml.safe_load(arch.read_text(encoding="utf-8"))
    data["components"][2]["icon"] = "spaceship"
    write_yaml(arch, data)
    pdiagram(["new", str(project)])
    path, raw, pack = read_layout(project)
    assert any(f.level == ERROR and "icon 'spaceship'" in f.message for f in check_layout(compute(path, raw, pack)))
