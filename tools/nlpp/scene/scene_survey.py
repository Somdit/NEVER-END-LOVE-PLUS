# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Survey."""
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

OUT = os.path.join(local_paths.WORK, 'nlpp', 'scene_survey')
EVERY_DIR = os.path.join(OUT, 'every')
CODE_BIN = local_paths.CODE_BIN
CODE_BASE = 0x100000

STAGE_RECORDS = {300: 220, 301: 221, 302: 222, 303: 223, 304: 224, 305: 220, 306: 220, 307: 225,
                 308: 226, 309: 227, 310: 228, 311: 229, 312: 230, 313: 231, 314: 232, 315: 228,
                 316: 5503, 317: 5504, 318: 5505, 319: 5506, 320: 5751, 321: 5752}
MOVE_LENGTH_TABLE = 0x790dc4
ROOM_RECORDS = (233, 234, 235, 236, 237, 238, 239, 240, 241, 242)
MOVE_RECORDS = (220, 221, 222, 223, 224, 225, 226, 227, 228, 229, 230, 231, 232, 5503, 5504, 5505, 5506,
                5751, 5752)
CAM_WALK = ('cam_ang_travel_07_0', 448)
CAM_RIDE = ('cam_ang_travel_05_0', 446)

UNITY_TO_NLPP = room3d.UNITY_TO_NLPP


def low_priority():
    """idle CPU priority for this process (Windows), so a long render never loads the machine."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetPriorityClass(k.GetCurrentProcess(), 0x40)
    except Exception:
        pass


def move_lengths():
    d = open(CODE_BIN, 'rb').read()
    return {300 + i: struct.unpack_from('<f', d, MOVE_LENGTH_TABLE - CODE_BASE + 4 * i)[0] for i in range(22)}


def _texture(ents, st, e, cache):
    """TEXI entry (1-based) -> (name, w, h, fmt, RGBA array, data bytes)."""
    if e not in cache:
        tag, name, data = ents[e - 1]
        s = parts.seri_read(data)
        w, h, fmt, tex = (s.get(st, k) for k in ('w', 'h', 'format', 'tex'))
        raw = ents[tex - 1][2]
        if fmt in parts.TEXI_FORMATS:
            arr = np.asarray(parts.decode_tex(raw, w, h, fmt).convert('RGBA'))
        elif fmt == 7:
            arr = decode_rgb565(raw, w, h)
        else:
            arr = np.tile(np.array([200, 0, 200, 255], np.uint8), (h, w, 1))
        cache[e] = (name, w, h, fmt, arr, len(raw))
    return cache[e]


def decode_rgb565(data, w, h):
    """TEXI format 7 (RGB565, 8x8 Morton tiles, as parts.decode_tex lays tiles out)."""
    import bclim
    v = np.frombuffer(data, '<u2', w * h).astype(np.int64)
    out = np.zeros((h, w, 4), np.uint8)
    out[..., 3] = 255
    xy = np.array([bclim.morton(i) for i in range(64)])
    k = 0
    for ty in range(h // 8):
        for tx in range(w // 8):
            t = v[k:k + 64]
            out[ty * 8 + xy[:, 1], tx * 8 + xy[:, 0], 0] = (t >> 11) * 255 // 31
            out[ty * 8 + xy[:, 1], tx * 8 + xy[:, 0], 1] = ((t >> 5) & 63) * 255 // 63
            out[ty * 8 + xy[:, 1], tx * 8 + xy[:, 0], 2] = (t & 31) * 255 // 31
            k += 64
    return out


def record_models(rec, img=None):
    """{model name: [room3d.Batch]} of every MDL in a record (rooms: one, bg_move*: 3-4), plus stats {verts, tris, textures [(name, w, h, fmt, bytes)], tex_bytes, record_bytes}."""
    p, ents = room3d.read_pack(rec, img)
    st = p['strtab']
    cache = {}
    models = {}
    nv = nt = 0
    for tag, name, data in ents:
        if tag != 'MDL ':
            continue
        mdl = parts.seri_read(data)
        try:
            texi = list(mdl.get(st, 'texi')[2])
        except KeyError:
            texi = []
        texs = [_texture(ents, st, e, cache) for e in texi]
        meshes, _ = room3d.parse_smes_any(ents[mdl.get(st, 'smes') - 1][2])
        mats = parts.parse_smat(ents[mdl.get(st, 'smat') - 1][2])
        out = []
        for k, (verts, groups, mat, box, nattr) in enumerate(meshes):
            ti = mats[mat].texi()
            tris = np.concatenate([g.idx for g in groups]).reshape(-1, 3)
            nv += len(verts)
            nt += len(tris)
            tex = texs[ti[0]][4] if ti else None
            alpha = bool(ti) and texs[ti[0]][3] in (13, 10)
            b = room3d.Batch(verts['pos'], tris, verts['uv'], tex, '%s/%d' % (name, k), alpha)
            if nattr == 8 and len(ti) > 1:
                b.tex2, b.uv2 = texs[ti[1]][4], verts['uv2'].astype(np.float64)
                b.alpha = b.alpha or texs[ti[1]][3] in (13, 10)
            out.append(b)
        models[name[:-4]] = out
    stats = dict(verts=nv, tris=nt,
                 textures=[(v[0], v[1], v[2], v[3], v[5]) for v in cache.values()],
                 tex_bytes=sum(v[5] for v in cache.values()),
                 record_bytes=sum(len(d) for t, n, d in ents),
                 max_tex=max([max(v[1], v[2]) for v in cache.values()] or [0]))
    return models, stats


def shifted(batches, dz):
    out = []
    for b in batches:
        c = room3d.Batch(b.pos + np.array([0.0, 0.0, dz]), b.tris, b.uv, b.tex, b.name, b.alpha)
        c.tex2, c.uv2, c.cull, c.vcol = b.tex2, b.uv2, b.cull, b.vcol
        out.append(c)
    return out


def move_scene(models, length, copies=(-1, 0, 1)):
    out = []
    for name, bs in models.items():
        if name.endswith('_bg'):
            out += bs
        else:
            for c in copies:
                out += shifted(bs, c * length)
    return out


def view_cull(batches, eye, target, fov, size, near=1.0, margin=0.1, up=(0.0, 1.0, 0.0), fov_px=None, shift=(0, 0)):
    """keep only triangles that can touch the image (vectorised pre-pass for room3d.render)."""
    W, H = size
    E, r, u, f = room3d.look_at(eye, target, up)
    F = ((fov_px or W) / 2) / math.tan(math.radians(fov / 2))
    out = []
    for b in batches:
        d = b.pos - E
        z = d @ f
        zz = np.maximum(z, near)
        sx = W / 2 - shift[0] + F * (d @ r) / zz
        sy = H / 2 + shift[1] - F * (d @ u) / zz
        T = b.tris
        front = (z[T] >= near).any(1)
        lo_x, hi_x = sx[T].min(1), sx[T].max(1)
        lo_y, hi_y = sy[T].min(1), sy[T].max(1)
        mx, my = W * margin, H * margin
        behind = (z[T] < near).any(1)
        keep = front & ((behind) | ((hi_x >= -mx) & (lo_x <= W + mx) & (hi_y >= -my) & (lo_y <= H + my)))
        if keep.any():
            c = room3d.Batch(b.pos, T[keep], b.uv, b.tex, b.name, b.alpha)
            c.tex2, c.uv2, c.cull, c.vcol = b.tex2, b.uv2, b.cull, b.vcol
            out.append(c)
    return out


def render(batches, eye, target, fov=20.0, size=(400, 240), background=None, cull=False, bg=(150, 170, 200)):
    vis = view_cull(batches, eye, target, fov, size)
    return room3d.render(vis, eye, target, fov, size, cull=cull, near=5.0, bg=bg, background=background)


def sky_background(faces, eye, target, fov, size):
    """a cubemap seen as a skybox (direction only) in NLPP's frame."""
    W, H = size
    E, r, u, f = room3d.look_at(eye, target)
    F = (W / 2) / math.tan(math.radians(fov / 2))
    px, py = np.meshgrid(np.arange(W) + 0.5 - W / 2, H / 2 - (np.arange(H) + 0.5))
    dirs = px[..., None] / F * r + py[..., None] / F * u + f
    return room3d.cube_sample(faces, room3d.to_unity(dirs, 1.0))


def every_dir(scene):
    return os.path.join(EVERY_DIR, scene)


def load_cube(sdir, eye='l'):
    from PIL import Image
    info = json.load(open(os.path.join(sdir, 'scene.json'), encoding='utf-8'))
    cube = [k for k in info['cubemaps'] if k.endswith('_cb' + eye)]
    if not cube:
        return None, info
    faces = {f: np.asarray(Image.open(os.path.join(sdir, 'cube_%s_%s.png' % (cube[0], f))).convert('RGB'))
             for f in room3d.FACE_DIRS}
    return faces, info


def every_batches(sdir, scale=UNITY_TO_NLPP, origin=(0.0, 0.0, 0.0), lightmaps=True, skip=()):
    """all mesh renderers of a dumped EVERY scene as Batches in NLPP cm (x mirrored, Unity `origin` -> NLPP 0): albedo on uv0, the baked lightmap (x2) on uv1 * tiling + offset."""
    from PIL import Image
    info = json.load(open(os.path.join(sdir, 'scene.json'), encoding='utf-8'))
    texc, lmc, meshc = {}, {}, {}
    lms = info.get('lightmaps') or []
    out = []
    org = np.asarray(origin, np.float64)
    for o in info['objects']:
        if not o['materials'] or any(s in o['path'] for s in skip):
            continue
        if o['mesh'] not in meshc:
            d = np.load(os.path.join(sdir, o['mesh']))
            meshc[o['mesh']] = (d['pos'].astype(np.float64), d['uv0'].astype(np.float64), d['uv1'].astype(np.float64),
                                d['color'], [d['sub%d' % i] for i in range(o['submeshes'])])
        pos, uv0, uv1, col, subs = meshc[o['mesh']]
        Wm = np.array(o['world'])
        p = room3d.to_nlpp(pos @ Wm[:3, :3].T + Wm[:3, 3] - org, scale)
        mirror = np.linalg.det(Wm[:3, :3]) < 0
        for si, sub in enumerate(subs):
            mname = o['materials'][min(si, len(o['materials']) - 1)]
            m = info['materials'].get(mname)
            if m is None or '_MainTex' not in m['textures']:
                continue
            tn = m['textures']['_MainTex']['name']
            if tn not in texc:
                texc[tn] = np.asarray(Image.open(os.path.join(sdir, info['textures'][tn]['file'])).convert('RGBA'))
            tris = sub.reshape(-1, 3)
            tris = tris if mirror else tris[:, ::-1]
            sh = m['shader'] or ''
            b = room3d.Batch(p, tris, uv0 if len(uv0) else np.zeros((len(p), 2)), texc[tn],
                             o['path'].split('/')[-1], alpha=('Cutoff' in sh or 'Blend' in sh))
            b.cull = 'Double Sided' not in sh and 'Blend' not in sh
            li = o['lightmap'][0] if o['lightmap'] else 65535
            if lightmaps and 'Lightmap' in sh and li < len(lms) and lms[li] and len(uv1):
                if li not in lmc:
                    lmc[li] = np.asarray(Image.open(os.path.join(sdir, lms[li])).convert('RGB')).astype(np.float64) * 2.0
                sx, sy, ox, oy = o['lightmap'][1]
                b.tex2 = lmc[li]
                b.uv2 = uv1 * np.array([sx, sy]) + np.array([ox, oy])
            out.append(b)
    return out, info


def every_stats(sdir):
    """unique mesh vertices / triangles, instanced totals, textures and lightmaps."""
    info = json.load(open(os.path.join(sdir, 'scene.json'), encoding='utf-8'))
    uniq = {}
    for o in info['objects']:
        uniq[o['mesh']] = (o['verts'], o['tris'])
    lm = set(info.get('lightmaps') or [])
    tex = {k: v for k, v in info['textures'].items() if v['file'] not in lm}
    return dict(objects=len(info['objects']), meshes=len(uniq),
                verts_unique=sum(v for v, t in uniq.values()), tris_unique=sum(t for v, t in uniq.values()),
                verts=sum(o['verts'] for o in info['objects']), tris=sum(o['tris'] for o in info['objects']),
                textures=sorted((k, tuple(v['size'])) for k, v in tex.items()),
                lightmaps=[tuple(info['textures'][k]['size']) for k in info['textures'] if info['textures'][k]['file'] in lm],
                cubemaps={k: tuple(v['size']) for k, v in info['cubemaps'].items()},
                camera=np.array(info['transforms'].get('Root/Camera', np.eye(4).tolist()))[:3, 3].round(3).tolist())


def _font(size=14):
    from PIL import ImageFont
    for f in (local_paths.font('meiryo.ttc'), local_paths.font('msgothic.ttc'), local_paths.font('arial.ttf')):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def sheet(rows, path, title=None, pad=6, label_h=18, bg=(24, 24, 28)):
    """rows = [[(image array or PIL, label), ...], ...] -> one labelled PNG."""
    from PIL import Image, ImageDraw
    heads = [r[0] if r and isinstance(r[0], str) else None for r in rows]
    rows = [[(Image.fromarray(im) if isinstance(im, np.ndarray) else im, lab) for im, lab in
             (r[1:] if isinstance(r[0], str) else r)] for r in rows]
    W = max(sum(im.width for im, _ in r) + pad * (len(r) + 1) for r in rows)
    th = 26 if title else 0
    H = th + sum(max(im.height for im, _ in r) + label_h + pad + (label_h if h else 0)
                 for r, h in zip(rows, heads)) + pad
    out = Image.new('RGB', (W, H), bg)
    dr = ImageDraw.Draw(out)
    f, ft = _font(13), _font(16)
    if title:
        dr.text((pad, 4), title, fill=(255, 255, 255), font=ft)
    y = th + pad
    for r, h in zip(rows, heads):
        if h:
            dr.text((pad, y), h, fill=(160, 220, 255), font=f)
            y += label_h
        x = pad
        for im, lab in r:
            dr.text((x, y), lab, fill=(230, 230, 160), font=f)
            out.paste(im.convert('RGB'), (x, y + label_h))
            x += im.width + pad
        y += max(im.height for im, _ in r) + label_h + pad
    out.save(path)
    return path


def fit(im, w, h=None):
    """PIL / array -> PIL scaled to width w (and at most height h)."""
    from PIL import Image
    im = Image.fromarray(im) if isinstance(im, np.ndarray) else im
    s = w / im.width
    if h and im.height * s > h:
        s = h / im.height
    return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)


MOVE_VIEWS = (
    ('side', (600.0, 150.0, 0.0), (0.0, 130.0, 0.0), 30.0),
    ('3/4', (900.0, 260.0, 1300.0), (-700.0, 150.0, -200.0), 45.0),
)


def stages_of(rec):
    return [s for s, r in STAGE_RECORDS.items() if r == rec]


def cmd_moves(out=OUT):
    low_priority()
    os.makedirs(out, exist_ok=True)
    L = move_lengths()
    rows, table = [], []
    for rec in MOVE_RECORDS:
        models, st = record_models(rec)
        stg = stages_of(rec)
        length = L[stg[0]] if stg else 4465.0
        tiles = [b for k, v in models.items() if not k.endswith('_bg') for b in v]
        allp = np.vstack([b.pos for b in tiles])
        lo, hi = allp.min(0), allp.max(0)
        plan, _ = room3d.render_ortho(tiles, lo, hi, size=300)
        scene = move_scene(models, length)
        row = [(fit(plan, 150, 240), 'plan (z down)')]
        for lab, e, t, f in MOVE_VIEWS:
            im = render(scene, e, t, f, (400, 240))
            row.append((im, lab))
        name = list(models)[0].rsplit('_', 1)[0]
        info = '%d %s  stages %s  L %.0f cm  %d verts / %d tris  tex %d B (%d, max %d px)  record %d B' % (
            rec, name, stg or '-', length, st['verts'], st['tris'], st['tex_bytes'], len(st['textures']), st['max_tex'],
            st['record_bytes'])
        rows.append([info] + row)
        table.append(dict(record=rec, name=name, stages=stg, length=length, verts=st['verts'], tris=st['tris'],
                          tex_bytes=st['tex_bytes'], textures=len(st['textures']), max_tex=st['max_tex'],
                          record_bytes=st['record_bytes'], models=list(models),
                          extent=[lo.round(0).tolist(), hi.round(0).tolist()]))
        print(info)
        room3d.save(rows[-1][2][0], os.path.join(out, 'move_%d_side.png' % rec))
    for i in range(0, len(rows), 7):
        sheet(rows[i:i + 7], os.path.join(out, 'nlpp_moves_%d.png' % (i // 7 + 1)),
              'NLPP moving backgrounds (bg_move*): plan, side view, 3/4 view')
    json.dump(table, open(os.path.join(out, 'moves.json'), 'w'), indent=1)


VBM = ('vbm_0000_10_00_0_a', 'vbm_0000_10_00_1_a', 'vbm_0000_11_00_0_a', 'vbm_0000_12_00_0_a')
STREET_VIEWS = (
    ('side', (200.0, 150.0, 0.0), (-400.0, 130.0, 0.0), 30.0),
    ('3/4', (500.0, 260.0, 1300.0), (-1100.0, 150.0, -200.0), 45.0),
)
VERTEX_BYTES = 72


def every_view(batches, faces, eye, target, fov, size=(400, 240)):
    bg = sky_background(faces, eye, target, fov, size) if faces is not None else None
    return render(batches, eye, target, fov, size, background=bg, cull=True)


def vr_head_view(info, scale=UNITY_TO_NLPP, dist=600.0):
    """the VR player's start view (Root/Camera position and forward) in NLPP cm."""
    M = np.array(info['transforms']['Root/Camera'])
    eye = room3d.to_nlpp(M[:3, 3], scale)
    fwd = room3d.to_nlpp(M[:3, 2], 1.0)
    return eye, eye + fwd * dist


def street_budget(sdir, length, scale=UNITY_TO_NLPP):
    info = json.load(open(os.path.join(sdir, 'scene.json'), encoding='utf-8'))
    n = nv = nt = 0
    mats, lms = set(), set()
    for o in info['objects']:
        W = np.array(o['world'])
        z = (np.load(os.path.join(sdir, o['mesh']))['pos'] @ W[:3, :3].T + W[:3, 3])[:, 2] * scale
        if z.min() < length / 2 and z.max() > -length / 2:
            n += 1
            nv += o['verts']
            nt += o['tris']
            mats.update(o['materials'])
            if o['lightmap'] and o['lightmap'][0] != 65535:
                lms.add(o['lightmap'][0])
    albedo = sorted({info['materials'][m]['textures']['_MainTex']['name'] for m in mats
                     if m in info['materials'] and '_MainTex' in info['materials'][m]['textures']})

    def etc1(px):
        return int(px * px // 2 * 4 / 3)
    out = dict(length=length, instances=n, verts=nv, tris=nt, vertex_bytes=nv * VERTEX_BYTES, index_bytes=nt * 6,
               albedo=len(albedo), lightmaps=len(lms),
               tex_256=len(albedo) * etc1(256) + len(lms) * etc1(256),
               tex_256_128=len(albedo) * etc1(256) + len(lms) * etc1(128))
    out['total_256'] = out['vertex_bytes'] + out['index_bytes'] + out['tex_256']
    return out


def cmd_street(out=OUT):
    low_priority()
    os.makedirs(out, exist_ok=True)
    L = move_lengths()
    nlpp, nst = record_models(220)
    nscene = move_scene(nlpp, L[300])
    rows, var_row = [], ['EVERY vbm variants (client: summer only), side view']
    res = {}
    for k, name in enumerate(VBM):
        sdir = every_dir(name)
        bs, info = every_batches(sdir)
        faces, _ = load_cube(sdir)
        res[name] = every_stats(sdir)
        im = every_view(bs, faces, *STREET_VIEWS[0][1:])
        room3d.save(im, os.path.join(out, 'street_%s_side.png' % name))
        var_row.append((im, name))
        if k == 0:
            for lab, e, t, f in STREET_VIEWS:
                n_im = render(nscene, e, t, f, (400, 240))
                e_im = im if lab == 'side' else every_view(bs, faces, e, t, f)
                rows.append(['%s view, 400 x 240 (the 3DS top screen)' % lab,
                             (n_im, 'NLPP 220 bg_move00 (stage 300)'), (e_im, 'EVERY %s' % name)])
                room3d.save(e_im, os.path.join(out, 'street_%s_%s.png' % (name, lab.replace('/', ''))))
            eye, tgt = vr_head_view(info)
            vr = every_view(bs, faces, eye, tgt, 60.0)
            plan, _ = room3d.render_ortho([b for b in bs if abs(b.pos[:, 2].mean()) < 3000],
                                          np.array([-3000.0, 0, -3000]), np.array([300.0, 0, 3000]), size=240)
            rows.append(['EVERY: the VR head view (fov 60) and the middle 60 m in plan (x right, z down)',
                         (vr, 'VR head %s' % np.round(eye).tolist()), (fit(plan, 120, 240), 'plan')])
    sheet(rows, os.path.join(out, 'street_compare.png'), 'Moving street: NLPP bg_move00 vs EVERY VR_SPOT_IDOU_00')
    sheet([var_row[:3], ['(continued)'] + var_row[3:]], os.path.join(out, 'street_variants.png'),
          'EVERY vbm_0000 variants: 10_00_0 day, 10_00_1 day (2nd), 11 evening, 12 night')
    seg = {str(l): street_budget(every_dir(VBM[0]), l) for l in (4465.0, 6178.0, 3892.5)}
    json.dump(dict(every=res, nlpp_220=nst, nlpp_227=record_models(227)[1], segments=seg),
              open(os.path.join(out, 'street.json'), 'w'), indent=1, default=str)
    for l, b in seg.items():
        print('segment', l, b)


PIC_DIR = os.path.join(local_paths.WORK, 'nlpp', 'img', 'd00', '00002_bs_0000_00_00')
PIC_SIZE = (672, 512)
SPOT_PAIRS = (
    ('bs_5130_10_00', 'vbs_5130_10_00_0_s', '157 SCHOOL_COURTYARD summer day'),
    ('bs_5130_11_00', 'vbs_5130_11_00_0_s', '157 SCHOOL_COURTYARD summer evening'),
    ('bs_5150_90_00', 'vbs_5150_10_00_0_s', '159 SCHOOL_ROOT (roof) day'),
    ('bs_5150_91_00', 'vbs_5150_11_00_0_s', '159 SCHOOL_ROOT (roof) evening'),
    ('bs_5040_91_00', 'vbs_5040_91_00_0_s', '141 SCHOOL_STAIRS evening'),
    ('bs_3070_10_01', 'vbs_3070_10_01_0_a', '116 SEA_SIDE_SEA_RESORT summer day'),
    ('bs_5050_10_00', 'vbs_0020_10_14_0_a', '142 classroom (EVERY: the TGS classroom)'),
    ('bs_0101_99_00', 'vbs_0101_90_00_0_s', '37 Manaka room (2D)'),
    ('bs_0111_99_00', 'vbs_0111_90_00_0_s', '41 Rinko room (2D)'),
    ('bs_0121_99_00', 'vbs_0121_90_00_0_s', '44 Nene room (2D)'),
)


def nlpp_picture(name):
    from PIL import Image
    return Image.open(os.path.join(PIC_DIR, name + '.jpg')).convert('RGB').rotate(90, expand=True)


def view_dirs(yaw, pitch, hfov, size):
    """Unity directions of a pinhole view (yaw 0 = +z, +90 = +x; pitch up +)."""
    W, H = size
    y, p = math.radians(yaw), math.radians(pitch)
    f = np.array([math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p)])
    r = np.array([math.cos(y), 0.0, -math.sin(y)])
    u = np.cross(f, r)
    t = math.tan(math.radians(hfov) / 2)
    xs = ((np.arange(W) + 0.5) / W * 2 - 1) * t
    ys = ((np.arange(H) + 0.5) / H * 2 - 1) * t * H / W
    gx, gy = np.meshgrid(xs, ys)
    return f + gx[..., None] * r - gy[..., None] * u


def _norm(a):
    a = a.astype(np.float64)
    a = a - a.mean((0, 1))
    return a / (a.std((0, 1)) + 1e-6)


SPOT_VIEW = {
    'bs_5130_10_00': (180.0, 0.0, 60.0, False), 'bs_5130_11_00': (180.0, 0.0, 60.0, False),
    'bs_5150_90_00': (195.0, 0.0, 60.0, False), 'bs_5150_91_00': (195.0, 0.0, 60.0, False),
    'bs_5040_91_00': (None, -10.0, 60.0, True), 'bs_3070_10_01': (80.0, 0.0, 60.0, False),
    'bs_5050_10_00': (190.0, 3.0, 60.0, True), 'bs_0101_99_00': (110.0, -8.0, 60.0, False),
    'bs_0111_99_00': (205.0, -8.0, 60.0, False), 'bs_0121_99_00': (335.0, -10.0, 60.0, False),
}


def panorama(faces, size=(720, 180), pitch=(-45, 45)):
    """equirectangular strip (yaw 0..360 left to right, pitch range top to bottom)."""
    W, H = size
    yaw = np.radians((np.arange(W) + 0.5) / W * 360.0)
    pit = np.radians(pitch[1] - (np.arange(H) + 0.5) / H * (pitch[1] - pitch[0]))
    Y, P = np.meshgrid(yaw, pit)
    d = np.stack([np.sin(Y) * np.cos(P), np.sin(P), np.cos(Y) * np.cos(P)], -1)
    return np.clip(room3d.cube_sample(faces, d), 0, 255).astype(np.uint8)


def detail(im):
    """mean absolute luminance gradient (per pixel, 0-255 scale): a rough sharpness figure."""
    g = np.asarray(im.convert('L'), np.float64) if not isinstance(im, np.ndarray) else im.mean(2)
    return float((np.abs(np.diff(g, axis=0)).mean() + np.abs(np.diff(g, axis=1)).mean()) / 2)


def every_spot_view(sdir, yaw, pitch, hfov, size=PIC_SIZE, objects=True):
    faces, info = load_cube(sdir)
    M = np.array(info['transforms']['Root/Camera'])
    if not objects or not info['objects']:
        from PIL import Image
        return Image.fromarray(np.clip(room3d.cube_sample(faces, view_dirs(yaw, pitch, hfov, size)), 0, 255).astype(np.uint8))
    from PIL import Image
    eye = room3d.to_nlpp(M[:3, 3], 100.0)
    tgt = eye + room3d.to_nlpp(view_dirs(yaw, pitch, hfov, (1, 1))[0, 0], 1.0) * 100
    bs, _ = every_batches(sdir, scale=100.0, skip=('mesh_floor',))
    bg = room3d.cube_sample(faces, view_dirs(yaw, pitch, hfov, size))
    vis = view_cull(bs, eye, tgt, hfov, size)
    return Image.fromarray(room3d.render(vis, eye, tgt, hfov, size, cull=True, near=5.0, background=bg))


def girl_yaw(info):
    T = info['transforms']
    c = np.array(T['Root/Camera'])[:3, 3]
    g = np.array(T.get('Root/Offset/realtime_object/GirlSettings', np.eye(4).tolist()))[:3, 3]
    return math.degrees(math.atan2(g[0] - c[0], g[2] - c[2])) % 360


def cmd_spots(out=OUT):
    low_priority()
    os.makedirs(out, exist_ok=True)
    from PIL import Image, ImageDraw
    rows, prow, table = [], [], []
    for pic, scene, label in SPOT_PAIRS:
        sdir = every_dir(scene)
        faces, info = load_cube(sdir)
        nl = nlpp_picture(pic)
        yaw, pitch, hfov, objs = SPOT_VIEW[pic]
        yaw = girl_yaw(info) if yaw is None else yaw
        ev = every_spot_view(sdir, yaw, pitch, hfov, objects=objs)
        ev.save(os.path.join(out, 'spot_%s_every.png' % pic))
        nl.save(os.path.join(out, 'spot_%s_nlpp.png' % pic))
        pano = Image.fromarray(panorama(faces, (720, 180)))
        dr = ImageDraw.Draw(pano)
        for y in range(0, 360, 30):
            dr.line([(y * 2, 0), (y * 2, 8)], fill=(255, 0, 0))
            dr.text((y * 2 + 2, 8), str(y), fill=(255, 0, 0))
        prow.append([label, (fit(nl, 236), pic), (pano, scene + ', 360 degrees (yaw ticks), cubemap only')])
        box = (252, 192, 420, 320)
        cn, ce = nl.crop(box).resize((336, 256), Image.NEAREST), ev.crop(box).resize((336, 256), Image.NEAREST)
        d_n, d_e = detail(nl), detail(ev)
        info_s = '%s: NLPP %s | EVERY %s yaw %.0f pitch %.0f hfov %.0f%s  (px/deg: NLPP %.1f at hfov %.0f, EVERY cube %.1f)  detail %.1f / %.1f' % (
            label, pic, scene, yaw, pitch, hfov, ' + objects' if objs else '', PIC_SIZE[0] / hfov, hfov, 1024 / 90.0, d_n, d_e)
        print(info_s)
        rows.append([info_s, (fit(nl, 336), 'NLPP (672x512, half size)'), (fit(ev, 336), 'EVERY'),
                     (cn, 'NLPP middle 2x'), (ce, 'EVERY middle 2x')])
        table.append(dict(nlpp=pic, every=scene, label=label, yaw=yaw, pitch=pitch, hfov=hfov, objects=objs,
                          detail_nlpp=d_n, detail_every=d_e))
    sheet(prow, os.path.join(out, 'spots_panos.png'), "NLPP's 2D pictures and EVERY's whole scene (360 degree strip)")
    for i in range(0, len(rows), 5):
        sheet(rows[i:i + 5], os.path.join(out, 'spots_%d.png' % (i // 5 + 1)),
              'NLPP 2D spot pictures vs EVERY cubemaps (views picked on the 360 strips, hfov 60)')
    json.dump(table, open(os.path.join(out, 'spots.json'), 'w'), indent=1)


ROOM_PAIRS = (
    (234, 'vbs_0101_90_00_0_s', 'vbs_0107_90_01_0_a', 'Manaka bgmr_00 (234-236)'),
    (240, 'vbs_0111_90_00_0_s', 'vbs_0117_90_01_0_a', 'Rinko bgrr_00 (240-242)'),
    (237, 'vbs_0121_90_00_0_s', 'vbs_0127_90_01_0_a', 'Nene bgnr_00 (237-239)'),
    (233, None, None, "the player's room bgks_00 (EVERY: vbg_0000 my room, not in the client)"),
)
NLPP_TALK = ((0.0, 145.0, 150.0), (0.0, 125.0, 0.0), 20.0)
NLPP_WIDE = ((0.0, 150.0, 140.0), (0.0, 115.0, -100.0), 70.0)


def every_room_views(sdir, objects=True):
    faces, info = load_cube(sdir)
    T = info['transforms']
    eye = room3d.to_nlpp(np.array(T['Root/Camera'])[:3, 3], 100.0)
    girl = room3d.to_nlpp(np.array(T.get('Root/Offset/realtime_object/GirlSettings', np.eye(4).tolist()))[:3, 3], 100.0)
    bs = every_batches(sdir, scale=100.0, skip=('mesh_floor',))[0] if objects else []
    out = []
    for tgt, fov, size in ((girl + [0, 120.0, 0], 20.0, (240, 320)), (girl + [0, 90.0, 0], 70.0, (400, 240))):
        bg = sky_background(faces, eye, tgt, fov, size)
        vis = view_cull(bs, eye, tgt, fov, size)
        out.append(room3d.render(vis, eye, tgt, fov, size, cull=True, near=5.0, background=bg))
    return out


def cmd_rooms(out=OUT):
    low_priority()
    os.makedirs(out, exist_ok=True)
    rows, table = [], []
    for rec, lpm, sit, label in ROOM_PAIRS:
        models, st = record_models(rec)
        bs = [b for v in models.values() for b in v]
        talk = render(bs, NLPP_TALK[0], NLPP_TALK[1], NLPP_TALK[2], (240, 320), cull=True, bg=(40, 40, 48))
        wide = render(bs, NLPP_WIDE[0], NLPP_WIDE[1], NLPP_WIDE[2], (400, 240), cull=True, bg=(40, 40, 48))
        row = ['%d %s: %d verts / %d tris, textures %d B (max %d px), record %d B' % (
            rec, label, st['verts'], st['tris'], st['tex_bytes'], st['max_tex'], st['record_bytes']),
            (talk, 'NLPP NORMAL_MID'), (wide, 'NLPP wide')]
        ent = dict(record=rec, label=label, verts=st['verts'], tris=st['tris'], tex_bytes=st['tex_bytes'],
                   record_bytes=st['record_bytes'])
        if lpm:
            t2, w2 = every_room_views(every_dir(lpm), objects=False)
            t3, w3 = every_room_views(every_dir(sit))
            row += [(t2, 'EVERY %s' % lpm[:8]), (w2, 'EVERY LPM cubemap, wide'), (w3, 'EVERY VR sit %s' % sit[:8])]
            ent.update(every_lpm=lpm, every_sit=sit, every_sit_stats=every_stats(every_dir(sit)),
                       every_lpm_stats=every_stats(every_dir(lpm)))
        rows.append(row)
        table.append(ent)
        print(row[0])
    sheet(rows, os.path.join(out, 'rooms_compare.png'),
          "3D rooms: NLPP's records vs EVERY's room scenes (EVERY views from the VR capture point towards her spot)")
    json.dump(table, open(os.path.join(out, 'rooms.json'), 'w'), indent=1, default=str)


def every_vr_rows():
    """MapMaster spot rows whose background is a VR scene, with client presence."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import model
    w = model.wrappers()
    d = json.load(open(os.path.join(local_paths.WORK, 'master', 'json', 'MapMaster.json'), encoding='utf-8'))
    out = []
    for r in d['map_info_list']['master_spot_manage']:
        b = r['msm_bgid']
        if b[:3] in ('vbs', 'vbm', 'vbg', 'vbp'):
            name = b if b in w else (b + '_a' if b + '_a' in w else (b + '_s' if b + '_s' in w else None))
            out.append(dict(spot=r['msm_spot_id'], label=r['msm_label'], bg=b, client=name,
                            counts=w[name]['counts'] if name else None, size=w[name]['size'] if name else None))
    return out


def cmd_inventory(out=OUT):
    import collections
    import bg_map
    os.makedirs(out, exist_ok=True)
    sp = bg_map.spot_pictures()
    pics = {r[4] for rows in sp.values() for r in rows if r[4]}
    rec2 = [f for f in os.listdir(PIC_DIR) if f.endswith('.jpg')]
    vr = every_vr_rows()
    kinds = collections.Counter(r['bg'][:3] for r in vr)
    uniq = {}
    for r in vr:
        uniq.setdefault(r['bg'], r)
    in_client = collections.Counter(r['bg'][:3] for r in uniq.values() if r['client'])
    spots = collections.defaultdict(set)
    for r in uniq.values():
        spots[(r['label'], r['bg'][:3])].add((r['bg'], bool(r['client'])))
    inv = dict(nlpp=dict(spots_in_bgparam=len([k for k in sp if k >= 0]), bgparam_rows=sum(len(v) for v in sp.values()),
                         pictures_used=len(pics), record2_jpegs=len(rec2),
                         rooms=list(ROOM_RECORDS), moves=list(MOVE_RECORDS), stages=STAGE_RECORDS),
               every=dict(vr_rows=len(vr), vr_rows_by_kind=dict(kinds), scenes=len(uniq),
                          scenes_by_kind={k: sum(1 for r in uniq.values() if r['bg'][:3] == k) for k in kinds},
                          scenes_in_client=dict(in_client),
                          spots=[dict(label=k[0], kind=k[1], scenes=len(v), in_client=sum(c for _, c in v))
                                 for k, v in sorted(spots.items())]))
    json.dump(inv, open(os.path.join(out, 'inventory.json'), 'w'), indent=1, default=str)
    print(json.dumps({k: v for k, v in inv['nlpp'].items() if k != 'stages'}, default=str))
    print(json.dumps({k: v for k, v in inv['every'].items() if k != 'spots'}))
    for s_ in inv['every']['spots']:
        print('%-55s %s %3d scenes, %2d in the client' % (s_['label'], s_['kind'], s_['scenes'], s_['in_client']))


def cmd_dump(out=EVERY_DIR):
    low_priority()
    import every_scene
    names = set(VBM) | {p[1] for p in SPOT_PAIRS} | {x for r in ROOM_PAIRS for x in r[1:3] if x}
    for n in sorted(names):
        every_scene.dump(n, os.path.join(out, n))


def main(argv):
    cmds = {'moves': cmd_moves, 'street': cmd_street, 'spots': cmd_spots, 'rooms': cmd_rooms, 'inventory': cmd_inventory, 'dump': cmd_dump}
    if argv and argv[0] in cmds:
        cmds[argv[0]](*argv[1:])
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
