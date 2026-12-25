# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Shared parts of the hair tools."""
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
import tool_dirs
import every_head as eh
import every_outfit as eo
import parts

DATA = os.path.join(HERE, 'data')
OUT = os.path.join(eh.OUT, 'sheets')
VIEWS = (('front', 0.0, 0.0, 'full'), ('back', math.pi, 0.0, 'full'), ('3/4 back', math.radians(140), 0.0, 'full'),
         ('crown', math.pi, 0.0, 'crown'), ('top', 0.0, math.pi / 2, 'full'))
C = 480
KINDS = ('bsm_alp', 'alp', 'spe')
try:
    FONT = ImageFont.truetype('arial.ttf', 30)
except OSError:
    FONT = ImageFont.load_default()


def view(name):
    return next(v for v in VIEWS if v[0] == name)


class Ctx:
    """a girl's face, uniform and posing, for rendering her hair records offline."""

    def __init__(self, girl):
        eh.use_girl(girl)
        self.girl = girl
        self.plan = eh.girl_hair_plan(girl)
        self.fhdr, self.fents = eo.read_part_cached(eh.GIRL_FACE_REC[girl])
        by = {n: d for t, n, d in eo.read_part_cached(parts.FACE_MOT_RECORD)[1]}
        ov = {(k, p): by[os.path.basename(eh.face_mot_path(k, p, girl))] for k, g in eh.RIG_GROUPS.items() for p in g['poses']}
        self.face_bone = next(d for t, n, d in self.fents if t == 'BONE')
        self.s, self.t, _ = eh.fit_similarity(eh.every_meshes(eh.load_every(girl)), girl)
        self.light = eh.SceneLight()
        self.top = eh.record_by_name(eh.look(girl)['outfits']['uniform'][1])
        self.pose = eh.Pose(None, girl=girl, overrides=ov)
        self.pose_stock = eh.Pose(None, girl=girl)

    def rec(self, name):
        """NLPP hair name (m_00_106) -> (record, EVERY style)."""
        return next((r, v[1]) for r, v in self.plan.items() if v[0] == name)

    def stock(self, rec):
        g = self.girl
        ms = eh.nlpp_part_meshes(eh.GIRL_FACE_REC[g], self.pose_stock, g, 'face', None, self.light)
        ms += eh.nlpp_part_meshes(rec, self.pose_stock, g, 'hair', None, self.light, face=False)
        ms += eh.nlpp_part_meshes(self.top, self.pose_stock, g, 'cloth', None, self.light)
        return ms

    def build(self, rec, style):
        """the style's hair record as every_head builds it now, as render meshes."""
        eh.use_girl(self.girl)
        pack, _ = eh.hair_record(self.girl, rec, style, (self.s, self.t), self.face_bone, log=lambda *a: None)
        g = self.girl
        st, ents = eo.pack_entries(pack)
        ms = eh.nlpp_part_meshes(None, self.pose, g, 'face', None, self.light, (self.fhdr['strtab'], self.fents))
        ms += eh.nlpp_part_meshes(None, self.pose, g, 'hair', None, self.light, (st, ents), face=False)
        ms += eh.nlpp_part_meshes(self.top, self.pose, g, 'cloth', None, self.light)
        return ms

    def build_with_maps(self, rec, style, maps_dir=None, maps=None, dumped_uv=False):
        """build() with other maps for the style (a folder of <stem>_base_00_*.png, or arrays as transfer_maps returns them) and optionally the dumped UVs (no field-paint moves)."""
        stem = style.replace('_prefab', '')
        entry = eh.load_hairs(self.girl)[style]
        path = lambda k: os.path.join(eh.CACHE, '%s_base_00_%s.png' % (stem, k))
        keep = {k: open(path(k), 'rb').read() for k in KINDS}
        try:
            if maps is not None:
                eh.write_hair_maps(stem, maps, eh.CACHE)
            elif maps_dir:
                for k in KINDS:
                    shutil.copy(os.path.join(maps_dir, '%s_base_00_%s.png' % (stem, k)), path(k))
            if dumped_uv:
                for m in entry['meshes']:
                    m['uv'] = m.get('uv0', m['uv']).copy()
            return self.build(rec, style)
        finally:
            for k in KINDS:
                open(path(k), 'wb').write(keep[k])
            eh.apply_relayout(style, entry)


def frames(all_ms, views=VIEWS):
    """per view: the camera (centre, half height) framing every hair and face mesh given."""
    P = np.vstack([m['pos'] for ms in all_ms for m in ms if m.get('kind') in ('hair', 'face')])
    out = []
    for name, yaw, pitch, how in views:
        R = eh.rot_x(pitch) @ eh.rot_y(yaw)
        Q = P @ R.T
        lo, hi = Q[:, :2].min(0), Q[:, :2].max(0)
        if how == 'crown':
            lo = np.array([lo[0], hi[1] - (hi[1] - lo[1]) / 3])
        mid = (lo + hi) / 2
        half = max(hi[0] - lo[0], hi[1] - lo[1]) / 2 * 1.06
        out.append((R.T @ np.array([mid[0], mid[1], 0.0]), half))
    return out


def zoom_cam(v, fr, region, cell=C):
    """camera showing `region` (x0, y0, x1, y1 in a cell-px frame of `fr`) square."""
    name, yaw, pitch, how = v
    centre, half = fr
    scale = cell / (2.0 * half)
    x0, y0, x1, y1 = region
    cx, cy = (x0 + x1) / 2 - cell / 2, (y0 + y1) / 2 - cell / 2
    Rm = eh.rot_x(pitch) @ eh.rot_y(yaw)
    return centre + Rm.T @ np.array([cx / scale, -cy / scale, 0.0]), max(x1 - x0, y1 - y0) / 2 / scale


def render(ms, v, cam, size, label=None):
    gb = eh.raster(ms, v[1], cam[0], cam[1], (size, size), ss=1, pitch=v[2])
    im = eh.shade(ms, gb, ss=1)
    if label:
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, size, 40), fill=(24, 24, 30))
        d.text((8, 4), label, font=FONT, fill=(255, 230, 120))
    return im, gb


def flow_angle(im, sigma=3):
    """strand angle (rad, 0..pi, x right / y down) and coherence per pixel: structure tensor."""
    from scipy.ndimage import gaussian_filter, sobel
    L = np.asarray(im.convert('L'), float)
    gx, gy = sobel(L, 1), sobel(L, 0)
    jxx, jyy, jxy = (gaussian_filter(a, sigma) for a in (gx * gx, gy * gy, gx * gy))
    th = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
    coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / np.maximum(jxx + jyy, 1e-9)
    return np.mod(th, np.pi), coh


def flow_image(im, sel):
    import matplotlib.colors as mc
    th, coh = flow_angle(im)
    hsv = np.stack([th / np.pi, np.clip(coh * 1.5, 0, 1), np.full(th.shape, 0.9)], -1)
    rgb = mc.hsv_to_rgb(hsv)
    rgb[~sel] = 0.15
    return Image.fromarray((rgb * 255).astype(np.uint8))


def hf_energy(im, sel):
    from scipy.ndimage import gaussian_filter
    L = np.asarray(im.convert('L'), float)
    h = L - gaussian_filter(L, 1.5)
    return float((h[sel] ** 2).mean()) if sel.sum() > 50 else float('nan')


def hair_sel(ms, gb):
    return np.isin(gb[0], [i for i, m in enumerate(ms) if m.get('kind') == 'hair' and m.get('material') == 0])


def angle_diff(a, b):
    """|axial difference| (deg) of two strand angle fields."""
    return np.degrees(np.abs(np.angle(np.exp(2j * (a - b))) / 2))


def card_meshes(girl, style, s, t):
    """the style's hair cards (hair_cards numbering) as separate render meshes."""
    tm = eh.every_style_meshes(eh.load_hairs(girl)[style], s, t)
    card = eh.hair_cards(tm)
    A = eh.tex_array(eh.hair_style_textures(girl, style, eh.girl_ha1_mean(girl))['hair'])
    out, k = [], 0
    for me in tm:
        for tris, mat in me['subs']:
            if '_hac_' in mat or '_02_999_' in mat:
                continue
            T = np.asarray(tris, int).reshape(-1, 3)
            lab = card[k:k + len(T)]
            k += len(T)
            for c in np.unique(lab):
                out.append((int(c), dict(pos=me['pos'], nrm=me['nrm'], uv=me['uv'], tris=T[lab == c], cull=False, alpha=A)))
    return tm, card, out


def card_raster(ctx, style, ms, v, cam, size):
    """card number seen at each pixel (-1: none), the face in front where it covers them."""
    tm, card, cms = card_meshes(ctx.girl, style, ctx.s, ctx.t)
    face = [dict(m, alpha=None) for m in ms if m.get('kind') == 'face']
    mid = eh.raster([m for _, m in cms] + face, v[1], cam[0], cam[1], (size, size), ss=1, pitch=v[2])[0]
    cid = np.full(mid.shape, -1)
    for i, (c, _) in enumerate(cms):
        cid[mid == i] = c
    return cid


def steps(im, gb, ms):
    """vertical luminance steps over 4 px on hair pixels (the step-lines select_cards looks for)."""
    L = np.asarray(im.convert('L'), float)
    hair = np.isin(gb[0], [i for i, m in enumerate(ms) if m.get('kind') == 'hair'])
    d = np.zeros_like(L)
    ok = np.zeros_like(hair)
    d[2:-2] = L[4:] - L[:-4]
    ok[2:-2] = hair[4:] & hair[:-4] & hair[2:-2]
    return d, ok


def line_agreement(im, sel, lines, band=12, seg=24):
    """per line (points in image px): mean |angle| between the render's strands in a +-band px strip along each seg px piece of the line (coherence-weighted axial mean) and that piece's direction."""
    th, coh = flow_angle(im)
    yy, xx = np.mgrid[0:im.height, 0:im.width]
    out = []
    for pts in lines:
        P = np.asarray(pts, float)
        L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        diffs = []
        for s0 in np.arange(0, L[-1] - seg, seg / 2):
            q0 = np.array([np.interp(s0, L, P[:, 0]), np.interp(s0, L, P[:, 1])])
            q1 = np.array([np.interp(s0 + seg, L, P[:, 0]), np.interp(s0 + seg, L, P[:, 1])])
            dv = q1 - q0
            ln = np.linalg.norm(dv)
            dv /= ln
            rel = np.stack([xx - q0[0], yy - q0[1]], -1)
            t, n = rel @ dv, rel @ np.array([-dv[1], dv[0]])
            m = (t >= 0) & (t <= ln) & (np.abs(n) <= band) & sel
            if m.sum() < 30:
                continue
            z = (coh[m] * np.exp(2j * th[m])).sum() / max(coh[m].sum(), 1e-9)
            la = math.atan2(dv[1], dv[0])
            diffs.append(math.degrees(abs((np.angle(z) / 2 - la + math.pi / 2) % math.pi - math.pi / 2)))
        out.append(round(float(np.mean(diffs)), 1) if diffs else None)
    return out
