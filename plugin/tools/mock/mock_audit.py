# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Checks the alignment of the drawn screens."""
import json
import os
import sys

import numpy as np
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))

ELEMENTS = {}
_KEEP = []


def _box(img, thr=0.3):
    a = img[..., 3]
    ys = np.where(a.max(axis=1) > thr)[0]
    xs = np.where(a.max(axis=0) > thr)[0]
    if not len(xs):
        return None
    return [int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1]


def _register(img, el):
    _KEEP.append(img)
    ELEMENTS.setdefault(id(img), []).append(el)


COVER_ALPHA = 0.6


def _cover(dst, src, x, y):
    els = ELEMENTS.get(id(dst))
    if not els:
        return
    x, y = int(round(x)), int(round(y))
    opaque = src[..., 3] >= COVER_ALPHA
    for e in ELEMENTS.get(id(src), []):
        x0, y0, x1, y1 = e["ink"]
        opaque[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = False
    if not opaque.any():
        return
    h, w = opaque.shape
    for e in els:
        x0, y0, x1, y1 = e["ink"]
        if x1 <= x or y1 <= y or x0 >= x + w or y0 >= y + h:
            continue
        cov = e.get("cover")
        if cov is None:
            cov = e["cover"] = np.zeros((y1 - y0, x1 - x0), bool)
        sy0, sx0 = max(y0, y), max(x0, x)
        sy1, sx1 = min(y1, y + h), min(x1, x + w)
        cov[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] |= opaque[sy0 - y:sy1 - y, sx0 - x:sx1 - x]


def install():
    """wraps the primitives (module attributes, and the names other modules imported)."""
    import every_date_ui as ed
    import gen_cards_ui as gc
    import gen_gacha_ui as gg
    import layout as lay

    o_text, o_fit, o_over, o_place = gc.text_img, gc.fit_text, gc.over, lay.place

    def text_img(text, px, *a, **k):
        img = o_text(text, px, *a, **k)
        b = _box(img)
        if b:
            _register(img, dict(text=text, kind="ours", ink=b, container=None, align=None))
        return img

    def fit_text(text, px, *a, **k):
        img = o_fit(text, px, *a, **k)
        if id(img) not in ELEMENTS:
            b = _box(img)
            if b:
                _register(img, dict(text=text, kind="ours", ink=b, container=None, align=None))
        return img

    def over(dst, src, x, y):
        _cover(dst, src, x, y)
        o_over(dst, src, x, y)
        els = ELEMENTS.get(id(src))
        if els:
            for e in els:
                n = dict(e, ink=[e["ink"][0] + x, e["ink"][1] + y, e["ink"][2] + x, e["ink"][3] + y])
                if e.get("cover") is not None:
                    n["cover"] = e["cover"].copy()
                if e["container"]:
                    c = e["container"]
                    n["container"] = [c[0] + x, c[1] + y, c[2], c[3]]
                _register(dst, n)

    def place(cv, img, rect, halign=1, valign=1, box=None):
        before = len(ELEMENTS.get(id(cv), []))
        out = o_place(cv, img, rect, halign, valign, box)
        for e in ELEMENTS.get(id(cv), [])[before:]:
            if e["container"] is None:
                e["container"] = [rect.x, rect.y, rect.w, rect.h]
                e["align"] = [halign, valign]
        return out

    gc.text_img, gc.fit_text, gc.over, lay.place = text_img, fit_text, over, place
    gg.text_img, gg.over = text_img, over

    o_render, o_draw_text, o_draw_image = ed.Renderer.render, ed.Renderer.draw_text, ed.Renderer.draw_image

    def render(self, root, bg=None):
        self._aud = []
        out = o_render(self, root, bg)
        for e in self._aud:
            _register(out, e)
        self._aud = None
        return out

    def draw_text(self, img, tm, rect, A, alpha, plan=None):
        aud = getattr(self, "_aud", None)
        if aud is None:
            return o_draw_text(self, img, tm, rect, A, alpha, plan)
        alone = np.zeros_like(img)
        o_draw_text(self, alone, tm, rect, A, alpha, plan)
        img[:] = alone + img * (1 - alone[..., 3:4])
        b = _box(alone)
        if b:
            X0, Y0, X1, Y1 = self.to_px_rect(rect, A)[:4]
            al = tm.get("align", 0x101)
            h = {1: 0, 2: 1, 4: 2}.get(al & 0xff, 0)
            v = {0x100: 0, 0x200: 1, 0x400: 2}.get(al & 0xff00, 1)
            aud.append(dict(text=ed.tmp_plain(tm["text"]), kind="tmp", ink=b, align=[h, v],
                            container=[X0, Y0, X1 - X0, Y1 - Y0]))

    def draw_image(self, img, im, rect, A, alpha, node):
        aud = getattr(self, "_aud", None)
        if aud is None or "Place Image" not in node.name:
            return o_draw_image(self, img, im, rect, A, alpha, node)
        alone = np.zeros_like(img)
        o_draw_image(self, alone, im, rect, A, alpha, node)
        img[:] = alone + img * (1 - alone[..., 3:4])
        b = _box(alone, 0.5)
        ind = getattr(node, "indicator", None)
        if b and ind is not None:
            X0, Y0, X1, Y1 = self.node_px[id(ind)]
            lg = ind.layout_group
            aud.append(dict(text="digit %s" % im.get("sprite"), kind="digit", ink=b,
                            align=[lg["align"] % 3, lg["align"] // 3], container=[X0, Y0, X1 - X0, Y1 - Y0]))

    ed.Renderer.render, ed.Renderer.draw_text, ed.Renderer.draw_image = render, draw_text, draw_image


def offsets(e):
    """(dx, dy, overflow) of an element against its container."""
    if not e["container"]:
        return None, None, []
    x, y, w, h = e["container"]
    x0, y0, x1, y1 = e["ink"]
    ha, va = e["align"]
    dx = (x0 - x, (x0 + x1) / 2.0 - (x + w / 2.0), (x + w) - x1)[ha]
    dy = (y0 - y, (y0 + y1) / 2.0 - (y + h / 2.0), (y + h) - y1)[va]
    ox = max(0.0, x - x0, x1 - (x + w))
    oy = max(0.0, y - y0, y1 - (y + h))
    over = []
    if ox > 0.5:
        over.append("x-overflow %.1f" % ox)
    if oy > 0.5:
        over.append("y-overflow %.1f" % oy)
    return round(dx, 1), round(dy, 1), over


def collect(final):
    """the elements of a saved screen pair, with offsets and overlaps."""
    els, digits = [], {}
    for e in ELEMENTS.get(id(final), []):
        if e["kind"] != "digit":
            els.append(dict(e))
            continue
        k = tuple(round(v, 1) for v in e["container"])
        if k not in digits:
            digits[k] = dict(e, text="digits", ink=list(e["ink"]), sprites=[])
            els.append(digits[k])
        d = digits[k]
        d["ink"] = [min(d["ink"][0], e["ink"][0]), min(d["ink"][1], e["ink"][1]),
                    max(d["ink"][2], e["ink"][2]), max(d["ink"][3], e["ink"][3])]
        d["sprites"].append(e["text"][6:])
    for d in digits.values():
        d["text"] = "digits " + " ".join(d.pop("sprites"))
    for e in els:
        e["dx"], e["dy"], e["overflow"] = offsets(e)
        e["container"] = [round(v, 1) for v in e["container"]] if e["container"] else None
        cov = e.pop("cover", None)
        e["visible"] = list(e["ink"])
        if cov is not None and cov.any():
            e["covered"] = round(float(cov.mean()), 2)
            ys, xs = np.where(~cov)
            e["visible"] = None if not len(xs) else [e["ink"][0] + int(xs.min()), e["ink"][1] + int(ys.min()),
                                                     e["ink"][0] + int(xs.max()) + 1, e["ink"][1] + int(ys.max()) + 1]
    for i, a in enumerate(els):
        a["overlaps"] = []
        for j, b in enumerate(els):
            if i == j or a["visible"] is None or b["visible"] is None:
                continue
            ax0, ay0, ax1, ay1 = a["visible"]
            bx0, by0, bx1, by1 = b["visible"]
            if min(ax1, bx1) - max(ax0, bx0) > 0 and min(ay1, by1) - max(ay0, by0) > 0:
                a["overlaps"].append(b["text"])
    return els


class _Shadow(object):
    """a meta path finder that serves the modules of the --src folder first (the generators insert their own folders at the front of sys.path, so a path entry would not win)."""

    def __init__(self, folder):
        self.folder = os.path.abspath(folder)

    def find_spec(self, name, path=None, target=None):
        import importlib.util
        f = os.path.join(self.folder, name + ".py")
        return importlib.util.spec_from_loader(name, self) if os.path.exists(f) else None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        f = os.path.join(self.folder, module.__name__ + ".py")
        module.__file__ = os.path.join(HERE, module.__name__ + ".py")
        exec(compile(open(f, encoding="utf-8").read(), f, "exec"), module.__dict__)


def run(gen, src, out):
    if src:
        sys.meta_path.insert(0, _Shadow(src))
    sys.path.insert(0, HERE)
    sys.path.insert(1, os.path.join(ROOT, "tools"))
    import growth_mock as gm
    install()
    mod = __import__(gen)
    shots = {}
    owner = getattr(mod, "gm", mod)
    o_save = owner.save

    def save(p, path):
        o_save(p, path)
        shots[os.path.basename(path)] = collect(p)

    owner.save = save
    tmp = os.path.join(os.path.dirname(os.path.abspath(out)), "audit_" + gen)
    mod.main(["--out", tmp])
    json.dump(shots, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", out, sum(len(v) for v in shots.values()), "elements")


def compare(before, after, md=None, alias=None):
    """per screen and text (in drawing order): container, ink, offset before | after."""
    b, a = json.load(open(before, encoding="utf-8")), json.load(open(after, encoding="utf-8"))
    alias = json.load(open(alias, encoding="utf-8")) if alias else {}
    screens = alias.get("_screens", {})
    lines = ["| screen | element | container (x, y, w, h) | align | ink before | dx, dy before | ink after | dx, dy after | flags after |",
             "|---|---|---|---|---|---|---|---|---|"]
    for shot in sorted(set(a) | set(b)):
        seen = {}
        for e in a.get(shot, []):
            k = (e["text"], seen.get(e["text"], 0))
            seen[e["text"]] = k[1] + 1
            want = alias.get(shot, {}).get(e["text"], e["text"])
            old = b.get(screens.get(shot, shot), [])
            if e["kind"] == "digit":
                cand = [x for x in old if x["kind"] == "digit" and x["container"] == e["container"]]
            else:
                cand = [x for x in old if x["text"] == want]
            o = cand[k[1]] if k[1] < len(cand) else None
            if o is not None and not o["container"] and e["container"]:
                o = dict(o, container=e["container"], align=e["align"])
                o["dx"], o["dy"], o["overflow"] = offsets(o)
            flags = []
            flags += e["overflow"]
            if e["overlaps"]:
                flags.append("overlaps " + ", ".join(e["overlaps"]))
            if e.get("covered"):
                flags.append("under graphics %d%%" % round(100 * e["covered"]))
            al = "-" if not e["align"] else "%s/%s" % ("LCR"[e["align"][0]], "TMB"[e["align"][1]])
            lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                shot, e["text"].replace("|", "/").replace("\n", " "), e["container"], al,
                o["ink"] if o else "-", "%s, %s" % (o["dx"], o["dy"]) if o else "-",
                e["ink"], "%s, %s" % (e["dx"], e["dy"]), "; ".join(flags)))
    txt = "\n".join(lines)
    if md:
        open(md, "w", encoding="utf-8").write(txt + "\n")
    return txt


if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--compare" in argv:
        i = argv.index("--compare")
        print(compare(argv[i + 1], argv[i + 2], argv[argv.index("--md") + 1] if "--md" in argv else None,
                      argv[argv.index("--alias") + 1] if "--alias" in argv else None))
    else:
        run(argv[argv.index("--gen") + 1], argv[argv.index("--src") + 1] if "--src" in argv else None,
            argv[argv.index("--out") + 1])
