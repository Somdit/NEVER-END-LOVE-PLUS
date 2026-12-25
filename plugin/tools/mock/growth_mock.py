# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the card growth screens for the 3DS held like a book, built from EVERY's prefabs."""
import collections
import copy
import json
import os
import re
import struct
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import gen_cards_ui as gc
import every_growth as eg
import every_popup as ep
import layout as lay


ed = gc.ed
S = gc.S
BW, BH, TW, TH = 240, 320, 240, 400
OUT = os.path.join(local_paths.WORK, "cards", "growth_mock")
INK = (0.3, 0.3, 0.3, 1.0)
TEAL = (0.04, 0.29, 0.34, 1.0)
WHITE = (1, 1, 1, 1)

F_CARDINFO = "8e9e29668f9df9e489f1650dfba69521"
F_POWERUP = "b76155722e54fd449b29aec50249c9f4"
F_UNLOCK = "358ede8711c5d214093bfbb81636975c"
F_RESULT = "28ec025c22a158e44b1b42fc4faff07f"
F_MATINFO = "7da75d76e4cff62438cdf42151bf0710"
F_MATLIST = "abb99e715f391074aaffb71c4d7ded85"
F_MATNUM = "bfbf68dea4c596342875849b5c0ab2a3"
F_SELLDLG = "a086f0ec102f8a0438620cfddbb767f1"
F_LOCK = "581feb6d637ce3a41a20fa6d9d6a1bfd"
F_POPUP9 = "2daf6e2023d3c4f468e19b09e3c10418"

SCHOOL_ICON = {1: "kagaku", 2: "benkyou", 3: "bijyutu", 4: "ongaku", 5: "undou", 6: "bukatu", 7: "iinkai",
               8: "baito", 9: "ie_benkyou", 10: "ie_undou", 11: "ie_miryoku", 12: "ie_hobby", 13: "ie_gaisyutu"}
DATE_ICON = ("kiku", "kaiwa", "miru", "hureai", "kimeru")


_IDX = {}


def _index():
    if not _IDX:
        env = gc.L().env
        for fn in env.files:
            for pid, o in env.objects(fn).items():
                if o.type.name != "Sprite":
                    continue
                try:
                    nm = o.read().name
                except Exception:
                    continue
                _IDX.setdefault(nm, []).append((fn, pid))
        for v in _IDX.values():
            v.sort()
    return _IDX


def _sprite(name, pick=0):
    refs = _index().get(name)
    if not refs:
        raise KeyError(name)
    im, border, ppu, _ = gc.L().sprite(refs[min(pick, len(refs) - 1)])
    return im, border


gc.sprite = _sprite


def ref(name):
    return _index()[name][0]


def spr(name, w=None, h=None, s=S):
    return gc.scaled(name, w, h, s)


def over(dst, src, x, y):
    gc.over(dst, src, int(round(x)), int(round(y)))


def centered(dst, src, cx, cy):
    over(dst, src, cx - src.shape[1] / 2.0, cy - src.shape[0] / 2.0)


def text(t, px=8, color=INK, bold=False, max_w=None):
    return gc.fit_text(t, px, color, bold, max_w=max_w)


def dim(p, k):
    q = p.copy()
    q[..., :3] *= k
    return q


def blank(w, h, rgb=None):
    c = np.zeros((h, w, 4))
    if rgb is not None:
        c[..., :3] = rgb
        c[..., 3] = 1.0
    return c


def prefab(fn, texts=None, sprites=None, active=None, size=None, scale=S, pad=1, colors=None, min_px=8,
           path=None, positions=None, exact=False, values=None, sizes=None, rects=None, fills=None,
           plate_fixed=None, plate_kinds=None):
    roots = gc.L().load(fn)
    root = roots[0]
    if path:
        head, _, rest = path.partition("/")
        root = next(r for r in roots if r.name == head)
        root = root.find(rest) if rest else root
    ed.DateScreen.localize(root)
    for p, n in root.walk():
        for k, v in (texts or {}).items():
            if p.endswith(k) and n.tmp is not None:
                n.tmp["text"] = v
                c = re.match(r"^<color=#([0-9A-Fa-f]{6})>(.*)</color>$", v, re.S)
                if c:
                    n.tmp["text"] = c.group(2)
                    n.tmp["color"] = tuple(int(c.group(1)[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) + (1.0,)
        for k, v in (sprites or {}).items():
            if p.endswith(k) and n.image is not None:
                n.image["sprite_ref"] = v if isinstance(v, tuple) else ref(v)
                n.image["sprite"] = v[1] if isinstance(v, tuple) else v
        for k, v in (colors or {}).items():
            if p.endswith("/" + k) and n.image is not None:
                n.image["color"] = v
        for k, v in (active or {}).items():
            if p.endswith("/" + k):
                n.active = v
        for k, v in (positions or {}).items():
            if p.endswith("/" + k) and n.rt:
                n.rt = dict(n.rt, pos=v)
        for k, v in (sizes or {}).items():
            if p.endswith("/" + k) and n.rt:
                n.rt = dict(n.rt, size=v)
        for k, v in (fills or {}).items():
            if p.endswith(k) and n.image is not None:
                n.image["fill_amount"] = v
        for k, v in (values or {}).items():
            if p.endswith(k) and n.value_indicator is not None:
                ed.set_sprite_value(n, v)
        if exact and n.tmp is not None and n.tmp.get("autosize"):
            n.tmp["fit_x"] = True
    if size:
        root.rt = dict(root.rt, size=size)
    w, h = root.rt["size"]
    W, H = int(round(w * scale)) + 2 * pad, int(round(h * scale)) + 2 * pad
    root.rt = dict(root.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), pivot=(0.5, 0.5))
    r = ed.Renderer(gc.L(), scale, (W, H), (W / 2.0, 0.0), canvas_h=H / (2.0 * scale), min_text_px=min_px)
    r.layout_groups = r.tiled_borders = exact
    r.plate_fixed = plate_fixed
    img = r.render(root)
    if plate_kinds is not None:
        plate_kinds.update(getattr(r, "plate_kinds", None) or {})
    if rects is None:
        return img
    found = {}
    for p, n in root.walk():
        for k in rects:
            if p.endswith(k) and id(n) in r.node_px:
                x0, y0, x1, y1 = r.node_px[id(n)]
                found[k] = lay.Rect(x0, y0, x1 - x0, y1 - y0)
    missing = [k for k in rects if k not in found]
    if missing:
        raise KeyError("prefab %s: no rendered node %s" % (fn, missing))
    return img, found


def window(w_px, h_px):
    """EVERY's PopUpBg9slice (the dialogs' window) at w x h px."""
    return prefab(F_POPUP9, size=(w_px / S, h_px / S), pad=0)


def card_face(idx):
    raw = open(os.path.join(gc.CARD_DIR, "c%03d.bin" % idx), "rb").read()
    w, h, off = struct.unpack_from("<HHI", raw, 12)
    px = np.frombuffer(raw, dtype="<u2", count=w * h, offset=off).reshape(h, w).astype(np.uint32)
    out = np.ones((h, w, 4))
    out[..., 0] = ((px >> 11) & 31) / 31.0
    out[..., 1] = ((px >> 5) & 63) / 63.0
    out[..., 2] = (px & 31) / 31.0
    return out


def card_thumb(idx):
    raw = open(os.path.join(gc.CARD_DIR, "thumbs.bin"), "rb").read()
    magic, ver, n, cell = struct.unpack_from("<4sHHH2x", raw, 0)
    off = 12 + idx * cell * cell * 4
    a = np.frombuffer(raw, dtype=np.uint8, count=cell * cell * 4, offset=off).reshape(cell, cell, 4)
    return a.astype(np.float64) / 255.0


def header(cv, title):
    """CommonHeader: header_bg_Pixel's lower 115 units, SceneTitle (34 units) at y -84."""
    bg = spr("header_bg_Pixel", int(round(1279 * S)), int(round(210 * S)))
    over(cv, bg, (BW - bg.shape[1]) / 2.0, 115 * S - bg.shape[0])
    centered(cv, text(title, 11, WHITE, True), BW / 2.0, (115 - 31) * S)


def footer(cv, back=True):
    """CommonFooter (100 units): btn_back at the left (BackOrHomePosition x 12)."""
    if back:
        b = spr("btn_back", 19, 19)
        over(cv, b, 4, BH - 25)


def background(w, h, name="common_bg"):
    bg = spr(name, int(round(1000 * S)), int(round(1334 * S)))
    out = blank(w, h, (1, 1, 1))
    over(out, bg, (w - bg.shape[1]) / 2.0, (h - bg.shape[0]) / 2.0)
    return out


def dimmer(cv, a=0.5):
    cv[..., :3] *= (1 - a)


def pair(top, bottom, gap=6):
    out = np.zeros((TH + gap + BH, max(TW, BW), 4))
    out[..., :3] = 0.16
    out[..., 3] = 1
    over(out, top, 0, 0)
    over(out, bottom, 0, TH + gap)
    return out


def save(p, path):
    a = np.clip(p, 0, 1)
    rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
    img = np.concatenate([rgb, a[..., 3:4]], axis=-1)
    Image.fromarray(np.round(img * 255).astype(np.uint8), "RGBA").save(path)


def button(sprite, w, h, label, color):
    """EVERY's ButtonBase: ShadowImage (black 0.4, 2.5 units lower) + ButtonImage + Label."""
    out = np.zeros((h + 2, w, 4))
    face = gc.nine_px(sprite, w, h)
    sh = face.copy()
    sh[..., :3] = 0
    over(out, sh * 0.4, 0, 1)
    over(out, face, 0, 0)
    centered(out, text(label, 8, color, True, max_w=w - 6), w / 2.0, h / 2.0)
    return out


def contact(shots, path):
    pad = 12
    imgs = []
    for cap, p in shots:
        a = np.clip(p, 0, 1)
        rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
        im = Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB")
        im = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
        imgs.append((cap, im))
    W = sum(i.width for _, i in imgs) + pad * (len(imgs) + 1)
    H = max(i.height for _, i in imgs) + 2 * pad + 22
    sheet = Image.new("RGB", (W, H), (36, 36, 40))
    x = pad
    for cap, im in imgs:
        sheet.paste(im, (x, pad + 22))
        cap_img = gc.text_img(cap, 14, (1, 1, 1, 1), True)
        a = np.clip(cap_img, 0, 1)
        rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
        ci = Image.fromarray(np.round(np.concatenate([rgb, a[..., 3:4]], -1) * 255).astype(np.uint8), "RGBA")
        sheet.paste(ci, (x, pad), ci)
        x += im.width + pad
    sheet.save(path)


def contact_rows(rows, path, pad=12):
    """the contact sheet with one row per screen group: [(group label, [(caption, image)])], 2x, the group label above its row, each caption above its image."""
    def rgb_im(p, k=2):
        a = np.clip(p, 0, 1)
        rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
        im = Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB")
        return im.resize((im.width * k, im.height * k), Image.NEAREST)

    def label(t, px, col):
        a = np.clip(gc.text_img(t, px, col, True), 0, 1)
        rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
        return Image.fromarray(np.round(np.concatenate([rgb, a[..., 3:4]], -1) * 255).astype(np.uint8), "RGBA")

    built = [(g, [(c, rgb_im(p)) for c, p in shots]) for g, shots in rows]
    W = max(sum(i.width for _c, i in s) + pad * (len(s) + 1) for _g, s in built)
    H = sum(max(i.height for _c, i in s) + 22 + 30 + pad for _g, s in built) + pad
    sheet = Image.new("RGB", (W, H), (36, 36, 40))
    y = pad
    for g, s in built:
        gl = label(g, 18, (1.0, 0.85, 0.4, 1))
        sheet.paste(gl, (pad, y), gl)
        y += 30
        x = pad
        for c, im in s:
            cl = label(c, 14, (1, 1, 1, 1))
            sheet.paste(cl, (x, y), cl)
            sheet.paste(im, (x, y + 22))
            x += im.width + pad
        y += max(i.height for _c, i in s) + 22 + pad
    sheet.save(path)


SS = 4
CANVAS = (BW / S, BH / S)
F_CSPOP = "8cadcee3876d6c243bca27f4dce05e75"
F_CSPOP_BG = "d0678a0f00c98f740b38e816dfa4a0bf"
F_ONICONTEXT_L = "2b827789ec8b13747a80fabc9f189f24"
PILL_ROW = 24.0 * 8.0 / (20.0 * S)
TAG_H = 26.0 * 8.0 / (20.0 * S)
F_CELLINFO = "991025016baf899409c4e8c9df7f4225"
F_CELLIMAGE = "51e141e66b371864a8cd0c4210463050"
F_ONICONTEXT = "dbcc48b9dfdd49e4391d1b1edd36d1d1"
F_TILE = "edfa2052d1b3e8045a61eeedfe959c19"
F_TILE_BTN = {(False, 110): "7921a67d25332dc40a06fea8c8bf9a05", (False, 130): "8a217b91a75c6d64eac7e6ca04873688",
              (True, 110): "2e643fdf6168aee48b0f1715819ab908", (True, 130): "d3827fbf19cb5a64fa07723a518da774"}
F_LOCKICON_S = "1dfaf6faf34b6cd41bf3e99feb80629f"
F_MATITEM = "a7b5c46cb63d0e545a7494fc1917452e"
F_VOICEINFO = "b3032bda7f846cf49bed4b2d27de6232"
F_ITEMINFO = "d130e9fe1741fa64ea9a5b674b864092"
F_DCI = "92344a71441552342b4a5cd7bbce1cfa"
F_SHOWBOTTOM = "734dcf75f669b6943a5c53ac7faeac64"
F_SELLNODE = "0eda18395e07a8a4db55f9050e8c68c0"
F_GAINNODE = "1452e8f33d306a548b65b4220e81a39b"
F_SELLCONF = "15472df3e2cf259489d0ec7342462374"
F_BACK = "0bebc1e99efc9db44b44a15f4bb3bdbb"
F_BTN = {"primary": "5ead918d25f514e4895d9f7ad6dfb8fb", "default": "cf5c440b84cf29841af4f85fe767fb6f",
         "disabled": "939376d1a6cfb9d4dbc6468f39f9f000"}
F_SKILLDLG = "9056e752bd4eab447b379e52024b01b0"
TREE_SCENE = "OverlaySceneCardSkillTree_SceneObject/OverlaySceneCardSkillTree/Canvas"
SELL_SCENE = "OverlaySceneCardSell_SceneObject/OverlaySceneCardSell"
SA8 = "sharedassets8.assets"
SA19 = "sharedassets19.assets"
CARD_DATA_BG = ("skilltree_card_data_bg_manaka", "skilltree_card_data_bg_rinko", "skilltree_card_data_bg_nene")
NAME_BAND = ((0x83 / 255.0, 0xDE / 255.0, 1.0, 1.0), (0xBA / 255.0, 0xE6 / 255.0, 0x57 / 255.0, 1.0),
             (1.0, 0xB4 / 255.0, 0xE6 / 255.0, 1.0))
POP_W, POP_HEADER, POP_FOOTER, POP_EXTRA = ep.POP_W, ep.POP_HEADER, ep.POP_FOOTER, ep.POP_EXTRA
POP_MAX_TOTAL = round(1000.0 * 1259.0 / 1334.0)
TREE_SHIFT = 346.0 - 134.0
GRID = dict(cell=140.0, pitch=170.0, top=370.0, cols=5)
RICH = re.compile(r"<color=#([0-9A-Fa-f]{6})>(.*?)</color>", re.S)
_ROT_DIR = os.path.join(os.environ.get("LPDLC_SCRATCH") or OUT, "_rotated_sprites")


def hexcol(h):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) + (1.0,)


def load(fn, path=None):
    """a fresh, localized node tree: prefab file fn's first root, or the node at slash path."""
    roots = gc.L().load(fn)
    if path:
        head, _, rest = path.partition("/")
        r = next(x for x in roots if x.name == head)
        r = r.find(rest) if rest else r
    else:
        r = roots[0]
    ed.DateScreen.localize(r)
    return r


def set_text(n, v):
    """a TMP text as its code sets it."""
    whole = re.match(r"^<color=#([0-9A-Fa-f]{6})>(.*)</color>$", v, re.S)
    if whole and "<color" not in whole.group(2):
        n.tmp["text"], n.tmp["color"] = whole.group(2), hexcol(whole.group(1))
        return
    n.tmp["text"] = v
    if "<color=" in v:
        cols = []
        for part in re.split(r"(<color=#[0-9A-Fa-f]{6}>.*?</color>)", v, flags=re.S):
            m = RICH.match(part)
            body, c = (m.group(2), hexcol(m.group(1))) if m else (part, None)
            cols += [c] * len(ed.tmp_plain(body))
        n.tmp["char_colors"] = cols


def edit(root, texts=None, sprites=None, active=None, colors=None, positions=None, sizes=None):
    """overrides by node path suffix (whole names: 'NeedNumPane' does not match 'MoreNeedNumPane'), as each screen's code sets them."""
    for p, n in root.walk():
        p = "/" + p
        for k, v in (texts or {}).items():
            if p.endswith("/" + k) and n.tmp is not None:
                set_text(n, v)
        for k, v in (sprites or {}).items():
            if p.endswith("/" + k) and n.image is not None:
                n.image["sprite_ref"] = v if isinstance(v, tuple) else ref(v)
                n.image["sprite"] = v[1] if isinstance(v, tuple) else v
        for k, v in (colors or {}).items():
            if p.endswith("/" + k) and n.image is not None:
                n.image["color"] = v
        for k, v in (active or {}).items():
            if p.endswith("/" + k):
                n.active = v
        for k, v in (positions or {}).items():
            if p.endswith("/" + k) and n.rt:
                n.rt = dict(n.rt, pos=v)
        for k, v in (sizes or {}).items():
            if p.endswith("/" + k) and n.rt:
                n.rt = dict(n.rt, size=v)
    return root


def graft(slot, child, pos=(0.0, 0.0), anchor=(0.5, 0.5), stretch=False):
    """Instantiate(prefab, slot): the copy under the slot node, at its own size (or stretched)."""
    if stretch:
        child.rt = dict(child.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(0.0, 0.0), pivot=(0.5, 0.5))
    else:
        child.rt = dict(child.rt, amin=anchor, amax=anchor, pos=pos)
    child.active = True
    slot.children.append(child)
    return child


def ebutton(kind, label):
    """btn_primary_m / btn_default_m / btn_disabled_m with its Label (ButtonBase)."""
    b = load(F_BTN[kind])
    edit(b, texts={"ButtonImagePosition/Label": label})
    return b


PLATE_SCALES_FILE = os.path.join(HERE, "growth_plate_scales.json")
_PLATE_SCALES = {}


def plate_scales():
    """every part's plate scales in one table (PLATE_SCALES_FILE, a part replaced where set_plate_scales gave it)."""
    if not _PLATE_SCALES:
        with open(PLATE_SCALES_FILE, encoding="utf-8") as f:
            for part, table in json.load(f).items():
                _PLATE_SCALES.setdefault(part, dict(table["scales"]))
    out = {}
    for part in sorted(_PLATE_SCALES):
        out.update(_PLATE_SCALES[part])
    return out


def set_plate_scales(part, scales):
    plate_scales()
    _PLATE_SCALES[part] = dict(scales)


def renderer(W, H, scale=S, k=1, min_px=8, plate_fixed=None):
    """every_date_ui's Renderer for a W x H px render at k x supersampling, as the growth screens draw: layout groups, bordered tiling, Unity's mask stencil, texts at min_px."""
    r = ed.Renderer(gc.L(), scale * k, (W * k, H * k), (W * k / 2.0, 0.0), canvas_h=H / (2.0 * scale),
                    min_text_px=min_px * k)
    r.layout_groups = r.tiled_borders = r.mask_stencil = True
    r.plate_fixed = plate_fixed
    return r


def layer_bands(root, W, H, scale=S, min_px=8, plate_fixed=None):
    """render's layers: the 1x renderer that laid `root` out (and fitted its plates; it draws nothing) and {(node index in root.walk(), item kind): layer}, even layers images, odd texts."""
    index = {id(n): i for i, (_p, n) in enumerate(root.walk())}
    before = {}
    if min_px:
        t0 = copy.deepcopy(root)
        r0 = renderer(W, H, scale, 1, 0)
        r0.keep = lambda node, anc, kind: False
        r0.render(t0)
        ix0 = {id(n): i for i, (_p, n) in enumerate(t0.walk())}
        before = {(ix0[id(it[3])], it[2]): r0.to_px_rect(it[4], it[5])[:4] for it in r0.last_items}
    r = renderer(W, H, scale, 1, min_px, plate_fixed)
    r.keep = lambda node, anc, kind: False
    r.render(root)

    def pre(node, kind, box):
        """the rect EVERY lays out and whether fit_plates changed it."""
        b0 = before.get((index[id(node)], kind), box)
        return b0, max(abs(u - v) for u, v in zip(b0, box)) > 1e-6

    def ink(node, it):
        g = r.plan_ink(r.text_plan(node.tmp, it[4], it[5], min_px))
        return (g[0] - 1, g[1] - 1, g[2] + 1, g[3] + 1) if g is not None else None

    def meets(a, b):
        return b is not None and min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])
    band, layer, texts = {}, 0, []
    for it in sorted(r.last_items, key=lambda it: (it[0], it[1])):
        kind, node = it[2], it[3]
        box = r.to_px_rect(it[4], it[5])[:4]
        if kind == "text":
            band[(index[id(node)], kind)] = layer + 1
            (x0, y0, x1, y1), ch = pre(node, kind, box)
            texts.append(((x0 - 1, y0 - 1, x1 + 1, y1 + 1), ch, node, it))
            continue
        b0, moved = pre(node, kind, box)
        if any(meets(b0, b) or ((moved or ch) and meets(box, ink(t, ti))) for b, ch, t, ti in texts):
            layer, texts = layer + 2, []
        band[(index[id(node)], kind)] = layer
    return r, band


IMAGE_LAYERS = collections.OrderedDict()
IMAGE_LAYERS_MAX = 96 << 20


def reduced(r, big, ss):
    """the render `big` of the Renderer r (ss x) area-averaged to 1 x: (its drawn part, x, y), or None when nothing is drawn."""
    if r.extent is None:
        return None
    y0, y1, x0, x1 = r.extent
    H, W = big.shape[0] // ss, big.shape[1] // ss
    y0, y1 = max(0, y0 // ss), min(H, -(-y1 // ss))
    x0, x1 = max(0, x0 // ss // 32 * 32), min(W, -(-x1 // (32 * ss)) * 32)
    if x0 >= x1 or y0 >= y1:
        return None
    part = big[y0 * ss:y1 * ss, x0 * ss:x1 * ss].astype(np.float32)
    return cv2.resize(part, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA).astype(np.float64), x0, y0


def drawn(r, img):
    """the drawn part of r's render at 1 x: (part, x, y), or None."""
    if r.extent is None:
        return None
    y0, y1, x0, x1 = r.extent
    y0, x0 = max(0, y0), max(0, x0)
    return img[y0:y1, x0:x1], x0, y0


def render(root, units, scale=S, pad=0, ss=SS, min_px=8, rects=None, plate_fixed=None):
    """the tree drawn by every_date_ui's Renderer, root `units` wide and high, centred: images at ss x (area-averaged), texts native."""
    root.rt = dict(root.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0.0, 0.0), pivot=(0.5, 0.5), size=units, scale=(1.0, 1.0))
    for _p, n in root.walk():
        if n.tmp is not None and n.tmp.get("autosize"):
            n.tmp["fit_x"] = True
    W, H = int(round(units[0] * scale)) + 2 * pad, int(round(units[1] * scale)) + 2 * pad

    def run(tree, k, keep, known=None):
        r = renderer(W, H, scale, k, min_px, plate_fixed)
        if keep is not None:
            r.keep = keep
        r.known = known
        return r, r.render(tree)

    if ss == 1:
        r, img = run(root, 1, None)
    else:
        r, band = layer_bands(root, W, H, scale, min_px, plate_fixed)
        img = np.zeros((H, W, 4))
        for L in range(0, max(band.values()) + 1):
            if L not in band.values():
                continue
            tree = copy.deepcopy(root)
            ix = {id(n): i for i, (_p, n) in enumerate(tree.walk())}
            keep = (lambda L, ix: lambda node, anc, kind: band.get((ix[id(node)], kind)) == L)(L, ix)
            if L % 2:
                _r, txt = run(tree, 1, keep)
                small = drawn(_r, txt)
            else:
                _r, big = run(tree, ss, keep, IMAGE_LAYERS)
                if big is None:
                    small = IMAGE_LAYERS[_r.pixels_key]
                    IMAGE_LAYERS.move_to_end(_r.pixels_key)
                else:
                    small = reduced(_r, big, ss)
                    if _r.pixels_key is not None:
                        IMAGE_LAYERS[_r.pixels_key] = small
                        while sum(a[0].nbytes for a in IMAGE_LAYERS.values() if a) > IMAGE_LAYERS_MAX:
                            IMAGE_LAYERS.popitem(last=False)
            if small is not None:
                gc.over(img, *small)
    if rects is None:
        return img
    found = {}
    for p, n in root.walk():
        for k in rects:
            if p.endswith(k) and id(n) in r.node_px:
                x0, y0, x1, y1 = r.node_px[id(n)]
                found[k] = lay.Rect(x0, y0, x1 - x0, y1 - y0)
    return img, found


def rotated(name, quarter_turns):
    """sprite `name` turned by its node's z rotation (multiples of 90 degrees, Unity's counter-clockwise), as a png sprite ref: the renderer has no rotation."""
    os.makedirs(_ROT_DIR, exist_ok=True)
    path = os.path.join(_ROT_DIR, "%s_r%d.png" % (name, quarter_turns % 4))
    if not os.path.exists(path):
        im, _ = _sprite(name)
        im.rotate(90 * quarter_turns, expand=True).save(path)
    return ("png", path)


WEEKS = 4
KAKERA = {2: 4, 3: 1, 4: 0}
CARD = 21
COMBINE = 1


EARNED = {2111: 48, 2121: 8, 2131: 0, 2141: 0, 2112: 120, 2122: 27, 2132: 4, 2142: 1, 2113: 42, 2123: 7, 2133: 0,
          2143: 0, 2114: 114, 2124: 26, 2134: 1, 2144: 0, 2115: 112, 2125: 0, 2135: 0, 2145: 0, 2191: 0, 3121: 0,
          3131: 0, 3141: 0, 4102: 0, 4103: 0, 4104: 0}


KEY_TAB_MOCK = {3121: 3, 3131: 1}


def affordable(cell, items):
    return all(items.get(i, 0) >= n for i, n in cell["cost"])


def state():
    m = eg.cards()
    cards = gc.load_cards()
    card = m[CARD]
    cells = eg.tree(card)
    earned = dict(EARNED)
    for r, n in KAKERA.items():
        earned[eg.ITEM_KAKERA[r]] += n
    items = dict(earned)
    opened = 1
    for c in cells[1:]:
        if c["lock"] > COMBINE or not affordable(c, items):
            break
        for i, n in c["cost"]:
            items[i] -= n
        opened += 1
    is_open = {c["box"] for c in cells[:opened]}
    reach = [c for c in cells[opened:] if c["parent"] in is_open and c["lock"] <= COMBINE]
    return dict(m=m, cards=cards, idx=CARD, card=card, cells=cells, earned=earned, items=items,
                opened=opened, is_open=is_open, reach=reach, combine=COMBINE)


def level_values(card, cells, opened):
    """CardInformation's values at `opened` cells: school main / sub (CardMaster value + the opened school cells, every_school.card_bonus_pct's split) and the date power (card_power)."""
    op = cells[:opened]
    main = sum(x["value"] for x in op if x["effect"] == eg.E_SCHOOL_POWER and x["target"] == 6)
    sub = sum(x["value"] for x in op if x["effect"] == eg.E_SCHOOL_POWER and x["target"] == 7)
    if not card["mc_school_sub_kind"]:
        main, sub = main + sub, 0
    lp = sum(x["value"] for x in op if x["effect"] == eg.E_DATE_LP)
    return (card["mc_school_main_val"] // 100 + main, card["mc_school_sub_val"] // 100 + sub if card["mc_school_sub_kind"] else None,
            eg.card_power(card, opened, lp))


def card_information(st, opened, combine, scale=S, thumb=True):
    """CardInformation (756 x 220) as CardInformation.SetValue fills it."""
    card, cells, idx = st["card"], st["cells"], st["idx"]
    girl = eg.girl_of(card)
    main, sub, power = level_values(card, cells, opened)
    lv = ed.loc("LABEL_CardSkillTreeDialog_CardLevel", "{0} / {1}")
    bonus = ed.loc("LABEL_CardSkillTreeDialog_SchoolCommand_Bonus", "＋{0}%")
    root = load(F_CARDINFO)
    sub_kind = card["mc_school_sub_kind"] or card["mc_school_main_kind"]
    edit(root, texts={"NamePane/CardName": st["cards"][idx]["name"],
                      "LevelPane/CardLevel": lv.replace("{0}", str(opened)).replace("{1}", str(eg.max_level(card))),
                      "SchoolMain/SchoolParam/CommandValue": bonus.replace("{0}", str(main)),
                      "SchoolSub/SchoolParam/CommandValue": bonus.replace("{0}", str(sub)) if sub is not None else "-",
                      "DatePane/DateParam/CommandValue": str(power)},
         sprites={"GradationBg": CARD_DATA_BG[girl],
                  "SchoolMain/SchoolParam/CommandIcon": "icon_skilltree_school_" + SCHOOL_ICON.get(card["mc_school_main_kind"], "undou"),
                  "SchoolSub/SchoolParam/CommandIcon": "icon_skilltree_school_" + SCHOOL_ICON.get(sub_kind, "undou"),
                  "DatePane/DateParam/CommandIcon": "icon_skilltree_date_" + DATE_ICON[card["mc_attr_date"] - 1]},
         colors={"NamePane/NameBg": NAME_BAND[girl]},
         active={"SchoolSub": card["mc_school_sub_kind"] != 0})
    cc = root.find("InformationRoot/LevelPane/CompositionCount")
    for k in range(4):
        ic = load(F_LOCKICON_S)
        edit(ic, active={"UnlockedImage": k < combine, "LockedImage": k >= combine})
        graft(cc, ic)
    img, rc = render(root, (756.0, 220.0), scale=scale, rects=["InformationRoot/CardThumbnail"])
    if not thumb:
        return img, rc["InformationRoot/CardThumbnail"]
    r = rc["InformationRoot/CardThumbnail"]
    th = card_thumb(idx)
    over(img, th, r.x + (r.w - th.shape[1]) / 2.0, r.y + (r.h - th.shape[0]) / 2.0)
    return img


def material_pane(items, attr_order=(1, 2, 3, 4)):
    """CardSkillTreeDialog's MaterialPane (724 x 55): the four candies' counts (OURS placement under CardInformation)."""
    root = load(F_SKILLDLG, "CardSkillTreeDialog/MaterialPane")
    names = ("Physical", "Knowledge", "Sensibility", "Appeal")
    texts, sprites = {}, {}
    for a, nm in zip(attr_order, names):
        texts[nm + "/OwnNum"] = str(items.get(eg.item_id(1, a), 0))
        sprites[nm + "/IconImage"] = "icon_skilltree_sozai_zokusei_%02d" % a
    edit(root, texts=texts, sprites=sprites)
    return render(root, (724.0, 55.0))


def top_screen(st, opened, combine, items, idx=None):
    idx = st["idx"] if idx is None else idx
    cv = background(TW, TH)
    over(cv, card_face(idx), 0, 0)
    info = card_information(st, opened, combine)
    over(cv, info, (TW - info.shape[1]) / 2.0, 300)
    mp = material_pane(items)
    over(cv, mp, (TW - mp.shape[1]) / 2.0, 300 + info.shape[0] + 2)
    return cv


def on_icon_text(cell):
    """OnIconText as SkillTile sets it: NarrowTextBg (＋n％, ♥＋n) or WideTextBg (ボイス２解放, 選択肢追加, アイテム獲得)."""
    e, v = cell["effect"], cell["value"]
    t = load(F_ONICONTEXT)
    if e == eg.E_DATE_LP:
        edit(t, texts={"LovePointText": "＋%d" % v}, active={"SchoolText": False, "LovePointRoot": True})
    elif e == eg.E_SCHOOL_POWER:
        edit(t, texts={"SchoolText": ed.loc("LABEL_CardSkillTree_OnIcon_School", "＋{0}％").replace("{0}", str(v))})
    else:
        key = {eg.E_VOICE: "LABEL_CardSkillTree_OnIcon_Voice%s" % (v,), eg.E_DATE_CHOICE: "LABEL_CardSkillTree_OnIcon_AddChoice",
               eg.E_REWARD: "LABEL_CardSkillTree_OnIcon_Item"}.get(e)
        if key is None:
            return None
        label = ed.loc(key, "")
        edit(t, texts={"WideText": label}, active={"NarrowTextBg": False, "WideTextBg": True})
        w = max(130.0, wide_label_units(label))
        for p, n in t.walk():
            if n.rt and n.name in ("OnIconText", "WideTextBg", "WideText"):
                n.rt = dict(n.rt, size=(w, n.rt["size"][1]))
    for p, n in t.walk():
        if n.rt and n.name in ("OnIconText", "NarrowTextBg", "WideTextBg"):
            n.rt = dict(n.rt, size=(n.rt["size"][0], TAG_H))
        elif n.rt and n.name in ("SchoolText", "LovePointText", "WideText"):
            n.rt = dict(n.rt, size=(n.rt["size"][0], TAG_H * 20.0 / 26.0))
    return t


def wide_label_units(label):
    """a wide label's pill width at the 3DS minimum: its characters at 8 px (full width 25 units, half width 12.5) plus EVERY's 5-unit caps on both sides."""
    em = 8.0 / S
    return sum(em if ord(ch) > 0xFF else em / 2.0 for ch in ed.tmp_plain(label)) + 10.0


def cell_sprites(card, cell):
    """(large, icon sprite, item sprite) of a cell (SkillTile.GetButtonType / Set*ButtonImages)."""
    e = cell["effect"]
    large = e in eg.LARGE_EFFECTS
    if e == eg.E_VOICE:
        return large, "icon_skilltree_voice", None
    if e == eg.E_DATE_CHOICE:
        return large, "icon_skilltree_sentakushi", None
    if e == eg.E_REWARD:
        v = cell["value"]
        if v[0] == "tickets":
            return large, None, TICKET_ICON
        item = eg.ITEM_KEY[v[1]] if v[0] == "key" else eg.item_id(v[1], 5)
        return large, None, "icon_shojisozai_%d" % (200000000 + item)
    if e == eg.E_DATE_LP:
        return large, "icon_skilltree_date_" + DATE_ICON[card.get("mc_attr_date", 1) - 1], None
    kind = card["mc_school_main_kind"] if cell["target"] == 6 else (card["mc_school_sub_kind"] or card["mc_school_main_kind"])
    return large, "icon_skilltree_school_" + SCHOOL_ICON.get(kind, "undou"), None


def tile_button(card, cell, released):
    """the ButtonBase SkillTile.InstantiateButton puts in (Not)ReleasedButton110 / 130Position."""
    large, icon, item = cell_sprites(card, cell)
    b = load(F_TILE_BTN[(released, 130 if large else 110)])
    sp, act = {}, {"roll_effects_SRT_01": False, "roll_effects_SRT_02": False}
    if icon:
        sp["ButtonImage/IconImage"] = icon
    if item:
        sp["ButtonImage/ItemImage"] = item
    b = edit(b, sprites=sp, active=act)
    if item == TICKET_ICON:
        keep_aspect(b, "ButtonImage/ItemImage")
    return b, large


TICKET_ICON = "icon_ticket_costume"


def keep_aspect(root, suffix):
    """the image at the path suffix drawn with its sprite's aspect (Image.preserveAspect): the ticket in EVERY's square item rects."""
    for p, n in root.walk():
        if p.endswith(suffix) and n.image:
            n.image = dict(n.image, preserve=True)


def clip(name):
    for fn, pid, _nm in gc.L().env.find_named("AnimationClip", "^%s$" % name):
        return ed.eu.UIClip(gc.L().env, fn, pid)
    raise KeyError(name)


def padlock_node(num):
    """OnIconLock at rest: CardIntensify_IconEffect01 posed by its idle clip locked_padlock (t 0), which hides the effect layers the prefab stores visible."""
    lk = load(F_LOCK)
    ed.apply_clip(lk.find("CardIntensify_IconEffect01"), clip("locked_padlock"), 0.0)
    edit(lk, texts={"Number_text": str(num)})
    return lk


def lock_badge(cells, cell, combine):
    """the padlock shows on a locked cell whose parent is not locked: the first cell of a locked arm (EVERY's tree screenshots: the badge on an arm's first cell only)."""
    if cell["lock"] <= combine:
        return False
    parent = next((c for c in cells if c["box"] == cell["parent"]), None)
    return parent is None or parent["lock"] <= combine


def tile(card, cell, is_open, combine, links, girl, badge=None):
    t = load(F_TILE)
    opened = cell["box"] in is_open
    btn_root = t.find("Button")
    imgs = btn_root.find("ButtonImages")
    for k in imgs.children:
        k.active = k.name in ("StartFocusArea", "SchoolCommandFocusArea")
    if cell["effect"] == eg.E_START:
        st = imgs.find("start")
        st.active = True
        edit(st, sprites={"start": "btn_skilltree_scholl_start_" + ("manaka", "rinko", "nene")[girl]})
    else:
        b, large = tile_button(card, cell, opened)
        slot = "%sButton%dPosition" % ("Released" if opened else "NotReleased", 130 if large else 110)
        graft(btn_root.find(slot), b)
        oit = on_icon_text(cell)
        if oit is not None:
            graft(btn_root.find("OnIconTextPosition"), oit)
        if not opened and cell["lock"] > combine and badge is not False:
            graft(btn_root.find("OnIconLockPosition"), padlock_node(cell["lock"]))
    right, down, rtl = links
    rpos = t.find("ConnectorRightPosition")
    for k in rpos.children:
        k.active = False
    for name, on, turn in (("ConnectorRight", right is not None and not rtl, 1), ("ConnectFromRightToLeft", right is not None and rtl, -1)):
        n = rpos.find(name)
        n.active = on
        if on:
            spr_name = "skilltree_road_kaihouzumi" if right else "skilltree_road_mikaihou"
            n.image["sprite_ref"] = rotated(spr_name, turn)
            n.image["sprite"] = spr_name
            n.rt = dict(n.rt, size=(n.rt["size"][1], n.rt["size"][0]))
    dn = t.find("ConnectorDown")
    dn.active = down is not None
    dn.find("ConnectorOff").active = False
    if down is not None:
        edit(dn, sprites={"ConnectorDown": "skilltree_road_kaihouzumi" if down else "skilltree_road_mikaihou"})
    return t


def tree_links(cells, is_open):
    """per cell: (right road state, down road state, right road runs right-to-left)."""
    by_box = {c["box"]: c for c in cells}
    out = {}
    for c in cells:
        out[c["box"]] = [None, None, False]
    for c in cells:
        if not c["parent"]:
            continue
        p = by_box[c["parent"]]
        both = c["box"] in is_open and p["box"] in is_open
        if p["y"] == c["y"]:
            left = p if p["x"] < c["x"] else c
            out[left["box"]][0] = both
            out[left["box"]][2] = p["x"] > c["x"]
        else:
            upper = p if p["y"] < c["y"] else c
            out[upper["box"]][1] = both
    return out


def small_back(cv):
    gc.over(cv, gc.scaled("btn_back", gc.BTN, int(round(65 * gc.BTN / 60.0))), 6, gc.FOOT_Y + 1)
    return cv


TREE_ARROW_W, TREE_ARROW_H, TREE_ARROW_CY = 13, 22, 19
TREE_ARROWS = (("prev", "btn_left_noshadow", 14), ("next", "btn_right_noshadow", BW - 14))


def tree_arrow_parts():
    """[(hit name, image, x, y)] of the tree's previous / next buttons."""
    out = []
    for name, spr_name, cx in TREE_ARROWS:
        img = gc.scaled(spr_name, TREE_ARROW_W, TREE_ARROW_H)
        out.append((name, img, int(round(cx - TREE_ARROW_W / 2.0)), int(round(TREE_ARROW_CY - TREE_ARROW_H / 2.0))))
    return out


def tree_arrows(cv):
    for _n, img, x, y in tree_arrow_parts():
        gc.over(cv, img, x, y)
    return cv


SELL_PAGER_CX, SELL_PAGER_CY, SELL_PAGER_GAP = 112, 103, 20


def sell_pager_parts(page, pages):
    """[(name, image, x, y)]: the previous / next buttons and the page text 'page/pages' (1-based)."""
    out = []
    for name, spr_name, cx in (("prev", "btn_left", SELL_PAGER_CX - SELL_PAGER_GAP),
                               ("next", "btn_right", SELL_PAGER_CX + SELL_PAGER_GAP)):
        img = gc.scaled(spr_name, gc.ARROW_W, gc.ARROW_H)
        out.append((name, img, int(round(cx - gc.ARROW_W / 2.0)), int(round(SELL_PAGER_CY - gc.ARROW_H / 2.0))))
    t = text("%d/%d" % (page, pages), 8, INK)
    out.append(("page", t, int(round(SELL_PAGER_CX - t.shape[1] / 2.0)), int(round(SELL_PAGER_CY - t.shape[0] / 2.0))))
    return out


def sell_pager(cv, page, pages):
    for _n, img, x, y in sell_pager_parts(page, pages):
        gc.over(cv, img, x, y)
    return cv


FOCUS_PAD_PX = 3
FOCUS_SCALE = 0.25


def focus_into(card):
    pad = FOCUS_PAD_PX / S
    n = copy.deepcopy(card)
    n.name, n.children, n.tmp, n.active = "FocusFrame", [], None, True
    n.rt = dict(amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(2 * pad, 2 * pad), pivot=(0.5, 0.5),
                scale=(1.0, 1.0))
    n.image = dict(card.image, sprite_ref=ref("datecommand_select_frame"), sprite="datecommand_select_frame", type=1,
                   fill_center=False, preserve=False, color=(1, 1, 1, 1), ppu_mult=S / FOCUS_SCALE)
    card.children.insert(0, n)
    return n


def tree_screen(st, is_open, combine, scroll_rows, pill=False):
    card, cells = st["card"], st["cells"]
    girl = eg.girl_of(card)
    root = load("level52", TREE_SCENE)
    dlg = "CardSkillTreeDialogForScene/"
    hdr = root.find("SafeAreaPanel/CommonHeader")
    for k in hdr.children:
        k.active = k.name in ("Background", "DummyParent")
    edit(root, texts={"SceneTitle": ed.loc("LABEL_CardSkillTreeDialog_Title", "カード成長")},
         positions={dlg + "ButtonsPane": (0.0, -346.0 + TREE_SHIFT)})
    sa = root.find("SafeAreaPanel/Content/MoveObjects/CardSkillTreeDialogForScene")
    bp = sa.find("ButtonsPane")
    graft(bp.find("MaterialButtonPosition"), ebutton("default", ed.loc("LABEL_CardSkillTreeDialog_MaterialNumButton", "所持アイテム")))
    graft(bp.find("UnlockButtonPosition"), ebutton("primary", ed.loc("LABEL_CardPowerupUnlockDialog_Combine", "ロック解除")))
    graft(sa.find("ScrollButtons/ShowBottomButtonPosition"), load(F_SHOWBOTTOM))
    if pill:
        graft(root.find("SafeAreaPanel/CommonFooter/BackOrHomePosition"), load(F_BACK))
    vp = sa.find("Scroll View/Viewport")
    links = tree_links(cells, is_open)
    top = GRID["top"] - TREE_SHIFT - scroll_rows * GRID["pitch"]
    for c in sorted(cells, key=lambda c: (c["y"], c["x"])):
        cy = top + (c["y"] - 1) * GRID["pitch"] + GRID["cell"] / 2.0
        if cy < -GRID["pitch"] or cy > CANVAS[1] + GRID["pitch"]:
            continue
        t = tile(card, c, is_open, combine, links[c["box"]], girl, lock_badge(cells, c, combine))
        graft(vp, t, pos=((c["x"] - 3) * GRID["cell"], -cy), anchor=(0.5, 1.0))
    img = render(root, CANVAS, plate_fixed=plate_scales())
    return img if pill else tree_arrows(small_back(img))


def isolate(root, targets):
    """only `targets` (with their subtrees as they are) stay drawn: every other node loses its image and text but stays active, so layout groups place the targets where the whole tree has them."""
    tid = {id(t) for t in targets}

    def rec(n):
        if id(n) in tid:
            return
        if getattr(n, "mask", None) is not None and n.image:
            n.mask = dict(n.mask, show=False)
        else:
            n.image = None
        n.tmp = None
        for c in n.children:
            rec(c)
    rec(root)
    return root


def popup_holder(detail, total, no_header_bg=False):
    """ContentSizeSetPopUp with its ContentSizeSetPopUpBg window and the detail grafted (see popup)."""
    holder = load(F_CSPOP)
    area = holder.find("BackgroundArea")
    area.rt = dict(area.rt, size=(POP_W + 22.0, total))
    bg = ep.set_bands(load(F_CSPOP_BG), *ep.band_heights(no_header_bg))
    graft(area.find("background"), bg, stretch=True)
    graft(area.find("DialogDetail"), detail, stretch=True)
    return holder


def popup(base, detail, content_h, no_header_bg=False):
    total = ep.window_height(content_h)
    holder = popup_holder(detail, total, no_header_bg)
    cv = base.copy()
    if total <= POP_MAX_TOTAL:
        over(cv, render(holder, CANVAS), 0, 0)
        return cv, content_h
    tall = (CANVAS[0], total + 2.0 * 40.0)
    full, rc = render(holder, tall, rects=["BackgroundArea"])
    win = rc["BackgroundArea"]
    y0, y1 = int(round(win.y)), int(round(win.y + win.h))
    shown = int(round(POP_MAX_TOTAL * S))
    foot = int(round(POP_FOOTER * S))
    keep_top = shown - foot
    dim = full[2:3, 2:3].copy()
    layer = np.zeros((BH, BW, 4)) + dim
    wy = (BH - shown) // 2
    layer[wy:wy + keep_top] = full[y0:y0 + keep_top]
    layer[wy + keep_top:wy + shown] = full[y1 - foot:y1]
    over(cv, layer, 0, 0)
    return cv, POP_MAX_TOTAL - POP_EXTRA


def cell_info(card, cell):
    """CellInfo (CardPowerupDialog._prefabCellInfo, 140 x 173): the cell's button image and its OnIconText."""
    ci = load(F_CELLINFO)
    large, icon, item = cell_sprites(card, cell)
    imgs = ci.find("CellImages")
    if large:
        edit(imgs, active={"bg110": False, "kaihouzumi130": True},
             sprites=dict({"IconImageKaihouzumi130": icon} if icon else {}, **({"ItemImage80x80": item} if item else {})))
    else:
        edit(imgs, sprites={"IconImage110": icon})
    edit(ci, active={"MultiplierText": False})
    pos = ci.find("OnIconTextPosition")
    pos.rt = dict(pos.rt, size=(pos.rt["size"][0], 2.0 * PILL_ROW), pos=(0.0, 48.0 - 2.0 * PILL_ROW))
    graft(pos, on_icon_text_large(card, cell))
    return ci


def on_icon_text_large(card, cell):
    """OnIconTextLarge (OnIconText with _isDetail): NarrowParam = the command's name (school: the card's school command, MAX_NAME_LENGTH 8; love points: the date command type) over its value (ParameterText ＋n％, or DPParams ♥＋n)."""
    e, v = cell["effect"], cell["value"]
    t = load(F_ONICONTEXT_L)
    if e == eg.E_SCHOOL_POWER:
        name = card["mc_school_main_name"] if cell["target"] == 6 or not card["mc_school_sub_kind"] else card["mc_school_sub_name"]
        edit(t, active={"NarrowParam": True, "WideParam": False},
             texts={"CommandNameText": name[:8], "ParameterText": ed.loc("LABEL_CardSkillTree_OnIcon_School", "＋{0}％").replace("{0}", str(v))})
    elif e == eg.E_DATE_LP:
        typ = card["mc_attr_date"] - 1
        edit(t, active={"NarrowParam": True, "WideParam": False, "ParameterText": False, "DPParams": True},
             texts={"CommandNameText": ed.loc("LABEL_DateCommand_" + ("Hearing", "Talk", "Gazing", "Skinship", "Finish")[typ], ""),
                    "DPParam": "＋%d" % v})
    else:
        key = {eg.E_VOICE: "LABEL_CardSkillTree_OnIcon_Voice%s" % (v,), eg.E_DATE_CHOICE: "LABEL_CardSkillTree_OnIcon_AddChoice",
               eg.E_REWARD: "LABEL_CardSkillTree_OnIcon_Item"}[e]
        edit(t, texts={"AddChoiceText": ed.loc(key, "")}, active={"TargetNameText": False})
        w = max(130.0, wide_label_units(ed.loc(key, "")))
        for p, n in t.walk():
            if n.rt and n.name in ("OnIconTextLarge", "LargeTextBg", "AddChoiceText"):
                n.rt = dict(n.rt, size=(w, n.rt["size"][1]))
    k = PILL_ROW / 24.0
    for p, n in t.walk():
        if n.rt and n.name in ("OnIconTextLarge", "LargeTextBg"):
            n.rt = dict(n.rt, size=(n.rt["size"][0], 2.0 * PILL_ROW))
        elif n.rt and n.name in ("CommandNameText", "ParameterText", "DPParams", "AddChoiceText", "TargetNameText"):
            n.rt = dict(n.rt, size=(n.rt["size"][0], n.rt["size"][1] * k), pos=(n.rt["pos"][0], n.rt["pos"][1] * k))
    return t


def material_info(item, before, need, mode):
    """MaterialInfo (CardPowerupMaterialNum.SetValue): Default = ChangesPane before ＞ after, LackOfMaterials = MoreNeedNumPane (あと n 必要です), NeedNum = NeedNumPane."""
    mi = load(F_MATINFO)
    after = before - need
    edit(mi, texts={"NameText": eg.item_name(item), "BeforeNumText": str(before), "AfterNumText": "<color=#D8606E>%d</color>" % after,
                    "MoreNeedNumText": ed.loc("LABEL_CardPowerupMaterialNum_MoreNeedNum", "あと {0} 必要です").replace("{0}", str(need - before)),
                    "NeedNumText": str(need)},
         sprites={"IconImage": "icon_shojisozai_%d" % (200000000 + item)},
         active={"ChangesPane": mode == 0, "MoreNeedNumPane": mode == 1, "NeedNumPane": mode == 2})
    return mi


def confirm_dialog(card, cell, items, lack=False):
    """CardPowerupDialog, one cell: CellInfo in SingleCellInfoPosition, the message, MaterialInfo rows in the MaterialInfoPane's list (64 each, top padding 30), いいえ / 成長させる."""
    n = len(cell["cost"])
    pane_h = min(n, 7) * 64.0 + 92.0
    d = load(F_POWERUP)
    edit(d, active={"SingleInfoMessagePane": True, "MultiInfoMessagePane": False},
         sizes={"Content/MaterialInfoPane": (0.0, pane_h)})
    graft(d.find("Content/SingleInfoMessagePane/SingleCellInfoPosition"), cell_info(card, cell))
    content = d.find("Content/MaterialInfoPane/Scroll View/Viewport/Content")
    for item, need in cell["cost"]:
        have = items.get(item, 0)
        graft(content, material_info(item, have, need, 1 if have < need else 0), anchor=(0.5, 1.0))
    hide_fitting_scrollbar(d, n)
    ft = d.find("Footer")
    graft(ft.find("LeftButtonPosition"), ebutton("default", ed.loc("BUTTON_Cancel", "キャンセル")))
    graft(ft.find("RightButtonPosition"), ebutton("disabled" if lack else "primary", ed.loc("LABEL_CardPowerupDialog_Powerup", "成長させる")))
    return d, 270.0 + pane_h


def unlock_dialog(card, cell, combine):
    """CardPowerupUnlockDialog (ロック未解除): the cell's CellImage with its OnIconLock, the message (lock_num), 必要ロック解除数 あと n 回, 閉じる / ロック解除."""
    d = load(F_UNLOCK)
    large, icon, item = cell_sprites(card, cell)
    ci = load(F_CELLIMAGE)
    if large:
        edit(ci, active={"Icon110": False, "IconBg130": False},
             sprites=dict({"Icon130/IconImage": icon} if icon else {}, **({"Icon130/ItemImage": item} if item else {})))
    else:
        edit(ci, active={"Icon130": False, "Icon110/IconBg110": False}, sprites={"Icon110/IconImage110": icon})
    graft(ci.find("OnIconLockPosition"), padlock_node(cell["lock"]))
    graft(d.find("Content/CellImagePosition"), ci)
    msg = ed.loc("LABEL_CardPowerupUnlockDialog_MessageFormat", "{0}").replace("{0}", str(cell["lock"]))
    rest = ed.loc("LABEL_CardPowerupUnlockDialog_RestCountFormat", "{0}").replace("{0}", str(cell["lock"] - combine))
    edit(d, texts={"MessageTextPane/Message": msg, "GameObject/ValueText": rest})
    ft = d.find("Footer")
    graft(ft.find("LeftButtonPosition"), ebutton("default", ed.loc("BUTTON_Cancel", "キャンセル")))
    graft(ft.find("RightButtonPosition"), ebutton("primary", ed.loc("LABEL_CardPowerupUnlockDialog_Combine", "ロック解除")))
    return d, 382.0


VOICE_TEXT_NODE = "VoiceInfoPosition/VoiceInfo/VoiceText"
LINE_UNITS = 4000.0


def voice_text(line):
    """a voice line as VoiceText draws it at its own font size (28 units) on one line: its auto-size is off, so the glyphs are never narrowed (the plugin scrolls a line wider than the box, ui/marquee.hpp)."""
    t = load(SA8, "VoiceInfo").find("VoiceText")
    set_text(t, line)
    t.tmp["autosize"] = False
    t.tmp["size"] = t.tmp["size_max"]
    img = render(t, (LINE_UNITS, t.rt["size"][1]))
    ys, xs = np.nonzero(img[..., 3] > 1.0 / 512)
    if not len(xs):
        return np.zeros((1, 1, 4)), 0, 0
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    return img[y0:y1, x0:x1], int(x0), int(y0)


def voice_box(st, cell):
    """ボイス追加！'s VoiceText: its rect on the bottom screen as the plugin's whole-px box (x, y, w, h), its colour."""
    d, h = result_dialog(st, cell)
    holder = popup_holder(d, ep.window_height(h), True)
    r = render(holder, CANVAS, rects=[VOICE_TEXT_NODE])[1][VOICE_TEXT_NODE]
    node = next(n for p, n in holder.walk() if p.endswith(VOICE_TEXT_NODE))
    return (int(round(r.x)), int(round(r.y)), int(round(r.w)), int(round(r.h))), node.tmp["color"]


def draw_voice(cv, line, box, colour):
    """ボイス追加！'s words over the window: voice_text's glyphs in the text's colour at the box, cut to it (2 px more above and below, as ui/marquee.hpp), as they stand when the window opens."""
    img, x, y = voice_text(line)
    layer = np.zeros_like(cv)
    ink = np.zeros_like(img)
    ink[..., 3] = img[..., 3]
    ink[..., :3] = np.array(colour[:3]) * img[..., 3:4]
    wide = np.zeros((cv.shape[0], cv.shape[1] + img.shape[1], 4))
    over(wide, ink, box[0] + x, box[1] + y)
    layer[max(0, box[1] - 2):box[1] + box[3] + 2, box[0]:box[0] + box[2]] = \
        wide[max(0, box[1] - 2):box[1] + box[3] + 2, box[0]:box[0] + box[2]]
    over(cv, layer, 0, 0)


def result_dialog(st, cell):
    """CardPowerupResultDialog after a large cell: VoicePane (VoiceInfo: header, the line), ChoicePane (DateCommandInfo), ItemPane (ItemInfo)."""
    card, idx = st["card"], st["idx"]
    d = load(F_RESULT)
    e = cell["effect"]
    pane = {eg.E_VOICE: "VoicePane", eg.E_DATE_CHOICE: "ChoicePane", eg.E_REWARD: "ItemPane"}[e]
    act = {p: p == pane for p in ("VoicePane", "CostumePane", "ItemPane", "ChoicePane")}
    title = {eg.E_VOICE: "LABEL_CardPowerupResultDialog_GetVoice_Title", eg.E_DATE_CHOICE: "LABEL_CardPowerupResultDialog_AddChoice_Title",
             eg.E_REWARD: "LABEL_CardPowerupResultDialog_GetItem_Title"}[e]
    edit(d, active=act, texts={"OverlayHeader/TextClearTitle/TitleText": ed.loc(title, "")})
    if e == eg.E_VOICE:
        vi = load(F_VOICEINFO)
        k = cell["value"]
        hdr = ed.loc("LABEL_CardPowerup_VoiceInfo_HeaderFormat%d" % k, "{0}").replace("{0}", "[ %s ] " % st["cards"][idx]["title"])
        edit(vi, texts={"HeaderText": hdr, "VoiceText": ""})
        graft(d.find("Content/VoicePane/VoiceInfoPosition"), vi)
    elif e == eg.E_REWARD:
        v = cell["value"]
        fmt = ed.loc("LABEL_CardPowerupResultDialog_GetItem_MessageFormat", "<color=#32c1db>{0}</color>を獲得しました。")
        if v[0] == "tickets":
            name, icon, num = ed.loc("LABEL_ItemName_CostumeTicket", "ファッションチケット"), TICKET_ICON, v[1]
        else:
            item = eg.ITEM_KEY[v[1]] if v[0] == "key" else eg.item_id(v[1], 5)
            name, icon, num = eg.item_name(item), "icon_shojisozai_%d" % (200000000 + item), 1
        edit(d, texts={"ItemPane/MessageText": fmt.replace("{0}", name)}, sprites={"ItemPane/ItemImage": icon})
        if icon == TICKET_ICON:
            keep_aspect(d, "ItemPane/ItemImage")
        ii = load(F_ITEMINFO)
        edit(ii, texts={"ItemNameText": name, "NumText": str(num)})
        graft(d.find("Content/ItemPane/ItemInfoPosition"), ii)
    else:
        dci = load(F_DCI)
        typ = card["mc_attr_date"] - 1
        k = st["cells"].index(cell) + 1
        lp = sum(x["value"] for x in st["cells"][:k] if x["effect"] == eg.E_DATE_LP)
        edit(dci, texts={"CommandNameText": ed.loc("LABEL_DateCommand_" + ("Hearing", "Talk", "Gazing", "Skinship", "Finish")[typ], ""),
                         "SubCommandText": st["cards"][idx]["cmd"],
                         "LovepointText": "＋%d" % eg.card_power(card, k, lp)},
             sprites={"CommandIcon": "icon_syousai_date_" + DATE_ICON[typ]})
        graft(d.find("Content/ChoicePane/DateCommandInfoPosition"), dci)
    graft(d.find("Footer/CenterButtonPosition"), ebutton("primary", "OK"))
    return d, 320.0 if e == eg.E_DATE_CHOICE else 354.0


def materials_dialog(items):
    """CardPowerupMaterialNumDialog: EVERY's seven MaterialListNode groups (青 / 緑 / 赤 / 紫 / ピンク, 百科事典, 才能のカケラ; LayoutGroup 550 x 970 = 7 x 130 + 6 x 10) of MaterialItemNode (icon, ×n), 閉じる."""
    d = load(F_MATNUM)
    groups = [("LABEL_CardPowerupMaterialNumDialog_GroupBlue", [eg.item_id(t, 1) for t in range(1, 5)]),
              ("LABEL_CardPowerupMaterialNumDialog_GroupGreen", [eg.item_id(t, 2) for t in range(1, 5)]),
              ("LABEL_CardPowerupMaterialNumDialog_GroupRed", [eg.item_id(t, 3) for t in range(1, 5)]),
              ("LABEL_CardPowerupMaterialNumDialog_GroupPurple", [eg.item_id(t, 4) for t in range(1, 5)]),
              ("LABEL_CardPowerupMaterialNumDialog_GroupPink", [eg.item_id(t, 5) for t in range(1, 5)]),
              ("LABEL_CardPowerupMaterialNumDialog_GroupEncyclopedia", [eg.ITEM_ENCYCLOPEDIA]),
              ("LABEL_CardPowerupMaterialNumDialog_GroupFragment", sorted(eg.ITEM_KAKERA.values()))]
    lg = d.find("Content/LayoutGroup")
    for key, its in groups:
        node = load(F_MATLIST)
        edit(node, texts={"Header/HeaderText": ed.loc(key, "")})
        grp = node.find("Content/MaterialGroup")
        for it in its:
            mi = load(F_MATITEM)
            edit(mi, texts={"NumberText": ed.loc("LABEL_CardPowerupMaterialNumDialog_Num", "×{0}").replace("{0}", str(items.get(it, 0)))},
                 sprites={"IconImage": "icon_shojisozai_%d" % (200000000 + it)})
            graft(grp, mi)
        for k, sep in enumerate(node.find("Content/Separators").children):
            if sep.name.startswith("Separator"):
                sep.active = k < len(its) - 1
        graft(lg, node, anchor=(0.5, 1.0))
    graft(d.find("Footer/CenterButtonPosition"), ebutton("default", ed.loc("BUTTON_Close", "閉じる")))
    d.rt = dict(d.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), size=(0.0, 0.0))
    return d, 1075.0


def sell_screen(st, owned, counts, sel, gains):
    canvas = load("level21", SELL_SCENE + "/Canvas")
    hdr = canvas.find("SafeAreaPanel/CommonHeader")
    for k in hdr.children:
        k.active = k.name in ("Background", "DummyParent")
    texts = {"SceneTitle": ed.loc("LABEL_SELL_TITLE", "才能のカケラ変換"),
             "SelectCardNumText": str(sum(counts[i] - 1 for i in sel)),
             "SorterButtonPos/btn_sorter/ButtonSize/ButtonImagePosition/Label":
                 ed.loc("LABEL_SortOption_CompositionCount", "合成回数順") + "（降順）"}
    sprites = {}
    for k, r in enumerate((2, 3, 4)):
        it = eg.ITEM_KAKERA[r]
        p = "AcquisitionPanel_%d/" % k
        texts[p + "Name"] = eg.item_name(it)
        texts[p + "PossessionsValue"] = str(st["items"].get(it, 0))
        texts[p + "GainsValue"] = "+%d" % gains.get(r, 0)
        sprites[p + "Icon"] = "icon_shojisozai_%d" % (200000000 + it)
    edit(canvas, texts=texts, sprites=sprites)
    mo = canvas.find("SafeAreaPanel/CardSellObjects/MoveObjects")
    graft(canvas.find("SafeAreaPanel/CardSellObjects/FadeInObjects/DecideButtonPos"), ebutton("primary", ed.loc("LABEL_CardSellConfirmDialog_Convert", "変換")))
    content = mo.find("ScrollViewArea/Scroll View/Viewport")
    pitch = 706.0 / 5
    for k, i in enumerate(owned[:10]):
        node = sell_node(i, counts[i] - 1, i in sel)
        graft(content, node, pos=(-353.0 + pitch * (k % 5 + 0.5), -(10.0 + 65.0 + (k // 5) * 140.0)), anchor=(0.5, 1.0))
    return sell_pager(small_back(render(canvas, CANVAS)), 1, max(1, (len(owned) + 9) // 10))


def thumb_ref(i):
    """card i's album thumbnail as a png sprite ref (OURS: EVERY's CardPowerupNode / CardSellNode image is the server's card icon)."""
    th = os.path.join(_ROT_DIR, "thumb_%03d.png" % i)
    os.makedirs(_ROT_DIR, exist_ok=True)
    a = np.clip(card_thumb(i), 0, 1)
    rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
    Image.fromarray(np.round(np.concatenate([rgb, a[..., 3:4]], -1) * 255).astype(np.uint8), "RGBA").save(th)
    return ("png", th)


def sell_node(i, stock, chosen):
    """CardSellNode's Node0 as CardSellNode.SetValue / SetAppealStock / SetSelectable set it: the card, ×stock, the SelectedFrame and CheckMark when chosen, the mask when it has no stock."""
    node = load(F_SELLNODE).find("Node0")
    edit(node, texts={"StockText": ed.loc("LABEL_CardSell_Stock", "×{0}").replace("{0}", str(stock))},
         sprites={"Image0": thumb_ref(i)},
         active={"NotSelectableMask": stock <= 0, "StockRoot": stock > 0, "SelectedFrame": chosen, "CheckMark": chosen})
    return node


def sell_background():
    """level21's BackgroundCanvas (common_bg 1000 x 1334) on the bottom screen."""
    root = load("level21", SELL_SCENE + "/BackgroundCanvas")
    return render(root, CANVAS)


def sell_dialog(sel, counts, owned, gains):
    """CardSellDialog: TitleText, the chosen cards (CardSellConfirmNode: thumbnail, ×stock used), the gains (ConvertGainNode2 per カケラ kind: icon, name, before ＞ after), the ★4 toggle, InfoText, Caution, いいえ / 変換."""
    d = load(F_SELLDLG)
    edit(d, texts={"TitlePosition/TitleText": ed.loc("LABEL_CardSellConfirmDialog_Title", "才能のカケラ変換確認"),
                   "btn_primary_m/ButtonSize/ButtonImagePosition/Label": ed.loc("LABEL_CardSellConfirmDialog_Convert", "変換"),
                   "btn_default_m/ButtonSize/ButtonImagePosition/Label": ed.loc("BUTTON_No", "いいえ")},
         active={"Checkmark": False})
    root = d.find("ContentArea/CardGroup/ScrollView/Mask/CardRoot")
    for k, i in enumerate(sel):
        node = load(F_SELLCONF)
        edit(node, sprites={"Image0": thumb_ref(i)},
             texts={"StockText": ed.loc("LABEL_CardSell_Stock", "×{0}").replace("{0}", str(counts[i] - 1))})
        graft(root, node, pos=(15.0 + 30.0 + 75.0 * k, -(15.0 + 30.0)), anchor=(0.0, 1.0))
    gr = d.find("ContentArea/GainNodeRoot")
    n = 0
    for r in (2, 3, 4):
        g = gains.get(r, 0)
        if not g:
            continue
        it = eg.ITEM_KAKERA[r]
        gn = load(F_GAINNODE)
        have = owned.get(it, 0)
        edit(gn, texts={"MaterialName": eg.item_name(it), "AmountBefor": str(have), "AmountAfter": str(have + g)},
             sprites={"Icon": "icon_shojisozai_%d" % (200000000 + it)}, active={"AmountResult": False})
        graft(gr, gn)
        n += 1
    run = 60.0 * n + 16.0 * max(0, n - 1)
    for k, gn in enumerate(gr.children[-n:] if n else []):
        gn.rt = dict(gn.rt, pos=(0.0, run - 76.0 * k - 30.0))
    return d, 695.0 + 80.0 * max(0, n - 1)


def album_top(st, idx, unlocked):
    """the card and EVERY's card detail VoicePane (sharedassets8 SwitchingInfoPane/VoicePane): VoiceInfo per voice at VoiceInfoPosition1..3."""
    cv = background(TW, TH)
    over(cv, card_face(idx), 0, 0)
    pane = load(SA8, "ContentPane/InformationsPane/SwitchingInfoPane/RectMask2D/VoicePane")
    voices = st["cards"][idx]["voices"]
    for k in range(3):
        vi = load(SA8, "VoiceInfo")
        hdr = vi.find("HeaderBg/HeaderText").tmp["text"][:-1] + "１２３"[k]
        if k < unlocked:
            edit(vi, texts={"HeaderText": hdr, "VoiceText": voices[k][1] if k < len(voices) else ""})
            ic = load(SA8, "LockedOrUnlockedIcon")
            edit(ic, active={"LockedImage": False, "UnlockedImage": False})
        else:
            edit(vi, texts={"HeaderText": hdr, "VoiceText": ed.loc("LABEL_Album_LockedText", "未解放")})
            ic = load(SA8, "LockedOrUnlockedIcon")
            edit(ic, active={"LockedImage": True, "UnlockedImage": False})
        graft(vi.find("ButtonPosition"), ic)
        graft(pane.find("VoiceInfoPosition%d" % (k + 1)), vi, stretch=True)
    pane.active = True
    for k in range(3):
        p = pane.find("VoiceInfoPosition%d" % (k + 1))
        p.rt = dict(p.rt, pos=(0.0, 15.0 + 100.0 * (2 - k)))
    img = render(pane, (712.0, 310.0))
    over(cv, img, (TW - img.shape[1]) / 2.0, TH - img.shape[0])
    return cv


def album_bottom():
    """the card mode's album page with EVERY's PlayerButtonsPane in its footer: 拡大 / ボイス / カード成長 (PowerupButtonPosition, LABEL_CardDetailDialog_IntensifyButtonText)."""
    bot = np.zeros((BH, BW, 4))
    base = Image.open(os.path.join(gc.PREVIEW, "cards_bottom_100_1x.png")).convert("RGBA")
    a = np.asarray(base, dtype=np.float64) / 255.0
    a[..., :3] *= a[..., 3:4]
    over(bot, a, 0, 0)
    pbp = load(SA19, "PlayerButtonsPane")
    edit(pbp, active={"LockUnlockButton": False})
    pbp.image = None
    graft(pbp.find("PowerupButtonPosition"), ebutton("primary", ed.loc("LABEL_CardDetailDialog_IntensifyButtonText", "カード成長")))
    img = render(pbp, (690.0, 64.0), pad=2)
    over(bot, img, (BW - img.shape[1]) / 2.0, BH - 30 - 2)
    return bot


def lock_effect(t):
    """OnIconLock's CardIntensify_IconEffect01 with the clip unlock_padlock at t s."""
    root = gc.L().load(F_LOCK)[0]
    clip = None
    for fn, pid, nm in gc.L().env.find_named("AnimationClip", "^unlock_padlock$"):
        clip = ed.eu.UIClip(gc.L().env, fn, pid)
        break
    eff = root.find("CardIntensify_IconEffect01")
    if clip is not None:
        ed.apply_clip(eff, clip, t)
    w, h = 140, 140
    W, H = int(w * S) + 2, int(h * S) + 2
    root.rt = dict(root.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), pivot=(0.5, 0.5))
    r = ed.Renderer(gc.L(), S, (W, H), (W / 2.0, 0.0), canvas_h=H / (2.0 * S), min_text_px=8)
    return r.render(root)


F_COMBINE = "c132e3215f251614390eeb8a5d04d7cc"
F_COMBINE_CHECK = "d7b1f557ab4881442b675ec19271cd66"
F_COMBINE_RESULT = "3c390fd142080664f91658ec51164448"
F_POWERUPNODE = "7a2329ebcda372f458302114e068cb9b"
F_LOCKICON_L = "2d9ab4a374ca7504a939a470e6542880"
F_RESET = "f63a4bd3ee63bcb42af4f5150b7d102e"
F_COMBINE_ITEM = "7c36b61a7f93ed943ae3dea5e7e65e3d"
F_CARDICON = "3c26db4be5c822e41ba0b1ea8618d175"
F_BTN_SS = "be4b73f098ef71a43b1972514597f1a5"
F_CONSUME_CARDS = "587d5dbf5a2817d4d9ecd1c2218afa56"
F_CONSUME_ITEMS = "9bfa713a4722ba949916dfdc0fb306a5"
F_COMBINE_USE = "fd93f04b54f2c4b4a8dad884f4f7f02a"
F_COMBINE_COUNT = "bf6af518f754ac148b3c2d6bd41311c5"
F_SELL_RESULT = "c767752556092d546967a43e83a94bb1"
F_SELL_RESULT_MSG = "12fc4a9403c432846b500d5444f567f3"
F_ITEM_CONFIRM = "9538a63c3a67e17488615dc60e757ac3"
F_ITEM_EXCHANGED = "0ad2729a09320cd4195bfb773bacf6b1"
F_ICONPANE = "d747419f0d7db1943b948710a9bece5f"
F_MSGPANE2 = "f5dfd464fdb896d4c962846b722bc46f"
F_CHANGES = "258d64066a00d6e4e89cc4eeca507efb"
F_ITEMNODE = "57619b2e161a1c14091a53bcd61b06be"
F_BTN_LOCKED = "0bd6f85b117553b4cbf42481ad7275fd"
F_CELLINFOLINE = "10feca051062b68498a6e8621fd35224"
GREEN, RED = "1AC76F", "D8606E"
LIST_ROWS_FIT = 7


def hide_fitting_scrollbar(d, rows):
    d.find("Content/MaterialInfoPane/Scroll View/Scrollbar Vertical").active = rows > LIST_ROWS_FIT


MULTI_INFO_H = (320.0, 520.0)


def item_icon(item):
    return "icon_shojisozai_%d" % (200000000 + item)


F_TWOTAB = "7b92ba120a9be474fa3caabf6b62a728"
COMBINE_PANE_TOP, COMBINE_TAB_H = -279.0, 75.0


def combine_tab(d, key):
    """OURS (touch): the material, a card or a key, by EVERY's TwoKindTab (カード / ロック解除素材) over the list (EVERY 2.0 listed cards only)."""
    tab = load(F_TWOTAB)
    labels = ("カード", ed.loc("LABEL_FilterItem_Itemtype_Unlock", "ロック解除素材"))
    texts, active = {}, {}
    for k, lab in enumerate(labels):
        t = "Toggle%d/Background/" % (k + 1)
        texts[t + "Label"] = texts[t + "ActiveImage/Label"] = lab
        on = (k == 1) == key
        active[t + "ActiveImage"] = active[t + "ActiveImage/Label"] = on
    edit(tab, texts=texts, active=active)
    tab.name = "CombineTab"
    graft(d, tab, pos=(0.0, COMBINE_PANE_TOP - COMBINE_TAB_H / 2.0), anchor=(0.5, 1.0))
    pane = d.find("CombineItemPane")
    w, h = pane.rt["size"]
    pane.rt = dict(pane.rt, pos=(pane.rt["pos"][0], pane.rt["pos"][1] - COMBINE_TAB_H / 2.0), size=(w, h - COMBINE_TAB_H))


def combine_dialog(st, stock, chosen, key=None, key_owned=0, key_sel=0):
    d = load(F_COMBINE)
    edit(d, texts={"Num/selectcount_text": ed.loc("LABEL_COMBINEDIALOG_STOCK_NUM", "{0}").replace("{0}", str(stock))})
    node = load(F_POWERUPNODE)
    edit(node, sprites={"Image0": thumb_ref(st["idx"])})
    graft(d.find("TargetInfo/Card"), node)
    cc = d.find("TargetInfo/Lock/CompositionCount")
    for k in range(4):
        ic = load(F_LOCKICON_L)
        edit(ic, active={"UnlockedImage": k < st["combine"], "LockedImage": k >= st["combine"]})
        graft(cc, ic)
    content = d.find("CombineItemPane/Viewport/Content")
    if key is None:
        graft(content, sell_node(st["idx"], stock, chosen), pos=(-358.0 + 716.0 / 10.0, -(10.0 + 65.0)), anchor=(0.5, 1.0))
    else:
        it = load(F_COMBINE_ITEM)
        icon = load(F_CARDICON)
        edit(icon, sprites={"Icon": item_icon(key)},
             active={"Combine_01": False, "Combine_02": False, "Combine_03": False, "Combine_04": False})
        graft(it.find("ThumbnailPosition"), icon)
        edit(it, texts={"ItemName": eg.item_name(key), "OwnNum/Num": str(key_owned), "UnlockNum/Num": str(key_sel)})
        for pos, lab in (("MinusPosition", "BUTTON_Minus"), ("PlusPosition", "BUTTON_Plus")):
            b = load(F_BTN_SS)
            edit(b, texts={"Label": ed.loc(lab, "")})
            graft(it.find(pos), b)
        graft(content, it, pos=(0.0, -(10.0 + 80.0)), anchor=(0.5, 1.0))
    graft(d.find("ResetButtonPosition"), load(F_RESET))
    combine_tab(d, key is not None)
    ft = d.find("Footer")
    graft(ft.find("LeftButtonPosition"), ebutton("default", ed.loc("BUTTON_Cancel", "キャンセル")))
    graft(ft.find("RightButtonPosition"), ebutton("primary" if (chosen or key_sel) else "disabled",
                                                  ed.loc("LABEL_COMBINEDIALOG_CONFIRM", "確認する")))
    return d, 676.0


def combine_check(st, use, key=None, key_owned=0):
    """CardCombineCheckDialogRenewal (ロック解除確認) as SetValue / CreateCards fill it: the message, ItemRoot = ConsumeCardList (the card, ×used) or (OURS, key) ConsumeItemList with a CombineUseItemNode (icon, name, before ＞ after)."""
    d = load(F_COMBINE_CHECK)
    root = d.find("Content/ItemRoot")
    if key is None:
        lst = load(F_CONSUME_CARDS)
        n = sell_node(st["idx"], use, False)
        graft(lst.find("Root"), n, pos=(65.0, -65.0), anchor=(0.0, 1.0))
    else:
        lst = load(F_CONSUME_ITEMS)
        u = load(F_COMBINE_USE)
        edit(u, texts={"MaterialName": eg.item_name(key), "AmountBefor": str(key_owned),
                       "AmountAfter": "<color=#%s>%d</color>" % (RED, key_owned - use)},
             sprites={"Icon": item_icon(key)})
        graft(lst.find("ItemRoot"), u, anchor=(0.5, 1.0))
        lst.rt = dict(lst.rt, size=(lst.rt["size"][0], 50.0 + 32.0 + 60.0 + 40.0))
    graft(root, lst, anchor=(0.5, 1.0))
    lst.rt = dict(lst.rt, amin=(0.0, 1.0), amax=(1.0, 1.0), pivot=(0.5, 1.0), pos=(0.0, 0.0))
    res = load(F_COMBINE_COUNT)
    edit(res, texts={"AmountBefor": str(st["combine"]),
                     "AmountAfter": "<color=#%s>%d</color>" % (GREEN, st["combine"] + use)})
    d.find("Content/CardCombineResult").children.append(res)
    msg = d.find("Content/CardMessageRoot")
    msg.rt = dict(msg.rt, size=(msg.rt["size"][0], 90.0))
    caution = d.find("Content/ConfumeCaution")
    caution.active = key is None
    d.find("Content").children.remove(caution)
    msg.children.append(caution)
    ft = d.find("Footer")
    graft(ft.find("ClosePosition"), ebutton("default", ed.loc("BUTTON_Close", "閉じる")))
    graft(ft.find("DecidePosition"), ebutton("primary", ed.loc("BUTTON_Synthesis", "ロック解除")))
    return d, 715.0


def combine_result(base, opened_locks, total):
    d = load(F_COMBINE_RESULT)
    if opened_locks:
        msg = ed.loc("LABEL_COMBINE_RESULT_DIALOG_MESSAGE_FORMAT", "{0}").replace("{0}", str(opened_locks))
    else:
        msg = ed.loc("LABEL_COMBINE_RESULT_DIALOG_COMBINE_ONLY_MESSAGE", "{0}").replace("{0}", "1")
    edit(d, texts={"Message": msg, "ValueText": ed.loc("LABEL_COMBINE_RESULT_DIALOG_TOTAL_COMBINE_FORMAT", "{0}").replace("{0}", str(total))})
    graft(d.find("CardIntensify_WindowEffect01/Button"), ebutton("default", ed.loc("BUTTON_Close", "閉じる")))
    cv = base.copy()
    dimmer(cv, 0.5)
    over(cv, render(d, CANVAS), 0, 0)
    return cv


def group_cells(cells):
    """CardPowerupDialog.Argument's CombinedPowerupMapList: cells sorted by GetSortOrder (2101 LovePoint 1, 1301 main 2, 1302 sub 3, voices 4-6, 2301 choice 7, 502 / 501 items 8 / 9)."""
    def order(c):
        e = c["effect"]
        if e == eg.E_DATE_LP:
            return 1
        if e == eg.E_SCHOOL_POWER:
            return 2 if c["target"] == 6 else 3
        if e == eg.E_VOICE:
            return 3 + c["value"]
        return 7 if e == eg.E_DATE_CHOICE else 9
    groups = []
    for c in sorted(cells, key=order):
        comb = c["effect"] in (eg.E_DATE_LP, eg.E_SCHOOL_POWER)
        g = next((g for g in groups if comb and g[0]["effect"] == c["effect"] and g[0]["target"] == c["target"]
                  and g[0]["value"] == c["value"]), None)
        if g is None:
            groups.append([c])
        else:
            g.append(c)
    return groups


def multi_confirm(card, cells, items, lack=False):
    groups = group_cells(cells)
    total = {}
    for c in cells:
        for i, n in c["cost"]:
            total[i] = total.get(i, 0) + n
    info_h = MULTI_INFO_H[len(groups) >= 6]
    pane_h = min(len(total), 7) * 64.0 + 92.0
    d = load(F_POWERUP)
    msg = ed.loc("LABEL_CardPowerupDialog_PowerupMultiFormat", "{0}").replace("{0}", str(len(cells)))
    edit(d, active={"SingleInfoMessagePane": False, "MultiInfoMessagePane": True},
         sizes={"Content/MultiInfoMessagePane": (0.0, info_h), "Content/MaterialInfoPane": (0.0, pane_h)},
         texts={"MultiCellMessage/MessageText": msg})
    lines = d.find("Content/MultiInfoMessagePane/CellInfoLines")
    for k in range(0, len(groups), 5):
        line = load(F_CELLINFOLINE)
        for g in groups[k:k + 5]:
            ci = cell_info(card, g[0])
            if len(g) > 1:
                edit(ci, active={"MultiplierText": True}, texts={"MultiplierText": "×%d" % len(g)})
            graft(line, ci)
        graft(lines, line, anchor=(0.5, 1.0))
    content = d.find("Content/MaterialInfoPane/Scroll View/Viewport/Content")
    for item, need in sorted(total.items()):
        have = items.get(item, 0)
        graft(content, material_info(item, have, need, 1 if have < need else 0), anchor=(0.5, 1.0))
    hide_fitting_scrollbar(d, len(total))
    ft = d.find("Footer")
    graft(ft.find("LeftButtonPosition"), ebutton("default", ed.loc("BUTTON_Cancel", "キャンセル")))
    graft(ft.find("RightButtonPosition"), ebutton("disabled" if lack else "primary", ed.loc("LABEL_CardPowerupDialog_Powerup", "成長させる")))
    return d, info_h + pane_h


def changes_pane(item, before, after):
    """ChangesPane (ItemConfimationDialog.CreateItemCountArgument / CreateExchangeItemCountArgument): the item's name, before ＞ after, after green when it grows, red when it shrinks."""
    p = load(F_CHANGES)
    col = GREEN if after > before else RED
    edit(p, texts={"ItemName": eg.item_name(item), "BeforeValue": str(before), "AfterValue": "<color=#%s>%d</color>" % (col, after)})
    return p


def exchange_confirm(src, dst, n, have_src, have_dst):
    """ItemConfimationDialog for an exchange item: title アイテム交換確認, IconPane (the item used), TwoLineMessagePane (LABEL_ItemList_ConfirmDialog_Exchange_MessageFormat), ChangesPane of the item used and of the item got, キャンセル / 交換."""
    d = load(F_ITEM_CONFIRM)
    edit(d, texts={"TitleText": ed.loc("LABEL_ItemList_ConfirmDialog_Exchange_Title", "アイテム交換確認")})
    lg = d.find("Content/LayoutGroup")
    ip = load(F_ICONPANE)
    edit(ip, sprites={"IconImage": item_icon(src)})
    graft(lg, ip)
    mp = load(F_MSGPANE2)
    fmt = ed.loc("LABEL_ItemList_ConfirmDialog_Exchange_MessageFormat", "{0} {1} {2}")
    edit(mp, texts={"Message": fmt.replace("{0}", eg.item_name(src)).replace("{1}", str(n)).replace("{2}", eg.item_name(dst)).replace("\r\n", "\n")})
    graft(lg, mp)
    graft(lg, changes_pane(src, have_src, have_src - n))
    graft(lg, changes_pane(dst, have_dst, have_dst + 1))
    ft = d.find("Footer")
    graft(ft.find("LeftButtonPosition"), ebutton("default", ed.loc("BUTTON_Cancel", "キャンセル")))
    graft(ft.find("RightButtonPosition"), ebutton("primary", ed.loc("LABEL_ItemList_Command_Exchange", "交換")))
    return d, 460.0


def exchange_result(src, dst, have_dst):
    """ItemExchangeResultDialog: アイテム交換完了, IconPane (the item got), TwoLineMessagePane (LABEL_ItemList_Exchange_MessageFormat), ChangesPane of the item got, 閉じる."""
    d = load(F_ITEM_EXCHANGED)
    lg = d.find("Content/LayoutGroup")
    ip = load(F_ICONPANE)
    edit(ip, sprites={"IconImage": item_icon(dst)})
    graft(lg, ip)
    mp = load(F_MSGPANE2)
    fmt = ed.loc("LABEL_ItemList_Exchange_MessageFormat", "{0} {1}")
    edit(mp, texts={"Message": fmt.replace("{0}", eg.item_name(src)).replace("{1}", eg.item_name(dst)).replace("\r\n", "\n")})
    graft(lg, mp)
    graft(lg, changes_pane(dst, have_dst - 1, have_dst))
    graft(d.find("Footer/ButtonPosition"), ebutton("default", ed.loc("BUTTON_Close", "閉じる")))
    return d, 320.0


KEY_LIST_PAD, KEY_ROW_GAP = 10.0, 10.0
KEY_CARD_H, KEY_ROW_H = 160.0, 160.0


def exchange_row(src, own, need):
    """ItemNode as SetValue fills it for an exchange item: icon, name, 所持数 and the count (LABEL_ItemList_ItemNum), no expiry."""
    n = load(F_ITEMNODE)
    edit(n, texts={"ItemName": eg.item_name(src), "Help": "",
                   "ItemNum": ed.loc("LABEL_ItemList_ItemNum", "{0}").replace("{0}", str(own))},
         sprites={"Icon": item_icon(src)}, active={"ExpirationDateBg": False})
    b = load(F_BTN_LOCKED)
    edit(b, texts={"Label": ed.loc("LABEL_ItemList_Command_Exchange", "交換")}, active={"LockedCover": own < need})
    graft(n.find("ButtonPosition"), b)
    n.name = "ExchangeItemNode"
    return n


def key_list_h(nrows):
    """the key list's content height in units: the card and nrows exchange rows."""
    return KEY_LIST_PAD + KEY_CARD_H + nrows * (KEY_ROW_GAP + KEY_ROW_H) + KEY_LIST_PAD


def key_viewport_h(d):
    """the key list's visible height: CombineItemPane (after combine_tab) plus the Viewport's size delta."""
    pane = d.find("CombineItemPane")
    return pane.rt["size"][1] + pane.find("Viewport").rt["size"][1]


def key_scroll_end(d, nrows):
    """the list's end on the 3DS screen: the content's overflow in whole px (S px a unit), in units."""
    return round((key_list_h(nrows) - key_viewport_h(d)) * S) / S


def key_tab_rows(d, rows, scroll):
    """the exchange rows [(src, own, need)] under the card in the combine dialog d's key list, the content scrolled up by `scroll` units."""
    content = d.find("CombineItemPane/Viewport/Content")
    for k, (src, own, need) in enumerate(rows):
        y = KEY_LIST_PAD + KEY_CARD_H + (k + 1) * KEY_ROW_GAP + k * KEY_ROW_H + KEY_ROW_H / 2.0
        graft(content, exchange_row(src, own, need), pos=(0.0, -y), anchor=(0.5, 1.0))
    content.rt = dict(content.rt, pos=(content.rt["pos"][0], scroll))
    return d


def key_exchange_dialog(st, key_owned, key_sel, rows, scroll):
    """combine_dialog's key tab with the exchange rows."""
    d, h = combine_dialog(st, 1, False, key=eg.ITEM_KEY[st["card"]["mc_rarity"]], key_owned=key_owned, key_sel=key_sel)
    key_tab_rows(d, rows, key_scroll_end(d, len(rows)) if scroll == "end" else scroll)
    return d, h


def sell_result(gains):
    d = load(F_SELL_RESULT)
    ig = d.find("InfoGroup")
    graft(ig, load(F_SELL_RESULT_MSG))
    n = 0
    for r in (2, 3, 4):
        g = gains.get(r, 0)
        if not g:
            continue
        it = eg.ITEM_KAKERA[r]
        gn = load(F_GAINNODE)
        edit(gn, texts={"MaterialName": eg.item_name(it), "AmountResult": str(g)}, sprites={"Icon": item_icon(it)},
             active={"AmountBefor": False, "AmountAfter": False, "AmountResult": True})
        graft(ig, gn)
        n += 1
    graft(d.find("CloseButtonPosition"), ebutton("default", ed.loc("BUTTON_Close", "閉じる")))
    return d, 100.0 + 74.0 * n


MATS_GROUP, MATS_GAP, MATS_VIEW_GROUPS, MATS_PAD = 130.0, 10.0, 5, 16.0
MATS_PITCH = MATS_GROUP + MATS_GAP
MATS_VIEW = MATS_VIEW_GROUPS * MATS_GROUP + (MATS_VIEW_GROUPS - 1) * MATS_GAP
MATS_LIST_W = 550.0
MATS_BAR_GAP, MATS_BAR_W, MATS_TRACK_W = 4, 3, 1


def materials_parts(items):
    """(the dialog with its list taken out, its content height, the list's LayoutGroup with its groups)."""
    d, _h = materials_dialog(items)
    lg = d.find("Content/LayoutGroup")
    lst = copy.deepcopy(lg)
    lg.children = []
    return d, MATS_VIEW + 2.0 * MATS_PAD, lst


def materials_view(d, h):
    """the list's visible area on the bottom screen (x, y, w, h px): MATS_VIEW units high, centred in the dialog's Content."""
    holder = popup_holder(d, h + POP_EXTRA)
    _img, r = render(holder, CANVAS, rects=["CardPowerupMaterialNumDialog/Content"])
    c = r["CardPowerupMaterialNumDialog/Content"]
    w, vh = int(round(MATS_LIST_W * S)), int(round(MATS_VIEW * S))
    return int(round(BW / 2.0 - w / 2.0)), int(round(c.y + c.h / 2.0 - vh / 2.0)), w, vh


def materials_list(lst):
    """the whole list (LayoutGroup) rendered alone, MATS_LIST_W wide."""
    n = len(lst.children)
    return render(lst, (MATS_LIST_W, n * MATS_GROUP + (n - 1) * MATS_GAP))


def scroll_px(group):
    return int(round(group * MATS_PITCH * S))


def materials_bar(view, list_h, pos):
    """[(image, x, y)]: the track and the handle at scroll pos px of list_h (none: the list fits)."""
    x, y, w, vh = view
    if list_h <= vh:
        return []
    hh = max(8, int(round(vh * vh / float(list_h))))
    hy = y + int(round((vh - hh) * pos / float(list_h - vh)))
    bx = x + w + MATS_BAR_GAP
    return [(gc.scaled("scroll_line", MATS_TRACK_W, vh), bx + (MATS_BAR_W - MATS_TRACK_W) // 2, y),
            (gc.nine_px("scroll_bar", MATS_BAR_W, hh, scale=0.25), bx, hy)]


def materials_bottom(base, items, group=0):
    """所持アイテム一覧 over `base` (the tree's bottom), its list scrolled by `group` groups."""
    d, h, lst = materials_parts(items)
    cv = popup(base, d, h)[0]
    view = materials_view(d, h)
    img = materials_list(lst)
    x, y, w, vh = view
    pos = min(scroll_px(group), img.shape[0] - vh)
    over(cv, img[pos:pos + vh], x, y)
    for im, bx, by in materials_bar(view, img.shape[0], pos):
        over(cv, im, bx, by)
    return cv


REWARD_PANE = ("level13", "SceneDateResult_SceneObject/SceneDateResult/Canvas/Panes/RewardPane")
REWARD_NAMED = ("sharedassets13.assets", "RewardWithNameNode")
REWARD_NODE = ("sharedassets13.assets", "RewardNode")
REWARDS_MAX = 10
REWARD_TITLE_H = 60.0
SILVER = None
REWARDS_MOCK = [(eg.item_id(1, 5), 5), (eg.item_id(2, 5), 2), (eg.item_id(3, 5), 1), (SILVER, 120)]


def rewards_dialog(gains):
    d = load(F_ITEM_EXCHANGED)
    edit(d, texts={"Header/TitleText": ed.loc("LABEL_DateResult_Reward_Title", "獲得物一覧")})
    pane = load(*REWARD_PANE)
    pane.active = True
    pane.find("date_result_reward_bg").active = False
    pane.find("FixedTextTitle").active = False
    for k, (item, n) in enumerate(gains[:REWARDS_MAX]):
        node = load(*REWARD_NAMED)
        rn = load(*REWARD_NODE)
        icon = item_icon(item) if item is not SILVER else "icon_rich_silver"
        name = eg.item_name(item) if item is not SILVER else "銀リッチ"
        edit(rn, sprites={"CardImage": icon}, active={"NewIcon": False},
             texts={"CountText": ed.loc("LABEL_ItemIcon_Large_Count", "×{0}").replace("{0}", str(n))})
        graft(node.find("RewardNodePosition"), rn)
        edit(node, texts={"NameText": name})
        graft(pane.find("Rewards/Item%d" % (k + 1)), node)
    graft(d.find("Content"), pane, pos=(0.0, REWARD_TITLE_H), anchor=(0.5, 1.0))
    pane.rt = dict(pane.rt, pivot=(0.5, 1.0))
    graft(d.find("Footer/ButtonPosition"), ebutton("default", ed.loc("BUTTON_Close", "閉じる")))
    rows = 1 if len(gains) <= 5 else 2
    return d, 160.0 + 170.0 * rows - REWARD_TITLE_H + 15.0


def rewards_screen(gains):
    """11: the album as the card mode opens with 獲得物一覧 over the bottom screen."""
    def golden(name):
        a = np.asarray(Image.open(os.path.join(local_paths.WORK, "goldens", "cards_host", name)).convert("RGBA"),
                       dtype=np.float64) / 255.0
        a[..., :3] *= a[..., 3:4]
        return a
    d, h = rewards_dialog(gains)
    return golden("album_all_sel0_top.png"), popup(golden("album_all_sel0_bot.png"), d, h)[0]


CAPTURE = os.path.join(local_paths.WORK, "every_ref", "video_4okMZcyCJfs", "frames", "t0641602.png")
CAPTURE_TREE = os.path.join(local_paths.WORK, "every_ref", "video_4okMZcyCJfs", "frames", "t0638431.png")
CAP_SCALE = 360.0 / 750.0
CAP_CARD = 176


def _rgb(p):
    a = np.clip(p, 0, 1)
    return np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0), a[..., 3]


def _fit(cap, ours, mask, x0, y0, reach):
    """the offset within +-reach px of (x0, y0) with the least mean |diff| over mask."""
    best = None
    h, w = ours.shape[:2]
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            x, y = x0 + dx, y0 + dy
            if x < 0 or y < 0 or x + w > cap.shape[1] or y + h > cap.shape[0]:
                continue
            d = np.abs(cap[y:y + h, x:x + w] - ours)[mask].mean()
            if best is None or d < best[0]:
                best = (d, x, y)
    return best


def compare_capture(out):
    import json
    cap = np.asarray(Image.open(CAPTURE).convert("RGB"), dtype=np.float64) / 255.0
    cap_tree = np.asarray(Image.open(CAPTURE_TREE).convert("RGB"), dtype=np.float64) / 255.0
    m = eg.cards()
    card = dict(m[CAP_CARD])
    cells = eg.tree(card)
    st = dict(m=m, cards=gc.load_cards(), idx=CAP_CARD, card=card, cells=cells)
    rows = []
    info, th = card_information(st, 1, 0, scale=CAP_SCALE, thumb=False)
    rgb, a = _rgb(info)
    mask = a > 0.99
    mask[int(th.y):int(th.y + th.h) + 1, int(th.x):int(th.x + th.w) + 1] = False
    rgb, mask = rgb[:, 4:-4], mask[:, 4:-4]
    rows.append(("CardInformation", rgb, mask, _fit(cap_tree, rgb, mask, (360 - rgb.shape[1]) // 2, 60, 40), cap_tree))
    cell = dict(next(c for c in cells if c["effect"] == eg.E_SCHOOL_POWER and c["target"] == 6), value=5,
                cost=[(eg.item_id(1, 4), 5)])
    d, h = confirm_dialog(card, cell, {eg.item_id(1, 4): 20})
    holder = popup_holder(d, h + POP_EXTRA)
    full, rc = render(holder, (750.0, 640.0 / CAP_SCALE), scale=CAP_SCALE, rects=["BackgroundArea"])
    w = rc["BackgroundArea"]
    win = full[int(w.y):int(w.y + w.h), int(w.x):int(w.x + w.w)]
    rgb2, a2 = _rgb(win)
    rows.append(("成長確認", rgb2, a2 > 0.99, _fit(cap, rgb2, a2 > 0.99, int(w.x), int(w.y), 12), cap))
    report, panels = [], []
    for name, rgb_, mask_, (dm, x, y), frame in rows:
        hh, ww = rgb_.shape[:2]
        c = frame[y:y + hh, x:x + ww]
        diff = np.abs(c - rgb_) * mask_[..., None]
        within = (diff.max(axis=-1) <= 16 / 255.0)[mask_].mean()
        report.append(dict(part=name, at=[x, y], size=[ww, hh], mean_abs_diff_255=round(dm * 255, 1),
                           within_16=round(float(within), 3), px=int(mask_.sum())))
        ours_v = np.where(mask_[..., None], rgb_, 0.5)
        gap = np.ones((hh, 4, 3))
        panels.append(np.concatenate([c, gap, ours_v, gap, np.clip(diff * 4, 0, 1)], axis=1))
    wmax = max(p.shape[1] for p in panels)
    sheet = np.concatenate([np.pad(p, ((0, 6), (0, wmax - p.shape[1]), (0, 0)), constant_values=0.15) for p in panels], axis=0)
    im = Image.fromarray(np.round(sheet * 255).astype(np.uint8), "RGB")
    im.save(os.path.join(out, "compare_capture.png"))
    im.resize((im.width * 2, im.height * 2), Image.NEAREST).save(os.path.join(out, "compare_capture_2x.png"))
    json.dump(report, open(os.path.join(out, "compare_capture.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(report)


def two_x(p, path):
    a = np.clip(p, 0, 1)
    rgb = np.where(a[..., 3:4] > 0, a[..., :3] / np.maximum(a[..., 3:4], 1e-6), 0)
    im = Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB")
    im.resize((im.width * 2, im.height * 2), Image.NEAREST).save(path)


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else None
    os.makedirs(out, exist_ok=True)
    if "--compare" in argv:
        compare_capture(out)
        return
    st = state()
    card, cells, items, opened = st["card"], st["cells"], st["items"], st["opened"]
    combine, is_open = st["combine"], st["is_open"]
    nxt = cells[opened]
    cant = [c for c in st["reach"] if not affordable(c, items)]
    rows = []

    def want(name):
        return only is None or any(name.startswith(p) for p in only)

    def emit(group, name, cap, p):
        save(p, os.path.join(out, name + ".png"))
        two_x(p, os.path.join(out, name + "_2x.png"))
        if not rows or rows[-1][0] != group:
            rows.append((group, []))
        rows[-1][1].append((cap, p))

    top = top_screen(st, opened, combine, items)
    scroll = max(0, nxt["y"] - 2)
    tree = tree_screen(st, is_open, combine, scroll)
    g1 = "1 カード成長（ツリー）"
    if want("1_"):
        emit(g1, "1_tree", "1 カード成長 Lv%d" % opened, pair(top, tree))
    st0 = {c["box"] for c in cells[:1]}
    if want("1b"):
        emit(g1, "1b_tree_new", "1b 新しいカード Lv1", pair(top_screen(st, 1, 0, st["earned"]), tree_screen(st, st0, 0, 0)))
    lock_row = next(c["y"] for c in cells if c["lock"] > combine)
    if want("1c"):
        emit(g1, "1c_tree_locked", "1c ロック (帯 %d-)" % (combine + 1),
             pair(top, tree_screen(st, is_open, combine, max(0, lock_row - 2))))
    full = {c["box"] for c in cells}
    if want("1d"):
        emit(g1, "1d_tree_max", "1d 最大 Lv%d" % len(cells),
             pair(top_screen(st, len(cells), 4, items), tree_screen(st, full, 4, eg.rows_of(cells) - 4)))
    g2 = "2 成長確認"
    last = cells[opened - 1]
    before = dict(items)
    for i, n in last["cost"]:
        before[i] += n
    prev_open = {c["box"] for c in cells[:opened - 1]}
    if want("2_"):
        t2 = tree_screen(st, prev_open, combine, scroll)
        d, h = confirm_dialog(card, last, before)
        emit(g2, "2_confirm", "2 成長確認", pair(top_screen(st, opened - 1, combine, before), popup(t2, d, h)[0]))
    if cant and want("2b"):
        d, h = confirm_dialog(card, cant[0], items, lack=True)
        emit(g2, "2b_confirm_lack", "2b アイテム不足 (OURS, 承認済)", pair(top, popup(tree, d, h)[0]))
    locked = next(c for c in cells if c["lock"] > combine)
    if want("2c"):
        d, h = unlock_dialog(card, locked, combine)
        emit(g2, "2c_unlock", "2c ロック未解除", pair(top, popup(tree_screen(st, is_open, combine, max(0, lock_row - 2)), d, h)[0]))
    g9 = "9 まとめて成長（複数マス）"
    k0 = opened - 4
    path = cells[k0:opened]
    before9 = dict(items)
    for c in path:
        for i, n in c["cost"]:
            before9[i] += n
    open9 = {c["box"] for c in cells[:k0]}
    scroll9 = max(0, min(c["y"] for c in path) - 2)
    if want("9"):
        top9 = top_screen(st, k0, combine, before9)
        t9 = tree_screen(st, open9, combine, scroll9)
        emit(g9, "9_multi_select", "9 選択 (%dマス)" % len(path), pair(top9, t9))
        d, h = multi_confirm(card, path, before9)
        emit(g9, "9b_multi_confirm", "9b 成長確認 (%dマス)" % len(path), pair(top9, popup(t9, d, h)[0]))
        emit(g9, "9c_multi_done", "9c 成長後 Lv%d" % opened,
             pair(top, tree_screen(st, is_open, combine, scroll9)))
    g3 = "3 成長結果（大マス）"
    for name, cap, eff in (("3_result_voice", "3 ボイス追加！", eg.E_VOICE), ("3b_result_choice", "3b 選択肢追加！", eg.E_DATE_CHOICE),
                           ("3c_result_item", "3c アイテム獲得！", eg.E_REWARD)):
        if not want(name[:2]):
            continue
        cell = next(c for c in cells if c["effect"] == eff)
        k = cells.index(cell)
        op = {c["box"] for c in cells[:k + 1]}
        t3 = tree_screen(st, op, max(combine, cell["lock"]), max(0, cell["y"] - 2))
        d, h = result_dialog(st, cell)
        win = popup(t3, d, h, no_header_bg=True)[0]
        if eff == eg.E_VOICE:
            draw_voice(win, st["cards"][st["idx"]]["voices"][cell["value"] - 1][1], *voice_box(st, cell))
        emit(g3, name, cap, pair(top_screen(st, k + 1, max(combine, cell["lock"]), items), win))
    g8 = "8 ロック解除"
    key = eg.ITEM_KEY[card["mc_rarity"]]
    key_owned = max(1, items.get(key, 0))
    tlock = tree_screen(st, is_open, combine, max(0, lock_row - 2))
    if want("8"):
        d, h = combine_dialog(st, 1, True)
        emit(g8, "8_combine_card", "8 素材選択 (同じカード)", pair(top, popup(tlock, d, h)[0]))
        d, h = combine_dialog(st, 1, False, key=key, key_owned=key_owned, key_sel=1)
        emit(g8, "8b_combine_key", "8b 素材選択 (鍵, OURS)", pair(top, popup(tlock, d, h)[0]))
        d, h = combine_check(st, 1)
        emit(g8, "8c_combine_check", "8c ロック解除確認", pair(top, popup(tlock, d, h)[0]))
        d, h = combine_check(st, 1, key=key, key_owned=key_owned)
        emit(g8, "8d_combine_check_key", "8d 確認 (鍵, OURS)", pair(top, popup(tlock, d, h)[0]))
        st1 = dict(st, combine=combine + 1)
        newly = sum(1 for c in cells if c["lock"] == combine + 1)
        after = tree_screen(st1, is_open, combine + 1, max(0, lock_row - 2))
        emit(g8, "8e_combine_result", "8e ロック解除 (%dマス)" % newly,
             pair(top_screen(st1, opened, combine + 1, items), combine_result(after, newly, combine + 1)))
    if want("8"):
        low = eg.ITEM_KEY[card["mc_rarity"] - 1]
        n_low, _k = eg.exchange_of(low)
        own_low, own_key = KEY_TAB_MOCK[low], KEY_TAB_MOCK[key]

        def key_tab(own_k, own_l, scroll):
            return popup(tlock, *key_exchange_dialog(st, own_k, 1, [(low, own_l, n_low)], scroll))[0]
        emit(g8, "8f_key_exchange_top", "8f 鍵の交換 (リスト先頭)", pair(top, key_tab(own_key, own_low, 0.0)))
        end = key_tab(own_key, own_low, "end")
        emit(g8, "8g_key_exchange_end", "8g 鍵の交換 (末尾)", pair(top, end))
        emit(g8, "8g2_key_exchange_short", "8g2 鍵が足りない", pair(top, key_tab(own_key, n_low - 1, "end")))
        d, h = exchange_confirm(low, key, n_low, own_low, own_key)
        emit(g8, "8h_key_exchange_confirm", "8h アイテム交換確認", pair(top, popup(end, d, h)[0]))
        d, h = exchange_result(low, key, own_key + 1)
        emit(g8, "8i_key_exchange_result", "8i アイテム交換完了",
             pair(top, popup(key_tab(own_key + 1, own_low - n_low, "end"), d, h)[0]))
    frames = [lock_effect(t) for t in (0.0, 0.2, 0.4, 0.6, 0.8, 0.95)]
    fw = max(f.shape[1] for f in frames) + 6
    strip = np.zeros((max(f.shape[0] for f in frames) + 6, fw * len(frames), 4))
    strip[..., :3] = 0.82
    strip[..., 3] = 1
    for j, f in enumerate(frames):
        centered(strip, f, fw * (j + 0.5), strip.shape[0] / 2.0)
    save(strip, os.path.join(out, "6_unlock_padlock_strip.png"))
    g4 = "4 所持アイテム一覧 / 10 アイテム交換"
    if want("4_") or want("4b"):
        emit(g4, "4_materials", "4 所持アイテム", pair(top, materials_bottom(tree, items)))
        emit(g4, "4b_materials_end", "4b 所持アイテム (末尾)", pair(top, materials_bottom(tree, items, 7 - MATS_VIEW_GROUPS)))
    src = eg.item_id(2, 1)
    n_src, dst = eg.exchange_of(src)
    if want("10"):
        d, h = exchange_confirm(src, dst, n_src, items.get(src, 0), items.get(dst, 0))
        emit(g4, "10_exchange_confirm", "10 アイテム交換確認", pair(top, popup(materials_bottom(tree, items), d, h)[0]))
        after = dict(items)
        after[src] = after.get(src, 0) - n_src
        after[dst] = after.get(dst, 0) + 1
        d, h = exchange_result(src, dst, after[dst])
        emit(g4, "10b_exchange_result", "10b アイテム交換完了", pair(top, popup(materials_bottom(tree, after), d, h)[0]))
    if want("11"):
        emit("11 獲得物一覧", "11_rewards", "11 獲得物一覧 (カード画面を開いた時)", pair(*rewards_screen(REWARDS_MOCK)))
    g5 = "5 才能のカケラ変換"
    m = st["m"]
    counts = [1] * len(m)
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 0][:15]
    for j, i in enumerate(mine):
        counts[i] = 1 + (j * 7) % 5
    sel = [i for i in mine if counts[i] > 1 and m[i]["mc_rarity"] < 4][:4]
    gains = {}
    for i in sel:
        r = m[i]["mc_rarity"]
        gains[r] = gains.get(r, 0) + counts[i] - 1
    if want("5"):
        sell_bg = sell_background()
        scene = sell_screen(st, mine, counts, sel, gains)
        sell = sell_bg.copy()
        over(sell, scene, 0, 0)
        top5 = top_screen(st, opened, combine, items)
        emit(g5, "5_convert", "5 才能のカケラ変換", pair(top5, sell))
        d, h = sell_dialog(sel, counts, st["items"], gains)
        emit(g5, "5b_convert_confirm", "5b 変換確認", pair(top5, popup(sell, d, h)[0]))
        counts2 = [1 if i in sel else c for i, c in enumerate(counts)]
        items2 = dict(st["items"])
        for r, g in gains.items():
            items2[eg.ITEM_KAKERA[r]] = items2.get(eg.ITEM_KAKERA[r], 0) + g
        sell2 = sell_bg.copy()
        over(sell2, sell_screen(dict(st, items=items2), mine, counts2, [], {}), 0, 0)
        d, h = sell_result(gains)
        emit(g5, "5c_convert_result", "5c 変換完了", pair(top5, popup(sell2, d, h)[0]))
    voice2 = next(c for c in cells if c["effect"] == eg.E_VOICE and c["value"] == 2)
    unlocked = 2 if voice2["box"] in is_open else 1
    if want("7"):
        emit("7 アルバム", "7_album_entry", "7 アルバム (ボイス%d/3)" % unlocked, pair(album_top(st, CARD, unlocked), album_bottom()))
    if want("pill"):
        pill_bot = tree_screen(st, is_open, combine, scroll, pill=True)
        side = np.zeros((BH, 2 * BW + 6, 4))
        side[..., :3], side[..., 3] = 0.16, 1.0
        over(side, pill_bot, 0, 0)
        over(side, tree, BW + 6, 0)
        emit("参考: 戻るボタン", "pill_vs_small", "左 EVERY BackButton / 右 小さい戻る (採用)", side)
    contact_rows(rows, os.path.join(out, "contact.png"))
    print("wrote", out, "opened", opened, "reach", [c["box"] for c in st["reach"]], "cant", [c["box"] for c in cant])


if __name__ == "__main__":
    main(sys.argv[1:])
