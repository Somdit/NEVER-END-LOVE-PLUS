# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Bakes the fashion shop's screens."""
import hashlib
import os
import pickle
import struct
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import fashion_mock as fm
import growth_mock as gm
import gen_cards_ui as gc

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
CACHE = fm.WORK + "/gen_cache"
NEW_MOCK = fm.WORK + "/mock3"
WP = local_paths.WP
OUT_BIN = os.path.join(WP, "ui", "fashion.bin")
OUT_INC = os.path.join(WP, "gen", "fashion_ui.inc")
S = fm.S
BW, BH, TW, TH = fm.BW, fm.BH, fm.TW, fm.TH
TOL = 2.0 / 255
TOL_LIST = 4
TICKET_MAX = 300
BRANDS = ("sweety", "cajumo", "coolear", "toybox", "drim")
GIRLS = 3
ITEMS = [c for g in range(GIRLS) for c in fm.goods_of(g)]
ITEMS.sort(key=list(fm.ITEMS).index)
PART, GIRL = fm.GOODS_PART, fm.GOODS_GIRL
TABS = 4


def goods_of(g, b, tab):
    """girl g's goods in brand b's tab (0 all, 1 total, 2 tops), in ITEMS order."""
    return [c for c in ITEMS if GIRL[c] == g and fm.ITEMS[c][1] == b and (tab == 0 or fm.ITEMS[c][2] == tab)]


PAGES = [b for b in BRANDS if b in fm.BRAND_TEXT and any(goods_of(g, b, 0) for g in range(GIRLS))]
LISTS = [(g, b, tab) for g in range(GIRLS) for b in PAGES if goods_of(g, b, 0) for tab in range(TABS)]
ROWS = max(len(goods_of(g, b, tab)) for g, b, tab in LISTS)
PRICE_ITEM = ITEMS[0]
T0 = fm.TICKETS
assert len(ITEMS) <= 32, "fashion_ui.cpp g_visitNew holds a bit per item"
assert all(fm.ITEMS[c][3] < 256 for c in ITEMS), "FsItem.price is a u8"


def first_girl(b):
    """the first girl with goods in brand b (its page's renders where the list does not matter)."""
    return next(g for g in range(GIRLS) if goods_of(g, b, 0))


def cached(key, fn):
    prices = tuple(sorted((c, it[3]) for c, it in fm.ITEMS.items()))
    path = os.path.join(CACHE, hashlib.sha1(repr((key, prices)).encode()).hexdigest()[:20] + ".pkl")
    if os.path.exists(path):
        return pickle.load(open(path, "rb"))
    v = fn()
    os.makedirs(CACHE, exist_ok=True)
    pickle.dump(v, open(path, "wb"), protocol=4)
    return v


def q8(a):
    """float premultiplied -> uint8 RGBA (the PNG / framebuffer quantization of opaque pixels)."""
    return np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)


def top_render(tickets, new, focus):
    """the top page with the NEW tags of `new`, the focus frame on `focus` (None: no frame)."""
    return cached(("top2", tickets, tuple(new), focus),
                  lambda: fm.top_page(tickets=tickets, new_brands=tuple(new), focus=focus))


def brand_render(g, b, owned, tickets, tab, focus, scroll):
    """girl g's page of brand b."""
    def run():
        cv, goods = fm.brand_page(b, set(owned), tickets, tab=tab, focus=focus, scroll=scroll, focus_button=True,
                                  girl=g)
        img, r = fm.draw("level96", fm.S96, "BackgroundCanvas", fm.BRANDS[b]["bg"], cv,
                         rects=["List%d/ScrollView/ViewPort" % (tab + 1)] +
                               ["Toggle%d" % (k + 1) for k in range(TABS)] + ["PurchaseButton"])
        rr = {k: (v.x, v.y, v.w, v.h) for k, v in r.items()}
        return img, rr
    return cached(("brand2", b, tuple(goods_of(g, b, tab)), tuple(sorted(owned)), tickets, tab, focus,
                   round(scroll, 4)), run)


def layer_render(kind, code=None, tickets=T0, frame=0):
    def run():
        if kind == "confirm":
            d, h = fm.confirm_dialog(code, tickets)
            names = ["CancelButton", "DecideButton", "TicketAmountBefor", "TicketAmountAfter"]
        else:
            d, h = fm.present_dialog(code, frame)
            names = ["CloseButtonPosition"]
        total = h + gm.POP_EXTRA
        assert total <= gm.POP_MAX_TOTAL
        img, r = gm.render(gm.popup_holder(d, total), gm.CANVAS, rects=names)
        return img, {k: (v.x, v.y, v.w, v.h) for k, v in r.items()}
    return cached(("layer", kind, code, tickets, frame), run)


def bbox(mask):
    ys, xs = np.where(mask)
    if not len(xs):
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def diff_mask(a, b):
    return np.abs(q8(a).astype(int) - q8(b).astype(int)).max(-1) > 0


def diff(a, b):
    return bbox(diff_mask(a, b))


def overlap(a, b):
    return a and b and min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def rect_out(r):
    """a float px rect (x, y, w, h) rounded outwards -> [x0, y0, x1, y1]."""
    return [int(np.floor(r[0])), int(np.floor(r[1])), int(np.ceil(r[0] + r[2])), int(np.ceil(r[1] + r[3]))]


class Store:
    FMT_565, FMT_RGBA, FMT_A8 = 2, 0, 1

    def __init__(self):
        self.spr = []
        self.data = bytearray()
        self.index = {}

    def add(self, key, img, box, fmt=FMT_565):
        """the crop box [x0, y0, x1, y1] of the float render img."""
        x0, y0, x1, y1 = box
        p = img[y0:y1, x0:x1].copy()
        if fmt == self.FMT_565:
            assert (p[..., 3] > 0.999).all(), ("not opaque", key)
            b = to_565(p).astype("<u2").tobytes()
        elif fmt == self.FMT_A8:
            b = np.clip(np.round(p[..., 3] * 255.0), 0, 255).astype(np.uint8).tobytes()
        else:
            b = to_u32(p).astype("<u4").tobytes()
        h = hashlib.sha1(b + struct.pack("<4h", x0, y0, x1 - x0, fmt)).hexdigest()
        if h in self.index:
            sid = self.index[h]
        else:
            while len(self.data) % 4:
                self.data.append(0)
            sid = len(self.spr)
            self.spr.append((x0, y0, x1 - x0, y1 - y0, fmt, len(self.data), p))
            self.data += b
            self.index[h] = sid
        return sid

    def preview(self, sid):
        x, y, w, h, fmt, off, p = self.spr[sid]
        if fmt == self.FMT_565:
            return x, y, q565(p)
        return x, y, q8(p) / 255.0


def to_565(p):
    q = np.clip(np.round(p[..., :3] * 255.0), 0, 255).astype(np.uint32)
    return ((q[..., 0] * 31 + 127) // 255) << 11 | ((q[..., 1] * 63 + 127) // 255) << 5 | ((q[..., 2] * 31 + 127) // 255)


def to_u32(p):
    q = np.clip(np.round(p * 255.0), 0, 255).astype(np.uint32)
    return q[..., 0] | (q[..., 1] << 8) | (q[..., 2] << 16) | (q[..., 3] << 24)


def q565(p):
    """the 8-bit opaque pixels a crop stands for (the checks compare 8-bit; RGB565 is the framebuffer's)."""
    return np.concatenate([q8(p[..., :3]), np.full(p.shape[:2] + (1,), 255, np.uint8)], -1)


def clusters(region):
    """the brands whose regions overlap (NEW tags and focus frames reach the neighbours) in groups, each group's region the union of its members', the groups' regions disjoint."""
    groups = [[b] for b in BRANDS]
    while True:
        box = [None] * len(groups)
        for k, g in enumerate(groups):
            for b in g:
                box[k] = union(box[k], region[b])
        hit = [(i, j) for i in range(len(groups)) for j in range(i + 1, len(groups)) if overlap(box[i], box[j])]
        if not hit:
            return [(sorted(g, key=BRANDS.index), r) for g, r in zip(groups, box)]
        i, j = hit[0]
        groups[i] += groups.pop(j)


def top_state(g, nm, fi):
    """(new brands, focus) of state nm * (len(g) + 1) + fi of group g (fi == len(g): focus elsewhere)."""
    new = tuple(b for k, b in enumerate(g) if nm >> k & 1)
    focus = g[fi] if fi < len(g) else next(b for b in BRANDS if b not in g)
    return new, focus


def bake_top(st, log):
    others = {b: BRANDS[(i + 1) % 5] for i, b in enumerate(BRANDS)}
    base = top_render(T0, (), "cajumo")
    region, hit = {}, {}
    for i, b in enumerate(BRANDS):
        foc = top_render(T0, (), b)
        m = np.ones(foc.shape[:2], bool)
        for x in BRANDS:
            if x != b:
                m &= diff_mask(foc, top_render(T0, (), x))
        hit[b] = bbox(m)
        x1 = BRANDS[(i + 1) % 5]
        ref = top_render(T0, (), x1)
        region[b] = union(hit[b], diff(top_render(T0, (b,), x1), ref))
    groups = clusters(region)
    ids = dict(base=st.add("top_base", base, [0, 0, BW, BH]), groups=[])
    renders = []
    for g, box in groups:
        sids = []
        for nm in range(1 << len(g)):
            for fi in range(len(g) + 1):
                new, focus = top_state(g, nm, fi)
                img = top_render(T0, new, focus)
                renders.append((new, focus, img))
                sids.append(st.add(("top", tuple(g), nm, fi), img, box))
        ids["groups"].append((g, sids))
    fio = "SafeAreaPanel/Contents/FadeInObjects/"
    ids["tags"] = {}
    for b in BRANDS:
        def run(b=b):
            cv = fm.top_page(new_brands=(b,), focus=None, tree=True)
            isolate(cv, [cv.find(fio + "Shop%sButton/ButtonSize/ButtonImagePosition/NewIcon" % b.capitalize())])
            return tree_render(cv)[0]
        img = cached(("tile_tag", b), run)
        ids["tags"][b] = st.add(("tile_tag", b), img, bbox(img[..., 3] > 0.5 / 255), Store.FMT_RGBA)
    pill = None
    t_imgs = {}
    for t in range(TICKET_MAX + 1):
        t_imgs[t] = top_render(t, (), "cajumo")
        pill = union(pill, diff(t_imgs[t], t_imgs[0]))
    for g, box in groups:
        assert not overlap(pill, box)
    ids["pill"] = [st.add(("pill", t), t_imgs[t], pill) for t in range(TICKET_MAX + 1)]
    for new, focus, img in renders:
        check_exact("top %s %s" % (new, focus), compose_top(st, ids, new, focus, T0), img)
    for t in (0, 9, 24, 300):
        check_exact("top tickets %d" % t, compose_top(st, ids, (), "cajumo", t), t_imgs[t])
    check_exact("top mixed", compose_top(st, ids, ("cajumo", "drim"), "toybox", 16), top_render(16, ("cajumo", "drim"), "toybox"))
    log("top page: groups %s, digits %s" % (groups, pill))
    return ids, hit, pill


def compose_top(st, ids, new, focus, tickets):
    """as the plugin draws the top page: the base, each group's region in its state, the digits."""
    out = blit(None, st, ids["base"])
    for g, sids in ids["groups"]:
        nm = sum(1 << k for k, b in enumerate(g) if b in new)
        fi = g.index(focus) if focus in g else len(g)
        out = blit(out, st, sids[nm * (len(g) + 1) + fi])
    return blit(out, st, ids["pill"][tickets])


def blit(out, st, sid):
    x, y, p = st.preview(sid)
    if out is None:
        out = np.zeros((BH if p.shape[0] <= BH else p.shape[0], p.shape[1], 4), np.uint8)
    out = out.copy()
    out[y:y + p.shape[0], x:x + p.shape[1]] = p
    return out


def check_exact(name, ours, img):
    ref = q8(img)
    ref[..., 3] = 255
    d = np.abs(ours.astype(int) - ref.astype(int)).max()
    if d:
        Image.fromarray(np.concatenate([ours, ref], 1)).save(os.path.join(CACHE, "fail_%s.png" % name.replace(" ", "_")))
        raise SystemExit("FAIL %s: max diff %d" % (name, d))


isolate = gm.isolate


LIST = "SafeAreaPanel/Contents/MoveObjects/TabScrollView/Viewport/Content/List%d/ScrollView"


def page_tree(g, b, owned, tab, focus, scroll):
    cv, goods = fm.brand_page(b, set(owned), T0, tab=tab, focus=focus, scroll=scroll, focus_button=True, girl=g)
    sv = cv.find(LIST % (tab + 1))
    content = sv.find("ViewPort/Content")
    rows = content.children[len(content.children) - len(goods):]
    return cv, sv, rows


def tree_render(cv, rects=()):
    """the scene Canvas alone (no background), premultiplied RGBA, with px rects."""
    img, r = gm.render(cv, fm.CANVAS, rects=list(rects) or ["SafeAreaPanel"])
    return img, {k: (v.x, v.y, v.w, v.h) for k, v in r.items()}


def bake_brands(st, pill, log):
    g0 = first_girl(PAGES[0])
    cv, _g = fm.brand_page(PAGES[0], set(), T0, girl=g0)
    pad = cv.find(LIST % 1 + "/ViewPort/Content").layout_group["pad"]
    out = dict(goods={}, max100={})
    ids = dict(base={}, listbg={}, row={}, track={}, handle={})
    empty = {}
    for g, b, tab in LISTS:
        goods = goods_of(g, b, tab)
        out["goods"][(g, b, tab)] = goods

        def run(g=g, b=b, tab=tab):
            cv, sv, rows = page_tree(g, b, (), tab, -1, 0.0)
            for r in rows:
                r.active = False
            sv.find("ScrollbarRoot/Scrollbar").active = False
            img, r = fm.draw("level96", fm.S96, "BackgroundCanvas", fm.BRANDS[b]["bg"], cv,
                             rects=["List%d/ScrollView/ViewPort" % (tab + 1)] + ["Toggle%d" % (k + 1) for k in range(TABS)])
            return img, {k: (v.x, v.y, v.w, v.h) for k, v in r.items()}
        empty[(g, b, tab)] = cached(("brand_empty", b, len(goods) > 0, tab), run)
    base = {b: empty[(first_girl(b), b, 0)][0] for b in PAGES}
    rr0 = empty[(g0, PAGES[0], 0)][1]
    vpr = rr0["List1/ScrollView/ViewPort"]
    vp = rect_out(vpr)
    var = None
    for (g, b, tab), (img, rr) in empty.items():
        var = union(var, diff(img, base[b]))
    var = union(var, [vp[0], vp[1], min(BW, vp[2] + 4), vp[3]])
    assert not overlap(var, pill), (var, pill)
    for b in PAGES:
        ids["base"][b] = st.add(("bbase", b), base[b], [0, 0, BW, BH])
    for g, b, tab in LISTS:
        ids["listbg"][(g, b, tab)] = st.add(("listbg", b, tab, bool(out["goods"][(g, b, tab)])), empty[(g, b, tab)][0], var)
    row0 = vpr[1] + pad[2] * S
    pitch = 174.0 * S
    for g, b, tab in LISTS:
        for i, code in enumerate(out["goods"][(g, b, tab)]):
            shift = (i * int(round(pitch * 100)) + 50) // 100
            for state in range(4):
                if (code, i, state) in ids["row"]:
                    continue
                owned = (code,) if state == 1 else ()

                def run(g=g, b=b, tab=tab, i=i, owned=owned, state=state, shift=shift):
                    cv, sv, rows = page_tree(g, b, owned, tab, i if state == 2 else -1, shift / S)
                    if state == 3:
                        rows[i].find("BgImage/PurchaseButton/ButtonSize/ButtonImagePosition").active = False
                    rows[i].find("BgImage/New_effects").active = False
                    isolate(cv, [rows[i]])
                    return tree_render(cv)
                img, _r = cached(("row5", b, tab, code, i, state), run)
                full = np.zeros((BH + shift, BW, 4))
                full[shift:] = img
                box = bbox(full[..., 3] > 0.5 / 255)
                ids["row"][(code, i, state)] = st.add(("row", code, i, state), full, box, Store.FMT_RGBA)
    ids["rowtag"] = {}
    for i in range(ROWS):
        g, b, tab = next(k for k in LISTS if len(out["goods"][k]) > i)
        shift = (i * int(round(pitch * 100)) + 50) // 100

        def run(g=g, b=b, tab=tab, i=i, shift=shift):
            cv, sv, rows = page_tree(g, b, (), tab, -1, shift / S)
            tag = rows[i].find("BgImage/New_effects")
            tag.active = True
            isolate(cv, [tag])
            return tree_render(cv)[0]
        img = cached(("rowtag", b, tab, i), run)
        full = np.zeros((BH + shift, BW, 4))
        full[shift:] = img
        ids["rowtag"][i] = st.add(("rowtag", i), full, bbox(full[..., 3] > 0.5 / 255), Store.FMT_RGBA)
    for g, b, tab in LISTS:
        goods = out["goods"][(g, b, tab)]
        content_h = pad[2] + pad[3] + 174.0 * len(goods)
        mx = max(0.0, content_h - fm.VIEWPORT_H)
        out["max100"][(g, b, tab)] = int(round(mx * S * 100))
        out.setdefault("max100_f", {})[(g, b, tab)] = mx
        if not goods or mx <= 0.5:
            continue

        def part(which, scroll, g=g, b=b, tab=tab, goods=goods):
            def run():
                cv, sv, rows = page_tree(g, b, (), tab, -1, scroll)
                bar = sv.find("ScrollbarRoot/Scrollbar")
                h = bar.find("Sliding Area/Handle")
                if which == "track":
                    h.active = False
                    isolate(cv, [bar])
                else:
                    isolate(cv, [h])
                return tree_render(cv)
            return cached(("bar3", which, b, tuple(goods), tab, round(scroll, 3)), run)[0]
        tr = part("track", 0.0)
        ids["track"][(g, b, tab)] = st.add(("track", b, tab, len(goods)), tr, bbox(tr[..., 3] > 0.5 / 255), Store.FMT_RGBA)
        hs = []
        for px in range(int(np.ceil(mx * S)) + 1):
            h = part("handle", min(px / S, mx))
            hs.append(st.add(("handle", b, tab, len(goods), px), h, bbox(h[..., 3] > 0.5 / 255), Store.FMT_RGBA))
        ids["handle"][(g, b, tab)] = hs
    vp, cov = measure_clip(ids, out, st, vp, pitch)
    out.update(cov=cov, vp=vp, row0_100=int(round(row0 * 100)), pitch100=int(round(pitch * 100)), var=var,
               tabs=[rect_out(rr0["Toggle%d" % (k + 1)]) for k in range(TABS)])
    worst = 0
    for g, b, tab in LISTS:
        goods = out["goods"][(g, b, tab)]
        mx = out["max100"][(g, b, tab)] / 100.0 / S
        for scroll in ((0.0, int(mx * S) / S) if mx > 0.5 else (0.0,)):
            for f in ([-1] + list(range(len(goods)))):
                for owned in ((), tuple(goods[:1])):
                    if f >= 0 and goods[f] in owned:
                        continue
                    img, _ = brand_render(g, b, owned, T0, tab, f, scroll)
                    ours = compose_brand(st, ids, out, g, b, tab, scroll * S, set(owned), f, T0, None)
                    d = check_tol("brand %d %s %d %.0f %d %s" % (g, b, tab, scroll, f, owned), ours, img, TOL_LIST,
                                  (out["vp"][1], out["vp"][3] - 1))
                    worst = max(worst, d)
    assert EDGE_WORST[0] <= TOL_EDGE, EDGE_WORST
    log("brand pages: list area %s, viewport %s, max scroll px %s, layered vs renders max %d / 255 (the "
        "viewport's two edge px rows %d / 255)" % (var, out["vp"], {k: v / 100.0 for k, v in out["max100"].items() if v},
                                                   worst, EDGE_WORST[0]))
    return ids, out, var


def measure_clip(ids, out, st, vp, pitch):
    def crossing(k, scroll_px, lo, hi):
        """the row of list k whose sprite covers px rows lo .. hi - 1 at scroll_px, or None."""
        for i, code in enumerate(out["goods"][k]):
            y, h = st.spr[ids["row"][(code, i, 0)]][1], st.spr[ids["row"][(code, i, 0)]][3]
            if y - scroll_px <= lo and y - scroll_px + h >= hi:
                return i
        return None

    def share(k, scroll_px, i, rows, got):
        g, b, tab = k
        code = out["goods"][k][i]
        bg = q8(cached(("brand_empty", b, True, tab), None)[0]).astype(np.float64)
        ref = q8(brand_render(g, b, (), T0, tab, -1, scroll_px / S)[0]).astype(np.float64)
        x, y, w, h, fmt, off, p = st.spr[ids["row"][(code, i, 0)]]
        full = np.zeros((max(BH, y + h), BW, 4))
        full[y:y + h, x:x + w] = p
        full = np.roll(full, -scroll_px, axis=0)[:BH]
        un = full[..., :3] * 255.0 + bg[..., :3] * (1.0 - full[..., 3:4])
        for yy in rows:
            m = (np.abs(un[yy] - bg[yy, :, :3]).max(-1) > 60) & (full[yy, :, 3] > 0.99)
            if m.any():
                got.setdefault(yy, []).append(float(np.median(((ref[yy, :, :3] - bg[yy, :, :3]) /
                                                               (un[yy] - bg[yy, :, :3] + 1e-9))[m])))
    top, bot = {}, {}
    for k in LISTS:
        if out["max100_f"][k] <= 0.5:
            continue
        for sp in (0, int(round(out["max100_f"][k] * S))):
            for rows, got in ((range(vp[1] - 1, vp[1] + 3), top), (range(vp[3] - 3, vp[3] + 1), bot)):
                i = crossing(k, sp, rows[0], rows[-1] + 1)
                if i is not None:
                    share(k, sp, i, rows, got)
    cover = lambda got, yy: float(np.median(got[yy]))
    y0 = min(yy for yy in top if cover(top, yy) > 0.004)
    y1 = max(yy for yy in bot if cover(bot, yy) > 0.004) + 1
    return [vp[0], y0, vp[2], y1], (int(round(cover(top, y0) * 256)), int(round(cover(bot, y1 - 1) * 256)))


def compose_brand(st, ids, out, g, b, tab, scroll_px, owned, focus, tickets, pill_ids, new=None):
    """as the plugin draws girl g's brand page: the base, the list area, the rows clipped to the viewport at scroll_px, the scrollbar, the digits."""
    new = set(c for c in ITEMS if fm.ITEMS[c][5]) if new is None else new
    o = blit(None, st, ids["base"][b])
    o = blit(o, st, ids["listbg"][(g, b, tab)])
    vp = out["vp"]
    sp = int(round(scroll_px))
    goods = out["goods"][(g, b, tab)]
    for i, code in enumerate(goods):
        state = 1 if code in owned else 2 if i == focus else 0
        o = over(o, st, ids["row"][(code, i, state)], 0, -sp, [0, vp[1], BW, vp[3]], out["cov"])
    for i, code in enumerate(goods):
        if code in new and code not in owned:
            o = over(o, st, ids["rowtag"][i], 0, -sp, [0, vp[1], BW, vp[3]], out["cov"])
    if (g, b, tab) in ids["track"]:
        o = over(o, st, ids["track"][(g, b, tab)], 0, 0)
        hs = ids["handle"][(g, b, tab)]
        o = over(o, st, hs[min(max(sp, 0), len(hs) - 1)], 0, 0)
    if pill_ids is not None:
        o = blit(o, st, pill_ids[tickets])
    return o


EDGE_WORST = [0]
TOL_EDGE = 64


def over(o, st, sid, dx, dy, clip=None, cov=(256, 256)):
    """premultiplied RGBA sprite sid over the 8-bit page o at its place + (dx, dy), clipped to clip [x0, y0, x1, y1] whose first and last px rows are covered cov / 256 (a viewport at fractional px)."""
    x, y, w, h, fmt, off, p = st.spr[sid]
    x0, y0 = x + dx, y + dy
    c = clip or [0, 0, o.shape[1], o.shape[0]]
    ax0, ay0, ax1, ay1 = max(x0, c[0]), max(y0, c[1]), min(x0 + w, c[2]), min(y0 + h, c[3])
    o = o.copy()
    if ax1 <= ax0 or ay1 <= ay0:
        return o
    s = q8(p).astype(np.float64)[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] / 255.0
    if ay0 == c[1]:
        s[0] *= cov[0] / 256.0
    if ay1 == c[3]:
        s[-1] *= cov[1] / 256.0
    d = o[ay0:ay1, ax0:ax1].astype(np.float64) / 255.0
    r = s[..., :3] + d[..., :3] * (1.0 - s[..., 3:4])
    o[ay0:ay1, ax0:ax1, :3] = np.clip(np.round(r * 255.0), 0, 255).astype(np.uint8)
    return o


def check_tol(name, ours, img, tol, edge_rows=()):
    """max 8-bit difference."""
    ref = q8(img)
    dd = np.abs(ours[..., :3].astype(int) - ref[..., :3].astype(int)).max(-1)
    EDGE_WORST[0] = max(EDGE_WORST[0], int(dd[list(edge_rows)].max()) if edge_rows else 0)
    dd[list(edge_rows)] = 0
    d = int(dd.max())
    if d > tol:
        Image.fromarray(np.concatenate([ours, ref], 1)).save(os.path.join(CACHE, "fail_%s.png" % name.replace(" ", "_")))
        raise SystemExit("FAIL %s: max diff %d > %d" % (name, d, tol))
    return d


def face_of(st, faces, name, build, find, unders):
    cv = build()
    isolate(cv, [find(cv)])
    img = gm.render(cv, gm.CANVAS) if getattr(build, "layer", False) else tree_render(cv)[0]
    box = bbox(img[..., 3] > 0.5 / 255)
    faces[name] = dict(box=box, mask=st.add(("face", name), img, box, Store.FMT_A8), under={})
    region = [box[0], box[1], box[2], box[3] + 1]
    for page, (bld, draw) in unders.items():
        def run(bld=bld, draw=draw):
            t = bld()
            find(t).active = False
            return draw(t)
        full = cached(("under", name, page), run)
        opaque = (full[region[1]:region[3], region[0]:region[2], 3] > 0.999).all()
        faces[name]["under"][page] = st.add(("under", name, page), full, region,
                                            Store.FMT_565 if opaque else Store.FMT_RGBA)


def find_suffix(root, suffix):
    hits = [n for p, n in root.walk() if p.endswith(suffix)]
    assert hits, suffix
    return hits[0]


TOP_PAGE = "top2"


def page_tree_rows(cv):
    content = cv.find(LIST % 1 + "/ViewPort/Content")
    return [c for c in content.children if c.name == "SingleCostumeProductNode"]


def bake_faces(st):
    faces = {}
    fio = "SafeAreaPanel/Contents/FadeInObjects/"
    top_build = lambda: fm.top_page(new_brands=(), focus=None, tree=True)
    top_draw = lambda cv: fm.draw("level95", fm.S95, "BackGroundCanvas", None, cv)
    for b in BRANDS:
        tile = lambda cv, k=b.capitalize(): cv.find(fio + "Shop%sButton/ButtonSize/ButtonImagePosition" % k)
        face_of(st, faces, "tile_" + b, top_build, tile, {TOP_PAGE: (top_build, top_draw)})
    face_of(st, faces, "dress", top_build, lambda cv: find_suffix(cv, "DressButton/ButtonSize/ButtonImagePosition"),
            {TOP_PAGE: (top_build, top_draw)})
    pages = {b: ((lambda b=b: page_tree(first_girl(b), b, (), 0, -1, 0.0)[0]),
                 (lambda cv, b=b: fm.draw("level96", fm.S96, "BackgroundCanvas", fm.BRANDS[b]["bg"], cv)))
             for b in PAGES}
    first = lambda: page_tree(first_girl(PAGES[0]), PAGES[0], (), 0, -1, 0.0)[0]
    face_of(st, faces, "sorter", first, lambda cv: find_suffix(cv, "btn_sorter/ButtonSize/ButtonImagePosition"), pages)
    for k in range(TABS):
        face_of(st, faces, "tab%d" % k, first, lambda cv, k=k: find_suffix(cv, "Toggle%d/Background" % (k + 1)), pages)
    face_of(st, faces, "exchange", first,
            lambda cv: page_tree_rows(cv)[0].find("BgImage/PurchaseButton/ButtonSize/ButtonImagePosition"), {})
    for name, kind, slot in (("cancel", "confirm", "CancelButton"), ("decide", "confirm", "DecideButton"),
                             ("close", "present", "Footer/CloseButtonPosition")):
        def hold(kind=kind):
            d, h = fm.confirm_dialog(PRICE_ITEM, T0) if kind == "confirm" else fm.present_dialog(PRICE_ITEM)
            return gm.popup_holder(d, h + gm.POP_EXTRA)
        hold.layer = True
        find = lambda cv, slot=slot: next(n for p, n in find_suffix(cv, slot).walk() if n.name == "ButtonImagePosition")
        face_of(st, faces, name, hold, find, {"dialog": (hold, lambda cv: gm.render(cv, gm.CANVAS))})
    bw = int(round(65 * gc.BTN / 60.0))
    back = np.zeros((BH, BW, 4))
    gc.over(back, gc.scaled("btn_back", gc.BTN, bw), 6, gc.FOOT_Y + 1)
    box = bbox(back[..., 3] > 0.5 / 255)
    region = [box[0], box[1], box[2], box[3] + 1]
    faces["back"] = dict(box=box, mask=st.add(("face", "back"), back, box, Store.FMT_A8),
                         sprite=st.add(("back",), back, box, Store.FMT_RGBA), under={})
    keep = gm.small_back
    gm.small_back = lambda cv: cv
    try:
        for page, (bld, draw) in list(pages.items()) + [(TOP_PAGE, (top_build, top_draw))]:
            full = cached(("under", "back", page), lambda bld=bld, draw=draw: draw(bld()))
            faces["back"]["under"][page] = st.add(("under", "back", page), full, region, Store.FMT_565)
    finally:
        gm.small_back = keep
    return faces


DIM_A = 128


def bake_dialogs(st, log):
    win = None
    lay = {}
    TB = fm.TICKETS_BUY
    for c in ITEMS:
        lay[("confirm", c)] = layer_render("confirm", c, TB)
    msg = {c: fm.event_set(c) for c in ITEMS}
    first = {m: next(c for c in ITEMS if msg[c] == m) for m in sorted(set(msg.values()))}
    for m, c in first.items():
        for fr in (0, 1):
            lay[("present", m, fr)] = layer_render("present", c, T0, fr)
    for k, (img, rr) in lay.items():
        dim_px = np.abs(img - np.array([0, 0, 0, DIM_A / 255.0])).max(-1) > 1e-6
        win = union(win, bbox(dim_px))
    rr = lay[("confirm", PRICE_ITEM)][1]
    bef, aft = rect_out(rr["TicketAmountBefor"]), rect_out(rr["TicketAmountAfter"])
    ids = dict(confirm={c: st.add(("conf", c), lay[("confirm", c)][0], win, Store.FMT_RGBA) for c in ITEMS},
               present={c: [st.add(("pres", msg[c], fr), lay[("present", msg[c], fr)][0], win, Store.FMT_RGBA)
                            for fr in (0, 1)] for c in ITEMS},
               bef=[], aft=[])
    price = fm.ITEMS[PRICE_ITEM][3]
    aft_spr = {}
    for t in range(TICKET_MAX + 1):
        img, _ = layer_render("confirm", PRICE_ITEM, t)
        ids["bef"].append(st.add(("bef", t), img, bef))
        if t >= price:
            aft_spr[t - price] = st.add(("aft", t - price), img, aft)
    for v in range(TICKET_MAX - price + 1, TICKET_MAX + 1):
        img, _ = layer_render("confirm", PRICE_ITEM, v + price)
        aft_spr[v] = st.add(("aft", v), img, aft)
    ids["aft"] = [aft_spr[v] for v in range(TICKET_MAX + 1)]
    for c in ITEMS:
        img = lay[("confirm", c)][0]
        for bx, sid in ((bef, ids["bef"][TB]), (aft, ids["aft"][TB - fm.ITEMS[c][3]])):
            assert (q8(img[bx[1]:bx[3], bx[0]:bx[2]]) == st.preview(sid)[2]).all(), c
    hits = dict(cancel=rect_out(rr["CancelButton"]), decide=rect_out(rr["DecideButton"]),
                close=rect_out(lay[("present", msg[PRICE_ITEM], 0)][1]["CloseButtonPosition"]))
    assert all(rect_out(lay[("present", m, 0)][1]["CloseButtonPosition"]) == hits["close"] for m in first)
    log("dialogs: window %s, numbers %s %s, buttons %s" % (win, bef, aft, hits))
    return ids, win, hits


def compose_dialog(page, st, sid, extra=()):
    """the page dimmed (black DIM_A outside the window), the window layer over it, number crops."""
    o = page.astype(np.float64) / 255.0
    x, y, p = st.preview(sid)
    full = np.zeros_like(o)
    full[..., 3] = DIM_A / 255.0
    full[y:y + p.shape[0], x:x + p.shape[1]] = p
    o = full + o * (1.0 - full[..., 3:4])
    o = q8(o)
    for e in extra:
        o = blit(o, st, e)
    return o


def banner_of(g):
    """girl g's PR banner: her first goods (up to 3) on the pattern of the first brand with goods of hers -> (codes, brand)."""
    b = next(b for b in BRANDS if goods_of(g, b, 0))
    return tuple(goods_of(g, b, 0)[:3]), b


def bake_topscreen(st):
    ids = dict(banner=[st.add(("t_banner", g), cached(("t_banner", banner_of(g)), lambda g=g: fm.top_banner(*banner_of(g))),
                              [0, 0, TW, TH]) for g in range(GIRLS)],
               detail=[st.add(("t_detail", c), cached(("t_detail2", c), lambda c=c: fm.top_detail(c)), [0, 0, TW, TH])
                       for c in ITEMS])

    def brand_bg(b):
        bgc = gm.load("level96", fm.S96 + "/BackgroundCanvas")
        gm.edit(bgc, sprites={"bgimage": fm.BRANDS[b]["bg"]})
        return gm.render(bgc, fm.TOP_UNITS)
    ids["bg"] = [st.add(("t_bg", b), cached(("t_bg", b), lambda b=b: brand_bg(b)), [0, 0, TW, TH]) if b in PAGES else 0xffff
                 for b in BRANDS]
    return ids


def cmp(name, ours, ref, tol=0):
    d = np.abs(ours[..., :3].astype(int) - ref[..., :3].astype(int)).max()
    print("  %-30s max %3d / 255 (allowed %d)" % (name, d, tol))
    if d > tol:
        Image.fromarray(np.concatenate([ours, ref], 1)).save(os.path.join(CACHE, "fail_%s.png" % name.replace(" ", "_")))
        raise SystemExit("FAIL mock screen %s" % name)


def check_mock(st, T, B, bo, D, TS):
    tol = int(np.ceil(TOL * 255))
    t0 = fm.TICKETS_START
    full = lambda sid: blit(None, st, sid)
    os.makedirs(NEW_MOCK, exist_ok=True)
    edge = (bo["vp"][1], bo["vp"][3] - 1)

    def save(name, top, bottom):
        gm.save(gm.pair(top / 255.0, bottom / 255.0), os.path.join(NEW_MOCK, name + ".png"))

    def listed(name, ours, img, tol_):
        d = check_tol(name, ours, img, tol_, edge)
        print("  %-30s max %3d / 255 (allowed %d; the viewport's edge px rows: %d, allowed %d)" % (
            name, d, tol_, EDGE_WORST[0], TOL_EDGE))
        assert EDGE_WORST[0] <= TOL_EDGE

    def render(g, b, owned, tickets):
        cv, _g = fm.brand_page(b, set(owned), tickets, focus=-1, girl=g)
        return fm.draw("level96", fm.S96, "BackgroundCanvas", fm.BRANDS[b]["bg"], cv)
    for g, gname in enumerate(fm.GIRL_NAMES):
        brands = [b for b in BRANDS if goods_of(g, b, 0)]
        banner = full(TS["banner"][g])
        cmp("%s top screen" % gname, banner, q8(fm.top_banner(*banner_of(g))))
        top = compose_top(st, T, tuple(brands), None, t0)
        cmp("%s top page" % gname, top, q8(fm.top_page(t0, new_brands=tuple(brands), focus=None)))
        save("%s_1_top" % gname, banner, top)
        for b in brands:
            goods = goods_of(g, b, 0)
            detail = full(TS["detail"][ITEMS.index(goods[0])])
            cmp("%s %s top screen" % (gname, b), detail, q8(fm.top_detail(goods[0])))
            page = compose_brand(st, B, bo, g, b, 0, 0.0, set(), -1, t0, T["pill"])
            listed("%s %s" % (gname, b), page, render(g, b, (), t0), TOL_LIST)
            save("%s_2_%s" % (gname, b), detail, page)
    g = 0
    buy = goods_of(g, next(b for b in BRANDS if goods_of(g, b, 0)), 0)[0]
    b = fm.ITEMS[buy][1]
    price = fm.ITEMS[buy][3]
    detail = full(TS["detail"][ITEMS.index(buy)])
    page = compose_brand(st, B, bo, g, b, 0, 0.0, set(), -1, t0, T["pill"])
    d, h = fm.confirm_dialog(buy, t0)
    ours = compose_dialog(page, st, D["confirm"][buy], (D["bef"][t0], D["aft"][t0 - price]))
    listed("exchange confirm", ours, gm.popup(render(g, b, (), t0), d, h)[0], tol + TOL_LIST)
    save("%s_3_confirm" % fm.GIRL_NAMES[g], detail, ours)
    after = compose_brand(st, B, bo, g, b, 0, 0.0, {buy}, -1, t0 - price, T["pill"])
    r4 = render(g, b, (buy,), t0 - price)
    listed("exchange after", after, r4, TOL_LIST)
    d, h = fm.present_dialog(buy)
    ours = compose_dialog(after, st, D["present"][buy][0])
    listed("exchange result", ours, gm.popup(r4, d, h)[0], tol + TOL_LIST)
    save("%s_4_result" % fm.GIRL_NAMES[g], detail, ours)
    save("%s_4b_after" % fm.GIRL_NAMES[g], detail, after)
    print("  the screens are in", NEW_MOCK)


def c_rect(r):
    return "{%d, %d, %d, %d}" % (r[0], r[1], r[2] - r[0], r[3] - r[1])


def write(st, T, B, bo, D, win, hits, TS, faces):
    os.makedirs(os.path.dirname(OUT_BIN), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_INC), exist_ok=True)
    blob = bytes(st.data)
    open(OUT_BIN, "wb").write(blob)
    L = ["// Generated by plugin/tools/gen/gen_fashion_ui.py: do not edit.",
         "// The fashion shop's sprites in fashion.bin and its tables.",
         "#pragma once", "",
         "constexpr int FS_GIRLS = %d, FS_BRANDS = 5, FS_TABS = %d, FS_ROWS = %d, FS_ITEMS = %d, FS_TICKET_MAX = %d;" % (
             GIRLS, TABS, ROWS, len(ITEMS), TICKET_MAX),
         "constexpr u16 FS_NONE = 0xffff;",
         "constexpr u8 FS_DIM_A = %d;" % DIM_A,
         "// a sprite: its place on the screen (logical px), size, format (2 RGB565 opaque, 0 premultiplied RGBA8)",
         "struct FsSpr { s16 x, y; u16 w, h; u32 off; u8 fmt; };",
         "constexpr FsSpr kFsSpr[] = {"]
    for x, y, w, h, fmt, off, _p in st.spr:
        L.append("    {%d, %d, %d, %d, %du, %d}," % (x, y, w, h, off, fmt))
    L.append("};")
    L.append("// the goods (every_school.SHOP_GOODS without new_parts.DEFERRED): part (newparts), girl (0 Manaka, 1 Rinko,")
    L.append("// 2 Nene), brand (top page order: Sweety, CAJU-MO, Coolear, TOYBOX, Drim), price, NEW")
    L.append("struct FsItem { u16 part; u8 girl, brand, price, isNew; };")
    L.append("constexpr FsItem kFsItem[FS_ITEMS] = {")
    for c in ITEMS:
        name, b, cat, price, seasons, new = fm.ITEMS[c]
        L.append("    {%d, %d, %d, %d, %d},   // %s %s" % (PART[c], GIRL[c], BRANDS.index(b), price, 1 if new else 0, c, name))
    L.append("};")
    L.append("// the top page")
    L.append("constexpr u16 FS_TOP_BASE = %d;" % T["base"])
    L.append("// the brands whose regions overlap form a group: its state nm * (n + 1) + fi (nm: bit k = member k has")
    L.append("// NEW; fi: the focused member, n: focus outside the group) is sprite kFsTopIds[first + state]")
    L.append("struct FsTopGroup { u8 n; u8 brand[FS_BRANDS]; u16 first; };")
    L.append("constexpr int FS_TOP_GROUPS = %d;" % len(T["groups"]))
    rows, flat = [], []
    for g, sids in T["groups"]:
        rows.append("{%d, {%s}, %d}" % (len(g), ", ".join(str(BRANDS.index(b)) for b in g + [g[0]] * (5 - len(g))), len(flat)))
        flat += sids
    L.append("constexpr FsTopGroup kFsTopGroup[FS_TOP_GROUPS] = {%s};" % ", ".join(rows))
    L.append("constexpr u16 kFsTopIds[] = {%s};" % ", ".join(str(i) for i in flat))
    L.append("constexpr u16 kFsPill[FS_TICKET_MAX + 1] = {%s};" % ", ".join(str(i) for i in T["pill"]))
    L.append("// the brand pages, drawn in layers: the base (no rows, no scrollbar), the tab's list area, the rows")
    L.append("// clipped to the viewport at the scroll px, the scrollbar's track and handle")
    L.append("constexpr u16 kFsBrandBase[FS_BRANDS] = {%s};   // FS_NONE: no page" % ", ".join(str(B["base"].get(b, 0xffff)) for b in BRANDS))
    vp = bo["vp"]
    L.append("constexpr ::lpdlc::UiRect FS_VP = %s;   // rows clip to its px rows (not its columns: the sprites" % c_rect(vp))
    L.append("// carry the horizontal clip); its first / last px row is covered FS_VP_COV_TOP / BOT of 256")
    L.append("constexpr u32 FS_VP_COV_TOP = %d, FS_VP_COV_BOT = %d;" % bo["cov"])
    L.append("constexpr int FS_ROW0_Y100 = %d, FS_PITCH100 = %d;   // row i's top at scroll 0, px x 100" % (
        bo["row0_100"], bo["pitch100"]))
    def per_list(fn):
        """{girl}{brand}{tab} of fn(girl, brand, tab)."""
        return "{%s}" % ", ".join("{%s}" % ", ".join("{%s}" % ", ".join(fn(g, b, t) for t in range(TABS)) for b in BRANDS)
                                  for g in range(GIRLS))
    goods = lambda g, b, t: bo["goods"].get((g, b, t), [])
    L.append("// a girl's goods per brand and tab (item indices, 0xff after the last), the build's parts only")
    L.append("constexpr u8 kFsGoods[FS_GIRLS][FS_BRANDS][FS_TABS][FS_ROWS] = %s;" % per_list(
        lambda g, b, t: "{%s}" % ", ".join(str(ITEMS.index(goods(g, b, t)[i])) if i < len(goods(g, b, t)) else "0xff"
                                           for i in range(ROWS))))
    L.append("constexpr u16 kFsListBg[FS_GIRLS][FS_BRANDS][FS_TABS] = %s;" % per_list(
        lambda g, b, t: str(B["listbg"].get((g, b, t), 0xffff))))
    L.append("constexpr s32 kFsMax100[FS_GIRLS][FS_BRANDS][FS_TABS] = %s;   // the scroll's end, px x 100" % per_list(
        lambda g, b, t: str(bo["max100"].get((g, b, t), 0))))
    L.append("constexpr u16 kFsTrack[FS_GIRLS][FS_BRANDS][FS_TABS] = %s;" % per_list(
        lambda g, b, t: str(B["track"].get((g, b, t), 0xffff))))
    flat, first, runs = [], {}, {}
    for k, hs in sorted(B["handle"].items()):
        if tuple(hs) not in runs:
            runs[tuple(hs)] = len(flat)
            flat += hs
        first[k] = (runs[tuple(hs)], len(hs))
    L.append("// the handle at scroll px 0 .. n - 1: kFsHandles[first + px] ([girl][brand][tab] = {first, n}, n 0: none;")
    L.append("// lists with the same handles share their run)")
    L.append("constexpr u16 kFsHandles[] = {%s};" % ", ".join(str(i) for i in (flat or [0xffff])))
    L.append("constexpr u16 kFsHandle[FS_GIRLS][FS_BRANDS][FS_TABS][2] = %s;" % per_list(
        lambda g, b, t: "{%d, %d}" % first.get((g, b, t), (0, 0))))
    L.append("// an item's row at list index i: 0 on sale, 1 交換済み, 2 its 交換 button focused, 3 on sale without its")
    L.append("// 交換 control (under a pressed 交換); without its NEW tag (kFsRowTag); placed at scroll 0")
    L.append("constexpr u16 kFsRowSpr[FS_ITEMS][FS_ROWS][4] = {%s};" % ", ".join(
        "{%s}" % ", ".join("{%s}" % ", ".join(str(B["row"].get((c, i, k), 0xffff)) for k in range(4))
                           for i in range(ROWS)) for c in ITEMS))
    L.append("// the touchable controls (EVERY's ButtonImagePosition: face, label, icons): rect, shape (A8 sprite)")
    L.append("struct FsFace { ::lpdlc::UiRect r; u16 mask; };")
    names = ["tile_" + b for b in BRANDS] + ["sorter"] + ["tab%d" % k for k in range(TABS)] + [
        "exchange", "cancel", "decide", "close", "back", "dress"]
    L.append("enum : u8 { %s, FF_COUNT };" % ", ".join("FF_" + n.upper() for n in names))
    rows = []
    for n in names:
        rows.append("{%s, %d}" % (c_rect(faces[n]["box"]), faces[n]["mask"]))
    L.append("constexpr FsFace kFsFace[FF_COUNT] = {\n    %s};" % ",\n    ".join(rows))
    L.append("// FF_EXCHANGE is row 0's at scroll 0; FF_TILE_* are also the brands' hit rects")
    L.append("// the page under each control, drawn without it, over its rect and 1 px lower: [page][control], page")
    L.append("// FS_BRANDS = the top page; the dialog controls' is on the window layer")
    up = []
    for p in list(BRANDS) + [TOP_PAGE]:
        up.append("{%s}" % ", ".join(str(faces[n]["under"].get(p, faces[n]["under"].get("dialog", 0xffff)))
                                     for n in names))
    L.append("constexpr u16 kFsUnder[FS_BRANDS + 1][FF_COUNT] = {\n    %s};" % ",\n    ".join(up))
    L.append("constexpr u16 FS_BACK_SPR = %d;   // gm.small_back's btn_back (RGBA)" % faces["back"]["sprite"])
    L.append("// the badge layer (drawn over the page and over any pressed control): each tile's NEW tag, a row's")
    L.append("// NEW tag per list index (placed at scroll 0 like the rows)")
    L.append("constexpr u16 kFsTileTag[FS_BRANDS] = {%s};" % ", ".join(str(T["tags"][b]) for b in BRANDS))
    L.append("constexpr u16 kFsRowTag[FS_ROWS] = {%s};" % ", ".join(str(B["rowtag"][i]) for i in range(ROWS)))
    L.append("constexpr ::lpdlc::UiRect kFsTabHit[FS_TABS] = {%s};" % ", ".join(c_rect(r) for r in bo["tabs"]))
    L.append("// dialogs: the window layer (RGBA) over a black dim of FS_DIM_A")
    L.append("constexpr u16 kFsConfirm[FS_ITEMS] = {%s};" % ", ".join(str(D["confirm"][c]) for c in ITEMS))
    L.append("constexpr u16 kFsPresent[FS_ITEMS][2] = {%s};   // per item: the truck's two frames" % ", ".join(
        "{%d, %d}" % tuple(D["present"][c]) for c in ITEMS))
    L.append("constexpr u16 kFsBefore[FS_TICKET_MAX + 1] = {%s};" % ", ".join(str(i) for i in D["bef"]))
    L.append("constexpr u16 kFsAfter[FS_TICKET_MAX + 1] = {%s};" % ", ".join(str(i) for i in D["aft"]))
    L.append("constexpr ::lpdlc::UiRect FS_WIN = %s;" % c_rect(win))
    L.append("constexpr ::lpdlc::UiRect FS_HIT_CANCEL = %s, FS_HIT_DECIDE = %s, FS_HIT_CLOSE = %s;" % (
        c_rect(hits["cancel"]), c_rect(hits["decide"]), c_rect(hits["close"])))
    bx = int(round(65 * gc.BTN / 60.0))
    L.append("constexpr ::lpdlc::UiRect FS_HIT_BACK = {6, %d, %d, %d};   // gm.small_back" % (gc.FOOT_Y + 1, bx, gc.BTN))
    L.append("// the top screen")
    L.append("constexpr u16 kFsTBanner[FS_GIRLS] = {%s};   // her PR banner" % ", ".join(str(i) for i in TS["banner"]))
    L.append("constexpr u16 kFsTDetail[FS_ITEMS] = {%s};" % ", ".join(str(i) for i in TS["detail"]))
    L.append("constexpr u16 kFsTBg[FS_BRANDS] = {%s};" % ", ".join(str(i) for i in TS["bg"]))
    open(OUT_INC, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    print("wrote %s (%d sprites, %d bytes) and %s" % (OUT_BIN, len(st.spr), len(blob), OUT_INC))


def main(argv):
    st = Store()
    log = print
    T, _hit, pill = bake_top(st, log)
    B, bo, var = bake_brands(st, pill, log)
    D, win, hits = bake_dialogs(st, log)
    TS = bake_topscreen(st)
    faces = bake_faces(st)
    print("the goods mock's screens:")
    check_mock(st, T, B, bo, D, TS)
    if "--check-only" not in argv:
        write(st, T, B, bo, D, win, hits, TS, faces)


if __name__ == "__main__":
    main(sys.argv[1:])
