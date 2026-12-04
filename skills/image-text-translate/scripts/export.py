# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95"]
# ///
"""Extra deliverables listed under "exports" in project.json, converted from the lossless result.

export entry: {"name": "file.ext", "profile": "sRGB" or a path to an .icc, "size": [W, H], "quality": 1-100}; all but name optional
"""
import argparse
import os
import shutil
import sys

from PIL import Image, ImageCms

from common import SRGB, load, result_path, to_profile

FORMATS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp")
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
        im = Image.open(result)
        options = {"quality": e.get("quality", 95 if ext in (".jpg", ".jpeg") else 90), **({"dpi": im.info["dpi"]} if "dpi" in im.info else {})}
        if ext in (".jpg", ".jpeg"):
            options["optimize"] = True
        if ext.startswith(".tif"):
            options["compression"] = "tiff_adobe_deflate"
        if e.get("profile"):
            im = to_profile(im, SRGB if e["profile"] == "sRGB" else ImageCms.ImageCmsProfile(e["profile"]))
        if e.get("size"):
            im = im.resize(tuple(e["size"]), Image.LANCZOS)
        im.save(dst, icc_profile=im.info.get("icc_profile"), **options)
    print(dst, "%.1f MB" % (os.path.getsize(dst) / 1e6))
