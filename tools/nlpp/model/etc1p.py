# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""A perceptual ETC1 encoder (numpy) for 3DS textures, with tex3ds as a per-block fallback."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

MOD = np.array([(2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183)], np.float32)
MODS = np.stack([MOD[:, 0], MOD[:, 1], -MOD[:, 0], -MOD[:, 1]], 1)
W = np.array([0.299, 0.587, 0.114], np.float32) * 3.0
BAYER4 = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) + 0.5) / 16 - 0.5


def blocks_of(img):
    """(H,W,C) -> (N, 16, C) blocks in the GPU's order, pixel index i = x * 4 + y."""
    H, Wd = img.shape[:2]
    C = img.shape[2]
    t = img.reshape(H // 8, 8, Wd // 8, 8, C).transpose(0, 2, 1, 3, 4)
    out = []
    for by, bx in ((0, 0), (0, 4), (4, 0), (4, 4)):
        out.append(t[:, :, by:by + 4, bx:bx + 4])
    b = np.stack(out, 2)
    b = b.transpose(0, 1, 2, 4, 3, 5)
    return b.reshape(-1, 16, C)


def image_of(blocks, H, Wd):
    C = blocks.shape[-1]
    b = blocks.reshape(H // 8, Wd // 8, 4, 4, 4, C).transpose(0, 1, 2, 4, 3, 5)
    t = np.zeros((H // 8, Wd // 8, 8, 8, C), blocks.dtype)
    for k, (by, bx) in enumerate(((0, 0), (0, 4), (4, 0), (4, 4))):
        t[:, :, by:by + 4, bx:bx + 4] = b[:, :, k]
    return t.transpose(0, 2, 1, 3, 4).reshape(H, Wd, C)


SUB = np.zeros((2, 2, 8), np.int64)
for _f in range(2):
    _s = [[], []]
    for _x in range(4):
        for _y in range(4):
            _s[(_y >= 2) if _f else (_x >= 2)].append(_x * 4 + _y)
    SUB[_f] = np.array(_s)


def decode_words(words):
    """(N,) uint64 -> (N, 16, 3) uint8."""
    hi = (words >> np.uint64(32)).astype(np.int64)
    lo = (words & np.uint64(0xffffffff)).astype(np.int64)
    flip, diff = hi & 1, (hi >> 1) & 1
    t1, t2 = (hi >> 5) & 7, (hi >> 2) & 7
    r1, g1, b1 = (hi >> 27) & 31, (hi >> 19) & 31, (hi >> 11) & 31
    sx = lambda v: np.where(v & 4, v - 8, v)
    r2, g2, b2 = (r1 + sx((hi >> 24) & 7)) & 31, (g1 + sx((hi >> 16) & 7)) & 31, (b1 + sx((hi >> 8) & 7)) & 31
    e5 = lambda v: (v << 3) | (v >> 2)
    bd1 = np.stack([e5(r1), e5(g1), e5(b1)], 1)
    bd2 = np.stack([e5(r2), e5(g2), e5(b2)], 1)
    bi1 = np.stack([(hi >> 28) & 15, (hi >> 20) & 15, (hi >> 12) & 15], 1) * 17
    bi2 = np.stack([(hi >> 24) & 15, (hi >> 16) & 15, (hi >> 8) & 15], 1) * 17
    base1 = np.where(diff[:, None] == 1, bd1, bi1)
    base2 = np.where(diff[:, None] == 1, bd2, bi2)
    i = np.arange(16)
    x, y = i // 4, i % 4
    sub = np.where(flip[:, None] == 1, (y >= 2)[None], (x >= 2)[None])
    s = ((lo[:, None] >> i) & 1) | (((lo[:, None] >> (16 + i)) & 1) << 1)
    tbl = np.where(sub, t2[:, None], t1[:, None])
    m = MODS.astype(np.int64)[tbl, s]
    base = np.where(sub[..., None], base2[:, None], base1[:, None])
    return np.clip(base + m[..., None], 0, 255).astype(np.uint8)


def decode(data, w, h, alpha=False):
    step = 16 if alpha else 8
    a = np.frombuffer(data, np.uint64, len(data) // 8)
    words = a[1::2] if alpha else a
    rgb = image_of(decode_words(words), h, w)
    return rgb


def _q4(v):
    return np.clip(np.round(v / 17.0), 0, 15)


def _q5(v):
    return np.clip(np.round(v * 31.0 / 255.0), 0, 31)


def _e4(q):
    return q * 17.0


def _e5(q):
    q = q.astype(np.int64)
    return ((q << 3) | (q >> 2)).astype(np.float32)


def _sub_eval(X, base):
    """X (..., 8, 3) float, base (..., T, 3) 8-bit colours per table (T = 8) -> err (..., T), sel (..., T, 8)."""
    c = np.clip(base[..., :, None, None, :] + MODS[:, None, :, None], 0, 255)
    d = c - X[..., None, :, None, :]
    e = (d * d * W).sum(-1)
    sel = e.argmin(-1)
    return np.take_along_axis(e, sel[..., None], -1)[..., 0].sum(-1), sel


def _fit(X, qf, ef, lim):
    """best (err, q, table, sel) for subblocks X (N, 8, 3) with quantiser qf / expander ef."""
    N = X.shape[0]
    mean = X.mean(1)
    base = np.repeat(mean[:, None], 8, 1)
    for _ in range(2):
        q = qf(base)
        err, sel = _sub_eval(X, ef(q))
        m = MODS[np.arange(8)[None, :, None], sel]
        base = (X[:, None] - m[..., None]).mean(2)
    q = qf(base)
    err, sel = _sub_eval(X, ef(q))
    order = np.argsort(err, 1)[:, :2]
    best = (np.full(N, np.inf, np.float32), np.zeros((N, 3)), np.zeros(N, np.int64), np.zeros((N, 8), np.int64))
    offs = np.array([(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)], np.float32)
    for k in range(2):
        t = order[:, k]
        q0 = q[np.arange(N), t]
        cand = np.clip(q0[:, None] + offs[None], 0, lim)
        base8 = ef(cand)
        c = np.clip(base8[:, :, None, None, :] + MODS[t][:, None, None, :, None], 0, 255)
        d = c - X[:, None, :, None, :]
        e = (d * d * W).sum(-1)
        s = e.argmin(-1)
        ee = np.take_along_axis(e, s[..., None], -1)[..., 0].sum(-1)
        j = ee.argmin(1)
        ev = ee[np.arange(N), j]
        better = ev < best[0]
        best[0][better] = ev[better]
        best[1][better] = cand[np.arange(N), j][better]
        best[2][better] = t[better]
        best[3][better] = s[np.arange(N), j][better]
    return best


def _fixed(X, q, ef):
    """best table / selectors for subblocks X with a fixed quantised base q (N,3)."""
    err, sel = _sub_eval(X, np.repeat(ef(q)[:, None], 8, 1))
    t = err.argmin(1)
    N = X.shape[0]
    return err[np.arange(N), t], t, sel[np.arange(N), t]


def _encode_chunk(B):
    """B (N,16,3) float -> (N,) uint64 words, (N,) errors."""
    N = B.shape[0]
    best_err = np.full(N, np.inf, np.float32)
    best_w = np.zeros(N, np.uint64)
    for flip in (0, 1):
        X1, X2 = B[:, SUB[flip, 0]], B[:, SUB[flip, 1]]
        e1, q1, t1, s1 = _fit(X1, _q4, _e4, 15)
        e2, q2, t2, s2 = _fit(X2, _q4, _e4, 15)
        w = _pack(flip, 0, q1, q2, t1, t2, s1, s2)
        e = e1 + e2
        upd = e < best_err
        best_err[upd], best_w[upd] = e[upd], w[upd]
        d1 = _fit(X1, _q5, _e5, 31)
        d2 = _fit(X2, _q5, _e5, 31)
        for first in (0, 1):
            (ea, qa, ta, sa), Xo = (d1, X2) if first == 0 else (d2, X1)
            (eb_, qb_, tb_, sb_) = d2 if first == 0 else d1
            qb = np.clip(qb_, qa - 4, qa + 3)
            qb = np.clip(qb, 0, 31)
            moved = (qb != qb_).any(1)
            eb, tb, sb = eb_.copy(), tb_.copy(), sb_.copy()
            if moved.any():
                ef_, tf_, sf_ = _fixed(Xo[moved], qb[moved], _e5)
                eb[moved], tb[moved], sb[moved] = ef_, tf_, sf_
            if first == 0:
                w = _pack(flip, 1, qa, qb, ta, tb, sa, sb)
            else:
                w = _pack(flip, 1, qb, qa, tb, ta, sb, sa)
            e = ea + eb
            upd = e < best_err
            best_err[upd], best_w[upd] = e[upd], w[upd]
    return best_w, best_err


def _pack(flip, diff, q1, q2, t1, t2, s1, s2):
    q1 = q1.astype(np.int64)
    q2 = q2.astype(np.int64)
    if diff:
        d = (q2 - q1) & 7
        hi = (q1[:, 0] << 27) | (d[:, 0] << 24) | (q1[:, 1] << 19) | (d[:, 1] << 16) | (q1[:, 2] << 11) | (d[:, 2] << 8)
    else:
        hi = (q1[:, 0] << 28) | (q2[:, 0] << 24) | (q1[:, 1] << 20) | (q2[:, 1] << 16) | (q1[:, 2] << 12) | (q2[:, 2] << 8)
    hi = hi | (t1.astype(np.int64) << 5) | (t2.astype(np.int64) << 2) | (diff << 1) | flip
    lo = np.zeros(len(q1), np.int64)
    for k, (idx, s) in enumerate(((SUB[flip, 0], s1), (SUB[flip, 1], s2))):
        for j, i in enumerate(idx):
            v = s[:, j].astype(np.int64)
            lo |= ((v & 1) << i) | ((v >> 1) << (16 + i))
    return ((hi.astype(np.uint64) << np.uint64(32)) | lo.astype(np.uint64)).astype(np.uint64)


def block_error(B, words):
    d = decode_words(words).astype(np.float32) - B
    return (d * d * W).sum((1, 2))


def encode_words(rgb, dither=0.0, ref_words=None, chunk=2048):
    """(H,W,3) uint8 -> (N,) uint64 ETC1 words in GPU order."""
    H, Wd = rgb.shape[:2]
    src = rgb.astype(np.float32)
    B0 = blocks_of(src)
    if dither:
        d = np.tile(BAYER4, (H // 4, Wd // 4))[..., None] * (dither * 8.0)
        B = blocks_of(np.clip(src + d, 0, 255))
    else:
        B = B0
    out = np.zeros(len(B), np.uint64)
    for k in range(0, len(B), chunk):
        w, _ = _encode_chunk(B[k:k + chunk])
        out[k:k + chunk] = w
    if ref_words is not None:
        e_new = block_error(B0, out)
        e_ref = block_error(B0, ref_words)
        keep = e_ref < e_new
        out[keep] = ref_words[keep]
    return out


def tex3ds_words(rgb):
    import parts
    from PIL import Image
    data = parts.encode_tex(Image.fromarray(rgb), 12, mip=1, quality='high')
    return np.frombuffer(data, np.uint64).copy()


def encode(rgb, dither=0.0, with_tex3ds=True):
    rgb = np.ascontiguousarray(rgb[..., :3])
    ref = tex3ds_words(rgb) if with_tex3ds else None
    return encode_words(rgb, dither, ref).astype('<u8').tobytes()


def encode_a4(rgba, dither=0.0, with_tex3ds=True):
    rgb = np.ascontiguousarray(rgba[..., :3])
    ref = tex3ds_words(rgb) if with_tex3ds else None
    cw = encode_words(rgb, dither, ref)
    a = blocks_of(rgba[..., 3:4].astype(np.float32))[..., 0]
    a4 = np.clip(np.round(a / 17.0), 0, 15).astype(np.uint64)
    aw = np.zeros(len(a4), np.uint64)
    for i in range(16):
        aw |= a4[:, i] << np.uint64(4 * i)
    out = np.empty(2 * len(cw), np.uint64)
    out[0::2], out[1::2] = aw, cw
    return out.astype('<u8').tobytes()


def weighted_psnr(a, b):
    d = a.astype(np.float32)[..., :3] - b.astype(np.float32)[..., :3]
    mse = (d * d * W).sum(-1).mean() / 3.0
    return 10 * np.log10(255.0 ** 2 / max(mse, 1e-9))


if __name__ == '__main__':
    from PIL import Image
    im = np.asarray(Image.open(sys.argv[1]).convert('RGB'))
    import time
    t = time.time()
    ref = tex3ds_words(im)
    dec_ref = image_of(decode_words(ref), *im.shape[:2])
    mine = encode_words(im, ref_words=None)
    dec_mine = image_of(decode_words(mine), *im.shape[:2])
    both = encode_words(im, ref_words=ref)
    dec_both = image_of(decode_words(both), *im.shape[:2])
    print('%s: tex3ds %.2f dB, etc1p %.2f dB, best-of %.2f dB (luma-weighted PSNR), %.1f s' % (
        sys.argv[1], weighted_psnr(im, dec_ref), weighted_psnr(im, dec_mine), weighted_psnr(im, dec_both), time.time() - t))
