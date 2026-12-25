# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's uGUI art and layouts, read from the client's bin data (work/bindata)."""
import collections
import io
import os
import re
import struct
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import unity_env
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
BINDATA = os.path.join(local_paths.WORK, "bindata")


class Env:

    def __init__(self, path=BINDATA):
        import logging
        import UnityPy
        logging.disable(logging.WARNING)
        unity_env.exact_textures()
        old = sys.stdout
        sys.stdout = io.StringIO()
        try:
            self.env = unity_env.load_dir(path) if os.path.isdir(path) else UnityPy.load(path)
        finally:
            sys.stdout = old
        self.files = {}
        for k, v in self.env.files.items():
            if hasattr(v, "objects"):
                self.files[os.path.basename(k).split(".split")[0]] = v
        self._objs = {}

    def objects(self, fn):
        if fn not in self._objs:
            self._objs[fn] = dict(self.files[fn].objects)
        return self._objs[fn]

    def resolve(self, fn, file_id, path_id):
        """(file name, object) a PPtr of file fn points at, or (None, None)."""
        if not path_id:
            return None, None
        if file_id:
            exts = self.files[fn].externals
            if file_id - 1 >= len(exts):
                return None, None
            t = os.path.basename(exts[file_id - 1].path)
            if t not in self.files:
                return t, None
            fn = t
        return fn, self.objects(fn).get(path_id)

    def find_named(self, kind, regex):
        """[(file, path id, name)] of objects of class `kind` whose name matches."""
        known = self.__dict__.setdefault("_names", {})
        key = (kind, len(self.files))
        if key not in known:
            known[key] = []
            for fn in self.files:
                for pid, o in self.objects(fn).items():
                    if o.type.name != kind:
                        continue
                    try:
                        known[key].append((fn, pid, o.read().name))
                    except Exception:
                        continue
        rx = re.compile(regex)
        return [x for x in known[key] if rx.search(x[2])]


Node = collections.namedtuple("Node", "name active rt image text children pid")


def _pptr(raw, off):
    return struct.unpack_from("<iq", raw, off)


def decode_mb(env, fn, obj):
    """('image', dict) / ('text', dict) / (None, None) from a MonoBehaviour's raw bytes."""
    raw = obj.get_raw_data()
    if len(raw) < 80:
        return None, None
    enabled = raw[12] != 0
    name_len = struct.unpack_from("<i", raw, 28)[0]
    if name_len != 0:
        return None, None
    color = struct.unpack_from("<4f", raw, 44)
    if not all(-0.01 <= c <= 1.01 for c in color):
        return None, None
    calls = struct.unpack_from("<i", raw, 64)[0]
    if calls != 0:
        return None, None
    fid, pid = _pptr(raw, 68)
    tf, tobj = env.resolve(fn, fid, pid)
    if tobj is not None and tobj.type.name == "Sprite":
        if len(raw) < 96:
            return None, None
        typ, = struct.unpack_from("<i", raw, 80)
        fm, fa = struct.unpack_from("<if", raw, 88)
        fo, = struct.unpack_from("<i", raw, 100) if len(raw) >= 104 else (0,)
        return "image", dict(sprite=tobj.read().name, sprite_ref=(tf, pid), color=color, type=typ,
                             fill_method=fm, fill_amount=fa, fill_origin=fo, enabled=enabled)
    if tobj is not None and tobj.type.name == "Font":
        size, = struct.unpack_from("<i", raw, 80)
        o = 68 + 12 + 4 + 4 + 4 + 4 + 4 + 4 + 4 + 4 + 4 + 4
        try:
            n, = struct.unpack_from("<i", raw, o)
            text = raw[o + 4:o + 4 + n].decode("utf-8") if 0 <= n < 4096 else ""
        except Exception:
            text = ""
        return "text", dict(text=text, size=size, color=color, enabled=enabled)
    return None, None


def load_tree(env, fn, root_name=None):
    """the uGUI hierarchy of file fn (all roots, or the one named root_name)."""
    objs = env.objects(fn)
    tt = {}

    def T(pid):
        if pid not in tt:
            tt[pid] = objs[pid].read_typetree()
        return tt[pid]

    def build(pid):
        t = T(pid)
        go = T(t["m_GameObject"]["m_PathID"])
        rt = None
        if "m_AnchorMin" in t:
            g = lambda k: (t[k]["x"], t[k]["y"])
            rt = dict(amin=g("m_AnchorMin"), amax=g("m_AnchorMax"), pos=g("m_AnchoredPosition"),
                      size=g("m_SizeDelta"), pivot=g("m_Pivot"),
                      scale=(t["m_LocalScale"]["x"], t["m_LocalScale"]["y"]))
        image = text = None
        for c in go["m_Component"]:
            ref = c["component"]
            if ref.get("m_FileID", 0) or ref["m_PathID"] not in objs:
                continue
            o = objs[ref["m_PathID"]]
            if o.type.name != "MonoBehaviour":
                continue
            kind, d = decode_mb(env, fn, o)
            if kind == "image" and image is None:
                image = d
            elif kind == "text" and text is None:
                text = d
        kids = [build(ch["m_PathID"]) for ch in t["m_Children"] if ch["m_PathID"] in objs]
        return Node(go["m_Name"], bool(go["m_IsActive"]), rt, image, text, kids, pid)

    roots = []
    for pid, o in objs.items():
        if o.type.name not in ("RectTransform", "Transform"):
            continue
        t = T(pid)
        if t["m_Father"]["m_PathID"]:
            continue
        n = build(pid)
        if root_name is None or n.name == root_name:
            roots.append(n)
    return roots


def walk(node, path=""):
    p = path + "/" + node.name if path else node.name
    yield p, node
    for k in node.children:
        yield from walk(k, p)


def find(node, path):
    """child by slash path relative to node."""
    for p, n in walk(node):
        if p == node.name + "/" + path or p == path:
            return n
    raise KeyError(path)


def layout(node, parent_rect, out, path=""):
    """absolute rects (x0, y0, x1, y1 in canvas units, y up) of every RectTransform below node, given the parent's rect."""
    p = path + "/" + node.name if path else node.name
    rect = parent_rect
    if node.rt:
        r = node.rt
        px0, py0, px1, py1 = parent_rect
        ax0 = px0 + (px1 - px0) * r["amin"][0]
        ay0 = py0 + (py1 - py0) * r["amin"][1]
        ax1 = px0 + (px1 - px0) * r["amax"][0]
        ay1 = py0 + (py1 - py0) * r["amax"][1]
        w = (ax1 - ax0) + r["size"][0]
        h = (ay1 - ay0) + r["size"][1]
        cx = ax0 + (ax1 - ax0) * r["pivot"][0] + r["pos"][0]
        cy = ay0 + (ay1 - ay0) * r["pivot"][1] + r["pos"][1]
        x0 = cx - w * r["pivot"][0]
        y0 = cy - h * r["pivot"][1]
        rect = (x0, y0, x0 + w, y0 + h)
    out[p] = (rect, node)
    for k in node.children:
        layout(k, rect, out, p)
    return out


def sprite_rgba(env, ref):
    """PIL RGBA image of a sprite (its rect cut from the atlas/texture), straight alpha."""
    fn, pid = ref
    o = env.objects(fn)[pid]
    return o.read().image.convert("RGBA")


def sprite_by_name(env, name, cache={}):
    if not cache:
        for fn in env.files:
            for pid, o in env.objects(fn).items():
                if o.type.name == "Sprite":
                    try:
                        cache.setdefault(o.read().name, []).append((fn, pid))
                    except Exception:
                        pass
    return cache.get(name, [])


def print_tree(node, depth=0, emit=print):
    line = "  " * depth + node.name
    if node.rt:
        r = node.rt
        line += "  a(%.2f,%.2f)-(%.2f,%.2f) pos(%.1f,%.1f) size(%.1f,%.1f) piv(%.2f,%.2f)" % (
            r["amin"] + r["amax"] + r["pos"] + r["size"] + r["pivot"])
        if abs(r["scale"][0] - 1) > 1e-3 or abs(r["scale"][1] - 1) > 1e-3:
            line += " scale(%.2f,%.2f)" % r["scale"]
    if not node.active:
        line += " [off]"
    if node.image:
        im = node.image
        line += "  IMG %s" % im["sprite"]
        if im["color"] != (1.0, 1.0, 1.0, 1.0):
            line += " col(%.2f,%.2f,%.2f,%.2f)" % im["color"]
        if im["type"] == 3:
            line += " fill(m%d o%d %.2f)" % (im["fill_method"], im["fill_origin"], im["fill_amount"])
        elif im["type"]:
            line += " type%d" % im["type"]
        if not im["enabled"]:
            line += " (disabled)"
    if node.text:
        line += "  TXT %r size %d" % (node.text["text"][:24], node.text["size"])
    emit(line)
    for k in node.children:
        print_tree(k, depth + 1, emit)


def clip_curves(env, fn, pid):
    """an AnimationClip's curves as {path: {attribute: [(t, v)]}} (editor curves when present, else the dense/streamed muscle data is reported as unsupported)."""
    o = env.objects(fn)[pid]
    d = o.read_typetree()
    out = collections.defaultdict(dict)
    for key in ("m_PositionCurves", "m_ScaleCurves", "m_EulerCurves", "m_FloatCurves", "m_PPtrCurves"):
        for c in d.get(key, []):
            path = c.get("path", "")
            attr = c.get("attribute", key[2:-6])
            curve = c.get("curve", {}).get("m_Curve", [])
            out[path][attr] = [(k["time"], k["value"]) for k in curve]
    info = dict(length=d.get("m_MuscleClipSize"), sample_rate=d.get("m_SampleRate"),
                has_muscle=bool(d.get("m_MuscleClip")))
    return info, dict(out), d


def main(argv):
    if not argv:
        print(__doc__)
        return
    env = Env()
    cmd = argv[0]
    if cmd == "find":
        rx = re.compile(argv[1])
        hits = collections.Counter()
        for fn in env.files:
            for pid, o in env.objects(fn).items():
                if o.type.name == "GameObject":
                    try:
                        n = o.read().name
                    except Exception:
                        continue
                    if rx.search(n):
                        hits[fn] += 1
                        print(fn, n, pid)
        print(hits.most_common(30))
    elif cmd == "tree":
        out = argv[argv.index("--out-dir") + 1] if "--out-dir" in argv else None
        for fn in argv[1:argv.index("--out-dir") if out else None]:
            lines = []
            emit = lines.append if out else print
            emit("#### " + fn)
            for r in load_tree(env, fn):
                print_tree(r, emit=emit)
            if out:
                os.makedirs(out, exist_ok=True)
                with open(os.path.join(out, "tree_%s.txt" % fn), "w", encoding="utf-8", newline="\n") as f:
                    f.write("".join(ln + "\n" for ln in lines))
    elif cmd == "sprites":
        out = argv[argv.index("--out") + 1] if "--out" in argv else os.path.join(local_paths.WORK, "every_ui", "sprites")
        os.makedirs(out, exist_ok=True)
        n = 0
        for fn, pid, name in env.find_named("Sprite", argv[1]):
            try:
                im = sprite_rgba(env, (fn, pid))
            except Exception as e:
                print("skip", name, e)
                continue
            im.save(os.path.join(out, "%s.png" % name))
            print(name, im.size, fn)
            n += 1
        print(n, "sprites ->", out)
    elif cmd == "clips":
        for fn, pid, name in env.find_named("AnimationClip", argv[1]):
            info, curves, _ = clip_curves(env, fn, pid)
            print("==", name, fn, pid, info)
            for p, attrs in curves.items():
                for a, keys in attrs.items():
                    print("   %s.%s %s" % (p, a, keys[:8]))


if __name__ == "__main__":
    main(sys.argv[1:])


PROPS = ["m_AnchoredPosition.x", "m_AnchoredPosition.y", "m_SizeDelta.x", "m_SizeDelta.y", "m_LocalScale.x",
         "m_LocalScale.y", "m_LocalScale.z", "m_Color.r", "m_Color.g", "m_Color.b", "m_Color.a", "m_Alpha",
         "m_IsActive", "m_Enabled", "m_FillAmount", "m_Pivot.x", "m_Pivot.y", "m_AnchorMin.x", "m_AnchorMin.y",
         "m_AnchorMax.x", "m_AnchorMax.y", "m_LocalPosition.x", "m_LocalPosition.y", "m_LocalPosition.z",
         "localEulerAnglesRaw.z", "localEulerAnglesRaw.x", "localEulerAnglesRaw.y", "m_Sprite", "m_Interactable",
         "m_EffectColor.a", "m_FontData.m_FontSize"]
CLASS_NAMES = {1: "GameObject", 4: "Transform", 114: "MonoBehaviour", 224: "RectTransform", 225: "CanvasGroup",
               212: "SpriteRenderer", 223: "Canvas"}


def crc(s):
    import zlib
    return zlib.crc32(s.encode("utf-8")) & 0xffffffff


class UIClip:
    def __init__(self, env, fn, pid):
        import bisect
        import numpy as np
        c = env.objects(fn)[pid].read()
        self.name = c.name
        mc = c.m_MuscleClip
        self.start, self.stop = mc.m_StartTime, mc.m_StopTime
        self.length = self.stop - self.start
        self.loop = bool(getattr(mc, "m_LoopTime", False))
        cl = mc.m_Clip
        raw = np.array(cl.m_StreamedClip.data, dtype=np.uint32).tobytes()
        self.ns = cl.m_StreamedClip.curveCount
        self.keys = [[] for _ in range(self.ns)]
        p = 0
        while p + 8 <= len(raw):
            t, n = struct.unpack_from("<fI", raw, p)
            p += 8
            for _ in range(n):
                i, c0, c1, c2, c3 = struct.unpack_from("<I4f", raw, p)
                p += 20
                if i < self.ns:
                    self.keys[i].append((t, c0, c1, c2, c3))
        self.times = [[k[0] for k in ks] for ks in self.keys]
        d = cl.m_DenseClip
        self.nd = d.m_CurveCount
        self.dense = (np.array(d.m_SampleArray, dtype=np.float32).reshape(-1, max(1, self.nd))
                      if self.nd else None)
        self.drate, self.dbegin = d.m_SampleRate, d.m_BeginTime
        self.const = list(cl.m_ConstantClip.data)
        names = {crc(p): p for p in PROPS}
        self.bindings = []
        k = 0
        bc = c.m_ClipBindingConstant
        for g in bc.genericBindings:
            typ = g.typeID.value if hasattr(g.typeID, "value") else int(g.typeID)
            pptr = bool(getattr(g, "isPPtrCurve", 0))
            if typ == 4:
                size = {1: 3, 2: 4, 3: 3, 4: 3}.get(g.attribute, 1)
                prop = {1: "position", 2: "rotation", 3: "scale", 4: "euler"}.get(g.attribute, "?")
            else:
                size = 1
                prop = names.get(g.attribute, "?%08x" % g.attribute)
            if pptr:
                self.bindings.append((g.path, CLASS_NAMES.get(typ, typ), prop, None, 0, True))
                continue
            self.bindings.append((g.path, CLASS_NAMES.get(typ, typ), prop, k, size, False))
            k += size

    def curve(self, i, t):
        import bisect
        import numpy as np
        if i < self.ns:
            ts = self.times[i]
            if not ts:
                return 0.0
            j = max(0, bisect.bisect_right(ts, t) - 1)
            k0, c0, c1, c2, c3 = self.keys[i][j]
            dt = t - k0
            return ((c0 * dt + c1) * dt + c2) * dt + c3
        i -= self.ns
        if i < self.nd:
            f = (t - self.dbegin) * self.drate
            f0 = int(max(0, min(len(self.dense) - 1, np.floor(f))))
            f1 = min(len(self.dense) - 1, f0 + 1)
            a = f - f0
            return float(self.dense[f0, i] * (1 - a) + self.dense[f1, i] * a)
        i -= self.nd
        return self.const[i] if i < len(self.const) else 0.0

    def sample(self, t):
        """[(path hash, class, property, values)] at t seconds from the clip start."""
        t = self.start + min(max(t, 0.0), self.length)
        out = []
        for h, cls, prop, k, size, pptr in self.bindings:
            if pptr:
                continue
            out.append((h, cls, prop, [self.curve(k + j, t) for j in range(size)]))
        return out


def clip_by_name(env, name):
    hits = env.find_named("AnimationClip", "^%s$" % re.escape(name))
    return UIClip(env, hits[0][0], hits[0][1]) if hits else None
