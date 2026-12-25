# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The 成長チャレンジ's command select as EVERY animates it (CommonUI.CommandSelector with one SchoolCommandSelectEffect01 per command, SchoolCommandSelectArrowEffect01 as the SELECT cursor)."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs

import growth_mock as gm
import dailyplay_mock as dp
import every_date_ui as ed
import every_school as es
import every_ui as eu
import gen_cards_ui as gc
from gen_comm_ui import Pak, premul

S, BW, BH = gm.S, gm.BW, gm.BH
FPS = 30
OUTW = os.environ.get("SCHOOL_UI_OUT") or gc.WORK
PAK = os.path.join(OUTW, "ui", "school_cmdsel.pak")
INC = os.path.join(OUTW, "gen", "school_cmdsel.inc")
SEL_EFFECT = ("level4", 2, 474)
SEL_ANIM = ("level4", 2, 235)
PREFAB_Y = 33.0
CURSOR_DY = 62.0
CURSOR_BOTTOM = -80.0
SELECTOR_H = 197.0
N = 5
ARROW_DY = -1


def env():
    return gc.L().env


def clips():
    tf, a = env().resolve(*SEL_ANIM)
    out = {}
    for cp in a.read_typetree()["m_AnimationClips"]:
        cf, co = env().resolve(tf, cp["m_FileID"], cp["m_PathID"])
        out[co.read_typetree()["m_Name"]] = eu.UIClip(env(), cf, co.path_id)
    return out


def value(clip, t, path, prop, default):
    h = eu.crc(path)
    for hh, _cls, p, vals in clip.sample(t):
        if hh == h and p == prop:
            return vals[0]
    return default


def render(root, w, h):
    """root centred on a w x h px canvas."""
    root.rt = dict(root.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), pivot=(0.5, 0.5))
    r = ed.Renderer(gc.L(), S, (w, h), (w / 2.0, 0.0), canvas_h=h / (2.0 * S), min_text_px=8)
    return r.render(root), r


def crop(p):
    ys, xs = np.where(p[..., 3] > 0)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return p[y0:y1, x0:x1].copy(), int(x0), int(y0)


def placed(img_w, img_h, x, y):
    return int(round(x - img_w / 2.0)), int(round(y - img_h / 2.0))


def circle_dy(eff0, w, h):
    """px from the effect's origin up to DecideEff_SRT's centre, as uGUI lays it out."""
    import copy
    e = copy.deepcopy(eff0)
    for p, nd in e.walk():
        nd.active = p == "SchoolCommandSelectEffect01" or p.endswith("/Local_SRT") or \
            p.endswith("/ComandSelectBg_SRT") or p.endswith("/DecideEff_SRT")
    dec = e.find("Local_SRT/ComandSelectBg_SRT/DecideEff_SRT")
    _img, r = render(e, w, h)
    _x0, y0, _x1, y1 = r.node_px[id(dec)]
    return int(round(h / 2.0 - (y0 + y1) / 2.0))


def scene_ui(active):
    act = {k: False for k in dp.BOTTOM_HIDE}
    act["SelectedCommandBgRoot"] = False
    act.update(active)
    return gm.prefab("level4", path=dp.SCENE, size=(750, BH / S), pad=0, exact=True, active=act)


def arrow_definitions():
    """CommandCursorLinear._definitions of level4's CommandInformations/CommandCursor: per n buttons the arrow's x (units) at each (its MonoBehaviour: _arrow PPtr, then Definition[] {float[] _xPositions})."""
    import struct
    for r in gc.L().load("level4"):
        for p, nd in r.walk():
            if not p.endswith("/" + dp.ARROW):
                continue
            for pid in nd.comp_pids:
                o = env().objects("level4")[pid]
                if o.type.name != "MonoBehaviour":
                    continue
                raw = bytes(o.get_raw_data())
                if gc.L().script_class("level4", raw) != "CommandCursorLinear":
                    continue
                off = 32 + 12
                count, = struct.unpack_from("<i", raw, off)
                off += 4
                out = []
                for _ in range(count):
                    k, = struct.unpack_from("<i", raw, off)
                    out.append([float(v) for v in struct.unpack_from("<%df" % k, raw, off + 4)])
                    off += 4 + 4 * k
                return out
    raise SystemExit("level4: no CommandCursorLinear on %s" % dp.ARROW)


class Bake:
    def __init__(self):
        self.pak = Pak()
        self.lines = []

    def const(self, s):
        self.lines.append(s)

    def add(self, name, img, ax, ay, cx, cy, fmt=Pak.FMT_RGBA):
        """img rendered with its anchor at (cx, cy) px of the canvas: the sprite placed at (ax, ay) on the screen."""
        p, x0, y0 = crop(img)
        return self.pak.add(name, p, int(round(ax + x0 - cx)), int(round(ay + y0 - cy)), fmt)


def main():
    import copy
    b = Bake()
    tf, _go = env().resolve(*SEL_EFFECT)
    eff0 = gc.L().subtree(tf, "SchoolCommandSelectEffect01")
    cl = clips()

    _bot, rc, ox = dp.bottom_scene(active={"SelectedCommandBgRoot": False}, rects=["SelectCommand/CommandSelector"])
    sel = rc["SelectCommand/CommandSelector"]
    cx0, cy0 = ox + sel.x + sel.w / 2.0, sel.y + sel.h / 2.0
    xn = [[cx0 + (j - (n - 1) / 2.0) * 140 * S for j in range(n)] for n in range(1, N + 1)]
    xs = xn[N - 1]
    ey = cy0 - PREFAB_Y * S
    face = dp.command_button(1, None)
    fpos = [placed(face.shape[1], face.shape[0], x, cy0) for x in xs]

    def table(name, rows, comment):
        b.const("const s16 %s[%d][%d] = {%s};   // %s" % (name, N, N, ", ".join(
            "{%s}" % ", ".join(str(v) for v in (r + [0] * (N - len(r)))) for r in rows), comment))
    b.const("constexpr int SCS_MAX = %d;             // SelectCommandLinear.MaxButtonNum; the tables are [n - 1][j]" % N)
    table("kScsBtnDx", [[placed(face.shape[1], face.shape[0], x, cy0)[0] - fpos[0][0] for x in r] for r in xn],
          "the faces (school_text.pak's PC_BUTTON, placed for button 0 of 5): button j of n at + its dx")
    b.const("constexpr int SCS_ROW_Y = %d;          // the row's centre (the buttons at rest)" % int(round(cy0)))
    b.const("constexpr int SCS_ROW_HALF = %d;       // CommandSelector's rect: %g units high (its raycast Image)"
            % (int(round(SELECTOR_H * S / 2)), SELECTOR_H))
    table("kScsBtnX", [[int(round(x)) for x in r] for r in xn],
          "the buttons' centres (EVERY's GetCommandIndex bands lie between)")

    e = copy.deepcopy(eff0)
    for p, nd in e.walk():
        keep = p.endswith("/Local_SRT") or p.endswith("/ComandSelectBg_SRT") or p.endswith("/ComandSelectBg_SRT/bg_img") \
            or p == "SchoolCommandSelectEffect01"
        nd.active = keep
        if p.endswith("/ComandSelectBg_SRT/bg_img"):
            nd.image["color"] = (1.0, 1.0, 1.0, 1.0)
    W, H = int(round(400 * S)) * 2, int(round(800 * S)) * 2
    img, _r = render(e, W, H)
    b.const("constexpr u16 SCS_PILLAR = %d;           // opaque; its alpha the clip's" % b.add("PILLAR", img, xs[0], ey, W / 2.0, H / 2.0))
    table("kScsEffDx", [[int(round(x)) - int(round(xs[0])) for x in r] for r in xn],
          "the effects (pillar, sparkles, circles) of button j of n")
    b.const("constexpr int SCS_EFF_Y = %d;          // the effects' row (_prefabPositionY 33): their lift 0" % int(round(ey)))
    b.const("constexpr int SCS_BTN_DY = %d;         // the faces' shift onto the effects' row (their tap rects too)"
            % (int(round(ey)) - int(round(cy0))))

    dec = eff0.find("Local_SRT/ComandSelectBg_SRT/DecideEff_SRT")
    circ = []
    for k, name in enumerate(("Circle_sprite", "Circle_sprite02")):
        nd = dec.find(name)
        spr, _border, ppu, _x = gc.L().sprite(nd.sr["sprite_ref"])
        side = spr.width / ppu * nd.tf[2] * S
        w = max(1, int(round(side)))
        tile = ed.Renderer.resize(premul(spr), w, w)
        m = np.zeros_like(tile)
        m[..., 3] = np.clip(tile[..., 3], 0, 1)
        circ.append(b.pak.add("CIRCLE%d" % (k + 1), m, -(w // 2), -(w // 2), Pak.FMT_A8))
    b.const("constexpr u16 SCS_CIRCLE1 = %d, SCS_CIRCLE2 = %d;   // A8, centred, at scale 1 (x 1/256 below)" % tuple(circ))
    b.const("constexpr int SCS_CIRCLE_DY = %d;      // the circles' centre above the effect's origin"
            % circle_dy(eff0, W, H))

    def frame(c, t):
        def v(path, prop, d):
            return value(c, t, path, prop, d)
        on_bg = v("Local_SRT/ComandSelectBg_SRT", "m_IsActive", 0.0) > 0.5 and \
            v("Local_SRT/ComandSelectBg_SRT/bg_img", "m_IsActive", 1.0) > 0.5
        dec_on = v("Local_SRT/ComandSelectBg_SRT/DecideEff_SRT", "m_IsActive", 0.0) > 0.5
        ptcl = v("Local_SRT/ComandSelectBg_SRT/Plus01_ptcl", "m_IsActive", 0.0) > 0.5
        sc = v("Local_SRT/ComandSelectBg_SRT/DecideEff_SRT", "scale", 1.0)
        a8 = lambda x: int(round(max(0.0, min(1.0, x)) * 255))
        return (int(v("Local_SRT", "m_AnchoredPosition.y", 0.0) * S),
                a8(2 * v("Local_SRT/ComandSelectBg_SRT/bg_img", "m_Color.a", 0.5)) if on_bg else 0,
                a8(2 * v("Local_SRT/Icon_SRT/Icon_img", "m_Color.a", 0.5)),
                a8(v("Local_SRT", "m_Alpha", 1.0)),
                1 if ptcl and on_bg else 0,
                int(round(sc * 256)) if dec_on else 0,
                a8(v("Local_SRT/ComandSelectBg_SRT/DecideEff_SRT/Circle_sprite", "m_Color.a", 0.0)) if dec_on else 0,
                a8(v("Local_SRT/ComandSelectBg_SRT/DecideEff_SRT/Circle_sprite02", "m_Color.a", 0.0)) if dec_on else 0)
    b.const("struct ScsEff { s8 lift; u8 pillar, button, alpha, ptcl; u16 scale; u8 c1, c2; };   // one 30 fps frame")
    for nm, cn in (("kScsOn", "selected_on"), ("kScsLoop", "selected_loop"), ("kScsOff", "selected_off"),
                   ("kScsDecide", "decide"), ("kScsHide", "unselected_hide"), ("kScsRest", "unselected_loop")):
        c = cl[cn]
        n = 1 if c.loop else int(round(c.length * FPS)) + 1
        tab = [frame(c, f / float(FPS)) for f in range(n)]
        b.const("const ScsEff %s[%d] = {%s};   // %s" % (nm, n, ",".join("{%d,%d,%d,%d,%d,%d,%d,%d}" % x for x in tab), cn))

    cur0 = gc.L().subtree(ed.F_CURSOR, "SchoolCommandSelectArrowEffect01")
    loop = None
    for pid, o in env().objects(ed.CURSOR_CONTROLLER).items():
        if o.type.name == "AnimatorController":
            cp = o.read_typetree()["m_AnimationClips"][0]
            cf, co = env().resolve(ed.CURSOR_CONTROLLER, cp["m_FileID"], cp["m_PathID"])
            loop = eu.UIClip(env(), cf, co.path_id)
    n = int(round(loop.length * FPS))
    CW, CH = int(round(382 * S)) + 8, int(round(67 * S)) + 8
    cy = cy0 + CURSOR_DY * S

    def part(f, names):
        c = copy.deepcopy(cur0)
        ed.apply_clip(c, loop, f / float(FPS))
        sel_ = c.find("Local_SRT/Select_SRT")
        for nd in sel_.children:
            nd.active = nd.active and nd.name in names
        return render(c, CW, CH)[0]
    label = b.add("CUR_LABEL", part(0, ("select_img",)), xs[0], cy, CW / 2.0, CH / 2.0)
    side = {"L": [], "R": []}
    seen = {}
    for f in range(n):
        for k, names in (("L", ("select_arrow_l_img", "Arrow_L_SRT")), ("R", ("select_arrow_r_img", "Arrow_R_SRT"))):
            im = part(f, names)
            sig = (k, np.round(im, 3).tobytes())
            if sig not in seen:
                seen[sig] = b.add("CUR_%s_%d" % (k, len([q for q in seen if q[0] == k])), im, xs[0], cy, CW / 2.0, CH / 2.0)
            side[k].append(seen[sig])
    b.const("constexpr u16 SCS_CUR_LABEL = %d;" % label)
    for k in ("L", "R"):
        b.const("const u16 kScsCursor%s[%d] = {%s};   // loop frame -> the %s side" % (k, n, ",".join(map(str, side[k])),
                                                                                  "left" if k == "L" else "right"))
    table("kScsCurDx", [[int(round(x)) - int(round(xs[0])) for x in r] for r in xn], "the cursor at button j of n")
    b.const("constexpr int SCS_CURSOR_DOWN = %d;    // _cursorBottom %g units: where the cursor comes up from / goes"
            % (int(round(-CURSOR_BOTTOM * S)), CURSOR_BOTTOM))

    defs = arrow_definitions()
    for n in range(1, N + 1):
        assert defs[n - 1] == [(j - (n - 1) / 2.0) * 140.0 for j in range(n)], (n, defs[n - 1])
    ua = scene_ui({dp.ARROW: True})
    ub = scene_ui({dp.ARROW: False})
    diff = np.abs(ua - ub).max(axis=-1) > 1e-6
    assert diff.any() and float(ub[..., 3][diff].max()) == 0.0, "the arrow lies over another part"
    spr = np.where(diff[..., None], ua, 0.0)
    b.const("constexpr u16 SCS_ARROW = %d;            // the 総合ボーナス arrow at x 0 (CommandCursorLinear._arrow)"
            % b.add("ARROW", spr, ox, ARROW_DY, 0, 0))
    table("kScsArrowDx", [[int(round(x * S)) for x in defs[n - 1]] for n in range(1, N + 1)],
          "the arrow at button j of n: CommandCursorLinear._definitions[n - 1]._xPositions[j] x S")

    e = copy.deepcopy(eff0)
    for p, nd in e.walk():
        nd.active = not (p.endswith("/ExecuteBg_SRT") or "/ExecuteBg_SRT/" in p or p.endswith("/DecideEff_SRT")
                         or p.endswith("/Label_SRT") or "/Label_SRT/" in p)
    ps = e.find("Local_SRT/ComandSelectBg_SRT/Plus01_ptcl")
    sim = ed.ParticleLoop(gc.L(), tf, ps)
    img, r = render(e, W, H)
    sx_, sy_, tx_, ty_ = r.node_A[id(ps)]
    A = (sx_ * ps.tf[2], sy_ * ps.tf[3], tx_ + sx_ * ps.tf[0], ty_ + sy_ * ps.tf[1])
    ocx, ocy = W / 2.0, H / 2.0
    sizes, frames = {}, []
    np_ = int(round(sim.period * FPS))
    for f in range(np_):
        lst = []
        for pt in sim.particles(f / float(FPS)):
            w = int(round(pt["size"] * abs(A[0]) * S))
            if w < 1 or pt["alpha"] <= 0.004:
                continue
            key = (pt["row"], pt["col"], w)
            if key not in sizes:
                tile = ed.Renderer.resize(sim.tile(pt["row"], pt["col"]), w, w) * sim.gain
                m = np.zeros_like(tile)
                m[..., 3] = np.clip(tile[..., 3], 0, 1)
                sizes[key] = b.pak.add("PTCL_%d_%d_%d" % key, m, -(w // 2), -(w // 2), Pak.FMT_A8)
            px, py = r.px(A[2] + A[0] * pt["x"], A[3] + A[1] * pt["y"])
            lst.append((int(round(px - ocx)), int(round(py - ocy)), sizes[key], int(round(pt["alpha"] * 255))))
        frames.append(lst)
    flat, index = [], []
    for lst in frames:
        index.append(len(flat))
        flat += lst
    index.append(len(flat))
    b.const("struct ScsPtcl { s16 x, y; u16 sprite; u8 alpha; };   // from the effect's origin at lift 0")
    b.const("const ScsPtcl kScsPtcl[%d] = {%s};" % (len(flat), ",".join("{%d,%d,%d,%d}" % x for x in flat)))
    b.const("const u16 kScsPtclIndex[%d] = {%s};" % (len(index), ",".join(map(str, index))))
    b.const("constexpr int SCS_PTCL_FRAMES = %d;" % np_)

    os.makedirs(os.path.dirname(PAK), exist_ok=True)
    os.makedirs(os.path.dirname(INC), exist_ok=True)
    b.pak.write(PAK)
    with open(INC, "w", encoding="utf-8", newline="\n") as f:
        f.write("// generated by plugin/tools/gen/gen_cmdsel_ui.py: the 成長チャレンジ's command select (school_cmdsel.pak)\n")
        f.write("constexpr const char *SCS_PAK = \"sdmc:/lpdlc/ui/school_cmdsel.pak\";\n")
        f.write("constexpr u32 SCS_SPRITES = %d;\n" % len(b.pak.sprites))
        for s in b.lines:
            f.write(s + "\n")
    print("wrote %s (%d sprites, %d bytes) and %s" % (PAK, len(b.pak.sprites), os.path.getsize(PAK), INC))


if __name__ == "__main__":
    main()
