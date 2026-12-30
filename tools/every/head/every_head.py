# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Feasibility study."""
import json
import math
import os
import pickle
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
W = local_paths.WORK
OUT = os.path.join(W, 'nlpp', 'every_head')
CACHE = os.path.join(OUT, 'cache')
M = np.diag([-1.0, 1.0, 1.0])

GIRL_HAIR = {'r': 'vr_00_110_prefab', 'm': 'vm_00_000_prefab', 'n': 'vn_00_100_prefab'}
GIRL_FACE_REC = {'r': 1519, 'm': 244, 'n': 904}
GIRL_HAIR_REC = {'r': None, 'm': 247, 'n': None}

HAIR_RECIPES_PATH = os.path.join(HERE, '..', 'hair', 'hair_recipes.json')
HAIR_RECIPES = json.load(open(HAIR_RECIPES_PATH, encoding='utf-8'))
RECIPE_NOTES = ('approval', 'provenance', 'why')


def _recipe_values(v):
    """a recipe value without its notes (RECIPE_NOTES), for build cache keys."""
    if isinstance(v, dict):
        return {k: _recipe_values(x) for k, x in v.items() if k not in RECIPE_NOTES and not k.startswith('_')}
    return v


def recipe_key(style):
    """what of hair_recipes.json one style's hair record is built from: its entry (and the defaults, which card-copied styles read), notes left out."""
    r = HAIR_RECIPES['styles'].get(style)
    if r is None:
        return None
    return {'style': _recipe_values(r),
            'defaults': _recipe_values(HAIR_RECIPES['defaults']) if r.get('method') == 'cards' else None}


PLAN_RECIPE_KEYS = ('nlpp', 'method', 'donor', 'back', 'nodeco', 'per_island', 'own_strand', 'bangs_before',
                    'field_paint', 'solid_cards')


def girl_recipe_key(girl):
    """what of hair_recipes.json a girl's hair plan (girl_hair_plan) is built from: her styles' PLAN_RECIPE_KEYS, the defaults and her substitutes, notes left out."""
    plan = lambda r: {k: _recipe_values(r[k]) for k in PLAN_RECIPE_KEYS if k in r}
    return {'styles': {w: plan(r) for w, r in sorted(HAIR_RECIPES['styles'].items()) if w[1] == girl},
            'defaults': _recipe_values(HAIR_RECIPES['defaults']),
            'substitutes': {n: _recipe_values(v) for n, v in sorted(HAIR_RECIPES['substitutes'].items())
                            if n[0] == girl}}


def _mesh_dict(me):
    d = {k: getattr(me, k) for k in ('name', 'pos', 'normal', 'uv', 'weight', 'bone', 'bones', 'bind', 'node', 'subs')}
    d['shapes'] = getattr(me, 'shapes', {})
    return d


def _save_layers(girl):
    """the base body's textures that live in the player's data: every Texture2D whose name starts with the girl prefix and is a face / eye / lash / cheek / mouth layer."""
    import model
    want = ('_face_', '_eyeL_', '_eyeR_', '_lash_', '_cheek', '_mouth_', '_tear', '_eyebrow', '_tooth', '_teeth')
    saved = {}
    for ob in model.bindata().objects:
        if ob.type.name != 'Texture2D':
            continue
        try:
            t = ob.read()
        except Exception:
            continue
        n = t.m_Name
        if not n.startswith(girl + '_') or not any(k in n for k in want) or n in saved:
            continue
        try:
            im = t.image
        except Exception:
            continue
        im.save(os.path.join(CACHE, n + '.png'))
        saved[n] = [im.width, im.height, str(getattr(t, 'm_TextureFormat', '?'))]
    return saved


def _materials(env_objects):
    out = {}
    for ob in env_objects:
        if ob.type.name != 'Material':
            continue
        try:
            d = ob.read_typetree()
        except Exception:
            continue
        props = d['m_SavedProperties']

        def pairs(x):
            return x.items() if hasattr(x, 'items') else x
        out[d['m_Name']] = {
            'floats': {str(k): float(v) for k, v in pairs(props['m_Floats'])},
            'colors': {str(k): [float(v[c]) for c in 'rgba'] for k, v in pairs(props['m_Colors'])},
            'textures': {str(k): (v['m_Texture'].get('m_FileID'), v['m_Texture'].get('m_PathID'))
                         for k, v in pairs(props['m_TexEnvs'])},
        }
    return out


def cmd_dump(girl='r', hair=None):
    import model
    import every_audio as voice
    os.makedirs(CACHE, exist_ok=True)
    g = 'v' + girl
    base = model.base_part(g)
    hair = hair or GIRL_HAIR[girl]
    hp = model.load_part(hair)
    out = {'girl': girl, 'base_bones': base.bones, 'hair_name': hair, 'hair_bones': hp.bones,
           'base': [_mesh_dict(me) for me in base.meshes], 'hair': [_mesh_dict(me) for me in hp.meshes]}
    tex = {}
    for part in (base, hp):
        for me in part.meshes:
            for idx, mat in me.subs:
                if mat in tex:
                    continue
                im = model.texture(mat)
                if im is not None:
                    im.save(os.path.join(CACHE, mat + '.png'))
                tex[mat] = None if im is None else list(im.size)
    for suffix in ('bsm_alp', 'bsm', 'sdw', 'spe', 'msk', 'alp'):
        name = '%s_base_00_%s' % (hair.replace('_prefab', ''), suffix)
        b = model.wrappers().get(name + '_tga')
        if b is None:
            continue
        for ob in voice.inner_env(b).objects:
            if ob.type.name == 'Texture2D':
                im = ob.read().image
                im.save(os.path.join(CACHE, name + '.png'))
                tex[name] = list(im.size)
                break
    for me in hp.meshes:
        for idx, mat in me.subs:
            if '_hac_' not in mat or tex.get(mat):
                continue
            stem, _, part = mat.partition('_hac_')
            for suffix in ('_00_hac_bsm_tga', '_00_hac_bsm_alp_tga'):
                b = model.wrappers().get('%s_%s%s' % (stem, part, suffix))
                if b is None:
                    continue
                for ob in voice.inner_env(b).objects:
                    if ob.type.name == 'Texture2D':
                        im = ob.read().image
                        im.save(os.path.join(CACHE, mat + '.png'))
                        tex[mat] = list(im.size)
                        break
                break
    out['textures'] = tex
    out['layers'] = _save_layers(g)
    out['hair_materials'] = _materials(voice.inner_env(model.wrappers()[hair]).objects)
    pickle.dump(out, open(os.path.join(CACHE, 'every_%s.pkl' % girl), 'wb'), 2)
    print('base meshes', [(m['name'], len(m['pos']), sum(len(i) // 3 for i, _ in m['subs']), len(m['shapes']))
                          for m in out['base']])
    print('hair meshes', len(out['hair']), 'verts', sum(len(m['pos']) for m in out['hair']))
    print('textures', tex)
    print('layers', out['layers'])


def every_hair_names(girl='r'):
    ix = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
    pre = 'v%s_00_' % girl
    return sorted(b['wrapper'] for b in ix['bundles']
                  if b.get('wrapper', '').startswith(pre) and b['wrapper'].endswith('_prefab'))


def cmd_dump_hairs(girl='r'):
    """(python 3.7) every hair prefab of a girl: meshes (positions, normals, UVs, triangles per material), bone names and weights -> cache/hairs_<girl>.pkl (one dict per prefab)."""
    import model
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, 'hairs_%s.pkl' % girl)
    done = pickle.load(open(path, 'rb')) if os.path.exists(path) else {}
    for w in every_hair_names(girl):
        if w in done:
            continue
        try:
            part = model.load_part(w)
            done[w] = {'meshes': [_mesh_dict(me) for me in part.meshes], 'bones': part.bones}
        except Exception as e:
            done[w] = {'error': str(e)}
        print(w, len(done[w].get('meshes', [])), done[w].get('error', ''))
        pickle.dump(done, open(path, 'wb'), 2)


def cmd_dump_hair_textures(girl='r'):
    """(python 3.7) the textures of every hair prefab of a girl: base grey (bsm_alp), opacity (alp), shadow (sdw), specular (spe) and the `_hac_` accessory colour maps -> cache/*.png."""
    import model
    import every_audio as voice
    hairs = load_hairs(girl)
    wr = model.wrappers()
    for w, e in sorted(hairs.items()):
        stem = w.replace('_prefab', '')
        names = ['%s_base_00_%s' % (stem, k) for k in ('bsm_alp', 'alp', 'sdw', 'spe')]
        for m in e.get('meshes', []):
            for idx, mat in m['subs']:
                if '_hac_' in mat:
                    st_, _, part = mat.partition('_hac_')
                    names += ['%s_%s_00_hac_bsm' % (st_, part), '%s_%s_00_hac_bsm_alp' % (st_, part)]
        others = [k for k in wr if k.lower().startswith(stem + '_') and k.endswith('_bsm_tga') and '_base_' not in k]
        for n in names:
            dst = os.path.join(CACHE, n + '.png')
            src = n + '_tga'
            if src not in wr and n.endswith('_00_hac_bsm') and len(others) == 1:
                src = others[0]
            if os.path.exists(dst) or src not in wr:
                continue
            for ob in voice.inner_env(wr[src]).objects:
                if ob.type.name == 'Texture2D':
                    ob.read().image.save(dst)
                    break
        print(w, 'textures done')


_hairs = {}


def load_hairs(girl='r'):
    if girl not in _hairs:
        _hairs[girl] = pickle.load(open(os.path.join(CACHE, 'hairs_%s.pkl' % girl), 'rb'))
        for w, e in _hairs[girl].items():
            if 'meshes' in e:
                fix_offset_meshes(e)
                turn_back_normals(e)
                apply_relayout(w, e)
    return _hairs[girl]


def _quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


OFFSET_MESH_CM = 12.0
OFFSET_REST_CM = 5.0
BACK_SHARE = 0.95
BACK_SIDE = 0.5


def turn_back_normals(entry):
    """EVERY's hair cards are two sheets on the same points: a front and a back wound the other way."""
    ms = entry['meshes']
    at = []
    side = []
    for m in ms:
        P, N = np.asarray(m['pos'], float), np.asarray(m['normal'], float)
        T = np.vstack([np.asarray(s[0]).reshape(-1, 3) for s in m['subs']])
        fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        S = np.zeros_like(P)
        for k in range(3):
            np.add.at(S, T[:, k], fn)
        side.append(np.einsum('ij,ij->i', S / np.maximum(np.linalg.norm(S, axis=1), 1e-9)[:, None], N))
        d = {}
        for i, p in enumerate(np.round(P, 3).tolist()):
            d.setdefault(tuple(p), []).append(i)
        at.append(d)
    turn = []
    for a, m in enumerate(ms):
        most = np.sign(np.median(side[a]))
        odd = np.where(side[a] * most < -BACK_SIDE)[0]
        if not len(odd):
            continue
        keys = [tuple(p) for p in np.round(np.asarray(m['pos'], float), 3).tolist()]
        for b in range(len(ms)):
            if a == b or np.mean([k in at[b] for k in keys]) < BACK_SHARE:
                continue
            Nb, front = np.asarray(ms[b]['normal'], float), np.sign(np.median(side[b]))
            twin = {i: at[b][k][0] for i, k in enumerate(keys)
                    if k in at[b] and all(side[b][j] * front > BACK_SIDE for j in at[b][k])}
            rest = [i for i in twin if side[a][i] * most > BACK_SIDE]
            if not rest:
                continue
            way = np.sign(np.median([np.dot(m['normal'][i], Nb[twin[i]]) for i in rest]))
            turn += [(a, i, way * Nb[twin[i]]) for i in odd if i in twin]
            break
    for a, i, n in turn:
        ms[a]['normal'][i] = n
    return len(turn)


def fix_offset_meshes(entry):
    bones = entry.get('bones') or {}
    world = {}

    def wm(name):
        if name not in world:
            if name not in bones:
                world[name] = np.eye(4)
            else:
                par, t, q, s = bones[name]
                L = np.eye(4)
                L[:3, :3] = _quat_mat(q) @ np.diag(s)
                L[:3, 3] = t
                world[name] = (wm(par) if par else np.eye(4)) @ L
        return world[name]
    ms = entry['meshes']
    cs = np.array([np.asarray(m['pos'], float).mean(0) for m in ms])

    def rest(m):
        P = np.asarray(m['pos'], float)
        bi, wt = np.asarray(m['bone']), np.asarray(m['weight'], float)
        M = np.array([wm(b) @ np.asarray(m['bind'][j]) for j, b in enumerate(m['bones'])])
        Q = np.zeros_like(P)
        N = np.zeros_like(P)
        nrm = np.asarray(m['normal'], float)
        for j in range(4):
            Mj = M[bi[:, j]]
            Q += wt[:, j:j + 1] * (np.einsum('nij,nj->ni', Mj[:, :3, :3], P) + Mj[:, :3, 3])
            N += wt[:, j:j + 1] * np.einsum('nij,nj->ni', Mj[:, :3, :3], nrm)
        return P, Q, N

    def take(m, Q, N):
        m['pos'] = Q
        m['normal'] = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        m['offset_fixed'] = True
    moved_deco = set()
    for k, m in enumerate(ms):
        others = np.delete(cs, k, 0)
        if not len(others) or m.get('bind') is None or not len(m['bind']):
            continue
        c_all = np.median(others, 0)
        far = np.linalg.norm(cs[k] - c_all) * 100 >= OFFSET_MESH_CM
        P, Q, N = rest(m)
        shift = np.linalg.norm(Q.mean(0) - P.mean(0)) * 100
        if (far and shift > OFFSET_MESH_CM and np.linalg.norm(Q.mean(0) - c_all) < np.linalg.norm(cs[k] - c_all))                 or np.median(np.linalg.norm(Q - P, axis=1)) * 100 > OFFSET_REST_CM:
            take(m, Q, N)
            moved_deco |= {mat for idx, mat in m['subs'] if '_hac_' in mat}
    for m in ms:
        if not m.get('offset_fixed') and m.get('bind') is not None and len(m['bind'])                 and any(mat in moved_deco for idx, mat in m['subs']):
            take(m, *rest(m)[1:])


def load_every(girl='r'):
    return pickle.load(open(os.path.join(CACHE, 'every_%s.pkl' % girl), 'rb'))


FLIP = np.array([-1.0, 1.0, 1.0])
HEAD_MESHES = ('mesh_head_999_00', 'mesh_mouth_999_00', 'mesh_eye_999_00', 'mesh_eyebrow_999_00',
               'mesh_eyeL_999_00', 'mesh_eyeR_999_00')


def every_meshes(d, part='base'):
    """EVERY meshes converted to NLPP units and handedness (cm, x mirrored, winding reversed)."""
    out = []
    for m in d[part]:
        if part == 'base' and m['name'] not in HEAD_MESHES:
            continue
        subs = [(np.asarray(idx, int).reshape(-1, 3)[:, [0, 2, 1]], mat) for idx, mat in m['subs']]
        out.append(dict(name=m['name'], pos=np.asarray(m['pos'], float) * FLIP * 100,
                        nrm=np.asarray(m['normal'], float) * FLIP, uv=np.asarray(m['uv'], float), subs=subs,
                        shapes={k: (np.asarray(i), np.asarray(dl, float) * FLIP * 100) for k, (i, dl) in m['shapes'].items()},
                        bone=np.asarray(m['bone']), weight=np.asarray(m['weight'], float),
                        bones=[b.split('/')[-1] for b in m['bones']]))
    return out


def all_tris(me):
    return np.vstack([t for t, _ in me['subs']])


def loops_of(me):
    import every_outfit as eo
    return eo.boundary_loops(me['pos'], all_tris(me))


def nlpp_face(girl='r'):
    import every_outfit as eo
    ents = eo.read_part_cached(GIRL_FACE_REC[girl])[1]
    return eo.NlppPart(ents)


def landmarks_every(ems):
    """eye-opening centres (her left, right) and the mouth-opening centre of EVERY's head."""
    by = {m['name']: m for m in ems}
    eye = by['mesh_eye_999_00']
    loops = [L for L in loops_of(eye) if 12 <= len(L) <= 19]
    left = min([L for L in loops if eye['pos'][L, 0].mean() > 0], key=lambda L: np.ptp(eye['pos'][L, 1]))
    right = min([L for L in loops if eye['pos'][L, 0].mean() < 0], key=lambda L: np.ptp(eye['pos'][L, 1]))
    mo = by['mesh_mouth_999_00']
    lips = [L for L in loops_of(mo) if len(L) < 30]
    mouth = np.vstack([mo['pos'][L] for L in lips])
    return {'eyeL': eye['pos'][left], 'eyeR': eye['pos'][right], 'mouth': mouth}


def face_mesh(part, kind):
    """index of a face-part mesh by role: 'skin' (material 1, the largest), 'forehead' (material 3), 'eye' (material 2, the first)."""
    tr = part.triangles()
    mat = {'skin': 1, 'forehead': 3, 'eye': 2}[kind]
    cand = [k for k, t in enumerate(tr) if t[5] == mat]
    return max(cand, key=lambda k: len(tr[k][0])) if kind == 'skin' else cand[0]


def landmarks_nlpp(girl='r'):
    import every_outfit as eo
    part = nlpp_face(girl)
    tr = part.triangles()
    k = face_mesh(part, 'skin')
    pos, tris = tr[k][0], tr[k][1]
    loops = eo.boundary_loops(pos, tris)
    small = [L for L in loops if len(L) < 30]
    eyes = [L for L in small if abs(pos[L, 0].mean()) > 1.5 and 2.5 <= np.ptp(pos[L, 0]) <= 4.5]
    mouth = sorted([L for L in small if abs(pos[L, 0].mean()) <= 1.5 and 1.5 <= np.ptp(pos[L, 0]) <= 5.0],
                   key=lambda L: -np.ptp(pos[L, 0]))
    left = max([L for L in eyes if pos[L, 0].mean() > 0], key=lambda L: np.ptp(pos[L, 1]))
    right = max([L for L in eyes if pos[L, 0].mean() < 0], key=lambda L: np.ptp(pos[L, 1]))
    return {'eyeL': pos[left], 'eyeR': pos[right], 'mouth': pos[mouth[0]]}


def fit_similarity(ems, girl='r'):
    """uniform scale s and translation t (no rotation: both heads are upright, facing +z) that put EVERY's eye and mouth openings on NLPP's: least squares on the opening centres and the opening extents."""
    le, ln = landmarks_every(ems), landmarks_nlpp(girl)
    A, B = [], []
    for k in ('eyeL', 'eyeR', 'mouth'):
        pe, pn = le[k], ln[k]
        A.append(pe.mean(0))
        B.append(pn.mean(0))
        for ax in (0, 1):
            A.append(pe.mean(0) + np.eye(3)[ax] * (pe[:, ax].max() - pe[:, ax].min()) / 2)
            B.append(pn.mean(0) + np.eye(3)[ax] * (pn[:, ax].max() - pn[:, ax].min()) / 2)
    A, B = np.array(A), np.array(B)
    ca, cb = A.mean(0), B.mean(0)
    s = float(((A - ca) * (B - cb)).sum() / ((A - ca) ** 2).sum())
    t = cb - s * ca
    t[0] = 0.0
    res = np.linalg.norm(A * s + t - B, axis=1)
    rep = {'scale': s, 'translate': t.round(3).tolist(), 'landmark_rms_cm': float(np.sqrt((res ** 2).mean())),
           'every_eye_opening_cm': [float(np.ptp(le['eyeL'][:, 0])), float(np.ptp(le['eyeL'][:, 1]))],
           'nlpp_eye_opening_cm': [float(np.ptp(ln['eyeL'][:, 0])), float(np.ptp(ln['eyeL'][:, 1]))],
           'every_mouth_width_cm': float(np.ptp(le['mouth'][:, 0])), 'nlpp_mouth_width_cm': float(np.ptp(ln['mouth'][:, 0]))}
    return s, t, rep


def place(ems, s, t):
    """apply the similarity to positions and shape deltas (in place, returns ems)."""
    for m in ems:
        m['pos'] = m['pos'] * s + t
        m['shapes'] = {k: (i, dl * s) for k, (i, dl) in m['shapes'].items()}
    return ems


FACE_DIR = os.path.join(W, 'nlpp', 'img', 'd00', '03564_m__brow__m_brow_00')
MOUTH_POSES = ['%s%d' % (c, k) for c in 'abcd' for k in range(6)] + ['40']
MOUTH_ROW = {'a': 0, 'b': 4, 'c': 6, 'd': 8, '4': 11}
VISEME = {1: 'tar_voice_aa', 2: 'tar_voice_ih', 3: 'tar_voice_ou', 4: 'tar_voice_E', 5: 'tar_voice_oh'}
MOODS = ['tar_mouth_normalCL', 'tar_mouth_normalOP', 'tar_mouth_normalU', 'tar_mouth_angryCL', 'tar_mouth_angryOP',
         'tar_mouth_sadnessCL', 'tar_mouth_sadnessOP', 'tar_mouth_smileCL', 'tar_mouth_smileOP', 'tar_mouth_kiss',
         'tar_mouth_aori', 'tar_mouth_front', 'tar_mouth_hohoemi', 'tar_mouth_fuman', 'tar_mouth_hasyagu',
         'tar_mouth_hanikami', 'tar_mouth_tasogare', 'tar_mouth_happy']
EYES = ['tar_eye_open', 'tar_eye_close', 'tar_eye_smile', 'tar_eye_Lwink', 'tar_eye_Rwink', 'tar_eye_aori',
        'tar_eye_front', 'tar_eye_hohoemi']
BROWS = ['tar_eyebrow_angry', 'tar_eyebrow_sadness', 'tar_eyebrow_trouble', 'tar_eyebrow_surprise',
         'tar_eyebrow_glad', 'tar_eyebrow_front', 'tar_eyebrow_hohoemi', 'tar_eyebrow_fuman',
         'tar_eyebrow_hasyagu', 'tar_eyebrow_tasogare', 'tar_eyebrow_happy']
GIRL_NAME = {'m': 'Manaka', 'r': 'Rinko', 'n': 'Nene'}
LIP_WITH_MOOD = 0.6


def faces_table():
    return json.load(open(os.path.join(W, 'tables', 'faces.json'), encoding='utf-8'))


def every_pose_weights(kind, pose, girl='r'):
    """EVERY blend-shape weights (0..1) that correspond to NLPP face pose `pose` of `kind` (brow 0..6, eye 0..5, mouth 'a0'..'d5', '40'): {channel: weight}."""
    t = faces_table()
    g = GIRL_NAME[girl]
    if kind == 'brow':
        row = t['brow_' + g][int(pose)]
        return {BROWS[k]: w / 100.0 for k, w in enumerate(row) if w}
    if kind == 'eye':
        row = t['eye_' + g][int(pose)]
        return {EYES[k]: w / 100.0 for k, w in enumerate(row) if w}
    letter, lip = pose[0], int(pose[1])
    row = t['mouth_' + g][MOUTH_ROW[letter]]
    out = {MOODS[k]: w / 100.0 for k, w in enumerate(row) if w}
    if letter != '4' and lip > 0:
        out = {k: v * LIP_WITH_MOOD for k, v in out.items()}
        out[VISEME[lip]] = 1.0
    return out


def apply_shapes(me, weights):
    """positions of mesh `me` with blend-shape weights {channel: 0..1}."""
    p = me['pos'].copy()
    for k, w in weights.items():
        if k in me['shapes'] and w:
            i, dl = me['shapes'][k]
            p[i] += w * dl
    return p


def expression_poses(expr, lip=0):
    """FACE_TABLE row of an expression (name or number) -> (brow pose, eye pose (open), mouth pose name)."""
    import parts
    rows, liptab, mots = parts.face_tables()
    if isinstance(expr, str):
        consts = json.load(open(os.path.join(W, 'consts.json'), encoding='utf-8'))['CharacterFaceTypes']
        expr = consts['FACE_EXPRESSION_TYPE_' + expr.upper()]
    b, mtype, cheek, e, look = rows[expr]
    eye_pairs = [(0, 2), (0, 3), (1, 2), (4, 2), (4, 2), (3, 3), (2, 2), (5, 5)]
    names = MOUTH_POSES
    mouth = names[liptab[mtype][lip]] if liptab[mtype][lip] < len(names) else '40'
    return b, eye_pairs[e][0], mouth, cheek


def face_mot_path(kind, pose, girl='r'):
    name = {'brow': '%s__brow__%s_brow_%02d', 'eye': '%s__eye__%s_eye_%02d', 'mouth': '%s__mouth__%s_mouth_%s'}[kind]
    p = pose if kind == 'mouth' else int(pose)
    return os.path.join(FACE_DIR, (name % (girl, girl, p)) + '.mot')


def mot_locals(skel, data, frame=0, base=None):
    """local (R, t) overrides of a MOT at a frame on top of `base` (or the rest pose)."""
    import mot as motmod
    from every_mot import euler_mat
    m = motmod.parse(data) if isinstance(data, (bytes, bytearray)) else data
    local = dict(base or {})
    for ti, tr in enumerate(m.tracks):
        if tr.bone not in skel.index:
            continue
        b = skel.bones[skel.index[tr.bone]]
        t = list(b[2])
        r = list(b[3])
        for ch in tr.channels:
            v = m.sample(ti, ch, frame)
            if ch >= 6:
                t[8 - ch] = v
            elif ch >= 3:
                r[5 - ch] = v
        local[tr.bone] = (euler_mat(*r), np.array(t, float))
    return local


def face_locals(skel, brow, eye, mouth, girl='r', base=None, overrides=None):
    """locals of the three face poses (NLPP's files, or `overrides` {(kind, pose): Mot bytes})."""
    loc = dict(base or {})
    for kind, pose in (('brow', brow), ('eye', eye), ('mouth', mouth)):
        data = (overrides or {}).get((kind, str(pose)))
        if data is None:
            data = open(face_mot_path(kind, pose, girl), 'rb').read()
        loc = mot_locals(skel, data, 0, loc)
    return loc


def skin_mats(skel, pose):
    """per bone index: 3x4 skinning transform bind -> posed (R_p R_0^T, T_p - R_p R_0^T T_0)."""
    R, T = pose
    A = np.einsum('nij,nkj->nik', R, skel.R)
    c = T - np.einsum('nij,nj->ni', A, skel.T)
    return A, c


RIG_GROUPS = {
    'brow': dict(mesh='mesh_eyebrow_999_00', bones=list(range(206, 211)) + list(range(247, 252)),
                 poses=[str(k) for k in range(7)]),
    'eye': dict(mesh='mesh_eye_999_00', bones=list(range(190, 206)) + list(range(231, 247)),
                poses=[str(k) for k in range(6)]),
    'mouth': dict(mesh='mesh_mouth_999_00', bones=[188, 189] + list(range(211, 227)), poses=MOUTH_POSES),
}
HEAD, NECK = 33, 32


def group_pose_mats(skel, group, girl='r', overrides=None):
    """for each pose of the group: skinning transforms (A (nb,3,3), c (nb,3)) of the group's bones and the head, with every other face part at its first pose."""
    g = RIG_GROUPS[group]
    bl = g['bones'] + [HEAD]
    idx = [skel.index[b] for b in bl]
    out = []
    for p in g['poses']:
        kw = {'brow': 0, 'eye': 0, 'mouth': 'a0'}
        kw[group] = p
        loc = face_locals(skel, kw['brow'], kw['eye'], kw['mouth'], girl, overrides=overrides)
        A, c = skin_mats(skel, skel.pose(loc))
        out.append((A[idx], c[idx]))
    return bl, out


def every_targets(me, group, girl='r'):
    """EVERY's shape of mesh `me` for each NLPP pose of the group -> (P, n, 3)."""
    return np.array([apply_shapes(me, every_pose_weights(group, p, girl)) for p in RIG_GROUPS[group]['poses']])


def nnls_weights(Xs, y, max_bones=4, lam=30.0):
    """non-negative weights summing to 1 so that sum_b w_b Xs[b] ~ y (Xs (B, m), y (m,))."""
    from scipy.optimize import nnls
    B = Xs.shape[0]
    A = np.vstack([Xs.T, lam * np.ones((1, B))])
    rhs = np.concatenate([y, [lam]])
    w, _ = nnls(A, rhs)
    if (w > 1e-4).sum() > max_bones:
        keep = np.argsort(-w)[:max_bones]
        w2, _ = nnls(A[:, keep], rhs)
        w = np.zeros(B)
        w[keep] = w2
    s = w.sum()
    return w / s if s > 0 else np.eye(B)[-1]


def lbs(xhat, W, mats):
    """positions of bind points xhat (n,3) with dense weights W (n,B) under one pose's transforms (A (B,3,3), c (B,3))."""
    A, c = mats
    per = np.einsum('bij,nj->nbi', A, xhat) + c[None]
    return np.einsum('nb,nbi->ni', W, per)


def solve_weights(xhat, Y, pose_mats, max_bones=4, fixed=None, imp=None):
    """per vertex NNLS over all poses."""
    n, B = len(xhat), pose_mats[0][0].shape[0]
    W = np.zeros((n, B))
    for v in range(n):
        if fixed is not None and fixed[v]:
            W[v, -1] = 1.0
            continue
        sw = np.ones(len(pose_mats)) if imp is None else np.sqrt(imp[:, v])
        Xs = np.stack([np.concatenate([(A[b] @ xhat[v] + c[b]) * sw[k] for k, (A, c) in enumerate(pose_mats)])
                       for b in range(B)])
        W[v] = nnls_weights(Xs, (Y[:, v] * sw[:, None]).ravel(), max_bones)
    return W


def solve_bind(W, Y, pose_mats, imp=None):
    """bind positions that fit the poses best with weights W fixed (3x3 system per vertex)."""
    n = len(W)
    out = np.zeros((n, 3))
    for v in range(n):
        M_ = np.zeros((3, 3))
        r = np.zeros(3)
        for k, ((A, c), y) in enumerate(zip(pose_mats, Y[:, v])):
            wk = 1.0 if imp is None else imp[k, v]
            Av = np.einsum('b,bij->ij', W[v], A)
            cv = W[v] @ c
            M_ += wk * Av.T @ Av
            r += wk * Av.T @ (y - cv)
        out[v] = np.linalg.solve(M_ + 1e-9 * np.eye(3), r)
    return out


SSDR_REG = 0.1


def kabsch(P, Q, w):
    """rigid (R, t) minimising sum w ||R P + t - Q||^2."""
    ws = w.sum()
    if ws < 1e-9:
        return np.eye(3), np.zeros(3)
    cp = (w[:, None] * P).sum(0) / ws
    cq = (w[:, None] * Q).sum(0) / ws
    H = ((P - cp) * w[:, None]).T @ (Q - cq)
    U, S, Vt = np.linalg.svd(H)
    D = np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))])
    R = Vt.T @ D @ U.T
    return R, cq - R @ cp


def ssdr_update(xhat, W, Y, pose_mats, free, reg=SSDR_REG, imp=None):
    """one SSDR sweep: each free bone's rigid transform per pose, fitted to the residual its vertices leave (Le & Deng 2012)."""
    new = []
    for k_, ((A, c), y) in enumerate(zip(pose_mats, Y)):
        A, c = A.copy(), c.copy()
        for b in free:
            wb = W[:, b]
            sel = wb > 1e-3
            if sel.sum() < 3:
                continue
            if wb.sum() < 0.5:
                continue
            others = lbs(xhat[sel], np.where(np.arange(W.shape[1])[None] == b, 0, W[sel]), (A, c))
            q = (y[sel] - others) / wb[sel, None]
            ww = wb[sel] ** 2 * (1.0 if imp is None else imp[k_, sel])
            cen = (ww[:, None] * xhat[sel]).sum(0) / ww.sum()
            anc = cen + 2.0 * np.vstack([np.eye(3), -np.eye(3)])
            dbar = (ww[:, None] * (q - xhat[sel])).sum(0) / ww.sum()
            P_ = np.vstack([xhat[sel], anc])
            Q_ = np.vstack([q, anc + dbar])
            w_ = np.concatenate([ww, np.full(len(anc), reg * ww.sum() / len(anc))])
            R, t = kabsch(P_, Q_, w_)
            A[b], c[b] = R, t
        new.append((A, c))
    return new


def rig_errors(xhat, W, Y, pose_mats):
    """per pose: (rms, max) vertex error in cm."""
    out = []
    for mats, y in zip(pose_mats, Y):
        e = np.linalg.norm(lbs(xhat, W, mats) - y, axis=1)
        out.append((float(np.sqrt((e ** 2).mean())), float(e.max())))
    return out


LID_EDGE_IMP = 25.0
LID_NEAR_IMP = 4.0


def lid_edge_loops(me):
    """the lid-opening loops (one per eye) of EVERY's eye mesh: boundary loops of its skin part (the face material) other than the outer rim."""
    import every_outfit as eo
    ft = np.vstack([t for t, mt in me['subs'] if '_face_' in mt])
    loops = eo.boundary_loops(me['pos'], ft)
    return [L for L in loops if len(L) < 30]


def lid_importance(me, group, Y):
    """per pose / vertex importance for the eye fit: the opening edge (what outlines the eye and what has to seal when the lids close) far above the rest."""
    imp = np.ones((len(Y), len(me['pos'])))
    if group != 'eye':
        return imp
    from scipy.spatial import cKDTree
    edge = np.concatenate(lid_edge_loops(me))
    kd = cKDTree(me['pos'][edge])
    d, _ = kd.query(me['pos'])
    imp[:, d < 1e-3] = LID_EDGE_IMP
    imp[:, (d >= 1e-3) & (d < 0.3)] = LID_NEAR_IMP
    return imp


def lid_edge_errors(me, Y, x, W, mats):
    """per pose: largest distance (mm) of a fitted lid-edge vertex from EVERY's shape, and the largest gap (mm) between the upper and lower edge where EVERY closes them (EVERY's gap there under 0.3 mm)."""
    from scipy.spatial import cKDTree
    out = []
    loops = lid_edge_loops(me)
    for k, m in enumerate(mats):
        P = lbs(x, W, m)
        row = {}
        for L in loops:
            side = 'L' if me['pos'][L, 0].mean() > 0 else 'R'
            e = np.linalg.norm(P[L] - Y[k][L], axis=1).max()
            T = Y[k][L]
            kd = cKDTree(T)
            dd, ii = kd.query(T, 4)
            gaps = []
            for a in range(len(L)):
                for j in range(1, 4):
                    b = ii[a, j]
                    ring = min(abs(a - b), len(L) - abs(a - b))
                    if dd[a, j] < 0.03 and ring > 2:
                        gaps.append(np.linalg.norm(P[L[a]] - P[L[b]]))
            row[side] = (round(float(e) * 10, 2), round(float(max(gaps)) * 10, 2) if gaps else None)
        out.append(row)
    return out


def solve_group(me, group, skel, girl='r', ssdr_iters=0, log=print):
    """-> dict(bones, W (n,B), xhat, pose_mats (as solved), errors per pose, shape motion)."""
    Y = every_targets(me, group, girl)
    bl, mats = group_pose_mats(skel, group, girl)
    motion = np.linalg.norm(Y - Y.mean(0, keepdims=True), axis=2).max(0)
    rigid = motion < 0.01
    imp = lid_importance(me, group, Y)
    xhat = Y.mean(0)
    W = solve_weights(xhat, Y, mats, fixed=rigid, imp=imp)
    for _ in range(2):
        xhat = solve_bind(W, Y, mats, imp=imp)
        W = solve_weights(xhat, Y, mats, fixed=rigid, imp=imp)
    err_nlpp = rig_errors(xhat, W, Y, mats)
    res = dict(bones=bl, W_nlpp=W, xhat_nlpp=xhat, mats_nlpp=mats, err_nlpp=err_nlpp, Y=Y, rigid=rigid,
               motion=motion)
    if ssdr_iters:
        free = list(range(len(bl) - 1))
        Ws, xs, ms = W.copy(), xhat.copy(), mats
        for it in range(ssdr_iters):
            ms = ssdr_update(xs, Ws, Y, ms, free, imp=imp)
            Ws = solve_weights(xs, Y, ms, fixed=rigid, imp=imp)
            xs = solve_bind(Ws, Y, ms, imp=imp)
        res.update(W_ssdr=Ws, xhat_ssdr=xs, mats_ssdr=ms, err_ssdr=rig_errors(xs, Ws, Y, ms),
                   lid_edge_err=lid_edge_errors(me, Y, xs, Ws, ms) if group == 'eye' else None)
        if group in MIRROR_SOLVE:
            mirror_solution(res, me, group)
    return res


MIRROR_BONES = {'eye': {231 + k: 190 + k for k in range(16)}, 'brow': {247 + k: 206 + k for k in range(5)}}
MIRROR_SOURCE_X = -1.0
MIRROR_SOLVE = ()


def mirror_solution(res, me, group):
    """make a group's SSDR solution mirror-symmetric: her left side (x > 0) takes the mirror of her right side's bind positions, weights and per-pose bone transforms."""
    from scipy.spatial import cKDTree
    pairs = MIRROR_BONES[group]
    bones = list(res['bones'])
    col = {b: i for i, b in enumerate(bones)}
    Mx = np.diag([-1.0, 1.0, 1.0])
    P = me['pos']
    src = P[:, 0] * MIRROR_SOURCE_X > 1e-3
    dst = P[:, 0] * MIRROR_SOURCE_X < -1e-3
    kd = cKDTree(P[src] * [-1, 1, 1])
    d, j = kd.query(P[dst])
    if d.max() > 1e-3:
        raise ValueError('%s: mesh not mirror-symmetric (%.4f cm)' % (group, d.max()))
    si, di = np.nonzero(src)[0][j], np.nonzero(dst)[0]
    perm = np.arange(len(bones))
    for b_src, b_dst in pairs.items():
        perm[col[b_dst]], perm[col[b_src]] = col[b_src], col[b_dst]
    W, x = res['W_ssdr'].copy(), res['xhat_ssdr'].copy()
    Y = res['Y']
    left_bones = [col[b] for b in pairs.values()]
    rigid = res['rigid']
    def sym(ms_):
        out = []
        for A, c in ms_:
            A, c = A.copy(), c.copy()
            for b_src, b_dst in pairs.items():
                A[col[b_dst]] = Mx @ A[col[b_src]] @ Mx
                c[col[b_dst]] = Mx @ c[col[b_src]]
            out.append((A, c))
        return out
    mats = sym(res['mats_ssdr'])
    srcmask = np.zeros(len(P), bool)
    srcmask[si] = True
    srcmask |= np.abs(P[:, 0]) <= 1e-3
    for it in range(4):
        sel = np.nonzero(srcmask)[0]
        W[sel] = solve_weights(x[sel], Y[:, sel], mats, fixed=rigid[sel])
        x[sel] = solve_bind(W[sel], Y[:, sel], mats)
        W[di] = W[si][:, perm]
        x[di] = x[si] * [-1, 1, 1]
        src_bones = [col[b] for b in pairs]
        mats = sym(ssdr_update(x, W, Y, mats, src_bones))
    refit = []
    lsel = np.zeros(len(P), bool)
    lsel[di] = True
    def lerr(m_, pi):
        return float(np.linalg.norm(lbs(x[lsel], W[lsel], m_) - Y[pi][lsel], axis=1).max())
    for pi in range(len(mats)):
        asym = np.abs(Y[pi][di] - Y[pi][si] * [-1, 1, 1]).max()
        if asym <= 0.03:
            continue
        best = (lerr(mats[pi], pi), mats[pi], 'sym')
        for pj in range(len(mats)):
            A, c = mats[pi][0].copy(), mats[pi][1].copy()
            for b_src, b_dst in pairs.items():
                A[col[b_dst]] = Mx @ mats[pj][0][col[b_src]] @ Mx
                c[col[b_dst]] = Mx @ mats[pj][1][col[b_src]]
            cand = [(A, c)]
            e0 = lerr(cand[0], pi)
            if e0 < best[0]:
                best = (e0, cand[0], 'mirror of %d' % pj)
            for _ in range(6):
                cand = ssdr_update(x, W, Y[pi:pi + 1], cand, left_bones)
                e1 = lerr(cand[0], pi)
                if e1 < best[0]:
                    best = (e1, cand[0], 'mirror of %d, refitted' % pj)
        mats[pi] = best[1]
        refit.append((pi, round(float(asym), 3), best[2], round(best[0] * 10, 2)))
    res['W_ssdr'], res['xhat_ssdr'] = W, x
    res['mats_ssdr'] = mats
    res['mirror_refit_poses'] = refit
    res['err_ssdr'] = rig_errors(x, W, res['Y'], mats)
    res['mirrored'] = 'left from right (%d vertices)' % len(di)


EVERY_BODY = {'Head': HEAD, 'Neck': NECK}


def every_body_weights(me, v_sel=None):
    """EVERY's own skin weights (Head / Neck / Neck_HLP) -> NLPP ids/ws (n,4)."""
    n = len(me['pos'])
    D = {HEAD: np.zeros(n), NECK: np.zeros(n)}
    for k in range(4):
        for j, name in enumerate(me['bones']):
            sel = (me['bone'][:, k] == j) & (me['weight'][:, k] > 0)
            if not sel.any():
                continue
            w = me['weight'][sel, k]
            if name in EVERY_BODY:
                D[EVERY_BODY[name]][sel] += w
            else:
                D[HEAD][sel] += 0.5 * w
                D[NECK][sel] += 0.5 * w
    ids = np.zeros((n, 4), int)
    ws = np.zeros((n, 4))
    ids[:, 0], ids[:, 1] = HEAD, NECK
    tot = np.maximum(D[HEAD] + D[NECK], 1e-9)
    ws[:, 0], ws[:, 1] = D[HEAD] / tot, D[NECK] / tot
    return ids, ws


def dense_to_top4(W, bones):
    order = np.argsort(-W, axis=1)[:, :4]
    top = np.take_along_axis(W, order, 1)
    top[top < 0.01] = 0
    ws = top / np.maximum(top.sum(1, keepdims=True), 1e-9)
    return np.array(bones)[order], ws


def load_rig(girl='r'):
    return {g: pickle.load(open(os.path.join(OUT, 'rig_%s_%s.pkl' % (girl, g)), 'rb')) for g in RIG_GROUPS}


IRIS_UV = (0.49, 0.584)
IRIS_R = 0.285
IRIS_LIFT = 0.04


def iris_fan(disc, centre=IRIS_UV, radius=IRIS_R, rings=3, seg=32, lift=IRIS_LIFT):
    P, N, U, T = disc['pos'], disc['nrm'], disc['uv'], all_tris(disc)
    uvs = [np.array(centre)]
    for k in range(1, rings + 1):
        rr = radius * k / rings
        a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
        uvs.append(np.stack([centre[0] + rr * np.cos(a), centre[1] + rr * np.sin(a)], 1))
    uv = np.vstack(uvs)
    pos = np.zeros((len(uv), 3))
    nrm = np.zeros((len(uv), 3))
    a_, b_, c_ = U[T[:, 0]], U[T[:, 1]], U[T[:, 2]]
    det = (b_[:, 1] - c_[:, 1]) * (a_[:, 0] - c_[:, 0]) + (c_[:, 0] - b_[:, 0]) * (a_[:, 1] - c_[:, 1])
    for i, q in enumerate(uv):
        l0 = ((b_[:, 1] - c_[:, 1]) * (q[0] - c_[:, 0]) + (c_[:, 0] - b_[:, 0]) * (q[1] - c_[:, 1])) / det
        l1 = ((c_[:, 1] - a_[:, 1]) * (q[0] - c_[:, 0]) + (a_[:, 0] - c_[:, 0]) * (q[1] - c_[:, 1])) / det
        l2 = 1 - l0 - l1
        worst = np.minimum(np.minimum(l0, l1), l2)
        t = int(np.argmax(worst))
        w = np.clip([l0[t], l1[t], l2[t]], 0, None)
        w /= w.sum()
        pos[i] = w @ P[T[t]]
        n = w @ N[T[t]]
        nrm[i] = n / np.linalg.norm(n)
    pos += nrm * lift
    tris = []
    for j in range(seg):
        tris.append((0, 1 + j, 1 + (j + 1) % seg))
    for k in range(1, rings):
        o0, o1 = 1 + (k - 1) * seg, 1 + k * seg
        for j in range(seg):
            j2 = (j + 1) % seg
            tris += [(o0 + j, o1 + j, o1 + j2), (o0 + j, o1 + j2, o0 + j2)]
    tris = np.array(tris)
    fn = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    if (fn * nrm[tris[:, 0]]).sum(1).mean() < 0:
        tris = tris[:, [0, 2, 1]]
    return pos, nrm, uv, tris


def eye_sphere(pos):
    """least-squares sphere (centre, radius) through an eyeball mesh's vertices."""
    A = np.c_[2 * pos, np.ones(len(pos))]
    x, *_ = np.linalg.lstsq(A, (pos ** 2).sum(1), rcond=None)
    c = x[:3]
    return c, float(np.sqrt(x[3] + c @ c))


IRIS_SLIDE = math.radians(9)


def iris_radii(white_pos, white_tris, centre, dirs, slide=IRIS_SLIDE, lift=IRIS_LIFT, lids=None,
               lid_clear=0.03):
    from scipy.spatial import cKDTree
    pts = hair_points([(white_pos, white_tris)], step=0.08)
    v = pts - centre
    r = np.linalg.norm(v, axis=1)
    u = v / r[:, None]
    kd = cKDTree(u)
    lid_r = None
    if lids is not None:
        lv = lids - centre
        lr = np.linalg.norm(lv, axis=1)
        keep = lr > np.median(r) - 0.3
        lv, lr = lv[keep], lr[keep]
        kl = cKDTree(lv / lr[:, None])
        cover = kl.query_ball_point(u, 2 * math.sin(math.radians(1.2) / 2))
        under = np.array([bool(c) and lr[c].min() < r[i] + 0.6 and lr[c].min() >= r[i] - 0.05
                          for i, c in enumerate(cover)])
    else:
        under = np.zeros(len(r), bool)
    out = np.zeros(len(dirs))
    chord = 2 * math.sin(slide / 2)
    for i, near in enumerate(kd.query_ball_point(dirs, chord)):
        near = np.asarray(near, int)
        vis = near[~under[near]] if len(near) else near
        front = (r[vis].max() if len(vis) else (r[near].max() if len(near) else np.median(r))) + lift
        rad = front
        if lids is not None:
            nl = kl.query_ball_point(dirs[i], chord)
            if nl:
                rad = min(front, lr[nl].min() - lid_clear)
        r0 = kd.query(dirs[i])[1]
        out[i] = max(rad, r[r0] + 0.01)
    return out


def eye_skin_points(ems, girl='r'):
    """points of the skin around the eyes at rest (lids, the face mask), for iris_radii."""
    by = {m['name']: m for m in ems}
    surfs = []
    for n in ('mesh_eye_999_00', 'mesh_head_999_00'):
        m = by[n]
        tris = np.vstack([t for t, mat in m['subs'] if '_face_' in mat])
        surfs.append((m['pos'], tris))
    return hair_points(surfs, step=0.06)


EYEBALL_CAP = math.radians(50)
EYEBALL_CLEAR = 0.035


def eyeball_sphere(me, skin_pts, rings=12, seg=24, cap=EYEBALL_CAP):
    from scipy.spatial import cKDTree
    pos, tris, uv = me['pos'], all_tris(me), me['uv']
    C, _ = eye_sphere(pos)
    ctr = IRIS_UV if me['name'] == 'mesh_eyeL_999_00' else (1.0 - IRIS_UV[0], IRIS_UV[1])
    ip, _, _, _ = iris_fan(me, centre=ctr, rings=1, seg=4, lift=0.0)
    ax = (ip[0] - C) / np.linalg.norm(ip[0] - C)
    v = skin_pts - C
    sr = np.linalg.norm(v, axis=1)
    inside = (v / sr[:, None]) @ ax > math.cos(cap)
    R = float(sr[inside].min()) - EYEBALL_CLEAR
    a = np.cross(ax, [0.0, 1.0, 0.0])
    a /= np.linalg.norm(a)
    b = np.cross(ax, a)
    dirs = [ax]
    for k in range(1, rings + 1):
        th = cap * k / rings
        for j in range(seg):
            ph = 2 * math.pi * j / seg
            dirs.append(math.cos(th) * ax + math.sin(th) * (math.cos(ph) * a + math.sin(ph) * b))
    dirs = np.array(dirs)
    tr = [(0, 1 + j, 1 + (j + 1) % seg) for j in range(seg)]
    for k in range(1, rings):
        o0, o1 = 1 + (k - 1) * seg, 1 + k * seg
        for j in range(seg):
            j2 = (j + 1) % seg
            tr += [(o0 + j, o1 + j, o1 + j2), (o0 + j, o1 + j2, o0 + j2)]
    tr = np.array(tr)
    P = C + dirs * R
    fn = np.cross(P[tr[:, 1]] - P[tr[:, 0]], P[tr[:, 2]] - P[tr[:, 0]])
    if (fn * dirs[tr[:, 0]]).sum(1).mean() < 0:
        tr = tr[:, [0, 2, 1]]
    a_, b_, c_ = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    rng = np.random.default_rng(5)
    n = np.maximum(1, np.ceil(0.5 * np.linalg.norm(np.cross(b_ - a_, c_ - a_), axis=1) / 0.0025)).astype(int)
    ti = np.repeat(np.arange(len(tris)), n)
    r1, r2 = rng.random(len(ti)), rng.random(len(ti))
    sq = np.sqrt(r1)
    l = np.stack([1 - sq, sq * (1 - r2), sq * r2], 1)
    sp = np.einsum('nk,nkd->nd', l, pos[tris[ti]])
    su = np.einsum('nk,nkd->nd', l, uv[tris[ti]])
    sv = sp - C
    kd = cKDTree(sv / np.linalg.norm(sv, axis=1, keepdims=True))
    d, i = kd.query(dirs, 4)
    w = 1.0 / np.maximum(d, 1e-5)
    w /= w.sum(1, keepdims=True)
    U = np.einsum('nk,nkd->nd', w, su[i])
    return dict(pos=P, nrm=dirs, uv=np.clip(U, 0.002, 0.998), tris=tr, centre=C, radius=R)


def build_option_b(girl, ems, rig, mode='ssdr', log=print, split_eyes=False, sphere_eyes=False):
    """EVERY's head meshes with NLPP bind positions and NLPP bone weights: brow / eye lids / mouth on the solved face-bone weights, eyeballs on the eye bones 153 / 154, the rest on head / neck."""
    import every_outfit as eo
    group_of = {g['mesh']: k for k, g in RIG_GROUPS.items()}
    eye_bone = {'mesh_eyeL_999_00': 153, 'mesh_eyeR_999_00': 154}
    skin_pts = None
    out = []
    for me in ems:
        pos = me['pos'].copy()
        ids, ws = every_body_weights(me)
        if me['name'] in group_of:
            res = rig[group_of[me['name']]]
            W, x = res['W_' + mode], res['xhat_' + mode]
            mv = ~res['rigid']
            gi, gw = dense_to_top4(W, res['bones'])
            pos[mv], ids[mv], ws[mv] = x[mv], gi[mv], gw[mv]
        elif me['name'] in eye_bone and sphere_eyes:
            if skin_pts is None:
                skin_pts = eye_skin_points(ems, girl)
            sph = eyeball_sphere(me, skin_pts)
            sid = np.zeros((len(sph['pos']), 4), int)
            sid[:, 0] = eye_bone[me['name']]
            sw = np.zeros((len(sph['pos']), 4))
            sw[:, 0] = 1.0
            out.append(dict(name=me['name'].replace('mesh_eye', 'iris_eye'), pos=sph['pos'], nrm=sph['nrm'],
                            uv=sph['uv'], subs=[(sph['tris'], 'eyeball')], ids=sid, ws=sw,
                            pivot=sph['centre'], pivot_bone=eye_bone[me['name']]))
            log('  eyeball %s: sphere r %.3f cm about EVERY\'s eyeball centre' % (me['name'][8:9], sph['radius']))
            continue
        elif me['name'] in eye_bone and split_eyes:
            ids[:] = 0
            ids[:, 0], ws[:] = HEAD, np.array([1.0, 0, 0, 0])
            out.append(dict(name=me['name'], pos=pos, nrm=me['nrm'].copy(), uv=me['uv'],
                            subs=[(all_tris(me), 'eyewhite')], ids=ids, ws=ws))
            C, _ = eye_sphere(pos)
            ctr = IRIS_UV if me['name'] == 'mesh_eyeL_999_00' else (1.0 - IRIS_UV[0], IRIS_UV[1])
            ip, inr, iuv, it = iris_fan(me, centre=ctr, lift=0.0)
            vi = ip - C
            inr = vi / np.linalg.norm(vi, axis=1, keepdims=True)
            if skin_pts is None:
                skin_pts = eye_skin_points(ems, girl)
            ip = C + inr * iris_radii(pos, all_tris(me), C, inr, lids=skin_pts)[:, None]
            iid = np.zeros((len(ip), 4), int)
            iid[:, 0] = eye_bone[me['name']]
            iw = np.zeros((len(ip), 4))
            iw[:, 0] = 1.0
            out.append(dict(name=me['name'].replace('mesh_eye', 'iris_eye'), pos=ip, nrm=inr, uv=iuv,
                            subs=[(it, 'eyeiris')], ids=iid, ws=iw, pivot=C, pivot_bone=eye_bone[me['name']]))
            continue
        elif me['name'] in eye_bone:
            ids[:] = 0
            ids[:, 0], ws[:] = eye_bone[me['name']], np.array([1.0, 0, 0, 0])
        out.append(dict(name=me['name'], pos=pos, nrm=me['nrm'].copy(), uv=me['uv'], subs=me['subs'], ids=ids, ws=ws))
    skin = [m for m in out if m['name'] in ('mesh_head_999_00', 'mesh_mouth_999_00', 'mesh_eye_999_00')]
    offs = np.cumsum([0] + [len(m['pos']) for m in skin])
    P = np.vstack([m['pos'] for m in skin])
    T = np.vstack([all_tris(m) + offs[k] for k, m in enumerate(skin)])
    I = np.vstack([m['ids'] for m in skin])
    Wt = np.vstack([m['ws'] for m in skin])
    outer = max(eo.boundary_loops(P, T), key=len)
    seam = eo.face_neck_seam(girl)
    P2, I2, W2, moved, welded = snap_to_seam(P, T, I, Wt, outer, seam, log=log, under=jaw_underside(girl, P, T))
    log('  mask edge: %d vertices welded onto %d neck seam vertices, max move %.2f cm'
        % (moved[0], len(set(welded.values())), moved[1]))
    N2 = np.vstack([m['nrm'] for m in skin])
    wk = np.round(P / 1e-3).astype(np.int64)
    by_key = {tuple(wk[v]): k for v, k in welded.items()}
    for v in range(len(P)):
        k = by_key.get(tuple(wk[v]))
        if k is not None:
            P2[v], I2[v], W2[v], N2[v] = seam[0][k], seam[2][k], seam[3][k], seam[1][k]
    mv_ = np.linalg.norm(P2 - P, axis=1)
    bent = (mv_ > 1e-3) & np.array([tuple(wk[v]) not in by_key for v in range(len(P))])
    if bent.any() and SEAM_NORMAL_ROTATE:
        N0 = welded_normals(P, T)
        N1 = welded_normals(P2, T)
        ax = np.cross(N0, N1)
        sn = np.linalg.norm(ax, axis=1)
        cs = np.clip((N0 * N1).sum(1), -1, 1)
        rot = bent & (sn > 1e-6)
        k_ = ax[rot] / sn[rot, None]
        v_ = N2[rot]
        c_, s_ = cs[rot, None], sn[rot, None]
        N2[rot] = v_ * c_ + np.cross(k_, v_) * s_ + k_ * (k_ * v_).sum(1, keepdims=True) * (1 - c_)
        N2 /= np.maximum(np.linalg.norm(N2, axis=1, keepdims=True), 1e-9)
    elif bent.any():
        Ng = welded_normals(P2, T)
        wb = np.clip(mv_ / SEAM_NORMAL_MOVE, 0, 1)[:, None] * bent[:, None]
        N2 = N2 * (1 - wb) + Ng * wb
        N2 /= np.maximum(np.linalg.norm(N2, axis=1, keepdims=True), 1e-9)
    if welded and SEAM_NORMAL_BAND > 0:
        from scipy.spatial import cKDTree
        ring_v = np.array(sorted(welded))
        dr, qr = cKDTree(P2[ring_v]).query(P2)
        h = np.clip(dr / SEAM_NORMAL_BAND, 0, 1)
        h = (h * h * (3 - 2 * h))[:, None]
        blend = (dr < SEAM_NORMAL_BAND) & (dr > 1e-4)
        Nr = N2[ring_v][qr]
        N2[blend] = Nr[blend] * (1 - h[blend]) + N2[blend] * h[blend]
        N2 /= np.maximum(np.linalg.norm(N2, axis=1, keepdims=True), 1e-9)
    edge_pts = open_edge_points(P2, T, outer)
    on_seam = (I2 != I).any(1) | (W2 != Wt).any(1)
    I2, W2, nb = nlpp_edge_weights(girl, P2, I2, W2, edge_pts, keep=on_seam)
    log('  mask edge band: %d vertices take NLPP\'s neck / head weights' % nb)
    for k, m in enumerate(skin):
        sl = slice(offs[k], offs[k + 1])
        m['pos'], m['ids'], m['ws'], m['nrm'] = P2[sl], I2[sl], W2[sl], N2[sl]
    neck = girl_every_neck(girl)
    out.append(nlpp_filler(girl, P2, T, log, edge_pts=edge_pts, nape=girl_nape_skin(girl), neck=neck))
    if BRIDGE_GAP is not None:
        br = seam_bridge(girl, P2, T, I2, W2, outer, out[-1])
        if br is not None:
            out.append(br)
            log('  seam bridge: %d triangles from the mask edge to the filler where it stood off' % len(br['subs'][0][0]))
    if NECK_MESH and neck is not None:
        nm = every_neck_mesh(girl, neck, out[-1])
        if nm is not None:
            out.append(nm)
            log('  EVERY neck: %d triangles above NLPP\'s neck ring' % len(nm['subs'][0][0]))
    if BROW_SHADOW_STRIP:
        bs = brow_shadow_mesh(girl, out, log)
        if bs is not None:
            out.append(bs)
    return out


def seam_bridge(girl, P, T, I, W, loop, filler):
    from scipy.spatial import cKDTree
    my = landmarks_nlpp(girl)['mouth'][:, 1].mean()
    fT = filler['subs'][0][0]
    fp, fn_, _, _ = __import__('every_outfit').surface_samples(
        [(filler['pos'], fT, vertex_normals(filler['pos'], fT), np.zeros((len(filler['pos']), 4), int),
          np.zeros((len(filler['pos']), 4)))], step=0.05, weights=False)
    kd = cKDTree(fp)
    kv = cKDTree(filler['pos'])
    _, gid = np.unique(np.round(P / 1e-3).astype(np.int64), axis=0, return_inverse=True)
    gid = gid.ravel()
    E = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    Eg = np.sort(gid[E], axis=1)
    _, inv_, cnt_ = np.unique(Eg, axis=0, return_inverse=True, return_counts=True)
    open_e = E[cnt_[inv_.ravel()] == 1]
    lowv = P[:, 1] < my + 1.0
    d, q = kd.query(P)
    sel = lowv[open_e].all(1) & ((d[open_e[:, 0]] > BRIDGE_GAP) | (d[open_e[:, 1]] > BRIDGE_GAP))
    pos, nrm, ids, ws, tris = [], [], [], [], []
    vid = {}

    def corner(v):
        g_ = gid[v]
        if g_ not in vid:
            tgt = fp[q[v]] - fn_[q[v]] * BRIDGE_IN
            _, j_ = kv.query(tgt)
            base = len(pos)
            pos.extend([P[v], tgt])
            nrm.extend([filler['nrm'][j_], filler['nrm'][j_]])
            ids.extend([I[v], filler['ids'][j_]])
            ws.extend([W[v], filler['ws'][j_]])
            vid[g_] = (base, base + 1)
        return vid[g_]
    for a_v, b_v in open_e[sel]:
        a, a_ = corner(a_v)
        b, b_ = corner(b_v)
        tris += [(a, b, b_), (a, b_, a_)]
    if not tris:
        return None
    pos, tris = np.array(pos), np.array(tris)
    nrm = np.array(nrm)
    fnr = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    flip = (fnr * nrm[tris[:, 0]]).sum(1) < 0
    tris[flip] = tris[flip][:, [0, 2, 1]]
    return dict(name='seam_bridge', pos=pos, nrm=nrm, uv=np.tile(FILLER_UV, (len(pos), 1)),
                ids=np.array(ids), ws=np.array(ws), subs=[(tris, 'filler')])


def every_neck_mesh(girl, neck, filler):
    import every_outfit as eo
    from scipy.spatial import cKDTree
    P, T = neck
    ring = eo.face_neck_seam(girl)[0]
    rc = ring.mean(0)
    ra = np.arctan2(ring[:, 0] - rc[0], ring[:, 2] - rc[2])
    o = np.argsort(ra)
    ra, ry = ra[o], ring[o, 1]
    ra_ = np.r_[ra - 2 * np.pi, ra, ra + 2 * np.pi]
    ry_ = np.r_[ry, ry, ry]
    a = np.arctan2(P[:, 0] - rc[0], P[:, 2] - rc[2])
    above = P[:, 1] > np.interp(a, ra_, ry_) + NECK_CLIP
    T = T[above[T].all(1)]
    if not len(T):
        return None
    used, inv = np.unique(T.ravel(), return_inverse=True)
    pos = P[used]
    tris = inv.reshape(-1, 3)
    nrm = welded_normals(pos, tris)
    if ((pos - pos.mean(0)) * nrm)[:, [0, 2]].sum(1).mean() < 0:
        nrm, tris = -nrm, tris[:, [0, 2, 1]]
    _, qf = cKDTree(filler['pos']).query(pos)
    return dict(name='every_neck', pos=pos, nrm=nrm, uv=np.tile(FILLER_UV, (len(pos), 1)),
                ids=filler['ids'][qf].copy(), ws=filler['ws'][qf].copy(), subs=[(tris, 'filler')])


SEAM_WELD_REACH = 0.0
BRIDGE_GAP = 0.0
BRIDGE_IN = 0.03
HOLE_MOUTH_BELOW = 0.8
SEAM_WELD_FALLOFF = 2.0
SEAM_FALLOFF = 3.5
SEAM_NORMAL_MOVE = 0.3
SEAM_NORMAL_ROTATE = True
SEAM_NORMAL_BAND = 0.0
NAPE_REACH = 3.0
FILLER_SUBDIV = 0
FILLER_SUBDIV_BAND = 3.0
FILLER_RELAX = 8
FILLER_SMOOTH_NORMALS = True
NAPE_BEHIND = 0.05
NECK_REACH = 0.0
NECK_EDGE = 0.8
NECK_TAPER = 1.5
NECK_MESH = False
NECK_CLIP = 0.4
NECK_SUBDIV = 0
EVERY_UNIFORM = {'r': 'vr_01_004_prefab', 'm': 'vm_01_000_prefab', 'n': 'vn_01_000_prefab'}
EAR_X = 8.0
EDGE_BEHIND = 0.07
EDGE_BAND = 1.0


def jaw_underside(girl, P, T):
    """0..1 per mask vertex: the underside of the jaw and chin - facing down (normal y <= -0.4 full, level 0) and at least 1.5 cm below the mouth (full from 2.5 cm; the lips' inner surfaces also face down)."""
    N = welded_normals(P, T)
    down = np.clip(-N[:, 1] / 0.4, 0, 1)
    my = landmarks_nlpp(girl)['mouth'][:, 1].mean()
    low = np.clip((my - 1.5 - P[:, 1]) / 1.0, 0, 1)
    w = down * low
    return w * w * (3 - 2 * w)


def welded_normals(P, T, tol=1e-3):
    """area-weighted vertex normals with the copies of a position (UV seams) sharing one."""
    key = np.round(P / tol).astype(np.int64)
    _, grp = np.unique(key, axis=0, return_inverse=True)
    grp = grp.ravel()
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    acc = np.zeros((grp.max() + 1, 3))
    for c in range(3):
        np.add.at(acc, grp[T[:, c]], fn)
    N = acc[grp]
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)


def subdivide_marked(pos, tris, uv, ids, w, vn, mark, fixed):
    """split the edges of the marked triangles at their midpoints (never an edge between two `fixed` vertices)."""
    edge_mid = {}
    P, U, I, Wt, N, F = [list(a) for a in (pos, uv, ids, w, vn, fixed)]

    def mid(a, b):
        key = (min(a, b), max(a, b))
        if key in edge_mid:
            return edge_mid[key]
        D = {}
        for j in range(4):
            for v in (a, b):
                if w[v][j] > 0:
                    D[int(ids[v][j])] = D.get(int(ids[v][j]), 0.0) + 0.5 * float(w[v][j])
        top = sorted(D.items(), key=lambda kv: -kv[1])[:4]
        s_ = sum(x for _, x in top) or 1.0
        ii = np.zeros(4, ids.dtype)
        ww = np.zeros(4, float)
        for j, (b_, x) in enumerate(top):
            ii[j], ww[j] = b_, x / s_
        n_ = (vn[a] + vn[b]) / 2
        P.append((pos[a] + pos[b]) / 2)
        U.append((uv[a] + uv[b]) / 2)
        I.append(ii)
        Wt.append(ww)
        N.append(n_ / max(np.linalg.norm(n_), 1e-9))
        F.append(False)
        edge_mid[key] = len(P) - 1
        return edge_mid[key]
    _, gid = np.unique(np.round(pos / 1e-3).astype(np.int64), axis=0, return_inverse=True)
    gid = gid.ravel()
    gk = lambda x, y: (min(gid[x], gid[y]), max(gid[x], gid[y]))
    split = set()
    for t, m in zip(tris, mark):
        if m:
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                if not (fixed[a] and fixed[b]):
                    split.add(gk(a, b))
    out = []
    for t in tris:
        a, b, c = (int(x) for x in t)
        s = [gk(x, y) in split for x, y in ((a, b), (b, c), (c, a))]
        n = sum(s)
        if n == 0:
            out.append((a, b, c))
            continue
        while not s[0] or (n == 2 and not s[1]):
            a, b, c = b, c, a
            s = s[1:] + s[:1]
        if n == 1:
            m0 = mid(a, b)
            out += [(a, m0, c), (m0, b, c)]
        elif n == 2:
            m0, m1 = mid(a, b), mid(b, c)
            out += [(a, m0, c), (m0, b, m1), (m0, m1, c)]
        else:
            m0, m1, m2 = mid(a, b), mid(b, c), mid(c, a)
            out += [(a, m0, m2), (m0, b, m1), (m2, m1, c), (m0, m1, m2)]
    return (np.array(P), np.array(out, int), np.array(U), np.array(I), np.array(Wt), np.array(N),
            np.array(F, bool))


def girl_every_neck(girl):
    """EVERY's neck skin (the `_02_999_` part of her EVERY uniform, from 3 cm under NLPP's neck ring up), placed on NLPP's head -> (pos, tris) or None."""
    import every_outfit as eo
    try:
        e = eo.load_every(EVERY_UNIFORM[girl])
    except Exception:
        return None
    s_, t_, _ = fit_similarity(every_meshes(load_every(girl)), girl)
    ring_y = eo.face_neck_seam(girl)[0][:, 1].min()
    P_, T_, base = [], [], 0
    for m in e['meshes']:
        pos = np.asarray(m['pos'], float) * FLIP * 100 * s_ + t_
        for idx, mat in m['subs']:
            if '_02_999_' not in mat:
                continue
            tris = np.asarray(idx, int).reshape(-1, 3)[:, [0, 2, 1]]
            tris = tris[(pos[tris][:, :, 1] > ring_y - 3.0).all(1)]
            used, inv = np.unique(tris.ravel(), return_inverse=True)
            P_.append(pos[used])
            T_.append(inv.reshape(-1, 3) + base)
            base += len(used)
    if not P_:
        return None
    return np.vstack(P_), np.vstack(T_)


def girl_nape_skin(girl):
    """EVERY's nape skin of the girl (the hair prefabs' `_02_999_` meshes: the head surface behind the ears that the face mask leaves open), the most common version over her styles, placed on NLPP's head -> (pos, tris) or None."""
    import collections
    d = load_every(girl)
    s_, t_, _ = fit_similarity(every_meshes(d), girl)
    found = collections.defaultdict(list)
    for w, e in sorted(load_hairs(girl).items()):
        for me in every_style_meshes(e, s_, t_) if 'meshes' in e else []:
            for tris, mat in me['subs']:
                if '_02_999_' in mat and len(tris):
                    used, inv = np.unique(tris.ravel(), return_inverse=True)
                    found[len(used)].append((me['pos'][used], inv.reshape(-1, 3)))
    if not found:
        return None
    return max(found.values(), key=len)[0]


def open_edge_points(P, T, loop, step=0.15):
    """points every `step` cm along the open edges of (P, T) whose ends are both on the boundary loop `loop` (UV-seam copies welded)."""
    key = np.round(P / 1e-3).astype(np.int64)
    _, grp = np.unique(key, axis=0, return_inverse=True)
    grp = grp.ravel()
    rep = np.full(grp.max() + 1, -1)
    rep[grp[::-1]] = np.arange(len(grp))[::-1]
    e = np.sort(grp[np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])], axis=1)
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    on = np.zeros(len(rep), bool)
    on[grp[loop]] = True
    be = ue[(cnt == 1) & on[ue[:, 0]] & on[ue[:, 1]]]
    pts = []
    for a, b in be:
        pa, pb = P[rep[a]], P[rep[b]]
        n = max(1, int(np.ceil(np.linalg.norm(pb - pa) / step)))
        pts.append(pa + np.linspace(0, 1, n + 1)[:, None] * (pb - pa))
    return np.vstack(pts)


def nlpp_head_neck_surface(girl, step=0.3):
    """NLPP's face part skin / forehead surface samples with its weights reduced to head / neck (the filler's weights) -> (pts, nrm, W (n, 2) [head, neck])."""
    import every_outfit as eo
    part = nlpp_face(girl)
    tr = part.triangles()
    surfs = []
    for k in (face_mesh(part, 'skin'), face_mesh(part, 'forehead')):
        pos, tris, uv, ids, w, mat = tr[k]
        surfs.append((pos, tris, part.meshes[k].verts['nrm'].astype(float), ids, w))
    pts, nrm, D, bones = eo.surface_samples(surfs, step=step)
    W = np.zeros((len(pts), 2))
    for j, b in enumerate((HEAD, NECK)):
        if b in bones:
            W[:, j] = D[:, bones.index(b)]
    tot = W.sum(1)
    W[tot <= 1e-6] = (1.0, 0.0)
    W /= W.sum(1, keepdims=True)
    return pts, nrm, W


def nlpp_edge_weights(girl, P, I, Wt, edge_pts, band=2.5, reach=3.0, keep=None):
    from scipy.spatial import cKDTree
    pts, _, SW = nlpp_head_neck_surface(girl)
    de, _ = cKDTree(edge_pts).query(P)
    ds, qi = cKDTree(pts).query(P)
    hn = (np.isin(I, [HEAD, NECK]) | (Wt <= 0)).all(1)
    sel = hn & (de < band) & (ds < reach)
    if keep is not None:
        sel &= ~keep
    f = np.clip(1 - de / band, 0, 1)
    f = f * f * (3 - 2 * f)
    own = np.zeros((len(P), 2))
    for j, b in enumerate((HEAD, NECK)):
        own[:, j] = (Wt * (I == b)).sum(1)
    new = f[:, None] * SW[qi] + (1 - f[:, None]) * own
    I2, W2 = I.copy(), Wt.copy()
    I2[sel] = 0
    I2[sel, 0], I2[sel, 1] = HEAD, NECK
    W2[sel] = 0
    W2[sel, :2] = new[sel] / new[sel].sum(1, keepdims=True)
    return I2, W2, int(sel.sum())


def snap_to_seam(P, T, I, Wt, edge, seam, reach=None, falloff=None, log=print, under=None, under_falloff=SEAM_FALLOFF):
    """vertices of the open edge `edge` within `reach` cm of NLPP's neck seam polyline are welded onto the seam's own vertices (each to the nearest one, with its weights {32, 33}), like NLPP's face part meets a top's neck ring."""
    import every_outfit as eo
    from scipy.spatial import cKDTree
    reach = SEAM_WELD_REACH if reach is None else reach
    falloff = SEAM_WELD_FALLOFF if falloff is None else falloff
    sp_, sn, si, sw = seam[0], seam[1], seam[2], seam[3]
    n = len(sp_)
    tgt = {}
    for v in edge:
        best = (1e9, None, None)
        for j in range(n):
            a, b = sp_[j], sp_[(j + 1) % n]
            u = np.clip(np.dot(P[v] - a, b - a) / max(np.dot(b - a, b - a), 1e-9), 0, 1)
            q = a + u * (b - a)
            dd = np.linalg.norm(P[v] - q)
            if dd < best[0]:
                best = (dd, q, j)
        if best[0] < reach:
            k = int(np.argmin(np.linalg.norm(sp_ - P[v], axis=1)))
            tgt[v] = (best[0], sp_[k], k)
    out = P.copy()
    I2, W2 = I.copy(), Wt.copy()
    if not tgt:
        return out, I2, W2, (0, 0.0), {}
    hit = sorted({t[2] for t in tgt.values()})
    gaps = [b_ - a_ for a_, b_ in zip(hit, hit[1:] + [hit[0] + n])]
    skipped = sum(g - 1 for g in sorted(gaps)[:-1])
    if skipped:
        log('  WARNING: the welded mask edge skips %d seam vertices (mask edge sparser than the seam)' % skipped)
    vs = np.array(sorted(tgt))
    move = np.array([tgt[v][1] - P[v] for v in vs])
    tr = cKDTree(P[vs])
    dist, near = tr.query(P)
    f = np.clip(1 - dist / falloff, 0, 1)
    f = f * f * (3 - 2 * f)
    if under is not None:
        fl = np.clip(1 - dist / under_falloff, 0, 1)
        fl = fl * fl * (3 - 2 * fl)
        f = np.maximum(f, fl * under)
    used = np.unique(T.ravel())
    keep = np.zeros(len(P), bool)
    keep[used] = True
    f[~keep] = 0
    out += f[:, None] * move[near]
    for v in vs:
        out[v] = tgt[v][1]
        I2[v], W2[v] = si[tgt[v][2]], sw[tgt[v][2]]
    return out, I2, W2, (len(vs), float(np.linalg.norm(move, axis=1).max())), {v: tgt[v][2] for v in vs}


def vertex_normals(pos, tris):
    fn = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    vn = np.zeros_like(pos)
    for c in range(3):
        np.add.at(vn, tris[:, c], fn)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)


EAR_VIEWS = (0.0, 0.7, -0.7)


def ear_lateral_push(pos, tris, mask_pos, mask_tris, behind, passes=3):
    nodrop = np.zeros(len(tris), bool)
    if EAR_X is None or not len(tris):
        return pos, 0, nodrop
    side_ = np.abs(mask_pos[mask_tris][..., 0] - HEAD_CENTRE[0]) > EAR_X - 2.0
    tp_all = mask_pos[mask_tris[side_.any(1)]]
    if not len(tp_all):
        return pos, 0, nodrop
    pos = pos.copy()
    n_ = 7
    bary = np.array([(i, j, n_ - i - j) for i in range(n_ + 1) for j in range(n_ + 1 - i)], float) / n_
    moved = 0
    for sgn in (1.0, -1.0):
        tp = tp_all[((tp_all[..., 0] - HEAD_CENTRE[0]) * sgn > 0).any(1)]
        for ang in EAR_VIEWS:
            d = np.array([sgn * np.cos(ang), 0.0, -np.sin(ang)])
            u = np.cross(d, [0.0, 1.0, 0.0])
            u /= np.linalg.norm(u)
            v = np.cross(d, u)
            fn_ = np.cross(tp[:, 1] - tp[:, 0], tp[:, 2] - tp[:, 0])
            tv = tp[fn_ @ d > 0]
            A, B, C = (tv[:, k] @ np.stack([u, v], 1) for k in range(3))
            dA, dB, dC = (tv[:, k] @ d for k in range(3))
            det = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
            ok = np.abs(det) > 1e-9
            A, B, C, dA, dB, dC, det = A[ok], B[ok], C[ok], dA[ok], dB[ok], dC[ok], det[ok]
            for _ in range(passes):
                tc = pos[tris]
                near_t = np.nonzero(((tc[..., 0] - HEAD_CENTRE[0]) * sgn > EAR_X - 2.0).any(1))[0]
                hit_any = False
                for ti in near_t:
                    out_ = 0.0
                    for q in bary @ pos[tris[ti]]:
                        q2, qd = np.array([q @ u, q @ v]), q @ d
                        l0 = ((B[:, 1] - C[:, 1]) * (q2[0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (q2[1] - C[:, 1])) / det
                        l1 = ((C[:, 1] - A[:, 1]) * (q2[0] - C[:, 0]) + (A[:, 0] - C[:, 0]) * (q2[1] - C[:, 1])) / det
                        l2 = 1 - l0 - l1
                        ins = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
                        if not ins.any():
                            continue
                        rel = (l0 * dA + l1 * dB + l2 * dC)[ins] - qd
                        if rel.max() < behind - 1e-3:
                            out_ = max(out_, behind - rel.max())
                    if out_ > 0:
                        pos[tris[ti]] -= d * out_
                        moved += 3
                        hit_any = True
                if not hit_any:
                    break
    return pos, moved, nodrop


def nlpp_filler(girl, mask_pos, mask_tris, log=print, near=1.5, outside=1.5, behind=0.25, holes=2.5,
                edge_pts=None, overlap=1.0, nape=None, neck=None):
    import every_outfit as eo
    from scipy.spatial import cKDTree
    part = nlpp_face(girl)
    tr = part.triangles()
    mn = vertex_normals(mask_pos, mask_tris)
    pts, nrm, _, _ = eo.surface_samples([(mask_pos, mask_tris, mn, np.zeros((len(mask_pos), 4), int),
                                          np.zeros((len(mask_pos), 4)))], step=0.3, weights=False)
    kd = cKDTree(pts)
    ring = eo.face_neck_seam(girl)[0]
    ekd = cKDTree(edge_pts) if edge_pts is not None and len(edge_pts) else None
    edist = ekd.query(pts)[0] if ekd is not None else None
    if nape is not None:
        nn_ = vertex_normals(nape[0], nape[1])
        if ((nape[0] - HEAD_CENTRE) * nn_).sum(1).mean() < 0:
            nn_ = -nn_
        npts, nnrm, _, _ = eo.surface_samples([(nape[0], nape[1], nn_, np.zeros((len(nape[0]), 4), int),
                                                np.zeros((len(nape[0]), 4)))], step=0.3, weights=False)
        nkd = cKDTree(npts)
    if neck is not None:
        kn_ = welded_normals(neck[0], neck[1])
        axis_c = neck[0].mean(0)
        if ((neck[0] - axis_c) * kn_)[:, [0, 2]].sum(1).mean() < 0:
            kn_ = -kn_
        kpts, knrm, _, _ = eo.surface_samples([(neck[0], neck[1], kn_, np.zeros((len(neck[0]), 4), int),
                                                np.zeros((len(neck[0]), 4)))], step=0.25, weights=False)
        kkd = cKDTree(kpts)
        kloops = eo.boundary_loops(neck[0], neck[1])
        kb = np.vstack([neck[0][L] for L in kloops]) if kloops else neck[0][:1] + 1e6
        kedge = cKDTree(kb).query(kpts)[0]
    nape_pushed = neck_shaped = 0
    lm = landmarks_nlpp(girl)
    centres = np.array([lm[k].mean(0) for k in ('eyeL', 'eyeR', 'mouth')])
    P_, N_, UV_, I_, W_, T_ = [], [], [], [], [], []
    base = 0
    pushed = 0
    for k in (face_mesh(part, 'skin'), face_mesh(part, 'forehead')):
        pos, tris, uv, ids, w, mat = tr[k]
        pos = pos.copy()
        vn = part.meshes[k].verts['nrm'].astype(float)
        if ekd is not None and FILLER_SUBDIV:
            ring_k = cKDTree(ring).query(pos)[0] <= 1e-3
            other = [tr[j][0] for j in (face_mesh(part, 'skin'), face_mesh(part, 'forehead')) if j != k]
            for op in other:
                ring_k |= cKDTree(op).query(pos)[0] <= 1e-3
            for _ in range(FILLER_SUBDIV):
                cen = pos[tris].mean(1)
                dc, qc = kd.query(cen)
                mark = (ekd.query(cen)[0] < FILLER_SUBDIV_BAND) & (cen[:, 1] > ring[:, 1].min() - 0.5) & (dc < near + 1.0)
                pos, tris, uv, ids, w, vn, ring_k = subdivide_marked(pos, tris, uv, ids, w, vn, mark, ring_k)
        if neck is not None and NECK_SUBDIV:
            ring_k = cKDTree(ring).query(pos)[0] <= 1e-3
            for _ in range(NECK_SUBDIV):
                cen = pos[tris].mean(1)
                mark = (kkd.query(cen)[0] < NECK_REACH) & (cen[:, 1] > ring[:, 1].min() - 0.5)
                pos, tris, uv, ids, w, vn, ring_k = subdivide_marked(pos, tris, uv, ids, w, vn, mark, ring_k)
        d, qi = kd.query(pos)
        sgn = ((pos - pts[qi]) * nrm[qi]).sum(1)
        under = (d < near) & (sgn < outside)
        pushable = under
        if ekd is not None:
            side = np.linalg.norm(pos - pts[qi] - sgn[:, None] * nrm[qi], axis=1)
            inside = (edist[qi] > 0.3) | (side < 0.3)
            pushable = under & inside
            under = under & (edist[qi] > overlap)
        on_ring = cKDTree(ring).query(pos)[0] <= 1e-3
        pushable = pushable & ~on_ring
        c = pos[tris].mean(1)
        dc_ = np.linalg.norm(c[:, None] - centres[None], axis=2)
        dc_[:, 2] = np.where(c[:, 1] > centres[2, 1] - HOLE_MOUTH_BELOW, dc_[:, 2], np.inf)
        in_hole = dc_.min(1) < holes
        keep = ~under[tris].all(1) & ~in_hole
        t = tris[keep]
        used, inv = np.unique(t.ravel(), return_inverse=True)
        depth = np.full(len(pos), behind)
        if ekd is not None and EDGE_BEHIND is not None:
            de_ = ekd.query(pos)[0]
            f_ = np.clip(de_ / EDGE_BAND, 0, 1)
            depth = EDGE_BEHIND + (behind - EDGE_BEHIND) * f_ * f_ * (3 - 2 * f_)
        mv = used[pushable[used] & (sgn[used] > -depth[used])]
        pos[mv] += nrm[qi[mv]] * (-depth[mv] - sgn[mv])[:, None]
        pushed += len(mv)
        if ekd is not None and EDGE_BEHIND is not None:
            vn = vn.copy()
            g_ = np.clip(de_ / EDGE_BAND, 0, 1)
            g_ = g_ * g_ * (3 - 2 * g_)
            sel_ = np.zeros(len(pos), bool)
            sel_[used] = (d[used] < near) & (g_[used] < 1)
            vn[sel_] = nrm[qi[sel_]] * (1 - g_[sel_, None]) + vn[sel_] * g_[sel_, None]
            vn[sel_] /= np.maximum(np.linalg.norm(vn[sel_], axis=1, keepdims=True), 1e-9)
        if neck is not None:
            dk, qk = kkd.query(pos)
            sk_ = ((pos - kpts[qk]) * knrm[qk]).sum(1)
            side_ = np.linalg.norm(pos - kpts[qk] - sk_[:, None] * knrm[qk], axis=1)
            dr_ = cKDTree(ring).query(pos)[0]
            wk = np.clip(dr_ / NECK_TAPER, 0, 1)
            wk = wk * wk * (3 - 2 * wk)
            sel_k = np.zeros(len(pos), bool)
            sel_k[used] = (dk[used] < NECK_REACH) & (kedge[qk[used]] > NECK_EDGE) & (side_[used] < 0.3)                 & ~on_ring[used] & ~np.isin(used, mv)
            off_ = NAPE_BEHIND if NECK_MESH else 0.0
            pos[sel_k] -= ((sk_[sel_k] + off_) * wk[sel_k])[:, None] * knrm[qk[sel_k]]
            vn = vn.copy()
            vn[sel_k] = vn[sel_k] * (1 - wk[sel_k, None]) + knrm[qk[sel_k]] * wk[sel_k, None]
            vn[sel_k] /= np.maximum(np.linalg.norm(vn[sel_k], axis=1, keepdims=True), 1e-9)
            neck_shaped += int(sel_k.sum())
        if nape is not None:
            dn, qn = nkd.query(pos)
            sn = ((pos - npts[qn]) * nnrm[qn]).sum(1)
            nv = used[(dn[used] < NAPE_REACH) & (sn[used] > -NAPE_BEHIND) & ~on_ring[used]]
            pos[nv] += nnrm[qn[nv]] * (-NAPE_BEHIND - sn[nv])[:, None]
            nape_pushed += len(nv)
        if FILLER_RELAX:
            sub = np.zeros(len(pos), bool)
            sub[used] = True
            free = sub & ~on_ring
            ek = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
            pk = np.round(pos / 1e-3).astype(np.int64)
            _, gid = np.unique(pk, axis=0, return_inverse=True)
            gid = gid.ravel()
            eg = np.sort(gid[ek], axis=1)
            ue, cnt_e = np.unique(eg, axis=0, return_counts=True)
            bgrp = np.unique(ue[cnt_e == 1].ravel())
            free &= ~np.isin(gid, bgrp)
            nb_sum = np.zeros_like(pos)
            nb_cnt = np.zeros(len(pos))
            for a_, b_ in ((0, 1), (1, 2), (2, 0)):
                for x_, y_ in ((a_, b_), (b_, a_)):
                    np.add.at(nb_cnt, t[:, x_], 1)
            for _ in range(FILLER_RELAX):
                nb_sum[:] = 0
                for a_, b_ in ((0, 1), (1, 2), (2, 0)):
                    np.add.at(nb_sum, t[:, a_], pos[t[:, b_]])
                    np.add.at(nb_sum, t[:, b_], pos[t[:, a_]])
                avg = nb_sum / np.maximum(nb_cnt, 1)[:, None]
                pos[free] += 0.5 * (avg[free] - pos[free])
            d2, q2 = kd.query(pos)
            s2 = ((pos - pts[q2]) * nrm[q2]).sum(1)
            back = free & (d2 < near) & (s2 > -depth) & pushable
            pos[back] += nrm[q2[back]] * (-depth[back] - s2[back])[:, None]
            if nape is not None:
                dn, qn = nkd.query(pos)
                sn = ((pos - npts[qn]) * nnrm[qn]).sum(1)
                nb_ = free & (dn < NAPE_REACH) & (sn > -NAPE_BEHIND)
                pos[nb_] += nnrm[qn[nb_]] * (-NAPE_BEHIND - sn[nb_])[:, None]
        if FILLER_SMOOTH_NORMALS:
            vn = vn.copy()
            sub = np.zeros(len(pos), bool)
            sub[used] = True
            Ns = welded_normals(pos, t)
            for _ in range(2):
                acc = np.zeros_like(Ns)
                for a_, b_ in ((0, 1), (1, 2), (2, 0)):
                    np.add.at(acc, t[:, a_], Ns[t[:, b_]])
                    np.add.at(acc, t[:, b_], Ns[t[:, a_]])
                Ns = Ns + 0.5 * acc / np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-9)
                Ns /= np.maximum(np.linalg.norm(Ns, axis=1, keepdims=True), 1e-9)
            fix = on_ring | ~sub
            vn[~fix] = Ns[~fix]
        P_.append(pos[used])
        N_.append(vn[used])
        UV_.append(uv[used])
        ii, ww = ids[used].copy(), w[used].copy()
        face = np.isin(ii, FACE_RIG_BONES) & (ww > 0)
        ww[face] = 0
        ii[face] = HEAD
        hw = ww.sum(1)
        ww[hw <= 0, 0] = 1.0
        ii[hw <= 0, 0] = HEAD
        ww /= ww.sum(1, keepdims=True)
        I_.append(ii)
        W_.append(ww)
        T_.append(inv.reshape(-1, 3) + base)
        base += len(used)
    TT = np.vstack(T_)
    PP = np.vstack(P_)
    PP, ear_moved, ear_drop = ear_lateral_push(PP, TT, mask_pos, mask_tris, behind)
    TT = TT[~ear_drop]
    m = dict(name='nlpp_filler', pos=PP, nrm=np.vstack(N_), uv=np.vstack(UV_), ids=np.vstack(I_),
             ws=np.vstack(W_), subs=[(TT, 'filler')])
    log("  NLPP filler: %d corners at the ears pushed inside EVERY's surface sideways, %d triangles "
        "dropped" % (ear_moved, int(ear_drop.sum())))
    log('  NLPP filler: %d skin / scalp triangles of the face part kept, %d corners pushed under the mask, '
        '%d behind EVERY\'s nape skin, %d on EVERY\'s neck' % (len(m['subs'][0][0]), pushed, nape_pushed,
                                                              neck_shaped))
    return m


def lash_material(mats, girl='r'):
    import parts
    import toon
    import every_outfit as eo
    m = parts.Material(list(mats[2].chunks))
    head, stages = toon.parse_comb(m.chunk('COMB'))
    m.set_chunk('COMB', toon.encode_comb(head, stages[:1]))
    hdr, ents = eo.read_part_cached(476)
    ref = parts.parse_smat([d for t, n, d in ents if t == 'SMAT'][0])[0]
    m.set_chunk('STAT', ref.chunk('STAT'))
    return m


def ssdr_mots(skel, girl, rig):
    """the solved per-pose bone transforms as NLPP face-pose MOT files (one constant key per channel: translation and rotation of every bone of the group) -> {(kind, pose): bytes}."""
    import mot as motmod
    from every_mot import mat_euler
    out = {}
    info = {}
    for group, g in RIG_GROUPS.items():
        res = rig[group]
        bl = res['bones'][:-1]
        maxrot = 0.0
        for pi, p in enumerate(g['poses']):
            A, c = res['mats_ssdr'][pi]
            world = {}
            for k, b in enumerate(bl):
                i = skel.index[b]
                world[b] = (A[k] @ skel.R[i], A[k] @ skel.T[i] + c[k])
            tracks = []
            for b in bl:
                i = skel.index[b]
                par = skel.parent[i]
                pb = skel.ids[par]
                PR, PT = world.get(pb, (skel.R[par], skel.T[par]))
                Rw, Tw = world[b]
                Rl = PR.T @ Rw
                Tl = PR.T @ (Tw - PT)
                e = mat_euler(Rl, prev=tuple(skel.bones[i][3]))
                from every_mot import euler_mat
                Rd = Rl @ euler_mat(*skel.bones[i][3]).T
                maxrot = max(maxrot, float(np.arccos(np.clip((np.trace(Rd) - 1) / 2, -1, 1))))
                tracks.append((b, {8: float(Tl[0]), 7: float(Tl[1]), 6: float(Tl[2]),
                                   5: float(e[0]), 4: float(e[1]), 3: float(e[2])}))
            out[(group, p)] = motmod.build(tracks, 0).encode()
        info[group] = {'poses': len(g['poses']), 'bones': len(bl), 'max_rotation_from_rest_deg': round(math.degrees(maxrot), 1)}
    return out, info


def tex_array(im):
    return None if im is None else np.asarray(im.convert('RGBA'), float) / 255.0


def sample_tex(T, uv):
    h, w = T.shape[:2]
    x = np.clip(((uv[:, 0] % 1.0) * w).astype(int), 0, w - 1)
    y = np.clip(((1.0 - uv[:, 1] % 1.0) * h).astype(int), 0, h - 1)
    return T[y, x]


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def raster(meshes, yaw, centre, half_h, size, ss=2, pitch=0.0):
    """orthographic z-buffer: her left (+x) on screen right, the eye on +z after turning her by `yaw`."""
    Wd, Ht = size[0] * ss, size[1] * ss
    R = rot_x(pitch) @ rot_y(yaw)
    scale = Ht / (2.0 * half_h)
    mid = np.full((Ht, Wd), -1)
    nb = np.zeros((Ht, Wd, 3))
    uvb = np.zeros((Ht, Wd, 2))
    zb = np.full((Ht, Wd), -1e9)
    for mi, me in enumerate(meshes):
        P = (me['pos'] - centre) @ R.T
        Nn = me['nrm'] @ R.T
        tris = me['tris']
        if me.get('cull', True) and len(tris):
            fn = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
            tris = tris[fn[:, 2] > 0]
        sx = P[:, 0] * scale + Wd / 2
        sy = -P[:, 1] * scale + Ht / 2
        Z = P[:, 2]
        uv = me['uv']
        AT = me.get('alpha')
        for a, b, c in tris:
            xs = np.array([sx[a], sx[b], sx[c]])
            ys = np.array([sy[a], sy[b], sy[c]])
            x0, x1 = int(max(0, np.floor(xs.min()))), int(min(Wd - 1, np.ceil(xs.max())))
            y0, y1 = int(max(0, np.floor(ys.min()))), int(min(Ht - 1, np.ceil(ys.max())))
            if x1 < x0 or y1 < y0:
                continue
            det = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(det) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / det
            l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / det
            l2 = 1 - l0 - l1
            inside = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
            if not inside.any():
                continue
            z = l0 * Z[a] + l1 * Z[b] + l2 * Z[c]
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (z > sub)
            if not upd.any():
                continue
            t = l0[..., None] * uv[a] + l1[..., None] * uv[b] + l2[..., None] * uv[c]
            if AT is not None:
                al = sample_tex(AT, t[upd])[:, 3]
                ok = np.zeros_like(upd)
                ok[upd] = al > 0.5
                upd = ok
                if not upd.any():
                    continue
            sub[upd] = z[upd]
            mid[y0:y1 + 1, x0:x1 + 1][upd] = mi
            n = l0[..., None] * Nn[a] + l1[..., None] * Nn[b] + l2[..., None] * Nn[c]
            nb[y0:y1 + 1, x0:x1 + 1][upd] = n[upd]
            uvb[y0:y1 + 1, x0:x1 + 1][upd] = t[upd]
    raster.last_z = zb
    return mid, nb, uvb, R


BG = np.array([150, 156, 168]) / 255.0


def shade(meshes, gbuf, ss=2):
    from PIL import Image
    mid, nb, uvb, R = gbuf
    V = R[2]
    img = np.zeros(mid.shape + (3,))
    img[:] = BG
    for mi, me in enumerate(meshes):
        sel = mid == mi
        if not sel.any():
            continue
        N = nb[sel] @ R
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        img[sel] = np.clip(me['shade'](N, uvb[sel], V), 0, 1)
    h, w = mid.shape
    img = img.reshape(h // ss, ss, w // ss, ss, 3).mean((1, 3))
    return Image.fromarray((img * 255).astype(np.uint8))


def tev_k(m, prim, sec, texs, K):
    """toon.tev with the run-time constants given (K: 6 RGBA rows 0..1)."""
    import toon
    head, stages = toon.parse_comb(m.chunk('COMB'))
    n = len(prim)
    bi = getattr(m, 'buf_init', None)
    buf = np.zeros((n, 4))
    nxt = np.tile(bi, (n, 1)) if bi is not None else buf.copy()
    prev = np.zeros((n, 4))
    hw = [stages[i + 1].cbuf if i + 1 < len(stages) else 0 for i in range(len(stages))]

    def src(s, k):
        if s == 0:
            return np.ones((n, 4))
        if s == 1:
            return prim
        if s == 2:
            return sec
        if 3 <= s <= 5:
            t = texs[s - 3] if s - 3 < len(texs) else None
            return t if t is not None else np.ones((n, 4))
        if s == 0xD:
            return buf
        if s == 0xE:
            return np.tile(K[k], (n, 1))
        return prev

    def cop(v, o):
        base = {0: v[:, :3], 2: np.repeat(v[:, 3:4], 3, 1), 4: np.repeat(v[:, 0:1], 3, 1),
                8: np.repeat(v[:, 1:2], 3, 1), 0xc: np.repeat(v[:, 2:3], 3, 1)}[o & ~1]
        return 1 - base if o & 1 else base

    def aop(v, o):
        base = v[:, [3, 0, 1, 2][(o >> 1) & 3]]
        return 1 - base if o & 1 else base

    def comb(op, a, b, c):
        return {0: lambda: a, 1: lambda: a * b, 2: lambda: a + b, 3: lambda: a + b - 0.5,
                4: lambda: a * c + b * (1 - c), 5: lambda: a - b,
                8: lambda: a * b + c, 9: lambda: (a + b) * c}.get(op, lambda: a)()

    for i, s in enumerate(stages):
        cs = [cop(src(s.csrc[k], s.konst), s.copnd[k]) for k in range(3)]
        rgb = np.clip(comb(s.cop, cs[0], cs[1], cs[2]) * (1 << s.cscale), 0, 1)
        a_s = [aop(src(s.asrc[k], s.konst), s.aopnd[k]) for k in range(3)]
        al = np.clip(comb(s.aop, a_s[0], a_s[1], a_s[2]) * (1 << s.ascale), 0, 1)
        out = np.concatenate([rgb, al[:, None]], 1)
        buf = nxt.copy()
        if hw[i]:
            nxt = out.copy()
        prev = out
    return prev


RENDER_HAIR_RULES = True


def hair_rule_for(k1, k0):
    """the hair rule (dark, mid, light) for a K1 / K0 pair, as the plugin matches it (first match, keyed rules first) or None."""
    for r1, key, d_, m_, l_ in hair_colour_rules_cached():
        if tuple(r1) == tuple(k1) and (key is None or tuple(key) == tuple(k0)):
            return d_, m_, l_
    return None


_hair_rules = []


def hair_colour_rules_cached():
    if not _hair_rules:
        _hair_rules.extend(hair_colour_rules())
    return _hair_rules


def hair_rule_material(m, K):
    """NLPP's hair material as the plugin rewrites it under a hair rule (render.cpp ApplyHairRules): stage 0 = t0 x (mid - dark), stage 1 = t1.g x (light - mid) + prev, stage 2 = (prev + buffer (= dark)) x P, stage 3 reads t1.r for the specular."""
    import parts
    import toon
    k1 = tuple(int(round(x * 255)) for x in K[1][:3])
    k0 = tuple(int(round(x * 255)) for x in K[0][:3])
    om = [r for r in hair_ombre_rules() if tuple(r[1]) == k1]
    if om:
        cid, sent, d_, m_, l_, delta, fid, frgb = om[0]
        d_, m_, l_, dl = (np.array(c, float) / 255 for c in (d_, m_, l_, delta))
        m2 = parts.Material(list(m.chunks))
        head, stg = toon.parse_comb(m2.chunk('COMB'))
        s0, s1, sP, sS = stg[0].copy(), stg[1].copy(), stg[2].copy(), stg[3].copy()
        s0.cop, s0.cscale, s0.csrc, s0.copnd, s0.konst = 1, 0, [3, 14, 15], [0, 0, 0], 4
        s1.cop, s1.cscale, s1.csrc, s1.copnd, s1.konst = 8, 0, [4, 14, 15], [8, 0, 0], 5
        s2 = sP.copy()
        s2.cop, s2.cscale, s2.csrc, s2.copnd, s2.konst = 8, 0, [4, 14, 15], [0xc, 0, 0], 3
        s2.asrc, s2.aopnd, s2.aop = [15, 15, 15], [0, 0, 0], 0
        sP.cop, sP.csrc, sP.copnd = 9, [15, 13, 1], [0, 0, 0]
        sS.copnd = [4] + list(sS.copnd[1:])
        m2.set_chunk('COMB', toon.encode_comb(head, [s0, s1, s2, sP, sS]))
        m2.buf_init = np.concatenate([d_, [1.0]])
        K = [k.copy() for k in K]
        K[3] = np.concatenate([dl, [1.0]])
        K[4] = np.concatenate([np.clip(m_ - d_, 0, 1), [1.0]])
        K[5] = np.concatenate([np.clip(l_ - m_, 0, 1), [1.0]])
        return m2, K
    rule = hair_rule_for(k1, k0)
    if rule is None:
        return m, K
    d_, m_, l_ = (np.array(c, float) / 255 for c in rule)
    m2 = parts.Material(list(m.chunks))
    head, stg = toon.parse_comb(m2.chunk('COMB'))
    stg[0].cop, stg[0].cscale, stg[0].csrc, stg[0].copnd, stg[0].konst = 1, 0, [3, 14, 15], [0, 0, 0], 4
    stg[1].cop, stg[1].cscale, stg[1].csrc, stg[1].copnd, stg[1].konst = 8, 0, [4, 14, 15], [8, 0, 0], 5
    stg[2].cop, stg[2].csrc, stg[2].copnd = 9, [15, 13, 1], [0, 0, 0]
    stg[3].copnd = [4] + list(stg[3].copnd[1:])
    m2.set_chunk('COMB', toon.encode_comb(head, stg))
    m2.buf_init = np.concatenate([d_, [1.0]])
    K = [k.copy() for k in K]
    K[4] = np.concatenate([np.clip(m_ - d_, 0, 1), [1.0]])
    K[5] = np.concatenate([np.clip(l_ - m_, 0, 1), [1.0]])
    return m2, K


def look(girl):
    gi = {'m': '0', 'r': '1', 'n': '2'}[girl]
    return json.load(open(os.path.join(ROOT, 'tools', 'editor', 'preview3d', 'look.json'), encoding='utf-8'))['girls'][gi]


RENDER_K0_RULES = False


def consts_for(m, girl, kind, cheek):
    """MATC constants with what the game writes at run time (look.json): const0 = the girl's tint, const1 = hair colour, const2 alpha = blush on the cheek material."""
    import smat
    col = smat.colours(m.chunk('MATC'))
    K = [np.array(col['const%d' % k], float) / 255 for k in range(6)]
    lk = look(girl)
    K[1] = np.array(list(lk['hairColour']) + [255], float) / 255
    K[0] = np.array(list(lk['faceK0']) + [255], float) / 255
    if RENDER_K0_RULES and girl in SKIN_K0 and tuple(lk['faceK0']) == tuple(SKIN_K0[girl][0]):
        K[0] = np.array(list(SKIN_K0[girl][1]) + [255], float) / 255
    if kind == 'face' and col['const2'][3] not in (255, 0):
        a = lk['blushAlpha'][1 if cheek else 0]
        K[2] = np.array(list(lk['blushK2']) + [a], float) / 255
    return K


class SceneLight:

    def __init__(self):
        lk = json.load(open(os.path.join(ROOT, 'tools', 'editor', 'preview3d', 'look.json'), encoding='utf-8'))['light']
        self.lights = [(np.array(l['dir'], float) / np.linalg.norm(l['dir']), np.array(l['diffuse'], float),
                        np.array(l['specular'], float), np.array(l['ambient'], float)) for l in lk['lights']]
        self.ambient = np.array(lk['sceneAmbient'], float)
        self.L = self.lights[0][0]


def fragment_lighting_multi(m, N, V, light):
    """PICA fragment lighting with several lights (citra's model): primary = sum of light diffuse x MATC diffuse x max(N.L, 0) + light ambient x MATC ambient, + MATC emission + MATC ambient x scene ambient."""
    import smat
    import toon
    d = smat.Dump(m.chunk('DUMP'))
    r = d.regs()
    cfg0, cfg1 = r.get(0x1C3, 0x80000400), r.get(0x1C4, 0x007F0000)
    absr, sel, scale = r.get(0x1D0, 0), r.get(0x1D1, 0), r.get(0x1D2, 0)
    luts = d.luts()
    col = smat.colours(m.chunk('MATC'))
    c = lambda n: np.array(col[n][:3], float) / 255
    n = len(N)
    Vv = np.tile(V, (n, 1))
    prim = np.zeros((n, 4))
    sec = np.zeros((n, 4))
    prim[:, 3] = sec[:, 3] = 1.0
    prim[:, :3] = c('emission') + c('ambient') * light.ambient
    cfg = (cfg0 >> 4) & 0xF
    sup = {'D0': cfg != 1, 'FR': cfg not in (0, 2, 4)}
    order = {'D0': 0, 'FR': 3}
    lid = {'D0': 0, 'FR': 3}
    fr = None
    for L, dif, spe, amb in light.lights:
        H = L + Vv
        H /= np.linalg.norm(H, axis=1, keepdims=True)
        dots = {0: (N * H).sum(1), 1: (Vv * H).sum(1), 2: (N * Vv).sum(1), 3: N @ L}

        def lut(name):
            k = order[name]
            inp = (sel >> 4 * k) & 7
            ab = not (absr >> (4 * k + 1)) & 1
            sc = smat.SCALES.get((scale >> 4 * k) & 7, 1.0)
            return sc * toon.lut_lookup(luts.get(lid[name], [0] * 256), dots.get(inp, dots[0]), not ab, ab)
        nl = np.maximum(N @ L, 0)
        prim[:, :3] += nl[:, None] * dif * c('diffuse') + amb * c('ambient')
        d0 = lut('D0') if not (cfg1 >> 16) & 1 and sup['D0'] else np.ones(n)
        sec[:, :3] += d0[:, None] * spe * c('spec0')
        if not (cfg1 >> 19) & 1 and sup['FR']:
            fr = lut('FR')
    if fr is not None:
        fs = (cfg0 >> 2) & 3
        if fs & 1:
            prim[:, 3] = fr
        if fs & 2:
            sec[:, 3] = fr
    return np.clip(prim, 0, 1), np.clip(sec, 0, 1)


def stat_culls(m):
    """STAT bit 2 = back-face culling."""
    return bool(m.chunk('STAT')[0] & 4)


def nlpp_shader(m, texs, K, light):
    def f(N, uv, V):
        prim, sec = fragment_lighting_multi(m, N, V, light)
        tx = [sample_tex(t, uv) if t is not None else None for t in texs]
        return tev_k(m, prim, sec, tx, K)[:, :3]
    return f


class Pose:
    """an NLPP motion frame plus face poses."""

    def __init__(self, mot_path=None, frame=0, brow=0, eye=0, mouth='a0', cheek=0, overrides=None, girl='r'):
        self.mot = open(mot_path, 'rb').read() if mot_path else None
        self.frame, self.brow, self.eye, self.mouth, self.cheek = frame, brow, eye, mouth, cheek
        self.overrides, self.girl = overrides, girl

    def locals(self, skel, face=True):
        loc = mot_locals(skel, self.mot, self.frame) if self.mot else {}
        if face:
            loc = face_locals(skel, self.brow, self.eye, self.mouth, self.girl, base=loc, overrides=self.overrides)
        return loc


def part_texture_arrays(strtab, ents, mdl, override=None):
    import parts
    out, names = [], []
    for ti in mdl['texi']:
        name = ents[ti - 1][1].replace('.texi', '').replace('Textures__', '')
        s = parts.seri_read(ents[ti - 1][2])
        w, h, mip, fmt, tex = (s.get(strtab, k) for k in ('w', 'h', 'mipmap', 'format', 'tex'))
        if override and name in override:
            out.append(tex_array(override[name]))
        else:
            im = parts.decode_tex(ents[tex - 1][2], w, h, fmt) if fmt in parts.TEXI_FORMATS else None
            out.append(tex_array(im))
        names.append(name)
    return out, names


def nlpp_part_meshes(rec, pose, girl='r', kind='cloth', tex_override=None, light=None, ents_override=None,
                     face=True):
    """render meshes of an NLPP part pack (record or (strtab, ents)), skinned to `pose`."""
    import every_outfit as eo
    import parts
    import toon
    light = light or SceneLight()
    if ents_override is not None:
        strtab, ents = ents_override
    else:
        hdr, ents = eo.read_part_cached(rec)
        strtab = hdr['strtab']
    out = []
    for mi, (ei, mdl) in enumerate(toon.pack_models(strtab, ents)):
        skel = eo.Skel(ents[mdl['bone'] - 1][2])
        meshes, table = parts.parse_smes(ents[mdl['smes'] - 1][2])
        mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
        texs, names = part_texture_arrays(strtab, ents, mdl, tex_override)
        P = skel.pose(pose.locals(skel, face))
        for mesh in meshes:
            v = mesh.verts
            ids = np.zeros((len(v), 4), int)
            tris = []
            for g in mesh.groups:
                used = np.unique(g.idx)
                pal = np.array([table[b] for b in g.boni])
                ids[used] = pal[np.minimum(v['idx'][used], len(pal) - 1)]
                tris.append(g.idx.reshape(-1, 3))
            pos, nrm = toon.skin(v['pos'].astype(float), v['nrm'].astype(float), ids, v['w'].astype(float), skel, P)
            m = mats[mesh.material]
            K = consts_for(m, girl, kind, pose.cheek)
            if kind == 'hair' and RENDER_HAIR_RULES and HAIR_GRADIENT and is_hair_tev(m):
                m, K = hair_rule_material(m, K)
            mt = [texs[t] if t < len(texs) else None for t in m.texi()]
            out.append(dict(pos=pos, nrm=nrm, uv=v['uv'].astype(float), tris=np.concatenate(tris).astype(int),
                            shade=nlpp_shader(m, mt, K, light), cull=stat_culls(m), name='%s/%d' % (rec, mesh.material),
                            alpha=mt[0] if m.chunk('STAT')[0] & 1 and mt and mt[0] is not None else None,
                            material=mesh.material, texs=mt, kind=kind, mat=m))
    return out


def every_ramp():
    r = json.load(open(os.path.join(W, 'nlpp', 'every_look', 'ramps.json')))
    return np.array(r['defaultToon']['profile'])


def every_hair_gradient(girl='r'):
    t = json.load(open(os.path.join(W, 'tables', 'GirlModelTable.json'), encoding='utf-8'))
    args = t['DefaultHaircolorInfo'][{'m': 0, 'r': 1, 'n': 2}[girl]]['args']
    return tuple(((v >> 24) & 255, (v >> 16) & 255, (v >> 8) & 255) for v in args)


def hair_gradient_of(g, girl):
    """EVERY's gradient map (_DarkColorPoint 0, _MidColorPoint 0.5, _LightColorPoint 1): grey 0..1 -> colour 0..1."""
    d0, m0, l0 = (np.array(x) / 255.0 for x in every_hair_gradient(girl))
    return np.where(g < 0.5, d0 + (m0 - d0) * (g / 0.5), m0 + (l0 - m0) * ((np.clip(g, 0.5, 1) - 0.5) / 0.5))


def every_shader(kind, tex, light, extra=None, girl='r'):
    """EVERY's fragment formula on the albedo: lerp(c*max(c, 0.5), c, ramp(N.L)) in linear colour, the face's blush, the hair's gradient map + shadow colour map + specular."""
    ramp = every_ramp()
    L = light.L

    def f(N, uv, V):
        c = sample_tex(tex, uv)[:, :3] if tex is not None else np.full((len(N), 3), 0.25)
        if kind == 'face' and extra is not None and extra.get('cheek'):
            cm = sample_tex(extra['cheek_msk'], uv)[:, 3:4] * extra['cheek']
            c = c * (1 - cm) + np.array([1.0, 0.5647, 0.6353]) * cm
        if kind == 'hair':
            c = hair_gradient_of(c[:, 0:1], girl)
            if extra is not None:
                c = c + 0.35 * sample_tex(extra['spe'], uv)[:, :3]
        nl = np.clip(N @ L, 0, 1)
        r = ramp[np.clip((nl * 255).astype(int), 0, 255)][:, None]
        cl = np.clip(c, 0, 1) ** 2.2
        sh = cl * np.maximum(cl, 0.5)
        if kind == 'hair' and extra is not None:
            sh = cl * (0.45 + 0.55 * sample_tex(extra['sdw'], uv)[:, :3])
        return (sh + (cl - sh) * r) ** (1 / 2.2)
    return f


def every_textures(girl='r'):
    from PIL import Image
    g = 'v' + girl
    ld = lambda n: tex_array(Image.open(os.path.join(CACHE, n + '.png'))) if os.path.exists(os.path.join(CACHE, n + '.png')) else None
    hn = load_every(girl)['hair_name'].replace('_prefab', '')
    t = {'face': ld(g + '_face_999_base'), 'lash': ld(g + '_lash_999_base'), 'eyeL': ld(g + '_eyeL_999_base'),
         'eyeR': ld(g + '_eyeR_999_base'), 'cheek_msk': ld(g + '_face_999_cheek_msk'),
         'hair': ld(hn + '_base_00_bsm_alp'), 'hair_alp': ld(hn + '_base_00_alp'), 'hair_sdw': ld(hn + '_base_00_sdw'),
         'hair_spe': ld(hn + '_base_00_spe'), 'skin': ld(g + '_02_999_base'), 'band': ld(hn + '_hac_band')}
    if t['band'] is None:
        hac = sorted(n for n in os.listdir(CACHE) if n.startswith(hn + '_') and '_00_hac_bsm' in n)
        t['band'] = ld(hac[0][:-4]) if hac else None
    if t['hair'] is not None and t['hair_alp'] is not None:
        a = t['hair'].copy()
        a[..., 3] = t['hair_alp'][..., 0]
        t['hair_a'] = a
    return t


def every_ref_meshes(ems, hair, tex, light, weights=None, cheek=0, head_xform=None, girl='r'):
    """EVERY's head (with blend-shape weights {mesh: {channel: w}}) and hair, EVERY shading."""
    R, t = head_xform if head_xform is not None else (np.eye(3), np.zeros(3))
    out = []
    for me in ems:
        pos = apply_shapes(me, (weights or {}).get(me['name'], {}))
        pos = pos @ R.T + t
        nrm = me['nrm'] @ R.T
        for tris, mat in me['subs']:
            if '_face_' in mat:
                sh = every_shader('face', tex['face'], light, {'cheek': cheek, 'cheek_msk': tex['cheek_msk']})
                al = None
            elif '_lash_' in mat:
                sh, al = every_shader('lash', tex['lash'], light), tex['lash']
            elif '_eyeL_' in mat or '_eyeR_' in mat:
                sh, al = every_shader('eye', tex['eyeL' if '_eyeL_' in mat else 'eyeR'], light), None
            else:
                continue
            out.append(dict(pos=pos, nrm=nrm, uv=me['uv'], tris=tris, shade=sh, alpha=al, cull=True, name=mat))
    for me in hair:
        pos = me['pos'] @ R.T + t
        nrm = me['nrm'] @ R.T
        for tris, mat in me['subs']:
            if '_hac_' in mat:
                sh, al = every_shader('band', tex.get('band'), light), None
            elif '_02_999_' in mat:
                sh, al = every_shader('skin', tex['skin'], light), None
            else:
                sh = every_shader('hair', tex['hair'], light, {'sdw': tex['hair_sdw'], 'spe': tex['hair_spe']}, girl)
                al = tex.get('hair_a')
            out.append(dict(pos=pos, nrm=nrm, uv=me['uv'], tris=tris, shade=sh, alpha=al, cull=False, name=mat))
    return out


def every_expression_weights(expr, lip=0, girl='r'):
    """EVERY's blend-shape weights of an expression, via the NLPP poses it selects (the two tables agree for types 0-63), {mesh name: {channel: w}}."""
    b, e, mouth, cheek = expression_poses(expr, lip)
    return {'mesh_eyebrow_999_00': every_pose_weights('brow', b, girl),
            'mesh_eye_999_00': every_pose_weights('eye', e, girl),
            'mesh_mouth_999_00': every_pose_weights('mouth', mouth, girl)}, cheek


BROW_GLOW_LUM = 150
STROKE_FOOTPRINT_ALPHA = 0.35


def _uv_positions(me_list, size, mat_key='_face_'):
    """3D position per texel of the face texture (size x size), from the triangles of the meshes' face-material subsets -> (pos HxWx3, covered HxW)."""
    P = np.zeros((size, size, 3))
    cov = np.zeros((size, size), bool)
    for me in me_list:
        uv, pos = me['uv'], me['pos']
        for tris, mat in me['subs']:
            if mat_key not in mat:
                continue
            for a, b, c in tris:
                xs = uv[[a, b, c], 0] * size
                ys = (1.0 - uv[[a, b, c], 1]) * size
                x0, x1 = int(max(0, np.floor(xs.min()))), int(min(size - 1, np.ceil(xs.max())))
                y0, y1 = int(max(0, np.floor(ys.min()))), int(min(size - 1, np.ceil(ys.max())))
                if x1 < x0 or y1 < y0:
                    continue
                det = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
                if abs(det) < 1e-12:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / det
                l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / det
                l2 = 1 - l0 - l1
                ins = (l0 >= -1e-3) & (l1 >= -1e-3) & (l2 >= -1e-3)
                if not ins.any():
                    continue
                p = l0[..., None] * pos[a] + l1[..., None] * pos[b] + l2[..., None] * pos[c]
                P[y0:y1 + 1, x0:x1 + 1][ins] = p[ins]
                cov[y0:y1 + 1, x0:x1 + 1][ins] = True
    return P, cov


def brow_glow_layer(girl='r'):
    from PIL import Image
    lash = np.asarray(Image.open(os.path.join(CACHE, 'v%s_lash_999_base.png' % girl)).convert('RGBA'), float) / 255.0
    glow = lash.copy()
    dark = glow[..., :3].mean(2) * 255 < BROW_GLOW_LUM
    glow_rgb = glow[~dark & (glow[..., 3] > 0.02), :3].mean(0)
    glow[dark, :3] = glow_rgb
    glow[dark, 3] = np.minimum(glow[dark, 3], STROKE_FOOTPRINT_ALPHA)
    r0, r1 = LASH_BANDS['brow'][0]
    band = np.zeros(lash.shape[:2], bool)
    band[r0 * lash.shape[0] // 256: r1 * lash.shape[0] // 256] = True
    glow[~band, 3] = 0.0
    return glow


BROW_SHADOW_STRIP = True
BROW_SHADOW_LIFT = 0.02
BROW_SHADOW_MIN_ALPHA = 0.02
BROW_SHADOW_REGION = (256, 448, 128, 64)


def brow_shadow_texture(girl='r', ems=None, size=1024):
    from PIL import Image
    from scipy.spatial import cKDTree
    from scipy.ndimage import distance_transform_edt
    if ems is None:
        ems = head_setup(girl)[1]
    base = np.asarray(Image.open(os.path.join(CACHE, 'v%s_face_999_base.png' % girl)).convert('RGB')
                      .resize((size, size), Image.LANCZOS), float) / 255.0
    face_meshes = [m for m in ems if any('_face_' in mat for _, mat in m['subs'])]
    Pf, covf = _uv_positions(face_meshes, size)
    fy, fx = np.nonzero(covf)
    kd = cKDTree(Pf[fy, fx])
    strip = next(m for m in ems if m['name'] == 'mesh_eyebrow_999_00')
    Ps, covs = _uv_positions([strip], 256, mat_key='_lash_')
    skin = np.zeros((256, 256, 3))
    sy, sx = np.nonzero(covs)
    _, q = kd.query(Ps[sy, sx])
    skin[sy, sx] = base[fy[q], fx[q]]
    if covs.any():
        _, (iy, ix) = distance_transform_edt(~covs, return_indices=True)
        skin = skin[iy, ix]
    glow = np.asarray(Image.fromarray((brow_glow_layer(girl) * 255).astype(np.uint8), 'RGBA')
                      .resize((256, 256), Image.LANCZOS), float) / 255.0
    a = glow[..., 3:4]
    out = skin * (1 - a) + glow[..., :3] * a
    r0, r1 = LASH_BANDS['brow'][0]
    band = np.concatenate([out[r0:r1], np.ones((r1 - r0, 256, 1))], 2)
    return Image.fromarray((np.clip(band, 0, 1) * 255).astype(np.uint8), 'RGBA')


def brow_shadow_mesh(girl, meshes, log=print):
    from PIL import Image
    strip = next((m for m in meshes if m['name'] == 'mesh_eyebrow_999_00'), None)
    if strip is None:
        return None
    glow = np.asarray(Image.fromarray((brow_glow_layer(girl) * 255).astype(np.uint8), 'RGBA')
                      .resize((256, 256), Image.LANCZOS), float)[..., 3] / 255.0
    tris = np.vstack([t for t, mat in strip['subs']])
    uv = strip['uv']
    pts = [uv[tris[:, k]] for k in range(3)]
    pts += [(pts[0] + pts[1] + pts[2]) / 3, (pts[0] + pts[1]) / 2, (pts[1] + pts[2]) / 2, (pts[2] + pts[0]) / 2]
    amax = np.zeros(len(tris))
    for p_ in pts:
        x = np.clip((p_[:, 0] * 256).astype(int), 0, 255)
        y = np.clip(((1 - p_[:, 1]) * 256).astype(int), 0, 255)
        amax = np.maximum(amax, glow[y, x])
    keep = amax > BROW_SHADOW_MIN_ALPHA
    if not keep.any():
        return None
    skin = [m for m in meshes if any('_face_' in mat for _, mat in m['subs'])]
    offs = np.cumsum([0] + [len(m['pos']) for m in skin])
    P = np.vstack([m['pos'] for m in skin])
    ftris = np.vstack([t + offs[k] for k, m in enumerate(skin) for t, mat in m['subs'] if '_face_' in mat])
    fn = welded_normals(P, ftris)
    A, B, C = P[ftris[:, 0]], P[ftris[:, 1]], P[ftris[:, 2]]
    front = np.cross(B - A, C - A)[:, 2] > 0
    A, B, C, ft_ = A[front], B[front], C[front], ftris[front]
    det = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
    pos = strip['pos'].copy()
    nrm = strip['nrm'].copy()
    hit = np.zeros(len(pos), bool)
    for k, (x, y, z) in enumerate(strip['pos']):
        l0 = ((B[:, 1] - C[:, 1]) * (x - C[:, 0]) + (C[:, 0] - B[:, 0]) * (y - C[:, 1])) / det
        l1 = ((C[:, 1] - A[:, 1]) * (x - C[:, 0]) + (A[:, 0] - C[:, 0]) * (y - C[:, 1])) / det
        l2 = 1 - l0 - l1
        ins = np.nonzero((l0 >= 0) & (l1 >= 0) & (l2 >= 0))[0]
        if not len(ins):
            continue
        zs = l0[ins] * A[ins, 2] + l1[ins] * B[ins, 2] + l2[ins] * C[ins, 2]
        j = ins[np.argmax(zs)]
        nn = l0[j] * fn[ft_[j, 0]] + l1[j] * fn[ft_[j, 1]] + l2[j] * fn[ft_[j, 2]]
        nn /= max(np.linalg.norm(nn), 1e-9)
        gap = z - zs.max()
        pos[k, 2] = z - min(BROW_SHADOW_LIFT, max(gap, 0.0) * 0.5)
        nrm[k] = nn
        hit[k] = True
    keep &= hit[tris].all(1)
    log('  brow shadow strip: %d of %d strip triangles, moved by %.2f cm at most' % (
        int(keep.sum()), len(tris), float(np.linalg.norm(pos[hit] - strip['pos'][hit], axis=1).max())))
    if not keep.any():
        return None
    return dict(name='brow_shadow', pos=pos, nrm=nrm, uv=uv.copy(), ids=strip['ids'].copy(),
                ws=strip['ws'].copy(), subs=[(tris[keep], 'browshadow')])


def brow_glow_bake(girl='r', ems=None, size=1024, refresh=False):
    from PIL import Image
    path = os.path.join(OUT, 'face_brow_glow_%s.png' % girl)
    base = Image.open(os.path.join(CACHE, 'v%s_face_999_base.png' % girl)).convert('RGBA').resize((size, size), Image.LANCZOS)
    if os.path.exists(path) and not refresh:
        return Image.open(path).convert('RGBA')
    if ems is None:
        ems = head_setup(girl)[1]
    face_meshes = [m for m in ems if any('_face_' in mat for _, mat in m['subs'])]
    P, cov = _uv_positions(face_meshes, size)
    glow = brow_glow_layer(girl)
    strip = next(m for m in ems if m['name'] == 'mesh_eyebrow_999_00')
    acc = np.zeros((size, size, 4))
    ys_, xs_ = np.nonzero(cov)
    Q = P[ys_, xs_]
    for tris, mat in strip['subs']:
        for a, b, c in tris:
            T = strip['pos'][[a, b, c]]
            lo, hi = T[:, :2].min(0), T[:, :2].max(0)
            sel = np.nonzero((Q[:, 0] >= lo[0]) & (Q[:, 0] <= hi[0]) & (Q[:, 1] >= lo[1]) & (Q[:, 1] <= hi[1]))[0]
            if not len(sel):
                continue
            q = Q[sel]
            det = (T[1, 1] - T[2, 1]) * (T[0, 0] - T[2, 0]) + (T[2, 0] - T[1, 0]) * (T[0, 1] - T[2, 1])
            if abs(det) < 1e-12:
                continue
            l0 = ((T[1, 1] - T[2, 1]) * (q[:, 0] - T[2, 0]) + (T[2, 0] - T[1, 0]) * (q[:, 1] - T[2, 1])) / det
            l1 = ((T[2, 1] - T[0, 1]) * (q[:, 0] - T[2, 0]) + (T[0, 0] - T[2, 0]) * (q[:, 1] - T[2, 1])) / det
            l2 = 1 - l0 - l1
            ins = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
            z = l0 * T[0, 2] + l1 * T[1, 2] + l2 * T[2, 2]
            ins &= (z - q[:, 2] > -0.05) & (z - q[:, 2] < 0.8)
            if not ins.any():
                continue
            uv = (l0[:, None] * strip['uv'][a] + l1[:, None] * strip['uv'][b] + l2[:, None] * strip['uv'][c])[ins]
            g = sample_tex(glow, uv)
            k = sel[ins]
            yy, xx = ys_[k], xs_[k]
            better = g[:, 3] > acc[yy, xx, 3]
            acc[yy[better], xx[better], :3] = g[better, :3] * g[better, 3:4]
            acc[yy[better], xx[better], 3] = g[better, 3]
    f = np.asarray(base, float) / 255.0
    f[..., :3] = f[..., :3] * (1 - acc[..., 3:4]) + acc[..., :3]
    im = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8), 'RGBA')
    im.save(path)
    return im


def offset_shadow_mask(mid, zb, is_receiver, is_caster, shift_px):
    """EVERY's offset shadow on a rendered frame (raster ids / z, larger z = nearer the eye): a receiver pixel is shadowed when the pixel `shift_px` (dx right, dy up) from it is a caster nearer the eye -> bool mask."""
    dx, dy = shift_px
    h, w = mid.shape
    ys, xs = np.nonzero(is_receiver)
    sx = np.clip(xs + dx, 0, w - 1)
    sy = np.clip(ys - dy, 0, h - 1)
    hit = is_caster[sy, sx] & (zb[sy, sx] > zb[ys, xs])
    m = np.zeros((h, w), bool)
    m[ys[hit], xs[hit]] = True
    return m


BLUSH_GAIN = 1.0
B_SIZES = {'face': (512, 512), 'eye': (256, 256), 'lash': (256, 256), 'cheek': (256, 256), 'hair': (256, 256),
           'hair_spe': (256, 256)}


def b_textures(girl='r', sizes=None, face_layers=True):
    from PIL import Image
    sizes = sizes or B_SIZES
    g = 'v' + girl
    ld = lambda n: Image.open(os.path.join(CACHE, n + '.png')).convert('RGBA')
    hn = load_every(girl)['hair_name'].replace('_prefab', '')
    face_src = brow_glow_bake(girl) if face_layers and not BROW_SHADOW_STRIP else ld(g + '_face_999_base')
    out = {'face': face_src.resize(sizes['face'], Image.LANCZOS),
           'eye': every_eye_layers(girl)[0].resize(sizes['eye'], Image.LANCZOS),
           'lash': ld(g + '_lash_999_base').resize(sizes['lash'], Image.LANCZOS),
           'lash_full': ld(g + '_lash_999_base')}
    cm = np.asarray(ld(g + '_face_999_cheek_msk'), float)[..., 3]
    if BLUSH_GAIN is None:
        cm = 0.6 * np.clip(cm / max(cm.max(), 1.0), 0, 1)
    else:
        cm = np.clip(BLUSH_GAIN * cm / 255.0, 0, 1)
    ck = np.zeros(cm.shape + (4,), np.uint8)
    ck[..., :3] = (255, 144, 162)
    ck[..., 3] = (cm * 255).astype(np.uint8)
    out['cheek'] = Image.fromarray(ck).resize(sizes['cheek'], Image.LANCZOS)
    grey = np.asarray(ld(hn + '_base_00_bsm_alp'), float)[..., 0]
    alp = np.asarray(ld(hn + '_base_00_alp'), float)[..., 0]
    lum = hair_gradient_of(grey[..., None] / 255.0, girl) @ np.array([0.299, 0.587, 0.114])
    k = 0.85 * HAIR_NLPP_MEAN / max(lum[alp > 128].mean(), 1e-6)
    la = np.zeros(grey.shape + (4,), np.uint8)
    v = np.clip(lum * k, 0, 255).astype(np.uint8)
    la[..., 0], la[..., 1], la[..., 2], la[..., 3] = v, v, v, alp.astype(np.uint8)
    out['hair'] = Image.fromarray(la).resize(sizes['hair'], Image.LANCZOS)
    out['hair_spe'] = ld(hn + '_base_00_spe').resize(sizes['hair_spe'], Image.LANCZOS)
    gain = skin_gain(girl)
    out['face'] = apply_rgb_gain(out['face'], gain)
    if BROW_SHADOW_STRIP:
        out['browshadow'] = apply_rgb_gain(brow_shadow_texture(girl), gain)
    import every_outfit as eo
    skin = eo.face_seam_colour(girl)
    out['filler'] = Image.new('RGBA', (8, 8), tuple(int(round(x)) for x in skin) + (255,))
    e_base, e_light, e_uru = every_eye_layers(girl)
    out['eye_light'] = e_light.resize((64, 64), Image.LANCZOS)
    out['eye_uru'] = e_uru.resize((64, 64), Image.LANCZOS)
    out['eye_split'], out['eye_light_split'], out['eye_uru_split'] = every_eye_layers_split(girl)
    at = Image.new('RGBA', (256, 256), tuple(int(x) for x in skin) + (255,))
    bp = os.path.join(CACHE, hn + '_hac_band.png')
    if os.path.exists(bp):
        at.paste(Image.open(bp).convert('RGBA').resize((224, 256), Image.LANCZOS), (0, 0))
    out['hair_atlas'] = at
    return out


def every_eye_layers(girl='r'):
    from PIL import Image
    g = 'v' + girl
    ld = lambda n: Image.open(os.path.join(CACHE, n + '.png')).convert('RGBA')
    from PIL import ImageChops
    wht = ld(g + '_eyeL_999_base_00_wht')
    size = wht.size
    base = ImageChops.multiply(wht.convert('RGB'), ld(g + '_eyeL_999_base_00_iri').resize(size).convert('RGB')).convert('RGBA')
    base = Image.alpha_composite(base, ld(g + '_eyeL_999_base_00_pup').resize(size))
    def hig(k):
        pth = os.path.join(CACHE, '%s_eyeL_999_base_%02d_hig.png' % (g, k))
        if not os.path.exists(pth):
            return np.zeros(size[::-1])
        a = np.asarray(Image.open(pth).convert('RGBA').resize(size, Image.LANCZOS), float) / 255
        return a[..., 3] * a[..., :3].mean(2)
    zero = np.zeros(size[::-1])
    light = np.stack([np.clip(hig(0) / 0.7, 0, 1), hig(3), zero], 2)
    uru = np.stack([zero, hig(1), hig(5)], 2)
    to = lambda a: Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), 'RGB').convert('RGBA')
    return base, to(light), to(uru)


def skin_median(a):
    a = np.asarray(a, float)[..., :3].reshape(-1, 3)
    lum = a.mean(1)
    return np.median(a[(lum > 170) & (a[:, 0] > a[:, 2])], axis=0)


def skin_gain(girl='r'):
    """per-channel gain EVERY face texture -> NLPP face texture skin median."""
    from PIL import Image
    import every_outfit as eo
    import parts
    hdr, ents = eo.read_part_cached(GIRL_FACE_REC[girl])
    import toon
    ei, mdl = toon.pack_models(hdr['strtab'], ents)[0]
    texs, names = part_texture_arrays(hdr['strtab'], ents, mdl)
    nl = [t for t, n in zip(texs, names) if n.endswith('face_01')][0] * 255
    ev = Image.open(os.path.join(CACHE, 'v%s_face_999_base.png' % girl)).convert('RGB')
    return skin_median(nl) / skin_median(ev)


def apply_rgb_gain(im, gain):
    from PIL import Image
    a = np.asarray(im.convert('RGBA'), float)
    a[..., :3] = np.clip(a[..., :3] * np.asarray(gain), 0, 255)
    return Image.fromarray(a.astype(np.uint8))


FILLER_UV = (0.875, 0.0625)
LASH_BANDS = {'brow': ((8, 124), (0, 384)), 'lash': ((142, 190), (256, 384))}


def band_uv(kind, uv):
    (r0, r1), (x0, y0) = LASH_BANDS[kind]
    rows = np.clip((1.0 - uv[:, 1]) * 256.0, r0 + 0.5, r1 - 0.5)
    u = (x0 + np.clip(uv[:, 0], 0.002, 0.998) * 256.0) / 512.0
    v = 1.0 - (y0 + rows - r0) / 512.0
    return np.stack([u, v], 1)


def lash_bands_image(lash):
    from PIL import Image
    from scipy.ndimage import maximum_filter, distance_transform_edt
    if lash.size != (256, 256):
        lash = lash.convert('RGBA').resize((256, 256), Image.LANCZOS)
    a = np.asarray(lash.convert('RGBA'), float)
    out = {}
    for kind, ((r0, r1), _) in LASH_BANDS.items():
        b = a[r0:r1].copy()
        al = b[..., 3] / 255.0
        lum = b[..., :3].mean(2)
        if kind == 'brow':
            al = np.where(lum < 150, al, 0.0)
            al = np.clip(al * 1.2, 0, 1)
        else:
            al = np.clip(maximum_filter(al, size=3) * 1.4, 0, 1)
        solid = (b[..., 3] > 128) & ((lum < 150) if kind == 'brow' else True)
        if solid.any():
            _, (iy, ix) = distance_transform_edt(~solid, return_indices=True)
            b[..., :3] = b[iy, ix, :3]
        b[..., 3] = al * 255
        out[kind] = Image.fromarray(b.astype(np.uint8), 'RGBA')
    return out


def atlas_uv(kind, uv):
    uv = np.asarray(uv, float)
    if kind == 'face':
        return np.stack([uv[:, 0], 0.25 + 0.75 * uv[:, 1]], 1)
    if kind == 'browshadow':
        (r0, r1), _ = LASH_BANDS['brow']
        x_, y_, w_, h_ = BROW_SHADOW_REGION
        rows = (np.clip((1.0 - uv[:, 1]) * 256.0, r0, r1) - r0) / (r1 - r0)
        u = (x_ + 0.5 + np.clip(uv[:, 0], 0, 1) * (w_ - 1)) / 512.0
        v = 1.0 - (y_ + 0.5 + rows * (h_ - 1)) / 512.0
        return np.stack([u, v], 1)
    if kind in LASH_BANDS:
        return band_uv(kind, uv)
    return np.tile(FILLER_UV, (len(uv), 1))


def face_atlases(tex):
    """(face atlas 512x512 RGBA, blush atlas 256x256 RGBA) from b_textures' images."""
    from PIL import Image
    fa = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    fa.paste(tex['face'].convert('RGBA').resize((512, 384), Image.LANCZOS), (0, 0))
    for kind, img in lash_bands_image(tex['lash_full']).items():
        fa.paste(img, LASH_BANDS[kind][1])
    fa.paste(tex['filler'].convert('RGBA').resize((128, 64)), (384, 448))
    if 'browshadow' in tex:
        x_, y_, w_, h_ = BROW_SHADOW_REGION
        fa.paste(tex['browshadow'].convert('RGBA').resize((w_, h_), Image.LANCZOS), (x_, y_))
    ca = Image.new('RGBA', (256, 256), (255, 144, 162, 0))
    ca.paste(tex['cheek'].convert('RGBA').resize((256, 192), Image.LANCZOS), (0, 0))
    return fa, ca


def every_eye_layers_split(girl='r'):
    """EVERY's eye for split_eyes, in the slots of NLPP's eye material (256 x 128 eye, 128 x 64 highlight channels; the left half holds what the iris disc samples, the right half the static white): eye left: iris + pupil (iri, pup)."""
    from PIL import Image
    g = 'v' + girl
    ld = lambda n: Image.open(os.path.join(CACHE, n + '.png')).convert('RGBA')
    iri = ld(g + '_eyeL_999_base_00_iri')
    iris = Image.alpha_composite(iri, ld(g + '_eyeL_999_base_00_pup').resize(iri.size))
    eye = Image.new('RGBA', (256, 128))
    eye.paste(iris.resize((128, 128), Image.LANCZOS), (0, 0))
    eye.paste(ld(g + '_eyeL_999_base_00_wht').resize((128, 128), Image.LANCZOS), (128, 0))
    def hig(k):
        pth = os.path.join(CACHE, '%s_eyeL_999_base_%02d_hig.png' % (g, k))
        if not os.path.exists(pth):
            return np.zeros((64, 64))
        a = np.asarray(Image.open(pth).convert('RGBA').resize((64, 64), Image.LANCZOS), float) / 255
        return a[..., 3] * a[..., :3].mean(2)
    z = np.zeros((64, 64))
    def chan(r, g_, b):
        im = np.zeros((64, 128, 3))
        im[:, :64] = np.stack([r, g_, b], 2)
        return Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8), 'RGB').convert('RGBA')
    return eye, chan(hig(0), hig(3), hig(5)), chan(z, hig(1), z)


def eye_split_uv(mat, uv):
    """UVs of the split eye meshes in the 256 x 128 eye texture."""
    uv = np.asarray(uv, float)
    return np.stack([0.5 * np.clip(uv[:, 0], 0.003, 0.997) + (0.5 if mat == 'eyewhite' else 0.0), uv[:, 1]], 1)


def hair_sub_uv(mat, uv):
    """UVs of the hair prefab's tie / nape-skin meshes in the ha2 atlas (b_textures)."""
    if '_hac_' in mat:
        return np.stack([np.clip(uv[:, 0] % 1.0, 0.005, 0.995) * 0.875, uv[:, 1] % 1.0], 1)
    return np.tile([0.94, 0.5], (len(uv), 1))


HAIR_NLPP_MEAN = 30.0


def hair_mean(rec):
    import every_outfit as eo
    hdr, ents = eo.read_part_cached(rec)
    import toon
    import parts
    for ei, mdl in toon.pack_models(hdr['strtab'], ents):
        texs, names = part_texture_arrays(hdr['strtab'], ents, mdl)
        mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
        t = texs[mats[0].texi()[0]]
        if t is not None:
            return float(t[..., 0].mean() * 255), float(t[..., 0].max() * 255)
    return None


def nlpp_material_set(rec):
    """SMAT materials and the MDL of an NLPP record (first model)."""
    import every_outfit as eo
    import parts
    import toon
    hdr, ents = eo.read_part_cached(rec)
    ei, mdl = toon.pack_models(hdr['strtab'], ents)[0]
    return parts.parse_smat(ents[mdl['smat'] - 1][2]), mdl, hdr, ents


ROOT_RIGID = (0.7, 2.2)
FRINGE_CHAINS = ((161, 162, 163), (172, 173, 174, 175), (184, 185, 186, 187))
FRINGE_BONES = tuple(b for c in FRINGE_CHAINS for b in c)
FRINGE_Y = (6.0, 9.0)
FRINGE_X = (4.0, 6.0)


_head_surface = {}


def head_surface(girl):
    """points on the head the hair grows from (EVERY's placed face mask + NLPP's face part), for root_rigid."""
    if girl in _head_surface:
        return _head_surface[girl]
    _head_surface[girl] = _head_surface_build(girl)
    return _head_surface[girl]


def _head_surface_build(girl):
    import every_outfit as eo
    from scipy.spatial import cKDTree
    d, ems, hair, _ = head_setup(girl)
    surfs = [(m['pos'], all_tris(m)) for m in ems if m['name'] in ('mesh_head_999_00', 'mesh_mouth_999_00')]
    part = nlpp_face(girl)
    surfs += [(t[0], t[1]) for t in part.triangles() if t[5] in (1, 3)]
    pts = hair_points(surfs, step=0.4)
    return pts, cKDTree(pts)


def fringe_cards(hair_meshes, hair_w):
    """each card of the fringe (a connected piece of a hair mesh) on one front chain: the weight its vertices took from the other front chains goes to the bone at the same depth of the chain the card weighs most on."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    where = {b: (c, d) for c, ch in enumerate(FRINGE_CHAINS) for d, b in enumerate(ch)}
    out = []
    for me, (ids, ws) in zip(hair_meshes, hair_w):
        ids, ws = ids.copy(), ws.copy()
        T = all_tris(me).reshape(-1, 3)
        n = len(ids)
        g = coo_matrix((np.ones(T.size), (T.ravel(), T[:, [1, 2, 0]].ravel())), shape=(n, n))
        _, card = connected_components(g, directed=False)
        chain = np.full(ids.shape, -1)
        for b, (c, d) in where.items():
            chain[ids == b] = c
        for k in np.unique(card[(chain >= 0).any(1)]):
            sel = card == k
            share = [ws[sel][chain[sel] == c].sum() for c in range(len(FRINGE_CHAINS))]
            own = FRINGE_CHAINS[int(np.argmax(share))]
            for b, (c, d) in where.items():
                if FRINGE_CHAINS[c] is not own:
                    ids[sel[:, None] & (ids == b)] = own[min(d, len(own) - 1)]
        merged = []
        for i in range(n):
            acc = {}
            for b, w in zip(ids[i], ws[i]):
                acc[int(b)] = acc.get(int(b), 0.0) + float(w)
            merged.append(sorted(acc.items(), key=lambda x: -x[1]))
        mi = np.zeros_like(ids)
        mw = np.zeros_like(ws)
        for i, row in enumerate(merged):
            for j, (b, w) in enumerate(row[:ids.shape[1]]):
                mi[i, j], mw[i, j] = b, w
        out.append((mi, mw))
    return out


def root_rigid(hair_meshes, hair_w, girl, near=ROOT_RIGID):
    pts, kd = head_surface(girl)
    lm = landmarks_nlpp(girl)
    ey = (lm['eyeL'][:, 1].mean() + lm['eyeR'][:, 1].mean()) / 2
    ez = (lm['eyeL'][:, 2].mean() + lm['eyeR'][:, 2].mean()) / 2
    smooth = lambda x: x * x * (3 - 2 * x)
    out = []
    for me, (ids, ws) in zip(hair_meshes, hair_w):
        P = me['pos']
        d, _ = kd.query(P)
        t = smooth(np.clip((d - near[0]) / (near[1] - near[0]), 0, 1))
        zone = (P[:, 1] > ey + 1.0) | ((P[:, 2] < ez - 8.5) & (P[:, 1] > ey - 4.0))
        t[~zone] = 1.0
        fringe = (ws * np.isin(ids, FRINGE_BONES)).sum(1) / np.maximum(ws.sum(1), 1e-9)
        cap = smooth(np.clip((P[:, 1] - ey - FRINGE_Y[0]) / (FRINGE_Y[1] - FRINGE_Y[0]), 0, 1))
        side = smooth(np.clip((np.abs(P[:, 0]) - FRINGE_X[0]) / (FRINGE_X[1] - FRINGE_X[0]), 0, 1))
        t = t + fringe * (1 - cap) * (1 - side) * (1 - t)
        bones = sorted(set(np.unique(ids).tolist()) | {HEAD})
        col = {b: k for k, b in enumerate(bones)}
        D = np.zeros((len(P), len(bones)))
        for k in range(4):
            for b in np.unique(ids[:, k]):
                sel = (ids[:, k] == b) & (ws[:, k] > 0)
                D[sel, col[int(b)]] += ws[sel, k]
        D = D * t[:, None]
        D[:, col[HEAD]] += 1 - t
        out.append(dense_to_top4(D, bones))
    return out


def hair_weights_from(rec, hair_meshes):
    """skin weights for EVERY's hair from NLPP's hair part of the same style (nearest same-facing surface point, like every_outfit's cloth): its physics chains stay usable."""
    import every_outfit as eo
    part = eo.NlppPart(eo.read_part_cached(rec)[1])
    surfs = []
    for k, (pos, tris, uv, ids, w, mat) in enumerate(part.triangles()):
        surfs.append((pos, tris, part.meshes[k].verts['nrm'].astype(float), ids, w))
    src = eo.surface_samples(surfs)
    out = []
    for me in hair_meshes:
        tris = all_tris(me)
        ids, ws = eo.transfer_weights(me['pos'], me['nrm'], tris, src, min_dot=-1.1)
        out.append((ids, ws))
    return out, part.skel


def b_render_meshes(bm, hair, hair_w, pose, girl='r', light=None, tex=None, face_rec=None, hair_rec=None):
    import every_outfit as eo
    import toon
    light = light or SceneLight()
    tex = tex or b_textures(girl)
    face_rec = face_rec or GIRL_FACE_REC[girl]
    fmats, fmdl, fhdr, fents = nlpp_material_set(face_rec)
    skel = eo.Skel(fents[fmdl['bone'] - 1][2])
    P = skel.pose(pose.locals(skel))
    T = {k: tex_array(v) for k, v in tex.items()}
    fa, ca = face_atlases(tex)
    FA, CA = tex_array(fa), tex_array(ca)
    face_mat, eye_mat = fmats[1], fmats[2]
    lm_ = lash_material(fmats, girl)
    out = []
    for m in bm:
        pos, nrm = toon.skin(m['pos'], m['nrm'], m['ids'], m['ws'], skel, P)
        for tris, mat in m['subs']:
            if mat == 'filler':
                sh, al, mt, uv = (nlpp_shader(face_mat, [FA, CA], consts_for(face_mat, girl, 'face', 0), light), None,
                                  face_mat, atlas_uv('filler', m['uv']))
            elif mat == 'browshadow':
                sh, al, mt, uv = (nlpp_shader(face_mat, [FA, CA], consts_for(face_mat, girl, 'face', pose.cheek), light),
                                  None, face_mat, atlas_uv('browshadow', m['uv']))
            elif '_face_' in mat:
                sh, al, mt, uv = (nlpp_shader(face_mat, [FA, CA], consts_for(face_mat, girl, 'face', pose.cheek), light),
                                  None, face_mat, atlas_uv('face', m['uv']))
            elif '_lash_' in mat:
                sh, al, mt, uv = (nlpp_shader(lm_, [FA], consts_for(lm_, girl, 'eye', 0), light), FA, lm_,
                                  atlas_uv('brow' if m['name'] == 'mesh_eyebrow_999_00' else 'lash', m['uv']))
            elif mat == 'eyeball':
                sh, al, mt, uv = (nlpp_shader(eye_mat, [T['eye'], T['eye_light'], T['eye_uru']],
                                              consts_for(eye_mat, girl, 'eye', 0), light), None, eye_mat, m['uv'])
            elif mat in ('eyewhite', 'eyeiris'):
                sh, al, mt, uv = (nlpp_shader(eye_mat, [T['eye_split'], T['eye_uru_split'], T['eye_light_split']],
                                              consts_for(eye_mat, girl, 'eye', 0), light), None, eye_mat,
                                  eye_split_uv(mat, m['uv']))
            else:
                sh, al, mt, uv = (nlpp_shader(eye_mat, [T['eye'], T['eye_light'], T['eye_uru']],
                                              consts_for(eye_mat, girl, 'eye', 0), light), None, eye_mat, m['uv'])
            out.append(dict(pos=pos, nrm=nrm, uv=uv, tris=tris, shade=sh, alpha=al, cull=stat_culls(mt), name='B ' + mat))
    if hair is not None:
        hmats, hmdl, hhdr, hents = nlpp_material_set(hair_rec)
        hskel = eo.Skel(hents[hmdl['bone'] - 1][2])
        HP = hskel.pose(pose.locals(hskel, face=False))
        hm = hmats[0]
        sh = nlpp_shader(hm, [T['hair'], T['hair_spe']], consts_for(hm, girl, 'hair', 0), light)
        sh2 = (nlpp_shader(hmats[1], [T['hair_atlas']], consts_for(hmats[1], girl, 'hair', 0), light)
               if len(hmats) > 1 else None)
        for me, (ids, ws) in zip(hair, hair_w):
            pos, nrm = toon.skin(me['pos'], me['nrm'], ids, ws, hskel, HP)
            for tris, mat in me['subs']:
                if '_hac_' in mat or '_02_999_' in mat:
                    if sh2 is None:
                        continue
                    out.append(dict(pos=pos, nrm=nrm, uv=hair_sub_uv(mat, me['uv']), tris=tris, shade=sh2, alpha=None,
                                    cull=stat_culls(hmats[1]), name='B hair ' + mat))
                else:
                    out.append(dict(pos=pos, nrm=nrm, uv=me['uv'], tris=tris, shade=sh, alpha=T['hair'],
                                    cull=stat_culls(hm), name='B hair'))
    return out


def k0_compensate(im, girl):
    """divide a face texture by the skin tint the game writes into const0 of the face materials (look.json faceK0), clamped: the tint then gives EVERY's colour back where it can (blue cannot rise above 255: Rinko's K0 blue is 191/255)."""
    from PIL import Image
    a = np.asarray(im.convert('RGBA'), float)
    k = np.array(look(girl)['faceK0'], float) / 255.0
    a[..., :3] = np.clip(a[..., :3] / k, 0, 255)
    return Image.fromarray(a.astype(np.uint8))


FRONT_BOX = (-11.0, 11.0, 123.0, 150.0)
FRONT_PX_PER_CM = 48


def albedo_image(meshes, box=FRONT_BOX, ppc=FRONT_PX_PER_CM):
    """orthographic front view of meshes whose 'shade' returns their albedo -> (H, W, 3), coverage."""
    x0, x1, y0, y1 = box
    size = (int((x1 - x0) * ppc), int((y1 - y0) * ppc))
    centre = np.array([(x0 + x1) / 2, (y0 + y1) / 2, 0.0])
    mid, nb, uvb, R = raster(meshes, 0.0, centre, (y1 - y0) / 2, size, ss=1)
    img = np.zeros(mid.shape + (3,))
    for mi, me in enumerate(meshes):
        sel = mid == mi
        if sel.any():
            img[sel] = me['shade'](nb[sel], uvb[sel], R[2])
    return img, mid >= 0


def albedo_layers(ems, tex):
    """EVERY's placed head as front images: 'skin' (face texture, lids, lashes, brows; no eyeballs), 'cheek' (the blush mask), 'eye' (the eyeballs alone)."""
    flat = lambda T: (lambda N, uv, V: sample_tex(T, uv)[:, :3])
    skin, cheek, eye = [], [], []
    for me in ems:
        for tris, mat in me['subs']:
            d = dict(pos=me['pos'], nrm=me['nrm'], uv=me['uv'], tris=tris, cull=True)
            if '_face_' in mat:
                skin.append(dict(d, shade=flat(tex['face'])))
                cheek.append(dict(d, shade=lambda N, uv, V: np.repeat(sample_tex(tex['cheek_msk'], uv)[:, 3:4], 3, 1)))
            elif '_lash_' in mat:
                skin.append(dict(d, shade=flat(tex['lash']), alpha=tex['lash']))
            elif '_eye' in mat:
                eye.append(dict(d, shade=flat(tex['eyeL'])))
    return {'skin': albedo_image(skin), 'cheek': albedo_image(cheek), 'eye': albedo_image(eye)}


def star_points(P, k=16):
    """a closed loop resampled at k angles around its centre (x, y): the point at each angle."""
    c = P[:, :2].mean(0)
    a = np.arctan2(P[:, 1] - c[1], P[:, 0] - c[0])
    o = np.argsort(a)
    a, Q = a[o], P[o, :2]
    a = np.concatenate([a - 2 * np.pi, a, a + 2 * np.pi])
    Q = np.vstack([Q, Q, Q])
    t = np.linspace(-np.pi, np.pi, k, endpoint=False)
    return np.stack([np.interp(t, a, Q[:, 0]), np.interp(t, a, Q[:, 1])], 1)


def face_warp(ems, girl='r'):
    """thin-plate spline (x, y) NLPP -> EVERY on the front plane: the eye and mouth openings matched point for point, the rest of the face held where the similarity put it."""
    from scipy.interpolate import RBFInterpolator
    le, ln = landmarks_every(ems), landmarks_nlpp(girl)
    src, dst = [], []
    for k in ('eyeL', 'eyeR', 'mouth'):
        src.append(star_points(ln[k]))
        dst.append(star_points(le[k]))
        src.append(ln[k][:, :2].mean(0)[None])
        dst.append(le[k][:, :2].mean(0)[None])
    feat = np.vstack(src)
    gx, gy = np.meshgrid(np.linspace(-10, 10, 11), np.linspace(124, 149, 13))
    g = np.stack([gx.ravel(), gy.ravel()], 1)
    far = np.min(np.linalg.norm(g[:, None] - feat[None], axis=2), axis=1) > 2.0
    src.append(g[far])
    dst.append(g[far])
    S, D = np.vstack(src), np.vstack(dst)
    f = RBFInterpolator(S, D - S, kernel='thin_plate_spline', smoothing=0.01)
    return lambda xy: xy + f(xy)


def uv_positions(pos, tris, uv, W, H, prefer_left=True):
    """bind-pose 3D position of every texel a mesh covers (UV-space raster) -> (H, W, 3), mask."""
    out = np.zeros((H, W, 3))
    have = np.full((H, W), -1)
    for a, b, c in tris:
        tu = np.array([uv[a, 0], uv[b, 0], uv[c, 0]])
        tv = np.array([uv[a, 1], uv[b, 1], uv[c, 1]])
        tu, tv = tu - np.floor(tu.min() + 1e-6), tv - np.floor(tv.min() + 1e-6)
        xs = tu * W
        ys = (1 - tv) * H
        side = int(pos[[a, b, c], 0].mean() >= 0) if prefer_left else 1
        x0, x1 = int(max(0, np.floor(xs.min()))), int(min(W - 1, np.ceil(xs.max())))
        y0, y1 = int(max(0, np.floor(ys.min()))), int(min(H - 1, np.ceil(ys.max())))
        if x1 < x0 or y1 < y0:
            continue
        det = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(det) < 1e-12:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / det
        l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / det
        l2 = 1 - l0 - l1
        inside = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
        sub = have[y0:y1 + 1, x0:x1 + 1]
        upd = inside & (sub <= side)
        if not upd.any():
            continue
        p = l0[..., None] * pos[a] + l1[..., None] * pos[b] + l2[..., None] * pos[c]
        out[y0:y1 + 1, x0:x1 + 1][upd] = p[upd]
        sub[upd] = side
    return out, have >= 0


def sample_front(layer, xy, box=FRONT_BOX, ppc=FRONT_PX_PER_CM):
    img, cov = layer
    x0, x1, y0, y1 = box
    px = np.clip(((xy[:, 0] - x0) * ppc).astype(int), 0, img.shape[1] - 1)
    py = np.clip(((y1 - xy[:, 1]) * ppc).astype(int), 0, img.shape[0] - 1)
    return img[py, px], cov[py, px]


def bake_texture(layer, warp, pos, tris, uv, size, base_img=None, mirror=True):
    """EVERY's front layer sampled for every texel of an NLPP mesh's UV layout (through the warp; mirrored UV halves get the average of both sides) -> (H, W, 3) floats, covered mask."""
    W_, H_ = size
    P, have = uv_positions(pos, tris, uv, W_, H_)
    ys, xs = np.nonzero(have)
    p = P[ys, xs]
    col, cov = sample_front(layer, warp(p[:, :2]))
    if mirror:
        q = p[:, :2] * np.array([-1.0, 1.0])
        col2, cov2 = sample_front(layer, warp(q))
        both = cov & cov2
        col = np.where(both[:, None], (col + col2) / 2, np.where(cov[:, None], col, col2))
        cov = cov | cov2
    out = np.zeros((H_, W_, 3))
    msk = np.zeros((H_, W_), bool)
    out[ys[cov], xs[cov]] = col[cov]
    msk[ys[cov], xs[cov]] = True
    return out, msk, have


def cmd_bake_a(girl='r', scale=2):
    from PIL import Image
    d, ems, hair, (s, t, rep) = head_setup(girl)
    tex = every_textures(girl)
    layers = albedo_layers(ems, tex)
    warp = face_warp(ems, girl)
    part = nlpp_face(girl)
    tr = part.triangles()
    out_dir = os.path.join(OUT, 'option_a')
    os.makedirs(out_dir, exist_ok=True)
    orig = {n: Image.open(os.path.join(OUT, 'nlpp_tex', 'Textures__%s_%s.png' % (girl, n))).convert('RGBA')
            for n in ('face_01', 'face_02', 'face_cheek', 'eye')}
    report = {}
    sk = layers['skin'][0][layers['skin'][1]]
    lum = sk.mean(1)
    every_skin = np.median(sk[(lum > 0.7) & (sk[:, 0] > sk[:, 2])], axis=0)

    def recolour(o, m):
        a = np.asarray(o.convert('RGBA'), float) / 255
        nl = np.median(a[..., :3][m & (a[..., :3].mean(2) > 0.6)], axis=0)
        return a[..., :3] * (every_skin / np.maximum(nl, 1e-3)), a
    W0, H0 = orig['face_01'].size
    size = (W0 * scale, H0 * scale)
    pos, tris, uv = tr[2][0], tr[2][1], tr[2][2]
    col, msk, have = bake_texture(layers['skin'], warp, pos, tris, uv, size)
    base = orig['face_01'].resize(size, Image.LANCZOS)
    rc, a = recolour(base, np.ones(base.size[::-1], bool))
    img = rc.copy()
    img[msk] = col[msk]
    for k in (4, 5):
        P, hv = uv_positions(tr[k][0], tr[k][1], tr[k][2], size[0], size[1], prefer_left=False)
        img[hv & ~have] = a[..., :3][hv & ~have]
    fa = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).convert('RGB')
    k0_compensate(fa, girl).convert('RGB').save(os.path.join(out_dir, 'face_01.png'))
    report['face_01'] = {'size': size, 'texels_from_every': int(msk.sum()), 'texels_of_mesh': int(have.sum())}
    W0, H0 = orig['face_02'].size
    size = (W0 * scale, H0 * scale)
    pos, tris, uv = tr[3][0], tr[3][1], tr[3][2]
    col, msk, have = bake_texture(layers['skin'], warp, pos, tris, uv, size)
    base = orig['face_02'].resize(size, Image.LANCZOS)
    rc, a = recolour(base, np.asarray(base, float)[..., 3] > 128)
    img = np.concatenate([rc, a[..., 3:4]], 2)
    img[..., :3][msk] = col[msk]
    f2 = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), 'RGBA')
    k0_compensate(f2, girl).save(os.path.join(out_dir, 'face_02.png'))
    report['face_02'] = {'size': size, 'texels_from_every': int(msk.sum())}
    W0, H0 = orig['face_cheek'].size
    size = (W0 * scale, H0 * scale)
    pos, tris, uv = tr[2][0], tr[2][1], tr[2][2]
    col, msk, have = bake_texture(layers['cheek'], warp, pos, tris, uv, size)
    m_ = 0.6 * col[..., 0] / max(col[..., 0].max(), 1e-6)
    ck = np.zeros((size[1], size[0], 4))
    ck[..., :3] = np.array([255, 144, 162]) / 255
    ck[..., 3] = m_
    Image.fromarray((ck * 255).astype(np.uint8), 'RGBA').save(os.path.join(out_dir, 'face_cheek.png'))
    size = (128, 128)
    pos, tris, uv = tr[0][0], tr[0][1], tr[0][2]
    col, msk, have = bake_texture(layers['eye'], warp, pos, tris, uv, size, mirror=False)
    wht = np.median(layers['eye'][0][layers['eye'][1]], axis=0)
    img = np.zeros((size[1], size[0], 3))
    img[:] = np.asarray(Image.open(os.path.join(CACHE, 'v%s_eyeL_999_base_00_wht.png' % girl)).convert('RGB'), float).reshape(-1, 3).max(0) / 255
    img[msk] = col[msk]
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(os.path.join(out_dir, 'eye.png'))
    report['eye'] = {'size': size, 'texels_from_every': int(msk.sum()), 'texels_of_mesh': int(have.sum())}
    for n in ('eye_light', 'eye_uru'):
        Image.new('RGB', (64, 64), (0, 0, 0)).save(os.path.join(out_dir, n + '.png'))
    json.dump(report, open(os.path.join(out_dir, 'bake.json'), 'w'), indent=1)
    for n, (img_, cov) in layers.items():
        Image.fromarray((np.clip(img_, 0, 1) * 255).astype(np.uint8)).save(os.path.join(out_dir, 'front_%s.png' % n))
    print(json.dumps(report))


def head_frame(pose, girl='r'):
    """posed head bone (R, T) and its rest (R0, T0) on the face part's skeleton."""
    face = nlpp_face(girl)
    skel = face.skel
    R, Tt = skel.pose(pose.locals(skel))
    i = skel.index[HEAD]
    return (R[i], Tt[i]), (skel.R[i], skel.T[i])


def head_setup(girl='r'):
    """EVERY's head meshes placed on NLPP's head (bind pose) + the NLPP face part."""
    d = load_every(girl)
    ems = every_meshes(d)
    s, t, rep = fit_similarity(ems, girl)
    place(ems, s, t)
    hair = place(every_meshes(d, 'hair'), s, t)
    return d, ems, hair, (s, t, rep)


IDLE_MOT = os.path.join(W, 'nlpp', 'img', 'd00', '02523_m_00000_40', 'm_00000_41.mot')
EXPRS = [('NORMAL', 0), ('WARAU_TERE', 0), ('ODOROKI', 1), ('NORMAL', 0)]
YAWS = [0.0, 0.0, 0.0, -0.65]
CELL = (300, 330)
HALF_H = 13.5


def record_by_name(name):
    import parts
    for r, n in parts.record_names().items():
        if n == name:
            return r
    return None


def labelled(im, text, size=None):
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 13], fill=(40, 40, 48))
    d.text((3, 1), text, fill=(255, 255, 255))
    return im


def render_cells(meshes_for, girl='r', label=''):
    """meshes_for(pose) -> render meshes."""
    out = []
    for (expr, lip), yaw in zip(EXPRS, YAWS):
        b, e, mouth, cheek = expression_poses(expr, lip)
        pose = Pose(IDLE_MOT, 0, b, e, mouth, cheek, girl=girl)
        meshes, pose = meshes_for(pose, (expr, lip))
        (Rh, Th), _ = head_frame(pose, girl)
        centre = Th + Rh @ np.array([0.0, 7.0, 1.5])
        gb = raster(meshes, yaw, centre, HALF_H, CELL)
        im = shade(meshes, gb)
        tag = '%s lip %s' % (expr, 'aiueo'[lip - 1] if lip else '-')
        out.append(labelled(im, '%s | %s%s' % (label, tag, ' | 3/4' if yaw else '')))
    return out


def sheet(rows, out_png, small=True):
    """rows: [[PIL cells]] -> one sheet."""
    from PIL import Image
    cw, ch = CELL
    sh = Image.new('RGB', (cw * len(rows[0]), ch * len(rows)), (30, 30, 36))
    for r, cells in enumerate(rows):
        for c, im in enumerate(cells):
            sh.paste(im, (c * cw, r * ch))
    sh.save(out_png)
    if small:
        k = 112.0 / ch
        sw, shh = int(cw * k), int(ch * k)
        st = Image.new('RGB', (sw * 2 * len(rows), shh * 2), (30, 30, 36))
        for r, cells in enumerate(rows):
            im = cells[0].crop((0, 14, cw, ch)).resize((sw, shh), Image.BOX).resize((sw * 2, shh * 2), Image.NEAREST)
            st.paste(im, (r * sw * 2, 0))
        st.save(out_png.replace('.png', '_midshot.png'))
    return sh


def cmd_render(girl='r', which='all'):
    import toon
    global HAIR_NLPP_MEAN
    os.makedirs(OUT, exist_ok=True)
    d, ems, hair, (s, t, rep) = head_setup(girl)
    rig = load_rig(girl)
    face = nlpp_face(girl)
    overrides, info = ssdr_mots(face.skel, girl, rig)
    hair_rec = record_by_name(d['hair_name'].replace('_prefab', '')[1:])
    top_rec = record_by_name(look(girl)['outfits']['uniform'][1])
    HAIR_NLPP_MEAN = hair_mean(hair_rec)[0]
    light = SceneLight()
    rows, names = [], []

    def nlpp_now(pose, ex, tex_override=None):
        m = nlpp_part_meshes(GIRL_FACE_REC[girl], pose, girl, 'face', tex_override, light)
        m += nlpp_part_meshes(hair_rec, pose, girl, 'hair', None, light)
        m += nlpp_part_meshes(top_rec, pose, girl, 'cloth', None, light)
        return m, pose
    rows.append(render_cells(nlpp_now, girl, 'NLPP now'))
    names.append('nlpp')
    if which in ('all', 'a') and os.path.exists(os.path.join(OUT, 'option_a', 'face_01.png')):
        from PIL import Image
        ov = {}
        for n in ('face_01', 'face_02', 'face_cheek', 'eye', 'eye_light', 'eye_uru'):
            p = os.path.join(OUT, 'option_a', n + '.png')
            if os.path.exists(p):
                ov['%s_%s' % (girl, n)] = Image.open(p)
        rows.append(render_cells(lambda pose, ex: nlpp_now(pose, ex, ov), girl, 'A: EVERY textures on NLPP mesh'))
        names.append('a')
    if which in ('all', 'b'):
        texB = b_textures(girl)
        hair_w, _ = hair_weights_from(hair_rec, hair)
        top = lambda pose: nlpp_part_meshes(top_rec, pose, girl, 'cloth', None, light)
        bm_n = build_option_b(girl, ems, rig, 'nlpp')
        bm_s = build_option_b(girl, ems, rig, 'ssdr')

        def b_nlpp(pose, ex):
            return b_render_meshes(bm_n, hair, hair_w, pose, girl, light, texB, hair_rec=hair_rec) + top(pose), pose

        def b_ssdr(pose, ex):
            pose.overrides = overrides
            return b_render_meshes(bm_s, hair, hair_w, pose, girl, light, texB, hair_rec=hair_rec) + top(pose), pose
        rows.append(render_cells(b_nlpp, girl, "B: EVERY head, NLPP's own poses"))
        names.append('b_nlpp')
        rows.append(render_cells(b_ssdr, girl, 'B: EVERY head, re-solved poses'))
        names.append('b_ssdr')
    tex = every_textures(girl)

    def every_ref(pose, ex):
        w, cheek = every_expression_weights(ex[0], ex[1], girl)
        (Rh, Th), (R0, T0) = head_frame(pose, girl)
        R = Rh @ R0.T
        return every_ref_meshes(ems, hair, tex, light, w, cheek, (R, Th - R @ T0), girl), pose
    rows.append(render_cells(every_ref, girl, 'EVERY reference'))
    names.append('every')
    out = os.path.join(OUT, 'compare_%s_%s.png' % (girl, which))
    sheet(rows, out)
    json.dump({'rows': names, 'ssdr_mots': info, 'placement': rep}, open(out.replace('.png', '.json'), 'w'), indent=1)
    print('wrote', out, info)


def cmd_seams(girl='r'):
    from PIL import Image
    d, ems, hair, (s, t, rep) = head_setup(girl)
    rig = load_rig(girl)
    face = nlpp_face(girl)
    overrides, info = ssdr_mots(face.skel, girl, rig)
    top_rec = record_by_name(look(girl)['outfits']['uniform'][1])
    light = SceneLight()
    texB = b_textures(girl)
    bm = build_option_b(girl, ems, rig, 'ssdr')
    views = [(0.0, 0.0, 'front'), (0.0, -0.55, 'below'), (-math.pi / 2, 0.0, 'side'), (math.pi, 0.0, 'back'),
             (math.pi * 0.75, 0.0, 'back 3/4')]
    rows = []
    for label, kind in (('NLPP face', 'nlpp'), ('B: EVERY head + filler', 'b')):
        cells = []
        for (expr, lip) in [('NORMAL', 0)]:
            b, e, mouth, cheek = expression_poses(expr, lip)
            pose = Pose(IDLE_MOT, 0, b, e, mouth, cheek, girl=girl, overrides=overrides if kind == 'b' else None)
            meshes = nlpp_part_meshes(top_rec, pose, girl, 'cloth', None, light)
            if kind == 'nlpp':
                meshes += nlpp_part_meshes(GIRL_FACE_REC[girl], pose, girl, 'face', None, light)
            else:
                meshes += b_render_meshes(bm, None, None, pose, girl, light, texB)
            (Rh, Th), _ = head_frame(pose, girl)
            centre = Th + Rh @ np.array([0.0, 4.0, 0.0])
            for yaw, pitch, vn in views:
                gb = raster(meshes, yaw, centre, 12.0, CELL, pitch=pitch)
                cells.append(labelled(shade(meshes, gb), '%s | %s' % (label, vn)))
        rows.append(cells)
    sheet(rows, os.path.join(OUT, 'seams_%s.png' % girl), small=False)


def skin_tone_ratio(girl, size=(240, 240)):
    d, ems, hair, _ = head_setup(girl)
    rig = load_rig(girl)
    overrides, _ = ssdr_mots(nlpp_face(girl).skel, girl, rig)
    light = SceneLight()
    texB = b_textures(girl)
    bm = build_option_b(girl, ems, rig, 'ssdr', log=lambda *a: None, sphere_eyes=True)
    pose = Pose(None, 0, 0, 0, 'a0', 0, overrides=overrides, girl=girl)
    ours = b_render_meshes(bm, None, None, pose, girl, light, texB)
    ev = every_ref_meshes(ems, [], every_textures(girl), light, None, 0, None, girl)
    lm = landmarks_nlpp(girl)
    eye_y = (lm['eyeL'][:, 1].mean() + lm['eyeR'][:, 1].mean()) / 2
    mouth_y = lm['mouth'][:, 1].mean()
    centre = np.array([0.0, (eye_y + mouth_y) / 2, 8.0])
    meds, npx = [], []
    for ms, is_skin in ((ev, lambda me: '_face_' in me['name']), (ours, lambda me: '_face_' in me['name'])):
        gb = raster(ms, 0.0, centre, 6.0, size, ss=1)
        mid, nb, uvb, R = gb
        z = raster.last_z
        H_, W_ = mid.shape
        sc = H_ / 12.0
        yy, xx = np.mgrid[0:H_, 0:W_] + 0.5
        P3 = np.stack([(xx - W_ / 2) / sc, -(yy - H_ / 2) / sc, z], 2) @ R + centre
        skin = np.zeros(mid.shape, bool)
        for mi, me in enumerate(ms):
            if is_skin(me):
                skin |= mid == mi
        ax = np.abs(P3[..., 0])
        zone = skin & (ax > 2.2) & (ax < 4.8) & (P3[..., 1] > mouth_y + 0.3) & (P3[..., 1] < eye_y - 1.2) & (nb[..., 2] > 0.5)
        img = np.asarray(shade(ms, gb, ss=1), float)
        meds.append(np.median(img[zone], axis=0))
        npx.append(int(zone.sum()))
    return meds[0] / meds[1], meds[0], meds[1], npx


def cmd_skin_tone(girl):
    """the replacement K0 for the plugin's skin-tint rule (SKIN_K0): the game's K0 times skin_tone_ratio, as Rinko's was made."""
    ratio, ev, ours, npx = skin_tone_ratio(girl)
    k0 = np.array(look(girl)['faceK0'], float)
    new = np.clip(np.round(k0 * ratio), 0, 255).astype(int)
    print('%s: EVERY toon cheek %s, ours (game K0) %s, %s px; ratio %s; K0 %s -> %s (%s)' % (
        girl, np.round(ev).astype(int).tolist(), np.round(ours).astype(int).tolist(), npx,
        np.round(ratio, 3).tolist(), k0.astype(int).tolist(), new.tolist(), '%02x%02x%02x' % tuple(new)))
    return new


PREVIEW_CELLS = [('NORMAL', 0, 0.0, 'front'), ('NORMAL', 0, -0.65, '3/4'), ('NORMAL', 0, -math.pi / 2, 'side'),
                 ('CLOSE_NORMAL', 0, 0.0, 'eyes closed'), ('WINK_NORMAL', 0, 0.0, 'wink'), ('NIKKORI', 0, 0.0, ''),
                 ('ODOROKI', 1, 0.0, 'lip a'), ('HAZUKASHII01', 0, 0.0, 'blush')]


def cmd_preview_faces(girl):
    """the girl's head as built (records_path: face, her default hair record, re-solved face poses) with the plugin's K0 rule, under EVERY's own head and hair (EVERY's toon formula): NORMAL front / three-quarter / side and expressions incl."""
    global RENDER_K0_RULES
    import every_outfit as eo
    import parts
    recs, info = pickle.load(open(records_path(girl), 'rb'))
    face_ents = eo.pack_entries(recs[GIRL_FACE_REC[girl]])
    by = {n: dd for t, n, dd in eo.pack_entries(recs[parts.FACE_MOT_RECORD])[1]}
    ov = {(k, p): by[os.path.basename(face_mot_path(k, p, girl))] for k, g in RIG_GROUPS.items() for p in g['poses']}
    d, ems, hair, _ = head_setup(girl)
    hair_rec = record_by_name(d['hair_name'].replace('_prefab', '')[1:])
    hents = eo.pack_entries(recs[hair_rec])
    top_rec = record_by_name(look(girl)['outfits']['uniform'][1])
    tex = every_textures(girl)
    light = SceneLight()
    RENDER_K0_RULES = True
    rows = [[], []]
    for expr, lip, yaw, tag in PREVIEW_CELLS:
        b, e, mouth, cheek = expression_poses(expr, lip)
        pose = Pose(IDLE_MOT, 0, b, e, mouth, cheek, overrides=ov, girl=girl)
        (Rh, Th), (R0, T0) = head_frame(pose, girl)
        centre = Th + Rh @ np.array([0.0, 7.0, 1.5])
        top = nlpp_part_meshes(top_rec, pose, girl, 'cloth', None, light)
        w, ch = every_expression_weights(expr, lip, girl)
        R = Rh @ R0.T
        ev = every_ref_meshes(ems, hair, tex, light, w, ch, (R, Th - R @ T0), girl) + top
        ours = (nlpp_part_meshes(None, pose, girl, 'face', None, light, face_ents) +
                nlpp_part_meshes(None, pose, girl, 'hair', None, light, hents, face=False) + top)
        label = '%s%s' % (expr, (' | ' + tag) if tag else '')
        for r, (who, ms) in enumerate((('EVERY', ev), ('ours', ours))):
            gb = raster(ms, yaw, centre, HALF_H, CELL)
            rows[r].append(labelled(shade(ms, gb), '%s | %s' % (who, label)))
    RENDER_K0_RULES = False
    out = os.path.join(OUT, '%s_preview_faces.png' % girl)
    sheet(rows, out)
    print('wrote', out)


TEX_RGB8, TEX_RGBA8, TEX_LA8, TEX_ETC1, TEX_ETC1A4 = 11, 10, 3, 12, 13
MESH_MAX_VERTS, MESH_MAX_INDICES = 1100, 4800
INLINE = ('MDL ', 'TEXI', 'YAML')


def _texi_blob(template_texi, strtab, im, fmt, tex_entry, mip=2):
    import parts
    if min(im.width, im.height) < 16:
        mip = 1
    s = parts.Seri(list(parts.seri_read(template_texi).members))
    s.set(strtab, 'w', im.width)
    s.set(strtab, 'h', im.height)
    s.set(strtab, 'mipmap', mip)
    s.set(strtab, 'format', fmt)
    s.set(strtab, 'tex', tex_entry)
    return parts.seri_write(s), parts.encode_tex(im, fmt, mip)


def rebuild_pack(hdr, ents, new_data, extra=(), mdl_update=None):
    """a PACK with entries replaced by number ({entry: (data, memflags or None)}) and `extra` entries appended [(tag, name, data, memflags)]."""
    import parts
    import repack_img
    E = repack_img.Entry
    st = hdr['strtab']
    out = []
    for i, (t, n, d) in enumerate(ents):
        e = hdr['entries'][i]
        data, mf = new_data.get(i + 1, (d, None))
        if t == 'MDL ' and mdl_update is not None:
            data = mdl_update(data)
        out.append(E(t, n, data, e['memflags'] if mf is None else mf, t not in INLINE and bool(e['flags'] & 1)))
    for t, n, d, mf in extra:
        out.append(E(t, n, d, mf, t not in INLINE))
    built = repack_img.build_pack(repack_img.Pack(hdr['kind'], out, st, hdr['version']))
    return built


def bone_with_pivots(bone_bytes, pivots):
    """a BONE entry with the rest translation of some bones changed so that their rest world position is the given point (bone id -> model-space point)."""
    import struct
    import every_outfit as eo
    sk = eo.Skel(bone_bytes)
    d = bytearray(bone_bytes)
    magic, n, ido, po, to = struct.unpack_from('<4s4I', d, 0)
    for b, c in pivots.items():
        i = sk.index[b]
        par = sk.parent[i]
        t = sk.R[par].T @ (np.asarray(c, float) - sk.T[par])
        struct.pack_into('<3f', d, to + 0x24 * i, *[float(x) for x in t])
    return bytes(d)


FACE_RIG_BONES = tuple(sorted({153, 154} | {b for g in RIG_GROUPS.values() for b in g['bones']}))


def bone_with_face_rest(bone_bytes, face_bone_bytes, bones=FACE_RIG_BONES):
    """a (hair) BONE entry with the local rest transform (t, r, s) of `bones` copied from the face part's BONE -> (bytes, number of bones changed)."""
    import struct
    import every_outfit as eo
    sk, sf = eo.Skel(bone_bytes), eo.Skel(face_bone_bytes)
    d, f = bytearray(bone_bytes), bytes(face_bone_bytes)
    to = struct.unpack_from('<4s4I', d, 0)[4]
    tf = struct.unpack_from('<4s4I', f, 0)[4]
    changed = 0
    for b in bones:
        if b not in sk.index or b not in sf.index:
            continue
        i, j = sk.index[b], sf.index[b]
        if sk.ids[sk.parent[i]] != sf.ids[sf.parent[j]]:
            raise ValueError('every_head: bone %d has another parent in the hair BONE' % b)
        blk = f[tf + 0x24 * j: tf + 0x24 * (j + 1)]
        if d[to + 0x24 * i: to + 0x24 * (i + 1)] != blk:
            d[to + 0x24 * i: to + 0x24 * (i + 1)] = blk
            changed += 1
    return bytes(d), changed


def pack_option_a(girl='r'):
    import every_outfit as eo
    import parts
    from PIL import Image
    rec = GIRL_FACE_REC[girl]
    hdr, ents = eo.read_part_cached(rec)
    st = hdr['strtab']
    names = [n for t, n, d in ents]
    a_dir = os.path.join(OUT, 'option_a')
    plan = {'eye': ('eye', TEX_RGB8, None), 'eye_light': ('eye_light', TEX_RGB8, (8, 8)),
            'eye_uru': ('eye_uru', TEX_RGB8, (8, 8)), 'face_01': ('face_01', TEX_ETC1, None),
            'face_02': ('face_02', TEX_RGBA8, (256, 256)), 'face_cheek': ('face_cheek', TEX_ETC1A4, None)}
    new = {}
    sizes = {}
    for key, (fn, fmt, size) in plan.items():
        tn = 'Textures__%s_%s.texi' % (girl, key)
        ti = [i for i, (t, n, d) in enumerate(ents) if t == 'TEXI' and n == tn][0]
        tx = [i for i, (t, n, d) in enumerate(ents) if t == 'TEX ' and n == tn][0]
        im = Image.open(os.path.join(a_dir, fn + '.png')).convert('RGBA')
        if size:
            im = im.resize(size, Image.LANCZOS)
        blob, data = _texi_blob(ents[ti][2], st, im, fmt, tx + 1)
        new[ti + 1] = (blob, None)
        new[tx + 1] = (data, None)
        sizes[key] = [im.width, im.height, fmt, len(data)]
    built = rebuild_pack(hdr, ents, new)
    return built, sizes


def pack_option_b(girl, bm, hair, hair_w, texB, overrides, log=print, hairs=True):
    import every_outfit as eo
    import parts
    import toon
    from PIL import Image
    out = {}
    rec = GIRL_FACE_REC[girl]
    hdr, ents = eo.read_part_cached(rec)
    st = hdr['strtab']
    ei, mdl = toon.pack_models(st, ents)[0]
    mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
    meshes0, table = parts.parse_smes(ents[mdl['smes'] - 1][2])
    texi_list = list(mdl['texi'])
    face_slot = texi_list.index([i + 1 for i, (t, n, d) in enumerate(ents)
                                 if t == 'TEXI' and n == 'Textures__%s_face_01.texi' % girl][0])
    lash = lash_material(mats, girl)
    lash.set_texi(0, face_slot)
    mats_new = [lash, mats[1], mats[2], mats[3]]
    smeshes, mnames = [], []
    mdl_s = parts.seri_read(ents[ei][2])
    old_meshname = mdl_s.get(st, 'meshname')[2]
    first = {'iris_eyeL_999_00': 0, 'iris_eyeR_999_00': 1, 'mesh_eyeL_999_00': 0, 'mesh_eyeR_999_00': 1}
    split_ = any(mt_ == 'eyewhite' for b_ in bm for _, mt_ in b_['subs'])
    iris_ = any(b_['name'] == 'iris_eyeL_999_00' for b_ in bm)
    eyes_first = sorted([m for m in bm if m['name'] in first and (m['name'].startswith('iris') or not iris_)],
                        key=lambda m: first[m['name']])
    bm_order = eyes_first + [m for m in bm if m not in eyes_first]
    for m in bm_order:
        for tris, mat in m['subs']:
            if mat == 'filler':
                mi, uv = 1, atlas_uv('filler', m['uv'])
            elif mat == 'browshadow':
                mi, uv = 1, atlas_uv('browshadow', m['uv'])
            elif '_lash_' in mat:
                mi, uv = 0, atlas_uv('brow' if m['name'] == 'mesh_eyebrow_999_00' else 'lash', m['uv'])
            elif '_face_' in mat:
                mi, uv = 1, atlas_uv('face', m['uv'])
            elif mat == 'eyeball':
                mi, uv = 2, m['uv']
            elif mat in ('eyewhite', 'eyeiris'):
                mi, uv = 2, eye_split_uv(mat, m['uv'])
            else:
                mi, uv = 2, m['uv']
            smeshes.append(eo.build_mesh(m['pos'], m['nrm'], uv, m['ids'], m['ws'], tris, table, mi))
            if m in eyes_first:
                for g_ in smeshes[-1].groups:
                    g_.skin = 0 if len(g_.boni) == 1 else 1
            iris_ = any(b_['name'] == 'iris_eyeL_999_00' for b_ in bm)
            eyeL = 'iris_eyeL_999_00' if iris_ else 'mesh_eyeL_999_00'
            eyeR = 'iris_eyeR_999_00' if iris_ else 'mesh_eyeR_999_00'
            mnames.append(old_meshname[0] if m['name'] == eyeL else
                          old_meshname[1] if m['name'] == eyeR else old_meshname[2])
    smes = parts.write_smes(smeshes, table)
    smat = parts.write_smat(mats_new)

    def upd(data):
        s = parts.seri_read(data)
        s.set(st, 'meshname', ('a', 'i', mnames))
        return parts.seri_write(s)
    unit_of = {'eye': (2, 0), 'eye_uru': (2, 1), 'eye_light': (2, 2), 'face_01': (1, 0), 'face_cheek': (1, 1),
               'face_col': (3, 0), 'face_02': (3, 1)}
    tidx = lambda key: material_slot(mats, mdl, ents, *unit_of[key])
    xidx = lambda key: parts.seri_read(ents[tidx(key)][2]).get(st, 'tex') - 1
    fa, ca = face_atlases(texB)
    split = any(mt_ == 'eyewhite' for b_ in bm for _, mt_ in b_['subs'])
    sfx = '_split' if split else ''
    plan = {'eye': (texB['eye' + sfx], TEX_RGB8), 'eye_light': (texB['eye_light' + sfx], TEX_RGB8),
            'eye_uru': (texB['eye_uru' + sfx], TEX_RGB8),
            'face_01': (fa, TEX_ETC1A4), 'face_cheek': (ca, TEX_ETC1A4),
            'face_02': (Image.new('RGBA', (16, 16), (255, 255, 255, 255)), TEX_RGBA8),
            'face_col': (Image.new('RGBA', (16, 16), (128, 128, 128, 255)), TEX_LA8)}
    new = {}
    info = {'textures': {}}
    for key, (im, fmt) in plan.items():
        ti, tx = tidx(key), xidx(key)
        blob, data = _texi_blob(ents[ti][2], st, im, fmt, tx + 1)
        new[ti + 1], new[tx + 1] = (blob, None), (data, None)
        info['textures'][key] = [im.width, im.height, fmt, len(data)]
    sm_i = [i for i, (t, n, d) in enumerate(ents) if t == 'SMES'][0]
    sa_i = [i for i, (t, n, d) in enumerate(ents) if t == 'SMAT'][0]
    new[sm_i + 1] = (smes, None)
    new[sa_i + 1] = (smat, None)
    pivots = {m['pivot_bone']: m['pivot'] for m in bm if 'pivot' in m}
    bo_i = mdl['bone'] - 1
    face_bone = ents[bo_i][2]
    if pivots:
        face_bone = bone_with_pivots(face_bone, pivots)
        new[bo_i + 1] = (face_bone, None)
        info['eye_pivots'] = {int(b): [round(float(x), 3) for x in c] for b, c in pivots.items()}
    built = rebuild_pack(hdr, ents, new, (), upd)
    info.update(verts=int(sum(len(m.verts) for m in smeshes)), tris=int(sum(len(g.idx) // 3 for m in smeshes for g in m.groups)),
                meshes=len(smeshes), groups=int(sum(len(m.groups) for m in smeshes)), entries=len(ents),
                materials=len(mats_new), skin_gain=[round(float(x), 3) for x in skin_gain(girl)],
                orig_verts=int(sum(len(m.verts) for m in meshes0)),
                orig_tris=int(sum(len(g.idx) // 3 for m in meshes0 for g in m.groups)),
                bytes=len(built[0]), unpacked=built[1], orig_tex_bytes=int(sum(len(d) for t, n, d in ents if t == 'TEX ')),
                tex_bytes=int(sum(v[3] for v in info['textures'].values())))
    out[rec] = (built, info)
    log('  r_face: %s' % {k: v for k, v in info.items() if k != 'textures'})
    if hairs and os.path.exists(os.path.join(OUT, 'hairs_%s.json' % girl)) and os.path.exists(os.path.join(CACHE, 'hairs_%s.pkl' % girl)):
        s_, t_, _ = fit_similarity(every_meshes(load_every(girl)), girl)
        for hrec, (name, style, status) in sorted(girl_hair_plan(girl).items()):
            built, hinfo, _, _ = hair_pack(girl, hrec, style, s_, t_, log, face_bone=face_bone)
            out[hrec] = (built, hinfo)
            log('  hair %d %s <- %s (%s): %d tris, %d meshes' % (hrec, name, style, status, hinfo['tris'], hinfo['meshes']))
    out[parts.FACE_MOT_RECORD] = face_pose_pack({girl: overrides}, log)
    return out


HAT_STYLES = ('017', '018', '019', '117', '118', '119', '217', '218', '219')


def every_style_meshes(entry, s, t):
    """an EVERY hair prefab (dump_hairs entry) as placed meshes in NLPP's frame."""
    return place(every_meshes({'hair': entry['meshes']}, 'hair'), s, t)


def hair_style_textures(girl, style, ha1_mean):
    """textures of a style, or of a composite 'A+B' (body of A, fringe of B): the hair grey and specular then hold A in the top half and B in the bottom half (256x512)."""
    from PIL import Image
    if '+' in style:
        a_, b_ = style.split('+')
        ta = hair_style_textures(girl, a_, ha1_mean)
        tb = hair_style_textures(girl, b_, ha1_mean)
        out = dict(ta)
        for k in ('hair', 'spe'):
            w, h = ta[k].size
            im = Image.new('RGBA', (w, 2 * h))
            im.paste(ta[k], (0, 0))
            im.paste(tb[k].resize((w, h)), (0, h))
            out[k] = im
        return out
    return hair_style_textures_one(girl, style, ha1_mean)


DECO_FROM = {w.replace('_prefab', ''): r['deco_map_from'] for w, r in HAIR_RECIPES['styles'].items()
             if r.get('deco_map_from')}


def deco_map(stem):
    """file name (in CACHE) of the colour map of a style's `_hac_` decorations, or None: then hair_pack leaves the decoration out (one flat colour made it a cut-out blob)."""
    hac = sorted(n for n in os.listdir(CACHE) if n.startswith(stem + '_') and '_00_hac_bsm' in n)
    if hac:
        return hac[0]
    return DECO_FROM[stem] + '.png' if stem in DECO_FROM else None


HAIR_MAP_PAD = 4


def hair_map_cleanup(girl, style, grey, alp):
    from scipy.ndimage import binary_dilation, distance_transform_edt
    H, W = grey.shape
    shown = alp * HAIR_ALPHA_GAIN > 127.5
    entry = hair_entry(girl, style) if style in load_hairs(girl) else {}
    if 'meshes' in entry:
        _, _, U = hair_card_tris(every_meshes({'hair': entry['meshes']}, 'hair'))
        cov = uv_raster(U, W, H)[0] >= 0
        alp = np.where(binary_dilation(cov, iterations=max(1, HAIR_MAP_PAD * W // 512)), alp, 0.0)
        shown &= cov
    if shown.any() and not shown.all():
        _, (iy, ix) = distance_transform_edt(~shown, return_indices=True)
        grey = grey[iy, ix]
    return grey, alp


def hair_style_textures_one(girl, style, ha1_mean):
    from PIL import Image
    import every_outfit as eo
    stem = style.replace('_prefab', '')
    ld = lambda n: Image.open(os.path.join(CACHE, n + '.png')).convert('RGBA')
    joined = back_transplant(girl, style, back_from(style), HAIR_TEX[0])[1] if back_from(style) else None
    if joined:
        grey, alp = joined['grey'] * 255, joined['alp'] * 255
    else:
        bsm = np.asarray(ld(stem + '_base_00_bsm_alp'), float)
        grey = bsm[..., 0]
        ap = os.path.join(CACHE, stem + '_base_00_alp.png')
        alp = np.asarray(ld(stem + '_base_00_alp'), float)[..., 0] if os.path.exists(ap) else bsm[..., 3]
    if alp.shape != grey.shape:
        alp = np.asarray(Image.fromarray(alp.astype(np.uint8)).resize(grey.shape[::-1]), float)
    grey, alp = hair_map_cleanup(girl, style, grey, alp)
    la = np.zeros(grey.shape + (4,), np.uint8)
    if HAIR_GRADIENT:
        v = np.clip(2.0 * grey, 0, 255).astype(np.uint8)
    else:
        lum = hair_gradient_of(grey[..., None] / 255.0, girl) @ np.array([0.299, 0.587, 0.114])
        k = 0.85 * ha1_mean / max(lum[alp > 128].mean(), 1e-6)
        v = np.clip(lum * k, 0, 255).astype(np.uint8)
    la[..., 0], la[..., 1], la[..., 2], la[..., 3] = v, v, v, alp.astype(np.uint8)
    a_ = np.stack([np.asarray(Image.fromarray(la[..., c]).resize(HAIR_TEX, Image.LANCZOS), float)
                   for c in range(4)], -1)
    a_[..., 3] = np.clip(a_[..., 3] * HAIR_ALPHA_GAIN, 1, 255)
    out = {'hair': Image.fromarray(a_.astype(np.uint8))}
    sp = os.path.join(CACHE, stem + '_base_00_spe.png')
    if joined:
        out['spe'] = Image.fromarray((joined['spe'] * 255).astype(np.uint8)).convert('RGBA')
    else:
        out['spe'] = ld(stem + '_base_00_spe') if os.path.exists(sp) else Image.new('RGBA', (8, 8), (0, 0, 0, 255))
    out['spe'] = out['spe'].resize(B_SIZES['hair_spe'], Image.LANCZOS)
    if HAIR_GRADIENT:
        spe = np.asarray(out['spe'].convert('RGBA').resize(HAIR_TEX, Image.LANCZOS), float)
        hi = np.asarray(Image.fromarray(np.clip(2.0 * grey - 255.0, 0, 255).astype(np.uint8)).resize(HAIR_TEX, Image.LANCZOS), float)
        spe[..., 1] = hi
        s_o, t_o, _ = fit_similarity(every_meshes(load_every(girl)), girl)
        spe[..., 2] = 255.0 * ombre_mask(girl, style, s_o, t_o, HAIR_TEX[0])
        out['spe'] = Image.fromarray(spe.astype(np.uint8))
    skin = eo.face_seam_colour(girl)
    at = Image.new('RGBA', (256, 256), tuple(int(round(x)) for x in skin) + (255,))
    dm = deco_map(stem)
    if dm:
        at.paste(Image.open(os.path.join(CACHE, dm)).convert('RGBA').resize((224, 256), Image.LANCZOS), (0, 0))
    out['atlas'] = at
    return out


def material_slot(mats, mdl, ents, mi, unit=0):
    """(TEXI entry index 0-based, TEX entry index 0-based) of material mi's texture unit."""
    import parts
    texi_e = mdl['texi'][mats[mi].texi()[unit]]
    return texi_e - 1


HAIR_TEX = (512, 512)
HAIR_ALPHA_GAIN = 1.25
HAT_MARGIN = 0.3
HAT_MAX_SCALE = 1.25


def fib_dirs(n=3000):
    """n unit vectors evenly spread over the sphere."""
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.cos(phi), np.sin(th) * np.sin(phi)], 1)


def dir_stats(pts, dirs, cone, fns, centre=None):
    """per direction from `centre`: fn(radii of the points within `cone` rad of it) for each fn, NaN where none (centre: HEAD_CENTRE when None)."""
    from scipy.spatial import cKDTree
    v = pts - (HEAD_CENTRE if centre is None else centre)
    r = np.linalg.norm(v, axis=1)
    kd = cKDTree(v / np.maximum(r[:, None], 1e-9))
    chord = 2 * math.sin(cone / 2)
    out = np.full((len(fns), len(dirs)), np.nan)
    for j, near in enumerate(kd.query_ball_point(dirs, chord)):
        if near:
            rr = r[near]
            for k, fn in enumerate(fns):
                out[k, j] = fn(rr)
    return out


def nlpp_hat_geometry(hrec):
    """(hat triangles' points, hair points) of an NLPP hat style, bind pose: the hat is the largest mesh not on material 0 (as hair_pack keeps it), the hair the material-0 meshes."""
    import every_outfit as eo
    part = eo.NlppPart(eo.read_part_cached(hrec)[1])
    tr = part.triangles()
    cand = [(len(t[1]), k) for k, t in enumerate(tr) if t[5] != 0]
    hk = max(cand)[1]
    hat = hair_points([(tr[hk][0], tr[hk][1])], step=0.3)
    hair = hair_points([(t[0], t[1]) for k, t in enumerate(tr) if t[5] == 0], step=0.3)
    return hat, hair


HAT_CLEAR = 0.15
HAT_RIM = 0.04
HAT_BLEND = 0.06
HAT_K_VISIBLE = 0.45
HAT_SKIN_CLEAR = 0.25
HAT_PROFILE_REL = [-0.45, -0.30, -0.12, 0.0, 0.12]
HAT_PROFILE_K = [1.0, 0.80, 0.63, 0.46, 0.15]
HAT_RIM_UP = 0.06


HAT_DROP_BELOW = 0.05
HAT_DROP_MIN_PTS = 6
HAT_DROP_GAIN_CM = 1.5
HAT_DROP_CM = 2.5
HAT_NLPP_BASE = {
    'r': {'017': '013', '117': '110', '217': '200', '018': '011', '118': '111', '218': '211',
          '019': '011', '119': '110', '219': '212'},
    'm': {'017': '012', '117': '113', '217': '211', '018': '011', '118': '115', '218': '212',
          '019': '011', '119': '114', '219': '214'},
    'n': {'017': '015', '117': '113', '217': '213', '018': '012', '118': '112', '218': '212',
          '019': '015', '119': '112', '219': '215'}}
HAT_DROP_TIE_CM = 1.0


def piece_labels(me):
    """connected card pieces of a mesh (UV seams welded) -> label per vertex."""
    import every_outfit as eo
    from scipy.sparse.csgraph import connected_components
    A, grp = eo.welded_adjacency(me['pos'], all_tris(me))
    return connected_components(A, directed=False)[1][grp]


def drop_unmatched_pieces(hair_meshes, hrec, log=print):
    """NLPP's hat styles keep the plain style's hanging hair and nothing else: whole EVERY pieces (connected hair islands - tails, braids - and the hair ties on them) whose hair below the hat has no counterpart in NLPP's hat variant are removed."""
    from scipy.spatial import cKDTree
    import parts
    hat, nl = nlpp_hat_geometry(hrec)
    kd = cKDTree(nl)
    name = parts.record_names().get(hrec, '')
    base = HAT_NLPP_BASE.get(name[:1], {}).get(name[-3:])
    brec = record_by_name(name[:-3] + base) if base else None
    if brec is None:
        log('    no NLPP base style known for %s: no piece removed' % name)
        return []
    kdb = cKDTree(hair_points(nlpp_hair_geometry(brec), step=0.3))
    hv = hat - HEAD_CENTRE
    h_el = np.arcsin(np.clip(hv[:, 1] / np.linalg.norm(hv, axis=1), -1, 1))
    h_az = np.arctan2(hv[:, 0], hv[:, 2])

    def edge_of(P):
        v = P - HEAD_CENTRE
        az = np.arctan2(v[:, 0], v[:, 2])
        out = np.full(len(P), np.inf)
        for k in range(len(P)):
            sel = np.abs((h_az - az[k] + np.pi) % (2 * np.pi) - np.pi) < math.radians(6)
            if sel.any():
                out[k] = h_el[sel].min()
        return out
    pieces, dropped_pts, report = [], [], []
    for mi, me in enumerate(hair_meshes):
        lab = piece_labels(me)
        acc = '_hac_' in ' '.join(m for _, m in me['subs'])
        for c in np.unique(lab):
            pieces.append((mi, c, acc, lab))
    drop = set()
    for mi, c, acc, lab in pieces:
        if acc:
            continue
        P = hair_meshes[mi]['pos'][lab == c]
        v = P - HEAD_CENTRE
        el = np.arcsin(np.clip(v[:, 1] / np.linalg.norm(v, axis=1), -1, 1))
        hang = P[el < edge_of(P) - HAT_DROP_BELOW]
        if len(hang) < HAT_DROP_MIN_PTS:
            continue
        d = np.median(kd.query(hang)[0])
        db = np.median(kdb.query(hang)[0])
        if d > HAT_DROP_CM and d - db > HAT_DROP_GAIN_CM:
            drop.add((mi, c))
            dropped_pts.append(P)
            report.append((hair_meshes[mi]['name'], int((lab == c).sum()), round(float(d), 2), round(float(db), 2)))
    if dropped_pts:
        kdd = cKDTree(np.vstack(dropped_pts))
        for mi, c, acc, lab in pieces:
            if acc and kdd.query(hair_meshes[mi]['pos'][lab == c])[0].min() < HAT_DROP_TIE_CM:
                drop.add((mi, c))
                report.append((hair_meshes[mi]['name'] + ' (tie)', int((lab == c).sum()), 0.0))
    for mi, me in enumerate(hair_meshes):
        gone = {c for (m, c) in drop if m == mi}
        if not gone:
            continue
        lab = piece_labels(me)
        bad = np.isin(lab, list(gone))
        me['subs'] = [(t[~bad[t].any(1)] if len(t) else t, m) for t, m in me['subs']]
    hair_meshes[:] = [me for me in hair_meshes if sum(len(t) for t, m in me['subs'])]
    log('    pieces the NLPP hat variant does not have, removed: %s' % (report or 'none'))
    return report


def hat_compress(hair_meshes, hrec, cone=0.10, k_min=0.03, girl='r', log=print):
    """EVERY's hair under an NLPP hat, the way NLPP models its own hat styles (full hair kept, pressed flatter so the hat sits on it)."""
    from scipy.spatial import cKDTree
    hat, nl = nlpp_hat_geometry(hrec)
    ev = hair_points([(m['pos'], all_tris(m)) for m in hair_meshes], step=0.3)
    skin_pts, _ = head_surface(girl)
    dirs = fib_dirs()
    r_nl, r_nl_in = dir_stats(nl, dirs, cone, [np.max, np.min])
    r_out, r_in = dir_stats(ev, dirs, cone, [np.max, np.min])
    hat_in, hat_max = dir_stats(hat, dirs, cone, [lambda rr: np.percentile(rr, 30), np.max])
    r_skin, = dir_stats(skin_pts, dirs, cone, [np.max])
    def el_az(P):
        v = P - HEAD_CENTRE
        return np.arcsin(np.clip(v[:, 1] / np.linalg.norm(v, axis=1), -1, 1)), np.arctan2(v[:, 0], v[:, 2])
    he, ha = el_az(hat)
    de, da = np.arcsin(dirs[:, 1]), np.arctan2(dirs[:, 0], dirs[:, 2])
    edge = np.full(len(dirs), np.inf)
    for j in range(len(dirs)):
        dd = np.abs((ha - da[j] + np.pi) % (2 * np.pi) - np.pi)
        sel = dd < math.radians(6)
        if sel.any():
            edge[j] = he[sel].min()
    fix = np.where(np.isnan(r_nl_in), r_in, np.fmin(r_in, r_nl_in))
    fix = np.where(np.isnan(hat_in), fix, np.fmin(fix, hat_in - 0.3))
    fix_out = np.where(np.isnan(r_skin), fix, np.fmax(fix, r_skin + 0.1))
    fix_in = np.where(np.isnan(hat_max), fix_out, np.fmin(fix_out, hat_max - 1.0))
    up = np.clip((de - edge - HAT_RIM_UP) / 0.03, 0, 1)
    fix = fix_out + up * (fix_in - fix_out)
    target = np.fmin(np.where(np.isnan(r_nl), np.inf, r_nl),
                     np.where(np.isnan(hat_in), np.inf, hat_in - HAT_CLEAR))
    rel = de - edge
    prof = np.interp(rel, HAT_PROFILE_REL, HAT_PROFILE_K)
    k = np.ones(len(dirs))
    ok = np.isfinite(target) & ~np.isnan(r_out) & ~np.isnan(fix) & (r_out - fix > 0.1) & (target < r_out)
    k[ok] = np.clip((target[ok] - fix[ok]) / (r_out[ok] - fix[ok]), k_min, 1.0)
    below = ~(rel >= 0)
    k[below] = np.fmax(k[below], prof[below])
    up_ = ~below & ok
    cap = np.where(up_, np.clip((hat_in - HAT_CLEAR - np.where(np.isnan(fix), 0, fix)) /
                                np.maximum(r_out - np.where(np.isnan(fix), 0, fix), 1e-6), k_min, 1.0), 1.0)
    k[up_] = np.fmax(k[up_], np.fmin(prof[up_], cap[up_]))
    kd = cKDTree(dirs)
    nb = kd.query_ball_point(dirs, 2 * math.sin(0.06 / 2))
    k_min_nb = np.array([k[n].min() for n in nb])
    k_avg_nb = np.array([k[n].mean() for n in nb])
    k_eff = np.where(below, k_avg_nb, k_min_nb)
    fix_f = np.where(np.isnan(fix), 0.0, fix)
    moved = 0
    for me in hair_meshes:
        v = me['pos'] - HEAD_CENTRE
        r = np.linalg.norm(v, axis=1)
        u = v / np.maximum(r[:, None], 1e-9)
        d, i = kd.query(u, 6)
        w = 1.0 / np.maximum(d, 1e-4)
        w /= w.sum(1, keepdims=True)
        kv = (k_eff[i] * w).sum(1)
        fv = (fix_f[i] * w).sum(1)
        sel = (r > fv) & (kv < 0.999)
        rn = r.copy()
        rn[sel] = fv[sel] + (r[sel] - fv[sel]) * kv[sel]
        me['pos'] = HEAD_CENTRE + u * rn[:, None]
        moved += int(sel.sum())
    rep_ = {'moved_verts': moved, 'k_min': round(float(k_eff.min()), 3), 'dirs_pressed': int((k_eff < 0.99).sum()),
            'target_below_scalp_dirs': int((ok & (target < fix)).sum())}
    log('    hair pressed under the hat: %s' % rep_)
    return rep_


def hat_skin_push(hat_pos, girl, cone=0.10, smooth=0.12):
    """where EVERY's head (its face mask's forehead) reaches through an NLPP hat that was made for NLPP's smaller forehead, the hat's vertices move out radially by just the missing amount (+ HAT_SKIN_CLEAR), smoothed over neighbouring directions."""
    from scipy.spatial import cKDTree
    skin_pts, _ = head_surface(girl)
    dirs = fib_dirs()
    r_skin, = dir_stats(skin_pts, dirs, cone, [np.max])
    h_in, = dir_stats(hat_pos, dirs, cone, [lambda rr: np.percentile(rr, 30)])
    need = np.where(np.isnan(r_skin) | np.isnan(h_in), 0.0, np.clip(r_skin + HAT_SKIN_CLEAR - h_in, 0, None))
    kd = cKDTree(dirs)
    nb = kd.query_ball_point(dirs, 2 * math.sin(smooth / 2))
    need = np.array([need[n].max() * 0.5 + need[n].mean() * 0.5 for n in nb])
    v = hat_pos - HEAD_CENTRE
    r = np.linalg.norm(v, axis=1)
    u = v / np.maximum(r[:, None], 1e-9)
    d, i = kd.query(u, 6)
    w = 1.0 / np.maximum(d, 1e-4)
    w /= w.sum(1, keepdims=True)
    push = (need[i] * w).sum(1)
    return HEAD_CENTRE + u * (r + push)[:, None], float(push.max())


def hat_fit(hat_pos, hair_meshes, cone=0.10, keep=0.99):
    """the smallest NLPP hat change that passes its crown (the upper half of its vertices) over the whole EVERY hair with HAT_MARGIN: a lift dy (cm) plus a uniform scale about the lifted head centre."""
    from scipy.spatial import cKDTree
    hp = hair_points([(m['pos'], all_tris(m)) for m in hair_meshes], step=0.4)
    crown = hat_pos[:, 1] > np.median(hat_pos[:, 1])
    best = None
    for dy in np.arange(0.0, 3.01, 0.25):
        c = HEAD_CENTRE + np.array([0.0, dy, 0.0])
        hv = hp - c
        hr = np.linalg.norm(hv, axis=1)
        kd = cKDTree(hv / hr[:, None])
        d = hat_pos + np.array([0.0, dy, 0.0]) - c
        r = np.linalg.norm(d, axis=1)
        ratios = []
        for i in np.nonzero(crown)[0]:
            near = kd.query_ball_point(d[i] / r[i], cone)
            ratios.append((hr[near].max() + HAT_MARGIN) / r[i] if near else 1.0)
        sc = max(1.0, float(np.quantile(ratios, keep)))
        cost = (sc - 1.0) * 10.0 + dy
        if best is None or cost < best[0]:
            best = (cost, sc, float(dy))
    return best[1], best[2]


DECO_SCALE = (0.75, 1.4)
DECO_MAX_TURN = math.radians(30)
DECO_GROUP_CM = 3.0
DECO_CLEAR = 0.05
NAPE_BLOCK = 16


def umeyama(src, dst, scale=True):
    """least-squares similarity dst ~ s R src + t -> (s, R, t)."""
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    U, D, Vt = np.linalg.svd(b.T @ a / len(src))
    S = np.diag([1.0, 1.0, np.sign(np.linalg.det(U @ Vt))])
    R = U @ S @ Vt
    s = float(np.trace(np.diag(D) @ S) / max((a ** 2).sum(1).mean(), 1e-12)) if scale else 1.0
    return s, R, md - s * R @ ms


def deco_icp(A, B, iters=40):
    """similarity that lays point cloud A (NLPP's ornament) onto B (EVERY's ornament of the same design): symmetric closest-point ICP from the centroids, scale within DECO_SCALE, turn at most DECO_MAX_TURN -> (s, R, t, rms cm)."""
    from scipy.spatial import cKDTree
    kdB = cKDTree(B)
    ra = np.sqrt(((A - A.mean(0)) ** 2).sum(1).mean())
    rb = np.sqrt(((B - B.mean(0)) ** 2).sum(1).mean())
    s = float(np.clip(rb / max(ra, 1e-6), *DECO_SCALE))
    R = np.eye(3)
    t = B.mean(0) - s * A.mean(0)
    for _ in range(iters):
        X = s * A @ R.T + t
        _, j = kdB.query(X)
        _, i = cKDTree(X).query(B)
        src, dst = np.vstack([A, A[i]]), np.vstack([B[j], B])
        s2, R2, _ = umeyama(src, dst)
        if math.acos(np.clip((np.trace(R2) - 1) / 2, -1, 1)) > DECO_MAX_TURN:
            R2 = np.eye(3)
        s2 = float(np.clip(s2 if s2 > 0 else 1.0, *DECO_SCALE))
        t2 = dst.mean(0) - s2 * R2 @ src.mean(0)
        if np.allclose(R2, R) and abs(s2 - s) < 1e-5 and np.abs(t2 - t).max() < 1e-4:
            break
        s, R, t = s2, R2, t2
    X = s * A @ R.T + t
    d = np.concatenate([kdB.query(X)[0], cKDTree(X).query(B)[0]])
    return s, R, t, float(np.sqrt((d ** 2).mean()))


def mesh_pieces(P, T):
    """connected pieces (UV seams welded) of one mesh -> label per vertex."""
    import every_outfit as eo
    from scipy.sparse.csgraph import connected_components
    A, grp = eo.welded_adjacency(P, T)
    return connected_components(A, directed=False)[1][grp]


def group_by_centre(centres, near=DECO_GROUP_CM):
    """single-linkage groups of piece centres -> group label per piece."""
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial.distance import cdist
    return connected_components(cdist(centres, centres) < near, directed=False)[1]


def nlpp_deco_meshes(meshes0, mats):
    """indices of NLPP's ornament meshes: material != 0 and not drawn by the hair TEV (r_00_200's back-of-head shell and r_00_202's second hair layer are hair, not ornaments)."""
    return [k for k, m in enumerate(meshes0) if m.material != 0 and not is_hair_tev(mats[m.material])]


def port_nlpp_deco(meshes0, deco_k, hair, log=print):
    from scipy.spatial import cKDTree
    hac = [(me['pos'], t) for me in hair for t, m in me['subs'] if '_hac_' in m and len(t)]
    hair_cards = [(me['pos'], t) for me in hair for t, m in me['subs'] if '_hac_' not in m and '_02_999_' not in m
                  and len(t)]
    B_pts = []
    for P, T in hac:
        lab = mesh_pieces(P, T)
        used = np.unique(T)
        for c in np.unique(lab[used]):
            sel = np.zeros(len(P), bool)
            sel[used] = True
            sel &= lab == c
            tt = T[sel[T].all(1)]
            B_pts.append(hair_points([(P, tt)], step=0.15))
    B_groups = []
    if B_pts:
        gl = group_by_centre(np.array([b.mean(0) for b in B_pts]))
        B_groups = [np.vstack([b for b, g in zip(B_pts, gl) if g == k]) for k in np.unique(gl)]
    pieces = []
    for k in deco_k:
        m = meshes0[k]
        P = m.verts['pos'].astype(float)
        T = np.concatenate([g.idx.reshape(-1, 3) for g in m.groups]).astype(int)
        lab = mesh_pieces(P, T)
        for c in np.unique(lab):
            sel = lab == c
            pieces.append((k, sel, hair_points([(P, T[sel[T].all(1)])], step=0.15)))
    gl = group_by_centre(np.array([p[2].mean(0) for p in pieces]))
    hp = hair_points(hair_cards, step=0.3)
    dirs = fib_dirs()
    r_out, = dir_stats(hp, dirs, 0.08, [np.max])
    kd_dirs = cKDTree(dirs)
    report = []
    newpos = {k: meshes0[k].verts['pos'].astype(float).copy() for k in deco_k}
    newnrm = {k: meshes0[k].verts['nrm'].astype(float).copy() for k in deco_k}
    for g in np.unique(gl):
        mem = [p for p, l in zip(pieces, gl) if l == g]
        A = np.vstack([p[2] for p in mem])
        if B_groups:
            j = int(np.argmin([np.linalg.norm(b.mean(0) - A.mean(0)) for b in B_groups]))
            s, R, t, err = deco_icp(A, B_groups[j])
            how = 'onto EVERY ornament (rms %.2f cm, x%.2f, turn %.0f deg)' % (
                err, s, math.degrees(math.acos(np.clip((np.trace(R) - 1) / 2, -1, 1))))
        else:
            nl = hair_points(nlpp_hair_geometry_meshes(meshes0), step=0.3)
            r_nl, = dir_stats(nl, dirs, 0.08, [np.max])
            u = A - HEAD_CENTRE
            u /= np.linalg.norm(u, axis=1)[:, None]
            i = kd_dirs.query(u)[1]
            dr = np.nanmedian(r_out[i] - r_nl[i])
            dr = 0.0 if np.isnan(dr) else float(dr)
            c = A.mean(0) - HEAD_CENTRE
            s, R, t = 1.0, np.eye(3), dr * c / np.linalg.norm(c)
            how = 'radial gap kept (%.2f cm out)' % dr
        pushed = 0
        for k, sel, _ in mem:
            P = s * newpos[k][sel] @ R.T + t
            v = P - HEAD_CENTRE
            r = np.linalg.norm(v, axis=1)
            u = v / r[:, None]
            ro = r_out[kd_dirs.query(u)[1]]
            inside = np.isfinite(ro) & (r < ro + DECO_CLEAR) & (r > ro - 1.5)
            if not B_groups:
                P[inside] = HEAD_CENTRE + u[inside] * (ro[inside] + DECO_CLEAR)[:, None]
                pushed += int(inside.sum())
            else:
                np_ = press_out_local(P, hp)
                pushed += np_
            newpos[k][sel] = P
            nn = newnrm[k][sel] @ R.T
            newnrm[k][sel] = nn / np.maximum(np.linalg.norm(nn, axis=1)[:, None], 1e-9)
        report.append('%d piece(s) at %s: %s%s' % (len(mem), np.round(A.mean(0), 1).tolist(), how,
                                                   ', %d vertices pressed out' % pushed if pushed else ''))
    for k in deco_k:
        v = meshes0[k].verts
        v['pos'] = newpos[k].astype(v['pos'].dtype)
        v['nrm'] = newnrm[k].astype(v['nrm'].dtype)
        meshes0[k].box = None
    log('    NLPP ornament ported: %s' % '; '.join(report))
    return report


DECO_LOCAL_CM = 3.0
DECO_TIE_DEPTH = 2.5
DECO_SMOOTH_CM = 1.0


def press_out_local(P, hp, clear=DECO_CLEAR):
    """ornament vertices P (in place) inside the hair they wrap moved out to `clear` above its surface, radially from the centre of the hair points `hp` within DECO_LOCAL_CM of P -> count."""
    from scipy.spatial import cKDTree
    near = hp[np.isfinite(cKDTree(P).query(hp, distance_upper_bound=DECO_LOCAL_CM)[0])]
    if len(near) < 20:
        return 0
    c = near.mean(0)
    dirs = fib_dirs()
    ro, = dir_stats(near, dirs, 0.12, [np.max], centre=c)
    v = P - c
    r = np.linalg.norm(v, axis=1)
    u = v / np.maximum(r[:, None], 1e-9)
    rv = ro[cKDTree(dirs).query(u)[1]]
    inside = np.isfinite(rv) & (r < rv + clear) & (r > rv - DECO_TIE_DEPTH)
    D = np.zeros_like(P)
    D[inside] = u[inside] * (rv[inside] + clear - r[inside])[:, None]
    dist, idx = cKDTree(P).query(P, min(96, len(P)))
    w = np.exp(-0.5 * (dist / DECO_SMOOTH_CM) ** 2)
    Ds = (w[..., None] * D[idx]).sum(1) / w.sum(1)[:, None]
    Ds = np.where(inside[:, None] & ((Ds * u).sum(1) < (D * u).sum(1))[:, None], D, Ds)
    P += Ds
    return int(inside.sum())


def nlpp_hair_geometry_meshes(meshes0):
    out = []
    for m in meshes0:
        if m.material == 0:
            out.append((m.verts['pos'].astype(float), np.concatenate([g.idx.reshape(-1, 3) for g in m.groups]).astype(int)))
    return out


def free_texel_block(uvs_tris, W, H, n=NAPE_BLOCK):
    """an n x n texel square (aligned to n) no ornament triangle covers (UVs taken mod 1; NLPP's wrapped UVs repeat the map) -> (x, y) of its corner, or None."""
    cover = np.zeros((H // n, W // n), bool)
    for uv, T in uvs_tris:
        for tri in T:
            q = uv[tri]
            q = q - np.floor(q.min(0))
            lo, hi = q.min(0), q.max(0)
            for ox in range(int(np.floor(lo[0])), int(np.floor(hi[0])) + 1):
                for oy in range(int(np.floor(lo[1])), int(np.floor(hi[1])) + 1):
                    a = np.clip(lo - (ox, oy), 0, 1)
                    b = np.clip(hi - (ox, oy), 0, 1)
                    x0, x1 = int(a[0] * W) // n, min(int(np.ceil(b[0] * W / n)), W // n)
                    y0, y1 = int((1 - b[1]) * H) // n, min(int(np.ceil((1 - a[1]) * H / n)), H // n)
                    cover[max(y0 - 1, 0):y1 + 1, max(x0 - 1, 0):x1 + 1] = True
    free = np.argwhere(~cover)
    if not len(free):
        return None
    from scipy.ndimage import distance_transform_edt
    dist = distance_transform_edt(~cover)
    y, x = np.unravel_index(np.argmax(dist), dist.shape)
    return int(x) * n, int(y) * n


def splice_tex(old, new, w, h, fmt, changed):
    """TEX bytes: `new` (re-encoded) only in the 8x8 tiles of every mip level that `changed` (level-0 texel box x0, y0, x1, y1) touches, NLPP's original bytes everywhere else."""
    import parts
    bpp = parts.TEXI_FORMATS[fmt][1]
    out = bytearray(old)
    if len(old) != len(new):
        return new
    off, lw, lh, (x0, y0, x1, y1) = 0, w, h, changed
    while off < len(old) and lw >= 8 and lh >= 8:
        tb = 64 * bpp // 8
        for ty in range(lh // 8):
            for tx in range(lw // 8):
                if tx * 8 < x1 and tx * 8 + 8 > x0 and ty * 8 < y1 and ty * 8 + 8 > y0:
                    o = off + (ty * (lw // 8) + tx) * tb
                    out[o:o + tb] = new[o:o + tb]
        off += lw * lh * bpp // 8
        lw, lh = lw // 2, lh // 2
        x0, y0, x1, y1 = x0 // 2, y0 // 2, max(x1 // 2, x0 // 2 + 1), max(y1 // 2, y0 // 2 + 1)
    return bytes(out)


CARD_PUSH_CLEAR = 0.12
CARD_PUSH_FALLOFF = 1.2
CARD_PUSH_SAMPLES = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [.5, .5, 0], [0, .5, .5], [.5, 0, .5],
                              [1 / 3, 1 / 3, 1 / 3]])

HAIR_CARD_FIXES = {w: dict(push=r['card_push']['cards'], why=r['card_push']['why'])
                   for w, r in HAIR_RECIPES['styles'].items() if r.get('card_push')}


def every_skin(girl, s, t):
    """EVERY's head skin placed on NLPP's head: (points, unit normals, KD tree)."""
    from scipy.spatial import cKDTree
    head = [m for m in place(every_meshes(load_every(girl)), s, t) if m['name'] == 'mesh_head_999_00'][0]
    used = np.unique(all_tris(head))
    P, N = head['pos'][used], head['nrm'][used]
    return P, N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9), cKDTree(P)


def skin_depth(pts, skin, k=6):
    """how far points lie inside the skin (cm, > 0 inside), their distance to it, its normal there."""
    P, N, kd = skin
    d, i = kd.query(pts, k)
    n = N[i].mean(1)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return -((pts - P[i].mean(1)) * n).sum(1), d[:, 0], n


def hair_card_fixes(girl, style, hair, s, t, log=print):
    from scipy.spatial import cKDTree
    fx = HAIR_CARD_FIXES[style]
    report = {}
    if fx.get('push'):
        skin = every_skin(girl, s, t)
        card = hair_cards(hair)
        base, moved, deepest = 0, 0, 0.0
        for me in hair:
            for tris, mat in me['subs']:
                if '_hac_' in mat or '_02_999_' in mat:
                    continue
                T = np.asarray(tris, int).reshape(-1, 3)
                lab = card[base:base + len(T)]
                base += len(T)
                for c in fx['push']:
                    Tc = T[lab == c]
                    vs = np.unique(Tc)
                    if not len(vs):
                        continue
                    P = me['pos'][vs]
                    loc = np.searchsorted(vs, Tc)
                    S = np.einsum('sk,tkd->tsd', CARD_PUSH_SAMPLES, P[loc])
                    dep, dist, n = skin_depth(S.reshape(-1, 3), skin)
                    dep, dist, n = dep.reshape(len(Tc), -1), dist.reshape(len(Tc), -1), n.reshape(len(Tc), -1, 3)
                    dep = np.where(dist < 1.5, dep, -np.inf)
                    j = dep.argmax(1)
                    tdep, tn = dep[np.arange(len(Tc)), j], n[np.arange(len(Tc)), j]
                    vdep = np.full(len(vs), -np.inf)
                    vn = np.zeros((len(vs), 3))
                    for k in range(3):
                        better = tdep > vdep[loc[:, k]]
                        order = np.argsort(tdep)
                        o = order[better[order]]
                        vdep[loc[o, k]] = tdep[o]
                        vn[loc[o, k]] = tn[o]
                    clear = fx.get('clear', CARD_PUSH_CLEAR)
                    hit = vdep > -clear
                    if not hit.any():
                        continue
                    D = np.zeros_like(P)
                    D[hit] = vn[hit] * (vdep[hit] + clear)[:, None]
                    dep = vdep
                    rest = ~hit
                    if rest.any():
                        dd, j = cKDTree(P[hit]).query(P[rest])
                        D[rest] = D[hit][j] * np.clip(1 - dd / CARD_PUSH_FALLOFF, 0, 1)[:, None]
                    me['pos'][vs] = P + D
                    moved += int(hit.sum())
                    deepest = max(deepest, float(dep[hit].max()))
        report['push'] = {'cards': fx['push'], 'vertices': moved, 'deepest_cm': round(deepest, 2)}
        log('    cards %s pushed out of the skin: %d vertices, deepest %.2f cm%s'
            % (fx['push'], moved, deepest, ' (%s)' % fx['why'] if fx.get('why') else ''))
    return report


def hair_pack(girl, hrec, style, s, t, log=print, face_bone=None):
    """one NLPP hair record with an EVERY hair style: EVERY's cards (placed with the head's similarity) skinned with weights transferred from that NLPP record (its bones, growth and spring yamls stay valid), on the record's material 0."""
    import every_outfit as eo
    import parts
    import toon
    hairs = load_hairs(girl)
    if '+' in style:
        hair = composite_style_meshes(girl, style, s, t)
    else:
        hair = every_style_meshes(hair_entry(girl, style) if style in hairs else hairs[style], s, t)
    name_ = parts.record_names().get(hrec, '')
    hat_report = None
    if name_[-3:] in HAT_STYLES and style.split('+')[0][6:9] not in EVERY_HEADWEAR:
        dropped = drop_unmatched_pieces(hair, hrec, log=log)
        hat_report = hat_compress(hair, hrec, girl=girl, log=log)
        hat_report['dropped_pieces'] = dropped
    geom_report = hair_card_fixes(girl, style, hair, s, t, log=log) if style in HAIR_CARD_FIXES else None
    hair_w, _ = hair_weights_from(hrec, hair)
    hair_w = root_rigid(hair, fringe_cards(hair, hair_w), girl)
    hdr, ents = eo.read_part_cached(hrec)
    st = hdr['strtab']
    ei, mdl = toon.pack_models(st, ents)[0]
    mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
    meshes0, table = parts.parse_smes(ents[mdl['smes'] - 1][2])
    mdl_s = parts.seri_read(ents[ei][2])
    old_meshname = mdl_s.get(st, 'meshname')[2]
    kept, hat_mats = [], set()
    name = parts.record_names().get(hrec, '')
    if name[-3:] in HAT_STYLES and style.split('+')[0][6:9] not in EVERY_HEADWEAR:
        cand = [(sum(len(g.idx) for g in m.groups), k) for k, m in enumerate(meshes0) if m.material != 0]
        if cand:
            k = max(cand)[1]
            kept.append(k)
            hat_mats.add(meshes0[k].material)
    hat_slots = {material_slot(mats, mdl, ents, mi, 0) for mi in hat_mats}
    sub_mat = next((mi for mi in range(1, len(mats)) if mi not in hat_mats
                    and material_slot(mats, mdl, ents, mi, 0) not in hat_slots), None)
    hat_scale = hat_dy = hat_fit = None
    if kept:
        hat_push = 0.0
        for k in kept:
            v = meshes0[k].verts
            newp, mx = hat_skin_push(v['pos'].astype(float), girl)
            v['pos'] = newp.astype(v['pos'].dtype)
            meshes0[k].box = None
            hat_push = max(hat_push, mx)
        log('    hat kept (meshes %s), the hair pressed under it (hat_compress); hat moved out by at most '
            '%.2f cm where EVERY\'s forehead reached through it' % (kept, hat_push))
        import every_deco
        hat_fit = every_deco.fit_hat(meshes0, kept, hair, hrec, girl, log=log) if every_deco.HAT_FIT else None
    hat_low_y = min((meshes0[k].verts['pos'][:, 1].min() for k in kept), default=1e9)
    nlpp_deco = any(m.material != 0 for k, m in enumerate(meshes0) if k not in kept)
    substitute = substitute_style(girl, hrec, style)
    nodeco = HAIR_TWINS.get('v%s_prefab' % name_, (0, 0, {}))[2].get('nodeco')
    every_deco_shown = any(deco_map(m.partition('_hac_')[0]) is not None for me in hair for _, m in me['subs']
                           if '_hac_' in m) and not (substitute and not nlpp_deco)
    port_k = [] if kept or nodeco or every_deco_shown else nlpp_deco_meshes(meshes0, mats)
    port_report = None
    if port_k:
        port_report = port_nlpp_deco(meshes0, port_k, hair, log=log)
        sub_mat = meshes0[port_k[0]].material
    nape_uv = None
    if port_k and any('_02_999_' in m for me in hair for _, m in me['subs']):
        ti0 = material_slot(mats, mdl, ents, sub_mat, 0)
        s0 = parts.seri_read(ents[ti0][2])
        dw, dh = s0.get(st, 'w'), s0.get(st, 'h')
        uvt = [(meshes0[k].verts['uv'].astype(float),
                np.concatenate([g.idx.reshape(-1, 3) for g in meshes0[k].groups]).astype(int)) for k in port_k]
        nb = min(NAPE_BLOCK, dw // 4, dh // 4)
        blk = free_texel_block(uvt, dw, dh, nb)
        if blk is not None:
            nape_uv = ((blk[0] + nb / 2) / dw, 1.0 - (blk[1] + nb / 2) / dh, blk, nb)
        else:
            log('    no free texels in the ornament map: EVERY\'s nape skin left out')
    acc = {0: [], 1: []}
    for me, (ids, ws) in zip(hair, hair_w):
        for tris, mat in me['subs']:
            sub = '_hac_' in mat or '_02_999_' in mat
            if sub and sub_mat is None:
                continue
            if '_hac_' in mat and substitute and not nlpp_deco:
                continue
            if '_hac_' in mat and nodeco:
                continue
            if '_hac_' in mat and port_k:
                continue
            if '_02_999_' in mat and port_k:
                if nape_uv is None:
                    continue
                acc[1].append((me, ids, ws, tris, np.tile(nape_uv[:2], (len(me['uv']), 1))))
                continue
            if '_hac_' in mat and deco_map(mat.partition('_hac_')[0]) is None:
                continue
            if '_hac_' in mat and kept and me['pos'][np.unique(tris)][:, 1].mean() > hat_low_y:
                continue
            acc[1 if sub else 0].append((me, ids, ws, tris, hair_sub_uv(mat, me['uv']) if sub else me['uv']))
    smeshes, mnames = [], []
    for kind, items in acc.items():
        mi = 0 if kind == 0 else sub_mat
        chunks, cur, nv, ni = [], [], 0, 0
        for it in items:
            v, i = len(it[0]['pos']), 3 * len(it[3])
            if cur and (nv + v > MESH_MAX_VERTS or ni + i > MESH_MAX_INDICES):
                chunks.append(cur)
                cur, nv, ni = [], 0, 0
            cur.append(it)
            nv += v
            ni += i
        if cur:
            chunks.append(cur)
        for chunk in chunks:
            P_, N_, U_, I_, W_, T_ = [], [], [], [], [], []
            base = 0
            for me, ids, ws, tris, uv in chunk:
                used, inv = np.unique(tris.ravel(), return_inverse=True)
                P_.append(me['pos'][used])
                N_.append(me['nrm'][used])
                U_.append(uv[used])
                I_.append(ids[used])
                W_.append(ws[used])
                T_.append(inv.reshape(-1, 3) + base)
                base += len(used)
            smeshes.append(eo.build_mesh(np.vstack(P_), np.vstack(N_), np.vstack(U_), np.vstack(I_), np.vstack(W_),
                                         np.vstack(T_), table, mi))
            mnames.append(old_meshname[0])
    for k in list(kept) + port_k:
        smeshes.append(meshes0[k])
        mnames.append(old_meshname[min(k, len(old_meshname) - 1)])
    smes = parts.write_smes(smeshes, table)
    hi = material_slot(mats, mdl, ents, 0, 0)
    spi = material_slot(mats, mdl, ents, 0, 1)
    tex = hair_style_textures(girl, style, girl_ha1_mean(girl))
    plan = [(hi, tex['hair'], TEX_ETC1A4), (spi, tex['spe'], TEX_ETC1)]
    new = {}
    if port_k:
        if nape_uv is not None:
            from PIL import Image
            ti = material_slot(mats, mdl, ents, sub_mat, 0)
            s0 = parts.seri_read(ents[ti][2])
            w0, h0, fmt0, tx = (s0.get(st, k) for k in ('w', 'h', 'format', 'tex'))
            im = parts.decode_tex(ents[tx - 1][2], w0, h0, fmt0)
            (bx, by), nb = nape_uv[2], nape_uv[3]
            skin = tuple(int(round(x)) for x in eo.face_seam_colour(girl)) + (255,)
            im.paste(Image.new('RGBA', (nb, nb), skin), (bx, by))
            mip0 = s0.get(st, 'mipmap')
            data = splice_tex(ents[tx - 1][2], parts.encode_tex(im, fmt0, mip0), w0, h0, fmt0,
                              (bx, by, bx + nb, by + nb))
            new[tx] = (data, None)
    elif sub_mat is not None and any(m.material == sub_mat for m in smeshes):
        plan.append((material_slot(mats, mdl, ents, sub_mat, 0), tex['atlas'], TEX_ETC1))
    info = {'style': style, 'textures': {}, 'nlpp_ornament': port_report, 'card_fixes': geom_report}
    for ti, im, fmt in plan:
        tx = parts.seri_read(ents[ti][2]).get(st, 'tex') - 1
        blob, data = _texi_blob(ents[ti][2], st, im.convert('RGBA'), fmt, tx + 1)
        new[ti + 1], new[tx + 1] = (blob, None), (data, None)
        info['textures'][ents[ti][1]] = [im.width, im.height, fmt, len(data)]
    sm_i = mdl['smes'] - 1
    new[sm_i + 1] = (smes, None)
    if HAIR_GRADIENT and sub_mat is not None and any(m.material == sub_mat for m in smeshes) \
            and is_hair_tev(mats[sub_mat]):
        import toon
        m1 = parts.Material(list(mats[sub_mat].chunks))
        head, stg = toon.parse_comb(m1.chunk('COMB'))
        stg[0].cscale = 0
        stg[1].cop, stg[1].cscale = 0, 0
        stg[3].cop = 0
        m1.set_chunk('COMB', toon.encode_comb(head, stg))
        mats2 = list(mats)
        mats2[sub_mat] = m1
        new[mdl['smat']] = (parts.write_smat(mats2), None)
    if face_bone is not None:
        hb_i = mdl['bone'] - 1
        hb, n_rest = bone_with_face_rest(ents[hb_i][2], face_bone)
        if n_rest:
            new[hb_i + 1] = (hb, None)
        info['face_rest_bones'] = n_rest

    def upd_h(data):
        s2 = parts.seri_read(data)
        s2.set(st, 'meshname', ('a', 'i', mnames))
        return parts.seri_write(s2)
    built = rebuild_pack(hdr, ents, new, (), upd_h)
    info.update(verts=int(sum(len(m.verts) for m in smeshes)),
                tris=int(sum(len(g.idx) // 3 for m in smeshes for g in m.groups)), meshes=len(smeshes),
                kept_nlpp_meshes=kept, hat_press=hat_report, hat_fit=hat_fit, orig_tris=int(sum(len(g.idx) // 3 for m in meshes0 for g in m.groups)),
                bytes=len(built[0]))
    return built, info, hair, hair_w


HAIR_GRADIENT = True
HAIR_TEV_OPS = [0, 1, 1, 8, 2]


def is_hair_tev(m):
    import toon
    head, stg = toon.parse_comb(m.chunk('COMB'))
    return [x.cop for x in stg] == HAIR_TEV_OPS and stg[0].csrc[0] == 3 and stg[0].cscale == 2 \
        and stg[1].csrc[:2] == [15, 14] and stg[1].konst == 1 and stg[3].csrc[0] == 4


def nlpp_hair_options():
    import parts
    c = parts._code()
    s = 0x7abaf7 - parts.CODE_BASE
    return [tuple(c[s + 3 * i:s + 3 * i + 3]) for i in range(22)]


def every_hair_sets():
    """GirlModelTable HaircolorInfo (19 Dark / Mid / Light) and DefaultHaircolorInfo [m, r, n]."""
    t = json.load(open(os.path.join(W, 'tables', 'GirlModelTable.json'), encoding='utf-8'))
    cv = lambda x: (255, 255, 255) if x is None else (((x & 0xffffffff) >> 24) & 255,
                                                     ((x & 0xffffffff) >> 16) & 255, ((x & 0xffffffff) >> 8) & 255)
    return ([[cv(x) for x in e['args']] for e in t['HaircolorInfo']],
            [[cv(x) for x in e['args']] for e in t['DefaultHaircolorInfo']])


HAIR_OPTION_GRADIENT = {i: i for i in range(19)}
HAIR_OPTION_GRADIENT.update({11: 7, 12: 8, 8: None, 9: None, 10: None})


def single_colour_factors():
    from PIL import Image
    f = []
    for g in 'mrn':
        stem = load_every(g)['hair_name'].replace('_prefab', '')
        grey = np.asarray(Image.open(os.path.join(CACHE, stem + '_base_00_bsm_alp.png')).convert('RGBA'), float)
        alp = np.asarray(Image.open(os.path.join(CACHE, stem + '_base_00_alp.png')).convert('L'), float)
        if alp.shape != grey.shape[:2]:
            alp = np.asarray(Image.fromarray(alp.astype(np.uint8)).resize(grey.shape[1::-1]), float)
        wl = np.array([0.299, 0.587, 0.114])
        lums = hair_gradient_of(grey[..., 0:1] / 255.0, g) @ wl
        k = 0.85 * girl_ha1_mean(g) / max(lums[alp > 128].mean(), 1e-6)
        f.append([8.0 * k * float(hair_gradient_of(np.array([[x]]), g) @ wl) / 255.0 for x in (0.0, 0.5, 1.0)])
    return np.mean(f, 0)


def hair_colour_rules():
    """the plugin's hair rules: [(K1 the game writes, K0 key or None, dark, mid, light)], the keyed ones first."""
    opts = nlpp_hair_options()
    grads, defaults = every_hair_sets()
    rules = []
    for g, i in (('m', 19), ('r', 20), ('n', 21)):
        rules.append((opts[i], tuple(SKIN_K0[g][0]), *[tuple(x) for x in defaults['mrn'.index(g)]]))
    f = single_colour_factors()
    for i in range(19):
        gi = HAIR_OPTION_GRADIENT[i]
        if gi is None:
            d_, m_, l_ = (tuple(int(min(255, round(c * fk))) for c in opts[i]) for fk in f)
        else:
            d_, m_, l_ = (tuple(x) for x in grads[gi])
        rules.append((opts[i], None, d_, m_, l_))
    return rules


HAIR_OMBRE = [
    (20, 'brown -> blonde', 4, (255, 230, 150), (1, 2, 30)),
    (21, 'black -> blue', 0, (40, 110, 230), (1, 2, 31)),
    (22, 'black -> pink', 6, (240, 110, 170), (1, 2, 32)),
    (23, 'dark brown -> copper', 7, (255, 140, 60), (1, 2, 33)),
    (24, 'ash -> lavender', 6, (230, 180, 255), (1, 2, 34)),
]
OMBRE_FROM, OMBRE_TO = 0.45, 0.9
OMBRE_DROP = (9.0, 15.0)


_ombre_rules = []


def hair_ombre_rules():
    """[(id, sentinel K1, dark, mid, light, delta, fallback stock id, fallback RGB)]: the base gradient's NLPP option is the fallback."""
    if _ombre_rules:
        return _ombre_rules
    grads, _ = every_hair_sets()
    opts = nlpp_hair_options()
    out = []
    for cid, name, gi, tipc, sent in HAIR_OMBRE:
        d_, m_, l_ = (tuple(x) for x in grads[gi])
        delta = tuple(int(max(0, a - b)) for a, b in zip(tipc, m_))
        out.append((cid, sent, d_, m_, l_, delta, gi + 1, opts[gi]))
    _ombre_rules.extend(out)
    return out


_ombre_cache = {}


def ombre_mask(girl, style, s_, t_, size=512):
    """the style's ombre mask in its hair UV space, 0..1 (size^2)."""
    key = (girl, style, size, back_from(style) is not None)
    if key in _ombre_cache:
        return _ombre_cache[key]
    from scipy.ndimage import grey_dilation, label
    if '+' in style:
        style = style.split('+')[0]
    ms = every_style_meshes(hair_entry(girl, style), s_, t_)
    W = H = size
    cov = np.zeros((H, W), bool)
    drop = np.full((H, W), -np.inf)
    for me in ms:
        for tris, mat in me['subs']:
            if '_hac_' in mat or '_02_999_' in mat:
                continue
            P_, c = uv_positions(me['pos'], tris, me['uv'], W, H, prefer_left=False)
            drop[c] = np.maximum(drop[c], HEAD_CENTRE[1] - P_[c][:, 1])
            cov |= c
    lab, n = label(cov)
    rel = np.zeros((H, W))
    strength = np.zeros((H, W))
    for k in range(1, n + 1):
        isl = lab == k
        for x in np.nonzero(isl.any(0))[0]:
            ys = np.nonzero(isl[:, x])[0]
            rel[ys, x] = (ys - ys.min()) / max(ys.max() - ys.min(), 1)
        w_ = np.clip((drop[isl].max() - OMBRE_DROP[0]) / (OMBRE_DROP[1] - OMBRE_DROP[0]), 0, 1)
        strength[isl] = w_ * w_ * (3 - 2 * w_)
    t = np.clip((rel - OMBRE_FROM) / (OMBRE_TO - OMBRE_FROM), 0, 1)
    m = np.where(cov, t * t * (3 - 2 * t) * strength, 0)
    m = np.maximum(m, grey_dilation(m, size=3) * (~cov))
    _ombre_cache[key] = m
    return m


def style_has_textures(style):
    return os.path.exists(os.path.join(CACHE, style.replace('_prefab', '') + '_base_00_bsm_alp.png'))


def whole_file(path, write):
    """write(temporary path), then the file under its name in one step: the hair workers of a girl run side by side and each makes the shared textures and notes, so one may read what another is writing."""
    tmp = '%s.%d.tmp' % (path, os.getpid())
    write(tmp)
    for attempt in range(200):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)
    raise SystemExit('%s stays in use' % path)


def whole_json(path, data):
    def write(p):
        with open(p, 'w') as f:
            json.dump(data, f)
    whole_file(path, write)


def synth_note(style):
    """the note transfer_hair_textures leaves next to the maps it made for `style`, or None."""
    p = os.path.join(CACHE, style.replace('_prefab', '') + '_base_00.synth.json')
    return json.load(open(p)) if os.path.exists(p) else None


def style_has_own_textures(style):
    """EVERY's own maps of the style are in the client data (not made by transfer_hair_textures)."""
    return style_has_textures(style) and synth_note(style) is None


def uv_raster(uv3, W, H):
    """UV-space raster of triangles given by their corner UVs (T, 3, 2) -> (H, W) triangle index (-1 where none) and (H, W, 3) barycentrics."""
    tid = np.full((H, W), -1)
    bar = np.zeros((H, W, 3))
    edge = []
    for k, t in enumerate(uv3):
        tu, tv = t[:, 0] - np.floor(t[:, 0].min() + 1e-6), t[:, 1] - np.floor(t[:, 1].min() + 1e-6)
        xs, ys = tu * W, (1 - tv) * H
        for a, b in ((0, 1), (1, 2), (2, 0)):
            n = int(np.ceil(np.hypot(xs[b] - xs[a], ys[b] - ys[a]))) + 1
            f = np.linspace(0, 1, n + 1)
            L = np.zeros((n + 1, 3))
            L[:, a], L[:, b] = 1 - f, f
            edge.append((k, np.floor(L @ xs).astype(int) % W, np.floor(L @ ys).astype(int) % H, L))
        x0, x1 = int(np.floor(xs.min())), int(np.ceil(xs.max()))
        y0, y1 = int(np.floor(ys.min())), int(np.ceil(ys.max()))
        det = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(det) < 1e-12:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / det
        l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / det
        l2 = 1 - l0 - l1
        inside = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
        if not inside.any():
            continue
        X = np.floor(gx[inside]).astype(int) % W
        Y = np.floor(gy[inside]).astype(int) % H
        tid[Y, X] = k
        bar[Y, X] = np.stack([l0[inside], l1[inside], l2[inside]], 1)
    for k, X, Y, L in edge:
        free = tid[Y, X] < 0
        tid[Y[free], X[free]] = k
        bar[Y[free], X[free]] = L[free]
    return tid, bar


def hair_card_tris(meshes):
    """the hair-material triangles of EVERY hair meshes (no `_hac_` decorations, no `_02_999_` nape skin) -> corner positions, normals, UVs: (T, 3, 3), (T, 3, 3), (T, 3, 2)."""
    P, N, U = [], [], []
    for me in meshes:
        for tris, mat in me['subs']:
            if '_hac_' in mat or '_02_999_' in mat:
                continue
            tris = np.asarray(tris, int).reshape(-1, 3)
            P.append(me['pos'][tris])
            N.append(me['nrm'][tris])
            U.append(me['uv'][tris])
    return np.vstack(P), np.vstack(N), np.vstack(U)


def strand_dirs(P, U):
    """unit 3D direction of increasing V on each triangle (EVERY's strands run along V)."""
    e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    d1, d2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    B = (e2 * d1[:, :1] - e1 * d2[:, :1]) / np.where(np.abs(det) < 1e-12, np.inf, det)[:, None]
    return B / np.maximum(np.linalg.norm(B, axis=1, keepdims=True), 1e-12)


def closest_barycentric(p, a, b, c):
    """barycentrics of the point of triangle abc closest to p (all (..., 3); Ericson's regions)."""
    ab, ac = b - a, c - a
    dot = lambda x, y: (x * y).sum(-1)
    d1, d2 = dot(ab, p - a), dot(ac, p - a)
    d3, d4 = dot(ab, p - b), dot(ac, p - b)
    d5, d6 = dot(ab, p - c), dot(ac, p - c)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    with np.errstate(divide='ignore', invalid='ignore'):
        den = va + vb + vc
        v, w = vb / den, vc / den
        L = np.stack([1 - v - w, v, w], -1)
        wbc = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        m = (va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0)
        L[m] = np.stack([0 * wbc, 1 - wbc, wbc], -1)[m]
        wac = d2 / (d2 - d6)
        m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
        L[m] = np.stack([1 - wac, 0 * wac, wac], -1)[m]
        L[(d6 >= 0) & (d5 <= d6)] = (0, 0, 1)
        vab = d1 / (d1 - d3)
        m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
        L[m] = np.stack([1 - vab, vab, 0 * vab], -1)[m]
        L[(d3 >= 0) & (d4 <= d3)] = (0, 1, 0)
        L[(d1 <= 0) & (d2 <= 0)] = (1, 0, 0)
    L[~np.isfinite(L).all(-1)] = (1, 0, 0)
    return L


def sample_wrap(T, uv):
    """bilinear, wrap-mode sample of an (H, W) map at uv (N, 2)."""
    h, w = T.shape
    x = (uv[:, 0] % 1.0) * w - 0.5
    y = (1.0 - uv[:, 1] % 1.0) * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    g = lambda yy, xx: T[yy % h, xx % w]
    return (g(y0, x0) * (1 - fx) * (1 - fy) + g(y0, x0 + 1) * fx * (1 - fy) +
            g(y0 + 1, x0) * (1 - fx) * fy + g(y0 + 1, x0 + 1) * fx * fy)


HAIR_TWINS = {w: (r['method'], r['donor'], {k: r[k] for k in ('back', 'nodeco') if r.get(k)})
              for w, r in HAIR_RECIPES['styles'].items() if r.get('method')}
TRANSFER_METHOD = 16
TRANSFER_PAD = 6
TRANSFER_K = 32
TRANSFER_SOLID = (4, 12)
TRANSFER_ALIGN_CM = 0.5


def hair_transfer(tm, sm, size=512, maps=None, chunk=4096):
    from scipy.spatial import cKDTree
    TP, TN, TU = hair_card_tris(tm)
    SP, SN, SU = hair_card_tris(sm)
    TB, SB = strand_dirs(TP, TU), strand_dirs(SP, SU)
    tid, bar = uv_raster(TU, size, size)
    cov = tid >= 0
    ys, xs = np.nonzero(cov)
    k_, l_ = tid[ys, xs], bar[ys, xs]
    p = np.einsum('nk,nkd->nd', l_, TP[k_])
    n = np.einsum('nk,nkd->nd', l_, TN[k_])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    area = 0.5 * np.linalg.norm(np.cross(SP[:, 1] - SP[:, 0], SP[:, 2] - SP[:, 0]), axis=1)
    ns = np.maximum(1, np.ceil(area / 0.04)).astype(int)
    sid = np.repeat(np.arange(len(SP)), ns)
    rng = np.random.default_rng(3)
    r1, r2 = rng.random(len(sid)), rng.random(len(sid))
    sq = np.sqrt(r1)
    kd = cKDTree(np.einsum('nk,nkd->nd', np.stack([1 - sq, sq * (1 - r2), sq * r2], 1), SP[sid]))
    tri = np.zeros(len(p), int)
    L = np.zeros((len(p), 3))
    dist = np.full(len(p), np.inf)
    for c0 in range(0, len(p), chunk):
        pc, nc = p[c0:c0 + chunk], n[c0:c0 + chunk]
        _, nb = kd.query(pc, k=TRANSFER_K)
        cand = sid[nb]
        Lc = closest_barycentric(pc[:, None], SP[cand, 0], SP[cand, 1], SP[cand, 2])
        q = np.einsum('nkj,nkjd->nkd', Lc, SP[cand])
        d = np.linalg.norm(q - pc[:, None], axis=2)
        sn = np.einsum('nkj,nkjd->nkd', Lc, SN[cand])
        d[(sn * nc[:, None]).sum(-1) <= 0] = np.inf
        cos = np.abs((SB[cand] * TB[k_[c0:c0 + chunk]][:, None]).sum(-1))
        j = np.argmin(d + TRANSFER_ALIGN_CM * (1 - cos), 1)
        r = np.arange(len(pc))
        tri[c0:c0 + chunk], L[c0:c0 + chunk], dist[c0:c0 + chunk] = cand[r, j], Lc[r, j], d[r, j]
    ok = np.isfinite(dist)
    matched = np.zeros((size, size), bool)
    matched[ys[ok], xs[ok]] = True
    stats = {'matched': float(ok.mean()), 'dist_med': float(np.median(dist[ok])) if ok.any() else None,
             'align': float(np.abs((TB[k_[ok]] * SB[tri[ok]]).sum(1)).mean()) if ok.any() else None}
    uv = np.full((size, size, 2), np.nan)
    uv[ys[ok], xs[ok]] = np.einsum('nk,nkd->nd', L[ok], SU[tri[ok]])
    out = {name: np.where(matched, sample_wrap(T, np.nan_to_num(uv.reshape(-1, 2))).reshape(size, size), 0.0)
           for name, T in (maps or {}).items()}
    return out, matched, cov, stats, uv


def hair_cards(meshes):
    """card number of every hair-material triangle, in hair_card_tris' order: a card is a set of triangles joined through shared vertices of one mesh."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    out, base = [], 0
    for me in meshes:
        for tris, mat in me['subs']:
            if '_hac_' in mat or '_02_999_' in mat:
                continue
            T = np.asarray(tris, int).reshape(-1, 3)
            inc = coo_matrix((np.ones(T.size), (np.repeat(np.arange(len(T)), 3), T.ravel())),
                             shape=(len(T), len(me['pos']))).tocsr()
            n, lab = connected_components(inc @ inc.T, directed=False)
            out.append(lab + base)
            base += n
    return np.concatenate(out)


CARD_FIT_PX = 6.0
CARD_FIT_SHARE = 0.6
CARD_LEVEL_MAX = 0.12
CARD_ISLAND_MIN = 0.2
CARD_SOLID = (1.0, 3.0)
CARD_TIP = 0.2
CARD_TIP_BELOW_CM = 4.0


def card_recipe(style, per_island=None, own_strand=None):
    """how card_copy lays `style` (hair_recipes.json, its defaults where the entry says nothing): (islands: cards sharing a UV island laid as one, own: {'axis_deg', 'drift_band'} to lay cards along their own strands, or None: every card along V)."""
    r, d = HAIR_RECIPES['styles'].get(style, {}), HAIR_RECIPES['defaults']
    islands = r.get('per_island', d['per_island']) if per_island is None else per_island
    o = r.get('own_strand', True) if own_strand is None else own_strand
    own = None if o is False else dict(d['own_strand'], **(o if isinstance(o, dict) else {}))
    return bool(islands), own


CARD_COPY_ISLANDS = {w for w, (mode, _, _) in HAIR_TWINS.items() if mode == 'cards' and card_recipe(w)[0]}


def card_islands(TU, card, size):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    ids = np.unique(card)
    rows, cols = [], []
    for i, c in enumerate(ids):
        tid = uv_raster(TU[card == c], size, size)[0]
        k = np.flatnonzero(tid.ravel() >= 0)
        rows.append(np.full(len(k), i))
        cols.append(k)
    A = coo_matrix((np.ones(sum(len(r) for r in rows)), (np.concatenate(rows), np.concatenate(cols))),
                   shape=(len(ids), size * size)).tocsr()
    n, lab = connected_components(A @ A.T, directed=False)
    return lab[np.searchsorted(ids, card)]


CARD_AXIS_DEG = HAIR_RECIPES['defaults']['own_strand']['axis_deg']


def card_uv_axes(TP, TU, card, size):
    """per hair triangle: the direction (UV pixels, x right / y down) its card's strands run in the map, root -> tip: the image of the card's 3D long axis (pointing down the head) through the triangle's own UV mapping."""
    out = np.full((len(TP), 2), np.nan)
    e1, e2 = TP[:, 1] - TP[:, 0], TP[:, 2] - TP[:, 0]
    d1 = np.stack([(TU[:, 1, 0] - TU[:, 0, 0]) * size, -(TU[:, 1, 1] - TU[:, 0, 1]) * size], 1)
    d2 = np.stack([(TU[:, 2, 0] - TU[:, 0, 0]) * size, -(TU[:, 2, 1] - TU[:, 0, 1]) * size], 1)
    G = np.stack([e1, e2], 2)
    for c in np.unique(card):
        sel = card == c
        P = TP[sel].reshape(-1, 3)
        w, V = np.linalg.eigh(np.cov((P - P.mean(0)).T))
        if w[-1] < CARD_LONG ** 2 * max(w[-2], 1e-9):
            continue
        ax = V[:, -1] * (-np.sign(V[1, -1]) or 1.0)
        g = G[sel]
        coef = np.linalg.solve(np.einsum('tji,tjk->tik', g, g) + 1e-9 * np.eye(2), np.einsum('tji,j->ti', g, ax))
        a = coef[:, :1] * d1[sel] + coef[:, 1:] * d2[sel]
        out[sel] = a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)
    return out


CARD_DRIFT_BAND = tuple(HAIR_RECIPES['defaults']['own_strand']['drift_band'])
CARD_SIDE_THICK = (8.0, 12)
CARD_SIDE_ENDS = (0.05, 0.85)


def card_drift_across(cy, cx, axis, band=CARD_DRIFT_BAND):
    from scipy.ndimage import gaussian_filter, distance_transform_edt, maximum_filter
    from scipy.sparse import coo_matrix, identity
    from scipy.sparse.linalg import spsolve
    perp = np.array([-axis[1], axis[0]])
    straight = (cx - cx.mean()) * perp[0] + (cy - cy.mean()) * perp[1]
    drift = np.array([axis[0], 0.0])
    if np.linalg.norm(drift) < 1e-6:
        return straight
    y0, x0 = cy.min() - 2, cx.min() - 2
    H, W = cy.max() - y0 + 3, cx.max() - x0 + 3
    ly, lx = cy - y0, cx - x0
    M = np.zeros((H, W), bool)
    M[ly, lx] = True
    idx = np.full((H, W), -1)
    idx[ly, lx] = np.arange(len(cy))
    pad = np.pad(M, 1)
    bnd = M & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    thick = maximum_filter(distance_transform_edt(M), 2 * CARD_SIDE_THICK[1] + 1)
    sm = gaussian_filter(M.astype(float), 1.5)
    gy, gx = np.gradient(sm)
    sa = (cx * axis[0] + cy * axis[1]).astype(float)
    sa = (sa - sa.min()) / max(np.ptp(sa), 1e-6)
    by, bx = np.nonzero(bnd & (thick >= CARD_SIDE_THICK[0]))
    n = -np.stack([gx[by, bx], gy[by, bx]], 1)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    fb = sa[idx[by, bx]]
    side = (np.abs(n @ perp) > np.abs(n @ axis)) & (fb > CARD_SIDE_ENDS[0]) & (fb < CARD_SIDE_ENDS[1])
    down = side & ((n @ drift) > 0)
    up = side & ((n @ drift) < 0)
    if not down.any() or not up.any():
        return straight
    E = np.ones((H, W), bool)
    E[by[down], bx[down]] = False
    dd = distance_transform_edt(E)[ly, lx]
    E[:] = True
    E[by[up], bx[up]] = False
    du = distance_transform_edt(E)[ly, lx]
    u = dd / np.maximum(dd + du, 1e-6)
    t = np.clip((u - band[0]) / (band[1] - band[0]), 0, 1)
    w = t * t * (3 - 2 * t)
    z = (1 - w) * complex(0.0, 1.0) ** 2 + w * complex(axis[0], axis[1]) ** 2
    ang = np.angle(z) / 2
    d = np.stack([np.cos(ang), np.sin(ang)], 1)
    d *= np.where(d @ axis < 0, -1.0, 1.0)[:, None]
    nrm = np.stack([-d[:, 1], d[:, 0]], 1)
    rows, cols, g = [], [], []
    for oy, ox in ((0, 1), (1, 0)):
        a = idx[:H - oy, :W - ox]
        b = idx[oy:, ox:]
        k = (a >= 0) & (b >= 0)
        rows.append(a[k])
        cols.append(b[k])
        g.append(((nrm[a[k]] + nrm[b[k]]) / 2) @ np.array([ox, oy], float))
    i, j, g = np.concatenate(rows), np.concatenate(cols), np.concatenate(g)
    N, Ne = len(cy), len(i)
    D = coo_matrix((np.r_[-np.ones(Ne), np.ones(Ne)], (np.r_[np.arange(Ne), np.arange(Ne)], np.r_[i, j])),
                   shape=(Ne, N)).tocsr()
    eps = 1e-4
    psi = spsolve((D.T @ D + eps * identity(N)).tocsc(), D.T @ g + eps * straight)
    return psi - psi.mean()


def card_copy(tm, sm, maps, matched, uv, size, islands=False, own=None):
    from scipy.ndimage import distance_transform_edt, label
    TP, TN, TU = hair_card_tris(tm)
    SP, SN, SU = hair_card_tris(sm)
    card = hair_cards(tm)
    uvax = card_uv_axes(TP, TU, card, size)
    if islands:
        card = card_islands(TU, card, size)
    tid = uv_raster(TU, size, size)[0]
    Hs, Ws = maps['grey'].shape
    stid = uv_raster(SU, Ws, Hs)[0]
    slab, sn = label(stid >= 0, np.ones((3, 3)))
    TB, SB = strand_dirs(TP, TU), strand_dirs(SP, SU)
    sobj = []
    for k in range(1, sn + 1):
        yy, xx = np.nonzero(slab == k)
        up = SB[stid[yy, xx], 1].mean()
        sobj.append((yy.min(), yy.max(), xx.min(), xx.max(), up, len(yy)))
    out = {k: np.zeros((size, size)) for k in maps}
    done = np.zeros((size, size), bool)
    ys, xs = np.nonzero(matched)
    U = uv[ys, xs]
    spx = (U[:, 0] % 1.0) * Ws
    spy = (1.0 - U[:, 1] % 1.0) * Hs
    vote = slab[np.clip(spy.astype(int), 0, Hs - 1), np.clip(spx.astype(int), 0, Ws - 1)]
    mcard = np.full((size, size), -1)
    mcard[tid >= 0] = card[tid[tid >= 0]]
    mvote = np.zeros((size, size), int)
    mvote[ys, xs] = vote
    nearest = {}
    stats = {'fit': 0, 'layout': 0}
    laid = np.zeros((size, size), bool)
    along = np.zeros((size, size))
    area = np.array([o[5] for o in sobj])
    big = [int(k) + 1 for k in np.argsort(-area) if area[k] >= CARD_ISLAND_MIN * area.max()]
    level = []
    for c in np.unique(card):
        cy, cx = np.nonzero(mcard == c)
        if not len(cy):
            continue
        v = mvote[cy, cx]
        v = v[v > 0]
        best = np.bincount(v, minlength=sn + 1).argmax() if len(v) else 0
        px = py = None
        a2 = uvax[tid[cy, cx]]
        ok = np.isfinite(a2).all(1)
        axis = None
        if ok.mean() > 0.5:
            ang = np.arctan2(a2[ok, 1], a2[ok, 0])
            m2 = np.exp(2j * ang).mean()
            if abs(m2) > 0.5:
                ax = np.array([math.cos(np.angle(m2) / 2), math.sin(np.angle(m2) / 2)])
                ax *= np.sign((a2[ok] @ ax).mean()) or 1.0
                if own and math.degrees(math.acos(min(abs(ax[1]), 1.0))) > own['axis_deg']:
                    axis = ax
        if axis is None and len(v) and (v == best).mean() >= CARD_FIT_SHARE:
            k = (mcard[ys, xs] == c) & (vote == best)
            X = np.stack([(xs[k] + 0.5) / size, 1 - (ys[k] + 0.5) / size, np.ones(k.sum())], 1)
            Y = U[k]
            med = np.median(Y, 0)
            Y = med + ((Y - med + 0.5) % 1.0 - 0.5)
            w = np.ones(len(X), bool)
            for _ in range(3):
                A = np.linalg.lstsq(X[w], Y[w], rcond=None)[0]
                r = np.linalg.norm((X @ A - Y) * [Ws, Hs], axis=1)
                w = r <= np.percentile(r, 75)
            if np.median(r) < CARD_FIT_PX:
                Xa = np.stack([(cx + 0.5) / size, 1 - (cy + 0.5) / size, np.ones(len(cy))], 1) @ A
                px, py = (Xa[:, 0] % 1.0) * Ws, (1.0 - Xa[:, 1] % 1.0) * Hs
                stats['fit'] += 1
        if px is None:
            if best not in big:
                best = big[0]
            y0, y1, x0, x1, sup, _ = sobj[best - 1]
            s0, s1 = (y0, y1) if sup > 0 else (y1, y0)
            if axis is None:
                up = TB[tid[cy, cx], 1].mean()
                r0, r1 = (cy.min(), cy.max()) if up > 0 else (cy.max(), cy.min())
                f = (cy - r0) / (r1 - r0) if r1 != r0 else np.zeros(len(cy))
                across = cx - cx.mean()
            else:
                sa = (cx - cx.mean()) * axis[0] + (cy - cy.mean()) * axis[1]
                f = (sa - sa.min()) / max(np.ptp(sa), 1e-6)
                across = card_drift_across(cy, cx, axis, own['drift_band'])
            py = s0 + f * (s1 - s0) + 0.5
            wdt = max(x1 - x0, 1)
            q = across * Ws / size + (x0 + x1) / 2 - x0
            q = np.abs((q + wdt) % (2 * wdt) - wdt)
            px = x0 + q + 0.5
            stats['layout'] += 1
            laid[cy, cx] = True
            along[cy, cx] = f
        iy, ix = np.clip(py.astype(int), 0, Hs - 1), np.clip(px.astype(int), 0, Ws - 1)
        off = slab[iy, ix] != best
        if off.any():
            if best not in nearest:
                nearest[best] = distance_transform_edt(slab != best, return_indices=True)[1]
            ny, nx = nearest[best]
            py[off], px[off] = ny[iy[off], ix[off]] + 0.5, nx[iy[off], ix[off]] + 0.5
        suv = np.stack([px / Ws, 1.0 - py / Hs], 1)
        for k_, T in maps.items():
            out[k_][cy, cx] = sample_wrap(T, suv)
        done[cy, cx] = True
        level.append((cy, cx))
    for c in np.unique(mcard[laid]):
        m = mcard == c
        ml = m & laid
        d = distance_transform_edt(m)[ml]
        top = min(CARD_SOLID[1], d.max())
        lo = min(CARD_SOLID[0], top - 0.5)
        tip = np.clip((1.0 - along[ml]) / CARD_TIP, 0, 1)
        ty = TP[tid[ml], :, 1].mean(1)
        if ty[along[ml] > 1 - CARD_TIP].mean() > HEAD_CENTRE[1] - CARD_TIP_BELOW_CM:
            tip[:] = 1.0
        out['alp'][ml] = np.maximum(out['alp'][ml], np.clip((d - lo) / (top - lo), 0, 1) * tip)
    shown = done & (out['alp'] > 0.5)
    if shown.any():
        mean = out['grey'][shown].mean()
        for cy, cx in level:
            m = shown[cy, cx]
            if m.any():
                out['grey'][cy, cx] += np.clip(mean - out['grey'][cy, cx][m].mean(), -CARD_LEVEL_MAX, CARD_LEVEL_MAX)
    return out, done, laid, stats


def seam_jumps(meshes, grey, alp, near=0.25, samples=20000, seed=5):
    from scipy.ndimage import gaussian_filter, sobel
    from scipy.spatial import cKDTree
    P, N, U = hair_card_tris(meshes)
    card = hair_cards(meshes)
    H, W = grey.shape
    tid, bar = uv_raster(U, W, H)
    ok = (tid >= 0) & (alp > 0.5)
    ys, xs = np.nonzero(ok)
    if len(ys) < 10:
        return {'grey': None, 'angle': None, 'pairs': 0}
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(ys), min(samples, len(ys)), replace=False)
    ys, xs = ys[pick], xs[pick]
    k, l = tid[ys, xs], bar[ys, xs]
    p = np.einsum('nk,nkd->nd', l, P[k])
    n = np.einsum('nk,nkd->nd', l, N[k])
    gx, gy = sobel(grey, 1), sobel(grey, 0)
    jxx, jyy, jxy = (gaussian_filter(a, 3) for a in (gx * gx, gy * gy, gx * gy))
    th = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
    d2 = np.stack([np.cos(th[ys, xs]), np.sin(th[ys, xs])], 1)
    e1, e2 = P[k, 1] - P[k, 0], P[k, 2] - P[k, 0]
    du1, du2 = (U[k, 1] - U[k, 0]) * W, (U[k, 2] - U[k, 0]) * W
    dv1, dv2 = -(U[k, 1] - U[k, 0]) * H, -(U[k, 2] - U[k, 0]) * H
    det = du1[:, 0] * dv2[:, 1] - du2[:, 0] * dv1[:, 1]
    det = np.where(np.abs(det) < 1e-9, np.inf, det)
    Px = (e1 * dv2[:, 1:] - e2 * dv1[:, 1:]) / det[:, None]
    Py = (e2 * du1[:, :1] - e1 * du2[:, :1]) / det[:, None]
    d3 = d2[:, :1] * Px + d2[:, 1:] * Py
    d3 /= np.maximum(np.linalg.norm(d3, axis=1, keepdims=True), 1e-12)
    pairs = cKDTree(p).query_pairs(near, output_type='ndarray')
    if not len(pairs):
        return {'grey': None, 'angle': None, 'pairs': 0}
    a, b = pairs[:, 0], pairs[:, 1]
    keep = (card[k[a]] != card[k[b]]) & ((n[a] * n[b]).sum(1) > 0.5)
    a, b = a[keep], b[keep]
    g = grey[ys, xs]
    return {'grey': float(np.abs(g[a] - g[b]).mean()) if len(a) else None,
            'angle': float((1 - np.abs((d3[a] * d3[b]).sum(1))).mean()) if len(a) else None,
            'pairs': int(len(a))}


BACK_SCALP_CM = 12.0
SHOWN_ALPHA = 0.4


def donor_surface(girl, source, s, t):
    """a donor style's placed meshes and its maps {'grey', 'alp', 'spe'} (H, W) 0..1."""
    if not style_has_own_textures(source):
        raise SystemExit('every_head: transfer source %s has no maps of its own' % source)
    if source[1] == girl:
        sm = every_style_meshes(load_hairs(girl)[source], s, t)
    else:
        s2, t2, _ = fit_similarity(every_meshes(load_every(source[1])), source[1])
        sm = every_style_meshes(load_hairs(source[1])[source], s2, t2)
    return sm, cache_maps(source)


def cache_maps(style):
    """a style's hair maps in CACHE (its own, or made by transfer_hair_textures) as {'grey', 'alp', 'spe'} (H, W) 0..1."""
    from PIL import Image
    sstem = style.replace('_prefab', '')
    ld = lambda k: np.asarray(Image.open(os.path.join(CACHE, '%s_base_00_%s.png' % (sstem, k))).convert('RGBA'), float) / 255
    maps = {'grey': ld('bsm_alp')[..., 0]}
    maps['alp'] = ld('alp')[..., 0] if os.path.exists(os.path.join(CACHE, sstem + '_base_00_alp.png')) else ld('bsm_alp')[..., 3]
    maps['spe'] = ld('spe')[..., 0] if os.path.exists(os.path.join(CACHE, sstem + '_base_00_spe.png')) else np.zeros((8, 8))
    return maps


def transfer_maps(girl, target, source, s, t, mode='first', back=None, size=512, per_island=None, own_strand=None,
                  split=True):
    """grey / opacity / specular for the EVERY style `target` (whose own maps are not in the client data) taken over from `source`, a style that has its own maps, by the closest same-facing point of its card surface (hair_transfer)."""
    from scipy.ndimage import binary_dilation, distance_transform_edt
    islands, own_lay = card_recipe(target, per_island, own_strand)
    tm = every_style_meshes(original_layout(load_hairs(girl)[target]), s, t)
    sm, maps = donor_surface(girl, source, s, t)
    out, matched, cov, stats, uv = hair_transfer(tm, sm, size, maps)
    laid = np.zeros_like(cov)
    own = np.ones_like(cov) if mode == 'first' else np.zeros_like(cov)
    cstats = {}
    if mode == 'cards':
        cards, done, laid, cstats = card_copy(tm, sm, maps, matched, uv, size, islands, own_lay)
        for k in out:
            out[k] = np.where(done, cards[k], out[k])
        matched = matched | done
    if back:
        bm, bmaps = donor_surface(girl, back, s, t)
        bout, bmatched = hair_transfer(tm, bm, size, bmaps)[:2]
        TP, _, TU = hair_card_tris(tm)
        card = hair_cards(tm)
        scalp = np.array([np.linalg.norm(TP[card == c].reshape(-1, 3) - HEAD_CENTRE, axis=1).mean() < BACK_SCALP_CM
                          and TP[card == c][..., 2].mean() < HEAD_CENTRE[2] for c in range(card.max() + 1)])
        tid = uv_raster(TU, size, size)[0]
        region = (tid >= 0) & scalp[card[np.maximum(tid, 0)]] & bmatched
        for k in out:
            out[k] = np.where(region, bout[k], out[k])
        laid &= ~region
        own |= region
        matched |= region
        cstats['back_texels'] = int(region.sum())
    shown = matched & (out['alp'] > SHOWN_ALPHA)
    if shown.any():
        _, (iy, ix) = distance_transform_edt(~shown, return_indices=True)
        dark = matched & ~shown
        for k in ('grey', 'spe'):
            out[k][dark] = out[k][iy[dark], ix[dark]]
        TU_ = hair_card_tris(tm)[2]
        tid_ = uv_raster(TU_, size, size)[0]
        card = np.where(tid_ >= 0, hair_cards(tm)[np.maximum(tid_, 0)], -1)
        mean = out['grey'][shown].mean()
        for c in np.unique(card[shown & own & (card >= 0)]):
            m = card == c
            lift = np.clip(mean - out['grey'][m & shown].mean(), 0, CARD_LEVEL_MAX)
            if lift > 0:
                out['grey'][m & own] += lift
    region = binary_dilation(cov, iterations=TRANSFER_PAD)
    if matched.any():
        _, (iy, ix) = distance_transform_edt(~matched, return_indices=True)
        fill = region & ~matched
        for a in out.values():
            a[fill] = a[iy[fill], ix[fill]]
            a[~region] = 0
    depth = distance_transform_edt(cov)
    ramp = np.clip((depth - TRANSFER_SOLID[0]) / (TRANSFER_SOLID[1] - TRANSFER_SOLID[0]), 0, 1)
    out['alp'] = np.where(laid, out['alp'], np.maximum(out['alp'], ramp))
    bangs = HAIR_RECIPES['styles'].get(target, {}).get('bangs_before') if split and mode == 'cards' else None
    if bangs:
        before = transfer_maps(girl, target, source, s, t, mode, back, size, False, False, split=False)[0]
        region = bangs_split(tm, bangs['cards'], size)
        for k in out:
            out[k] = np.where(region, before[k], out[k])
        cstats['bangs_before_texels'] = int(region.sum())
    note = {'source': source, 'mode': mode, 'back': back, 'method': TRANSFER_METHOD,
            'islands': islands, 'own_strand': own_lay is not None, 'bangs_before': bangs['cards'] if bangs else None,
            'texels': int(cov.sum()),
            'filled': int((cov & ~matched).sum()), **stats, **cstats, 'seams': seam_jumps(tm, out['grey'], out['alp'])}
    return out, note


def bangs_split(tm, cards, size=512):
    from scipy.ndimage import distance_transform_edt
    _, _, TU = hair_card_tris(tm)
    card = hair_cards(tm)
    grp = card_islands(TU, card, size)
    want = set(np.unique(grp[np.isin(card, cards)]).tolist())
    whole = set(np.unique(card[np.isin(grp, list(want))]).tolist())
    if whole != set(cards):
        raise SystemExit('every_head: bangs_before cards %s are not whole island groups (the groups hold %s)'
                         % (sorted(cards), sorted(whole)))
    tid = uv_raster(TU, size, size)[0]
    g = np.where(tid >= 0, grp[np.maximum(tid, 0)], -1)
    _, (iy, ix) = distance_transform_edt(g < 0, return_indices=True)
    return np.isin(g[iy, ix], list(want))


CARD_LONG = 2.5
FIELD_METHOD = 12
FIELD_PX_PER_DEG = 8
FIELD_MIRROR_CM = 1.0
FIELD_PAD = 4
FIELD_SOLID = (1.0, 3.0)
FIELD_FLOW_COS = 0.7
FIELD_FLOW_MIN_CM = 2.0
FIELD_SEEN_PX = 30
FIELD_TIP = 0.15


FIELD_CARDS = {w: r['field_paint']['cards'] for w, r in HAIR_RECIPES['styles'].items() if r.get('field_paint')}


FIELD_SHARED_OK = {w for w, r in HAIR_RECIPES['styles'].items() if (r.get('field_paint') or {}).get('shared_ok')}


def card_along(TP, TU, sel, size):
    """the texels of one card's UV island (rows, cols, surface points) and each texel's place along the card, 0 at the root .. 1 at the tip."""
    tid, bar = uv_raster(TU[sel], size, size)
    ys, xs = np.nonzero(tid >= 0)
    p = np.einsum('nk,nkd->nd', bar[ys, xs], TP[sel][tid[ys, xs]])
    if len(ys) < 3:
        return ys, xs, p, np.zeros(len(ys))
    X = np.stack([xs + 0.5, ys + 0.5], 1)
    c = X.mean(0)
    ev, V = np.linalg.eigh(np.cov((X - c).T))
    G = np.linalg.lstsq(np.c_[X - c, np.ones(len(X))], np.c_[p[:, 1], -np.linalg.norm(p - HEAD_CENTRE, axis=1)],
                        rcond=None)[0][:2]
    g = G[:, 0] if np.linalg.norm(G[:, 0]) * np.ptp(X, 0).max() > 0.5 else G[:, 1]
    g = -g / max(np.linalg.norm(g), 1e-12)
    a = V[:, 1] * np.sign(V[:, 1] @ g or 1.0) if ev[1] > CARD_LONG ** 2 * max(ev[0], 1e-9) else g
    s = (X - c) @ a
    return ys, xs, p, (s - s.min()) / max(np.ptp(s), 1e-6)


def head_angles(p):
    """azimuth (deg, 0 straight behind the head, + to her left) and polar angle (deg from the top) of points round HEAD_CENTRE, and their distance from it."""
    d = p - HEAD_CENTRE
    r = np.linalg.norm(d, axis=-1)
    th = np.degrees(np.arccos(np.clip(d[..., 1] / np.maximum(r, 1e-9), -1, 1)))
    return np.degrees(np.arctan2(d[..., 0], -d[..., 2])), th, r


def field_donor(girl, style):
    """the intact EVERY style a field-painted style takes its strands and sheen from: the best same-girl donor of `rank_donors` (overall shape, surface distance, fringe, shared cards)."""
    p = os.path.join(OUT, 'donors_%s.json' % girl)
    ranked = json.load(open(p)).get(style, []) if os.path.exists(p) else []
    same = [c['donor'] for c in ranked if c['donor'][1] == girl]
    return same[0] if same else None


def donor_field(girl, donor, s, t):
    from PIL import Image
    stem = donor.replace('_prefab', '')
    ld = lambda k: np.asarray(Image.open(os.path.join(CACHE, '%s_base_00_%s.png' % (stem, k))).convert('RGBA'), float) / 255
    src = {'grey': ld('bsm_alp')[..., 0]}
    ap = os.path.join(CACHE, stem + '_base_00_alp.png')
    alp = ld('alp')[..., 0] if os.path.exists(ap) else ld('bsm_alp')[..., 3]
    sp = os.path.join(CACHE, stem + '_base_00_spe.png')
    src['spe'] = ld('spe')[..., 0] if os.path.exists(sp) else np.zeros((8, 8))
    if donor[1] == girl:
        tm = every_style_meshes(load_hairs(girl)[donor], s, t)
    else:
        s2, t2, _ = fit_similarity(every_meshes(load_every(donor[1])), donor[1])
        tm = every_style_meshes(load_hairs(donor[1])[donor], s2, t2)
    TP, TN, TU = hair_card_tris(tm)
    ph, th, r = head_angles(TP)
    keep = np.ptp(ph, 1) < 90
    P = np.stack([ph[keep], -th[keep], r[keep]], -1).reshape(-1, 3)
    A = np.zeros(alp.shape + (4,))
    A[..., 3] = alp * HAIR_ALPHA_GAIN
    me = dict(pos=P, nrm=np.tile([0.0, 0.0, 1.0], (len(P), 1)), uv=TU[keep].reshape(-1, 2),
              tris=np.arange(len(P)).reshape(-1, 3), cull=False, alpha=A)
    Hh, Ww = 180 * FIELD_PX_PER_DEG, 360 * FIELD_PX_PER_DEG
    mid, _, uvb, _ = raster([me], 0.0, np.array([0.0, -90.0, 0.0]), 90.0, (Ww, Hh), ss=1)
    hit = mid >= 0
    out = {}
    for k, a in src.items():
        f = np.full((Hh, Ww), np.nan)
        f[hit] = sample_wrap(a, uvb[hit])
        for col in range(Ww):
            ok = np.isfinite(f[:, col])
            if ok.any():
                f[:, col] = np.interp(np.arange(Hh), np.nonzero(ok)[0], f[ok, col])
        f = np.where(np.isfinite(f), f, np.nanmean(f))
        out[k] = 0.5 * (f + f[:, ::-1])
    return out, float(hit.mean())


def field_at(field, p):
    """cubic read of a donor field at the directions of points p (bilinear softened the strands)."""
    from scipy.ndimage import map_coordinates
    ph, th, _ = head_angles(p)
    return map_coordinates(field, [th * FIELD_PX_PER_DEG - 0.5, (ph + 180.0) * FIELD_PX_PER_DEG - 0.5],
                           order=3, mode='nearest')


FIELD_VIEWS = [(math.radians(a), 0.0) for a in range(0, 360, 45)] + [(0.0, math.pi / 2)]


def seen_texels(meshes, alp, size=512, px=320):
    """texels of a style's hair cards seen (alpha tested) from FIELD_VIEWS round the head."""
    TP, TN, TU = hair_card_tris(meshes)
    A = np.zeros(alp.shape + (4,))
    A[..., 3] = alp * HAIR_ALPHA_GAIN
    me = dict(pos=TP.reshape(-1, 3), nrm=TN.reshape(-1, 3), uv=TU.reshape(-1, 2),
              tris=np.arange(3 * len(TP)).reshape(-1, 3), cull=False, alpha=A)
    c = TP.reshape(-1, 3).mean(0)
    half = np.ptp(TP.reshape(-1, 3), 0).max() / 2 * 1.05
    seen = np.zeros((size, size), bool)
    for yaw, pitch in FIELD_VIEWS:
        mid, _, uvb, _ = raster([me], yaw, c, half, (px, px), ss=1, pitch=pitch)
        u, v = uvb[mid >= 0, 0], uvb[mid >= 0, 1]
        seen[((1 - v % 1) * size).astype(int).clip(0, size - 1), ((u % 1) * size).astype(int).clip(0, size - 1)] = True
    return seen


def seen_cards(meshes, alp, px=320):
    """per hair card (hair_cards numbering): pixels it shows (alpha tested) from FIELD_VIEWS."""
    TP, TN, TU = hair_card_tris(meshes)
    card = hair_cards(meshes)
    A = np.zeros(alp.shape + (4,))
    A[..., 3] = alp * HAIR_ALPHA_GAIN
    ids = np.unique(card)
    ms = []
    for c in ids:
        sel = card == c
        ms.append(dict(pos=TP[sel].reshape(-1, 3), nrm=TN[sel].reshape(-1, 3), uv=TU[sel].reshape(-1, 2),
                       tris=np.arange(3 * sel.sum()).reshape(-1, 3), cull=False, alpha=A))
    P = TP.reshape(-1, 3)
    c0, half = P.mean(0), np.ptp(P, 0).max() / 2 * 1.05
    out = {}
    for yaw, pitch in FIELD_VIEWS:
        mid = raster(ms, yaw, c0, half, (px, px), ss=1, pitch=pitch)[0]
        k, n = np.unique(mid[mid >= 0], return_counts=True)
        for i, m in zip(k, n):
            out[int(ids[i])] = out.get(int(ids[i]), 0) + int(m)
    return out


def card_vertices(meshes):
    """per card (hair_cards numbering): {mesh index: vertex ids}."""
    out, base = {}, 0
    card = hair_cards(meshes)
    for mi, me in enumerate(meshes):
        for tris, mat in me['subs']:
            if '_hac_' in mat or '_02_999_' in mat:
                continue
            T = np.asarray(tris, int).reshape(-1, 3)
            lab = card[base:base + len(T)]
            base += len(T)
            for c in np.unique(lab):
                out.setdefault(int(c), {}).setdefault(mi, set()).update(np.unique(T[lab == c]).tolist())
    return {c: {mi: np.array(sorted(v)) for mi, v in d.items()} for c, d in out.items()}


def field_paint(girl, style, maps, s, t, size=512, log=print, solid=None, listed=None, donor=None):
    from scipy.ndimage import binary_dilation, distance_transform_edt
    listed = FIELD_CARDS.get(style, []) if listed is None else listed
    donor = (field_donor(girl, style) if listed else None) if donor is None else donor
    tm = every_style_meshes(original_layout(load_hairs(girl)[style]), s, t)
    TP, TN, TU = hair_card_tris(tm)
    cardt = hair_cards(tm)
    cards = {}
    for c in np.unique(cardt):
        ys, xs, p, f = card_along(TP, TU, cardt == c, size)
        if len(ys):
            cards[int(c)] = (ys, xs, p, f)
    paint, across, val = [], [], {}
    if donor is not None:
        field, reached = donor_field(girl, donor, s, t)

        def flow_ok(c):
            ys, xs, p, f = cards[c]
            d = p[f > 0.8].mean(0) - p[f < 0.2].mean(0) if len(p) > 20 else np.zeros(3)
            u = p.mean(0) - HEAD_CENTRE
            u /= max(np.linalg.norm(u), 1e-9)
            e = np.array([0.0, -1.0, 0.0]) + u * u[1]
            e /= max(np.linalg.norm(e), 1e-9)
            return not (np.linalg.norm(d) > FIELD_FLOW_MIN_CM and abs(d @ e) / np.linalg.norm(d) < FIELD_FLOW_COS)
        own = {}
        for c, (ys, xs, p, f) in cards.items():
            for k in (ys * size + xs).tolist():
                own.setdefault(k, []).append(c)
        todo = [c for c in listed if c in cards]
        for c in todo:
            if c in val or c in across:
                continue
            if not flow_ok(c):
                across.append(c)
                continue
            val[c] = (field_at(field['grey'], cards[c][2]), field_at(field['spe'], cards[c][2]))
            ys, xs = cards[c][:2]
            vc = dict(zip((ys * size + xs).tolist(), val[c][0]))
            for o in {o for k in vc for o in own[k]} - {c}:
                if o in val or o in todo or not flow_ok(o):
                    continue
                oy, ox, op = cards[o][:3]
                mirrored = np.linalg.norm(op.mean(0) * [-1, 1, 1] - cards[c][2].mean(0)) < FIELD_MIRROR_CM
                if mirrored and abs(len(oy) - len(ys)) <= 0.1 * len(ys):
                    todo.append(o)
        paint = sorted(val)
    owners = np.zeros((size, size), int)
    for ys, xs, p, f in cards.values():
        np.add.at(owners, (ys, xs), 1)
    occ = binary_dilation(owners > 0, iterations=FIELD_PAD)

    moves, unplaced = {}, []
    vis = seen_cards(tm, maps['alp'])
    keep_seen = {c for c in cards if c not in val and vis.get(c, 0) >= FIELD_SEEN_PX and style not in FIELD_SHARED_OK}
    flat = {c: set((v[0] * size + v[1]).tolist()) for c, v in cards.items()}

    def place(c):
        """card c moved to free space of the map (FIELD_PAD round it) -> True, or False if none."""
        ys, xs = cards[c][:2]
        h, w = np.ptp(ys) + 1 + 2 * FIELD_PAD, np.ptp(xs) + 1 + 2 * FIELD_PAD
        if h > size // 2 or w > size // 2:
            return False
        sat = np.pad(occ.astype(int).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        tot = sat[h:, w:] - sat[:-h, w:] - sat[h:, :-w] + sat[:-h, :-w]
        free = np.argwhere(tot == 0)
        if not len(free):
            return False
        y0, x0 = free[0]
        dy, dx = int(y0 + FIELD_PAD - ys.min()), int(x0 + FIELD_PAD - xs.min())
        moves[c] = (dy, dx)
        occ[y0:y0 + h, x0:x0 + w] = True
        flat[c] = set(((ys + dy) * size + xs + dx).tolist())
        return True
    for c in sorted(paint, key=lambda c: -len(cards[c][0])):
        for o in sorted((o for o in keep_seen if flat[o] & flat[c]), key=lambda o: len(flat[o])):
            if not flat[o] & flat[c]:
                continue
            if len(flat[o]) < len(flat[c]) and o not in moves and place(o):
                continue
            if c not in moves and place(c):
                break
            unplaced.append(c)
            break
    paint = [c for c in paint if c not in unplaced]
    out = {k: v.copy() for k, v in maps.items()}
    for c, (dy, dx) in moves.items():
        ys, xs = cards[c][:2]
        for k in out:
            out[k][ys + dy, xs + dx] = maps[k][ys, xs]
    seen = seen_texels(tm, maps['alp'], size)
    shift = 0.0
    if paint:
        old, new = [], []
        for c in paint:
            ys, xs = cards[c][:2]
            m = seen[ys, xs]
            old.append(maps['grey'][ys, xs][m])
            new.append(val[c][0][m])
        old, new = np.concatenate(old), np.concatenate(new)
        shift = float(old.mean() - new.mean()) if len(old) else 0.0
    acc = {k: np.zeros((size, size)) for k in ('grey', 'spe')}
    cnt = np.zeros((size, size))
    painted = np.zeros((size, size), bool)
    for c in paint:
        ys, xs = cards[c][:2]
        dy, dx = moves.get(c, (0, 0))
        np.add.at(acc['grey'], (ys + dy, xs + dx), val[c][0] + shift)
        np.add.at(acc['spe'], (ys + dy, xs + dx), val[c][1])
        np.add.at(cnt, (ys + dy, xs + dx), 1)
        painted[ys + dy, xs + dx] = True
    for k in acc:
        out[k] = np.where(painted, np.clip(acc[k] / np.maximum(cnt, 1), 0, 1), out[k])
    cover = np.zeros((size, size), bool)
    keep_alp = unsolid_cards(style) if solid is None else (set() if solid else True)
    for c, (ys, xs, p, f) in cards.items():
        dy, dx = moves.get(c, (0, 0))
        ty, tx = ys + dy, xs + dx
        m = np.zeros((size, size), bool)
        m[ty, tx] = True
        cover |= m
        if keep_alp is True or c in keep_alp:
            continue
        d = distance_transform_edt(m)[ty, tx]
        top = min(FIELD_SOLID[1], d.max())
        lo_ = min(FIELD_SOLID[0], top - 0.5)
        ramp = np.clip((d - lo_) / max(top - lo_, 1e-6), 0, 1) * np.clip((1.0 - f) / FIELD_TIP, 0, 1)
        out['alp'][ty, tx] = np.maximum(out['alp'][ty, tx], ramp)
    if painted.any():
        _, (iy, ix) = distance_transform_edt(~cover, return_indices=True)
        pad = binary_dilation(painted, iterations=TRANSFER_PAD) & ~cover
        pad &= painted[iy, ix]
        for k in out:
            out[k][pad] = out[k][iy[pad], ix[pad]]
    note = {'donor': donor, 'listed': listed, 'painted_cards': paint, 'moved_cards': sorted(moves), 'no_room': unplaced,
            'strands_across_the_field': across, 'grey_shift': round(shift, 4), 'method': FIELD_METHOD,
            'solid_cards': solid_key(style)}
    log('    field paint of %s from %s: %d cards painted (%d moved), no room for %s, strands across the field %s'
        % (style, donor, len(paint), len(moves), unplaced, across))
    return out, moves, note


def solid_cards(style):
    """hair_recipes.json solid_cards of `style` (default true): field_paint makes every card's opacity solid inside."""
    return HAIR_RECIPES['styles'].get(style, {}).get('solid_cards', True)


def unsolid_cards(style):
    """the cards field_paint leaves at their transferred opacity: True (all) where solid_cards is false, else the bangs_before cards (the 'before' recipe has no solid opacity either)."""
    if not solid_cards(style):
        return True
    return set((HAIR_RECIPES['styles'].get(style, {}).get('bangs_before') or {}).get('cards', []))


def solid_key(style):
    """how field_paint treats the opacity of `style` as its note records it: True (every card solid), False (none), or {'except': cards}."""
    k = unsolid_cards(style)
    return False if k is True else ({'except': sorted(int(c) for c in k)} if k else True)


def relayout_path(style):
    return os.path.join(CACHE, style.replace('_prefab', '') + '_base_00.relayout.json')


def apply_relayout(style, entry):
    """the UV moves field_paint made for `style` (relayout_path) applied to its dump entry (in place)."""
    for m in entry['meshes']:
        if 'uv0' not in m:
            m['uv0'] = np.asarray(m['uv'], float).copy()
        m['uv'] = m['uv0'].copy()
    p = relayout_path(style)
    if not os.path.exists(p):
        return
    moves = {int(k): v for k, v in json.load(open(p)).items()}
    idx = card_vertices(every_meshes({'hair': entry['meshes']}, 'hair'))
    for c, (dy, dx) in moves.items():
        for mi, vs in idx[c].items():
            entry['meshes'][mi]['uv'][vs, 0] += dx / 512.0
            entry['meshes'][mi]['uv'][vs, 1] -= dy / 512.0


def original_layout(entry):
    """a dump entry with its meshes' UVs as dumped (apply_relayout keeps them in 'uv0')."""
    return dict(entry, meshes=[dict(m, uv=m.get('uv0', m['uv'])) for m in entry['meshes']])


BACK_FROM_ON = set()
BACK_FROM_PAD = 4
BACK_FROM_SHARED = 8
BACK_FROM_JOIN = 0.25
BACK_FROM_ALIGN = 4
BACK_FROM_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6)


def back_from(style):
    """the style's hair_recipes.json back_from when it is built (its 'apply' is true, or the style is in BACK_FROM_ON), else None."""
    r = HAIR_RECIPES['styles'].get(style, {}).get('back_from')
    return r if r and (r.get('apply') or style in BACK_FROM_ON) else None


def hair_entry(girl, style):
    """the dump entry a hair record of `style` is built from: the dumped one (with field_paint's UV moves), or the one with the borrowed back shell (back_transplant)."""
    r = back_from(style)
    return back_transplant(girl, style, r)[0] if r else load_hairs(girl)[style]


def _shell_split(entry, suffix, split_z, s, t):
    """the scalp shell mesh of a dump entry (the mesh whose name ends with `suffix`) -> (its index, per sub: True for the hair triangles of the cards centred behind split_z cm in front of the head centre; every hair triangle when split_z is None)."""
    k = next(i for i, m in enumerate(entry['meshes']) if m['name'].endswith(suffix))
    me = every_style_meshes({'meshes': [entry['meshes'][k]]}, s, t)[0]
    card = hair_cards([me])
    behind, base = [], 0
    for tris, mat in me['subs']:
        T = np.asarray(tris, int).reshape(-1, 3)
        if '_hac_' in mat or '_02_999_' in mat:
            behind.append(np.zeros(len(T), bool))
            continue
        lab = card[base:base + len(T)]
        base += len(T)
        cz = {c: me['pos'][np.unique(T[lab == c])][:, 2].mean() - HEAD_CENTRE[2] for c in np.unique(lab)}
        behind.append(np.array([split_z is None or cz[c] < split_z for c in lab], bool))
    return k, behind


def _with_subs(m, masks):
    """a dump mesh with only the triangles `masks` (per sub) keeps."""
    subs = [(np.asarray(idx, int).reshape(-1, 3)[keep].ravel(), mat) for (idx, mat), keep in zip(m['subs'], masks)]
    return dict(m, subs=[(i, mat) for i, mat in subs if len(i)])


def back_transplant(girl, style, r, size=512):
    from PIL import Image
    from scipy.ndimage import binary_dilation
    from scipy.signal import fftconvolve
    s, t, _ = fit_similarity(every_meshes(load_every(girl)), girl)
    own, src = load_hairs(girl)[style], load_hairs(girl)[r['style']]
    ko, own_back = _shell_split(own, r['shell_mesh'], r.get('split_z_cm'), s, t)
    kd, don_back = _shell_split(src, r['shell_mesh'], r.get('split_z_cm'), s, t)
    meshes = [dict(m, uv=np.asarray(m['uv'], float).copy()) for m in own['meshes']]
    meshes[ko] = _with_subs(meshes[ko], [~b for b in own_back])
    meshes = [m for m in meshes if m['subs']]
    hair_sub = ['_hac_' not in mat and '_02_999_' not in mat for _, mat in src['meshes'][kd]['subs']]
    borrowed = _with_subs(dict(src['meshes'][kd], name=src['meshes'][kd]['name'] + '_back',
                               uv=np.asarray(src['meshes'][kd]['uv'], float).copy()),
                          [b & h for b, h in zip(don_back, hair_sub)])
    pad = max(1, BACK_FROM_PAD * size // 512)
    o = size // 2
    pms = {'own': every_style_meshes({'meshes': meshes}, s, t), 'donor': every_style_meshes({'meshes': [borrowed]}, s, t)}
    islands, cov = [], {}
    for side, pm in pms.items():
        _, _, U = hair_card_tris(pm)
        card = hair_cards(pm)
        cards = [int(k_) for k_ in np.unique(card)]
        cmask = {k_: uv_raster((U[card == k_] + 0.5) / 2, 2 * size, 2 * size)[0] >= 0 for k_ in cards}
        cov[side] = np.any([cmask[k_] for k_ in cards], 0)
        root = {k_: k_ for k_ in cards}

        def find(a):
            while root[a] != a:
                root[a] = root[root[a]]
                a = root[a]
            return a
        owner = np.full((2 * size, 2 * size), -1)
        for k_ in cards:
            for o_ in np.unique(owner[cmask[k_]]):
                if o_ >= 0 and (cmask[k_] & cmask[o_]).sum() > BACK_FROM_JOIN * min(cmask[k_].sum(), cmask[o_].sum()):
                    root[find(o_)] = find(k_)
            owner[cmask[k_]] = k_
        groups = {}
        for k_ in cards:
            groups.setdefault(find(k_), []).append(k_)
        for ks in groups.values():
            core = np.any([cmask[k_] for k_ in ks], 0)
            islands.append(dict(side=side, cards=ks, core=core, n=int(core.sum())))

    def texels(isl, padded):
        """canvas texels of an island (with its pad) -> (rows, cols) on the canvas."""
        return np.nonzero(binary_dilation(isl['core'], iterations=pad) if padded else isl['core'])
    wrap = lambda ys, xs: ((ys - o) % size, (xs - o) % size)
    code = lambda isl, ys, xs: (isl['side'] == 'donor') * size * size + ((ys - o) % size) * size + (xs - o) % size
    held = np.full((size, size), -1)

    def conflicts(isl):
        ys, xs = texels(isl, False)
        h = held[wrap(ys, xs)]
        return int(((h >= 0) & (h != code(isl, ys, xs))).sum())
    for isl in islands:
        if isl['side'] == 'donor':
            ys, xs = texels(isl, False)
            held[wrap(ys, xs)] = code(isl, ys, xs)
    clash = {id(i): i['side'] == 'own' and conflicts(i) > BACK_FROM_SHARED for i in islands}
    held[:] = -1
    def scaled(isl, sc):
        """an island laid at scale sc: its padded and inner texel masks on a grid from its padded box's corner (Y0, X0, map texels) -> (padded mask, inner mask, Y0, X0)."""
        ys, xs = texels(isl, True)
        Y0, X0 = ys.min() - o, xs.min() - o
        if sc == 1.0:
            m_ = np.zeros((ys.ptp() + 1, xs.ptp() + 1), bool)
            m_[ys - o - Y0, xs - o - X0] = True
            c_ = np.zeros_like(m_)
            cy, cx = texels(isl, False)
            c_[cy - o - Y0, cx - o - X0] = True
            return m_, c_, Y0, X0
        src = {}
        for key, padded in (('pad', True), ('core', False)):
            a, b = texels(isl, padded)
            m_ = np.zeros((ys.ptp() + 1, xs.ptp() + 1), bool)
            m_[a - o - Y0, b - o - X0] = True
            src[key] = m_
        h, w = int(np.ceil(src['pad'].shape[0] * sc)), int(np.ceil(src['pad'].shape[1] * sc))
        ii, jj = np.mgrid[0:h, 0:w]
        si = np.minimum(((ii + 0.5) / sc).astype(int), src['pad'].shape[0] - 1)
        sj = np.minimum(((jj + 0.5) / sc).astype(int), src['pad'].shape[1] - 1)
        return src['pad'][si, sj], src['core'][si, sj], Y0, X0
    for isl in sorted(islands, key=lambda i: (clash[id(i)], -i['n'], i['side'], min(i['cards']))):
        isl['sc'], isl['at'] = 1.0, None
        if not clash[id(isl)] and conflicts(isl) <= BACK_FROM_SHARED:
            ys, xs = texels(isl, False)
            held[wrap(ys, xs)] = code(isl, ys, xs)
            continue
        for sc in BACK_FROM_SCALES:
            m_, c_, Y0, X0 = scaled(isl, sc)
            if m_.shape[0] > size or m_.shape[1] > size:
                continue
            ok = fftconvolve((held >= 0).astype(float), m_[::-1, ::-1].astype(float), mode='valid') < 0.5
            if sc == 1.0:
                ok[(np.arange(ok.shape[0]) - Y0) % BACK_FROM_ALIGN != 0] = False
                ok[:, (np.arange(ok.shape[1]) - X0) % BACK_FROM_ALIGN != 0] = False
            free = np.argwhere(ok)
            if len(free):
                break
        else:
            raise SystemExit('every_head: back_from of %s: no room in the hair map for an island of %d texels'
                             % (style, isl['n']))
        isl['sc'], isl['at'] = sc, (int(free[0][0]), int(free[0][1]), int(Y0), int(X0))
        fy, fx = isl['at'][:2]
        a, b = np.nonzero(c_)
        held[a + fy, b + fx] = (isl['side'] == 'donor') * size * size + \
            (np.floor(Y0 + (a + 0.5) / sc).astype(int) % size) * size + np.floor(X0 + (b + 0.5) / sc).astype(int) % size
    targets = {'own': meshes, 'donor': [borrowed]}
    idx = {side: card_vertices(pm) for side, pm in pms.items()}
    for isl in islands:
        if isl['at'] is None:
            continue
        fy, fx, Y0, X0 = isl['at']
        for k_ in isl['cards']:
            for mi, vs in idx[isl['side']][k_].items():
                uv = targets[isl['side']][mi]['uv']
                uv[vs, 0] = (isl['sc'] * (uv[vs, 0] * size - X0) + fx) / size
                uv[vs, 1] = 1 - (isl['sc'] * ((1 - uv[vs, 1]) * size - Y0) + fy) / size
    from scipy.ndimage import map_coordinates
    src_maps = {'own': cache_maps(style), 'donor': cache_maps(r['style'])}
    rs = lambda a: np.asarray(Image.fromarray(a.astype(np.float32)).resize((size, size), Image.LANCZOS), float) \
        if a.shape != (size, size) else a
    out = {k: np.zeros((size, size)) for k in ('grey', 'alp', 'spe')}
    for k in out:
        src_k = {side: rs(m[k]) for side, m in src_maps.items()}
        for padded in (True, False):
            for isl in islands:
                S_ = src_k[isl['side']]
                if isl['at'] is None:
                    ys, xs = texels(isl, padded)
                    out[k][wrap(ys, xs)] = S_[wrap(ys, xs)]
                    continue
                fy, fx, Y0, X0 = isl['at']
                m_, c_, _, _ = scaled(isl, isl['sc'])
                a, b = np.nonzero(m_ if padded else c_)
                if isl['sc'] == 1.0:
                    out[k][a + fy, b + fx] = S_[(a + Y0) % size, (b + X0) % size]
                else:
                    sy, sx = Y0 + (a + 0.5) / isl['sc'] - 0.5, X0 + (b + 0.5) / isl['sc'] - 0.5
                    out[k][a + fy, b + fx] = map_coordinates(S_, [sy, sx], order=1, mode='grid-wrap')
        out[k] = np.clip(out[k], 0, 1)
    entry = dict(own, meshes=meshes + [borrowed])
    moved = [i for i in islands if i['at'] is not None]
    note = {'from': r['style'], 'dropped_tris': int(sum(b.sum() for b in own_back)),
            'borrowed_tris': int(sum(len(np.asarray(i).reshape(-1, 3)) for i, _ in borrowed['subs'])),
            'islands': {side: sum(i['side'] == side for i in islands) for side in pms},
            'moved': [dict(side=i['side'], cards=i['cards'], texels=i['n'], scale=i['sc']) for i in moved],
            'texels': {'donor': int(cov['donor'].sum()), 'own': int(cov['own'].sum()), 'free': int((held < 0).sum())}}
    return entry, out, note


def write_hair_maps(stem, maps, out_dir):
    """<stem>_base_00_{bsm_alp,alp,spe}.png in out_dir (the names hair_style_textures_one reads)."""
    from PIL import Image
    to = lambda a: Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).convert('RGBA')
    g = to(maps['grey'])
    g.putalpha(255)
    whole_file(os.path.join(out_dir, stem + '_base_00_bsm_alp.png'), lambda p: g.save(p, 'PNG'))
    whole_file(os.path.join(out_dir, stem + '_base_00_alp.png'), lambda p: to(maps['alp']).save(p, 'PNG'))
    whole_file(os.path.join(out_dir, stem + '_base_00_spe.png'), lambda p: to(maps['spe']).save(p, 'PNG'))


def transfer_hair_textures(girl, target, source, s, t, mode='first', back=None, size=512, log=print):
    """transfer_maps, then painted from the donor field (field_paint), written into CACHE as <target>_base_00_*.png plus a .synth note (and the cards' UV moves, relayout_path) -> True."""
    global HEAD_CENTRE
    before = HEAD_CENTRE
    use_girl('r')
    try:
        return _transfer_hair_textures(girl, target, source, s, t, mode, back, size, log)
    finally:
        HEAD_CENTRE = before


def _transfer_hair_textures(girl, target, source, s, t, mode, back, size, log):
    tstem = target.replace('_prefab', '')
    maps, note = transfer_maps(girl, target, source, s, t, mode, back, size)
    if os.path.exists(relayout_path(target)):
        os.remove(relayout_path(target))
    entry = load_hairs(girl)[target]
    apply_relayout(target, entry)
    maps, moves, note['field'] = field_paint(girl, target, maps, s, t, size, log)
    if moves:
        whole_json(relayout_path(target), {str(k): v for k, v in moves.items()})
        apply_relayout(target, entry)
    note_path = os.path.join(CACHE, tstem + '_base_00.synth.json')
    whole_json(note_path, {'unfinished': True})
    write_hair_maps(tstem, maps, CACHE)
    whole_json(note_path, note)
    log('    textures of %s transferred (%s) from %s%s (%d texels, %.1f%% reached, seams grey %.3f angle %.3f)'
        % (target, mode, source, ', back from %s' % back if back else '', note['texels'], 100 * note['matched'],
           note['seams']['grey'] or 0, note['seams']['angle'] or 0))
    return True


DONOR_IOU_W = 4.0
DONOR_FRINGE_W = 1.5
DONOR_SHARED_W = 2.0


def cmd_rank_donors(girl, top=3, pool=8):
    from scipy.spatial import cKDTree
    res = json.load(open(os.path.join(OUT, 'hairs_%s.json' % girl)))
    placed = {}
    for g in EVERY_HEAD_GIRLS:
        s2, t2, _ = fit_similarity(every_meshes(load_every(g)), g)
        for w, e in load_hairs(g).items():
            if 'meshes' in e and style_has_own_textures(w) and w[6:9] not in EVERY_HEADWEAR:
                placed[w] = every_style_meshes(e, s2, t2)
    use_girl(girl)
    s_, t_, _ = fit_similarity(every_meshes(load_every(girl)), girl)
    pts = lambda ms: hair_points([(P.reshape(-1, 3), np.arange(3 * len(P)).reshape(-1, 3))
                                  for P in [hair_card_tris(ms)[0]]])
    cloud = {w: pts(ms) for w, ms in placed.items()}
    kd_cloud = {w: cKDTree(A) for w, A in cloud.items()}
    kd_verts = {w: cKDTree(hair_card_tris(ms)[0].reshape(-1, 3)) for w, ms in placed.items()}
    rows = {}
    for n, r in sorted(res.items()):
        style = r['match']
        if n.endswith('_607') or style in rows or style_has_own_textures(style) or not r['status'].startswith('same'):
            continue
        tm = every_style_meshes(load_hairs(girl)[style], s_, t_)
        T, TV = pts(tm), hair_card_tris(tm)[0].reshape(-1, 3)
        kdT = cKDTree(T)
        cand = []
        for w, A in cloud.items():
            d = hair_distance(T, A, kdA=kdT, kdB=kd_cloud[w])
            fr = fringe_distance(T, A, girl)
            sh = float(np.isfinite(kd_verts[w].query(TV, distance_upper_bound=0.05)[0]).mean())
            iou = (d['iou_front'] + d['iou_side']) / 2
            score = d['chamfer_cm'] + DONOR_FRINGE_W * fr - DONOR_IOU_W * iou - DONOR_SHARED_W * sh
            cand.append(dict(donor=w, score=round(score, 3), chamfer=d['chamfer_cm'], fringe=fr, iou=round(iou, 3),
                             shared=round(sh, 3)))
        cand.sort(key=lambda c: c['score'])
        for c in cand[:pool]:
            c.update(hair_transfer(tm, placed[c['donor']], 256)[3])
            print('%s <- %s  score %.2f  iou %.2f chamfer %.2f fringe %.2f shared %.2f  reached %.2f align %.2f'
                  % (style[:-7], c['donor'][:-7], c['score'], c['iou'], c['chamfer'], c['fringe'], c['shared'],
                     c['matched'], c['align']), flush=True)
        rows[style] = cand[:pool]
    json.dump(rows, open(os.path.join(OUT, 'donors_%s.json' % girl), 'w'), indent=1)
    return rows


_ha1 = {}


def girl_ha1_mean(girl):
    """the median over the girl's NLPP hair records of their hair-grey texture's mean: one brightness for all converted styles (per-record means made some styles lighter)."""
    if girl not in _ha1:
        import every_outfit as eo
        import parts
        import toon
        vals = []
        for hrec in girl_hair_plan(girl):
            hdr, ents = eo.read_part_cached(hrec)
            ei, mdl = toon.pack_models(hdr['strtab'], ents)[0]
            mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
            sr = parts.seri_read(ents[material_slot(mats, mdl, ents, 0, 0)][2])
            w_, h_, f_, tx_ = (sr.get(hdr['strtab'], k) for k in ('w', 'h', 'format', 'tex'))
            vals.append(float(np.asarray(parts.decode_tex(ents[tx_ - 1][2], w_, h_, f_).convert('L'), float).mean()))
        _ha1[girl] = float(np.median(vals))
    return _ha1[girl]


COMPOSITES = {}
EVERY_HEADWEAR = ('025', '026', '027', '028', '033', '035', '036', '044', '048', '125', '127', '225', '227')
SUBSTITUTES = {n: v['style'] for n, v in HAIR_RECIPES['substitutes'].items() if not n.startswith('_')}
for _g, _hat in (('m', HAT_NLPP_BASE['m']), ('n', HAT_NLPP_BASE['n'])):
    for _s, _b in _hat.items():
        SUBSTITUTES.setdefault('%s_00_%s' % (_g, _s), 'v%s_00_%s_prefab' % (_g, _b))


def is_fringe_mesh(me, girl):
    y0, y1, z0 = fringe_box(girl)
    c = me['pos'].mean(0)
    return c[2] > z0 + 3.0 and y0 < c[1] < y1 and abs(c[0]) < 7.0


def composite_style_meshes(girl, style, s, t):
    """meshes of 'A+B': A's meshes without its fringe pieces, B's fringe pieces."""
    a_, b_ = style.split('+')
    hairs = load_hairs(girl)
    out = []
    for src, keep_fringe, v0 in ((a_, False, 0.5), (b_, True, 0.0)):
        for me in every_style_meshes(hairs[src], s, t):
            if is_fringe_mesh(me, girl) != keep_fringe:
                continue
            me = dict(me)
            uv = me['uv'].copy()
            hairmat = [mat for tris, mat in me['subs'] if '_hac_' not in mat and '_02_999_' not in mat]
            if hairmat:
                uv[:, 1] = v0 + 0.5 * np.clip(uv[:, 1], 0.0, 1.0)
            me['uv'] = uv
            out.append(me)
    return out


def substitute_style(girl, hrec, style):
    """True when `style` is not the NLPP record's own EVERY twin."""
    import parts
    name = parts.record_names().get(hrec, '')
    return style.split('+')[0] != 'v%s_prefab' % name


def girl_hair_plan(girl):
    """NLPP hair record -> EVERY style to put in it (hairs_<girl>.json 'match'), every style but the special X_00_607."""
    res = json.load(open(os.path.join(OUT, 'hairs_%s.json' % girl)))
    out = {}
    for n, r in sorted(res.items()):
        if n.endswith('_607'):
            continue
        style, status = r['match'], r['status']
        if style in HAIR_TWINS and not style_has_own_textures(style):
            mode, donor, opt = HAIR_TWINS[style]
            if mode == 'whole':
                style, status = donor, ('EVERY twin %s has no maps in the client data: the whole style %s'
                                        % (style[1:-7], donor[1:-7]))
            else:
                note = synth_note(style)
                islands, own_lay = card_recipe(style)
                bangs = (HAIR_RECIPES['styles'][style].get('bangs_before') or {}).get('cards') if mode == 'cards' else None
                want = {'source': donor, 'mode': mode, 'back': opt.get('back'), 'method': TRANSFER_METHOD,
                        'islands': islands, 'own_strand': own_lay is not None, 'bangs_before': bangs}
                field = (note or {}).get('field') or {}
                legacy = {'own_strand': True, 'bangs_before': None}
                if (not note or any(note.get(k, legacy.get(k)) != v for k, v in want.items())
                        or field.get('listed') != FIELD_CARDS.get(style, [])
                        or field.get('donor') != (field_donor(girl, style) if FIELD_CARDS.get(style) else None)
                        or field.get('method') != FIELD_METHOD
                        or field.get('solid_cards', True) != solid_key(style)):
                    s_, t_, _ = fit_similarity(every_meshes(load_every(girl)), girl)
                    transfer_hair_textures(girl, style, donor, s_, t_, mode, opt.get('back'))
                status = 'same style (EVERY maps not in the client data: %s from %s)' % (mode, donor[1:-7])
        if not (style_has_own_textures(style) or (style in HAIR_TWINS and synth_note(style))):
            alt = [w for w in r.get('ranked', []) if style_has_own_textures(w)]
            if not alt:
                raise SystemExit('every_head: no EVERY style with textures for %s (run `hairs %s`)' % (n, girl))
            style, status = alt[0], 'EVERY twin %s has no textures in the client data: closest %s' % (style[1:-7], alt[0][1:-7])
        if n in SUBSTITUTES:
            style, status = SUBSTITUTES[n], 'no twin: %s chosen from the contact sheets' % SUBSTITUTES[n][1:-7]
        if n in COMPOSITES:
            a_, b_ = COMPOSITES[n]
            style, status = a_ + '+' + b_, 'composite: body of %s, fringe of %s' % (a_[1:-7], b_[1:-7])
        out[r['record']] = (n, style, status)
    return out


def face_pose_pack(overrides_by_girl, log=print, base=None):
    """record 3564 (all girls' face poses) with the re-solved poses of the given girls."""
    import every_outfit as eo
    import parts
    hdr, ents = eo.read_part_cached(parts.FACE_MOT_RECORD)
    if base is not None:
        ents = [(t, n, d) for t, n, d in base[1]]
    by_name = {n: i for i, (t, n, d) in enumerate(ents)}
    new = {}
    for girl, overrides in overrides_by_girl.items():
        for (kind, pose), data in overrides.items():
            n = os.path.basename(face_mot_path(kind, pose, girl))
            new[by_name[n] + 1] = (data, None)
    built = rebuild_pack(hdr, ents, new)
    log('  face poses (record %d): %d of %d entries replaced (%s)' % (
        parts.FACE_MOT_RECORD, len(new), len(ents), ', '.join(sorted(overrides_by_girl))))
    return built, {'replaced_entries': sorted(new), 'bytes': len(built[0])}


EVERY_HEAD_GIRLS = ('r', 'm', 'n')

SKIN_K0 = {'r': ((255, 229, 191), (251, 238, 231)),
           'm': ((255, 229, 204), (250, 230, 231)),
           'n': ((255, 229, 204), (250, 230, 231))}


def plugin_cfg(girls=EVERY_HEAD_GIRLS, ombre=True):
    """sdmc:/lpdlc/every_head.cfg: one K0 rule per girl with an EVERY head, the hair gradients and, with `ombre`, the ombre colours."""
    lines = ['# EVERY heads: skin tint (K0) per girl, written by tools/build_all.py --every-head',
             '# <girl> <K0 the game writes RRGGBB> <replacement RRGGBB>']
    done = {}
    for g in girls:
        if g in SKIN_K0:
            o, r = SKIN_K0[g]
            if tuple(o) in done:
                if done[tuple(o)] != tuple(r):
                    raise ValueError('every_head: girls with K0 %s need different replacements' % (o,))
                continue
            done[tuple(o)] = tuple(r)
            lines.append('%s %02x%02x%02x %02x%02x%02x' % ((g,) + tuple(o) + tuple(r)))
    if HAIR_GRADIENT:
        lines.append('# EVERY hair colour gradients: h <K1 the game writes> <dark> <mid> <light> [<K0 key>]')
        for k1, key, d_, m_, l_ in hair_colour_rules():
            lines.append('h ' + ' '.join('%02x%02x%02x' % tuple(c) for c in (k1, d_, m_, l_)) +
                         (' %02x%02x%02x' % tuple(key) if key else ''))
    if HAIR_GRADIENT and ombre:
        lines.append('# EVERY ombre colours: o <id> <sentinel K1> <dark> <mid> <light> <delta> <fallback id> <fallback RGB>')
        for cid, sent, d_, m_, l_, delta, fid, frgb in hair_ombre_rules():
            lines.append('o %d ' % cid + ' '.join('%02x%02x%02x' % tuple(c) for c in (sent, d_, m_, l_, delta)) +
                         ' %d %02x%02x%02x' % ((fid,) + tuple(frgb)))
    return '\n'.join(lines) + '\n'


def build_inputs(girls=EVERY_HEAD_GIRLS, items=True):
    """[(file, the command that writes it)] the B records are made from (build_records stops when one is missing)."""
    out = []
    for g in girls:
        out.append((os.path.join(CACHE, 'every_%s.pkl' % g), 'python tools/every/head/every_head.py dump %s' % g))
        out += [(os.path.join(OUT, 'rig_%s_%s.pkl' % (g, k)), 'py tools/every/head/every_head.py rig %s' % g)
                for k in RIG_GROUPS]
        out.append((os.path.join(CACHE, 'hairs_%s.pkl' % g), 'python tools/every/head/every_head.py dump_hairs %s' % g))
        out.append((os.path.join(OUT, 'hairs_%s.json' % g), 'py tools/every/head/every_head.py hairs %s' % g))
        if items:
            out.append((os.path.join(OUT, 'items_%s.json' % g), 'py tools/every/head/every_head.py items %s' % g))
    return out


def face_records(girl, log=print):
    global HAIR_NLPP_MEAN
    use_girl(girl)
    d, ems, hair, (s_, t_, rep_) = head_setup(girl)
    rig = load_rig(girl)
    face = nlpp_face(girl)
    overrides, minfo = ssdr_mots(face.skel, girl, rig)
    hair_rec = record_by_name(d['hair_name'].replace('_prefab', '')[1:])
    HAIR_NLPP_MEAN = hair_mean(hair_rec)[0]
    texB = b_textures(girl)
    bm = build_option_b(girl, ems, rig, 'ssdr', log=log, sphere_eyes=True)
    rec = GIRL_FACE_REC[girl]
    built, inf = pack_option_b(girl, bm, None, None, texB, overrides, log=log, hairs=False)[rec]
    return {'record': rec, 'pack': built[0], 'info': {k: v for k, v in inf.items() if k != 'textures'},
            'overrides': overrides, 'similarity': (s_, t_)}


def hair_memos(girl):
    """fill the memos every hair record of the girl uses (her EVERY hairs, the head surface, her hair brightness, the colour rules): build_records' hair stages share one fill."""
    load_hairs(girl)
    head_surface(girl)
    girl_ha1_mean(girl)
    hair_colour_rules_cached()
    hair_ombre_rules()


def hair_record(girl, hrec, style, similarity, face_bone, log=print):
    """one hair record of the girl (hair_pack) with the face part's BONE `face_bone` (the face rig's rest) -> (pack bytes, info)."""
    use_girl(girl)
    built, hinfo, _, _ = hair_pack(girl, hrec, style, *similarity, log, face_bone=face_bone)
    return built[0], {k: v for k, v in hinfo.items() if k != 'textures'}


def build_records(kind='b', girls=EVERY_HEAD_GIRLS, log=print, stage=None, stage_many=None):
    import every_outfit as eo
    import parts
    stage = stage or (lambda name, fn, **kw: fn())
    if kind != 'b':
        raise ValueError('every_head: only option b is built (option A was dropped)')
    acc = accessory_recipes()
    missing = [(f, how) for f, how in build_inputs(girls, items=not acc.get('apply')) if not os.path.exists(f)]
    if missing:
        raise SystemExit('every_head: missing inputs (each with the command that writes it):\n' +
                         '\n'.join('  %s  <- %s' % m for m in missing))
    recs, info, poses = {}, {}, {}
    plans = {girl: stage('every_head/%s/hair_plan' % girl, lambda girl=girl: girl_hair_plan(girl),
                         key=[girl, girl_recipe_key(girl)], modules=['every_head']) for girl in girls}
    for girl in girls:
        face = stage('every_head/%s/face' % girl, lambda: face_records(girl, log), key=[girl], modules=['every_head'])
        recs[face['record']] = face['pack']
        info[face['record']] = face['info']
        poses[girl] = face['overrides']
        plan = plans[girl]
        face_bone = next(d for t, n, d in eo.pack_entries(face['pack'])[1] if t == 'BONE')
        items = sorted(plan.items())
        hairs = [('every_head/%s/hair/%d' % (girl, hrec),
                  [girl, hrec, style, recipe_key(style), face_bone, face['similarity']],
                  (girl, hrec, style, face['similarity'], face_bone)) for hrec, (name, style, status) in items]
        if stage_many:
            done = stage_many(hairs, ('every_head', 'hair_record'), modules=['every_head', 'every_deco'],
                              group='every_head/%s/hair' % girl, fill=('every_head', 'hair_memos', (girl,)))
        else:
            done = [stage(n, lambda a=a: hair_record(*a, log=log), key=k, modules=['every_head', 'every_deco'],
                          group='every_head/%s/hair' % girl, fill=lambda: hair_memos(girl)) for n, k, a in hairs]
        for (hrec, (name, style, status)), (pack, hinfo) in zip(items, done):
            recs[hrec] = pack
            info[hrec] = hinfo
            log('  hair %d %s <- %s (%s): %d tris, %d meshes' % (hrec, name, style, status, hinfo['tris'],
                                                                 hinfo['meshes']))
        if not acc.get('apply'):
            ip, ii = stage('every_head/%s/items' % girl, lambda: item_packs(girl, log), key=[girl], modules=['every_head'])
            recs.update(ip)
            info.update(ii)
    if acc.get('apply'):
        ip, ii = stage('every_head/accessories', lambda: accessory_packs(acc, girls, log), key=[list(girls), acc],
                       modules=['every_head'])
        recs.update(ip)
        info.update(ii)
    built, inf = stage('every_head/face_poses', lambda: face_pose_pack(poses, log), key=[poses],
                       modules=['every_head'])
    recs[parts.FACE_MOT_RECORD] = built[0]
    info[parts.FACE_MOT_RECORD] = inf
    return recs, info


def cmd_pack(girl='r', image=True):
    import every_outfit as eo
    global HAIR_NLPP_MEAN
    d, ems, hair, (s, t, rep) = head_setup(girl)
    rig = load_rig(girl)
    face = nlpp_face(girl)
    overrides, minfo = ssdr_mots(face.skel, girl, rig)
    hair_rec = record_by_name(d['hair_name'].replace('_prefab', '')[1:])
    HAIR_NLPP_MEAN = hair_mean(hair_rec)[0]
    texB = b_textures(girl)
    bm = build_option_b(girl, ems, rig, 'ssdr')
    hair_w, _ = hair_weights_from(hair_rec, hair)
    pdir = os.path.join(OUT, 'packs')
    os.makedirs(pdir, exist_ok=True)
    summary = {'placement': rep, 'ssdr_mots': minfo}
    a_built, a_sizes = pack_option_a(girl)
    open(os.path.join(pdir, 'option_a_%d.pack' % GIRL_FACE_REC[girl]), 'wb').write(a_built[0])
    summary['option_a'] = {'record': GIRL_FACE_REC[girl], 'bytes': len(a_built[0]), 'textures': a_sizes}
    print('option A pack', summary['option_a'])
    packs = pack_option_b(girl, bm, hair, hair_w, texB, overrides)
    summary['option_b'] = {}
    replace = {}
    for rec, (built, info) in packs.items():
        p = os.path.join(pdir, 'option_b_%d.pack' % rec)
        open(p, 'wb').write(built[0])
        summary['option_b'][rec] = info
        replace[rec] = built[0]
    strtab, ents = eo.pack_entries(replace[GIRL_FACE_REC[girl]])
    pose = Pose(IDLE_MOT, 0, 0, 0, 'a0', 0, overrides=overrides, girl=girl)
    ms = nlpp_part_meshes(None, pose, girl, 'face', None, None, (strtab, ents))
    hst, hents = eo.pack_entries(replace[hair_rec])
    ms += nlpp_part_meshes(None, pose, girl, 'hair', None, None, (hst, hents), face=False)
    for me in ms:
        if 'alpha' not in me:
            me['alpha'] = None
    (Rh, Th), _ = head_frame(pose, girl)
    gb = raster(ms, 0.0, Th + Rh @ np.array([0.0, 7.0, 1.5]), HALF_H, CELL)
    labelled(shade(ms, gb), 'B packs read back (no alpha test offline)').save(os.path.join(pdir, 'readback_b.png'))
    if image:
        dst, placed = eo.package(replace, os.path.join(W, 'nlpp', 'dlc', 'every_head_test'))
        summary['image'] = dst
        print('img.bin', dst)
    json.dump(summary, open(os.path.join(pdir, 'packs_%s.json' % girl), 'w'), indent=1, default=str)
    print(json.dumps(summary['option_b'], default=str)[:1500])


ITEM_TABLE, ITEM_COUNT = 0x7a9290, 728
HEAD_CENTRE = np.array([0.0, 136.0, 2.0])


def item_records(girl='r', kinds=('_i_head', '_i_neck')):
    """the girl's fashion items by model record: {record: (name, [item ids])} for head / neck items (hair ties, ribbons, pins, hats, glasses, ...)."""
    import struct
    import parts
    names = parts.record_names()
    code = parts._code()
    col = {'m': 0, 'r': 1, 'n': 2}[girl]
    out = {}
    for i in range(ITEM_COUNT):
        v = struct.unpack_from('<3I', code, ITEM_TABLE - parts.CODE_BASE + 12 * i)[col]
        n = names.get(v >> 16, '') if v else ''
        if any(k in n for k in kinds):
            out.setdefault(v >> 16, (n, []))[1].append(i)
    return out


def item_model(rec, girl='r'):
    """the girl's model of an item record (a record holds one MDL per girl that wears it) as bind-pose meshes: head items are modelled around the head bone (vertices relative to its rest position, one rigid bone)."""
    import every_outfit as eo
    import parts
    import toon
    hdr, ents = eo.read_part_cached(rec)
    st = hdr['strtab']
    models = toon.pack_models(st, ents)
    pick = [m for m in models if ents[m[0]][1].startswith(girl + '_')] or models
    ei, mdl = pick[0]
    skel = eo.Skel(ents[mdl['bone'] - 1][2])
    meshes, table = parts.parse_smes(ents[mdl['smes'] - 1][2])
    mats = parts.parse_smat(ents[mdl['smat'] - 1][2])
    texs, names = part_texture_arrays(st, ents, mdl)
    head = len(skel.ids) <= 3 and '_i_head' in ents[ei][1]
    face_skel = nlpp_face(girl).skel
    off = face_skel.T[face_skel.index[HEAD]] if head else np.zeros(3)
    out = []
    for mesh in meshes:
        v = mesh.verts
        tris = np.concatenate([g.idx.reshape(-1, 3) for g in mesh.groups]).astype(int)
        m = mats[mesh.material]
        mt = [texs[t] if t < len(texs) else None for t in m.texi()]
        out.append(dict(pos=v['pos'].astype(float) + off, nrm=v['nrm'].astype(float), uv=v['uv'].astype(float),
                        tris=tris, mat=m, texs=mt))
    return out, head


def surface_cloud(meshes):
    """(points, kd-tree) sampled on [(pos, tris)]."""
    import every_outfit as eo
    from scipy.spatial import cKDTree
    surfs = [(p, t, np.zeros_like(p), np.zeros((len(p), 4), int), np.zeros((len(p), 4))) for p, t in meshes]
    pts, _, _, _ = eo.surface_samples(surfs, step=0.4, weights=False)
    return pts, cKDTree(pts)


def radial_gap(P, cloud):
    """per point: distance to the nearest head / hair surface point, signed by the radial test (negative = closer to the head centre than that surface point: inside)."""
    pts, kd = cloud
    d, i = kd.query(P)
    inside = np.linalg.norm(P - HEAD_CENTRE, axis=1) < np.linalg.norm(pts[i] - HEAD_CENTRE, axis=1)
    return np.where(inside, -d, d)


def head_clouds(girl='r'):
    import every_outfit as eo
    d, ems, hair, _ = head_setup(girl)
    rig = load_rig(girl)
    bm = build_option_b(girl, ems, rig, 'ssdr', log=lambda *a: None)
    hair_rec = record_by_name(d['hair_name'].replace('_prefab', '')[1:])
    nl = []
    for rec in (GIRL_FACE_REC[girl], hair_rec):
        part = eo.NlppPart(eo.read_part_cached(rec)[1])
        nl += [(t[0], t[1]) for t in part.triangles()]
    ev = [(m['pos'], all_tris(m)) for m in bm] + [(m['pos'], all_tris(m)) for m in hair]
    return surface_cloud(nl), surface_cloud(ev), bm, hair, hair_rec


def fit_transform(P, f):
    """apply an item fit (scale about the head centre, then a shift along `dir`)."""
    return HEAD_CENTRE + f['scale'] * (P - HEAD_CENTRE) + np.array(f['dir']) * f['shift_cm']


VIS_VIEWS = ((0.0, 0.0), (-0.65, 0.0), (0.65, 0.0), (0.0, 0.6), (math.pi, 0.0))
VIS_SIZE = (96, 104)


class HeadDepth:
    """depth buffers of a head (+ hair, alpha-tested) from VIS_VIEWS, for item visibility."""

    def __init__(self, meshes):
        self.z = []
        for yaw, pitch in VIS_VIEWS:
            raster(meshes, yaw, HEAD_CENTRE + np.array([0, 2.0, 0]), 14.0, VIS_SIZE, ss=1, pitch=pitch)
            self.z.append(raster.last_z.copy())

    def visible(self, P, tris):
        """share of the item's own pixels that the head / hair do not cover."""
        vis = tot = 0
        item = [dict(pos=P, nrm=np.zeros_like(P), uv=np.zeros((len(P), 2)), tris=tris, cull=False)]
        for (yaw, pitch), zb in zip(VIS_VIEWS, self.z):
            mid, _, _, _ = raster(item, yaw, HEAD_CENTRE + np.array([0, 2.0, 0]), 14.0, VIS_SIZE, ss=1, pitch=pitch)
            zi = raster.last_z
            m = mid >= 0
            tot += m.sum()
            vis += (m & (zi >= zb - 0.05)).sum()
        return vis / max(tot, 1)


def fit_transform(P, f):
    """apply an item fit (scale about the head centre, then a shift along `dir`)."""
    return HEAD_CENTRE + f['scale'] * (P - HEAD_CENTRE) + np.array(f['dir']) * f['shift_cm']


def fit_item(meshes, c_nlpp, c_every, d_nlpp, d_every):
    P = np.vstack([m['pos'] for m in meshes])
    T, base = [], 0
    for m in meshes:
        T.append(m['tris'] + base)
        base += len(m['pos'])
    T = np.vstack(T)
    vn, ve = d_nlpp.visible(P, T), d_every.visible(P, T)
    gn, ge = radial_gap(P, c_nlpp), radial_gap(P, c_every)
    dirv = P.mean(0) - HEAD_CENTRE
    dirv /= max(np.linalg.norm(dirv), 1e-9)
    out = {'verts': len(P), 'nlpp_visible': round(float(vn), 3), 'every_visible': round(float(ve), 3),
           'nlpp_inside': round(float((gn < -0.2).mean()), 3), 'every_inside': round(float((ge < -0.2).mean()), 3),
           'dir': dirv.round(3).tolist(), 'scale': 1.0, 'shift_cm': 0.0, 'move_cm': 0.0}
    target = vn - 0.03
    if ve >= target:
        out.update(verdict='as is', fitted_visible=out['every_visible'])
        return out
    radius = float(np.median(np.linalg.norm(P - HEAD_CENTRE, axis=1)))
    best = None
    for sc in (1.0, 1.03, 1.06, 1.09, 1.12, 1.15):
        for sh in (0.0, 0.3, 0.6, 0.9, 1.2, 1.6, 2.0):
            f = {'scale': sc, 'shift_cm': sh, 'dir': out['dir']}
            v = d_every.visible(fit_transform(P, f), T)
            cost = abs(sc - 1) * radius + sh
            key = (v < target, cost if v >= target else -v)
            if best is None or key < best[0]:
                best = (key, f, v)
    f, v = best[1], best[2]
    out.update(scale=f['scale'], shift_cm=f['shift_cm'], fitted_visible=round(float(v), 3),
               move_cm=round(abs(f['scale'] - 1) * radius + f['shift_cm'], 2),
               verdict='auto-fit' if v >= target else 'manual')
    return out


def eo_bones(rec, girl):
    """number of bones of the girl's model of an item record."""
    import every_outfit as eo
    import toon
    hdr, ents = eo.read_part_cached(rec)
    models = toon.pack_models(hdr['strtab'], ents)
    pick = [m for m in models if ents[m[0]][1].startswith(girl + '_')] or models
    return len(eo.Skel(ents[pick[0][1]['bone'] - 1][2]).ids)


def item_packs(girl='r', log=print):
    """item records with the girl's model moved by its auto-fit (items_<girl>.json, `items`): only the girl's own SMES of the record changes (vertices are relative to the head bone, so the fit is applied around HEAD_CENTRE in bind space)."""
    import every_outfit as eo
    import parts
    import toon
    res = json.load(open(os.path.join(OUT, 'items_%s.json' % girl)))
    use_girl(girl)
    off = nlpp_face(girl).skel.T[nlpp_face(girl).skel.index[HEAD]]
    out, info = {}, {}
    for rec, r in res.items():
        if r.get('verdict') != 'auto-fit' or not r.get('head_attached'):
            continue
        rec = int(rec)
        hdr, ents = eo.read_part_cached(rec)
        st = hdr['strtab']
        models = toon.pack_models(st, ents)
        pick = [m for m in models if ents[m[0]][1].startswith(girl + '_')]
        if not pick:
            continue
        mdl = pick[0][1]
        meshes, table = parts.parse_smes(ents[mdl['smes'] - 1][2])
        for m in meshes:
            P = m.verts['pos'].astype(float) + off
            m.verts['pos'] = fit_transform(P, r) - off
            m.box = None
        built = rebuild_pack(hdr, ents, {mdl['smes']: (parts.write_smes(meshes, table), None)})
        out[rec] = built[0]
        info[rec] = {'name': r['name'], 'scale': r['scale'], 'shift_cm': r['shift_cm']}
    log('  items: %d head items of %s fitted to the new head / hair' % (len(out), girl))
    return out, info


ACCESSORY_RECIPES_PATH = os.path.join(HERE, '..', 'accessory', 'accessory_recipes.json')


def accessory_recipes():
    """tools/every/accessory/accessory_recipes.json (written by `every_acc.py fit`): one transform per head accessory and girl, applied by build_records only when its 'apply' is true."""
    if not os.path.exists(ACCESSORY_RECIPES_PATH):
        return {}
    return json.load(open(ACCESSORY_RECIPES_PATH, encoding='utf-8'))


def accessory_transform(P, t):
    """one accessory transform on bind-pose points (model space): uniform scale `scale` about her HEAD_CENTRE (use_girl), then `offset_cm` along the unit vector `dir`."""
    return HEAD_CENTRE + t['scale'] * (P - HEAD_CENTRE) + np.array(t['dir']) * t['offset_cm']


def accessory_record(rec, fits):
    """an item record with the given girls' models moved: fits {girl: transform}."""
    import every_outfit as eo
    import parts
    import toon
    hdr, ents = eo.read_part_cached(rec)
    models = toon.pack_models(hdr['strtab'], ents)
    new, moved = {}, {}
    for girl, t in sorted(fits.items()):
        pick = [m for m in models if ents[m[0]][1].startswith(girl + '_')]
        if not pick:
            continue
        mdl = pick[0][1]
        use_girl(girl)
        off = nlpp_face(girl).skel.T[nlpp_face(girl).skel.index[HEAD]]
        meshes, table = parts.parse_smes(ents[mdl['smes'] - 1][2])
        n = 0
        for m in meshes:
            P = m.verts['pos'].astype(float) + off
            m.verts['pos'] = (accessory_transform(P, t) - off).astype(m.verts['pos'].dtype)
            m.box = None
            n += len(P)
        new[mdl['smes']] = (parts.write_smes(meshes, table), None)
        moved[girl] = n
    return rebuild_pack(hdr, ents, new)[0], moved


def accessory_packs(acc, girls, log=print):
    """the head accessories with their accessory_recipes.json transforms (all girls of a record in one pack; identity transforms leave a record stock) -> ({record: pack}, info)."""
    by_rec = {}
    for girl in girls:
        for rec, r in (acc.get('items', {}).get(girl) or {}).items():
            t = r.get('fit')
            if t and (abs(t['scale'] - 1.0) > 1e-6 or abs(t['offset_cm']) > 1e-6):
                by_rec.setdefault(int(rec), {})[girl] = t
    out, info = {}, {}
    for rec, fits in sorted(by_rec.items()):
        out[rec], moved = accessory_record(rec, fits)
        info[rec] = {'accessory_fit': {g: dict(fits[g], verts=moved.get(g, 0)) for g in fits}}
    log('  accessories: %d records moved by accessory_recipes.json (%s)' % (len(out), ', '.join(girls)))
    return out, info


def cmd_items(girl='r', sheet_n=16):
    from PIL import Image
    recs = item_records(girl)
    c_n, c_e, bm, hair, hair_rec = head_clouds(girl)
    light = SceneLight()
    texB = b_textures(girl)
    hair_w, _ = hair_weights_from(hair_rec, hair)
    face = nlpp_face(girl)
    overrides, _ = ssdr_mots(face.skel, girl, load_rig(girl))
    pose = Pose(None, 0, 0, 0, 'a0', 0, overrides=overrides, girl=girl)
    base_b = b_render_meshes(bm, hair, hair_w, pose, girl, light, texB, hair_rec=hair_rec)
    base_n = (nlpp_part_meshes(GIRL_FACE_REC[girl], Pose(None, girl=girl), girl, 'face', None, light) +
              nlpp_part_meshes(hair_rec, Pose(None, girl=girl), girl, 'hair', None, light))
    d_n, d_e = HeadDepth(base_n), HeadDepth(base_b)
    res = {}
    for rec, (name, ids) in sorted(recs.items()):
        try:
            meshes, head = item_model(rec, girl)
        except Exception as e:
            res[rec] = {'name': name, 'items': ids, 'error': str(e)}
            continue
        if not head and len(meshes) and '_i_neck' in name and eo_bones(rec, girl) <= 3:
            res[rec] = {'name': name, 'items': ids, 'head_attached': False, 'verdict': 'as is (below the head)'}
            continue
        r = fit_item(meshes, c_n, c_e, d_n, d_e)
        r.update(name=name, items=ids, head_attached=head)
        if not head and r.get('verdict') == 'manual':
            r['verdict'] = 'as is (body item, hair over it)'
        res[rec] = r
    json.dump({str(k): v for k, v in res.items()}, open(os.path.join(OUT, 'items_%s.json' % girl), 'w'), indent=1)
    by = {}
    for r in res.values():
        by[r.get('verdict', 'error')] = by.get(r.get('verdict', 'error'), 0) + 1
    print('items:', len(res), by)
    heads = [(rec, r) for rec, r in sorted(res.items()) if r.get('head_attached')][:sheet_n]
    cells = []
    for rec, r in heads:
        meshes, _ = item_model(rec, girl)
        row = []
        ident = {'scale': 1.0, 'shift_cm': 0.0, 'dir': r['dir']}
        for label, base, f in (('NLPP', base_n, ident), ('B as is', base_b, ident),
                               ('B %s x%.2f %+.1f' % (r['verdict'], r['scale'], r['shift_cm']), base_b, r)):
            im_ = []
            for m in meshes:
                K = consts_for(m['mat'], girl, 'item', 0)
                im_.append(dict(pos=fit_transform(m['pos'], f), nrm=m['nrm'], uv=m['uv'], tris=m['tris'],
                                shade=nlpp_shader(m['mat'], m['texs'], K, light), cull=stat_culls(m['mat']),
                                alpha=m['texs'][0] if m['mat'].chunk('STAT')[0] & 1 and m['texs'] and m['texs'][0] is not None else None))
            gb = raster(base + im_, -0.6, HEAD_CENTRE + np.array([0, 2.0, 0]), 13.0, (200, 220))
            row.append(labelled(shade(base + im_, gb), '%s %s' % (r['name'][4:13], label)))
        cells.append(row)
    W_, H_ = 200, 220
    cols = 2
    sh = Image.new('RGB', (W_ * 3 * cols, H_ * ((len(cells) + cols - 1) // cols)), (30, 30, 36))
    for k, row in enumerate(cells):
        for j, im in enumerate(row):
            sh.paste(im, ((k % cols) * 3 * W_ + j * W_, (k // cols) * H_))
    sh.save(os.path.join(OUT, 'items_%s.png' % girl))
    print('wrote', os.path.join(OUT, 'items_%s.png' % girl))


def nlpp_hair_parts(girl='r'):
    """the hair parts the game can put on her (part table ids -> records named X_00_NNN): {name: (record, [part ids])}."""
    import re
    import parts
    names = parts.record_names()
    out = {}
    for pid, rec in sorted(parts.part_table().items()):
        n = names.get(rec, '')
        if re.fullmatch('%s_00_\\d{3}' % girl, n):
            out.setdefault(n, (rec, []))[1].append(pid)
    return out


def hair_points(meshes, step=0.5):
    import every_outfit as eo
    surfs = [(p, t, np.zeros_like(p), np.zeros((len(p), 4), int), np.zeros((len(p), 4))) for p, t in meshes if len(t)]
    pts, _, _, _ = eo.surface_samples(surfs, step=step, weights=False)
    return pts


def nlpp_hair_geometry(rec):
    import every_outfit as eo
    part = eo.NlppPart(eo.read_part_cached(rec)[1])
    return [(t[0], t[1]) for t in part.triangles()]


def every_hair_geometry(entry, s, t):
    """EVERY hair prefab meshes (no skin) in NLPP's frame, placed with the head's similarity."""
    out = []
    for m in entry.get('meshes', []):
        tris = [np.asarray(i, int).reshape(-1, 3)[:, [0, 2, 1]] for i, mat in m['subs'] if '_02_999_' not in mat]
        if tris:
            out.append((np.asarray(m['pos'], float) * FLIP * 100 * s + t, np.vstack(tris)))
    return out


def occupancy(pts, axes, lo, hi, cell=0.5):
    g = np.zeros((int((hi[1] - lo[1]) / cell) + 1, int((hi[0] - lo[0]) / cell) + 1), bool)
    ij = ((pts[:, axes] - lo) / cell).astype(int)
    ok = (ij >= 0).all(1) & (ij[:, 0] < g.shape[1]) & (ij[:, 1] < g.shape[0])
    g[ij[ok, 1], ij[ok, 0]] = True
    from scipy.ndimage import binary_closing
    return binary_closing(g, iterations=2)


def hair_distance(A, B, kdA=None, kdB=None):
    """symmetric chamfer (mean of both directions, cm), its 90th percentile, and the silhouette IoU front (x, y) and side (z, y) of two point sets."""
    from scipy.spatial import cKDTree
    kdA = kdA or cKDTree(A)
    kdB = kdB or cKDTree(B)
    da, _ = kdB.query(A)
    db, _ = kdA.query(B)
    lo = np.minimum(A.min(0), B.min(0)) - 1
    hi = np.maximum(A.max(0), B.max(0)) + 1
    iou = []
    for ax in ((0, 1), (2, 1)):
        oa = occupancy(A, list(ax), lo[list(ax)], hi[list(ax)])
        ob = occupancy(B, list(ax), lo[list(ax)], hi[list(ax)])
        iou.append(float((oa & ob).sum() / max((oa | ob).sum(), 1)))
    return {'chamfer_cm': round(float((da.mean() + db.mean()) / 2), 2),
            'p90_cm': round(float(max(np.quantile(da, 0.9), np.quantile(db, 0.9))), 2),
            'iou_front': round(iou[0], 3), 'iou_side': round(iou[1], 3)}


FRINGE_WEIGHT = 1.5


def fringe_box(girl):
    """the fringe region (bind pose, cm): in front of the head, from the eyes to the hairline."""
    lm = landmarks_nlpp(girl)
    ey = (lm['eyeL'][:, 1].mean() + lm['eyeR'][:, 1].mean()) / 2
    ez = (lm['eyeL'][:, 2].mean() + lm['eyeR'][:, 2].mean()) / 2
    return ey - 1.5, ey + 12.0, ez - 4.0


def fringe_distance(A, B, girl):
    """symmetric mean distance (cm) between two hair point sets inside the fringe region."""
    from scipy.spatial import cKDTree
    y0, y1, z0 = fringe_box(girl)
    sel = lambda P: P[(P[:, 1] > y0) & (P[:, 1] < y1) & (P[:, 2] > z0) & (np.abs(P[:, 0]) < 9)]
    a, b = sel(A), sel(B)
    if len(a) < 10 or len(b) < 10:
        return 3.0 if (len(a) < 10) != (len(b) < 10) else 0.0
    da, _ = cKDTree(b).query(a)
    db, _ = cKDTree(a).query(b)
    return round(float((da.mean() + db.mean()) / 2), 2)


def cmd_hairs(girl='r'):
    from scipy.spatial import cKDTree
    from PIL import Image
    d = load_every(girl)
    ems = every_meshes(d)
    s_, t_, _ = fit_similarity(ems, girl)
    hairs = load_hairs(girl)
    ev = {}
    for w, e in hairs.items():
        g = every_hair_geometry(e, s_, t_)
        if g:
            P = hair_points(g)
            ev[w] = (g, P, cKDTree(P))
    nl = nlpp_hair_parts(girl)
    res = {}
    for name, (rec, pids) in sorted(nl.items()):
        g = nlpp_hair_geometry(rec)
        P = hair_points(g)
        kd = cKDTree(P)
        scores = {w: hair_distance(P, Q, kd, kq) for w, (gg, Q, kq) in ev.items()}
        for w, (gg, Q, kq) in ev.items():
            scores[w]['fringe_cm'] = fringe_distance(P, Q, girl)
            scores[w]['score'] = round(scores[w]['chamfer_cm'] + FRINGE_WEIGHT * scores[w]['fringe_cm'], 2)
        ranked = sorted(scores, key=lambda w: scores[w]['score'])
        same = 'v%s_prefab' % name
        r = {'record': rec, 'part_ids': pids, 'same_name': same if same in ev else None,
             'best': ranked[0], 'best_score': scores[ranked[0]], 'runner_up': ranked[1] if len(ranked) > 1 else None,
             'ranked': ranked[:8], 'ranked_chamfer': [scores[w]['chamfer_cm'] for w in ranked[:8]],
             'ranked_fringe': [scores[w]['fringe_cm'] for w in ranked[:8]]}
        if same in ev:
            r['same_score'] = scores[same]
            r['same_rank'] = ranked.index(same) + 1
        sc = r.get('same_score')
        if sc and (r['same_rank'] <= 3 or sc['chamfer_cm'] <= scores[ranked[0]]['chamfer_cm'] + 0.2) and sc['chamfer_cm'] < 1.5:
            r['match'], r['status'] = same, 'same style'
        elif sc and sc['chamfer_cm'] < 2.5:
            r['match'], r['status'] = same, 'same name, differs (check)'
        else:
            b = scores[ranked[0]]
            r['match'] = ranked[0]
            r['status'] = 'no twin: closest EVERY style' if b['chamfer_cm'] < 1.5 else 'no twin: nothing close'
        res[name] = r
    json.dump(res, open(os.path.join(OUT, 'hairs_%s.json' % girl), 'w'), indent=1)
    by = {}
    for r in res.values():
        by[r['status']] = by.get(r['status'], 0) + 1
    print(girl, len(res), 'NLPP hair parts,', len(ev), 'EVERY hair prefabs:', by)
    flat = lambda col: (lambda N, uv, V: np.clip(0.35 + 0.65 * np.abs(N @ np.array([0.3, 0.5, 0.81])), 0, 1)[:, None] * col)
    face = nlpp_face(girl)
    fm = [dict(pos=t[0], nrm=face.meshes[k].verts['nrm'].astype(float), uv=t[2], tris=t[1], cull=True,
               shade=flat(np.array([0.95, 0.85, 0.78]))) for k, t in enumerate(face.triangles()) if t[5] in (1, 3)]
    W_, H_ = 130, 150
    cells = []
    for name, r in sorted(res.items()):
        row = []
        for label, geo, col in ((name, nlpp_hair_geometry(r['record']), np.array([0.55, 0.45, 0.4])),
                                (r['match'][1:-7] + (' =' if r['status'] == 'same style' else ' ~'),
                                 ev[r['match']][0], np.array([0.45, 0.42, 0.55]))):
            ms = fm + [dict(pos=p, nrm=vertex_normals(p, t), uv=np.zeros((len(p), 2)), tris=t, cull=False, shade=flat(col))
                       for p, t in geo]
            for yaw in (0.0, -math.pi / 2):
                gb = raster(ms, yaw, HEAD_CENTRE + np.array([0, -2.0, -2.0]), 22.0, (W_, H_), ss=1)
                row.append(labelled(shade(ms, gb, ss=1), label if yaw == 0 else ''))
        cells.append(row)
    cols = 3
    sh = Image.new('RGB', (W_ * 4 * cols, H_ * ((len(cells) + cols - 1) // cols)), (30, 30, 36))
    for k, row in enumerate(cells):
        for j, im in enumerate(row):
            sh.paste(im, ((k % cols) * 4 * W_ + j * W_, (k // cols) * H_))
    sh.save(os.path.join(OUT, 'hairs_%s.png' % girl))


HAIR_PHYS_BONES = [b for b in range(100, 188) if b not in (152, 153, 154)] + list(range(227, 231)) + list(range(252, 264))


class SwingPose(Pose):
    """a Pose with every hair-chain bone bent by `angle` (rx, local): what the springs do in a swing, to see that the transferred weights move the cards with their chains."""

    def __init__(self, angle=0.35, **kw):
        Pose.__init__(self, **kw)
        self.angle = angle

    def locals(self, skel, face=True):
        from every_mot import euler_mat
        loc = Pose.locals(self, skel, face)
        for b in HAIR_PHYS_BONES:
            if b in skel.index:
                i = skel.index[b]
                bb = skel.bones[i]
                r = list(bb[3])
                r[0] += self.angle
                loc[b] = (euler_mat(*r), np.array(bb[2], float))
        return loc


def cmd_check_hairs(girl='r', per_page=13, only=None, tag=''):
    """contact sheets of every converted hair record, drawn from the built packs with NLPP's materials: NLPP's original | converted front, side, back, front with the hair chains bent (physics) -> hairs_check_<girl>_<page>.png."""
    import every_outfit as eo
    import parts
    from PIL import Image
    path = records_path(girl)
    recs, info = pickle.load(open(path, 'rb')) if os.path.exists(path) else build_records('b', (girl,))
    names = parts.record_names()
    light = SceneLight()
    face_ents = eo.pack_entries(recs[GIRL_FACE_REC[girl]])
    h3 = eo.pack_entries(recs[parts.FACE_MOT_RECORD])[1]
    by = {n: d for t, n, d in h3}
    ov = {(k, p): by[os.path.basename(face_mot_path(k, p, girl))] for k, g in RIG_GROUPS.items() for p in g['poses']}
    top_rec = record_by_name(look(girl)['outfits']['uniform'][1])
    plan = girl_hair_plan(girl)
    W_, H_ = 150, 170
    rows = []
    for hrec, (name, style, status) in sorted(plan.items()):
        if hrec not in recs or (only and name[-3:] not in only):
            continue
        hents = eo.pack_entries(recs[hrec])
        row = []
        for label, ents_o, pose, yaw in (
                ('%s NLPP' % name, None, Pose(None, girl=girl), 0.0),
                ('<- %s' % style.replace('_prefab', '').replace('v%s_00_' % girl, ''), hents,
                 Pose(None, girl=girl, overrides=ov), 0.0),
                ('side', hents, Pose(None, girl=girl, overrides=ov), -math.pi / 2),
                ('back', hents, Pose(None, girl=girl, overrides=ov), math.pi),
                ('chains bent', hents, SwingPose(girl=girl, overrides=ov), -0.6)):
            if ents_o is None:
                ms = (nlpp_part_meshes(GIRL_FACE_REC[girl], pose, girl, 'face', None, light) +
                      nlpp_part_meshes(hrec, pose, girl, 'hair', None, light, face=False))
            else:
                ms = (nlpp_part_meshes(None, pose, girl, 'face', None, light, face_ents) +
                      nlpp_part_meshes(None, pose, girl, 'hair', None, light, hents, face=False))
            ms += nlpp_part_meshes(top_rec, pose, girl, 'cloth', None, light)
            gb = raster(ms, yaw, HEAD_CENTRE + np.array([0, -3.0, -2.0]), 24.0, (W_, H_), ss=1)
            row.append(labelled(shade(ms, gb, ss=1), label))
        rows.append(row)
    for page in range((len(rows) + per_page - 1) // per_page):
        part = rows[page * per_page:(page + 1) * per_page]
        sh = Image.new('RGB', (W_ * 5, H_ * len(part)), (30, 30, 36))
        for r, row in enumerate(part):
            for c, im in enumerate(row):
                sh.paste(im, (c * W_, r * H_))
        sh.save(os.path.join(OUT, 'hairs_check_%s%s_%d.png' % (girl, tag, page + 1)))
    print('pages', (len(rows) + per_page - 1) // per_page)


COVER_SIZE = (110, 120)
COVER_VIEWS = [(math.radians(a), 0.0) for a in range(0, 360, 45)] + [
    (0.0, 1.15), (0.0, 0.55), (math.pi, 0.55), (-0.8, 0.55)]
COVER_BENDS = [('rest', None), ('bend fwd', (0.35, 0.0)), ('bend left', (0.0, 0.35)), ('bend right', (0.0, -0.35))]
BENT_VIEWS = [(math.radians(a), 0.0) for a in (45, 90, 135, 180, 225, 270, 315)] + [(0.0, 1.15)]
SKIN, COVER, OTHER = 1, 2, 3


class BendPose(Pose):
    """a Pose with every hair-chain bone bent by (rx, rz) radians in its local frame."""

    def __init__(self, bend=None, **kw):
        Pose.__init__(self, **kw)
        self.bend = bend

    def locals(self, skel, face=True):
        from every_mot import euler_mat
        loc = Pose.locals(self, skel, face)
        if self.bend:
            for b in HAIR_PHYS_BONES:
                if b in skel.index:
                    bb = skel.bones[skel.index[b]]
                    r = list(bb[3])
                    r[0] += self.bend[0]
                    r[2] += self.bend[1]
                    loc[b] = (euler_mat(*r), np.array(bb[2], float))
        return loc


def label_of(me, uv):
    """per-pixel class of a render mesh: SKIN, COVER (hair, hat, decorations) or OTHER."""
    if me.get('kind') == 'hair':
        return np.full(len(uv), COVER)
    if me.get('kind') == 'face':
        if me.get('material') == 1:
            return np.full(len(uv), SKIN)
        if me.get('material') == 3 and me.get('texs') and len(me['texs']) > 1 and me['texs'][1] is not None:
            return np.where(sample_tex(me['texs'][1], uv)[:, 3] > 0.5, SKIN, COVER)
    return np.full(len(uv), OTHER)


def label_image(meshes, yaw, pitch, centre, positions=False):
    """class per pixel (and, positions=True, the model-space point of every pixel)."""
    mid, nb, uvb, R = raster(meshes, yaw, centre, 16.0, COVER_SIZE, ss=1, pitch=pitch)
    lab = np.zeros(mid.shape, np.uint8)
    for mi, me in enumerate(meshes):
        sel = mid == mi
        if sel.any():
            lab[sel] = label_of(me, uvb[sel])
    if not positions:
        return lab
    H_, W_ = mid.shape
    scale = H_ / 32.0
    yy, xx = np.mgrid[0:H_, 0:W_] + 0.5
    Pv = np.stack([(xx - W_ / 2) / scale, -(yy - H_ / 2) / scale, raster.last_z], 2)
    return lab, Pv @ R + centre


def scalp_zone(P, girl):
    lm = landmarks_nlpp(girl)
    ey = (lm['eyeL'][:, 1].mean() + lm['eyeR'][:, 1].mean()) / 2
    ez = (lm['eyeL'][:, 2].mean() + lm['eyeR'][:, 2].mean()) / 2
    return ((P[..., 1] > ey + 8.0) | ((np.abs(P[..., 0]) > 5.5) & (P[..., 1] > ey + 3.5)) |
            ((P[..., 2] < ez - 8.5) & (P[..., 1] > ey - 3.5)))


def coverage_style(girl, hrec, hents, face_ents, overrides, log=print, save=None):
    """skin pixels of the converted head + hair where NLPP's head + hair shows hair (or a hat): 12 views at rest, 8 views with the hair chains bent forward / left / right."""
    from PIL import Image
    light = SceneLight()
    res = {}
    imgs = []
    for bname, bend in COVER_BENDS:
        views = COVER_VIEWS if bend is None else BENT_VIEWS
        pn = BendPose(bend, girl=girl)
        pb = BendPose(bend, girl=girl, overrides=overrides)
        mn = (nlpp_part_meshes(GIRL_FACE_REC[girl], pn, girl, 'face', None, light) +
              nlpp_part_meshes(hrec, pn, girl, 'hair', None, light, face=False))
        mb = (nlpp_part_meshes(None, pb, girl, 'face', None, light, face_ents) +
              nlpp_part_meshes(None, pb, girl, 'hair', None, light, hents, face=False))
        centre = HEAD_CENTRE + np.array([0.0, -2.0, -1.0])
        for yaw, pitch in views:
            ln = label_image(mn, yaw, pitch, centre)
            lb, pb3 = label_image(mb, yaw, pitch, centre, positions=True)
            bad = (lb == SKIN) & (ln == COVER) & scalp_zone(pb3, girl)
            from scipy.ndimage import binary_erosion
            badc = binary_erosion(bad, iterations=1)
            key = '%s yaw %d pitch %d' % (bname, round(math.degrees(yaw)), round(math.degrees(pitch)))
            res[key] = int(badc.sum())
            if save is not None:
                vis = np.zeros(lb.shape + (3,), np.uint8)
                vis[lb == SKIN] = (240, 205, 185)
                vis[lb == COVER] = (110, 85, 70)
                vis[lb == OTHER] = (60, 60, 160)
                vis[ln == COVER & (lb == 0)] = (60, 60, 60)
                vis[bad] = (255, 0, 0)
                imgs.append((key, Image.fromarray(vis)))
    if save is not None and imgs:
        W_, H_ = COVER_SIZE
        cols = 12
        sh = Image.new('RGB', (W_ * cols, (H_ + 12) * ((len(imgs) + cols - 1) // cols)), (30, 30, 36))
        from PIL import ImageDraw
        d = ImageDraw.Draw(sh)
        for k, (key, im) in enumerate(imgs):
            x, y = (k % cols) * W_, (k // cols) * (H_ + 12)
            sh.paste(im, (x, y + 12))
            d.text((x + 2, y), '%s %d' % (key.replace(' pitch 0', '').replace('yaw ', ''), res[key]), fill=(255, 255, 255))
        sh.save(save)
    return res, max(res.values())


COVER_FAIL_PX = 6


def cmd_coverage(girl='r', only=None):
    """coverage check of every converted hair record of the girl (records_b.pkl) -> coverage_<girl>.json and per-style label sheets cover_<girl>_<style>.png (red = skin where NLPP shows hair)."""
    import every_outfit as eo
    import parts
    path = records_path(girl)
    recs, info = pickle.load(open(path, 'rb'))
    use_girl(girl)
    face_ents = eo.pack_entries(recs[GIRL_FACE_REC[girl]])
    h3 = eo.pack_entries(recs[parts.FACE_MOT_RECORD])[1]
    by = {n: d for t, n, d in h3}
    ov = {(k, p): by[os.path.basename(face_mot_path(k, p, girl))] for k, g in RIG_GROUPS.items() for p in g['poses']}
    cdir = os.path.join(OUT, 'coverage')
    os.makedirs(cdir, exist_ok=True)
    out = {}
    jpath = os.path.join(OUT, 'coverage_%s.json' % girl)
    if only and os.path.exists(jpath):
        out = json.load(open(jpath))
    for hrec, (name, style, status) in sorted(girl_hair_plan(girl).items()):
        if hrec not in recs or (only and name[-3:] not in only):
            continue
        res, worst = coverage_style(girl, hrec, eo.pack_entries(recs[hrec]), face_ents, ov,
                                    save=os.path.join(cdir, 'cover_%s.png' % name))
        bad = {k: v for k, v in res.items() if v > COVER_FAIL_PX}
        out[name] = {'style': style, 'worst_px': worst, 'pass': not bad, 'bad_views': bad}
        print('%s <- %s: %s (worst %d px%s)' % (name, style, 'PASS' if not bad else 'FAIL', worst,
                                               '; ' + ', '.join('%s %d' % kv for kv in sorted(bad.items())) if bad else ''))
        json.dump(out, open(jpath, 'w'), indent=1)
    print('pass %d / %d' % (sum(v['pass'] for v in out.values()), len(out)))


def records_path(girl):
    """the option-B records of one girl built offline for the checks (cmd_records): Rinko's in records_b.pkl as before, Manaka's / Nene's in records_b_<girl>.pkl."""
    return os.path.join(OUT, 'records_b.pkl' if girl == 'r' else 'records_b_%s.pkl' % girl)


def cmd_records(girl):
    """build the girl's option-B records (face, every hair record, face poses, items) offline -> records_path(girl), for the sheets and checks (no img.bin)."""
    recs, info = build_records('b', (girl,))
    pickle.dump((recs, info), open(records_path(girl), 'wb'))
    print('wrote', records_path(girl), len(recs), 'records')


def use_girl(girl):
    """the girl-dependent module state: HEAD_CENTRE."""
    global HEAD_CENTRE
    sk = nlpp_face(girl).skel
    HEAD_CENTRE = sk.T[sk.index[HEAD]] + np.array([0.0, 9.37, -0.92])
    return HEAD_CENTRE


def cmd_repack_face(girl):
    """rebuild the girl's face record and face poses inside records_path(girl), hair records untouched (they carry the face BONE's rest: the eye pivots must not have changed)."""
    import every_outfit as eo
    import parts
    path = records_path(girl)
    recs, info = pickle.load(open(path, 'rb'))
    d, ems, hair, _ = head_setup(girl)
    rig = load_rig(girl)
    overrides, _ = ssdr_mots(nlpp_face(girl).skel, girl, rig)
    bm = build_option_b(girl, ems, rig, 'ssdr', sphere_eyes=True)
    packs = pack_option_b(girl, bm, None, None, b_textures(girl), overrides, hairs=False)
    rec = GIRL_FACE_REC[girl]
    bone = lambda b: next(dd for t, n, dd in eo.pack_entries(b)[1] if t == 'BONE')
    if bone(packs[rec][0][0]) != bone(recs[rec]):
        raise SystemExit('every_head: the face BONE changed: rebuild every record (`records %s`)' % girl)
    recs[rec] = packs[rec][0][0]
    info[rec] = {k: v for k, v in packs[rec][1].items() if k != 'textures'}
    recs[parts.FACE_MOT_RECORD] = packs[parts.FACE_MOT_RECORD][0][0]
    pickle.dump((recs, info), open(path, 'wb'))
    print('face record %d and the face poses replaced in %s' % (rec, path))


def cmd_repack_hairs(girl='r', only=None):
    """rebuild the hair records of the girl (only: style numbers) inside records_b.pkl."""
    path = records_path(girl)
    recs, info = pickle.load(open(path, 'rb'))
    use_girl(girl)
    s_, t_, _ = fit_similarity(every_meshes(load_every(girl)), girl)
    import every_outfit as eo
    fb = next(d for t, n, d in eo.pack_entries(recs[GIRL_FACE_REC[girl]])[1] if t == 'BONE')
    for hrec, (name, style, status) in sorted(girl_hair_plan(girl).items()):
        if only and name[-3:] not in only:
            continue
        built, hinfo, _, _ = hair_pack(girl, hrec, style, s_, t_, face_bone=fb)
        recs[hrec] = built[0]
        info[hrec] = {k: v for k, v in hinfo.items() if k != 'textures'}
        print('  %s <- %s: %d tris' % (name, style, hinfo['tris']))
    pickle.dump((recs, info), open(path, 'wb'))


HAIR_CLS, HAT_CLS = 2, 4


def label_hat_of(me, uv):
    """SKIN / HAIR_CLS (hair material 0) / HAT_CLS (the hair record's other materials) / OTHER."""
    if me.get('kind') == 'hair':
        return np.full(len(uv), HAIR_CLS if me.get('material') == 0 else HAT_CLS)
    return label_of(me, uv)


def cmd_hat_check(girl='r', styles=('017', '117', '217', '018', '118', '218', '019', '119', '219'), tag=''):
    """the hat styles at 2x zoom: NLPP | converted front, side, back, three-quarter back, top, chains bent."""
    import every_outfit as eo
    import parts
    from PIL import Image, ImageDraw
    from scipy.ndimage import binary_erosion
    recs, info = pickle.load(open(records_path(girl), 'rb'))
    use_girl(girl)
    face_ents = eo.pack_entries(recs[GIRL_FACE_REC[girl]])
    h3 = eo.pack_entries(recs[parts.FACE_MOT_RECORD])[1]
    by = {n: d for t, n, d in h3}
    ov = {(k, p): by[os.path.basename(face_mot_path(k, p, girl))] for k, g in RIG_GROUPS.items() for p in g['poses']}
    light = SceneLight()
    views = [('front', 0.0, 0.0, None), ('side', -math.pi / 2, 0.0, None), ('back', math.pi, 0.0, None),
             ('3/4 back', math.pi * 0.75, 0.0, None), ('top', 0.0, 1.1, None), ('bent', -0.6, 0.0, (0.35, 0.2))]
    size, half = (220, 220), 10.5
    rows, counts = [], {}
    for hrec, (name, style, status) in sorted(girl_hair_plan(girl).items()):
        if name[-3:] not in styles:
            continue
        hents = eo.pack_entries(recs[hrec])
        row = []
        cnt = {}
        for vn, yaw, pitch, bend in views:
            pn = BendPose(bend, girl=girl)
            pb = BendPose(bend, girl=girl, overrides=ov)
            mn = (nlpp_part_meshes(GIRL_FACE_REC[girl], pn, girl, 'face', None, light) +
                  nlpp_part_meshes(hrec, pn, girl, 'hair', None, light, face=False))
            mb = (nlpp_part_meshes(None, pb, girl, 'face', None, light, face_ents) +
                  nlpp_part_meshes(None, pb, girl, 'hair', None, light, hents, face=False))
            centre = HEAD_CENTRE + np.array([0.0, 1.0, 0.0])
            res_ = []
            for ms in (mn, mb):
                mid, nb_, uvb, R = raster(ms, yaw, centre, half, size, ss=1, pitch=pitch)
                zfull = raster.last_z.copy()
                lab = np.zeros(mid.shape, np.uint8)
                for mi, me in enumerate(ms):
                    sel = mid == mi
                    if sel.any():
                        lab[sel] = label_hat_of(me, uvb[sel])
                hat_only = [me for me in ms if me.get('kind') == 'hair' and me.get('material') != 0]
                hmask = np.zeros(mid.shape, bool)
                if hat_only:
                    hm_, _, _, _ = raster(hat_only, yaw, centre, half, size, ss=1, pitch=pitch)
                    hmask = hm_ >= 0
                H_, W_ = mid.shape
                sc = H_ / (2 * half)
                yy, xx = np.mgrid[0:H_, 0:W_] + 0.5
                P3 = np.stack([(xx - W_ / 2) / sc, -(yy - H_ / 2) / sc, zfull], 2) @ R + centre
                res_.append((lab, hmask, P3))
            (ln, hn, _), (lb, hb, pb3) = res_
            over = binary_erosion((lb == HAIR_CLS) & (ln == HAT_CLS), iterations=1)
            over_nlpp = int(binary_erosion((ln == HAIR_CLS) & hn & (lb == HAT_CLS), iterations=1).sum())
            scalp = binary_erosion((lb == SKIN) & ((ln == HAIR_CLS) | (ln == HAT_CLS)) & scalp_zone(pb3, girl),
                                   iterations=1)
            cnt[vn] = (int(over.sum()), int(scalp.sum()), over_nlpp)
            if vn == 'front':
                gb = raster(mn, yaw, centre, half, size, pitch=pitch)
                row.append(labelled(shade(mn, gb), '%s NLPP' % name))
            gb = raster(mb, yaw, centre, half, size, pitch=pitch)
            im = np.asarray(shade(mb, gb)).copy()
            im[over] = (255, 0, 255)
            im[scalp] = (255, 0, 0)
            row.append(labelled(Image.fromarray(im), '%s %s over %d (NLPP %d) scalp %d' % (
                style[6:9], vn, cnt[vn][0], cnt[vn][2], cnt[vn][1])))
        rows.append(row)
        counts[name] = cnt
        print(name, style, cnt)
    W_, H_ = size
    sh = Image.new('RGB', (W_ * len(rows[0]), H_ * len(rows)), (30, 30, 36))
    for r, row in enumerate(rows):
        for c, im in enumerate(row):
            sh.paste(im, (c * W_, r * H_))
    sh.save(os.path.join(OUT, 'hat_check_%s%s.png' % (girl, tag)))
    json.dump(counts, open(os.path.join(OUT, 'hat_check_%s.json' % girl), 'w'), indent=1)


def cmd_stats(girl='r'):
    d, ems, hair, (s, t, rep) = head_setup(girl)
    print('EVERY head (%s):' % girl)
    for m in ems:
        print('  %-22s %4d verts %4d tris  shapes %2d  materials %s' % (
            m['name'], len(m['pos']), len(all_tris(m)), len(m['shapes']), sorted({mt for _, mt in m['subs']})))
    print('  total %d verts %d tris' % (sum(len(m['pos']) for m in ems), sum(len(all_tris(m)) for m in ems)))
    print('EVERY hair %s: %d meshes, %d verts, %d tris' % (d['hair_name'], len(hair), sum(len(m['pos']) for m in hair),
                                                          sum(len(all_tris(m)) for m in hair)))
    print('placement:', json.dumps(rep))


def cmd_rig(girl='r', ssdr=8):
    d, ems, hair, (s, t, rep) = head_setup(girl)
    by = {m['name']: m for m in ems}
    part = nlpp_face(girl)
    out = {}
    for group, g in RIG_GROUPS.items():
        me = by[g['mesh']]
        res = solve_group(me, group, part.skel, girl, ssdr_iters=ssdr)
        mot = res['motion']
        line = {'verts': len(me['pos']), 'moving': int((~res['rigid']).sum()),
                'every_max_motion_cm': float(mot.max())}
        for key in ('nlpp', 'ssdr'):
            if 'err_' + key in res:
                e = np.array(res['err_' + key])
                line[key] = {'rms_mm_mean': round(float(e[:, 0].mean()) * 10, 2),
                             'rms_mm_worst': round(float(e[:, 0].max()) * 10, 2),
                             'max_mm_worst': round(float(e[:, 1].max()) * 10, 2),
                             'worst_pose': g['poses'][int(e[:, 1].argmax())]}
        e0 = [np.linalg.norm(res['Y'][p] - res['Y'].mean(0), axis=1) for p in range(len(g['poses']))]
        line['no_rig_max_mm'] = round(float(max(x.max() for x in e0)) * 10, 2)
        print(group, json.dumps(line))
        out[group] = line
        pickle.dump(res, open(os.path.join(OUT, 'rig_%s_%s.pkl' % (girl, group)), 'wb'), 2)
    json.dump(out, open(os.path.join(OUT, 'rig_%s.json' % girl), 'w'), indent=1)


def main(argv):
    """`a+b+c GIRL ...`: the steps a, b and c one after another in this process, each as when it runs alone."""
    if len(argv) >= 2 and '+' in argv[1]:
        for cmd in argv[1].split('+'):
            main_one([argv[0], cmd] + argv[2:])
        return
    main_one(argv)


def main_one(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd, args = argv[1], argv[2:]
    opts = {}
    pos = []
    i = 0
    while i < len(args):
        if args[i].startswith('--'):
            opts[args[i][2:]] = args[i + 1]
            i += 2
        else:
            pos.append(args[i])
            i += 1
    girl = pos[0] if pos else 'r'
    if not cmd.startswith('dump') and cmd != 'rig':
        use_girl(girl)
    if cmd == 'dump':
        cmd_dump(girl, opts.get('hair'))
    elif cmd == 'dump_hairs':
        cmd_dump_hairs(girl)
    elif cmd == 'dump_hair_textures':
        cmd_dump_hair_textures(girl)
    elif cmd == 'stats':
        cmd_stats(girl)
    elif cmd == 'rig':
        cmd_rig(girl, int(opts.get('ssdr', 8)))
    elif cmd == 'bake_a':
        cmd_bake_a(girl, int(opts.get('scale', 2)))
    elif cmd == 'pack':
        cmd_pack(girl, opts.get('image', '1') == '1')
    elif cmd == 'rank_donors':
        cmd_rank_donors(girl)
    elif cmd == 'hairs':
        cmd_hairs(girl)
    elif cmd == 'check_hairs':
        only = opts.get('only')
        cmd_check_hairs(girl, only=only.split(',') if only else None, tag=opts.get('tag', ''))
    elif cmd == 'records':
        cmd_records(girl)
    elif cmd == 'repack_face':
        cmd_repack_face(girl)
    elif cmd == 'skin_tone':
        cmd_skin_tone(girl)
    elif cmd == 'preview_faces':
        cmd_preview_faces(girl)
    elif cmd == 'repack_hairs':
        only = opts.get('only')
        cmd_repack_hairs(girl, only.split(',') if only else None)
    elif cmd == 'hat_check':
        only = opts.get('only')
        cmd_hat_check(girl, tuple(only.split(',')) if only else
                      ('017', '117', '217', '018', '118', '218', '019', '119', '219'), opts.get('tag', ''))
    elif cmd == 'coverage':
        only = opts.get('only')
        if opts.get('rest') == '1':
            global COVER_BENDS
            COVER_BENDS = COVER_BENDS[:1]
        if opts.get('nohats') == '1':
            only = ','.join(sorted({n[-3:] for n in json.load(open(os.path.join(OUT, 'hairs_%s.json' % girl)))
                                    if n[-3:] not in HAT_STYLES and not n.endswith('607')}))
        cmd_coverage(girl, only.split(',') if only else None)
    elif cmd == 'items':
        cmd_items(girl)
    elif cmd == 'seams':
        cmd_seams(girl)
    elif cmd == 'render':
        cmd_render(girl, opts.get('rows', 'all'))
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
