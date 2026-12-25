# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The 成長チャレンジ's deck-card pop-ups as EVERY shows them."""
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs

import growth_mock as gm
import cards_sub_mock as csm
import dailyplay_mock as dp
import every_date_ui as ed
import every_growth as eg
import every_school as es
import every_ui as eu
import gen_cards_ui as gc
import ps_burst
from gen_comm_ui import Pak

S, BW, BH = gm.S, gm.BW, gm.BH
FPS = 30
OUTW = os.environ.get("SCHOOL_UI_OUT") or gc.WORK
PAK = os.path.join(OUTW, "ui", "school_cardpop.pak")
ART = os.path.join(OUTW, "ui", "school_cardart.pak")
INC = os.path.join(OUTW, "gen", "school_cardpop.inc")
SA4 = "sharedassets4.assets"
CLIP_ON = 223
PILL = {"mid": 1466, "small": 1503}
EFFECT = ("SceneSchool_SceneObject/SceneSchool/Canvas/UIBase/CommandResult/SameAsCommandSelector/CardPositions/"
          "CardPos1/CardPosY1/SchoolCommandExecuteCardEffect01")
SLOTS = {1: [(0, -130)],
         2: [(-111, -130), (111, -130)],
         3: [(-222, -130), (0, -130), (222, -130)],
         4: [(-258, -154), (-86, -108), (86, -154), (258, -108)],
         5: [(-257, -154), (-127, -108), (0, -154), (127, -108), (257, -154)]}
NODE = {"mid": dict(art=(200, 250), sh=(236, 286), sh_y=-6, shadow="school_cardset_bg"),
        "small": dict(art=(168, 210), sh=(203, 244), sh_y=0, shadow="school_cardset_bg_s")}
EXEC_Y = (438.0, 398.0)
EXEC_DX = 140.0
CARD_UNITS = 130.0
BG_BORDER = (8, 150, 8, 150)
PS_TILE_PX, PS_MAX_OPS = 24, 24


def L():
    return gc.L()


def render(root, w, h):
    root.rt = dict(root.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), pivot=(0.5, 0.5))
    r = ed.Renderer(L(), S, (w, h), (w / 2.0, 0.0), canvas_h=h / (2.0 * S), min_text_px=8)
    return r.render(root)


def crop(p):
    ys, xs = np.where(p[..., 3] > 1.0 / 512)
    if not len(xs):
        return None, 0, 0
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return p[y0:y1, x0:x1].copy(), int(x0), int(y0)


def centred(pak, name, img, fmt=Pak.FMT_RGBA):
    """img rendered with its anchor at the canvas centre: the sprite placed from that anchor."""
    p, x0, y0 = crop(img)
    h, w = img.shape[:2]
    return pak.add(name, p, int(round(x0 - w / 2.0)), int(round(y0 - h / 2.0)), fmt)


def value(clip, t, path, prop, default):
    h = eu.crc(path)
    for hh, _cls, p, vals in clip.sample(t):
        if hh == h and p == prop:
            return vals[0]
    return default


def max_card_pct():
    """the largest '＋N%' a deck card can show (every card, every kind, every school cell opened, her own)."""
    m = eg.cards()
    best = 0
    for c in m:
        n = len(eg.tree(c))
        for k in range(1, 14):
            best = max(best, int(es.card_bonus_pct(c, n, k, True)))
    return best


def main():
    pak, art = Pak(), Pak()
    lines = []
    const = lines.append

    _bot, rc, ox = dp.bottom_scene(active={"SelectedCommandBgRoot": False}, rects=["CardInformations"])
    cr = rc["CardInformations"]
    px0, py0 = ox + cr.x + cr.w / 2.0, cr.y
    const("// the selection (CardInformations): card k of n's centre (px), CardInfoNodeMiddle for 1..3, Small for 4..5")
    xy = []
    for n in range(1, 6):
        for dx, dy in SLOTS[n]:
            xy.append("{%d,%d}" % (int(round(px0 + dx * S)), int(round(py0 - dy * S))))
    const("const s16 kScpInfoXY[15][2] = {%s};   // n = 1: [0]; 2: [1..2]; 3: [3..5]; 4: [6..9]; 5: [10..14]" % ",".join(xy))
    shadows = {}
    for kind, nd in NODE.items():
        sh = gm.spr(nd["shadow"], int(round(nd["sh"][0] * S)), int(round(nd["sh"][1] * S)))
        shadows[kind] = pak.add("SHADOW_" + kind.upper(), sh, -(sh.shape[1] // 2),
                                -(sh.shape[0] // 2) + int(round(-nd["sh_y"] * S)), Pak.FMT_RGBA)
    const("constexpr u16 SCP_SHADOW_MID = %d, SCP_SHADOW_SMALL = %d;   // centred on the card (its y offset in)"
          % (shadows["mid"], shadows["small"]))
    m = eg.cards()
    for kind in ("mid", "small"):
        w, h = (int(round(v * S)) for v in NODE[kind]["art"])
        for i in range(len(m)):
            face = gm.gc.resample_arr(gm.card_face(i), w, h)
            art.add("ART_%s_%d" % (kind, i), face, -(w // 2), -(h // 2), Pak.FMT_565)
    const("constexpr u16 SCP_ART_MID = 0, SCP_ART_SMALL = %d;   // school_cardart.pak: + the card's index" % len(m))
    top = max_card_pct()
    fmt = csm.loc("LABEL_School_CommandInfo_BonusFormat", u"＋ {0}%")
    first = len(art.sprites)
    for kind in ("mid", "small"):
        for v in range(top + 1):
            root = L()._prefab_root(SA4, PILL[kind])
            for _p, nd in root.walk():
                if nd.tmp is not None:
                    nd.tmp["text"] = fmt.replace("{0}", str(v))
            centred(art, "PILL_%s_%d" % (kind, v), render(root, int(round(160 * S)) * 2, int(round(320 * S)) * 2))
    const("constexpr u16 SCP_PILL_MID = %d, SCP_PILL_SMALL = %d, SCP_PILL_MAX = %d;   // + N (0..max), on the card's"
          " centre" % (first, first + top + 1, top))
    const("constexpr u32 SCP_ART_SPRITES = %d;" % len(art.sprites))

    clip = eu.UIClip(L().env, SA4, CLIP_ON)
    n = int(round(clip.length * FPS)) + 1
    rows = []
    for f in range(n):
        t = f / float(FPS)

        def v(path, prop, d):
            return value(clip, t, path, prop, d)
        k8 = lambda x: int(round(max(0.0, min(1.0, x)) * 255))
        bg_on = v("Local_SRT/Bg_SRT/Bg_img", "m_Color.a", 0.0) > 0.002
        card_on = v("Local_SRT/Card_SRT", "m_IsActive", 0.0) > 0.5
        rows.append((int(round(v("Local_SRT/Bg_SRT", "m_AnchoredPosition.y", 0.0) * S * 16)),
                     int(round(v("Local_SRT/Bg_SRT", "m_SizeDelta.x", 151.0) * S * 16)),
                     int(round(v("Local_SRT/Bg_SRT", "m_SizeDelta.y", 309.0) * S * 16)),
                     k8(2 * v("Local_SRT/Bg_SRT/Bg_img", "m_Color.a", 0.0)) if bg_on else 0,
                     k8(2 * v("Local_SRT/Bg_SRT/Bg_img", "m_Color.r", 1.0) - 1),
                     int(round(v("Local_SRT/Card_SRT", "m_AnchoredPosition.y", 0.0) * S * 16)),
                     k8(v("Local_SRT/Card_SRT", "m_Alpha", 0.0) * min(1.0, 2 * v("Local_SRT/Card_SRT/Card_img",
                                                                                   "m_Color.a", 0.5))) if card_on else 0,
                     k8(2 * v("Local_SRT/Card_SRT/Card_img", "m_Color.r", 1.0) - 1)))
    const("// the execution (SchoolCommandExecuteCardEffect01 \"on\", 30 fps): the pillar's y, w, h (1/16 px, y up), alpha,"
          " white (its material's lift towards white: 0 none .. 255 white), the card's y (1/16 px, y up), alpha, white")
    const("struct ScpFx { s16 bgY, bgW, bgH; u8 bgA, bgWhite; s16 cardY; u8 cardA, cardWhite; };")
    const("const ScpFx kScpFx[%d] = {%s};" % (n, ",".join("{%d,%d,%d,%d,%d,%d,%d,%d}" % r for r in rows)))
    const("constexpr int SCP_FX_FRAMES = %d;" % n)
    const("constexpr u64 SCP_CARD_WAIT_MS = 350;      // CommandResult._cardWaitDuration: before the first card")
    const("constexpr u64 SCP_CARD_STAGGER_MS = 100;   // the next card 3 frames later")
    const("constexpr int SCP_CARD_PX = %d;             // Card_img 130 units" % int(round(CARD_UNITS * S)))
    const("const s16 kScpExecY[2] = {%d, %d};          // the odd / even cards' centre (px)"
          % (int(round(BH - EXEC_Y[0] * S)), int(round(BH - EXEC_Y[1] * S))))
    const("constexpr int SCP_EXEC_DX16 = %d;           // between cards (1/16 px), centred on the screen" % int(round(EXEC_DX * S * 16)))
    sw, shh = int(round(151 * S)), int(round(301 * S))
    bgs = gm.spr("school_command_jikkou_bg", sw, shh)
    bg_id = pak.add("BG", bgs, -(sw // 2), -(shh // 2), Pak.FMT_RGBA)
    const("constexpr u16 SCP_BG = %d;   // school_command_jikkou_bg, slices L T R B (px): {%s}" % (
        bg_id, ", ".join(str(int(round(b_ * S))) for b_ in BG_BORDER)))
    const("const u8 kScpBgSlice[4] = {%s};" % ", ".join(str(int(round(b_ * S))) for b_ in BG_BORDER))

    eff = L().subtree("level4", EFFECT)
    sprites = {}
    frame_ops = [[] for _ in range(n)]
    for k, name in enumerate(("Eff_Sparkle01_ptcl", "Eff_Sparkle02_ptcl")):
        node = eff.find("Local_SRT/Bg_SRT/" + name)
        sim = ps_burst.load_system(L(), "level4", node, seed=101 + k)
        rel = "Local_SRT/Bg_SRT/" + name
        act = [value(clip, f / float(FPS), rel, "m_IsActive", 0.0) > 0.5 for f in range(n)]
        first_f = act.index(True) if True in act else n

        def emitter(f):
            y = value(clip, f / float(FPS), "Local_SRT/Bg_SRT", "m_AnchoredPosition.y", 0.0)
            return 0.0, y, 1.0, act[f]

        def props_at(f, rel=rel):
            out = {}
            for hh, _cls, p, vals in clip.sample(f / float(FPS)):
                if hh == eu.crc(rel) and p.startswith("?"):
                    out[int(p[1:], 16)] = vals[0]
            return out
        plist = sim.run(n, FPS, emitter, props_at, first_f)
        for f, parts in enumerate(plist):
            parts = sorted(parts, key=lambda p: -p[3][3] * p[2])[:PS_MAX_OPS]
            for (x, y, size, col, tile) in parts:
                psz = size * S
                if psz < 0.75 or col[3] < 0.02:
                    continue
                key = (id(sim), tile)
                if key not in sprites:
                    im = ed.Renderer.resize(sim.tile_image(tile), PS_TILE_PX, PS_TILE_PX)
                    white = float(np.abs(im[..., :3] - im[..., 3:4]).max()) < 2.0 / 255
                    sprites[key] = pak.add("PTCL_%d_%d" % (k, tile), im, -(PS_TILE_PX // 2), -(PS_TILE_PX // 2),
                                           Pak.FMT_A8 if white else Pak.FMT_RGBA)
                sc = int(round(psz / PS_TILE_PX * 256))
                if sc < 1:
                    continue
                frame_ops[f].append((sprites[key], int(round(x * S * 16)), int(round(-y * S * 16)), min(sc, 65535),
                                     min(sc, 65535), 0, int(round(col[3] * 255)), 255,
                                     tuple(int(round(c * 255)) for c in col[:3])))
    blob = bytearray(struct.pack("<HHH", 1, n, sum(len(o) for o in frame_ops)))
    blob += struct.pack("<HH", 0, n)
    at = 0
    for ops in frame_ops:
        blob += struct.pack("<HH", at, len(ops))
        at += len(ops)
    for ops in frame_ops:
        for (sid, x, y, sx, sy, rot, a, fl, col) in ops:
            blob += struct.pack("<HhhHHhBBBBB3x", sid, x, y, sx, sy, rot, a, fl, col[0], col[1], col[2])
    wb = 1024
    hb = (len(blob) + wb - 1) // wb
    blob += bytes(wb * hb - len(blob))
    pak.ids["OPS"] = len(pak.sprites)
    pak.sprites.append(("OPS", Pak.FMT_A8, wb, hb, 0, 0, bytes(blob), None))
    const("constexpr u32 SCP_SPRITES = %d;   // the last: the sparkles' draw lists (puppet.hpp DrawPuppet, clip 0)"
          % len(pak.sprites))

    os.makedirs(os.path.dirname(PAK), exist_ok=True)
    os.makedirs(os.path.dirname(INC), exist_ok=True)
    pak.write(PAK)
    art.write(ART)
    with open(INC, "w", encoding="utf-8", newline="\n") as f:
        f.write("// generated by plugin/tools/gen/gen_cardpop_ui.py: the 成長チャレンジ's deck-card pop-ups\n")
        f.write("constexpr const char *SCP_PAK = \"sdmc:/lpdlc/ui/school_cardpop.pak\";\n")
        f.write("constexpr const char *SCP_ART_PAK = \"sdmc:/lpdlc/ui/school_cardart.pak\";\n")
        for s_ in lines:
            f.write(s_ + "\n")
    print("wrote %s (%d bytes), %s (%d sprites, %d bytes), %s" % (PAK, os.path.getsize(PAK), ART, len(art.sprites),
                                                                os.path.getsize(ART), INC))


if __name__ == "__main__":
    main()
