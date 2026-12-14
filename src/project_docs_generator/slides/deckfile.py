"""Deck files: YAML in <repo>/project-docs/slides/, built into a .pptx next to it.

    deck:
      title: Notify Service status        # optional; also the file name
      since: 2026-11-06                   # optional; 'Done' / decisions since this date
      footer: "..."                       # optional; default from brand.yaml
    slides:
      - {type: title, context: project}
      - {type: status, title: Where we are, context: log}
      - type: cards
        title: Workstreams
        cards: [...]
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from ..context.checks import ERROR, WARNING, Finding
from ..context.model import Pack, PackError, find_context_dir, load_pack
from .slides_types import TYPES
from .slides_types import workflow as workflow_type
from .sources import SOURCES

# list field -> (min, max) per slide type
LIMITS = {
    "agenda": ("items", 1, 9),
    "cards": ("cards", 2, 6),
    "stats": ("stats", 2, 4),
    "process": ("steps", 3, 6),
    "flow": ("steps", 1, 12),
    "status": ("columns", 2, 4),
    "milestone": ("lanes", 1, 7),
    "table": ("rows", 1, 12),
    "showcase": ("points", 1, 6),
}
PLACEHOLDERS = ("TODO", "TBD")


class DeckError(Exception):
    pass


@dataclass
class Deck:
    path: Path
    meta: dict[str, Any]
    raw_slides: list[Any]
    pack: Pack | None
    today: date = field(default_factory=date.today)

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or self.path.stem)

    def default_output(self) -> Path:
        return self.path.with_suffix(".pptx")

    def resolved(self) -> list[tuple[int, dict[str, Any], list[Finding]]]:
        """(number, slide data with context filled in, findings while resolving)."""
        out = []
        for n, raw in enumerate(self.raw_slides, 1):
            findings: list[Finding] = []
            where = f"slide {n}"
            if not isinstance(raw, dict):
                out.append((n, {}, [Finding(ERROR, where, "must be a mapping with a `type`")]))
                continue
            data = dict(raw)
            src = data.pop("context", None)
            if src:
                if src not in SOURCES:
                    findings.append(Finding(ERROR, where, f"unknown context '{src}' (one of {', '.join(SOURCES)})"))
                elif self.pack is None:
                    findings.append(Finding(ERROR, where, f"context '{src}' needs a project with project-docs/context/"))
                else:
                    fn, expected = SOURCES[src]
                    if data.get("type") != expected:
                        findings.append(Finding(ERROR, where, f"context '{src}' fills '{expected}' slides, "
                                                              f"not '{data.get('type')}'"))
                    else:
                        filled = fn(self.pack, self.meta, data, self.today)
                        if filled.pop("_truncated", 0):
                            findings.append(Finding(WARNING, where, f"context '{src}' had more items than fit; "
                                                                    "showing the first ones"))
                        data = {**filled, **data}
            if data.get("type") == "workflow":
                folder = workflow_type.workflows_folder(self.path.parent, self.pack.home if self.pack else None)
                data, errors, warnings = workflow_type.fill(data, folder)
                findings += [Finding(ERROR, where, m) for m in errors] + [Finding(WARNING, where, m) for m in warnings]
            out.append((n, data, findings))
        return out


def _find_pack(start: Path) -> Pack | None:
    for folder in [start, *start.parents]:
        try:
            return load_pack(find_context_dir(folder))
        except PackError:
            continue
    return None


def load_deck(path: str | Path, today: date | None = None) -> Deck:
    path = Path(path).resolve()
    if not path.is_file():
        raise DeckError(f"Deck file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise DeckError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("slides"), list):
        raise DeckError(f"{path.name} needs a `slides:` list")
    meta = data.get("deck") or {}
    if not isinstance(meta, dict):
        raise DeckError(f"{path.name}: `deck:` must be a mapping")
    return Deck(path, meta, data["slides"], _find_pack(path.parent), today or date.today())


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def check_deck(deck: Deck) -> list[Finding]:
    out: list[Finding] = []
    if not deck.raw_slides:
        out.append(Finding(ERROR, deck.path.name, "no slides"))
    for n, data, findings in deck.resolved():
        out += findings
        where = f"slide {n}"
        kind = data.get("type")
        if kind not in TYPES:
            out.append(Finding(ERROR, where, f"unknown type '{kind}' (one of {', '.join(TYPES)})"))
            continue
        where = f"slide {n} ({kind})"
        module = TYPES[kind]
        for name, rule in module.FIELDS.items():
            if str(rule).startswith("required") and data.get(name) in (None, "", []):
                out.append(Finding(ERROR, where, f"missing '{name}'"))
        if kind in LIMITS:
            key, lo, hi = LIMITS[kind]
            items = data.get(key) or []
            if items and not isinstance(items, list):
                out.append(Finding(ERROR, where, f"'{key}' must be a list"))
            elif items and not lo <= len(items) <= hi:
                level = ERROR if len(items) > hi else WARNING
                out.append(Finding(level, where, f"{len(items)} {key}; this slide holds {lo}-{hi} (split it)"))
        if any(ph in s for s in _strings(data) for ph in PLACEHOLDERS):
            out.append(Finding(ERROR, where, "still has TODO/TBD text"))
        if kind == "statement" and len(str(data.get("statement", ""))) > 160:
            out.append(Finding(WARNING, where, "statement is long; keep it under ~160 characters"))
        if kind == "cards":
            for card in data.get("cards") or []:
                if isinstance(card, dict) and len(card.get("items") or []) > 4:
                    out.append(Finding(WARNING, where, f"card '{card.get('title')}' has more than 4 bullets"))
        if kind == "showcase" and data.get("image") and not (deck.path.parent / str(data["image"])).is_file():
            out.append(Finding(WARNING, where, f"image not found: {data['image']} (a placeholder is shown)"))
        if kind == "table":
            headers = data.get("headers") or []
            if data.get("status_column") and data["status_column"] not in headers:
                out.append(Finding(ERROR, where, f"status_column '{data['status_column']}' is not a header"))
            for r, row in enumerate(data.get("rows") or [], 1):
                if not isinstance(row, list) or len(row) != len(headers):
                    out.append(Finding(ERROR, where, f"row {r} should have {len(headers)} cells"))
    return out


def build_deck(deck: Deck, output: str | Path | None = None, brand=None) -> Path:
    from ..brand import load_brand
    from .deck import add_slide, open_template

    brand = brand or load_brand()
    prs = open_template(brand)
    footer = deck.meta.get("footer")
    for _, data, _ in deck.resolved():
        add_slide(prs, data, brand, base_dir=deck.path.parent, footer=footer)
    prs.core_properties.title = deck.title
    if deck.pack is not None:
        prs.core_properties.author = str(deck.pack.project.get("owner") or "")
    out = Path(output) if output else deck.default_output()
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    return out
