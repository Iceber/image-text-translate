# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "pillow==13.0.0", "opencv-python-headless==5.1.0.95", "torch==2.15.0"]
# ///
"""Erase the listed text on the master and redraw the translations in the master's own colour space."""
import argparse
import hashlib
import io
import json
import math
import os
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageFont, JpegImagePlugin

from common import SRGB_ICC, detect, load, open_master, padded
from items import problems

HOME = os.environ.get("ITT_HOME") or os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "image-text-translate")
NO_LINE_START = set("，。、；：！？）」』》〉】…—,.;:!?)]}%")
_model = []


def text_angle(mask):
    ys, xs = np.nonzero(mask)
    _, vecs, vals = cv2.PCACompute2(np.stack([xs, ys], 1).astype(np.float32), mean=None)
    angle = math.degrees(math.atan2(vecs[0, 1], vecs[0, 0]))
    angle = angle - 180 if angle > 90 else angle + 180 if angle < -90 else angle
    elong = math.sqrt(vals[0, 0] / max(vals[1, 0], 1e-6))
    return angle if elong > 2.5 and abs(angle) > 4 else 0.0


def lama(cache, crop, mask):
    key = hashlib.sha1(crop.tobytes() + mask.tobytes()).hexdigest()[:20]
    path = os.path.join(cache, key + ".png")
    if os.path.exists(path):
        return np.asarray(Image.open(path).convert("RGB"))
    import torch
    if not _model:
        model_path = os.path.join(HOME, "big-lama.pt")
        if not os.path.exists(model_path):
            sys.exit("inpainting model missing: run scripts/fetch_model.sh")
        _model.append(torch.jit.load(model_path, map_location="cpu").eval())
    with torch.inference_mode():
        out = _model[0](torch.from_numpy(crop.copy()).permute(2, 0, 1)[None].float() / 255,
                        torch.from_numpy(mask.astype(np.float32))[None, None])
    out = (out[0].permute(1, 2, 0).numpy() * 255).clip(0, 255).astype(np.uint8)
    Image.fromarray(out).save(path)
    return out


def flat_fill(crop, mask, tol, span):
    """Fill the text area with the plane most pixels around it lie on; (image, filled mask) or None when under 3/4 of them do."""
    # lossy compression leaves a halo between and around glyphs that would show as a ghost of the text:
    # fill the gaps between glyphs too and take the colour from pixels a little further out
    area = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (span, span)))
    ring = (cv2.dilate(area, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))) > 0) & (cv2.dilate(area, np.ones((7, 7), np.uint8)) == 0)
    ys, xs = np.nonzero(ring)
    if len(ys) < 50:
        return None
    pts, vals = np.stack([xs, ys, np.ones_like(xs)], 1).astype(np.float64), crop[ring].astype(np.float64)
    coef = np.zeros((3, vals.shape[1]))
    coef[2] = np.median(vals, axis=0)
    for _ in range(3):  # refit on the pixels that agree, so nearby outlines do not pull the plane
        res = np.abs(pts @ coef - vals).max(axis=1)
        keep = res <= max(4.0, 2 * np.median(res))
        coef = np.linalg.lstsq(pts[keep], vals[keep], rcond=None)[0]
    if tol is not None and (np.abs(pts @ coef - vals).max(axis=1) <= tol).mean() < 0.75:
        return None
    my, mx = np.nonzero(area)
    out = crop.copy()
    out[my, mx] = np.clip(np.round(np.stack([mx, my, np.ones_like(mx)], 1) @ coef), 0, 255).astype(np.uint8)
    return out, area


def union(boxes):
    return [f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max))]


def shape_around(img, box, tol=10):
    """Mask and bounds of the flat-coloured shape (speech bubble, button) the box sits in; None on an open background."""
    x0, y0, x1, y1 = box
    color = np.median(img[y0:y1, x0:x1].reshape(-1, 3), axis=0)
    wx0, wy0, wx1, wy1 = padded(box, max(1000, 5 * (x1 - x0), 5 * (y1 - y0)), img.shape)
    near = (np.abs(img[wy0:wy1, wx0:wx1].astype(np.int32) - color).max(axis=2) <= tol).astype(np.uint8)
    _, lab = cv2.connectedComponents(near, connectivity=8)
    inside = lab[y0 - wy0:y1 - wy0, x0 - wx0:x1 - wx0]
    if not inside.any():
        return None
    mask = np.zeros(img.shape[:2], bool)
    mask[wy0:wy1, wx0:wx1] = lab == np.bincount(inside[inside > 0]).argmax()  # the region holding most of the box
    ys, xs = np.nonzero(mask)
    bounds = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    return None if bounds[2] - bounds[0] >= 0.95 * img.shape[1] else (mask, bounds)


def beside(img, bounds, side, tol=10, m=8):
    """How many columns of plain background lie next to the shape on that side."""
    ux0, uy0, ux1, uy1 = bounds
    rows = slice(max(uy0 - m, 0), min(uy1 + m, img.shape[0]))
    edge = min(ux1 + m, img.shape[1]) - 1 if side == "right" else max(ux0 - m, 0)
    ref = img[rows, edge].astype(np.int32)
    n = 0
    for x in (range(edge + 1, img.shape[1]) if side == "right" else range(edge - 1, -1, -1)):
        if np.abs(img[rows, x] - ref).max() > tol:
            break
        n += 1
    return n


def stretch(img, box, left, right, m=8):
    """Widen the flat-coloured shape around box by repeating one of its columns; False when the room beside it is not plain."""
    found = shape_around(img, box)
    if found is None:
        return True  # text on an open background: nothing to move
    mask, (ux0, uy0, ux1, uy1) = found
    if (right and beside(img, found[1], "right") < right) or (left and beside(img, found[1], "left") < left):
        return False
    y0, y1 = max(uy0 - m, 0), min(uy1 + m, img.shape[0])
    counts = mask.sum(axis=0)
    full = np.nonzero(counts >= counts[box[0]:box[2]].max())[0]  # columns where the shape has its whole height
    if right:
        cut, end = int(full.max()) - 1, min(ux1 + m, img.shape[1])
        part = img[y0:y1, cut:end].copy()
        img[y0:y1, cut + right:end + right] = part
        img[y0:y1, cut:cut + right] = np.median(img[y0:y1, cut - 4:cut + 1], axis=1)[:, None]  # one column alone carries noise
    if left:
        cut, start = int(full.min()) + 1, max(ux0 - m, 0)
        part = img[y0:y1, start:cut + 1].copy()
        img[y0:y1, start - left:cut + 1 - left] = part
        img[y0:y1, cut + 1 - left:cut + 1] = np.median(img[y0:y1, cut:cut + 5], axis=1)[:, None]
    return True


def erase_all(todo, styles, img, cache):
    """Erase every item on the RGB working image; returns where and how to redraw each and its text pixels."""
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    H, W = img.shape[:2]
    plans, sels = {}, {}
    for it in todo:
        st = styles[it["style"]]
        lay = it.get("layout", {})
        text = np.zeros((H, W), bool)
        for box in it["boxes"]:
            x0, y0, x1, y1 = pbox = padded(box, lay.get("pad", st["pad"]), img.shape)
            text[y0:y1, x0:x1] |= True if lay.get("rect") else detect(img, gray, st, pbox)
        ys, xs = np.nonzero(text)
        if len(ys) < 30:
            print("!! nothing detected:", it["id"], it["source"])
            continue
        bx0, bx1, by0, by1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        lum = img[text].astype(np.int32).sum(axis=1)
        pick = lum <= np.percentile(lum, 40) if st["polarity"] == "dark" else lum >= np.percentile(lum, 50)
        angle = text_angle(text[by0:by1, bx0:bx1]) if st["follow_angle"] and len(it["boxes"]) == 1 else 0.0

        g, sg = max(1, st["grow"]), st["shadow_grow"]
        m = max(16, (g + sg + 9) // 2)  # room for dilation inside the local window
        wy0, wy1, wx0, wx1 = max(by0 - 2 * m, 0), min(by1 + 2 * m, H), max(bx0 - 2 * m, 0), min(bx1 + 2 * m, W)
        local = cv2.dilate(text[wy0:wy1, wx0:wx1].astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1)))
        base = local.copy()
        for s in range(1, sg + 1):  # cover the drop shadow towards the lower right
            local[s:, s:] |= base[:-s, :-s]
        mg = 176  # context the inpainting model sees around the text
        cx0, cy0 = max(wx0 - mg, 0) // 8 * 8, max(wy0 - mg, 0) // 8 * 8
        cx1 = min(cx0 + -(-(min(wx1 + mg, W) - cx0) // 8) * 8, W // 8 * 8)
        cy1 = min(cy0 + -(-(min(wy1 + mg, H) - cy0) // 8) * 8, H // 8 * 8)
        mask = np.zeros((cy1 - cy0, cx1 - cx0), np.uint8)
        mask[wy0 - cy0:wy1 - cy0, wx0 - cx0:wx1 - cx0] = local[:cy1 - wy0, :cx1 - wx0]
        crop = img[cy0:cy1, cx0:cx1]
        span = 2 * round(0.3 * min(b[3] - b[1] for b in it["boxes"])) + 1  # gaps up to about a third of the line height
        filled = None if st["erase"] == "inpaint" else flat_fill(crop, mask, None if st["erase"] == "fill" else 6, span)
        how = "fill" if filled else "inpaint"
        out, mask = filled or (lama(cache, crop, mask), mask)
        alpha = np.maximum(cv2.GaussianBlur(cv2.dilate(mask, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), 1.5), mask)[..., None]
        img[cy0:cy1, cx0:cx1] = (crop * (1 - alpha) + out * alpha + 0.5).astype(np.uint8)

        plans[it["id"]] = dict(cx=(bx0 + bx1) / 2, cy=(by0 + by1) / 2, w=bx1 - bx0, angle=angle, erase=how)
        sels[it["id"]] = (ys[pick], xs[pick])
        if lay.get("widen"):
            wide = [lay["widen"].get("left", 0), lay["widen"].get("right", 0)]
            if stretch(img, lay.get("region") or union(it["boxes"]), *wide):
                plans[it["id"]]["widen"] = wide
            else:
                plans[it["id"]]["widen_failed"] = True
                print("!! no plain background to widen into:", it["id"], it["source"])
        print(f"{it['style']:10s} {it['id']:4d} {it['source'][:32]:32s} ink={bx1 - bx0}x{by1 - by0} angle={angle:.0f} {how}", flush=True)
    return plans, sels


def local_inks(cmyk, base, erased, changed, conv, tile=512, margin=192):
    """Give every erased pixel the inks that nearby untouched pixels of the same screen colour have.

    A plain RGB->CMYK conversion cannot bring back the cyans that sRGB clips, so erased water would print paler.
    """
    H, W = changed.shape
    fallback = total = 0
    for ty in range(0, H, tile):
        for tx in range(0, W, tile):
            ch = changed[ty:ty + tile, tx:tx + tile]
            if not ch.any():
                continue
            y0, y1, x0, x1 = max(ty - margin, 0), min(ty + tile + margin, H), max(tx - margin, 0), min(tx + tile + margin, W)
            ref = ~changed[y0:y1, x0:x1]
            ref_rgb = base[y0:y1, x0:x1][ref].astype(np.int32)
            ref_ink = cmyk[y0:y1, x0:x1][ref].astype(np.float64)
            q = erased[ty:ty + tile, tx:tx + tile][ch].astype(np.int32)
            res = conv[ty:ty + tile, tx:tx + tile][ch].astype(np.float64)
            todo = np.ones(len(q), bool)
            for bits in (7, 6, 5, 4):
                sh = 8 - bits
                rk = ((ref_rgb[:, 0] >> sh) << (2 * bits)) | ((ref_rgb[:, 1] >> sh) << bits) | (ref_rgb[:, 2] >> sh)
                uniq, inv = np.unique(rk, return_inverse=True)
                cnt = np.bincount(inv)
                mean = np.stack([np.bincount(inv, ref_ink[:, c]) / cnt for c in range(4)], 1)
                qq = q[todo]
                qk = ((qq[:, 0] >> sh) << (2 * bits)) | ((qq[:, 1] >> sh) << bits) | (qq[:, 2] >> sh)
                pos = np.minimum(np.searchsorted(uniq, qk), len(uniq) - 1)
                hit = uniq[pos] == qk
                idx = np.nonzero(todo)[0][hit]
                res[idx] = mean[pos[hit]]
                todo[idx] = False
                if not todo.any():
                    break
            fallback += int(todo.sum())
            total += len(q)
            cmyk[ty:ty + tile, tx:tx + tile][ch] = np.round(res).astype(np.uint8)
    print("erased pixels given local inks: %d, left to plain conversion: %d" % (total - fallback, fallback))


def to_native(src, native, base, erased, work):
    """The master's own pixels with only the erased ones replaced."""
    changed = (erased != base).any(axis=2)
    out = native.copy()
    print("erased pixels %.2f%%" % (changed.mean() * 100))
    if src.mode == "CMYK":
        icc, rgb_path, conv_path = (os.path.join(work, n) for n in ("master.icc", "erased_rgb.png", "erased_conv.tif"))
        with open(icc, "wb") as f:
            f.write(src.info["icc_profile"])
        with open(SRGB_ICC, "rb") as f:
            Image.fromarray(erased).save(rgb_path, icc_profile=f.read())
        subprocess.run(["sips", "-s", "format", "tiff", "-m", icc, rgb_path, "--out", conv_path], check=True, capture_output=True)
        local_inks(out, base, erased, changed, np.asarray(Image.open(conv_path)))
        os.remove(rgb_path)
        os.remove(conv_path)
    elif src.mode in ("L", "LA"):
        out[..., 0][changed] = cv2.cvtColor(erased, cv2.COLOR_RGB2GRAY)[changed]
    else:
        out[..., :3][changed] = erased[changed]
    return out


def native_color(src, rgb):
    """A colour given in the styles (sRGB for CMYK masters, raw values otherwise) as master pixel values."""
    if src.mode == "CMYK":
        tf = ImageCms.buildTransform(ImageCms.createProfile("sRGB"), ImageCms.ImageCmsProfile(io.BytesIO(src.info["icc_profile"])), "RGB", "CMYK")
        return ImageCms.applyTransform(Image.new("RGB", (1, 1), tuple(rgb)), tf).getpixel((0, 0))
    if src.mode in ("L", "LA"):
        return (round(0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]),)
    return tuple(rgb)


def width(font, line, track):
    return sum(font.getlength(ch) for ch in line) + track * (len(line) - 1) if track else font.getlength(line)


def wrap(text, font, track, limit):
    """Greedy line breaking between CJK characters and at spaces; closing punctuation never starts a line."""
    lines = []
    for para in text.split("\n"):
        units, prev = [], " "
        for ch in para:
            breakable = (ord(ch) >= 0x2E80 or ord(prev) >= 0x2E80 or prev == " ") and ch not in NO_LINE_START and ch != " "
            if units and not breakable:
                units[-1] += ch
            else:
                units.append(ch)
            prev = ch
        line = ""
        for u in units:
            if line and width(font, (line + u).rstrip(), track) > limit:
                lines.append(line.rstrip())
                line = u
            else:
                line += u
        lines.append(line.rstrip())
    return lines


def fit(text, st, size, w, h, floor=None):
    """Wrap text into w x h, shrinking the font down to floor (60% of size unless given); font, lines, whether it fits."""
    for s in range(size, min(size, floor or max(6, int(size * 0.6))) - 1, -1):
        font = ImageFont.truetype(st["font"], s, index=st["font_index"])
        track = st["track"] * s
        lines = wrap(text, font, track, w)
        if max(width(font, ln, track) for ln in lines) <= w and (len(lines) - 1) * s * st["line_height"] + s <= h + 0.3 * s:
            return font, lines, True
    return font, lines, False


def fit_report(items, styles, img):
    """What the agent needs to raise layout problems with the user before anything is rendered."""
    for it in items:
        if it["action"] == "keep" or not it.get("target") or it.get("style") not in styles:
            continue
        st, lay = styles[it["style"]], it.get("layout", {})
        size = lay.get("size") or round(st["k"] * it["glyph_px"])
        x0, y0, x1, y1 = box = lay.get("region") or union(it["boxes"])
        head = f"{it['id']:4d} {it['source'][:14]:14s} -> {it['target'][:24]!r:28s}"
        if st["mode"] != "container":
            font = ImageFont.truetype(st["font"], size, index=st["font_index"])
            wide = max(width(font, ln, st["track"] * size) for ln in it["target"].split("\n"))
            print(f"{'!!' if wide > 1.2 * (x1 - x0) else '  '} {head} label: {wide:.0f} px wide at size {size}, original {x1 - x0} px")
            continue
        widen = lay.get("widen", {})
        w = x1 - x0 + widen.get("left", 0) + widen.get("right", 0)
        font, lines, fits = fit(it["target"], st, size, w, y1 - y0)
        best = next((s for s in range(size, 5, -1) if fit(it["target"], st, s, w, y1 - y0, floor=s)[2]), None)
        extra = next((e for e in range(0, 4000, 2) if fit(it["target"], st, size, w + e, y1 - y0, floor=size)[2]), None)
        found = shape_around(img, box)
        room = "open background" if found is None else "shape %s, room to widen: left %d, right %d px" % (
            found[1], beside(img, found[1], "left"), beside(img, found[1], "right"))
        rewrapped = "\n" in it["target"] and len(lines) > it["target"].count("\n") + 1
        print(f"{'  ' if fits and font.size == size and not rewrapped else '!!'} {head} container {w}x{y1 - y0}: "
              f"{'fits' if fits else 'DOES NOT FIT'} at size {font.size} of {size} in {len(lines)} line(s)"
              f"{', a hand-broken line was wrapped again' if rewrapped else ''}; "
              f"largest size that fits: {best}; extra width for full size: {extra} px; {room}")


def draw_text(lines, font, track, line_height, align):
    widths = [width(font, ln, track) for ln in lines]
    lh = font.size * line_height
    m = font.size
    canvas = Image.new("L", (int(max(widths)) + 2 * m, int(lh * len(lines)) + 2 * m), 0)
    d = ImageDraw.Draw(canvas)
    for i, ln in enumerate(lines):
        x = m + ((max(widths) - widths[i]) / 2 if align == "center" else 0)
        if not track:
            d.text((x, m + i * lh), ln, font=font, fill=255)
            continue
        for ch in ln:
            d.text((x, m + i * lh), ch, font=font, fill=255)
            x += font.getlength(ch) + track
    return canvas


def clip(shape, alpha, left, top):
    h, w = alpha.shape
    return max(-left, 0), max(-top, 0), min(w, shape[1] - left), min(h, shape[0] - top)


def blend(dst, owner, ident, alpha, color, left, top, extent):
    sx0, sy0, sx1, sy1 = clip(dst.shape, alpha, left, top)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    a = alpha[sy0:sy1, sx0:sx1, None]
    region = dst[top + sy0:top + sy1, left + sx0:left + sx1]
    region[:] = (region * (1 - a) + np.array(color, np.float32) * a + 0.5).astype(np.uint8)
    owner[top + sy0:top + sy1, left + sx0:left + sx1][a[..., 0] > 0] = ident
    ys, xs = np.nonzero(a[..., 0] > 0)
    if len(ys):
        x, y = left + sx0, top + sy0
        extent[:] = [min(extent[0], x + int(xs.min())), min(extent[1], y + int(ys.min())),
                     max(extent[2], x + int(xs.max()) + 1), max(extent[3], y + int(ys.max()) + 1)]


def draw(canvas, owner, it, st, plan):
    """Draw one translation; returns whether a container text fits and which other items' text it lands on."""
    lay = it.get("layout", {})
    size = lay.get("size") or round(st["k"] * it["glyph_px"])
    text = it["target"]
    rot, fits = 0.0, True
    if st["mode"] == "container":
        rx0, ry0, rx1, ry1 = lay.get("region") or union(it["boxes"])
        rx0, rx1 = rx0 - plan.get("widen", (0, 0))[0], rx1 + plan.get("widen", (0, 0))[1]
        font, lines, fits = fit(text, st, size, rx1 - rx0, ry1 - ry0)
        track = st["track"] * font.size
        cx, cy = (rx0 + rx1) / 2, (ry0 + ry1) / 2
    else:
        font = ImageFont.truetype(st["font"], size, index=st["font_index"])
        lines = text.split("\n")
        angle = lay.get("angle", plan["angle"])
        if abs(angle) > 45:  # near-vertical label: stack the characters along it
            lines = list(text.replace("\n", ""))
            rot = 90 - angle if angle > 0 else -(90 + angle)
        elif angle:
            rot = -angle
        track = st["track"] * size
        if st["spread"] and max(len(ln) for ln in lines) > 1:  # widen the tracking towards the original label width
            share, low, high = st["spread"]
            natural = max(sum(font.getlength(ch) for ch in ln) for ln in lines)
            track = float(np.clip((plan["w"] * share - natural) / (max(len(ln) for ln in lines) - 1), low * size, high * size))
        cx, cy = plan["cx"], plan["cy"]
    ink = draw_text(lines, font, track, st["line_height"], st["align"])
    if st["shear"]:
        sh = st["shear"]
        ink = ink.transform(ink.size, Image.AFFINE, (1, sh, -sh * ink.height / 2, 0, 1, 0), Image.BICUBIC)
    if rot:
        ink = ink.rotate(rot, Image.BICUBIC, expand=True)
    halo = ink.filter(ImageFilter.MaxFilter(2 * st["stroke"] + 1)) if st["stroke"] else ink
    ia = np.asarray(ink, np.float32) / 255
    ys, xs = np.nonzero(ia > 0.3)
    if st["mode"] == "container" and st["align"] == "left":
        left, top = round(rx0 - xs.min()), round(ry0 - ys.min())
    else:
        left, top = round(cx - (xs.min() + xs.max() + 1) / 2), round(cy - (ys.min() + ys.max() + 1) / 2)
    left, top = left + round(lay.get("dx", 0)), top + round(lay.get("dy", 0))
    sx0, sy0, sx1, sy1 = clip(canvas.shape, ia, left, top)
    under = owner[top + sy0:top + sy1, left + sx0:left + sx1][ia[sy0:sy1, sx0:sx1] > 0.3]
    hits = sorted(set(np.unique(under).tolist()) - {0, it["id"]})
    plan["bbox"] = extent = [canvas.shape[1], canvas.shape[0], 0, 0]
    if st["shadow"]:
        dx, dy, blur, op = st["shadow"]
        sa = np.asarray(halo.filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255 * op
        blend(canvas, owner, it["id"], sa, st["dark_native"], left + dx, top + dy, extent)
    if st["stroke"]:
        ha = np.asarray(halo.filter(ImageFilter.GaussianBlur(st["stroke_blur"])), np.float32) / 255 * st["stroke_opacity"]
        blend(canvas, owner, it["id"], ha, st["dark_native"], left, top, extent)
    blend(canvas, owner, it["id"], ia, plan["fill"], left, top, extent)
    return fits, hits


def touching(plans, ids):
    """Items outside ids whose drawing overlaps the drawing of one inside."""
    boxes = [plans[i]["bbox"] for i in ids if "bbox" in plans[i]]
    return {i for i, p in plans.items() if i not in ids and "bbox" in p and any(
        p["bbox"][0] < b[2] and b[0] < p["bbox"][2] and p["bbox"][1] < b[3] and b[1] < p["bbox"][3] for b in boxes)}


def webp_lossless(path):
    with open(path, "rb") as f:
        data = f.read()
    pos = 12
    while pos + 8 <= len(data):
        if data[pos:pos + 4] in (b"VP8 ", b"VP8L"):
            return data[pos:pos + 4] == b"VP8L"
        pos += 8 + int.from_bytes(data[pos + 4:pos + 8], "little") + (int.from_bytes(data[pos + 4:pos + 8], "little") & 1)
    return False


def save(arr, src, path, like_master=False):
    """Write pixels with the master's mode, profile and resolution; like_master also copies its compression."""
    im = Image.fromarray(arr if arr.shape[2] > 1 else arr[..., 0], src.mode)
    kw = {k: src.info[k] for k in ("icc_profile", "dpi") if src.info.get(k)}
    if not like_master:
        if path.endswith(".tif"):
            kw["compression"] = "tiff_adobe_deflate"
        im.save(path, **kw)
        return
    if src.format in ("JPEG", "WEBP", "PNG") and src.info.get("exif"):
        kw["exif"] = src.info["exif"]
    if src.format == "JPEG":
        kw.update(qtables=src.quantization, subsampling=JpegImagePlugin.get_sampling(src), progressive=bool(src.info.get("progressive")),
                  optimize=True)
    elif src.format == "WEBP" and webp_lossless(src.filename):
        kw.update(lossless=True)
    elif src.format == "WEBP":
        kw.update(quality=95, method=6)
    elif src.format == "TIFF":
        kw["compression"] = src.info.get("compression", "raw")
    im.save(path, format=src.format, **kw)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project")
    ap.add_argument("--changed", action="store_true", help="only redraw the items whose translation or layout changed since the last build")
    ap.add_argument("--fit", nargs="*", metavar="ARG",
                    help="build nothing, report how each translation would fit (run before the review); "
                         "with ID TEXT [WIDEN], report that item with a candidate text and a total widening, to size up options")
    args = ap.parse_args()
    if args.fit and len(args.fit) not in (2, 3):
        ap.error("--fit takes no arguments, or ID TEXT [WIDEN]")
    root = args.project
    conf, items, styles = load(root)
    if args.fit is not None:
        if args.fit:
            ident, text, widen = (args.fit + ["0"])[:3]
            items = [dict(it, target=text.replace("\\n", "\n"), layout={**it.get("layout", {}), "widen": {"right": int(widen)}})
                     for it in items if it["id"] == int(ident)]
        fit_report(items, styles, open_master(root, conf)[2].copy())
        return
    if not conf.get("review_confirmed"):
        sys.exit("the user has not confirmed the item list yet: record the confirmation as review_confirmed in project.json first")
    errors, _ = problems(root, conf, items, styles)
    if errors:
        sys.exit("\n".join(["the project has errors, nothing was built:"] + errors))
    work = os.path.join(root, "work")
    os.makedirs(os.path.join(work, "lama_cache"), exist_ok=True)
    os.makedirs(os.path.join(root, "out"), exist_ok=True)
    src, native, base = open_master(root, conf)
    ncol = {"CMYK": 4, "RGB": 3, "RGBA": 3, "L": 1, "LA": 1}[src.mode]
    ext = ".tif" if src.mode == "CMYK" else ".png"
    paths = {n: os.path.join(work, n + e) for n, e in (("erased", ext), ("result", ext), ("owner", ".png"), ("state", ".json"))}
    todo = [it for it in items if it["action"] == "translate"]
    stat = os.stat(os.path.join(root, conf["master"]))
    key = hashlib.sha1(json.dumps([stat.st_size, stat.st_mtime_ns, styles, [
        [it["id"], it["style"], it["boxes"]] + [it.get("layout", {}).get(k) for k in ("pad", "rect", "widen", "region")] for it in todo
    ]], sort_keys=True).encode()).hexdigest()
    for st in styles.values():
        st["dark_native"] = native_color(src, st["dark"]) if st["dark"] else None

    def stamp(it):
        return json.dumps([it["target"], it.get("glyph_px"), it.get("layout")], ensure_ascii=False, sort_keys=True)

    state = json.load(open(paths["state"], encoding="utf-8")) if os.path.exists(paths["state"]) else {}
    if args.changed and state.get("key") == key:
        erased, result = (np.asarray(Image.open(paths[n])).reshape(native.shape).copy() for n in ("erased", "result"))
        owner = np.asarray(Image.open(paths["owner"])).copy()
        plans = {int(k): v for k, v in state["plans"].items()}
        redo = {it["id"] for it in todo if it["id"] in plans and state["drawn"].get(str(it["id"])) != stamp(it)}
        overflow = set(state["overflow"])
        overlaps = {int(k): v for k, v in state["overlaps"].items()}
        if not redo:
            print("nothing to redraw")
            return
    else:
        if args.changed:
            print("boxes, styles or the set of translated items changed -> full build")
        img = base.copy()
        plans, sels = erase_all(todo, styles, img, os.path.join(work, "lama_cache"))
        erased = to_native(src, native, base, img, work)
        for it in todo:
            if it["id"] in plans:
                fill = styles[it["style"]]["fill"]
                plans[it["id"]]["fill"] = native_color(src, fill) if fill else tuple(
                    np.median(native[..., :ncol][sels[it["id"]]], axis=0).astype(int).tolist())
        save(erased, src, paths["erased"])
        result = erased.copy()
        owner = np.zeros(native.shape[:2], np.uint16)
        redo, overflow, overlaps = set(plans), set(), {}
    # soft shadows blend in drawing order, so whatever touches a redrawn item is redrawn with it, in list order
    more = touching(plans, redo)
    while redo:
        while more:
            redo |= more
            more = touching(plans, redo)
        mine = np.isin(owner, sorted(redo))
        result[mine] = erased[mine]
        owner[mine] = 0
        for it in todo:
            if it["id"] not in redo:
                continue
            fits, hits = draw(result[..., :ncol], owner, it, styles[it["style"]], plans[it["id"]])
            overflow.discard(it["id"])
            overlaps.pop(it["id"], None)
            if not fits:
                overflow.add(it["id"])
                print("!! does not fit its region:", it["id"], it["source"])
            if hits:
                overlaps[it["id"]] = hits
                print("!! drawn over the text of items", hits, ":", it["id"], it["source"])
        more = touching(plans, redo)
        if not more:
            break
    save(result, src, paths["result"])
    Image.fromarray(owner).save(paths["owner"])
    stem, suffix = os.path.splitext(os.path.basename(conf["master"]))
    out = os.path.join(root, "out", f"{stem}_{conf['target_language']}{suffix}")
    save(result, src, out, like_master=True)
    with open(paths["state"], "w", encoding="utf-8") as f:
        json.dump(dict(key=key, plans=plans, drawn={it["id"]: stamp(it) for it in todo if it["id"] in plans},
                       undetected=[it["id"] for it in todo if it["id"] not in plans], overflow=sorted(overflow), overlaps=overlaps),
                  f, ensure_ascii=False)
    print("drew", len(redo), "of", len(todo), "items ->", out)


main()
