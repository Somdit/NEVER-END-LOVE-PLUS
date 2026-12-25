# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's 3D book of the draw intro, rendered offline (the 3DS draws it as baked frames)."""
import math
import os
import sys
import zlib

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import dev_checks
import every_ui as eu

FN = "sharedassets8.assets"
FPS = 30
S = 0.32
TW, TH = 240, 400
CANVAS_H = 1334.0
FOV = 80.0
CAM_Z = -10.0
PLANE = 100.0
PREVIEW = os.path.join(local_paths.WP, "preview", "gacha_book")
CLIPS = ("Gacha0101_start", "Gacha0101_start_loop", "Gacha0101_book_open", "Gacha0101_book_exit")


def quat_mat(q):
    x, y, z, w = q
    n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def euler_mat(e):
    """Unity's localEulerAngles (degrees): rotation Z, then X, then Y (q = qy qx qz)."""
    ax, ay, az = [math.radians(v) for v in e]
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return ry @ rx @ rz


def trs(p, r, s):
    m = np.eye(4)
    m[:3, :3] = r * np.array(s)[None, :]
    m[:3, 3] = p
    return m


class Node:
    def __init__(self, pid, name, parent, pos, rot, scl, active):
        self.pid, self.name, self.parent = pid, name, parent
        self.pos0, self.rot0, self.scl0, self.active0 = pos, rot, scl, active
        self.children = []
        self.path = ""
        self.mesh = None
        self.reset()

    def reset(self):
        self.pos, self.rotm, self.scl, self.active = list(self.pos0), quat_mat(self.rot0), list(self.scl0), self.active0


class Scene:
    def __init__(self):
        self.env = eu.Env()
        self.objs = self.env.objects(FN)
        self.tt = {}
        self.nodes = {}
        root = None
        for pid, o in self.objs.items():
            if o.type.name not in ("RectTransform", "Transform"):
                continue
            t = self.T(pid)
            go = self.T(t["m_GameObject"]["m_PathID"])
            if go["m_Name"] == "Gacha0101" and o.type.name == "RectTransform":
                root = pid
        self.root = self.build(root, None, "")
        self.by_path = {n.path: n for n in self.nodes.values()}
        self.hash = {eu.crc(p): n for p, n in self.by_path.items()}
        self.meshes, self.mats, self.texs = {}, {}, {}

    def T(self, pid):
        if pid not in self.tt:
            self.tt[pid] = self.objs[pid].read_typetree()
        return self.tt[pid]

    def build(self, pid, parent, path):
        t = self.T(pid)
        go = self.T(t["m_GameObject"]["m_PathID"])
        p, r, s = t["m_LocalPosition"], t["m_LocalRotation"], t["m_LocalScale"]
        n = Node(pid, go["m_Name"], parent, (p["x"], p["y"], p["z"]), (r["x"], r["y"], r["z"], r["w"]),
                 (s["x"], s["y"], s["z"]), bool(go["m_IsActive"]))
        n.path = path
        self.nodes[pid] = n
        for c in go["m_Component"]:
            ref = c["component"]
            if ref.get("m_FileID", 0) or ref["m_PathID"] not in self.objs:
                continue
            co = self.objs[ref["m_PathID"]]
            if co.type.name == "SkinnedMeshRenderer":
                d = co.read_typetree()
                n.mesh = ("skin", d["m_Mesh"], d["m_Materials"][0]["m_PathID"], [b["m_PathID"] for b in d["m_Bones"]])
            elif co.type.name == "MeshRenderer":
                d = co.read_typetree()
                n.mesh = ("static", None, d["m_Materials"][0]["m_PathID"], None)
            elif co.type.name == "MeshFilter":
                d = co.read_typetree()
                n.meshref = d["m_Mesh"]
        if n.mesh and n.mesh[0] == "static":
            n.mesh = ("static", n.meshref, n.mesh[2], None)
        for ch in t["m_Children"]:
            if ch["m_PathID"] in self.objs:
                cp = (path + "/" if path else "") + self.T(self.T(ch["m_PathID"])["m_GameObject"]["m_PathID"])["m_Name"]
                n.children.append(self.build(ch["m_PathID"], n, cp))
        return n

    def mesh(self, ref):
        key = (ref["m_FileID"], ref["m_PathID"])
        if key in self.meshes:
            return self.meshes[key]
        if ref["m_FileID"]:
            v = np.array([[-0.5, -0.5, 0], [0.5, -0.5, 0], [-0.5, 0.5, 0], [0.5, 0.5, 0]], float)
            uv = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float)
            idx = np.array([[0, 3, 1], [3, 0, 2]])
            m = dict(v=v, uv=uv, idx=idx, w=None)
        else:
            o = self.objs[ref["m_PathID"]].read()
            v = np.array(o.m_Vertices, float).reshape(-1, 3)
            uv = np.array(o.m_UV0, float).reshape(-1, 2)
            idx = np.array(o.m_Indices, int).reshape(-1, 3)
            w = None
            if o.m_Skin:
                w = (np.array([s.weight for s in o.m_Skin], float), np.array([s.boneIndex for s in o.m_Skin], int))
            bp = [np.array(b.M, float).reshape(4, 4) for b in (o.m_BindPose or [])]
            m = dict(v=v, uv=uv, idx=idx, w=w, bind=bp, name=o.name)
        self.meshes[key] = m
        return m

    def material(self, pid):
        if pid in self.mats:
            return self.mats[pid]
        d = self.T(pid)
        sh = d["m_Shader"]
        _, so = self.env.resolve(FN, sh["m_FileID"], sh["m_PathID"])
        shader = so.read().m_ParsedForm.m_Name
        props = d["m_SavedProperties"]
        tex = None
        for name, te in props["m_TexEnvs"]:
            if name == "_MainTex":
                t = te["m_Texture"]
                _, to = self.env.resolve(FN, t["m_FileID"], t["m_PathID"])
                if to is not None:
                    tex = self.texture(to)
        cols = {k: np.array([c["r"], c["g"], c["b"], c["a"]], float) for k, c in props["m_Colors"]}
        flts = {k: float(v) for k, v in props["m_Floats"]}
        m = dict(name=d["m_Name"], shader=shader, tex=tex, cols=cols, flts=flts)
        self.mats[pid] = m
        return m

    def texture(self, to):
        if to.path_id not in self.texs:
            im = to.read().image.convert("RGBA")
            a = np.asarray(im.transpose(Image.FLIP_TOP_BOTTOM), dtype=np.float32) / 255.0
            self.texs[to.path_id] = a
        return self.texs[to.path_id]


class Clip:
    def __init__(self, scene, name):
        self.c = eu.clip_by_name(scene.env, name)
        self.name = name
        self.length = self.c.length
        self.loop = self.c.loop
        cl = scene.objs[eu.Env.find_named(scene.env, "AnimationClip", "^%s$" % name)[0][1]].read()
        self.attrs = [g.attribute for g in cl.m_ClipBindingConstant.genericBindings]

    def apply(self, scene, t, matprops):
        for n in scene.nodes.values():
            n.reset()
        matprops.clear()
        for (h, cls, prop, vals), attr in zip(self.c.sample(t), [a for a, b in zip(self.attrs, self.c.bindings) if not b[5]]):
            n = scene.hash.get(h)
            if n is None:
                continue
            if cls == "GameObject" and prop == "m_IsActive":
                n.active = vals[0] > 0.5
            elif cls == "Transform":
                if prop == "position":
                    n.pos = list(vals)
                elif prop == "scale":
                    n.scl = list(vals)
                elif prop == "euler":
                    n.rotm = euler_mat(vals)
                elif prop == "rotation":
                    n.rotm = quat_mat(vals)
            elif cls in (23, 137, "23", "137") or str(cls) in ("23", "137"):
                kind = attr >> 28
                key = attr & 0x0FFFFFFF
                matprops.setdefault(n.pid, {})[(key, kind)] = vals[0]


PROP_NAMES = {zlib.crc32(s.encode()) & 0x0FFFFFFF: s for s in
              ("_Color", "_MainGrdColor", "_MainGrdPower", "_MainGrdSpot", "_MainGrdRotate")}


def effective_material(m, props):
    cols = {k: v.copy() for k, v in m["cols"].items()}
    flts = dict(m["flts"])
    for (key, kind), v in (props or {}).items():
        name = PROP_NAMES.get(key)
        if name is None:
            continue
        if 4 <= kind <= 7:
            c = cols.setdefault(name, np.array([0.5, 0.5, 0.5, 1.0]))
            c[kind - 4] = v
        elif kind == 8:
            flts[name] = v
    return cols, flts


def world_matrices(scene):
    """{pid: 4x4} with Canvas01's transform (camera space -> plane) as the root's parent."""
    k = 2.0 * PLANE * math.tan(math.radians(FOV / 2)) / CANVAS_H
    canvas = trs((0.0, 0.0, CAM_Z + PLANE), np.eye(3), (k, k, k))
    out = {}

    def rec(n, parent, active):
        a = active and n.active
        m = parent @ trs(n.pos, n.rotm, n.scl)
        out[n.pid] = (m, a)
        for c in n.children:
            rec(c, m, a)
    rec(scene.root, canvas, True)
    return out


def project(pw, ss):
    """world points -> (x px, y px, view z) at the supersampled top-screen resolution."""
    z = pw[:, 2] - CAM_Z
    th = math.tan(math.radians(FOV / 2))
    asp = 750.0 / 1334.0
    xn = pw[:, 0] / (z * th * asp)
    yn = pw[:, 1] / (z * th)
    xc, yc = xn * 375.0, yn * 667.0
    x = (TW / 2.0 + xc * S) * ss
    y = (TH / 2.0 - yc * S) * ss
    return x, y, z


def sample(tex, u, v):
    h, w = tex.shape[:2]
    x = np.clip(u, 0, 1) * (w - 1)
    y = np.clip(v, 0, 1) * (h - 1)
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx = (x - x0)[:, None]
    fy = (y - y0)[:, None]
    a = tex[y0, x0] * (1 - fx) + tex[y0, x1] * fx
    b = tex[y1, x0] * (1 - fx) + tex[y1, x1] * fx
    return a * (1 - fy) + b * fy


def raster(buf, zbuf, x, y, z, uv, tri, shade, ztest, zwrite, blend, cull=True):
    """one triangle list."""
    H, W = zbuf.shape
    for i0, i1, i2 in tri:
        xs, ys = np.array([x[i0], x[i1], x[i2]]), np.array([y[i0], y[i1], y[i2]])
        area = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0])
        if abs(area) < 1e-9:
            continue
        if cull and area < 0:
            continue
        x0, x1 = int(max(0, math.floor(xs.min()))), int(min(W - 1, math.ceil(xs.max())))
        y0, y1 = int(max(0, math.floor(ys.min()))), int(min(H - 1, math.ceil(ys.max())))
        if x0 > x1 or y0 > y1:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = ((xs[1] - gx) * (ys[2] - gy) - (xs[2] - gx) * (ys[1] - gy)) / area
        w1 = ((xs[2] - gx) * (ys[0] - gy) - (xs[0] - gx) * (ys[2] - gy)) / area
        w2 = 1 - w0 - w1
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any():
            continue
        iz = np.array([1.0 / z[i0], 1.0 / z[i1], 1.0 / z[i2]])
        izp = w0 * iz[0] + w1 * iz[1] + w2 * iz[2]
        zp = 1.0 / izp
        yy, xx = np.nonzero(inside)
        zz = zp[inside]
        py, px = yy + y0, xx + x0
        if ztest:
            ok = zz <= zbuf[py, px] + 1e-6
            py, px, zz, yy, xx = py[ok], px[ok], zz[ok], yy[ok], xx[ok]
            if not len(py):
                continue
        a0, a1, a2 = w0[yy, xx] * iz[0], w1[yy, xx] * iz[1], w2[yy, xx] * iz[2]
        s = a0 + a1 + a2
        u = (a0 * uv[i0, 0] + a1 * uv[i1, 0] + a2 * uv[i2, 0]) / s
        v = (a0 * uv[i0, 1] + a1 * uv[i1, 1] + a2 * uv[i2, 1]) / s
        rgb, alpha = shade(u, v)
        if blend:
            buf[py, px] = buf[py, px] * (1 - alpha[:, None]) + rgb * alpha[:, None]
        else:
            buf[py, px] = rgb
        if zwrite:
            zbuf[py, px] = zz


def shader_fn(mat, cols, flts):
    tex = mat["tex"]
    if mat["shader"] == "Unlit/X2 Colored":
        c = cols.get("_Color", np.array([0.5, 0.5, 0.5, 0.5]))
        add = np.clip((c[:3] - 0.5) * 2, -1, 1)

        def f(u, v):
            t = sample(tex, u, v)
            return np.clip(t[:, :3] + add, 0, 1), np.clip(2 * t[:, 3] * c[3], 0, 1)
        return f, True
    c = cols.get("_Color", np.array([0.5, 0.5, 0.5, 0.5]))
    g = cols.get("_MainGrdColor", np.array([0.5, 0.5, 0.5, 1.0]))
    P, spot, rot = flts.get("_MainGrdPower", 0.0), flts.get("_MainGrdSpot", 0.5), flts.get("_MainGrdRotate", 0.0)
    cr, sr = math.cos(rot * math.pi), math.sin(rot * math.pi)

    def f(u, v):
        t = sample(tex, u, v)
        d = (u - 0.5) * cr + (v - 0.5) * sr + 0.5
        k = 1.0 - np.minimum(np.abs(d * P - (spot * 2 - 0.5) * P), 1.0)
        rgb = t[:, :3] + (c[:3] - 0.5) * 2 + (g[:3] - 0.5)[None, :] * 2 * k[:, None]
        return np.clip(rgb, 0, 1), np.ones(len(u))
    return f, False


def render(scene, matprops, ss=3):
    H, W = int(round(TH * ss)), TW * ss
    buf = np.zeros((H, W, 3), np.float32)
    zbuf = np.full((H, W), 1e9, np.float32)
    wm = world_matrices(scene)
    items = []
    for n in scene.nodes.values():
        if not n.mesh or not wm[n.pid][1]:
            continue
        kind, mref, matpid, bones = n.mesh
        m = scene.mesh(mref)
        mat = scene.material(matpid)
        cols, flts = effective_material(mat, matprops.get(n.pid))
        if kind == "skin" and m.get("w") is not None:
            wts, bix = m["w"]
            v4 = np.c_[m["v"], np.ones(len(m["v"]))]
            pw = np.zeros((len(v4), 3))
            for j, bpid in enumerate(bones):
                M = wm[bpid][0] @ m["bind"][j]
                sel = (bix == j) * wts
                ww = sel.sum(axis=1)
                if not ww.any():
                    continue
                pw += (v4 @ M.T)[:, :3] * ww[:, None]
        else:
            M = wm[n.pid][0]
            pw = (np.c_[m["v"], np.ones(len(m["v"]))] @ M.T)[:, :3]
        shade, transparent = shader_fn(mat, cols, flts)
        items.append((transparent, float(pw[:, 2].mean()), n, pw, m, shade))
    op = sorted([i for i in items if not i[0]], key=lambda i: i[1])
    tr = sorted([i for i in items if i[0]], key=lambda i: -i[1])
    for transparent, _, n, pw, m, shade in op + tr:
        x, y, z = project(pw, ss)
        raster(buf, zbuf, x, y, z, m["uv"], m["idx"], shade, True, not transparent, transparent)
    im = Image.fromarray((np.clip(buf, 0, 1) * 255 + 0.5).astype(np.uint8))
    return im.resize((TW, TH), Image.LANCZOS)


def clip_frames(scene, name, ss=3, step=1):
    clip = Clip(scene, name)
    n = max(1, int(round(clip.length * FPS)))
    out = []
    mp = {}
    for f in range(0, n, step):
        clip.apply(scene, f / float(FPS), mp)
        out.append(render(scene, mp, ss))
    return out, clip


PLAYED = CLIPS[:3]


def pack(out_path, src=PREVIEW):
    """gbook.bin from the rendered frames: per frame 256 RGB565 colours + palette indices (median cut, Floyd-Steinberg), identical frames stored once (cards_mode.cpp reads it)."""
    import struct
    counts, slots, table, seen = [], [], [], {}
    for name in PLAYED:
        n = 0
        while os.path.exists(os.path.join(src, "%s_%03d.png" % (name, n))):
            n += 1
        counts.append(n)
        for k in range(n):
            im = Image.open(os.path.join(src, "%s_%03d.png" % (name, k))).convert("RGB")
            q = im.quantize(256, method=Image.MEDIANCUT, dither=Image.FLOYDSTEINBERG)
            pal = np.array(q.getpalette()[:768], np.uint32).reshape(-1, 3)
            pal = np.pad(pal, ((0, 256 - len(pal)), (0, 0)))
            p565 = ((pal[:, 0] >> 3) << 11 | (pal[:, 1] >> 2) << 5 | (pal[:, 2] >> 3)).astype("<u2")
            data = p565.tobytes() + np.asarray(q, np.uint8).tobytes()
            assert len(data) == 512 + TW * TH
            if data not in seen:
                seen[data] = len(slots)
                slots.append(data)
            table.append(seen[data])
    with open(out_path, "wb") as f:
        f.write(b"GBK1" + struct.pack("<HHHHHH", TW, TH, counts[0], counts[1], counts[2], len(slots)))
        f.write(struct.pack("<%dH" % len(table), *table))
        for d in slots:
            f.write(d)
    size = os.path.getsize(out_path)
    print("gbook.bin: frames %s, %d slots, %d bytes (%.1f MB/s at 30 fps)" % (counts, len(slots), size,
                                                                              (512 + TW * TH) * 30 / 1e6))
    return counts, len(slots), size


def main(argv):
    if argv and argv[0] == "pack":
        pack(argv[1] if len(argv) > 1 else os.path.join(local_paths.WP, "ui", "gbook.bin"))
        return
    ss = int(argv[argv.index("--ss") + 1]) if "--ss" in argv else 3
    step = int(argv[argv.index("--step") + 1]) if "--step" in argv else 1
    os.makedirs(PREVIEW, exist_ok=True)
    scene = Scene()
    if argv and argv[0] == "preview":
        sheets = []
        for name in CLIPS if dev_checks.on() else PLAYED:
            fr, clip = clip_frames(scene, name, ss, step)
            print("%-24s %.3f s %3d frames (loop %s)" % (name, clip.length, len(fr), clip.loop))
            for k, im in enumerate(fr):
                im.save(os.path.join(PREVIEW, "%s_%03d.png" % (name, k * step)))
            sheets.append((name, fr))
        if not dev_checks.on():
            return
        cols = 10
        thumbs = []
        for name, fr in sheets:
            for k in range(0, len(fr), max(1, 6 // step)):
                thumbs.append((name, k * step, fr[k]))
        tw, th = 120, 200
        rows = (len(thumbs) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (tw + 4), rows * (th + 14)), (40, 40, 40))
        from PIL import ImageDraw
        dr = ImageDraw.Draw(sheet)
        for i, (name, f, im) in enumerate(thumbs):
            x, y = (i % cols) * (tw + 4), (i // cols) * (th + 14)
            sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y + 12))
            dr.text((x + 2, y), "%s %.1fs" % (name.replace("Gacha0101_", ""), f / float(FPS)), fill=(255, 255, 255))
        sheet.save(os.path.join(PREVIEW, "contact.png"))
        print("wrote", os.path.join(PREVIEW, "contact.png"))


if __name__ == "__main__":
    main(sys.argv[1:])
