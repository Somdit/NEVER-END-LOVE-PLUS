# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Bakes the animated top-screen layers of a 成長チャレンジ round."""
import copy
import math
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs

import round_fx_mock as rf
from gen_comm_ui import Pak

gm, gc, dp, ed, eu, sm = rf.gm, rf.gc, rf.dp, rf.ed, rf.eu, rf.sm
S, TW, TH, FPS = rf.S, rf.TW, rf.TH, rf.FPS
OUTW = os.environ.get("SCHOOL_UI_OUT") or gc.WORK
PAK = os.path.join(OUTW, "ui", "school_roundfx.pak")
TXT = os.path.join(OUTW, "ui", "school_roundfx_text.pak")
INC = os.path.join(OUTW, "gen", "school_roundfx.inc")
KINDS = list(range(1, 15))
PART_BYTES = 32 << 10
PUPPET_BYTES = 8 << 10
XF_SMOOTH_MAX_PX = 160 * 160
FILL_NONE, FILL_ADD = 255, 253
REF_KIND, REF_SLOT = 4, 1
BG = "Local_SRT/ExecuteBg_SRT/Bg_SRT/"
CONTENT = "Local_SRT/ExecuteBg_SRT/Content_SRT/"
PLATE_PARTS = [("GRAY", BG + "caption_bg_gray_img", None), ("RAINBOW", BG + "caption_bg_rainbow_img", None),
               ("WHITE", BG + "caption_bg_mask/caption_bg_img", BG + "caption_bg_mask"),
               ("CIRCLE", BG + "circle_img", None), ("NAME", CONTENT + "Caption_text", None),
               ("LABEL", CONTENT + "SchoolComand_img", None), ("ZONE", CONTENT + "TimeZone_text", None),
               ("ICON", "Local_SRT/Icon_SRT/Icon_img", None)]
VARIES = {"NAME": "kind", "ICON": "kind", "ZONE": "slot"}
ON_FRAMES, OFF_FRAMES = 16, 11
TOL_STILL, TOL_MOVING = 0.03, 0.05
TOL_PUPPET_MEAN, TOL_PUPPET_SHARE = 4.0 / 255, 0.03


def crop(p, eps=1.0 / 512):
    ys, xs = np.where(p[..., 3] > eps)
    if not len(xs):
        return None, 0, 0
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return p[y0:y1, x0:x1].copy(), int(x0), int(y0)


def mono_colour(p):
    """the one straight colour of a picture whose pixels differ only in alpha (0..1 per channel), else None."""
    m = p[..., 3] > 0.1
    if not m.any():
        return (1.0, 1.0, 1.0)
    st = p[m][:, :3] / p[m][:, 3:4]
    return tuple(float(x) for x in st.mean(axis=0)) if float((st.max(axis=0) - st.min(axis=0)).max()) < 3.0 / 255 else None


def add_sprite(pak, name, p, ox, oy):
    """a sprite: a one-colour picture as an A8 mask drawn in its colour (a quarter of the bytes), else RGBA."""
    c = mono_colour(p)
    if c is None:
        return pak.add(name, p, ox, oy, Pak.FMT_RGBA), (255, 255, 255), p
    tint = tuple(k8(x) for x in c)
    a = np.round(np.clip(p[..., 3:4], 0, 1) * 255) / 255.0
    drawn = np.concatenate([a * (np.array(tint) / 255.0), a], 2)
    return pak.add(name, np.concatenate([a, a, a, a], 2), ox, oy, Pak.FMT_A8), tint, drawn


def sprite_bytes(p):
    return p.shape[0] * p.shape[1] * (4 if mono_colour(p) is None else 1)


def k8(x):
    return int(round(max(0.0, min(1.0, x)) * 255))


def node_chain(tree, path):
    out, n = [tree], tree
    for part in path.split("/"):
        n = n.find(part)
        out.append(n)
    return out


def node_alpha_white(tree, path):
    """the alpha the renderer draws the node with (its colour's, the Eff material's x2, its CanvasGroups') and its white lift (the Eff colour over 0.5: 0 none .. 1 white)."""
    chain = node_chain(tree, path)
    if not all(n.active for n in chain):
        return None
    a = 1.0
    for n in chain:
        if n.cg_alpha is not None:
            a *= n.cg_alpha
    nd = chain[-1]
    if nd.image is not None:
        c = list(nd.image["color"])
        eff = bool(nd.image.get("material") and nd.image["material"].startswith("Eff_"))
        a *= min(1.0, c[3] * (2.0 if eff else 1.0))
        white = max(0.0, 2.0 * min(c[:3]) - 1.0) if eff else 0.0
    else:
        a *= nd.tmp["color"][3]
        white = 0.0
    return a, white


def bake_plate(pak, txt, lines):
    clips = rf.caption_clips()
    on, off = clips["execute_on"], clips["execute_off"]
    eff = rf.plate_tree(REF_KIND, REF_SLOT)
    settled = rf.effect_at(eff, on, 1.0)
    rect_paths = [p for _n, p, _m in PLATE_PARTS] + [m for _n, _p, m in PLATE_PARTS if m]

    def rects_of(tree):
        _img, found = rf.plate_layer(tree, keep=lambda p: False, rects=rect_paths)
        return found

    def part_img(tree, path):
        return rf.plate_layer(tree, keep=lambda p, b=path.rsplit("/", 1)[1]: p.endswith("/" + b))

    base = rects_of(settled)
    wn = settled.find(BG + "caption_bg_mask")
    _im, border, ppu, _nm = rf.L().sprite(wn.image["sprite_ref"])
    cap = int(round(border[2] * 100.0 / ppu * S))
    _, w0 = node_alpha_white(settled, PLATE_PARTS[0][1])
    ids, sprites, lifts, tints = {}, {}, {}, {}
    for name, path, _m in PLATE_PARTS:
        lifts[name] = node_alpha_white(settled, path)[1]
        if name in VARIES:
            continue
        img, x, y = crop(part_img(settled, path))
        ids[name], tints[name], drawn = add_sprite(pak, "PLATE_" + name, img, x, y)
        sprites[name] = (drawn, x, y)
    first = {}
    for name, path, _m in PLATE_PARTS:
        if name not in VARIES:
            continue
        first[name] = len(txt.sprites)
        for v in (KINDS if VARIES[name] == "kind" else range(4)):
            tree = rf.effect_at(rf.plate_tree(v if VARIES[name] == "kind" else REF_KIND,
                                              v if VARIES[name] == "slot" else REF_SLOT), on, 1.0)
            img, x, y = crop(part_img(tree, path))
            txt.add("%s_%d" % (name, v), img, x, y, Pak.FMT_RGBA)
            if v == (REF_KIND if VARIES[name] == "kind" else REF_SLOT):
                sprites[name] = (img, x, y)

    def frame_rows(clip, n):
        rows = []
        for f in range(n):
            t = min(f / float(FPS), clip.length - 1e-4)
            tree = rf.effect_at(eff, clip, t)
            rc = rects_of(tree)
            row = []
            for name, path, mask in PLATE_PARTS:
                st = node_alpha_white(tree, path)
                if st is None or path not in rc or st[0] < 0.5 / 255:
                    row.append((0, 0, 0, 0, 0, 0))
                    continue
                r, b = rc[path], base[path]
                dx, dy = int(round(r[0] - b[0])), int(round(r[1] - b[1]))
                if mask:
                    mr, mb = rc[mask], base[mask]
                    x0 = -32768
                    x1 = sprites[name][1] + sprites[name][0].shape[1] + int(round(mr[0] + mr[2] - mb[0] - mb[2]))
                else:
                    x0, x1 = -32768, 32767
                row.append((dx, dy, x0, x1, k8(st[0]), k8(max(0.0, st[1] - lifts[name]))))
            rows.append(row)
        return rows
    on_rows, off_rows = frame_rows(on, ON_FRAMES), frame_rows(off, OFF_FRAMES)
    blob = bytearray()
    for row in on_rows + off_rows:
        for dx, dy, x0, x1, a, w in row:
            blob += struct.pack("<hhhbBB1x", dx, x0, x1, dy, a, w)
    tab = add_blob(pak, "PLATE_TAB", blob)

    stats, area = [], None
    for clip, rows in ((on, on_rows[::-1]), (off, off_rows)):
        for f, row in (zip(range(ON_FRAMES - 1, -1, -1), rows) if clip is on else enumerate(rows)):
            t = min(f / float(FPS), clip.length - 1e-4)
            mock = rf.plate_layer(snapped(rf.effect_at(eff, clip, t), settled))
            ours = gm.blank(TW, TH)
            for (name, _p, _m), (dx, dy, x0, x1, a, _w) in zip(PLATE_PARTS, row):
                if a:
                    gc.over(ours, part_drawn(sprites[name], dx, dy, x0, x1, a, cap if name == "WHITE" else 0), 0, 0)
            dd = np.abs(ours - mock).max(axis=2)
            if area is None:
                area = max(1, int((mock[..., 3] > 0).sum()))
            share = (dd > 16 / 255.0).sum() / float(area)
            still = (clip is on and f >= ON_FRAMES - 3) or (clip is off and (f == 0 or f >= 7))
            stats.append((clip.name, f, float(dd.max()), share, still))
            if os.environ.get("RFX_DUMP"):
                from PIL import Image
                sheet = np.concatenate([mock[300:400], ours[300:400], np.abs(ours - mock)[300:400] * 4], 1)
                sheet = np.clip(sheet[..., :3] + (1 - sheet[..., 3:4]) * 0.3, 0, 1)
                Image.fromarray(np.round(sheet * 255).astype(np.uint8)).save(
                    os.path.join(os.environ["RFX_DUMP"], "plate_%s_%02d.png" % (clip.name, f)))
            lim = TOL_STILL if still else TOL_MOVING
            if share > lim:
                raise SystemExit("plate %s f%d: %.1f %% of the settled plate's area differs from the effect by over 16 / 255"
                                 % (clip.name, f, share * 100))
    st = [x for x in stats if x[4]]
    mv = [x for x in stats if not x[4]]
    print("  plate: %d + %d frames against the effect rendered: still frames max %.0f / 255, %.2f %% of the pixels over "
          "16; moving frames max %.0f / 255, %.2f %% over 16" % (ON_FRAMES, OFF_FRAMES, max(x[2] for x in st) * 255,
                                                               max(x[3] for x in st) * 100, max(x[2] for x in mv) * 255,
                                                               max(x[3] for x in mv) * 100))
    lines.append("// the plate (SchoolCommandSelectEffect01 under SchoolCommandExecuteCaptionEffect01): its parts in "
                 "drawing order, the settled place baked in")
    lines.append("enum RfxPart { %s, RFX_PARTS };" % ", ".join("RFP_" + n for n, _p, _m in PLATE_PARTS))
    lines.append("// school_roundfx.pak's sprite per part (0xffff: from school_roundfx_text.pak, kind or zone)")
    lines.append("constexpr u16 kRfxPartSprite[RFX_PARTS] = {%s};" % ", ".join(
        str(ids.get(n, 0xffff)) for n, _p, _m in PLATE_PARTS))
    lines.append("constexpr u16 RFX_TX_ICON = %d, RFX_TX_NAME = %d, RFX_TX_ZONE = %d;   // + kind - 1 / + zone"
                 % (first["ICON"], first["NAME"], first["ZONE"]))
    lines.append("constexpr u32 RFX_TX_SPRITES = %d;" % len(txt.sprites))
    lines.append("const u8 kRfxPartTint[RFX_PARTS][3] = {%s};   // an A8 part's colour" % ", ".join(
        "{%d, %d, %d}" % tints.get(n, (255, 255, 255)) for n, _p, _m in PLATE_PARTS))
    lines.append("// RFX_PLATE_TAB: per frame (execute_on 0..%d, then execute_off 0..%d) and part: x, y shift (px), the "
                 "clip's columns x0..x1, alpha, white lift (0..255)" % (ON_FRAMES - 1, OFF_FRAMES - 1))
    lines.append("struct RfxPlate { s16 dx, x0, x1; s8 dy; u8 alpha, white, pad; };")
    lines.append("static_assert(sizeof(RfxPlate) == 10, \"RFX_PLATE_TAB's records\");")
    lines.append("constexpr int RFX_ON_FRAMES = %d, RFX_OFF_FRAMES = %d;" % (ON_FRAMES, OFF_FRAMES))
    lines.append("constexpr u16 RFX_PLATE_TAB = %d;" % tab)
    lines.append("constexpr int RFX_WHITE_CAP = %d;   // px: the white bar's mask (its own sliced sprite) rounds its "
                 "last columns with the sprite's own right end" % cap)
    lines.append("constexpr u64 RFX_OFF_MS = %d;            // execute_off's length" % int(round(off.length * 1000)))


def mask_coverage(img):
    """the mask's coverage per pixel of its sprite: a stencil (uGUI's Mask writes it wherever its graphic has any alpha), so the shape and not the alpha: 1 up to each row's last pixel with alpha."""
    a = img[..., 3]
    cov = np.zeros_like(a)
    for y in range(a.shape[0]):
        xs = np.where(a[y] > 1.0 / 512)[0]
        if len(xs):
            cov[y, :xs[-1] + 1] = 1.0
    return cov


def part_drawn(spr, dx, dy, x0, x1, a, cap):
    """a plate part on a TW x TH layer as the run time draws it: moved, at alpha, clipped to columns x0..x1."""
    img, x, y = spr
    lay = gm.blank(TW, TH)
    gc.over(lay, img * (a / 255.0), x + dx, y + dy)
    lay[:, :max(0, min(TW, x0))] = 0
    lay[:, max(0, min(TW, x1)):] = 0
    if cap:
        cov = mask_coverage(img)
        right = x + img.shape[1]
        for c in range(max(x0, x1 - cap), x1):
            if 0 <= c < TW:
                sc = right - (x1 - c) - x
                m = np.zeros(TH)
                y0 = y + dy
                m[max(0, y0):min(TH, y0 + img.shape[0])] = cov[max(0, -y0):min(img.shape[0], TH - y0), sc]
                lay[:, c] *= m[:, None]
    return lay


def snapped(tree, settled):
    """the effect with its moves from the settled state rounded to whole px (positions and widths): the run time draws the parts at whole px, the renderer at quarter px (its 4x supersampling)."""
    out = copy.deepcopy(tree)
    ref = {p: n for p, n in settled.walk()}
    for p, n in out.walk():
        r = ref.get(p)
        if not n.rt or r is None or not r.rt:
            continue
        pos = tuple(r.rt["pos"][k] + round((n.rt["pos"][k] - r.rt["pos"][k]) * S) / S for k in range(2))
        size = tuple(r.rt["size"][k] + round((n.rt["size"][k] - r.rt["size"][k]) * S) / S for k in range(2))
        n.rt = dict(n.rt, pos=pos, size=size)
    return out


def add_blob(pak, name, blob):
    """a data block as an A8 'sprite' 1024 bytes wide (rows padded): read through SpriteRow, so a banded one too."""
    wb = 1024
    hb = max(1, (len(blob) + wb - 1) // wb)
    blob = bytes(blob) + bytes(wb * hb - len(blob))
    pak.ids[name] = len(pak.sprites)
    pak.sprites.append((name, Pak.FMT_A8, wb, hb, 0, 0, blob, None))
    return pak.ids[name]


def bake_trail(pak, lines):
    clip = rf.ctrl_clips(rf.SA4, rf.TRAIL_CTRL)["on_zokusei04"]
    path, _end = rf.trail_path(clip)
    s0 = rf.trail_start()
    goals = {a: rf.goal_px(a) for a in range(1, 5)}
    lens = {a: math.hypot(goals[a][0] - s0[0], goals[a][1] - s0[1]) for a in goals}
    ref = max(lens, key=lambda a: lens[a])
    prm = rf.TrailParams()
    tr = rf.Trail(clip, path, s0, goals[ref], 11 + ref, prm)
    tex = rf.sparkle_texture()
    smax = int(round(prm.size[1] * rf.K * S))
    tiles = {}
    for s in range(2, max(2, smax) + 1):
        tl = rf.trail_tile(tex, s)
        tiles[s] = pak.add("TRAIL_%d" % s, tl, -(s // 2), -(s // 2), Pak.FMT_RGBA)
    frames, f = [], 0
    while True:
        for s in range(rf.SUB):
            ft = f - 1 + (s + 1) / float(rf.SUB)
            if ft >= -1e-9:
                tr.step(max(0.0, ft), 1.0 / (FPS * rf.SUB))
        vis = tr.visible(f)
        if f > 11 and not vis:
            break
        frames.append(vis)
        f += 1
    recs, heads = bytearray(), bytearray()
    n = 0
    worst = 0.0
    for fr in frames:
        heads += struct.pack("<HH", n, len(fr))
        for j, ox, oy, size, al, rank in fr:
            jq = int(round(j * 256))
            oq = (int(round(ox * 8)), int(round(oy * 8)))
            tile = max(2, int(round(size))) - 2
            assert 0 <= jq < 4096 and 0 <= tile < 16 and all(-32768 <= q < 32768 for q in oq)
            recs += struct.pack("<HBBhh", jq | tile << 12, min(255, int(rank * 256)), k8(al), oq[0], oq[1])
            worst = max(worst, abs(oq[0] / 8.0 - ox), abs(oq[1] / 8.0 - oy))
            n += 1
    hdr_rows = (len(heads) + 1023) // 1024
    tab = add_blob(pak, "TRAIL_TAB", bytes(heads) + bytes(hdr_rows * 1024 - len(heads)) + bytes(recs))
    print("  trail: %d frames, %d particles drawn in all (the most in a frame %d), %d tiles; table %d bytes, "
          "quantisation <= %.3f px" % (len(frames), n, max(len(x) for x in frames), len(tiles), 1024 * hdr_rows + len(recs),
                                      worst))
    keep = {a: min(256, int(round(256 * lens[a] / lens[ref]))) for a in goals}
    lines.append("// the trail (SchoolCommandExecuteTrailEffect01, Eff_Sparkle01_ptcl simulated once to box %d's goal, the "
                 "longest path): RFX_TRAIL_TAB's first %d row(s) per frame {u16 first record, u16 records}, then the "
                 "records 8 bytes, 128 a row" % (ref, hdr_rows))
    lines.append("struct RfxSpark { u16 jt; u8 rank, alpha; s16 ox8, oy8; };   // born at the path's frame (jt & 0xfff) "
                 "/ 256, its tile RFX_TRAIL_TILE0 + (jt >> 12) (that + 2 px), alpha, offset from there (1/8 px)")
    lines.append("static_assert(sizeof(RfxSpark) == 8, \"RFX_TRAIL_TAB's records\");")
    lines.append("constexpr u16 RFX_TRAIL_TAB = %d, RFX_TRAIL_TILE0 = %d;" % (tab, tiles[2]))
    lines.append("constexpr int RFX_TRAIL_FRAMES = %d, RFX_TRAIL_HEAD_ROWS = %d;" % (len(frames), hdr_rows))
    lines.append("const s16 kRfxPath[12][2] = {%s};   // Local_SRT's path over frames 0..11, Q12 of the clip's end"
                 % ", ".join("{%d, %d}" % (int(round(x * 4096)), int(round(y * 4096))) for x, y in path))
    lines.append("constexpr s16 RFX_START_X16 = %d, RFX_START_Y16 = %d;   // UIBase/TrailEffectStartPosition (1/16 px)"
                 % (int(round(s0[0] * 16)), int(round(s0[1] * 16))))
    lines.append("const s16 kRfxGoal16[4][2] = {%s};   // per box: ParamBase/TrailGoalPosition (1/16 px)" % ", ".join(
        "{%d, %d}" % (int(round(goals[a][0] * 16)), int(round(goals[a][1] * 16))) for a in range(1, 5)))
    lines.append("constexpr u16 kRfxKeep[4] = {%s};   // per box: a record shows when its rank < this (its path's share "
                 "of the simulated one's, 256 = all)" % ", ".join(str(keep[a]) for a in range(1, 5)))
    sim = rf.simulate_trails([ref], 30, seeds={ref: 11 + ref})
    for f in (6, 11, 20, 30):
        ours = place_trail(frames[f], ref, s0, goals, keep[ref], path) if f < len(frames) else []
        mock = sim[f][0][1] if sim[f] else []
        d = max([0.0] + [max(abs(a_[0] - b_[0]), abs(a_[1] - b_[1])) for a_, b_ in zip(ours, mock)])
        if len(ours) != len(mock) or d > 0.2:
            raise SystemExit("trail f%d: the records placed differ from the mock's trail (%d / %d particles, %.2f px)"
                             % (f, len(ours), len(mock), d))
    print("  trail: the records placed for box %d match the mock's simulation (frames 6, 11, 20, 30)" % ref)


def place_trail(fr, a, s0, goals, keep, path):
    """the records of a frame placed for box a as the run time places them (the path to its goal, the offsets)."""
    g = goals[a]
    out = []
    for j, ox, oy, size, al, rank in fr:
        if min(255, int(rank * 256)) >= keep:
            continue
        jq = round(j * 256) / 256.0
        nx, ny = rf.path_at(path, jq)
        out.append((s0[0] + (g[0] - s0[0]) * nx + round(ox * 8) / 8.0, s0[1] + (g[1] - s0[1]) * ny + round(oy * 8) / 8.0))
    return out


class Puppets:
    """sprites of image nodes (white at their own size, the pivot at the sprite's origin; halved when over PUPPET_BYTES, the ops' scale doubled) and per clip and frame the draw list."""

    def __init__(self, pak):
        self.pak, self.ids = pak, {}
        self.clips, self.frames, self.ops = [], [], []

    def node_sprite(self, nd, rel):
        key = (nd.image["sprite"], tuple(nd.rt["size"]), tuple(nd.rt["pivot"]))
        if key in self.ids:
            return self.ids[key]
        m = copy.copy(nd)
        m.children = []
        m.active = True
        m.rt = dict(nd.rt, pos=(0.0, 0.0), scale=(1.0, 1.0), amin=(0.5, 0.5), amax=(0.5, 0.5))
        m.image = dict(nd.image, color=(1.0, 1.0, 1.0, 1.0), material=None)
        units = (2.0 * nd.rt["size"][0] + 4 / S, 2.0 * nd.rt["size"][1] + 4 / S)
        root = ed.UINode("Root", True, dict(amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=units, pivot=(0.5, 0.5),
                                            scale=(1, 1)))
        root.children = [m]
        img = gm.render(root, units)
        h, w = img.shape[:2]
        p, x0, y0 = crop(img)
        res = 1
        while sprite_bytes(p) > PUPPET_BYTES:
            res *= 2
            p = gc.resample_arr(p, max(1, p.shape[1] // 2), max(1, p.shape[0] // 2))
        sid, tint, _drawn = add_sprite(self.pak, "PUP_%s_%d" % (rel.replace("/", "_"), len(self.pak.sprites)), p,
                                       int(round((x0 - w / 2.0) / res)), int(round((y0 - h / 2.0) / res)))
        self.ids[key] = (sid, res, tint)
        return self.ids[key]

    def tile(self, name, img, res=1):
        key = ("tile", name)
        if key not in self.ids:
            self.ids[key] = (self.pak.add(name, img, -(img.shape[1] // 2), -(img.shape[0] // 2), Pak.FMT_RGBA), res,
                             (255, 255, 255))
        return self.ids[key]

    def clip(self, frames):
        self.clips.append((len(self.frames), len(frames)))
        for ops in frames:
            self.frames.append((len(self.ops), len(ops)))
            self.ops += ops

    def block(self):
        blob = bytearray(struct.pack("<HHH", len(self.clips), len(self.frames), len(self.ops)))
        for c in self.clips:
            blob += struct.pack("<HH", *c)
        for fr in self.frames:
            blob += struct.pack("<HH", *fr)
        for (sid, x, y, sx, sy, rot, a, fl, col) in self.ops:
            blob += struct.pack("<HhhHHhBBBBB3x", sid, x, y, sx, sy, rot, a, fl, col[0], col[1], col[2])
        assert len(blob) <= PART_BYTES, "the puppets' draw lists must stay in one part (PuppetFrame reads them whole)"
        return add_blob(self.pak, "OPS", blob)


def walk_ops(pup, tree, skip, add_of):
    """the draw list of a tree: each active image node as an op at its pivot (px from the root's place, 1/16), its world scale, colour (the Eff material's x2, clamped as the renderer's tint) and CanvasGroup alpha."""
    ops = []

    def walk(nd, rel, wx, wy, wsx, wsy, alpha, psize, ppiv):
        if not nd.active or skip(rel):
            return
        if nd.rt and rel:
            ax = (nd.rt["amin"][0] - ppiv[0]) * psize[0]
            ay = (nd.rt["amin"][1] - ppiv[1]) * psize[1]
            wx, wy = wx + wsx * (ax + nd.rt["pos"][0]), wy + wsy * (ay + nd.rt["pos"][1])
            wsx, wsy = wsx * nd.rt["scale"][0], wsy * nd.rt["scale"][1]
            size, piv = nd.rt["size"], nd.rt["pivot"]
        elif nd.rt:
            wsx, wsy = wsx * nd.rt["scale"][0], wsy * nd.rt["scale"][1]
            size, piv = nd.rt["size"], nd.rt["pivot"]
        else:
            size, piv = (0.0, 0.0), (0.5, 0.5)
        if nd.cg_alpha is not None:
            alpha *= nd.cg_alpha
        if nd.image and nd.image.get("enabled", True) and nd.image.get("sprite"):
            c = list(nd.image["color"])
            if nd.image.get("material") and nd.image["material"].startswith("Eff_"):
                c = [x * 2.0 for x in c]
            a = alpha * max(0.0, min(1.0, c[3]))
            if a > 0.5 / 255 and abs(wsx) > 1e-3 and abs(wsy) > 1e-3:
                sid, res, tint = pup.node_sprite(nd, rel)
                ops.append((sid, int(round(wx * S * 16)), int(round(-wy * S * 16)), int(round(wsx * res * 256)),
                            int(round(wsy * res * 256)), 0, k8(a), FILL_ADD if add_of(rel) else FILL_NONE,
                            tuple(k8(max(0.0, min(1.0, x)) * t / 255.0) for x, t in zip(c[:3], tint))))
        for ch in nd.children:
            walk(ch, rel + "/" + ch.name if rel else ch.name, wx, wy, wsx, wsy, alpha, size, piv)
    walk(tree, "", 0.0, 0.0, 1.0, 1.0, 1.0, (0.0, 0.0), (0.5, 0.5))
    return ops


def bake_puppets(pak, lines):
    pup = Puppets(pak)
    tex = rf.sparkle_texture()
    goal = rf.ctrl_clips(rf.SA4, rf.GOAL_CTRL)["on_zokusei04"]
    last = 0
    for f in range(int(goal.length * FPS) + 1):
        if rf.clip_value(goal, f / 30.0, "Local_SRT/Sparkle_img", "m_IsActive", 0.0) > 0.5 or \
                rf.clip_value(goal, f / 30.0, rf.GOAL_PS, "m_IsActive", 0.0) > 0.5:
            last = f
    ngoal = last + 1
    burst = rf.simulate_burst(ngoal - 1)
    bmax = max([s for fr in burst.values() for _x, _y, s, _a in fr] + [2.0])
    bpx = 48
    bt, _res, _tint = pup.tile("BURST", np.concatenate([rf.burst_tile(tex, bpx), np.ones((bpx, bpx, 1))], 2))
    frames = []
    for f in range(ngoal):
        tree = rf.effect_tree(rf.GOAL_PREFAB, goal, f)
        ops = walk_ops(pup, tree, lambda rel: rel.endswith("_ptcl"), lambda rel: False)
        for x, y, size, k in burst[f]:
            sc = int(round(size / bpx * 256))
            if sc > 0:
                ops.append((bt, int(round(x * 16)), int(round(y * 16)), sc, sc, 0, k8(k), FILL_ADD, (255, 255, 255)))
        frames.append(ops)
    pup.clip(frames)
    mx = rf.ctrl_clips(rf.SA4, rf.MAX_CTRL)["on"]
    nmax = int(round(mx.length * FPS)) + 1
    cap_node = rf.L().subtree(rf.SA4, rf.MAX_PREFAB).find("Local_SRT/Caption01_SRT/Max_img")
    frames = []
    for f in range(nmax):
        tree = rf.effect_tree(rf.MAX_PREFAB, mx, f)
        ops = walk_ops(pup, tree, lambda rel: rel.endswith("_ptcl") or rel.endswith("_sprite"),
                       lambda rel: "/Circle0" in "/" + rel)
        cap_k = rf.clip_value(mx, f / 30.0, "Local_SRT/Caption01_SRT", "scale", 1.0)
        for node in ("EffMax01_sprite", "EffMax02_sprite"):
            path = "Local_SRT/Caption01_SRT/" + node
            k = rf.clip_value(mx, f / 30.0, path, "scale", 100.0) / 100.0
            a = min(1.0, 2.0 * rf.clip_value(mx, f / 30.0, path, "m_Color.a", 0.0))
            if a > 0.01 and f < 23:
                sid, res, tint = pup.node_sprite(cap_node, "Max_img")
                ops.append((sid, 0, 0, int(round(k * cap_k * res * 256)), int(round(k * cap_k * res * 256)), 0, k8(a),
                            FILL_NONE, tint))
        frames.append(ops)
    pup.clip(frames)
    pup.block()
    check_puppets(pup, goal, mx, burst)
    print("  puppets: goal %d frames, MAX %d frames, %d ops, burst tile %d px (sizes up to %.0f px)" % (
        ngoal, nmax, len(pup.ops), bpx, bmax))
    lines.append("// the goal (clip 0, SchoolCommandExecuteTrailGoalEffect01 from the trail's frame 0) and MAX (clip 1, "
                 "SchoolCommandNormaMaxEffect01 \"on\"): puppet.hpp DrawPuppet's lists, the pack's last sprite")
    lines.append("constexpr int RFX_CLIP_GOAL = 0, RFX_CLIP_MAX = 1, RFX_GOAL_FRAMES = %d, RFX_MAX_FRAMES = %d;" % (
        ngoal, nmax))


def blit_xform(dst, img, ox, oy, px, py, sx, sy, alpha, tint, add):
    h, w = img.shape[:2]
    H, W = dst.shape[:2]
    x0, x1 = px + ox * sx, px + (ox + w) * sx
    y0, y1 = py + oy * sy, py + (oy + h) * sy
    box = (int(max(x0, x1)) + 2 - int(min(x0, x1)) + 1) * (int(max(y0, y1)) + 2 - int(min(y0, y1)) + 1)
    smooth = (sx > 1 or sy > 1) and box <= XF_SMOOTH_MAX_PX
    u0, u1 = max(0, int(min(x0, x1)) - 1), min(W, int(max(x0, x1)) + 2)
    v0, v1 = max(0, int(min(y0, y1)) - 1), min(H, int(max(y0, y1)) + 2)
    if u1 <= u0 or v1 <= v0:
        return
    us = (np.arange(u0, u1) + 0.5 - px) / sx - ox
    vs = (np.arange(v0, v1) + 0.5 - py) / sy - oy
    ui, vi = np.floor(us).astype(int), np.floor(vs).astype(int)
    okx, oky = (ui >= 0) & (ui < w), (vi >= 0) & (vi < h)
    src = np.zeros((v1 - v0, u1 - u0, 4))
    if smooth:
        pad = np.zeros((h + 2, w + 2, 4))
        pad[1:-1, 1:-1] = img
        fx, fy = us - 0.5, vs - 0.5
        i0, j0 = np.floor(fx).astype(int), np.floor(fy).astype(int)
        tx, ty = (fx - i0)[None, :, None], (fy - j0)[:, None, None]
        ix0, ix1 = np.clip(i0 + 1, 0, w + 1), np.clip(i0 + 2, 0, w + 1)
        jy0, jy1 = np.clip(j0 + 1, 0, h + 1), np.clip(j0 + 2, 0, h + 1)
        a = pad[np.ix_(jy0, ix0)] * (1 - tx) + pad[np.ix_(jy0, ix1)] * tx
        b = pad[np.ix_(jy1, ix0)] * (1 - tx) + pad[np.ix_(jy1, ix1)] * tx
        src = a * (1 - ty) + b * ty
        src[~oky] = 0
        src[:, ~okx] = 0
    else:
        src[np.ix_(oky, okx)] = img[np.ix_(vi[oky], ui[okx])]
    src = src * alpha
    src[..., :3] *= np.array(tint) / 255.0
    if add:
        dst[v0:v1, u0:u1, :3] = np.minimum(1.0, dst[v0:v1, u0:u1, :3] + src[..., :3])
    else:
        dst[v0:v1, u0:u1] = src + dst[v0:v1, u0:u1] * (1 - src[..., 3:4])


def puppet_frame(pup, clip, f, size, drawn):
    """frame f of puppet clip `clip` drawn as the run time draws it on a size x size canvas, the root at its centre (an opaque grey ground: the additive ops need one)."""
    cv = np.zeros((size, size, 4))
    cv[..., :3], cv[..., 3] = 0.3, 1.0
    first, n = pup.clips[clip]
    at, cnt = pup.frames[first + min(f, n - 1)]
    for sid, x, y, sx, sy, _rot, a, fl, col in pup.ops[at:at + cnt]:
        img, ox, oy = drawn[sid]
        blit_xform(cv, img, ox, oy, size / 2.0 + x / 16.0, size / 2.0 + y / 16.0, sx / 256.0, sy / 256.0, a / 255.0, col,
                   fl == FILL_ADD)
    return cv


def check_puppets(pup, goal, mx, burst):
    drawn = {}
    for i, (_n, fmt, w, h, ox, oy, data, _p) in enumerate(pup.pak.sprites):
        if fmt == Pak.FMT_RGBA:
            a = np.frombuffer(data, np.uint32).reshape(h, w)
            img = np.stack([(a >> (8 * k)) & 255 for k in range(4)], 2) / 255.0
        else:
            a = np.frombuffer(data, np.uint8).reshape(h, w) / 255.0
            img = np.stack([a, a, a, a], 2)
        drawn[i] = (img, ox, oy)
    tex = rf.sparkle_texture()
    size = 200
    worst = []
    for clip_i, frames in ((0, (13, 14, 16, 20, 30, 45)), (1, (0, 5, 8, 15, 23, 36, 60))):
        for f in frames:
            ours = puppet_frame(pup, clip_i, f, size, drawn)
            mock = np.zeros((size, size, 4))
            mock[..., :3], mock[..., 3] = 0.3, 1.0
            if clip_i == 0:
                gm.centered(mock, rf.goal_layer(goal, f), size / 2.0, size / 2.0)
                for x, y, sz, k in burst[f]:
                    t = rf.burst_tile(tex, sz)
                    x0, y0 = int(round(size / 2.0 + x - t.shape[1] / 2.0)), int(round(size / 2.0 + y - t.shape[0] / 2.0))
                    sl = (slice(max(0, y0), min(size, y0 + t.shape[0])), slice(max(0, x0), min(size, x0 + t.shape[1])))
                    mock[sl][..., :3] = np.minimum(1.0, mock[sl][..., :3] + t[sl[0].start - y0:sl[0].stop - y0,
                                                                            sl[1].start - x0:sl[1].stop - x0] * k)
            else:
                add = gm.blank(size, size)
                gm.centered(add, rf.max_parts(mx, f, True), size / 2.0, size / 2.0)
                mock[..., :3] = np.minimum(1.0, mock[..., :3] + add[..., :3])
                gm.centered(mock, rf.max_parts(mx, f, False), size / 2.0, size / 2.0)
                for gh in rf.max_ghosts(mx, f):
                    gm.centered(mock, gh, size / 2.0, size / 2.0)
            dd = np.abs(ours[..., :3] - mock[..., :3]).max(axis=2)
            worst.append((clip_i, f, float(dd.mean()), float((dd > 32 / 255.0).mean())))
            if os.environ.get("RFX_DUMP"):
                from PIL import Image
                sheet = np.concatenate([mock[..., :3], ours[..., :3], np.repeat(dd[..., None], 3, 2) * 4], 1)
                Image.fromarray(np.round(np.clip(sheet, 0, 1) * 255).astype(np.uint8)).save(
                    os.path.join(os.environ["RFX_DUMP"], "puppet_%d_%02d.png" % (clip_i, f)))
            if dd.mean() > TOL_PUPPET_MEAN or (dd > 32 / 255.0).mean() > TOL_PUPPET_SHARE:
                raise SystemExit("%s f%d: the draw list differs from the mock: mean %.1f / 255, %.1f %% over 32" % (
                    ("goal", "MAX")[clip_i], f, dd.mean() * 255, (dd > 32 / 255.0).mean() * 100))
    print("  puppets vs the mocks (goal frames 13..45, MAX 0..60): mean error at most %.1f / 255, at most %.1f %% of "
          "the pixels over 32" % (max(w[2] for w in worst) * 255, max(w[3] for w in worst) * 100))


def timing(lines):
    cr = rf.command_result_fields()
    ms = lambda k: int(round(cr[k] * 1000))
    lines.append("// the round's moments (CommandResult's fields; frames at 30 fps from the "
                 "first trail's start)")
    lines.append("constexpr u64 RFX_TRAIL_WAIT_MS = %d, RFX_NOCARD_TRAIL_WAIT_MS = %d;   // _trailWaitDuration (deck cards "
                 "popped up), _noCardTrailWait: the first trail after the plate's start" % (ms("trailWait"),
                                                                                         ms("noCardTrailWait")))
    lines.append("constexpr u64 RFX_ICON_MS = %d;            // _resultIconDuration: the balloon's pop" % ms("resultIconDuration"))
    lines.append("constexpr u32 RFX_ICON_SCALE256 = %d;      // _resultIconScale: the pop's first scale (1/256)"
                 % int(round(cr["resultIconScale"] * 256)))
    lines.append("constexpr u64 RFX_ADD_MS = %d, RFX_PARAM_WAIT_MS = %d, RFX_PARAM_MS = %d;   // _changeAddValueDuration "
                 "(the 予想's count-up), _showParamValueWait, _changeParamValueDuration (the value's)"
                 % (ms("changeAddValueDuration"), ms("showParamValueWait"), ms("changeParamValueDuration")))
    lines.append("constexpr int RFX_BALLOON_DF = %d, RFX_STAGGER_F = %d, RFX_ADD_DF = %d, RFX_MAX_DF = %d, RFX_END_DF = %d;"
                 "   // frames from the trail's start: the balloon, the next trail, the count-up, MAX, the round's end"
                 % (rf.BALLOON_DF, rf.TRAIL_STAGGER, rf.ADD_COUNT_DF, rf.MAX_DF, rf.END_DF))
    lines.append("const s16 kRfxMax16[4][2] = {%s};   // per box: ParamBase/MaxValuePane/MaxImagePosition (1/16 px)"
                 % ", ".join("{%d, %d}" % tuple(int(round(c * 16)) for c in rf.max_px(a)) for a in range(1, 5)))
    lines.append("constexpr s16 RFX_PLATE_Y16 = %d;   // the plate effect's root (1/16 px from the top)" % int(round(
        rf.plate_root_y() * 16)))


def main():
    pak, txt = Pak(), Pak()
    lines = []
    timing(lines)
    bake_plate(pak, txt, lines)
    bake_trail(pak, lines)
    bake_puppets(pak, lines)
    os.makedirs(os.path.dirname(PAK), exist_ok=True)
    os.makedirs(os.path.dirname(INC), exist_ok=True)
    pak.write(PAK)
    txt.write(TXT)
    with open(INC, "w", encoding="utf-8", newline="\n") as f:
        f.write("// generated by plugin/tools/gen/gen_roundfx_ui.py: the 成長チャレンジ round's animated top-screen layers\n")
        f.write("constexpr const char *RFX_PAK = \"sdmc:/lpdlc/ui/school_roundfx.pak\";\n")
        f.write("constexpr const char *RFX_TEXT_PAK = \"sdmc:/lpdlc/ui/school_roundfx_text.pak\";\n")
        f.write("constexpr u32 RFX_SPRITES = %d;   // the last: the puppets' draw lists\n" % len(pak.sprites))
        for s_ in lines:
            f.write(s_ + "\n")
    print("wrote %s (%d bytes, %d sprites), %s (%d bytes), %s" % (PAK, os.path.getsize(PAK), len(pak.sprites), TXT,
                                                                 os.path.getsize(TXT), INC))


if __name__ == "__main__":
    main()
