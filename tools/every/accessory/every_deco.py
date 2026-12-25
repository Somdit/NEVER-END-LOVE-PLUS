# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""NLPP's own ornaments on the EVERY hair."""
import math

import numpy as np

import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import every_head as eh

SINK_CM = 1.0
EPS_CM = 0.03
THROUGH_ERODE = 2
CHECK_PX = 360
CHECK_HALF = 14.0
GAP_PCT = 5


def check_views(side=1.0):
    """(name, yaw, pitch) of the four check views."""
    s = 1.0 if side >= 0 else -1.0
    return (('front', 0.0, 0.0), ('back', math.pi, 0.0), ('3/4', -0.65 * s, 0.0), ('side', -math.pi / 2 * s, 0.0))


def _depth(meshes, yaw, pitch, centre, half, px):
    mid = eh.raster(meshes, yaw, centre, half, (px, px), ss=1, pitch=pitch)[0]
    return mid >= 0, eh.raster.last_z.copy()


class BaseDepth:
    """depth of a head + hair (alpha-tested) from the check views, rendered once per hairstyle."""

    def __init__(self, base_meshes, views, centre=None, half=CHECK_HALF, px=CHECK_PX):
        self.views, self.half, self.px = views, half, px
        self.centre = (eh.HEAD_CENTRE + np.array([0.0, 2.0, 0.0])) if centre is None else centre
        self.z = [_depth(base_meshes, y, p, self.centre, half, px) for _, y, p in views]


def clip_checks(item_meshes, base, views=None):
    """an item (render meshes) against a head + hair (`BaseDepth`) -> dict: - visible: share of the item's own pixels (alpha-tested) that the hair and head leave seen."""
    from scipy.ndimage import binary_erosion
    tot = np.zeros(4)
    per = {}
    for k, (name, yaw, pitch) in enumerate(base.views):
        O, zo = _depth(item_meshes, yaw, pitch, base.centre, base.half, base.px)
        H, zh = base.z[k]
        cov = O & H & (zh > zo + EPS_CM)
        near = cov & (zh - zo < SINK_CM)
        thr = near & binary_erosion(O, iterations=THROUGH_ERODE)
        row = np.array([O.sum(), O.sum() - cov.sum(), near.sum(), thr.sum()], float)
        per[name] = row.astype(int).tolist()
        tot += row
    n = max(tot[0], 1.0)
    return {'px': int(tot[0]), 'visible': round(tot[1] / n, 3), 'sunk': round(tot[2] / n, 3),
            'through': round(tot[3] / n, 3), 'views': per}


def surface_points(meshes, step=0.3):
    """sample points on render meshes' triangles (hair cards and skin)."""
    return eh.hair_points([(m['pos'], m['tris']) for m in meshes if len(m['tris'])], step=step)


def contact_gaps(item_meshes, base_pts):
    """per connected piece of the item: the GAP_PCT percentile of its vertices' distances to the hair / skin points -> (largest piece gap cm, [gap per piece])."""
    from scipy.spatial import cKDTree
    kd = cKDTree(base_pts)
    gaps = []
    for m in item_meshes:
        if not len(m['tris']):
            continue
        lab = eh.mesh_pieces(m['pos'], m['tris'])
        used = np.unique(m['tris'])
        d = kd.query(m['pos'][used])[0]
        for c in np.unique(lab[used]):
            gaps.append(float(np.percentile(d[lab[used] == c], GAP_PCT)))
    return (round(max(gaps), 2) if gaps else None), [round(g, 2) for g in gaps]


SHEET_PX = 240
SHEET_HALF = 13.0
ZOOM_PAD = 1.15


def ornament_mats(hrec):
    """material ids of NLPP's ornament meshes in a hair record (eh.nlpp_deco_meshes)."""
    import every_outfit as eo
    import parts
    import toon
    hdr, ents = eo.read_part_cached(hrec)
    ei, mdl = toon.pack_models(hdr['strtab'], ents)[0]
    ms, _ = parts.parse_smes(ents[mdl['smes'] - 1][2])
    mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
    return {ms[k].material for k in eh.nlpp_deco_meshes(ms, mats)}


_OURS = {}


def our_face(girl):
    """(face pack entries, face BONE, face-pose overrides) of her option-B records (eh.records_path, built offline by `every_head.py records G`)."""
    if girl not in _OURS:
        import os
        import pickle
        import every_outfit as eo
        import parts
        recs, _ = pickle.load(open(eh.records_path(girl), 'rb'))
        face_ents = eo.pack_entries(recs[eh.GIRL_FACE_REC[girl]])
        by = {n: d for t, n, d in eo.pack_entries(recs[parts.FACE_MOT_RECORD])[1]}
        ov = {(k, p): by[os.path.basename(eh.face_mot_path(k, p, girl))] for k, g in eh.RIG_GROUPS.items()
              for p in g['poses']}
        fb = next(d for t, n, d in face_ents[1] if t == 'BONE')
        _OURS[girl] = (face_ents, fb, ov)
    return _OURS[girl]


def head_scene(girl, hrec, pack=None, light=None):
    """render meshes of a hair record on her head -> (base: face + hair, ornament): NLPP's face and record when `pack` is None, else her option-B face and the built `pack`."""
    import every_outfit as eo
    light = light or eh.SceneLight()
    orn = ornament_mats(hrec)
    if pack is None:
        pose = eh.Pose(None, girl=girl)
        ms = (eh.nlpp_part_meshes(eh.GIRL_FACE_REC[girl], pose, girl, 'face', None, light) +
              eh.nlpp_part_meshes(hrec, pose, girl, 'hair', None, light, face=False))
    else:
        face_ents, _, ov = our_face(girl)
        pose = eh.Pose(None, girl=girl, overrides=ov)
        ms = (eh.nlpp_part_meshes(None, pose, girl, 'face', None, light, face_ents) +
              eh.nlpp_part_meshes(None, pose, girl, 'hair', None, light, eo.pack_entries(pack), face=False))
    is_orn = lambda m: m.get('kind') == 'hair' and m.get('material') in orn
    return [m for m in ms if not is_orn(m)], [m for m in ms if is_orn(m)]


def clip_masks(base, item, yaw, pitch, centre, half, px):
    """per pixel at one framing: the item's pixels, its sunk pixels, its hair-through pixels."""
    from scipy.ndimage import binary_erosion
    O, zo = _depth(item, yaw, pitch, centre, half, px)
    H, zh = _depth(base, yaw, pitch, centre, half, px)
    near = O & H & (zh > zo + EPS_CM) & (zh - zo < SINK_CM)
    return O, near, near & binary_erosion(O, iterations=THROUGH_ERODE)


def scene_checks(base, item, views):
    """clip_checks + contact_gaps of an ornament on its head -> dict."""
    c = clip_checks(item, BaseDepth(base, views))
    c['gap_cm'], c['piece_gaps'] = contact_gaps(item, surface_points(base))
    return c


def sheet_row(label, base, item, views, checks):
    """one sheet row: per view the head and a zoom on the ornament -> PIL."""
    from PIL import Image, ImageDraw
    px = SHEET_PX
    head = Image.new('RGB', (2 * px * len(views), px + 30), (24, 24, 30))
    d = ImageDraw.Draw(head)
    if checks:
        txt = '%s   visible %.3f   sunk %.3f   through %.3f   gap %.2f cm' % (
            label, checks['visible'], checks['sunk'], checks['through'], checks['gap_cm'] or 0)
    else:
        txt = '%s   (no ornament)' % label
    d.text((8, 8), txt, fill=(255, 230, 120))
    centre = eh.HEAD_CENTRE + np.array([0.0, 1.5, 0.0])
    P = np.vstack([m['pos'] for m in item]) if item else None
    for k, (vn, yaw, pitch) in enumerate(views):
        ms = base + item
        gb = eh.raster(ms, yaw, centre, SHEET_HALF, (px, px), ss=2, pitch=pitch)
        head.paste(eh.labelled(eh.shade(ms, gb), vn), (2 * px * k, 30))
        if P is None:
            continue
        zc = P.mean(0)
        zh = ZOOM_PAD * float(np.percentile(np.linalg.norm(P - zc, axis=1), 98))
        gb = eh.raster(ms, yaw, zc, zh, (px, px), ss=2, pitch=pitch)
        im = np.asarray(eh.shade(ms, gb)).copy()
        _, near, thr = clip_masks(base, item, yaw, pitch, zc, zh, px)
        im[near & ~thr] = (255, 150, 0)
        im[thr] = (255, 0, 255)
        head.paste(eh.labelled(Image.fromarray(im), 'zoom: through %d px, edge sunk %d px'
                               % (thr.sum(), (near & ~thr).sum())), (2 * px * k + px, 30))
    return head


def ornament_side(item):
    """+1 when the ornament's centre is on her left (+x) or in the middle, else -1."""
    if not item:
        return 1.0
    return 1.0 if np.vstack([m['pos'] for m in item]).mean(0)[0] - eh.HEAD_CENTRE[0] >= -0.2 else -1.0


def cmd_sheets(names, out_dir, variants=('nlpp', 'now', 'fit')):
    """per hair record name: NLPP's original / ours without the ornament fit / ours with it, four views + ornament zooms -> <out_dir>/<name>.png, checks.json (merged)."""
    import json
    import os
    import parts
    from PIL import Image
    import every_deco as this
    os.makedirs(out_dir, exist_ok=True)
    jp = os.path.join(out_dir, 'checks.json')
    allc = json.load(open(jp)) if os.path.exists(jp) else {}
    rn = {n: r for r, n in parts.record_names().items()}
    for name in names:
        girl, hrec = name[0], rn[name]
        eh.use_girl(girl)
        style = eh.girl_hair_plan(girl)[hrec][1]
        s_, t_, _ = eh.fit_similarity(eh.every_meshes(eh.load_every(girl)), girl)
        rows, res, side = [], {}, None
        for var in variants:
            if var == 'nlpp':
                base, item = head_scene(girl, hrec)
                label = '%s NLPP original' % name
            else:
                keep = this.HAT_FIT
                this.HAT_FIT = var == 'fit'
                try:
                    built, info, _, _ = eh.hair_pack(girl, hrec, style, s_, t_, log=lambda *a: None,
                                                     face_bone=our_face(girl)[1])
                finally:
                    this.HAT_FIT = keep
                base, item = head_scene(girl, hrec, built[0])
                label = '%s ours <- %s, %s' % (name, style[:-7], 'ornament fitted' if var == 'fit' else 'before the fit')
                if var == 'fit':
                    res['fit_report'] = info.get('hat_fit')
            side = ornament_side(item) if side is None else side
            views = check_views(side)
            c = scene_checks(base, item, views) if item else None
            res[var] = c
            rows.append(sheet_row(label, base, item, views, c))
            print(name, var, c and {k: c[k] for k in ('visible', 'sunk', 'through', 'gap_cm')}, flush=True)
        sh = Image.new('RGB', (rows[0].width, sum(r.height for r in rows)), (24, 24, 30))
        y = 0
        for r in rows:
            sh.paste(r, (0, y))
            y += r.height
        sh.save(os.path.join(out_dir, name + '.png'))
        allc[name] = res
        json.dump(allc, open(jp, 'w'), indent=1)


HAT_FIT = True


HAT_FIT_CLEAR = 0.25
HAT_FIT_CONTACT = 0.5
HAT_FIT_FLOAT = 0.3
HAT_FIT_DEEP = 1.5
HAT_FIT_MAX = 1.0
HAT_FIT_CONE = 0.14
HAT_FIT_SMOOTH = 0.12
HAT_FIT_PASSES = 3


def fit_hat(meshes0, kept, hair, hrec, girl, log=print):
    from scipy.spatial import cKDTree
    import every_outfit as eo
    import parts
    import toon
    hdr, ents = eo.read_part_cached(hrec)
    ei, mdl = toon.pack_models(hdr['strtab'], ents)[0]
    orig, _ = parts.parse_smes(ents[mdl['smes'] - 1][2])
    _, nl_hair = eh.nlpp_hat_geometry(hrec)
    hp = eh.hair_points([(m['pos'], eh.all_tris(m)) for m in hair], step=0.3)
    skin, _ = eh.head_surface(girl)
    dirs = eh.fib_dirs()
    kd = cKDTree(dirs)
    r_n, = eh.dir_stats(nl_hair, dirs, HAT_FIT_CONE, [np.max])
    r_s, = eh.dir_stats(skin, dirs, HAT_FIT_CONE, [np.max])
    nb = kd.query_ball_point(dirs, 2 * math.sin(HAT_FIT_SMOOTH / 2))
    P0 = np.vstack([orig[k].verts['pos'].astype(float) for k in kept])
    P = np.vstack([meshes0[k].verts['pos'].astype(float) for k in kept])

    def polar(X):
        v = X - eh.HEAD_CENTRE
        r = np.linalg.norm(v, axis=1)
        u = v / np.maximum(r[:, None], 1e-9)
        return r, u, kd.query(u)[1]
    r0, _, j0 = polar(P0)
    e_n = r0 - r_n[j0]
    rep = {'pressed': 0, 'pulled': 0, 'max_out_cm': 0.0, 'max_in_cm': 0.0}
    for _ in range(HAT_FIT_PASSES):
        r_o, = eh.dir_stats(hp, dirs, HAT_FIT_CONE, [np.max])
        r, u, j = polar(P)
        e_o = r - r_o[j]
        ok = np.isfinite(e_o) & np.isfinite(e_n)
        push = np.where(ok & (e_o > -HAT_FIT_DEEP), np.minimum(e_n, HAT_FIT_CLEAR) - e_o, 0.0)
        push = np.clip(push, 0.0, HAT_FIT_MAX)
        rest = ok & (e_n < HAT_FIT_CONTACT)
        pull = np.where(rest, e_o - np.maximum(e_n, HAT_FIT_CLEAR), np.inf)
        f_push = np.zeros(len(dirs))
        np.maximum.at(f_push, j, push)
        f_pull = np.full(len(dirs), np.inf)
        np.minimum.at(f_pull, j, pull)
        f_pull = np.where(np.isfinite(f_pull) & (f_pull <= HAT_FIT_FLOAT), 0.0, f_pull)
        g_push = np.array([0.5 * f_push[n].max() + 0.5 * f_push[n].mean() for n in nb])
        g_pull = np.array([np.nan_to_num(f_pull[n].min(), posinf=0.0) for n in nb])
        field = np.where(g_push > 0.01, g_push, -np.minimum(g_pull, HAT_FIT_MAX))
        if np.abs(field).max() < 0.01:
            break
        d, i = kd.query(u, 6)
        w = 1.0 / np.maximum(d, 1e-4)
        w /= w.sum(1, keepdims=True)
        mv = (field[i] * w).sum(1)
        floor = np.where(np.isfinite(r_s[j]), r_s[j] + eh.HAT_SKIN_CLEAR, -np.inf)
        rn = np.where(mv < 0, np.maximum(r + mv, np.minimum(r, floor)), r + mv)
        rep['pressed'] += int((rn - r > 0.01).sum())
        rep['pulled'] += int((rn - r < -0.01).sum())
        rep['max_out_cm'] = round(max(rep['max_out_cm'], float((rn - r).max())), 2)
        rep['max_in_cm'] = round(max(rep['max_in_cm'], float((r - rn).max())), 2)
        P = eh.HEAD_CENTRE + u * rn[:, None]
    o = 0
    for k in kept:
        v = meshes0[k].verts
        n = len(v)
        v['pos'] = P[o:o + n].astype(v['pos'].dtype)
        meshes0[k].box = None
        o += n
    log('    hat fitted to the hair: %s' % rep)
    return rep


def main(argv):
    import os
    if len(argv) >= 3 and argv[1] == 'sheets':
        variants = ('nlpp', 'now', 'fit')
        if '--variants' in argv:
            variants = tuple(argv[argv.index('--variants') + 1].split(','))
        out = argv[argv.index('--out') + 1] if '--out' in argv else os.path.join(eh.OUT, 'deco_sheets')
        names = [a for k, a in enumerate(argv[2:], 2) if not a.startswith('--') and not argv[k - 1].startswith('--')]
        cmd_sheets(names, out, variants)
    else:
        print(__doc__)


if __name__ == '__main__':
    import sys
    main(sys.argv)
