"""One-off: turn the original Leonida work files into this project's items/styles/glossary (master pixel units).

usage: convert_legacy.py OLD_WORKSPACE   (the folder holding leonida_place_names_zh.json and leonida_zh_work/)
"""
import json
import math
import os
import sys

import numpy as np

here = os.path.dirname(os.path.abspath(__file__))
old = sys.argv[1]
work = os.path.join(old, "leonida_zh_work")
sys.path.insert(0, work)
os.chdir(work)
ns = {}
with open("build_master.py", encoding="utf-8") as f:
    exec(f.read().split("\ndef labels")[0], ns)  # the data tables of the original script, without running it
from places import PLACES  # noqa: E402

AFF, S, STYLES, OVERRIDES = ns["AFF"], ns["S"], ns["STYLES"], ns["OVERRIDES"]
with open(os.path.join(old, "leonida_place_names_zh.json"), encoding="utf-8") as f:
    data = json.load(f)
with open(os.path.join(old, "待确认.json"), encoding="utf-8") as f:
    pending = json.load(f)
origin = {**dict.fromkeys(pending["有网上依据"], "web"), **dict.fromkeys(pending["按已有地名推出"], "inferred")}
KEEP_REASON = {"Flam": "缩写", "VCIA": "缩写", "Burial Creek": "查不到可靠译名，用户要求保留"}

DETECT = {
    "county": {"min": [228, 228, 228]}, "city": {"min": [228, 228, 228]},
    "small": {"min": [186, 196, 130], "max": [255, 255, 232], "linear": [[1, 1, -2, 16]]},
    "poi": {"min": [178, 188, 205]}, "water": {"window": 43, "delta": 14},
}
styles = {}
for name, st in STYLES.items():
    out = dict(font=st["font"][0], font_index=st["font"][1], k=st["k"], polarity="dark" if name == "water" else "light",
               detect=DETECT[name], erase="inpaint", grow=max(1, round(st["grow"] * S)), shadow_grow=round(st["sgrow"] * S),
               pad=round(st["pad"] * S), track=st["track"])
    if name == "water":
        out.update(drop_border=False, follow_angle=True, shear=st["shear"])
    if name == "county":
        out["spread"] = [0.86, 0.06, 0.42]
    if st["dark"]:
        out["dark"] = list(st["dark"])
    if st["stroke"]:
        out.update(stroke=round(st["stroke"] * S), stroke_opacity=st["stroke_op"], stroke_blur=st["stroke_blur"] * S)
    if st["shadow"]:
        dx, dy, blur, op = st["shadow"]
        out["shadow"] = [round(dx * S), round(dy * S), blur * S, op]
    styles[name] = out


def entries():
    for county in data["郡"]:
        name = next(k for k in county if k != "地点")
        yield name, county[name], "郡", "county", ns["COUNTY_PX"], [ns["COUNTY_BOXES"][name]]
        yield from places(county["地点"])
    for group in data["方位"].values():
        yield from places(group)


def places(group):
    for entry in group:
        name, zh = next(iter(entry.items()))
        yield name, zh, entry["type"], PLACES[name][0], entry["px"], PLACES[name][1]


items = []
for name, zh, category, style, px, boxes in entries():
    ov = OVERRIDES.get(name, {})
    assert not set(ov) - {"br", "pad", "size"}, ov
    mboxes = []
    for box in boxes:
        p = np.array([[box[0], box[1]], [box[2], box[3]]], float) @ AFF[:, :2].T + AFF[:, 2]
        mboxes.append([math.floor(p[0, 0]), math.floor(p[0, 1]), math.ceil(p[1, 0]), math.ceil(p[1, 1])])
    item = dict(id=len(items) + 1, source=name, category=category, style=style, action="translate" if zh else "keep",
                target=zh[:ov["br"]] + "\n" + zh[ov["br"]:] if ov.get("br") else zh, boxes=mboxes, glyph_px=round(px * S, 1))
    if zh:
        if name in origin:
            item["origin"] = origin[name]
    else:
        item["reason"] = KEEP_REASON[name]
    layout = {}
    size = round(ov.get("size", STYLES[style]["k"] * px) * S)
    if "size" in ov or round(STYLES[style]["k"] * item["glyph_px"]) != size:
        layout["size"] = size
    if "pad" in ov:
        layout["pad"] = round(ov["pad"] * S)
    if layout:
        item["layout"] = layout
    items.append(item)

glossary = {**data["州与核心城市"], **data["区域"]}
for it in items:
    if it["target"]:
        glossary[it["source"]] = it["target"].replace("\n", "")


def dump(name, obj, lines=None):
    with open(os.path.join(here, name), "w", encoding="utf-8") as f:
        if lines:  # one item per line keeps the list readable and diffable
            f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in obj) + "\n]\n")
        else:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write("\n")


dump("items.json", items, lines=True)
dump("styles.json", styles)
dump("glossary.json", glossary)
print(len(items), "items,", sum(it["action"] == "translate" for it in items), "to translate, scale", S)
