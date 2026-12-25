# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The リッチガチャ picture of the gacha page (gen_gacha_ui.banner)."""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

import local_paths

Q = 4
SHEET = (369, 520)
BEHIND = 140001
BLUR = 6.5
SHADOW = (1.5, 2.5, 2.5, 0.45)
PHOTOS = (
    (140004, ((114.4, 18.0), (396.0, 93.3), (20.0, 370.4)), ((120.46, 23.32), 15.0, 219.0, 264.0), (15, 17, 40, 17)),
    (340004, ((181.9, 193.0), (395.7, 155.4), (229.0, 460.6)), ((184.3, 201.7), -10.0, 222.0, 262.0), (13, 15, 40, 15)),
    (240004, ((-81.3, 191.8), (195.1, 110.3), (20.7, 537.6)), ((-68.29, 202.70), -19.0, 215.0, 272.0), (13, 16, 34, 15)),
)
NAME = "リッチガチャ"
TOP = (1 / 0.665, (16, 64), (0.83, 0.731))
SMALL_X, SMALL_W, SMALL_Y = 10, 352, 93


def quad(corner, angle, w, h, border=(0, 0, 0, 0)):
    """the four corners of a w x h rectangle at corner, turned by angle, grown by its border."""
    a = math.radians(angle)
    ux, uy = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    t, r, b, l = border
    o = np.array(corner, float) - ux * l - uy * t
    w, h = w + l + r, h + t + b
    return [o, o + ux * w, o + ux * w + uy * h, o + uy * h]


def mask(points, blur=0.0):
    m = Image.new("L", (SHEET[0] * Q, SHEET[1] * Q), 0)
    ImageDraw.Draw(m).polygon([(float(x * Q), float(y * Q)) for x, y in points], fill=255)
    return m.filter(ImageFilter.GaussianBlur(blur * Q)) if blur else m


def placed(art, corners):
    """the art on the sheet with its top left, top right and bottom left corners there."""
    p = np.array(corners, float) * Q
    w, h = art.size
    m = np.array([[(p[1][0] - p[0][0]) / w, (p[2][0] - p[0][0]) / h, p[0][0]],
                  [(p[1][1] - p[0][1]) / w, (p[2][1] - p[0][1]) / h, p[0][1]], [0, 0, 1]])
    inv = np.linalg.inv(m)
    return art.transform((SHEET[0] * Q, SHEET[1] * Q), Image.AFFINE, tuple(inv[:2].ravel()), Image.BICUBIC)


def sheet(art_of):
    """the photos on the blurred card."""
    w, h = SHEET[0] * Q, SHEET[1] * Q
    cv = art_of(BEHIND).convert("RGB").resize((w, h), Image.LANCZOS).filter(ImageFilter.GaussianBlur(BLUR * Q))
    dx, dy, blur, strength = SHADOW
    for card, corners, (corner, angle, pw, ph), border in PHOTOS:
        frame = quad(corner, angle, pw, ph, border)
        shade = mask([p + np.array([dx, dy]) for p in frame], blur).point(lambda v: int(v * strength))
        cv = Image.composite(Image.new("RGB", cv.size, (0, 0, 0)), cv, shade)
        cv = Image.composite(Image.new("RGB", cv.size, (252, 252, 252)), cv, mask(frame))
        cv = Image.composite(placed(art_of(card).convert("RGB"), corners), cv, mask(quad(corner, angle, pw, ph)))
    return cv


def grown(m, r):
    """the mask m grown by r px."""
    d = ndimage.distance_transform_edt(np.asarray(m) < 128)
    return Image.fromarray((np.clip(r + 0.5 - d, 0, 1) * 255).astype(np.uint8))


def name_plate(gold, silver, w):
    """the pool's name w px wide: gold letters, a brown edge, a white one, a glow from yellow to teal, the coins."""
    k = 8
    font = ImageFont.truetype(os.path.join(local_paths.WORK, "fonts", "mplus1p", "MPLUS1p-Black.ttf"), 30 * k)
    x0, y0, x1, y1 = font.getbbox(NAME)
    pad, coin = 9 * k, 36 * k
    size = (x1 - x0 + 2 * pad + coin, y1 - y0 + 2 * pad + 4 * k)
    letters = Image.new("L", size, 0)
    ImageDraw.Draw(letters).text((pad - x0, pad + 2 * k - y0), NAME, font=font, fill=255)
    gold, silver = (c.convert("RGBA").resize((coin - 2 * k, coin), Image.LANCZOS) for c in (gold, silver))
    cx, cy = pad + x1 - x0 - 5 * k, (size[1] - coin) // 2
    at_gold, at_silver = (cx, cy - 2 * k), (cx + 7 * k, cy + 3 * k)
    coins = Image.new("L", size, 0)
    coins.paste(silver.split()[3], at_silver, silver.split()[3])
    coins.paste(gold.split()[3], at_gold, gold.split()[3])
    across = np.linspace(0, 1, size[0])[None, :, None]
    glow = np.repeat(np.array([250, 235, 40]) * (1 - across) + np.array([40, 200, 190]) * across, size[1], 0)
    down = np.linspace(0, 1, size[1])[:, None, None]
    face = np.repeat(np.where(down < 0.52, np.array([255, 226, 90]), np.array([247, 180, 30])), size[0], 1)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    edge = Image.fromarray(np.maximum(np.asarray(grown(letters, 5.2 * k)), np.asarray(grown(coins, 2 * k))))
    for colour, m in ((Image.fromarray(glow.astype(np.uint8)), edge),
                      (Image.new("RGB", size, (255, 255, 250)), grown(letters, 3.6 * k)),
                      (Image.new("RGB", size, (110, 62, 12)), grown(letters, 1.7 * k)),
                      (Image.fromarray(face.astype(np.uint8)), letters)):
        out = Image.composite(colour.convert("RGBA"), out, m)
    out.alpha_composite(silver, at_silver)
    out.alpha_composite(gold, at_gold)
    return out.resize((w, int(round(size[1] * w / float(size[0])))), Image.LANCZOS)


def cut(cv, w, h, x, y, k):
    """w x h px of the sheet from (x, y), k units per px."""
    box = [int(round(v * Q)) for v in (x, y, x + w * k, y + h * k)]
    return cv.crop(box).resize((w, h), Image.LANCZOS)


def large(cv, w, h, gold, silver):
    k, (x, y), (nw, ny) = TOP
    out = cut(cv, w, h, x, y, k)
    n = name_plate(gold, silver, int(round(w * nw)))
    out.paste(n, ((w - n.width) // 2, int(round(h * ny))), n)
    return out


def small(cv, w, h):
    return cut(cv, w, h, SMALL_X, SMALL_Y, SMALL_W / float(w))
