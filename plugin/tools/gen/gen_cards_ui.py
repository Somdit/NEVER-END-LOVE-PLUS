# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's card album baked for the 3DS book grip."""
import json
import math
import os
import re
import struct
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import every_date_ui as ed
import home_page2 as hp
import layout as lay
import card_pool
import card_sources
import dev_checks
import sprite_guard
from every_sprite_arrays import sprite_array
from gen_comm_ui import Canvas, Pak, premul, resample, to_565, to_u32
import every_school as es

S = 0.32
WORK = local_paths.WP
PAK = os.path.join(WORK, "ui", "cards.pak")
INC = os.path.join(WORK, "gen", "cards_ui.inc")
HOME_PAK = os.path.join(WORK, "ui", "home.pak")
HOME_INC = os.path.join(WORK, "gen", "home_ui.inc")
CARD_DIR = os.path.join(WORK, "cards")
TREES = os.path.join(local_paths.WORK, "cards", "trees")
PREVIEW = os.path.join(WORK, "preview")
MASTER = os.path.join(local_paths.WORK, "master", "json")
GIRLS = ("manaka", "rinko", "nene")
GIRL_PREFIX = ("tkn", "kby", "ang")
TYPE_ICON = tuple(sprite_array("DateCommandIcons")[1:6])
TYPE_ICON_SMALL = tuple(sprite_array("DateCommandIconsSmall")[1:6])
FRAME_ICON = tuple(sprite_array("FrameTypeSprites")[1:4])
RARITY_STAR = sprite_array("RarityStartSprites")
TYPE_JP = ("聞く", "話す", "見る", "ふれあう", "キメる")
GIRL_JP = ("マナカ", "リンコ", "ネネ")

BW, BH, TW, TH = 240, 320, 240, 400
HEADER_H = 37
FILTER_Y, FILTER_H = 41, 18
FILTER_X = (5, 83, 161)
FILTER_W = 74
COUNT_Y, COUNT_H = 62, 13
COUNT_X, COUNT_W = 132, 104
LIST_X, LIST_Y, LIST_W, LIST_H = 3, 78, 234, 216
CELL = 42
GAP = 4
COLS, ROWS = 5, 4
ARROW_W, ARROW_H = 11, 19
ALBUM_GRID, ALBUM_PAGER = lay.list_layout(lay.Rect(LIST_X, LIST_Y, LIST_W, LIST_H), COLS, ROWS, CELL, GAP, ARROW_H)
FOOT_Y = 298
BTN = 20
ART_W, ART_H = 240, 300
BAND_Y = 268
INFO_Y = 303
GIFT_TOL = 2
ENTRY_NAME = {"ButtonCard": "CARD", "ButtonSchool": "SCHOOL", "ButtonShop": "FASHION", "ButtonGacha": "GACHA",
              "ButtonItemList": "ITEMS"}


def L():
    if not hasattr(L, "inst"):
        L.inst = ed.Loader()
    return L.inst


BAKED = set()


def sprite(name, pick=0, record=True):
    refs = [(fn, pid) for fn, pid, nm in L().env.find_named("Sprite", "^%s$" % re.escape(name))]
    if not refs:
        raise KeyError(name)
    if record:
        BAKED.add(name)
    refs.sort()
    im, border, ppu, _ = L().sprite(refs[min(pick, len(refs) - 1)])
    return im, border


def sprite_size(name):
    return sprite(name, record=False)[0].size


def sprite_sets():
    """the sprite families gen_cards_ui uses (sprite_guard: one size, one naming family)."""
    band = [[("thumbnail_cardname_bg_rarity%d_" % r) + g for g in GIRLS] for r in (2, 3)]
    return [("TYPE_ICON", TYPE_ICON, None), ("TYPE_ICON_SMALL", TYPE_ICON_SMALL, None),
            ("FRAME_ICON", FRAME_ICON, None),
            ("RARITY_STAR", RARITY_STAR[1:6], "EVERY's _rarityStarSprites: the width follows the star count"),
            ("girl logos", ["thumbnail_girlname_" + g for g in GIRLS], "the names' widths differ; drawn 12 px tall"),
            ("name bands rarity 3", band[0], None), ("name bands rarity 4", band[1], None)]


def scaled(name, w=None, h=None, s=S, pick=0):
    """premultiplied float image of a sprite at w x h px (or its size x s)."""
    im, _ = sprite(name, pick)
    if w is None:
        w = max(1, int(round(im.width * s)))
    if h is None:
        h = max(1, int(round(im.height * s)))
    return resample(im, w, h)


def nine_px(name, w, h, scale=S, pick=0):
    """9-slice of an EVERY sprite (border l, b, r, t in sprite px) at w x h px."""
    im, (l, b, r, t) = sprite(name, pick)
    W, H = im.size
    pl, pr, pt, pb = [max(1, int(round(v * scale))) if v else 0 for v in (l, r, t, b)]
    xs_s, ys_s = (0, l, W - r, W), (0, t, H - b, H)
    xs_d, ys_d = (0, pl, w - pr, w), (0, pt, h - pb, h)
    out = np.zeros((h, w, 4))
    for i in range(3):
        for j in range(3):
            sx0, sx1, sy0, sy1 = int(xs_s[j]), int(xs_s[j + 1]), int(ys_s[i]), int(ys_s[i + 1])
            dx0, dx1, dy0, dy1 = xs_d[j], xs_d[j + 1], ys_d[i], ys_d[i + 1]
            if dx1 <= dx0 or dy1 <= dy0:
                continue
            if sx1 <= sx0:
                sx0 = min(max(0, sx0 - 1), W - 1)
                sx1 = sx0 + 1
            if sy1 <= sy0:
                sy0 = min(max(0, sy0 - 1), H - 1)
                sy1 = sy0 + 1
            out[dy0:dy1, dx0:dx1] = resample(im.crop((sx0, sy0, sx1, sy1)), dx1 - dx0, dy1 - dy0)
    return out


def tiled(name, w, h, scale=S):
    im, _ = sprite(name)
    t = resample(im, max(1, int(round(im.width * scale))), max(1, int(round(im.height * scale))))
    reps = (h // t.shape[0] + 1, w // t.shape[1] + 1, 1)
    return np.tile(t, reps)[:h, :w]


def prefab_img(guid, texts=None, align=None, pad=1, min_px=8, scale=None, size=None, group=False, sizes=None):
    """an EVERY prefab rendered by every_date_ui's Renderer at S (or scale), centred on its own pivot, at its own size (or size, units): (premultiplied image, {node path: px rect x0, y0, x1, y1 in the image})."""
    S_ = scale or S
    root = L().load(guid)[0]
    ed.DateScreen.localize(root)
    for p, n in root.walk():
        if n.tmp is None:
            continue
        for k, v in (texts or {}).items():
            if p.endswith(k):
                n.tmp["text"] = v
        for k, v in (align or {}).items():
            if p.endswith(k):
                n.tmp["align"] = v
    if size:
        root.rt = dict(root.rt, size=size)
    for p, n in root.walk():
        for k, v in (sizes or {}).items():
            if p.endswith(k):
                n.rt = dict(n.rt, size=v)
    if group:
        root.group, root.min_px = True, min_px
    w, h = root.rt["size"]
    W, H = int(round(w * S_)) + 2 * pad, int(round(h * S_)) + 2 * pad
    root.rt = dict(root.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), pivot=(0.5, 0.5))
    r = ed.Renderer(L(), S_, (W, H), (W / 2.0, 0.0), canvas_h=H / (2.0 * S_), min_text_px=min_px)
    img = r.render(root)
    rects = {p: r.node_px[id(n)] for p, n in root.walk() if id(n) in r.node_px}
    return img, rects


def find_rect(rects, suffix):
    return [v for k, v in rects.items() if k.endswith(suffix)][0]


BTN_FILTER = "1dc2197d5833e4642983b61547928d93"
BTN_DEFAULT_S = "a4049554d40382d47a08228a12d98728"


def px_rect(r):
    """a prefab_img rect (x0, y0, x1, y1) as a layout.Rect."""
    return lay.Rect(r[0], r[1], r[2] - r[0], r[3] - r[1])


def function_button(guid, w, label=""):
    """EVERY's btn_function_s buttons (btn_filter, btn_reset: ShadowImage, ButtonImage, Icon, Label) rendered w px wide."""
    face = {"ButtonImagePosition": (w / S, 50), "ShadowImagePosition": (w / S, 50)}
    img, rects = prefab_img(guid, texts={"Label": label}, size=(w / S, 55), sizes=face)
    return img, px_rect(find_rect(rects, "ButtonImagePosition/ButtonImage")), \
        px_rect(find_rect(rects, "ButtonImagePosition/Label"))


def album_tree():
    if not hasattr(album_tree, "t"):
        album_tree.t = lay.Tree(os.path.join(TREES, "tree_level35.txt"))
    return album_tree.t


def ink_crop(img):
    """a text image cut to its ink (both axes): placed by its box, it is placed by its ink."""
    x0, y0, x1, y1 = lay.ink(img)
    return img[y0:y1, x0:x1]


def over(dst, src, x, y):
    h, w = src.shape[:2]
    xa, ya = max(0, x), max(0, y)
    xb, yb = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if xa >= xb or ya >= yb:
        return
    s = src[ya - y:yb - y, xa - x:xb - x]
    d = dst[ya:yb, xa:xb]
    dst[ya:yb, xa:xb] = s + d * (1 - s[..., 3:4])


def text_img(text, px, color=(1, 1, 1, 1), bold=False, outline=None, max_w=None):
    """EVERY's SDF font at px."""
    W = int(px * max(2, len(text)) * 1.3) + 16
    H = int(px * 2.2) + 8
    r = ed.Renderer(L(), 1.0, (W, H), (0.0, 0.0), canvas_h=H)
    tm = dict(text=text, size=px, color=tuple(color), align=0x201, style=1 if bold else 0,
              material=None, enabled=True)
    if outline:
        tm["material"] = dict(_OutlineWidth=outline[4] / (0.8333 * 6.0 * px / 40.0),
                              _OutlineColor=tuple(outline[:4]))
    img = np.zeros((H, W, 4))
    r.draw_text(img, tm, (4, 0, W - 4, H), (1.0, 1.0, 0.0, 0.0), 1.0)
    a = img[..., 3]
    cols = np.where(a.max(axis=0) > 0.01)[0]
    if not len(cols):
        return np.zeros((int(px * 1.3), 1, 4))
    x0, x1 = cols[0], cols[-1] + 1
    y0 = int(round(H / 2 - px * 0.65))
    y1 = y0 + int(round(px * 1.3))
    out = img[max(0, y0):y1, x0:x1]
    if max_w and out.shape[1] > max_w:
        out = resample_arr(out, max_w, out.shape[0])
    return out


def fit_text(text, px, color=(1, 1, 1, 1), bold=False, outline=None, max_w=None, min_px=8):
    """text at the largest whole pixel size <= px (down to min_px) that fits max_w, else cut with an ellipsis at min_px: always rasterized at its final size (no resampling)."""
    if not max_w:
        return text_img(text, px, color, bold, outline)
    for size in range(px, min_px - 1, -1):
        if text_width(text, size) <= max_w - 1:
            return text_img(text, size, color, bold, outline)
    t = text
    while len(t) > 1 and text_width(t + "…", min_px) > max_w - 1:
        t = t[:-1]
    return text_img(t + "…", min_px, color, bold, outline)


def resample_arr(p, w, h):
    out = np.zeros((h, w, 4))
    for c in range(4):
        ch = Image.fromarray(p[..., c].astype(np.float32), "F")
        out[..., c] = np.asarray(ch.resize((w, h), Image.LANCZOS), dtype=np.float64)
    out = np.clip(out, 0, 1)
    out[..., :3] = np.minimum(out[..., :3], out[..., 3:4])
    return out


def text_width(text, px):
    """advance width of a text in EVERY's TMP font (glyph table, point size 40)."""
    atlas, face, glyphs, chars = ed.Renderer.sdf()
    w = 0.0
    for ch in text:
        gi = chars.get("%04X" % ord(ch))
        g = glyphs.get(str(gi)) if gi is not None else None
        w += (g["adv"] if g else 20.0) * px / face["pointSize"]
    return w


def wrap_lines(text, px, max_w, max_lines=3):
    lines, cur = [], ""
    for ch in text:
        if text_width(cur + ch, px) > max_w - 2 and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def text_block(text, px, max_w, color, max_lines=3, gap=1):
    lines = wrap_lines(text, px, max_w, max_lines)
    imgs = [text_img(s, px, color) for s in lines]
    h = sum(i.shape[0] for i in imgs) + gap * (len(imgs) - 1)
    w = max(i.shape[1] for i in imgs)
    out = np.zeros((h, w, 4))
    y = 0
    for i in imgs:
        over(out, i, 0, y)
        y += i.shape[0] + gap
    return out


def gift_mock():
    global sprite
    own = sprite
    import gift_mock as m
    sprite = own
    return m

def load_cards():
    by_id = card_sources.load()
    master = json.load(open(os.path.join(MASTER, "CardMaster.json"), encoding="utf-8"))["card_info_list"]
    master.sort(key=lambda c: c["mc_id"])
    cmds = json.load(open(os.path.join(MASTER, "DateCommandMaster.json"), encoding="utf-8"))["date_command_list"]
    cmd_name = {}
    for c in cmds:
        g = GIRL_PREFIX.index(c["mcdc_label"][:3]) if c["mcdc_label"][:3] in GIRL_PREFIX else -1
        cmd_name[(c["mcdc_id"], g)] = c["mcdc_name"]
    out = []
    for i, m in enumerate(master):
        girl = 0 if m["mc_girl_manaka"] else 1 if m["mc_girl_rinko"] else 2
        r = by_id.get(m["mc_id"], {})
        title = re.sub(r"^［(.*)］.*$", r"\1", m["card_name"])
        voices = []
        for k in (1, 2, 3):
            v = m.get("mc_voice%d" % k) or ""
            if v and v != "0":
                voices.append((v, (m.get("voice_text%d" % k) or "").rstrip(" ▼")))
        out.append(dict(idx=i, id=m["mc_id"], girl=girl, rarity=m["mc_rarity"], attr=m["mc_attr_date"],
                        open=card_pool.is_open(m),
                        title=title, name=m["card_name"], cmd=cmd_name.get((m["mc_mcdcid"], girl), ""),
                        level=m["max_card_level"], image=card_path(m["mc_id"], r), voices=voices))
    back = [c["id"] for c in out if not c["image"]]
    if back:
        print("%d cards without art get the card back: %s" % (len(back), " ".join(map(str, back))))
    return out


def card_path(mc_id, r):
    """the card's art file from card_sources, or None (the card back)."""
    path = r.get("image")
    if path and not os.path.exists(path):
        print("card %d: %s not found" % (mc_id, path))
        return None
    return path or None


CARD_BACK = "card_thum_default"


def card_image(c):
    """the card's illustration (RGB), or EVERY's card back for a card without art."""
    if c["image"]:
        return Image.open(c["image"]).convert("RGB")
    if not hasattr(card_image, "back"):
        card_image.back = sprite(CARD_BACK)[0].convert("RGB")
    return card_image.back.copy()


def voice_symbol(stem):
    """bcsar sound name of a card voice (tools/every/card/card_voices.py)."""
    return "EVR_CV_" + stem[3:] if stem.startswith("SD_") else "EVR_CV_" + stem


def card_art(c):
    im = card_image(c)
    k = max(ART_W / im.width, ART_H / im.height)
    w, h = int(math.ceil(im.width * k)), int(math.ceil(im.height * k))
    im = im.resize((w, h), Image.LANCZOS)
    x0, y0 = (w - ART_W) // 2, (h - ART_H) // 2
    return im.crop((x0, y0, x0 + ART_W, y0 + ART_H))


INK = (0.24, 0.20, 0.25)
RIM_PX = 1.0
RIM_SS = 4


def _fit_size(text, px, max_w, min_px=8):
    """the (text, size) fit_text settles on."""
    for size in range(px, min_px - 1, -1):
        if text_width(text, size) <= max_w - 1:
            return text, size
    t = text
    while len(t) > 1 and text_width(t + "…", min_px) > max_w - 1:
        t = t[:-1]
    return t + "…", min_px


def _disc(r):
    n = int(math.ceil(r))
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    return xx * xx + yy * yy <= r * r + 1e-9


def title_layers(text, band_h):
    """the card-face title as a premultiplied image and its (x, y) in the band: EVERY's dark bold fill (its own coverage) over a white rim of RIM_PX (OURS, it holds on busy art)."""
    t, size = _fit_size(text, 10, TW - 16 - 4)
    g = text_img(t, size, (1, 1, 1, 1), bold=True)[..., 3]
    pad = 3
    a = np.pad(g, pad)
    h4 = text_img(t, size * RIM_SS, (1, 1, 1, 1), bold=True)[..., 3]
    big = np.pad(h4, (RIM_SS * (pad + 2) + 8))
    best = None
    for dy in range(-RIM_SS * 2 - 4, RIM_SS * 2 + 5):
        for dx in range(-RIM_SS * 2 - 4, RIM_SS * 2 + 5):
            o = np.roll(big, (dy, dx), (0, 1))
            c = _down(o, a.shape)
            if c is None:
                continue
            e = float(((c - a) ** 2).sum())
            if best is None or e < best[0]:
                best = (e, o)
    sm = best[1]
    r = RIM_PX * RIM_SS
    rim = _down(ndimage.grey_dilation(sm, footprint=_disc(r)), a.shape)
    out = np.zeros(a.shape + (4,))
    out[..., :3] = np.array((1.0, 1.0, 1.0)) * rim[..., None]
    out[..., 3] = rim
    out[..., :3] = np.array(INK) * a[..., None] + out[..., :3] * (1 - a[..., None])
    out[..., 3] = a + out[..., 3] * (1 - a)
    return out, 8 - pad, (band_h - g.shape[0]) // 2 - pad


def _down(big, shape):
    """box filter of a RIM_SS-times supersampled array down to shape (None if it does not tile)."""
    k = RIM_SS
    h, w = shape
    oy = (big.shape[0] - h * k) // 2
    ox = (big.shape[1] - w * k) // 2
    if oy < 0 or ox < 0:
        return None
    c = big[oy:oy + h * k, ox:ox + w * k]
    return c.reshape(h, k, w, k).mean(axis=(1, 3))


def card_face(c):
    """the card as EVERY shows it in the album: the image (750 x 938 units) with the name band thumbnail_cardname_bg_rarity<r-1>_<girl>, the girl logo thumbnail_girlname_<girl>, the title and the stars thumbnail_ic_rarity<r>_m."""
    p = np.asarray(card_art(c).convert("RGBA"), dtype=np.float64) / 255.0
    g = GIRLS[c["girl"]]
    if c["rarity"] == 4:
        over(p, scaled("thumbnail_frame_rarity4_kirakira_top", s=TW / 640.0), 0, 0)
        kb = scaled("thumbnail_frame_rarity4_kirakira_bottom", s=TW / 640.0)
        over(p, kb, 0, ART_H - kb.shape[0])
    band = scaled("thumbnail_cardname_bg_rarity%d_%s" % (c["rarity"] - 1, g) if c["rarity"] > 2 else
                  "thumbnail_cardname_bg_rarity1", TW, int(round(83 * TW / 640.0)))
    over(p, band, 0, BAND_Y)
    im, _ = sprite("thumbnail_girlname_" + g)
    logo = scaled("thumbnail_girlname_" + g, int(round(im.width * 12.0 / im.height)), 12)
    over(p, logo, 6, BAND_Y - 13)
    st = scaled(RARITY_STAR[c["rarity"]], s=0.5)
    over(p, st, TW - st.shape[1] - 6, BAND_Y - st.shape[0] - 1)
    ti, tx, ty = title_layers(c["title"], band.shape[0])
    over(p, ti, tx, BAND_Y + ty)
    return p


EJECT_W, EJECT_H = 205, 256
PAGE4_W, PAGE4_H = 416, 400


def rare4_page(c):
    """the illustration cover-fitted to 416 x 427 px (1300 x 1334 units), its centre 240 x 400."""
    im = card_image(c)
    W, H = 416, 427
    k = max(W / im.width, H / im.height)
    w, h = int(math.ceil(im.width * k)), int(math.ceil(im.height * k))
    im = im.resize((w, h), Image.LANCZOS)
    x0, y0 = (w - TW) // 2, (h - PAGE4_H) // 2
    im = im.crop((x0, y0, x0 + TW, y0 + PAGE4_H))
    p = np.asarray(im.convert("RGBA"), dtype=np.float64) / 255.0
    return p


def card_icon(c):
    """the cell image: EVERY's card icons are face crops (Images/card/normal/icon, not in the client)."""
    im = card_image(c)
    s = im.width
    y0 = int(im.height * 0.06)
    return im.crop((0, y0, s, y0 + s))


def cell_image(c):
    """CardFrame130x130 at 42 px: icon, thumbnail_frame_<girl>_m, thumbnail_ic_rarity<r>_m."""
    p = premul(card_icon(c).resize((CELL, CELL), Image.LANCZOS))
    mask = scaled("Eff_IconMask01", CELL, CELL)[..., 3:4]
    p = p * mask
    over(p, scaled(FRAME_ICON[c["girl"]], CELL, CELL), 0, 0)
    st = scaled(RARITY_STAR[c["rarity"]], s=CELL / 130.0)
    over(p, st, 3, CELL - st.shape[0] - 3)
    return p


CONVERT_UNITS, CONVERT_X, CONVERT_CY = (340.0, 56.0), 8, COUNT_Y + COUNT_H // 2


def convert_button():
    import growth_mock as gm
    return gm.render(gm.ebutton("default", gm.ed.loc("LABEL_CardMenu_ConvertButton", "才能のカケラ変換")), CONVERT_UNITS)


class Build:
    def __init__(self):
        self.pak = Pak()
        self.inc = []
        self.ids = {}

    def add(self, name, p, fmt=Pak.FMT_RGBA, ox=0, oy=0):
        self.ids[name] = self.pak.add(name, p, ox, oy, fmt)
        return self.ids[name]

    def bottom_bg(self):
        cv = np.zeros((BH, BW, 4))
        bg = scaled("common_bg", int(round(1000 * S)), int(round(1334 * S)))
        over(cv, bg, (BW - bg.shape[1]) // 2, (BH - bg.shape[0]) // 2)
        hdr = scaled("header_bg_Pixel", int(round(1279 * S)), int(round(210 * S)))
        over(cv, hdr, (BW - hdr.shape[1]) // 2, HEADER_H - hdr.shape[0])
        t = text_img("カードアルバム", 11, (1, 1, 1, 1), bold=True)
        over(cv, t, (BW - t.shape[1]) // 2, (HEADER_H - t.shape[0]) // 2)
        over(cv, nine_px("list_mask", LIST_W, LIST_H), LIST_X, LIST_Y)
        tile = tiled("list_tile", LIST_W - 6, LIST_H - 6)
        tm = nine_px("list_mask", LIST_W, LIST_H)[3:-3, 3:-3, 3:4]
        over(cv, tile * tm, LIST_X + 3, LIST_Y + 3)
        over(cv, nine_px("list_header", LIST_W, 10), LIST_X, LIST_Y)
        fo = nine_px("list_footer", LIST_W, 10)
        over(cv, fo * 0.82, LIST_X, LIST_Y + LIST_H - 10)
        over(cv, nine_px("list_frame", LIST_W, LIST_H) * 0.5, LIST_X, LIST_Y)
        return cv

    def fade_bar(self):
        h = COUNT_Y + COUNT_H - (FILTER_Y - 1)
        cv = np.zeros((h, BW, 4))
        y0 = FILTER_Y - 1
        img, face, _ = function_button(BTN_FILTER, FILTER_W)
        for x in FILTER_X:
            over(cv, img, int(round(x - face.x)), int(round(FILTER_Y - 1 - y0 - face.y)))
        over(cv, nine_px("album_maisuu", COUNT_W, COUNT_H), COUNT_X, COUNT_Y - y0)
        pane = "FadeInObjects/CardCountPane"
        fx = album_tree().rect(pane + "/FixText/Image", pane, (270, 36))
        fr = lay.Rect(COUNT_X + fx.x * S, COUNT_Y + (COUNT_H - fx.h * S) / 2.0, fx.w * S, fx.h * S)
        fr = lay.Rect(*[int(round(v)) for v in fr])
        over(cv, nine_px("album_maisuu_midashi", fr.w, fr.h), fr.x, fr.y - y0)
        lay.place(cv, text_img("枚数", 8, (1, 1, 1, 1)), fr.moved(0, -y0))
        return cv

    def top_bg(self):
        cv = np.zeros((TH, TW, 4))
        bg = scaled("common_bg", int(round(1000 * S)), int(round(1334 * S)))
        over(cv, bg, (TW - bg.shape[1]) // 2, (TH - bg.shape[0]) // 2)
        over(cv, nine_px("card_syousai_bg", TW - 6, TH - INFO_Y - 3), 3, INFO_Y)
        over(cv, nine_px("card_syousai_midashi_date", TW - 12, 12), 6, INFO_Y + 3)
        t = text_img("デートコマンド", 8, (1, 1, 1, 1))
        over(cv, t, 10, INFO_Y + 3 + (12 - t.shape[0]) // 2)
        y = INFO_Y + 34
        for x, w, s in ((6, 36, "所持数"), (122, 36, "レベル")):
            over(cv, nine_px("card_syousai_midashi", w, 13), x, y)
            t = text_img(s, 8, (1, 1, 1, 1))
            over(cv, t, x + (w - t.shape[1]) // 2, y + (13 - t.shape[0]) // 2)
        return cv

    def run(self, ncards=None, pak_only=False):
        cards = load_cards()
        os.makedirs(CARD_DIR, exist_ok=True)
        os.makedirs(PREVIEW, exist_ok=True)
        bot = self.bottom_bg()
        top = self.top_bg()
        self.add("BOT_BG", bot, Pak.FMT_565)
        self.add("FADE_BAR", self.fade_bar())
        self.add("TOP_BG", top, Pak.FMT_565)
        for a in range(5):
            self.add("TYPE_%d" % a, scaled(TYPE_ICON[a], 14, 14))
        self.add("LOCK", scaled("card_thum_m_mask", CELL, CELL))
        self.add("SEL", nine_px("datecommand_select_frame", CELL + 6, CELL + 6, scale=0.25))
        self.add("BACK", scaled("btn_back", BTN, int(round(65 * BTN / 60.0))))
        self.add("VOICE_ON", scaled("btn_voice_on", BTN, int(round(63 * BTN / 60.0))))
        self.add("VOICE_OFF", scaled("btn_voice_off", BTN, int(round(63 * BTN / 60.0))))
        conv = convert_button()
        self.add("CONVERT", conv)
        self.add("CONVERT_M", conv, Pak.FMT_A8)
        self.add("LEFT", scaled("btn_left", ARROW_W, ARROW_H))
        self.add("RIGHT", scaled("btn_right", ARROW_W, ARROW_H))
        self.add("VOICE_ICON", scaled("icon_card_voice", 12, 9))
        self.add("LP_ICON", scaled("ic_lovepoint", 12, 9))
        dark = (0.24, 0.20, 0.25, 1)
        for i, s in enumerate(("全員",) + GIRL_JP):
            self.add("F_GIRL_%d" % i, ink_crop(text_img(s, 8, (1, 1, 1, 1))), Pak.FMT_A8)
        for i, s in enumerate(("全レア", "★2", "★3", "★4")):
            self.add("F_RARE_%d" % i, ink_crop(text_img(s, 8, (1, 1, 1, 1))), Pak.FMT_A8)
        for i, s in enumerate(("全種類",) + TYPE_JP):
            self.add("F_TYPE_%d" % i, ink_crop(text_img(s, 8, (1, 1, 1, 1))), Pak.FMT_A8)
        d = self.decls = lay.Decls()
        d.grid("ALBUM_GRID", ALBUM_GRID.x, ALBUM_GRID.y, CELL, CELL, GAP, GAP, COLS, ROWS)
        d.rect("ALBUM_PAGER", ALBUM_PAGER)
        _, face, label = function_button(BTN_FILTER, FILTER_W)
        d.int("FILTER_FACE_Y", FILTER_Y - 1)
        d.rect("FILTER_LABEL_R", label.moved(-face.x, -face.y))
        cnt = album_tree().rect("FadeInObjects/CardCountPane/CountText", "FadeInObjects/CardCountPane",
                                 (COUNT_W / S, COUNT_H / S))
        d.rect("COUNT_VALUE_R", lay.sourced(lay.Rect(COUNT_X + cnt.x * S, COUNT_Y + cnt.y * S, cnt.w * S, cnt.h * S),
                                            lay.source(cnt)))
        conv_y = CONVERT_CY - conv.shape[0] // 2
        d.rect("CONVERT_R", lay.Rect(CONVERT_X, conv_y, conv.shape[1], conv.shape[0]))
        seen = np.nonzero((conv[..., 3] > 8.0 / 255).any(axis=0))[0]
        d.rect("CONVERT_TAP", lay.Rect(CONVERT_X + int(seen[0]), conv_y, int(seen[-1] - seen[0]) + 1, conv.shape[0]))
        self.add("T_LOCKED", text_img("未入手", 10, (1, 1, 1, 1), bold=True), Pak.FMT_A8)
        self.add("T_NOVOICE", text_img("ボイスはありません", 8, (1, 1, 1, 1)), Pak.FMT_A8)
        self.add("T_EMPTY", text_img("該当するカードはありません", 9, (1, 1, 1, 1)), Pak.FMT_A8)
        self.add("T_LV", text_img("Lv", 8, (1, 1, 1, 1)), Pak.FMT_A8)
        self.digit_font("0123456789/×+-%", 8)
        self.digit_font("0123456789/×+-%", 10)
        n = self.pak.write(PAK)
        print("cards.pak: %d sprites, %d bytes" % (len(self.pak.sprites), n))
        if pak_only:
            self.write_inc(cards)
            sprite_guard.check(BAKED, sprite_sets(), sprite_size)
            self.home_page2()
            return
        thumbs = []
        nc = len(cards) if ncards is None else min(ncards, len(cards))
        for c in cards[:nc]:
            if not c["image"]:
                print("card %d: no art, the card back" % c["id"])
            thumbs.append(cell_image(c))
            self.card_file(c)
        with open(os.path.join(CARD_DIR, "thumbs.bin"), "wb") as f:
            f.write(struct.pack("<4sHHH2x", b"LPTH", 1, len(cards), CELL))
            for i in range(len(cards)):
                p = thumbs[i] if i < len(thumbs) else np.zeros((CELL, CELL, 4))
                f.write(to_u32(p).astype("<u4").tobytes())
        self.write_inc(cards)
        sprite_guard.check(BAKED, sprite_sets(), sprite_size)
        self.home_page2()
        if dev_checks.on():
            self.previews(cards, thumbs, bot, top)

    def digit_font(self, chars, px):
        glyphs = []
        lh = int(round(px * 1.3))
        for ch in chars:
            im = text_img(ch, px, (1, 1, 1, 1))
            a = np.clip(np.round(im[..., 3] * 255), 0, 255).astype(np.uint8)
            h, w = a.shape
            glyphs.append((ord(ch), 0, 0, w, h, w + (0 if ch in "/×" else 0), a.tobytes()))
        glyphs.append((ord(" "), 0, 0, 0, 0, max(2, px // 3), b""))
        glyphs.sort()
        self.pak.fonts.append(("digits%d" % px, lh, lh, glyphs, None))

    def card_file(self, c):
        face = card_face(c)
        a565 = to_565(face).astype("<u2").tobytes()
        title = fit_text(c["title"], 9, (1, 1, 1, 1), max_w=TW - 16)
        cmd = fit_text(c["cmd"] or "-", 9, (1, 1, 1, 1), max_w=TW - 34)
        vts = [text_block(t, 8, TW - 30, (1, 1, 1, 1), max_lines=3) for _, t in c["voices"]]
        blobs = [a565]

        def a8(p):
            return np.clip(np.round(p[..., 3] * 255), 0, 255).astype(np.uint8).tobytes()
        parts = [(ART_W, ART_H, a565), (title.shape[1], title.shape[0], a8(title)), (cmd.shape[1], cmd.shape[0], a8(cmd))]
        parts += [(v.shape[1], v.shape[0], a8(v)) for v in vts]
        parts += [(0, 0, b"")] * (6 - len(parts))
        ej = resample_arr(face, EJECT_W, EJECT_H)
        ej[..., 3] = 1.0
        parts.append((EJECT_W, EJECT_H, to_565(ej).astype("<u2").tobytes()))
        if c["rarity"] == 4:
            parts.append((TW, PAGE4_H, to_565(rare4_page(c)).astype("<u2").tobytes()))
        hdr_size = 4 + 2 + 2 + 1 + 1 + 2 + 8 * 8
        off = hdr_size
        table = b""
        data = b""
        for i in range(8):
            if i < len(parts) and parts[i][0]:
                w, h, b = parts[i]
                while (off + len(data)) % 4:
                    data += b"\0"
                table += struct.pack("<HHI", w, h, off + len(data))
                data += b
            else:
                table += struct.pack("<HHI", 0, 0, 0)
        hdr = struct.pack("<4sHHBB2x", b"LPCD", 2, c["idx"], len(vts), c["rarity"]) + table
        assert len(hdr) == hdr_size
        open(os.path.join(CARD_DIR, "c%03d.bin" % c["idx"]), "wb").write(hdr + data)

    def write_inc(self, cards):
        o = ["// Generated by plugin/tools/gen/gen_cards_ui.py - do not edit.", "#pragma once", ""]
        o.append("namespace cardsui {")
        o.append("enum Spr : u32 {")
        for name, i in sorted(self.ids.items(), key=lambda x: x[1]):
            o.append("    SP_%s = %d," % (name, i))
        o.append("    SPRITE_COUNT = %d" % len(self.pak.sprites))
        o.append("};")
        o += lay.id_runs("SP_", self.ids)
        o.append("enum Font : u32 { FONT_8 = 0, FONT_10 = 1 };")
        for k, v in (("BW", BW), ("BH", BH), ("TW", TW), ("TH", TH), ("HEADER_H", HEADER_H), ("FILTER_Y", FILTER_Y),
                     ("FILTER_H", FILTER_H), ("FILTER_W", FILTER_W), ("COUNT_X", COUNT_X), ("COUNT_Y", COUNT_Y),
                     ("COUNT_W", COUNT_W), ("COUNT_H", COUNT_H), ("LIST_X", LIST_X), ("LIST_Y", LIST_Y),
                     ("LIST_W", LIST_W), ("LIST_H", LIST_H), ("CELL", CELL), ("GAP", GAP), ("COLS", COLS),
                     ("ROWS", ROWS), ("FOOT_Y", FOOT_Y), ("ARROW_W", ARROW_W), ("ARROW_H", ARROW_H),
                     ("BTN", BTN), ("ART_W", ART_W), ("ART_H", ART_H), ("BAND_Y", BAND_Y), ("INFO_Y", INFO_Y)):
            o.append("constexpr int %s = %d;" % (k, v))
        o.append("constexpr int FILTER_X[3] = {%s};" % ", ".join(map(str, FILTER_X)))
        o += self.decls.lines()
        o.append("struct CardUi { u8 girl, rarity, attr, voices; u8 level, open; const char *voice[3]; };")
        o.append("const CardUi kCardUi[%d] = {" % len(cards))
        for c in cards:
            vs = ['"%s"' % voice_symbol(v) for v, _ in c["voices"]] + ["nullptr"] * (3 - len(c["voices"]))
            o.append("    {%d, %d, %d, %d, %d, %d, {%s}},   // %d %s" % (c["girl"], c["rarity"], c["attr"], len(c["voices"]),
                                                               c["level"], c["open"], ", ".join(vs), c["id"], c["name"]))
        o.append("};")
        o.append("}  // namespace cardsui")
        open(INC, "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")
        print("wrote", INC)

    def home_page2(self):
        def every(name):
            im, _ = sprite(name)
            return np.asarray(im.convert("RGBA"), np.float32) / 255.0

        def cut(layer):
            ys, xs = np.where(layer[..., 3] > 0)
            x0, y0 = int(xs.min()), int(ys.min())
            return layer[y0:ys.max() + 1, x0:xs.max() + 1].astype(np.float64), x0, y0

        def placed(layer, img, x, y):
            """the entry's layer with its pixels at (x, y) (a layout override moved it)."""
            out = np.zeros_like(layer)
            h, w = img.shape[:2]
            x0, y0 = max(x, 0), max(y, 0)
            x1, y1 = min(x + w, layer.shape[1]), min(y + h, layer.shape[0])
            if x1 > x0 and y1 > y0:
                out[y0:y1, x0:x1] = img[y0 - y:y1 - y, x0 - x:x1 - x]
            return out

        pak, ids = Pak(), {}
        p2, fl = hp.Page2(every), hp.Flip(every)
        rows, preview = [], []
        for e in hp.PAGE2:
            name = ENTRY_NAME[e[2]]
            layer, notes = p2.entry(*e)
            img, x, y = cut(layer)
            r = lay.adjust("ENTRY_" + name, lay.Rect(x, y, img.shape[1], img.shape[0]), resizable=False,
                           kind="sprite", baked=True, src=(lay.SRC_NLPP, "Myroom.arc slot %s (%s)" % (e[0], e[2])))
            dx, dy = r.x - x, r.y - y
            if dx or dy:
                layer = placed(layer, img, r.x, r.y)
                if notes["touch"]:
                    notes["touch"] = lay.Rect(*notes["touch"]).moved(dx, dy)
            ids[name] = pak.add(name, img, x + dx, y + dy)
            press = name
            if notes["live"]:
                img, x, y = cut(p2.entry(*e, pressed=True)[0])
                press = name + "_PRESSED"
                ids[press] = pak.add(press, img, x + dx, y + dy)
            rows.append((name, press, notes))
            preview.append(layer)
        gift = self.gift_dialog(pak, ids)
        n = pak.write(HOME_PAK)
        print("home.pak: %d sprites, %d bytes" % (len(pak.sprites), n))

        d = lay.Decls()
        _, ax, ay, _, _ = fl.rects()[0]
        d.rect("FLIP_TOUCH", fl.touch)
        d.int("ARROW_W", fl.arrow_r.shape[1])
        d.int("ARROW_H", fl.arrow_r.shape[0])
        d.int("DOT_W", fl.dot.shape[1])
        d.int("DOT_H", fl.dot.shape[0])
        d.int("ARROW_X", ax)
        d.int("ARROW_Y", ay)
        d.int("DOT_X", fl.dot_x)
        d.int("DOT_Y0", fl.dot_y[0])
        d.int("DOT_Y1", fl.dot_y[1])
        d.int("SLIDE_FRAMES", hp.SLIDE_FRAMES)
        win = hp.measured()["wallpaper"]["window"]
        jpg_w = Image.open(hp.BG_JPG).size[0]
        d.int("WALL_ROW0", win[0])
        d.int("WALL_COL0", jpg_w - 1 - win[1])
        for name, _, notes in rows:
            if notes["touch"]:
                d.rect("TOUCH_" + name, lay.sourced(lay.Rect(*notes["touch"]), (lay.SRC_NLPP, "the entry's touch box")))
        nlpp_touch = []
        for i, (x0, y0, x1, y1) in enumerate(hp.touch_rects()):
            nlpp_touch.append("NLPP_TOUCH_%d" % i)
            d.rect(nlpp_touch[-1], lay.sourced(lay.Rect(x0, y0, x1 - x0 + 1, y1 - y0 + 1),
                                               (lay.SRC_NLPP, "the menu's bnd1")), adjusted=True)
        o = ["// Generated by plugin/tools/gen/gen_cards_ui.py - do not edit.",
             "// Page 2 of NLPP's home menu: sprite ids of sdmc:/lpdlc/ui/home.pak, layout (book px).",
             "#pragma once", "", "namespace homeui {", "enum Spr : u32 {"]
        for name, i in sorted(ids.items(), key=lambda kv: kv[1]):
            o.append("    SP_%s = %d," % (name, i))
        o.append("    SPRITE_COUNT = %d" % len(pak.sprites))
        o.append("};")
        o.append("enum Entry : u8 { %s, ENTRY_COUNT };" % ", ".join("E_" + r[0] for r in rows))
        o += d.lines()
        o.append("constexpr ::lpdlc::UiRect kNlppTouch[] = {%s};" % ", ".join(nlpp_touch))
        o.append("// the dots' tints (0x00BBGGRR): NLPP's cyan (main_flame's most saturated texel) for the")
        o.append("// page shown, the labels' ink for the other")
        o.append("constexpr u32 DOT_ON = 0x%06x, DOT_OFF = 0x%06x;" % (bgr(fl.cyan), bgr(fl.ink)))
        o.append("struct EntryUi { u32 spr, sprPressed; bool live; ::lpdlc::UiRect touch; };")
        o.append("constexpr EntryUi kEntry[ENTRY_COUNT] = {")
        for name, press, notes in rows:
            o.append("    {SP_%s, SP_%s, %s, %s},   // %s %s%s" % (
                name, press, "true" if notes["live"] else "false", "TOUCH_" + name if notes["touch"] else "{0, 0, 0, 0}",
                notes["slot"], notes["kind"], "" if notes["live"] else ", locked (NLPP's disabled state)"))
        o.append("};")
        o += gift["lines"]
        o.append("// the flip control's pieces: premultiplied 0xAABBGGRR arrows, the dot's alpha")
        for name, words in (("kArrowR", to_u32(premul_arr(fl.arrow_r))), ("kArrowL", to_u32(premul_arr(fl.arrow_l)))):
            o += c_array("const u32", name, ["0x%08x" % w for w in words.ravel()])
        dot = np.clip(np.round(fl.dot[..., 3] * 255), 0, 255).astype(np.uint8)
        o += c_array("const u8", "kDot", [str(int(a)) for a in dot.ravel()])
        o.append("}  // namespace homeui")
        open(HOME_INC, "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")
        print("wrote", HOME_INC)
        if not dev_checks.on():
            return

        wall = hp.wallpaper_bottom()
        bg = wall.copy()
        for layer in preview:
            hp.over_premul(wall, layer)
        fl.draw(wall, 2)
        save(np.concatenate([wall, np.ones(wall.shape[:2] + (1,))], 2), os.path.join(PREVIEW, "home_page2"))
        fl.draw(bg, 2)
        ldir = os.path.join(PREVIEW, "home_page2_layers")
        os.makedirs(ldir, exist_ok=True)
        Image.fromarray(np.clip(np.round(bg * 255), 0, 255).astype(np.uint8), "RGB").save(os.path.join(ldir, "bg.png"))
        meta = {}
        for (name, _, _), layer in zip(rows, preview):
            img, x, y = cut(layer)
            a = img[..., 3:4]
            rgb = np.where(a > 0, img[..., :3] / np.maximum(a, 1e-6), 0)
            px = np.clip(np.round(np.concatenate([rgb, a], 2) * 255), 0, 255).astype(np.uint8)
            Image.fromarray(px, "RGBA").save(os.path.join(ldir, "ENTRY_%s.png" % name))
            meta["ENTRY_" + name] = [x, y, img.shape[1], img.shape[0]]
        json.dump(meta, open(os.path.join(ldir, "layers.json"), "w", encoding="utf-8"), indent=1)
        self.gift_check(pak, gift, wall)

    def gift_dialog(self, pak, ids):
        full, under, face = gift_mock().layers(es.START_TICKETS)
        dim = full[2, 2].copy()
        assert dim[:3].max() == 0 and 0 < dim[3] < 1
        rows = np.where(np.abs(full - dim).max(axis=(1, 2)) > 1e-6)[0]
        y0, y1 = int(rows.min()), int(rows.max()) + 1
        assert (np.abs(full[:y0] - dim).max() if y0 else 0) <= 1e-6
        ys, xs = np.where(face[..., 3] > 0.5 / 255)
        box = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        assert y0 <= box[1] and box[3] + 1 <= y1, "閉じる and its pressed copy lie in the window's rows"
        first = len(pak.sprites)
        ids["GIFT_WIN"] = pak.add("GIFT_WIN", full[y0:y1], 0, y0)
        ids["GIFT_UNDER"] = pak.add("GIFT_UNDER", under[box[1]:box[3] + 1, box[0]:box[2]], box[0], box[1])
        ids["GIFT_FACE"] = pak.add("GIFT_FACE", face[box[1]:box[3], box[0]:box[2]], box[0], box[1])
        ids["GIFT_MASK"] = pak.add("GIFT_MASK", face[box[1]:box[3], box[0]:box[2]], box[0], box[1], Pak.FMT_A8)
        d = lay.Decls()
        d.int("GIFT_FIRST", first)
        d.int("GIFT_COUNT", len(pak.sprites) - first)
        d.int("GIFT_DIM_A", int(round(dim[3] * 255)))
        d.rect("GIFT_CLOSE", lay.sourced(lay.Rect(box[0], box[1], box[2] - box[0], box[3] - box[1]),
                                         (lay.SRC_EVERY, "PresentGetResultDialog Footer/CenterButtonPosition")))
        lines = ["// the starting gift's dialog (gift_dialog): home.pak's sprites GIFT_FIRST .. + GIFT_COUNT, the holder's",
                 "// dim alpha, 閉じる's box (its touch, the press's place)"] + d.lines()
        print("gift dialog: window rows %d..%d, 閉じる %s, dim %d" % (y0, y1, box, int(round(dim[3] * 255))))
        return dict(lines=lines, rows=(y0, y1), box=box, dim=dim, full=full)

    def gift_check(self, pak, gift, page):
        y0, y1 = gift["rows"]
        dim = np.round(gift["dim"] * 255) / 255.0
        base = np.concatenate([page, np.ones(page.shape[:2] + (1,))], 2)
        ours = base.copy()
        ours[:y0] = dim + ours[:y0] * (1 - dim[3])
        ours[y1:] = dim + ours[y1:] * (1 - dim[3])
        win = pak.sprites[pak.ids["GIFT_WIN"]][7]
        win = np.round(win * 255) / 255.0
        ours[y0:y1] = win + ours[y0:y1] * (1 - win[..., 3:4])
        gfm = gift_mock()
        d, h = gfm.result_dialog(es.START_TICKETS)
        mock = gfm.gm.popup(base, d, h)[0]
        err = float(np.abs(np.round(ours[..., :3] * 255) - np.round(mock[..., :3] * 255)).max())
        save(ours, os.path.join(PREVIEW, "home_page2_gift"))
        save(mock, os.path.join(PREVIEW, "home_page2_gift_mock"))
        print("  gift dialog over page 2 vs gift_mock: max %d / 255 (allowed %d)" % (err, GIFT_TOL))
        if err > GIFT_TOL:
            raise SystemExit("gift dialog: page 2 with the dialog differs from gift_mock by %d / 255" % err)

    def previews(self, cards, thumbs, bot, top):
        for sel in (0, 100):
            for owned in (True, False):
                b = bot.copy()
                for k in range(COLS * ROWS):
                    i = k
                    if i >= len(thumbs):
                        break
                    x = ALBUM_GRID.x + (k % COLS) * (CELL + GAP)
                    y = ALBUM_GRID.y + (k // COLS) * (CELL + GAP)
                    t = thumbs[i].copy()
                    if k % 3 == 2:
                        t = silhouette(t)
                        over(t, self.spr("LOCK"), 0, 0)
                    over(b, t, x, y)
                    if k == sel % (COLS * ROWS):
                        over(b, self.spr("SEL"), x - 3, y - 3)
                save(b, os.path.join(PREVIEW, "cards_bottom_%d" % sel))
                if sel >= len(cards):
                    continue
                c = cards[sel]
                t = top.copy()
                art = card_face(c)
                if not owned:
                    art = silhouette(art)
                over(t, art, 0, 0)
                over(t, self.spr("TYPE_%d" % (c["attr"] - 1)), 8, INFO_Y + 17)
                over(t, text_img(c["cmd"], 9, (0.24, 0.20, 0.25, 1), max_w=TW - 70), 26, INFO_Y + 17)
                if c["voices"] and owned:
                    over(t, self.spr("VOICE_ICON"), 8, INFO_Y + 55)
                    over(t, text_block(c["voices"][0][1], 8, TW - 30, (0.24, 0.20, 0.25, 1)), 24, INFO_Y + 53)
                if not owned:
                    lk = self.spr("T_LOCKED")
                    over(t, lk, (TW - lk.shape[1]) // 2, ART_H // 2)
                save(t, os.path.join(PREVIEW, "cards_top_%d_%s" % (sel, "owned" if owned else "locked")))

    def spr(self, name):
        i = self.ids[name]
        _, fmt, w, h, ox, oy, _, p = self.pak.sprites[i]
        return p


def premul_arr(t):
    """straight-alpha float RGBA -> premultiplied float64."""
    p = np.asarray(t, np.float64).copy()
    p[..., :3] *= p[..., 3:4]
    return p


def c_array(ctype, name, items, per_line=12):
    """lines of a C array definition."""
    out = ["%s %s[%d] = {" % (ctype, name, len(items))]
    for i in range(0, len(items), per_line):
        out.append("    " + ", ".join(items[i:i + per_line]) + ",")
    return out + ["};"]


def bgr(rgb):
    """float RGB 0..1 -> 0x00BBGGRR (a mask's tint)."""
    r, g, b = (int(round(float(c) * 255)) for c in rgb[:3])
    return b << 16 | g << 8 | r


def silhouette(p):
    """unowned: EVERY shows the cell under LockedIcon."""
    q = p.copy()
    q[..., :3] = q[..., :3] * (20.0 / 255.0) + np.array([16, 18, 28]) / 255.0 * q[..., 3:4]
    return q


def save(p, path):
    rgb = np.clip(np.round(p[..., :3] * 255), 0, 255).astype(np.uint8)
    im = Image.fromarray(rgb, "RGB")
    im.save(path + "_1x.png")
    im.resize((im.width * 2, im.height * 2), Image.NEAREST).save(path + "_2x.png")


def main(argv):
    if "--home" in argv:
        dev_checks.turn_on()
        os.makedirs(PREVIEW, exist_ok=True)
        try:
            Build().home_page2()
        finally:
            lay.write_elements("gen_cards_ui_home")
        sprite_guard.check(BAKED, sprite_sets(), sprite_size)
        return
    n = int(argv[argv.index("--cards") + 1]) if "--cards" in argv else None
    try:
        Build().run(n, pak_only="--pak-only" in argv)
    finally:
        lay.write_elements("gen_cards_ui")


if __name__ == "__main__":
    main(sys.argv[1:])
