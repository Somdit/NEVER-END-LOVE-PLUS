# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ 3D rooms."""
import json
import math
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import parts
import unpack_img

ROOM_RECORDS = {'m': (234, 235, 236), 'r': (240, 241, 242), 'n': (237, 238, 239), 'ks': (233,)}
SCREEN = (240, 400)


class Batch:
    """one drawable: positions (N,3) cm, triangles (M,3), uv (N,2) in SMES convention (pixel = (u * w, (1 - v) * h)), texture (H,W,3|4 uint8 array) or None, name."""

    def __init__(self, pos, tris, uv, tex, name='', alpha=False):
        self.pos = np.asarray(pos, np.float64)
        self.tris = np.asarray(tris, np.int64).reshape(-1, 3)
        self.uv = np.asarray(uv, np.float64)
        self.tex = tex
        self.name = name
        self.alpha = alpha
        self.tex2 = None
        self.uv2 = None
        self.cull = None
        self.vcol = None


def read_pack(rec, img=None):
    img = img or unpack_img.Img(unpack_img.DEFAULT_IMG)
    p, ents = parts.read_part(img, rec)
    return p, ents


def pack_textures(strtab, ents):
    """MDL texi list order -> [(name, w, h, fmt, RGBA array)]."""
    mdl = parts.seri_read(next(d for t, n, d in ents if t == 'MDL '))
    out = []
    for e in mdl.get(strtab, 'texi')[2]:
        tag, name, data = ents[e - 1]
        s = parts.seri_read(data)
        w, h, fmt, tex = (s.get(strtab, k) for k in ('w', 'h', 'format', 'tex'))
        if fmt in parts.TEXI_FORMATS:
            arr = np.asarray(parts.decode_tex(ents[tex - 1][2], w, h, fmt).convert('RGBA'))
        else:
            arr = np.tile(np.array([200, 0, 200, 255], np.uint8), (h, w, 1))
        out.append((name, w, h, fmt, arr))
    return out


VERTEX8 = np.dtype([('pos', '<f4', 3), ('nrm', '<f4', 3), ('tan', '<f4', 3), ('uv', '<f4', 2),
                    ('uv2', '<f4', 2), ('idx', 'u1', 4), ('w', '<f4', 4)])


def parse_smes_any(d):
    """like parts.parse_smes, but reads 8-attribute (72-byte) vertices too."""
    magic, bto, n = struct.unpack_from('<4sII', d, 0)
    out = []
    for i in range(n):
        one, bo, nattr, nv, vbo, primo, zero, mat = struct.unpack_from('<8I', d, 12 + 32 * i)
        dt = parts.VERTEX if nattr == 7 else VERTEX8
        if nattr not in (7, 8):
            raise ValueError('SMES mesh %d: %d attributes' % (i, nattr))
        verts = np.frombuffer(d, dt, nv, vbo).copy()
        groups, p, cur = [], primo, None
        while True:
            tag, size = struct.unpack_from('<4sI', d, p)
            if tag == bytes(4):
                break
            q = p + 8
            if tag == b'SKIN':
                cur = parts.Group([], [], struct.unpack_from('<I', d, q)[0])
            elif tag == b'BONI':
                nb = struct.unpack_from('<H', d, q)[0]
                cur.boni = list(struct.unpack_from('<%dH' % nb, d, q + 2))
            elif tag == b'IDX ':
                cnt = struct.unpack_from('<H', d, q + 2)[0]
                cur.idx = np.frombuffer(d, '<u2', cnt, q + 4).copy()
                groups.append(cur)
            p = q + size
        out.append((verts, groups, mat, struct.unpack_from('<15f', d, bo), nattr))
    cnt = struct.unpack_from('<I', d, bto)[0]
    return out, list(struct.unpack_from('<%dI' % cnt, d, bto + 4))


def pack_batches(rec, img=None):
    """[Batch] of a room record, plus the textures list and the locate list."""
    if isinstance(rec, int):
        p, ents = read_pack(rec, img)
        st = p['strtab']
    else:
        st = rec.strtab
        ents = [(e.tag.decode('latin-1'), e.name, e.data) for e in rec.entries]
    texs = pack_textures(st, ents)
    meshes, _ = parse_smes_any(next(d for t, n, d in ents if t == 'SMES'))
    mats = parts.parse_smat(next(d for t, n, d in ents if t == 'SMAT'))
    out = []
    for k, (verts, groups, mat, box, nattr) in enumerate(meshes):
        ti = mats[mat].texi()
        tex = texs[ti[0]][4] if ti else None
        tris = np.concatenate([g.idx for g in groups]).reshape(-1, 3)
        alpha = texs[ti[0]][3] == 13 if ti else False
        b = Batch(verts['pos'], tris, verts['uv'], tex, 'mesh%d/mat%d/%s' % (k, mat, texs[ti[0]][0] if ti else '-'), alpha)
        if nattr == 8 and len(ti) > 1:
            b.tex2, b.uv2 = texs[ti[1]][4], verts['uv2'].astype(np.float64)
            b.name += '+' + texs[ti[1]][0]
        out.append(b)
    locate = None
    for t, n, d in ents:
        if t == 'YAML':
            s = parts.seri_read(d)
            try:
                loc = s.get(st, 'locate')
                locate = [[list(a[2]), list(b[2])] for a, b in (x[2] for x in loc[2])]
            except KeyError:
                pass
    return out, texs, locate


def look_at(eye, target, up=(0.0, 1.0, 0.0)):
    """right-handed view basis: camera looks along f, x right, y up (OpenGL convention; NLPP's frame is right-handed with y up, so +x shows on the screen's right)."""
    E, T = np.asarray(eye, float), np.asarray(target, float)
    f = T - E
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    if np.linalg.norm(r) < 1e-9:
        r = np.array([1.0, 0.0, 0.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return E, r, u, f


def sample(tex, uv, bilinear=True):
    """tex (H,W,C) uint8, uv (K,2) in SMES convention -> (K,C) float."""
    h, w = tex.shape[:2]
    x = uv[:, 0] * w - 0.5
    y = (1.0 - uv[:, 1]) * h - 0.5
    if not bilinear:
        xi = np.floor(x + 0.5).astype(np.int64) % w
        yi = np.floor(y + 0.5).astype(np.int64) % h
        return tex[yi, xi].astype(np.float64)
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    fx = (x - x0)[:, None]
    fy = (y - y0)[:, None]
    x0m, x1m = x0 % w, (x0 + 1) % w
    y0m, y1m = y0 % h, (y0 + 1) % h
    t = tex.astype(np.float64)
    return ((t[y0m, x0m] * (1 - fx) + t[y0m, x1m] * fx) * (1 - fy) +
            (t[y1m, x0m] * (1 - fx) + t[y1m, x1m] * fx) * fy)


def _clip_near(P, UV, near):
    """polygon (k,3) camera-space (depth = z), uv (k,2) clipped to z >= near."""
    outP, outU = [], []
    k = len(P)
    for i in range(k):
        a, b = P[i], P[(i + 1) % k]
        ua, ub = UV[i], UV[(i + 1) % k]
        ina, inb = a[2] >= near, b[2] >= near
        if ina:
            outP.append(a)
            outU.append(ua)
        if ina != inb:
            t = (near - a[2]) / (b[2] - a[2])
            outP.append(a + (b - a) * t)
            outU.append(ua + (ub - ua) * t)
    return outP, outU


def render(batches, eye, target, fov=20.0, size=SCREEN, cull=False, near=1.0, bg=(40, 40, 48),
           bilinear=True, up=(0.0, 1.0, 0.0), background=None, shift=(0.0, 0.0), fov_px=None):
    """perspective z-buffer raster."""
    W, H = size
    E, r, u, f = look_at(eye, target, up)
    F = ((fov_px or W) / 2) / math.tan(math.radians(fov / 2))
    img = np.empty((H, W, 3), np.float64)
    img[:] = bg if background is None else background
    zbuf = np.full((H, W), np.inf)
    for b in batches:
        d = b.pos - E
        cam = np.stack([d @ r, d @ u, d @ f], axis=1)
        att = [b.uv] + ([b.uv2] if b.tex2 is not None else []) + ([b.vcol] if b.vcol is not None else [])
        uv = np.hstack(att) if len(att) > 1 else b.uv
        kc = 4 if b.tex2 is not None else 2
        for tri in b.tris:
            P = cam[tri]
            if (P[:, 2] < near).all():
                continue
            if (P[:, 2] < near).any():
                Pl, Ul = _clip_near(P, uv[tri], near)
                if len(Pl) < 3:
                    continue
                polys = [(np.array([Pl[0], Pl[i], Pl[i + 1]]), np.array([Ul[0], Ul[i], Ul[i + 1]]))
                         for i in range(1, len(Pl) - 1)]
            else:
                polys = [(P, uv[tri])]
            for Pp, Up in polys:
                z = Pp[:, 2]
                sx = W / 2 - shift[0] + F * Pp[:, 0] / z
                sy = H / 2 + shift[1] - F * Pp[:, 1] / z
                area = (sx[1] - sx[0]) * (sy[2] - sy[0]) - (sx[2] - sx[0]) * (sy[1] - sy[0])
                if abs(area) < 1e-12:
                    continue
                if (cull if b.cull is None else b.cull) and area > 0:
                    continue
                x0 = max(int(math.floor(sx.min())), 0)
                x1 = min(int(math.ceil(sx.max())), W - 1)
                y0 = max(int(math.floor(sy.min())), 0)
                y1 = min(int(math.ceil(sy.max())), H - 1)
                if x0 > x1 or y0 > y1:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                w0 = ((sx[1] - gx) * (sy[2] - gy) - (sx[2] - gx) * (sy[1] - gy)) / area
                w1 = ((sx[2] - gx) * (sy[0] - gy) - (sx[0] - gx) * (sy[2] - gy)) / area
                w2 = 1.0 - w0 - w1
                inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
                if not inside.any():
                    continue
                iz = w0 / z[0] + w1 / z[1] + w2 / z[2]
                depth = 1.0 / np.where(inside, iz, 1.0)
                ys, xs = np.nonzero(inside)
                ys = ys + y0
                xs = xs + x0
                dep = depth[inside]
                closer = dep < zbuf[ys, xs]
                if not closer.any():
                    continue
                ys, xs, dep = ys[closer], xs[closer], dep[closer]
                a0 = (w0[inside][closer] / z[0]) * dep
                a1 = (w1[inside][closer] / z[1]) * dep
                a2 = (w2[inside][closer] / z[2]) * dep
                if b.tex is None:
                    col = np.tile([200.0, 0.0, 200.0], (len(ys), 1))
                else:
                    puv = a0[:, None] * Up[0, :2] + a1[:, None] * Up[1, :2] + a2[:, None] * Up[2, :2]
                    col = sample(b.tex, puv, bilinear)
                    if b.tex2 is not None:
                        puv2 = a0[:, None] * Up[0, 2:] + a1[:, None] * Up[1, 2:] + a2[:, None] * Up[2, 2:]
                        c2 = sample(b.tex2, puv2, bilinear)
                        col = col.copy()
                        col[:, :3] = col[:, :3] * c2[:, :3] / 255.0
                    if b.vcol is not None:
                        vc = a0[:, None] * Up[0, kc:kc + 3] + a1[:, None] * Up[1, kc:kc + 3] + a2[:, None] * Up[2, kc:kc + 3]
                        col = col.copy()
                        col[:, :3] = col[:, :3] * vc
                    if col.shape[1] == 4:
                        if b.alpha:
                            keep = col[:, 3] >= 128
                            ys, xs, dep, col = ys[keep], xs[keep], dep[keep], col[keep]
                        col = col[:, :3]
                zbuf[ys, xs] = dep
                img[ys, xs] = col
    return np.clip(img, 0, 255).astype(np.uint8)


BOTTOM = (240, 320)
TOP = (240, 400)
SCREEN_GAP = 0


def render_screens(batches, eye, target, fov=20.0, gap=SCREEN_GAP, cull=True, **kw):
    """both screens as the game composes them (top screen left, her screen right), one image (480 + gap) x 400 -> (H,W,3) uint8."""
    b = render(batches, eye, target, fov, BOTTOM, cull=cull, **kw)
    t = render(batches, eye, target, fov, TOP, cull=cull, shift=(-(TOP[0] + BOTTOM[0]) / 2 - gap, 0.0),
               fov_px=BOTTOM[0], **kw)
    out = np.zeros((TOP[1], TOP[0] + gap + BOTTOM[0], 3), np.uint8)
    out[:, :TOP[0]] = t
    y0 = (TOP[1] - BOTTOM[1]) // 2
    out[y0:y0 + BOTTOM[1], TOP[0] + gap:] = b
    return out


def render_top(batches, size=600, margin=20, cull=False):
    """orthographic plan view (looking down -y, +x right, -z up on the image)."""
    allp = np.vstack([b.pos for b in batches])
    lo, hi = allp.min(0), allp.max(0)
    return render_ortho(batches, lo, hi, size, margin)


def render_ortho(batches, lo, hi, size=600, margin=20, bg=(40, 40, 48)):
    span = max(hi[0] - lo[0], hi[2] - lo[2])
    s = (size - 2 * margin) / span
    W = int((hi[0] - lo[0]) * s) + 2 * margin
    H = int((hi[2] - lo[2]) * s) + 2 * margin
    img = np.empty((H, W, 3), np.float64)
    img[:] = bg
    zbuf = np.full((H, W), -np.inf)
    for b in batches:
        sx = margin + (b.pos[:, 0] - lo[0]) * s
        sy = margin + (b.pos[:, 2] - lo[2]) * s
        hgt = b.pos[:, 1]
        for tri in b.tris:
            X, Y, Z = sx[tri], sy[tri], hgt[tri]
            area = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0])
            if abs(area) < 1e-12:
                continue
            x0, x1 = max(int(X.min()), 0), min(int(math.ceil(X.max())), W - 1)
            y0, y1 = max(int(Y.min()), 0), min(int(math.ceil(Y.max())), H - 1)
            if x0 > x1 or y0 > y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            w0 = ((X[1] - gx) * (Y[2] - gy) - (X[2] - gx) * (Y[1] - gy)) / area
            w1 = ((X[2] - gx) * (Y[0] - gy) - (X[0] - gx) * (Y[2] - gy)) / area
            w2 = 1 - w0 - w1
            inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            if not inside.any():
                continue
            hz = w0 * Z[0] + w1 * Z[1] + w2 * Z[2]
            ys, xs = np.nonzero(inside)
            ys, xs, hz = ys + y0, xs + x0, hz[inside]
            up = hz > zbuf[ys, xs]
            ys, xs, hz = ys[up], xs[up], hz[up]
            if b.tex is None:
                col = np.tile([200.0, 0, 200.0], (len(ys), 1))
            else:
                puv = (w0[inside][up][:, None] * b.uv[tri[0]] + w1[inside][up][:, None] * b.uv[tri[1]] +
                       w2[inside][up][:, None] * b.uv[tri[2]])
                col = sample(b.tex, puv)[:, :3]
            zbuf[ys, xs] = hz
            img[ys, xs] = col
    return np.clip(img, 0, 255).astype(np.uint8), (lo, s, margin)


def save(arr, path, scale=1):
    from PIL import Image
    im = Image.fromarray(arr)
    if scale != 1:
        im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    im.save(path)
    return im


UNITY_TO_NLPP = 86.5
CEILING = 2.4
FACE_DIRS = ('px', 'nx', 'py', 'ny', 'pz', 'nz')


class EveryScene:
    def __init__(self, sdir, eye='L'):
        self.dir = sdir
        self.info = json.load(open(os.path.join(sdir, 'scene.json'), encoding='utf-8'))
        from PIL import Image
        cube = [k for k in self.info['cubemaps'] if k.endswith('_cb' + eye.lower())][0]
        self.faces = {f: np.asarray(Image.open(os.path.join(sdir, 'cube_%s_%s.png' % (cube, f))).convert('RGB'))
                      for f in FACE_DIRS}
        T = self.info['transforms']
        self.camera = np.array(T['Root/Camera'])
        self.girl = np.array(T.get('Root/Offset/realtime_object/GirlSettings', np.eye(4).tolist()))
        self.objects = self.info['objects']

    @property
    def cam_pos(self):
        return self.camera[:3, 3]

    def mesh(self, obj):
        d = np.load(os.path.join(self.dir, obj['mesh']))
        subs = [d['sub%d' % i] for i in range(obj['submeshes'])]
        return d, subs

    def floor_box(self, ceiling=CEILING):
        for o in self.objects:
            if o['path'].endswith('mesh_floor'):
                d, _ = self.mesh(o)
                Wm = np.array(o['world'])
                p = d['pos'] @ Wm[:3, :3].T + Wm[:3, 3]
                lo, hi = p.min(0), p.max(0)
                return np.array([lo[0], 0.0, lo[2]]), np.array([hi[0], ceiling, hi[2]])
        raise ValueError('no mesh_floor in %s' % self.dir)


def cube_sample(faces, d):
    """bilinear cubemap lookup."""
    shp = d.shape[:-1]
    d = d.reshape(-1, 3)
    x, y, z = d[:, 0], d[:, 1], d[:, 2]
    ax, ay, az = np.abs(x), np.abs(y), np.abs(z)
    out = np.zeros((len(d), 3))
    big_x = (ax >= ay) & (ax >= az)
    big_y = ~big_x & (ay >= az)
    big_z = ~big_x & ~big_y
    sel = {'px': big_x & (x > 0), 'nx': big_x & (x <= 0), 'py': big_y & (y > 0), 'ny': big_y & (y <= 0),
           'pz': big_z & (z > 0), 'nz': big_z & (z <= 0)}
    for f, m in sel.items():
        if not m.any():
            continue
        xm, ym, zm = x[m], y[m], z[m]
        if f == 'px':
            s, t = -zm / xm, -ym / xm
        elif f == 'nx':
            s, t = -zm / xm, ym / xm
        elif f == 'py':
            s, t = xm / ym, zm / ym
        elif f == 'ny':
            s, t = -xm / ym, -zm / ym
        elif f == 'pz':
            s, t = xm / zm, -ym / zm
        else:
            s, t = xm / zm, ym / zm
        img = faces[f]
        n = img.shape[0]
        fx = np.clip((s + 1) / 2 * n - 0.5, 0, n - 1.001)
        fy = np.clip((t + 1) / 2 * n - 0.5, 0, n - 1.001)
        x0, y0 = fx.astype(np.int64), fy.astype(np.int64)
        wx, wy = (fx - x0)[:, None], (fy - y0)[:, None]
        im = img.astype(np.float64)
        out[m] = ((im[y0, x0] * (1 - wx) + im[y0, x0 + 1] * wx) * (1 - wy) +
                  (im[y0 + 1, x0] * (1 - wx) + im[y0 + 1, x0 + 1] * wx) * wy)
    return out.reshape(shp + (3,))


def to_nlpp(p, scale=UNITY_TO_NLPP):
    p = np.asarray(p, np.float64)
    return np.stack([-p[..., 0], p[..., 1], p[..., 2]], -1) * scale


def to_unity(p, scale=UNITY_TO_NLPP):
    p = np.asarray(p, np.float64) / scale
    return np.stack([-p[..., 0], p[..., 1], p[..., 2]], -1)


def box_faces(lo, hi):
    """the six inner faces of the box (Unity metres): name -> (origin, A, B, inward normal)."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    X, Y, Z = x1 - x0, y1 - y0, z1 - z0
    return {
        'floor': (np.array([x0, y0, z1]), np.array([X, 0, 0]), np.array([0, 0, -Z]), np.array([0, 1.0, 0])),
        'ceiling': (np.array([x0, y1, z0]), np.array([X, 0, 0]), np.array([0, 0, Z]), np.array([0, -1.0, 0])),
        'wall_zmax': (np.array([x1, y0, z1]), np.array([-X, 0, 0]), np.array([0, Y, 0]), np.array([0, 0, -1.0])),
        'wall_zmin': (np.array([x0, y0, z0]), np.array([X, 0, 0]), np.array([0, Y, 0]), np.array([0, 0, 1.0])),
        'wall_xmax': (np.array([x1, y0, z0]), np.array([0, 0, Z]), np.array([0, Y, 0]), np.array([-1.0, 0, 0])),
        'wall_xmin': (np.array([x0, y0, z1]), np.array([0, 0, -Z]), np.array([0, Y, 0]), np.array([1.0, 0, 0])),
    }


def project_face(scene, face, size=512, supersample=2):
    from PIL import Image
    O, A, B, _ = face
    n = size * supersample
    a = np.arange(n) / (n - 1)
    b = 1.0 - np.arange(n) / (n - 1)
    aa, bb = np.meshgrid(a, b)
    P = O + aa[..., None] * A + bb[..., None] * B
    col = cube_sample(scene.faces, P - scene.cam_pos)
    im = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))
    if supersample > 1:
        im = im.resize((size, size), Image.LANCZOS)
    return im


def grid_quad(face, n, tex_size, scale=UNITY_TO_NLPP):
    """an n x n grid of the face in NLPP cm: (pos, nrm, uv, tris) with CCW front faces."""
    O, A, B, N = face
    k = np.arange(n + 1) / n
    aa, bb = np.meshgrid(k, k)
    P = O + aa.reshape(-1, 1) * A + bb.reshape(-1, 1) * B
    inset = 0.5 / tex_size
    uv = np.stack([inset + aa.reshape(-1) * (1 - 2 * inset), inset + bb.reshape(-1) * (1 - 2 * inset)], 1)
    tris = []
    for j in range(n):
        for i in range(n):
            v0 = j * (n + 1) + i
            tris += [(v0, v0 + 1, v0 + n + 2), (v0, v0 + n + 2, v0 + n + 1)]
    tris = np.array(tris)
    pos = to_nlpp(P, scale)
    nrm = to_nlpp(N, 1.0)
    e = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    flip = (e @ nrm) < 0
    tris[flip] = tris[flip][:, ::-1]
    return pos, np.tile(nrm, (len(pos), 1)), uv, tris


def bake_vertex_colours(atlas, objs):
    """atlas (H,W,4 uint8) x (2 x vertex colour), interpolated over each object's triangles in uv space (texels no triangle covers stay as they are)."""
    H, W = atlas.shape[:2]
    out = atlas.astype(np.float64)
    gain = np.ones((H, W, 3))
    for uv, col, tris in objs:
        if len(col) == 0:
            continue
        X = uv[:, 0] * W - 0.5
        Y = (1 - uv[:, 1]) * H - 0.5
        for t in tris:
            xs, ys = X[t], Y[t]
            area = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0])
            if abs(area) < 1e-9:
                continue
            x0, x1 = max(int(np.floor(xs.min())), 0), min(int(np.ceil(xs.max())), W - 1)
            y0, y1 = max(int(np.floor(ys.min())), 0), min(int(np.ceil(ys.max())), H - 1)
            if x0 > x1 or y0 > y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
            w0 = ((xs[1] - gx) * (ys[2] - gy) - (xs[2] - gx) * (ys[1] - gy)) / area
            w1 = ((xs[2] - gx) * (ys[0] - gy) - (xs[0] - gx) * (ys[2] - gy)) / area
            w2 = 1 - w0 - w1
            m = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
            if not m.any():
                continue
            c = (w0[m, None] * col[t[0], :3] + w1[m, None] * col[t[1], :3] + w2[m, None] * col[t[2], :3]) * 2.0
            gain[gy[m], gx[m]] = c
    out[..., :3] *= gain
    return np.clip(out, 0, 255).astype(np.uint8)


def every_objects(scene, scale=UNITY_TO_NLPP, skip=('mesh_floor',)):
    """the realtime objects in NLPP cm: [(name, pos, nrm, uv, colour, tris, material)]."""
    out = []
    for o in scene.objects:
        if o['path'].split('/')[-1] in skip or not o['materials']:
            continue
        d, subs = scene.mesh(o)
        Wm = np.array(o['world'])
        p = d['pos'] @ Wm[:3, :3].T + Wm[:3, 3]
        nr = d['normal'] @ Wm[:3, :3].T if len(d['normal']) else np.tile([0, 1.0, 0], (len(p), 1))
        nr = nr / np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-9)
        tris = np.concatenate(subs).reshape(-1, 3)[:, ::-1]
        out.append((o['path'].split('/')[-1], to_nlpp(p, scale), to_nlpp(nr, 1.0), d['uv0'].astype(np.float64),
                    d['color'], tris, o['materials'][0]))
    return out


def every_reference_view(scene, eye, target, fov=20.0, size=SCREEN, scale=UNITY_TO_NLPP, extra=(), cull_extra=True):
    """what EVERY shows (NLPP frame, cm): the cubemap behind (a skybox: direction only), the realtime objects with their original textures over it, plus extra batches (the girl)."""
    from PIL import Image
    W, H = size
    E, r, u, f = look_at(eye, target)
    F = (W / 2) / math.tan(math.radians(fov / 2))
    px, py = np.meshgrid(np.arange(W) + 0.5 - W / 2, H / 2 - (np.arange(H) + 0.5))
    dirs = px[..., None] / F * r + py[..., None] / F * u + f
    bg = cube_sample(scene.faces, to_unity(dirs, 1.0))
    texs = {}
    batches = []
    for name, pos, nrm, uv, col, tris, mat in every_objects(scene, scale):
        tn = scene.info['materials'][mat]['textures']['_MainTex']['name']
        if tn not in texs:
            texs[tn] = np.asarray(Image.open(os.path.join(scene.dir, scene.info['textures'][tn]['file'])).convert('RGBA'))
        b = Batch(pos, tris, uv, texs[tn], name)
        b.cull = True
        if len(col):
            b.vcol = np.clip(col[:, :3].astype(np.float64) * 2.0, 0, 4)
        batches.append(b)
    for b in extra:
        batches.append(b)
    return render(batches, eye, target, fov, size, background=bg)


TEXI_TYPE = 1230521684

MAX_TEX_PX = 512
TEX_BUDGET = 1179648
FACE_PX = {'ceiling': 256}
OBJ_QUADRANTS = {
    (0, 1): ('bedding', 0.5),
    (1, 1): ('frame_couch_seat', 0.5),
    (0, 0): ('table', 0.5),
    (1, 0): ('props', 0.25),
}


def split_atlas(atlas, lst, obj_px=1024, log=print):
    """cut a baked atlas (H,W,4 uint8) into its quadrants."""
    from PIL import Image
    H, W = atlas.shape[:2]
    groups = {}
    for name, pos, nrm, uv, col, tris in lst:
        q = (int(np.median(uv[:, 0]) >= 0.5), int(np.median(uv[:, 1]) >= 0.5))
        lo = np.array(q, float) * 0.5
        sub = (uv - lo) * 2.0
        if sub.min() < -0.01 or sub.max() > 1.01:
            raise ValueError('object %s spans atlas quadrants: uv %s..%s' % (name, uv.min(0), uv.max(0)))
        groups.setdefault(q, []).append((name, pos, nrm, np.clip(sub, 0.0, 1.0), col, tris))
    out = []
    for q in sorted(groups, key=lambda k: (-k[1], k[0])):
        qname, frac = OBJ_QUADRANTS[q]
        x0 = q[0] * W // 2
        y0 = (1 - q[1]) * H // 2
        im = Image.fromarray(atlas[y0:y0 + H // 2, x0:x0 + W // 2]).convert('RGB')
        px = min(MAX_TEX_PX, max(8, int(obj_px * frac)))
        if im.width != px:
            im = im.resize((px, px), Image.LANCZOS)
        log('  atlas quadrant %s (%s): %d px, objects %s' % (q, qname, px, [g[0] for g in groups[q]]))
        out.append((qname, im, groups[q]))
    return out


def room_meshes(scene, face_px=512, obj_px=1024, grid=4, scale=UNITY_TO_NLPP, ceiling=CEILING, log=print):
    """-> (meshes [(name, VERTEX array, tris, texture index)], textures [(name, PIL image)])."""
    from PIL import Image
    lo, hi = scene.floor_box(ceiling)
    log('room box (EVERY m): x %.3f..%.3f, z %.3f..%.3f, ceiling %.2f; capture point %s' % (
        lo[0], hi[0], lo[2], hi[2], hi[1], np.round(scene.cam_pos, 3)))
    meshes, textures = [], []
    for name, face in box_faces(lo, hi).items():
        px = min(FACE_PX.get(name, face_px), MAX_TEX_PX)
        textures.append(('room_' + name, project_face(scene, face, px)))
        pos, nrm, uv, tris = grid_quad(face, grid, px, scale)
        meshes.append((name, pos, nrm, uv, tris, len(textures) - 1))
    objs = every_objects(scene, scale)
    by_tex = {}
    for name, pos, nrm, uv, col, tris, mat in objs:
        tn = scene.info['materials'][mat]['textures']['_MainTex']['name']
        by_tex.setdefault(tn, []).append((name, pos, nrm, uv, col, tris))
    for tn, lst in by_tex.items():
        atlas = np.asarray(Image.open(os.path.join(scene.dir, scene.info['textures'][tn]['file'])).convert('RGBA'))
        cstd = np.concatenate([c[:, :3] for _, _, _, _, c, _ in lst if len(c)]).std(0)
        log('objects on %s: %s; vertex colour std %s (baked x2 into the atlas)' % (
            tn, [x[0] for x in lst], np.round(cstd, 3)))
        atlas = bake_vertex_colours(atlas, [(uv, c, t) for _, _, _, uv, c, t in lst])
        for qname, im, grp in split_atlas(atlas, lst, obj_px, log):
            textures.append(('obj_%s_%s' % (tn, qname), im))
            P, Nn, U, T, off = [], [], [], [], 0
            for name, pos, nrm, uv, col, tris in grp:
                P.append(pos), Nn.append(nrm), U.append(uv), T.append(tris + off)
                off += len(pos)
            meshes.append(('objects_%s_%s' % (tn, qname), np.vstack(P), np.vstack(Nn), np.vstack(U), np.vstack(T),
                           len(textures) - 1))
    return meshes, textures


def mesh_vertices(pos, nrm, uv):
    v = np.zeros(len(pos), parts.VERTEX)
    v['pos'] = pos
    v['nrm'] = nrm
    v['tan'] = (0.0, 1.0, 0.0)
    v['uv'] = uv
    v['w'] = (1.0, 0.0, 0.0, 0.0)
    return v


def build_room_pack(scene, template=240, face_px=512, obj_px=1024, grid=4, scale=UNITY_TO_NLPP,
                    hide_items=True, prefix='bgrr_every', log=print, previews=None):
    """an NLPP room PACK (repack_img.Pack) from an EveryScene, with record `template`'s material (texture x primary x constant, the time-of-day tint), bone and index.yaml."""
    import repack_img
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    tp = repack_img.read_pack(img, template)
    hdr = img.pack_header(template)
    st = hdr['strtab']
    tmdl = parts.seri_read(next(e.data for e in tp.entries if e.tag == b'MDL '))
    ttexi = parts.seri_read(next(e.data for e in tp.entries if e.tag == b'TEXI'))
    tex_ent = next(e for e in tp.entries if e.tag == b'TEX ')
    tsmes = next(e for e in tp.entries if e.tag == b'SMES')
    tsmat = next(e for e in tp.entries if e.tag == b'SMAT')
    tbone = next(e for e in tp.entries if e.tag == b'BONE')
    tyaml = next(e for e in tp.entries if e.tag == b'YAML')
    meshes, textures = room_meshes(scene, face_px, obj_px, grid, scale, log=log)
    if previews:
        os.makedirs(previews, exist_ok=True)
        for n, im in textures:
            im.save(os.path.join(previews, n + '.png'))
    nt = len(textures)
    E_TEXI = 2
    E_TEX = E_TEXI + nt
    E_SMES = E_TEX + nt
    E_SMAT, E_BONE, E_YAML = E_SMES + 1, E_SMES + 2, E_SMES + 3
    entries = []
    mdl = parts.Seri(list(tmdl.members))
    _, _, tnames = tmdl.get(st, 'meshname')
    _, _, tmats = tmdl.get(st, 'matname')
    base_id = 60000

    def names(tl, n):
        return [tl[i] if i < len(tl) else base_id + i for i in range(n)]
    mdl.set(st, 'bone', E_BONE)
    mdl.set(st, 'smes', E_SMES)
    mdl.set(st, 'smat', E_SMAT)
    mdl.set(st, 'meshname', ('a', 'i', names(tnames, len(meshes))))
    mdl.set(st, 'matname', ('a', 'i', names(tmats, nt)))
    mdl.set(st, 'texi', ('a', 'i', [E_TEXI + k for k in range(nt)]))
    entries.append(repack_img.Entry(b'MDL ', prefix + '.mdl', parts.seri_write(mdl)))
    texdata = []
    for k, (n, im) in enumerate(textures):
        s = parts.Seri(list(ttexi.members))
        s.set(st, 'w', im.width)
        s.set(st, 'h', im.height)
        s.set(st, 'mipmap', 1)
        s.set(st, 'format', 12)
        s.set(st, 'tex', E_TEX + k)
        entries.append(repack_img.Entry(b'TEXI', 'Textures__%s.texi' % n, parts.seri_write(s)))
        texdata.append(parts.encode_tex(im, 12, mip=1))
    for k, (n, im) in enumerate(textures):
        entries.append(repack_img.Entry(b'TEX ', 'Textures__%s.texi' % n, texdata[k], tex_ent.memflags, True))
    bto = struct.unpack_from('<I', tsmes.data, 4)[0]
    cnt = struct.unpack_from('<I', tsmes.data, bto)[0]
    bone_table = list(struct.unpack_from('<%dI' % cnt, tsmes.data, bto + 4))
    sm = []
    nv = ntri = 0
    for k, (name, pos, nrm, uv, tris, ti) in enumerate(meshes):
        if len(pos) > 65535:
            raise ValueError('mesh %s: %d vertices' % (name, len(pos)))
        sm.append(parts.Mesh(mesh_vertices(pos, nrm, uv), [parts.Group([0], tris.reshape(-1), skin=0)], ti))
        nv += len(pos)
        ntri += len(tris)
    smes = parts.write_smes(sm, bone_table)
    entries.append(repack_img.Entry(b'SMES', prefix + '.smes', smes, tsmes.memflags, True))
    tm = parts.parse_smat(tsmat.data)
    proto = next(m for m in tm if len(m.texi()) == 1 and m.chunk('STAT')[:4] == b'\x1c\x00\x00\x00' and m.texi()[0] != 0)
    mats = []
    for k in range(nt):
        m = parts.Material(list(proto.chunks))
        m.set_texi(0, k)
        mats.append(m)
    entries.append(repack_img.Entry(b'SMAT', prefix + '.smat', parts.write_smat(mats), tsmat.memflags, True))
    entries.append(repack_img.Entry(b'BONE', prefix + '.bone', tbone.data, tbone.memflags, True))
    y = parts.seri_read(tyaml.data)
    loc = y.get(st, 'locate')
    if hide_items:
        newloc = []
        for slot in loc[2]:
            pv, rv = slot[2]
            newloc.append((slot[0], slot[1], [(pv[0], pv[1], [pv[2][0], -1000.0, pv[2][2]]), rv]))
        y.set(st, 'locate', (loc[0], loc[1], newloc))
    entries.append(repack_img.Entry(b'YAML', 'index.yaml', parts.seri_write(y)))
    pack = repack_img.Pack(tp.kind, entries, st, tp.version)
    tb = sum(len(t) for t in texdata)
    log('room pack: %d meshes, %d verts, %d tris, %d textures (%d bytes of texture data), SMES %d bytes' % (
        len(meshes), nv, ntri, nt, tb, len(smes)))
    big = [(n, im.size) for n, im in textures if max(im.size) > MAX_TEX_PX]
    if big or tb > TEX_BUDGET:
        raise ValueError('room textures outside NLPP room limits (<= %d px, <= %d bytes): %s, %d bytes' % (
            MAX_TEX_PX, TEX_BUDGET, big, tb))
    return pack, dict(meshes=len(meshes), verts=nv, tris=ntri, textures=[(n, im.size) for n, im in textures],
                      texture_bytes=tb, smes_bytes=len(smes))


RINKO_PARTS = (1593, 1519, 1522, 1523, 1997)


def scene_pose(clip_name, t):
    """(path, frame) of a room clip at time t (s) in vr_motions.py's scene-space file."""
    return staging_motion(clip_name), int(round(t * 30.0))


def girl_batches(mot_path=None, frame=0, parts_recs=RINKO_PARTS):
    """Rinko posed on a .mot frame, as Batches (NLPP cm, her origin = the room origin)."""
    import every_outfit as eo
    out = []
    for rec in parts_recs:
        p, ents = eo.read_part_cached(rec)
        firsts = {}
        for i, (t, n, d) in enumerate(ents):
            firsts.setdefault(t, i)
        variants = [ents]
        mdls = [i for i, (t, n, d) in enumerate(ents) if t == 'MDL ']
        if len(mdls) > 1:
            variants = []
            for i in mdls:
                s = parts.seri_read(ents[i][2])
                e = list(ents)
                for key, tag in (('smes', 'SMES'), ('smat', 'SMAT')):
                    k = s.get(p['strtab'], key) - 1
                    e[firsts[tag]] = ents[k]
                e[firsts['MDL ']] = ents[i]
                variants.append(e)
        tl = []
        for e in variants:
            tl += eo.posed_triangles(p['strtab'], e, mot_path, frame)
        for pos, tris, uv, tex, _ in tl:
            b = Batch(pos, tris, uv, np.asarray(tex.convert('RGBA')) if tex is not None else None, 'girl%d' % rec)
            b.cull = True
            b.alpha = True
            out.append(b)
    return out


SCENES = {
    'sit': 'vbs_0117_90_01_0_a',
    'bedside': 'vbs_0114_91_01_0_a',
}
PREVIEW_POSES = {'stand': ('rh_a', 8.0), 'floor': ('rh_e', 20.0), 'bed': ('rh_f_idle', 2.0)}


def head_target(batches):
    allp = np.vstack([b.pos for b in batches])
    top = allp[:, 1].max()
    c = allp[allp[:, 1] > top - 25].mean(0)
    return c


def nearest_pool(v, pool):
    """nearest value the camera float pool holds (cdb files index a shared pool)."""
    a = np.asarray(pool)
    return float(a[np.argmin(np.abs(a - v))])


RINKO_IDLE = os.path.join(local_paths.WORK, 'nlpp', 'img', 'd00', '02526_m_00011_40', 'm_00011_41.mot')
SCENE_ROOT = os.path.join(local_paths.WORK, 'nlpp', 'room3d')


def preview_views(scenes, poses):
    """[(name, eye, target, fov, pose key or None, reference scene key or None, label)] in NLPP cm."""
    sit = to_nlpp(scenes['sit'].cam_pos)
    bed = to_nlpp(scenes['bedside'].cam_pos)
    h = {k: head_target(v) for k, v in poses.items()}
    return [
        ('vr_sit_stand', sit, h['stand'], 45.0, 'stand', 'sit', 'VR sit viewpoint, fashion show (rh_a 8 s)'),
        ('vr_sit_floor', sit, h['floor'] - np.array([0, 15.0, 0]), 45.0, 'floor', 'sit',
         'VR sit viewpoint, on the floor cushion (rh_e 20 s)'),
        ('vr_bedside', bed, h['bed'] - np.array([0, 10.0, 0]), 45.0, 'bed', 'bedside',
         'VR bed-side viewpoint, on the bed edge (rh_f_idle 2 s)'),
        ('vr_bedside_table', bed, to_nlpp(np.array([0.55, 0.3, 0.1])), 45.0, None, 'bedside',
         'VR bed-side viewpoint towards the table (sit cubemap projected)'),
        ('nlpp_talk', np.array([0.0, 145.0, 150.0]), np.array([0.0, 125.0, 0.0]), 20.0, 'idle', None,
         'NLPP NORMAL_MID (0/85/167), girl at the origin'),
        ('overview', np.array([-75.0, 200.0, 185.0]), np.array([10.0, 30.0, -40.0]), 60.0, 'stand', None,
         'overview from a ceiling corner'),
    ]


def cmd_previews(out, face_px=512, obj_px=1024):
    from PIL import Image, ImageDraw
    os.makedirs(out, exist_ok=True)
    scenes = {k: EveryScene(os.path.join(SCENE_ROOT, v)) for k, v in SCENES.items()}
    pack, info = build_room_pack(scenes['sit'], face_px=face_px, obj_px=obj_px)
    conv, _, _ = pack_batches(pack)
    nlpp_old, _, _ = pack_batches(240)
    poses = {k: girl_batches(*scene_pose(c, t)) for k, (c, t) in PREVIEW_POSES.items()}
    poses['idle'] = girl_batches(RINKO_IDLE)
    sheet = []
    for name, eye, tgt, fov, pk, ref, label in preview_views(scenes, poses):
        girl = poses[pk] if pk else []
        cols = []
        if ref:
            cols.append(('EVERY ' + SCENES[ref], every_reference_view(scenes[ref], eye, tgt, fov, SCREEN, extra=girl)))
        else:
            cols.append(('NLPP bgrr_00 (record 240)', render(nlpp_old + girl, eye, tgt, fov, SCREEN)))
        cols.append(('converted (record 240-242)', render(conv + girl, eye, tgt, fov, SCREEN)))
        W = Image.new('RGB', (SCREEN[0] * len(cols) + 8 * (len(cols) - 1), SCREEN[1] + 34), (20, 20, 24))
        d = ImageDraw.Draw(W)
        for k, (cap, arr) in enumerate(cols):
            W.paste(Image.fromarray(arr), (k * (SCREEN[0] + 8), 34))
            d.text((k * (SCREEN[0] + 8) + 2, 18), cap, fill=(255, 255, 160))
        d.text((2, 2), '%s: eye %s fov %g' % (label, np.round(eye, 1).tolist(), fov), fill=(255, 255, 255))
        W.save(os.path.join(out, 'preview_%s.png' % name))
        sheet.append(W)
        print('wrote preview_%s.png' % name)
    objs = [b for b in conv if 'obj_' in b.name]
    floor = [b for b in conv if 'room_floor' in b.name]
    for b in objs + floor:
        b.cull = True
    tiles = []
    for key in PREVIEW_POSES:
        g = poses[key]
        ctr = np.vstack([b.pos for b in g]).mean(0)
        for side, sname in (((1.0, 0.0), 'from +x'), ((0.0, 1.0), 'from +z')):
            eye = ctr + np.array([side[0] * 220.0, 60.0, side[1] * 220.0])
            im = Image.fromarray(render(objs + floor + g, eye, ctr - np.array([0, 20.0, 0]), 40, (300, 300)))
            ImageDraw.Draw(im).text((3, 3), '%s %s %s %s' % (key, PREVIEW_POSES[key][0], PREVIEW_POSES[key][1], sname),
                                    fill=(255, 255, 0))
            tiles.append(im)
    W = Image.new('RGB', (600, 300 * len(PREVIEW_POSES)))
    for i, t in enumerate(tiles):
        W.paste(t, ((i % 2) * 300, (i // 2) * 300))
    W.save(os.path.join(out, 'preview_placement.png'))
    print('wrote preview_placement.png')
    return info


CAM_EXT_FIRST = 452
VR_CAMERAS = (
    ('kby_vr_sit_mid', 452, 'sit viewpoint: her standing in the middle of the room (fashion show)', 'sit',
     [('rh_a', 0), ('rh_b_idle', 0), ('rh_ca', 1), ('rh_cb', 1), ('rh_d', 1)], -3.0, 20.0),
    ('kby_vr_sit_cushion', 453, 'sit viewpoint: her on the floor cushion at the table', 'sit',
     [('rh_d', 2), ('rh_e', 0)], -3.0, 20.0),
    ('kby_vr_sit_door', 454, 'sit viewpoint: her at the door (coming in, leaving)', 'sit',
     [('rh_a', 2), ('rh_b', 0), ('rh_d', 0), ('rh_e', 4)], -3.0, 20.0),
    ('kby_vr_sit_front', 455, 'sit viewpoint: her standing right in front of the player', 'sit',
     [('rh_cc', 1)], -3.0, 20.0),
    ('kby_vr_bed_edge', 456, 'bed-side viewpoint: her on the bed edge next to the player', 'bedside',
     [('rh_f_idle', 0), ('rh_g', 0), ('rh_hc', 0), ('rh_wtrigger_a', 0)], -3.0, 20.0),
    ('kby_vr_bed_cushion', 457, 'bed-side viewpoint: her on the floor cushion at the table', 'bedside',
     [('rh_f', 0)], -3.0, 20.0),
    ('kby_vr_bed_stand', 458, 'bed-side viewpoint: her standing up in front of the bed', 'bedside',
     [('rh_ha', 1), ('rh_ha', 2)], -3.0, 20.0),
)
CAM_DIST = 170.0
CAM_MAX_PITCH = 8.0
CAM_WALL_MARGIN = 15.0
CAM_BASE = 'kby_suwari_mid'
STAGING_JSON = os.path.join(HERE, '..', '..', 'every', 'vr', 'vr_events', 'motion_staging.json')
_presets = None


def place_eye(anchor, tgt, lo, hi):
    """NLPP-style eye for a target: from `anchor` (a VR viewpoint) straight back away from the target to CAM_DIST, raised to pitch up at most CAM_MAX_PITCH, inside [lo, hi] less CAM_WALL_MARGIN (NLPP cm)."""
    e = np.array(anchor, float)
    t = np.asarray(tgt, float)
    h = np.array([e[0] - t[0], 0.0, e[2] - t[2]])
    hd = np.linalg.norm(h)
    h = h / hd if hd > 1e-6 else np.array([0.0, 0.0, -1.0])
    need = math.sqrt(max(CAM_DIST ** 2 - (e[1] - t[1]) ** 2, 0.0))
    if hd < need:
        e = np.array([t[0], e[1], t[2]]) + h * need
    m = CAM_WALL_MARGIN
    e[0] = min(max(e[0], lo[0] + m), hi[0] - m)
    e[2] = min(max(e[2], lo[2] + m), hi[2] - m)
    hd = math.hypot(e[0] - t[0], e[2] - t[2])
    e[1] = max(e[1], t[1] - hd * math.tan(math.radians(CAM_MAX_PITCH)))
    e[1] = min(e[1], hi[1] - m)
    return e


def room_box_nlpp(scene):
    lo, hi = scene.floor_box()
    a, b = to_nlpp(lo), to_nlpp(hi)
    return np.minimum(a, b), np.maximum(a, b)


def vr_camera_presets(scenes=None):
    """-> [(type name, type id, label, viewpoint key, eye, target, fov)] in NLPP cm, values snapped to the camera float pool (python or py)."""
    global _presets
    if _presets is not None and scenes is None:
        return _presets
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'arcade'))
    import today_framing as tf
    tf.cameras()
    pool = tf._pool
    scenes = scenes or {k: EveryScene(os.path.join(SCENE_ROOT, v)) for k, v in SCENES.items()}
    lo, hi = room_box_nlpp(scenes['sit'])
    phases = json.load(open(STAGING_JSON, encoding='utf-8'))['clips']
    out = []
    for name, tid, label, sk, refs, dy, fov in VR_CAMERAS:
        heads = []
        for clip, k in refs:
            ph = phases[clip][k]
            if len(ph) < 5:
                raise SystemExit('%s phase %d has no head position: convert the room clips in scene space '
                                 '(vr_motions.py convert --force --only rh_...)' % (clip, k))
            heads.append(ph[4])
        tgt = np.mean(np.array(heads, float), axis=0) + np.array([0.0, dy, 0.0])
        eye = place_eye(to_nlpp(scenes[sk].cam_pos), tgt, lo, hi)
        eye = np.array([nearest_pool(v, pool) for v in eye])
        tgt = np.array([nearest_pool(v, pool) for v in tgt])
        out.append((name, tid, label, sk, eye, tgt, nearest_pool(fov, pool)))
    _presets = out
    return out


def vr_room_camera(view, head, presets=None):
    """camera type id for her head position (NLPP cm) in viewpoint `view` ('sit' / 'bedside'): the preset of that viewpoint whose target is nearest to her head -> (type id, angle of her head off that preset's axis in degrees)."""
    best = None
    for name, tid, label, sk, eye, tgt, fov in presets or vr_camera_presets():
        if sk != view:
            continue
        d = float(np.linalg.norm(np.asarray(head, float) - tgt))
        if best is None or d < best[2]:
            a = np.asarray(tgt) - eye
            b = np.asarray(head, float) - eye
            ang = math.degrees(math.acos(max(-1.0, min(1.0, float(a @ b) / (np.linalg.norm(a) * np.linalg.norm(b))))))
            best = (tid, ang, d)
    return best[:2]


COORD_CAMERA = ('kby_coord_top', 459, '着替え preview: her whole body on the top screen')
COORD_FOV = 13.0
COORD_SIDE = 148.0 / 461.0
COORD_DIST = 420.0
COORD_HEIGHT = 76.0
COORD_NEAR_FOV = 4.5
COORD_NEAR_HEIGHT = 140.0
COORD_FAR_FOV = 16.0


def coord_camera_preset():
    """(name, type id, label, None, eye, target, fov): COORD_CAMERA at grip 0's default view, pool values."""
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'arcade'))
    import today_framing as tf
    tf.cameras()
    side = COORD_SIDE * COORD_DIST
    eye = np.array([nearest_pool(v, tf._pool) for v in (side, COORD_HEIGHT, COORD_DIST)])
    tgt = np.array([nearest_pool(v, tf._pool) for v in (side, COORD_HEIGHT, 0.0)])
    return COORD_CAMERA + (None, eye, tgt, nearest_pool(COORD_FOV, tf._pool))


PLUGIN_INC = os.path.join(local_paths.WP, 'gen', 'camext.inc')
CAM_RECORD = 4067
CODE_BIN = local_paths.CODE_BIN
CAM_TABLE, CAM_ROWS = 0x892a08, 0x3f6


def camera_cdbs(presets):
    """{(type id, variant): 35 u16} - the presets' .cdb files: CAM_BASE's indices with eye, target and fov replaced by pool indices of their (pool-snapped) values."""
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'arcade'))
    import today_framing as tf
    cams = tf.cameras()
    out = {}
    ids = [p[1] for p in presets]
    if ids != list(range(CAM_EXT_FIRST, CAM_EXT_FIRST + len(ids))):
        raise SystemExit('VR camera type ids must be %d.. in order: %s' % (CAM_EXT_FIRST, ids))
    for name, tid, label, sk, eye, tgt, fov in presets:
        for var in (0, 1, 2):
            idx = list(cams['cam_%s_%d' % (CAM_BASE, var)]['index'])
            for k, v in zip(range(1, 8), list(eye) + list(tgt) + [fov]):
                idx[k] = tf.pool_index(float(np.float32(v)))
            out[(tid, var)] = tuple(idx)
    return out


def base_resources():
    """resource id of CAM_BASE's .cdb per variant (record 4067 entry + 1), checked against the stock table rows of code.bin."""
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    names = [e['name'] for e in img.pack_header(CAM_RECORD)['entries']]
    img.f.close()
    d = open(CODE_BIN, 'rb').read()
    rows = [struct.unpack_from('<4I', d, CAM_TABLE - 0x100000 + 16 * i) for i in range(CAM_ROWS)]
    if max(r[0] for r in rows) >= CAM_EXT_FIRST:
        raise SystemExit('stock camera types reach %d' % max(r[0] for r in rows))
    out = []
    for var in (0, 1, 2):
        res = 0xfe30000 | (names.index('cam_%s_%d.cdb' % (CAM_BASE, var)) + 1)
        if not any(r[1] == var and r[2] == res for r in rows):
            raise SystemExit('no stock row uses %#x' % res)
        out.append(res)
    return out


def plugin_cameras_text(presets):
    presets = list(presets) + [coord_camera_preset()]
    cdb = camera_cdbs(presets)
    res = base_resources()
    lines = ['// generated by tools/nlpp/room3d.py plugin-cameras: the VR viewpoint camera presets and the',
             '// 着替え preview camera as appended camera types (camext.cpp). Rows: type CAMEXT_FIRST_TYPE + i / 3,',
             '// variant i % 3.',
             'constexpr u32 CAMEXT_FIRST_TYPE = %d;' % CAM_EXT_FIRST,
             'constexpr s16 CAM_TYPE_COORD_TOP = %d;   // the 着替え preview (coord_cam.cpp)' % COORD_CAMERA[1],
             '// its framing (cm): sideways shift per cm of distance, distance and height at rest, the free',
             '// camera: fov at rest, closest view (fov, height) and widest fov',
             'constexpr float COORD_CAM_SIDE = %.6ff, COORD_CAM_DIST = %.1ff, COORD_CAM_HEIGHT = %.1ff;' % (
                 COORD_SIDE, COORD_DIST, COORD_HEIGHT),
             'constexpr float COORD_CAM_FOV = %.1ff, COORD_CAM_NEAR_FOV = %.1ff, COORD_CAM_NEAR_HEIGHT = %.1ff, '
             'COORD_CAM_FAR_FOV = %.1ff;' % (COORD_FOV, COORD_NEAR_FOV, COORD_NEAR_HEIGHT, COORD_FAR_FOV),
             'constexpr u32 CAMEXT_TYPES = %d;' % len(presets),
             'constexpr u32 CAMEXT_BASE_RES[3] = {%s};' % ', '.join('0x%x' % r for r in res),
             'alignas(4) const u16 kCamExtCdb[%d][35] = {' % (3 * len(presets))]
    for name, tid, label, sk, eye, tgt, fov in presets:
        for var in (0, 1, 2):
            lines.append('    {%s},  // %d %s_%d' % (', '.join(str(x) for x in cdb[(tid, var)]), tid, name, var))
    lines.append('};')
    return '\n'.join(lines) + '\n'


def write_plugin_cameras(presets=None):
    presets = presets or vr_camera_presets()
    os.makedirs(os.path.dirname(PLUGIN_INC), exist_ok=True)
    open(PLUGIN_INC, 'w', encoding='utf-8', newline='\n').write(plugin_cameras_text(presets))
    return PLUGIN_INC


def check_plugin_cameras(presets):
    """camext.inc holds exactly these presets (else the plugin was built from stale data)."""
    have = open(PLUGIN_INC, encoding='utf-8').read() if os.path.exists(PLUGIN_INC) else ''
    if have != plugin_cameras_text(presets):
        raise SystemExit('%s is missing or stale: py tools/nlpp/model/room3d.py plugin-cameras, then rebuild '
                         'the plugin' % PLUGIN_INC)


STAGING_MOTIONS = (
    (1257, 'rh_b_idle', 'stands in the middle of the room (fashion show loop)'),
    (1265, 'rh_e', 'sits on the floor cushion at the table, studies, gets up and leaves'),
    (1268, 'rh_f_idle', 'sits on the bed edge next to the player (loop)'),
)


def staging_motion(clip):
    """the scene-space .mot of a room clip, as vr_motions.py wrote it."""
    import vr_motions
    if not vr_motions.scene_space(clip):
        raise SystemExit('%s is not converted in scene space (vr_motions.SCENE_SPACE)' % clip)
    path = os.path.join(vr_motions.OUT, clip + '.mot')
    if not os.path.exists(path):
        raise SystemExit('%s missing: python tools/every/vr/vr_motions.py convert --only %s' % (path, clip))
    return path


def staging_records(img=None):
    """{record: pack bytes} for STAGING_MOTIONS plus the motion table record 4075."""
    import motion_dlc
    img = img or unpack_img.Img(unpack_img.DEFAULT_IMG)
    import json
    import vr_motions
    pk, t = motion_dlc.load_tables(img)
    t.extend(motion_dlc.N_IDS_EXT)
    ids = {g['clip']: e['id'] for e in json.load(open(vr_motions.SLOTS, encoding='utf-8'))['slots'].values()
           for g in e['girls'].values()}
    specs = [(ids[clip], clip, 0, [staging_motion(clip)]) for _, clip, _ in STAGING_MOTIONS]
    rep, notes = motion_dlc.append_parts(t, specs, img.hdr[4], motion_dlc.motion_names())
    rep[motion_dlc.TABLE_RECORD] = motion_dlc.table_pack(pk, t)
    return rep, notes


def preset_examples():
    """per preset: (clip, time s) in the middle of its first reference phase."""
    phases = json.load(open(STAGING_JSON, encoding='utf-8'))['clips']
    out = {}
    for name, tid, label, sk, refs, dy, fov in VR_CAMERAS:
        clip, k = refs[0]
        p = phases[clip][k]
        out[tid] = (clip, (p[0] + p[1]) / 2.0)
    return out


def cmd_camera_previews(out):
    from PIL import Image, ImageDraw
    import mot as motmod
    os.makedirs(out, exist_ok=True)
    scenes = {k: EveryScene(os.path.join(SCENE_ROOT, v)) for k, v in SCENES.items()}
    pack, _ = build_room_pack(scenes['sit'])
    conv, _, _ = pack_batches(pack)
    ex = preset_examples()
    tiles = []
    for name, tid, label, sk, eye, tgt, fov in vr_camera_presets(scenes):
        clip, t = ex[tid]
        path = staging_motion(clip)
        last = motmod.parse(open(path, 'rb').read()).last_frame
        fr = min(last, int(round(t * 30.0)))
        g = girl_batches(path, fr)
        a = render_screens(conv + g, eye, tgt, fov)
        W = Image.new('RGB', (a.shape[1], a.shape[0] + 30), (20, 20, 24))
        W.paste(Image.fromarray(a), (0, 30))
        d = ImageDraw.Draw(W)
        d.text((2, 2), '@camSetType(%d) %s f%d  fov %g' % (tid, clip, fr, fov), fill=(255, 255, 255))
        d.text((2, 15), 'eye %s target %s (top screen | her screen)' % (np.round(eye).astype(int).tolist(),
                                                                         np.round(tgt).astype(int).tolist()),
               fill=(255, 255, 160))
        W.save(os.path.join(out, 'camera_%d_%s.png' % (tid, clip)))
        tiles.append(W)
        print('wrote camera_%d_%s.png' % (tid, clip))
    cols = 2
    sheet = Image.new('RGB', (cols * (tiles[0].width + 6), ((len(tiles) + cols - 1) // cols) * (tiles[0].height + 6)))
    for i, W in enumerate(tiles):
        sheet.paste(W, ((i % cols) * (W.width + 6), (i // cols) * (W.height + 6)))
    sheet.save(os.path.join(out, 'camera_sheet.png'))
    return tiles


def room_records(records=ROOM_RECORDS['r'], cameras=True, obj_px=1024, textures=None, log=print):
    """{record: built pack} for Rinko's three room records (the converted EVERY room) and, with cameras, a check that the plugin's appended camera types (camext.inc) are current."""
    import repack_img
    scenes = {k: EveryScene(os.path.join(SCENE_ROOT, v)) for k, v in SCENES.items()}
    pack, info = build_room_pack(scenes['sit'], obj_px=obj_px, previews=textures, log=log)
    built = repack_img.build_pack(pack)
    replace = {r: built for r in records}
    meta = {'room': info, 'records': list(records), 'scene': SCENES['sit'], 'scale_cm_per_m': UNITY_TO_NLPP,
            'obj_px': obj_px}
    if cameras:
        presets = vr_camera_presets(scenes)
        check_plugin_cameras(presets)
        meta['cameras'] = [{'type': 'CAMERA_TYPE_' + n.upper(), 'id': tid, 'label': lb, 'viewpoint': sk,
                            'eye': e.tolist(), 'target': t.tolist(), 'fov': fv}
                           for n, tid, lb, sk, e, t, fv in presets]
    return replace, meta


def cmd_package(out, cameras=True, motions=True, records=ROOM_RECORDS['r'], obj_px=1024):
    import repack_img
    os.makedirs(os.path.join(out, 'romfs'), exist_ok=True)
    replace, meta = room_records(records, cameras, obj_px, textures=os.path.join(out, 'textures'))
    if motions:
        rep, notes = staging_records()
        replace.update(rep)
        meta['motions'] = notes
        meta['staging'] = [{'motion_id': mid, 'clip': c, 'action': a} for mid, c, a in STAGING_MOTIONS]
    os.makedirs(os.path.join(out, 'records'), exist_ok=True)
    for rec, v in replace.items():
        open(os.path.join(out, 'records', '%05d.pack' % rec), 'wb').write(v[0] if isinstance(v, tuple) else v)
    dst = os.path.join(out, 'romfs', 'img.bin')
    repack_img.write_img(unpack_img.DEFAULT_IMG, dst, replace)
    meta['changed_records'] = sorted(replace)
    json.dump(meta, open(os.path.join(out, 'package.json'), 'w', encoding='utf-8'), indent=1)
    print('wrote', dst, 'changed records', sorted(replace))
    return dst, sorted(replace)


def cmd_info(rec):
    batches, texs, locate = pack_batches(rec)
    nv = sum(len(b.pos) for b in batches)
    nt = sum(len(b.tris) for b in batches)
    for b in batches:
        lo, hi = b.pos.min(0), b.pos.max(0)
        print('%-40s %5d verts %5d tris  x %7.1f..%7.1f  y %7.1f..%7.1f  z %7.1f..%7.1f' % (
            b.name, len(b.pos), len(b.tris), lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]))
    tb = sum(parts.tex_size(w, h, 1, f) if f in parts.TEXI_FORMATS else w * h * 2 for n, w, h, f, a in texs)
    print('total %d verts, %d tris, %d textures, %d bytes of texture data' % (nv, nt, len(texs), tb))
    for n, w, h, f, a in texs:
        print('  %-32s %4dx%-4d fmt %d' % (n, w, h, f))
    if locate:
        print('locate:')
        for i, (p, rr) in enumerate(locate):
            print('  %2d  pos %8.1f %8.1f %8.1f  rot %6.3f %6.3f %6.3f' % (i, *p, *rr))


def _vec(s):
    return tuple(float(x) for x in s.split(','))


def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd = argv[0]
    opts = {}
    pos = []
    i = 1
    while i < len(argv):
        if argv[i].startswith('--'):
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            pos.append(argv[i])
            i += 1
    if cmd == 'info':
        cmd_info(int(pos[0]))
    elif cmd == 'render':
        batches, _, _ = pack_batches(int(pos[0]))
        size = tuple(int(x) for x in opts.get('size', '240x400').split('x'))
        img = render(batches, _vec(opts.get('eye', '0,145,150')), _vec(opts.get('target', '0,125,0')),
                     float(opts.get('fov', 20)), size)
        save(img, pos[1], int(opts.get('scale', 1)))
    elif cmd == 'top':
        batches, _, _ = pack_batches(int(pos[0]))
        img, _ = render_top(batches)
        save(img, pos[1])
    elif cmd == 'previews':
        cmd_previews(pos[0] if pos else os.path.join(SCENE_ROOT, 'previews'))
    elif cmd == 'campreviews':
        cmd_camera_previews(pos[0] if pos else os.path.join(SCENE_ROOT, 'previews'))
    elif cmd == 'plugin-cameras':
        print('written', write_plugin_cameras())
    elif cmd == 'cameras':
        for name, tid, label, sk, eye, tgt, fov in vr_camera_presets():
            print('%3d CAMERA_TYPE_%s: eye %s target %s fov %g  - %s' % (
                tid, name.upper(), np.round(eye, 2).tolist(), np.round(tgt, 2).tolist(), fov, label))
    elif cmd == 'package':
        cmd_package(pos[0] if pos else os.path.join(local_paths.WORK, 'nlpp', 'dlc', 'room3d_test'),
                    cameras=opts.get('cameras', '1') != '0', motions=opts.get('motions', '1') != '0',
                    obj_px=int(opts.get('obj-px', 1024)))
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
