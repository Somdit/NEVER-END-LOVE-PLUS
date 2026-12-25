# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the リタイア dialog of a running school challenge."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import growth_mock as gm
import cards_sub_mock as csm
import school_mock as sm
import gen_cards_ui as gc
import every_growth as eg
import every_school as es
from gen_comm_ui import Pak

S, BW, BH, TW, TH = gm.S, gm.BW, gm.BH, gm.TW, gm.TH
OUT = os.path.join(local_paths.WORK, "plugin", "host_interrupt")
APPROVED = os.path.join(local_paths.WORK, "plugin", "host_m2p")
F_RESTART = "cd47adac1380d334ea1f7eae7acabdbe"
F_BTN_DANGER = "fbd6e74eedc8ea94cbf85870fd216fbf"
RESTART_H = 206.0
NOTICE = csm.loc("LABEL_SchoolQuestRetireDialog_CountNotice", "リタイアしても回数は消費されません。")
DIM_A = 128
PRESS_A = 102


def button(kind, label):
    """btn_danger_m / btn_primary_m with its Label (ButtonBase.CreateWithLabel)."""
    b = gm.load(F_BTN_DANGER if kind == "danger" else gm.F_BTN[kind])
    gm.edit(b, texts={"ButtonImagePosition/Label": label})
    return b


def restart_dialog():
    """RestartConfirmDialog.SetValue without the lost-item notice (our missions hand out nothing before their result): NoticeBg with NOTICE."""
    d = gm.load(F_RESTART)
    gm.edit(d, active={"NoticeBg": True, "NoticeBg_LostItem": False}, texts={"NoticeBg/NoticeText": NOTICE})
    ft = d.find("Footer")
    gm.graft(ft.find("LeftButtonPosition"), button("danger", csm.loc("LABEL_SchoolQuestRestartDialog_Button_Retire", "リタイア")))
    gm.graft(ft.find("RightButtonPosition"), button("primary", csm.loc("LABEL_SchoolQuestRestartDialog_Button_Restart", "再開する")))
    return d, RESTART_H


class Ctx(object):

    def __init__(self):
        self.P = csm.Parts()
        csm.Parts.cards_cache = self.P.cards
        self.m = eg.cards()
        mine = [i for i, c in enumerate(self.m) if eg.girl_of(c) == 0]
        self.deck = sorted(mine, key=lambda i: -es.card_attr_pct(self.m[i], 1))[:5]
        self.level = sm.MOCK["level"]
        self._list = self._hud = None

    def list_bottom(self):
        """the running mission's bottom screen: スクールチャレンジ選択 with the running level focused (school_ui.cpp S_HUD: CHAL's list, Mission(s.level))."""
        if self._list is None:
            self._list = csm.screen_challenge(self.P, self.m, focus=self.level)[TH + 6:]
        return self._list

    def hud_top(self):
        if self._hud is None:
            self._hud = sm.top_turn(self.m, self.deck)
        return self._hud


def with_dialog(base):
    detail, h = restart_dialog()
    cv, _shown = gm.popup(base, detail, h)
    return cv


def screens(c):
    """[(file, caption, image)]."""
    top, base = c.hud_top(), c.list_bottom()
    return [("int_1_running_list", "1 実行中：スクールチャレンジ選択（行をタップ）", gm.pair(top, base)),
            ("int_2_restart_keep", "2 チャレンジ再開確認", gm.pair(top, with_dialog(base))),
            ("int_2c_restart_pressed", "2c リタイアを押下中", gm.pair(top, bake_compose(c, press="retire"))),
            ("int_3_after_retire", "3 リタイア後（結果画面なし）", csm.screen_challenge(c.P, c.m, focus=c.level))]


def render_only(tree, pred):
    """gm.render(tree, CANVAS) drawing only the items whose node path pred(path) accepts."""
    ed = gm.ed
    orig = ed.Renderer.render

    def render(r, root, bg=None):
        inner = getattr(r, "keep", None)

        def keep(node, anc, kind):
            p = "/".join(getattr(n, "name", "") for n in tuple(anc) + (node,))
            return pred(p) and (inner(node, anc, kind) if inner is not None else True)
        r.keep = keep
        try:
            return orig(r, root, bg)
        finally:
            r.keep = inner
    ed.Renderer.render = render
    try:
        return gm.render(tree, gm.CANVAS)
    finally:
        ed.Renderer.render = orig


def holder():
    detail, h = restart_dialog()
    return gm.popup_holder(detail, h + gm.POP_EXTRA)


def crop(p):
    a = p[..., 3] > 0.0
    ys, xs = np.where(a)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return p[y0:y1, x0:x1].copy(), int(x0), int(y0)


BTN_PATHS = {"retire": "/LeftButtonPosition/", "resume": "/RightButtonPosition/"}
_LAYERS = {}


def layers():
    """the dialog as the plugin draws it, each part rendered alone: the window (still) and the two buttons."""
    if _LAYERS:
        return _LAYERS
    root = holder().name
    full = gm.render(holder(), gm.CANVAS)
    dim = render_only(holder(), lambda p: p == root)
    still = render_only(holder(), lambda p: p != root and not any(b in p + "/" for b in BTN_PATHS.values()))
    btns = {k: render_only(holder(), lambda p, b=b: b in p + "/") for k, b in BTN_PATHS.items()}
    comp = dim.copy()
    for lay_ in (still, btns["retire"], btns["resume"]):
        gc.over(comp, lay_, 0, 0)
    err = float(np.abs(comp - full).max())
    print("  restart dialog: the layers over the dim vs the whole render: max error %.6f" % err)
    if err > 1.0 / 255:
        raise SystemExit("the dialog's layers do not compose its render")
    assert abs(float(dim[2, 2, 3]) - DIM_A / 255.0) < 1.0 / 255, float(dim[2, 2, 3])
    _LAYERS.update(still=still, **btns)
    return _LAYERS


def dimmed(base):
    """the base under ContentSizeSetPopUp's dim as the plugin's FillRect draws it (alpha DIM_A / 255)."""
    out = base.copy()
    out[..., :3] *= 1.0 - DIM_A / 255.0
    return out


def bake_compose(c, press=None):
    """the bottom screen as the plugin composes it: the list, the dim, the window, the buttons (press: that one pressed, as school_ui_draw.cpp OP_BTN at k = 1)."""
    L = layers()
    cv = dimmed(c.list_bottom())
    gc.over(cv, L["still"], 0, 0)
    for k in ("retire", "resume"):
        img, x, y = crop(L[k])
        sink = 1 if k == press else 0
        gc.over(cv, img, x, y + sink)
        if k == press:
            m = np.zeros_like(img)
            m[..., 3] = img[..., 3] * PRESS_A / 255.0
            gc.over(cv, m, x, y + sink)
    return cv


def bake(out_dir):
    c = Ctx()
    L = layers()
    pak = Pak()
    img, x, y = crop(L["still"])
    ops = [("OP_SPR", 0, pak.add("INTR_STILL", img, x, y, Pak.FMT_RGBA))]
    hits = ("retire", "resume")
    rects = {}
    for h, k in enumerate(hits):
        img, x, y = crop(L[k])
        ops.append(("OP_BTN", h, pak.add("INTR_B_%s" % k.upper(), img, x, y, Pak.FMT_RGBA)))
        pak.add("INTR_B_%s_M" % k.upper(), img, x, y, Pak.FMT_A8)
        rects[k] = (x, y, img.shape[1], img.shape[0])
    os.makedirs(os.path.join(out_dir, "ui"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "gen"), exist_ok=True)
    n = pak.write(os.path.join(out_dir, "ui", "school_intr.pak"))
    L_ = ["// Generated by plugin/tools/mock/interrupt_mock.py --bake - do not edit.",
          "// The school challenge's リタイア dialog (EVERY's RestartConfirmDialog)",
          "// over スクールチャレンジ選択 while a mission runs: ContentSizeSetPopUp's dim, the window, リタイア and",
          "// 再開する (sprite + press mask).",
          "constexpr const char *SCH_INTR_PAK = \"sdmc:/lpdlc/ui/school_intr.pak\";",
          "constexpr u32 SCH_INTR_SPRITES = %d;" % len(pak.sprites),
          "constexpr u8 SCH_INTR_DIM_A = %d;     // ContentSizeSetPopUp's root image: black at 0.5" % DIM_A,
          "enum : u8 {INTR_H_RETIRE = 0, INTR_H_RESUME = 1, INTR_HITS};",
          "constexpr SchOp kIntrOps[%d] = {%s};" % (len(ops), ", ".join("{%s, %d, %d, 0, 0}" % op for op in ops)),
          "constexpr int kIntrOpsN = %d;" % len(ops)]
    for k in hits:
        L_.append("constexpr UiRect INTR_%s = {%d, %d, %d, %d};" % ((k.upper(),) + rects[k]))
    open(os.path.join(out_dir, "gen", "school_intr.inc"), "w", encoding="utf-8", newline="\n").write("\n".join(L_) + "\n")
    base = np.clip(np.round(c.list_bottom()[..., :3] * 255), 0, 255).astype(np.uint8)
    open(os.path.join(out_dir, "gen", "school_intr_base.rgb"), "wb").write(base.tobytes())
    err = float(np.abs(bake_compose(c)[..., :3] - with_dialog(c.list_bottom())[..., :3]).max())
    print("  the draw list vs the mock: max error %.1f / 255" % (err * 255))
    if err > 2.0 / 255:
        raise SystemExit("the draw list does not compose the mock")
    print("wrote %s (%d bytes, %d sprites) and gen/school_intr.inc" % (os.path.join(out_dir, "ui", "school_intr.pak"),
                                                                       n, len(pak.sprites)))


def rgb(path):
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGB"), np.float64) / 255.0


def read_ppm(path):
    raw = open(path, "rb").read()
    parts = raw.split(b"\n", 3)
    w, h = map(int, parts[1].split())
    return np.frombuffer(parts[3], np.uint8)[:w * h * 3].reshape(h, w, 3).astype(np.float64) / 255.0


def diff(prefix):
    worst = 0.0
    for state, png in (("dialog", "int_2_restart_keep.png"), ("pressed", "int_2c_restart_pressed.png")):
        host = read_ppm("%s_%s_bot.ppm" % (prefix, state))
        d = np.abs(host - rgb(os.path.join(APPROVED, png))[TH + 6:]).max(axis=2)
        worst = max(worst, float(d.max()))
        print("  %-8s host vs reference: max %.0f / 255, %d px over 2" % (state, d.max() * 255, int((d > 2.0 / 255).sum())))
    if worst > 3.0 / 255:
        raise SystemExit("the host's dialog differs from the reference images")
    return worst


def main(argv):
    if "--bake" in argv:
        bake(argv[argv.index("--bake") + 1])
        return
    if "--diff" in argv:
        diff(argv[argv.index("--diff") + 1])
        return
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    c = Ctx()
    shots = []
    for name, cap, img in screens(c):
        path = os.path.join(out, name + ".png")
        gm.save(img, path)
        shots.append((cap, img))
        ref = os.path.join(APPROVED, name + ".png")
        if os.path.exists(ref):
            d = float(np.abs(rgb(path) - rgb(ref)).max())
            if d > 1.0 / 255:
                raise SystemExit("%s differs from the reference image by %.0f / 255" % (name, d * 255))
    gm.contact(shots, os.path.join(out, "contact.png"))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
