# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's communication-screen UI baked for the 3DS."""
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import dev_checks
import every_ui as eu

S = 0.32
GRIPS = (("book", 240, 320), ("land", 320, 240))
WORK = local_paths.WP
PAK = os.path.join(WORK, "ui", "comm.pak")
INC = os.path.join(WORK, "gen", "comm_layout.inc")
PREVIEW = os.path.join(WORK, "preview")
CHARS = os.path.join(WORK, "gen", "comm_chars.txt")
NOTO = local_paths.NOTO_JP
TYPES = ("kaiwa", "sasou", "miru", "hureai", "kimeru")
TYPE_JP = ("聞く", "話す", "見る", "ふれあう", "キメる")
FPS = 30

NODE_DX = (-280, -140, 0, 140, 280)
NODE_DY = (-22, -8, 6, -8, -22)
ICON = 130
COMMANDS_Y = 227
NASHI_Y = 67
LABEL_DY = -28
PILLAR_Y = 83
HDR_CX, HDR_CY = -90, -73.5
HDR_W, HDR_H = 511, 47
BAR_X, BAR_W, BAR_H = -151.5, 301, 26
LINE_DX, LINE_W, LINE_H = 27, 247, 30
VALUE_RIGHT = -90 - 255.5 + 183
SKIN_X, SKIN_Y = 280, -90


def premul(img):
    a = np.asarray(img.convert("RGBA"), dtype=np.float64) / 255.0
    a[..., :3] *= a[..., 3:4]
    return a


def resample(img, w, h):
    """straight-alpha PIL image -> premultiplied float array (h, w, 4) at w x h (Lanczos)."""
    w, h = max(1, int(w)), max(1, int(h))
    p = premul(img)
    out = np.zeros((h, w, 4))
    for c in range(4):
        ch = Image.fromarray(p[..., c].astype(np.float32), "F")
        out[..., c] = np.asarray(ch.resize((w, h), Image.LANCZOS), dtype=np.float64)
    out = np.clip(out, 0.0, 1.0)
    out[..., :3] = np.minimum(out[..., :3], out[..., 3:4])
    return out


def nine(img, border, w, h):
    """9-slice of a straight image (border l, b, r, t in sprite pixels, Unity order) at w x h px, corners scaled by S."""
    W, H = img.size
    l, b, r, t = border
    pl, pr, pt, pb = [max(1, int(round(v * S))) for v in (l, r, t, b)]
    xs_src = (0, l, W - r, W)
    ys_src = (0, t, H - b, H)
    xs_dst = (0, pl, w - pr, w)
    ys_dst = (0, pt, h - pb, h)
    out = np.zeros((h, w, 4))
    for i in range(3):
        for j in range(3):
            sx0, sx1, sy0, sy1 = xs_src[j], xs_src[j + 1], ys_src[i], ys_src[i + 1]
            dx0, dx1, dy0, dy1 = xs_dst[j], xs_dst[j + 1], ys_dst[i], ys_dst[i + 1]
            if sx1 <= sx0 or sy1 <= sy0 or dx1 <= dx0 or dy1 <= dy0:
                continue
            out[dy0:dy1, dx0:dx1] = resample(img.crop((sx0, sy0, sx1, sy1)), dx1 - dx0, dy1 - dy0)
    return out


def to_u32(p):
    """premultiplied float (h, w, 4) -> u32 0xAABBGGRR words."""
    q = np.clip(np.round(p * 255.0), 0, 255).astype(np.uint32)
    return q[..., 0] | (q[..., 1] << 8) | (q[..., 2] << 16) | (q[..., 3] << 24)


def to_565(p):
    q = np.clip(np.round(p[..., :3] * 255.0), 0, 255).astype(np.uint32)
    return ((q[..., 0] * 31 + 127) // 255) << 11 | ((q[..., 1] * 63 + 127) // 255) << 5 | ((q[..., 2] * 31 + 127) // 255)


class Pak:
    FMT_RGBA, FMT_A8, FMT_565 = 0, 1, 2

    def __init__(self):
        self.sprites = []
        self.ids = {}
        self.fonts = []
        self.nine = {}

    def add(self, name, p, ox=0, oy=0, fmt=0):
        h, w = p.shape[:2]
        if fmt == self.FMT_RGBA:
            data = to_u32(p).astype("<u4").tobytes()
        elif fmt == self.FMT_A8:
            data = np.clip(np.round(p[..., 3] * 255), 0, 255).astype(np.uint8).tobytes()
        else:
            data = to_565(p).astype("<u2").tobytes()
        self.ids[name] = len(self.sprites)
        self.sprites.append((name, fmt, w, h, ox, oy, data, p))
        return self.ids[name]

    def add_font(self, name, font, chars):
        glyphs = []
        asc, desc = font.getmetrics()
        for ch in sorted(set(chars)):
            if ch in "\r\n\0":
                continue
            bbox = font.getbbox(ch)
            adv = int(round(font.getlength(ch)))
            if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
                glyphs.append((ord(ch), 0, 0, 0, 0, adv, b""))
                continue
            w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
            im = Image.new("L", (w, h), 0)
            ImageDraw.Draw(im).text((-bbox[0], -bbox[1]), ch, font=font, fill=255)
            glyphs.append((ord(ch), bbox[0], bbox[1], w, h, adv, np.asarray(im, dtype=np.uint8).tobytes()))
        self.fonts.append((name, asc + desc, asc, glyphs, font))
        return len(self.fonts) - 1

    def write(self, path):
        n, m = len(self.sprites), len(self.fonts)
        off = 24 + 16 * n + 8 * m
        gtab = []
        for f in self.fonts:
            gtab.append(off)
            off += 16 * len(f[3])
        data = bytearray()
        base = off
        spr = bytearray()
        for name, fmt, w, h, ox, oy, b, _ in self.sprites:
            while (base + len(data)) % 4:
                data.append(0)
            spr += struct.pack("<HHhhIB3x", w, h, ox, oy, base + len(data), fmt)
            data += b
        ftab = bytearray()
        gbytes = bytearray()
        for (name, lh, asc, glyphs, _), gt in zip(self.fonts, gtab):
            ftab += struct.pack("<HBBI", len(glyphs), lh, asc, gt)
            for cp, gx, gy, w, h, adv, b in glyphs:
                gbytes += struct.pack("<IbbBBB3xI", cp, gx, gy, w, h, adv, base + len(data))
                data += b
        hdr = struct.pack("<4sHHHHIII", b"CMPK", 1, n, m, 0, 24, 24 + 16 * n, len(data))
        blob = hdr + spr + ftab + gbytes + data
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(blob)
        return len(blob)


class Builder:
    def __init__(self):
        self.env = eu.Env()
        self.pak = Pak()
        self.cache = {}

    def img(self, name):
        if name not in self.cache:
            refs = eu.sprite_by_name(self.env, name)
            if not refs:
                raise KeyError("sprite %s not in the client" % name)
            self.cache[name] = eu.sprite_rgba(self.env, refs[0])
        return self.cache[name]

    def border(self, name):
        refs = eu.sprite_by_name(self.env, name)
        b = self.env.objects(refs[0][0])[refs[0][1]].read().m_Border
        return (b.X, b.Y, b.Z, b.W)

    def units(self, name, uw, uh, sname=None, centre=True):
        """sprite drawn in a uw x uh unit rect."""
        w, h = int(round(uw * S)), int(round(uh * S))
        p = resample(self.img(name), w, h)
        ox, oy = (-(w // 2), -(h // 2)) if centre else (0, 0)
        return self.pak.add(sname or name, p, ox, oy)

    def native(self, name, scale=1.0, sname=None, centre=True):
        im = self.img(name)
        return self.units(name, im.width * scale, im.height * scale, sname, centre)


def clip_table(env, name, frames, fn):
    c = eu.clip_by_name(env, name)
    return [fn(dict(((h, prop), v) for h, cls, prop, v in c.sample(f / FPS))) for f in range(frames)], c


def build():
    b = Builder()
    pak = b.pak
    chars = open(CHARS, encoding="utf-8").read() + "0123456789+-/:% ×LRY▶目標残りターン"
    f10 = ImageFont.truetype(NOTO, 10)
    f10.set_variation_by_name("Bold")
    f13 = ImageFont.truetype(NOTO, 13)
    f13.set_variation_by_name("Bold")
    pak.add_font("F10", f10, chars)
    pak.add_font("F13", f13, "0123456789+目標")
    bg = b.img("common_bg")
    s = 320.0 / bg.width
    im = bg.resize((320, int(math.ceil(bg.height * s))), Image.LANCZOS)
    y0 = (im.height - 320) // 2
    p = premul(Image.alpha_composite(Image.new("RGBA", (320, 320), (255, 255, 255, 255)),
                                      im.crop((0, y0, 320, y0 + 320)).convert("RGBA")))
    pak.add("BG", p, 0, 0, Pak.FMT_565)
    for t in TYPES:
        for st, suf in (("N", ""), ("ON", "_on"), ("OFF", "_off")):
            b.units("btn_datecommand_" + t + suf, ICON, ICON, "BTN_%s_%s" % (t.upper(), st))
    b.units("datecommand_select_bg", 140, 321, "PILLAR", centre=False)
    b.units("btn_datecommand_nashi", 270, 73, "NASHI")
    im = b.img("datecommand_footer_bg")
    w, h = int(round(1280 * S)), int(round(176 * S))
    p = resample(im, w, h)
    x0 = (w - 320) // 2
    pak.add("FOOTER", p[:, x0:x0 + 320], -160, 0)
    b.units("bg_lovepoint", HDR_W, HDR_H, "HDR_BG")
    b.units("gauge_date_tension_bar", BAR_W, BAR_H, "HDR_BAR", centre=False)
    b.units("gauge_date_tension_line", LINE_W, LINE_H, "HDR_LINE", centre=False)
    b.units("gauge_date_goleline", 9, 38, "HDR_GOAL")
    b.units("gauge_date_qualify", 10, 40, "HDR_QUAL")
    b.native("ic_heartget_01", 1.0, "HEART_ON")
    b.native("ic_heartget_02", 1.0, "HEART_OFF")
    b.units("date_skinship_gauge_bg", 156, 156, "SK_BG")
    b.units("skinship_roll_effects_01", 113, 113, "SK_RING")
    b.units("skinship_fleme_up", 114, 115, "SK_UP")
    b.units("skinship_heart01", 40, 33, "SK_HEART")
    b.units("Date_heart", 122, 110, "SK_DATEHEART")
    b.units("ic_btnheart", 57, 68, "SK_BTNHEART")
    b.units("skinship_fleme_effects", 180, 180, "SK_GLOW")
    for name, sname in (("pop_up_contents_bg", "NINE_PANEL"), ("datecommand_select_frame", "NINE_SEL")):
        bd = b.border(name)
        im = b.img(name)
        cw, chh = int(round(im.width * S)) | 1, int(round(im.height * S)) | 1
        pak.add(sname, nine(im, bd, max(cw, 11), max(chh, 11)))
        pak.nine[sname] = int(round(bd[0] * S))
    for g in ("manaka", "rinko", "nene"):
        for r in (1, 2):
            b.units("thumbnail_bg_rarity%d_%s_s" % (r, g), 110, 110, "THUMB_%s_%d" % (g.upper(), r), centre=False)
    for t in TYPES:
        b.native("icon_datecommand_" + t, 0.75, "TICON_" + t.upper())
    for r in (2, 3, 4):
        b.units("thumbnail_ic_rarity%d_s" % r, 60, 60, "STARS_%d" % r)
    for k in (1, 2, 3, 4):
        b.units("icon_tension_0%d_noshadow" % k, 50, 50, "TENSION_%d" % k)
    HEART_STEPS = (0.3, 0.55, 0.8)
    for i, sc in enumerate(HEART_STEPS):
        b.units("icon_skinship_daiseikou_heart", 480 * sc, 424 * sc, "BIGHEART_%d" % i)
    b.units("text_date_result_title", 278, 67, "R_TITLE")
    for r, n in (("D", "result_rank_d_0706"), ("C", "result_rank_c_0706"), ("B", "result_rank_b_0706"),
                 ("A", "result_rank_a_0706"), ("S", "result_rank_s_0615")):
        b.units(n, 313, 208, "R_RANK_" + r)
    b.units("text_clear", 653 * 0.6, 173 * 0.6, "R_CLEAR")
    b.units("text_not_clear", 651 * 0.6, 101 * 0.6, "R_NOTCLEAR")
    for r in "dcbas":
        b.units("text_clear_" + r, 679 * 0.6, 68 * 0.6, "R_TEXT_" + r.upper())
    b.units("btn_kettei", 205, 101, "R_KETTEI")
    b.native("ic_lovepoint", 2.0, "ENTRY")

    env = b.env
    sel_root = eu.load_tree(env, "fbeffb9e858f66742898dac11acd2534")[0]
    paths = {}
    for p, n in eu.walk(sel_root):
        paths[p.split("/", 1)[1] if "/" in p else ""] = eu.crc(p.split("/", 1)[1] if "/" in p else "")
    h_local, h_bg, h_label = paths["Local_SRT"], paths["Local_SRT/ComandSelectBg_SRT/bg_img"], paths[
        "Local_SRT/Label_SRT"]

    def sel_fn(d):
        dy = d.get((h_local, "m_AnchoredPosition.y"), [0.0])[0]
        a = d.get((h_bg, "m_Color.a"), [0.0])[0] * 2.0
        la = d.get((h_label, "m_Alpha"), [0.0])[0]
        return (int(round(dy * S)), int(round(max(0, min(1, a)) * 255)), int(round(max(0, min(1, la)) * 255)))
    sel_on, c_on = clip_table(env, "date_selected_on", 15, sel_fn)
    sel_off, _ = clip_table(env, "date_selected_off", 15, sel_fn)
    decide, _ = clip_table(env, "date_decide", 30, sel_fn)
    hroot = eu.load_tree(env, "89233108dd9958f49ba7739fbd776c31")[0]
    h_heart = eu.crc("icon_heart_daiseikou")

    def heart_fn(d):
        sc = d.get((h_heart, "scale"), [1.0])[0]
        return min(range(len(HEART_STEPS)), key=lambda i: abs(HEART_STEPS[i] - sc))
    big, _ = clip_table(env, "skinship_daiseikou_heart", 15, heart_fn)
    fill = [int(round(1000 * (1 - (1 - f / 23.0) ** 3))) for f in range(24)]
    anims = dict(kSelOn=sel_on, kSelOff=sel_off, kDecide=decide)
    return b, anims, big, fill, HEART_STEPS


def layout(W, H):
    """logical px positions (y down) of the static elements for a W x H screen."""
    Wu, Hu = W / S, H / S
    cx = Wu / 2.0

    def px(ux, uy):
        return int(round(ux * S)), int(round(H - uy * S))
    L = {}
    top = Hu
    L["hdr"] = px(cx + HDR_CX, top + HDR_CY)
    L["bar"] = px(cx + BAR_X, top + HDR_CY + BAR_H / 2.0)
    L["bar_w"] = int(round(BAR_W * S))
    L["line"] = px(cx + BAR_X + LINE_DX, top + HDR_CY + LINE_H / 2.0)
    L["value"] = px(cx + VALUE_RIGHT, top + HDR_CY)
    L["hearts_y"] = px(0, top + HDR_CY - 32)[1]
    L["skin"] = px(cx + SKIN_X, top + SKIN_Y)
    L["nodes"] = [px(cx + NODE_DX[i], COMMANDS_Y + NODE_DY[i]) for i in range(5)]
    L["label_dy"] = int(round(-LABEL_DY * S))
    L["pillar_dy"] = int(round(-(PILLAR_Y + 321 * (1 - 0.77)) * S))
    L["nashi"] = px(cx, NASHI_Y)
    L["footer_y"] = H - int(round(176 * S))
    L["bg"] = ((W - 320) // 2, (H - 320) // 2)
    hdr_bottom = H - int(round((top + HDR_CY - HDR_H / 2.0) * S))
    if H > W:
        L["info"] = (20, hdr_bottom + 6)
        L["chips"] = [(20, hdr_bottom + 24), (20, hdr_bottom + 74)]
        L["chip"] = "BOOK"
    else:
        L["info"] = (W // 2 - 148, hdr_bottom + 4)
        L["chips"] = [(W // 2 - 152, hdr_bottom + 20), (W // 2 + 4, hdr_bottom + 20)]
        L["chip"] = "LAND"
    return L


class Canvas:
    """mirror of the plugin's drawing (blit.cpp): premultiplied 'over' at whole pixels."""

    def __init__(self, W, H, pak):
        self.W, self.H, self.pak = W, H, pak
        self.a = np.zeros((H, W, 4))
        self.a[..., 3] = 1.0

    def spr(self, name, x, y, alpha=255, clip_w=None, tint=None):
        i = self.pak.ids[name]
        _, fmt, w, h, ox, oy, _, p = self.pak.sprites[i]
        x0, y0 = x + ox, y + oy
        src = p.copy()
        if fmt == Pak.FMT_565:
            src[..., 3] = 1.0
        if tint is not None and fmt == Pak.FMT_A8:
            src = np.zeros_like(p)
            src[..., 3] = p[..., 3]
            for c in range(3):
                src[..., c] = p[..., 3] * tint[c] / 255.0
        if clip_w is not None:
            src = src[:, :max(0, clip_w)]
            w = src.shape[1]
        src = src * (alpha / 255.0)
        self._over(src, x0, y0)

    def nine(self, name, x, y, w, h, alpha=255):
        """9-slice at any size: corners 1:1, the middle row / column repeated (blit.cpp Nine)."""
        i = self.pak.ids[name]
        p = self.pak.sprites[i][7]
        c = self.pak.nine[name]
        sh, sw = p.shape[:2]
        out = np.zeros((h, w, 4))
        mx, my = sw // 2, sh // 2
        cols = [min(u, c) if u < c else (sw - (w - u) if u >= w - c else mx) for u in range(w)]
        rows = [min(v, c) if v < c else (sh - (h - v) if v >= h - c else my) for v in range(h)]
        out = p[np.array(rows)][:, np.array(cols)]
        self._over(out * (alpha / 255.0), x, y)

    def _over(self, src, x0, y0):
        h, w = src.shape[:2]
        xa, ya = max(0, x0), max(0, y0)
        xb, yb = min(self.W, x0 + w), min(self.H, y0 + h)
        if xa >= xb or ya >= yb:
            return
        s = src[ya - y0:yb - y0, xa - x0:xb - x0]
        d = self.a[ya:yb, xa:xb]
        self.a[ya:yb, xa:xb] = s + d * (1 - s[..., 3:4])

    def text(self, font_i, s, x, y, color, align=0, outline=None):
        """align 0 left, 1 centre, 2 right."""
        name, lh, asc, glyphs, font = self.pak.fonts[font_i]
        g = {cp: (gx, gy, w, hh, adv, b) for cp, gx, gy, w, hh, adv, b in glyphs}
        width = sum(g.get(ord(ch), (0, 0, 0, 0, 0, b""))[4] for ch in s)
        if align == 1:
            x -= width // 2
        elif align == 2:
            x -= width
        for ox, oy, col in ([(dx, dy, outline) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
                            if outline else []) + [(0, 0, color)]:
            cx = x
            for ch in s:
                e = g.get(ord(ch))
                if not e:
                    continue
                gx, gy, w, hh, adv, bts = e
                if w:
                    m = np.frombuffer(bts, dtype=np.uint8).reshape(hh, w) / 255.0
                    src = np.zeros((hh, w, 4))
                    src[..., 3] = m
                    for c in range(3):
                        src[..., c] = m * col[c] / 255.0
                    self._over(src, cx + gx + ox, y + gy + oy)
                cx += adv
        return width

    def save(self, path):
        rgb = np.clip(np.round(self.a[..., :3] * 255), 0, 255).astype(np.uint8)
        im = Image.fromarray(rgb, "RGB")
        im.save(path + "_1x.png")
        im.resize((self.W * 3, self.H * 3), Image.NEAREST).save(path + "_3x.png")


PINK = (232, 56, 128)
DARK = (60, 52, 64)
WHITE = (255, 255, 255)


def draw_header(cv, L, lp, target=250, gain_from=None, chances=0, used=0, frac=None):
    cv.spr("HDR_BG", *L["hdr"])
    bx, by = L["bar"]
    w = L["bar_w"] * min(lp, 1000) // 1000 if frac is None else frac
    cv.spr("HDR_BAR", bx, by, clip_w=w)
    cv.spr("HDR_LINE", *L["line"])
    for i, br in enumerate((250, 500, 750)):
        x = bx + L["bar_w"] * br // 1000
        cv.spr("HDR_QUAL", x, by + 4)
        cv.spr("HEART_ON" if lp >= br else "HEART_OFF", x, L["hearts_y"])
    cv.spr("HDR_GOAL", bx + L["bar_w"] * target // 1000, by + 4)
    vx, vy = L["value"]
    cv.text(1, str(lp), vx, vy - 8, PINK, align=2, outline=WHITE)


def draw_skin(cv, L, avail):
    x, y = L["skin"]
    if avail:
        cv.spr("SK_GLOW", x, y, 160)
        cv.spr("SK_DATEHEART", x, y)
        cv.spr("SK_BTNHEART", x, y - 10)
        cv.text(0, str(avail), x + 14, y + 4, WHITE, align=1, outline=PINK)
    else:
        cv.spr("SK_BG", x, y)
        cv.spr("SK_UP", x, y)
        cv.spr("SK_HEART", x, y)


def draw_nodes(cv, L, sel=-1, sel_frame=None, disabled=(), anim=None):
    for i, t in enumerate(TYPES):
        x, y = L["nodes"][i]
        dy, pa, la = 0, 0, 0
        if i == sel:
            dy, pa, la = anim[sel_frame] if anim else (0, 0, 0)
            cv.spr("PILLAR", x - 22, y + L["pillar_dy"] - dy, pa)
    for i, t in enumerate(TYPES):
        x, y = L["nodes"][i]
        dy = anim[sel_frame][0] if (i == sel and anim) else 0
        st = "OFF" if i in disabled else ("ON" if i == sel else "N")
        cv.spr("BTN_%s_%s" % (t.upper(), st), x, y - dy)
        cv.text(0, TYPE_JP[i], x, y - dy + L["label_dy"] - 6, (150, 150, 150) if i in disabled else DARK, align=1)


def draw_chips(cv, L, cards, sel=None):
    for k, (title, cmd, stars, rate_icon, girl, rarity, t) in enumerate(cards):
        x, y = L["chips"][k]
        cw = 200 if L["chip"] == "BOOK" else 148
        cv.nine("NINE_PANEL", x, y, cw, 44)
        if sel == k:
            cv.nine("NINE_SEL", x - 3, y - 3, cw + 6, 50)
        cv.spr("THUMB_%s_%d" % (girl.upper(), 1 if rarity <= 2 else 2), x + 4, y + 4)
        cv.spr("TICON_" + TYPES[t - 1].upper(), x + 22, y + 22)
        tx = x + 44
        cv.text(0, title, tx, y + 5, DARK)
        cv.text(0, cmd, tx, y + 22, PINK)
        cv.spr("STARS_%d" % stars, x + (L["chip"] == "BOOK" and 176 or 126), y + 13)
        cv.spr("TENSION_%d" % rate_icon, x + (L["chip"] == "BOOK" and 182 or 132), y + 31)


def screen_command(pak, gname, W, H, state, anims):
    L = layout(W, H)
    cv = Canvas(W, H, pak)
    cv.spr("BG", *L["bg"])
    cv.spr("FOOTER", W // 2, L["footer_y"])
    draw_header(cv, L, state["lp"])
    draw_skin(cv, L, state.get("chances", 0))
    ix, iy = L["info"]
    cv.text(0, "残りターン %d  目標 250" % state["turns"], ix, iy, DARK)
    draw_nodes(cv, L, state.get("sel", -1), state.get("frame", 14), state.get("disabled", ()),
               anims.get(state.get("anim", "kSelOn")))
    if state.get("cards"):
        draw_chips(cv, L, state["cards"], state.get("chip"))
    nx, ny = L["nashi"]
    cv.spr("NASHI", nx, ny)
    cv.text(0, "何もしない", nx + 6, ny - 6, DARK, align=1)
    return cv, L


def screen_overlay(pak, W, H, lp_from, lp_to, f, fill, big_tab, chance):
    """the live band above the message window (the plugin draws it over the game)."""
    L = layout(W, H)
    cv = Canvas(W, H, pak)
    cv.a[..., :3] = 0.35
    band_top = H - 90 - 2 - 40
    Lb = dict(L)
    dy = band_top - (L["hdr"][1] - 12)
    for k in ("hdr", "bar", "line", "value"):
        Lb[k] = (L[k][0], L[k][1] + dy)
    Lb["hearts_y"] = L["hearts_y"] + dy
    t = fill[min(f, len(fill) - 1)]
    lp = lp_from + (lp_to - lp_from) * t // 1000
    draw_header(cv, Lb, lp)
    if chance and f < len(big_tab):
        cv.spr("BIGHEART_%d" % big_tab[f], W // 2, band_top - 50)
    return cv


def screen_result(pak, gname, W, H, rank, lp, rewards):
    cv = Canvas(W, H, pak)
    cv.spr("BG", (W - 320) // 2, (H - 320) // 2)
    if H > W:
        cv.spr("R_TITLE", W // 2, 18)
        cv.nine("NINE_PANEL", W // 2 - 112, 34, 224, 190)
        cv.spr("R_RANK_" + "DCBAS"[rank], W // 2, 76)
        cv.spr("R_CLEAR" if rank else "R_NOTCLEAR", W // 2, 140)
        cv.spr("R_TEXT_" + "DCBAS"[rank], W // 2, 166)
        cv.text(1, "%d" % lp, W // 2, 182, PINK, align=1, outline=WHITE)
        cv.text(0, "気持ち +%d   ポイント +%d" % rewards, W // 2, 206, DARK, align=1)
        cv.spr("R_KETTEI", W // 2, 270)
    else:
        cv.spr("R_TITLE", W // 2, 14)
        cv.nine("NINE_PANEL", W // 2 - 150, 28, 300, 120)
        cv.spr("R_RANK_" + "DCBAS"[rank], W // 2 - 80, 86)
        cv.spr("R_CLEAR" if rank else "R_NOTCLEAR", W // 2 + 60, 60)
        cv.spr("R_TEXT_" + "DCBAS"[rank], W // 2 + 60, 88)
        cv.text(1, "%d" % lp, W // 2 + 60, 100, PINK, align=1, outline=WHITE)
        cv.text(0, "気持ち +%d   ポイント +%d" % rewards, W // 2 + 60, 124, DARK, align=1)
        cv.spr("R_KETTEI", W // 2, 200)
    return cv


def write_inc(pak, anims, big, fill, heart_steps):
    L = ["// Generated by plugin/tools/gen/gen_comm_ui.py - do not edit.",
         "// Sprite ids of sdmc:/lpdlc/ui/comm.pak, layout for both grips, animation tables.", ""]
    L.append("enum CommSprite : u16 {")
    for i, s in enumerate(pak.sprites):
        L.append("    SPR_%s = %d," % (s[0], i))
    L.append("    SPR_COUNT = %d};" % len(pak.sprites))
    L.append("constexpr u32 COMM_PAK_SPRITES = %d;" % len(pak.sprites))
    for k, v in pak.nine.items():
        L.append("constexpr int %s_BORDER = %d;   // 9-slice corner size in px" % (k, v))
    L.append("enum CommFont : u8 { FONT_10 = 0, FONT_13 = 1 };")
    L.append("struct CommLayout { s16 hdrX, hdrY, barX, barY, barW, lineX, lineY, valueX, valueY, heartsY, skinX, skinY;"
             " s16 nodeX[5], nodeY[5]; s16 labelDy, pillarDy, nashiX, nashiY, footerY, infoX, infoY; s16 chipX[2], chipY[2];"
             " u8 chipBook; s16 bgX, bgY; };")
    rows = []
    for gname, W, H in GRIPS:
        Ly = layout(W, H)
        rows.append("{%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,{%s},{%s},%d,%d,%d,%d,%d,%d,%d,{%s},{%s},%d" % (
            Ly["hdr"][0], Ly["hdr"][1], Ly["bar"][0], Ly["bar"][1], Ly["bar_w"], Ly["line"][0], Ly["line"][1],
            Ly["value"][0], Ly["value"][1], Ly["hearts_y"], Ly["skin"][0], Ly["skin"][1],
            ",".join(str(n[0]) for n in Ly["nodes"]), ",".join(str(n[1]) for n in Ly["nodes"]),
            Ly["label_dy"], Ly["pillar_dy"], Ly["nashi"][0], Ly["nashi"][1], Ly["footer_y"], Ly["info"][0],
            Ly["info"][1], ",".join(str(c[0]) for c in Ly["chips"]), ",".join(str(c[1]) for c in Ly["chips"]),
            1 if Ly["chip"] == "BOOK" else 0) + ",%d,%d}" % Ly["bg"])
    L.append("const CommLayout kLayout[2] = {\n    %s};   // 0 book grip (240 x 320), 1 landscape (320 x 240)"
             % ",\n    ".join(rows))
    L.append("struct CommSelFrame { s8 dy; u8 pillar, label; };")
    for k, tab in anims.items():
        L.append("const CommSelFrame %s[%d] = {%s};" % (k, len(tab), ",".join("{%d,%d,%d}" % f for f in tab)))
    L.append("const u8 kBigHeart[%d] = {%s};   // BIGHEART_n per frame (scales %s)" % (
        len(big), ",".join(map(str, big)), "/".join("%.1f" % s for s in heart_steps)))
    L.append("const u16 kFill[%d] = {%s};      // gauge fill progress per mille" % (len(fill), ",".join(map(str, fill))))
    os.makedirs(os.path.dirname(INC), exist_ok=True)
    open(INC, "w", encoding="utf-8").write("\n".join(L) + "\n")


def previews(pak, anims, big, fill):
    os.makedirs(PREVIEW, exist_ok=True)
    cards = [("ちょっと一息", "頭にタッチする", 2, 3, "rinko", 2, 4), ("ひなたぼっこ", "頬にタッチする", 3, 2, "rinko", 3, 4)]
    made = []
    for gname, W, H in GRIPS:
        st = dict(lp=160, turns=4)
        cv, _ = screen_command(pak, gname, W, H, st, anims)
        cv.save(os.path.join(PREVIEW, "comm_%s_idle" % gname))
        made.append("comm_%s_idle" % gname)
        for f in (0, 4, 8, 14):
            cv, _ = screen_command(pak, gname, W, H, dict(st, sel=3, frame=f, anim="kSelOn"), anims)
            cv.save(os.path.join(PREVIEW, "comm_%s_select_f%02d" % (gname, f)))
        cv, _ = screen_command(pak, gname, W, H, dict(st, sel=3, frame=14, cards=cards, chip=0, disabled=(1,)), anims)
        cv.save(os.path.join(PREVIEW, "comm_%s_cards" % gname))
        cv, _ = screen_command(pak, gname, W, H, dict(lp=520, turns=2, chances=2, sel=4, frame=14), anims)
        cv.save(os.path.join(PREVIEW, "comm_%s_skinship" % gname))
        for f in (0, 8, 16, 29):
            cv, _ = screen_command(pak, gname, W, H, dict(st, sel=3, frame=f, anim="kDecide"), anims)
            cv.save(os.path.join(PREVIEW, "comm_%s_decide_f%02d" % (gname, f)))
        for f in (0, 6, 12, 23, 29):
            cv = screen_overlay(pak, W, H, 160, 232, f, fill, big, chance=False)
            cv.save(os.path.join(PREVIEW, "comm_%s_gauge_f%02d" % (gname, f)))
        for f in (0, 4, 8, 14):
            cv = screen_overlay(pak, W, H, 230, 276, f, fill, big, chance=True)
            cv.save(os.path.join(PREVIEW, "comm_%s_chance_f%02d" % (gname, f)))
        for rank, lp in ((0, 180), (2, 430), (4, 790)):
            cv = screen_result(pak, gname, W, H, rank, lp, (5, 8))
            cv.save(os.path.join(PREVIEW, "comm_%s_result_%s" % (gname, "DCBAS"[rank])))
    names = sorted(f for f in os.listdir(PREVIEW) if f.startswith("comm_") and f.endswith("_1x.png"))
    ims = [Image.open(os.path.join(PREVIEW, n)) for n in names]
    cols = 8
    cw, ch = 330, 340
    sheet = Image.new("RGB", (cols * cw, ((len(ims) + cols - 1) // cols) * ch), (40, 40, 48))
    d = ImageDraw.Draw(sheet)
    for i, (n, im) in enumerate(zip(names, ims)):
        x, y = (i % cols) * cw, (i // cols) * ch
        sheet.paste(im, (x + 5, y + 5))
        d.text((x + 5, y + ch - 16), n[5:-7], fill=(255, 255, 255))
    sheet.save(os.path.join(PREVIEW, "comm_sheet.png"))
    return names


def write_entry(pak):
    """the entry hint on the real-time screen lives in the plugin itself: ic_lovepoint and an 'L+R+Y' label, comm_entry.inc."""
    _, fmt, w, h, ox, oy, data, p = pak.sprites[pak.ids["ENTRY"]]
    words = to_u32(p).flatten()
    f = ImageFont.truetype(NOTO, 10)
    f.set_variation_by_name("Bold")
    txt = "L+R+Y"
    bb = f.getbbox(txt)
    im = Image.new("L", (bb[2] - bb[0] + 2, bb[3] - bb[1] + 2), 0)
    ImageDraw.Draw(im).text((1 - bb[0], 1 - bb[1]), txt, font=f, fill=255)
    m = np.asarray(im, dtype=np.uint8)
    L = ["// Generated by plugin/tools/gen/gen_comm_ui.py - do not edit.",
         "constexpr u16 ENTRY_W = %d, ENTRY_H = %d;" % (w, h),
         "const u32 kEntryRgba[%d] = {%s};" % (len(words), ",".join("0x%08x" % x for x in words)),
         "constexpr u16 ENTRY_LABEL_W = %d, ENTRY_LABEL_H = %d;" % (m.shape[1], m.shape[0]),
         "const u8 kEntryLabel[%d] = {%s};" % (m.size, ",".join(str(x) for x in m.flatten()))]
    glyphs, blob = [], []
    asc, _ = f.getmetrics()
    for cp in range(0x20, 0x7f):
        ch = chr(cp)
        adv = int(round(f.getlength(ch)))
        bb = f.getbbox(ch)
        if bb[2] <= bb[0] or bb[3] <= bb[1]:
            glyphs.append((0, 0, 0, 0, adv, len(blob)))
            continue
        gw, gh = bb[2] - bb[0], bb[3] - bb[1]
        gi = Image.new("L", (gw, gh), 0)
        ImageDraw.Draw(gi).text((-bb[0], -bb[1]), ch, font=f, fill=255)
        glyphs.append((bb[0], bb[1], gw, gh, adv, len(blob)))
        blob += list(np.asarray(gi, dtype=np.uint8).flatten())
    L.append("struct AsciiGlyph { s8 x, y; u8 w, h, adv; u16 off; };")
    L.append("const AsciiGlyph kAscii[95] = {%s};" % ",".join("{%d,%d,%d,%d,%d,%d}" % g for g in glyphs))
    L.append("const u8 kAsciiBits[%d] = {%s};" % (len(blob), ",".join(map(str, blob))))
    L.append("constexpr int ASCII_LINE = %d;" % (asc + 4))
    open(os.path.join(os.path.dirname(INC), "comm_entry.inc"), "w", encoding="utf-8").write("\n".join(L) + "\n")


def main():
    b, anims, big, fill, steps = build()
    write_entry(b.pak)
    size = b.pak.write(PAK)
    write_inc(b.pak, anims, big, fill, steps)
    names = previews(b.pak, anims, big, fill) if dev_checks.on() else []
    by = {}
    for s in b.pak.sprites:
        by[s[1]] = by.get(s[1], 0) + len(s[6])
    print("%s: %d bytes (%d sprites: RGBA8 %d, A8 %d, RGB565 %d bytes; %d fonts, %d glyphs)" % (
        PAK, size, len(b.pak.sprites), by.get(0, 0), by.get(1, 0), by.get(2, 0), len(b.pak.fonts),
        sum(len(f[3]) for f in b.pak.fonts)))
    print("%s; %d previews in %s" % (INC, len(names), PREVIEW))
    if size > 1 << 20:
        raise SystemExit("UI pack over 1 MB")


if __name__ == "__main__":
    main()
