# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""every_outfit.line_hits for many lines and several triangle sets at once, with the search on the GPU (CuPy) and the decision on the CPU, so the result does not depend on the device."""
import os

import numpy as np

MARGIN = 0.01
_cp = []


def _cuda_dlls():
    """CuPy installed with the nvidia-cuda-nvrtc-cu12 / nvidia-cuda-runtime-cu12 wheels: their DLL folders on the search path and their headers as CUDA_PATH, so no CUDA toolkit is needed."""
    import sys
    base = os.path.join(sys.prefix, 'Lib', 'site-packages', 'nvidia')
    bins = [os.path.join(base, d, 'bin') for d in ('cuda_nvrtc', 'cuda_runtime')]
    bins = [b for b in bins if os.path.isdir(b)]
    if not bins:
        return
    for b in bins:
        os.add_dll_directory(b)
    os.environ['PATH'] = os.pathsep.join(bins + [os.environ.get('PATH', '')])
    os.environ['CUDA_PATH'] = os.path.join(base, 'cuda_runtime')


def available():
    """CuPy with a CUDA device (and LAYER_MOTION_GPU not 0)."""
    if not _cp:
        mod = None
        if os.environ.get('LAYER_MOTION_GPU', '1') != '0':
            try:
                _cuda_dlls()
                import cupy
                cupy.cuda.runtime.getDeviceCount()
                mod = cupy
            except Exception:
                mod = None
        _cp.append(mod)
    return _cp[0] is not None


_SRC = r"""
extern "C" __global__ void near_pairs(const float* o, const float* d, const int* lo, const int* hi, int n,
                                      const float* cen, const float* rad, float rf, float rb,
                                      int* out, int cap, int* count) {
    // each line i: the triangles lo[i] .. hi[i]-1 whose sphere comes within its segment
    int i = blockDim.x * blockIdx.x + threadIdx.x;
    if (i >= n) return;
    float ox = o[3 * i], oy = o[3 * i + 1], oz = o[3 * i + 2];
    float dx = d[3 * i], dy = d[3 * i + 1], dz = d[3 * i + 2];
    float sx = ox - rb * dx, sy = oy - rb * dy, sz = oz - rb * dz;
    float len = rf + rb;
    for (int k = lo[i]; k < hi[i]; k++) {
        float cx = cen[3 * k] - sx, cy = cen[3 * k + 1] - sy, cz = cen[3 * k + 2] - sz;
        float s = fminf(fmaxf(cx * dx + cy * dy + cz * dz, 0.0f), len);
        float ex = cx - s * dx, ey = cy - s * dy, ez = cz - s * dz;
        float r = rad[k];
        if (ex * ex + ey * ey + ez * ez <= r * r) {
            int j = atomicAdd(count, 1);
            if (j < cap) { out[2 * j] = i; out[2 * j + 1] = k; }
        }
    }
}
"""
_kern = []


def _near_pairs(orig, dirs, lo, hi, cen, rad, reach_f, reach_b):
    """(line, triangle) pairs of the search, as int64 arrays."""
    cp = _cp[0]
    if not _kern:
        _kern.append(cp.RawKernel(_SRC, 'near_pairs'))
    n = len(orig)
    if not n:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    args = [cp.asarray(orig, cp.float32), cp.asarray(dirs, cp.float32), cp.asarray(lo, cp.int32),
            cp.asarray(hi, cp.int32), np.int32(n), cp.asarray(cen, cp.float32), cp.asarray(rad, cp.float32),
            np.float32(reach_f), np.float32(reach_b)]
    cap = max(1 << 16, 16 * n)
    while True:
        out = cp.empty(2 * cap, cp.int32)
        count = cp.zeros(1, cp.int32)
        _kern[0](((n + 127) // 128,), (128,), tuple(args) + (out, np.int32(cap), count))
        m = int(count.get()[0])
        if m <= cap:
            pairs = out[:2 * m].reshape(-1, 2).get().astype(np.int64)
            return pairs[:, 0], pairs[:, 1]
        cap = m


class Triangles:
    """a set of triangles in groups (one garment, or one triangle list per bottom): line_hits' per-triangle values and the search's spheres."""

    def __init__(self, groups):
        A, E1, E2, FN, start, end, off = [], [], [], [], [], [], 0
        for pos, tris in groups:
            a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
            e1, e2 = b - a, c - a
            fn = np.cross(e1, e2)
            fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
            A.append(a), E1.append(e1), E2.append(e2), FN.append(fn)
            start.append(off)
            off += len(tris)
            end.append(off)
        self.a, self.e1, self.e2, self.fn = (np.concatenate(x) if x else np.zeros((0, 3)) for x in (A, E1, E2, FN))
        self.start, self.end = np.array(start, np.int64), np.array(end, np.int64)
        c = self.a + (self.e1 + self.e2) / 3.0
        corners = np.stack([self.a, self.a + self.e1, self.a + self.e2], 1)
        self.cen = c
        self.rad = np.linalg.norm(corners - c[:, None, :], axis=2).max(1) + MARGIN


def nearest(orig, dirs, group, T, reach_f, subsets, min_cos=0.3):
    n = len(orig)
    rb_max = max(rb for sub, rb in subsets)
    li, ti = _near_pairs(orig, dirs, T.start[group], T.end[group], T.cen, T.rad, reach_f, rb_max)
    o, d = orig[li], dirs[li]
    ca, c1, c2, cn = T.a[ti], T.e1[ti], T.e2[ti], T.fn[ti]
    p = np.cross(d, c2)
    det = np.einsum('nd,nd->n', p, c1)
    ok = np.abs(det) > 1e-9
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    tv = o - ca
    u = np.einsum('nd,nd->n', tv, p) * inv
    q = np.cross(tv, c1)
    v = np.einsum('nd,nd->n', d, q) * inv
    t = np.einsum('nd,nd->n', c2, q) * inv
    cos = np.einsum('nd,nd->n', d, cn)
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (np.abs(cos) >= min_cos)
    out = []
    for sub, reach_b in subsets:
        h = hit if sub is None else hit & sub[ti]
        res = []
        for front in (True, False):
            hh = h & (t > 0.0) & (t < reach_f) if front else h & (t >= -reach_b) & (t < 0.0)
            k = np.nonzero(hh)[0]
            order = np.lexsort((ti[k], np.abs(t[k]), li[k]))
            k = k[order]
            first = np.ones(len(k), bool)
            first[1:] = li[k][1:] != li[k][:-1]
            k = k[first]
            tt, ss = np.full(n, np.nan), np.full(n, np.nan)
            tt[li[k]] = t[k]
            ss[li[k]] = np.sign(cos[k])
            res += [tt, ss]
        out.append(res)
    return out


def free():
    """give the CuPy memory pool's blocks back to the device."""
    if _cp and _cp[0] is not None:
        _cp[0].get_default_memory_pool().free_all_blocks()
