# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95"]
# ///
"""Glyph height of the original text of every item, from the same text masks the eraser uses.

Latin text gives the capital height, CJK text the full height of the line.
Thin small text reads too tall here; check a few per style with `view.py ruler` and correct by hand.
"""
import argparse
import json
import math
import os

import cv2
import numpy as np

from common import detect, load, open_master, padded

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("project")
ap.add_argument("--write", action="store_true", help="fill glyph_px of the items that have none")
ap.add_argument("--force", action="store_true", help="with --write, replace every glyph_px")
args = ap.parse_args()
root = args.project
conf, items, styles = load(root)
_, _, rgb = open_master(root, conf)
gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def glyph_height(mask, cjk):
    ys, xs = np.nonzero(mask)
    if len(xs) < 20:
        return None
    _, vecs, vals = cv2.PCACompute2(np.stack([xs, ys], 1).astype(np.float32), mean=None)
    angle = math.degrees(math.atan2(vecs[0, 1], vecs[0, 0]))
    angle = angle - 180 if angle > 90 else angle + 180 if angle < -90 else angle
    m = mask.astype(np.uint8) * 255
    if math.sqrt(vals[0, 0] / max(vals[1, 0], 1e-6)) > 2.5 and abs(angle) > 4:  # level a slanted line first
        h, w = m.shape
        size = int(math.hypot(h, w)) + 4
        mat = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        mat[0, 2] += size / 2 - w / 2
        mat[1, 2] += size / 2 - h / 2
        m = cv2.warpAffine(m, mat, (size, size), flags=cv2.INTER_LINEAR)
    rows = (m > 127).sum(axis=1)
    peak = rows.max()
    if cjk:  # strokes leave empty rows inside a glyph, so take the whole extent
        on = np.nonzero(rows >= max(1, 0.03 * peak))[0]
        return int(on[-1] - on[0] + 1)
    # contiguous band around the densest row: stops below the ascender line and above descenders
    top = base = int(np.argmax(rows))
    while top > 0 and rows[top - 1] >= max(2, 0.06 * peak):
        top -= 1
    while base < len(rows) - 1 and rows[base + 1] >= 0.35 * peak:
        base += 1
    return base - top + 1


for it in items:
    if it.get("style") not in styles:
        continue
    st = styles[it["style"]]
    cjk = any(ord(ch) >= 0x2E80 for ch in it["source"])
    lines = [glyph_height(detect(rgb, gray, st, padded(b, st["pad"], rgb.shape)), cjk) for b in it["boxes"]]
    found = [h for h in lines if h]
    px = float(np.median(found)) if found else None
    note = "no text found" if not found else "lines differ" if max(found) > 1.25 * min(found) else ""
    print(f"{it['id']:4d} {it['style']:10s} now={it.get('glyph_px')} measured={px} lines={lines} {it['source'][:28]} {note}")
    if args.write and px and (args.force or not it.get("glyph_px")):
        it["glyph_px"] = px
if args.write:
    with open(os.path.join(root, "items.json"), "w", encoding="utf-8") as f:
        f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in items) + "\n]\n")
