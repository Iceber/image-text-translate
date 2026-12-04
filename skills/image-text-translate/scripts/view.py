# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95"]
# ///
"""Images for looking at the work: review preview, sweep tiles, before/after sheets, measuring aids."""
import argparse
import os
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from common import load, open_master, result_path

ACTION_COLOR = {"translate": (0, 170, 60), "keep": (120, 120, 120), "pending": (255, 100, 0)}


def tiles(img, prefix, tile, scale):
    os.makedirs(os.path.dirname(prefix) or ".", exist_ok=True)
    step = tile - 60
    for r, y in enumerate(range(0, max(img.height - 60, 1), step)):
        for c, x in enumerate(range(0, max(img.width - 60, 1), step)):
            part = img.crop((x, y, min(x + tile, img.width), min(y + tile, img.height)))
            name = f"{prefix}_r{r}c{c}.jpg"
            part.resize((round(part.width * scale), round(part.height * scale)), Image.LANCZOS).save(name, quality=90)
            print(name, (x, y, x + part.width, y + part.height))


def sheet(parts, path, width=1600):
    """Stack images into pages no wider than width, flowing left to right."""
    rows, row, x = [], [], 0
    for p in parts:
        if row and x + p.width > width:
            rows.append(row)
            row, x = [], 0
        row.append(p)
        x += p.width + 8
    rows.append(row)
    out = Image.new("RGB", (max(sum(p.width + 8 for p in r) for r in rows), sum(max(p.height for p in r) + 8 for r in rows)), "magenta")
    y = 0
    for r in rows:
        x = 0
        for p in r:
            out.paste(p, (x, y))
            x += p.width + 8
        y += max(p.height for p in r) + 8
    out.save(path, quality=90)
    print(path, out.size)


def preview(root):
    conf, items, _ = load(root)
    _, _, rgb = open_master(root, conf)
    img = Image.fromarray(rgb.copy())
    d = ImageDraw.Draw(img)
    for it in items:
        color = ACTION_COLOR[it["action"]]
        size = max(14, min(40, round(0.8 * min(b[3] - b[1] for b in it["boxes"]))))
        font = ImageFont.load_default(size)
        for b in it["boxes"]:
            d.rectangle((b[0] - 2, b[1] - 2, b[2] + 2, b[3] + 2), outline=color, width=max(2, size // 10))
        x, y = min(b[0] for b in it["boxes"]), min(b[1] for b in it["boxes"])
        w = d.textlength(str(it["id"]), font=font)
        d.rectangle((x - w - 8, y - 2, x - 2, y + size + 2), fill=color)
        d.text((x - w - 5, y - 1), str(it["id"]), font=font, fill="white")
    path = os.path.join(root, "work", "preview")
    if max(img.size) <= 2600:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img.save(path + ".jpg", quality=92)
        print(path + ".jpg", img.size)
    else:
        tiles(img, path, 1400, 1.0)


def compare(root, ids):
    conf, items, _ = load(root)
    # both rows go through the same plain conversion so a CMYK master compares like with like
    rgb = np.asarray(Image.open(os.path.join(root, conf["master"])).convert("RGB"))
    after = np.asarray(Image.open(result_path(root)).convert("RGB"))
    parts = []
    for it in items:
        if (ids and it["id"] not in ids) or (not ids and it["action"] != "translate"):
            continue
        x0, y0 = max(min(b[0] for b in it["boxes"]) - 60, 0), max(min(b[1] for b in it["boxes"]) - 40, 0)
        x1, y1 = max(b[2] for b in it["boxes"]) + 60, max(b[3] for b in it["boxes"]) + 40
        pair = Image.fromarray(np.vstack([rgb[y0:y1, x0:x1], after[y0:y1, x0:x1]]))
        scale = min(3.0, max(1.0, 160 / pair.height))
        pair = pair.resize((round(pair.width * scale), round(pair.height * scale)), Image.LANCZOS)
        ImageDraw.Draw(pair).text((3, 2), str(it["id"]), font=ImageFont.load_default(16), fill="magenta")
        parts.append(pair)
    for n in range(0, len(parts), 40):
        sheet(parts[n:n + 40], os.path.join(root, "work", f"compare_{n // 40}.jpg"))


def box(spec):
    x0, y0, x1, y1 = map(int, spec.split(","))
    return x0, y0, x1, y1


ap = argparse.ArgumentParser(description=__doc__)
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("preview", help="work/preview*.jpg: every item boxed and numbered on the master").add_argument("project")
p = sub.add_parser("tiles", help="overlapping tiles of an image, for finding text the OCR missed")
p.add_argument("image")
p.add_argument("prefix")
p.add_argument("tile", nargs="?", type=int, default=1100)
p.add_argument("scale", nargs="?", type=float, default=1.0)
p = sub.add_parser("compare", help="work/compare_*.jpg: master above result around each item")
p.add_argument("project")
p.add_argument("ids", nargs="*", type=int, metavar="ID")
p = sub.add_parser("ruler", help="crops with a ruler on the left, one block = 5 px")
p.add_argument("image")
p.add_argument("out")
p.add_argument("scale", type=int)
p.add_argument("boxes", nargs="+", type=box, metavar="X0,Y0,X1,Y1")
p = sub.add_parser("colors", help="dominant colours inside each box")
p.add_argument("image")
p.add_argument("boxes", nargs="+", type=box, metavar="X0,Y0,X1,Y1")
args = ap.parse_args()
if args.cmd == "preview":
    preview(args.project)
elif args.cmd == "tiles":
    tiles(Image.open(args.image).convert("RGB"), args.prefix, args.tile, args.scale)
elif args.cmd == "compare":
    compare(args.project, set(args.ids))
elif args.cmd == "ruler":
    img, parts = Image.open(args.image).convert("RGB"), []
    for x0, y0, x1, y1 in args.boxes:
        crop = img.crop((x0, y0, x1, y1)).resize(((x1 - x0) * args.scale, (y1 - y0) * args.scale), Image.LANCZOS)
        part = Image.new("RGB", (crop.width + 24, crop.height), "white")
        d = ImageDraw.Draw(part)
        for i in range(0, y1 - y0, 5):
            d.rectangle((0, i * args.scale, 19, (i + 5) * args.scale - 1), fill="black" if (i // 5) % 2 == 0 else "yellow")
        part.paste(crop, (24, 0))
        parts.append(part)
    sheet(parts, args.out, width=1)
else:
    img = np.asarray(Image.open(args.image).convert("RGB"))
    for x0, y0, x1, y1 in args.boxes:
        px = img[y0:y1, x0:x1].reshape(-1, 3)
        q = Counter(map(tuple, (px // 12 * 12 + 6).tolist()))
        print(f"{x0},{y0},{x1},{y1}", " ".join(f"{c}:{n * 100 // len(px)}%" for c, n in q.most_common(14)))
