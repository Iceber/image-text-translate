# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95"]
# ///
"""Extra deliverables listed under "exports" in project.json, converted from the lossless result with macOS sips.

export entry: {"name": "file.ext", "profile": "sRGB" or a path to an .icc, "size": [W, H], "quality": 1-100}; all but name optional
"""
import argparse
import os
import shutil
import subprocess
import sys

from common import SRGB_ICC, load, result_path

FORMATS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".tif": "tiff", ".tiff": "tiff", ".heic": "heic", ".bmp": "bmp"}
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("project")
root = ap.parse_args().project
exports = load(root)[0].get("exports", [])
result = result_path(root)
bad = [e["name"] for e in exports if os.path.basename(e["name"]) != e["name"] or os.path.splitext(e["name"])[1].lower() not in FORMATS]
if bad:
    sys.exit(f"export names must be plain file names ending in {', '.join(FORMATS)}: {bad}")
for e in exports:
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
