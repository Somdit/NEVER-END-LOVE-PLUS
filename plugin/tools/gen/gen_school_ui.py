# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Bakes the school mode's screens."""
import hashlib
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
import cards_sub_mock as csm
import gen_cards_ui as gc
import gen_gacha_ui as gg
import growth_mock as gm
import layout as lay
import school_mock as sm
import every_growth as eg
import every_school as es
import schoolux_mock as sx
import gen_daily_ui as gd
import split_draw
from gen_comm_ui import Pak

S, TW, TH, BW, BH = gc.S, gc.TW, gc.TH, gc.BW, gc.BH
OUTW = os.environ.get("SCHOOL_UI_OUT") or gc.WORK
UI = os.path.join(OUTW, "ui")
INC = os.path.join(OUTW, "gen", "school_ui.inc")
ed = gm.ed
READ = set()
_sprite = gc.sprite


def _read(name, pick=0, record=True):
    if record:
        READ.add(name)
    return _sprite(name, pick)


gc.sprite = _read
LEVEL_JP = csm.LEVEL_JP
T_MIN = es.MISSION["turns_min"]
T_MAX = es.TURN_CAP
T_RING = 28
TOL = 2.0 / 255
TOL_SEASON = 14.0 / 255


def crop(p):
    """(image cropped to its pixels, x, y) or (None, 0, 0)."""
    a = p[..., 3] > 0.0
    if not a.any():
        return None, 0, 0
    ys, xs = np.where(a)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return p[y0:y1, x0:x1].copy(), int(x0), int(y0)


def drawn(h, fn, w=None):
    """what fn(canvas) draws on an empty canvas of the screen's size, cropped: (img, x, y)."""
    cv = np.zeros((h, w or TW, 4))
    fn(cv)
    return crop(cv)


class Items(object):
    """every_date_ui's Renderer, observed: the items of the last render in layout order with their draw order, and a keep filter for the next render (Renderer.keep: called once per item in layout order)."""

    def __init__(self):
        self.items = None
        self.keep = None
        orig = ed.Renderer.render

        def render(r, root, bg=None):
            if self.keep is not None:
                r.keep = self.keep
            try:
                return orig(r, root, bg)
            finally:
                self.items = r.last_items
                if self.keep is not None:
                    del r.keep
        ed.Renderer.render = render


ITEMS = Items()


def item_path(it):
    return "/".join(getattr(n, "name", "") for n in it[7] + (it[3],))


def prefab_runs(call, groups):
    """call(): renders one prefab (gm.prefab ...) and returns its image."""
    ITEMS.keep = None
    call()
    items = ITEMS.items
    order = sorted(range(len(items)), key=lambda i: (items[i][0], items[i][1]))

    def tag_of(i):
        p = item_path(items[i])
        for t, sfx in groups.items():
            if any(p.endswith(s) or ("/" + s + "/") in p for s in sfx):
                return t
        return None
    runs, run_of = [], {}
    for i in order:
        t = tag_of(i)
        if not runs or runs[-1][0] != t:
            runs.append((t, []))
        runs[-1][1].append(i)
        run_of[i] = len(runs) - 1
    tags = [t for t, _ in runs if t is not None]
    dup = set(t for t in tags if tags.count(t) > 1)
    if dup:
        raise SystemExit("prefab_runs: %s split in draw order" % sorted(dup))
    out = []
    for k, (t, idx) in enumerate(runs):
        member = [run_of[i] == k for i in range(len(items))]
        seq = iter(member)
        ITEMS.keep = lambda node, anc, kind, seq=seq: next(seq)
        out.append((t, call()))
    ITEMS.keep = None
    return out


def only_tag(call, groups, tag):
    """the layer of one tag's run of call() (its items alone)."""
    sfx = groups[tag]

    def keep(node, anc, kind):
        p = "/".join(getattr(n, "name", "") for n in anc + (node,))
        return any(p.endswith(s) or ("/" + s + "/") in p for s in sfx)
    ITEMS.keep = keep
    try:
        return call()
    finally:
        ITEMS.keep = None


class TextPak(object):
    """school_text.pak: the value sprites, deduplicated."""

    def __init__(self):
        self.pak = Pak()
        self.seen = {}
        self.fam = {}

    def add(self, img, x, y, card=None):
        """card: the index of the card whose picture it is."""
        if img is None:
            return -1
        key = (hashlib.sha1(np.ascontiguousarray(np.round(img * 255).astype(np.uint8)).tobytes() +
                            struct.pack("<hhHH", x, y, img.shape[1], img.shape[0])).hexdigest(), card)
        if key not in self.seen:
            self.seen[key] = self.pak.add("T%d" % len(self.pak.sprites), img, x, y, Pak.FMT_RGBA)
        return self.seen[key]

    def family(self, name, dims, ids):
        assert len(ids) == int(np.prod(dims)), name
        assert name not in self.fam, "family %s twice" % name
        self.fam[name] = (list(dims), list(ids))


TXT = TextPak()


class Screen(object):
    """one screen: its two sides' draw lists, the slots their value sprites go in ({name: the families a slot may show}, one namespace for both sides), its buttons (hit codes)."""

    def __init__(self, key):
        self.key = key
        self.slots = []
        self.fams = {}
        self.hits = []
        self.rects = {}
        self.consts = []
        self.top = Side(self, "top", TH)
        self.bot = Side(self, "bot", BH)

    def slot(self, name, fams=()):
        if name not in self.slots:
            self.slots.append(name)
            self.fams[name] = []
        for f in fams:
            if f not in self.fams[name]:
                self.fams[name].append(f)
        return self.slots.index(name)

    def hit(self, name):
        if name not in self.hits:
            self.hits.append(name)
        return self.hits.index(name)


class Side(object):
    """one screen side: its draw list."""

    def __init__(self, screen, key, h):
        self.screen, self.key, self.h, self.ops = screen, key, h, []

    @property
    def slots(self):
        return self.screen.slots

    def still(self, layer):
        img, x, y = layer
        if img is not None:
            self.ops.append(("S", img, x, y))

    def value(self, name, *fams, **kw):
        """a value sprite in slot `name`."""
        self.ops.append(("T", self.screen.slot(name, fams), kw.get("at", (0, 0))))

    def delta(self, name, *fams):
        """a signed change of the screen in slot `name` (a sprite: the positive part over the negative part, each half the height; school_ui_draw.cpp OP_DELTA): screen += P - N where marked."""
        self.ops.append(("D", self.screen.slot(name, fams)))

    def button(self, hit, layer):
        img, x, y = layer
        self.ops.append(("B", self.screen.hit(hit), img, x, y))

    def cell(self, name, x, y):
        self.ops.append(("C", self.screen.slot(name), x, y))

    def compose(self, values, cells=None, quant=False):
        """the draw list composed with the baked sprites (quant: as the pack stores them, 8 bits a channel): values {slot name: text sprite id or -1}, cells {slot name: card cell image or None}."""
        f = q8 if quant else (lambda p: p)
        cv = np.zeros((self.h, TW, 4))
        for op in self.ops:
            if op[0] in ("S", "B"):
                img, x, y = op[-3:]
                gc.over(cv, f(img), x, y)
            elif op[0] == "T":
                tid = values.get(self.slots[op[1]], -1)
                if tid >= 0:
                    _n, _f, _w, _h, ox, oy, _d, p = TXT.pak.sprites[tid]
                    gc.over(cv, f(p), ox + op[2][0], oy + op[2][1])
            elif op[0] == "C":
                img = (cells or {}).get(self.slots[op[1]])
                if img is not None:
                    gc.over(cv, f(img), op[2], op[3])
            elif op[0] == "D":
                tid = values.get(self.slots[op[1]], -1)
                if tid >= 0:
                    _n, _f, w, h2, ox, oy, _d, p = TXT.pak.sprites[tid]
                    p = f(p)
                    hh = h2 // 2
                    reg = cv[oy:oy + hh, ox:ox + w]
                    reg[..., :3] = np.clip(reg[..., :3] + p[:hh, :, :3] - p[hh:, :, :3], 0, 1)
        return cv


def comps(a):
    """connected parts (8-neighbour, 1 px apart counts as one) of the mask a: [bool masks]."""
    import cv2
    m = cv2.dilate(a.astype(np.uint8), np.ones((3, 3), np.uint8))
    n, lab = cv2.connectedComponents(m, connectivity=8)
    return [(lab == k) & a for k in range(1, n)]


def placed(h, img, x, y):
    cv = np.zeros((h, TW, 4))
    gc.over(cv, img, x, y)
    return cv


def support(side, op):
    """the pixels an op may cover (bool, the side's size)."""
    m = np.zeros((side.h, TW), bool)
    if op[0] == "T":
        for f in side.screen.fams[side.slots[op[1]]]:
            for tid in TXT.fam[f][1]:
                if tid >= 0:
                    _n, _f, w, h, ox, oy, _d, p = TXT.pak.sprites[tid]
                    m |= placed(side.h, p, ox + op[2][0], oy + op[2][1])[..., 3] > 0
    elif op[0] == "B":
        m |= placed(side.h, op[2], op[3], op[4])[..., 3] > 0
    elif op[0] == "C":
        m[op[3]:op[3] + gc.CELL, op[2]:op[2] + gc.CELL] = True
    elif op[0] == "D":
        for f in side.screen.fams[side.slots[op[1]]]:
            for tid in TXT.fam[f][1]:
                if tid >= 0:
                    _n, _f, w, h, ox, oy, _d, p = TXT.pak.sprites[tid]
                    m[oy:oy + h // 2, ox:ox + w] = True
    return m


def bake(side, pak, prefix, parts=False):
    """the side's draw list for the pack: every still part that no earlier changing part overlaps goes into the background (moving it there keeps the order wherever pixels meet)."""
    base = np.zeros((side.h, TW, 4))
    blocked = np.zeros((side.h, TW), bool)
    out = []
    for op in side.ops:
        if op[0] == "S":
            full = placed(side.h, op[1], op[2], op[3])
            for cm in comps(full[..., 3] > 0):
                part = full * cm[..., None]
                if (cm & blocked).any():
                    out.append(("S", part))
                    blocked |= cm
                else:
                    gc.over(base, part, 0, 0)
            continue
        out.append(op)
        blocked |= support(side, op)
    ops = []
    if (base[..., 3] >= 0.999).all():
        ops.append(("OP_SPR", 0, pak.add("%s_BG" % prefix, base, 0, 0, Pak.FMT_565), 0, 0))
    elif parts:
        cs = sorted(comps(base[..., 3] > 0), key=lambda cm: (np.where(cm)[0].min(), np.where(cm)[1].min()))
        for n, cm in enumerate(cs):
            img, x, y = crop(base * cm[..., None])
            ops.append(("OP_SPR", 0, pak.add("%s_BG%d" % (prefix, n), img, x, y, Pak.FMT_RGBA), 0, 0))
    else:
        img, x, y = crop(base)
        if img is not None:
            ops.append(("OP_SPR", 0, pak.add("%s_BG" % prefix, img, x, y, Pak.FMT_RGBA), 0, 0))
    k = 0
    for op in out:
        if op[0] == "S":
            img, x, y = crop(op[1])
            ops.append(("OP_SPR", 0, pak.add("%s_L%d" % (prefix, k), img, x, y, Pak.FMT_RGBA), 0, 0))
            k += 1
        elif op[0] == "T":
            ops.append(("OP_VAL", op[1], 0, op[2][0], op[2][1]))
        elif op[0] == "B":
            name = side.screen.hits[op[1]].upper()
            sid = pak.add("%s_B_%s" % (prefix, name), op[2], op[3], op[4], Pak.FMT_RGBA)
            pak.add("%s_B_%s_M" % (prefix, name), op[2], op[3], op[4], Pak.FMT_A8)
            ops.append(("OP_BTN", op[1], sid, 0, 0))
            side.screen.rects.setdefault("hit_" + side.screen.hits[op[1]], (op[3], op[4], op[2].shape[1], op[2].shape[0]))
        elif op[0] == "C":
            ops.append(("OP_CELL", op[1], 0, op[2], op[3]))
        elif op[0] == "D":
            ops.append(("OP_DELTA", op[1], 0, 0, 0))
    return ops


def season_top(scr, k):
    """the HUD's top side with the classroom of season k (build_hud: its first still is the picture)."""
    side = Side(scr, "top", TH)
    side.ops = [("S",) + tuple(scr.seasons[k])] + scr.top.ops[1:]
    return side


def picture_top(scr):
    """a top side whose first still is a picture the run time lays under the draw list (scr.picture): the side without it."""
    side = Side(scr, "top", TH)
    side.ops = scr.top.ops[1:]
    return side


def picture_bot(scr):
    """a bottom side whose first still is a picture the run time lays under the draw list (scr.picture_bot: the place's, sd_round.cpp SdRoundBotBase): the side without it."""
    side = Side(scr, "bot", BH)
    side.ops = scr.bot.ops[1:]
    return side


def season_bot(scr, k):
    """a play screen's bottom side with the classroom of season k (its first still is the picture)."""
    side = Side(scr, "bot", BH)
    side.ops = [("S",) + tuple(scr.seasons_bot[k])] + scr.bot.ops[1:]
    return side


SCREENS = []
RUN_FAMILIES = ("PB_PRED1", "PB_PRED2", "PB_PRED3", "PB_PRED4")
MOCK_LINES = []
STRIP_LINES = []


def write_all():
    """the packs and school_ui.inc."""
    os.makedirs(UI, exist_ok=True)
    L = ["// Generated by plugin/tools/gen/gen_school_ui.py - do not edit.",
         "// The school screens: draw lists",
         "// of still sprites (the screen's pack), value sprites (school_text.pak, one per slot), signed",
         "// deltas, buttons (sprite + press mask) and card cells (thumbs.bin).",
         "constexpr const char *SCH_TEXT_PAK = \"sdmc:/lpdlc/ui/school_text.pak\";",
         "constexpr u32 SCH_TEXT_COUNT = %d;" % len(TXT.pak.sprites),
         "constexpr int SCH_T_MIN = %d, SCH_T_MAX = %d, SCH_T_RING = %d;" % (T_MIN, T_MAX, T_RING)]
    for name, (dims, ids) in sorted(TXT.fam.items()):
        if name in RUN_FAMILIES:
            assert ids[0] < 0 and ids[1:] == list(range(ids[1], ids[1] + len(ids) - 1)), name
            L.append("constexpr u16 kTxFirst_%s = %d;   // index k > 0: kTxFirst + k - 1, k < %d" % (
                name, ids[1], len(ids)))
            continue
        L.append("constexpr u16 kTx_%s[%d] = {%s};   // [%s]" % (name, len(ids), ", ".join(
            str(i if i >= 0 else 0xffff) for i in ids), "][".join(map(str, dims))))
    total = 0
    for scr in SCREENS:
        k = scr.key
        tops, bots = getattr(scr, "seasons", None), getattr(scr, "seasons_bot", None)
        pic = getattr(scr, "picture", None) is not None
        picbot = getattr(scr, "picture_bot", False)
        if picbot:
            bots = None
        seasons = tops or bots
        fns = []
        for si in range(len(seasons) if seasons else 1):
            pak = Pak()
            top_side = season_top(scr, si) if tops else picture_top(scr) if pic else scr.top
            bot_side = season_bot(scr, si) if bots else picture_bot(scr) if picbot else scr.bot
            split = getattr(scr, "split", False)
            pak2 = Pak() if split else pak
            top1 = bake(top_side, pak, k + "_TOP", parts=pic)
            bot1 = bake(bot_side, pak2, k + "_BOT", parts=picbot)
            sfx = "_%d" % si if seasons else ""
            tsfx = "_%d" % si if tops else ""
            names = [("school_%s_top%s.pak" % (k.lower(), tsfx), pak), ("school_%s_bot%s.pak" % (k.lower(), sfx), pak2)] \
                if split else [("school_%s%s.pak" % (k.lower(), sfx), pak)]
            if split and si and not tops:
                names = [(None, pak)] + names[1:]
            for fn, pk in names:
                if fn is None:
                    continue
                n = pk.write(os.path.join(UI, fn))
                total += n
                print("  %-18s %7d bytes, %3d sprites, top %d ops, bottom %d ops, %d slots"
                      % (fn, n, len(pk.sprites), len(top1), len(bot1), len(scr.slots)))
            fns.append(names)
            if si == 0:
                top, bot, nsprites = top1, bot1, (len(pak.sprites), len(pak2.sprites))
            else:
                assert top1 == top and bot1 == bot and (len(pak.sprites), len(pak2.sprites)) == nsprites, \
                    "the seasons' draw lists differ"
        L.append("// ---- %s" % k)
        parts = [("_TOP", 0), ("_BOT", 1)] if getattr(scr, "split", False) else [("", 0)]
        for tag, i in parts:
            if seasons and (tag != "_TOP" or tops):
                L.append("// one pack per season (0 spring, 1 summer, 2 autumn, 3 winter: school_mock.season_of_month)")
                L.append("constexpr const char *SCH_%s%s_PAKS[%d] = {%s};" % (k, tag, len(fns), ", ".join(
                    "\"sdmc:/lpdlc/ui/%s\"" % f[i][0] for f in fns)))
            else:
                L.append("constexpr const char *SCH_%s%s_PAK = \"sdmc:/lpdlc/ui/%s\";" % (k, tag, fns[0][i][0]))
            L.append("constexpr u32 SCH_%s%s_SPRITES = %d;" % (k, tag, nsprites[i]))
        L.append("enum : u8 {%s%s_SLOTS};" % ("".join("%s_S_%s = %d, " % (k, s.upper(), i) for i, s in enumerate(scr.slots)), k))
        L.append("enum : u8 {%s%s_HITS};" % ("".join("%s_H_%s = %d, " % (k, s.upper(), i) for i, s in enumerate(scr.hits)), k))
        for side, ops in (("Top", top), ("Bot", bot)):
            nm = "k%s%s" % (k.capitalize(), side)
            if ops:
                L.append("constexpr SchOp %s[%d] = {%s};" % (nm, len(ops), ", ".join("{%s, %d, %d, %d, %d}" % op for op in ops)))
            else:
                L.append("constexpr const SchOp *%s = nullptr;" % nm)
            L.append("constexpr int %sN = %d;" % (nm, len(ops)))
        for name, r in sorted(scr.rects.items()):
            L.append("constexpr UiRect %s_%s = {%d, %d, %d, %d};" % (k, name.upper(), r[0], r[1], r[2], r[3]))
        L += scr.consts
        for mk in getattr(scr, "mocks", []):
            name, v = mk[0], mk[-1]
            L.append("constexpr u16 k%sMock%s[%d] = {%s};" % (k.capitalize(), name, len(scr.slots), ", ".join(
                str(v.get(s, -1) if v.get(s, -1) >= 0 else 0xffff) for s in scr.slots)))
        if k == "GROW":
            L.append("constexpr int k%sMockState[%d][8] = {%s};   // colour, level, rest, ap, ap max, play days, marked, "
                     "capped" % (k.capitalize(), len(scr.mocks), ", ".join("{%d, %d, %d, %d, %d, %d, %d, %d}" % mk[1:9]
                                                                            for mk in scr.mocks)))
        if getattr(scr, "mock", None):
            L.append("constexpr u16 k%sMock[%d] = {%s};   // the check state's values" % (
                k.capitalize(), len(scr.slots), ", ".join(str(scr.mock.get(s, -1) if scr.mock.get(s, -1) >= 0 else 0xffff)
                                                         for s in scr.slots)))
    cards = eg.cards()
    L.append("// per card (CardMaster): EVERY's school kinds main / sub (0 none) and their values in % (Lv 1)")
    L.append("struct SchCardKind { u8 mainKind, subKind; u8 mainPct, subPct; };")
    L.append("constexpr SchCardKind kSchCardKind[%d] = {%s};" % (len(cards), ", ".join(
        "{%d, %d, %d, %d}" % (c["mc_school_main_kind"], c["mc_school_sub_kind"] or 0, c["mc_school_main_val"] // 100,
                              c["mc_school_sub_val"] // 100 if c["mc_school_sub_kind"] else 0) for c in cards)))
    L.append("constexpr int SCH_PCT_MAX = %d;" % PCT_MAX)
    L.append("constexpr u8 kSchSeasonOfMonth[13] = {0, %s};   // month 1..12 -> season (school_mock.season_of_month)" % ", ".join(
        str(sm.season_of_month(mo)) for mo in range(1, 13)))
    L += STRIP_LINES
    L += MOCK_LINES
    n = TXT.pak.write(os.path.join(UI, "school_text.pak"))
    print("  school_text.pak    %7d bytes, %d sprites" % (n, len(TXT.pak.sprites)))
    os.makedirs(os.path.dirname(INC), exist_ok=True)
    open(INC, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    print("wrote %s (%d bytes of screen packs)" % (INC, total))


def q8(p):
    """a premultiplied float image as the pack stores it (8 bits a channel)."""
    return np.clip(np.round(p * 255.0), 0, 255) / 255.0


APPROVED = os.path.join(gc.WORK, "host_m2p")


def strip_base(layers):
    best = None
    base = np.zeros(layers[0][1].shape[:2] + (4,))
    base[..., 3] = 1.0
    for key, img in layers:
        a = img[..., 3:4]
        left = (approved_strip(key) - img[..., :3]) / np.maximum(1.0 - a, 1.0 / 255)
        pick = (a[..., 0] < 1.0 - 1e-6) if best is None else (a[..., 0] < best)
        if best is None:
            base[..., :3] = approved_strip(key)
            best = np.ones(a.shape[:2])
        base[..., :3][pick] = np.clip(left, 0, 1)[pick]
        best[pick] = a[..., 0][pick]
    return base


def approved_strip(state):
    from PIL import Image
    p = os.path.join(APPROVED, "footer_strip_final_%s_1x.png" % state)
    if not os.path.isfile(p):
        return None
    return np.asarray(Image.open(p).convert("RGB"), np.float64) / 255.0


UX = os.path.join(gc.WORK, "host_schoolux")


SKIPPED = set()


def approved(png, side, folder=APPROVED):
    from PIL import Image
    p = os.path.join(folder, png)
    if not os.path.isfile(p):
        if folder not in SKIPPED:
            SKIPPED.add(folder)
            print("  reference images not here (%s): their checks are skipped" % folder)
        return None
    a = np.asarray(Image.open(p).convert("RGB"), np.float64) / 255.0
    return a[:TH] if side == "top" else a[TH + 6:]


def check(name, side, values, mock, cells=None, png=None, tol=TOL, folder=APPROVED, mask=None):
    appr = approved(png, side.key, folder) if png else None
    if appr is not None:
        dd = np.abs(np.round(mock[..., :3] * 255) / 255.0 - appr).max(axis=2)
        for x, y, w, h in mask or ():
            dd[max(0, y):y + h, max(0, x):x + w] = 0
        dm = float(dd.max())
        if dm > 1.0 / 255:
            ys, xs = np.where(dd > 1.0 / 255)
            raise SystemExit("%s: the mock rendered here differs from the reference %s by %.0f / 255 (x %d..%d, y %d..%d)"
                             % (name, png, dm * 255, xs.min(), xs.max(), ys.min(), ys.max()))
    ours = side.compose(values, cells)
    d = float(np.abs(ours - mock).max())
    dq = float(np.abs(side.compose(values, cells, quant=True) - mock).max())
    print("  %-26s draw list vs mock: max error %.6f; with 8-bit sprites %.1f / 255" % (name, d, dq * 255))
    if d > tol:
        if CACHE:
            from PIL import Image
            both = np.concatenate([ours, mock], axis=1)
            Image.fromarray((np.clip(both[..., :3], 0, 1) * 255).astype(np.uint8)).resize(
                (both.shape[1] * 2, both.shape[0] * 2)).save(os.path.join(CACHE, "fail_%s.png" % name.replace(" ", "_")))
        ys, xs = np.where(np.abs(ours - mock).max(axis=2) > tol)
        raise SystemExit("%s: the draw list does not compose the mock (x %d..%d, y %d..%d)"
                         % (name, xs.min(), xs.max(), ys.min(), ys.max()))
    return d


def fam(name, *idx):
    dims, ids = TXT.fam[name]
    k = 0
    for d, i in zip(dims, idx):
        assert 0 <= i < d, (name, idx)
        k = k * d + i
    return ids[k]


DETAIL = csm.DETAIL
TOP_HIDE = ["DecksPane", "ButtonsPane", "TabPane", "StartButtonPane", "DetailButtonPosition"]
B_ICON = "InformationBg/CommandBg/CommandIcon"
B_NAME = "InformationBg/CommandNameBg/CommandNameText"
MT_GROUPS = {"title": ["QuestTitlePane/TitleText"], "level": ["TypeBg/TypeText"],
             "b1i": ["SpecialBonusInfo01/" + B_ICON], "b1n": ["SpecialBonusInfo01/" + B_NAME],
             "b2i": ["SpecialBonusInfo02/" + B_ICON], "b2n": ["SpecialBonusInfo02/" + B_NAME]}


def pair_title(a1, a2):
    return "%sと%sを伸ばそう" % (eg.ATTR_JP[a1 - 1], eg.ATTR_JP[a2 - 1])


def mt_call(level, title, b1, b2):
    return lambda: gm.prefab(
        "level67", path=DETAIL, size=(750, TH / S), pad=0, active={k: False for k in TOP_HIDE}, exact=True,
        sprites={"SpecialBonusInfo01/" + B_ICON: csm.KIND_ICON[b1], "SpecialBonusInfo02/" + B_ICON: csm.KIND_ICON[b2]},
        sizes={"SpecialBonusInfo01/" + B_ICON: (51, 51), "SpecialBonusInfo02/" + B_ICON: (51, 51)},
        texts={"QuestTitlePane/TitleText": title, "TypeBg/TypeText": level,
               "SpecialBonusInfo01/" + B_NAME: es.KINDS[b1], "SpecialBonusInfo02/" + B_NAME: es.KINDS[b2],
               "BonusValueText": csm.loc("LABEL_SchoolMissionSelect_BonusValueFormat", "+{0}%").replace(
                   "{0}", str(es.MISSION["bonus_pct"]))},
        positions={"QuestTitlePane": (0, 520), "SpecialPane": (0, 330)})


def at_screen(img, h, w=None):
    """the level67 page (750 units wide) as mission_top puts it on the screen."""
    return drawn(h, lambda cv: gc.over(cv, img, ((w or TW) - img.shape[1]) // 2, 0), w)


def info_row_parts(icon, label, value=None, value_color=None):
    row = gc.nine_px("list_contents_bg", gg.u(690), 30)
    _, (bl, bb, br, bt) = gc.sprite("list_contents_bg")
    inner = lay.Rect(bl * S, bt * S, row.shape[1] - (bl + br) * S, row.shape[0] - (bt + bb) * S)
    cell = lay.Rect(inner.x, 0, inner.h + 2 * bt * S, row.shape[0])
    z = lambda: np.zeros_like(row)
    ic = z()
    if icon is not None:
        lay.place(ic, icon, cell, box=lay.opaque(icon))
    lb = z()
    lay.place(lb, gc.text_img(label, 8, gg.INK, bold=True), lay.Rect(cell.x1, inner.y, inner.x1 - cell.x1, inner.h),
              halign=0)
    val = None
    if value is not None:
        val = z()
        lay.place(val, gc.text_img(value, 8, value_color or gm.TEAL, bold=True), inner, halign=2)
    return row, ic, lb, val


def row_at(part, cx, cy, h):
    """a row part as gg.centered(screen, row, cx, cy) puts the row."""
    return drawn(h, lambda cv: gg.centered(cv, part, cx, cy))


def goal_values():
    """every goal School.goal can show: {(level, T, j): points}."""
    sc = es.School.__new__(es.School)
    out = {}
    for lv in range(3):
        for T in range(T_MIN, T_MAX + 1):
            sc.s = dict(level=lv, budget=T)
            for j in (0, 1):
                out[lv, T, j] = sc.goal(j)
    return out


class MissionTop(object):
    """mission_top: the families of its value sprites and the still layers (built once, shared by the challenge and deck-select screens)."""
    SLOTS = ("mt_level", "mt_title", "mt_b1i", "mt_b1n", "mt_b2i", "mt_b2n", "mt_icon0", "mt_label0", "mt_goal0",
             "mt_icon1", "mt_label1", "mt_goal1")

    @staticmethod
    def reserve(scr):
        for s in MissionTop.SLOTS:
            scr.slot(s)

    def __init__(self):
        m = sm.MOCK
        self.still = []
        runs = prefab_runs(mt_call(LEVEL_JP[m["level"]], pair_title(*m["targets"]), *m["bonus"]), MT_GROUPS)
        for tag, img in runs:
            self.still.append((tag, at_screen(img, TH) if tag is None else None))
        base = (LEVEL_JP[m["level"]], pair_title(*m["targets"])) + tuple(m["bonus"])
        def put(call, tag):
            return TXT.add(*split_draw.picture(lambda: at_screen(only_tag(call, MT_GROUPS, tag), TH)))
        lv = [put(mt_call(LEVEL_JP[k], *base[1:]), "level") for k in range(3)]
        TXT.family("MT_LEVEL", (3,), lv)
        tit = []
        for a1 in range(1, 5):
            for a2 in range(1, 5):
                tit.append(-1 if a1 == a2 else put(mt_call(base[0], pair_title(a1, a2), *base[2:]), "title"))
        TXT.family("MT_TITLE", (4, 4), tit)
        kinds = sorted(csm.KIND_ICON)
        for tag in ("b1i", "b1n", "b2i", "b2n"):
            ids = [-1]
            for k in range(1, max(kinds) + 1):
                b = list(base[2:])
                b[int(tag[1]) - 1] = k
                ids.append(put(mt_call(base[0], base[1], *b), tag) if k in csm.KIND_ICON else -1)
            TXT.family("MT_" + tag.upper(), (len(ids),), ids)
        self.rows = []
        for k in range(2):
            cy = 170 + 38 * k
            plate, _, _, _ = info_row_parts(None, "")
            self.rows.append(row_at(plate, TW / 2.0, cy, TH))
            icons, labels = [-1], [-1]
            for a in range(1, 5):
                _, ic, lb, _ = info_row_parts(gc.scaled("icon_school_zokusei_%02d" % a, 20, 20),
                                              "%sの目標" % eg.ATTR_JP[a - 1])
                icons.append(TXT.add(*row_at(ic, TW / 2.0, cy, TH)))
                labels.append(TXT.add(*row_at(lb, TW / 2.0, cy, TH)))
            TXT.family("MT_ICON%d" % k, (5,), icons)
            TXT.family("MT_LABEL%d" % k, (5,), labels)
        gv = goal_values()
        for k in range(2):
            cy = 170 + 38 * k
            ids = []
            cache = {}
            for lvl in range(3):
                for T in range(T_MIN, T_MAX + 1):
                    v = gv[lvl, T, k]
                    if v not in cache:
                        _, _, _, val = info_row_parts(None, "", "%d pt" % v)
                        cache[v] = TXT.add(*row_at(val, TW / 2.0, cy, TH))
                    ids.append(cache[v])
            TXT.family("MT_GOAL%d" % k, (3, T_MAX + 1 - T_MIN), ids)

    def draw(self, side):
        """onto a top side: the screen's background is the caller's."""
        for tag, layer in self.still:
            if tag is None:
                side.still(layer)
            else:
                side.value("mt_" + tag, "MT_" + tag.upper())
        for k in range(2):
            side.still(self.rows[k])
            side.value("mt_icon%d" % k, "MT_ICON%d" % k)
            side.value("mt_label%d" % k, "MT_LABEL%d" % k)
            side.value("mt_goal%d" % k, "MT_GOAL%d" % k)

    @staticmethod
    def values(level, targets, bonus, T):
        a1, a2 = targets
        v = {"mt_level": fam("MT_LEVEL", level), "mt_title": fam("MT_TITLE", a1 - 1, a2 - 1),
             "mt_b1i": fam("MT_B1I", bonus[0]), "mt_b1n": fam("MT_B1N", bonus[0]),
             "mt_b2i": fam("MT_B2I", bonus[1]), "mt_b2n": fam("MT_B2N", bonus[1])}
        for k, a in enumerate(targets):
            v["mt_icon%d" % k] = fam("MT_ICON%d" % k, a)
            v["mt_label%d" % k] = fam("MT_LABEL%d" % k, a)
            v["mt_goal%d" % k] = fam("MT_GOAL%d" % k, level, T - T_MIN)
        return v


def node_call(level, title, locked=False):
    return lambda: gm.prefab("sharedassets65.assets", path="MissionNode", pad=0, exact=True,
                             texts={"TypeText": level, "TitleText": title},
                             active={"Progress": False, "NeedStamina": False, "CampaignBadges": False,
                                     "Summary": False, "ClearRank": False, "Lock_open": False,
                                     "New_effects": False, "LockRoot": locked})


def node_picture(picture, locked=False):
    """mission_node's picture alone, on a canvas of the node's size."""
    n, r = gm.prefab("sharedassets65.assets", path="MissionNode", pad=0, exact=True,
                     texts={"TypeText": "", "TitleText": ""},
                     active={"Progress": False, "NeedStamina": False, "CampaignBadges": False, "Summary": False,
                             "ClearRank": False, "Lock_open": False, "New_effects": False, "LockRoot": locked},
                     rects=["MissionNode/Image", "MissionNode/TypeBg"])
    cv = np.zeros_like(n)
    if locked:
        picture = gm.dim(picture, 0.5)
    lay.place(cv, picture, csm.picture_slot(r), box=lay.opaque(picture))
    return cv


def pair_icons(a1, a2):
    return gg.hcat([gc.scaled("icon_school_zokusei_%02d" % a, 20, 20) for a in (a1, a2)], gap=2)


def footer_back(side, P):
    side.button("back", (P.img["BACK"], 6, gg.FOOT_Y + 1))


FRAME = lambda w, h: gc.nine_px("datecommand_select_frame", w + 6, h + 6, scale=0.25)


def tab_parts(scr, side, active):
    """level65's ThreeKindTab with toggle `active` on and the decided labels, a still."""
    side.still(drawn(BH, lambda cv: sx.place_tab(cv, sx.tab(active)), BW))
    hits = csm.challenge_tab_hits(active)
    for k, name in enumerate(("tab_daily", "tab_any", "tab_limited")):
        if k != active:
            scr.rects[name] = hits[k]


def entry_mark(x, y, w, h):
    """EVERY's RaidBossListItem/EntryBorder (挑戦中) over a w x h row at (x, y): (img, x, y) on the bottom side."""
    return drawn(BH, lambda cv: gc.over(cv, sx.entry_marker(w, h), x - sx.PAD, y - sx.PAD), BW)


def selected_mark(x, y, w, h):
    """the tapped row's frame: EntryBorder without the 挑戦中 caption, over a w x h row at (x, y)."""
    return drawn(BH, lambda cv: gc.over(cv, sx.selected_marker(w, h), x - sx.PAD, y - sx.PAD), BW)


def build_challenge(P, mt):
    m = sm.MOCK
    scr = Screen("CHAL")
    MissionTop.reserve(scr)
    top, bot = scr.top, scr.bot
    top.still(drawn(TH, lambda cv: gc.over(cv, gg.screen(TH), 0, 0)))
    mt.draw(top)
    bot.still(drawn(BH, lambda cv: gc.over(cv, gg.screen(BH, csm.loc("LABEL_SchoolMissionSelect_Title",
                                                                     "スクールチャレンジ選択")), 0, 0), BW))
    tab_parts(scr, bot, 1)
    panel = csm.CHAL_PANEL
    bot.still(drawn(BH, lambda cv: gg.panel(cv, *panel), BW))
    title0 = pair_title(*m["targets"])
    base_rows = None
    for k, lvl in enumerate(LEVEL_JP):
        call = node_call(lvl, title0)
        runs = prefab_runs(call, {"title": ["TitleText"]})
        node = call()
        x, y = (BW - node.shape[1]) // 2, panel.y + 8 + k * (node.shape[0] + gg.u(30))
        put = lambda img: drawn(BH, lambda cv: gc.over(cv, img, x, y), BW)
        for tag, img in runs:
            if tag is None:
                bot.still(put(img))
            else:
                bot.value("row%d_title" % k, "CH_TITLE%d" % k)
        bot.value("row%d_pic" % k, "CH_PIC%d" % k)
        bot.value("row%d_focus" % k, "CH_FOCUS%d" % k)
        scr.rects["row%d" % k] = (x, y, node.shape[1], node.shape[0])
        if k == 0:
            tit, pic = [], []
            for a1 in range(1, 5):
                for a2 in range(1, 5):
                    ok = a1 != a2
                    tit.append(TXT.add(*put(only_tag(node_call(lvl, pair_title(a1, a2)), {"t": ["TitleText"]}, "t")))
                               if ok else -1)
                    pic.append(TXT.add(*put(node_picture(pair_icons(a1, a2)))) if ok else -1)
            fam_rows = base_rows = (tit, pic)
        else:
            dy = y - (panel.y + 8)
            fam_rows = tuple([moved(t, 0, dy) for t in f] for f in base_rows)
        TXT.family("CH_TITLE%d" % k, (4, 4), fam_rows[0])
        TXT.family("CH_PIC%d" % k, (4, 4), fam_rows[1])
        fr = FRAME(*node.shape[1::-1])
        TXT.family("CH_FOCUS%d" % k, (1,), [TXT.add(*drawn(BH, lambda cv: gc.over(cv, fr, x - 3, y - 3), BW))])
        bot.value("row%d_mark" % k, "CH_MARK%d" % k)
        TXT.family("CH_MARK%d" % k, (1,), [TXT.add(*entry_mark(x, y, node.shape[1], node.shape[0]))])
        bot.value("row%d_sel" % k, "CH_SEL%d" % k)
        TXT.family("CH_SEL%d" % k, (1,), [TXT.add(*selected_mark(x, y, node.shape[1], node.shape[0]))])
    footer_back(bot, P)
    return scr


def moved(tid, dx, dy):
    """a text sprite moved by (dx, dy) (a new sprite with the same pixels)."""
    if tid < 0:
        return -1
    _n, _f, _w, _h, ox, oy, _d, p = TXT.pak.sprites[tid]
    return TXT.add(p, ox + dx, oy + dy)


def challenge_values(level_focus, targets, bonus, T):
    v = MissionTop.values(level_focus, targets, bonus, T)
    a1, a2 = targets
    for k in range(3):
        v["row%d_title" % k] = fam("CH_TITLE%d" % k, a1 - 1, a2 - 1)
        v["row%d_pic" % k] = fam("CH_PIC%d" % k, a1 - 1, a2 - 1)
        v["row%d_focus" % k] = fam("CH_FOCUS%d" % k, 0) if k == level_focus else -1
    return v


def deck_tabs_k(fn, path, k, rects=None):
    act = {"Toggle%d/Background/ActiveImage" % j: j == k for j in range(1, 6)}
    act["Toggle%d/Background/ActiveImage/Label" % k] = True
    txt = {"Toggle%d/Background/Label" % j: "デッキ" + "１２３４５"[j - 1] for j in range(1, 6)}
    txt["Toggle%d/Background/ActiveImage/Label" % k] = "デッキ" + "１２３４５"[k - 1]
    return gm.prefab(fn, path=path, pad=0, active=act, texts=txt, exact=True, rects=rects)


def deck_tab_rects(scr, fn, path):
    """the tap areas tab0..tab4: as wide as the toggles are drawn, the bar's whole height."""
    names = ["Toggle%d" % j for j in range(1, 6)]
    img, r = deck_tabs_k(fn, path, 1, rects=names)
    for k, (x, _y, w, _h) in enumerate(csm.tab_hits(img, [r[n] for n in names])):
        scr.rects["tab%d" % k] = (x, gg.DECK_COUNT.y, w, gg.DECK_COUNT.h)


def deck_kind_totals(m, deck):
    """screen_deck_select's per-kind sums (the deck's order, then the highest first, stable)."""
    tot = {}
    for i in [i for i in deck if i is not None]:
        c = m[i]
        tot[c["mc_school_main_kind"]] = tot.get(c["mc_school_main_kind"], 0) + c["mc_school_main_val"] // 100
        if c["mc_school_sub_kind"]:
            tot[c["mc_school_sub_kind"]] = tot.get(c["mc_school_sub_kind"], 0) + c["mc_school_sub_val"] // 100
    return [(k, tot[k]) for k in sorted(tot, key=lambda k: -tot[k])[:8]]


PCT_MAX = 999


def kind_plate_parts(kind, pct):
    """screen_deck_select's plate: (the plate with the kind's icon and name, the value) on the plate's canvas."""
    plate = gc.nine_px("deck_infomation_command_name_bg", gg.u(330), 14)
    _, (pl, pb, pr, pt) = gc.sprite("deck_infomation_command_name_bg")
    cap = lay.Rect(pl * S / 2.0, 0, plate.shape[0], plate.shape[0])
    body = lay.Rect(cap.x1, 0, plate.shape[1] - cap.x1 - pr * S / 2.0, plate.shape[0])
    a = plate.copy()
    if kind:
        ic = gc.scaled(csm.KIND_ICON[kind], 12, 12)
        lay.place(a, ic, cap, box=lay.opaque(ic))
        lay.place(a, gc.text_img(es.KINDS[kind], 8, gg.INK), body, halign=0)
    b = None
    if pct is not None:
        b = np.zeros_like(plate)
        lay.place(b, gc.text_img("%d%%" % pct, 8, gg.INK, bold=True), body, halign=2)
    return a, b


def build_deck_select(P, m, mt, deck):
    scr = Screen("DSEL")
    MissionTop.reserve(scr)
    top, bot = scr.top, scr.bot
    top.still(drawn(TH, lambda cv: gc.over(cv, gg.screen(TH), 0, 0)))
    mt.draw(top)
    bot.still(drawn(BH, lambda cv: gc.over(cv, gg.screen(BH, csm.loc("LABEL_SchoolMissionDetail_Title",
                                                                     "スクールデッキ選択")), 0, 0), BW))
    tabs = [TXT.add(*drawn(BH, lambda cv, k=k: gg.centered(cv, deck_tabs_k("level67", DETAIL + "/TabPane/FiveKindTab_s", k),
                                                            gg.DECK_COUNT.cx, gg.DECK_COUNT.cy), BW)) for k in range(1, 6)]
    TXT.family("DS_TABS", (5,), tabs)
    bot.value("tabs", "DS_TABS")
    deck_tab_rects(scr, "level67", DETAIL + "/TabPane/FiveKindTab_s")
    board = lay.Rect(3, 60, 234, 140)
    bot.still(drawn(BH, lambda cv: csm.select_backdrop(cv, board, csm.select_panel_bottom(board.y1 + 5)), BW))
    band = gc.nine_px("caption_deck_bg", gg.u(414), gg.u(42))
    bx = (BW - band.shape[1]) // 2
    bot.still(drawn(BH, lambda cv: gc.over(cv, band, bx, board.y + 5), BW))
    names = [TXT.add(*drawn(BH, lambda cv, k=k: lay.place(cv, gc.text_img("デッキ" + "１２３４５"[k], 8, gg.WHITE, bold=True),
                                                           lay.Rect(bx, board.y + 5, band.shape[1], band.shape[0])), BW))
             for k in range(5)]
    TXT.family("DS_NAME", (5,), names)
    bot.value("name", "DS_NAME")
    gx = (BW - (5 * gc.CELL + 4 * 4)) // 2
    TXT.family("DS_ECELL", (1,), [TXT.add(csm.empty_cell(), 0, 0)])
    for k in range(5):
        bot.cell("card%d" % k, gx + k * (gc.CELL + 4), board.y + 22)
        bot.value("card%d_empty" % k, "DS_ECELL", at=(gx + k * (gc.CELL + 4), board.y + 22))
    kinds = [-1] + [TXT.add(*crop(kind_plate_parts(k, None)[0])) if k in csm.KIND_ICON else -1 for k in range(1, 14)]
    TXT.family("DS_KIND", (14,), kinds)
    pcts = [TXT.add(*crop(kind_plate_parts(0, v)[1])) for v in range(PCT_MAX + 1)]
    TXT.family("DS_PCT", (PCT_MAX + 1,), pcts)
    TXT.family("DS_NOPLATE", (1,), [TXT.add(csm.empty_plate(), 0, 0)])
    for n in range(8):
        at = (8 + (n // 4) * 115, board.y + 70 + (n % 4) * 16)
        bot.value("kind%d" % n, "DS_KIND", at=at)
        bot.value("pct%d" % n, "DS_PCT", at=at)
        bot.value("plate%d_empty" % n, "DS_NOPLATE", at=at)
    row_y = board.y1 + 5
    bot.button("info", drawn(BH, lambda cv: gc.over(cv, csm.default_button(csm.loc(
        "LABEL_SchoolMissionDetail_CommandInfo", "コマンド\n情報", True)), 8, row_y), BW))
    bot.button("timetable", drawn(BH, lambda cv: gc.over(cv, csm.default_button(csm.loc(
        "LABEL_SchoolMissionDetail_Timetable", "時間割")), 8 + gg.u(140), row_y), BW))
    eb = csm.default_button(csm.loc("LABEL_SchoolMissionDetail_EditDeck", "デッキ編集"))
    bot.button("edit", drawn(BH, lambda cv: gc.over(cv, eb, BW - 8 - eb.shape[1], row_y), BW))
    st = csm.primary_button(csm.loc("LABEL_SchoolMissionDetail_Start", "チャレンジ開始"), 270, 65)
    bot.button("start", drawn(BH, lambda cv: gg.centered(cv, st, BW / 2.0, lay.between(row_y + gg.u(64) + 2, gg.FOOT_Y,
                                                                                       st.shape[0]) + st.shape[0] / 2.0), BW))
    footer_back(bot, P)
    return scr


def deck_select_values(level, targets, bonus, T, deck_no, kinds, slots=None, pad=False):
    """slots: the five slots (card index or None; None: all set)."""
    v = MissionTop.values(level, targets, bonus, T)
    v["tabs"] = fam("DS_TABS", deck_no)
    v["name"] = fam("DS_NAME", deck_no)
    for k in range(5):
        v["card%d_empty" % k] = fam("DS_ECELL", 0) if slots is not None and slots[k] is None else -1
    for n in range(8):
        k, pct = kinds[n] if n < len(kinds) else (0, None)
        v["kind%d" % n] = fam("DS_KIND", k) if k else -1
        v["pct%d" % n] = fam("DS_PCT", min(PCT_MAX, pct)) if pct is not None else -1
        v["plate%d_empty" % n] = fam("DS_NOPLATE", 0) if pad and n >= len(kinds) else -1
    return v


GROW_HIDE = TOP_HIDE + ["SpecialPane"]
RESET_TEXTS = [("LABEL_LevelNodeGrow_Info_LimitTimeFormatHour", "あと{0}時間", h) for h in range(1, 24)] + \
              [("LABEL_LevelNodeGrow_Info_LimitTimeFormatMinute", "あと{0}分", mn) for mn in range(1, 60)]


def grow_title_call(title):
    return lambda: gm.prefab("level67", path=DETAIL, size=(750, TH / S), pad=0,
                             active={k: False for k in GROW_HIDE}, exact=True,
                             texts={"QuestTitlePane/TitleText": title, "TypeBg/TypeText": csm.growth_badge()},
                             positions={"QuestTitlePane": (0, 520)})


def grow_info_call(rest, reset):
    key, fb, n = reset
    return lambda: gm.prefab("sharedassets65.assets", path="LevelNodeGrow/Background/Info", size=(690, 61), pad=0,
                             exact=True, texts={"Rest/CountText": csm.loc("LABEL_LevelNodeGrow_Info_RestCountFormat",
                                                                          "{0}回").replace("{0}", str(rest)),
                                                "Reset/TimeText": csm.loc(key, fb).replace("{0}", str(n))})


def item_icon(it):
    return gc.scaled("icon_shojisozai_%d" % (200000000 + it), 22, 22)


def build_limited(P):
    """the 期間限定 page: the tab on 期間限定 and EVERY's MissionListNode/NoMissionMessage in the list panel."""
    scr = Screen("LIM")
    scr.top.still(drawn(TH, lambda cv: gc.over(cv, gg.screen(TH), 0, 0)))
    bot = scr.bot
    bot.still(drawn(BH, lambda cv: gc.over(cv, sx.limited_page(True), 0, 0), BW))
    hits = csm.challenge_tab_hits(2)
    scr.rects["tab_daily"], scr.rects["tab_any"] = hits[0], hits[1]
    footer_back(bot, P)
    return scr


DECKEDIT = csm.DECKEDIT
ROW_GROUPS = {"name": ["Setting/CardName/Name"], "namebg": ["CardNameBG"], "micon": ["MainCommand/KindBG/KindIcon"],
              "mval": ["MainCommand/Value"], "sicon": ["SubCommand/KindBG/KindIcon"], "sval": ["SubCommand/Value"]}
ROW_TAGS = ("name", "namebg", "micon", "mval", "sicon", "sval")
GIRLS = ("manaka", "rinko", "nene")
PAGES_MAX = 10


def sd_call(k, disabled=False):
    return lambda: gm.prefab("sharedassets70.assets", path="SchoolDeck", pad=0,
                             texts={"DeckNamePane/Name": "デッキ" + "１２３４５"[k]},
                             active={"DisableBG": disabled, "SchoolRestrictDialogRoot": False}, exact=True)


def row_call(c):
    girl = GIRLS[eg.girl_of(c)]
    texts = {"Setting/CardName/Name": c["card_name"],
             "MainCommand/Value": "%d%%" % (c["mc_school_main_val"] // 100),
             "SubCommand/Value": "%d%%" % (c["mc_school_sub_val"] // 100) if c["mc_school_sub_kind"] else "-"}
    return lambda: gm.prefab("sharedassets70.assets", path="CardSchoolDeck", pad=0, texts=texts, exact=True,
                             sprites=dict({"CardNameBG": "deck_hensei_cardname_bg_" + girl,
                                           "MainCommand/KindBG/KindIcon": csm.KIND_ICON[c["mc_school_main_kind"]]},
                                          **({"SubCommand/KindBG/KindIcon": csm.KIND_ICON[c["mc_school_sub_kind"]]}
                                             if c["mc_school_sub_kind"] else {})),
                             active={"DisableBG": False, "NoSetting": False, "ButtonMask": False,
                                     "EventSpecialCommand01": False, "EventSpecialCommand02": False})


def build_deck_edit(P, m):
    scr = Screen("EDIT")
    top, bot = scr.top, scr.bot
    top.still(drawn(TH, lambda cv: gc.over(cv, gg.screen(TH), 0, 0)))
    cy = TH / 2.0 - 4
    top.still(drawn(TH, lambda cv: csm.edit_backdrop(cv, csm.edit_pill_cy(cy))))
    sd_at = lambda img: drawn(TH, lambda cv: gg.centered(cv, img, TW / 2.0, cy))
    gsd = {"name": ["DeckNamePane/Name"]}
    for tag, img in prefab_runs(sd_call(0), gsd):
        if tag is None:
            top.still(sd_at(img))
        else:
            top.value("deck_name", "DE_NAME")
    TXT.family("DE_NAME", (5,), [TXT.add(*sd_at(only_tag(sd_call(k), gsd, "name"))) for k in range(5)])
    c0 = m[0]
    runs = prefab_runs(row_call(c0), ROW_GROUPS)
    whole = row_call(c0)()
    rh, rw = whole.shape[:2]
    cell_xy = (int(round((310 - 240) * S - gc.CELL / 2.0)), int(round(rh / 2.0 - gc.CELL / 2.0)))
    empty = csm.deck_row(m, None)
    assert empty.shape == whole.shape
    TXT.family("DE_EMPTY", (1,), [TXT.add(empty, 0, 0)])
    nrun = 0
    seq = []
    for tag, img in runs:
        if tag is None:
            TXT.family("DR_RUN%d" % nrun, (1,), [TXT.add(img, 0, 0)])
            seq.append("run%d" % nrun)
            nrun += 1
        else:
            seq.append(tag)
    per = {t: [] for t in ROW_TAGS}
    for c in m:
        call = row_call(c)
        for t in ROW_TAGS:
            img, x, y = crop(only_tag(call, ROW_GROUPS, t))
            per[t].append(TXT.add(img, x, y) if img is not None else -1)
    for t in ROW_TAGS:
        TXT.family("DR_" + t.upper(), (len(m),), per[t])
    for k in range(5):
        x, y = int(round(TW / 2.0 - rw / 2.0)), int(round(cy + (-300 + 150 * k) * S + 12 - rh / 2.0))
        top.value("row%d_empty" % k, "DE_EMPTY", at=(x, y))
        for s in seq:
            top.value("row%d_%s" % (k, s), "DR_" + s.upper(), at=(x, y))
        top.cell("row%d_cell" % k, x + cell_xy[0], y + cell_xy[1])
    scr.consts.append("constexpr int SCH_EDIT_ROW_RUNS = %d;   // DR_RUN0.. per set row" % nrun)
    TXT.family("DE_LOCK", (1,), [TXT.add(*sd_at(only_tag(sd_call(0, True), {"d": ["CardPane/DisableBG"]}, "d")))])
    top.value("lock", "DE_LOCK")
    bot.still(drawn(BH, lambda cv: gc.over(cv, gg.screen(BH, csm.loc("LABEL_SchoolDeckEdit_Title", "スクールデッキ編集")),
                                           0, 0), BW))
    tabs = [TXT.add(*drawn(BH, lambda cv, k=k: gg.centered(cv, deck_tabs_k("level70", DECKEDIT + "/Tab/FiveKindTab_s", k),
                                                            gg.DECK_COUNT.cx, gg.DECK_COUNT.cy), BW)) for k in range(1, 6)]
    TXT.family("DE_TABS", (5,), tabs)
    bot.value("tabs", "DE_TABS")
    deck_tab_rects(scr, "level70", DECKEDIT + "/Tab/FiveKindTab_s")
    bot.still(drawn(BH, lambda cv: gg.panel(cv, *gg.DECK_BOARD), BW))
    grid, prow = lay.list_layout(gg.DECK_PANEL, 5, 4, gc.CELL, 4, gc.ARROW_H)
    band = np.zeros((11, gc.CELL, 4))
    band[...] = (0xB0 / 255.0, 0x26 / 255.0, 0x6F / 255.0, 0xD0 / 255.0)
    mark = np.zeros((gc.CELL, gc.CELL, 4))
    gc.over(mark, band, 0, gc.CELL - 11)
    gg.centered(mark, P.img["T_INDECK"], gc.CELL / 2.0, gc.CELL - 6)
    TXT.family("DE_MARK", (1,), [TXT.add(mark, 0, 0)])
    sel = gc.nine_px("datecommand_select_frame", gc.CELL + 6, gc.CELL + 6, scale=0.25)
    TXT.family("DE_SEL", (1,), [TXT.add(sel, -3, -3)])
    for k in range(20):
        x, y = grid.x + (k % 5) * (gc.CELL + 4), grid.y + (k // 5) * (gc.CELL + 4)
        bot.cell("c%d" % k, x, y)
        bot.value("c%d_sel" % k, "DE_SEL", at=(x, y))
        bot.value("c%d_mark" % k, "DE_MARK", at=(x, y))
    scr.consts.append("constexpr UiGrid EDIT_GRID = {%d, %d, %d, %d, 4, 4, 5, 4};" % (grid.x, grid.y, gc.CELL, gc.CELL))
    bot.still(drawn(BH, lambda cv: gc.over(cv, gc.scaled("btn_left", gc.ARROW_W, gc.ARROW_H), prow.x, prow.y), BW))
    bot.still(drawn(BH, lambda cv: gc.over(cv, gc.scaled("btn_right", gc.ARROW_W, gc.ARROW_H), prow.x1 - gc.ARROW_W,
                                           prow.y), BW))
    pages = []
    for n in range(1, PAGES_MAX + 1):
        for pg in range(1, n + 1):
            pages.append(TXT.add(*drawn(BH, lambda cv: lay.place(cv, gc.text_img("%d/%d" % (pg, n), 8, gg.INK), prow),
                                        BW)))
    TXT.family("DE_PAGE", (len(pages),), pages)
    bot.value("page", "DE_PAGE")
    scr.rects["pager"] = tuple(prow)
    fimgs = [csm.filter_button(g) for g in range(4)]
    simgs = [csm.sorter_button(k) for k in range(len(csm.SORT_KINDS))]
    fam_f, fam_s = [], []
    for f in fimgs:
        (x, y), _ = csm.tool_places(f, simgs[0])
        fam_f.append(TXT.add(f, x, y))
        scr.rects["filter"] = (x, y, f.shape[1], f.shape[0])
    for so in simgs:
        _, (x, y) = csm.tool_places(fimgs[0], so)
        fam_s.append(TXT.add(so, x, y))
        scr.rects["sort"] = (x, y, so.shape[1], so.shape[0])
    assert len(set(f.shape for f in fimgs)) == 1 and len(set(so.shape for so in simgs)) == 1
    TXT.family("DE_FILTER", (4,), fam_f)
    TXT.family("DE_SORT", (len(simgs),), fam_s)
    bot.value("filter", "DE_FILTER")
    bot.value("sort", "DE_SORT")
    scr.consts.append("constexpr int SCH_EDIT_SORTS = %d;   // cards_sub_mock.SORT_KINDS" % len(simgs))
    ci = csm.default_button(csm.loc("LABEL_SchoolDeckEdit_Detail", "コマンド\n情報", True))
    rs = csm.default_button(csm.loc("LABEL_SchoolDeckEdit_Reset", "リセット"))
    au = csm.default_button(csm.loc("LABEL_SchoolDeckEdit_AutoBuild", "自動編集"))
    row_y = lay.between(gg.DECK_PANEL.y1, gg.DECK_BOARD.y1, ci.shape[0])
    for hit, img, x in (("info", ci, -280), ("reset", rs, 140), ("auto", au, 280)):
        bot.button(hit, drawn(BH, lambda cv: gc.over(cv, img, int(round(BW / 2.0 + x * S - img.shape[1] / 2.0)), row_y),
                              BW))

    def tabs_only(cv):
        for k, _tab in enumerate(gg.FOOT_TABS):
            x = gg.FOOT_TAB_X + k * gg.FOOT_TAB_W
            gc.over(cv, P.img["FOOT_PLATE"], x, gg.FOOT_Y)
            gc.over(cv, P.img["FOOT_%d" % k] * (120 / 255.0), x, gg.FOOT_Y)
    bot.still(drawn(BH, tabs_only, BW))
    footer_back(bot, P)
    scr.consts.append("constexpr int SCH_EDIT_PAGES_MAX = %d;" % PAGES_MAX)
    return scr


def deck_edit_values(deck_no, rows, owned, marked, focus, page, pages, locked=False, tools=None):
    """rows: the deck's 5 card indices (None empty)."""
    v = {"deck_name": fam("DE_NAME", deck_no), "tabs": fam("DE_TABS", deck_no),
         "page": fam("DE_PAGE", pages * (pages - 1) // 2 + page - 1), "lock": fam("DE_LOCK", 0) if locked else -1,
         "filter": fam("DE_FILTER", tools[0]) if tools else -1, "sort": fam("DE_SORT", tools[1]) if tools else -1}
    nrun = sum(1 for f in TXT.fam if f.startswith("DR_RUN"))
    for k, i in enumerate(rows):
        v["row%d_empty" % k] = fam("DE_EMPTY", 0) if i is None else -1
        for r in range(nrun):
            v["row%d_run%d" % (k, r)] = fam("DR_RUN%d" % r, 0) if i is not None else -1
        for t in ROW_TAGS:
            v["row%d_%s" % (k, t)] = fam("DR_" + t.upper(), i) if i is not None else -1
    for k in range(20):
        v["c%d_mark" % k] = fam("DE_MARK", 0) if k < len(owned) and owned[k] in marked else -1
        v["c%d_sel" % k] = fam("DE_SEL", 0) if k == focus else -1
    return v


RES_FRAMES = ["ResultP01Frame01", "ResultP01Frame02"]
RES_OTHERS = ["ResultP01Frame02Connect", "ResultP01Frame02Marathon", "ResultP02Frame01", "ResultP03Frame01",
              "ResultP03Frame02", "ResultP04Frame01", "ResultP04Frame02", "ResultP05Frame01"]
DIGITS = ("Hundred's Place Image", "Ten's Place Image", "One's Place Image")
RES_GROUPS = {"level": ["TypeBg/TypeText"], "d2": ["SpriteValueIndicator/" + DIGITS[0]],
              "d1": ["SpriteValueIndicator/" + DIGITS[1]], "d0": ["SpriteValueIndicator/" + DIGITS[2]],
              "gauge": ["RankGauge/Gauge"], "borders": ["RankGauge/BorderBase"], "best": ["BestResult/Count"]}
RANK_FAIL = es.RANK_FAIL
COUNT_MAX = 99


def rank_turns_T(T):
    return [es.RANK_PCT[r] * T // 100 for r in range(4)]


def gauge_len(T, turn):
    return int(max(0.0, min(1.0, (T - turn) / float(T - 1))) * 538.0)


def res_call(level=1, T=12, turn=9, rank=2, best="8", rects=None):
    texts = {"ResultP01Frame01/Frame_SRT/TypeBg/TypeText": es.LEVELS[level][0],
             "ResultP01Frame01/Frame_SRT/Title": "今週のミッション", "BestResult/Count": best}
    positions = {"ResultP01Frame01": (0, 338 - 42), "ResultP01Frame02": (0, -84.5 - 42)}
    for r, name in enumerate(("RankC", "RankB", "RankA", "RankS")):
        positions["BorderBase/" + name] = (gauge_len(T, rank_turns_T(T)[r]), 0.0)
    bar, shadow = sm.gauge_colours()[0 if rank == RANK_FAIL else rank + 1]
    return lambda: gm.prefab("level68", texts=texts, active={k: False for k in RES_OTHERS}, size=(750, sm.TOP_UNITS),
                             path=sm.RESULT, positions=positions, sizes={"RankGauge/Gauge": (gauge_len(T, turn), 28.0)},
                             colors={"Gauge/GaugeBar": bar, "GaugeBar/GaugeBarShadow": shadow},
                             values={"TurnCount/SpriteValueIndicator": turn}, pad=0, exact=True, rects=rects)


def rank_of_T(T, turns):
    """every_school's rank of a clear on turn `turns` of a T-turn week (C 0 .. S 3)."""
    return max(r for r in range(4) if turns * 100 <= es.RANK_PCT[r] * T)


def norma_call(a, count):
    return lambda: gm.prefab("sharedassets68.assets", path=sm.NORMA, pad=sm.OUTSIDE, exact=True,
                             texts={"Label": eg.ATTR_JP[a - 1], "Count": count},
                             active={"Icons/Icon%d" % j: j == a for j in range(1, 5)})


def cell_call(icon, count):
    return lambda: gm.prefab("sharedassets68.assets", path=sm.ITEM_ICON, pad=sm.OUTSIDE, exact=True,
                             sprites={"Icon_SRT/Icon_img": icon}, texts={"AddBg/CountText": count},
                             active={"RewardMask": False, "CountMask": False, "FailureLabel": False})


def reward_icons():
    """the reward cells' icons: the items (every_growth.ALL_ITEMS order), then the four attributes (彼氏力, OURS)."""
    out = ["icon_shojisozai_%d" % (200000000 + it) for it in eg.ALL_ITEMS]
    return out + ["icon_school_zokusei_%02d" % a for a in range(1, 5)]


def count_texts():
    """the reward cells' counts: ×0..×COUNT_MAX (LABEL_ItemIcon_Large_Count), then +1..+9 (彼氏力)."""
    fmt = gm.ed.loc("LABEL_ItemIcon_Large_Count", "×{0}")
    return [fmt.replace("{0}", str(n)) for n in range(COUNT_MAX + 1)] + ["+%d" % n for n in range(1, 10)]


def draw_badges():
    c = sm.TOP_UNITS / 2.0
    bx, by = (375 + 247.5) * S, (c - (338 - 42) + 1.5) * S
    out = []
    for r in range(5):
        def draw(cv, r=r):
            if r == RANK_FAIL:
                im, _ = gc.sprite("icon_rank_mitassei")
                gm.centered(cv, gm.spr("icon_rank_mitassei", int(round(im.width * S)), int(round(im.height * S))), bx, by)
                return
            gm.centered(cv, gm.spr("icon_rank_budge_bg", 64, 64), bx, by)
            gm.centered(cv, gm.spr("icon_rank_budge_%s" % "cbas"[r], 61, 61), bx, by)
        out.append(drawn(TH, draw))
    return out


def build_result(P):
    import time
    t0 = time.time()
    scr = Screen("RESULT")
    top, bot = scr.top, scr.bot
    top.still(drawn(TH, lambda cv: gc.over(cv, gm.background(TW, TH), 0, 0)))
    ui0 = res_call()()
    ox = (TW - ui0.shape[1]) / 2.0
    at_ui = lambda img: drawn(TH, lambda cv: gm.over(cv, img, ox, 0))
    for tag, img in prefab_runs(res_call(), RES_GROUPS):
        if tag is None:
            top.still(at_ui(img))
        else:
            top.value(tag, "RS_" + tag.upper())
    TXT.family("RS_LEVEL", (3,), [TXT.add(*at_ui(only_tag(res_call(level=k), RES_GROUPS, "level"))) for k in range(3)])
    for tag, place, vals in (("d0", 1, [10 + d for d in range(10)]), ("d1", 10, [100 + 10 * d for d in range(10)]),
                             ("d2", 100, [100 * d if d else 100 for d in range(10)])):
        ids = []
        for d, v in enumerate(vals):
            if tag == "d2" and (d == 0 or v > T_MAX):
                ids.append(-1)
                continue
            ids.append(TXT.add(*at_ui(only_tag(res_call(turn=v), RES_GROUPS, tag))))
        TXT.family("RS_" + tag.upper(), (10,), ids)
    gids, cache = [], {}
    for T in range(T_MIN, T_RING + 1):
        for turn in range(0, T + 1):
            for failed in (False, True):
                rank = RANK_FAIL if failed or turn == 0 else rank_of_T(T, turn)
                key = (gauge_len(T, turn), rank)
                if key not in cache:
                    cache[key] = TXT.add(*at_ui(only_tag(res_call(T=T, turn=turn, rank=rank), RES_GROUPS, "gauge")))
                gids.append(cache[key])
    TXT.family("RS_GAUGE", (len(gids),), gids)
    TXT.family("RS_BORDERS", (T_RING + 1 - T_MIN,), [TXT.add(*at_ui(only_tag(res_call(T=T), RES_GROUPS, "borders")))
                                                     for T in range(T_MIN, T_RING + 1)])
    TXT.family("RS_BEST", (T_MAX + 1,), [TXT.add(*at_ui(only_tag(res_call(best=str(b) if b else "-"), RES_GROUPS, "best")))
                                         for b in range(T_MAX + 1)])
    print("  result: the prefab's values in %.0f s" % (time.time() - t0))
    badges = [TXT.add(*b) for b in draw_badges()]
    assert min(badges) >= 0, "the rank badges drew nothing"
    TXT.family("RS_BADGE", (5,), badges)
    top.value("badge", "RS_BADGE")
    _, pos = res_call(rects=["MissionResultNormas/Pos1", "MissionResultNormas/Pos2"])()
    ng = {"label": ["Label"], "icon": ["Icons"], "count": ["Count"]}
    for k in range(2):
        p = pos["MissionResultNormas/Pos%d" % (k + 1)]
        put = lambda img, p=p: drawn(TH, lambda cv: gm.centered(cv, img, ox + p.cx, p.cy))
        for tag, img in prefab_runs(norma_call(1, "9"), ng):
            if tag is None:
                top.still(put(img))
            else:
                top.value("norma%d_%s" % (k, tag), "RN_%s%d" % (tag.upper(), k))
        for tag in ("label", "icon"):
            TXT.family("RN_%s%d" % (tag.upper(), k), (5,), [-1] + [TXT.add(*put(only_tag(norma_call(a, "9"), ng, tag)))
                                                                   for a in range(1, 5)])
        TXT.family("RN_COUNT%d" % k, (T_MAX + 1,), [TXT.add(*put(only_tag(norma_call(1, str(n) if n else "-"), ng, "count")))
                                                     for n in range(T_MAX + 1)])
    print("  result: the goals in %.0f s" % (time.time() - t0))
    bot.still(drawn(BH, lambda cv: gc.over(cv, gm.background(BW, BH), 0, 0), BW))
    active = {k: False for k in RES_FRAMES + RES_OTHERS if k != "ResultP04Frame02"}
    cells = ["Rewards/Reward%d" % k for k in range(10)]
    ui2, cpos = gm.prefab("level68", texts={"ResultP04Frame02/Frame_SRT/Rewards/Title": "クリア報酬"}, active=active,
                          size=(750, BH / S), path=sm.RESULT, positions={"ResultP04Frame02": (0, 0)}, pad=0, exact=True,
                          rects=cells)
    bx0 = (BW - ui2.shape[1]) / 2.0
    bot.still(drawn(BH, lambda cv: gm.over(cv, ui2, bx0, 0), BW))
    cg = {"icon": ["Icon_SRT/Icon_img"], "count": ["AddBg/CountText"]}
    icons, counts = reward_icons(), count_texts()
    c0 = cell_call(icons[0], counts[1])
    cw = c0().shape
    seq, nrun = [], 0
    for tag, img in prefab_runs(c0, cg):
        if tag is None:
            TXT.family("RC_RUN%d" % nrun, (1,), [TXT.add(img, 0, 0)])
            seq.append("run%d" % nrun)
            nrun += 1
        else:
            seq.append(tag)
    TXT.family("RC_ICON", (len(icons),), [TXT.add(*crop(only_tag(cell_call(ic, counts[1]), cg, "icon"))) for ic in icons])
    TXT.family("RC_COUNT", (len(counts),), [TXT.add(*crop(only_tag(cell_call(icons[0], t), cg, "count"))) for t in counts])
    for k in range(10):
        p = cpos[cells[k]]
        at = (int(round(bx0 + p.cx - cw[1] / 2.0)), int(round(p.cy - cw[0] / 2.0)))
        for s in seq:
            bot.value("cell%d_%s" % (k, s), "RC_" + s.upper(), at=at)
    scr.consts.append("constexpr int SCH_RESULT_CELL_RUNS = %d, SCH_RESULT_COUNT_MAX = %d, SCH_RESULT_ICONS = %d;"
                      % (nrun, COUNT_MAX, len(icons)))
    print("  result: built in %.0f s" % (time.time() - t0))
    return scr


def result_gauge_index(T, turn, failed):
    """RS_GAUGE's index of (T, turn, failed) for T <= T_RING."""
    k = 0
    for t in range(T_MIN, T):
        k += (t + 1) * 2
    return k + turn * 2 + (1 if failed else 0)


def result_values(level, T, turns, rank, best, targets, reached, rewards):
    """rank: C 0 .. S 3 or RANK_FAIL."""
    Tr = min(T, T_RING)
    v = {"level": fam("RS_LEVEL", level), "badge": fam("RS_BADGE", rank), "best": fam("RS_BEST", best),
         "borders": fam("RS_BORDERS", Tr - T_MIN),
         "gauge": fam("RS_GAUGE", result_gauge_index(Tr, turns if T <= T_RING else (turns * T_RING * 2 + T) // (2 * T),
                                                     rank == RANK_FAIL))}
    v["d0"] = fam("RS_D0", turns % 10)
    v["d1"] = fam("RS_D1", turns // 10 % 10) if turns >= 10 else -1
    v["d2"] = fam("RS_D2", turns // 100) if turns >= 100 else -1
    for k in range(2):
        v["norma%d_label" % k] = fam("RN_LABEL%d" % k, targets[k])
        v["norma%d_icon" % k] = fam("RN_ICON%d" % k, targets[k])
        v["norma%d_count" % k] = fam("RN_COUNT%d" % k, reached[k])
    nrun = sum(1 for f in TXT.fam if f.startswith("RC_RUN"))
    for k in range(10):
        on = k < len(rewards)
        for r in range(nrun):
            v["cell%d_run%d" % (k, r)] = fam("RC_RUN%d" % r, 0) if on else -1
        v["cell%d_icon" % k] = fam("RC_ICON", rewards[k][0]) if on else -1
        v["cell%d_count" % k] = fam("RC_COUNT", rewards[k][1]) if on else -1
    return v


def mock_rewards():
    icons, counts = reward_icons(), count_texts()
    return [(icons.index(ic), counts.index(t)) for ic, t in sm.rewards()]


HUD_HIDE = ["SelectCommand", "StartCover", "CommandResult", "SchoolFooter", "AutoButtonPosition", "MenuButtonPosition",
            "TreasureBoxes", "CommandResult_BackImage", "DebugButtonPosiiton", "DebugClearButtonPosiiton",
            "DebugMarathonClearButtonPosiiton", "CommandCursor", "YohouEffectPosition"]
HUD_NO_BONUS = (198, 230, 30, 12)
HUD_GROUPS = {"name": ["NameAndDayBg/MissionNameText"], "weekday": ["NameAndDayBg/DayOfWeekText"],
              "zone": ["NameAndDayBg/TimeZoneText"], "cmdname": ["CommandBonus/CommandNameText"],
              "cmdbonus": ["CommandBonus/BonusValueText"], "ring_g": ["Background/Gauges"],
              "ring_d1": ["SpriteValueIndicator/Ten's Place Image"], "ring_d0": ["SpriteValueIndicator/One's Place Image"],
              "ring_b": ["RestTurnIndicator/MovingRank"]}
WEEKDAYS = ("月曜日", "火曜日", "水曜日", "木曜日", "金曜日", "土曜日", "日曜日")
PARAM_POS = ((-175, -74), (175, -74), (-175, -209), (175, -209))
DECK_POS = ((-257, -154), (-127, -108), (0, -154), (127, -108), (257, -154))
VALUE_MAX = 9999
PRED_MAX = 999


def hud_view(level=1, weekday=2, slot=0, command=None, bonus=0, T=12, played=5, name=None, ring_of=None):
    """the level4 scene's own parts of hud() (no gauge group: it is drawn apart), its kwargs."""
    texts = {"NameAndDayBg/MissionNameText": name or "今週のミッション " + es.LEVELS[level][0],
             "NameAndDayBg/DayOfWeekText": WEEKDAYS[weekday],
             "NameAndDayBg/TimeZoneText": gm.ed.loc(sm.TIME_ZONE_KEYS[slot], ("MORNING", "AFTERNOON", "EVENING", "NIGHT")[slot]),
             "CommandBonus/CommandNameText": es.COMMANDS[command][0] if command else "",
             "CommandBonus/BonusValueText": sm.bonus_text(bonus)}
    ring = (ring_of or ring_state_T)(T, played)
    texts.update(ring.pop("texts"))
    return texts, ring


def ring_state_T(T, played):
    import math
    rest = T - played
    ratio = max(0.0, min(1.0, rest / float(T)))
    b = rank_turns_T(T)
    fills = {}
    for k, name in enumerate(("Gauge_C", "Gauge_B", "Gauge_A", "Gauge_S")):
        edge = 0.0 if k == 3 else max(0.0, min(1.0, b[k + 1] / float(T)))
        fills[name] = min(ratio, 1.0 - edge)
    ahead = [r for r in range(4) if b[r] >= played + 1]
    rank = (min(ahead, key=lambda r: (b[r], r)) + 1) if ahead else 0
    th = 2.0 * math.pi * (ratio - 0.75)
    return dict(values={"RestTurnPane/SpriteValueIndicator": rest}, fills=fills,
                positions={"RestTurnIndicator/MovingRank": (sm.RING_RADIUS * math.cos(th), sm.RING_RADIUS * math.sin(th))},
                texts={"MovingRank/RankText": gm.ed.loc(sm.RANK_KEYS[rank], "")})


def hud_call(rise=True, extra_hide=(), **kw):
    texts, ring = hud_view(**kw)
    active = {k: False for k in HUD_HIDE + list(extra_hide) + ["DecreaseMask" if rise else "IncreaseMask", "SpiritGauge"]}
    return lambda: gm.prefab("level4", texts=texts, active=active, size=(750, sm.TOP_UNITS), path=sm.SCENE, scale=S,
                             pad=0, exact=True, plate_fixed=sm.header_scales(), **ring)


def gauge_parts(cur, nxt, face, balloon=True):
    """hud()'s SpiritGauge group: (its images, supersampled; the gauge's texts' kwargs)."""
    rise = nxt >= cur
    if rise:
        sizes = {"CurrentGaugeMask": (sm.GAUGE_W * cur / 100.0, 26.0), "IncreaseMask": (sm.GAUGE_W * nxt / 100.0, 26.0)}
    else:
        sizes = {"CurrentGaugeMask": (sm.GAUGE_W * nxt / 100.0, 26.0), "DecreaseMask": (sm.GAUGE_W * cur / 100.0, 26.0)}
    gactive = {k: False for k in ("YohouEffectPosition", "DecreaseMask" if rise else "IncreaseMask", "BalloonHelp/HelpText")}
    gactive["BalloonHelp"] = balloon
    gkw = dict(path=sm.GAUGE_PATH, exact=True, active=gactive, sizes=sizes, sprites={"SpritGaugeImages/FaceIcon": face})
    k = sm.BALLOON_K
    left = sm.BALLOON_RECT[0] - sm.BALLOON_RECT[2] / 2.0
    gsup = dict(gkw, sizes=dict(sizes, BalloonHelp=(sm.BALLOON_RECT[2] * k, sm.BALLOON_RECT[3] * k)),
                positions={"BalloonHelp": (left + sm.BALLOON_RECT[2] * k / 2.0, sm.BALLOON_RECT[1])})
    ITEMS.keep = lambda node, anc, kind: kind != "text"
    try:
        img = sm.supersampled("level4", sm.GAUGE_UNITS, S, sm.GAUGE_PAD, ss=sm.GAUGE_SS, **gsup)
    finally:
        ITEMS.keep = None
    return img, gkw


def gauge_text(gkw, rate_text, delta, tag):
    """one of the gauge's texts (label / rate / delta) at the scene's scale, on the group's canvas."""
    sfx = {"label": "SpiritLabelText", "rate": "SpiritRateText", "delta": "ParamAdd/PredictionText"}[tag]
    ITEMS.keep = lambda node, anc, kind: kind == "text" and "/".join(
        getattr(n, "name", "") for n in anc + (node,)).endswith(sfx)
    try:
        return gm.prefab("level4", scale=S, pad=sm.GAUGE_PAD, texts={"SpiritRateText": rate_text,
                                                                     "ParamAdd/PredictionText": delta}, **gkw)
    finally:
        ITEMS.keep = None


def spirit_pairs():
    """the (F now, F after the slot) pairs a 予定入力 slot can show: every command's 疲労 (action.btbl, with 何もしない's rest) from every F."""
    fats = sorted(set(r[6] for r in es.command_rows()) | {0})
    out = []
    for f in range(es.SPIRIT_F_MAX + 1):
        for d in fats:
            n = min(es.SPIRIT_F_MAX, max(0, f + d))
            if (f, n) not in out:
                out.append((f, n))
    return out


def box_digit(a, defs, place, idx):
    orig = ed.set_sprite_value

    def setv(node, value):
        orig(node, value)
        if node.name != "CurrentValueIndicator":
            return
        vi = node.value_indicator
        k = vi["zero_index"] if idx == 10 else idx
        for img in vi["places"]:
            if img.name == place:
                img.active = True
                img.image = dict(img.image, sprite_ref=vi["digits"][k][0], sprite=vi["digits"][k][1])
    ed.set_sprite_value = setv
    try:
        return sm.param(a, defs[a], S, 1000, "", 0)
    finally:
        ed.set_sprite_value = orig


def still_under(side, x0, y0, shape):
    """the side's still layers so far, cut to the rect (x0, y0, shape): what a box is drawn over."""
    cv = np.zeros((side.h, TW, 4))
    for op in side.ops:
        if op[0] == "S":
            gc.over(cv, op[1], op[2], op[3])
    out = np.zeros(shape[:2] + (4,))
    h, w = shape[:2]
    ys, xs = slice(max(0, y0), min(side.h, y0 + h)), slice(max(0, x0), min(TW, x0 + w))
    out[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0] = cv[ys, xs]
    return out


def box_delta(under, scr_base, img, bx0, by0):
    """a HUD box's change on the screen: the box `img` instead of the base box (scr_base, over `under`) as (P over N stacked, x, y)."""
    d = under[..., :3] * (1 - img[..., 3:4]) + img[..., :3] - scr_base
    msk = np.abs(d).max(axis=2) > 0.5 / 255
    if not msk.any():
        return None
    ys, xs = np.where(msk)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    dd, mm = d[y0:y1, x0:x1], msk[y0:y1, x0:x1, None]
    out = np.zeros((2 * (y1 - y0), x1 - x0, 4))
    out[:y1 - y0, :, :3], out[y1 - y0:, :, :3] = np.maximum(dd, 0) * mm, np.maximum(-dd, 0) * mm
    out[:y1 - y0, :, 3:4] = out[y1 - y0:, :, 3:4] = mm
    return out, bx0 + int(x0), by0 + int(y0)


def box_under(top, a):
    """what HUD box a (1..4) is drawn over on the top side `top`: (under, its base box over it, x, y)."""
    W = int(round(750 * S))
    hx = (TW - W) / 2.0
    dx, dy = PARAM_POS[a - 1]
    boxb = sm.param(a, sm.param_defines()[a], S, 1000, "", 0)
    bx0 = int(round(hx + W / 2.0 + dx * S - boxb.shape[1] / 2.0))
    by0 = int(round((200 - dy) * S - boxb.shape[0] / 2.0))
    under = still_under(top, bx0, by0, boxb.shape)
    return under, under[..., :3] * (1 - boxb[..., 3:4]) + boxb[..., :3], bx0, by0


def build_hud(P, m):
    import time
    t0 = time.time()
    scr = Screen("HUD")
    top = scr.top
    W = int(round(750 * S))
    scr.seasons = [drawn(TH, lambda cv, k=k: gc.over(cv, sm.hud_backdrop(TW, TH, k), 0, 0)) for k in range(len(sm.SEASONS))]
    top.still(scr.seasons[0])
    hx = (TW - W) / 2.0
    at_hud = lambda img: drawn(TH, lambda cv: gm.over(cv, img, hx + (W - img.shape[1]) / 2.0, 0))
    base = dict(level=1, weekday=2, slot=0, command=11, bonus=0, T=12, played=5)
    for tag, img in prefab_runs(hud_call(**base), HUD_GROUPS):
        if tag is None:
            top.still(at_hud(img))
        else:
            top.value(tag, "HU_" + tag.upper())

    def fam_of(tag, name, variants):
        ids = []
        for kw in variants:
            ids.append(-1 if kw is None else TXT.add(*split_draw.picture(
                lambda: at_hud(only_tag(hud_call(**dict(base, **kw)), HUD_GROUPS, tag)))))
        TXT.family(name, (len(ids),), ids)
    fam_of("name", "HU_NAME", [dict(level=k) for k in range(3)])
    fam_of("weekday", "HU_WEEKDAY", [dict(weekday=k) for k in range(7)])
    fam_of("zone", "HU_ZONE", [dict(slot=k) for k in range(4)])
    fam_of("cmdname", "HU_CMDNAME", [dict(command=c) if c in es.COMMANDS else None for c in range(24)])
    fam_of("cmdbonus", "HU_CMDBONUS", [dict(bonus=b) for b in range(PCT_MAX + 1)])
    print("  hud: header texts in %.0f s" % (time.time() - t0))
    states = [(T, p) for T in range(T_MIN, T_RING + 1) for p in range(T + 1)]
    fam_of("ring_g", "HU_RING_G", [dict(T=T, played=p) for T, p in states])
    fam_of("ring_b", "HU_RING_B", [dict(T=T, played=p) for T, p in states])
    fam_of("ring_d1", "HU_RING_D1", [dict(T=99, played=99 - 10 * d) for d in range(10)])
    fam_of("ring_d0", "HU_RING_D0", [dict(T=99, played=99 - d) for d in range(10)])
    print("  hud: the ring in %.0f s" % (time.time() - t0))
    _, found = gm.prefab("level4", rects=["SchoolHeader/SpiritGauge"], active={k: False for k in HUD_HIDE + ["IncreaseMask"]},
                         size=(750, sm.TOP_UNITS), path=sm.SCENE, scale=S, pad=0, exact=True, plate_fixed=sm.header_scales())
    gr = found["SchoolHeader/SpiritGauge"]
    gcx, gcy = gr.x + gr.w / 2.0, gr.y + gr.h / 2.0
    ui_w = hud_call(**base)().shape[1]
    ox = (W - ui_w) / 2.0
    pairs = spirit_pairs()
    gids, place = [], None
    for f, n in pairs:
        cur, nxt = es.spirit_pct(f), es.spirit_pct(n)
        img, gkw = gauge_parts(cur, nxt, sm.spirit_face(cur)[0])
        gx, gy = hx + ox + gcx - img.shape[1] / 2.0, gcy - img.shape[0] / 2.0
        place = (gx, gy, img.shape)
        gids.append(TXT.add(*drawn(TH, lambda cv: gm.over(cv, img, gx, gy))))
    TXT.family("HU_GAUGE", (len(gids),), gids)
    top.value("gauge", "HU_GAUGE")
    gx, gy, gshape = place
    put_g = lambda img: drawn(TH, lambda cv: gm.over(cv, img, gx, gy))
    _, gkw0 = gauge_parts(100, 100, sm.spirit_face(100)[0])
    top.still(put_g(gauge_text(gkw0, "", "", "label")))
    TXT.family("HU_RATE", (es.SPIRIT_F_MAX + 1,), [TXT.add(*put_g(gauge_text(
        gkw0, "<cspace=2>%d<cspace=-3> %%" % es.spirit_pct(f), "", "rate"))) for f in range(es.SPIRIT_F_MAX + 1)])
    top.value("rate", "HU_RATE")
    deltas = sorted(set(es.spirit_pct(n) - es.spirit_pct(f) for f, n in pairs))
    TXT.family("HU_DELTA", (len(deltas),), [TXT.add(*put_g(gauge_text(gkw0, "", sm.spirit_delta(d), "delta"))) for d in deltas])
    top.value("delta", "HU_DELTA")
    gcx_px, gcy_px = round(gx) + gshape[1] / 2.0, round(gy) + gshape[0] / 2.0
    (_bx, _by, _bw, _bh), (tx, ty, tw, th) = sm.balloon_geometry(S, sm.BALLOON_K)
    trect = (gcx_px + tx, gcy_px + ty, tw, th)
    bal = []
    for b in range(1, 6):
        imgs, _em = sm.balloon_lines("LABEL_SchoolHeader_GaugeRank%d" % b, S)
        bal.append(TXT.add(*drawn(TH, lambda cv: sm.place_lines(cv, imgs, trect))))
    TXT.family("HU_BALLOON", (5,), bal)
    top.value("balloon", "HU_BALLOON")
    print("  hud: the gauge in %.0f s" % (time.time() - t0))
    defs = sm.param_defines()
    gv = goal_values()
    goals = sorted(set(v for (lv, T, j), v in gv.items() if T <= T_RING))
    for a in range(1, 5):
        dx, dy = PARAM_POS[a - 1]
        put = lambda img, dx=dx, dy=dy: drawn(TH, lambda cv: gm.centered(cv, img, hx + W / 2.0 + dx * S, (200 - dy) * S))
        TXT.family("HB_GRAY%d" % a, (1,), [TXT.add(*put(sm.param(a, defs[a], S, None, None, 0)))])
        top.value("box%d_gray" % a, "HB_GRAY%d" % a)
        def bfn(value, goal, pred):
            return sm.param(a, defs[a], S, value, goal, pred)
        boxb = bfn(1000, "", 0)
        nrun = 1
        TXT.family("HB_RUN%d_0" % a, (1,), [TXT.add(*put(boxb))])
        top.value("box%d_run0" % a, "HB_RUN%d_0" % a)
        bx0 = int(round(hx + W / 2.0 + dx * S - boxb.shape[1] / 2.0))
        by0 = int(round((200 - dy) * S - boxb.shape[0] / 2.0))
        under = still_under(top, bx0, by0, boxb.shape)
        scr_base = under[..., :3] * (1 - boxb[..., 3:4]) + boxb[..., :3]
        delta = lambda fn: split_draw.picture(lambda: box_delta(under, scr_base, fn(), bx0, by0))
        places = (("c3", "Thousand's"), ("c2", "Hundred's"), ("c1", "Ten's"), ("c0", "One's"))
        fams = [("goal", [delta(lambda: bfn(1000, str(gl), 0)) for gl in goals])]
        for tag, place in places:
            fams.append((tag, [delta(lambda: box_digit(a, defs, "%s Place Image" % place, k)) for k in range(11)]))
        fams.append(("pred", [None] + [delta(lambda: bfn(1000, "", n)) for n in range(1, PRED_MAX + 1)]))
        for tag, ds in fams:
            ids = [-1 if dl is None else TXT.add(*dl) for dl in ds]
            TXT.family("HB_%s%d" % (tag.upper(), a), (len(ids),), ids)
            top.delta("box%d_%s" % (a, tag), "HB_%s%d" % (tag.upper(), a))
        scr.consts.append("constexpr int SCH_HUD_BOX_RUNS%d = %d;" % (a, nrun))
        print("  hud: box %d in %.0f s" % (a, time.time() - t0))
    scr.consts.append("constexpr u32 kHudGoal[%d] = {%s};   // HB_GOALn's values" % (len(goals), ", ".join(map(str, goals))))
    scr.consts.append("constexpr s8 kHudDelta[%d] = {%s};   // HU_DELTA's values (%%)" % (len(deltas), ", ".join(map(str, deltas))))
    scr.consts.append("constexpr u8 kHudSpiritPair[%d][2] = {%s};   // HU_GAUGE's (F now, F after)" % (
        len(pairs), ", ".join("{%d, %d}" % p for p in pairs)))
    d = int(round(100 * S))
    th = [TXT.add(gm.gc.resample_arr(gm.card_thumb(i), d, d), 0, 0, card=i) for i in range(len(m))]
    TXT.family("HU_THUMB", (len(th),), th)
    top_edge = sm.TOP_UNITS - 825
    for k, (dx, dy) in enumerate(DECK_POS):
        cx, cy = hx + W / 2.0 + dx * S, (top_edge - dy) * S
        top.value("deck%d" % k, "HU_THUMB", at=(int(round(cx - d / 2.0)), int(round(cy - d / 2.0))))
    print("  hud: built in %.0f s" % (time.time() - t0))
    return scr


def hud_values(level, weekday, slot, command, bonus, T, played, f_now, f_next, targets, progress, goals, preds, deck,
               show_cmd=True):
    """the HUD's slots."""
    v = {"name": fam("HU_NAME", level), "weekday": fam("HU_WEEKDAY", weekday), "zone": fam("HU_ZONE", slot),
         "cmdname": fam("HU_CMDNAME", command) if show_cmd and command else -1,
         "cmdbonus": fam("HU_CMDBONUS", min(PCT_MAX, bonus)) if show_cmd else -1}
    Tr, pr = (T, played) if T <= T_RING else (T_RING, (played * T_RING * 2 + T) // (2 * T))
    k = sum(t + 1 for t in range(T_MIN, Tr)) + pr
    v["ring_g"], v["ring_b"] = fam("HU_RING_G", k), fam("HU_RING_B", k)
    rest = min(99, max(0, T - played))
    v["ring_d1"], v["ring_d0"] = fam("HU_RING_D1", rest // 10), fam("HU_RING_D0", rest % 10)
    pairs = [tuple(p) for p in spirit_pairs()]
    v["gauge"] = fam("HU_GAUGE", pairs.index((f_now, f_next)))
    v["rate"] = fam("HU_RATE", f_now)
    dl = es.spirit_pct(f_next) - es.spirit_pct(f_now)
    deltas = sorted(set(es.spirit_pct(n) - es.spirit_pct(f) for f, n in pairs))
    v["delta"] = fam("HU_DELTA", deltas.index(dl)) if (show_cmd and command) else -1
    v["balloon"] = fam("HU_BALLOON", es.spirit_band(f_now) - 1)
    gl = sorted(set(x for (lv, Tt, j), x in goal_values().items() if Tt <= T_RING))
    for a in range(1, 5):
        j = targets.index(a) if a in targets else None
        v["box%d_gray" % a] = fam("HB_GRAY%d" % a, 0) if j is None else -1
        v["box%d_run0" % a] = fam("HB_RUN%d_0" % a, 0) if j is not None else -1
        if j is None:
            continue
        val = min(VALUE_MAX, progress[j])
        for p, tag in enumerate(("c0", "c1", "c2", "c3")):
            lead = val // 10 ** p == 0 and (p > 0 or val == 0)
            v["box%d_%s" % (a, tag)] = fam("HB_%s%d" % (tag.upper(), a), 10 if lead else val // 10 ** p % 10)
        v["box%d_goal" % a] = fam("HB_GOAL%d" % a, gl.index(goals[j])) if goals[j] in gl else -1
        v["box%d_pred" % a] = fam("HB_PRED%d" % a, min(PRED_MAX, preds[j]))
    for k in range(5):
        v["deck%d" % k] = fam("HU_THUMB", deck[k]) if deck[k] is not None else -1
    return v


LINE_PANES = (("sign", "manl_pos_btn20_0", "ap"), ("at", "manl_pos_btn21_0", "ap"), ("ao", "manl_pos_btn12_0", "ap"),
              ("tri", "manl_pos_app13_0", None), ("ct", "manl_pos_btn13_0", "ap"), ("co", "manl_pos_btn14_0", "ap"),
              ("slash", "manl_pos_app07_0", None), ("mt", "manl_pos_btn15_0", None), ("mo", "manl_pos_btn16_0", None))


class StripEnv(object):
    def __init__(self):
        import hud_strip_m2o as so
        import hud_strip_m2h as hh
        import hud_strip_m2l as l9
        import hud_strip_m2k as k8
        self.so, self.hh, self.l9, self.k8 = so, hh, l9, k8
        self.pal, _ = hh.palette()
        self.D = hh.data()
        self.room = l9.line_room(self.pal)
        self.every = [v / 255.0 for v in so.sprite_probe()["colour"]]

    def render(self, ap, after=None, played=None, T=None, D=None):
        """final_strip of a state: (its Layer, [(kind, name, img, x, y)] in the order it placed them)."""
        hh = self.hh
        rec = []
        orig = hh.Layer.add

        def add(layer, img, x, y, name, kind, *a, **k):
            rec.append((kind, name, img.copy(), x, y))
            return orig(layer, img, x, y, name, kind, *a, **k)
        hh.Layer.add = add
        try:
            with self.k8.Budget(T):
                L, _store = self.so.final_strip(self.pal, D or self.D, self.room, self.every, ap, after, played=played)
        finally:
            hh.Layer.add = orig
        return L, rec


PLACE_TEXT = "地点で決まる"


def build_strip(E):
    import time
    t0 = time.time()
    hh, l9 = E.hh, E.l9
    L0, rec0 = E.render((42, 50))
    dx, dy = L0.meta["line_shift"]
    rk = [r for r in rec0 if r[0] == "ring"][0]
    ring_xy = (rk[3], rk[4])
    pos, scale = l9.panes()

    def ring_parts(T, played):
        """the ring of a state: (the ring with its face white under the turns, the turns' patch (the face with the digits, opaque), the dot's record or None, the turns left)."""
        L, rec = E.render((42, 50), played=played, T=T)
        el = next(e for e in L.els if e["kind"] == "ring")
        r = next(x for x in rec if x[0] == "ring")
        img = r[2].copy()
        d = el["ring"]["digits_ink"]
        x0, y0, x1, y1 = d[0] + 4, d[1] + 4, d[2] + 4, d[3] + 4
        patch = img[y0:y1, x0:x1].copy()
        assert (patch[..., 3] > 0.999).all(), "the turns sit on the opaque face"
        img[y0:y1, x0:x1] = np.array(list(E.pal["white"]) + [1.0])
        dot = next((x for x in rec if x[0] == "badge"), None)
        return (img, r[3], r[4]), (patch, r[3] + x0, r[4] + y0), dot, el["ring"]["rest"]
    rings, dots, digits = [], [], {}
    for T in range(T_MIN, T_RING + 1):
        for p in range(T + 1):
            ring, patch, dot, rest = ring_parts(T, p)
            assert (ring[1], ring[2]) == ring_xy
            rings.append(TXT.add(*ring))
            dots.append(TXT.add(dot[2], dot[3], dot[4]) if dot else -1)
            digits.setdefault(rest, patch)
    for rest in range(0, 100):
        if rest not in digits:
            _r, patch, _d, r2 = ring_parts(max(T_RING, rest), max(T_RING, rest) - rest)
            assert r2 == rest
            digits[rest] = patch
    TXT.family("ST_RING", (len(rings),), rings)
    TXT.family("ST_DOT", (len(dots),), dots)
    TXT.family("ST_DIGITS", (100,), [TXT.add(*digits[r]) for r in range(100)])
    print("  strip: the ring in %.0f s" % (time.time() - t0))
    for key, pane, tint in LINE_PANES:
        rgb = E.pal["ap"] if tint else None
        if key == "sign":
            texs = ["main_left_tex_mainasu"]
        elif key == "tri":
            texs = ["main_left_sannkaku"]
        elif key == "slash":
            texs = ["main_left_surasyu"]
        else:
            texs = ["main_left_tex_%d" % d for d in range(10)]
        ids = []
        for tex in texs:
            img, x, y = l9.part(pos, scale, pane, tex, rgb)
            ids.append(TXT.add(img, x + dx, y + dy))
        TXT.family("ST_L_" + key.upper(), (len(ids),), ids)
    lab = next(r for r in rec0 if r[0] == "text" and r[1] == E.k8.AP_LABEL)
    TXT.family("ST_LABEL", (1,), [TXT.add(lab[2], lab[3], lab[4])])
    imgs = {a: hh.F12.run(E.l9.ATTR_T12[a], E.pal["ink"])[0] for a in range(1, 5)}
    assert len(set(hh.width(i) for i in imgs.values())) == 1, "the words' widths differ"
    words = [r for r in rec0 if r[0] == "text" and r[1] in E.l9.ATTR_T12.values()]
    for k, w in enumerate(words):
        tb = hh.ink_box(w[2])
        ax, top = w[3] + tb[0], w[4] + tb[1]
        ids = [-1]
        for a in range(1, 5):
            b = hh.ink_box(imgs[a])
            ids.append(TXT.add(imgs[a], ax - b[0], top - b[1]))
        TXT.family("ST_WORD%d" % k, (5,), ids)
    import hud_strip_m2m as m10
    gauges = [e for e in L0.els if e["kind"] == "gauge"]
    gm0 = gauges[0]["gauge"]
    gw = int(gauges[0]["container"][2])
    kr = gm0["bar_rows"]
    body, _ = m10.thin_gauge(gw, kr, 0.0, 0.0, E.pal["bar1"], E.pal["rise1"])
    TXT.family("ST_GBODY", (1,), [TXT.add(body, 0, 0)])
    gage = hh.ntex("stat_obj_gage", hh.STAT_ARC)[:kr]
    cols = []
    for a in range(1, 5):
        for key in ("bar", "rise"):
            for c in (0, 1):
                cols.append(TXT.add(hh.tint(gage[:, c:c + 1], E.pal["%s%d" % (key, a)]), 0, 0))
    TXT.family("ST_GCOL", (4, 2, 2), cols)
    gx = [int(g["container"][0]) for g in gauges]
    gy = int(gauges[0]["container"][1])
    f = np.clip(gc.text_img(PLACE_TEXT, 8, (1, 1, 1, 1), True), 0, 1)
    f = np.pad(f, ((1, 1), (1, 1), (0, 0)))
    a = f[..., 3]
    halo = np.zeros_like(a)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            halo = np.maximum(halo, np.roll(np.roll(a, dy, 0), dx, 1))
    ink = np.concatenate([np.asarray(E.pal["ink"][:3], dtype=float) * halo[..., None], halo[..., None]], axis=2)
    t = f + ink * (1 - a[..., None])
    TXT.family("ST_PLACE", (2,), [TXT.add(t, gx[j] + (body.shape[1] - t.shape[1]) // 2, gy + (body.shape[0] - t.shape[0]) // 2)
                                   for j in range(2)])
    consts = ["constexpr int SCH_STRIP_GX[2] = {%d, %d}, SCH_STRIP_GY = %d;   // the gauges' top-left" % (gx[0], gx[1], gy),
              "constexpr int SCH_STRIP_BAR_X = %d, SCH_STRIP_BAR_Y = 3, SCH_STRIP_BAR_W = %d;   // in a gauge (thin_gauge)"
              % (gm0["bar_x"], gm0["bar_w"])]
    print("  strip: built in %.0f s" % (time.time() - t0))
    return consts, dict(gx=gx, gy=gy, bar_x=gm0["bar_x"], bar_w=gm0["bar_w"])


def strip_compose(geo, st):
    """the strip's parts in final_strip's order from the families: the run time's drawing (school_ui_draw.cpp SchStripDraw) in Python, checked against final_strip's Layer."""
    cv = np.zeros((TH, TW, 4))

    def put(tid, dx=0, dy=0):
        if tid >= 0:
            _n, _f, _w, _h, ox, oy, _d, p = TXT.pak.sprites[tid]
            gc.over(cv, p, ox + dx, oy + dy)
    T, played = st["T"], st["played"]
    Tr, pr = (T, played) if T <= T_RING else (T_RING, (played * T_RING * 2 + T) // (2 * T))
    k = sum(t + 1 for t in range(T_MIN, Tr)) + pr
    put(fam("ST_RING", k))
    put(fam("ST_DIGITS", min(99, max(0, T - played))))
    after = st["after"]
    if after is not None:
        if after < 0:
            put(fam("ST_L_SIGN", 0))
        for key, ch in zip(("AT", "AO"), "%d" % abs(after)):
            put(fam("ST_L_" + key, int(ch)))
        put(fam("ST_L_TRI", 0))
    s = "%d" % st["ap"]
    if len(s) == 2:
        put(fam("ST_L_CT", int(s[0])))
    put(fam("ST_L_CO", int(s[-1])))
    put(fam("ST_L_SLASH", 0))
    s = "%02d" % st["apmax"]
    put(fam("ST_L_MT", int(s[0])))
    put(fam("ST_L_MO", int(s[1])))
    put(fam("ST_LABEL", 0))
    for j, (a, val, goal, pred) in enumerate(st["targets"]):
        put(fam("ST_WORD%d" % j, a))
        x, y = geo["gx"][j], geo["gy"]
        put(fam("ST_GBODY", 0), x, y)
        full = geo["bar_w"]
        frac, rise = val / float(goal), pred / float(goal)
        n_rise = int(round(full * min(1.0, frac + rise)))
        n_cur = int(round(full * min(1.0, frac)))
        if pred > 0 and n_rise <= n_cur < full:
            n_rise = n_cur + 1
        for kind, n, on in ((1, n_rise, rise > 0 and n_rise > n_cur), (0, n_cur, n_cur > 0)):
            if not on:
                continue
            for c in range(n):
                put(fam("ST_GCOL", a - 1, kind, 0 if c == 0 else 1), x + geo["bar_x"] + c, y + 3)
        if st.get("place"):
            put(fam("ST_PLACE", j))
    put(fam("ST_DOT", k))
    return cv


CACHE = os.environ.get("SCHOOL_UI_CACHE")


def cached(name, make):
    """make() (it adds to TXT)."""
    global TXT
    import pickle
    path = os.path.join(CACHE, name + ".pickle") if CACHE else None
    if path and os.path.exists(path):
        obj, TXT = pickle.load(open(path, "rb"))
        return obj
    obj = make()
    if path:
        os.makedirs(CACHE, exist_ok=True)
        pickle.dump((obj, TXT), open(path, "wb"), protocol=4)
    return obj


def main():
    import time
    t0 = time.time()
    P = csm.Parts()
    csm.Parts.cards_cache = P.cards
    m = eg.cards()
    mt = cached("mission_top", MissionTop)
    if split_draw.part():
        build_hud(P, m)
        return split_draw.end()
    print("mission_top families in %.1f s" % (time.time() - t0))
    M = sm.MOCK
    scr = cscr = build_challenge(P, mt)
    SCREENS.append(scr)
    mock = csm.screen_challenge(P, m)
    v = challenge_values(M["level"], M["targets"], M["bonus"], M["budget"])
    check("sub_1 top", scr.top, v, mock[:TH], png="sub_1_challenge.png")
    check("sub_1 bottom", scr.bot, dict(v, **{"row%d_focus" % k: -1 for k in range(3)}), sx.chal_bottom(P, m),
          png="1a_running_list_before.png", folder=UX, mask=[gd.tab_rect()])
    scr.mock = v
    MOCK_LINES.extend([
        "// the check's state: the host renders it and compares",
        "constexpr int SCH_MOCK_LEVEL = %d, SCH_MOCK_T = %d;" % (M["level"], M["budget"]),
        "constexpr u8 kSchMockTarget[2] = {%d, %d}, kSchMockBonus[2] = {%d, %d};" % (M["targets"] + M["bonus"])])
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 2]
    deck = sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    scr = cached("dsel", lambda: build_deck_select(P, m, mt, deck))
    SCREENS.append(scr)
    mock = csm.screen_deck_select(P, m, deck)
    v = deck_select_values(M["level"], M["targets"], M["bonus"], M["budget"], 0, deck_kind_totals(m, deck))
    cells = {"card%d" % k: gc.cell_image(P.cards[i]) for k, i in enumerate(deck)}
    check("sub_2 top", scr.top, v, mock[:TH], png="sub_2_deck_select.png")
    check("sub_2 bottom", scr.bot, v, mock[TH + 6:], cells, png="sub_2_deck_select.png")
    scr.mock = v
    scr.consts.append("constexpr u8 kDselMockDeck[5] = {%s};" % ", ".join(map(str, deck)))
    NEW = csm.m2x_states(P, m)
    scr.mocks = []
    for name, _cap, img, st in [x for x in NEW if x[0].startswith("sub_2")]:
        v = deck_select_values(M["level"], M["targets"], M["bonus"], M["budget"], 0,
                               deck_kind_totals(m, st["slots"]), st["slots"], st["pad"])
        cells = {"card%d" % k: gc.cell_image(P.cards[i]) for k, i in enumerate(st["slots"]) if i is not None}
        check(name + " top", scr.top, v, img[:TH], png=name + ".png")
        check(name + " bottom", scr.bot, v, img[TH + 6:], cells, png=name + ".png")
        key = name.split("_")[1]
        scr.mocks.append((key, v))
        scr.consts.append("constexpr s16 kDselMockSlots%s[5] = {%s};   // pad %d" % (
            key, ", ".join(str(-1 if i is None else i) for i in st["slots"]), st["pad"]))
    scr.consts.append("constexpr bool SCH_DSEL_PAD_FULL = true;   // the full deck's empty plates (2d, EVERY's "
                      "BonusInfo/NoInformationBg)")
    escr = cached("edit", lambda: build_deck_edit(P, m))
    SCREENS.append(escr)
    owned = deck + [i for i in mine if i not in deck][:15]
    mock = csm.screen_deck_edit(P, m, deck, owned)
    rows = (list(deck[:2]) + [None] * 5)[:5]
    v = deck_edit_values(0, rows, owned, set(deck[:2]), 0, 1, 4)
    cells = {"row%d_cell" % k: gc.cell_image(P.cards[i]) for k, i in enumerate(rows) if i is not None}
    cells.update({"c%d" % k: gc.cell_image(P.cards[i]) for k, i in enumerate(owned)})
    check("sub_3 top", escr.top, v, mock[:TH], cells, png="sub_3_deck_edit.png")
    check("sub_3 bottom", escr.bot, v, mock[TH + 6:], cells, png="sub_3_deck_edit.png")
    escr.mock = v
    escr.consts.append("constexpr u8 kEditMockOwned[%d] = {%s};" % (len(owned), ", ".join(map(str, owned))))
    escr.mocks = []
    for name, _cap, img, st in [x for x in NEW if x[0].startswith("sub_3")]:
        rows = st["rows"]
        lst = st["owned"]
        v = deck_edit_values(0, rows, lst, set(i for i in rows if i is not None), 0, 1, st["pages"],
                             tools=(st["girl"], st["sort"]))
        cells = {"row%d_cell" % k: gc.cell_image(P.cards[i]) for k, i in enumerate(rows) if i is not None}
        cells.update({"c%d" % k: gc.cell_image(P.cards[i]) for k, i in enumerate(lst)})
        check(name + " top", escr.top, v, img[:TH], cells, png=name + ".png")
        check(name + " bottom", escr.bot, v, img[TH + 6:], cells, png=name + ".png")
        key = name.split("_")[1]
        escr.mocks.append((key, v))
        escr.consts.append("constexpr s16 kEditMockRows%s[5] = {%s};" % (
            key, ", ".join(str(-1 if i is None else i) for i in rows)))
        escr.consts.append("constexpr u8 kEditMockOwned%s[%d] = {%s};" % (key, len(lst), ", ".join(map(str, lst))))
        escr.consts.append("constexpr int kEditMockTools%s[3] = {%d, %d, %d};   // girl, sort, pages" % (
            key, st["girl"], st["sort"], st["pages"]))
    nrun = sum(1 for f in TXT.fam if f.startswith("DR_RUN"))
    escr.consts.append("constexpr u8 kEditRunSlot0[%d] = {%s};   // row 0's still runs (a set row)" % (
        nrun, ", ".join(str(escr.slots.index("row0_run%d" % r)) for r in range(nrun))))
    escr.consts.append("constexpr const u16 *kEditRunTx[%d] = {%s};" % (nrun, ", ".join("kTx_DR_RUN%d" % r for r in range(nrun))))
    rscr = cached("result", lambda: build_result(P))
    SCREENS.append(rscr)
    mock = sm.screen_result(m)
    rw = mock_rewards()
    v = result_values(M["level"], M["budget"], M["cleared"], sm.rank_of(M["cleared"]), M["best"], M["targets"],
                      M["reached"], rw)
    check("result top", rscr.top, v, mock[:TH], png="school_2_result.png")
    check("result bottom", rscr.bot, v, mock[TH + 6:])
    keep = es.REWARD
    es.REWARD = dict(keep, pink_candies=(0,) * 4, pink_book_t2=(0,) * 4)
    try:
        mock0, rw0 = sm.screen_result(m), mock_rewards()
    finally:
        es.REWARD = keep
    assert rw[:len(rw0)] == rw0 and len(rw) > len(rw0)
    v0 = result_values(M["level"], M["budget"], M["cleared"], sm.rank_of(M["cleared"]), M["best"], M["targets"],
                       M["reached"], rw0)
    check("result bottom (no pink)", rscr.bot, v0, mock0[TH + 6:], png="school_2_result.png")
    rscr.mock = v
    rscr.consts.append("constexpr u8 kResultMockRewards[%d][2] = {%s};   // (icon, count text)" % (
        len(rw), ", ".join("{%d, %d}" % r for r in rw)))
    rscr.consts.append("constexpr int SCH_RESULT_MOCK_TURNS = %d, SCH_RESULT_MOCK_BEST = %d, SCH_RESULT_MOCK_RANK = %d;" % (
        M["cleared"], M["best"], sm.rank_of(M["cleared"])))
    rscr.consts.append("constexpr u8 kResultMockReached[2] = {%d, %d};" % tuple(M["reached"]))
    nrun = sum(1 for f in TXT.fam if f.startswith("RC_RUN"))
    rscr.consts.append("constexpr u8 kResultRunSlot0[%d] = {%s};   // cell 0's still runs" % (
        nrun, ", ".join(str(rscr.slots.index("cell0_run%d" % r)) for r in range(nrun))))
    rscr.consts.append("constexpr const u16 *kResultRunTx[%d] = {%s};" % (nrun, ", ".join("kTx_RC_RUN%d" % r for r in range(nrun))))
    hscr = cached("hud", lambda: build_hud(P, m))
    split_draw.end()
    SCREENS.append(hscr)
    hdeck = sorted([i for i, c in enumerate(m) if eg.girl_of(c) == 0],
                   key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    hscr.mocks = []
    for name, (png, _cap, st) in zip(("1", "1b", "1c"), sm.HUD_STATES):
        mock = sm.top_turn(m, hdeck, state=st)
        hv = sm.view_ours(m, hdeck, st)
        sc = es.School(m)
        clamp = lambda f: min(es.SPIRIT_F_MAX, max(0, f))
        before = st["fatigue"]
        for cmd in st["earlier"]:
            before = clamp(before + sc.lookup(cmd, 0, 0)[2])
        after = clamp(before + sc.lookup(st["command"], 0, 0)[2])
        targets = list(M["targets"])
        preds = [hv["params"][t][2] for t in targets]
        goals = [hv["params"][t][1] for t in targets]
        v = hud_values(M["level"], WEEKDAYS.index(st["weekday"]), st["slot"], st["command"], hv["bonus"], M["budget"],
                       M["played"], before, after, targets, list(M["progress"]), goals, preds, hdeck)
        check("hud %s top" % name, hscr.top, v, mock, png="school_%s_turn_hud%s.png" % (
            name, {"1": "", "1b": "_planned", "1c": "_rest"}[name]), mask=[HUD_NO_BONUS] if hv["bonus"] == 0 else None)
        hscr.mocks.append((name, st, before, after, v))
        hscr.consts.append("constexpr u32 kHudMockState%s[10] = {%d, %d, %d, %d, %d, %d, %d, %d, %d, %d};"
                           "   // weekday, slot, command, bonus, F now, F after, 予想 x 2, goals x 2" % (
                               name, WEEKDAYS.index(st["weekday"]), st["slot"], st["command"], hv["bonus"], before,
                               after, preds[0], preds[1], goals[0], goals[1]))
    v1 = hscr.mocks[0][4]
    for k in range(1, len(sm.SEASONS)):
        check("hud 1 %s top" % sm.SEASONS[k], season_top(hscr, k), v1, sm.top_turn(m, hdeck, state=sm.HUD_STATES[0][2], season=k),
              tol=TOL_SEASON)
    hscr.consts.append("constexpr u8 kHudMockDeck[5] = {%s};" % ", ".join(map(str, hdeck)))
    hscr.consts.append("constexpr u32 kHudMockProgress[2] = {%d, %d}, SCH_HUD_MOCK_PLAYED = %d;" % (
        tuple(M["progress"]) + (M["played"],)))
    hscr.consts.append("struct SchHudBox { u8 gray, runs, run[4], goal, c[4], pred; const u16 *grayTx, *runTx[4], "
                       "*goalTx, *cTx[4], *predTx; };")
    boxes = []
    for a in range(1, 5):
        sl = lambda nm: hscr.slots.index("box%d_%s" % (a, nm))
        boxes.append("{%d, 1, {%d, 0, 0, 0}, %d, {%s}, %d, kTx_HB_GRAY%d, {kTx_HB_RUN%d_0, nullptr, nullptr, nullptr}, "
                     "kTx_HB_GOAL%d, {%s}, kTx_HB_PRED%d}" % (
                         sl("gray"), sl("run0"), sl("goal"), ", ".join(str(sl("c%d" % p)) for p in range(4)), sl("pred"),
                         a, a, a, ", ".join("kTx_HB_C%d%d" % (p, a) for p in range(4)), a))
    hscr.consts.append("constexpr SchHudBox kHudBox[4] = {%s};" % ", ".join(boxes))
    hscr.consts.append("constexpr u8 kHudDeckSlot[5] = {%s};" % ", ".join(str(hscr.slots.index("deck%d" % k)) for k in range(5)))
    E = StripEnv()
    sconsts, geo = cached("strip", lambda: build_strip(E))
    STRIP_LINES.extend(["// ---- the footer strip during real-time 予定入力"] + sconsts)
    rows, layers = [], []
    for key, kw0, _cap in E.l9.STATES:
        kw = dict(kw0)
        T, played = kw.pop("budget", M["budget"]), kw.pop("played", M["played"])
        L, _rec = E.render(kw["ap"], kw["after"], played=played, T=T)
        layers.append((key, L.img))
        st = dict(T=T, played=played, ap=kw["ap"][0], apmax=kw["ap"][1], after=kw["after"], targets=E.D["targets"])
        ours = strip_compose(geo, st)
        d = float(np.abs(ours - L.img).max())
        print("  strip %-8s parts vs final_strip: max error %.6f" % (key, d))
        if d > TOL:
            raise SystemExit("strip %s: the parts do not compose final_strip" % key)
        rows.append("{%d, %d, %d, %d, %d}" % (T, played, kw["ap"][0], kw["ap"][1], -100000 if kw["after"] is None else kw["after"]))
    t = E.D["targets"]
    STRIP_LINES.append("constexpr int SCH_STRIP_STATES = %d;" % len(rows))
    STRIP_LINES.append("constexpr int kStripMock[%d][5] = {%s};   // T, played, ap, max, after (SCH_NO_AFTER: none)" % (
        len(rows), ", ".join(rows)))
    STRIP_LINES.append("constexpr u32 kStripMockTarget[2][4] = {{%d, %d, %d, %d}, {%d, %d, %d, %d}};   // attr, value, goal, 予想"
                       % (tuple(t[0]) + tuple(t[1])))
    STRIP_LINES.append("constexpr const char *kStripMockName[%d] = {%s};" % (
        len(rows), ", ".join('"%s"' % key for key, _kw, _c in E.l9.STATES)))
    if all(approved_strip(key) is not None for key, _img in layers):
        base = strip_base(layers)
        for key, img in layers:
            mock = E.hh.compose(base, img)
            dm = int(np.abs(np.round(np.clip(mock[..., :3], 0, 1) * 255) - np.round(approved_strip(key) * 255)).max())
            if dm > 1:
                raise SystemExit("strip %s: final_strip here differs from the reference image by %d / 255" % (key, dm))
        rgb = np.clip(np.round(base[..., :3] * 255), 0, 255).astype(np.uint8)
        os.makedirs(os.path.join(OUTW, "gen"), exist_ok=True)
        rgb.tofile(os.path.join(OUTW, "gen", "school_strip_base.rgb"))
    ux_checks(P, m, cscr)
    gd.build(sys.modules[__name__], P, m, hscr)
    write_all()
    guard()
    print("text sprites", len(TXT.pak.sprites), "in %.1f s" % (time.time() - t0))


def ux_checks(P, m, cscr):
    M = sm.MOCK
    lvl = M["level"]
    tabs = [gd.tab_rect()]
    v = challenge_values(lvl, M["targets"], M["bonus"], M["budget"])
    for k in range(3):
        v["row%d_focus" % k] = -1
    v["row%d_mark" % lvl] = fam("CH_MARK%d" % lvl, 0)
    check("ux 1a after bottom", cscr.bot, v, sx.chal_bottom(P, m, marked=lvl),
          png="1a_running_list_after.png", folder=UX, mask=tabs)
    sel = (lvl + 1) % 3
    vs = challenge_values(lvl, M["targets"], M["bonus"], M["budget"])
    for k in range(3):
        vs["row%d_focus" % k] = -1
    vs["row%d_sel" % sel] = fam("CH_SEL%d" % sel, 0)
    check("ux weekly selected bottom", cscr.bot, vs, sx.chal_bottom(P, m, selected=sel), mask=tabs)
    cscr.mocks = [("Ux", v), ("Sel", vs)]
    cscr.consts.append("constexpr int SCH_CHAL_MOCK_UX_MARK = %d;   // kChalMockUx: the running level's row" % lvl)
    cscr.consts.append("constexpr int SCH_CHAL_MOCK_SEL_ROW = %d;   // kChalMockSel: the tapped row" % sel)
    lscr = build_limited(P)
    SCREENS.append(lscr)
    check("ux limited top", lscr.top, {}, gg.screen(TH), png="3_limited_after.png", folder=UX)
    check("ux limited bottom", lscr.bot, {}, sx.limited_bottom(P, True), png="3_limited_after.png", folder=UX, mask=tabs)


def guard():
    """the sprites read: used by EVERY (or listed in sprite_guard.OURS), the families consistent."""
    import sprite_guard
    items = ["icon_shojisozai_%d" % (200000000 + eg.item_id(t, a)) for t in range(1, 5) for a in range(1, 6)]
    sprite_guard.check(READ, [
        ("school attributes", ["icon_school_zokusei_%02d" % a for a in range(1, 5)], None),
        ("rank badges", ["icon_rank_budge_%s" % r for r in "cbas"], None),
        ("command kinds", [csm.KIND_ICON[k] for k in sorted(csm.KIND_ICON)],
         "EVERY's kinds: icon_school_<kind>_command and icon_school_ie_<kind>_command (two name shapes)"),
        ("growth items", items, "EVERY's own item art differs in size per tier (41-59 px, candy 1 42 px wide); "
                                "each is fitted into the same 22 px box (item_icon)")], gc.sprite_size)


if __name__ == "__main__":
    main()
