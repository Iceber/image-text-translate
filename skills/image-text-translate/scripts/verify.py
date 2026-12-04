# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95"]
# ///
"""Checks after a build: output spec against the master, every changed pixel accounted for, items needing attention.

Exit status 1 when a check fails.
"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
from PIL import Image

from common import load, open_master, result_path

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("project")
root = ap.parse_args().project
conf, items, _ = load(root)
built = result_path(root)
names = {it["id"]: it["source"] for it in items}
master_path = os.path.join(root, conf["master"])
stem = os.path.splitext(os.path.basename(conf["master"]))[0]
src, native, _ = open_master(root, conf)
suffix = ".tif" if src.mode == "CMYK" else ".png"
out = Image.open(os.path.join(root, "out", f"{stem}_{conf['target_language']}{suffix}"))
ok = True


def spec(im):
    icc = im.info.get("icc_profile")
    dpi = im.info.get("dpi")
    return dict(format=im.format, mode=im.mode, size=im.size, dpi=tuple(round(float(v)) for v in dpi) if dpi else None,
                icc=hashlib.sha1(icc).hexdigest()[:10] if icc else None)


a, b = spec(src), spec(out)
for k in a:
    expected = ("TIFF" if suffix == ".tif" else "PNG") if k == "format" else a[k]
    same = expected == b[k]
    ok &= same
    print(f"{k:7s} master {a[k]!s:22s} output {b[k]!s:22s} {'ok' if same else 'DIFFERENT'}")
print("file size: master %.1f MB, output %.1f MB" % (os.path.getsize(master_path) / 1e6, os.path.getsize(out.filename) / 1e6))

work, ext = os.path.dirname(built), os.path.splitext(built)[1]
native = native.reshape(native.shape[0], native.shape[1], -1)
result, erased = (np.asarray(Image.open(os.path.join(work, n + ext))).reshape(native.shape) for n in ("result", "erased"))
owner = np.asarray(Image.open(os.path.join(work, "owner.png")))
changed, wiped = (result != native).any(axis=2), (erased != native).any(axis=2)
stray = int((changed & ~wiped & (owner == 0)).sum())
ok &= stray == 0
print("pixels changed %.2f%% (erased %.2f%%, drawn %.2f%%); changed outside erased and drawn areas: %d %s"
      % (changed.mean() * 100, wiped.mean() * 100, (owner > 0).mean() * 100, stray, "ok" if stray == 0 else "UNEXPLAINED"))
decoded = np.asarray(out)
decoded = decoded.reshape(decoded.shape[0], decoded.shape[1], -1).astype(np.int16)
loss = np.abs(decoded - result)
ok &= not loss.any()
print("output file vs lossless result: mean difference %.2f, max %d (0 for lossless formats)" % (loss.mean(), loss.max()))

with open(os.path.join(work, "state.json"), encoding="utf-8") as f:
    state = json.load(f)
for title, ids in (("no text found at the boxes, left untouched", state["undetected"]),
                   ("translation does not fit its region", state["overflow"]),
                   ("no plain background to widen into", [int(k) for k, p in state["plans"].items() if p.get("widen_failed")]),
                   ("drawn over another item's text", [int(k) for k in state["overlaps"]])):
    for i in ids:
        ok = False
        print(f"!! {title}: {i} {names[i]}")
for it in items:
    if it["action"] == "pending":
        print(f"pending, kept as in the master: {it['id']} {it['source']}")
print("verify:", "passed" if ok else "FAILED")
sys.exit(0 if ok else 1)
