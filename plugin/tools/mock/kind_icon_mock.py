# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the icons that join NLPP's commands with EVERY's kinds."""
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "tools")]
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import cards_sub_mock as csm
import every_school as es
import gen_cards_ui as gc

EDIT_ROWS = (186, 187)
BADGE = 14
BADGE_AT = (24, 380)
HALO = 2
HALO_RGB = (255, 214, 64)
STATES = ("hidden", "lit", "bonus")
NAME_PX, NAME_INK, NAME_GAP = 7, (64, 64, 64), 3


def icon(kind, size):
    return gc.sprite(csm.KIND_ICON[kind])[0].convert("RGBA").resize((size, size), Image.LANCZOS)


def glow(im, rgb, r=HALO):
    """OURS 'a bonus kind': a soft halo of rgb around the icon's opaque pixels."""
    w, h = im.size
    out = Image.new("RGBA", (w + 2 * r, h + 2 * r))
    a = np.zeros((h + 2 * r, w + 2 * r), float)
    al = np.asarray(im)[..., 3] / 255.0
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                a[r + dy:r + dy + h, r + dx:r + dx + w] = np.maximum(a[r + dy:r + dy + h, r + dx:r + dx + w], al)
    halo = np.zeros((h + 2 * r, w + 2 * r, 4), np.uint8)
    halo[..., :3] = rgb
    halo[..., 3] = (a * 200).astype(np.uint8)
    out.alpha_composite(Image.fromarray(halo))
    out.alpha_composite(im, (r, r))
    return out


def badge(kind, state):
    """A2: (straight RGBA image, x, y) of the badge on the top screen (the strip's coordinates) in state 1 (lit) or 2 (bonus)."""
    ic = icon(kind, BADGE)
    if state == 1:
        return ic, BADGE_AT[0], BADGE_AT[1]
    return glow(ic, HALO_RGB), BADGE_AT[0] - HALO, BADGE_AT[1] - HALO


def text(s, px, rgb):
    a = gc.text_img(s, px, tuple(c / 255.0 for c in rgb) + (1,))
    a = a[0] if isinstance(a, tuple) else a
    a = np.asarray(a, float)
    al = a[..., 3:4]
    rgbp = np.where(al > 0, a[..., :3] / np.maximum(al, 1e-6), 0)
    return Image.fromarray(np.concatenate([rgbp * 255, al * 255], axis=2).clip(0, 255).astype(np.uint8))


def name_img(kind):
    """B2: the kind's name (straight RGBA)."""
    return text(es.KINDS[kind], NAME_PX, NAME_INK)


def name_at(box, img):
    """B2: the name's top-left under an icon box (x0, y0, x1, y1): centred, NAME_GAP below."""
    return (box[0] + box[2]) // 2 - img.width // 2, box[3] + NAME_GAP


def premul(im):
    """a straight RGBA PIL image as gen_school_ui's premultiplied float image."""
    a = np.asarray(im).astype(float) / 255.0
    a[..., :3] *= a[..., 3:4]
    return a


def sat(r, g, b):
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    return (mx - mn) > 70


def ink_box(img, box, test):
    """bounding box (x0, y0, x1, y1) of the pixels in box that pass test(r, g, b)."""
    a = np.asarray(img.convert("RGB")).astype(int)[box[1]:box[3], box[0]:box[2]]
    ys, xs = np.nonzero(test(a[..., 0], a[..., 1], a[..., 2]))
    return (box[0] + int(xs.min()), box[1] + int(ys.min()), box[0] + int(xs.max()) + 1, box[1] + int(ys.max()) + 1)


def zoom(im, k):
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


def strip_mocks(strip, out, meas):
    W, H = strip.size
    meas["ring"] = ink_box(strip, (0, 356, 50, 400), sat)
    tiles = []
    for st, why in zip(range(3), ("no card of the kind in the deck", "a card of the kind in the deck",
                                  "a card of the kind and the week's bonus kind")):
        im = strip.copy().convert("RGBA")
        if st:
            b, x, y = badge(5, st)
            im.alpha_composite(b, (x, y))
        im.convert("RGB").save(os.path.join(out, "strip_A2_%s.png" % STATES[st]))
        tiles.append(("A2 %s" % STATES[st], "A2 (a badge on the turns ring): " + why, zoom(im.crop((0, 352, W, H)), 3)))
    return tiles


def edit_mocks(edit, out, meas):
    W, H = edit.size
    rows = [(ink_box(edit, (80, y0, 112, y0 + 26), sat), ink_box(edit, (150, y0, 175, y0 + 26), sat)) for y0 in (90, 138)]
    meas["rows"] = rows
    m = es.eg.cards()
    kinds = [(m[i]["mc_school_main_kind"], m[i]["mc_school_sub_kind"]) for i in EDIT_ROWS]
    meas["kinds"] = kinds
    im = edit.copy().convert("RGBA")
    for boxes, ks in zip(rows, kinds):
        for box, k in zip(boxes, ks):
            if k:
                t = name_img(k)
                im.alpha_composite(t, name_at(box, t))
    im.convert("RGB").save(os.path.join(out, "edit_B2.png"))
    return [("B2", "B2: the name under the icon (7 px, the row's empty band)", zoom(im.crop((0, 80, W, 185)), 3))]


def sheet(tiles, path):
    pad, head = 8, 18
    w = max(t[2].width for t in tiles) + 2 * pad
    h = sum(t[2].height + head + pad for t in tiles) + pad
    im = Image.new("RGB", (w, h), (250, 250, 250))
    y = pad
    for _name, label, t in tiles:
        lab = text(label, 11, (20, 20, 20))
        im.paste(lab, (pad, y), lab)
        y += head
        im.paste(t, (pad, y))
        y += t.height + pad
    im.save(path)


def main(argv):
    strip, edit, out = Image.open(argv[0]).convert("RGB"), Image.open(argv[1]).convert("RGB"), argv[2]
    os.makedirs(out, exist_ok=True)
    meas = {}
    tiles = strip_mocks(strip, out, meas) + edit_mocks(edit, out, meas)
    sheet(tiles, os.path.join(out, "contact_sheet.png"))
    json.dump(meas, open(os.path.join(out, "measure.json"), "w"), indent=1)
    print(json.dumps(meas))


if __name__ == "__main__":
    main(sys.argv[1:])
