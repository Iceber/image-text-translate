# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==13.0.0"]
# ///
"""Installed font files (path, index, name) whose family or style name contains every given part."""
import argparse
import glob
import os
import sys

from PIL import ImageFont

import runtime  # UTF-8 output

DIRS = {
    "darwin": ("/System/Library/Fonts", "/Library/Fonts", "~/Library/Fonts", "/System/Library/AssetsV2/com_apple_MobileAsset_Font7"),
    "linux": ("/usr/share/fonts", "/usr/local/share/fonts", "~/.local/share/fonts", "~/.fonts"),
    "win32": (r"%WINDIR%\Fonts", r"%LOCALAPPDATA%\Microsoft\Windows\Fonts"),
}
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("part", nargs="*", help="part of a font name, in any case; without any, every font is listed")
wanted = [p.lower() for p in ap.parse_args().part]
for folder in DIRS[sys.platform]:
    for path in sorted(glob.glob(os.path.join(os.path.expandvars(os.path.expanduser(folder)), "**", "*.[to]t[fc]"), recursive=True)):
        for index in range(64):
            try:
                name = " ".join(n or "" for n in ImageFont.truetype(path, 20, index=index).getname())
            except OSError:
                break
            if all(w in name.lower() for w in wanted):
                print(f"{path}\t{index}\t{name}")
            if not path.endswith("c"):
                break
