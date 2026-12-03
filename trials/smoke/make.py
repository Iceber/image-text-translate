# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0"]
# ///
"""Synthetic self-test project: a lossy WebP with a Display P3 profile, text on a flat bubble and on a gradient.

usage: make.py   (writes the master and project files next to itself; then run render.py and verify.py on this folder)
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

here = os.path.dirname(os.path.abspath(__file__))
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
LATIN = "/System/Library/Fonts/HelveticaNeue.ttc"

w, h = 900, 760
arr = np.full((h, w, 3), 236, np.uint8)
arr[330:470] = np.linspace(80, 200, w).astype(np.uint8)[None, :, None] * np.array([0.6, 0.8, 1.0])  # gradient band
img = Image.fromarray(arr)
d = ImageDraw.Draw(img)
d.rounded_rectangle((60, 60, 700, 250), 18, fill=(255, 255, 255))
d.rounded_rectangle((60, 510, 196, 596), 14, fill=(255, 255, 255))
d.polygon([(60, 540), (46, 552), (60, 564)], fill=(255, 255, 255))  # tail of the incoming bubble
d.rounded_rectangle((704, 630, 840, 716), 14, fill=(149, 236, 105))
d.polygon([(840, 660), (854, 672), (840, 684)], fill=(149, 236, 105))
font = ImageFont.truetype(FONT, 44)
big = ImageFont.truetype(FONT, 52)
lines = [((90, 85), "这个功能今天下午就能上线，", font, (20, 20, 20)), ((90, 150), "你先看看效果", font, (20, 20, 20)),
         ((300, 372), "渐变背景上的标题", big, (255, 255, 255)),
         ((84, 528), "人呢", font, (20, 20, 20)), ((728, 648), "废了", font, (20, 20, 20))]
boxes = []
for pos, text, f, color in lines:
    d.text(pos, text, font=f, fill=color)
    boxes.append([round(v) for v in d.textbbox(pos, text, font=f)])
with open("/System/Library/ColorSync/Profiles/Display P3.icc", "rb") as f:
    img.save(os.path.join(here, "master.webp"), quality=90, icc_profile=f.read())


def dump(name, obj):
    with open(os.path.join(here, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


dump("project.json", dict(master="master.webp", source_language="zh-Hans", target_language="en", context={}, keep_rules=[], exports=[],
                          review_confirmed="synthetic test"))
dump("styles.json", {
    "message": dict(font=LATIN, k=1.1, mode="container", align="left", line_height=1.3, pad=8, grow=3),
    "heading": dict(font=LATIN, font_index=1, k=1.1, polarity="light", pad=8, grow=3, detect={"window": 91}),
})
dump("items.json", [
    dict(id=1, source="这个功能今天下午就能上线，你先看看效果", style="message", action="translate", origin="inferred",
         target="This feature can go live this afternoon, take a look at the result first",
         boxes=boxes[:2], glyph_px=42),
    dict(id=2, source="渐变背景上的标题", style="heading", action="translate", origin="inferred", target="Heading on a gradient",
         boxes=boxes[2:3], glyph_px=50),
    dict(id=3, source="人呢", style="message", action="translate", origin="inferred", target="You there?", boxes=boxes[3:4], glyph_px=42,
         layout={"widen": {"right": 150}}),
    dict(id=4, source="废了", style="message", action="translate", origin="inferred", target="It's done for", boxes=boxes[4:5], glyph_px=42,
         layout={"widen": {"left": 170}}),
])
