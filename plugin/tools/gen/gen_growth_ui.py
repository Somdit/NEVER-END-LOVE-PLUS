# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Bakes the card growth's screens."""
import copy
import hashlib
import io
import json
import math
import os
import pickle
import struct
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import dev_checks
import split_draw
import gen_cards_ui as gc
import growth_mock as gm
import every_growth as eg
from gen_comm_ui import Pak

ed = gm.ed
S, SS = gm.S, gm.SS
TW, TH, BW, BH = gm.TW, gm.TH, gm.BW, gm.BH
FACE_H = 300
OUTW = os.environ.get("GROWTH_UI_OUT") or gc.WORK
UI = os.path.join(OUTW, "ui")
INC = os.path.join(OUTW, "gen", "growth_ui.inc")
APPROVED = os.environ.get("GROWTH_APPROVED") or os.path.join(gc.WORK, "host_m3", "after")
CACHE = os.environ.get("GROWTH_UI_CACHE")
GLYPH_PHASES = 64
TOL = 4.0 / 255


class Layers(object):

    def __init__(self, root, units, scale=S, ss=SS, min_px=8, plate_fixed=None):
        self.root, self.units, self.scale, self.ss, self.min_px = root, units, scale, ss, min_px
        self.plate_fixed = plate_fixed
        root.rt = dict(root.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0.0, 0.0), pivot=(0.5, 0.5), size=units,
                       scale=(1.0, 1.0))
        for _p, n in root.walk():
            if n.tmp is not None and n.tmp.get("autosize"):
                n.tmp["fit_x"] = True
        self.W, self.H = int(round(units[0] * scale)), int(round(units[1] * scale))
        self.analyse()

    def renderer(self, k):
        return gm.renderer(self.W, self.H, self.scale, k, self.min_px, self.plate_fixed)

    def analyse(self):
        r, band = gm.layer_bands(self.root, self.W, self.H, self.scale, self.min_px, self.plate_fixed)
        self.r1 = r
        paths = {id(n): p for p, n in self.root.walk()}
        self.index = {id(n): i for i, (_p, n) in enumerate(self.root.walk())}
        self.items = []
        for it in sorted(r.last_items, key=lambda it: (it[0], it[1])):
            kind, node = it[2], it[3]
            x0, y0, x1, y1 = r.to_px_rect(it[4], it[5])[:4]
            key = (self.index[id(node)], kind)
            self.items.append((key[0], kind, paths[id(node)], band[key], (x0, y0, x1, y1)))
        self.band = band

    def node(self, idx):
        for i, (_p, n) in enumerate(self.root.walk()):
            if i == idx:
                return n
        raise KeyError(idx)

    def render(self, keep=None):
        img = np.zeros((self.H, self.W, 4))
        bands = sorted(set(b for k, b in self.band.items() if keep is None or k in keep))
        for L in bands:
            tree = copy.deepcopy(self.root)
            for _p, n in tree.walk():
                if n.tmp is not None and n.tmp.get("autosize"):
                    n.tmp["fit_x"] = True
            ix = {id(n): i for i, (_p, n) in enumerate(tree.walk())}

            def kf(node, anc, kind, L=L, ix=ix):
                k = (ix.get(id(node), -1), kind)
                return self.band.get(k) == L and (keep is None or k in keep)
            if L % 2:
                r = self.renderer(1)
                r.keep = kf
                part = gm.drawn(r, r.render(tree))
            else:
                r = self.renderer(self.ss)
                r.keep = kf
                part = gm.reduced(r, r.render(tree), self.ss)
            if part is not None:
                gc.over(img, *part)
        return img

    def tagged(self, groups, within=None):
        """[(tag or None, [item keys])] runs in drawing order."""
        def tag_of(path):
            if within and ("/" + within + "/") not in "/" + path + "/":
                return OUTSIDE
            for t, sfx in groups.items():
                if any(("/" + s + "/") in "/" + path + "/" for s in sfx):
                    return t
            return None
        runs = []
        for idx, kind, path, _b, _r in self.items:
            t = tag_of(path)
            if not runs or runs[-1][0] != t:
                runs.append((t, []))
            runs[-1][1].append((idx, kind))
        seen = {}
        for k, (t, keys) in enumerate(runs):
            if t is None:
                continue
            seen[t] = seen.get(t, 0) + 1
            if seen[t] > 1:
                runs[k] = ("%s#%d" % (t, seen[t]), keys)
        return runs


LINE = "(line)"
OUTSIDE = "outside"


def crop(p):
    """(image cropped to its pixels, x, y) or (None, 0, 0)."""
    a = p[..., 3] > 0.0
    if not a.any():
        return None, 0, 0
    ys, xs = np.where(a)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return p[y0:y1, x0:x1].copy(), int(x0), int(y0)


def placed(img, x, y, h, w):
    """img at (x, y) on an empty canvas of h x w (gc.over's whole-pixel placement)."""
    cv = np.zeros((h, w, 4))
    gc.over(cv, img, int(round(x)), int(round(y)))
    return cv


_DRAW_TEXT = ed.Renderer.draw_text
_CAPTURE = []


def _hook(self, img, tm, rect, A, alpha, plan=None):
    if tm.get("_glyph"):
        _CAPTURE.append((self, tm, rect, A, alpha, plan))
    return _DRAW_TEXT(self, img, tm, rect, A, alpha, plan)


ed.Renderer.draw_text = _hook


class GlyphStyle(object):
    """a number text as the run time draws it: the renderer's call for the node, its glyphs at GLYPH_PHASES x positions per px (A8 coverage), the layout constants text_plan uses."""

    def __init__(self, cap, chars, dx=0, dy=0):
        R, tm, rect, A, alpha, plan = cap
        self.R, self.tm, self.rect, self.A, self.alpha = R, dict(tm), rect, A, alpha
        self.dx, self.dy = dx, dy
        self.chars = sorted(set(chars))
        col = tm.get("color", (1, 1, 1, 1))
        assert not tm.get("char_colors"), "a glyph text has one colour"
        self.color = tuple(col[:3])
        self.a = max(0.0, min(1.0, col[3] * alpha))
        m = R.material(tm.get("material"))
        assert not (m.get("_OutlineWidth") or 0) and "UNDERLAY_ON" not in m.get("keywords", ""), "a plain material"
        self.pad = int(math.ceil(m["_GradientScale"]))
        X0, Y0, X1, Y1 = R.to_px_rect(rect, A)[:4]
        self.x0, self.x1 = X0, X1
        self.align = tm.get("align", 0x101) & 0xff
        p = R.text_plan(dict(tm, text=self.chars[0]), rect, A, R.min_text_px or None)
        self.sc, self.base0 = p["sc"], p["base0"]

    def plan(self, s):
        """the renderer's plan of s, checked to need no auto-size or narrowing (the run time's layout has neither)."""
        p = self.R.text_plan(dict(self.tm, text=s), self.rect, self.A, self.R.min_text_px or None)
        assert abs(p["sc"] - self.sc) < 1e-9 and p.get("sx", 1.0) == 1.0, ("text too wide", s)
        return p

    def adv(self, ch):
        return self.R._gl(ch)["adv"] * self.sc

    def bx(self, ch):
        return (self.R._gl(ch)["bx"] - self.pad) * self.sc

    def glyph(self, ch, phase):
        """ch drawn alone with its quad at x = 8 + phase / GLYPH_PHASES: the coverage (A8 values 0..1), cropped, with its x relative to 8 and its y."""
        t = dict(self.tm, text=ch, color=self.color + (1.0,))
        p = self.R.text_plan(t, self.rect, self.A, self.R.min_text_px or None)
        p["pens"] = [8 + float(phase) / GLYPH_PHASES - self.bx(ch)]
        img = np.zeros((self.R.H, self.R.W + 32, 4))
        R = self.R
        W0 = R.W
        R.W = W0 + 32
        try:
            _DRAW_TEXT(R, img, t, self.rect, self.A, 1.0, p)
        finally:
            R.W = W0
        cov = img[..., 3]
        if not (cov > 0).any():
            return None, 0, 0
        ys, xs = np.where(cov > 0)
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        return cov[y0:y1, x0:x1], int(x0) - 8, int(y0)

    def layout(self, s):
        """[(char, whole px x, phase)] as the run time computes it (pen from the rect and the alignment, then the advances)."""
        self.plan(s)
        w = sum(self.adv(c) for c in s)
        pen = self.x0 if self.align in (1, 8, 16) else (self.x1 - w if self.align == 4 else (self.x0 + self.x1 - w) / 2.0)
        out = []
        for c in s:
            q = pen + self.bx(c)
            ix = int(math.floor(q))
            f = int(round((q - ix) * GLYPH_PHASES))
            if f == GLYPH_PHASES:
                ix, f = ix + 1, 0
            out.append((c, ix, f))
            pen += self.adv(c)
        return out

    def compose(self, s, glyphs):
        """the text s as the run time composes it (glyphs: {(char, phase): (cov, x, y)}) on the sub-render's canvas: coverage maximum, then colour x alpha."""
        cov = np.zeros((self.R.H, self.R.W))
        for c, ix, f in self.layout(s):
            g, gx, gy = glyphs[(c, f)]
            if g is None:
                continue
            x, y = ix + gx, gy
            h, w = g.shape
            xa, ya, xb, yb = max(0, x), max(0, y), min(cov.shape[1], x + w), min(cov.shape[0], y + h)
            if xa < xb and ya < yb:
                cov[ya:yb, xa:xb] = np.maximum(cov[ya:yb, xa:xb], g[ya - y:yb - y, xa - x:xb - x])
        out = np.zeros((self.R.H, self.R.W, 4))
        out[..., 3] = cov * self.a
        for k in range(3):
            out[..., k] = cov * self.a * self.color[k]
        return out

    def whole(self, s):
        """the renderer's own drawing of s (for the check)."""
        img = np.zeros((self.R.H, self.R.W, 4))
        _DRAW_TEXT(self.R, img, dict(self.tm, text=s), self.rect, self.A, self.alpha, self.plan(s))
        return img


def key_of(img, x, y, fmt):
    return hashlib.sha1(np.ascontiguousarray(np.round(img * 255).astype(np.uint8)).tobytes() +
                        struct.pack("<hhHHB", x, y, img.shape[1], img.shape[0], fmt)).hexdigest()


class TextPak(object):
    """growth_text.pak: the value sprites (premultiplied RGBA) and the glyphs (A8), deduplicated."""

    def __init__(self):
        self.pak = Pak()
        self.seen = {}
        self.fam = {}

    def add(self, img, x, y, card=None):
        """card: the index of the card whose picture it is."""
        if img is None:
            return -1
        k = (key_of(img, x, y, 0), card)
        if k not in self.seen:
            self.seen[k] = self.pak.add("T%d" % len(self.pak.sprites), img.astype(np.float32), x, y, Pak.FMT_RGBA)
        return self.seen[k]

    def add_a8(self, cov, x, y):
        if cov is None:
            return -1
        img = np.zeros(cov.shape + (4,), np.float32)
        img[..., 3] = cov
        k = (key_of(img, x, y, 1), None)
        if k not in self.seen:
            self.seen[k] = self.pak.add("G%d" % len(self.pak.sprites), img, x, y, Pak.FMT_A8)
        return self.seen[k]

    def family(self, name, ids, dims=None):
        assert name not in self.fam, name
        self.fam[name] = (list(dims or [len(ids)]), list(ids))


TXT = TextPak()
STYLES = []


def style(name, gs):
    """registers a glyph style: every glyph of its characters at every phase into growth_text.pak."""
    for n, g, _ids, _gl in STYLES:
        if n == name:
            return STYLES.index((n, g, _ids, _gl))
    ids, gl = {}, {}
    for ch in gs.chars:
        for f in range(GLYPH_PHASES):
            cov, x, y = gs.glyph(ch, f)
            cov = cov.astype(np.float32) if cov is not None else None
            gl[(ch, f)] = (cov, x, y)
            ids[(ch, f)] = TXT.add_a8(cov, x + gs.dx, y + gs.dy) if cov is not None else -1
    STYLES.append((name, gs, ids, gl))
    return len(STYLES) - 1


class Screen(object):
    """one screen: its two sides' draw lists, slots (value sprites, glyph texts, cells), hits."""

    def __init__(self, key):
        self.key = key
        self.slots, self.fams, self.hits, self.rects, self.consts = [], {}, [], {}, []
        self.window = None
        self.drawn_slots = None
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
    """a screen side's draw list."""

    def __init__(self, screen, key, h):
        self.screen, self.key, self.h, self.ops = screen, key, h, []

    def still(self, img, x=0, y=0):
        if img is not None:
            self.ops.append(("S", img, x, y))

    def value(self, name, *fams, **kw):
        self.ops.append(("T", self.screen.slot(name, fams), kw.get("at", (0, 0))))

    def text(self, name, st):
        self.ops.append(("G", self.screen.slot(name), st))

    def button(self, hit, img, x, y):
        self.ops.append(("B", self.screen.hit(hit), img, x, y))

    def cell(self, name, x, y):
        self.ops.append(("C", self.screen.slot(name), x, y))

    def face(self):
        self.ops.append(("F",))

    def dim(self, a):
        """the whole side darkened."""
        self.ops.append(("M", a))

    def tiles(self, clip):
        """the tree's tiles (tile_ops), clipped to the viewport's whole px rect (x0, y0, x1, y1)."""
        self.ops.append(("X", clip))

    def scroll(self, clip, split=False):
        """the ops up to scroll_end move up by the view's scroll and are clipped to (x0, y0, x1, y1)."""
        self.ops.append(("Q", clip, split))

    def scroll_end(self):
        self.ops.append(("q",))

    def bar(self, track, tx, ty, handle, hx, hy, slot=None):
        """a scrollbar: the track at (tx, ty) and the handle at (hx, hy) for scroll 0, moved down its travel as the view scrolls (the run time draws it only while the list overflows)."""
        self.ops.append(("R", track, tx, ty, handle, hx, hy, None if slot is None else self.screen.slot(slot)))

    def line(self, box, colour):
        """a text line in its box (x, y, w, h), scrolled when wider (GOP_LINE)."""
        self.ops.append(("V", box, colour))
        self.screen.rects["line"] = box
        self.screen.consts.append("constexpr u32 %s_LINE_RGB = 0x%02X%02X%02X;   // the line's colour (r | g << 8 | b << 16)" % (
            (self.screen.key,) + tuple(int(round(colour[k] * 255)) for k in (2, 1, 0))))

    def compose(self, values, texts=None, cells=None, face=None, tiles=None, scroll=0, scroll_max=0, oy=0,
                clip=None, hide=()):
        """the draw list composed: values {slot: sprite id}, texts {slot: string}, cells {slot: image}, face: the card face image."""
        out = np.zeros((self.h, TW, 4))
        cv, dy, sclip = out, oy, None
        sl = self.screen.slots
        hidden = set(self.screen.hits.index(h) for h in hide)
        for op in self.ops:
            k = op[0]
            if k == "Q":
                sclip, dy = op[1], oy - scroll
                cv = np.zeros((self.h, TW, 4))
            elif k == "q":
                x0, y0, x1, y1 = sclip
                mask = np.zeros(cv.shape[:2])
                mask[y0:y1, x0:x1] = 1.0
                cv *= mask[..., None]
                out[:] = cv + out * (1 - cv[..., 3:4])
                cv, dy, sclip = out, oy, None
            elif k == "R":
                if scroll_max > 0:
                    _k, track, tx, ty, handle, hx, hy, hslot = op
                    if hslot is not None:
                        tid = values.get(sl[hslot], -1)
                        if tid < 0:
                            gc.over(cv, track, tx, ty + oy)
                            continue
                        _n, _f, _w, _h, hx, hy, _d, handle = TXT.pak.sprites[tid]
                    travel = track.shape[0] - handle.shape[0]
                    gc.over(cv, track, tx, ty + oy)
                    gc.over(cv, handle, hx, hy + oy + int(round(travel * scroll / float(scroll_max))))
            elif k == "B":
                if op[1] not in hidden:
                    gc.over(cv, op[-3], op[-2], op[-1] + oy)
            elif k == "S":
                gc.over(cv, op[-3], op[-2], op[-1] + dy)
            elif k == "T":
                tid = values.get(sl[op[1]], -1)
                if tid >= 0:
                    _n, _f, _w, _h, sx, sy, _d, p = TXT.pak.sprites[tid]
                    gc.over(cv, p, sx + op[2][0], sy + op[2][1] + dy)
            elif k == "G":
                s = (texts or {}).get(sl[op[1]])
                if s:
                    _n, gs, _ids, gl = STYLES[op[2]]
                    t = gs.compose(s, gl)
                    gc.over(cv, t, gs.dx, gs.dy + dy)
            elif k == "C":
                img = (cells or {}).get(sl[op[1]])
                if img is not None:
                    gc.over(cv, img, op[2], op[3] + oy)
            elif k == "F":
                if face is not None:
                    gc.over(cv, face, 0, 0)
            elif k == "V":
                if values.get(LINE):
                    gm.draw_voice(cv, values[LINE], op[1], op[2])
            elif k == "M":
                cv[:] = cv * (1 - op[1])
                cv[..., 3] += op[1]
            elif k == "X":
                x0, y0, x1, y1 = op[1]
                layer = np.zeros_like(cv)
                for tid, ty in tiles or []:
                    if tid >= 0:
                        _n, _f, _w, _h, sx, sy, _d, p = TXT.pak.sprites[tid]
                        gc.over(layer, p, sx, sy + ty)
                mask = np.zeros(cv.shape[:2])
                mask[y0:y1, x0:x1] = 1.0
                layer *= mask[..., None]
                cv[:] = layer + cv * (1 - layer[..., 3:4])
        if clip is not None:
            x0, y0, x1, y1 = clip
            mask = np.zeros(cv.shape[:2])
            mask[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = 1.0
            cv *= mask[..., None]
        return cv


class Capture(object):

    def __enter__(self):
        self.calls = []
        self.orig = gm.render

        def fake(root, units, scale=S, pad=0, ss=SS, min_px=8, rects=None, plate_fixed=None):
            self.calls.append((root, units, dict(scale=scale, pad=pad, ss=ss, min_px=min_px, plate_fixed=plate_fixed)))
            W, H = int(round(units[0] * scale)) + 2 * pad, int(round(units[1] * scale)) + 2 * pad
            img = np.zeros((H, W, 4))
            if rects is None:
                return img
            lay = Layers(copy.deepcopy(root), units, scale, ss, min_px, plate_fixed)
            found = {}
            r = lay.r1
            for p, n in lay.root.walk():
                for k in rects:
                    if p.endswith(k) and id(n) in r.node_px:
                        x0, y0, x1, y1 = r.node_px[id(n)]
                        found[k] = gm.lay.Rect(x0, y0, x1 - x0, y1 - y0)
            return img, found
        gm.render = fake
        return self

    def __exit__(self, *a):
        gm.render = self.orig


def layers_of(fn, *args, **kw):
    prep = kw.pop("prep", None)
    with Capture() as cap:
        res = fn(*args, **kw)
    out = []
    for root, units, k in cap.calls:
        if prep:
            prep(root)
        out.append(Layers(root, units, k["scale"], k["ss"], k["min_px"], k["plate_fixed"]))
    return out, res


def numbered(root, name):
    """renames the nodes called name to name0, name1, ... in walk order (the rows of a list)."""
    k = 0
    for _p, n in root.walk():
        if n.name == name:
            n.name = "%s%d" % (name, k)
            k += 1
    return k


def cut(side, lay, dx, dy, groups, families=None, texts=None, stills=True, within=None):
    """the sub-render lay (placed at dx, dy on the side) into the side's draw list: its still runs as still sprites, each tagged run as a value slot (a tag 'still_...' marks a still inside a tagged node: the first group that matches wins)."""
    families, texts = families or {}, texts or {}
    for tag, keys in lay.tagged(groups, within):
        if tag is not None and tag.partition("#")[0] == OUTSIDE:
            continue
        if (tag is None or tag.startswith("still_")) and not stills:
            continue
        if tag is None or tag.startswith("still_"):
            img, x, y = crop(lay.render(set(keys)))
            if img is not None:
                side.still(img, x + dx, y + dy)
            continue
        if tag.startswith("btn_") and tag not in families:
            img, x, y = crop(lay.render(set(keys)))
            side.button(tag[4:], img, x + dx, y + dy)
            side.screen.rects["hit_" + tag[4:]] = (x + dx, y + dy, img.shape[1], img.shape[0])
            continue
        if tag in texts:
            name, chars = texts[tag]
            node = lay.node(keys[0][0])
            node.tmp["_glyph"] = 1
            del _CAPTURE[:]
            lay.render(set(keys))
            node.tmp.pop("_glyph")
            assert _CAPTURE, tag
            try:
                gs = GlyphStyle(_CAPTURE[-1], chars, dx, dy)
            except AssertionError as e:
                raise SystemExit("%s: %s" % (tag, e))
            side.text(tag, style(name, gs))
            continue
        base, _, part = tag.partition("#")
        fname, variants = families[base][:2]
        fresh = len(families[base]) > 2 and families[base][2]
        if part:
            fname = "%s_%s" % (fname, part)
        if fname not in TXT.fam:
            path = os.path.join(CACHE, "fam_%s.pickle" % fname) if CACHE and not split_draw.split() else None
            if path and os.path.exists(path):
                parts = pickle.load(open(path, "rb"))
            else:
                parts = []
                orig = lay.root

                def draw(mut):
                    lay.root = copy.deepcopy(orig)
                    if mut is not None:
                        mut(lay)
                    if fresh:
                        own = Layers(lay.root, lay.units, lay.scale, lay.ss, lay.min_px, lay.plate_fixed)
                        return crop(own.render(set(k for t, kk in own.tagged(groups, within) if t == tag for k in kk)))
                    return crop(lay.render(set(keys)))
                for mut in variants:
                    measured = tag.startswith("btn_") or fname == "IL_HANDLE"
                    img, x, y = draw(mut) if measured else split_draw.picture(lambda: draw(mut))
                    parts.append((img, x + dx, y + dy, getattr(mut, "card", None)))
                lay.root = orig
                if path:
                    pickle.dump(parts, open(path, "wb"), protocol=4)
            TXT.family(fname, [TXT.add(*part) for part in parts])
        side.value(tag, fname)
        if tag.startswith("btn_"):
            sp = [TXT.pak.sprites[i] for i in TXT.fam[fname][1] if i >= 0]
            x0, y0 = min(q[4] for q in sp), min(q[5] for q in sp)
            x1, y1 = max(q[4] + q[2] for q in sp), max(q[5] + q[3] for q in sp)
            side.screen.rects["hit_" + tag[4:]] = (x0, y0, x1 - x0, y1 - y0)


def find(lay, suffix):
    """the node of lay's tree whose path ends with suffix."""
    for p, n in lay.root.walk():
        if p.endswith(suffix):
            return n
    raise KeyError(suffix)


ST = gm.state()
M = ST["m"]
CARDS = ST["cards"]
GIRLS = ("manaka", "rinko", "nene")


SKIPPED = []


def approved(png, side):
    from PIL import Image
    p = os.path.join(APPROVED, png)
    if not os.path.isfile(p):
        if not SKIPPED:
            SKIPPED.append(APPROVED)
            print("  reference images not here (%s): their comparisons are skipped" % APPROVED)
        return None
    a = np.asarray(Image.open(p).convert("RGB"), np.float64) / 255.0
    return a[:TH] if side == "top" else a[TH + 6:]


def check(name, side, png, values=None, texts=None, cells=None, face=None, tiles=None, tol=TOL):
    ref = None if split_draw.part() else approved(png, side.key)
    if ref is None:
        return 0.0, 0
    ours = side.compose(values or {}, texts, cells, face, tiles)
    rgb = np.clip(ours[..., :3], 0, 1)
    d = np.abs(np.round(rgb * 255) / 255.0 - ref).max(axis=2)
    bad = int((d > tol).sum())
    print("  %-30s vs %-28s max %5.1f / 255, %d px over %.0f" % (name, png, d.max() * 255, bad, tol * 255))
    if bad and CACHE:
        from PIL import Image
        both = np.concatenate([rgb, ref, np.repeat(np.clip(d * 8, 0, 1)[..., None], 3, 2)], axis=1)
        Image.fromarray((both * 255).astype(np.uint8)).resize((both.shape[1] * 2, both.shape[0] * 2)).save(
            os.path.join(CACHE, "fail_%s.png" % name.replace(" ", "_")))
    return d.max(), bad


SCHOOL_KINDS = sorted(gm.SCHOOL_ICON)
LEVEL_MAX = (25, 50, 60)
DIGITS = "0123456789"


def level_text(lv, mx):
    f = ed.loc("LABEL_CardSkillTreeDialog_CardLevel", "{0} / {1}")
    return f.replace("{0}", str(lv)).replace("{1}", str(mx))


def info_groups():
    return {"gradation": ["CardInformation/Bg"], "namebg": ["NamePane/NameBg"], "name": ["NamePane/CardName"],
            "mainicon": ["SchoolMain/Bg", "SchoolMain/SchoolParam/CommandIcon"],
            "mainval": ["SchoolMain/SchoolParam/CommandValue"],
            "subicon": ["SchoolSub/Bg", "SchoolSub/SchoolParam/CommandIcon"],
            "subval": ["SchoolSub/SchoolParam/CommandValue"],
            "dateicon": ["DatePane/Bg", "DatePane/DateParam/CommandIcon", "DatePane/DateParam/LovepointIcon"],
            "dateval": ["DatePane/DateParam/CommandValue"], "level": ["LevelPane/CardLevel"],
            "locks": ["LevelPane/CompositionCount"]}


def set_sprite(lay, suffix, name):
    n = find(lay, suffix)
    n.image["sprite_ref"] = gm.ref(name)
    n.image["sprite"] = name
    n.image["preserve"] = name == gm.TICKET_ICON


def info_families(prefix):
    """the CardInformation value families."""
    def text(suffix, v):
        return lambda lay: gm.set_text(find(lay, suffix), v)

    def colour(suffix, c):
        def f(lay):
            find(lay, suffix).image["color"] = c
        return f

    def locks(k):
        def f(lay):
            cc = find(lay, "LevelPane/CompositionCount")
            for j, ic in enumerate(cc.children):
                ic.find("UnlockedImage").active = j < k
                ic.find("LockedImage").active = j >= k
        return f

    def hide(suffix):
        def f(lay):
            find(lay, suffix).active = False
        return f
    icon = lambda suffix, name: (lambda lay: set_sprite(lay, suffix, name))
    fam = {
        "gradation": (prefix + "GRAD", [icon("Bg/GradationBg", gm.CARD_DATA_BG[g]) for g in range(3)]),
        "namebg": (prefix + "NAMEBG", [colour("NamePane/NameBg", gm.NAME_BAND[g]) for g in range(3)]),
        "name": (prefix + "NAME", [text("NamePane/CardName", c["name"]) for c in CARDS]),
        "mainicon": (prefix + "MAINICON", [icon("SchoolMain/SchoolParam/CommandIcon", "icon_skilltree_school_" + gm.SCHOOL_ICON[k])
                                           for k in SCHOOL_KINDS]),
        "subicon": (prefix + "SUBICON", [icon("SchoolSub/SchoolParam/CommandIcon", "icon_skilltree_school_" + gm.SCHOOL_ICON[k])
                                         for k in SCHOOL_KINDS] + [hide("SchoolSub")]),
        "dateicon": (prefix + "DATEICON", [icon("DatePane/DateParam/CommandIcon", "icon_skilltree_date_" + d)
                                           for d in gm.DATE_ICON]),
        "level": (prefix + "LEVEL", [text("LevelPane/CardLevel", level_text(lv, mx)) for mx in LEVEL_MAX
                                     for lv in range(1, mx + 1)]),
        "locks": (prefix + "LOCKS", [locks(k) for k in range(5)], True),
    }
    txt = {"mainval": (prefix + "MAINVAL", DIGITS + "＋%"), "subval": (prefix + "SUBVAL", DIGITS + "＋%"),
           "dateval": (prefix + "DATEVAL", DIGITS)}
    return fam, txt


MAT_NAMES = ("Physical", "Knowledge", "Sensibility", "Appeal")


def build_top(scr, side, st, opened, combine, items, prefix="TOP_"):
    side.still(gm.background(TW, TH), 0, 0)
    side.face()
    (info,), _ = layers_of(gm.card_information, st, opened, combine, thumb=False)
    x = int(round((TW - info.W) / 2.0))
    fam, txt = info_families(prefix)
    cut(side, info, x, FACE_H, info_groups(), fam, txt)
    r = info.r1.node_px[id(find(info, "InformationRoot/CardThumbnail"))]
    th = gc.CELL
    side.cell("thumb", x + int(round(r[0] + (r[2] - r[0] - th) / 2.0)), 300 + int(round(r[1] + (r[3] - r[1] - th) / 2.0)))
    (mp,), _ = layers_of(gm.material_pane, items)
    mx = int(round((TW - mp.W) / 2.0))
    cut(side, mp, mx, 300 + info.H + 2, {"own%d" % k: [n + "/OwnNum"] for k, n in enumerate(MAT_NAMES)}, {},
        {"own%d" % k: (prefix + "OWN%d" % k, DIGITS) for k in range(4)})


def top_values(prefix, st, card, opened, combine, items):
    """the top screen's slots for a state: (values, texts, cells)."""
    c = M[card]
    girl = eg.girl_of(c)
    main, sub, power = gm.level_values(c, eg.tree(c), opened)
    fam = lambda name, k: TXT.fam[prefix + name][1][k]
    mx = eg.max_level(c)
    v = {"gradation": fam("GRAD", girl), "namebg": fam("NAMEBG", girl), "name": fam("NAME", card),
         "mainicon": fam("MAINICON", SCHOOL_KINDS.index(c["mc_school_main_kind"])),
         "subicon": fam("SUBICON", SCHOOL_KINDS.index(c["mc_school_sub_kind"]) if c["mc_school_sub_kind"] else len(SCHOOL_KINDS)),
         "dateicon": fam("DATEICON", c["mc_attr_date"] - 1),
         "level": fam("LEVEL", sum(LEVEL_MAX[:LEVEL_MAX.index(mx)]) + opened - 1),
         "locks": fam("LOCKS", combine)}
    pct = ed.loc("LABEL_CardSkillTreeDialog_SchoolCommand_Bonus", "＋{0}%")
    t = {"mainval": pct.replace("{0}", str(main)), "dateval": str(power)}
    if sub is not None:
        t["subval"] = pct.replace("{0}", str(sub))
    for k, a in enumerate((1, 2, 3, 4)):
        t["own%d" % k] = str(items.get(eg.item_id(1, a), 0))
    return v, t, {"thumb": gm.card_thumb(card)}


def selftest_top():
    scr = Screen("TREE")
    build_top(scr, scr.top, ST, ST["opened"], ST["combine"], ST["items"])
    v, t, c = top_values("TOP_", ST, ST["idx"], ST["opened"], ST["combine"], ST["items"])
    check("top 1_tree", scr.top, "1_tree.png", v, t, c, gm.card_face(ST["idx"]))


VIEWPORT = "SafeAreaPanel/Content/MoveObjects/CardSkillTreeDialogForScene/Scroll View/Viewport"
TREE_GROUPS = {"tiles": ["Scroll View/Viewport"], "btn_mat": ["MaterialButtonPosition"],
               "btn_unlock": ["UnlockButtonPosition"]}
PHASES = 5
PHASE_DY = int(round(PHASES * gm.GRID["pitch"] * S))
TALL = (gm.CANVAS[0], 1400.0)
PARTS = (("road_r", ["ConnectorRightPosition"]), ("road_d", ["ConnectorDown"]),
         ("button", ["Button/ButtonImages", "NotReleasedButton110Position", "NotReleasedButton130Position",
                     "ReleasedButton110Position", "ReleasedButton130Position"]),
         ("pill", ["OnIconTextPosition"]), ("lock", ["OnIconLockPosition"]))
SPECIAL = (("voice2", eg.E_VOICE, 2), ("voice3", eg.E_VOICE, 3), ("choice", eg.E_DATE_CHOICE, 1),
           ("key2", eg.E_REWARD, ("key", 2)), ("key3", eg.E_REWARD, ("key", 3)), ("key4", eg.E_REWARD, ("key", 4)),
           ("ticket", eg.E_REWARD, ("tickets", 3)))
SCHOOL_VALUES = sorted(set(x["value"] for c in M for x in eg.tree(c) if x["effect"] == eg.E_SCHOOL_POWER))
LP_VALUES = sorted(set(x["value"] for c in M for x in eg.tree(c) if x["effect"] == eg.E_DATE_LP))


def tile_usage():
    """the grid columns each tile part appears in over every template: {('button' | 'pill', kind): cols}, the right roads (col, right to left), the down roads' cols and the padlocks (lock, col)."""
    use = {"road_r": set(), "road_d": set(), "lock": set()}
    for c in M:
        cells = eg.tree(c)
        by = {x["box"]: x for x in cells}
        for x in cells:
            col = x["x"]
            e = x["effect"]
            if e == eg.E_SCHOOL_POWER:
                use.setdefault(("button", "school"), set()).add(col)
            elif e == eg.E_DATE_LP:
                use.setdefault(("button", "lp"), set()).add(col)
            elif e != eg.E_START:
                use.setdefault(("button", button_name(c, x, 0)), set()).add(col)
            pn = pill_name(x)
            if pn:
                use.setdefault(("pill", pn), set()).add(col)
            if x["lock"]:
                use["lock"].add((x["lock"], col))
            if x["parent"]:
                p = by[x["parent"]]
                if p["y"] == x["y"]:
                    left = min(p["x"], x["x"])
                    use["road_r"].add((left, p["x"] > x["x"]))
                else:
                    use["road_d"].add(min(p, x, key=lambda q: q["y"])["x"])
    return use


def fake_card(kind):
    return {"mc_school_main_kind": kind, "mc_school_sub_kind": kind}


def tile_root(card, cell, opened, combine, links, girl):
    """level52's scene with one SkillTile at cell's grid place (tree_screen's graft at scroll 0) on the taller canvas: (root, tile)."""
    root = gm.load("level52", gm.TREE_SCENE)
    vp = root.find(VIEWPORT)
    top = gm.GRID["top"] - gm.TREE_SHIFT
    cy = top + (cell["y"] - 1) * gm.GRID["pitch"] + gm.GRID["cell"] / 2.0
    t = gm.tile(card, cell, opened, combine, links, girl)
    gm.graft(vp, t, pos=((cell["x"] - 3) * gm.GRID["cell"], -cy), anchor=(0.5, 1.0))
    return root


def whole_tree_root(card, cells, is_open, combine):
    """level52's scene with every tile of a tree at its grid place (scroll 0), on a canvas tall enough for all its rows: (root, units)."""
    root = gm.load("level52", gm.TREE_SCENE)
    vp = root.find(VIEWPORT)
    top = gm.GRID["top"] - gm.TREE_SHIFT
    links = gm.tree_links(cells, is_open)
    girl = eg.girl_of(card)
    for c in sorted(cells, key=lambda c: (c["y"], c["x"])):
        cy = top + (c["y"] - 1) * gm.GRID["pitch"] + gm.GRID["cell"] / 2.0
        t = gm.tile(card, c, is_open, combine, links[c["box"]], girl, gm.lock_badge(cells, c, combine))
        gm.graft(vp, t, pos=((c["x"] - 3) * gm.GRID["cell"], -cy), anchor=(0.5, 1.0))
    rows = max(c["y"] for c in cells)
    return root, (TALL[0], max(TALL[1], top + rows * gm.GRID["pitch"] + (TALL[1] - gm.CANVAS[1])))


def plate_scales_part(part, screens, within):
    """fit_plates' scale per element (plate_kind) of the nodes named `within` that fits on every one of `screens` ((root, units) whole screens, made one at a time, each fitted as one screen): per element the smallest scale."""
    scales, plates, count = {}, {}, 0
    for root, units in screens:
        count += 1
        names = {}
        for p, n in root.walk():
            if "/%s/" % within in p + "/":
                names["%s:%s" % (os.path.basename(n.fn or ""), n.pid or 0)] = n.name
        r = Layers(root, units).r1
        for kind, k in r.plate_kinds.items():
            plate = kind.split(";")[0]
            if plate in names:
                scales[kind] = min(scales.get(kind, k), k)
                plates[kind] = names[plate]
    table = {}
    if os.path.exists(gm.PLATE_SCALES_FILE):
        with io.open(gm.PLATE_SCALES_FILE, encoding="utf-8") as f:
            table = json.load(f)
    old = table.get(part)
    if old != {"scales": scales, "plates": plates}:
        table[part] = {"scales": scales, "plates": plates}
        with io.open(gm.PLATE_SCALES_FILE, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(table, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    print("%s plate scales (%d screens%s): %s" % (part, count, "" if old == table[part] else ", written",
                                                  ", ".join("%s %.3f" % (plates[k], v) for k, v in sorted(scales.items()))))
    gm.set_plate_scales(part, scales)
    return scales


def tree_plate_scales():
    """the tree's tile elements (plate_scales_part 'tree'): each distinct tree laid out whole, with only its start opened (the padlocks shown) and with every cell opened."""
    trees = {}
    for c in M:
        cells = eg.tree(c)
        key = repr([(x["x"], x["y"], x["effect"], x["value"], x["lock"], x["parent"]) for x in cells])
        trees.setdefault(key, c)
    screens = (whole_tree_root(card, eg.tree(card), is_open, 0) for card in trees.values()
               for is_open in ({eg.tree(card)[0]["box"]}, {x["box"] for x in eg.tree(card)}))
    return plate_scales_part("tree", screens, "SkillTile")


def part_sprite(root, part):
    """one tile part of tile_root's scene: (premultiplied image, x, y) on the bottom screen, or None."""
    lay = Layers(root, TALL, plate_fixed=gm.plate_scales())
    sfx = dict(PARTS)[part]
    keys = set()
    for idx, kind, path, _b, _r in lay.items:
        if "/SkillTile/" in "/" + path + "/" and any(("/" + s + "/") in "/" + path + "/" for s in sfx):
            keys.add((idx, kind))
    if not keys:
        return None, 0, 0
    return crop(lay.render(keys))


class TileSet(object):
    """the tile parts per variant, grid column and row phase (growth_text.pak sprites): road_r [open?][col 1..4], road_d [open?], button [variant][opened?][col], pill [variant][col], lock [n 1..4][col]."""
    BUTTONS = (["start0", "start1", "start2"] + ["lp%d" % t for t in range(1, 6)] + ["school%d" % k for k in SCHOOL_KINDS] +
               [s[0] for s in SPECIAL])
    PILLS = ["school%d" % v for v in SCHOOL_VALUES] + ["lp%d" % v for v in LP_VALUES] + ["voice2", "voice3", "choice", "item"]

    def __init__(self):
        self.ids = {}

    def cell(self, col, phase, effect, target=6, value=0, lock=0):
        return dict(box=2, x=col, y=phase + 1, effect=effect, target=target, value=value, lock=lock, parent=1, cost=[])

    def add(self, key, scene, part):
        """scene: tile_root's arguments."""
        img, x, y = split_draw.picture(lambda: part_sprite(tile_root(*scene), part))
        self.ids[key] = TXT.add(img, x, y) if img is not None else -1

    def build(self):
        girl_card = fake_card(1)
        use = tile_usage()

        def used(kind, name, col):
            return col in use.get((kind, name), ())
        for p in range(PHASES):
            for col in range(1, 6):
                for rtl in (False, True):
                    if (col, rtl) in use["road_r"]:
                        for st in (False, True):
                            c = self.cell(col, p, eg.E_SCHOOL_POWER)
                            self.add(("road_r", rtl, st, col, p), (girl_card, c, set(), 0, (st, None, rtl), 0),
                                     "road_r")
                if col in use["road_d"]:
                    for st in (False, True):
                        c = self.cell(col, p, eg.E_DATE_LP, value=5)
                        self.add(("road_d", st, col, p), (girl_card, c, set(), 0, (None, st, False), 0), "road_d")
                for n in range(1, 5):
                    if (n, col) not in use["lock"]:
                        continue
                    c = self.cell(col, p, eg.E_SCHOOL_POWER, value=5, lock=n)
                    self.add(("lock", n, col, p), (girl_card, c, set(), 0, (None, None, False), 0), "lock")
                for name in self.BUTTONS:
                    if name.startswith("start"):
                        if col != 3:
                            continue
                        c = dict(self.cell(col, p, eg.E_START), box=1, parent=0)
                        self.add(("button", name, True, col, p), (girl_card, c, {1}, 0, (None, None, False),
                                                                           int(name[-1])), "button")
                        continue
                    if name.startswith("school"):
                        if not used("button", "school", col):
                            continue
                        card, c = fake_card(int(name[6:])), self.cell(col, p, eg.E_SCHOOL_POWER, value=5)
                    elif name.startswith("lp"):
                        if not used("button", "lp", col):
                            continue
                        card, c = dict(girl_card, mc_attr_date=int(name[2:])), self.cell(col, p, eg.E_DATE_LP, value=5)
                    else:
                        if not used("button", name, col):
                            continue
                        e, v = next((e, v) for n_, e, v in SPECIAL if n_ == name)
                        card, c = girl_card, self.cell(col, p, e, value=v)
                    for opened in (False, True):
                        self.add(("button", name, opened, col, p),
                                 (card, c, {2} if opened else set(), 0, (None, None, False), 0), "button")
                for name in self.PILLS:
                    if not used("pill", name, col):
                        continue
                    if name.startswith("school"):
                        c = self.cell(col, p, eg.E_SCHOOL_POWER, value=int(name[6:]))
                    elif name.startswith("lp"):
                        c = self.cell(col, p, eg.E_DATE_LP, value=int(name[2:]))
                    else:
                        e, v = {"voice2": (eg.E_VOICE, 2), "voice3": (eg.E_VOICE, 3), "choice": (eg.E_DATE_CHOICE, 1),
                                "item": (eg.E_REWARD, ("key", 2))}[name]
                        c = self.cell(col, p, e, value=v)
                    self.add(("pill", name, col, p), (girl_card, c, {2}, 0, (None, None, False), 0), "pill")
        return self


def links_of(cells, is_open):
    return gm.tree_links(cells, is_open)


def button_name(card, cell, girl):
    e = cell["effect"]
    if e == eg.E_START:
        return "start%d" % girl
    if e == eg.E_DATE_LP:
        return "lp%d" % card["mc_attr_date"]
    if e == eg.E_SCHOOL_POWER:
        kind = card["mc_school_main_kind"] if cell["target"] == 6 else (card["mc_school_sub_kind"] or card["mc_school_main_kind"])
        return "school%d" % kind
    if e == eg.E_VOICE:
        return "voice%d" % cell["value"]
    if e == eg.E_DATE_CHOICE:
        return "choice"
    v = cell["value"]
    return "key%d" % v[1] if v[0] == "key" else "ticket"


def pill_name(cell):
    e = cell["effect"]
    if e == eg.E_SCHOOL_POWER:
        return "school%d" % cell["value"]
    if e == eg.E_DATE_LP:
        return "lp%d" % cell["value"]
    if e == eg.E_VOICE:
        return "voice%d" % cell["value"]
    if e == eg.E_DATE_CHOICE:
        return "choice"
    if e == eg.E_REWARD:
        return "item"
    return None


def tile_ops(ts, card, cells, is_open, combine, scroll):
    """the tile part sprites of a tree state in drawing order: [(sprite id, dy)] (the run time's GrowTreeTiles: rows -2..4 of the view, each at its row phase, dy = -PHASE_DY for rows -2, -1)."""
    girl = eg.girl_of(card)
    links = gm.tree_links(cells, is_open)
    out = []
    for c in sorted(cells, key=lambda c: (c["y"], c["x"])):
        i = c["y"] - 1 - scroll
        if i < -2 or i >= PHASES:
            continue
        p = i % PHASES
        dy = (i - p) // PHASES * PHASE_DY
        col = c["x"]
        right, down, rtl = links[c["box"]]
        opened = c["box"] in is_open
        if right is not None:
            out.append((ts.ids[("road_r", rtl, bool(right), col, p)], dy))
        if down is not None:
            out.append((ts.ids[("road_d", bool(down), col, p)], dy))
        out.append((ts.ids[("button", button_name(card, c, girl), True if c["effect"] == eg.E_START else opened, col, p)], dy))
        pn = pill_name(c)
        if pn:
            out.append((ts.ids[("pill", pn, col, p)], dy))
        if not opened and gm.lock_badge(cells, c, combine):
            out.append((ts.ids[("lock", c["lock"], col, p)], dy))
    return out


def build_tree_bottom(scr, side, st, is_open, combine, scroll):
    (lay,), _ = layers_of(gm.tree_screen, st, is_open, combine, scroll)
    vp = lay.r1.node_px[id(find(lay, VIEWPORT))]
    rnd = lambda v, hi: max(0, min(hi, int(math.floor(v + 0.5))))
    clip = (rnd(vp[0], BW), rnd(vp[1], BH), rnd(vp[2], BW), rnd(vp[3], BH))
    for tag, keys in lay.tagged(TREE_GROUPS):
        if tag is None:
            img, x, y = crop(lay.render(set(keys)))
            if img is not None:
                side.still(img, x, y)
        elif tag == "tiles":
            side.tiles(clip)
        else:
            img, x, y = crop(lay.render(set(keys)))
            side.button(tag[4:], img, x, y)
            scr.rects["hit_" + tag[4:]] = (x, y, img.shape[1], img.shape[0])
    back = gc.scaled("btn_back", gc.BTN, int(round(65 * gc.BTN / 60.0)))
    side.button("back", back, 6, gc.FOOT_Y + 1)
    for name, img, x, y in gm.tree_arrow_parts():
        side.button(name, img, x, y)
    scr.consts.append("constexpr int GT_CLIP[4] = {%d, %d, %d, %d};   // the tree's viewport (x0, y0, x1, y1)" % clip)
    pane = lay.r1.node_px[id(find(lay, "CardSkillTreeDialogForScene/ButtonsPane"))]
    scr.consts.append("constexpr int GT_PANE_Y1 = %d;   // the ButtonsPane's bottom" % rnd(pane[3], BH))
    scr.consts.extend(tile_geometry())
    return clip


def tile_geometry():
    c = TileSet().cell(1, 0, eg.E_SCHOOL_POWER, value=2)
    lay = Layers(tile_root(fake_card(1), c, set(), 0, (None, None, False), 0), TALL, plate_fixed=gm.plate_scales())
    x0, y0, x1, y1 = next(lay.r1.node_px[id(n)] for p, n in lay.root.walk() if p.endswith("/SkillTile"))
    h = lambda v: int(round(v * 100))
    return ["constexpr int GT_CELL0_X100 = %d, GT_CELL0_Y100 = %d;   // column 1, row 1's tile centre (scroll 0)"
            % (h((x0 + x1) / 2.0), h((y0 + y1) / 2.0)),
            "constexpr int GT_COL100 = %d, GT_PITCH100 = %d;   // the column step, the row pitch"
            % (h(gm.GRID["cell"] * S), h(gm.GRID["pitch"] * S))]


TS = None


def tileset():
    global TS
    if TS is None:
        scales = tree_plate_scales()
        tag = hashlib.sha1(json.dumps([scales, [p for p, _ in PARTS]], sort_keys=True).encode()).hexdigest()[:12]
        path = os.path.join(CACHE, "tileset_%s.pickle" % tag) if CACHE and not split_draw.split() else None
        if path and os.path.exists(path):
            global TXT
            TS, TXT = pickle.load(open(path, "rb"))
        else:
            import time
            t0 = time.time()
            TS = TileSet().build()
            print("tile parts: %d in %.0f s" % (len(TS.ids), time.time() - t0))
            if path:
                pickle.dump((TS, TXT), open(path, "wb"), protocol=4)
    return TS


def selftest_tree():
    ts = tileset()
    scr = Screen("TREE")
    nxt = ST["cells"][ST["opened"]]
    scroll = max(0, nxt["y"] - 2)
    build_tree_bottom(scr, scr.bot, ST, ST["is_open"], ST["combine"], scroll)
    tiles = tile_ops(ts, ST["card"], ST["cells"], ST["is_open"], ST["combine"], scroll)
    check("bottom 1_tree", scr.bot, "1_tree.png", tiles=tiles)


SCREENS = []
MOCK_LINES = []


def comps(a):
    """connected parts (8-neighbour, 1 px apart counts as one) of the mask a."""
    m = cv2.dilate(a.astype(np.uint8), np.ones((3, 3), np.uint8))
    n, lab = cv2.connectedComponents(m, connectivity=8)
    return [(lab == k) & a for k in range(1, n)]


def support(side, op):
    """the pixels an op may cover."""
    m = np.zeros((side.h, TW), bool)
    k = op[0]
    if k == "T":
        for f in side.screen.fams[side.screen.slots[op[1]]]:
            for tid in TXT.fam[f][1]:
                if tid >= 0:
                    _n, _f, w, h, ox, oy, _d, p = TXT.pak.sprites[tid]
                    y0, x0 = max(0, oy + op[2][1]), max(0, ox + op[2][0])
                    m[y0:oy + op[2][1] + h, x0:ox + op[2][0] + w] = True
    elif k == "G":
        _n, gs, ids, gl = STYLES[op[2]]
        x0, x1 = int(math.floor(gs.x0)) - 4 + gs.dx, int(math.ceil(gs.x1)) + 4 + gs.dx
        ys = [g[2] for g in gl.values() if g[0] is not None]
        y0 = min(ys) + gs.dy
        y1 = max(g[2] + g[0].shape[0] for g in gl.values() if g[0] is not None) + gs.dy
        m[max(0, y0):y1, max(0, x0):x1] = True
    elif k == "B":
        m[max(0, op[4]):op[4] + op[2].shape[0] + 1, max(0, op[3]):op[3] + op[2].shape[1]] = True
    elif k == "C":
        m[op[3]:op[3] + gc.CELL, op[2]:op[2] + gc.CELL] = True
    elif k == "F":
        m[:FACE_H, :] = True
    elif k == "X":
        x0, y0, x1, y1 = op[1]
        m[y0:y1, x0:x1] = True
    elif k == "V":
        x, y, w, h = op[1]
        m[y - 2:y + h + 2, x:x + w] = True
    elif k == "M":
        m[:] = True
    return m


def opaque_rect(mask):
    """the largest all-true rectangle of mask (x0, y0, x1, y1), or None."""
    h, w = mask.shape
    hist = np.zeros(w, int)
    best, rect = 0, None
    for y in range(h):
        hist = np.where(mask[y], hist + 1, 0)
        stack = []
        for x in range(w + 1):
            cur = hist[x] if x < w else 0
            start = x
            while stack and stack[-1][1] >= cur:
                start, hh = stack.pop()
                if hh * (x - start) > best:
                    best, rect = hh * (x - start), (start, y - hh + 1, x, y + 1)
            stack.append((start, cur))
    return rect


def undim(img):
    """a side-wide dim baked into a still (popup's black at alpha a0 everywhere): (a0 as 0..255, the still without it, drawn over GOP_DIM a0: out = S + (1 - As) bg = S + (1 - As')(1 - a0) bg), else (0, img)."""
    a = img[..., 3]
    if not (a.min() > 0.2 and np.abs(img[..., :3][a <= a.min() + 1e-6]).max() < 1e-6):
        return 0, img
    a0 = int(round(a.min() * 255))
    rest = 1.0 - (1.0 - a) / (1.0 - a0 / 255.0)
    rest[rest < 0.5 / 255] = 0
    out = img.copy()
    out[..., 3] = rest
    out[rest == 0] = 0
    return a0, out


def split_bg(base):
    """a background as pack sprites [(img, x, y, fmt)]: its largest opaque rectangle as RGB565 (half the bytes), the rest around it as up to four cropped RGBA bands."""
    r = opaque_rect(base[..., 3] >= 0.999)
    if r is None or (r[2] - r[0]) * (r[3] - r[1]) < 64 * 64:
        img, x, y = crop(base)
        return [] if img is None else [(img, x, y, Pak.FMT_RGBA)]
    x0, y0, x1, y1 = r
    out = [(base[y0:y1, x0:x1], x0, y0, Pak.FMT_565)]
    for ys, xs in ((slice(0, y0), slice(None)), (slice(y1, None), slice(None)),
                   (slice(y0, y1), slice(0, x0)), (slice(y0, y1), slice(x1, None))):
        band = np.zeros_like(base)
        band[ys, xs] = base[ys, xs]
        img, x, y = crop(band)
        if img is not None:
            out.append((img, x, y, Pak.FMT_RGBA))
    return out


def bake(side, pak, prefix):
    """the side's draw list for the pack: every still part no earlier changing part overlaps goes into the background."""
    base = np.zeros((side.h, TW, 4))
    blocked = np.zeros((side.h, TW), bool)
    out = []
    scrolled = False
    sbase = sblocked = None
    for op in side.ops:
        if op[0] == "Q" and len(op) > 2 and op[2]:
            x0, y0, x1, y1 = op[1]
            blocked[y0:y1, x0:x1] = True
            sbase, sblocked = np.zeros((side.h, TW, 4)), np.zeros((side.h, TW), bool)
            scrolled = True
            out += [op, ("SB", sbase)]
            continue
        if op[0] in ("Q", "q", "R"):
            scrolled = op[0] == "Q" or (scrolled and op[0] == "R")
            if op[0] == "q":
                sbase = sblocked = None
            out.append(op)
            continue
        if op[0] == "S" and scrolled and sbase is not None:
            full = placed(op[1], op[2], op[3], side.h, TW)
            for cm in comps(full[..., 3] > 0):
                part = full * cm[..., None]
                if (cm & sblocked).any():
                    out.append(("L5", part, 0, 0))
                    sblocked |= cm
                else:
                    gc.over(sbase, part, 0, 0)
            continue
        if op[0] == "S" and scrolled:
            out.append(("L", op[1], op[2], op[3]))
            continue
        if sbase is not None:
            out.append(op)
            sblocked |= support(side, op)
            continue
        if op[0] == "S":
            full = placed(op[1], op[2], op[3], side.h, TW)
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
    if any(op[0] == "F" for op in side.ops):
        base[:FACE_H] = 0
    a0, base = undim(base)
    if a0:
        ops.append(("GOP_DIM", a0, 0, 0, 0))
    for j, (img, x, y, fmt) in enumerate(split_bg(base)):
        ops.append(("GOP_SPR", 0, pak.add("%s_BG%s" % (prefix, j or ""), img, x, y, fmt), 0, 0))
    k = 0
    for op in out:
        if op[0] == "S":
            a0, layer = undim(op[1])
            if a0:
                ops.append(("GOP_DIM", a0, 0, 0, 0))
            for j, (img, x, y, fmt) in enumerate(split_bg(layer)):
                ops.append(("GOP_SPR", 0, pak.add("%s_L%d%s" % (prefix, k, "_%d" % j if j else ""), img, x, y, fmt), 0, 0))
            k += 1
        elif op[0] == "T":
            ops.append(("GOP_VAL", op[1], 0, op[2][0], op[2][1]))
        elif op[0] == "G":
            ops.append(("GOP_TEXT", op[1], op[2], 0, 0))
        elif op[0] == "B":
            name = side.screen.hits[op[1]].upper()
            sid = pak.add("%s_B_%s" % (prefix, name), op[2], op[3], op[4], Pak.FMT_RGBA)
            pak.add("%s_B_%s_M" % (prefix, name), op[2], op[3], op[4], Pak.FMT_A8)
            ops.append(("GOP_BTN", op[1], sid, 0, 0))
            side.screen.rects.setdefault("hit_" + side.screen.hits[op[1]], (op[3], op[4], op[2].shape[1], op[2].shape[0]))
        elif op[0] == "C":
            ops.append(("GOP_CELL", op[1], 0, op[2], op[3]))
        elif op[0] == "F":
            ops.append(("GOP_FACE", 0, 0, 0, 0))
        elif op[0] == "X":
            ops.append(("GOP_TILES", 0, 0, 0, 0))
        elif op[0] == "V":
            ops.append(("GOP_LINE", op[1][3], op[1][2], op[1][0], op[1][1]))
        elif op[0] == "M":
            ops.append(("GOP_DIM", int(round(op[1] * 255)), 0, 0, 0))
        elif op[0] == "L":
            ops.append(("GOP_SPR", 0, pak.add("%s_L%d" % (prefix, k), op[1], op[2], op[3], Pak.FMT_RGBA), 0, 0))
            k += 1
        elif op[0] in ("L5", "SB"):
            layer = op[1] if op[0] == "SB" else placed(op[1], op[2], op[3], side.h, TW)
            parts = [layer]
            if op[0] == "SB":
                n, lab = cv2.connectedComponents((layer[..., 3] > 0).astype(np.uint8), connectivity=8)
                parts = [layer * (lab == c)[..., None] for c in range(1, n)]
            j = 0
            for part in parts:
                for img, x, y, fmt in split_bg(part):
                    ops.append(("GOP_SPR", 0, pak.add("%s_L%d%s" % (prefix, k, "_%d" % j if j else ""), img, x, y, fmt),
                                0, 0))
                    j += 1
            k += 1
        elif op[0] == "Q":
            ops.append(("GOP_SCROLL", 0, 0, 0, 0))
        elif op[0] == "q":
            ops.append(("GOP_SCROLL_END", 0, 0, 0, 0))
        elif op[0] == "R":
            tid = pak.add("%s_TRACK" % prefix, op[1], 0, 0, Pak.FMT_RGBA)
            if op[7] is None:
                pak.add("%s_HANDLE" % prefix, op[4], op[5] - op[2], op[6] - op[3], Pak.FMT_RGBA)
            ops.append(("GOP_SBAR", 0 if op[7] is None else op[7] + 1, tid, op[2], op[3]))
    return ops


def cstr32(s):
    return "U\"%s\"" % "".join("\\U%08x" % ord(c) for c in s)


def write_all():
    os.makedirs(UI, exist_ok=True)
    L = ["// Generated by plugin/tools/gen/gen_growth_ui.py - do not edit.",
         "// The card growth's screens.",
         "constexpr const char *GR_TEXT_PAK = \"sdmc:/lpdlc/ui/growth_text.pak\";",
         "constexpr u32 GR_TEXT_COUNT = %d;" % len(TXT.pak.sprites),
         "constexpr int GR_PHASES = %d;" % GLYPH_PHASES]
    tab, at = [], {}

    def put(ids):
        key = tuple(ids)
        if key not in at:
            at[key] = len(tab)
            tab.extend(ids)
        return "GrFam{%d, %d}" % (at[key], len(ids))
    for name, (dims, ids) in sorted(TXT.fam.items()):
        L.append("constexpr GrFam kGx_%s = %s;   // [%s]" % (name, put([i if i >= 0 else 0xffff for i in ids]),
                                                            "][".join(map(str, dims))))
    tables = {}

    def table(kind, ctype, body):
        if (kind, body) not in tables:
            tables[(kind, body)] = "kGs%s%d" % (kind, len([t for t in tables if t[0] == kind]))
            L.append("constexpr %s %s[] = %s;" % (ctype, tables[(kind, body)], body))
        return tables[(kind, body)]
    refs = []
    for k, (name, gs, ids, _gl) in enumerate(STYLES):
        refs.append((table("Chars", "char32_t", cstr32("".join(gs.chars))),
                     table("Adv", "double", "{%s}" % ", ".join(repr(gs.adv(c)) for c in gs.chars)),
                     table("Bx", "double", "{%s}" % ", ".join(repr(gs.bx(c)) for c in gs.chars)),
                     put([ids[(c, f)] if ids[(c, f)] >= 0 else 0xffff for c in gs.chars for f in range(GLYPH_PHASES)])))
    with open(os.path.join(UI, "growth_tab.bin"), "wb") as f:
        f.write(b"LPGX" + struct.pack("<HHI", 1, 0, len(tab)) + struct.pack("<%dH" % len(tab), *tab))
    L.insert(5, "constexpr const char *GR_TAB_BIN = \"sdmc:/lpdlc/ui/growth_tab.bin\";")
    L.insert(6, "constexpr u32 GR_TAB_COUNT = %d;   // u16 sprite ids after its 12-byte header" % len(tab))
    L.append("// the glyph styles: %s" % ", ".join("%d %s" % (k, s[0]) for k, s in enumerate(STYLES)))
    rows = []
    for k, (name, gs, ids, _gl) in enumerate(STYLES):
        c8 = [int(round(v * 255)) for v in gs.color]
        rows.append("{%r, %r, %d, %d, %d, 0, 0x%02x%02x%02xu, %s, %s, %s, %s}" % (
            gs.x0, gs.x1, gs.align, int(round(gs.a * 255)), len(gs.chars), c8[2], c8[1], c8[0], *refs[k]))
    L.append("constexpr GrStyle kGrStyle[%d] = {%s};" % (max(1, len(rows)), ", ".join(rows) or "{}"))
    for k, (name, _gs, _ids, _gl) in enumerate(STYLES):
        L.append("constexpr int GS_%s = %d;" % (name, k))
    total = 0
    for scr in SCREENS:
        k = scr.key
        L.append("// ---- %s" % k)
        pak = Pak()
        both = bool(scr.top.ops) and bool(scr.bot.ops)
        top = bake(scr.top, pak, scr.key + "_TOP")
        if both:
            fn = "growth_%s_top.pak" % scr.key.lower()
            n = pak.write(os.path.join(UI, fn))
            total += n
            print("  %-20s %7d bytes, %3d sprites, top %d ops" % (fn, n, len(pak.sprites), len(top)))
            L.append("constexpr const char *GR_%s_TOP_PAK = \"sdmc:/lpdlc/ui/%s\";" % (k, fn))
            L.append("constexpr u32 GR_%s_TOP_SPRITES = %d;" % (k, len(pak.sprites)))
            pak = Pak()
        bot = bake(scr.bot, pak, scr.key + "_BOT")
        fn = "growth_%s.pak" % scr.key.lower()
        n = pak.write(os.path.join(UI, fn))
        total += n
        print("  %-20s %7d bytes, %3d sprites, top %d ops, bottom %d ops, %d slots" % (fn, n, len(pak.sprites), 0 if both else len(top), len(bot), len(scr.slots)))
        if any(o.window is scr for o in SCREENS):
            scr.baked = fn, pak.sprites, bot
        if scr.window:
            fn, sprites, two = scr.window.baked
            assert three_kinds_seams(sprites[two[1][2]]) <= 12, "a seam in the window"
            bot = three_kinds_ops(two, scr.drawn_slots)
            scr.rects.update((n, scr.window.rects[n]) for n in ("hit_ok", "hit_no"))
        L.append("constexpr const char *GR_%s_PAK = \"sdmc:/lpdlc/ui/%s\";" % (k, fn))
        L.append("constexpr u32 GR_%s_SPRITES = %d;" % (k, len(sprites if scr.window else pak.sprites)))
        L.append("enum : u8 {%s%s_SLOTS};" % ("".join("%s_S_%s = %d, " % (k, s.upper().replace("#", "_"), i) for i, s in enumerate(scr.drawn_slots or scr.slots)), k))
        L.append("enum : u8 {%s%s_HITS};" % ("".join("%s_H_%s = %d, " % (k, s.upper(), i) for i, s in enumerate(scr.hits)), k))
        for side, ops in (("Top", top), ("Bot", bot)):
            nm = "k%s%s" % (k.capitalize(), side)
            if ops:
                L.append("constexpr GrOp %s[%d] = {%s};" % (nm, len(ops), ", ".join("{%s, %d, %d, %d, %d}" % op for op in ops)))
            else:
                L.append("constexpr const GrOp *%s = nullptr;" % nm)
            L.append("constexpr int %sN = %d;" % (nm, len(ops)))
        for name, r in sorted(scr.rects.items()):
            L.append("constexpr UiRect %s_%s = {%d, %d, %d, %d};" % (k, name.upper(), r[0], r[1], r[2], r[3]))
        L += scr.consts
    L += MOCK_LINES
    n = TXT.pak.write(os.path.join(UI, "growth_text.pak"))
    print("  growth_text.pak      %7d bytes, %d sprites" % (n, len(TXT.pak.sprites)))
    os.makedirs(os.path.dirname(INC), exist_ok=True)
    open(INC, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    print("wrote %s (%d bytes of screen packs)" % (INC, total))


def tile_tables(ts):
    """growth_ui.inc's tile part tables (GrTreeTiles): ids per variant, column 1..5, row phase."""
    def ids(key):
        v = ts.ids.get(key, -1)
        return str(v if v >= 0 else 0xffff)
    L = ["// the tree's tile parts (TileSet): [variant][opened][col - 1][phase] etc.; 0xffff: none",
         "constexpr int GT_PHASES = %d, GT_PHASE_DY = %d;" % (PHASES, PHASE_DY),
         "// roads: [right to left][opened][col - 1][phase]; down roads [opened][col - 1][phase]",
         "constexpr u16 kGtRoadR[2][2][4][%d] = {%s};" % (PHASES, ", ".join(
             "{%s}" % ", ".join("{%s}" % ", ".join("{%s}" % ", ".join(ids(("road_r", rtl, st, c, p)) for p in range(PHASES))
                                                   for c in range(1, 5)) for st in (False, True)) for rtl in (False, True))),
         "constexpr u16 kGtRoadD[2][5][%d] = {%s};" % (PHASES, ", ".join(
             "{%s}" % ", ".join("{%s}" % ", ".join(ids(("road_d", st, c, p)) for p in range(PHASES)) for c in range(1, 6))
             for st in (False, True))),
         "constexpr u16 kGtLock[4][5][%d] = {%s};" % (PHASES, ", ".join(
             "{%s}" % ", ".join("{%s}" % ", ".join(ids(("lock", n, c, p)) for p in range(PHASES)) for c in range(1, 6))
             for n in range(1, 5))),
         "// buttons: %s" % " ".join(TileSet.BUTTONS),
         "constexpr int GT_BUTTONS = %d;" % len(TileSet.BUTTONS),
         "constexpr int %s;   // the first button of each kind" % ", ".join(
             "GT_B_%s = %d" % (n.upper(), TileSet.BUTTONS.index(n)) for n in
             ("start0", "lp1", "school1", "voice2", "voice3", "choice", "key2", "ticket")),
         "constexpr u16 kGtButton[%d][2][5][%d] = {%s};" % (len(TileSet.BUTTONS), PHASES, ", ".join(
             "{%s}" % ", ".join("{%s}" % ", ".join("{%s}" % ", ".join(ids(("button", b, op, c, p)) for p in range(PHASES))
                                                   for c in range(1, 6)) for op in (False, True)) for b in TileSet.BUTTONS)),
         "// pills: %s" % " ".join(TileSet.PILLS),
         "constexpr u8 kGtSchoolValues[%d] = {%s};" % (len(SCHOOL_VALUES), ", ".join(map(str, SCHOOL_VALUES))),
         "constexpr u8 kGtLpValues[%d] = {%s};" % (len(LP_VALUES), ", ".join(map(str, LP_VALUES))),
         "constexpr u16 kGtPill[%d][5][%d] = {%s};" % (len(TileSet.PILLS), PHASES, ", ".join(
             "{%s}" % ", ".join("{%s}" % ", ".join(ids(("pill", n, c, p)) for p in range(PHASES)) for c in range(1, 6))
             for n in TileSet.PILLS))]
    return L


def mock_state_lines():
    """the state for the host (growthui_host.cpp): the card, its opened cells, the items."""
    c = ST["card"]
    return ["// the check's state: card, opened cells (tree order), ロック解除, scroll, focus box",
            "constexpr int GR_MOCK_CARD = %d, GR_MOCK_OPENED = %d, GR_MOCK_COMBINE = %d;" % (ST["idx"], ST["opened"], ST["combine"]),
            "constexpr u16 kGrMockItems[%d] = {%s};   // SchoolSave.items" % (len(eg.ALL_ITEMS), ", ".join(
                str(ST["items"].get(i, 0)) for i in eg.ALL_ITEMS))]


DATE_TYPES = (1, 2, 3, 4, 5)
TICKET_COUNTS = tuple(sorted({x["value"][1] for c in M for x in eg.tree(c)
                              if x["effect"] == eg.E_REWARD and x["value"][0] == "tickets"}))
CELL_VARIANTS = ([("school", k, v) for k in SCHOOL_KINDS for v in SCHOOL_VALUES] +
                 [("lp", t, v) for t in DATE_TYPES for v in LP_VALUES] +
                 [("voice", 2, 0), ("voice", 3, 0), ("choice", 0, 0), ("key", 2, 0), ("key", 3, 0), ("key", 4, 0)] +
                 [("ticket", n, 0) for n in TICKET_COUNTS])
KIND_NAME = {}
for _c in M:
    KIND_NAME[_c["mc_school_main_kind"]] = _c["mc_school_main_name"]


def variant_cell(var):
    kind, a, v = var
    card = {"mc_school_main_kind": 1, "mc_school_sub_kind": 0, "mc_school_main_name": KIND_NAME[1],
            "mc_school_sub_name": "", "mc_attr_date": 1}
    if kind == "school":
        card.update(mc_school_main_kind=a, mc_school_main_name=KIND_NAME[a])
        return card, dict(effect=eg.E_SCHOOL_POWER, target=6, value=v, lock=0, cost=[])
    if kind == "lp":
        card["mc_attr_date"] = a
        return card, dict(effect=eg.E_DATE_LP, target=0, value=v, lock=0, cost=[])
    if kind == "voice":
        return card, dict(effect=eg.E_VOICE, target=0, value=a, lock=0, cost=[])
    if kind == "choice":
        return card, dict(effect=eg.E_DATE_CHOICE, target=0, value=1, lock=0, cost=[])
    return card, dict(effect=eg.E_REWARD, target=0, value=("key" if kind == "key" else "tickets", a), lock=0, cost=[])


def variant_of(card, cell):
    """the CELL_VARIANTS index of a real cell of `card`."""
    e = cell["effect"]
    if e == eg.E_SCHOOL_POWER:
        k = card["mc_school_main_kind"] if cell["target"] == 6 or not card["mc_school_sub_kind"] else card["mc_school_sub_kind"]
        return CELL_VARIANTS.index(("school", k, cell["value"]))
    if e == eg.E_DATE_LP:
        return CELL_VARIANTS.index(("lp", card["mc_attr_date"], cell["value"]))
    if e == eg.E_VOICE:
        return CELL_VARIANTS.index(("voice", cell["value"], 0))
    if e == eg.E_DATE_CHOICE:
        return CELL_VARIANTS.index(("choice", 0, 0))
    v = cell["value"]
    return CELL_VARIANTS.index(("key" if v[0] == "key" else "ticket", v[1], 0))


def replace_child(pos, child):
    pos.children = []
    gm.graft(pos, child)


CONF_ROWS = 3
ROW_PARTS = (("icon", "IconImage"), ("name", "NameText"), ("before", "ChangesPane/BeforeNumText"),
             ("arrow", "ChangesPane/ArrowText"), ("after", "ChangesPane/AfterNumText"), ("lackbg", "MoreNeedNumPane/Bg"),
             ("more", "MoreNeedNumPane/MoreNeedNumText"))
MORE_FMT = ed.loc("LABEL_CardPowerupMaterialNum_MoreNeedNum", "あと {0} 必要です")
MORE_MAX = 99


def rows_prep(root):
    """the material rows numbered, each with both panes on (the template: every value's node drawn)."""
    numbered(root, "MaterialInfo")
    for _p, n in root.walk():
        if n.name in ("ChangesPane", "MoreNeedNumPane"):
            n.active = True


def row_families(prefix, k):
    p = "MaterialInfo%d/" % k
    groups = {"r%d_%s" % (k, t): [p + s] for t, s in ROW_PARTS}

    def icon(it):
        return lambda lay: set_sprite(lay, p + "IconImage", gm.item_icon(it))

    def name(it):
        return lambda lay: gm.set_text(find(lay, p + "NameText"), eg.item_name(it))

    def act(suffix, on):
        def f(lay):
            find(lay, p + suffix).active = on
        return f
    fams = {"r%d_icon" % k: (prefix + "R%d_ICON" % k, [icon(it) for it in eg.ALL_ITEMS]),
            "r%d_name" % k: (prefix + "R%d_NAME" % k, [name(it) for it in eg.ALL_ITEMS]),
            "r%d_arrow" % k: (prefix + "R%d_ARROW" % k, [act("ChangesPane/ArrowText", True), act("ChangesPane", False)]),
            "r%d_lackbg" % k: (prefix + "R%d_LACKBG" % k, [act("MoreNeedNumPane", False), act("MoreNeedNumPane/Bg", True)]),
            "r%d_more" % k: (prefix + "R%d_MORE" % k, [(lambda lay, n=n: gm.set_text(find(lay, p + "MoreNeedNumPane/MoreNeedNumText"),
                                                                                     MORE_FMT.replace("{0}", str(n))))
                                                      for n in range(1, MORE_MAX + 1)])}
    texts = {"r%d_before" % k: (prefix + "R%d_BEFORE" % k, DIGITS), "r%d_after" % k: (prefix + "R%d_AFTER" % k, DIGITS)}
    return groups, fams, texts


def row_values(prefix, k, item, have, need, v, t):
    """row k's slots: the item's icon and name, before > after or あと n 必要です."""
    i = eg.ALL_ITEMS.index(item)
    v["r%d_icon" % k] = TXT.fam[prefix + "R%d_ICON" % k][1][i]
    v["r%d_name" % k] = TXT.fam[prefix + "R%d_NAME" % k][1][i]
    lack = have < need
    v["r%d_arrow" % k] = TXT.fam[prefix + "R%d_ARROW" % k][1][1 if lack else 0]
    v["r%d_lackbg" % k] = TXT.fam[prefix + "R%d_LACKBG" % k][1][1 if lack else 0]
    if lack:
        v["r%d_more" % k] = TXT.fam[prefix + "R%d_MORE" % k][1][min(MORE_MAX, need - have) - 1]
    else:
        t["r%d_before" % k], t["r%d_after" % k] = str(have), str(have - need)


def ok_families(prefix, pos, label_key, label):
    def btn(kind):
        return lambda lay: replace_child(find(lay, pos), gm.ebutton(kind, ed.loc(label_key, label)))
    return (prefix + "OK", [btn("primary"), btn("disabled")])


def cell_family(prefix, pos_suffix):
    def mk(var):
        def f(lay):
            card, cell = variant_cell(var)
            replace_child(find(lay, pos_suffix), gm.cell_info(card, cell))
        return f
    return (prefix + "CELL", [mk(var) for var in CELL_VARIANTS], True)


def build_confirm(n):
    """成長確認 for a cell costing n items: the dialog over the tree (its dim and window are its stills)."""
    scr = Screen("CONF%d" % n)
    card = ST["card"]
    cell = dict(ST["cells"][1], cost=[(eg.ALL_ITEMS[k], 1) for k in range(n)])
    d, h = gm.confirm_dialog(card, cell, {})
    (lay,), _ = layers_of(gm.popup, np.zeros((BH, BW, 4)), d, h, prep=rows_prep)
    groups = {"cell": ["SingleCellInfoPosition"], "btn_cancel": ["LeftButtonPosition"], "btn_ok": ["RightButtonPosition"]}
    pre = "C%d_" % n
    fams = {"cell": cell_family(pre, "SingleCellInfoPosition"),
            "btn_ok": ok_families(pre, "Footer/RightButtonPosition", "LABEL_CardPowerupDialog_Powerup", "成長させる")}
    texts = {}
    for k in range(n):
        g, f, t = row_families(pre, k)
        groups.update(g)
        fams.update(f)
        texts.update(t)
    cut(scr.bot, lay, 0, 0, groups, fams, texts)
    return scr


def confirm_values(n, card, cell, items, lack):
    pre = "C%d_" % n
    v = {"cell": TXT.fam[pre + "CELL"][1][variant_of(card, cell)], "btn_ok": TXT.fam[pre + "OK"][1][1 if lack else 0]}
    t = {}
    for k, (it, need) in enumerate(cell["cost"]):
        row_values(pre, k, it, items.get(it, 0), need, v, t)
    return v, t


def check_layers(name, png, key, layers, tol=8.0 / 255):
    ref = None if split_draw.part() else approved(png, key)
    if ref is None:
        return 0.0, 0
    cv = np.zeros((TH if key == "top" else BH, TW, 4))
    for side, kw in layers:
        img = side.compose(kw.get("values", {}), kw.get("texts"), kw.get("cells"), kw.get("face"), kw.get("tiles"),
                           kw.get("scroll", 0), kw.get("scroll_max", 0))
        gc.over(cv, img, 0, 0)
    rgb = np.clip(cv[..., :3], 0, 1)
    d = np.abs(np.round(rgb * 255) / 255.0 - ref).max(axis=2)
    bad = int((d > tol).sum())
    print("  %-30s vs %-28s max %5.1f / 255, %d px over %.0f" % (name, png, d.max() * 255, bad, tol * 255))
    if bad and CACHE:
        from PIL import Image
        both = np.concatenate([rgb, ref, np.repeat(np.clip(d * 8, 0, 1)[..., None], 3, 2)], axis=1)
        Image.fromarray((both * 255).astype(np.uint8)).resize((both.shape[1] * 2, both.shape[0] * 2)).save(
            os.path.join(CACHE, "fail_%s.png" % name.replace(" ", "_")))
    return d.max(), bad


def selftest_confirm():
    ts = tileset()
    tree = Screen("TREE")
    build_top(tree, tree.top, ST, ST["opened"], ST["combine"], ST["items"])
    nxt = ST["cells"][ST["opened"]]
    scroll = max(0, nxt["y"] - 2)
    build_tree_bottom(tree, tree.bot, ST, ST["is_open"], ST["combine"], scroll)
    cells, items, opened = ST["cells"], ST["items"], ST["opened"]
    last = cells[opened - 1]
    before = dict(items)
    for i, n in last["cost"]:
        before[i] += n
    prev = {c["box"] for c in cells[:opened - 1]}
    n = len(last["cost"])
    conf = build_confirm(n)
    v, t = confirm_values(n, ST["card"], last, before, False)
    check_layers("2_confirm bottom", "2_confirm.png", "bot",
                 [(tree.bot, dict(tiles=tile_ops(ts, ST["card"], cells, prev, ST["combine"], scroll))),
                  (conf.bot, dict(values=v, texts=t))])
    cant = [c for c in ST["reach"] if not gm.affordable(c, items)]
    c2 = cant[0]
    conf2 = conf if len(c2["cost"]) == n else build_confirm(len(c2["cost"]))
    v, t = confirm_values(len(c2["cost"]), ST["card"], c2, items, True)
    check_layers("2b_confirm_lack bottom", "2b_confirm_lack.png", "bot",
                 [(tree.bot, dict(tiles=tile_ops(ts, ST["card"], cells, ST["is_open"], ST["combine"], scroll))),
                  (conf2.bot, dict(values=v, texts=t))])


def thumb_family(prefix, node_suffix):
    """a card's thumbnail in a node (CardSellNode / CardPowerupNode Image0): one sprite per card."""
    def mk(i):
        def f(lay):
            n = find(lay, node_suffix)
            ref = gm.thumb_ref(i)
            n.image["sprite_ref"] = ref
            n.image["sprite"] = ref[1]
        f.card = i
        return f
    return (prefix, [mk(i) for i in range(len(M))])


def text_family(prefix, suffix, strings):
    return (prefix, [(lambda lay, s=s: gm.set_text(find(lay, suffix), s)) for s in strings])


def active_family(prefix, suffix, states):
    """states: [{relative suffix: active}] per variant."""
    def mk(st):
        def f(lay):
            for k, on in st.items():
                find(lay, suffix + k).active = on
        return f
    return (prefix, [mk(st) for st in states])


def sprite_family(prefix, suffix, names):
    return (prefix, [(lambda lay, nm=nm: set_sprite(lay, suffix, nm)) for nm in names])


def tap_area(lay, *sfx):
    """the px rect around the nodes at the path suffixes."""
    boxes = [lay.r1.node_px[id(find(lay, s))] for s in sfx]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    x0, y0 = int(math.floor(x0)), int(math.floor(y0))
    return x0, y0, int(math.ceil(x1)) - x0, int(math.ceil(y1)) - y0


def dialog(key, d, h, groups, fams, texts=None, prep=None, no_header_bg=False, areas=None):
    """a ContentSizeSetPopUp dialog as a bottom-screen draw list over its screen."""
    scr = Screen(key)
    (lay,), _ = layers_of(gm.popup, np.zeros((BH, BW, 4)), d, h, no_header_bg=no_header_bg, prep=prep)
    cut(scr.bot, lay, 0, 0, groups, fams, texts or {})
    for name, sfx in (areas or {}).items():
        scr.rects["hit_" + name] = tap_area(lay, *([sfx] if isinstance(sfx, str) else sfx))
    return scr


ICON_VARIANTS = TileSet.BUTTONS[3:]


def icon_variant_cell(name):
    """(card, cell) of a cell whose button is `name` (TileSet.BUTTONS)."""
    if name.startswith("lp"):
        return variant_cell(("lp", int(name[2:]), LP_VALUES[0]))
    if name.startswith("school"):
        return variant_cell(("school", int(name[6:]), SCHOOL_VALUES[0]))
    if name.startswith("voice"):
        return variant_cell(("voice", int(name[5:]), 0))
    if name == "choice":
        return variant_cell(("choice", 0, 0))
    if name == "ticket":
        return variant_cell(("ticket", TICKET_COUNTS[-1], 0))
    return variant_cell(("key", int(name[-1]), 0))


def build_unlock():
    card, cells = ST["card"], ST["cells"]
    locked = next(c for c in cells if c["lock"] > ST["combine"])
    d, h = gm.unlock_dialog(card, locked, ST["combine"])

    def cell_img(name, lock):
        def f(lay):
            cd, c = icon_variant_cell(name)
            c = dict(c, lock=lock)
            dd, _h = gm.unlock_dialog(cd, c, 0)
            replace_child(find(lay, "Content/CellImagePosition"), dd.find("Content/CellImagePosition").children[0])
        return f
    msg = ed.loc("LABEL_CardPowerupUnlockDialog_MessageFormat", "{0}")
    rest = ed.loc("LABEL_CardPowerupUnlockDialog_RestCountFormat", "{0}")
    groups = {"cell": ["Content/CellImagePosition"], "msg": ["MessageTextPane/Message"], "rest": ["GameObject/ValueText"],
              "btn_cancel": ["LeftButtonPosition"], "btn_combine": ["RightButtonPosition"]}
    fams = {"cell": ("UL_CELL", [cell_img(nm, lk) for nm in ICON_VARIANTS for lk in range(1, 5)], True),
            "msg": text_family("UL_MSG", "MessageTextPane/Message", [msg.replace("{0}", str(k)) for k in range(1, 5)]),
            "rest": text_family("UL_REST", "GameObject/ValueText", [rest.replace("{0}", str(k)) for k in range(1, 5)])}
    return dialog("UNLOCK", d, h, groups, fams), locked


def unlock_values(card, cell, combine):
    girl = eg.girl_of(card)
    vi = ICON_VARIANTS.index(button_name(card, cell, girl))
    return {"cell": TXT.fam["UL_CELL"][1][vi * 4 + cell["lock"] - 1], "msg": TXT.fam["UL_MSG"][1][cell["lock"] - 1],
            "rest": TXT.fam["UL_REST"][1][cell["lock"] - combine - 1]}


VOICE_CARDS = [i for i, c in enumerate(CARDS) if len(c["voices"]) >= 3]
POWER_MAX = max(eg.DATE_MAX.values())


def voice_header(i, k):
    return ed.loc("LABEL_CardPowerup_VoiceInfo_HeaderFormat%d" % k, "{0}").replace("{0}", "[ %s ] " % CARDS[i]["title"])


def build_results():
    card, cells = ST["card"], ST["cells"]
    out = {}
    cv = next(c for c in cells if c["effect"] == eg.E_VOICE)
    d, h = gm.result_dialog(ST, cv)
    vp = "VoiceInfoPosition/VoiceInfo/"
    groups = {"header": [vp + "HeaderBg/HeaderText"], "btn_ok": ["CenterButtonPosition"]}
    fams = {"header": text_family("RV_HEADER", vp + "HeaderBg/HeaderText", [voice_header(i, k) for i in VOICE_CARDS for k in (2, 3)])}
    out["voice"] = dialog("RES_VOICE", d, h, groups, fams, no_header_bg=True)
    out["voice"].bot.line(*gm.voice_box(ST, cv))
    cc = next(c for c in cells if c["effect"] == eg.E_DATE_CHOICE)
    d, h = gm.result_dialog(ST, cc)
    dp = "DateCommandInfoPosition/DateCommandInfo/"
    types = [ed.loc("LABEL_DateCommand_" + n, "") for n in ("Hearing", "Talk", "Gazing", "Skinship", "Finish")]
    groups = {"icon": [dp + "CommandNameBg/CommandIcon"], "type": [dp + "CommandNameBg/CommandNameText"],
              "sub": [dp + "SubCommandText"], "lp": [dp + "LovepointPane/LovepointText"], "btn_ok": ["CenterButtonPosition"]}
    fams = {"icon": sprite_family("RC_ICON", dp + "CommandNameBg/CommandIcon", ["icon_syousai_date_" + n for n in gm.DATE_ICON]),
            "type": text_family("RC_TYPE", dp + "CommandNameBg/CommandNameText", types),
            "sub": text_family("RC_SUB", dp + "SubCommandText", [c["cmd"] for c in CARDS]),
            "lp": text_family("RC_LP", dp + "LovepointPane/LovepointText", ["＋%d" % n for n in range(POWER_MAX + 1)])}
    out["choice"] = dialog("RES_CHOICE", d, h, groups, fams, no_header_bg=True)
    ci = next(c for c in cells if c["effect"] == eg.E_REWARD)
    d, h = gm.result_dialog(ST, ci)
    items = [eg.ITEM_KEY[r] for r in (2, 3, 4)] + [0]
    icons = [gm.item_icon(it) for it in items[:-1]] + [gm.TICKET_ICON]
    names = [eg.item_name(it) for it in items[:-1]] + [ed.loc("LABEL_ItemName_CostumeTicket", "ファッションチケット")]
    fmt = ed.loc("LABEL_CardPowerupResultDialog_GetItem_MessageFormat", "<color=#32c1db>{0}</color>を獲得しました。")
    groups = {"img": ["ItemPane/ItemImage"], "msg": ["ItemPane/MessageText"],
              "name": ["ItemInfoPosition/ItemInfo/ItemNameText"], "num": ["ItemInfoPosition/ItemInfo/NumText"],
              "btn_ok": ["CenterButtonPosition"]}
    fams = {"img": sprite_family("RI_IMG", "ItemPane/ItemImage", icons),
            "msg": text_family("RI_MSG", "ItemPane/MessageText", [fmt.replace("{0}", n) for n in names]),
            "name": text_family("RI_NAME", "ItemInfoPosition/ItemInfo/ItemNameText", names),
            "num": text_family("RI_NUM", "ItemInfoPosition/ItemInfo/NumText", [str(n) for n in range(1, TICKET_COUNTS[-1] + 1)])}
    out["item"] = dialog("RES_ITEM", d, h, groups, fams, no_header_bg=True)
    return out, (cv, cc, ci), items


def result_values(kind, idx, cell, items):
    if kind == "voice":
        j = VOICE_CARDS.index(idx) * 2 + (cell["value"] - 2)
        return {"header": TXT.fam["RV_HEADER"][1][j], LINE: CARDS[idx]["voices"][cell["value"] - 1][1]}, {}
    if kind == "choice":
        c = M[idx]
        k = ST["cells"].index(cell) + 1
        lp = sum(x["value"] for x in ST["cells"][:k] if x["effect"] == eg.E_DATE_LP)
        return ({"icon": TXT.fam["RC_ICON"][1][c["mc_attr_date"] - 1], "type": TXT.fam["RC_TYPE"][1][c["mc_attr_date"] - 1],
                 "sub": TXT.fam["RC_SUB"][1][idx], "lp": TXT.fam["RC_LP"][1][eg.card_power(c, k, lp)]}, {})
    v = cell["value"]
    j, n = (items.index(eg.ITEM_KEY[v[1]]), 1) if v[0] == "key" else (len(items) - 1, v[1])
    return {"img": TXT.fam["RI_IMG"][1][j], "msg": TXT.fam["RI_MSG"][1][j], "name": TXT.fam["RI_NAME"][1][j],
            "num": TXT.fam["RI_NUM"][1][n - 1]}, {}


KEYS = [eg.ITEM_KEY[r] for r in (2, 3, 4)]
COUNT_MAX = 99


def build_combine():
    st = ST
    out = {}
    d, h = gm.combine_dialog(st, 1, True)
    sn = "CombineItemPane/Viewport/Content/Node0/"
    groups = {"count": ["Num/selectcount_text"], "card": ["TargetInfo/Card"], "locks": ["Lock/CompositionCount"],
              "thumb": [sn + "Image0"], "mask": [sn + "NotSelectableMask"], "stock": [sn + "StockRoot"],
              "chosen": [sn + "SelectedFrame", sn + "CheckMark"], "btn_reset": ["ResetButtonPosition"],
              "btn_cancel": ["LeftButtonPosition"], "btn_ok": ["RightButtonPosition"],
              "btn_tabkey": ["CombineTab/Toggle2"]}

    def locks(k):
        def f(lay):
            cc = find(lay, "Lock/CompositionCount")
            for j, ic in enumerate(cc.children):
                ic.find("UnlockedImage").active = j < k
                ic.find("LockedImage").active = j >= k
        return f

    def stock(n):
        def f(lay):
            find(lay, sn + "StockRoot").active = n > 0
            gm.set_text(find(lay, sn + "StockRoot/StockText"), ed.loc("LABEL_CardSell_Stock", "×{0}").replace("{0}", str(n)))
        return f
    cnt = ed.loc("LABEL_COMBINEDIALOG_STOCK_NUM", "{0}")
    fams = {"count": text_family("CB_COUNT", "Num/selectcount_text", [cnt.replace("{0}", str(n)) for n in range(COUNT_MAX + 1)]),
            "card": thumb_family("CB_CARD", "TargetInfo/Card/CardPowerupNode/Node0/Image0"),
            "locks": ("CB_LOCKS", [locks(k) for k in range(5)], True),
            "thumb": thumb_family("CB_THUMB", sn + "Image0"),
            "mask": active_family("CB_MASK", sn, [{"NotSelectableMask": False}, {"NotSelectableMask": True}]),
            "stock": ("CB_STOCK", [stock(n) for n in range(COUNT_MAX + 1)]),
            "chosen": active_family("CB_CHOSEN", sn, [{"SelectedFrame": False, "CheckMark": False},
                                                      {"SelectedFrame": True, "CheckMark": True}]),
            "btn_ok": ok_families("CB_", "Footer/RightButtonPosition", "LABEL_COMBINEDIALOG_CONFIRM", "確認する")}

    def prep_card(root):
        for _p, x in root.walk():
            if x.name in ("SelectedFrame", "CheckMark", "NotSelectableMask", "StockRoot"):
                x.active = True
    out["card"] = dialog("COMB_CARD", d, h, groups, fams, prep=prep_card,
                         areas={"list": "CombineItemPane/Viewport", "tabkey": "CombineTab/Toggle2"})
    key = eg.ITEM_KEY[st["card"]["mc_rarity"]]
    d, h = gm.combine_dialog(st, 1, False, key=key, key_owned=1, key_sel=1)
    kn = "CombineItemPane/Viewport/Content/CombineItemNode/"
    groups = {"count": ["Num/selectcount_text"], "card": ["TargetInfo/Card"], "locks": ["Lock/CompositionCount"],
              "kicon": [kn + "ThumbnailPosition"], "kname": [kn + "ItemName"], "own": [kn + "OwnNum/Num"],
              "use": [kn + "UnlockNum/Num"], "btn_minus": [kn + "MinusPosition"], "btn_plus": [kn + "PlusPosition"],
              "btn_reset": ["ResetButtonPosition"], "btn_cancel": ["LeftButtonPosition"], "btn_ok": ["RightButtonPosition"],
              "btn_tabcard": ["CombineTab/Toggle1"]}
    fams2 = {"count": ("CB_COUNT", None), "card": ("CB_CARD", None), "locks": ("CB_LOCKS", None),
             "kicon": sprite_family("CK_ICON", kn + "ThumbnailPosition/CardIconNord/Icon", [gm.item_icon(k) for k in KEYS]),
             "kname": text_family("CK_NAME", kn + "ItemName", [eg.item_name(k) for k in KEYS]),
             "own": text_family("CK_OWN", kn + "OwnNum/Num", [str(n) for n in range(COUNT_MAX + 1)]),
             "use": text_family("CK_USE", kn + "UnlockNum/Num", [str(n) for n in range(5)]),
             "btn_ok": ("CB_OK", None)}
    out["key"] = dialog("COMB_KEY", d, h, groups, fams2, areas={"tabcard": "CombineTab/Toggle1"})
    return out, key


def build_check():
    st = ST
    out = {}
    d, h = gm.combine_check(st, 1)
    sn = "Root/Node0/"
    groups = {"thumb": [sn + "Image0"], "stock": [sn + "StockRoot"], "before": ["CombineResult/ConfirmElemnts/AmountBefor"],
              "after": ["CombineResult/ConfirmElemnts/AmountAfter"], "btn_close": ["ClosePosition"],
              "btn_ok": ["DecidePosition"]}

    def stock(n):
        return lambda lay: gm.set_text(find(lay, sn + "StockRoot/StockText"), ed.loc("LABEL_CardSell_Stock", "×{0}").replace("{0}", str(n)))
    after = lambda n: "<color=#%s>%d</color>" % (gm.GREEN, n)
    fams = {"thumb": thumb_family("CC_THUMB", sn + "Image0"), "stock": ("CC_STOCK", [stock(n) for n in range(1, 5)]),
            "before": text_family("CC_BEFORE", "CombineResult/ConfirmElemnts/AmountBefor", [str(n) for n in range(5)]),
            "after": text_family("CC_AFTER", "CombineResult/ConfirmElemnts/AmountAfter", [after(n) for n in range(5)])}
    out["card"] = dialog("CHECK_CARD", d, h, groups, fams)
    key = eg.ITEM_KEY[st["card"]["mc_rarity"]]
    d, h = gm.combine_check(st, 1, key=key, key_owned=1)
    un = "ItemRoot/CombineUseItemNode/"
    red = lambda n: "<color=#%s>%d</color>" % (gm.RED, n)
    groups = {"kicon": [un + "Icon"], "kname": [un + "MaterialName"], "kbefore": [un + "ConfirmElemnts/AmountBefor"],
              "kafter": [un + "ConfirmElemnts/AmountAfter"], "before": ["CombineResult/ConfirmElemnts/AmountBefor"],
              "after": ["CombineResult/ConfirmElemnts/AmountAfter"], "btn_close": ["ClosePosition"], "btn_ok": ["DecidePosition"]}
    fams = {"kicon": sprite_family("CD_ICON", un + "Icon", [gm.item_icon(k) for k in KEYS]),
            "kname": text_family("CD_NAME", un + "MaterialName", [eg.item_name(k) for k in KEYS]),
            "kbefore": text_family("CD_KBEFORE", un + "ConfirmElemnts/AmountBefor", [str(n) for n in range(1, COUNT_MAX + 1)]),
            "kafter": text_family("CD_KAFTER", un + "ConfirmElemnts/AmountAfter", [red(n) for n in range(COUNT_MAX)]),
            "before": ("CC_BEFORE", None), "after": ("CC_AFTER", None)}
    out["key"] = dialog("CHECK_KEY", d, h, groups, fams)
    return out


def build_combine_result():
    """CardCombineResultDialog over the dimmed tree: its own window (no ContentSizeSetPopUp)."""
    scr = Screen("COMB_RES")
    st1 = dict(ST, combine=ST["combine"] + 1)
    with Capture() as cap:
        gm.combine_result(np.zeros((BH, BW, 4)), 1, 1)
    root, units, k = cap.calls[0]
    lay = Layers(root, units, k["scale"], k["ss"], k["min_px"], k["plate_fixed"])
    scr.bot.dim(0.5)
    fmt = ed.loc("LABEL_COMBINE_RESULT_DIALOG_MESSAGE_FORMAT", "{0}")
    only = ed.loc("LABEL_COMBINE_RESULT_DIALOG_COMBINE_ONLY_MESSAGE", "{0}").replace("{0}", "1")
    tot = ed.loc("LABEL_COMBINE_RESULT_DIALOG_TOTAL_COMBINE_FORMAT", "{0}")
    groups = {"msg": ["Message"], "total": ["ValueText"], "btn_close": ["CardIntensify_WindowEffect01/Button"]}
    fams = {"msg": text_family("CR_MSG", "Message", [only] + [fmt.replace("{0}", str(n)) for n in range(1, 61)]),
            "total": text_family("CR_TOTAL", "ValueText", [tot.replace("{0}", str(n)) for n in range(1, 5)])}
    cut(scr.bot, lay, 0, 0, groups, fams)
    return scr


def tree_base():
    """the tree screen's bottom draw list (its stills do not depend on the state) and the tile set."""
    ts = tileset()
    tree = Screen("TREE")
    nxt = ST["cells"][ST["opened"]]
    build_tree_bottom(tree, tree.bot, ST, ST["is_open"], ST["combine"], max(0, nxt["y"] - 2))
    return tree, ts


def tiles_at(ts, is_open, combine, scroll):
    return tile_ops(ts, ST["card"], ST["cells"], is_open, combine, scroll)


def selftest_dialogs():
    tree, ts = tree_base()
    cells, combine, is_open = ST["cells"], ST["combine"], ST["is_open"]
    card = ST["card"]
    lock_row = next(c["y"] for c in cells if c["lock"] > combine)
    ul, locked = build_unlock()
    check_layers("2c_unlock bottom", "2c_unlock.png", "bot",
                 [(tree.bot, dict(tiles=tiles_at(ts, is_open, combine, max(0, lock_row - 2)))),
                  (ul.bot, dict(values=unlock_values(card, locked, combine)))])
    res, (cv, cc, ci), items = build_results()
    for kind, cell, png in (("voice", cv, "3_result_voice.png"), ("choice", cc, "3b_result_choice.png"),
                            ("item", ci, "3c_result_item.png")):
        k = cells.index(cell)
        op = {c["box"] for c in cells[:k + 1]}
        v, t = result_values(kind, ST["idx"], cell, items)
        check_layers(png[:-4] + " bottom", png, "bot",
                     [(tree.bot, dict(tiles=tiles_at(ts, op, max(combine, cell["lock"]), max(0, cell["y"] - 2)))),
                      (res[kind].bot, dict(values=v, texts=t))])
    tl = tiles_at(ts, is_open, combine, max(0, lock_row - 2))
    comb, key = build_combine()
    i = ST["idx"]
    vc = {"count": TXT.fam["CB_COUNT"][1][1], "card": TXT.fam["CB_CARD"][1][i], "locks": TXT.fam["CB_LOCKS"][1][combine],
          "thumb": TXT.fam["CB_THUMB"][1][i], "mask": TXT.fam["CB_MASK"][1][0], "stock": TXT.fam["CB_STOCK"][1][1],
          "chosen": TXT.fam["CB_CHOSEN"][1][1], "btn_ok": TXT.fam["CB_OK"][1][0]}
    check_layers("8_combine_card bottom", "8_combine_card.png", "bot", [(tree.bot, dict(tiles=tl)), (comb["card"].bot, dict(values=vc))])
    kk = KEYS.index(key)
    vk = {"count": TXT.fam["CB_COUNT"][1][1], "card": TXT.fam["CB_CARD"][1][i], "locks": TXT.fam["CB_LOCKS"][1][combine],
          "kicon": TXT.fam["CK_ICON"][1][kk], "kname": TXT.fam["CK_NAME"][1][kk], "own": TXT.fam["CK_OWN"][1][1],
          "use": TXT.fam["CK_USE"][1][1], "btn_ok": TXT.fam["CB_OK"][1][0]}
    check_layers("8b_combine_key bottom", "8b_combine_key.png", "bot", [(tree.bot, dict(tiles=tl)), (comb["key"].bot, dict(values=vk))])
    chk = build_check()
    v = {"thumb": TXT.fam["CC_THUMB"][1][i], "stock": TXT.fam["CC_STOCK"][1][0], "before": TXT.fam["CC_BEFORE"][1][combine],
         "after": TXT.fam["CC_AFTER"][1][combine + 1]}
    check_layers("8c_combine_check bottom", "8c_combine_check.png", "bot", [(tree.bot, dict(tiles=tl)), (chk["card"].bot, dict(values=v))])
    v = {"kicon": TXT.fam["CD_ICON"][1][kk], "kname": TXT.fam["CD_NAME"][1][kk], "kbefore": TXT.fam["CD_KBEFORE"][1][0],
         "kafter": TXT.fam["CD_KAFTER"][1][0], "before": TXT.fam["CC_BEFORE"][1][combine], "after": TXT.fam["CC_AFTER"][1][combine + 1]}
    check_layers("8d_combine_check_key bottom", "8d_combine_check_key.png", "bot", [(tree.bot, dict(tiles=tl)), (chk["key"].bot, dict(values=v))])
    cr = build_combine_result()
    newly = sum(1 for c in cells if c["lock"] == combine + 1)
    v = {"msg": TXT.fam["CR_MSG"][1][newly], "total": TXT.fam["CR_TOTAL"][1][combine]}
    check_layers("8e_combine_result bottom", "8e_combine_result.png", "bot",
                 [(tree.bot, dict(tiles=tiles_at(ts, is_open, combine + 1, max(0, lock_row - 2)))), (cr.bot, dict(values=v))])


def slot_table(scr, names):
    """the slot ids of names in scr (0xff: absent), as a C initializer."""
    return "{%s}" % ", ".join(str(scr.slots.index(n)) if n in scr.slots else "0xff" for n in names)


def fam_ptr(name):
    return "kGx_%s" % name if name in TXT.fam else "GrFam{}"


def main_dialogs():
    tree, ts = tree_base()
    cells, combine, is_open, items = ST["cells"], ST["combine"], ST["is_open"], ST["items"]
    card = ST["card"]
    scroll = max(0, ST["cells"][ST["opened"]]["y"] - 2)
    lines = []
    confs = [build_confirm(n) for n in range(1, CONF_ROWS + 1)]
    for scr in confs:
        SCREENS.append(scr)
    last = cells[ST["opened"] - 1]
    before = dict(items)
    for i, n in last["cost"]:
        before[i] += n
    v, t = confirm_values(len(last["cost"]), card, last, before, False)
    check_layers("2_confirm", "2_confirm.png", "bot",
                 [(tree.bot, dict(tiles=tiles_at(ts, {c["box"] for c in cells[:ST["opened"] - 1]}, combine, scroll))),
                  (confs[len(last["cost"]) - 1].bot, dict(values=v, texts=t))])
    c2 = [c for c in ST["reach"] if not gm.affordable(c, items)][0]
    v, t = confirm_values(len(c2["cost"]), card, c2, items, True)
    check_layers("2b_confirm_lack", "2b_confirm_lack.png", "bot",
                 [(tree.bot, dict(tiles=tiles_at(ts, is_open, combine, scroll))),
                  (confs[len(c2["cost"]) - 1].bot, dict(values=v, texts=t))])
    parts = [p for p, _s in ROW_PARTS]
    lines.append("// 成長確認 with n cost rows (CONF1..3): slot ids; per row %s" % " ".join(parts))
    lines.append("struct GrConfSlots { u8 cell, ok, row[3][%d]; GrFam cellFam, okFam, rowFam[3][%d]; u8 style[3][2]; };"
                 % (len(parts), len(parts)))
    rows = []
    for n, scr in enumerate(confs, 1):
        pre = "C%d_" % n
        r = ", ".join(slot_table(scr, ["r%d_%s" % (k, p) for p in parts]) for k in range(3))
        f = ", ".join("{%s}" % ", ".join(fam_ptr(pre + "R%d_%s" % (k, p.upper())) for p in parts) for k in range(3))
        st = ", ".join("{%s, %s}" % tuple(str(STYLES.index(next(x for x in STYLES if x[0] == pre + "R%d_%s" % (k, w)))) if
                                          any(x[0] == pre + "R%d_%s" % (k, w) for x in STYLES) else "0xff" for w in ("BEFORE", "AFTER"))
                       for k in range(3))
        rows.append("{%d, %d, {%s}, kGx_%sCELL, kGx_%sOK, {%s}, {%s}}" % (scr.slots.index("cell"), scr.slots.index("btn_ok"), r,
                                                                          pre, pre, f, st))
    lines.append("constexpr GrConfSlots kGrConf[3] = {%s};" % ", ".join(rows))
    lines.append("// CELL_VARIANTS: school kind x value (kGtSchoolValues), love points by date type x value (kGtLpValues), then")
    lines.append("// voice2, voice3, choice, key2..4, ticket x2, x3 (TICKET_COUNTS)")
    ul, locked = build_unlock()
    SCREENS.append(ul)
    lock_row = next(c["y"] for c in cells if c["lock"] > combine)
    check_layers("2c_unlock", "2c_unlock.png", "bot",
                 [(tree.bot, dict(tiles=tiles_at(ts, is_open, combine, max(0, lock_row - 2)))),
                  (ul.bot, dict(values=unlock_values(card, locked, combine)))])
    res, (cv, cc, ci), ritems = build_results()
    for kind, cell, png in (("voice", cv, "3_result_voice.png"), ("choice", cc, "3b_result_choice.png"),
                            ("item", ci, "3c_result_item.png")):
        SCREENS.append(res[kind])
        k = cells.index(cell)
        v, t = result_values(kind, ST["idx"], cell, ritems)
        check_layers(png[:-4], png, "bot",
                     [(tree.bot, dict(tiles=tiles_at(ts, {c["box"] for c in cells[:k + 1]}, max(combine, cell["lock"]),
                                                     max(0, cell["y"] - 2)))), (res[kind].bot, dict(values=v, texts=t))])
    lines.append("constexpr u8 kGrVoiceCard[%d] = {%s};   // RV_HEADER: the card's place (x2 voices), 0xff none" % (
        len(M), ", ".join(str(VOICE_CARDS.index(i)) if i in VOICE_CARDS else "0xff" for i in range(len(M)))))
    lines.append("constexpr u16 kGrResultItems[%d] = {%s};   // RI_*: the item ids; the last (0) = ファッションチケット" % (
        len(ritems), ", ".join(map(str, ritems))))
    lines.append("constexpr u8 kGrTicketCounts[%d] = {%s};   // the tree's ticket cells' counts (CELL_VARIANTS order)" % (
        len(TICKET_COUNTS), ", ".join(map(str, TICKET_COUNTS))))
    comb, key = build_combine()
    chk = build_check()
    cr = build_combine_result()
    for scr in (comb["card"], comb["key"], chk["card"], chk["key"], cr):
        SCREENS.append(scr)
    lines.append("constexpr int GR_COUNT_MAX = %d, GR_MORE_MAX = %d, GR_POWER_MAX = %d;" % (COUNT_MAX, MORE_MAX, POWER_MAX))
    MOCK_LINES.extend(lines)


def main():
    import time
    t0 = time.time()
    ts = tileset()
    scr = Screen("TREE")
    build_top(scr, scr.top, ST, ST["opened"], ST["combine"], ST["items"])
    nxt = ST["cells"][ST["opened"]]
    scroll = max(0, nxt["y"] - 2)
    build_tree_bottom(scr, scr.bot, ST, ST["is_open"], ST["combine"], scroll)
    v, t, c = top_values("TOP_", ST, ST["idx"], ST["opened"], ST["combine"], ST["items"])
    check("1_tree top", scr.top, "1_tree.png", v, t, c, gm.card_face(ST["idx"]), tol=8.0 / 255)
    tiles = tile_ops(ts, ST["card"], ST["cells"], ST["is_open"], ST["combine"], scroll)
    check("1_tree bottom", scr.bot, "1_tree.png", tiles=tiles, tol=8.0 / 255)
    SCREENS.append(scr)
    scr.consts += tile_tables(ts)
    scr.consts.append("constexpr u8 kGrSchoolKinds[%d] = {%s};   // TOP_MAINICON / SUBICON order" % (
        len(SCHOOL_KINDS), ", ".join(map(str, SCHOOL_KINDS))))
    scr.consts.append("constexpr u8 kGrLevelMax[3] = {%s};   // TOP_LEVEL: per max level its levels 1..max" % ", ".join(map(str, LEVEL_MAX)))
    fmt = ed.loc("LABEL_CardSkillTreeDialog_SchoolCommand_Bonus", "＋{0}%").replace("%", "%%").replace("{0}", "%d")
    scr.consts.append("constexpr const char *GR_BONUS_FMT = \"%s\";   // LABEL_CardSkillTreeDialog_SchoolCommand_Bonus" % fmt)
    MOCK_LINES.extend(mock_state_lines())
    main_dialogs()
    main_items()
    main_rewards()
    main_key_exchange()
    main_itemlist()
    print("drawn in %.0f s" % (time.time() - t0))
    split_draw.end()
    if split_draw.part():
        return
    write_all()
    print("done in %.0f s" % (time.time() - t0))


MAT_ITEMS = ([eg.item_id(t, a) for a in range(1, 6) for t in range(1, 5)] + [eg.ITEM_ENCYCLOPEDIA] +
             sorted(eg.ITEM_KAKERA.values()))


def build_mats():
    scr = Screen("MATS")
    d, h, lst = gm.materials_parts(ST["items"])
    (lay,), _ = layers_of(gm.popup, np.zeros((BH, BW, 4)), d, h)
    cut(scr.bot, lay, 0, 0, {"btn_close": ["CenterButtonPosition"]})
    view = gm.materials_view(d, h)
    x, y, w, vh = view
    with Capture() as cap:
        gm.materials_list(lst)
    root, units, k = cap.calls[-1]
    numbered(root, "MaterialItemNode")
    llay = Layers(root, units, k["scale"], k["ss"], k["min_px"], k["plate_fixed"])
    groups, texts = {}, {}
    for j in range(len(MAT_ITEMS)):
        groups["n%d" % j] = ["MaterialItemNode%d/NumberText" % j]
        texts["n%d" % j] = ("MT_N%d" % j, DIGITS + "×")
    keys = set(k for tag, kk in llay.tagged(groups) if tag is None for k in kk)
    img, sx, sy = crop(llay.render(keys))
    scr.bot.scroll((x, y, x + w, y + vh))
    scr.bot.still(img, sx + x, sy + y)
    cut(scr.bot, llay, x, y, groups, {}, texts, stills=False)
    scr.bot.scroll_end()
    list_h = llay.H
    scr.view, scr.list_h = view, list_h
    track, handle = gm.materials_bar(view, list_h, 0)
    scr.bot.bar(track[0], track[1], track[2], handle[0], handle[1], handle[2])
    rects = []
    for j in range(len(MAT_ITEMS)):
        x0, y0, x1, y1 = llay.r1.node_px[id(find(llay, "MaterialItemNode%d" % j))]
        rects.append("{%d, %d, %d, %d}" % (int(round(x0)), int(round(y0)), int(round(x1 - x0)), int(round(y1 - y0))))
    scr.consts += [
        "constexpr int GR_MATS_VIEW[4] = {%d, %d, %d, %d};   // the list's visible area (x0, y0, x1, y1)" % (x, y, x + w, y + vh),
        "constexpr int GR_MATS_LIST_H = %d, GR_MATS_GROUPS = %d, GR_MATS_PITCH100 = %d;   // the list, its groups' pitch"
        % (list_h, 7, int(round(gm.MATS_PITCH * S * 100))),
        "constexpr UiRect kGrMatsItem[%d] = {%s};   // the items in the list's px (scroll 0)" % (len(MAT_ITEMS), ", ".join(rects))]
    return scr


def mats_values(items):
    num = ed.loc("LABEL_CardPowerupMaterialNumDialog_Num", "×{0}")
    return {}, {"n%d" % j: num.replace("{0}", str(items.get(it, 0))) for j, it in enumerate(MAT_ITEMS)}


EXCH_SRC = [it for it in eg.ALL_ITEMS if eg.exchange_of(it)]


def build_exchange():
    out = {}
    src = EXCH_SRC[0]
    n, dst = eg.exchange_of(src)
    d, h = gm.exchange_confirm(src, dst, n, 9, 0)
    fmt = ed.loc("LABEL_ItemList_ConfirmDialog_Exchange_MessageFormat", "{0} {1} {2}")

    def prep(root):
        numbered(root, "ChangesPane")
    msgs = [fmt.replace("{0}", eg.item_name(s)).replace("{1}", str(eg.exchange_of(s)[0]))
            .replace("{2}", eg.item_name(eg.exchange_of(s)[1])).replace("\r\n", "\n") for s in EXCH_SRC]
    ch = "Background/Changes/"
    groups = {"icon": ["IconPane"], "msg": ["TwoLineMessagePane/Message"], "name0": ["ChangesPane0/Background/ItemName"],
              "b0": ["ChangesPane0/" + ch + "BeforeValue"], "a0": ["ChangesPane0/" + ch + "AfterValue"],
              "name1": ["ChangesPane1/Background/ItemName"], "b1": ["ChangesPane1/" + ch + "BeforeValue"],
              "a1": ["ChangesPane1/" + ch + "AfterValue"], "btn_cancel": ["LeftButtonPosition"],
              "btn_ok": ["RightButtonPosition"]}
    fams = {"icon": sprite_family("EX_ICON", "IconPane/IconImage", [gm.item_icon(s) for s in EXCH_SRC]),
            "msg": text_family("EX_MSG", "TwoLineMessagePane/Message", msgs),
            "name0": text_family("EX_NAME0", "ChangesPane0/Background/ItemName", [eg.item_name(s) for s in EXCH_SRC]),
            "name1": text_family("EX_NAME1", "ChangesPane1/Background/ItemName",
                                 [eg.item_name(eg.exchange_of(s)[1]) for s in EXCH_SRC])}
    texts = {"b0": ("EX_B0", DIGITS), "a0": ("EX_A0", DIGITS), "b1": ("EX_B1", DIGITS), "a1": ("EX_A1", DIGITS)}
    out["confirm"] = dialog("EXCH", d, h, groups, fams, texts, prep=prep)
    d, h = gm.exchange_result(src, dst, 1)
    rfmt = ed.loc("LABEL_ItemList_Exchange_MessageFormat", "{0} {1}")
    groups = {"icon": ["IconPane"], "msg": ["TwoLineMessagePane/Message"], "name": ["ChangesPane/Background/ItemName"],
              "b": ["ChangesPane/" + ch + "BeforeValue"], "a": ["ChangesPane/" + ch + "AfterValue"],
              "btn_close": ["ButtonPosition"]}
    fams = {"icon": sprite_family("XR_ICON", "IconPane/IconImage", [gm.item_icon(eg.exchange_of(s)[1]) for s in EXCH_SRC]),
            "msg": text_family("XR_MSG", "TwoLineMessagePane/Message",
                               [rfmt.replace("{0}", eg.item_name(s)).replace("{1}", eg.item_name(eg.exchange_of(s)[1]))
                                .replace("\r\n", "\n") for s in EXCH_SRC]),
            "name": text_family("XR_NAME", "ChangesPane/Background/ItemName", [eg.item_name(eg.exchange_of(s)[1]) for s in EXCH_SRC])}
    out["result"] = dialog("EXCH_RES", d, h, groups, fams, {"b": ("XR_B", DIGITS), "a": ("XR_A", DIGITS)})
    return out


def exchange_values(src, items, done):
    j = EXCH_SRC.index(src)
    n, dst = eg.exchange_of(src)
    if not done:
        return ({"icon": TXT.fam["EX_ICON"][1][j], "msg": TXT.fam["EX_MSG"][1][j], "name0": TXT.fam["EX_NAME0"][1][j],
                 "name1": TXT.fam["EX_NAME1"][1][j]},
                {"b0": str(items.get(src, 0)), "a0": str(items.get(src, 0) - n), "b1": str(items.get(dst, 0)),
                 "a1": str(items.get(dst, 0) + 1)})
    return ({"icon": TXT.fam["XR_ICON"][1][j], "msg": TXT.fam["XR_MSG"][1][j], "name": TXT.fam["XR_NAME"][1][j]},
            {"b": str(items.get(dst, 0) - 1), "a": str(items.get(dst, 0))})


SELL_PAGE = 10
SELL3_UP = 25
SELL3_CLIP = (1, 110, 239, 230)
SELL_CHOSEN_MAX = 9
SELL_COUNT_MAX = 999
SELL_PAGES_MAX = (len(M) + SELL_PAGE - 1) // SELL_PAGE


def sell_mock():
    m = M
    counts = [1] * len(m)
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 0][:15]
    for j, i in enumerate(mine):
        counts[i] = 1 + (j * 7) % 5
    sel = [i for i in mine if counts[i] > 1 and m[i]["mc_rarity"] < 4][:4]
    gains = {}
    for i in sel:
        r = m[i]["mc_rarity"]
        gains[r] = gains.get(r, 0) + counts[i] - 1
    return mine, counts, sel, gains


def sell_prep(root):
    numbered(root, "Node0")
    for _p, n in root.walk():
        if n.name in ("SelectedFrame", "CheckMark", "NotSelectableMask", "StockRoot"):
            n.active = True


def build_sell():
    mine, counts, sel, gains = sell_mock()
    scr = Screen("SELL")
    with Capture() as cap:
        gm.sell_background()
        gm.sell_screen(ST, mine, counts, sel, gains)
    (broot, bunits, bk), (root, units, k) = cap.calls[0], cap.calls[1]
    blay = Layers(broot, bunits, bk["scale"], bk["ss"], bk["min_px"], bk["plate_fixed"])
    cut(scr.bot, blay, 0, 0, {})
    sell_prep(root)
    lay = Layers(root, units, k["scale"], k["ss"], k["min_px"], k["plate_fixed"])
    groups = {"count": ["SelectCardNumText"], "btn_reset": ["DeselectButtonPos"], "btn_all": ["AllSelectButtonPos"],
              "btn_convert": ["DecideButtonPos"]}
    fams = {"count": text_family("SL_COUNT", "SelectCardNumText", [str(n) for n in range(SELL_COUNT_MAX + 1)])}
    texts = {}
    for r in range(3):
        p = "AcquisitionPanel_%d/" % r
        groups["own%d" % r] = [p + "PossessionsValue"]
        groups["gain%d" % r] = [p + "GainsValue"]
        texts["own%d" % r] = ("SL_OWN%d" % r, DIGITS)
        texts["gain%d" % r] = ("SL_GAIN%d" % r, DIGITS + "+")
    for j in range(SELL_PAGE):
        p = "Node0%d/" % j
        groups["t%d" % j] = [p + "Image0"]
        groups["m%d" % j] = [p + "NotSelectableMask"]
        groups["s%d" % j] = [p + "StockRoot"]
        groups["c%d" % j] = [p + "SelectedFrame", p + "CheckMark"]
        fams["t%d" % j] = thumb_family("SL_T%d" % j, p + "Image0")
        fams["m%d" % j] = active_family("SL_M%d" % j, p, [{"NotSelectableMask": True}])
        fams["c%d" % j] = active_family("SL_C%d" % j, p, [{"SelectedFrame": True, "CheckMark": True}])
        fams["s%d" % j] = ("SL_S%d" % j, [(lambda lay, p=p, n=n: gm.set_text(find(lay, p + "StockRoot/StockText"),
                                                                        ed.loc("LABEL_CardSell_Stock", "×{0}").replace("{0}", str(n))))
                                          for n in range(COUNT_MAX + 1)])
    cut(scr.bot, lay, 0, 0, groups, fams, texts)
    back = gc.scaled("btn_back", gc.BTN, int(round(65 * gc.BTN / 60.0)))
    scr.bot.button("back", back, 6, gc.FOOT_Y + 1)
    for name, img, x, y in gm.sell_pager_parts(1, 1):
        if name != "page":
            scr.bot.button(name, img, x, y)
    if "SL_PAGE" not in TXT.fam:
        ids = []
        for n in range(1, SELL_PAGES_MAX + 1):
            for k in range(1, n + 1):
                img, x, y = next((im, x, y) for nm, im, x, y in gm.sell_pager_parts(k, n) if nm == "page")
                ids.append(TXT.add(img, x, y))
        TXT.family("SL_PAGE", ids)
    scr.bot.value("page", "SL_PAGE")
    return scr


def sell_page_index(page, pages):
    """SL_PAGE's sprite of 'page/pages' (1-based): the counts below `pages` come first."""
    return pages * (pages - 1) // 2 + page - 1


def sell_values(page_cards, counts, chosen, items, gains, page=1, pages=1):
    """the list's page (card indices), stock = counts - 1."""
    v, t = {}, {}
    v["page"] = TXT.fam["SL_PAGE"][1][sell_page_index(page, pages)]
    for j, i in enumerate(page_cards[:SELL_PAGE]):
        stock = counts[i] - 1
        v["t%d" % j] = TXT.fam["SL_T%d" % j][1][i]
        if stock <= 0:
            v["m%d" % j] = TXT.fam["SL_M%d" % j][1][0]
        else:
            v["s%d" % j] = TXT.fam["SL_S%d" % j][1][min(COUNT_MAX, stock)]
        if i in chosen:
            v["c%d" % j] = TXT.fam["SL_C%d" % j][1][0]
    v["count"] = TXT.fam["SL_COUNT"][1][min(SELL_COUNT_MAX, sum(counts[i] - 1 for i in chosen))]
    for k, r in enumerate((2, 3, 4)):
        t["own%d" % k] = str(items.get(eg.ITEM_KAKERA[r], 0))
        t["gain%d" % k] = "+%d" % gains.get(r, 0)
    return v, t


def build_sell_dialogs():
    """5b (CardSellDialog) and 5c (CardSellResultDialog) for 1..3 kinds of カケラ gained."""
    mine, counts, sel, gains = sell_mock()
    out = {}
    for nk in (1, 2, 3):
        rs = (2, 3, 4)[:nk]
        g = {r: 1 for r in rs}
        d, h = gm.sell_dialog(sel[:1], counts, {}, g)

        def prep(root):
            numbered(root, "ConvertGainNode2")
        groups = {"t0": ["CardSellConfirmNode/Node0/Image0"], "s0": ["CardSellConfirmNode/StockRoot"], "check": ["Checkmark"],
                  "btn_no": ["btn_default_m"], "btn_ok": ["btn_primary_m"]}
        fams = {"t0": thumb_family("SD%d_T" % nk, "CardSellConfirmNode/Node0/Image0"),
                "s0": ("SD%d_S" % nk, [(lambda lay, n=n: gm.set_text(find(lay, "CardSellConfirmNode/StockRoot/StockText"),
                                                                    ed.loc("LABEL_CardSell_Stock", "×{0}").replace("{0}", str(n))))
                                       for n in range(COUNT_MAX + 1)]),
                "check": ("SD%d_CHECK" % nk, [lambda lay: setattr(find(lay, "Checkmark"), "active", True)])}
        texts = {}
        for j in range(nk):
            p = "ConvertGainNode2%d/" % j
            groups["gi%d" % j] = [p + "Icon"]
            groups["gn%d" % j] = [p + "MaterialName"]
            groups["still_arrow%d" % j] = [p + "AmountBefor/Arrow"]
            groups["gb%d" % j] = [p + "AmountBefor"]
            groups["ga%d" % j] = [p + "AmountAfter"]
            fams["gi%d" % j] = sprite_family("SD%d_GI%d" % (nk, j), p + "Icon", [gm.item_icon(eg.ITEM_KAKERA[r]) for r in (2, 3, 4)])
            fams["gn%d" % j] = text_family("SD%d_GN%d" % (nk, j), p + "MaterialName", [eg.item_name(eg.ITEM_KAKERA[r]) for r in (2, 3, 4)])
            texts["gb%d" % j] = ("SD%d_GB%d" % (nk, j), DIGITS)
            texts["ga%d" % j] = ("SD%d_GA%d" % (nk, j), DIGITS)

        def prep2(root):
            prep(root)
            find_node(root, "Checkmark").active = True
        scr = dialog("SELL_CONF%d" % nk, d, h, groups, fams, texts, prep=prep2,
                     areas={"toggle4": ("btn_toggle_check_red", "btn_toggle_check_red/ToggleButton")})
        add_row_copies(scr, ("t0", "s0"), SELL_CHOSEN_MAX, int(round(75.0 * S)))
        out[nk] = scr
        d, h = gm.sell_result(g)

        def prep3(root):
            numbered(root, "ConvertGainNode2")
        groups = {"btn_close": ["CloseButtonPosition"]}
        fams, texts = {}, {}
        for j in range(nk):
            p = "ConvertGainNode2%d/" % j
            groups["ri%d" % j] = [p + "Icon"]
            groups["rn%d" % j] = [p + "MaterialName"]
            groups["rv%d" % j] = [p + "AmountResult"]
            fams["ri%d" % j] = sprite_family("SR%d_RI%d" % (nk, j), p + "Icon", [gm.item_icon(eg.ITEM_KAKERA[r]) for r in (2, 3, 4)])
            fams["rn%d" % j] = text_family("SR%d_RN%d" % (nk, j), p + "MaterialName", [eg.item_name(eg.ITEM_KAKERA[r]) for r in (2, 3, 4)])
            texts["rv%d" % j] = ("SR%d_RV%d" % (nk, j), DIGITS)
        out[-nk] = dialog("SELL_RES%d" % nk, d, h, groups, fams, texts, prep=prep3)
    three_kinds(out[3], out[2])
    return out


def three_kinds(three, two):
    """SELL_CONF3 with the two-kind window: at three kinds EVERY's window is higher than the screen, its buttons under the edge."""
    three.window = two
    three.drawn_slots = two.slots + ["gi2", "gn2", "gb2", "ga2"]
    x, y, w, h = two.rects["hit_toggle4"]
    three.rects["hit_toggle4"] = (x, y - SELL3_UP, w, h)
    three.consts += ["constexpr int SELL_CONF3_CLIP[4] = {%d, %d, %d, %d}, SELL_CONF3_UP = %d;" % (SELL3_CLIP + (SELL3_UP,))]


def three_kinds_ops(ops, slots):
    """the draw list of three_kinds from the two-kind window's baked one."""
    def of(names):
        return [op for op in ops if op[0] in ("GOP_VAL", "GOP_TEXT") and slots[op[1]] in names]

    def row(j):
        return of([n + str(j) for n in ("gi", "gn", "gb", "ga")])
    stills = [op for op in ops if op[0] in ("GOP_DIM", "GOP_SPR")]
    core = next(op for op in ops if op[0] == "GOP_SPR")
    third = [(op[0], slots.index(slots[op[1]][:2] + "2")) + op[2:] for op in row(1)]
    cards = of([s for s in slots if s[:2] in ("t0", "s0")])
    return (stills + cards + third + [("GOP_SCROLL", 0, 0, 0, 0), core] + of(["check"]) + row(0) + row(1) +
            [("GOP_SCROLL_END", 0, 0, 0, 0)] + [op for op in ops if op[0] == "GOP_BTN"])


def three_kinds_seams(sprite):
    """the largest step (of 255) at the section's two edges in the window's core, RGB565."""
    _name, fmt, w, h, _x, y, data = sprite[:7]
    assert fmt == Pak.FMT_565, "the window's core"
    p = np.frombuffer(data, "<u2").reshape(h, w).astype(int)
    rgb = np.dstack([(p >> 11) * 255 // 31, (p >> 5 & 63) * 255 // 63, (p & 31) * 255 // 31])
    return max(abs(rgb[v + SELL3_UP + d - y] - rgb[v + d - y]).max() for v in (SELL3_CLIP[1], SELL3_CLIP[3]) for d in (-1, 0))


def find_node(root, suffix):
    for p, n in root.walk():
        if p.endswith(suffix):
            return n
    raise KeyError(suffix)


def add_row_copies(scr, tags, count, pitch):
    """the value ops of tags repeated count - 1 times, each pitch px further right (a row of nodes at a whole-pixel pitch: the same sprites moved)."""
    side = scr.bot
    for tag in tags:
        sl = scr.slots.index(tag)
        at = next(k for k, op in enumerate(side.ops) if op[0] == "T" and op[1] == sl)
        fam = scr.fams[tag]
        for j in range(1, count):
            side.ops.insert(at + j, ("T", scr.slot("%s_%d" % (tag, j), fam), (pitch * j, 0)))


def sell_dialog_values(nk, chosen, counts, owned, gains, toggle4):
    v, t = {}, {"_": ""}
    for j, i in enumerate(chosen[:SELL_CHOSEN_MAX]):
        suffix = "" if j == 0 else "_%d" % j
        v["t0" + suffix] = TXT.fam["SD%d_T" % nk][1][i]
        v["s0" + suffix] = TXT.fam["SD%d_S" % nk][1][min(COUNT_MAX, counts[i] - 1)]
    if toggle4:
        v["check"] = TXT.fam["SD%d_CHECK" % nk][1][0]
    for j, r in enumerate(sorted(gains)):
        v["gi%d" % j] = TXT.fam["SD%d_GI%d" % (nk, j)][1][r - 2]
        v["gn%d" % j] = TXT.fam["SD%d_GN%d" % (nk, j)][1][r - 2]
        have = owned.get(eg.ITEM_KAKERA[r], 0)
        t["gb%d" % j], t["ga%d" % j] = str(have), str(have + gains[r])
    return v, t


def sell_result_values(nk, gains):
    v, t = {}, {}
    for j, r in enumerate(sorted(gains)):
        v["ri%d" % j] = TXT.fam["SR%d_RI%d" % (nk, j)][1][r - 2]
        v["rn%d" % j] = TXT.fam["SR%d_RN%d" % (nk, j)][1][r - 2]
        t["rv%d" % j] = str(gains[r])
    return v, t


def selftest_mats():
    tb, ts = tree_base()
    scroll = max(0, ST["cells"][ST["opened"]]["y"] - 2)
    tiles = tiles_at(ts, ST["is_open"], ST["combine"], scroll)
    mats = build_mats()
    v, t = mats_values(ST["items"])
    smax = mats.list_h - mats.view[3]
    check_layers("4_materials bottom", "4_materials.png", "bot",
                 [(tb.bot, dict(tiles=tiles)), (mats.bot, dict(values=v, texts=t, scroll=0, scroll_max=smax))])
    end = min(gm.scroll_px(len(gm.materials_parts(ST["items"])[2].children) - gm.MATS_VIEW_GROUPS), smax)
    check_layers("4b_materials_end bottom", "4b_materials_end.png", "bot",
                 [(tb.bot, dict(tiles=tiles)), (mats.bot, dict(values=v, texts=t, scroll=end, scroll_max=smax))])
    src = eg.item_id(2, 1)
    ex = build_exchange()
    ev, et = exchange_values(src, ST["items"], False)
    check_layers("10_exchange bottom", "10_exchange_confirm.png", "bot",
                 [(tb.bot, dict(tiles=tiles)), (mats.bot, dict(values=v, texts=t, scroll_max=smax)),
                  (ex["confirm"].bot, dict(values=ev, texts=et))])
    after = dict(ST["items"])
    n, dst = eg.exchange_of(src)
    after[src] -= n
    after[dst] = after.get(dst, 0) + 1
    v2, t2 = mats_values(after)
    ev, et = exchange_values(src, after, True)
    check_layers("10b_exchange bottom", "10b_exchange_result.png", "bot",
                 [(tb.bot, dict(tiles=tiles)), (mats.bot, dict(values=v2, texts=t2, scroll_max=smax)),
                  (ex["result"].bot, dict(values=ev, texts=et))])


def selftest_sell():
    mine, counts, sel, gains = sell_mock()
    sell = build_sell()
    pages = (len(mine) + SELL_PAGE - 1) // SELL_PAGE
    v, t = sell_values(mine[:SELL_PAGE], counts, set(sel), ST["items"], gains, 1, pages)
    check_layers("5_convert bottom", "5_convert.png", "bot", [(sell.bot, dict(values=v, texts=t))])
    dl = build_sell_dialogs()
    nk = len(gains)
    v2, t2 = sell_dialog_values(nk, sel, counts, ST["items"], gains, False)
    check_layers("5b_convert bottom", "5b_convert_confirm.png", "bot",
                 [(sell.bot, dict(values=v, texts=t)), (dl[nk].bot, dict(values=v2, texts=t2))])
    counts2 = [1 if i in sel else c for i, c in enumerate(counts)]
    items2 = dict(ST["items"])
    for r, g in gains.items():
        items2[eg.ITEM_KAKERA[r]] = items2.get(eg.ITEM_KAKERA[r], 0) + g
    v, t = sell_values(mine[:SELL_PAGE], counts2, set(), items2, {}, 1, pages)
    v3, t3 = sell_result_values(nk, gains)
    check_layers("5c_convert bottom", "5c_convert_result.png", "bot",
                 [(sell.bot, dict(values=v, texts=t)), (dl[-nk].bot, dict(values=v3, texts=t3))])


def main_items():
    """所持アイテム一覧 (top), the exchange, 才能のカケラ変換: built, checked, their tables."""
    selftest_mats()
    selftest_sell()
    mats = build_mats()
    ex = build_exchange()
    sell = build_sell()
    dl = build_sell_dialogs()
    for scr in [mats, ex["confirm"], ex["result"], sell] + [dl[k] for k in (1, 2, 3, -1, -2, -3)]:
        SCREENS.append(scr)
    idx = {it: k for k, it in enumerate(eg.ALL_ITEMS)}
    MOCK_LINES.extend([
        "// 所持アイテム一覧: the list's items (item indices) in its order (MATS_S_N<k>, MATS_S_F<k>)",
        "constexpr u8 kGrMatItems[%d] = {%s};" % (len(MAT_ITEMS), ", ".join(str(idx[it]) for it in MAT_ITEMS)),
        "// the exchange's source items (item indices; EX_* / XR_* families in this order)",
        "constexpr u8 kGrExchSrc[%d] = {%s};" % (len(EXCH_SRC), ", ".join(str(idx[it]) for it in EXCH_SRC)),
        "constexpr int GR_SELL_PAGE = %d, GR_SELL_CHOSEN_MAX = %d, GR_SELL_COUNT_MAX = %d, GR_SELL_PAGES_MAX = %d;"
        % (SELL_PAGE, SELL_CHOSEN_MAX, SELL_COUNT_MAX, SELL_PAGES_MAX)])
    slots = lambda scr: scr.drawn_slots or scr.slots
    sl = lambda scr, n: str(slots(scr).index(n)) if n in slots(scr) else "0xff"
    arr = lambda xs: "{%s}" % ", ".join(xs)
    fp = lambda n: ("kGx_%s" % n) if n in TXT.fam else "GrFam{}"
    MOCK_LINES.extend([
        "constexpr u8 kGrMatsN[%d] = %s;" % (len(MAT_ITEMS), arr(sl(mats, "n%d" % k) for k in range(len(MAT_ITEMS)))),
        "struct GrSellList { u8 t, m, s, c; GrFam tFam, mFam, sFam, cFam; };",
        "constexpr GrSellList kGrSellList[%d] = {%s};" % (SELL_PAGE, ", ".join(
            "{%s, %s, %s, %s, %s, %s, %s, %s}" % (sl(sell, "t%d" % j), sl(sell, "m%d" % j), sl(sell, "s%d" % j), sl(sell, "c%d" % j),
                                                  fp("SL_T%d" % j), fp("SL_M%d" % j), fp("SL_S%d" % j), fp("SL_C%d" % j))
            for j in range(SELL_PAGE))),
        "struct GrSellConf { u8 t[%d], s[%d], check, gi[3], gn[3], gb[3], ga[3]; GrFam tFam, sFam, checkFam, giFam[3], gnFam[3]; };"
        % (SELL_CHOSEN_MAX, SELL_CHOSEN_MAX),
        "constexpr GrSellConf kGrSellConf[3] = {%s};" % ", ".join(
            "{%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s}" % (
                arr(sl(dl[nk], "t0" if j == 0 else "t0_%d" % j) for j in range(SELL_CHOSEN_MAX)),
                arr(sl(dl[nk], "s0" if j == 0 else "s0_%d" % j) for j in range(SELL_CHOSEN_MAX)), sl(dl[nk], "check"),
                arr(sl(dl[nk], "gi%d" % j) for j in range(3)), arr(sl(dl[nk], "gn%d" % j) for j in range(3)),
                arr(sl(dl[nk], "gb%d" % j) for j in range(3)), arr(sl(dl[nk], "ga%d" % j) for j in range(3)),
                fp("SD%d_T" % min(nk, 2)), fp("SD%d_S" % min(nk, 2)), fp("SD%d_CHECK" % min(nk, 2)),
                arr(fp("SD%d_GI%d" % ((nk, j) if nk < 3 else (2, min(j, 1)))) for j in range(3)),
                arr(fp("SD%d_GN%d" % ((nk, j) if nk < 3 else (2, min(j, 1)))) for j in range(3)))
            for nk in (1, 2, 3)),
        "struct GrSellRes { u8 ri[3], rn[3], rv[3]; GrFam riFam[3], rnFam[3]; };",
        "constexpr GrSellRes kGrSellRes[3] = {%s};" % ", ".join(
            "{%s, %s, %s, %s, %s}" % (arr(sl(dl[-nk], "ri%d" % j) for j in range(3)), arr(sl(dl[-nk], "rn%d" % j) for j in range(3)),
                                      arr(sl(dl[-nk], "rv%d" % j) for j in range(3)),
                                      arr(fp("SR%d_RI%d" % (nk, j)) for j in range(3)), arr(fp("SR%d_RN%d" % (nk, j)) for j in range(3)))
            for nk in (1, 2, 3))])


PRIZES = [eg.item_id(1, 5), eg.item_id(2, 5), eg.item_id(3, 5), gm.SILVER]
PRIZE_SLOTS = len(PRIZES)
REWARD_COUNT_MAX = 999


def count_label(n):
    return ed.loc("LABEL_ItemIcon_Large_Count", "×{0}").replace("{0}", str(n))


def build_rewards():
    """the 獲得物一覧 dialog with every prize kind present (the run time shows those received, in this order)."""
    scr = Screen("REWARDS")
    d, h = gm.rewards_dialog([(it, 1) for it in PRIZES])
    groups, fams, texts = {"btn_close": ["ButtonPosition"]}, {}, {}
    names = [eg.item_name(it) if it is not gm.SILVER else "銀リッチ" for it in PRIZES]
    icons = [gm.item_icon(it) if it is not gm.SILVER else "icon_rich_silver" for it in PRIZES]
    count = "RewardNodePosition/RewardNode/CountText"
    for k in range(PRIZE_SLOTS):
        p = "Rewards/Item%d/RewardWithNameNode/" % (k + 1)
        groups["i%d" % k] = [p + "RewardNodePosition/RewardNode/CardImage"]
        groups["n%d" % k] = [p + count]
        groups["t%d" % k] = [p + "NameText"]
        fams["i%d" % k] = sprite_family("RW_I%d" % k, p + "RewardNodePosition/RewardNode/CardImage", icons)
        fams["n%d" % k] = text_family("RW_N%d" % k, p + count, [count_label(n) for n in range(1, REWARD_COUNT_MAX + 1)])
        fams["t%d" % k] = text_family("RW_T%d" % k, p + "NameText", names)
    (lay,), _ = layers_of(gm.popup, np.zeros((BH, BW, 4)), d, h)
    cut(scr.bot, lay, 0, 0, groups, fams, texts)
    return scr


def rewards_values(gains):
    """gains [(prize kind 0..3, n)] in PRIZES order, the ones received."""
    v, t = {}, {}
    for k, (kind, n) in enumerate(gains[:PRIZE_SLOTS]):
        v["i%d" % k] = TXT.fam["RW_I%d" % k][1][kind]
        v["t%d" % k] = TXT.fam["RW_T%d" % k][1][kind]
        v["n%d" % k] = TXT.fam["RW_N%d" % k][1][min(n, REWARD_COUNT_MAX) - 1]
    return v, t


def main_rewards():
    scr = build_rewards()
    def golden(name):
        """a host golden under the dialog, for the comparison only (None where it is not kept)."""
        from PIL import Image
        p = os.path.join(local_paths.WORK, "goldens", "cards_host", name)
        if not os.path.isfile(p):
            return None
        a = np.asarray(Image.open(p).convert("RGBA"), np.float64) / 255.0
        a[..., :3] *= a[..., 3:4]
        return a
    base = Side(scr, "bot", BH)
    base.still(golden("album_all_sel0_bot.png"), 0, 0)
    v, t = rewards_values([(PRIZES.index(it), n) for it, n in gm.REWARDS_MOCK])
    check_layers("11_rewards bottom", "11_rewards.png", "bot", [(base, {}), (scr.bot, dict(values=v, texts=t))])
    SCREENS.append(scr)
    MOCK_LINES.append("constexpr int GR_PRIZE_SLOTS = %d;   // 獲得物一覧: pink candy, デートの本, デートの本（上）, 銀リッチ" % PRIZE_SLOTS)
    MOCK_LINES.append("constexpr u8 kGrRewardN[%d] = {%s}, kGrRewardI[%d] = {%s}, kGrRewardT[%d] = {%s};" % (
        PRIZE_SLOTS, ", ".join(str(scr.slots.index("n%d" % k)) for k in range(PRIZE_SLOTS)),
        PRIZE_SLOTS, ", ".join(str(scr.slots.index("i%d" % k)) for k in range(PRIZE_SLOTS)),
        PRIZE_SLOTS, ", ".join(str(scr.slots.index("t%d" % k)) for k in range(PRIZE_SLOTS))))
    MOCK_LINES.append("constexpr int GR_REWARD_COUNT_MAX = %d;   // 獲得物一覧's counts: kGrRewardNFam[row][n - 1]" % REWARD_COUNT_MAX)
    MOCK_LINES.append("constexpr GrFam kGrRewardNFam[%d] = {%s};" % (
        PRIZE_SLOTS, ", ".join("kGx_RW_N%d" % k for k in range(PRIZE_SLOTS))))
    MOCK_LINES.append("constexpr GrFam kGrRewardIFam[%d] = {%s}, kGrRewardTFam[%d] = {%s};" % (
        PRIZE_SLOTS, ", ".join("kGx_RW_I%d" % k for k in range(PRIZE_SLOTS)),
        PRIZE_SLOTS, ", ".join("kGx_RW_T%d" % k for k in range(PRIZE_SLOTS))))


KEYX_VIEWPORT = "CombineItemPane/Viewport"
KEYX_CONTENT = KEYX_VIEWPORT + "/Content/"


def cut_slice(side, lay, lo, hi, groups, fams=None, texts=None):
    """cut() over lay's items lo..hi - 1 (drawing order)."""
    saved = lay.items
    lay.items = saved[lo:hi]
    try:
        cut(side, lay, 0, 0, groups, fams, texts)
    finally:
        lay.items = saved


def build_key_exchange():
    st = ST
    rar = st["card"]["mc_rarity"]
    low = eg.ITEM_KEY[rar - 1]
    n_low, _key = eg.exchange_of(low)
    d, h = gm.key_exchange_dialog(st, 1, 1, [(low, n_low, n_low)], 0.0)
    end_units = gm.key_scroll_end(d, 1)

    def prep(root):
        for p, x in root.walk():
            if p.endswith(KEYX_VIEWPORT):
                x.rectmask = False
            if x.name == "LockedCover":
                x.active = True
    (lay,), _ = layers_of(gm.popup, np.zeros((BH, BW, 4)), d, h, prep=prep)
    inside = [k for k, it in enumerate(lay.items) if KEYX_CONTENT in it[2] + "/"]
    first, last = inside[0], inside[-1]
    assert inside == list(range(first, last + 1)), "the key list's content is not one run"
    vx0, vy0, vx1, vy1 = lay.r1.node_px[id(find(lay, KEYX_VIEWPORT))]
    clip = (int(math.floor(vx0)), int(math.floor(vy0)), int(math.ceil(vx1)), int(math.ceil(vy1)))
    over = lay.render(set((i, kind) for i, kind, _p, _b, _r in lay.items[last + 1:]))
    assert over[clip[1]:clip[3], clip[0]:clip[2], 3].max() < 0.5 / 255, "the dialog draws over the key list"
    frame = lay.render(set((i, kind) for i, kind, _p, _b, _r in lay.items[:first]))
    cy = np.clip(np.minimum(np.arange(BH) + 1.0, vy1) - np.maximum(np.arange(BH), vy0), 0, 1)
    cx = np.clip(np.minimum(np.arange(BW) + 1.0, vx1) - np.maximum(np.arange(BW), vx0), 0, 1)
    cov = cy[:, None] * cx[None, :]
    edges = []
    rows = [y for y in range(BH) if 0 < cy[y] < 1]
    for k, line in enumerate(rows + [x for x in range(BW) if 0 < cx[x] < 1]):
        m = np.zeros(cov.shape, bool)
        if k < len(rows):
            m[line, :] = True
        else:
            m[:, line] = True
            m[rows, :] = False
        m &= (cov > 0) & (cov < 1)
        e = np.zeros_like(frame)
        e[m] = frame[m] * (1.0 - cov[m])[:, None]
        edges.append(e)
    kn, rn = KEYX_CONTENT + "CombineItemNode/", KEYX_CONTENT + "ExchangeItemNode/"
    groups = {"count": ["Num/selectcount_text"], "card": ["TargetInfo/Card"], "locks": ["Lock/CompositionCount"],
              "kicon": [kn + "ThumbnailPosition"], "kname": [kn + "ItemName"], "own": [kn + "OwnNum/Num"],
              "use": [kn + "UnlockNum/Num"], "btn_minus": [kn + "MinusPosition"], "btn_plus": [kn + "PlusPosition"],
              "rnum": [rn + "ItemNumRoot/ItemNum"], "btn_exch": [rn + "ButtonPosition"],
              "btn_reset": ["ResetButtonPosition"], "btn_cancel": ["LeftButtonPosition"], "btn_ok": ["RightButtonPosition"],
              "btn_tabcard": ["CombineTab/Toggle1"]}
    fams = {"count": ("CB_COUNT", None), "card": ("CB_CARD", None), "locks": ("CB_LOCKS", None),
            "kicon": ("CK_ICON", None), "kname": ("CK_NAME", None), "own": ("CK_OWN", None), "use": ("CK_USE", None),
            "btn_ok": ("CB_OK", None),
            "btn_exch": active_family("KX_EXCH", "ButtonImagePosition/",
                                      [{"LockedCover": False}, {"LockedCover": True}])}
    texts = {"rnum": ("KX_RNUM", DIGITS)}
    scr = Screen("COMB_KEYX")
    cut_slice(scr.bot, lay, 0, first, groups, fams)
    scr.bot.scroll(clip, split=True)
    cut_slice(scr.bot, lay, first, last + 1, groups, fams, texts)
    scr.bot.scroll_end()
    for e in edges:
        scr.bot.still(e)
    cut_slice(scr.bot, lay, last + 1, len(lay.items), groups, fams)
    scr.rects["hit_tabcard"] = tap_area(lay, "CombineTab/Toggle1")
    scroll_max = int(round(end_units * S))
    cx0, cy0, cx1, cy1 = lay.r1.node_px[id(find(lay, KEYX_CONTENT + "CombineItemNode"))]
    card = (int(math.floor(cx0)), int(math.floor(cy0)), int(math.ceil(cx1)), int(math.ceil(cy1)))
    scr.consts += [
        "constexpr int GR_KEYX_VIEW[4] = {%d, %d, %d, %d};   // the key list's clip, the whole px its Viewport touches "
        "(x0, y0, x1, y1)" % clip,
        "constexpr int GR_KEYX_SCROLL_MAX = %d;   // its content's overflow (px): the list's end" % scroll_max,
        "constexpr int GR_KEYX_CARD[4] = {%d, %d, %d, %d};   // the key card's px (scroll 0), as COMB_KEY draws it" % card]
    return scr, scroll_max


def key_exchange_values(own_key, use, own_low, n_low):
    kk = KEYS.index(eg.ITEM_KEY[ST["card"]["mc_rarity"]])
    v = {"count": TXT.fam["CB_COUNT"][1][own_key], "card": TXT.fam["CB_CARD"][1][ST["idx"]],
         "locks": TXT.fam["CB_LOCKS"][1][ST["combine"]], "kicon": TXT.fam["CK_ICON"][1][kk],
         "kname": TXT.fam["CK_NAME"][1][kk], "own": TXT.fam["CK_OWN"][1][own_key], "use": TXT.fam["CK_USE"][1][use],
         "btn_ok": TXT.fam["CB_OK"][1][0 if use else 1], "btn_exch": TXT.fam["KX_EXCH"][1][0 if own_low >= n_low else 1]}
    return v, {"rnum": str(own_low)}


def main_key_exchange():
    tree, ts = tree_base()
    cells, combine, is_open = ST["cells"], ST["combine"], ST["is_open"]
    lock_row = next(c["y"] for c in cells if c["lock"] > combine)
    tl = dict(tiles=tiles_at(ts, is_open, combine, max(0, lock_row - 2)))
    kx, end = build_key_exchange()
    ex = next(s for s in SCREENS if s.key == "EXCH"), next(s for s in SCREENS if s.key == "EXCH_RES")
    rar = ST["card"]["mc_rarity"]
    key, low = eg.ITEM_KEY[rar], eg.ITEM_KEY[rar - 1]
    n_low, _k = eg.exchange_of(low)
    own_key, own_low = gm.KEY_TAB_MOCK[key], gm.KEY_TAB_MOCK[low]

    def tab(ok, ol, scroll):
        v, t = key_exchange_values(ok, 1, ol, n_low)
        return kx.bot, dict(values=v, texts=t, scroll=scroll, scroll_max=end)
    check_layers("8f_key_exchange_top", "8f_key_exchange_top.png", "bot", [(tree.bot, tl), tab(own_key, own_low, 0)])
    check_layers("8g_key_exchange_end", "8g_key_exchange_end.png", "bot", [(tree.bot, tl), tab(own_key, own_low, end)])
    check_layers("8g2_key_exchange_short", "8g2_key_exchange_short.png", "bot", [(tree.bot, tl), tab(own_key, n_low - 1, end)])
    items = dict(ST["items"])
    items.update(gm.KEY_TAB_MOCK)
    ev, et = exchange_values(low, items, False)
    check_layers("8h_key_exchange_confirm", "8h_key_exchange_confirm.png", "bot",
                 [(tree.bot, tl), tab(own_key, own_low, end), (ex[0].bot, dict(values=ev, texts=et))])
    items[low] -= n_low
    items[key] += 1
    ev, et = exchange_values(low, items, True)
    check_layers("8i_key_exchange_result", "8i_key_exchange_result.png", "bot",
                 [(tree.bot, tl), tab(own_key + 1, own_low - n_low, end), (ex[1].bot, dict(values=ev, texts=et))])
    SCREENS.append(kx)
    MOCK_LINES.append("constexpr u16 kGrMockKeys[2] = {%d, %d};   // growth_mock.KEY_TAB_MOCK: the keys held in 8f-8i (the "
                      "card's key, the one below it)" % (own_key, own_low))
import itemlist_mock as il

IL_ITEMS = il.ORDER
IL_HITS = (("exchange", "exchange", False), ("locked", "exchange", True), ("card", "card", False),
           ("change", "change", False))
IL_CMD = {"exchange": 0, "card": 1, "change": 2}
IL_COUNT_MAX = 999


def il_num(n):
    return ed.loc("LABEL_ItemList_ItemNum", "{0}").replace("{0}", str(n))


def empty_prep(root):
    """level22 with its empty message shown, so that its run is cut as a value."""
    if any(n.name == "EmptyMessageFrame" for _p, n in root.walk()):
        il.show_empty(root)


def build_items():
    scr = Screen("ITEMS")
    vx0, vy0, vx1, vy1 = il.viewport()
    (top,), _ = layers_of(il.top_screen)
    cut(scr.top, top, 0, 0, {})
    (bg, cv), _ = layers_of(il.list_page, {}, 0, prep=empty_prep)
    cut(scr.bot, bg, 0, 0, {})
    cut(scr.bot, cv, 0, 0, {"btn_filter": ["FilterButtonPosition"], "empty": ["EmptyMessageFrame"]},
        {"empty": ("IL_EMPTY", [None])})
    on = Layers(il.page({}, 0, kinds=set(il.KINDS)), gm.CANVAS, plate_fixed=gm.plate_scales())
    cut(scr.bot, on, 0, 0, {"btn_filter_on": ["FilterButtonPosition"]}, stills=False)
    lay = Layers(il.page({}, 0, bar_rows=len(IL_ITEMS)), gm.CANVAS, plate_fixed=gm.plate_scales())
    runs = lay.tagged({"handle": ["Sliding Area/Handle"], "track": ["Scrollbar"]})
    track, tx, ty = crop(lay.render(set(k for t, kk in runs if t == "track" for k in kk)))
    fam = ("IL_HANDLE", [(lambda lay, n=n: il.set_bar(find(lay, "MoveObjects/ScrollView"), n, 0))
                         for n in range(1, len(IL_ITEMS) + 1)])
    cut(Screen("_").bot, lay, 0, 0, {"handle": ["Sliding Area/Handle"]}, {"handle": fam}, stills=False)
    scr.bot.bar(track, tx, ty, None, 0, 0, slot="handle")
    for n in (4, 12, len(IL_ITEMS)):
        tid = TXT.fam["IL_HANDLE"][1][n - 1]
        hy, hh = TXT.pak.sprites[tid][5], TXT.pak.sprites[tid][3]
        end = Layers(il.page({}, il.scroll_max_px(n), bar_rows=n), gm.CANVAS, plate_fixed=gm.plate_scales())
        _img, _x, ey = crop(end.render(set(k for t, kk in end.tagged({"h": ["Sliding Area/Handle"]}) if t == "h"
                                           for k in kk)))
        print("  ITEMS bar, %d rows: handle %d px at y %d (track %d at y %d), its end at y %d, travel %d"
              % (n, hh, hy, track.shape[0], ty, ey, track.shape[0] - hh))
        assert abs((ey - hy) - (track.shape[0] - hh)) <= 1, (n, ey - hy, track.shape[0] - hh)
    back = gc.scaled("btn_back", gc.BTN, int(round(65 * gc.BTN / 60.0)))
    scr.bot.button("back", back, 6, gc.FOOT_Y + 1)
    view = [int(round(v)) for v in (vx0, vy0, vx1, vy1)]
    scr.consts += [
        "constexpr int GR_IL_VIEW[4] = {%d, %d, %d, %d};   // the list's viewport (x0, y0, x1, y1)" % tuple(view),
        "constexpr int GR_IL_ROWS_MAX = %d, GR_IL_PITCH = %d;   // the rows at most, their pitch (px)"
        % (len(IL_ITEMS), int(round(il.pitch_px()))),
        "constexpr u16 kGrIlScrollMax[%d] = {%s};   // the scroll at the list's end by row count"
        % (len(IL_ITEMS) + 1, ", ".join(str(il.scroll_max_px(n)) for n in range(len(IL_ITEMS) + 1)))]
    assert abs(il.pitch_px() - round(il.pitch_px())) < 1e-9, il.pitch_px()
    scr.view = view
    return scr


def build_itemrow():
    scr = Screen("ITEMROW")
    first = IL_ITEMS[0]
    lay = Layers(il.row_page(first, 1), gm.CANVAS, plate_fixed=gm.plate_scales())
    chars = "".join(sorted(set(DIGITS + il_num(""))))
    groups = {OUTSIDE: ["ButtonPosition"], "icon": ["ItemNode/Icon"], "name": ["ItemNode/ItemName"],
              "num": ["ItemNumRoot/ItemNum"]}
    fams = {"icon": ("IL_ICON", [(lambda lay, i=i: il.set_icon(find(lay, "ItemNode/Icon"), i)) for i in IL_ITEMS]),
            "name": text_family("IL_NAME", "ItemNode/ItemName", [il.name_of(i) for i in IL_ITEMS])}
    cut(scr.bot, lay, 0, 0, groups, fams, {"num": ("IL_NUM", chars)}, within="ItemNode")
    for hit, cmd, cover in IL_HITS:
        blay = Layers(il.row_page(first, 1, cmd, cover), gm.CANVAS, plate_fixed=gm.plate_scales())
        cut(scr.bot, blay, 0, 0, {"btn_" + hit: ["ButtonPosition"]}, stills=False, within="ItemNode")
    return scr


IL_TOGGLES = ["FilterNode%d" % k for k in range(1 + len(il.KINDS))]


def filter_prep(root):
    """the toggles' nodes named in order (each ItemRow's nodes), every Checkmark on so that its run is cut as a value."""
    nodes = [c for p, n in list(root.walk()) if p.endswith("ItemRow/LayoutGroup") for c in n.children]
    assert len(nodes) == len(IL_TOGGLES), len(nodes)
    for name, n in zip(IL_TOGGLES, nodes):
        n.name = name
    for _p, n in root.walk():
        if n.name == "Checkmark":
            n.active = True


def build_filter():
    d, h = il.filter_dialog()
    groups = {"btn_cancel": ["MidLeftButtonPosition"], "btn_ok": ["MidRightButtonPosition"],
              "btn_reset": ["ResetButtonPosition"]}
    fams, areas = {}, {}
    for k, node in enumerate(IL_TOGGLES):
        groups["check%d" % k] = [node + "/" + il.TOGGLE]
        fams["check%d" % k] = ("IL_CHECK%d" % k, [None])
        areas["toggle%d" % k] = node + "/Toggle"
    with il.raw_masks():
        return dialog("ILFILTER", d, h, groups, fams, prep=filter_prep, areas=areas)


def filter_values(checked):
    """ILFILTER's values for the checked kinds (None: すべて)."""
    on = [checked is None] + [checked is not None and k in checked for k in il.KINDS]
    return {"check%d" % k: TXT.fam["IL_CHECK%d" % k][1][0] for k, c in enumerate(on) if c}


def filter_bits(kinds):
    """the run time's filter (item_list.cpp): bit k = il.KINDS[k] checked, 0 = すべて."""
    return 0 if kinds is None else sum(1 << k for k, kd in enumerate(il.KINDS) if kd in kinds)


def itemrow_values(scr, i, own):
    """ITEMROW's values for item i held own times: (values, texts, the hits hidden)."""
    j = IL_ITEMS.index(i)
    cmd = il.command(i)
    hit = "locked" if cmd == "exchange" and own < il.need_of(i) else cmd
    return ({"icon": TXT.fam["IL_ICON"][1][j], "name": TXT.fam["IL_NAME"][1][j]}, {"num": il_num(own)},
            tuple(h for h, _c, _v in IL_HITS if h != hit))


def itemlist_bottom(items_scr, row_scr, items, scroll, kinds=None):
    """the bottom screen as the run time composes it: ITEMS, then ITEMROW per visible row."""
    rows = il.shown_rows(items, kinds)
    n = len(rows)
    smax = il.scroll_max_px(n)
    vals = {"handle": TXT.fam["IL_HANDLE"][1][n - 1]} if n else {}
    if il.rows_of(items) and not rows:
        vals["empty"] = TXT.fam["IL_EMPTY"][1][0]
    cv = items_scr.bot.compose(vals, scroll=scroll, scroll_max=smax, hide=("filter",) if kinds else ("filter_on",))
    pitch = int(round(il.pitch_px()))
    for k, i in enumerate(rows):
        oy = k * pitch - scroll
        if oy >= BH or oy <= -BH:
            continue
        v, t, hide = itemrow_values(row_scr, i, items[i])
        layer = row_scr.bot.compose(v, t, oy=oy, clip=items_scr.view, hide=hide)
        cv[:] = layer + cv * (1 - layer[..., 3:4])
    return cv


def check_frame(name, ref, side_img):
    rgb = np.clip(side_img[..., :3], 0, 1)
    d = np.abs(np.round(rgb * 255) / 255.0 - np.clip(ref[..., :3], 0, 1)).max(axis=2)
    bad = int((d > 8.0 / 255).sum())
    ys, xs = np.where(d > 8.0 / 255)
    where = " at x %d..%d y %d..%d" % (xs.min(), xs.max(), ys.min(), ys.max()) if bad else ""
    print("  %-30s max %5.1f / 255, %d px over 8%s" % (name, d.max() * 255, bad, where))
    if bad and CACHE:
        from PIL import Image
        both = np.concatenate([rgb, np.clip(ref[..., :3], 0, 1), np.repeat(np.clip(d * 8, 0, 1)[..., None], 3, 2)], axis=1)
        Image.fromarray((both * 255).astype(np.uint8)).resize((both.shape[1] * 2, both.shape[0] * 2)).save(
            os.path.join(CACHE, "fail_%s.png" % name))
    return bad


def selftest_itemlist(items_scr, row_scr, filt):
    ex = build_exchange()
    items = il.mock_items()
    rows = il.rows_of(items)
    frames = dict(il.frames())
    src = next(i for i in rows if il.command(i) == "exchange" and items[i] >= il.need_of(i))
    after = il.exchanged(items, src)
    low = eg.ITEM_KEY[2]
    short = dict(items)
    short[low] = il.need_of(low) - 1
    ev, et = exchange_values(src, eg_items(items), False)
    rv, rt = exchange_values(src, eg_items(after), True)
    bad = check_frame("IL2 top", frames["IL2_list_top"][:TH], items_scr.top.compose({}))
    for name, its, scroll, dlg in (
            ("IL2_list_top", items, 0, None),
            ("IL3_list_kakera_keys", items, il.row_top_px(rows.index(eg.ITEM_KAKERA[2])), None),
            ("IL3b_list_end", items, il.scroll_max_px(len(rows)), None),
            ("IL4_exchange_confirm", items, 0, (ex["confirm"], ev, et)),
            ("IL5_exchange_result", after, 0, (ex["result"], rv, rt)),
            ("IL6_row_count_low", short, il.row_top_px(il.rows_of(short).index(low)), None)):
        cv = itemlist_bottom(items_scr, row_scr, its, scroll)
        if dlg:
            layer = dlg[0].bot.compose(dlg[1], dlg[2])
            cv[:] = layer + cv * (1 - layer[..., 3:4])
        bad += check_frame(name, frames[name][TH + 6:], cv)
    for name, checked in (("IL8_filter_open", None), ("IL9_filter_one_kind", {"Powerup"})):
        cv = itemlist_bottom(items_scr, row_scr, items, 0)
        layer = filt.bot.compose(filter_values(checked))
        cv[:] = layer + cv * (1 - layer[..., 3:4])
        bad += check_frame(name, frames[name][TH + 6:], cv)
    for name, its in (("IL10_list_unlock", items), ("IL11_list_filter_empty", il.no_keys(items))):
        bad += check_frame(name, frames[name][TH + 6:], itemlist_bottom(items_scr, row_scr, its, 0, il.FILTER_MOCK))
    return bad


def eg_items(items):
    """the list's counts without the ticket (exchange_values' items)."""
    return {k: v for k, v in items.items() if k != il.TICKET}


def row_plate_scales():
    rows = [(i, max(1, il.need_of(i)), None, None) for i in IL_ITEMS]
    rows += [(IL_ITEMS[0], 1, cmd, cover) for _hit, cmd, cover in IL_HITS] + [(IL_ITEMS[0], IL_COUNT_MAX, None, None)]
    return plate_scales_part("itemrow", ((il.row_page(*r), gm.CANVAS) for r in rows), "ItemNode")


def main_itemlist():
    row_plate_scales()
    items_scr = build_items()
    row_scr = build_itemrow()
    filt = build_filter()
    if dev_checks.on() and not split_draw.part():
        selftest_itemlist(items_scr, row_scr, filt)
    SCREENS.extend([items_scr, row_scr, filt])
    idx = {it: k for k, it in enumerate(eg.ALL_ITEMS)}
    fmt = il_num("%u")
    MOCK_LINES.extend([
        "// アイテムリスト: the list's order (item indices; GR_IL_TICKET the ファッションチケット), each row's command",
        "constexpr u8 GR_IL_TICKET = 0xff;",
        "constexpr u8 kGrIlItem[%d] = {%s};" % (len(IL_ITEMS), ", ".join(
            "GR_IL_TICKET" if i == il.TICKET else str(idx[i]) for i in IL_ITEMS)),
        "enum : u8 {GR_IL_EXCHANGE, GR_IL_CARD, GR_IL_CHANGE};",
        "constexpr u8 kGrIlCmd[%d] = {%s};" % (len(IL_ITEMS), ", ".join(str(IL_CMD[il.command(i)]) for i in IL_ITEMS)),
        "// the フィルタ's kinds (itemlist_mock.KINDS: %s; ILFILTER's toggle k + 1) and each row's" % ", ".join(il.KINDS),
        "constexpr int GR_IL_KINDS = %d;" % len(il.KINDS),
        "constexpr u8 kGrIlKind[%d] = {%s};" % (len(IL_ITEMS), ", ".join(str(il.KINDS.index(il.filter_kind(i)))
                                                                         for i in IL_ITEMS)),
        "constexpr const char *GR_IL_NUM_FMT = \"%s\";   // LABEL_ItemList_ItemNum" % fmt.replace("%u", "%lu"),
        "constexpr u32 GR_IL_COUNT_MAX = %d;" % IL_COUNT_MAX,
        "// the check's counts: SchoolSave.items, the tickets",
        "constexpr u16 kGrIlMockItems[%d] = {%s};" % (len(eg.ALL_ITEMS), ", ".join(
            str(il.mock_items().get(i, 0)) for i in eg.ALL_ITEMS)),
        "constexpr u32 GR_IL_MOCK_TICKETS = %d;" % il.MOCK_TICKETS])
    items = il.mock_items()
    rows = il.rows_of(items)
    src = next(i for i in rows if il.command(i) == "exchange" and items[i] >= il.need_of(i))
    low = eg.ITEM_KEY[2]
    short = dict(items)
    short[low] = il.need_of(low) - 1
    MOCK_LINES.extend([
        "// itemlist_mock.frames' states: IL3's and IL3b's scroll, IL4's exchange (item index), IL6's short item, its count",
        "// and scroll",
        "constexpr int GR_IL_MOCK_KAKERA_SCROLL = %d, GR_IL_MOCK_END_SCROLL = %d;" % (
            il.row_top_px(rows.index(eg.ITEM_KAKERA[2])), il.scroll_max_px(len(rows))),
        "constexpr int GR_IL_MOCK_EXCH = %d, GR_IL_MOCK_LOW = %d, GR_IL_MOCK_LOW_COUNT = %d, GR_IL_MOCK_LOW_SCROLL = %d;" % (
            idx[src], idx[low], short[low], il.row_top_px(il.rows_of(short).index(low))),
        "// IL10 / IL11's filter (bit k: KINDS[k] checked)",
        "constexpr u8 GR_IL_MOCK_FILTER = %d;" % filter_bits(il.FILTER_MOCK)])


if __name__ == "__main__":
    if CACHE:
        os.makedirs(CACHE, exist_ok=True)
    if "--selftest" in sys.argv:
        globals()[sys.argv[sys.argv.index("--selftest") + 1]]()
    else:
        main()
