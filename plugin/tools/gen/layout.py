# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Layout for the card mode's bakers (gen_cards_ui.py, gen_gacha_ui.py)."""
import collections
import json
import os
import re

import numpy as np

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OVERRIDES_DIR = os.path.join(ROOT, "plugin", "layout_overrides")
ELEMENTS_DIR = os.path.join(local_paths.WP, "gen", "layout")

SRC_EVERY, SRC_NLPP, SRC_OURS, SRC_USER = "EVERY prefab", "NLPP layout", "OURS rule", "OURS (user)"


class Rect(collections.namedtuple("Rect", "x y w h")):
    """x, y, w, h."""

    @property
    def cx(self):
        return self.x + self.w / 2.0

    @property
    def cy(self):
        return self.y + self.h / 2.0

    @property
    def x1(self):
        return self.x + self.w

    @property
    def y1(self):
        return self.y + self.h

    def moved(self, dx, dy):
        return sourced(Rect(self.x + dx, self.y + dy, self.w, self.h), source(self, None))

    def inset(self, l, t, r=None, b=None):
        r = l if r is None else r
        b = t if b is None else b
        return sourced(Rect(self.x + l, self.y + t, self.w - l - r, self.h - t - b), source(self, None))


def sourced(r, src):
    """r tagged with its source: (kind, detail), kind one of SRC_*."""
    if src is not None:
        r.src = src
    return r


def source(r, default=(SRC_OURS, "")):
    """the source a rect carries (sourced / Tree.rect), else default."""
    return getattr(r, "src", None) or default


def bounds(img, thr):
    """(x0, y0, x1, y1), exclusive, of the pixels whose alpha exceeds thr (the whole image if none)."""
    a = img[..., 3]
    ys = np.where(a.max(axis=1) > thr)[0]
    xs = np.where(a.max(axis=0) > thr)[0]
    if not len(xs):
        return 0, 0, img.shape[1], img.shape[0]
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def ink(img):
    return bounds(img, 0.3)


def opaque(img):
    return bounds(img, 0.5)


def pos_in(rect, box, halign=1, valign=1):
    """top-left position of an image whose ink box is box (x0, y0, x1, y1 in the image) so the ink sits in rect: halign / valign 0 start, 1 centre, 2 end."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    fx = (rect.x, rect.x + (rect.w - w) / 2.0, rect.x + rect.w - w)[halign]
    fy = (rect.y, rect.y + (rect.h - h) / 2.0, rect.y + rect.h - h)[valign]
    return int(round(fx - x0)), int(round(fy - y0))


def place(cv, img, rect, halign=1, valign=1, box=None):
    """img onto cv with its ink (or box) in rect."""
    from gen_cards_ui import over
    x, y = pos_in(rect, box or ink(img), halign, valign)
    over(cv, img, x, y)
    return x, y


def icon_label(icon, label, gap=1):
    """an icon and a text in one row: the icon's opaque box, gap px, the text's ink, both vertically centred on the row."""
    from gen_cards_ui import over
    ib, lb = opaque(icon), ink(label)
    iw, ih = ib[2] - ib[0], ib[3] - ib[1]
    lw, lh = lb[2] - lb[0], lb[3] - lb[1]
    h = max(ih, lh)
    out = np.zeros((h, iw + gap + lw, 4))
    over(out, icon, -ib[0], (h - ih) // 2 - ib[1])
    over(out, label, iw + gap - lb[0], (h - lh) // 2 - lb[1])
    return out, Rect(iw + gap, (h - lh) // 2, lw, lh)


def badge_label(badge, label):
    """a text ink-centred on its badge's opaque box (a badge's shadow or margin excluded)."""
    out = badge.copy()
    b = opaque(badge)
    place(out, label, Rect(b[0], b[1], b[2] - b[0], b[3] - b[1]))
    return out


PAGER_W = 80


def list_layout(panel, cols, rows, cell, gap, pager_h):
    """a card list on its panel: the grid centred across, as far from the panel's top as from its sides."""
    gw, gh = cols * cell + (cols - 1) * gap, rows * cell + (rows - 1) * gap
    m = (panel.w - gw) // 2
    grid = Rect(panel.x + m, panel.y + m, gw, gh)
    space = panel.y1 - grid.y1
    pager = Rect(panel.x + (panel.w - PAGER_W) // 2, grid.y1 + (space - pager_h) // 2, PAGER_W, pager_h)
    return grid, pager


def between(x0, x1, w):
    """x of an element w wide centred between x0 and x1."""
    return int(round(x0 + (x1 - x0 - w) / 2.0))


_RT_FULL = re.compile(r"^(?:\[off\] )?(\S.*?) RT a\(([-\d.]+), ([-\d.]+)\)-\(([-\d.]+), ([-\d.]+)\) "
                      r"p\(([-\d.]+), ([-\d.]+)\) s\(([-\d.]+), ([-\d.]+)\) pv\(([-\d.]+), ([-\d.]+)\)")
_RT_INDENT = re.compile(r"^( *)(\S.*?)  a\(([-\d.]+),([-\d.]+)\)-\(([-\d.]+),([-\d.]+)\) pos\(([-\d.]+),([-\d.]+)\) "
                        r"size\(([-\d.]+),([-\d.]+)\) piv\(([-\d.]+),([-\d.]+)\)")
_OFF = re.compile(r" \[off\]$")


class Tree:
    """a dumped prefab tree: node path -> RectTransform (anchors, position, size delta, pivot)."""

    def __init__(self, path):
        self.name = os.path.basename(path)
        self.nodes = {}
        stack = []
        for ln in open(path, encoding="utf-8"):
            m = _RT_FULL.match(ln.rstrip("\n"))
            if m:
                v = [float(t) for t in m.groups()[1:]]
                self.nodes[m.group(1)] = (tuple(v[0:2]), tuple(v[2:4]), tuple(v[4:6]), tuple(v[6:8]), tuple(v[8:10]))
                continue
            m = _RT_INDENT.match(ln.rstrip("\n"))
            if m:
                depth = len(m.group(1)) // 2
                stack[depth:] = [m.group(2)]
                v = [float(t) for t in m.groups()[2:]]
                self.nodes["/".join(stack)] = (tuple(v[0:2]), tuple(v[2:4]), tuple(v[4:6]), tuple(v[6:8]),
                                               tuple(v[8:10]))
                continue
            s = ln.rstrip("\n")
            if s.strip() and not s.startswith("#"):
                depth = (len(s) - len(s.lstrip(" "))) // 2
                stack[depth:] = [_OFF.sub("", s.strip().split("  ")[0])]

    def find(self, suffix):
        hits = [p for p in self.nodes if p == suffix or p.endswith("/" + suffix)]
        if len(hits) != 1:
            raise KeyError("%s: %d matches" % (suffix, len(hits)))
        return hits[0]

    def rect(self, path, root, root_size):
        """the node's rect in units, y down from the top-left of root (whose size is given: a prefab root's own size, or the screen it is placed in)."""
        path, root = self.find(path), self.find(root)
        chain = []
        p = path
        while p != root:
            chain.append(p)
            if "/" not in p:
                raise KeyError("%s is not under %s" % (path, root))
            p = p.rsplit("/", 1)[0]
        x, y, w, h = 0.0, 0.0, float(root_size[0]), float(root_size[1])
        for p in reversed(chain):
            amin, amax, pos, size, pv = self.nodes[p]
            nw = (amax[0] - amin[0]) * w + size[0]
            nh = (amax[1] - amin[1]) * h + size[1]
            px = (amin[0] + (amax[0] - amin[0]) * pv[0]) * w + pos[0]
            py_up = (amin[1] + (amax[1] - amin[1]) * pv[1]) * h + pos[1]
            x0 = px - pv[0] * nw
            y0_up = py_up - pv[1] * nh
            x, y, w, h = x + x0, y + (h - (y0_up + nh)), nw, nh
        return sourced(Rect(x, y, w, h), (SRC_EVERY, "%s %s" % (self.name, path)))


def id_runs(prefix, ids):
    fams = collections.defaultdict(dict)
    for name, i in ids.items():
        m = re.match(r"^(.*)_(\d+)$", name)
        if m:
            fams[m.group(1)][int(m.group(2))] = i
    out = []
    for fam, members in sorted(fams.items()):
        if 0 not in members:
            continue
        step = 2 if fam + "_0_M" in ids else 1
        for k in sorted(members):
            if k:
                out.append('static_assert(%s%s_%d == %s%s_0 + %d, "%s%s_k: ids not in a run");' % (
                    prefix, fam, k, prefix, fam, k * step, prefix, fam))
    return out


_overrides = None
ELEMENTS = collections.OrderedDict()


def user_overrides():
    """{element name: {'dx', 'dy', 'dw', 'dh'}} from plugin/layout_overrides/*.json (one file per editor screen: {'screen': .., 'elements': {name: {...}}})."""
    global _overrides
    if _overrides is None:
        _overrides, seen = {}, {}
        if os.path.isdir(OVERRIDES_DIR):
            for f in sorted(os.listdir(OVERRIDES_DIR)):
                if not f.endswith(".json"):
                    continue
                d = json.load(open(os.path.join(OVERRIDES_DIR, f), encoding="utf-8"))
                for name, o in d.get("elements", {}).items():
                    if name in seen:
                        raise ValueError("layout override %s is in %s and %s" % (name, seen[name], f))
                    seen[name] = f
                    _overrides[name] = {k: int(o.get(k, 0)) for k in ("dx", "dy", "dw", "dh")}
    return _overrides


def _record(name, kind, base, final, src, override, editable, extra=None):
    e = {"name": name, "kind": kind, "base": [int(round(t)) for t in base], "rect": [int(round(t)) for t in final],
         "src": list(src), "user": override, "editable": editable}
    e.update(extra or {})
    ELEMENTS[name] = e


def adjust(name, r, src=None, resizable=True, kind="rect", extra=None, baked=False, emit="rect"):
    """r (a derived rect, before rounding is the caller's choice) with the override for name added: dx / dy always, dw / dh when the element's size is free (resizable; a sprite's or a grid's size is its art's)."""
    extra = dict(extra or {}, baked=baked, emit=emit)
    src = src or source(r)
    o = user_overrides().get(name)
    base = Rect(*r)
    out = base
    if o:
        dw, dh = (o["dw"], o["dh"]) if resizable else (0, 0)
        out = Rect(base.x + o["dx"], base.y + o["dy"], base.w + dw, base.h + dh)
    _record(name, kind, base, out, src, o, True, dict(extra, resizable=resizable))
    return sourced(out, (SRC_USER, "%s + %s" % (src[0], o)) if o else src)


def note(name, r, src=None, why=""):
    """records a rect the editor shows but cannot move (its art is baked at a place another rule fixes; moving the constant alone would split them)."""
    _record(name, "rect", r, r, src or source(r), None, False, {"why": why})
    return r


def write_elements(tag):
    os.makedirs(ELEMENTS_DIR, exist_ok=True)
    path = os.path.join(ELEMENTS_DIR, tag + ".json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"generator": tag, "elements": list(ELEMENTS.values())}, f, ensure_ascii=False, indent=1)
    return path


def rect_line(name, r, comment=None, adjusted=False, **kw):
    """the constant line of a named rect (rounded, then the override added unless the caller adjusted it already)."""
    r = sourced(Rect(*[int(round(t)) for t in r]), source(r))
    if not adjusted:
        r = adjust(name, r, **kw)
    line = "constexpr ::lpdlc::UiRect %s{%d, %d, %d, %d};" % (name, r.x, r.y, r.w, r.h)
    return (line + "   // " + comment if comment else line), r


def grid_line(name, x, y, cw, ch, gx, gy, cols, rows, comment=None, src=None):
    """the constant line of a named grid."""
    r = adjust(name, Rect(x, y, cw, ch), src=src, resizable=False, kind="grid",
               extra={"grid": [cw, ch, gx, gy, cols, rows]}, emit="grid")
    line = "constexpr ::lpdlc::UiGrid %s{%d, %d, %d, %d, %d, %d, %d, %d};" % (
        name, r.x, r.y, cw, ch, gx, gy, cols, rows)
    return (line + "   // " + comment if comment else line), r


class Decls:
    """constants for a generated .inc: ints, rects (::lpdlc::UiRect) and grids (::lpdlc::UiGrid)."""

    def __init__(self):
        self.items = collections.OrderedDict()

    def int(self, name, v):
        self.items[name] = "constexpr int %s = %d;" % (name, int(v))

    def rect(self, name, r, **kw):
        self.items[name], r = rect_line(name, r, **kw)
        return r

    def grid(self, name, x, y, cw, ch, gx, gy, cols, rows, **kw):
        self.items[name], r = grid_line(name, x, y, cw, ch, gx, gy, cols, rows, **kw)
        return r

    def lines(self):
        return list(self.items.values())
