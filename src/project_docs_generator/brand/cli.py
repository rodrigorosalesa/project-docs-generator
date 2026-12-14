"""pbrand: the brand folder.

    pbrand check [FOLDER]               is the brand folder complete and valid? (default: brand/)
    pbrand logo [--initials X --name Y] (re)generate symbol.png and wordmark PNGs from brand.yaml
    pbrand preview [--open]             template sample + one slide per type, rendered to PNGs

The brand is whatever is in this repo's brand/ folder. To switch brand, replace its files;
brand-template/ is a spare copy of the default (RR) brand to go back to or start from.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import LOGOS, ROLES, STATUS_KEYS, brand_dir, load_brand


def check_brand(folder: str | Path | None = None) -> list[str]:
    """Problems with a brand folder, as 'error: ...' / 'warning: ...' lines."""
    out: list[str] = []
    try:
        brand = load_brand(folder)
    except Exception as exc:  # missing folder, bad YAML
        return [f"error: {exc}"]
    data = brand.data
    for key in ("name", "colors", "roles", "fonts", "logos", "status"):
        if key not in data:
            out.append(f"error: brand.yaml has no '{key}:'")
    for role in ROLES:
        try:
            brand.color(role)
        except (KeyError, ValueError) as exc:
            out.append(f"error: role '{role}': {exc}")
    for name, value in (data.get("colors") or {}).items():
        try:
            brand.color(str(value))
        except (KeyError, ValueError):
            out.append(f"error: colour '{name}' is not #RRGGBB: {value!r}")
    for key in STATUS_KEYS:
        if key not in (data.get("status") or {}):
            out.append(f"warning: status '{key}' has no colour (it will use the caption colour)")
    for key in ("accents", "rule"):
        for c in (data.get(key) or []):
            try:
                brand.color(c)
            except KeyError as exc:
                out.append(f"error: {key}: {exc}")
    for c in brand.slides.get("stripes", []):
        try:
            brand.color(c)
        except KeyError as exc:
            out.append(f"error: slides.stripes: {exc}")
    for role in ("heading", "body", "code"):
        if role not in (data.get("fonts") or {}):
            out.append(f"error: fonts.{role} is missing")
    for key in LOGOS:
        if not brand.has_asset(key):
            out.append(f"error: logo '{key}' missing ({(data.get('logos') or {}).get(key, 'not named in brand.yaml')})"
                       " - `pbrand logo` can generate one")
    if brand.has_asset("symbol"):
        from PIL import Image
        with Image.open(brand.asset("symbol")) as im:
            if not 0.8 < im.width / im.height < 1.25:
                out.append(f"warning: symbol is not square ({im.width}x{im.height}); it is drawn in a square")
    if brand.slides.get("cover", "stripes") not in ("stripes", "blocks"):
        out.append(f"error: slides.cover must be stripes or blocks, not {brand.slides.get('cover')!r}")
    if brand.template_path.is_file():
        from pptx import Presentation

        from ..slides.template import LAYOUT_NAMES
        names = {layout.name for layout in Presentation(str(brand.template_path)).slide_layouts}
        missing = [n for n in LAYOUT_NAMES if n not in names]
        if missing:
            out.append(f"error: {brand.template_path.name} has no layout(s) named {', '.join(missing)}")
    else:
        out.append(f"warning: no {brand.template_path.name} yet - `pslides template` generates it")
    return out


def _cmd_check(args: argparse.Namespace) -> int:
    problems = check_brand(args.folder)
    for p in problems:
        print(p)
    errors = sum(p.startswith("error") for p in problems)
    print(f"{brand_dir(args.folder)}: {errors} errors, {len(problems) - errors} warnings")
    return 1 if errors else (2 if problems else 0)


def _cmd_logo(args: argparse.Namespace) -> int:
    from .images import _logo_rgba
    from .logo import make_logos

    brand = load_brand(args.folder)
    for path in make_logos(brand, initials=args.initials, name=args.name):
        print(f"Wrote {path}")
    _logo_rgba.cache_clear()
    return 0


def _cmd_preview(args: argparse.Namespace) -> int:
    from ..slides.deck import build_catalog
    from ..slides.preview import default_preview_dir, export_pngs
    from ..slides.template import build_sample, build_template

    brand = load_brand()
    out = default_preview_dir("pbrand")
    out.mkdir(parents=True, exist_ok=True)
    if not brand.template_path.is_file():
        build_template(brand.template_path, brand)
        print(f"Template written: {brand.template_path}")
    sample = build_sample(brand.template_path, out / "layouts.pptx", brand)
    catalog = build_catalog(out / "slide-types.pptx", brand)
    print(f"Layouts deck:    {sample}\nSlide types deck: {catalog}")
    for deck in (sample, catalog):
        pngs = export_pngs(deck, out)
        print(f"PNGs: {pngs[0].parent}" if pngs else "PNG preview skipped: PowerPoint is not available.")
    if args.open:
        os.startfile(sample)  # type: ignore[attr-defined]
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pbrand", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="Check a brand folder")
    p.add_argument("folder", nargs="?", help="Brand folder (default: brand/)")
    p.set_defaults(func=_cmd_check)

    p = sub.add_parser("logo", help="Generate symbol.png and wordmark PNGs from brand.yaml")
    p.add_argument("--folder", help="Brand folder (default: brand/)")
    p.add_argument("--initials", help="Default: brand.yaml name")
    p.add_argument("--name", help="Default: brand.yaml owner")
    p.set_defaults(func=_cmd_logo)

    p = sub.add_parser("preview", help="Sample decks and PNGs to look at the brand")
    p.add_argument("--open", action="store_true", help="Open the layouts deck in PowerPoint")
    p.set_defaults(func=_cmd_preview)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
