# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's walking street (VR_SPOT_IDOU_00, vbm_0000) as NLPP's residential moving background."""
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
import room3d
import unpack_img

OUT = os.path.join(local_paths.WORK, 'nlpp', 'street3d')
PACK = os.path.join(OUT, 'bg_every00.pack')
SCENE_DIR = os.path.join(local_paths.WORK, 'nlpp', 'scene_survey', 'every')
SCENE = 'vbm_0000_10_00_0_a'
TEMPLATE = 220
CODE_BIN = local_paths.CODE_BIN
CODE_BASE = 0x100000

S = room3d.UNITY_TO_NLPP
LOTS = ('hous012', 'hous011', 'hous010')
LOT_M = 15.0
PERIOD_M = LOT_M * len(LOTS)
L = PERIOD_M * S
FENCE_X = 11.21
HER_X = FENCE_X - 610.0 / S
DROP_BELOW_X = 3.0
KEEP_ALWAYS = ('mesh_road001',)
ALBEDO_PX = 256
ALBEDO_PX_OVERRIDE = {
    }
LM_PX = 256
LM_ATLASES = 2
LM_PAD = 2
LM_DECODE = 2.0 * 1.6
NLPP_GAIN = 1.0
TEV_SCALE = 4
LM_TEXTURE_SCALE = LM_DECODE * NLPP_GAIN / TEV_SCALE
SKY_X = -4500.0

STAGE_LITERAL = 0x1d0d40
LENGTH_TABLE = 0x790dc4
SETTER_MOV = 0x1cfc40
SETTER_MOV_STOCK = 0xE3A04737
SETTER_JOIN = 0x1cfcbc
CAVE = 0x78f800
LENGTH_STAGES = (300, 305, 306)
STOCK_L = 4465.0

MOVE_MID = ((-50.0, 147.0, 135.0), (-12.0, 125.0, 0.0), 20.0)
MOVE_NEAR_MID = ((-46.0, 142.0, 110.0), (-8.0, 128.0, 0.0), 20.0)
MOVE_NEAR = ((13.0, 136.0, 95.0), (-7.0, 131.0, 0.0), 20.0)
WALK_MOTION_RECORD = 2739


def low_priority():
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetPriorityClass(k.GetCurrentProcess(), 0x40)
    except Exception:
        pass


def her_to_stage(p):
    """her local frame (faces +z) -> stage frame (she faces +x): (x, y, z) -> (z, y, -x)."""
    p = np.asarray(p, np.float64)
    return np.stack([p[..., 2], p[..., 1], -p[..., 0]], -1)


def camera(cam):
    eye, tgt, fov = cam
    return her_to_stage(eye), her_to_stage(tgt), fov


def scene_dir():
    return os.path.join(SCENE_DIR, SCENE)


def load_info():
    return json.load(open(os.path.join(scene_dir(), 'scene.json'), encoding='utf-8'))


def to_stage(pu, zc):
    """Unity world (m) -> stage cm: x mirrored about her line, z about the segment centre."""
    pu = np.asarray(pu, np.float64)
    return np.stack([-(pu[..., 0] - HER_X) * S, pu[..., 1] * S, (pu[..., 2] - zc) * S], -1)


def lot_range(info, lot):
    """Unity z range of a lot (its road piece)."""
    for o in info['objects']:
        if '/%s/' % lot in o['path'] and o['path'].endswith('mesh_road001'):
            z = np.array(o['world'])[2, 3]
            return z - LOT_M, z
    raise KeyError(lot)


class Obj:
    pass


def collect(info, lots=LOTS):
    """the objects of the segment's lots (Unity world), with their materials."""
    sdir = scene_dir()
    lms = info.get('lightmaps') or []
    meshc = {}
    out = []
    for o in info['objects']:
        lot = next((l for l in lots if '/%s/' % l in o['path']), None)
        if lot is None or not o['materials'] or not o.get('enabled', True):
            continue
        if o['mesh'] not in meshc:
            meshc[o['mesh']] = np.load(os.path.join(sdir, o['mesh']))
        d = meshc[o['mesh']]
        W = np.array(o['world'])
        pu = d['pos'].astype(np.float64) @ W[:3, :3].T + W[:3, 3]
        name = o['path'].split('/')[-1]
        if pu[:, 0].mean() < DROP_BELOW_X and not any(k in name for k in KEEP_ALWAYS):
            continue
        nu = d['normal'].astype(np.float64) @ W[:3, :3].T if len(d['normal']) else np.tile([0.0, 1.0, 0.0], (len(pu), 1))
        mirror = np.linalg.det(W[:3, :3]) < 0
        li = o['lightmap'][0] if o['lightmap'] else 65535
        for si in range(o['submeshes']):
            mname = o['materials'][min(si, len(o['materials']) - 1)]
            m = info['materials'].get(mname)
            if m is None or '_MainTex' not in m['textures']:
                continue
            sh = m['shader'] or ''
            tris = d['sub%d' % si].reshape(-1, 3).astype(np.int64)
            ob = Obj()
            ob.name, ob.path, ob.lot = name, o['path'], lot
            ob.pos_u, ob.nrm_u = pu, nu
            ob.tris = tris if mirror else tris[:, ::-1]
            ob.uv0 = d['uv0'].astype(np.float64) if len(d['uv0']) else np.zeros((len(pu), 2))
            ob.albedo = m['textures']['_MainTex']['name']
            ob.cutout = 'Cutoff' in sh or 'Blend' in sh
            ob.double = 'Double Sided' in sh or 'Blend' in sh
            ob.lm = None
            if 'Lightmap' in sh and li < len(lms) and lms[li] and len(d['uv1']):
                sx, sy, ox, oy = o['lightmap'][1]
                ob.lm = li
                ob.uv_lm = d['uv1'].astype(np.float64) * [sx, sy] + [ox, oy]
            out.append(ob)
    return out


def _shelf_pack(sizes, W, H, n_atlas):
    """sizes [(w, h)] -> [(atlas, x, y)] or None (shelf packing, tallest first)."""
    order = sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0]))
    place = [None] * len(sizes)
    a, x, y, shelf = 0, 0, 0, 0
    for i in order:
        w, h = sizes[i]
        if w > W or h > H:
            return None
        if x + w > W:
            x, y, shelf = 0, y + shelf, 0
        if y + h > H:
            a, x, y, shelf = a + 1, 0, 0, 0
            if a >= n_atlas:
                return None
        place[i] = (a, x, y)
        x += w
        shelf = max(shelf, h)
    return place


def lightmap_atlases(objs, log=print):
    """pack the lightmap region of every lightmapped object into LM_ATLASES atlases of LM_PX (one scale for all, as large as fits; x 2 baked in)."""
    from PIL import Image
    sdir = scene_dir()
    info = load_info()
    src = {}
    items = []
    for ob in objs:
        if ob.lm is None:
            continue
        if ob.lm not in src:
            f = info['lightmaps'][ob.lm]
            src[ob.lm] = np.asarray(Image.open(os.path.join(sdir, f)).convert('RGB')).astype(np.float64)
        img = src[ob.lm]
        h, w = img.shape[:2]
        lo, hi = ob.uv_lm.min(0), ob.uv_lm.max(0)
        x0, x1 = lo[0] * w, hi[0] * w
        y0, y1 = (1 - hi[1]) * h, (1 - lo[1]) * h
        items.append((ob, x0, y0, max(x1 - x0, 1.0), max(y1 - y0, 1.0)))
    best = None
    k = 1.0
    while k > 0.05:
        sizes = [(int(math.ceil(rw * k)) + 2 * LM_PAD, int(math.ceil(rh * k)) + 2 * LM_PAD) for _, _, _, rw, rh in items]
        place = _shelf_pack(sizes, LM_PX, LM_PX, LM_ATLASES)
        if place is not None:
            best = (k, sizes, place)
            break
        k -= 0.02
    if best is None:
        raise ValueError('lightmaps do not fit')
    k, sizes, place = best
    atl = [np.zeros((LM_PX, LM_PX, 3), np.float64) for _ in range(LM_ATLASES)]
    for (ob, x0, y0, rw, rh), (sw, shh), (a, ax, ay) in zip(items, sizes, place):
        img = src[ob.lm]
        h, w = img.shape[:2]
        iw, ih = sw - 2 * LM_PAD, shh - 2 * LM_PAD
        gx = (np.arange(sw) - LM_PAD + 0.5) / iw
        gy = (np.arange(shh) - LM_PAD + 0.5) / ih
        sx = np.clip(x0 + np.clip(gx, 0, 1) * rw - 0.5, 0, w - 1)
        sy = np.clip(y0 + np.clip(gy, 0, 1) * rh - 0.5, 0, h - 1)
        X, Y = np.meshgrid(sx, sy)
        xi, yi = np.floor(X).astype(int), np.floor(Y).astype(int)
        fx, fy = (X - xi)[..., None], (Y - yi)[..., None]
        xj, yj = np.minimum(xi + 1, w - 1), np.minimum(yi + 1, h - 1)
        patch = ((img[yi, xi] * (1 - fx) + img[yi, xj] * fx) * (1 - fy) + (img[yj, xi] * (1 - fx) + img[yj, xj] * fx) * fy)
        atl[a][ay:ay + shh, ax:ax + sw] = patch
        u = (ob.uv_lm[:, 0] * w - x0) / rw
        v = ((1 - ob.uv_lm[:, 1]) * h - y0) / rh
        ob.lm_atlas = a
        ob.uv_atlas = np.stack([(ax + LM_PAD + u * iw) / LM_PX, 1.0 - (ay + LM_PAD + v * ih) / LM_PX], -1)
    used = sum(s[0] * s[1] for s in sizes)
    log('lightmaps: %d regions from %d lightmaps -> %d atlases of %d px at %.2f x the source density (%.0f %% filled)'
        % (len(items), len(src), LM_ATLASES, LM_PX, k, 100.0 * used / (LM_ATLASES * LM_PX * LM_PX)))
    out = [Image.fromarray(np.clip(a * LM_TEXTURE_SCALE, 0, 255).astype(np.uint8)) for a in atl]
    return out, k


def gain(im, g):
    """PIL RGBA image with its colour multiplied by g (clamped), alpha kept."""
    from PIL import Image
    a = np.asarray(im.convert('RGBA')).astype(np.float64)
    a[..., :3] = np.clip(a[..., :3] * g, 0, 255)
    return Image.fromarray(a.astype(np.uint8))


def dilate_alpha(rgba, passes=24):
    """fill the colour of transparent texels from their opaque neighbours (premultiplied blur), so bilinear filtering and mips at cut-out edges keep the leaf colour."""
    a = rgba[..., 3:4].astype(np.float64) / 255.0
    rgb = rgba[..., :3].astype(np.float64)
    known = (a >= 0.5).astype(np.float64)
    acc = rgb * known
    wsum = known.copy()
    out = rgb.copy()
    cur_c, cur_w = acc, wsum
    for _ in range(passes):
        pc = np.pad(cur_c, ((1, 1), (1, 1), (0, 0)), mode='wrap')
        pw = np.pad(cur_w, ((1, 1), (1, 1), (0, 0)), mode='wrap')
        cur_c = (pc[:-2, 1:-1] + pc[2:, 1:-1] + pc[1:-1, :-2] + pc[1:-1, 2:] + pc[1:-1, 1:-1])
        cur_w = (pw[:-2, 1:-1] + pw[2:, 1:-1] + pw[1:-1, :-2] + pw[1:-1, 2:] + pw[1:-1, 1:-1])
    fill = cur_c / np.maximum(cur_w, 1e-9)
    out = np.where(known > 0, rgb, np.where(cur_w > 0, fill, rgb))
    res = rgba.copy()
    res[..., :3] = np.clip(out, 0, 255).astype(np.uint8)
    return res


def albedo_image(name, cutout, px):
    """EVERY albedo -> PIL RGBA at px (cut-out: colour dilated, alpha resized with the premultiplied colour so the 0.5 threshold keeps the leaf shapes)."""
    from PIL import Image
    info = load_info()
    im = Image.open(os.path.join(scene_dir(), info['textures'][name]['file'])).convert('RGBA')
    if not cutout:
        return im.convert('RGB').resize((px, px), Image.LANCZOS).convert('RGBA')
    arr = dilate_alpha(np.asarray(im))
    small = Image.fromarray(arr).resize((px, px), Image.LANCZOS)
    return small


class MeshOut:
    def __init__(self, kind, tex, tex2=None):
        self.kind = kind
        self.double = False
        self.tex, self.tex2 = tex, tex2
        self.P, self.N, self.U, self.U2, self.T = [], [], [], [], []
        self.n = 0

    def add(self, pos, nrm, uv, uv2, tris):
        self.P.append(pos)
        self.N.append(nrm)
        self.U.append(uv)
        self.U2.append(uv2 if uv2 is not None else np.zeros((len(pos), 2)))
        self.T.append(tris + self.n)
        self.n += len(pos)

    def arrays(self):
        return (np.vstack(self.P), np.vstack(self.N), np.vstack(self.U), np.vstack(self.U2), np.vstack(self.T))


def tile_of(lot, lots=LOTS):
    """lots in Unity z order: first (lowest z) -> c, middle -> b, last -> a."""
    return {lots[0]: 'c', lots[1]: 'b', lots[2]: 'a'}[lot]


def segment_meshes(objs, zc):
    """{tile: [MeshOut]} merged per (kind, textures, sidedness)."""
    tiles = {'a': {}, 'b': {}, 'c': {}}
    for ob in objs:
        if ob.cutout:
            key = ('cut', ob.albedo, None, True)
        elif ob.lm is not None:
            key = ('lm', 'lm%d' % ob.lm_atlas, ob.albedo, ob.double)
        else:
            key = ('tex', ob.albedo, None, ob.double)
        d = tiles[tile_of(ob.lot)]
        if key not in d:
            d[key] = MeshOut(key[0], key[1], key[2])
            d[key].double = key[3]
        pos = to_stage(ob.pos_u, zc)
        nrm = ob.nrm_u * [-1.0, 1.0, 1.0]
        if key[0] == 'lm':
            d[key].add(pos, nrm, ob.uv_atlas, ob.uv0, ob.tris)
        else:
            d[key].add(pos, nrm, ob.uv0, None, ob.tris)
    return {t: list(v.values()) for t, v in tiles.items()}


def quad(x, y0, y1, z0, z1, u_z0, u_z1, v0, v1):
    """a vertical quad in the plane x = const facing +x (the cameras look at -x, screen right = -z), counter-clockwise like NLPP's front faces."""
    P = np.array([[x, y0, z1], [x, y0, z0], [x, y1, z0], [x, y1, z1]], np.float64)
    U = np.array([[u_z1, v0], [u_z0, v0], [u_z0, v1], [u_z1, v1]], np.float64)
    N = np.tile([1.0, 0.0, 0.0], (4, 1))
    T = np.array([[0, 1, 2], [0, 2, 3]])
    return P, N, U, T


def bg_meshes(info, zc):
    """the far layer: EVERY's back cards re-tiled with period L over [-L, L], and the sky plane."""
    out = []
    cards = MeshOut('cut', 'e_road102_sm_bsm_alp')
    cards.double = True
    for o in info['objects']:
        if not o['path'].startswith('Root/Offset/e_back01/'):
            continue
        W = np.array(o['world'])
        d = np.load(os.path.join(scene_dir(), o['mesh']))
        pu = d['pos'] @ W[:3, :3].T + W[:3, 3]
        uv = d['uv0']
        x = float(pu[:, 0].mean())
        y0, y1 = float(pu[:, 1].min()), float(pu[:, 1].max())
        v0, v1 = float(uv[:, 1].min()), float(uv[:, 1].max())
        span_u = float(uv[:, 0].max() - uv[:, 0].min())
        span_m = float(pu[:, 2].max() - pu[:, 2].min())
        reps = max(1, int(round(PERIOD_M * span_u / span_m)))
        xs = -(x - HER_X) * S
        P, N, U, T = quad(xs, y0 * S, y1 * S, -L, L, 2.0 * reps, 0.0, v0, v1)
        cards.add(P, N, U, None, T)
    out.append(cards)
    sky = MeshOut('tex', 'sky')
    P, N, U, T = quad(SKY_X, -800.0, 6000.0, -L, L, 2.0, 0.0, 0.0, 1.0)
    sky.add(P, N, U, None, T)
    out.append(sky)
    return out, {'sky': sky_texture(info)}


def sky_texture(info, size=(32, 128)):
    """vertical gradient of EVERY's sky towards the houses (Unity +x, yaw 45..135), seen from her eye over the sky plane's height (y -800..6000 at SKY_X)."""
    from PIL import Image
    import scene_survey as ss
    faces, _ = ss.load_cube(scene_dir())
    w, h = size
    eye_y = 147.0
    dist = abs(SKY_X) + 135.0
    rows = []
    for r in range(h):
        y = 6000.0 - (r + 0.5) / h * 6800.0
        el = math.atan2(y - eye_y, dist)
        el = max(el, math.radians(1.0))
        yaws = np.radians(np.linspace(45, 135, 64))
        dirs = np.stack([np.sin(yaws) * math.cos(el), np.full_like(yaws, math.sin(el)), np.cos(yaws) * math.cos(el)], -1)
        rows.append(room3d.cube_sample(faces, dirs).mean(0))
    col = np.clip(np.array(rows), 0, 255)
    img = np.repeat(col[:, None, :], w, 1).astype(np.uint8)
    return Image.fromarray(img).convert('RGBA')


VERTEX7 = parts.VERTEX
VERTEX8 = room3d.VERTEX8


def write_smes(meshes, bones):
    """SMES with 7-attribute (one uv) or 8-attribute (uv + uv2) vertices per mesh."""
    n = len(meshes)
    out = bytearray(12 + 32 * n)
    descs = []
    for mo, mat in meshes:
        P, N, U, U2, T = mo.arrays()
        if len(P) > 65535 or len(T) * 3 > 65535:
            raise ValueError('mesh too large: %d vertices, %d triangles' % (len(P), len(T)))
        nattr = 8 if mo.kind == 'lm' else 7
        v = np.zeros(len(P), VERTEX8 if nattr == 8 else VERTEX7)
        v['pos'], v['nrm'], v['tan'] = P, N, (0.0, 1.0, 0.0)
        v['uv'] = U
        if nattr == 8:
            v['uv2'] = U2
        v['w'] = (1.0, 0.0, 0.0, 0.0)
        bo = len(out)
        out += struct.pack('<15f', *parts.mesh_box(P))
        vbo = len(out)
        out += v.tobytes()
        primo = len(out)
        idx = T.reshape(-1).astype('<u2')
        out += b'SKIN' + struct.pack('<II', 4, 0)
        pay = parts._pad4(struct.pack('<HH', 1, 0))
        out += b'BONI' + struct.pack('<I', len(pay)) + pay
        pay = parts._pad4(struct.pack('<HH', 0, len(idx)) + idx.tobytes())
        out += b'IDX ' + struct.pack('<I', len(pay)) + pay
        out += bytes(8)
        descs.append((2 if nattr == 8 else 1, bo, nattr, len(P), vbo, primo, 0, mat))
    bto = len(out)
    out += struct.pack('<I%dI' % len(bones), len(bones), *bones)
    struct.pack_into('<4sII', out, 0, b'SMES', bto, n)
    for i, dsc in enumerate(descs):
        struct.pack_into('<8I', out, 12 + 32 * i, *dsc)
    return bytes(out)


def template_materials(tsmat):
    """record 220's material kinds: (2 units culled / double-sided, 1 unit culled / double-sided, alpha-tested double-sided)."""
    ms = parts.parse_smat(tsmat)
    stat = [m.chunk('STAT')[:2] for m in ms]
    pick = {}
    for m, s in zip(ms, stat):
        n = len(m.texi())
        key = ({b'\x1c\x00': 'cull', b'\x18\x00': 'double', b'\x19\x00': 'alpha'}.get(s), n)
        pick.setdefault(key, m)
    out = {'lm': pick[('cull', 2)], 'lm_ds': pick[('double', 2)], 'tex': pick[('cull', 1)],
           'tex_ds': pick[('double', 1)], 'cut': pick[('alpha', 1)]}
    for k in ('lm', 'lm_ds'):
        out[k] = parts.Material(list(out[k].chunks))
        out[k].set_chunk('COMB', comb_with_scale(out[k].chunk('COMB'), 4, TEV_SCALE))
    return out


COMB_HEAD, COMB_STAGE, COMB_RGB_SCALE = 8, 19, 17


def comb_with_scale(comb, source, scale):
    """COMB bytes with the rgb scale set on the stage whose rgb sources use `source` (4 = texture unit 1: the albedo stage of the lightmapped material)."""
    c = bytearray(comb)
    n = c[4]
    hit = 0
    for k in range(n - 1):
        o = COMB_HEAD + k * COMB_STAGE
        if source in c[o:o + 3]:
            c[o + COMB_RGB_SCALE] = {1: 0, 2: 1, 4: 2}[scale]
            hit += 1
    if hit != 1:
        raise ValueError('COMB: %d stages use source %d' % (hit, source))
    return bytes(c)


def tex_bytes(px_w, px_h, fmt, mip=2):
    return parts.tex_size(px_w, px_h, mip, fmt)


def build_pack(log=print, previews=True):
    """-> (repack_img.Pack, meta, {texture key: PIL image}, {tile: [MeshOut]})."""
    import repack_img
    info = load_info()
    lo_c, hi_c = lot_range(info, LOTS[0])[0], lot_range(info, LOTS[-1])[1]
    zc = (lo_c + hi_c) / 2.0
    if abs((hi_c - lo_c) - PERIOD_M) > 1e-3:
        raise ValueError('lots %s span %.2f m, not %.1f' % (LOTS, hi_c - lo_c, PERIOD_M))
    objs = collect(info)
    lms, lm_scale = lightmap_atlases(objs, log)
    tiles = segment_meshes(objs, zc)
    bgm, extra = bg_meshes(info, zc)
    tiles['bg'] = bgm
    texs = {}
    for i, im in enumerate(lms):
        texs['lm%d' % i] = (im.convert('RGBA'), 12)
    cut_names = {m.tex for t in tiles.values() for m in t if m.kind == 'cut'}
    lit = {m.tex2 for t in tiles.values() for m in t if m.kind == 'lm'}
    unlit_only = {m.tex for t in tiles.values() for m in t if m.kind != 'lm'} - lit
    for t in tiles.values():
        for m in t:
            for k in (m.tex, m.tex2):
                if k is None or k in texs:
                    continue
                if k in extra:
                    texs[k] = (gain(extra[k], NLPP_GAIN), 12)
                    continue
                px = ALBEDO_PX_OVERRIDE.get(k, ALBEDO_PX)
                cut = k in cut_names
                im = albedo_image(k, cut, px)
                if k in unlit_only:
                    im = gain(im, NLPP_GAIN)
                texs[k] = (im, 13 if cut else 12)
    names = sorted(texs, key=lambda k: (not k.startswith('lm'), k))
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    tp = repack_img.read_pack(img, TEMPLATE)
    hdr = img.pack_header(TEMPLATE)
    img.f.close()
    st = hdr['strtab']
    by_name = {e.name: e for e in tp.entries}
    models = ('a', 'b', 'bg', 'c')
    mats_t = template_materials(by_name['bg_move00_a.smat'].data)
    texi_ent = next(e for e in tp.entries if e.tag == b'TEXI')
    tex_ent = next(e for e in tp.entries if e.tag == b'TEX ')
    ttexi = parts.seri_read(texi_ent.data)
    nt = len(names)
    E_TEXI = 5
    E_SMES = E_TEXI + nt
    E_SMAT = E_SMES + 4
    E_BONE = E_SMAT + 4
    E_TEX = E_BONE + 4
    entries = []
    smes_l, smat_l, bone_l = [], [], []
    stats = dict(models={}, verts=0, tris=0)
    for mi, mname in enumerate(models):
        tm = parts.seri_read(by_name['bg_move00_%s.mdl' % mname].data)
        meshes = [m for m in tiles[mname] if m.n]
        used = []
        for m in meshes:
            for k in ([m.tex, m.tex2] if m.kind == 'lm' else [m.tex]):
                if k not in used:
                    used.append(k)
        local = {k: i for i, k in enumerate(used)}
        mats = []
        for m in meshes:
            if m.kind == 'lm':
                mt = parts.Material(list(mats_t['lm_ds' if m.double else 'lm'].chunks))
                mt.set_texi(0, local[m.tex])
                mt.set_texi(1, local[m.tex2])
            elif m.kind == 'cut':
                mt = parts.Material(list(mats_t['cut'].chunks))
                mt.set_texi(0, local[m.tex])
            else:
                mt = parts.Material(list(mats_t['tex_ds' if m.double else 'tex'].chunks))
                mt.set_texi(0, local[m.tex])
            mats.append(mt)
        _, _, tnames = tm.get(st, 'meshname')
        _, _, tmats = tm.get(st, 'matname')

        def ids(tl, n, base):
            return [tl[i] if i < len(tl) else base + i for i in range(n)]
        mdl = parts.Seri(list(tm.members))
        mdl.set(st, 'bone', E_BONE + mi)
        mdl.set(st, 'smes', E_SMES + mi)
        mdl.set(st, 'smat', E_SMAT + mi)
        mdl.set(st, 'meshname', ('a', 'i', ids(tnames, len(meshes), 60000)))
        mdl.set(st, 'matname', ('a', 'i', ids(tmats, len(mats), 61000)))
        mdl.set(st, 'texi', ('a', 'i', [E_TEXI + names.index(k) for k in used]))
        entries.append(repack_img.Entry(b'MDL ', 'bg_every00_%s.mdl' % mname, parts.seri_write(mdl)))
        tsmes = by_name['bg_move00_%s.smes' % mname]
        bto = struct.unpack_from('<I', tsmes.data, 4)[0]
        cnt = struct.unpack_from('<I', tsmes.data, bto)[0]
        bones = list(struct.unpack_from('<%dI' % cnt, tsmes.data, bto + 4))
        smes = write_smes([(m, i) for i, m in enumerate(meshes)], bones)
        smes_l.append(repack_img.Entry(b'SMES', 'bg_every00_%s.smes' % mname, smes, tsmes.memflags, True))
        tsmat = by_name['bg_move00_%s.smat' % mname]
        smat_l.append(repack_img.Entry(b'SMAT', 'bg_every00_%s.smat' % mname, parts.write_smat(mats), tsmat.memflags, True))
        tb = by_name['bg_move00_%s.bone' % mname]
        bone_l.append(repack_img.Entry(b'BONE', 'bg_every00_%s.bone' % mname, tb.data, tb.memflags, True))
        nv = sum(m.n for m in meshes)
        ntri = sum(sum(len(t) for t in m.T) for m in meshes)
        stats['models'][mname] = dict(meshes=len(meshes), verts=nv, tris=ntri, smes_bytes=len(smes), textures=used)
        stats['verts'] += nv
        stats['tris'] += ntri
    texdata = []
    for k in names:
        im, fmt = texs[k]
        s = parts.Seri(list(ttexi.members))
        s.set(st, 'w', im.width)
        s.set(st, 'h', im.height)
        s.set(st, 'mipmap', 2)
        s.set(st, 'format', fmt)
        s.set(st, 'tex', E_TEX + len(texdata))
        entries.append(repack_img.Entry(b'TEXI', 'Textures__every_%s.texi' % k, parts.seri_write(s)))
        texdata.append(parts.encode_tex(im, fmt, mip=2))
    entries += smes_l + smat_l + bone_l
    for k, data in zip(names, texdata):
        entries.append(repack_img.Entry(b'TEX ', 'Textures__every_%s.texi' % k, data, tex_ent.memflags, True))
    if [e.tag for e in entries[:4]] != [b'MDL '] * 4 or E_TEXI != 5:
        raise ValueError('entry layout')
    pack = repack_img.Pack(tp.kind, entries, st, tp.version)
    tb_total = sum(len(d) for d in texdata)
    big = [(k, texs[k][0].size) for k in names if max(texs[k][0].size) > room3d.MAX_TEX_PX]
    if big or tb_total > room3d.TEX_BUDGET:
        raise ValueError('textures over the limits: %s, %d bytes' % (big, tb_total))
    stats.update(textures=[(k, texs[k][0].size, texs[k][1], len(d)) for k, d in zip(names, texdata)],
                 texture_bytes=tb_total, lightmap_scale=lm_scale, length_cm=L, lots=list(LOTS), her_x_unity=HER_X,
                 segment_z_unity=[lo_c, hi_c])
    if previews:
        td = os.path.join(OUT, 'textures')
        os.makedirs(td, exist_ok=True)
        for k in names:
            texs[k][0].save(os.path.join(td, k + '.png'))
    log('street: %d verts, %d tris; %d textures, %d bytes; models %s' % (
        stats['verts'], stats['tris'], nt, tb_total,
        {k: (v['meshes'], v['verts']) for k, v in stats['models'].items()}))
    return pack, stats, {k: texs[k][0] for k in names}, tiles


def cmd_build(log=print):
    import repack_img
    low_priority()
    os.makedirs(OUT, exist_ok=True)
    pack, stats, texs, tiles = build_pack(log)
    data, unpacked, data_start, flags = repack_img.build_pack(pack)[:4]
    open(PACK, 'wb').write(data)
    stats.update(pack_bytes=len(data), unpacked_bytes=unpacked)
    json.dump(stats, open(os.path.join(OUT, 'bg_every00.json'), 'w'), indent=1, default=str)
    log('wrote %s: %d bytes packed, %d unpacked (record 220: 1 643 516; bg_move09 2 187 136)' % (PACK, len(data), unpacked))
    return stats


ENTRY_NAME = 'bg_every00_a.mdl'


def records(base_img, rep, log=print):
    """{new record: PACK bytes} for the street, numbered after the base image's last record and every record in `rep` (the build's other new records)."""
    img = unpack_img.Img(base_img)
    try:
        rec = max([img.hdr[4] - 1] + list(rep)) + 1
        if img.pack_header(TEMPLATE)['entries'][0]['name'] != 'bg_move00_a.mdl':
            raise SystemExit('record %d is not bg_move00 in %s' % (TEMPLATE, base_img))
    finally:
        img.f.close()
    if not os.path.exists(PACK):
        raise SystemExit('%s missing: py -3.7 tools/every/vr/street3d.py build' % PACK)
    data = open(PACK, 'rb').read()
    log('record %d: EVERY street bg_every00 (%d bytes; stages 300 / 305 / 306 via code.ips)' % (rec, len(data)))
    return {rec: data}


def find_record(img_path):
    """the record holding the street in a built img.bin (searched from the end)."""
    img = unpack_img.Img(img_path)
    try:
        n = img.hdr[4]
        for rec in range(n - 1, max(n - 2000, 0), -1):
            if img.records[rec][0] != b'PAK ':
                continue
            try:
                e = img.pack_header(rec)['entries']
            except Exception:
                continue
            if e and e[0]['name'] == ENTRY_NAME:
                return rec
    finally:
        img.f.close()
    return None


def _branch(src, dst):
    """ARM `b dst` placed at src."""
    return 0xEA000000 | (((dst - (src + 8)) >> 2) & 0xFFFFFF)


def code_patches(rec):
    """[(address, stock u32, new u32)]: the stage literal, the whole-record id the stage setter requests, and the segment length of the three stages that show record 220."""
    f = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]
    out = [(STAGE_LITERAL, (TEMPLATE << 16) | 3, (rec << 16) | 3),
           (SETTER_MOV, SETTER_MOV_STOCK, _branch(SETTER_MOV, CAVE)),
           (CAVE, 0, 0xE59F4000),
           (CAVE + 4, 0, _branch(CAVE + 4, SETTER_JOIN)),
           (CAVE + 8, 0, rec << 16)]
    for s in LENGTH_STAGES:
        out.append((LENGTH_TABLE + 4 * (s - 300), f(STOCK_L), f(L)))
    return out


def add_code_patches(ips, img_path, log=print, code=None):
    """append the street's patches to the IPS file `ips` (in place) for the street record found in `img_path`."""
    rec = find_record(img_path)
    if rec is None:
        raise SystemExit('the street record is not in %s' % img_path)
    if rec > 0xffff:
        raise SystemExit('record %d does not fit an asset id' % rec)
    if code is None and os.path.exists(CODE_BIN):
        code = open(CODE_BIN, 'rb').read()
    data = open(ips, 'rb').read()
    if data[:5] != b'PATCH' or data[-3:] != b'EOF':
        raise SystemExit('%s is not an IPS file' % ips)
    add = b''
    for addr, stock, new in code_patches(rec):
        off = addr - CODE_BASE
        if code is not None and struct.unpack_from('<I', code, off)[0] != stock:
            raise SystemExit('code.bin 0x%x is not 0x%08x' % (addr, stock))
        add += off.to_bytes(3, 'big') + (4).to_bytes(2, 'big') + struct.pack('<I', new)
    open(ips, 'wb').write(data[:-3] + add + b'EOF')
    log('code.ips: stages 300 / 305 / 306 -> record %d (setter 0x%x via cave 0x%x, loader literal 0x%x), segment length %.1f cm (was %.0f)'
        % (rec, SETTER_MOV, CAVE, STAGE_LITERAL, L, STOCK_L))
    return rec


def phase_offsets(phase, length):
    out = []
    for k in range(3):
        lo = -(3 - k) * length / 3.0
        o = phase - length
        while o < lo:
            o += length
        while o >= lo + length:
            o -= length
        out.append(round(o, 3))
    return sorted(set(out))


def shifted(batches, dz):
    out = []
    for b in batches:
        c = room3d.Batch(b.pos + np.array([0.0, 0.0, dz]), b.tris, b.uv, b.tex, b.name, b.alpha)
        c.tex2, c.uv2, c.cull, c.vcol = b.tex2, b.uv2, b.cull, b.vcol
        out.append(c)
    return out


def treadmill(models, length, phase):
    out = []
    for dz in phase_offsets(phase, length):
        for bs in models.values():
            out += shifted(bs, dz)
    return out


def pack_models(pack):
    """{model: [Batch]} from a built Pack (both units multiplied, cut-outs alpha-tested)."""
    st = pack.strtab
    ents = [(e.tag.decode('latin-1'), e.name, e.data) for e in pack.entries]
    cache = {}
    out = {}
    import scene_survey as ss
    for tag, name, data in ents:
        if tag != 'MDL ':
            continue
        mdl = parts.seri_read(data)
        texi = list(mdl.get(st, 'texi')[2])
        texs = [ss._texture(ents, st, e, cache) for e in texi]
        meshes, _ = room3d.parse_smes_any(ents[mdl.get(st, 'smes') - 1][2])
        mats = parts.parse_smat(ents[mdl.get(st, 'smat') - 1][2])
        bl = []
        for verts, groups, mat, box, nattr in meshes:
            ti = mats[mat].texi()
            tris = np.concatenate([g.idx for g in groups]).reshape(-1, 3)
            b = room3d.Batch(verts['pos'], tris, verts['uv'], texs[ti[0]][4], name, texs[ti[0]][3] == 13)
            stat = mats[mat].chunk('STAT')[0]
            b.cull = (stat & 4) != 0
            if nattr == 8 and len(ti) > 1:
                b.tex2, b.uv2 = texs[ti[1]][4], verts['uv2'].astype(np.float64)
                comb = mats[mat].chunk('COMB')
                sc = max(comb[COMB_HEAD + k * COMB_STAGE + COMB_RGB_SCALE] for k in range(comb[4] - 1))
                if sc:
                    b.vcol = np.full((len(verts), 3), float(1 << sc))
                b.alpha = b.alpha or texs[ti[1]][3] == 13
            bl.append(b)
        out[name.split('_')[-1][:-4]] = bl
    return out


def walk_motion():
    """LW_TSUUJYOU_01_00's .mot (her walk loop) extracted to the output folder."""
    p = os.path.join(OUT, 'm_06000_10.mot')
    if not os.path.exists(p):
        img = unpack_img.Img(unpack_img.DEFAULT_IMG)
        h = img.pack_header(WALK_MOTION_RECORD)
        e = h['entries'][0]
        open(p, 'wb').write(img.entry_data(h, e))
        img.f.close()
    return p


def girl_stage(frame=0):
    """Rinko on her walk loop, in the stage frame (she faces stage +x at the origin)."""
    bs = room3d.girl_batches(walk_motion(), frame)
    for b in bs:
        b.pos = her_to_stage(b.pos)
    return bs


def screens(batches, cam, bg=(150, 170, 200)):
    import scene_survey as ss
    eye, tgt, fov = camera(cam)
    vis = ss.view_cull(batches, eye, tgt, 80.0, (480, 400), margin=0.2)
    return room3d.render_screens(vis, eye, tgt, fov, cull=True, bg=bg)


def top_screen(batches, cam, bg=(150, 170, 200)):
    """the 3DS top screen (400 x 240) as held in the book grip: 240 wide, 400 tall."""
    return screens(batches, cam, bg)[:, :room3d.TOP[0]].copy()


def cmd_previews(log=print):
    import scene_survey as ss
    from PIL import Image
    low_priority()
    os.makedirs(OUT, exist_ok=True)
    pk = read_pack_bytes(open(PACK, 'rb').read())
    new = pack_models(pk)
    nlpp, _ = ss.record_models(TEMPLATE)
    nlpp = {k.split('_')[-1]: v for k, v in nlpp.items()}
    girl = girl_stage(0)
    rows = []
    for label, cam in (('MOVE_MID', MOVE_MID), ('MOVE_NEAR_MID', MOVE_NEAR_MID), ('MOVE_NEAR', MOVE_NEAR)):
        a = screens(treadmill(nlpp, STOCK_L, 0.0) + girl, cam)
        b = screens(treadmill(new, L, 0.0) + girl, cam)
        rows.append(['%s (both screens, book grip: top screen left, hers right)' % label,
                     (a, 'NLPP bg_move00 (record 220)'), (b, 'EVERY street (new record)')])
        log('preview %s' % label)
    ss.sheet(rows, os.path.join(OUT, 'compare_screens.png'), 'Walk cameras: NLPP vs EVERY street, Rinko at her walking position')
    a = top_screen(treadmill(nlpp, STOCK_L, 0.0) + girl, MOVE_MID)
    b = top_screen(treadmill(new, L, 0.0) + girl, MOVE_MID)
    ss.sheet([[(a, 'NLPP bg_move00, MOVE_MID'), (b, 'EVERY street')]],
             os.path.join(OUT, 'compare_top.png'), 'Top screen (400 x 240, book grip) at the walk camera MOVE_MID')
    eps = 1.0
    phases = [0.0, L / 3 - eps, L / 3 + eps, 0.5 * L, 2 * L / 3 - eps, 2 * L / 3 + eps, L - eps]
    frames, diffs = [], []
    prev = None
    for ph in phases:
        im = screens(treadmill(new, L, ph) + girl, MOVE_MID)
        frames.append((im, 'phase %.0f cm  copies at %s' % (ph, phase_offsets(ph, L))))
        if prev is not None and abs(ph - prev[0]) <= 2 * eps + 1e-6:
            diffs.append((prev[0], ph, float(np.abs(im.astype(int) - prev[1].astype(int)).mean())))
        prev = (ph, im)
    im0 = screens(treadmill(new, L, eps) + girl, MOVE_MID)
    diffs.append((L - eps, L + eps, float(np.abs(im0.astype(int) - prev[1].astype(int)).mean())))
    ss.sheet([frames[:4], frames[4:] + [(im0, 'phase %.0f (= L + 1, after the wrap)' % eps)]],
             os.path.join(OUT, 'scroll_frames.png'), 'Scroll at MOVE_MID: phases around the slot changes and the wrap (2 cm apart)')
    strip = []
    for i in range(8):
        im = top_screen(treadmill(new, L, i * L / 8), MOVE_MID)
        strip.append((im, '%d / 8 of the segment' % i))
    ss.sheet([strip[:4], strip[4:]], os.path.join(OUT, 'scroll_strip.png'), 'Top screen through one 45 m segment (no girl)')
    json.dump(dict(diffs=diffs), open(os.path.join(OUT, 'scroll_diffs.json'), 'w'), indent=1)
    for d in diffs:
        log('mean abs pixel change %.0f -> %.0f cm: %.2f' % d)
    allb = treadmill(new, L, 0.0)
    tiles = [b for b in allb if abs(b.pos[:, 0]).max() < 4000]
    lo, hi = np.array([-2600.0, 0, -L]), np.array([500.0, 0, L])
    plan, (lo_, sc, mg) = room3d.render_ortho(tiles, lo, hi, size=700)
    im = Image.fromarray(plan)
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)

    def pt(x, z):
        return (mg + (x - lo[0]) * sc, mg + (z - lo[2]) * sc)
    d.ellipse([pt(-20, -20), pt(20, 20)], outline=(255, 0, 0), width=2)
    for cam in (MOVE_MID, MOVE_NEAR):
        e, t, f = camera(cam)
        d.line([pt(e[0], e[2]), pt(t[0] - 8 * (e[0] - t[0]), t[2] - 8 * (e[2] - t[2]))], fill=(255, 255, 0))
    for zz in (-L / 2, L / 2):
        d.line([pt(lo[0], zz), pt(hi[0], zz)], fill=(0, 255, 255))
    im.save(os.path.join(OUT, 'plan.png'))


def read_pack_bytes(data):
    """repack_img.Pack from PACK bytes (a built record)."""
    import repack_img

    class _Mem:
        def offset(self, i):
            return 0

        def read(self, off, n):
            return data[off:off + n]
    m = _Mem()
    hdr = unpack_img.Img.pack_header(m, 0)
    out = []
    for e in hdr['entries']:
        raw = unpack_img.Img.entry_data(m, hdr, e) if (e['raw_size'] or e['flags'] & 1) else b''
        out.append(repack_img.Entry(e['tag'], e['name'], raw, e['memflags'], bool(e['flags'] & 1)))
    return repack_img.Pack(hdr['kind'], out, hdr['strtab'], hdr['version'])


def main(argv):
    cmds = {'build': cmd_build, 'previews': cmd_previews}
    if argv and argv[0] in cmds:
        cmds[argv[0]]()
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
