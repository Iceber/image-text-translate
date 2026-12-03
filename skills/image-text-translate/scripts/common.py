"""Project files, the master image and text detection, shared by the other scripts."""
import json
import os
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
SRGB_ICC = "/System/Library/ColorSync/Profiles/sRGB Profile.icc"
# every length is in master pixels; k = target font size / glyph height of the original text
STYLE_DEFAULTS = dict(
    font_index=0, k=1.0, polarity="dark", detect={}, drop_border=True, erase="auto", grow=2, shadow_grow=0, pad=4,
    fill=None, dark=None, stroke=0, stroke_opacity=0, stroke_blur=0, shadow=None, track=0.0, spread=None, shear=0,
    follow_angle=False, mode="label", align="center", line_height=1.16,
)


def load(root):
    """project.json, the item list and the styles with defaults filled in."""
    def read(name):
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return json.load(f)
    styles = {name: {**STYLE_DEFAULTS, **st} for name, st in read("styles.json").items()}
    return read("project.json"), read("items.json"), styles


def result_path(root):
    """The lossless result of the last build; exits when nothing has been built yet."""
    for ext in (".tif", ".png"):
        path = os.path.join(root, "work", "result" + ext)
        if os.path.exists(path):
            return path
    sys.exit(f"nothing built in {root} yet: run render.py first")


def open_master(root, conf):
    """The master, its pixels as stored (H, W, C) and an RGB view of them for detection and inpainting."""
    path = os.path.join(root, conf["master"])
    src = Image.open(path)
    native = np.asarray(src)
    if src.mode not in ("RGB", "RGBA", "CMYK", "L", "LA") or native.dtype != np.uint8:
        sys.exit(f"unsupported master pixel format: {src.mode} {native.dtype}")
    if native.ndim == 2:
        native = native[..., None]
    if src.mode == "CMYK":
        if not src.info.get("icc_profile"):
            sys.exit("CMYK master without an embedded ICC profile")
        rgb_path = os.path.join(root, "work", "master_rgb.png")
        if not os.path.exists(rgb_path) or os.path.getmtime(rgb_path) < os.path.getmtime(path):
            os.makedirs(os.path.dirname(rgb_path), exist_ok=True)
            subprocess.run(["sips", "-s", "format", "png", "-m", SRGB_ICC, path, "--out", rgb_path], check=True, capture_output=True)
        rgb = np.asarray(Image.open(rgb_path).convert("RGB"))
    elif src.mode in ("L", "LA"):
        rgb = np.repeat(native[..., :1], 3, axis=2)
    else:
        rgb = native[..., :3]
    return src, native, rgb


def padded(box, pad, shape):
    return (max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, shape[1]), min(box[3] + pad, shape[0]))


def detect(img, gray, st, box):
    """Mask of the text pixels inside box (x0, y0, x1, y1) according to the style's detect rule."""
    x0, y0, x1, y1 = box
    rule = st["detect"]
    if "min" in rule or "max" in rule or "linear" in rule:
        sub = img[y0:y1, x0:x1].astype(np.int32)
        m = (sub >= rule.get("min", (0, 0, 0))).all(axis=2) & (sub <= rule.get("max", (255, 255, 255))).all(axis=2)
        for *coef, least in rule.get("linear", ()):  # coef . (r, g, b) >= least
            m &= sub @ np.array(coef) >= least
    else:
        win = rule.get("window", 43)
        cx0, cy0, cx1, cy1 = padded(box, win, gray.shape)
        ctx = gray[cy0:cy1, cx0:cx1]
        diff = cv2.medianBlur(ctx, win).astype(np.int32) - ctx
        if st["polarity"] == "light":
            diff = -diff
        m = (diff >= rule.get("delta", 14))[y0 - cy0:y1 - cy0, x0 - cx0:x1 - cx0]
    if not st["drop_border"]:
        return m
    # components touching the box border are lines running through it, not text
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    kept = np.zeros_like(m)
    for i in range(1, n):
        x, y, w, h, _ = stats[i]
        if not (x == 0 or y == 0 or x + w == m.shape[1] or y + h == m.shape[0]):
            kept[lab == i] = True
    return kept
