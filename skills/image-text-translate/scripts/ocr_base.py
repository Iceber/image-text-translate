"""What the built-in OCR engines share: their command line, reading a large image in overlapping tiles, and the ocr.json they write."""
import argparse
import json
import os

from PIL import Image

import runtime  # UTF-8 output

Image.MAX_IMAGE_PIXELS = None


def arguments(description):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("image")
    ap.add_argument("out", help="the ocr.json to write")
    ap.add_argument("--lang", default="en-US", help="languages of the text as BCP 47 tags, comma separated, e.g. en-US,zh-Hans")
    ap.add_argument("--tile", type=int, help="tile size in pixels, 0 for the whole image at once; without it, images above 3000 px are tiled")
    ap.add_argument("--scale", type=int, help="enlargement before recognition; without it, what suits the engine and the image size")
    return ap


def bounds(quad):
    return [f(p[i] for p in quad) for f in (min, max) for i in (0, 1)]


def overlap(a, b):
    ix, iy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    return ix * iy / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def read(args, recognize, source, tile, zoom):
    """Write args.out from recognize(image) -> (text, confidence, quad in that image's pixels) per line.

    A large image is read in tiles of the size the engine works best with, each enlarged zoom times.
    """
    img = Image.open(args.image).convert("RGB")
    W, H = img.size
    tile = args.tile if args.tile is not None else (tile if max(W, H) > 3000 else 0)
    scale = args.scale or (zoom if tile else 2 if max(W, H) <= 1600 else 1)
    step = tile * 11 // 16 if tile else max(W, H)
    found = []
    for ty in range(0, H, step):
        for tx in range(0, W, step):
            x1, y1 = (min(tx + tile, W), min(ty + tile, H)) if tile else (W, H)
            part = img.crop((tx, ty, x1, y1))
            for text, conf, quad in recognize(part.resize((part.width * scale, part.height * scale), Image.LANCZOS)):
                if not text.strip():  # a detected shape the engine could not read
                    continue
                quad = [[tx + x / scale, ty + y / scale] for x, y in quad]
                bx0, by0, bx1, by1 = bounds(quad)
                cut = (bx0 - tx < 4 and tx > 0) or (x1 - bx1 < 4 and x1 < W) or (by0 - ty < 4 and ty > 0) or (y1 - by1 < 4 and y1 < H)
                found.append((cut, text, conf, [[round(x), round(y)] for x, y in quad]))
    # the same text is seen in several tiles: prefer boxes not cut by a tile edge, then longer text
    found.sort(key=lambda d: (d[0], -len(d[1]), -d[2]))
    kept = []
    for d in found:
        if all(overlap(bounds(d[3]), bounds(k[3])) < 0.5 for k in kept):
            kept.append(d)
    kept.sort(key=lambda d: bounds(d[3])[1::-1])
    blocks = []
    for _, text, conf, quad in kept:
        x0, y0, x1, y1 = bounds(quad)
        blocks.append(dict(text=text, quad=quad, confidence=round(conf, 2),
                           direction="vertical" if len(text) > 1 and y1 - y0 > 1.5 * (x1 - x0) else "horizontal", source=source))
    with open(args.out, "w", encoding="utf-8") as f:
        f.write('{"image": %s, "size": [%d, %d], "blocks": [\n' % (json.dumps(os.path.basename(args.image), ensure_ascii=False), W, H))
        f.write(",\n".join(json.dumps(b, ensure_ascii=False) for b in blocks) + "\n]}\n")
    for b in blocks:
        print(b["quad"][0], b["quad"][2], b["confidence"], b["text"])
    print(len(blocks), "blocks ->", args.out)
