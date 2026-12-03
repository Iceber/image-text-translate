# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95"]
# ///
"""Images for looking at the work: review preview, sweep tiles, before/after sheets, measuring aids.

usage: view.py preview PROJECT                    work/preview*.jpg: every item boxed and numbered on the master
       view.py tiles IMAGE PREFIX [TILE] [SCALE]  overlapping tiles of an image, for finding text the OCR missed
       view.py compare PROJECT [ID ...]           work/compare_*.jpg: master above result around each item
       view.py ruler IMAGE OUT SCALE BOX ...      crops with a ruler on the left, one block = 5 px (BOX = x0,y0,x1,y1)
       view.py colors IMAGE BOX ...               dominant colours inside each box
"""
import os
import sys
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from common import load, open_master

LABEL_FONT = "/System/Library/Fonts/Helvetica.ttc"
ACTION_COLOR = {"translate": (0, 170, 60), "keep": (120, 120, 120), "pending": (255, 100, 0)}


def tiles(img, prefix, tile, scale):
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
        font = ImageFont.truetype(LABEL_FONT, size)
        for b in it["boxes"]:
            d.rectangle((b[0] - 2, b[1] - 2, b[2] + 2, b[3] + 2), outline=color, width=max(2, size // 10))
        x, y = min(b[0] for b in it["boxes"]), min(b[1] for b in it["boxes"])
        w = d.textlength(str(it["id"]), font=font)
        d.rectangle((x - w - 8, y - 2, x - 2, y + size + 2), fill=color)
        d.text((x - w - 5, y - 1), str(it["id"]), font=font, fill="white")
    path = os.path.join(root, "work", "preview")
    if max(img.size) <= 2600:
        img.save(path + ".jpg", quality=92)
        print(path + ".jpg", img.size)
    else:
        tiles(img, path, 1400, 1.0)


def compare(root, ids):
    conf, items, _ = load(root)
    # both rows go through the same plain conversion so a CMYK master compares like with like
    rgb = np.asarray(Image.open(os.path.join(root, conf["master"])).convert("RGB"))
    result = next(p for p in (os.path.join(root, "work", "result" + e) for e in (".tif", ".png")) if os.path.exists(p))
    after = np.asarray(Image.open(result).convert("RGB"))
    parts = []
    for it in items:
        if (ids and it["id"] not in ids) or (not ids and it["action"] != "translate"):
            continue
        x0, y0 = max(min(b[0] for b in it["boxes"]) - 60, 0), max(min(b[1] for b in it["boxes"]) - 40, 0)
        x1, y1 = max(b[2] for b in it["boxes"]) + 60, max(b[3] for b in it["boxes"]) + 40
        pair = Image.fromarray(np.vstack([rgb[y0:y1, x0:x1], after[y0:y1, x0:x1]]))
        scale = min(3.0, max(1.0, 160 / pair.height))
        pair = pair.resize((round(pair.width * scale), round(pair.height * scale)), Image.LANCZOS)
        ImageDraw.Draw(pair).text((3, 2), str(it["id"]), font=ImageFont.truetype(LABEL_FONT, 16), fill="magenta")
        parts.append(pair)
    for n in range(0, len(parts), 40):
        sheet(parts[n:n + 40], os.path.join(root, "work", f"compare_{n // 40}.jpg"))


def boxes(specs):
    return [tuple(map(int, s.split(","))) for s in specs]


cmd, args = sys.argv[1], sys.argv[2:]
Image.MAX_IMAGE_PIXELS = None
if cmd == "preview":
    preview(args[0])
elif cmd == "tiles":
    tiles(Image.open(args[0]).convert("RGB"), args[1], int(args[2]) if len(args) > 2 else 1100, float(args[3]) if len(args) > 3 else 1.0)
elif cmd == "compare":
    compare(args[0], {int(a) for a in args[1:]})
elif cmd == "ruler":
    img, scale, parts = Image.open(args[0]).convert("RGB"), int(args[2]), []
    for x0, y0, x1, y1 in boxes(args[3:]):
        crop = img.crop((x0, y0, x1, y1)).resize(((x1 - x0) * scale, (y1 - y0) * scale), Image.LANCZOS)
        part = Image.new("RGB", (crop.width + 24, crop.height), "white")
        d = ImageDraw.Draw(part)
        for i in range(0, y1 - y0, 5):
            d.rectangle((0, i * scale, 19, (i + 5) * scale - 1), fill="black" if (i // 5) % 2 == 0 else "yellow")
        part.paste(crop, (24, 0))
        parts.append(part)
    sheet(parts, args[1], width=1)
elif cmd == "colors":
    img = np.asarray(Image.open(args[0]).convert("RGB"))
    for spec, (x0, y0, x1, y1) in zip(args[1:], boxes(args[1:])):
        px = img[y0:y1, x0:x1].reshape(-1, 3)
        q = Counter(map(tuple, (px // 12 * 12 + 6).tolist()))
        print(spec, " ".join(f"{c}:{n * 100 // len(px)}%" for c, n in q.most_common(14)))
else:
    sys.exit(__doc__)
