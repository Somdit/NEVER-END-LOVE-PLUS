# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Assets of the arcade's 今日は何の日 scene."""
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import DATA
import sdp

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
BEMANI = os.path.join(local_paths.WORK, "tools", "bemaniutils")
OUT = os.path.join(local_paths.WORK, "arcade", "today")
GRAPHIC = os.path.join(DATA, "graphic")
LPAC = os.path.join(os.path.dirname(DATA), "modules", "lpac.dll")
W, H = 768, 1360

BACKGROUNDS = ["autumn", "spring_sakura", "spring", "xmas", "newyear", "winter"]


def load_afp(name):
    """Parse data/graphic/tex_<name>.bin with bemaniutils."""
    if BEMANI not in sys.path:
        sys.path.insert(0, BEMANI)
    from bemani.format.afp import TXP2File
    afp = TXP2File(open(os.path.join(GRAPHIC, "tex_%s.bin" % name), "rb").read())
    swf = afp.swfdata[0]
    if not swf.parsed:
        swf.parse()
    for s in afp.shapes:
        if not s.parsed:
            s.parse()
    return afp, swf


class Mat:
    """2D affine matrix, SWF layout: x' = a x + c y + tx, y' = b x + d y + ty."""

    def __init__(self, a=1.0, b=0.0, c=0.0, d=1.0, tx=0.0, ty=0.0):
        self.a, self.b, self.c, self.d, self.tx, self.ty = a, b, c, d, tx, ty

    @staticmethod
    def of(m):
        if m is None:
            return Mat()
        return Mat(m.a, m.b, m.c, m.d, m.tx, m.ty)

    def then(self, p):
        """Apply self first, then parent p."""
        return Mat(self.a * p.a + self.b * p.c, self.a * p.b + self.b * p.d,
                   self.c * p.a + self.d * p.c, self.c * p.b + self.d * p.d,
                   self.tx * p.a + self.ty * p.c + p.tx, self.tx * p.b + self.ty * p.d + p.ty)

    def pt(self, x, y):
        return (self.a * x + self.c * y + self.tx, self.b * x + self.d * y + self.ty)


class Obj:
    __slots__ = ("char", "mat", "mult", "add", "blend", "name", "origin")


class Movie:
    """Static display-list evaluation of an AFP movie."""

    def __init__(self, name):
        self.name = name
        self.afp, self.swf = load_afp(name)
        self.defs = {}
        self._collect(self.swf.tags)
        self.shapes = {n: self.afp.shapes[i] for i, n in enumerate(self.afp.shapemap.entries)}
        self.sheets = {t.name: t.img.convert("RGBA") for t in self.afp.textures if t.img is not None}
        self.regions = {}
        for i, n in enumerate(self.afp.regionmap.entries):
            r = self.afp.texture_to_region[i]
            self.regions[n] = (self.afp.texturemap.entries[r.textureno], r.left / 2, r.top / 2, r.right / 2, r.bottom / 2)

    def _collect(self, tags):
        for t in tags:
            cls = type(t).__name__
            if cls in ("AP2ShapeTag", "AP2DefineSpriteTag", "AP2ImageTag"):
                self.defs[t.id] = t
            if cls == "AP2DefineSpriteTag":
                self._collect(t.tags)

    @staticmethod
    def scripted(sprite):
        """True if the sprite runs ActionScript beyond stop/goto (random particles)."""
        for t in sprite.tags:
            if type(t).__name__ == "AP2DoActionTag":
                acts = [a for a in getattr(t.bytecode, "actions", [])]
                if any("random" in str(a) or "SET_MEMBER" in str(a) for a in acts):
                    return True
        return False

    def display_list(self, tags, frames, frame):
        """Depth -> Obj after applying the frames 0..frame (actions ignored)."""
        dl = {}
        for fi in range(min(frame, len(frames) - 1) + 1):
            f = frames[fi]
            for t in tags[f.start_tag_offset:f.start_tag_offset + f.num_tags]:
                cls = type(t).__name__
                if cls == "AP2RemoveObjectTag":
                    dl.pop(t.depth, None)
                elif cls == "AP2PlaceObjectTag":
                    o = dl.get(t.depth) if t.update else None
                    if o is None:
                        if t.source_tag_id is None:
                            continue
                        o = Obj()
                        o.char, o.mat, o.mult, o.add, o.blend, o.name, o.origin = None, Mat(), None, None, 0, None, None
                    if t.source_tag_id is not None:
                        o.char = t.source_tag_id
                    if t.transform is not None:
                        o.mat = Mat.of(t.transform)
                    if t.mult_color is not None:
                        o.mult = t.mult_color
                    if t.add_color is not None:
                        o.add = t.add_color
                    if t.blend:
                        o.blend = t.blend
                    if t.movie_name:
                        o.name = t.movie_name
                    if t.rotation_origin is not None:
                        o.origin = t.rotation_origin
                    dl[t.depth] = o
        return dl

    def walk(self, frame, hidden=(), labels=None):
        """Yield (shape, world matrix, mult rgba, add rgba, blend, path) in draw order."""
        labels = labels or {}

        def rec(tags, frames, f, parent, pmul, padd, pblend, path):
            dl = self.display_list(tags, frames, f)
            for d in sorted(dl):
                o = dl[d]
                p = (path + "/" + o.name) if o.name else path + "/d%d" % d
                key = p.lstrip("/")
                if key in hidden:
                    continue
                m = o.mat
                if o.origin is not None:
                    m = Mat(m.a, m.b, m.c, m.d, *m.pt(-o.origin.x, -o.origin.y))
                world = m.then(parent)
                mul = [1, 1, 1, 1] if o.mult is None else [o.mult.r, o.mult.g, o.mult.b, o.mult.a]
                add = [0, 0, 0, 0] if o.add is None else [o.add.r, o.add.g, o.add.b, o.add.a]
                mul2 = [mul[i] * pmul[i] for i in range(4)]
                add2 = [add[i] * pmul[i] + padd[i] for i in range(4)]
                blend = o.blend if o.blend not in (0, 1, 2) else pblend
                ch = self.defs.get(o.char)
                if ch is None:
                    continue
                if type(ch).__name__ == "AP2ShapeTag":
                    yield ch.reference, world, mul2, add2, blend, key
                elif type(ch).__name__ == "AP2DefineSpriteTag":
                    cf = labels.get(key, frame)
                    if isinstance(cf, str):
                        cf = ch.labels[cf]
                    yield from rec(ch.tags, ch.frames, cf, world, mul2, add2, blend, p)

        yield from rec(self.swf.tags, self.swf.frames, frame, Mat(), [1, 1, 1, 1], [0, 0, 0, 0], 0, "")


    def draw(self, frame=0, hidden=(), labels=None):
        canvas = np.zeros((H, W, 3), np.float32)
        for shape_name, world, mul, add, blend, path in self.walk(frame, hidden, labels):
            shape = self.shapes[shape_name]
            for dp in shape.draw_params:
                if not dp.flags & 1:
                    continue
                if dp.region is not None and dp.flags & 2:
                    self._quad(canvas, shape, dp, world, mul, add, blend)
                elif dp.flags & 8 and dp.blend is not None:
                    self._rect(canvas, shape, dp, world, mul, add, blend)
        return Image.fromarray(np.clip(canvas * 255 + 0.5, 0, 255).astype(np.uint8), "RGB")

    def _composite(self, canvas, src, x0, y0, mul, add, blend):
        """src: float RGBA array placed at (x0, y0) on the canvas."""
        h, w = src.shape[:2]
        rgb = src[..., :3] * np.array(mul[:3], np.float32) + np.array(add[:3], np.float32)
        a = np.clip(src[..., 3:4] * mul[3] + add[3], 0, 1)
        rgb = np.clip(rgb, 0, 1)
        dst = canvas[y0:y0 + h, x0:x0 + w]
        if blend == 8:
            dst += rgb * a
            np.clip(dst, 0, 1, out=dst)
        else:
            dst *= (1 - a)
            dst += rgb * a

    def _bbox(self, pts):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, y0 = max(0, int(math.floor(min(xs)))), max(0, int(math.floor(min(ys))))
        x1, y1 = min(W, int(math.ceil(max(xs)))), min(H, int(math.ceil(max(ys))))
        return x0, y0, x1, y1

    def _quad(self, canvas, shape, dp, world, mul, add, blend):
        sheet_name = self.regions[dp.region][0]
        sheet = self.sheets.get(sheet_name)
        if sheet is None:
            return
        sw, sh = sheet.size
        idx = dp.vertexes
        vs = [world.pt(shape.vertex_points[i].x, shape.vertex_points[i].y) for i in idx]
        uv = [(shape.tex_points[i].x * sw, shape.tex_points[i].y * sh) for i in idx]
        x0, y0, x1, y1 = self._bbox(vs)
        if x1 <= x0 or y1 <= y0:
            return
        (ax, ay), (bx, by), (cx, cy) = vs[0], vs[1], vs[2]
        m = np.array([[ax, ay, 1], [bx, by, 1], [cx, cy, 1]], np.float64)
        if abs(np.linalg.det(m)) < 1e-9:
            return
        us = np.linalg.solve(m, np.array([uv[0][0], uv[1][0], uv[2][0]]))
        vv = np.linalg.solve(m, np.array([uv[0][1], uv[1][1], uv[2][1]]))
        coeffs = (us[0], us[1], us[0] * (x0 + 0.5) + us[1] * (y0 + 0.5) + us[2] - 0.5,
                  vv[0], vv[1], vv[0] * (x0 + 0.5) + vv[1] * (y0 + 0.5) + vv[2] - 0.5)
        coeffs = (coeffs[0], coeffs[1], coeffs[2] + 0.5, coeffs[3], coeffs[4], coeffs[5] + 0.5)
        img = sheet.transform((x1 - x0, y1 - y0), Image.AFFINE, coeffs, resample=Image.BILINEAR)
        src = np.asarray(img, np.float32) / 255.0
        mask = Image.new("L", (x1 - x0, y1 - y0), 0)
        hull = _hull([(x - x0, y - y0) for x, y in set(vs)])
        if len(hull) >= 3:
            ImageDraw.Draw(mask).polygon(hull, fill=255)
        src = src.copy()
        src[..., 3] *= np.asarray(mask, np.float32) / 255.0
        self._composite(canvas, src, x0, y0, mul, add, blend)

    def _rect(self, canvas, shape, dp, world, mul, add, blend):
        vs = [world.pt(p.x, p.y) for p in shape.vertex_points]
        x0, y0, x1, y1 = self._bbox(vs)
        if x1 <= x0 or y1 <= y0:
            return
        c = dp.blend
        src = np.empty((y1 - y0, x1 - x0, 4), np.float32)
        src[...] = (c.r, c.g, c.b, c.a)
        self._composite(canvas, src, x0, y0, mul, add, blend)


    def layers(self, frame=0, hidden=()):
        lines = ["movie %s: stage %dx%d, %.0f fps, root %d frames" % (
            self.swf.name, self.swf.location.right, self.swf.location.bottom, self.swf.fps, len(self.swf.frames))]
        lines.append("texture sheets: " + ", ".join("%s %dx%d" % (n, im.size[0], im.size[1]) for n, im in sorted(self.sheets.items())))
        lines.append("regions (sheet, x0 y0 x1 y1 px): " + "; ".join(
            "%s %s %g %g %g %g" % (n, r[0], r[1], r[2], r[3], r[4]) for n, r in self.regions.items()))
        lines.append("")

        def rec(tags, frames, ind, path):
            dl = self.display_list(tags, frames, frame)
            for d in sorted(dl):
                o = dl[d]
                ch = self.defs.get(o.char)
                p = (path + "/" + o.name) if o.name else path + "/d%d" % d
                info = "d%-4d %s @(%.0f,%.0f)" % (d, ("'%s'" % o.name) if o.name else "", o.mat.tx, o.mat.ty)
                if (o.mat.a, o.mat.b, o.mat.c, o.mat.d) != (1, 0, 0, 1):
                    info += " m(%.2f %.2f %.2f %.2f)" % (o.mat.a, o.mat.b, o.mat.c, o.mat.d)
                if o.mult is not None and o.mult.a != 1:
                    info += " alpha %.2f" % o.mult.a
                if o.blend:
                    info += " blend %d%s" % (o.blend, " (add)" if o.blend == 8 else "")
                if p.lstrip("/") in hidden:
                    info += " [hidden in this render]"
                if ch is None:
                    lines.append(ind + info + " ?")
                    continue
                if type(ch).__name__ == "AP2ShapeTag":
                    s = self.shapes[ch.reference]
                    regs = [dp.region or ("rect(%.2f,%.2f,%.2f)" % (dp.blend.r, dp.blend.g, dp.blend.b)
                                          if dp.blend is not None else "rect(?)") for dp in s.draw_params]
                    lines.append(ind + info + " shape %s [%s]" % (ch.reference, ", ".join(regs)))
                else:
                    tag = "sprite %d: %d frames" % (ch.id, len(ch.frames))
                    if ch.labels:
                        tag += " labels %s" % dict(ch.labels)
                    if self.scripted(ch):
                        tag += " SCRIPTED (ActionScript moves it every frame)"
                    lines.append(ind + info + " " + tag)
                    if len(lines) < 4000:
                        rec(ch.tags, ch.frames, ind + "  ", p)
        rec(self.swf.tags, self.swf.frames, "", "")
        return "\n".join(lines) + "\n"


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def cmd_bg(frame=0):
    out = os.path.join(OUT, "bg")
    os.makedirs(os.path.join(out, "tex"), exist_ok=True)
    jobs = [(n, n, (), None) for n in BACKGROUNDS]
    jobs += [("cmn_bg", "wallpaper", ("ins_mc_main/mc_bg_summer",), {"ins_mc_main/mc_bg": "nrm"}),
             ("cmn_bg", "wallpaper_summer", ("ins_mc_main/mc_bg",), None),
             ("bg_common", "bg_common", (), None)]
    done = set()
    for src, dst, hidden, labels in jobs:
        mv = Movie(src)
        if src not in done:
            for k, (n, im) in enumerate(sorted(mv.sheets.items())):
                im.save(os.path.join(out, "tex", "%s_%s.png" % (src, n)))
            done.add(src)
        suffix = "" if frame == 0 else "_f%d" % frame
        img = mv.draw(frame, hidden, labels)
        p = os.path.join(out, dst + suffix + ".png")
        img.save(p)
        open(os.path.join(out, dst + "_layers.txt"), "w", encoding="utf-8").write(mv.layers(frame, hidden))
        print(p, img.size)


def seam(pcm, ch, loop, n=2048):
    """Correlation between the last n frames and the n frames before the loop start (1.0 = the end continues seamlessly into the loop start)."""
    a = np.asarray(pcm, np.float64).reshape(-1, ch)
    if loop is None or loop < n or loop > len(a):
        return None
    end = a[-n:].ravel()
    pre = a[loop - n:loop].ravel()
    if not end.std() or not pre.std():
        return None
    return float(np.corrcoef(end, pre)[0, 1]), float(np.abs(end - pre).max())


def decode(pack, name, dst):
    path = os.path.join(sdp.SOUND, pack)
    kind, ents = sdp.read_pack(path)
    e = next(x for x in ents if x.name == name)
    with open(path, "rb") as f:
        f.seek(e.off)
        pcm = e.decode(f.read(e.size))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    sdp.write_wav(dst, pcm, e.channels, e.rate)
    frames = len(pcm) // e.channels
    loop = None if e.loop == 0xFFFFFFFF else e.loop
    s = seam(pcm, e.channels, loop)
    print("%s: %s/%s id %d codec %d, %d Hz, %d ch, %d frames (%.3f s), vol %d, loop %s%s" % (
        "work/" + os.path.relpath(dst, local_paths.WORK).replace(os.sep, "/"), pack, name, e.id, e.group, e.rate, e.channels, frames, frames / e.rate,
        e.vol, "none" if loop is None else "%d..%d (start %.3f s, end = end of data)" % (loop, frames, loop / e.rate),
        "" if s is None else ", seam corr %.4f maxdiff %.0f" % s))
    if loop is not None and loop > 50000:
        a = np.asarray(pcm, np.float64).reshape(-1, e.channels)
        base = [seam(pcm, e.channels, k)[0] for k in (loop // 2, loop // 3, (loop + frames) // 2) if seam(pcm, e.channels, k)]
        print("   baseline corr at unrelated positions: %s" % ", ".join("%.3f" % b for b in base))


def cmd_bgm():
    out = os.path.join(OUT, "bgm")
    decode("wave_bgm01.sdp", "BGM_020", os.path.join(out, "today_theme.wav"))
    decode("wave_bgm01.sdp", "BGM_021", os.path.join(out, "today_theme_rinko.wav"))
    decode("wave_bgm01.sdp", "BGM_022", os.path.join(out, "today_theme_nene.wav"))
    decode("wave_se6.sdp", "SE_FALL", os.path.join(out, "se_gaya.wav"))


class Dll:
    def __init__(self, path=LPAC):
        self.data = open(path, "rb").read()
        pe = struct.unpack_from("<I", self.data, 0x3C)[0]
        nsec = struct.unpack_from("<H", self.data, pe + 6)[0]
        opt = struct.unpack_from("<H", self.data, pe + 20)[0]
        self.base = struct.unpack_from("<I", self.data, pe + 24 + 28)[0]
        self.secs = []
        for i in range(nsec):
            o = pe + 24 + opt + i * 40
            vs, va, rs, ro = struct.unpack_from("<IIII", self.data, o + 8)
            self.secs.append((va, rs, ro))

    def off(self, v):
        r = v - self.base
        for va, rs, ro in self.secs:
            if va <= r < va + rs:
                return ro + r - va
        raise ValueError(hex(v))

    def u32(self, v):
        return struct.unpack_from("<I", self.data, self.off(v))[0]

    def f32(self, v):
        return struct.unpack_from("<f", self.data, self.off(v))[0]

    def s(self, v):
        try:
            o = self.off(v)
        except ValueError:
            return None
        return self.data[o:self.data.find(b"\0", o)].decode("cp932", "replace")


def cmd_tables():
    d = Dll()
    print("camera views (lpac.dll 0x1025ed40, 0x20 bytes: eye xyz, target xyz, vertical fov deg, flags;"
          " flag 1 adds the girl's height offset to eye.y and target.y):")
    names = ["VIEW_PLANE", "VIEW_CHR_FRONT_MID", "VIEW_CHR_WALK_SIDE_MID", "VIEW_CHR_SP_TODAY", "VIEW_CHR_FRONT_FAR"]
    for i, n in enumerate(names):
        v = 0x1025ed40 + i * 0x20
        f = [d.f32(v + k) for k in range(0, 0x1C, 4)]
        print("  %d %-24s eye (%g, %g, %g) target (%g, %g, %g) fov %g flags %d" % (i, n, *f, d.u32(v + 0x1C)))
    ref = struct.unpack_from("<d", d.data, d.off(0x101c6ed8))[0]
    hs = [d.f32(0x101c6ee8), d.f32(0x101c6ee4), d.f32(0x101c6ee0)]
    print("  girl height offsets (0x10100ce0): " + ", ".join(
        "%s %+.3f" % (g, h - ref) for g, h in zip(("Manaka", "Rinko", "Nene"), hs)) + " cm")
    print("  projection (0x100133d0): height = 2 tan(fov/2), width = height x %.6f (= 768/1360), no lens shift"
          % d.f32(0x1021a980))
    eye, at = np.array([0, 133, 230.]), np.array([0, 113, 0.])
    fwd = (at - eye) / np.linalg.norm(at - eye)
    up = np.cross(fwd, np.cross(np.array([0, 1, 0.]), fwd))
    t = math.tan(math.radians(15))
    ys = []
    for sy in (-1, 1):
        r = fwd + up / np.linalg.norm(up) * sy * t
        ys.append(eye[1] + r[1] * (-eye[2] / r[2]))
    r = fwd + np.cross(np.array([0, 1, 0.]), fwd) / np.linalg.norm(np.cross(np.array([0, 1, 0.]), fwd)) * t * W / H
    xh = abs(eye[0] + r[0] * (-eye[2] / r[2]))
    print("  VIEW_CHR_SP_TODAY at the girl's plane z=0 (Manaka): y %.1f..%.1f cm, x +-%.1f cm, distance %.1f, pitch %.2f deg down"
          % (ys[0], ys[1], xh, np.linalg.norm(at - eye), math.degrees(math.asin(-fwd[1]))))
    print()
    print("bgSet table (0x102ab298, 0x20 bytes: spot, name, texture, season mask, time mask, ?, ?, SE index):")
    v = 0x102ab298
    while d.u32(v + 4):
        row = [d.u32(v + k) for k in range(0, 0x20, 4)]
        nm = d.s(row[1])
        if nm in BACKGROUNDS:
            print("  %-16s %-14s %-18s season %d time %d %d %d SE %d" % (d.s(row[0]), nm, d.s(row[2]), *row[3:8]))
        v += 0x20
    print()
    print("BGM aliases (0x1025f060 names, 0x1025f06c resolvers):")
    print("  CHR_THEME       -> ids %s (0x101c71e8, by girl)" % [d.u32(0x101c71e8 + 4 * i) for i in range(3)])
    print("  CHR_TODAY_THEME -> ids %s (0x101c71f4, by girl)" % [d.u32(0x101c71f4 + 4 * i) for i in range(3)])
    print("  SE_GAYA         -> current background row +0x1c (SE table index)")
    print("  SE table (0x102a9d50, 0x10 bytes) index 248: %s, 241: %s, 244-246: %s" % (
        d.s(d.u32(0x102a9d50 + 248 * 16)), d.s(d.u32(0x102a9d50 + 241 * 16)),
        [d.s(d.u32(0x102a9d50 + k * 16)) for k in (244, 245, 246)]))


WALL_MOVIE = "bg_common"
WALL_STAR_FRAME = 22
WALL_BAND = (260, 585)
WALL_HIDDEN = ("ins_mc_main/mc_bg_summer",)


def wallpaper_instances(mv):
    """{instance name: (x placed in the movie, timeline length)} of the 24 symbols."""
    root = mv.display_list(mv.swf.tags, mv.swf.frames, 0)
    main = next(mv.defs[o.char] for o in root.values() if o.name == "ins_mc_main")
    out = {}
    for o in mv.display_list(main.tags, main.frames, 0).values():
        if o.name and o.name.startswith(("ins_mc_plus_", "ins_mc_heart_")):
            out[o.name] = (o.mat.tx, len(mv.defs[o.char].frames))
    return out


def wallpaper_state(mv, seed):
    """one moment of the running screen: {instance: (x, frame)} like lpac.dll draws it."""
    import random
    rnd = random.Random(seed)
    return {n: (rnd.randrange(W), rnd.randrange(length))
            for n, (_, length) in sorted(wallpaper_instances(mv).items())}


def wallpaper_draw(mv, state):
    """768x1360 RGB still for `state` (wallpaper_state)."""
    insts = wallpaper_instances(mv)
    labels = {"ins_mc_main": 0}
    if mv.name == "cmn_bg":
        labels["ins_mc_main/mc_bg"] = "nrm"
    labels.update({"ins_mc_main/" + n: f for n, (x, f) in state.items()})
    canvas = np.zeros((H, W, 3), np.float32)
    boxes = {}
    for shape_name, world, mul, add, blend, path in mv.walk(WALL_STAR_FRAME, WALL_HIDDEN, labels):
        parts = path.split("/")
        if len(parts) > 1 and parts[1] in state:
            n = parts[1]
            world = Mat(world.a, world.b, world.c, world.d, world.tx + state[n][0] - insts[n][0], world.ty)
            pts = [world.pt(p.x, p.y) for p in mv.shapes[shape_name].vertex_points]
            boxes[n] = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        shape = mv.shapes[shape_name]
        for dp in shape.draw_params:
            if not dp.flags & 1:
                continue
            if dp.region is not None and dp.flags & 2:
                mv._quad(canvas, shape, dp, world, mul, add, blend)
            elif dp.flags & 8 and dp.blend is not None:
                mv._rect(canvas, shape, dp, world, mul, add, blend)
    return Image.fromarray(np.clip(canvas * 255 + 0.5, 0, 255).astype(np.uint8), "RGB"), boxes


def wallpaper_score(boxes, band=WALL_BAND):
    """symbols whose centre is inside the band (x 40..728), the lime ('_green') ones counted extra (the footage shows mostly lime pluses), minus overlaps between them."""
    top, h = band
    inside = []
    green = 0
    for name, (x0, y0, x1, y1) in boxes.items():
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if 40 <= cx <= W - 40 and top + 30 <= cy <= top + h - 30:
            inside.append((x0, y0, x1, y1))
            green += name.endswith("_green")
    over = 0.0
    for i in range(len(inside)):
        for j in range(i + 1, len(inside)):
            a, b = inside[i], inside[j]
            ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
            small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
            over += ix * iy / small
    return min(len(inside), 9) + min(green, 4) - 4 * over, len(inside), over


def wallpaper_static(seed=None, tries=400):
    """the running wallpaper as one still -> wallpaper_static.png (768x1360)."""
    out = os.path.join(OUT, "bg")
    mv = Movie(WALL_MOVIE)
    if seed is None:
        insts = wallpaper_instances(mv)
        best = None
        for s in range(tries):
            st = wallpaper_state(mv, s)
            boxes = {}
            for n, (x, f) in st.items():
                for shape_name, world, mul, add, blend, path in mv.walk(
                        0, WALL_HIDDEN, {"ins_mc_main": 0, "ins_mc_main/" + n: f}):
                    if path.split("/")[1:2] == [n]:
                        pts = [world.pt(p.x, p.y) for p in mv.shapes[shape_name].vertex_points]
                        dx = x - insts[n][0]
                        boxes[n] = (min(p[0] for p in pts) + dx, min(p[1] for p in pts),
                                    max(p[0] for p in pts) + dx, max(p[1] for p in pts))
            sc = wallpaper_score(boxes)
            if best is None or sc[0] > best[0][0]:
                best = (sc, s)
        (score, n_in, over), seed = best
        print("wallpaper seed %d: %d symbols in the band, overlap %.2f" % (seed, n_in, over))
    img, boxes = wallpaper_draw(mv, wallpaper_state(mv, seed))
    p = os.path.join(out, "wallpaper_static.png")
    img.save(p)
    print(p, img.size, "seed", seed)
    return p


WALL_NLPP_SIZE = (672, 512)
WALL_STAGE_CENTRE_Y = H / 2
WALL_SYMBOL_HIDE = ("ins_mc_main/d3", "ins_mc_main/d4")


def wallpaper_scale():
    import today_framing as tf
    return tf.wallpaper_scale(tf.today_camera(1, 1))


def wallpaper_wide_layout(mv, seed, cw):
    """one moment of the wide stage: [(instance, x, frame)], round(cw / 768) passes."""
    import random
    rnd = random.Random(seed)
    insts = sorted(wallpaper_instances(mv).items())
    passes = max(1, int(round(cw / W)))
    return [(n, rnd.randrange(cw), rnd.randrange(length)) for _ in range(passes) for n, (_, length) in insts]


def wallpaper_wide_walk(mv, layout, oy):
    """yield (shape, world, mul, add, blend, path, layout index) for the layout's symbols."""
    insts = wallpaper_instances(mv)
    for k, (n, x, f) in enumerate(layout):
        for shape_name, world, mul, add, blend, path in mv.walk(
                0, WALL_HIDDEN + WALL_SYMBOL_HIDE, {"ins_mc_main": 0, "ins_mc_main/" + n: f}):
            if path.split("/")[1:2] != [n]:
                continue
            world = Mat(world.a, world.b, world.c, world.d, world.tx + x - insts[n][0], world.ty + oy)
            yield shape_name, world, mul, add, blend, path, k


def wallpaper_wide_score(mv, layout, oy, s):
    """symbols whose centre lands in her screen's window (weight 1) or the top screen's window (0.5), lime ones counted 1.5x, minus overlaps among them."""
    import today_framing as tf
    boxes = {}
    for shape_name, world, mul, add, blend, path, k in wallpaper_wide_walk(mv, layout, oy):
        pts = [world.pt(p.x, p.y) for p in mv.shapes[shape_name].vertex_points]
        b = (min(p[0] for p in pts) * s, min(p[1] for p in pts) * s,
             max(p[0] for p in pts) * s, max(p[1] for p in pts) * s)
        o = boxes.get(k)
        boxes[k] = b if o is None else (min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3]))
    score, shown = 0.0, []
    for k, (x0, y0, x1, y1) in boxes.items():
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for (wx0, wy0, wx1, wy1), wt in ((tf.BOTTOM_WINDOW, 1.0), (tf.TOP_WINDOW, 0.5)):
            if wx0 + 8 <= cx <= wx1 - 8 and wy0 + 8 <= cy <= wy1 - 8:
                score += wt * (1.5 if layout[k][0].endswith("_green") else 1.0)
                shown.append((x0, y0, x1, y1))
    over = 0.0
    for i in range(len(shown)):
        for j in range(i + 1, len(shown)):
            a, b = shown[i], shown[j]
            ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
            small = max(1e-6, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))
            over += ix * iy / small
    return score - 3 * over, len(shown), over


def wallpaper_nlpp(seed=None, tries=300):
    """the wallpaper picture for NLPP (672x512, displayed orientation) -> bg/wallpaper_nlpp.png, and bg/wallpaper_nlpp_windows.png with the two screens marked."""
    global W, H
    import today_framing as tf
    out = os.path.join(OUT, "bg")
    os.makedirs(out, exist_ok=True)
    s = wallpaper_scale()
    pw, ph = WALL_NLPP_SIZE
    cw, ch = int(math.ceil(pw / s)), int(math.ceil(ph / s))
    oy = int(round(ch / 2 - WALL_STAGE_CENTRE_Y))
    mv = Movie(WALL_MOVIE)
    names = tuple("ins_mc_main/" + n for n in wallpaper_instances(mv))
    base = np.asarray(mv.draw(WALL_STAR_FRAME, WALL_HIDDEN + names + ("ins_mc_main/d4",)), np.float32) / 255.0
    col = np.median(base, axis=1)
    rows = np.clip(np.arange(ch) - oy, 0, H - 1)
    canvas = np.repeat(col[rows][:, None, :], cw, axis=1).astype(np.float32)
    if seed is None:
        best = None
        for sd in range(tries):
            sc = wallpaper_wide_score(mv, wallpaper_wide_layout(mv, sd, cw), oy, s)
            if best is None or sc[0] > best[0][0]:
                best = (sc, sd)
        (score, n_in, over), seed = best
        print("wallpaper (NLPP) seed %d: %d symbols on the screens, overlap %.2f" % (seed, n_in, over))
    layout = wallpaper_wide_layout(mv, seed, cw)
    saved = W, H
    W, H = cw, ch
    try:
        for shape_name, world, mul, add, blend, path, k in wallpaper_wide_walk(mv, layout, oy):
            shape = mv.shapes[shape_name]
            for dp in shape.draw_params:
                if not dp.flags & 1:
                    continue
                if dp.region is not None and dp.flags & 2:
                    mv._quad(canvas, shape, dp, world, mul, add, blend)
                elif dp.flags & 8 and dp.blend is not None:
                    mv._rect(canvas, shape, dp, world, mul, add, blend)
    finally:
        W, H = saved
    wide = Image.fromarray(np.clip(canvas * 255 + 0.5, 0, 255).astype(np.uint8), "RGB")
    pic = wide.resize((pw, ph), Image.LANCZOS)
    p = os.path.join(out, "wallpaper_nlpp.png")
    pic.save(p)
    marked = pic.copy()
    d = ImageDraw.Draw(marked)
    for box in (tf.TOP_WINDOW, tf.BOTTOM_WINDOW):
        d.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), outline=(255, 0, 0))
    marked.save(os.path.join(out, "wallpaper_nlpp_windows.png"))
    print(p, pic.size, "seed", seed, "scale %.4f NLPP px per arcade px, stage %dx%d" % (s, cw, ch))
    return p


def main(argv):
    cmd = argv[0] if argv else "all"
    frame = int(argv[argv.index("--frame") + 1]) if "--frame" in argv else 0
    if cmd == "wallpaper":
        wallpaper_nlpp()
        return
    if cmd == "wallpaper_static":
        wallpaper_static()
        return
    if cmd in ("tables", "all"):
        cmd_tables()
    if cmd in ("bgm", "all"):
        cmd_bgm()
    if cmd in ("bg", "all"):
        cmd_bg(frame)


if __name__ == "__main__":
    main(sys.argv[1:])
