# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's date command screen baked for the 3DS from the reference renderer."""
import math
import struct
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import every_date_ui as ed
import ps_burst
from gen_comm_ui import Pak, to_u32

WORK = local_paths.WP
PAK = os.path.join(WORK, "ui", "date.pak")
TUT_PAK = os.path.join(WORK, "ui", "date_tut.pak")
INC = os.path.join(WORK, "gen", "date_ui.inc")
PREVIEW = os.path.join(WORK, "preview")
PRESET = ed.DS_BOOK
W, H = PRESET["size"]
S = PRESET["s"]
MIN_PX = 10
FPS = 30


class Baker:
    def __init__(self):
        self.L = ed.Loader()
        self.scr = ed.DateScreen(self.L)
        self.pak = Pak()
        self.tut = Pak()
        self.inc = []
        self.roots = []
        self.paths = {}

    def tree(self, st):
        """build + lay out a state without drawing (rects in r.node_px, plans in r.last_plans)."""
        return self.render(st, keep=lambda node, anc, kind: False)

    def render(self, st, keep=None, bg=None):
        Wc, Hc = PRESET["canvas"]
        st = dict(st, canvas=[Wc, Hc])
        root = self.scr.build(st)
        r = ed.Renderer(self.L, S, (W, H), PRESET["origin"], canvas_h=Hc, min_text_px=MIN_PX)
        if keep is not None:
            r.keep = keep
        img = r.render(root, bg)
        self.remember(root)
        return img, r, root

    def render_tree(self, root, keep=None):
        r = ed.Renderer(self.L, S, (W, H), PRESET["origin"], canvas_h=PRESET["canvas"][1], min_text_px=MIN_PX)
        if keep is not None:
            r.keep = keep
        return r.render(root)

    def remember(self, root):
        self.roots.append(root)
        self.paths.update(self.ipaths(root))

    @staticmethod
    def ipaths(root):
        out = {}

        def walk(n, p):
            out[id(n)] = p
            for i, k in enumerate(n.children):
                walk(k, "%s/%s[%d]" % (p, k.name, i))
        walk(root, root.name)
        return out

    @staticmethod
    def chain_path(chain):
        p = chain[0].name
        for par, k in zip(chain, chain[1:]):
            i = next(j for j, c in enumerate(par.children) if c is k)
            p = "%s/%s[%d]" % (p, k.name, i)
        return p

    def under(self, nodes):
        """keep filter: items whose node or an ancestor is one of the given nodes."""
        want = {self.paths[id(n)] for n in nodes}

        def f(node, anc, kind):
            p = self.chain_path(anc + (node,))
            return any(p == w or p.startswith(w + "/") for w in want)
        return f

    def only(self, nodes):
        want = {self.paths[id(n)] for n in nodes}
        return lambda node, anc, kind: self.chain_path(anc + (node,)) in want

    @staticmethod
    def crop(img, eps=1.0 / 512):
        a = img[..., 3]
        ys, xs = np.nonzero(a > eps)
        if not len(xs):
            return None, 0, 0
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        return img[y0:y1, x0:x1].copy(), int(x0), int(y0)

    def add(self, name, img, anchor=(0, 0), mask=False, pak=None):
        """sprite of a render (premultiplied float H x W x 4), offset from anchor."""
        pak = pak or self.pak
        p, x0, y0 = self.crop(img)
        if p is None:
            raise ValueError("empty sprite " + name)
        if mask:
            q = np.zeros_like(p)
            q[..., 3] = p[..., 3]
            return pak.add(name, q, x0 - anchor[0], y0 - anchor[1], Pak.FMT_A8)
        return pak.add(name, p, x0 - anchor[0], y0 - anchor[1], Pak.FMT_RGBA)

    def const(self, line):
        self.inc.append(line)


BASE = dict(lp=0, lp_max=1000, second_spot=0, camera=False, selected=1, t=3.0, clock=0.0)


def node_center(r, n):
    x0, y0, x1, y1 = r.node_px[id(n)]
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def node_rect(r, n):
    x0, y0, x1, y1 = r.node_px[id(n)]
    return int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))


def bake_header(b):
    import layout as lay
    st = dict(BASE, lp=1000, second_spot=120)
    img, r, root = b.tree(st)
    hdr = root.find("SafeAreaPanel/DateOptionUI/CommandSelector/HeaderInfos/TweenRoot")
    gp = hdr.find("DateTensionGauge/GaugePane")
    gl = hdr.find("GaugeLeftAnchor")
    sid = {}
    sid["bg"] = b.add("HDR_BG", b.render(st, b.only([gp]))[0])
    sid["fill"] = b.add("HDR_FILL", b.render(st, b.only([gl.find("Content")]))[0])
    sid["line"] = b.add("HDR_LINE", b.render(st, b.only([gl.find("Line")]))[0])
    q = gl.find("QualifyImage2")
    qimg = b.render(st, b.only([q]))[0]
    qx, qy = node_center(r, q)
    sid["qual"] = b.add("HDR_QUAL", qimg, (int(round(qx)), int(round(qy))))
    fx0, fy0, fx1, fy1 = node_rect(r, gl.find("Content"))
    b.const("constexpr int HDR_BAR_X = %d, HDR_BAR_Y = %d, HDR_BAR_W = %d;   // the fill: left, top, full width (px)"
            % (fx0, fy0, fx1 - fx0))
    b.const("constexpr int HDR_QUAL_Y = %d;   // centre of a spot border marker" % int(round(qy)))
    for key, nm in (("back", "CurrentValueBack"), ("front", "CurrentValue")):
        n = next(k for k in gp.children if k.name == nm and k.tmp)
        it = next(i for i in r.last_items if i[3] is n and i[2] == "text")
        plan = r.last_plans.get(it[1]) or r.text_plan(n.tmp, it[4], it[5], MIN_PX)
        bake_glyphs(b, "HDR_" + key.upper(), n.tmp, plan, "0123456789%", right=True)
        X0, Y0, X1, Y1 = r.to_px_rect(it[4], it[5])[:4]
        x0, y0 = int(round(X0)), int(round(Y0))
        b.const(lay.rect_line("HDR_%s_R" % key.upper(), (x0, y0, int(round(X1)) - x0, int(round(Y1)) - y0),
                              "%s's TMP rect (px)" % nm, src=(lay.SRC_EVERY, "level5 HeaderInfos %s (TMP rect)" % nm))[0])
    hb, hf = [g for g in GLYPH_RUNS if g[0] in ("HDR_BACK", "HDR_FRONT")]
    key = lambda g: (g[3], int(round(g[4] * 16)), int(round(g[5])), g[7])
    assert key(hb) == key(hf), (key(hb), key(hf))
    return sid


GLYPH_RUNS = []


def bake_glyphs(b, prefix, tm, plan, chars, right):
    """one sprite per character in the style of TMP text tm at plan's scale."""
    sc, pt = plan["sc"], plan["pt"]
    atlas, face, glyphs, cmap = ed.Renderer.sdf()
    r = ed.Renderer(b.L, S, (96, 64), (0, 0), canvas_h=0)
    ids, advs = [], []
    for ch in chars:
        img = np.zeros((64, 96, 4))
        p = dict(sc=sc, pt=pt, lines=[ch], widths=[0], pens=[32.0], base0=40.0, lh=face["lineHeight"] * sc,
                 x0=32.0, x1=32.0, y0=0.0, y1=0.0)
        tmc = dict(tm, text=ch)
        r.draw_text(img, tmc, (0, 0, 0, 0), (1, 1, 0, 0), 1.0, p)
        g = r._gl(ch)
        adv = (g["adv"] if g else pt * 0.5) * sc
        if img[..., 3].max() > 1.0 / 512:
            q, x0, y0 = Baker.crop(img)
            m = np.zeros_like(q)
            m[..., 3] = q[..., 3]
            ids.append(b.pak.add("%s_%04X" % (prefix, ord(ch)), m, x0 - 32, y0 - 40, Pak.FMT_A8))
        else:
            ids.append(0xffff)
        advs.append(int(round(adv * 16)))
    if right:
        ax = plan["x1"]
    else:
        ax = plan["x0"]
    col = tm["color"]
    tint = int(round(col[0] * 255)) | int(round(col[1] * 255)) << 8 | int(round(col[2] * 255)) << 16
    GLYPH_RUNS.append((prefix, chars, ids, advs, ax, plan["base0"], tint, right))


def bake_effects(b):
    """the five command effects: icon (normal / active / disabled), pillar, label pill, the decide circle."""
    import layout as lay
    st = dict(BASE, selected=0)
    img, r, root = b.tree(st)
    eroot = root.find("SafeAreaPanel/DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/EffectRoot")
    effs = eroot.children
    centres = []
    rows = []
    for typ, e in enumerate(effs, 1):
        cx, cy = node_center(r, e)
        anchor = (int(round(cx)), int(round(cy)))
        centres.append(anchor)
        ids = []
        for state, disabled, nm in ((0, False, "N"), (1, False, "ON"), (0, True, "OFF")):
            st2 = dict(BASE, selected=typ if state else 0, t=0.0, disabled=[typ] if disabled else [])
            im2, r2, root2 = b.tree(st2)
            e2 = root2.find("SafeAreaPanel/DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/EffectRoot"
                            ).children[typ - 1]
            ids.append(b.add("EFF%d_ICON_%s" % (typ, nm), b.render(st2, b.under([e2.find("Local_SRT/Icon_SRT")]))[0],
                             anchor))
        st3 = dict(BASE, selected=typ, t=3.0)
        im3, r3, root3 = b.tree(st3)
        e3 = root3.find("SafeAreaPanel/DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/EffectRoot"
                        ).children[typ - 1]
        lift = int(round(35.5 * S))
        a3 = (anchor[0], anchor[1] - lift)
        pil = b.add("EFF%d_PILLAR" % typ, b.render(st3, b.only([e3.find("Local_SRT/ComandSelectBg_SRT/bg_img")]))[0],
                    a3)
        lab = b.add("EFF%d_LABEL" % typ, b.render(st3, b.under([e3.find("Local_SRT/Label_SRT")]))[0], a3)
        rows.append((ids[0], ids[1], ids[2], pil, lab))
    b.const("struct DateEffSprites { u16 icon, iconOn, iconOff, pillar, label; };")
    b.const("const DateEffSprites kDateEff[5] = {%s};" % ",".join("{%d,%d,%d,%d,%d}" % x for x in rows))
    ex = [node_rect(r, e) for e in effs]
    pitch = int(round((r.node_px[id(effs[-1])][0] - r.node_px[id(effs[0])][0]) / (len(effs) - 1)))
    cw, ch = ex[0][2] - ex[0][0], ex[0][3] - ex[0][1]
    gx0, gy0 = centres[0][0] - cw // 2, centres[0][1] - ch // 2
    for k, (cx, cy) in enumerate(centres):
        assert (gx0 + k * pitch + cw // 2, gy0 + ch // 2) == (cx, cy), (k, cx, cy)
    every = (lay.SRC_EVERY, "level5 CommandSelectorUI/EffectRoot (the effect nodes)")
    b.const(lay.grid_line("DATE_CMD", gx0, gy0, cw, ch, pitch - cw, 0, len(effs), 1,
                          "the command bar: effect cells", src=every)[0])
    ic = [r.node_px[id(e.find("Local_SRT/Icon_SRT"))] for e in effs]
    lift = 35.5 * S
    hy0, hy1 = int(round(ic[0][1] - lift)), int(round(ic[0][3]))
    b.const(lay.grid_line("DATE_CMD_HIT", centres[0][0] - pitch // 2, hy0, pitch, hy1 - hy0, 0, 0, len(effs), 1,
                          "their touch boxes", src=every)[0])
    clip = b.scr.clip("date_decide")
    circ = []
    for f in range(int(clip.length * FPS) + 1):
        t = f / float(FPS)
        st4 = dict(BASE, selected=3, t=t, decided=True)
        im4, r4, root4 = b.tree(st4)
        e4 = root4.find("SafeAreaPanel/DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/EffectRoot"
                        ).children[2]
        dec = e4.find("Local_SRT/ComandSelectBg_SRT/DecideEff_SRT")
        if not dec.active:
            circ.append(0xffff)
            continue
        cimg = b.render(st4, b.under([dec]))[0]
        if cimg[..., 3].max() <= 1.0 / 255:
            circ.append(0xffff)
            continue
        cx3, cy3 = centres[2]
        circ.append(b.add("DEC_CIRCLE_%02d" % f, cimg, (cx3, cy3)))
    tables(b, centres)
    b.const("const u16 kDateDecideCircle[%d] = {%s};   // decide frame -> circle sprite (0xffff none), "
            "anchor = the effect centre" % (len(circ), ",".join(str(x) for x in circ)))
    return centres


def tables(b, centres):
    """the effect clips sampled at 30 fps: lift (px up), pillar alpha, label alpha (0..255)."""
    def sample(name, n=None):
        c = b.scr.clip(name)
        n = n or int(round(c.length * FPS)) + 1
        out = []
        for f in range(n):
            t = min(c.length, f / float(FPS))
            e = b.scr.fresh(ed.F_EFFECT, "DateCommandSelectEffect01")
            ed.apply_clip(e, c, t)
            lift = e.find("Local_SRT").rt["pos"][1]
            bg = e.find("Local_SRT/ComandSelectBg_SRT/bg_img")
            bgon = bg.active and e.find("Local_SRT/ComandSelectBg_SRT").active
            pa = bg.image["color"][3] / 0.5 if bgon else 0.0
            lab = e.find("Local_SRT/Label_SRT")
            la = (lab.cg_alpha if lab.cg_alpha is not None else 1.0) if lab.active else 0.0
            out.append((int(round(lift * S)), int(round(max(0, min(1, pa)) * 255)), int(round(max(0, min(1, la)) * 255))))
        return out
    b.const("struct DateEffFrame { s8 lift; u8 pillar, label; };")
    for nm, cn in (("kEffOn", "date_selected_on"), ("kEffLoop", "date_selected_loop"),
                   ("kEffOff", "date_selected_off"), ("kEffDecide", "date_decide")):
        tab = sample(cn)
        b.const("const DateEffFrame %s[%d] = {%s};" % (nm, len(tab), ",".join("{%d,%d,%d}" % x for x in tab)))


def bake_cursor(b, centres):
    loop = b.scr.controller_clips(ed.CURSOR_CONTROLLER)[0]
    n = int(round(loop.length * FPS))
    base = "SafeAreaPanel/DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/CommandCursorPosition"
    anchor = (centres[2][0], 0)
    side = {"L": [], "R": []}
    seen = {}
    label = None
    for f in range(n):
        st = dict(BASE, selected=3, t=3.0, clock=f / float(FPS))
        img, r, root = b.tree(st)
        sel = root.find(base).children[0].find("Local_SRT/Select_SRT")
        if label is None:
            lab = sel.find("select_img")
            label = b.add("CURSOR_LABEL", b.render(st, b.under([lab]))[0], anchor)
            ly0, ly1 = node_rect(r, lab)[1::2]
        for k, (strip, arr) in (("L", ("select_arrow_l_img", "Arrow_L_SRT")), ("R", ("select_arrow_r_img", "Arrow_R_SRT"))):
            a = sel.find(arr)
            sig = (k, round(a.rt["pos"][0], 1))
            if sig not in seen:
                im = b.render(st, b.under([sel.find(strip), a]))[0]
                seen[sig] = b.add("CURSOR_%s_%d" % (k, len([q for q in seen if q[0] == k])), im, anchor)
            side[k].append(seen[sig])
    b.const("constexpr u16 DSPR_CURSOR_LABEL_ID = %d;   // the SELECT label, anchor x = the selected effect, y = 0"
            % label)
    for k in ("L", "R"):
        b.const("const u16 kDateCursor%s[%d] = {%s};   // loop frame -> the %s side's sprite (same anchor)"
                % (k, n, ",".join(map(str, side[k])), "left" if k == "L" else "right"))
    b.const("constexpr int CURSOR_Y = %d, CURSOR_H = %d;   // the SELECT label's rows (select_img)" % (ly0, ly1 - ly0))


def centre_on_button(b):
    def bb(name):
        _n, _f, w, h, ox, oy, _d, q = b.pak.sprites[b.pak.ids[name]]
        cols = np.where((q[..., 3] >= 0.5).any(axis=0))[0]
        return (cols[0] + cols[-1] + 1) / 2.0 + ox
    up = lambda d: int(math.floor(d + 0.5))
    btn = [bb("EFF%d_ICON_ON" % t) for t in range(1, 6)]
    name = [up(btn[t - 1] - bb("EFF%d_LABEL" % t)) for t in range(1, 6)]
    sel = [up(btn[t - 1] - bb("CURSOR_LABEL")) for t in range(1, 6)]
    b.const("const s8 kEffLabelDx[5] = {%s};   // the name pill onto the button's ink centre (px)"
            % ",".join(map(str, name)))
    b.const("const s8 kCursorDx[5] = {%s};   // the SELECT cursor onto the selected button's ink centre (px)"
            % ",".join(map(str, sel)))


def bake_particles(b, centres):
    st = dict(BASE, selected=3, t=3.0, clock=0.0)
    img, r, root = b.tree(st)
    e = root.find("SafeAreaPanel/DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/EffectRoot").children[2]
    ps = e.find("Local_SRT/ComandSelectBg_SRT/Plus01_ptcl")
    sim = ps.ps_sim
    lift = int(round(35.5 * S))
    A = r.node_A[id(ps)] if id(ps) in r.node_A else None
    ox, oy = r.px(A[2], A[3]) if A else (centres[2][0], centres[2][1] - lift)
    sizes = {}
    tiles = sim.tiles[0] * sim.tiles[1]
    frames = []
    n = int(round(sim.period * FPS))
    for f in range(n):
        lst = []
        for p in sim.particles(f / float(FPS)):
            w = int(round(p["size"] * abs(A[0] if A else 1) * S))
            if w < 1 or p["alpha"] <= 0.004:
                continue
            key = (p["row"], p["col"], w)
            if key not in sizes:
                tile = ed.Renderer.resize(sim.tile(p["row"], p["col"]), w, w) * sim.gain
                m = np.zeros_like(tile)
                m[..., 3] = np.clip(tile[..., 3], 0, 1)
                sizes[key] = b.pak.add("PTCL_%d_%d_%d" % key, m, -(w // 2), -(w // 2), Pak.FMT_A8)
            cx, cy = r.px((A[2] if A else 0) + (A[0] if A else 1) * p["x"], (A[3] if A else 0) + (A[1] if A else 1) * p["y"])
            lst.append((int(round(cx - centres[2][0])), int(round(cy - centres[2][1])), sizes[key],
                        int(round(p["alpha"] * 255))))
        frames.append(lst)
    flat, index = [], []
    for lst in frames:
        index.append(len(flat))
        flat += lst
    index.append(len(flat))
    b.const("struct DatePtcl { s16 x, y; u16 sprite; u8 alpha; };   // x, y from the effect centre (lift included)")
    b.const("const DatePtcl kDatePtcl[%d] = {%s};" % (len(flat), ",".join("{%d,%d,%d,%d}" % x for x in flat)))
    b.const("const u16 kDatePtclIndex[%d] = {%s};   // loop frame f: kDatePtcl[index[f] .. index[f + 1])"
            % (len(index), ",".join(map(str, index))))
    b.const("constexpr int DATE_PTCL_FRAMES = %d;" % n)


FOOTER = "SafeAreaPanel/ScenarioFooter/"
CAMERA_NODES = ("CameraButtonPosition", "DisabledCameraButtonPosition")


def footer_extent(b, st, name):
    """(x0, x1) of what a footer button draws (alpha > 0: face, shadow, label; px, x1 exclusive), rendered alone, and its ButtonImagePosition rect (fractional px)."""
    img, r, root = b.tree(st)
    node = root.find(FOOTER + name)
    p, x0, _ = b.crop(b.render(st, b.under([node]))[0])
    return x0, x0 + p.shape[1], r.node_px[id(node.children[0].find("ButtonSize/ButtonImagePosition"))]


def solve_footer(b):
    stock = {k: v for k, v in BASE.items() if k != "footer_lpe"}
    target = footer_extent(b, stock, "TurboButtonPosition")[0]
    xs = [-245.0, 280.0]
    for _ in range(8):
        st = dict(stock, camera=True, footer_lpe=(xs[0], xs[1], 0.0))
        left = footer_extent(b, st, "NoActionButtonPosition")[0]
        right = W - footer_extent(b, st, "CameraButtonPosition")[1]
        if left == target and right == target:
            break
        xs[0] -= (left - target) / S
        xs[1] += (right - target) / S
    else:
        raise ValueError("footer: margins do not converge")
    st = dict(stock, camera=True, footer_lpe=(xs[0], xs[1], 0.0))
    on = footer_extent(b, st, "CameraButtonPosition")[2]
    off = footer_extent(b, dict(st, camera=False), "DisabledCameraButtonPosition")[2]
    widen = ((on[2] - on[0]) - (off[2] - off[0])) / S
    st = dict(stock, camera=False, footer_lpe=(xs[0], xs[1], widen))
    if W - footer_extent(b, st, "DisabledCameraButtonPosition")[1] != target:
        raise ValueError("footer: the disabled camera's margin differs")
    print("footer: margin %d px, 何もしない x %.2f, camera x %.2f, disabled widened %.2f units"
          % (target, xs[0], xs[1], widen))
    return (xs[0], xs[1], widen), target


def bake_footer(b):
    st = dict(BASE)
    img, r, root = b.tree(st)
    f = root.find(FOOTER[:-1])
    in_f = b.under([f])
    in_cam = b.under([f.find(n) for n in CAMERA_NODES])
    b.add("FOOTER", b.render(st, lambda n, a, k: in_f(n, a, k) and not in_cam(n, a, k))[0])
    skin = f.find("DateModeSkin")
    na = f.find("NoActionButtonPosition")
    x0, y0, x1, y1 = node_rect(r, na.children[0].find("ButtonSize/ButtonImagePosition"))
    b.const("constexpr int FOOTER_TOP = %d;   // DateModeSkin's top: particles are clipped above it"
            % int(math.floor(r.node_px[id(skin)][1])))
    b.const("constexpr int NASHI_X0 = %d, NASHI_Y0 = %d, NASHI_X1 = %d, NASHI_Y1 = %d;   // 何もしない button"
            % (x0, y0, x1, y1))
    focus_frame(b, "FOCUS_NASHI", (x0, y0, x1, y1))
    rects = []
    for name, node, camera in (("CAMERA_ON", "CameraButtonPosition", True),
                               ("CAMERA_OFF", "DisabledCameraButtonPosition", False)):
        s = dict(BASE, camera=camera)
        img, r, root = b.tree(s)
        n = root.find(FOOTER + node)
        b.add(name, b.render(s, b.under([n]))[0])
        rects.append(node_rect(r, n.children[0].find("ButtonSize/ButtonImagePosition")))
    if rects[0] != rects[1]:
        raise ValueError("camera: enabled %s and disabled %s rects differ" % rects)
    b.const("constexpr int CAM_X0 = %d, CAM_Y0 = %d, CAM_X1 = %d, CAM_Y1 = %d;   // カメラ button (both states)"
            % rects[0])


def focus_frame(b, name, rect, pad=3):
    """the D-pad focus: EVERY's pink selection frame (datecommand_select_frame, 9-slice) around a button."""
    x0, y0, x1, y1 = rect
    refs = b.L.env.find_named("Sprite", "^datecommand_select_frame$")
    ref = (refs[0][0], refs[0][1])
    n = ed.UINode("Focus", True, dict(amin=(0, 0), amax=(0, 0), pos=(0, 0), size=(0, 0), pivot=(0, 0),
                                      scale=(1, 1)))
    n.image = dict(sprite_ref=ref, sprite="datecommand_select_frame", color=(1, 1, 1, 1), type=1, preserve=False,
                   fill_center=False, fill_method=0, fill_amount=1, fill_origin=0, clockwise=True, material=None,
                   enabled=True)
    r = ed.Renderer(b.L, S, (W, H), (0, 0), canvas_h=H / S)
    img = np.zeros((H, W, 4))
    rect_u = ((x0 - pad) / S, (H - (y1 + pad)) / S, (x1 + pad) / S, (H - (y0 - pad)) / S)
    r.draw_image(img, n.image, rect_u, (1, 1, 0, 0), 1.0, n)
    return b.add(name, img)


def bake_dialog(b, model_names):
    """the card window for 1..3 rows, a row's skeleton, its dynamic parts and their anchors."""
    rows3 = [dict(name="あ", lp=999, rate=100, tension=1)] * 3
    win, origins = [], []
    for n in (1, 2, 3):
        st = dict(BASE, selected=3, dialog=True, rows=rows3[:n])
        img, r, root = b.tree(st)
        d = root.find("SafeAreaPanel/DateOptionUI/CommandSelector/DialogRoot").children[0]
        bg = d.find("Window/NodeRoot/Background")
        win.append(b.add("DLG_WIN_%d" % n, b.render(st, b.under([bg]))[0]))
        nr = d.find("Window/NodeRoot")
        rows = [k for k in nr.children if k.name == "CommandInvokableCard"]
        origins.append([node_rect(r, k)[:2] for k in rows])
        if n == 1:
            row = rows[0]
            base = row.find("TransparentBase")
            ox, oy = node_rect(r, row)[:2]
            dyn = {base.find("CommandName"), base.find("Tension/TensionValue"),
                   base.find("SuccessRate/SuccessRateValue"),
                   base.find("SuccessRate/SuccsessRateBase/SuccsessRateContentNormal")}
            dyn |= {base.find("TensionIcons/CardTension%d" % k) for k in range(1, 5)}
            row_p = b.paths[id(row)]
            dyn_p = {b.paths[id(x)] for x in dyn}

            def keep_static(node, anc, kind):
                p = Baker.chain_path(anc + (node,))
                inrow = p == row_p or p.startswith(row_p + "/")
                return inrow and not any(p == d or p.startswith(d + "/") for d in dyn_p)
            b.add("ROW_SKEL", b.render(st, keep_static)[0], (ox, oy))
            fill = base.find("SuccessRate/SuccsessRateBase/SuccsessRateContentNormal")
            fid = b.add("ROW_RATEFILL", b.render(st, b.only([fill]))[0], (ox, oy))
            fx0, fy0, fx1, fy1 = node_rect(r, fill)
            ticons = []
            for k in range(1, 5):
                stk = dict(st, rows=[dict(rows3[0], tension=k)])
                imk, rk, rootk = b.tree(stk)
                dk = rootk.find("SafeAreaPanel/DateOptionUI/CommandSelector/DialogRoot").children[0]
                rowk = [x for x in dk.find("Window/NodeRoot").children if x.name == "CommandInvokableCard"][0]
                ticons.append(b.add("ROW_TENSION_%d" % k,
                                    b.render(stk, b.only([rowk.find("TransparentBase/TensionIcons/CardTension%d" % k)]))[0],
                                    (ox, oy)))
            btn = base.find("DecideButtonPosition").children[0].find("ButtonSize/ButtonImagePosition")
            bx0, by0, bx1, by1 = node_rect(r, btn)
            fr = focus_frame(b, "FOCUS_DECIDE", (bx0, by0, bx1, by1))
            b.const("constexpr int ROW_FILL_X = %d, ROW_FILL_W = %d;   // success gauge fill, from the row origin"
                    % (fx0 - ox, fx1 - fx0))
            b.const("const u16 kRowTension[4] = {%s};" % ",".join(map(str, ticons)))
            b.const("constexpr int ROW_BTN_X0 = %d, ROW_BTN_Y0 = %d, ROW_BTN_X1 = %d, ROW_BTN_Y1 = %d;   "
                    "// 決定, from the row origin" % (bx0 - ox, by0 - oy, bx1 - ox, by1 - oy))
            b.const("constexpr int ROW_H = %d;" % int(round(100 * S)))
            for key, path, chars, right in (("LPV", "Tension/TensionValue", "+0123456789", True),
                                            ("RATE", "SuccessRate/SuccessRateValue", "0123456789 %", True)):
                n2 = base.find(path)
                it = next(i for i in r.last_items if i[3] is n2 and i[2] == "text")
                plan = dict(r.last_plans[it[1]])
                plan["x1"] -= ox
                plan["x0"] -= ox
                plan["base0"] -= oy
                bake_glyphs(b, "ROW_" + key, n2.tmp, plan, chars, right)
            nm = base.find("CommandName")
            it = next(i for i in r.last_items if i[3] is nm and i[2] == "text")
            rx0, ry0, rx1, ry1 = node_rect(r, base)
            room = (rx1 - 2) - (r.to_px_rect(it[4], it[5])[0])
            name_ids = {}
            for cname in sorted(model_names):
                tm = dict(nm.tmp, text=cname)
                plan = r.text_plan(tm, it[4], it[5], ed.ROW_MIN_PX)
                wpx = plan["x1"] - plan["x0"]
                if wpx > room:
                    plan = r.text_plan(tm, it[4], it[5], None, sc=max(plan["sc"] * room / wpx, ed.MIN_FIT_PX / plan["pt"]))
                ni = np.zeros((H, W, 4))
                r.draw_text(ni, tm, it[4], it[5], 1.0, plan)
                name_ids[cname] = b.add("NAME_%d" % len(name_ids), ni, (ox, oy), mask=True)
            col = nm.tmp["color"]
            b.const("constexpr u32 ROW_NAME_TINT = 0x%06x;" % (int(round(col[0] * 255)) | int(round(col[1] * 255)) << 8
                                                               | int(round(col[2] * 255)) << 16))
    b.const("const u16 kDlgWin[3] = {%s};" % ",".join(map(str, win)))
    b.const("const s16 kDlgRowXY[3][3][2] = {%s};   // [rows - 1][k] = row k's origin" % ",".join(
        "{%s}" % ",".join("{%d,%d}" % (o[k] if k < len(o) else (0, 0)) for k in range(3)) for o in origins))
    return name_ids


PRESS_TIMES = (0.067, 0.133, 0.2)


def bake_buttons(b):
    clip = b.scr.clip("BtnDefault_NormalToPressed")
    st = dict(BASE, selected=3, dialog=True, rows=[dict(name="あ", lp=999, rate=100, tension=1)])
    rows_ids, nashi_ids = [], []
    for t in PRESS_TIMES:
        img, r, root = b.tree(st)
        d = root.find("SafeAreaPanel/DateOptionUI/CommandSelector/DialogRoot").children[0]
        row = [x for x in d.find("Window/NodeRoot").children if x.name == "CommandInvokableCard"][0]
        ox, oy = node_rect(r, row)[:2]
        btn = row.find("TransparentBase/DecideButtonPosition").children[0]
        ed.apply_clip(btn, clip, t)
        na = root.find("SafeAreaPanel/ScenarioFooter/NoActionButtonPosition").children[0]
        ed.apply_clip(na, clip, t)
        rows_ids.append(b.add("PRESS_DECIDE_%d" % len(rows_ids), b.render_tree(root, b.under([btn])), (ox, oy)))
        nashi_ids.append(b.add("PRESS_NASHI_%d" % len(nashi_ids), b.render_tree(root, b.under([na])), (0, 0)))
    cam_ids = []
    for t in PRESS_TIMES:
        img, r, root = b.tree(dict(BASE, camera=True))
        cam = root.find(FOOTER + "CameraButtonPosition").children[0]
        ed.apply_clip(cam, clip, t)
        cam_ids.append(b.add("PRESS_CAMERA_%d" % len(cam_ids), b.render_tree(root, b.under([cam])), (0, 0)))
    b.const("const u16 kPressDecide[3] = {%s}, kPressNashi[3] = {%s};   // press frames (30 fps)"
            % (",".join(map(str, rows_ids)), ",".join(map(str, nashi_ids))))
    b.const("const u16 kPressCamera[3] = {%s};   // the enabled カメラ's press frames (30 fps)"
            % ",".join(map(str, cam_ids)))


def bake_skinship(b):
    st = dict(BASE, skinship=True)
    img, r, root = b.tree(st)
    cs = root.find("SafeAreaPanel/DateOptionUI/CommandSelector")
    btn = cs.find("SkinshipStartBtn")
    sk = btn.find("RootPosition/SkinshipStart")
    sk.active = True
    b.remember(root)
    img2 = ed.Renderer(b.L, S, (W, H), PRESET["origin"], canvas_h=PRESET["canvas"][1], min_text_px=MIN_PX)
    img2.keep = b.under([btn])
    i2 = img2.render(root)
    sid = b.add("SKIN_START", i2)
    x0, y0, x1, y1 = node_rect(r, btn.find("RootPosition"))
    b.const("constexpr int SKIN_X0 = %d, SKIN_Y0 = %d, SKIN_X1 = %d, SKIN_Y1 = %d;   // touch area" % (x0, y0, x1, y1))
    return sid


SKIN_PAK = os.path.join(WORK, "ui", "date_skin.pak")
SKIN_WIDGETS = [
    ("SkinshipPointGuage", "698a1751ed1c73344a3a3ff998a9c159",
     [("spguage_idle", 1), ("spguage_PointUp1", None), ("spguage_PointUp3", None), ("spguage_PointFull", None)]),
    ("SkinshipStartBtn", "2cab714a239485e4fb1293bf263fd3da",
     [("sbstart_fillGuarge", None), ("sbstart_fillGuarge_end", 1), ("sbstart_idle", 1)]),
]
SKIN_FILL_NONE, SKIN_FILL_GAUGE = 255, 254
PS_TILE_PX, PS_MAX_OPS = 24, 24


def skin_angle_map(w, h, px, py):
    """Image.FillMethod.Radial360, origin Top, clockwise: per pixel the fill amount at which it shows (0..252 for 0..1), around the rect centre (px, py)."""
    ys, xs = np.mgrid[0:h, 0:w]
    dx, dy = xs + 0.5 - px, ys + 0.5 - py
    th = np.mod(np.arctan2(dx, -dy), 2 * np.pi) / (2 * np.pi)
    out = np.zeros((h, w, 4))
    out[..., 3] = np.floor(th * 253) / 255.0
    return out


def bake_puppets(b, pak_path, specs, tag):
    import copy
    pak = Pak()
    Wc, Hc = PRESET["canvas"]
    sprites = {}

    def add_sprite(p, ox, oy):
        if float(np.abs(p[..., :3] - p[..., 3:4]).max()) < 2.0 / 255:
            return pak.add("%s_%d" % (tag, len(pak.sprites)), p, ox, oy, Pak.FMT_A8)
        return pak.add("%s_%d" % (tag, len(pak.sprites)), p, ox, oy, Pak.FMT_RGBA)

    def node_sprite(n):
        key = (n.image["sprite"], tuple(n.rt["size"]), tuple(n.rt["pivot"]), n.image["type"])
        if key in sprites:
            return sprites[key]
        m = copy.copy(n)
        m.children = []
        m.active = True
        m.rt = dict(n.rt, pos=(0.0, 0.0), scale=(1.0, 1.0), amin=(0.5, 0.5), amax=(0.5, 0.5))
        m.image = dict(n.image, color=(1.0, 1.0, 1.0, 1.0), fill_amount=1.0, enabled=True, material=None)
        cv = ed.UINode("Root", True, dict(amin=(0, 0), amax=(0, 0), pos=(0, 0), size=(Wc, Hc), pivot=(0, 0),
                                          scale=(1, 1)))
        cv.children = [m]
        rr = ed.Renderer(b.L, S, (W, H), PRESET["origin"], canvas_h=Hc, min_text_px=MIN_PX)
        im = rr.render(cv)
        x0, y0, x1, y1 = rr.node_px[id(m)]
        pvx = x0 + (x1 - x0) * n.rt["pivot"][0]
        pvy = y1 - (y1 - y0) * n.rt["pivot"][1]
        p, cx0, cy0 = b.crop(im)
        if p is None:
            sprites[key] = None
            return None
        sid = add_sprite(p, int(round(cx0 - pvx)), int(round(cy0 - pvy)))
        if n.image["type"] == 3:
            amap = skin_angle_map(p.shape[1], p.shape[0], (x0 + x1) / 2.0 - cx0, (y0 + y1) / 2.0 - cy0)
            pak.add("%s_%d_FILL" % (tag, sid), amap, 0, 0, Pak.FMT_A8)
        sprites[key] = sid
        return sid

    def text_sprite(n):
        """a TMP node through the composer (its prefab text), pivot = rect centre."""
        key = ("TMP", n.name)
        if key in sprites:
            return sprites[key]
        m = copy.copy(n)
        m.children = []
        m.active = True
        m.rt = dict(n.rt, pos=(0.0, 0.0), scale=(1.0, 1.0), amin=(0.5, 0.5), amax=(0.5, 0.5), pivot=(0.5, 0.5))
        cv = ed.UINode("Root", True, dict(amin=(0, 0), amax=(0, 0), pos=(0, 0), size=(Wc, Hc), pivot=(0, 0),
                                          scale=(1, 1)))
        cv.children = [m]
        ed.DateScreen.localize(cv)
        rr = ed.Renderer(b.L, S, (W, H), PRESET["origin"], canvas_h=Hc, min_text_px=MIN_PX)
        im = rr.render(cv)
        x0, y0, x1, y1 = rr.node_px[id(m)]
        p, cx0, cy0 = b.crop(im)
        if p is None:
            sprites[key] = None
            return None
        sprites[key] = add_sprite(p, int(round(cx0 - (x0 + x1) / 2.0)), int(round(cy0 - (y0 + y1) / 2.0)))
        return sprites[key]

    def particle_sprite(sim, tile):
        """a texture-sheet tile of a particle system at PS_TILE_PX, keyed by texture and tile."""
        key = ("PS", id(sim.texture) if not hasattr(sim, "tex_key") else sim.tex_key, tile)
        if key in sprites:
            return sprites[key]
        im = ed.Renderer.resize(sim.tile_image(tile), PS_TILE_PX, PS_TILE_PX)
        sprites[key] = add_sprite(im, -(PS_TILE_PX // 2), -(PS_TILE_PX // 2))
        return sprites[key]

    clips_out, frames_out, ops_out = [], [], []
    for spec in specs:
        fn, path, ctrl, clips = spec[:4]
        mover = spec[4] if len(spec) > 4 else None
        base = b.L.subtree(fn, path)
        allclips = {c.name: c for c in b.scr.controller_clips(ctrl)}
        for name, nfr in clips:
            clip = allclips[name]
            n = nfr or max(1, int(round(clip.length * FPS)))
            clips_out.append((len(frames_out), n))
            frame_ops = []
            ps_track = {}
            for f in range(n):
                t = f / float(FPS)
                tree = copy.deepcopy(base)
                tree.active = True
                ed.apply_clip(tree, clip, t)
                tree.active = True
                paths, rels = {}, {}
                for p_, nd in tree.walk():
                    rel = p_.split("/", 1)[1] if "/" in p_ else ""
                    paths[ed.eu.crc(rel)] = nd
                    rels[id(nd)] = rel
                rot, fill, psprops = {}, {}, {}
                for h, cls, prop, vals in clip.sample(t):
                    nd = paths.get(h)
                    if nd is None:
                        continue
                    if prop == "euler":
                        rot[id(nd)] = vals[2]
                    elif prop == "m_FillAmount":
                        fill[id(nd)] = vals[0]
                    elif prop.startswith("?"):
                        psprops.setdefault(id(nd), {})[int(prop[1:], 16)] = vals[0]
                ops = []

                def walk(nd, wx, wy, wsx, wsy, alpha, psize, ppiv):
                    if not nd.active:
                        return
                    if nd.rt:
                        ax = (nd.rt["amin"][0] - ppiv[0]) * psize[0]
                        ay = (nd.rt["amin"][1] - ppiv[1]) * psize[1]
                        lx, ly = ax + nd.rt["pos"][0], ay + nd.rt["pos"][1]
                        if mover and nd.name == mover[0]:
                            mdx, mdy = mover[1](t)
                            lx, ly = ax + mdx, ay + mdy
                        wx, wy = wx + wsx * lx, wy + wsy * ly
                        wsx, wsy = wsx * nd.rt["scale"][0], wsy * nd.rt["scale"][1]
                        size, piv = nd.rt["size"], nd.rt["pivot"]
                    else:
                        tf = getattr(nd, "tf", None)
                        if tf is not None:
                            wx, wy = wx + wsx * tf[0], wy + wsy * tf[1]
                            wsx, wsy = wsx * tf[2], wsy * tf[3]
                        size, piv = (0.0, 0.0), (0.5, 0.5)
                    if nd.cg_alpha is not None:
                        alpha *= nd.cg_alpha
                    if nd.has_ps:
                        ps_track.setdefault(rels[id(nd)], {})[f] = (wx, wy, abs(wsx), psprops.get(id(nd), {}))
                    sid = None
                    a, col, fl = alpha, (1.0, 1.0, 1.0), SKIN_FILL_NONE
                    if nd.image and nd.image.get("enabled", True) and nd.image["sprite"]:
                        c = list(nd.image["color"])
                        mat = nd.image.get("material")
                        if mat and mat.startswith("Eff_"):
                            c[:3] = [x * 2.0 for x in c[:3]]
                        a = alpha * max(0.0, min(1.0, c[3]))
                        col = tuple(max(0.0, min(1.0, x)) for x in c[:3])
                        sid = node_sprite(nd)
                        if nd.image["type"] == 3:
                            if nd.name == "skinship_gauge_bar":
                                fl = SKIN_FILL_GAUGE
                            else:
                                fl = int(round(max(0.0, min(1.0, fill.get(id(nd), nd.image["fill_amount"]))) * 253))
                    elif nd.tmp and nd.tmp.get("enabled", True):
                        sid = text_sprite(nd)
                    if sid is not None and a > 0.004 and abs(wsx) > 1e-3 and abs(wsy) > 1e-3 and fl != 0:
                        ops.append((sid, int(round(wx * S * 16)), int(round(-wy * S * 16)),
                                    int(round(wsx * 256)), int(round(wsy * 256)),
                                    int(round(rot.get(id(nd), 0.0) * 16)), int(round(a * 255)), fl,
                                    tuple(int(round(x * 255)) for x in col)))
                    for ch in nd.children:
                        walk(ch, wx, wy, wsx, wsy, alpha, size, piv)

                walk(tree, 0.0, 0.0, 1.0, 1.0, 1.0, (0.0, 0.0), (0.5, 0.5))
                frame_ops.append(ops)
            for k, (rel, track) in enumerate(sorted(ps_track.items())):
                node = base.find(rel) if rel else base
                sim = ps_burst.load_system(b.L, fn, node, seed=101 + k)
                first = min(track)

                def emitter(f, track=track):
                    if f in track:
                        x, y, sc, _ = track[f]
                        return x, y, sc, True
                    return 0.0, 0.0, 1.0, False

                def props_at(f, track=track):
                    return track[f][3] if f in track else {}
                plist = sim.run(n, FPS, emitter, props_at, first)
                for f, parts in enumerate(plist):
                    parts = sorted(parts, key=lambda p: -p[3][3] * p[2])[:PS_MAX_OPS]
                    for (x, y, size, col, tile) in parts:
                        px = size * S
                        if px < 0.75 or col[3] < 0.02:
                            continue
                        sid = particle_sprite(sim, tile)
                        sc = int(round(px / PS_TILE_PX * 256))
                        if sc < 1:
                            continue
                        frame_ops[f].append((sid, int(round(x * S * 16)), int(round(-y * S * 16)), min(sc, 65535),
                                             min(sc, 65535), 0, int(round(col[3] * 255)), SKIN_FILL_NONE,
                                             tuple(int(round(c * 255)) for c in col[:3])))
            for ops in frame_ops:
                frames_out.append((len(ops_out), len(ops)))
                ops_out += ops
    blob = bytearray(struct.pack("<HHH", len(clips_out), len(frames_out), len(ops_out)))
    for c in clips_out:
        blob += struct.pack("<HH", *c)
    for fr in frames_out:
        blob += struct.pack("<HH", *fr)
    for (sid, x, y, sx, sy, rot, a, fl, col) in ops_out:
        blob += struct.pack("<HhhHHhBBBBB3x", sid, x, y, sx, sy, rot, a, fl, col[0], col[1], col[2])
    wb = 1024
    hb = (len(blob) + wb - 1) // wb
    blob += bytes(wb * hb - len(blob))
    pak.ids[tag + "_OPS"] = len(pak.sprites)
    pak.sprites.append((tag + "_OPS", Pak.FMT_A8, wb, hb, 0, 0, bytes(blob), None))
    size = pak.write(pak_path)
    print("%s: %d bytes, %d sprites, %d clips, %d frames, %d ops" % (pak_path, size, len(pak.sprites),
                                                                   len(clips_out), len(frames_out), len(ops_out)))
    return len(pak.sprites)


def bake_skin_puppets(b):
    """The skinship gauge and start button (6.27): date_skin.pak."""
    st = dict(BASE, skinship=True)
    img, r, root = b.tree(st)
    cs = root.find("SafeAreaPanel/DateOptionUI/CommandSelector")
    rx0, ry0, rx1, ry1 = r.node_px[id(cs.find("SkinshipPointGuage/RootPosition"))]
    b.const("constexpr int SKIN_CX16 = %d, SKIN_CY16 = %d;   // the widgets' root (RootPosition centre), 1/16 px"
            % (int(round((rx0 + rx1) * 8)), int(round((ry0 + ry1) * 8))))
    specs = [(ed.F_OPTION, "DateOptionUI/CommandSelector/%s/RootPosition" % part, ctrl, clips)
             for part, ctrl, clips in SKIN_WIDGETS]
    n = bake_puppets(b, SKIN_PAK, specs, "SKIN")
    b.const("constexpr int SKIN_SPRITES = %d;   // date_skin.pak: sprites + the draw-list block (last)" % n)
    b.const("enum SkinClip { SKC_G_IDLE, SKC_G_UP1, SKC_G_UP3, SKC_G_FULL, SKC_S_FILL, SKC_S_END, SKC_S_IDLE };")
    b.const("constexpr int SKIN_SLIDE16 = %d, SKIN_SLIDE_MS = 300;   // the slide-in: 180 units above, 1/16 px"
            % int(round(180 * S * 16)))


FX_PAKS = [os.path.join(WORK, "ui", "date_fx%d.pak" % k) for k in (1, 2, 3)]
F_USE_EFFECT = "6a2ff6da909c28949aee0d93d7be47e7"
FX_WIDGETS = [("ResultNormal", "a3ee704f894dd844c9ccd2482a5deda6", (0, 667, 1000, 1650)),
              ("ResultGood", "4ff848e54365bfe4e8490cd91215afae", (0, 1217, 1550, 2117)),
              ("ResultSpecial", "94f89f9306a9c2346bedeae2597f9f7b", (0, 1167, 1500, 2150))]


FX_START_MOVE = {"ResultNormal": 0.25, "ResultGood": 0.55, "ResultSpecial": 0.833}


def bake_fx_puppets(b):
    st = dict(BASE, skinship=True)
    img, r, root = b.tree(st)
    cs = root.find("SafeAreaPanel/DateOptionUI/CommandSelector")
    rx0, ry0, rx1, ry1 = r.node_px[id(cs.find("SkinshipPointGuage/RootPosition"))]
    dx_u = ((rx0 + rx1) / 2.0 - W / 2.0) / S
    dy_u = -((ry0 + ry1) / 2.0 - H / 2.0) / S

    def mover(t0):
        def f(t):
            u = (t - t0) / 0.6666667
            if u <= 0:
                return 0.0, 0.0
            u = min(1.0, u)
            return dx_u * u, dy_u * u * u
        return ("Trail_SRT", f)
    specs = [(F_USE_EFFECT, "CommandUseEffect/%s" % part, ctrl, [(part, None)], mover(FX_START_MOVE[part]))
             for part, ctrl, _ in FX_WIDGETS]
    ns = [bake_puppets(b, FX_PAKS[k], [specs[k]], "FX%d" % (k + 1)) for k in range(3)]
    b.const("const u16 kFxSprites[3] = {%s};   // date_fx1..3.pak: sprites + the draw-list block (last)"
            % ",".join(map(str, ns)))
    b.const("// per clip: OnSeOut, OnGuageUp, OnPointUp, OnFinishAnimation (ms, the clips' events)")
    b.const("const u16 kFxEvents[3][4] = {%s};" % ",".join("{%d,%d,%d,%d}" % ev for _, _, ev in FX_WIDGETS))
    b.const("constexpr int FX_CX16 = %d, FX_CY16 = %d;   // the effect's centre: the screen's" % (W * 8, H * 8))


def bake_noaction(b):
    """DateCommandNoActionDialog: its window (the dim is drawn by the plugin)."""
    L = b.L
    d = b.scr.fresh("4e2b92338529bc2438e16a8f26e60664", "DateCommandNoActionDialog")
    win = d.find("Window")
    msg = win.find("Message")
    if msg.tmp:
        msg.tmp["text"] = ed.loc("TEXT_DateCommand_NoActionDialog_Notice", msg.tmp["text"])
    ed.DateScreen.localize(d)
    root = ed.UINode("Canvas", True, dict(amin=(0, 0), amax=(0, 0), pos=(0, 0), size=PRESET["canvas"], pivot=(0, 0),
                                          scale=(1, 1)))
    root.children.append(d)
    r = ed.Renderer(L, S, (W, H), PRESET["origin"], canvas_h=PRESET["canvas"][1], min_text_px=MIN_PX)
    img = r.render(root)
    b.add("NOACTION", img)
    btn = win.find("DecideButton")
    x0, y0, x1, y1 = node_rect(r, btn)
    b.const("constexpr int NOACT_BTN_X0 = %d, NOACT_BTN_Y0 = %d, NOACT_BTN_X1 = %d, NOACT_BTN_Y1 = %d;"
            % (x0, y0, x1, y1))
    focus_frame(b, "FOCUS_NOACT", (x0, y0, x1, y1))


def bake_tutorial(b):
    rects = None
    for pg in range(1, 6):
        st = dict(BASE, tutorial=pg)
        img, r, root = b.tree(st)
        tut = root.find("SafeAreaPanel/DialogBg")
        d = tut.find("ImageTutorialDialog")
        in_tut = b.under([tut])
        in_arrows = b.under([d.find("LeftArrowPosition"), d.find("RightArrowPosition")])
        dimless = b.render(st, lambda n, a, k: in_tut(n, a, k) and not in_arrows(n, a, k))[0]
        b.add("TUT_%d" % pg, dimless, pak=b.tut)
        if pg == 2:
            d = tut.find("ImageTutorialDialog")
            def rr(path):
                return node_rect(r, d.find(path))
            rects = dict(prev=rr("PrevButtonPosition"), next=rr("NextButtonPosition"),
                         left=rr("LeftArrowPosition"), right=rr("RightArrowPosition"))
        if pg == 5:
            d = tut.find("ImageTutorialDialog")
            close_rect = node_rect(r, d.find("CloseButton_MultiPage").children[0])
    rects["close"] = close_rect
    for k, v in rects.items():
        b.const("constexpr int TUT_%s[4] = {%d, %d, %d, %d};" % (k.upper(), *v))
    st = dict(BASE, tutorial=2)
    img, r, root = b.tree(st)
    tut = root.find("SafeAreaPanel/DialogBg")
    d = tut.find("ImageTutorialDialog")
    vx0, vy0, vx1, vy1 = node_rect(r, d.find("Contents"))
    b.const("constexpr int TUT_VIEW[4] = {%d, %d, %d, %d};   // the page viewport (Contents)" % (vx0, vy0, vx1, vy1))
    page = d.find("Contents/Page")
    b.const("constexpr int TUT_STEP = %d;   // one page step in px: (page width + spacing 64) x S"
            % int(round((page.rt["size"][0] + 64.0) * S)))
    page.active = False
    bgimg = b.render_tree(root, b.under([tut]))
    patch = bgimg[vy0 + 2:vy1 - 2, vx0 + 2:vx1 - 2]
    mean = patch.reshape(-1, 4).mean(axis=0)
    spread = float(np.abs(patch - mean).max())
    print("tutorial viewport background", mean, "max deviation", spread)
    c = [int(round(min(1.0, max(0.0, x)) * 255)) for x in mean]
    b.const("constexpr u32 TUT_VIEW_BG = 0x%02x%02x%02x%02x;   // the window behind the pages "
            "(premultiplied 0xAABBGGRR)" % (c[3], c[2], c[1], c[0]))
    bake_tutorial_window(b)
    bake_tutorial_arrows(b)


def nine_of(p, tol=8.0 / 255):
    """the window as a 9-slice: the smallest left / right / top / bottom borders whose middle columns and rows each equal the middle one (within tol)."""
    h, w = p.shape[:2]
    mc, mr = w // 2, h // 2
    col_same = [float(np.abs(p[:, x] - p[:, mc]).max()) <= tol for x in range(w)]
    row_same = [float(np.abs(p[y] - p[mr]).max()) <= tol for y in range(h)]
    L = mc
    while L > 0 and col_same[L - 1]:
        L -= 1
    R = mc
    while R < w - 1 and col_same[R + 1]:
        R += 1
    T = mr
    while T > 0 and row_same[T - 1]:
        T -= 1
    B = mr
    while B < h - 1 and row_same[B + 1]:
        B += 1
    cols = list(range(0, L)) + [L] + list(range(R + 1, w))
    rows = list(range(0, T)) + [T] + list(range(B + 1, h))
    dev = max(float(np.abs(p[:, L:R + 1] - p[:, L:L + 1]).max()), float(np.abs(p[T:B + 1] - p[T:T + 1]).max()))
    return p[rows][:, cols], L, w - 1 - R, T, h - 1 - B, dev


def bake_tutorial_window(b):
    """DialogBgBase.OpenAsync / CloseAsync of the tutorial's ContentSizeSetPopUp (6.26): the window alone (no detail) scales in y about its centre from 0.001 / h to 1 (close: back) while the dim goes from clear to its colour, linear, 0.175 s."""
    st = dict(BASE, tutorial=2)
    img, r, root = b.tree(st)
    tut = root.find("SafeAreaPanel/DialogBg")
    bg = tut.find("Background")
    win = b.render_tree(root, b.under([bg]))
    p, x0, y0 = b.crop(win)
    nine, L, R, T, B, dev = nine_of(p)
    h, w = p.shape[:2]
    print("tutorial window %dx%d at (%d, %d): 9-slice L %d R %d T %d B %d, %dx%d, middle deviation %.4f"
          % (w, h, x0, y0, L, R, T, B, nine.shape[1], nine.shape[0], dev))
    b.pak.add("TUT_WIN", nine, x0, y0, Pak.FMT_RGBA)
    bx0, by0, bx1, by1 = r.node_px[id(bg)]
    b.const("constexpr int TUT_WIN_W = %d, TUT_WIN_H = %d, TUT_WIN_L = %d, TUT_WIN_R = %d, TUT_WIN_T = %d, "
            "TUT_WIN_B = %d;   // the window's full size and 9-slice borders (px)" % (w, h, L, R, T, B))
    b.const("constexpr int TUT_WIN_CY2 = %d;   // its scale pivot (Background's centre), y x 2" % int(round(by0 + by1)))
    b.const("constexpr int TUT_POP_MS = 175;   // DialogBgBase.openDialogDuration")


def bake_tutorial_arrows(b):
    """the side arrows (LeftArrowPosition / RightArrowPosition) and their Animators' clips LeftButtonPosition / RightButtonPosition (1 s loops of anchoredPosition.x)."""
    st = dict(BASE, tutorial=2)
    img, r, root = b.tree(st)
    d = root.find("SafeAreaPanel/DialogBg/ImageTutorialDialog")
    ids = []
    for side, node, clipname, ctrl in (("L", "LeftArrowPosition", "LeftButtonPosition", "f13d8734a3300964fbe910c14e2cf6dd"),
                                       ("R", "RightArrowPosition", "RightButtonPosition", "284b302502cf23c42b43bc78e2fb9d56")):
        n = d.find(node)
        arrow = n.children[0]
        base = arrow.rt["pos"][0]
        ids.append(b.add("TUT_ARROW_" + side, b.render_tree(root, b.under([n]))))
        clip = next(c for c in b.scr.controller_clips(ctrl) if c.name == clipname)
        xs = []
        for f in range(30):
            v = None
            for hh, cls, prop, vals in clip.sample(f / 30.0):
                if prop == "m_AnchoredPosition.x":
                    v = vals[0]
            xs.append(int(round((v - base) * S)))
        print("arrow %s sway (px, 30 fps): %s" % (side, xs))
        b.const("const s8 kTutArrow%s[30] = {%s};   // %s.x at 30 fps, px from the drawn place"
                % (side, ",".join(map(str, xs)), clipname))
    b.const("constexpr u16 TUT_ARROW_SPR[2] = {%d, %d};" % tuple(ids))


EFFECT = "DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/EffectRoot/DateCommandSelectEffect01/Local_SRT/"
CURSOR = "DateOptionUI/CommandSelector/BottomAnchor/CommandSelectorUI/CommandCursorPosition/" \
         "SchoolCommandSelectArrowEffect01/Local_SRT/Select_SRT/"
ROW = "DateOptionUI/CommandSelector/DialogRoot/DateCommandCardSelectDialog/Window/NodeRoot/CommandInvokableCard/" \
      "TransparentBase/"
DRAW_ORDER = (
    ("PILLAR", (EFFECT + "ComandSelectBg_SRT/bg_img",)),
    ("CURSOR", (CURSOR + "select_img",)),
    ("CURSOR_SIDES", tuple(CURSOR + n for n in ("select_arrow_l_img", "select_arrow_r_img", "Arrow_L_SRT",
                                                "Arrow_R_SRT"))),
    ("HEADER", ("DateOptionUI/CommandSelector/HeaderInfos",)),
    ("DIALOG", ("DateOptionUI/CommandSelector/DialogRoot",)),
    ("ROW_RATE", (ROW + "SuccessRate",)),
    ("ROW_BUTTON", (ROW + "DecideButtonPosition",)),
    ("ROW_TENSION", (ROW + "TensionIcons",)),
    ("SKIN", ("DateOptionUI/CommandSelector/SkinshipPointGuage", "DateOptionUI/CommandSelector/SkinshipStartBtn")),
    ("FOOTER", ("ScenarioFooter",)),
    ("NASHI_BUTTON", ("ScenarioFooter/NoActionButtonPosition",)),
    ("CAMERA", ("ScenarioFooter/DisabledCameraButtonPosition", "ScenarioFooter/CameraButtonPosition")),
    ("PARTICLES", (EFFECT + "ComandSelectBg_SRT/Plus01_ptcl",)),
    ("ICON", (EFFECT + "Icon_SRT",)),
    ("LABEL", (EFFECT + "Label_SRT",)),
    ("TUTORIAL", ("HideBackImage", "DialogBg")),
    ("TUT_ARROWS", ("DialogBg/ImageTutorialDialog/LeftArrowPosition", "DialogBg/ImageTutorialDialog/RightArrowPosition")),
)


def bake_draw_order(b):
    """each node's rank in the reference renderer's draw list (canvas sorting order, then tree order: every_date_ui.Renderer.render) of a screen that shows all of them."""
    rows = [dict(name="あ", lp=999, rate=100, tension=1)]
    st = dict(BASE, selected=3, skinship=True, dialog=True, rows=rows, tutorial=2)
    img, r, root = b.tree(st)
    items = sorted(r.last_items, key=lambda it: (it[0], it[1]))
    paths = []
    for it in items:
        p = "/".join(n.name for n in it[7] + (it[3],))
        for pre in ("Canvas/", "SafeAreaPanel/"):
            if p.startswith(pre):
                p = p[len(pre):]
        paths.append(p)
    ranks = []
    for name, prefixes in DRAW_ORDER:
        hit = [i for i, p in enumerate(paths) if any(p == q or p.startswith(q + "/") for q in prefixes)]
        if not hit:
            raise ValueError("draw order: nothing drawn under " + name)
        ranks.append("DZ_%s = %d" % (name, min(hit)))
    b.const("// the nodes' ranks in EVERY's draw order (gen_date_ui.bake_draw_order; dateui.cpp kNodes)")
    b.const("constexpr int %s;" % ", ".join(ranks))


def sprite_ref(b, name):
    refs = b.L.env.find_named("Sprite", "^%s$" % name)
    return (refs[0][0], refs[0][1])


def guard_sprites(b):
    """sprite_guard.py on the date bake: every client sprite the renders read (the loader's cache; the tutorial pages are EVERY's own decrypted PNGs, not sprites) must be used by EVERY's UI, and the per-type families must be consistent."""
    import sprite_guard
    import every_ui
    use = sprite_guard.usage()
    for t in range(1, 6):
        for k, ref in zip(("default", "active", "disabled"), b.scr.info[t][1:]):
            if ref:
                use.setdefault(b.L.sprite(ref)[3], []).append("DateCommandInfoArray[%d].%s" % (t, k))
    trees = [b.tree(dict(BASE, tutorial=1))[2], b.tree(dict(BASE, tutorial=2))[2], b.tree(BASE)[2]]
    for root in trees:
        for path, n in every_ui.walk(root):
            if n.image and n.image.get("sprite"):
                use.setdefault(n.image["sprite"], []).append("date tree:" + path)
    size = {}
    for ref, (im, _border, _ppu, name) in b.L.sprites.items():
        if ref[0] != "png":
            size[name] = im.size
    sets = [("command buttons", [b.L.sprite(b.scr.info[t][1])[3] for t in range(1, 6)], None)]
    sprite_guard.check(set(size), sets, lambda n: size[n] if n in size else
                       b.L.sprite(sprite_ref(b, n))[0].size)


def main():
    import every_comm
    model = every_comm.Model()
    names = set()
    for c in model.cards:
        cmd = model.commands.get((c["gid"], c["cmd"]))
        if cmd:
            names.add(cmd["name"])
    b = Baker()
    b.const("// Generated by plugin/tools/gen/gen_date_ui.py - do not edit.")
    b.const("// EVERY's date command screen baked from tools/every/ui/every_date_ui.py (book grip, 240 x 320).")
    BASE["footer_lpe"], margin = solve_footer(b)
    b.const("constexpr int FOOTER_MARGIN = %d;   // the footer's outer margins (px), EVERY's own (solve_footer)"
            % margin)
    bake_header(b)
    centres = bake_effects(b)
    bake_cursor(b, centres)
    centre_on_button(b)
    bake_particles(b, centres)
    bake_footer(b)
    name_ids = bake_dialog(b, names)
    bake_buttons(b)
    bake_skinship(b)
    bake_skin_puppets(b)
    bake_fx_puppets(b)
    bake_noaction(b)
    bake_tutorial(b)
    bake_draw_order(b)
    cmds = sorted(model.commands.items())
    b.const("const u16 kCmdNameSprite[%d] = {%s};   // kCmds index -> NAME sprite (0xffff none)" % (
        len(cmds), ",".join(str(name_ids.get(c["name"], 0xffff)) for _, c in cmds)))
    for prefix, chars, ids, advs, ax, base, tint, right in GLYPH_RUNS:
        b.const("const DateGlyphRun k%s = {\"%s\", {%s}, {%s}, %d, %d, 0x%06x, %d};" % (
            prefix.title().replace("_", ""), chars, ",".join(map(str, ids)), ",".join(map(str, advs)),
            int(round(ax * 16)), int(round(base)), tint, 1 if right else 0))
    head = ["struct DateGlyphRun { const char *chars; u16 sprite[16]; u16 adv16[16]; s32 x16; s16 base; u32 tint; "
            "u8 right; };   // anchor x (1/16 px), baseline"]
    sids = ["enum DateSprite : u16 {"] + ["    DSPR_%s = %d," % (s[0], i) for i, s in enumerate(b.pak.sprites)] + \
        ["    DSPR_COUNT = %d};" % len(b.pak.sprites)]
    tids = ["enum DateTutSprite : u16 {"] + ["    DTUT_%s = %d," % (s[0], i) for i, s in enumerate(b.tut.sprites)] + \
        ["    DTUT_COUNT = %d};" % len(b.tut.sprites)]
    guard_sprites(b)
    os.makedirs(os.path.dirname(INC), exist_ok=True)
    open(INC, "w", encoding="utf-8", newline="\n").write("\n".join(b.inc[:2] + sids + tids + head + b.inc[2:]) + "\n")
    n1 = b.pak.write(PAK)
    n2 = b.tut.write(TUT_PAK)
    print("%s: %d bytes, %d sprites; %s: %d bytes; %s" % (PAK, n1, len(b.pak.sprites), TUT_PAK, n2, INC))
    import layout as lay
    lay.write_elements("gen_date_ui")


if __name__ == "__main__":
    main()
