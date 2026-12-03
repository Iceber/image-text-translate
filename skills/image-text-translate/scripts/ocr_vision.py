# /// script
# requires-python = ">=3.12"
# dependencies = ["ocrmac==1.0.1", "pillow==13.0.0"]
# ///
"""Default OCR engine (macOS Vision). Any other engine or agent can replace it by writing the same file format.

Large images are read in overlapping tiles so small text is not lost.
"""
import argparse
import json
import os

from ocrmac import ocrmac
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("image")
ap.add_argument("out", help="the ocr.json to write")
ap.add_argument("--lang", default="en-US", help="languages of the text, comma separated, e.g. en-US,zh-Hans")
ap.add_argument("--tile", type=int, help="tile size in pixels, 0 for the whole image at once; 800 above 3000 px unless given")
ap.add_argument("--scale", type=int, help="enlargement before recognition; 2 for tiles and small images unless given")
args = ap.parse_args()

img = Image.open(args.image).convert("RGB")
W, H = img.size
tile = args.tile if args.tile is not None else (800 if max(W, H) > 3000 else 0)
scale = args.scale or (2 if tile or max(W, H) <= 1600 else 1)
step = tile * 11 // 16 if tile else max(W, H)
found = []
for ty in range(0, H, step):
    for tx in range(0, W, step):
        x1, y1 = (min(tx + tile, W), min(ty + tile, H)) if tile else (W, H)
        part = img.crop((tx, ty, x1, y1))
        tw, th = part.size
        for text, conf, (bx, by, bw, bh) in ocrmac.OCR(part.resize((tw * scale, th * scale), Image.LANCZOS), recognition_level="accurate",
                                                       language_preference=args.lang.split(",")).recognize():
            fx0, fx1 = tx + bx * tw, tx + (bx + bw) * tw
            fy0, fy1 = ty + (1 - by - bh) * th, ty + (1 - by) * th
            cut = (fx0 - tx < 4 and tx > 0) or (x1 - fx1 < 4 and x1 < W) or (fy0 - ty < 4 and ty > 0) or (y1 - fy1 < 4 and y1 < H)
            found.append((cut, text, conf, [round(fx0), round(fy0), round(fx1), round(fy1)]))


def overlap(a, b):
    ix, iy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    return ix * iy / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


# the same text is seen in several tiles: prefer boxes not cut by a tile edge, then longer text
found.sort(key=lambda d: (d[0], -len(d[1]), -d[2]))
kept = []
for d in found:
    if all(overlap(d[3], k[3]) < 0.5 for k in kept):
        kept.append(d)
kept.sort(key=lambda d: (d[3][1], d[3][0]))
blocks = [dict(text=text, quad=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], confidence=round(conf, 2),
               direction="vertical" if len(text) > 1 and y1 - y0 > 1.5 * (x1 - x0) else "horizontal", source="apple-vision")
          for _, text, conf, (x0, y0, x1, y1) in kept]
with open(args.out, "w", encoding="utf-8") as f:
    f.write('{"image": %s, "size": [%d, %d], "blocks": [\n' % (json.dumps(os.path.basename(args.image), ensure_ascii=False), W, H))
    f.write(",\n".join(json.dumps(b, ensure_ascii=False) for b in blocks) + "\n]}\n")
for b in blocks:
    print(b["quad"][0], b["quad"][2], b["confidence"], b["text"])
print(len(blocks), "blocks ->", args.out)
