# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95"]
# ///
"""Extra deliverables listed under "exports" in project.json, converted from the lossless result with macOS sips.

usage: export.py PROJECT
export entry: {"name": "file.ext", "profile": "sRGB" or a path to an .icc, "size": [W, H], "quality": 1-100}; all but name optional
"""
import os
import shutil
import subprocess
import sys

from common import SRGB_ICC, load

FORMATS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".tif": "tiff", ".tiff": "tiff", ".heic": "heic", ".bmp": "bmp"}
root = sys.argv[1].rstrip("/")
conf, _, _ = load(root)
result = next(p for p in (os.path.join(root, "work", "result" + e) for e in (".tif", ".png")) if os.path.exists(p))
for e in conf.get("exports", []):
    dst = os.path.join(root, "out", e["name"])
    ext = os.path.splitext(dst)[1].lower()
    if set(e) == {"name"} and ext == os.path.splitext(result)[1]:
        shutil.copyfile(result, dst)
    else:
        cmd = ["sips", "-s", "format", FORMATS[ext]]
        if e.get("profile"):
            cmd += ["-m", SRGB_ICC if e["profile"] == "sRGB" else e["profile"]]
        if e.get("quality"):
            cmd += ["-s", "formatOptions", str(e["quality"])]
        if e.get("size"):
            cmd += ["-z", str(e["size"][1]), str(e["size"][0])]
        subprocess.run(cmd + [result, "--out", dst], check=True, capture_output=True)
    print(dst, "%.1f MB" % (os.path.getsize(dst) / 1e6))
