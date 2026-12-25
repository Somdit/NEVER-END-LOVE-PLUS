# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Gloves and wrist bands of a converted EVERY garment (every_outfit.py convert --fit-gloves, nlpp-models.md 9.27)."""
import numpy as np

MARGIN = 0.14
LEAST = 0.13
THROUGH = 0.8
FARTHEST = 0.5
COVER_ROUNDS = 60
NEAR = 64
HANDS = {1: (28, 31, ((137, 138, 139), (140, 141, 142), (143, 144, 145), (146, 147, 148), (149, 150, 151))),
         -1: (40, 43, ((274, 275, 276), (277, 278, 279), (280, 281, 282), (283, 284, 285), (286, 287, 288)))}


def pieces(em, subs, is_skin):
    """the cloth pieces past EVERY's elbow joint that hang together with no other cloth -> [(side, triangles, material)]."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    elbow = [abs(em.joint[i][0]) for i, b in enumerate(em.bones) if b.split('/')[-1].endswith('Forearm')]
    if not elbow:
        return []
    _, grp = np.unique(np.round(em.pos, 3), axis=0, return_inverse=True)
    grp = grp.ravel()
    out = []
    for tris, mat in subs:
        if is_skin(mat) or not len(tris):
            continue
        g = grp[tris]
        n = grp.max() + 1
        lab = connected_components(sp.coo_matrix((np.ones(2 * len(g)), (np.r_[g[:, 0], g[:, 1]], np.r_[g[:, 1], g[:, 2]])),
                                                 (n, n)), directed=False)[1][g[:, 0]]
        for c in np.unique(lab):
            t = tris[lab == c]
            x = em.pos[np.unique(t), 0]
            side = 1 if x.mean() > 0 else -1
            if (side * x).min() > max(elbow):
                out.append((side, t, mat))
    return out


def _rotation(a, b):
    """the smallest rotation taking the direction a to b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1.0 + c)


def _similarity(P, Q):
    """R, s, t of the least-squares similarity P -> Q (Q = s R P + t)."""
    p0, q0 = P.mean(0), Q.mean(0)
    U, S, Vt = np.linalg.svd((Q - q0).T @ (P - p0))
    D = np.diag([1.0, 1.0, np.sign(np.linalg.det(U @ Vt))])
    R = U @ D @ Vt
    s = float((S * np.diag(D)).sum() / ((P - p0) ** 2).sum())
    return R, s, q0 - s * R @ p0


def _radius(P, W, a, u):
    """the thickness of a finger bone: the middle distance of its vertices from the bone's line."""
    v = P[W > 0.6] - a
    if len(v) < 3:
        return None
    return float(np.median(np.linalg.norm(v - np.outer(v @ u, u), axis=1)))


def _reach(P, W, a, u):
    v = P[W > 0.6]
    return float(((v - a) @ u).max()) if len(v) else None


def place(em, v, side, skel, hand):
    """the vertices v of the EVERY mesh on her hand: one affine map per EVERY bone, blended with its weights."""
    fore, wrist, fingers = HANDS[side]
    hp, hW, hb = hand
    hcol = {b: k for k, b in enumerate(hb)}
    J = {}
    for i, wm in enumerate(em.wmap):
        if len(wm) == 1 and em.joint[i][0] * side > 0:
            J.setdefault(wm[0][0], em.joint[i])
    root = [wrist] + [f[0] for f in fingers if f[0] in J]
    J[wrist] = next(em.joint[i] for i, b in enumerate(em.bones)
                    if b.split('/')[-1].endswith('Hand') and em.joint[i][0] * side > 0)
    maps = {}
    if len(root) >= 4:
        R, s, t = _similarity(np.array([J[b] for b in root]), np.array([skel.pos(b) for b in root]))
        t = t + 0.5 * (skel.pos(wrist) - (s * R @ J[wrist] + t))
    else:
        e = next(em.joint[i] for i, b in enumerate(em.bones) if b.split('/')[-1].endswith('Forearm') and em.joint[i][0] * side > 0)
        R, s = _rotation(J[wrist] - e, skel.pos(wrist) - skel.pos(fore)), 1.0
        t = skel.pos(wrist) - R @ J[wrist]
    base = (s * R, t)
    dense = {}
    for k in range(4):
        for b in np.unique(em.bone[v, k]):
            q = em.wmap[b][0][0]
            m = em.bone[v, k] == b
            dense.setdefault(q, np.zeros(len(v)))[m] += em.weight[v, k][m]
    P = em.pos[v]
    for f in fingers:
        for j, b in enumerate(f):
            if b not in dense or b not in J:
                continue
            a, q = J[b], skel.pos(b)
            hw = hW[:, hcol[b]] if b in hcol else np.zeros(len(hp))
            if j < 2 and f[j + 1] in J:
                de, dn = J[f[j + 1]] - a, skel.pos(f[j + 1]) - q
                along = np.linalg.norm(dn) / np.linalg.norm(de)
            else:
                de = a - J[f[j - 1]] if j and f[j - 1] in J else np.array([side, 0.0, 0.0])
                dn = q - skel.pos(f[j - 1])
                re, rn = _reach(P, dense[b], a, de / np.linalg.norm(de)), _reach(hp, hw, q, dn / np.linalg.norm(dn))
                along = (rn + MARGIN) / re if re and rn else s
            ue, un = de / np.linalg.norm(de), dn / np.linalg.norm(dn)
            re, rn = _radius(P, dense[b], a, ue), _radius(hp, hw, q, un)
            across = (rn + MARGIN) / re if re and rn else s
            A = _rotation(ue, un) @ (across * np.eye(3) + (along - across) * np.outer(ue, ue))
            maps[b] = (A, q - A @ a)
    out, total = np.zeros_like(P), np.zeros(len(P))
    for b, w in dense.items():
        A, t = maps.get(b, base)
        out += w[:, None] * (P @ A.T + t)
        total += w
    return out / total[:, None]


def surface_points(pos, tris, step):
    """points at most about `step` cm apart on the triangles -> (triangle, its corner weights)."""
    e = max(np.linalg.norm(pos[tris[:, a]] - pos[tris[:, b]], axis=1).max() for a, b in ((0, 1), (1, 2), (2, 0)))
    n = max(1, int(np.ceil(e / step)))
    size = np.max([np.linalg.norm(pos[tris[:, a]] - pos[tris[:, b]], axis=1) for a, b in ((0, 1), (1, 2), (2, 0))], axis=0)
    ti, bc = [], []
    for k in range(1, n + 1):
        m = np.nonzero(np.ceil(size / step).clip(1, n) == k)[0]
        g = np.array([(a, b, k - a - b) for a in range(k + 1) for b in range(k + 1 - a)], float) / k
        ti.append(np.repeat(m, len(g)))
        bc.append(np.tile(g, (len(m), 1)))
    return np.concatenate(ti), np.vstack(bc)


def crossing(pos, tris, points, normals, far):
    """where the line through each point along its normal meets the piece: the nearest crossing within `far` cm outside the point, else within `far` inside it -> (distance, + outside; nan: none, triangle)."""
    from scipy.spatial import cKDTree
    corner = pos[tris]
    cand = cKDTree(corner.mean(1)).query(points, min(NEAR, len(tris)))[1]
    a, e1, e2 = corner[cand, 0], corner[cand, 1] - corner[cand, 0], corner[cand, 2] - corner[cand, 0]
    d = np.broadcast_to(normals[:, None], a.shape)
    h, q = np.cross(d, e2), points[:, None] - a
    det = np.einsum('nkd,nkd->nk', h, e1)
    c = np.cross(q, e1)
    with np.errstate(divide='ignore', invalid='ignore'):
        u, v = np.einsum('nkd,nkd->nk', q, h) / det, np.einsum('nkd,nkd->nk', d, c) / det
        r = np.einsum('nkd,nkd->nk', c, e2) / det
    area2 = np.maximum(np.linalg.norm(np.cross(e1, e2), axis=2), 1e-9)
    ok = (det < -0.5 * area2) & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (np.abs(r) <= far)
    out, ins = np.where(ok & (r >= 0), r, np.inf), np.where(ok & (r < 0), -r, np.inf)
    ko, ki, row = out.argmin(1), ins.argmin(1), np.arange(len(points))
    has_o, has_i = np.isfinite(out[row, ko]), np.isfinite(ins[row, ki])
    return (np.where(has_o, out[row, ko], np.where(has_i, -ins[row, ki], np.nan)), cand[row, np.where(has_o, ko, ki)])


def cover(pos, tris, skin):
    """pos moved along her skin's outward normals until no skin point (skin: points, normals of her hand and forearm) stands through it or lies less than LEAST under it, by at most FARTHEST in all."""
    import every_outfit as eo
    _, grp = eo.welded_adjacency(pos, tris)
    first = np.zeros(grp.max() + 1, int)
    first[grp] = np.arange(len(grp))
    base = pos[first]
    P = base.copy()
    for _ in range(COVER_ROUNDS):
        dist, tri = crossing(P[grp], tris, skin[0], skin[1], THROUGH)
        ex = np.nan_to_num(LEAST - dist, nan=0.0).clip(0.0, THROUGH)
        k = np.nonzero(ex > 1e-3)[0]
        if not len(k):
            break
        k = k[np.argsort(ex[k])]
        move = np.zeros_like(P)
        for c in range(3):
            g = grp[tris[tri[k], c]]
            big = np.linalg.norm(move[g], axis=1) < ex[k]
            move[g[big]] = (ex[k, None] * skin[1][k])[big]
        P += move
        off = P - base
        far = np.linalg.norm(off, axis=1, keepdims=True)
        P = base + off * np.minimum(1.0, FARTHEST / np.maximum(far, 1e-9))
    out = P[grp]
    dist, _ = crossing(out, tris, skin[0], skin[1], THROUGH)
    return out, int(np.isfinite(dist).sum()), int((dist < 0).sum())


def vertex_normals(pos, tris):
    fn = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    _, grp = np.unique(np.round(pos, 3), axis=0, return_inverse=True)
    grp = grp.ravel()
    g = np.zeros((grp.max() + 1, 3))
    for k in range(3):
        np.add.at(g, grp[tris[:, k]], fn)
    g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
    return g[grp]


def hand_surfaces(girl, side):
    """NLPP's hand on that side: [(positions, triangles, normals, bone ids, weights)]."""
    import every_outfit as eo
    return [(p, t[side * p[t[:, 0], 0] > 0], n, ids, w) for p, t, n, ids, w in eo.part_surfaces(eo.record_by_name('%s_hand' % girl))]


def dense_weights(surfs):
    """the vertices of the surfaces' triangles -> (positions, dense weights, bones)."""
    bones = sorted({int(b) for p, t, n, ids, w in surfs for b in ids[np.unique(t)][w[np.unique(t)] > 0]})
    col = {b: k for k, b in enumerate(bones)}
    P, W = [], []
    for p, t, n, ids, w in surfs:
        u = np.unique(t)
        d = np.zeros((len(u), len(bones)))
        for k in range(4):
            for r in np.nonzero(w[u, k] > 0)[0]:
                d[r, col[int(ids[u[r], k])]] += w[u[r], k]
        P.append(p[u])
        W.append(d)
    return np.vstack(P), np.vstack(W), bones


def take(ems, girl, skel, is_skin):
    """the glove pieces out of the garment's meshes (their triangles leave subs), placed on her hands -> [{side, mat, uv, tris, pos}], finished by finish() once the garment's own skin has its place."""
    out = []
    for ent in ems:
        em = ent[0]
        found = pieces(em, ent[3], is_skin)
        for side, tris, mat in found:
            v, inv = np.unique(tris, return_inverse=True)
            out.append(dict(side=side, mat=mat, uv=em.uv[v], tris=inv.reshape(-1, 3),
                            pos=place(em, v, side, skel, dense_weights(hand_surfaces(girl, side)))))
        if found:
            drop = {tuple(x) for _, t, m in found for x in t}
            ent[3] = [(np.array([x for x in t if tuple(x) not in drop], int).reshape(-1, 3), m) for t, m in ent[3]]
    return out


def finish(gloves, ems, girl, is_skin, log=print):
    """the pieces over her hand and over the garment's own arm skin, on the weights of the skin below them -> [(material, positions, normals, uv, bone ids, weights, triangles)] ready for the part."""
    import every_outfit as eo
    out = []
    for g in gloves:
        side, tris = g['side'], g['tris']
        x0 = np.abs(g['pos'][:, 0]).min() - 6.0
        surfs = hand_surfaces(girl, side)
        for em, pos, nrm, subs in ems:
            for t, mat in subs:
                if is_skin(mat) and len(t):
                    t = t[(side * pos[t, 0]).min(1) > x0]
                    if len(t):
                        surfs.append((pos, t, nrm) + tuple(em.nlpp_weights))
        pts, nrm = [], []
        for p, t, n, ids, w in surfs:
            ti, bc = surface_points(p, t, 0.2)
            pts.append(np.einsum('nk,nkd->nd', bc, p[t[ti]]))
            nrm.append(np.einsum('nk,nkd->nd', bc, vertex_normals(p, t)[t[ti]]))
        pos, under, left = cover(g['pos'], tris, (np.vstack(pts), np.vstack(nrm)))
        n = vertex_normals(pos, tris)
        ids, ws = eo.transfer_weights(pos, n, tris, eo.surface_samples(surfs, step=0.3))
        out.append((g['mat'], pos, n, g['uv'], ids, ws, tris))
        log('  glove (%s hand): %d vertices on her hand by its joints, |x| %.1f..%.1f, moved out by up to %.2f cm; %d of %d '
            'skin points still through it' % ('left' if side > 0 else 'right', len(pos), np.abs(pos[:, 0]).min(), np.abs(pos[:, 0]).max(),
                                          np.linalg.norm(pos - g['pos'], axis=1).max(), left, under))
    return out
