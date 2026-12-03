# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==13.0.0"]
# ///
"""fonts.py NAME_PART ... -> installed font files whose family or style name contains every given part (path, index, name)."""
import glob
import os
import sys

from PIL import ImageFont

DIRS = ("/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts"),
        "/System/Library/AssetsV2/com_apple_MobileAsset_Font7")
wanted = [a.lower() for a in sys.argv[1:]]
for folder in DIRS:
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.[to]t[fc]"), recursive=True)):
        for index in range(64):
            try:
                name = " ".join(n or "" for n in ImageFont.truetype(path, 20, index=index).getname())
            except OSError:
                break
            if all(w in name.lower() for w in wanted):
                print(f"{path}\t{index}\t{name}")
            if not path.endswith("c"):
                break
