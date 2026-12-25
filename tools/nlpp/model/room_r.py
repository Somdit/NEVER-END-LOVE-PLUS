# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Rinko's 3D room, refreshed."""
import json
import os
import struct
import subprocess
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

OUT = os.path.join(local_paths.WORK, 'nlpp', 'room_r')
BLENDER = local_paths.BLENDER
BLENDER_SCRIPT = os.path.join(HERE, '..', '..', 'blender', 'room_r_blender.py')
RECORDS = (240, 241, 242)
STAGE_LITERALS = {240: 0x1d0d5c, 241: 0x1d0d60, 242: 0x1d0d64}
CODE_BIN = local_paths.CODE_BIN
CODE_BASE = 0x100000
ENTRY_PREFIX = 'bgrr_r'

OUTSIDE_TEX = ('Textures__outside01.texi', 'Textures__outside02.texi')

FURN_LM_SIZE = (256, 512)
BAKE_SAMPLES = 384
BAKE_THREADS = 4


def rec_dir(rec):
    return os.path.join(OUT, str(rec))


def mesh_kind(b):
    if b.tex2 is not None:
        return 'shell'
    if any(n in b.name for n in OUTSIDE_TEX):
        return 'outside'
    return 'furniture'


def cmd_export(rec):
    """record -> <rec>/scene.npz (+ textures as PNG, scene.json): what Blender needs."""
    from PIL import Image
    d = rec_dir(rec)
    os.makedirs(os.path.join(d, 'tex'), exist_ok=True)
    bs, texs, _ = room3d.pack_batches(rec)
    tex_files = {}
    for name, w, h, fmt, arr in texs:
        fn = name.replace('Textures__', '').replace('.texi', '') + '.png'
        Image.fromarray(arr).save(os.path.join(d, 'tex', fn))
        tex_files[id(arr)] = fn
    arrays, meta = {}, []
    for k, b in enumerate(bs):
        kind = mesh_kind(b)
        arrays['pos%d' % k] = b.pos.astype(np.float32)
        arrays['tris%d' % k] = b.tris.astype(np.int32)
        arrays['uv%d' % k] = b.uv.astype(np.float32)
        if b.uv2 is not None:
            arrays['uv2_%d' % k] = b.uv2.astype(np.float32)
        meta.append(dict(name=b.name, kind=kind, tex=tex_files.get(id(b.tex)),
                         tex2=tex_files.get(id(b.tex2)) if b.tex2 is not None else None))
    np.savez(os.path.join(d, 'scene.npz'), **arrays)
    lo = np.min([b.pos.min(0) for b in bs if mesh_kind(b) == 'shell'], 0)
    hi = np.max([b.pos.max(0) for b in bs if mesh_kind(b) == 'shell'], 0)
    window = find_window(bs)
    js = dict(record=rec, meshes=meta, shell_lo=lo.tolist(), shell_hi=hi.tolist(), window=window,
              furn_lm_size=FURN_LM_SIZE, samples=BAKE_SAMPLES, threads=BAKE_THREADS)
    json.dump(js, open(os.path.join(d, 'scene.json'), 'w'), indent=1)
    print('exported %d meshes -> %s; shell %s..%s; window %s' % (len(bs), d, lo.round(1), hi.round(1), window))


def find_window(bs):
    """the window opening of the shell: the hole in the wall plane behind which the outside cards (tree, sky) stand."""
    from PIL import Image, ImageDraw
    shell = next(b for b in bs if mesh_kind(b) == 'shell')
    tree = next(b for b in bs if 'outside01' in b.name)
    lo, hi = shell.pos.min(0), shell.pos.max(0)
    c = tree.pos.mean(0)
    best = None
    for ax in (0, 2):
        for sgn, plane in ((-1, lo[ax]), (1, hi[ax])):
            dist = (plane - c[ax]) * -sgn
            if dist > 0 and (best is None or dist < best[0]):
                best = (dist, ax, sgn)
    _, ax, sgn = best
    side = shell.pos[:, ax]
    plane_v = np.round(side[(side - (lo[ax] if sgn < 0 else hi[ax])) * sgn > -40])
    vals, cnt = np.unique(plane_v, return_counts=True)
    plane = float(vals[np.argmax(cnt)])
    other = 2 if ax == 0 else 0
    off = np.array([lo[other], lo[1]])
    img = Image.new('L', (int(hi[other] - lo[other]) + 1, int(hi[1] - lo[1]) + 1), 0)
    dr = ImageDraw.Draw(img)
    for tri in shell.tris:
        p = shell.pos[tri]
        if (np.abs(p[:, ax] - plane) < 1.0).all():
            dr.polygon([(q[other] - off[0], q[1] - off[1]) for q in p], fill=255)
    a = np.asarray(img) == 0
    from scipy import ndimage
    lab, n = ndimage.label(a)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    sizes = [((lab == i).sum(), i) for i in range(1, n + 1) if i not in border]
    if not sizes:
        raise ValueError('no window opening found')
    _, i = max(sizes)
    ys, xs = np.nonzero(lab == i)
    return dict(axis=int(ax), other=int(other), sign=int(sgn), plane=plane,
                lo=[float(xs.min() + off[0]), float(ys.min() + off[1])],
                hi=[float(xs.max() + 1 + off[0]), float(ys.max() + 1 + off[1])])


def cmd_bake(rec, parts_=('shell', 'furn')):
    d = rec_dir(rec)
    js = json.load(open(os.path.join(d, 'scene.json')))
    js['parts'] = list(parts_)
    json.dump(js, open(os.path.join(d, 'scene.json'), 'w'), indent=1)
    log = open(os.path.join(d, 'blender.log'), 'w')
    flags = 0x00004000 if os.name == 'nt' else 0
    cmd = [BLENDER, '-b', '--factory-startup', '-t', str(BAKE_THREADS), '-P', BLENDER_SCRIPT, '--', d]
    print(' '.join(cmd))
    r = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    log.close()
    tail = open(os.path.join(d, 'blender.log'), encoding='utf-8', errors='replace').read().splitlines()[-25:]
    print('\n'.join(tail))
    if r.returncode:
        raise SystemExit('blender failed (%d)' % r.returncode)


TARGET_MEDIAN = 0.92
SHOULDER = 0.86
AO_POW_SHELL = 0.30
AO_POW_FURN = 0.50
FURN_GI = 0.30
FURN_REF_PCT = 85
NEUTRAL = 0.5
LM_DENOISE_H = 7


def read_exr(path):
    os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'
    import cv2
    a = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if a is None:
        raise SystemExit('cannot read %s' % path)
    return a[..., :3][..., ::-1].astype(np.float64)


def fill_empty(a, mask):
    """texels outside `mask` take the nearest covered texel (keeps ETC1 blocks and bilinear filtering at island edges from pulling in black)."""
    from scipy import ndimage
    if mask.all():
        return a
    _, (iy, ix) = ndimage.distance_transform_edt(~mask, return_indices=True)
    return a[iy, ix]


def tone(x):
    """linear irradiance ratio -> lightmap value: gamma 2.2 (the combiner multiplies gamma-space colours), soft shoulder above SHOULDER."""
    v = np.power(np.maximum(x, 0.0), 1 / 2.2)
    hi = v > SHOULDER
    r = 1.0 - SHOULDER
    v[hi] = SHOULDER + r * np.tanh((v[hi] - SHOULDER) / r)
    return v


def neutralise(gi):
    lum = gi @ np.array([0.299, 0.587, 0.114])
    return lum[..., None] + NEUTRAL * (gi - lum[..., None])


def denoise(v, mask):
    import cv2
    u8 = np.clip(fill_empty(v, mask) * 255 + 0.5, 0, 255).astype(np.uint8)
    dn = cv2.fastNlMeansDenoisingColored(np.ascontiguousarray(u8[..., ::-1]), None, LM_DENOISE_H, LM_DENOISE_H, 5, 13)
    dn = dn[..., ::-1].astype(np.float64) / 255.0
    return cv2.GaussianBlur(dn, (0, 0), 0.7)


def make_lightmaps(rec, log=print):
    """bake EXRs -> (shell lightmap, furniture lightmap) as (H,W,3) uint8, + stats."""
    b = os.path.join(rec_dir(rec), 'bake')
    sg, sa = read_exr(os.path.join(b, 'shell_gi.exr')), read_exr(os.path.join(b, 'shell_ao.exr'))
    fg, fa = read_exr(os.path.join(b, 'furn_gi.exr')), read_exr(os.path.join(b, 'furn_ao.exr'))
    sm, fm = sg.sum(2) > 0, fg.sum(2) > 0
    sg, fg = neutralise(sg), neutralise(fg)
    lum = sg[sm] @ np.array([0.299, 0.587, 0.114])
    e_ref = float(np.median(lum)) / TARGET_MEDIAN ** 2.2
    shell = tone(sg / e_ref) * np.power(np.clip(sa, 0, 1), AO_POW_SHELL)
    flum = fg[fm] @ np.array([0.299, 0.587, 0.114])
    e_ref_f = float(np.percentile(flum, FURN_REF_PCT))
    gi_f = 1.0 - FURN_GI * (1.0 - np.clip(tone(fg / e_ref_f), 0, 1))
    furn = gi_f * np.power(np.clip(fa, 0, 1), AO_POW_FURN)
    shell, furn = denoise(np.clip(shell, 0, 1), sm), denoise(np.clip(furn, 0, 1), fm)
    st = dict(e_ref=e_ref, shell_median=float(np.median(shell[sm].mean(1))),
              furn_median=float(np.median(furn[fm].mean(1))), shell_cover=float(sm.mean()), furn_cover=float(fm.mean()))
    log('lightmaps: E_ref %.3f, shell median %.2f (cover %.0f %%), furniture median %.2f (cover %.0f %%)' % (
        e_ref, st['shell_median'], 100 * st['shell_cover'], st['furn_median'], 100 * st['furn_cover']))
    to8 = lambda v: np.clip(v * 255 + 0.5, 0, 255).astype(np.uint8)
    return to8(shell), to8(furn), st


CLEAN_H = 4
CLEAN_SHARPEN = 0.35
CLEAN_SKIP = ('outside01', 'outside02')


def clean_albedo(rgb):
    """de-block / de-grain an ETC1-decoded albedo: NL-means (the 4x4 block offsets and the 4-level posterisation are noise to it; edges and painted detail are not), then a light unsharp mask to keep the painted edges crisp."""
    import cv2
    dn = cv2.fastNlMeansDenoisingColored(np.ascontiguousarray(rgb[..., ::-1]), None, CLEAN_H, CLEAN_H, 5, 15)[..., ::-1]
    f = dn.astype(np.float32)
    bl = cv2.GaussianBlur(f, (0, 0), 1.0)
    return np.clip(f + CLEAN_SHARPEN * (f - bl) + 0.5, 0, 255).astype(np.uint8)


def write_smes_any(meshes, bones):
    """meshes = [(verts structured array (parts.VERTEX or room3d.VERTEX8), groups, material, box or None)] -> SMES bytes (7 or 8 attributes by the vertex dtype)."""
    n = len(meshes)
    out = bytearray(12 + 32 * n)
    descs = []
    for verts, groups, mat, box in meshes:
        nattr = 8 if verts.dtype == room3d.VERTEX8 else 7
        if len(verts) > 65535:
            raise ValueError('mesh with %d vertices' % len(verts))
        bo = len(out)
        out += struct.pack('<15f', *(box if box is not None else parts.mesh_box(verts['pos'])))
        vbo = len(out)
        out += verts.tobytes()
        primo = len(out)
        for g in groups:
            out += b'SKIN' + struct.pack('<II', 4, g.skin)
            pay = parts._pad4(struct.pack('<H%dH' % len(g.boni), len(g.boni), *g.boni))
            out += b'BONI' + struct.pack('<I', len(pay)) + pay
            pay = parts._pad4(struct.pack('<HH', 0, len(g.idx)) + np.asarray(g.idx, '<u2').tobytes())
            out += b'IDX ' + struct.pack('<I', len(pay)) + pay
        out += bytes(8)
        descs.append((1, bo, nattr, len(verts), vbo, primo, 0, mat))
    bto = len(out)
    out += struct.pack('<I%dI' % len(bones), len(bones), *bones)
    struct.pack_into('<4sII', out, 0, b'SMES', bto, n)
    for i, dsc in enumerate(descs):
        struct.pack_into('<8I', out, 12 + 32 * i, *dsc)
    return bytes(out)


def furniture_mesh(verts, groups, lm, k):
    """a furniture mesh (7 attributes, one albedo uv) + its baked lightmap uvs -> 8-attribute vertices (uv = lightmap, uv2 = albedo, as the shell) and new groups."""
    corners = lm['vert%d' % k].reshape(-1, 3)
    cuv = lm['lmuv%d' % k].reshape(-1, 3, 2)
    by_key = {}
    for f in range(len(corners)):
        by_key.setdefault(tuple(sorted(corners[f].tolist())), []).append(f)
    newv, index = [], {}
    out_groups, missing = [], 0
    for g in groups:
        tris = np.asarray(g.idx).reshape(-1, 3)
        nidx = []
        for t in tris:
            lst = by_key.get(tuple(sorted(t.tolist())))
            if lst:
                f = lst.pop(0) if len(lst) > 1 else lst[0]
                uvs = {int(corners[f][c]): cuv[f][c] for c in range(3)}
            else:
                missing += 1
                uvs = {int(v): np.array([0.001, 0.001]) for v in t}
            for v in t:
                u = uvs[int(v)]
                key = (int(v), round(float(u[0]), 5), round(float(u[1]), 5))
                if key not in index:
                    index[key] = len(newv)
                    newv.append(key)
                nidx.append(index[key])
        out_groups.append(parts.Group(g.boni, np.asarray(nidx, '<u2'), g.skin))
    v8 = np.zeros(len(newv), room3d.VERTEX8)
    src = np.array([k_[0] for k_ in newv])
    for f in ('pos', 'nrm', 'tan', 'idx', 'w'):
        v8[f] = verts[f][src]
    v8['uv'] = np.array([(k_[1], k_[2]) for k_ in newv])
    v8['uv2'] = verts['uv'][src]
    return v8, out_groups, missing


def build_pack(rec, lm_shell, lm_furn, clean=True, log=print):
    """the refreshed room PACK (repack_img.Pack) + info."""
    import repack_img
    from PIL import Image
    import etc1p
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    tp = repack_img.read_pack(img, rec)
    st = img.pack_header(rec)['strtab']
    ents = tp.entries
    E = {i + 1: e for i, e in enumerate(ents)}
    mdl = parts.seri_read(next(e.data for e in ents if e.tag == b'MDL '))
    texi_list = mdl.get(st, 'texi')[2]
    texi_ents = [i for i, e in E.items() if e.tag == b'TEXI']
    smes_e = next(e for e in ents if e.tag == b'SMES')
    smat_e = next(e for e in ents if e.tag == b'SMAT')
    bone_e = next(e for e in ents if e.tag == b'BONE')
    yaml_e = next(e for e in ents if e.tag == b'YAML')
    meshes, bones = room3d.parse_smes_any(smes_e.data)
    mats = parts.parse_smat(smat_e.data)
    tex_by_name = {e.name: e for e in ents if e.tag == b'TEX '}
    tname = [E[t].name for t in texi_list]
    shell_k = next(k for k, m in enumerate(meshes) if m[4] == 8)
    shell_mat = mats[meshes[shell_k][2]]
    lm_texi = shell_mat.texi()[0]
    newtex, budget = {}, []
    for t in texi_ents:
        name = E[t].name
        s = parts.seri_read(E[t].data)
        w, h, fmt = s.get(st, 'w'), s.get(st, 'h'), s.get(st, 'format')
        raw = tex_by_name[name].data
        short = name.replace('Textures__', '').replace('.texi', '')
        how = 'stock'
        if name == tname[lm_texi]:
            if lm_shell.shape[:2] != (h, w):
                lm_shell = np.asarray(Image.fromarray(lm_shell).resize((w, h), Image.LANCZOS))
            raw = etc1p.encode(lm_shell)
            how = 're-baked lightmap, etc1p'
        elif clean and fmt == 12 and not any(c in name for c in CLEAN_SKIP):
            cache = os.path.join(rec_dir(rec), 'cache', '%s_h%d_s%02d.etc1' % (short, CLEAN_H, int(CLEAN_SHARPEN * 100)))
            if os.path.exists(cache):
                raw = open(cache, 'rb').read()
            else:
                rgb = np.asarray(parts.decode_tex(raw, w, h, fmt).convert('RGB'))
                raw = etc1p.encode(clean_albedo(rgb))
                os.makedirs(os.path.dirname(cache), exist_ok=True)
                open(cache, 'wb').write(raw)
            how = 'cleaned albedo, etc1p'
        newtex[name] = (w, h, fmt, raw)
        budget.append((short, w, h, fmt, len(raw), how))
    fh, fw = lm_furn.shape[:2]
    furn_name = 'Textures__%s_furnlm.texi' % ENTRY_PREFIX
    newtex[furn_name] = (fw, fh, 12, etc1p.encode(lm_furn))
    budget.append((furn_name.replace('Textures__', '').replace('.texi', ''), fw, fh, 12, len(newtex[furn_name][3]),
                   'NEW furniture lightmap, etc1p'))
    names = [E[t].name for t in texi_ents] + [furn_name]
    nt = len(names)
    E_TEXI, E_TEX = 2, 2 + nt
    E_SMES, E_SMAT, E_BONE = E_TEX + nt, E_TEX + nt + 1, E_TEX + nt + 2
    entry_of = {n: E_TEXI + i for i, n in enumerate(names)}
    furn_texi = len(texi_list)
    new_texi_list = [entry_of[E[t].name] for t in texi_list] + [entry_of[furn_name]]
    m2 = parts.Seri(list(mdl.members))
    m2.set(st, 'bone', E_BONE)
    m2.set(st, 'smes', E_SMES)
    m2.set(st, 'smat', E_SMAT)
    m2.set(st, 'texi', ('a', 'i', new_texi_list))
    out = [repack_img.Entry(b'MDL ', '%s%02d.mdl' % (ENTRY_PREFIX, rec - 240), parts.seri_write(m2))]
    ttexi = parts.seri_read(E[texi_ents[0]].data)
    for i, n in enumerate(names):
        w, h, fmt, raw = newtex[n]
        s = parts.Seri(list(ttexi.members))
        s.set(st, 'w', w)
        s.set(st, 'h', h)
        s.set(st, 'mipmap', 1)
        s.set(st, 'format', fmt)
        s.set(st, 'tex', E_TEX + i)
        out.append(repack_img.Entry(b'TEXI', n, parts.seri_write(s)))
    tex_proto = tex_by_name[E[texi_ents[0]].name]
    for n in names:
        out.append(repack_img.Entry(b'TEX ', n, newtex[n][3], tex_proto.memflags, True))
    lmz = np.load(os.path.join(rec_dir(rec), 'bake', 'furn_lmuv.npz'))
    sm, newmats, minfo = [], list(mats), []
    nv = ntri = 0
    for k, (verts, groups, mat, box, nattr) in enumerate(meshes):
        ti = mats[mat].texi()
        kind = 'shell' if nattr == 8 else ('outside' if any(c in tname[ti[0]] for c in OUTSIDE_TEX) else 'furniture')
        n0 = len(verts)
        miss = 0
        if kind == 'furniture':
            verts, groups, miss = furniture_mesh(verts, groups, lmz, k)
            m = parts.Material(list(shell_mat.chunks))
            m.set_texi(0, furn_texi)
            m.set_texi(1, ti[0])
            newmats[mat] = m
        sm.append((verts, groups, mat, box))
        minfo.append((k, kind, n0, len(verts), miss))
        nv += len(verts)
        ntri += sum(len(g.idx) for g in groups) // 3
    smes = write_smes_any(sm, bones)
    out.append(repack_img.Entry(b'SMES', smes_e.name, smes, smes_e.memflags, True))
    out.append(repack_img.Entry(b'SMAT', smat_e.name, parts.write_smat(newmats), smat_e.memflags, True))
    out.append(repack_img.Entry(b'BONE', bone_e.name, bone_e.data, bone_e.memflags, True))
    out.append(repack_img.Entry(b'YAML', yaml_e.name, yaml_e.data))
    pack = repack_img.Pack(tp.kind, out, st, tp.version)
    tb = sum(b[4] for b in budget)
    for k, kind, a, b_, miss in minfo:
        log('  mesh %d %-9s %5d -> %5d vertices%s' % (k, kind, a, b_, ', %d triangles without a baked face' % miss if miss else ''))
    log('room pack: %d meshes, %d vertices, %d triangles, %d textures, %d bytes of texture data (budget %d)' % (
        len(sm), nv, ntri, nt, tb, room3d.TEX_BUDGET))
    if tb > room3d.TEX_BUDGET or any(max(b[1], b[2]) > room3d.MAX_TEX_PX for b in budget):
        raise ValueError('textures outside the room limits')
    return pack, dict(budget=budget, texture_bytes=tb, verts=nv, tris=ntri, meshes=minfo)


def pack_path(rec):
    return os.path.join(rec_dir(rec), '%s%02d.pack' % (ENTRY_PREFIX, rec - 240))


def cmd_build(rec, log=print):
    import repack_img
    from PIL import Image
    d = rec_dir(rec)
    lm_s, lm_f, st = make_lightmaps(rec, log)
    os.makedirs(os.path.join(d, 'out'), exist_ok=True)
    Image.fromarray(lm_s).save(os.path.join(d, 'out', 'shell_lightmap_src.png'))
    Image.fromarray(lm_f).save(os.path.join(d, 'out', 'furniture_lightmap_src.png'))
    pack, info = build_pack(rec, lm_s, lm_f, log=log)
    data, raw_total = repack_img.build_pack(pack)[:2]
    open(pack_path(rec), 'wb').write(data)
    info['pack_bytes'] = len(data)
    info['unpacked_bytes'] = raw_total
    log('unpacked record %d bytes (stock 240-242: 1 477 120 - 1 605 120)' % raw_total)
    info['lightmap_stats'] = st
    json.dump(info, open(os.path.join(d, 'build.json'), 'w'), indent=1, default=str)
    log('wrote %s (%d bytes)' % (pack_path(rec), len(data)))
    texs = room3d.pack_textures(pack.strtab, [(e.tag.decode('latin-1'), e.name, e.data) for e in pack.entries])
    for name, w, h, fmt, arr in texs:
        Image.fromarray(arr).save(os.path.join(d, 'out', name.replace('Textures__', '').replace('.texi', '') + '.png'))
    return info


def built_states():
    """the stock records whose refreshed pack exists."""
    return [r for r in RECORDS if os.path.exists(pack_path(r))]


def records(base_img, rep, log=print):
    """{new record: PACK bytes}: one new record per built furnishing state, numbered after the base image's last record and every record in `rep`."""
    img = unpack_img.Img(base_img)
    try:
        nxt = max([img.hdr[4] - 1] + list(rep)) + 1
        for r in built_states():
            if img.pack_header(r)['entries'][0]['name'] != 'bgrr_%02d.mdl' % (r - 240):
                raise SystemExit('record %d is not bgrr_%02d in %s' % (r, r - 240, base_img))
    finally:
        img.f.close()
    over = sorted(set(rep) & set(RECORDS))
    if over:
        log('WARNING: records %s are replaced in this build (EVERY room for k512); --room-r points '
            'the stage loader past them, so the refreshed NLPP room is shown instead' % over)
    out = {}
    for r in built_states():
        data = open(pack_path(r), 'rb').read()
        log('record %d: refreshed Rinko room state %d (%s, %d bytes; stage %d via code.ips)' % (
            nxt, r - 240, os.path.basename(pack_path(r)), len(data), r - 237))
        out[nxt] = data
        nxt += 1
    if not out:
        raise SystemExit('no refreshed room pack: py tools/nlpp/model/room_r.py all 240')
    return out


def find_records(img_path):
    """{stock record: new record} in a built img.bin (searched from the end)."""
    img = unpack_img.Img(img_path)
    want = {'%s%02d.mdl' % (ENTRY_PREFIX, r - 240): r for r in RECORDS}
    found = {}
    try:
        n = img.hdr[4]
        for rec in range(n - 1, max(n - 2000, 0), -1):
            if img.records[rec][0] != b'PAK ':
                continue
            try:
                e = img.pack_header(rec)['entries']
            except Exception:
                continue
            if e and e[0]['name'] in want:
                found.setdefault(want[e[0]['name']], rec)
    finally:
        img.f.close()
    return found


def code_patches(found):
    """[(address, stock u32, new u32)]: the stage loader's MDL asset literal per state."""
    return [(STAGE_LITERALS[r], r << 16 | 1, new << 16 | 1) for r, new in sorted(found.items())]


def add_code_patches(ips, img_path, log=print, code=None):
    """append the literal repoints to the IPS file `ips` (in place)."""
    found = find_records(img_path)
    if not found:
        raise SystemExit('no refreshed room record in %s' % img_path)
    if max(found.values()) > 0xffff:
        raise SystemExit('record %d does not fit an asset id' % max(found.values()))
    if code is None and os.path.exists(CODE_BIN):
        code = open(CODE_BIN, 'rb').read()
    data = open(ips, 'rb').read()
    if data[:5] != b'PATCH' or data[-3:] != b'EOF':
        raise SystemExit('%s is not an IPS file' % ips)
    add = b''
    for addr, stock, new in code_patches(found):
        off = addr - CODE_BASE
        if code is not None and struct.unpack_from('<I', code, off)[0] != stock:
            raise SystemExit('code.bin 0x%x is not 0x%08x' % (addr, stock))
        add += off.to_bytes(3, 'big') + (4).to_bytes(2, 'big') + struct.pack('<I', new)
        log('code.ips: 0x%x 0x%08x -> 0x%08x (Rinko room stage %d)' % (addr, stock, new, (stock >> 16) - 237))
    open(ips, 'wb').write(data[:-3] + add + b'EOF')
    return found


class PackBytes:
    """a built .pack file read like an img.bin record (unpack_img.Img's own parser)."""
    pack_header = unpack_img.Img.pack_header
    entry_data = unpack_img.Img.entry_data

    def __init__(self, data):
        self.d = data

    def offset(self, i):
        return 0

    def read(self, off, n):
        return self.d[off:off + n]


def read_built(path):
    """.pack -> (strtab, [(tag, name, data)])."""
    pb = PackBytes(open(path, 'rb').read())
    h = pb.pack_header(0)
    return h, [(e['tag'].decode('latin-1'), e['name'], pb.entry_data(h, e)) for e in h['entries']]


def built_batches(path):
    h, ents = read_built(path)

    class P:
        strtab = h['strtab']
        entries = [type('E', (), dict(tag=t.encode('latin-1'), name=n, data=d)) for t, n, d in ents]
    return room3d.pack_batches(P)


PREVIEW_CAMS = ('normal_mid', 'normal_far', 'love_plus_standing_far', 'move_mid', 'normal_mid_right45')
TINTS = {'day': (255, 255, 255), 'evening': (220, 192, 172)}


def tinted(batches, tint):
    out = []
    for b in batches:
        c = room3d.Batch(b.pos, b.tris, b.uv, b.tex, b.name, b.alpha)
        c.tex2, c.uv2, c.cull = b.tex2, b.uv2, b.cull
        c.vcol = np.tile(np.asarray(tint, float) / 255.0, (len(b.pos), 1))
        out.append(c)
    return out


def cmd_previews(rec, cams=PREVIEW_CAMS, log=print):
    """before / after from NLPP's room cameras with Rinko (her idle pose at the origin), day and evening: both screens in the book grip (top screen 240 x 400 left, her screen right)."""
    from PIL import Image, ImageDraw
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'arcade'))
    import today_framing
    d = os.path.join(rec_dir(rec), 'previews')
    os.makedirs(d, exist_ok=True)
    old, _, _ = room3d.pack_batches(rec)
    new, _, _ = built_batches(pack_path(rec))
    girl = room3d.girl_batches(room3d.RINKO_IDLE)
    allc = today_framing.cameras()
    tops = []
    for cam in cams:
        c = allc['cam_kby_%s_0' % cam]
        cells = []
        for tn, tint in TINTS.items():
            for label, room in (('stock', old), ('refreshed', new)):
                img = room3d.render_screens(tinted(room, tint) + girl, c['eye'], c['target'], c['fov'], cull=True)
                cells.append(('%s, %s' % (label, tn), img))
                Image.fromarray(img).save(os.path.join(d, '%s_%s_%s.png' % (cam, tn, label)))
        H, Wd = cells[0][1].shape[:2]
        sheet = Image.new('RGB', (2 * Wd + 8, 2 * (H + 18) + 18), (20, 20, 24))
        dr = ImageDraw.Draw(sheet)
        dr.text((2, 2), 'cam_kby_%s (eye %s -> %s, fov %g), record %d' % (
            cam, [round(v) for v in c['eye']], [round(v) for v in c['target']], c['fov'], rec), fill=(255, 255, 255))
        for i, (cap, img) in enumerate(cells):
            x, y = (i % 2) * (Wd + 8), 18 + (i // 2) * (H + 18)
            dr.text((x + 2, y + 2), cap, fill=(255, 255, 160))
            sheet.paste(Image.fromarray(img), (x, y + 16))
        sheet.save(os.path.join(d, 'compare_%s.png' % cam))
        tops.append((cam, [im[:, :room3d.TOP[0]] for _, im in cells]))
        log('wrote compare_%s.png' % cam)
    tw, th = room3d.TOP
    sheet = Image.new('RGB', (4 * (tw + 6), len(tops) * (th + 16) + 16), (20, 20, 24))
    dr = ImageDraw.Draw(sheet)
    dr.text((2, 2), 'top screen (240 x 400, book grip): stock day | refreshed day | stock evening | refreshed evening',
            fill=(255, 255, 255))
    for r, (cam, ims) in enumerate(tops):
        for i, im in enumerate(ims):
            sheet.paste(Image.fromarray(im), (i * (tw + 6), 16 + r * (th + 16) + 14))
        dr.text((2, 16 + r * (th + 16)), cam, fill=(255, 255, 160))
    sheet.save(os.path.join(d, 'top_screens.png'))
    log('wrote top_screens.png')


def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd = argv[0]
    rec = int(argv[1]) if len(argv) > 1 else 240
    if cmd == 'export':
        cmd_export(rec)
    elif cmd == 'bake':
        cmd_bake(rec, tuple(argv[2].split(',')) if len(argv) > 2 else ('shell', 'furn'))
    elif cmd == 'build':
        cmd_build(rec)
    elif cmd == 'all':
        cmd_export(rec)
        cmd_bake(rec)
        cmd_build(rec)
        cmd_previews(rec)
    elif cmd == 'previews':
        cmd_previews(rec, tuple(argv[2].split(',')) if len(argv) > 2 else PREVIEW_CAMS)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
