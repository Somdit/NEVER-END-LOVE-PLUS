# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The album's card detail."""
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
import gen_cards_ui as gc
import growth_mock as gm
from gen_comm_ui import Pak

ed = gm.ed
TW, TH, BW, BH = gm.TW, gm.TH, gm.BW, gm.BH
OUTW = os.environ.get("ALBUM_DETAIL_OUT") or gc.WORK
PANE_UNITS, ROW_BOTTOM = (712.0, 312.0), 7.0
PBP_UNITS, PBP_PAD = (690.0, 64.0), 2
FOOTER_MID_Y = (294 + BH) / 2.0
BUTTONS = (("VOICE", "PlayVoiceButton"), ("GROW", "PowerupButtonPosition"))


def crop(p):
    a = p[..., 3] > 1.0 / 512
    if not a.any():
        return None, 0, 0
    ys, xs = np.nonzero(a)
    return p[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy(), int(xs.min()), int(ys.min())


def voice_pane(rows):
    """album_top's VoicePane with only the given rows: {k: locked?}."""
    pane = gm.load(gm.SA8, "ContentPane/InformationsPane/SwitchingInfoPane/RectMask2D/VoicePane")
    for k in range(3):
        vi = gm.load(gm.SA8, "VoiceInfo")
        hdr = vi.find("HeaderBg/HeaderText").tmp["text"][:-1] + "１２３"[k]
        locked = rows.get(k)
        body = ed.loc("LABEL_Album_LockedText", "未解放") if locked else ""
        gm.edit(vi, texts={"HeaderText": hdr, "VoiceText": body})
        ic = gm.load(gm.SA8, "LockedOrUnlockedIcon")
        gm.edit(ic, active={"LockedImage": bool(locked), "UnlockedImage": False})
        gm.graft(vi.find("ButtonPosition"), ic)
        gm.graft(pane.find("VoiceInfoPosition%d" % (k + 1)), vi, stretch=True)
        vi.active = k in rows
    pane.active = True
    for k in range(3):
        p = pane.find("VoiceInfoPosition%d" % (k + 1))
        p.rt = dict(p.rt, pos=(0.0, ROW_BOTTOM + 100.0 * (2 - k)))
    img, rc = gm.render(pane, PANE_UNITS, rects=["VoiceInfoPosition%d/VoiceInfo/VoiceText" % (k + 1) for k in range(3)] +
                       ["VoiceInfoPosition%d" % (k + 1) for k in range(3)])
    return img, rc, (int(round((TW - img.shape[1]) / 2.0)), TH - img.shape[0])


def voice_file(path, rects):
    """album_voice.bin: per card, per voice (card * 3 + k) its line for row k as A8: 'LPAV', count, then (w, h, x, y, offset) per entry (w 0: none), then the data."""
    cards = gc.load_cards()
    n = len(cards) * 3
    table, data = [], b""
    off0 = 8 + 12 * n
    for c in cards:
        for k in range(3):
            v = c["voices"]
            if k >= len(v) or not v[k][1]:
                table.append((0, 0, 0, 0, 0))
                continue
            part, x, y = gm.voice_text(v[k][1])
            a = np.clip(np.round(part[..., 3] * 255), 0, 255).astype(np.uint8)
            table.append((part.shape[1], part.shape[0], rects[k][0] + x, rects[k][1] + y, off0 + len(data)))
            data += a.tobytes()
    with open(path, "wb") as f:
        f.write(b"LPAV" + struct.pack("<I", n))
        for e in table:
            f.write(struct.pack("<HHhhI", *e))
        f.write(data)
    return sum(1 for e in table if e[0]), len(data)


def main():
    os.makedirs(os.path.join(OUTW, "ui"), exist_ok=True)
    os.makedirs(os.path.join(OUTW, "gen"), exist_ok=True)
    pak = Pak()
    inc = ["// album_detail.pak (plugin/tools/gen/gen_album_detail.py): the album's card detail",
           "namespace albumdetail {"]
    worst = 0.0
    full = {lk: voice_pane({0: lk, 1: lk, 2: lk}) for lk in (False, True)}
    rc, (px, py) = full[False][1], full[False][2]
    H = full[False][0].shape[0]
    cuts = [0] + [int(round(rc["VoiceInfoPosition%d" % (k + 1)].y)) for k in (1, 2)] + [H]
    mixed = voice_pane({0: False, 1: True, 2: True})[0]
    comp = np.zeros_like(mixed)
    mids = []
    for k in range(3):
        band = np.zeros_like(mixed)
        band[cuts[k]:cuts[k + 1]] = full[False][0][cuts[k]:cuts[k + 1]]
        part, x, y = crop(band)
        same = [bool(np.array_equal(part[:, c], part[:, c - 1])) for c in range(1, part.shape[1])]
        best, run, a = (0, 0), 0, 0
        for c, sm in enumerate(same, 1):
            run = run + 1 if sm else 0
            if run > best[1] - best[0]:
                best = (c - run, c + 1)
        a, b = best
        for nm, sub, sx in (("L", part[:, :a + 1], 0), ("M", part[:, a:a + 1], a), ("R", part[:, b:], b)):
            pak.add("ROW%d_%s" % (k, nm), sub, px + x + sx, py + y, Pak.FMT_RGBA)
        mids.append((px + x + a + 1, px + x + b))
        gc.over(comp, part[:, :a + 1], x, y)
        for c in range(a + 1, b):
            gc.over(comp, part[:, a:a + 1], x + c, y)
        gc.over(comp, part[:, b:], x + b, y)
    inc.append("constexpr int ROW_MID_X0[3] = {%s}, ROW_MID_X1[3] = {%s};   // ROW<k>_M repeated over x0 .. x1 - 1"
               % (", ".join(str(m[0]) for m in mids), ", ".join(str(m[1]) for m in mids)))
    for k in (1, 2):
        lo, op = full[True][0][cuts[k]:cuts[k + 1]], full[False][0][cuts[k]:cuts[k + 1]]
        diff = np.abs(lo - op).max(axis=2) > 0
        cols = np.nonzero(diff.any(axis=0))[0]
        runs = np.split(cols, np.nonzero(np.diff(cols) > 2)[0] + 1)
        if len(runs) != 2:
            raise SystemExit("LOCK%d: %d changed areas, expected 2" % (k, len(runs)))
        for j, rcols in enumerate(runs):
            x0, x1 = rcols[0], rcols[-1] + 1
            ys = np.nonzero(diff[:, x0:x1].any(axis=1))[0]
            y0, y1 = ys[0], ys[-1] + 1
            part = lo[y0:y1, x0:x1]
            if part[..., 3].min() < 1.0:
                raise SystemExit("LOCK%d_%d: the overlay is not on the row's opaque body" % (k, j))
            pak.add("LOCK%d_%d" % (k, j), part, px + int(x0), py + cuts[k] + int(y0), Pak.FMT_RGBA)
            comp[cuts[k] + y0:cuts[k] + y1, x0:x1] = part
    d = np.abs(comp - mixed).max()
    print("  rows composed (open, locked, locked) vs its render: max %.1f / 255" % (d * 255))
    worst = max(worst, d)
    vrects = []
    for k in range(3):
        r = rc["VoiceInfoPosition%d/VoiceInfo/VoiceText" % (k + 1)]
        vrects.append((px + int(round(r.x)), py + int(round(r.y))))
        inc.append("constexpr UiRect VOICE_TEXT_%d = {%d, %d, %d, %d};   // VoiceText's rect (top screen)"
                   % (k, px + int(round(r.x)), py + int(round(r.y)), int(round(r.w)), int(round(r.h))))
    inc.append("constexpr UiRect VOICE_TEXT[3] = {VOICE_TEXT_0, VOICE_TEXT_1, VOICE_TEXT_2};   // the lines' clip boxes")
    inc.append("constexpr int PANE_Y = %d;   // the VoicePane's top (the rows' area)" % py)
    pbp = gm.load(gm.SA19, "PlayerButtonsPane")
    gm.edit(pbp, active={"LockUnlockButton": False, "ViewLargeImageButton": False})
    pbp.image = None
    gm.graft(pbp.find("PowerupButtonPosition"), gm.ebutton("primary", ed.loc("LABEL_CardDetailDialog_IntensifyButtonText", "カード成長")))
    img, rcb = gm.render(pbp, PBP_UNITS, pad=PBP_PAD, rects=[b for _n, b in BUTTONS])
    r = rcb["PowerupButtonPosition"]
    bx = int(round((BW - img.shape[1]) / 2.0))
    by = int(round(FOOTER_MID_Y - (r.y + r.h / 2.0)))
    for name, node in BUTTONS:
        r = rcb[node]
        x0, y0 = max(0, int(np.floor(r.x))), max(0, int(np.floor(r.y)))
        x1, y1 = min(img.shape[1], int(np.ceil(r.x + r.w))), min(img.shape[0], int(np.ceil(r.y + r.h)))
        sub = np.zeros_like(img)
        sub[y0:y1, x0:x1] = img[y0:y1, x0:x1]
        part, x, y = crop(sub)
        pak.add("BTN_" + name, part, bx + x, by + y, Pak.FMT_RGBA)
        inc.append("constexpr UiRect RECT_%s = {%d, %d, %d, %d};" % (name, bx + x, by + y, part.shape[1], part.shape[0]))
    comp = np.zeros_like(img)
    for name, _n in BUTTONS:
        s = pak.sprites[pak.ids["BTN_" + name]]
        gc.over(comp, s[7], s[4] - bx, s[5] - by)
    print("  buttons vs PlayerButtonsPane: max %.1f / 255" % (np.abs(comp - img).max() * 255))
    worst = max(worst, np.abs(comp - img).max())
    print("parts vs the mock's renders: max %.1f / 255" % (worst * 255))
    if worst > 1.0 / 255:
        raise SystemExit("a part differs from the render it is cut from")
    nv, nb = voice_file(os.path.join(OUTW, "ui", "album_voice.bin"), vrects)
    print("album_voice.bin: %d lines, %d bytes" % (nv, nb))
    vt = gm.load(gm.SA8, "VoiceInfo").find("VoiceText").tmp["color"]
    inc.append("constexpr u32 VOICE_RGB = 0x%02X%02X%02X;   // VoiceText's colour (B, G, R bytes: r | g << 8 | b << 16)"
               % tuple(int(round(c * 255)) for c in (vt[2], vt[1], vt[0])))
    inc.append('constexpr const char *AD_VOICES = "sdmc:/lpdlc/ui/album_voice.bin";')
    names = [s[0] for s in pak.sprites]
    inc.append("enum : u32 {%s, AD_SPRITES};" % ", ".join("AD_%s = %d" % (n, i) for i, n in enumerate(names)))
    inc.append('constexpr const char *AD_PAK = "sdmc:/lpdlc/ui/album_detail.pak";')
    inc.append("}  // namespace albumdetail")
    pak.write(os.path.join(OUTW, "ui", "album_detail.pak"))
    open(os.path.join(OUTW, "gen", "album_detail.inc"), "w", encoding="utf-8", newline="\n").write("\n".join(inc) + "\n")
    print("wrote", os.path.join(OUTW, "ui", "album_detail.pak"), sum(len(s[6]) for s in pak.sprites), "bytes of sprites")


if __name__ == "__main__":
    main()
