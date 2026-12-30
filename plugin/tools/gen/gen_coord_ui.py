# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Bakes the 着替え preview."""
import os
import struct
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import fashion_mock as fm
import growth_mock as gm
import gen_fashion_ui as gf
import parts
import split_draw
import new_parts
import unpack_img

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
OUT_BIN = os.path.join(local_paths.WP, "ui", "coord.bin")
OUT_INC = os.path.join(local_paths.WP, "gen", "coord_ui.inc")
TOL = 20
SLOT_OF_TAB = ("Tops", "Tops", "Bottoms", "Shoes")
LEGS = (range(660, 753), range(753, 850), range(851, 945))
LEFT_OUT = frozenset((529, 595, 659, 752, 944, 594))
DLG = "CostumeSelectDialog/"
PARTS = DLG + "CostumeSelectParts/Parts/"
VP = DLG + "CostumeSelectList/Scroll View/Viewport"
TOGGLE = DLG + "CostumeSelectTab/FiveKindTab_s/Toggle%d"
CLOSE = DLG + "ClosePositions/CancelPosition/btn_default_m/ButtonSize/ButtonImagePosition"
ARROWS = (DLG + "CostumeSelectList/Left", DLG + "CostumeSelectList/Right")
RESET = DLG + "CostumeSelectParts/RemoveAllPosition/btn_reset/ButtonSize/ButtonImagePosition"
CAMERA = DLG + "CostumeSelectParts/RemoveAllPosition/btn_camera/ButtonSize/ButtonImagePosition"


def items(girls=(0, 1, 2)):
    """[(part, code, tab, girl)] for each girl (0 Manaka, 1 Rinko, 2 Nene): her appended parts (new_parts.NEW_PARTS), her fashion_cloth_param_<g>.fsp parts (one-piece / top / bottom) and her legs parts."""
    pt = parts.part_table()
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    out = []
    for g in girls:
        by_tab = {0: [], 1: [], 2: [], 3: []}
        for sp in new_parts.NEW_PARTS:
            if sp["girl"] == g:
                code = sp["name"].split()[0]
                tab = 0 if code[3:5] == "01" else 1
                by_tab[tab].append((sp["id"], code, tab, g))
        seen = set()
        for cat, row in new_parts.fsp_rows(img, g):
            p = struct.unpack_from("<h", row)[0]
            if p >= 1024 or p not in pt or p in LEFT_OUT or pt[p] in seen:
                continue
            seen.add(pt[p])
            by_tab[cat].append((p, pt[p], cat, g))
        for p in LEGS[g]:
            if pt.get(p) and p not in LEFT_OUT:
                by_tab[3].append((p, pt[p], 3, g))
        out += [it for t in range(4) for it in by_tab[t]]
    return out


def tree(**kw):
    kw.setdefault("close_only", True)
    kw.setdefault("focus", -1)
    kw.setdefault("new", ())
    kw.setdefault("snap", True)
    kw.setdefault("camera", "reset")
    kw.setdefault("slots", "a2")
    return fm.coordinate_tree(**kw)


def render(d, rects=()):
    img, r = gm.render(d, fm.CANVAS, rects=list(rects) or [VP])
    return img, {k: (v.x, v.y, v.w, v.h) for k, v in r.items()}


def page(d):
    out = gm.background(fm.BW, fm.BH)
    img, _r = render(d)
    gm.over(out, img, 0, 0)
    return out


def node(d, path):
    n = d.find(path[len(DLG):])
    assert n is not None, path
    return n


def list_icon(d, i):
    """the OwnCostumeIcon of list index i (column i // 2, Root1 / Root2)."""
    content = node(d, VP + "/Content")
    pair = [c for c in content.children if c.name.startswith("CostumeItemPair")][i // 2]
    return pair.find("Root%d" % (i % 2 + 1)).children[-1]


def draw_item(code, tab):
    d = tree(tab=tab, items=[code], worn={SLOT_OF_TAB[tab]: code})
    targets = [node(d, PARTS + SLOT_OF_TAB[tab] + "/SettingCostumeIcon"), list_icon(d, 0).find("ItemIcon")]
    gf.isolate(d, targets)
    return render(d, [VP, PARTS + SLOT_OF_TAB[tab]])


def bake_item(code, tab):
    """the item's slot icon and its list ItemIcon (index 0), premultiplied RGBA renders."""
    return gf.cached(("cd_item3", fm.icon_name(code) if fm.legs_top(code) else code, tab), lambda: draw_item(code, tab))


def item_part(code, tab):
    """bake_item's image as a part keeps it: its drawn rect, where, the whole size."""
    img = draw_item(code, tab)[0]
    ys, xs = np.where((img != 0).any(axis=2))
    y0, y1, x0, x1 = (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1) if len(ys) else (0, 0, 0, 0)
    return img[y0:y1, x0:x1].copy(), y0, x0, img.shape


def item_image(code, tab):
    """bake_item's image, from the part that drew it when parts did (split_draw)."""
    if not split_draw.split():
        return bake_item(code, tab)[0]
    cut, y, x, shape = split_draw.picture(None)
    img = np.zeros(shape, cut.dtype)
    img[y:y + cut.shape[0], x:x + cut.shape[1]] = cut
    return img


def overlay(name, index, code):
    """one OwnCostumeIcon child (Selected / NewBadge / Disabled, or the focus frame) at list index."""
    def run():
        its = [code] * (index + 1)
        d = tree(tab=1, items=its, worn={"Tops": code}, new=(code,), disabled=(code,), focus=index)
        ic = list_icon(d, index)
        t = ic.find("ItemIcon/FocusFrame") if name == "focus" else ic.find(name)
        assert t is not None, name
        gf.isolate(d, [t])
        vpn = node(d, VP)
        vpn.mask, vpn.image = None, None
        return render(d)[0]
    return gf.cached(("cd_overlay4", name, index, code), run)


def main(argv):
    girls = tuple(int(c) for c in argv[argv.index("--girls") + 1].split(",")) if "--girls" in argv else (0, 1, 2)
    its = items(girls)
    print("items per girl and tab:", [[sum(1 for it in its if it[2] == t and it[3] == g) for t in range(4)] for g in range(3)])
    if split_draw.part():
        for p, code, tab, girl in its:
            split_draw.picture(lambda: item_part(code, tab))
        return split_draw.end()
    st = gf.Store()
    base = []
    for t in range(4):
        img = gf.cached(("cd_base6", t), lambda t=t: page(no_slots(tree(tab=t, items=[], worn={}))))
        base.append(st.add(("base", t), img, [0, 0, fm.BW, fm.BH]))
    rects = gf.cached(("cd_rects4",), lambda: render(tree(tab=1, items=[], worn={}),
                                                         [VP, PARTS + "Bottoms", CLOSE, RESET, CAMERA] +
                                                        [TOGGLE % (k + 1) for k in range(5)])[1])
    vp = gf.rect_out(rects[VP])
    def vpmask():
        d = tree(tab=1, items=[], worn={})
        v = node(d, VP)
        gf.isolate(d, [v])
        v.mask, v.image = None, dict(v.image, color=(1, 1, 1, 1))
        return render(d)[0]
    mimg = gf.cached(("cd_vpmask",), vpmask).copy()
    mimg[..., 3] = np.clip(mimg[..., 3] / mimg[..., 3].max(), 0.0, 1.0)
    mbox = gf.bbox(mimg[..., 3] > 0.5 / 255)
    vp = [min(vp[0], mbox[0]), min(vp[1], mbox[1]), max(vp[2], mbox[2]), max(vp[3], mbox[3])]
    vpm = st.add("vpmask", mimg, vp, gf.Store.FMT_A8)
    cov = np.clip(np.round(mimg[..., 3] * 255.0), 0, 255) / 255.0
    empty = []
    for sl in ("Tops", "Bottoms", "Shoes"):
        def run(sl=sl):
            d = tree(tab=1, items=[], worn={})
            gf.isolate(d, [node(d, PARTS + sl + "/SettingCostumeIcon")])
            return render(d)[0]
        img = gf.cached(("cd_empty3", sl), run)
        empty.append(st.add(("empty", sl), img, gf.bbox(img[..., 3] > 0.5 / 255), gf.Store.FMT_RGBA))
    def arrows():
        d = tree(tab=1, items=[], worn={})
        gf.isolate(d, [node(d, a) for a in ARROWS])
        return render(d)[0]
    aimg = gf.cached(("cd_arrows",), arrows)
    arrow = st.add("arrows", aimg, gf.bbox(aimg[..., 3] > 0.5 / 255), gf.Store.FMT_RGBA)
    def bottoms():
        d = tree(tab=1, items=[], worn={})
        gf.isolate(d, [node(d, PARTS + "Bottoms/SettingCostumeIcon")])
        return render(d)[0]
    bimg = gf.cached(("cd_bottoms3",), bottoms)
    bbox = gf.bbox(bimg[..., 3] > 0.5 / 255)
    grey = st.add("grey", bimg, bbox, gf.Store.FMT_A8)
    faces = {}
    for name, path in (("close", CLOSE), ("reset", RESET), ("camera", CAMERA)):
        def run(path=path):
            d = tree(tab=1, items=[], worn={})
            gf.isolate(d, [node(d, path)])
            return render(d)[0]
        img = gf.cached(("cd_face", name), run)
        box = gf.bbox(img[..., 3] > 0.5 / 255)
        def without(path=path):
            d = tree(tab=1, items=[], worn={})
            node(d, path).active = False
            return page(no_slots(d))
        under = gf.cached(("cd_under6", name), without)
        faces[name] = (box, st.add(("face", name), img, box, gf.Store.FMT_A8),
                       st.add(("under", name), under, [box[0], box[1], box[2], box[3] + 1]))
    ref = "vr_02_417"
    ov = {}
    for name in ("focus", "Selected", "NewBadge", "Disabled"):
        img = overlay(name, 0, ref)
        box = gf.bbox(img[..., 3] > 0.5 / 255)
        ov[name] = st.add(("ov", name), img, box, gf.Store.FMT_RGBA)
    b0 = gf.bbox(overlay("Selected", 0, ref)[..., 3] > 0.5 / 255)
    b1 = gf.bbox(overlay("Selected", 1, ref)[..., 3] > 0.5 / 255)
    b2 = gf.bbox(overlay("Selected", 2, ref)[..., 3] > 0.5 / 255)
    row_dy, col_dx = b1[1] - b0[1], b2[0] - b0[0]
    assert b1[0] == b0[0] and b2[1] == b0[1], (b0, b1, b2)
    rows, spr, list_boxes = [], {}, []
    for k, (p, code, tab, girl) in enumerate(its):
        img = item_image(code, tab)
        lst = img.copy()
        lst[:vp[1]] = 0
        sl = img.copy()
        sl[vp[1]:] = 0
        lb, sb = gf.bbox(lst[..., 3] > 0.5 / 255), gf.bbox(sl[..., 3] > 0.5 / 255)
        li, si = st.add(("li", code), lst, lb, gf.Store.FMT_RGBA), st.add(("si", code), sl, sb, gf.Store.FMT_RGBA)
        spr[code] = (li, si)
        rows.append((p, li, si, tab, 1 if p >= 1024 else 0, girl, code))
        list_boxes.append(lb)
        if k % 20 == 0:
            print("  item", k, "of", len(its))
    split_draw.end()
    cell_img = bake_item(ref, 1)[0].copy()
    cell_img[:vp[1]] = 0
    cell = gf.bbox(cell_img[..., 3] > 0.5 / 255)
    check_cells(cell, col_dx, row_dy, list_boxes, max(sum(1 for r in rows if r[3] == t) for t in range(4)))
    lg = node(tree(tab=1, items=[], worn={}), VP + "/Content").layout_group
    pad_r = lg["pad"][1] * fm.S

    def compose(tab, worn, codes, focus, scroll=0):
        """the plugin's composition (coordinate_ui.cpp Compose), 8-bit."""
        out = gf.q565(st.spr[base[tab]][6])
        for k, slot in enumerate(("Tops", "Bottoms", "Shoes")):
            c = worn.get(slot)
            out = over(out, st, spr[c][1] if c is not None else empty[k], 0, 0, (0, 0, fm.BW, fm.BH))
        for i, c in enumerate(codes):
            dx, dy = (i // 2) * col_dx - scroll, (i % 2) * row_dy
            clip = (vp[0], vp[1], vp[2], vp[3])
            out = over(out, st, spr[c][0], dx, dy, clip, cov)
            if i == focus:
                out = over(out, st, ov["focus"], dx, dy, clip, cov)
            if c in worn.values():
                out = over(out, st, ov["Selected"], dx, dy, clip, cov)
            if c in fm.COORD_NEW:
                out = over(out, st, ov["NewBadge"], dx, dy, clip, cov)
        out = over(out, st, arrow, 0, 0, (0, 0, fm.BW, fm.BH))
        return out

    want = gf.cached(("cd_check", 3), lambda: fm.coordinate_screen(close_only=True, snap=True))
    want_cam = gf.cached(("cd_check_cam", 3), lambda: fm.coordinate_screen(close_only=True, snap=True, camera="reset",
                                                                          slots="a2"))
    for c in fm.COORD_TOPS + list(fm.COORD_WORN.values()):
        if c not in spr:
            tab = 1 if c in fm.COORD_TOPS else (2 if c == fm.COORD_WORN["Bottoms"] else 3)
            img, r = bake_item(c, tab)
            lst = img.copy(); lst[:vp[1]] = 0
            sl = img.copy(); sl[vp[1]:] = 0
            spr[c] = (st.add(("li", c), lst, gf.bbox(lst[..., 3] > 0.5 / 255), gf.Store.FMT_RGBA),
                      st.add(("si", c), sl, gf.bbox(sl[..., 3] > 0.5 / 255), gf.Store.FMT_RGBA))
    ours = compose(1, fm.COORD_WORN, fm.COORD_TOPS, 1)
    d = np.abs(ours.astype(int) - gf.q8(want_cam).astype(int))[..., :3].max()
    Image.fromarray(np.concatenate([ours, gf.q8(want_cam)], 1)).save(os.path.join(gf.CACHE, "cd_check.png"))
    if d > TOL:
        raise SystemExit("FAIL coordinate compose vs render: max diff %d (> %d)" % (d, TOL))
    print("check compose vs render: max diff", d)
    appr_png = os.path.join(fm.OUT, "6_coordinate.png")
    if os.path.isfile(appr_png):
        appr = np.asarray(Image.open(appr_png).convert("RGBA"))
        bottom = appr[appr.shape[0] - fm.BH:, :fm.BW]
        band = gf.rect_out(rects[CLOSE])
        m = np.ones(bottom.shape[:2], bool)
        m[band[1] - 2:band[3] + 2] = False
        m[vp[1]:vp[3], vp[0]:vp[2]] = False
        d2 = np.abs(bottom.astype(int) - gf.q8(want).astype(int))[..., :3].max(-1)[m].max()
        if d2:
            raise SystemExit("FAIL render vs the reference 6_coordinate outside the close band: max diff %d" % d2)
        print("check vs the reference 6_coordinate (outside the close band and the list): exact")
    else:
        print("check vs the reference 6_coordinate: skipped (no %s)" % appr_png)
    os.makedirs(gf.NEW_MOCK, exist_ok=True)
    gm.save(gm.pair(fm.top_live(fm.LIVE), want_cam), os.path.join(gf.NEW_MOCK, "6_coordinate_camera.png"))
    write(st, base, rects, vp, grey, faces, ov, row_dy, col_dx, cell, pad_r, rows, empty, vpm, arrow)


def check_cells(cell, col_dx, row_dy, list_boxes, n):
    """coordinate_ui.cpp CellAt: cell i is CD_CELL moved by ((i / 2) * CD_COL_DX, (i % 2) * CD_ROW_DY), the first that holds the tap."""
    x0, y0, x1, y1 = cell
    for b in list_boxes:
        assert b and b[0] >= x0 and b[1] >= y0 and b[2] <= x1 and b[3] <= y1, ("icon outside CD_CELL", b, cell)

    def at(u, v):
        for i in range(n):
            dx, dy = (i // 2) * col_dx, (i % 2) * row_dy
            if x0 + dx <= u < x1 + dx and y0 + dy <= v < y1 + dy:
                return i
        return -1
    for i in range(n):
        dx, dy = (i // 2) * col_dx, (i % 2) * row_dy
        u, v = (x0 + x1) // 2 + dx, (y0 + y1) // 2 + dy
        assert at(u, v) == i, ("cell centre hits another cell", i, at(u, v))
    print("check cells: %d cells, each centre hits itself; %d icons inside CD_CELL %s" % (n, len(list_boxes), cell))


def no_slots(d):
    """the base: no slot pieces, no list arrows (drawn over the list)."""
    for sl in ("Tops", "Bottoms", "Shoes"):
        node(d, PARTS + sl + "/SettingCostumeIcon").active = False
    for a in ARROWS:
        node(d, a).active = False
    return d


def over(o, st, sid, dx, dy, clip, cov=None):
    x, y, p = st.preview(sid)
    h, w = p.shape[:2]
    x0, y0 = x + dx, y + dy
    out = o.astype(np.float64) / 255.0
    for yy in range(h):
        ty = y0 + yy
        if ty < clip[1] or ty >= clip[3]:
            continue
        for_x0, for_x1 = max(x0, clip[0]), min(x0 + w, clip[2])
        if for_x1 <= for_x0:
            continue
        src = p[yy, for_x0 - x0:for_x1 - x0]
        if cov is not None:
            src = src * cov[ty, for_x0:for_x1, None]
        dst = out[ty, for_x0:for_x1]
        out[ty, for_x0:for_x1] = src + dst * (1.0 - src[..., 3:4])
    return gf.q8(out)


TAB_SLACK = 4


def tab_hit(r):
    """a tab's tap area [x0, y0, x1, y1] from its toggle's rect."""
    x0, y0, x1, y1 = gf.rect_out(r)
    return [x0, y0 - TAB_SLACK, x1, y1 + TAB_SLACK]


def c_rect(r):
    return "{%d, %d, %d, %d}" % (r[0], r[1], r[2] - r[0], r[3] - r[1])


def write(st, base, rects, vp, grey, faces, ov, row_dy, col_dx, cell, pad_r, rows, empty, vpm, arrow):
    os.makedirs(os.path.dirname(OUT_BIN), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_INC), exist_ok=True)
    blob = bytes(st.data)
    open(OUT_BIN, "wb").write(blob)
    L = ["// Generated by plugin/tools/gen/gen_coord_ui.py: do not edit.",
         "// The 着替え preview's sprites in coord.bin and its tables.",
         "#pragma once", "",
         "constexpr u16 CD_NONE = 0xffff;",
         "// a sprite: its place (logical px), size, data offset, format (2 RGB565, 0 premultiplied RGBA8, 1 A8)",
         "struct CdSpr { s16 x, y; u16 w, h; u32 off; u8 fmt; };",
         "constexpr CdSpr kCdSpr[] = {"]
    for x, y, w, h, fmt, off, _p in st.spr:
        L.append("    {%d, %d, %d, %d, %du, %d}," % (x, y, w, h, off, fmt))
    L.append("};")
    L.append("constexpr int CD_TABS = 4;   // 全身, トップス, ボトムス, フットウェア (アクセサリ greyed)")
    L.append("constexpr u16 kCdBase[CD_TABS] = {%s};" % ", ".join(str(b) for b in base))
    L.append("constexpr ::lpdlc::UiRect CD_VP = %s;   // the list's viewport (clip)" % c_rect(vp))
    L.append("constexpr u16 CD_VPMASK = %d;   // the viewport's mask over CD_VP (A8): the list layer's coverage" % vpm)
    L.append("constexpr ::lpdlc::UiRect CD_CELL = %s;   // list index 0's icon" % c_rect(cell))
    L.append("constexpr int CD_COL_DX = %d, CD_ROW_DY = %d, CD_PAD_R = %d;   // the list's pitch, its right pad (px)" % (
        col_dx, row_dy, int(round(pad_r))))
    L.append("constexpr ::lpdlc::UiRect kCdTabRect[5] = {%s};" % ", ".join(
        c_rect(tab_hit(rects[TOGGLE % (k + 1)])) for k in range(5)))
    L.append("constexpr u16 CD_ARROWS = %d;   // the list's arrows, drawn over the list (RGBA)" % arrow)
    L.append("constexpr u16 CD_GREY = %d;   // the Bottoms slot's shape (A8)" % grey)
    L.append("constexpr u16 kCdEmpty[3] = {%s};   // the empty slots トップス, ボトムス, シューズ (RGBA)" % ", ".join(str(e) for e in empty))
    L.append("constexpr ::lpdlc::UiRect CD_BOTTOMS = %s;" % c_rect(gf.rect_out(rects[PARTS + "Bottoms"])))
    L.append("// overlays of list index 0: focus frame, Selected (worn), NEW, Disabled")
    L.append("constexpr u16 CD_OV_FOCUS = %d, CD_OV_SELECTED = %d, CD_OV_NEW = %d, CD_OV_DISABLED = %d;" % (
        ov["focus"], ov["Selected"], ov["NewBadge"], ov["Disabled"]))
    L.append("// the press faces: rect, shape (A8), the page without the control over its rect and 1 px lower (RGB565)")
    L.append("struct CdFace { ::lpdlc::UiRect r; u16 mask, under; };")
    L.append("enum : u8 { CF_CLOSE, CF_RESET, CF_CAMERA, CF_COUNT };")
    L.append("constexpr CdFace kCdFace[CF_COUNT] = {%s};" % ", ".join(
        "{%s, %d, %d}" % (c_rect(faces[f][0]), faces[f][1], faces[f][2]) for f in ("close", "reset", "camera")))
    L.append("// the items: NLPP part, list icon, slot icon, tab, appended (shown only when owned), girl (0 m, 1 r, 2 n)")
    L.append("struct CdItem { u16 part, list, slot; u8 tab, added, girl; };")
    L.append("constexpr int CD_ITEMS = %d;" % len(rows))
    L.append("constexpr CdItem kCdItem[CD_ITEMS] = {")
    for p, li, si, tab, added, girl, code in rows:
        L.append("    {%d, %d, %d, %d, %d, %d},   // %s" % (p, li, si, tab, added, girl, code))
    L.append("};")
    open(OUT_INC, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("wrote", OUT_BIN, len(blob), "bytes,", OUT_INC)


if __name__ == "__main__":
    main(sys.argv[1:])
