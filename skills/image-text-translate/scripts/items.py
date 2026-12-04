# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==13.0.0", "fonttools==4.69.1"]
# ///
"""The item list (items.json), the single source of what gets changed on the image."""
import argparse
import json
import os
import sys

from fontTools.ttLib import TTFont, TTLibError
from PIL import Image

import runtime  # UTF-8 output

Image.MAX_IMAGE_PIXELS = None
ACTIONS = ("translate", "keep", "pending")
ORIGINS = ("user", "glossary", "web", "inferred")


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check_ocr(path, master=None):
    data, errors = read(path), []
    if master and list(Image.open(master).size) != data.get("size"):
        errors.append(f"size {data.get('size')} is not the master's {list(Image.open(master).size)}: coordinates must be master pixels")
    for i, b in enumerate(data.get("blocks", [])):
        quad = b.get("quad")
        if not isinstance(b.get("text"), str) or not b["text"].strip():
            errors.append(f"block {i}: empty text")
        if not (isinstance(quad, list) and len(quad) == 4 and all(isinstance(p, list) and len(p) == 2 for p in quad)):
            errors.append(f"block {i}: quad must be four [x, y] points, clockwise from the top-left of the text")
        elif "size" in data and not all(0 <= p[0] <= data["size"][0] and 0 <= p[1] <= data["size"][1] for p in quad):
            errors.append(f"block {i}: quad outside the image")
        if b.get("direction") not in ("horizontal", "vertical"):
            errors.append(f"block {i}: direction must be horizontal or vertical")
        if not b.get("source"):
            errors.append(f"block {i}: source (engine name, or 'visual' for text added by eye) missing")
    if "size" not in data or "blocks" not in data:
        errors.append("top level needs size [W, H] and blocks")
    return data, errors


def bbox(block):
    xs, ys = [p[0] for p in block["quad"]], [p[1] for p in block["quad"]]
    return [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]


def same_block(a, b, vertical):
    """Two neighbouring lines (columns when vertical) of one paragraph."""
    if vertical:
        a, b = [a[1], a[0], a[3], a[2]], [b[1], b[0], b[3], b[2]]
    ha, hb = a[3] - a[1], b[3] - b[1]
    gap = max(a[1], b[1]) - min(a[3], b[3])
    shared = min(a[2], b[2]) - max(a[0], b[0])
    return max(ha, hb) < 1.5 * min(ha, hb) and -0.3 * min(ha, hb) <= gap < 0.8 * min(ha, hb) and shared > 0.3 * min(a[2] - a[0], b[2] - b[0])


def init(root, force):
    out = os.path.join(root, "items.json")
    if os.path.exists(out) and not force:
        sys.exit("items.json exists; it is the source of truth, pass --force to replace it")
    data, errors = check_ocr(os.path.join(root, "ocr.json"), os.path.join(root, read(os.path.join(root, "project.json"))["master"]))
    if errors:
        sys.exit("\n".join(errors))
    blocks = data["blocks"]
    group = list(range(len(blocks)))
    for i, a in enumerate(blocks):
        for j in range(i):
            if a["direction"] == blocks[j]["direction"] and same_block(bbox(a), bbox(blocks[j]), a["direction"] == "vertical"):
                gi, gj = group[i], group[j]
                group = [gj if g == gi else g for g in group]
    glossary_path = os.path.join(root, "glossary.json")
    glossary = {k.lower(): v for k, v in read(glossary_path).items()} if os.path.exists(glossary_path) else {}
    items = []
    for g in sorted(set(group), key=group.index):
        lines = [b for b, gb in zip(blocks, group) if gb == g]
        lines.sort(key=lambda b: -bbox(b)[0] if b["direction"] == "vertical" else bbox(b)[1])
        source = lines[0]["text"].strip()
        for b in lines[1:]:
            text = b["text"].strip()
            source += (" " if source[-1].isascii() and text[0].isascii() else "") + text
        item = dict(id=len(items) + 1, source=source, category="", style="", action="pending", target="", boxes=[bbox(b) for b in lines])
        if source.lower() in glossary:
            item.update(action="translate", target=glossary[source.lower()], origin="glossary")
        items.append(item)
    with open(out, "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in items) + "\n]\n")
    print(len(items), "items from", len(blocks), "OCR blocks ->", out)


def problems(root, conf, items, styles):
    """Errors and warnings in the styles and the item list, checked against the master and the glossary."""
    W, H = Image.open(os.path.join(root, conf["master"])).size
    glossary_path = os.path.join(root, "glossary.json")
    glossary = {k.lower(): v for k, v in read(glossary_path).items()} if os.path.exists(glossary_path) else {}
    errors, warnings, seen, glyphs = [], [], set(), {}
    for name, st in styles.items():
        try:
            glyphs[name] = TTFont(st["font"], fontNumber=st.get("font_index", 0), lazy=True).getBestCmap() or {}
        except (KeyError, OSError, TTLibError):
            errors.append(f"style {name!r}: font {st.get('font')!r} cannot be read, look up its path and index with fonts.py")
    for it in items:
        tag = f"item {it.get('id')} {it.get('source', '')[:24]!r}:"
        if not isinstance(it.get("id"), int) or not 0 < it["id"] < 65536 or it["id"] in seen:
            errors.append(f"{tag} id must be a unique integer 1..65535")
        seen.add(it.get("id"))
        if it.get("action") not in ACTIONS:
            errors.append(f"{tag} action must be one of {ACTIONS}")
        boxes = it.get("boxes") or []
        if not boxes or not all(len(b) == 4 and 0 <= b[0] < b[2] <= W and 0 <= b[1] < b[3] <= H for b in boxes):
            errors.append(f"{tag} boxes must be [x0, y0, x1, y1] in master pixels, one per line of the original text")
        if it.get("action") == "translate":
            if not (it.get("target") or "").strip():
                errors.append(f"{tag} translate without target")
            if it.get("style") not in styles:
                errors.append(f"{tag} style {it.get('style')!r} is not in styles.json")
            elif it["style"] in glyphs:
                absent = sorted({ch for ch in it.get("target") or "" if not ch.isspace() and ord(ch) not in glyphs[it["style"]]})
                if absent:
                    errors.append(f"{tag} the font of style {it['style']!r} has no glyph for {''.join(absent)!r}")
            if not it.get("glyph_px") and not it.get("layout", {}).get("size"):
                errors.append(f"{tag} needs glyph_px (height of the original glyphs) or layout.size")
            if it.get("origin") not in ORIGINS:
                warnings.append(f"{tag} origin not recorded, expected one of {ORIGINS}")
            known = glossary.get(it.get("source", "").lower())
            if known and known != it.get("target", "").replace("\n", ""):
                warnings.append(f"{tag} target {it['target']!r} differs from the glossary's {known!r}")
        elif not it.get("reason"):
            warnings.append(f"{tag} {it.get('action')} without a reason")
        if it.get("options") and not it.get("decision"):
            (errors if conf.get("review_confirmed") else warnings).append(f"{tag} has options but no decision from the user")
    return errors, warnings


def check(root):
    conf, items, styles = (read(os.path.join(root, n)) for n in ("project.json", "items.json", "styles.json"))
    errors, warnings = problems(root, conf, items, styles)
    counts = {a: sum(it.get("action") == a for it in items) for a in ACTIONS}
    print("\n".join(["warning: " + w for w in warnings] + ["error: " + e for e in errors]))
    print(len(items), "items", counts, "| review confirmed:", conf.get("review_confirmed") or "no")
    sys.exit(1 if errors else 0)


def review(root):
    items = read(os.path.join(root, "items.json"))

    def rank(it):
        if it["action"] != "translate":
            return ACTIONS[::-1].index(it["action"])  # pending, then keep
        return 2 + (ORIGINS[::-1].index(it["origin"]) if it.get("origin") in ORIGINS else 0)

    print("| id | source | action | target | origin | note |\n|---|---|---|---|---|---|")
    for it in sorted(items, key=lambda it: (rank(it), it["id"])):
        cells = [str(it["id"]), it["source"], it["action"], it.get("target", "").replace("\n", "⏎"), it.get("origin", ""),
                 it.get("reason") or it.get("ref", "")]
        print("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    for it in items:
        if it.get("issue"):
            print(f"\nissue {it['id']} {it['source']!r} -> {it.get('target', '')!r}: {it['issue']}")
            for opt in it.get("options", []):
                print(f"  - {opt['name']}{' (recommended)' if opt['name'] == it.get('recommended') else ''}: {opt['effect']}")
            if it.get("decision"):
                print(f"  decided: {it['decision']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check-ocr", help="validate an OCR result, whichever engine or agent wrote it")
    p.add_argument("ocr")
    p.add_argument("master", nargs="?", help="also require the coordinates to be in this image's pixels")
    p = sub.add_parser("init", help="items.json from PROJECT/ocr.json, lines grouped into blocks")
    p.add_argument("project")
    p.add_argument("--force", action="store_true", help="replace an existing items.json")
    sub.add_parser("check", help="validate styles.json and items.json against the master and the glossary").add_argument("project")
    sub.add_parser("review", help="table for the human review, least certain first").add_argument("project")
    args = ap.parse_args()
    if args.cmd == "check-ocr":
        data, errors = check_ocr(args.ocr, args.master)
        print("\n".join(errors) or f"ok: {len(data['blocks'])} blocks")
        sys.exit(1 if errors else 0)
    elif args.cmd == "init":
        init(args.project, args.force)
    elif args.cmd == "check":
        check(args.project)
    else:
        review(args.project)


if __name__ == "__main__":
    main()
