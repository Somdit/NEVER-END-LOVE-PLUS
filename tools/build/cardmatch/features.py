# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Image and audio features for the card matcher."""
import os
import re
import shutil
import subprocess
import sys

import numpy as np
import cv2

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "nlpp"))
import local_paths

ART_W, ART_H = 360, 450
CARD_ORB = dict(nfeatures=1500, scaleFactor=1.2, nlevels=8, edgeThreshold=15, patchSize=31, fastThreshold=12)
QUERY_ORB = dict(nfeatures=4000, scaleFactor=1.2, nlevels=12, edgeThreshold=15, patchSize=31, fastThreshold=12)
QUERY_MIN, QUERY_MAX = 900, 1600
GRID = 255
COVER_GRID = (8, 10)
COVER_PAIRS = 2
COVER_BLUR = 2.0
COVER_SEED = 12345
COVER_SHIFT = (6.0, 0.03, 0.03)

SR = 11025
FRAME = 4096
HOP = 128
REF_STEP = 16
CUT_RATE = 44100
CUT_HOP = 0.02
CUT_PAD = 0.06
BANDS = np.geomspace(300.0, 2000.0, 34)

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".jfif", ".heic", ".avif")


def ffmpeg():
    """the ffmpeg the build uses (local_paths.ffmpeg: $FFMPEG, else the pinned copy tools/build/fetch_tools.py puts in the work folder, else ffmpeg on PATH)."""
    exe = local_paths.ffmpeg()
    return exe if os.path.isfile(exe) else shutil.which(exe) or ""


def ffplay():
    """ffplay beside that ffmpeg (the pinned build has it), else ffplay on PATH."""
    exe = ffmpeg()
    beside = os.path.join(os.path.dirname(exe), "ffplay.exe" if os.name == "nt" else "ffplay") if exe else ""
    return beside if beside and os.path.isfile(beside) else shutil.which("ffplay") or ""


def run(args, timeout=600):
    """stdout of a tool (bytes)."""
    flags = 0x08000000 if os.name == "nt" else 0
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout,
                       creationflags=flags)
    return p.returncode, p.stdout


def probe_video(path):
    cap = cv2.VideoCapture(path)
    try:
        if not cap.isOpened():
            return None
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
        if w <= 0 or h <= 0 or n <= 1:
            return None
        return {"video": (w, h), "frames": n, "fps": fps, "duration": round(n / fps, 3) if fps > 0 else 0.0}
    finally:
        cap.release()


def read_image(path, ffmpeg=""):
    """BGR uint8, or None."""
    try:
        data = np.fromfile(path, np.uint8)
    except OSError:
        return None
    img = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    if img is None and ffmpeg:
        try:
            code, out = run([ffmpeg, "-v", "error", "-i", path, "-frames:v", "1", "-f", "image2pipe",
                             "-vcodec", "png", "-"], timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if code == 0 and out:
            img = cv2.imdecode(np.frombuffer(out, np.uint8), cv2.IMREAD_COLOR)
    return img


def strip_box(img, tol=10, max_frac=0.4):
    """(top, bottom, left, right) of the image without uniform bars at its edges (letterbox, pillarbox, a plain margin)."""
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = g.shape
    g = g.astype(np.int16)

    def bar(line, ref):
        return line.std() < 4 and abs(float(line.mean()) - ref) < tol

    t, b, l, r = 0, h, 0, w
    ref = float(np.median([g[0, 0], g[0, -1], g[-1, 0], g[-1, -1]]))
    while t < h * max_frac and bar(g[t, l:r], ref):
        t += 1
    while b - 1 > h * (1 - max_frac) and bar(g[b - 1, l:r], ref):
        b -= 1
    while l < w * max_frac and bar(g[t:b, l], ref):
        l += 1
    while r - 1 > w * (1 - max_frac) and bar(g[t:b, r - 1], ref):
        r -= 1
    if (b - t) < 16 or (r - l) < 16:
        return 0, h, 0, w
    return t, b, l, r


def strip_borders(img, tol=10, max_frac=0.4):
    """the image without uniform bars at its edges."""
    t, b, l, r = strip_box(img, tol, max_frac)
    return img[t:b, l:r]


def phash(gray):
    g = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(g)[:8, :8].flatten()
    bits = d > np.median(d)
    return int(np.packbits(bits).view(">u8")[0])


def dhash(gray):
    g = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA).astype(np.int16)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return int(np.packbits(bits).view(">u8")[0])


def hashes(bgr):
    """(phash, dhash) of an image without its borders."""
    gray = cv2.cvtColor(strip_borders(bgr), cv2.COLOR_BGR2GRAY)
    return phash(gray), dhash(gray)


def art_view(bgr):
    """the art at the card side's working size, grayscale."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    return cv2.resize(gray, (ART_W, ART_H), interpolation=cv2.INTER_AREA)


def card_orb(gray_art):
    """all ORB keypoints of the art view: (points Nx2 float32, octave N int, descriptors Nx32 uint8)."""
    orb = cv2.ORB_create(**CARD_ORB)
    kp, des = orb.detectAndCompute(gray_art, None)
    if des is None:
        return np.zeros((0, 2), np.float32), np.zeros(0, np.int32), np.zeros((0, 32), np.uint8)
    return (np.float32([k.pt for k in kp]), np.int32([k.octave for k in kp]), des)


def query_scale(w, h):
    long_side = max(w, h)
    return min(max(QUERY_MIN / long_side, 1.0 if long_side <= QUERY_MAX else QUERY_MAX / long_side),
               QUERY_MAX / long_side)


def query_view(gray, strip=True):
    """player side: the picture the features are taken from: (the image without uniform borders, scaled; the scale; the top left corner of the kept part in the file)."""
    x0 = y0 = 0
    if strip:
        t, b, l, r = strip_box(gray)
        gray, x0, y0 = gray[t:b, l:r], l, t
    h, w = gray.shape[:2]
    s = query_scale(w, h)
    if abs(s - 1.0) > 1e-3:
        gray = cv2.resize(gray, (max(1, int(round(w * s))), max(1, int(round(h * s)))),
                          interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    return gray, s, (x0, y0)


def view_orb(view):
    """(points, descriptors) of a query view (QUERY_ORB)."""
    orb = cv2.ORB_create(**QUERY_ORB)
    kp, des = orb.detectAndCompute(view, None)
    if des is None or len(kp) < 8:
        return np.zeros((0, 2), np.float32), np.zeros((0, 32), np.uint8)
    return np.float32([k.pt for k in kp]), des


def query_orb(gray, strip=True):
    """player side: (points in the scaled image, descriptors, the scale applied)."""
    view, s, _o = query_view(gray, strip)
    pts, des = view_orb(view)
    return pts, des, s


def grid_to_art(xy8):
    """stored 0..GRID positions -> art view pixels."""
    xy = xy8.astype(np.float32) / GRID
    return np.stack([xy[:, 0] * (ART_W - 1), xy[:, 1] * (ART_H - 1)], 1)


def art_to_grid(pts):
    return np.stack([np.round(pts[:, 0] / (ART_W - 1) * GRID), np.round(pts[:, 1] / (ART_H - 1) * GRID)],
                    1).clip(0, GRID).astype(np.uint8)


def _cover_pattern():
    rng = np.random.default_rng(COVER_SEED)
    cw, ch = ART_W // COVER_GRID[0], ART_H // COVER_GRID[1]
    pairs = []
    while len(pairs) < COVER_PAIRS:
        a = rng.integers(3, [cw - 3, ch - 3], 2)
        b = rng.integers(3, [cw - 3, ch - 3], 2)
        if np.hypot(*(a - b)) >= 10:
            pairs.append((a, b))
    p = np.array(pairs)
    gx, gy = np.meshgrid(np.arange(COVER_GRID[0]) * cw, np.arange(COVER_GRID[1]) * ch)
    org = np.stack([gx.ravel(), gy.ravel()], 1)
    return org[:, None, None, :] + p[None]


COVER_POINTS = _cover_pattern()
COVER_CELLS = COVER_POINTS.shape[0]


def cover_diffs(art_gray, valid=None):
    """the compared differences of the art view (ART_W x ART_H, gray): (cells, pairs) float32."""
    g = cv2.GaussianBlur(art_gray.astype(np.float32), (0, 0), COVER_BLUR)
    a, b = COVER_POINTS[:, :, 0], COVER_POINTS[:, :, 1]
    d = g[a[..., 1], a[..., 0]] - g[b[..., 1], b[..., 0]]
    if valid is None:
        return d
    return d, (valid[a[..., 1], a[..., 0]] > 0) & (valid[b[..., 1], b[..., 0]] > 0)


def _sample(g, pts):
    """g at float points (..., 2), bilinear, clamped to the picture."""
    h, w = g.shape
    x = np.clip(pts[..., 0], 0, w - 1.001)
    y = np.clip(pts[..., 1], 0, h - 1.001)
    x0, y0 = x.astype(np.int32), y.astype(np.int32)
    fx, fy = x - x0, y - y0
    top = g[y0, x0] * (1 - fx) + g[y0, x0 + 1] * fx
    bottom = g[y0 + 1, x0] * (1 - fx) + g[y0 + 1, x0 + 1] * fx
    return top * (1 - fy) + bottom * fy


def cover_flips(art_gray, valid, bits, mask):
    g = cv2.GaussianBlur(art_gray.astype(np.float32), (0, 0), COVER_BLUR)
    _d, seen = cover_diffs(art_gray, valid)
    keep = unpack_bits(mask) & seen
    if not keep.any():
        return 0, np.float64([[1, 0, 0], [0, 1, 0]])
    sign = np.where(unpack_bits(bits)[keep], 1.0, -1.0).astype(np.float32)
    pts = COVER_POINTS[keep].astype(np.float32) - np.float32([ART_W / 2.0, ART_H / 2.0])
    centre = np.float32([ART_W / 2.0, ART_H / 2.0])

    def diffs(p):
        dx, dy, ds, dr = p
        c, s_ = (1.0 + ds) * np.cos(dr), (1.0 + ds) * np.sin(dr)
        q = np.stack([c * pts[..., 0] - s_ * pts[..., 1], s_ * pts[..., 0] + c * pts[..., 1]], -1)
        q = q + centre + np.float32([dx, dy])
        return _sample(g, q[:, 0]) - _sample(g, q[:, 1])

    def agree(p):
        return float(np.tanh(sign * diffs(p) / 8.0).sum())

    lim = (COVER_SHIFT[0], COVER_SHIFT[0], COVER_SHIFT[1], COVER_SHIFT[2])
    step = [2.0, 2.0, 0.01, 0.01]
    p = [0.0, 0.0, 0.0, 0.0]
    best = agree(p)
    for _round in range(4):
        moved = True
        while moved:
            moved = False
            for i in range(4):
                for d in (step[i], -step[i]):
                    q = list(p)
                    q[i] = min(lim[i], max(-lim[i], q[i] + d))
                    v = agree(q)
                    if v > best + 1e-6:
                        p, best, moved = q, v, True
        step = [x / 2 for x in step]
    dx, dy, ds, dr = p
    c, s_ = (1.0 + ds) * np.cos(dr), (1.0 + ds) * np.sin(dr)
    lin = np.float64([[c, -s_], [s_, c]])
    T = np.hstack([lin, (np.float64(centre) + [dx, dy] - lin @ np.float64(centre))[:, None]])
    return int(((diffs(p) > 0) != (sign > 0)).sum()), T


def pack_bits(bits):
    """(cells, pairs) bool -> cells x u16."""
    w = (1 << np.arange(COVER_PAIRS)).astype(np.uint32)
    return (bits.astype(np.uint32) * w).sum(1).astype(np.uint16)


def unpack_bits(words):
    return ((np.asarray(words, np.uint32)[:, None] >> np.arange(COVER_PAIRS)) & 1).astype(bool)


def to_art(view, A):
    """the picture of a view over the card's place, in the art view's frame (ART_W x ART_H), and the mask of the art's pixels the view shows."""
    k = min(4.0, max(1.0, float(np.hypot(A[0, 0], A[1, 0]))))
    Ak = np.float64(A).copy()
    Ak[:, :2] /= k
    size = (int(round(ART_W * k)), int(round(ART_H * k)))
    big = cv2.warpAffine(view, Ak, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REPLICATE)
    ones = cv2.warpAffine(np.full(view.shape[:2], 255, np.uint8), Ak, size,
                          flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    art = cv2.resize(big, (ART_W, ART_H), interpolation=cv2.INTER_AREA)
    valid = cv2.erode(cv2.resize(ones, (ART_W, ART_H), interpolation=cv2.INTER_NEAREST),
                      np.ones((15, 15), np.uint8))
    return art, valid


def video_frames(path, every=1.0, cap=40, scene=0.25, max_sequential=200000):
    info = probe_video(path)
    if info is None:
        return
    w, h = info["video"]
    dur = info["duration"] or info["frames"] / 30.0
    if dur / every > cap:
        every = dur / cap
    s = min(1.0, QUERY_MAX / max(w, h))
    size = (max(2, int(w * s)), max(2, int(h * s)))
    vc = cv2.VideoCapture(path)
    try:
        if info["frames"] * (w * h) / (640 * 480) > max_sequential:
            for k in range(int(min(cap, max(1, dur // every)))):
                vc.set(cv2.CAP_PROP_POS_MSEC, k * every * 1000)
                ok, fr = vc.read()
                if not ok:
                    break
                g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
                yield round(k * every, 2), (cv2.resize(g, size, interpolation=cv2.INTER_AREA) if s < 1 else g)
            return
        last_t, last_small, kept = None, None, 0
        fps = info["fps"] or 30.0
        k = 0
        while kept < cap:
            ok = vc.grab()
            if not ok:
                break
            t = vc.get(cv2.CAP_PROP_POS_MSEC) / 1000.0 or k / fps
            k += 1
            due = last_t is None or t - last_t >= every
            if not due and k % 3:
                continue
            ok, fr = vc.retrieve()
            if not ok:
                continue
            g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
            small = cv2.resize(g, (32, 32), interpolation=cv2.INTER_AREA).astype(np.int16)
            cut = last_small is not None and t - last_t >= 0.3 and np.abs(small - last_small).mean() > 255 * scene
            if due or cut:
                last_t, last_small = t, small
                kept += 1
                yield round(t, 2), (cv2.resize(g, size, interpolation=cv2.INTER_AREA) if s < 1 else g)
    finally:
        vc.release()


class DecodeError(Exception):
    """ffmpeg is missing, did not run, or failed on a file: not a result to keep, the next run tries the file again."""


_INPUT = re.compile(rb"^Input #0", re.M)
_AUDIO_STREAM = re.compile(rb"^\s*Stream #0:\d+.*?: Audio:", re.M)


def decode_audio(path, ffmpeg, start=None, duration=None):
    """mono float32 at SR."""
    if not ffmpeg:
        raise DecodeError("ffmpeg not found")
    args = [ffmpeg, "-hide_banner", "-nostats", "-v", "info"]
    if start:
        args += ["-ss", "%.3f" % start]
    args += ["-i", path, "-vn", "-sn", "-ac", "1", "-ar", str(SR)]
    if duration:
        args += ["-t", "%.3f" % duration]
    args += ["-f", "s16le", "-"]
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1800, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise DecodeError("ffmpeg: %s" % type(e).__name__)
    read = _INPUT.search(p.stderr) is not None
    if read and not _AUDIO_STREAM.search(p.stderr):
        return None
    if p.returncode != 0 or not read:
        lines = [ln.strip() for ln in p.stderr.decode("utf-8", "replace").splitlines() if ln.strip()]
        raise DecodeError("ffmpeg exit code %d%s" % (p.returncode, ": " + lines[-1] if lines else ""))
    if len(p.stdout) < 2 * FRAME:
        return None
    return np.frombuffer(p.stdout[: len(p.stdout) // 2 * 2], np.int16).astype(np.float32) / 32768.0


_WINDOW = np.hanning(FRAME).astype(np.float32)
_FREQ = np.fft.rfftfreq(FRAME, 1.0 / SR)
_BAND_OF = np.digitize(_FREQ, BANDS) - 1
_BAND_MATRIX = np.zeros((len(_FREQ), 33), np.float32)
for _m in range(33):
    _BAND_MATRIX[_BAND_OF == _m, _m] = 1.0


def band_energies(x):
    """(frames, 33) band energies every HOP samples."""
    n = 1 + (len(x) - FRAME) // HOP
    if n <= 1:
        return np.zeros((0, 33), np.float32)
    x = np.ascontiguousarray(x, np.float32)
    out = np.empty((n, 33), np.float32)
    for a in range(0, n, 1024):
        b = min(n, a + 1024)
        frames = np.lib.stride_tricks.as_strided(x[a * HOP:], shape=(b - a, FRAME),
                                                 strides=(x.strides[0] * HOP, x.strides[0]))
        spec = np.abs(np.fft.rfft(frames * _WINDOW, axis=1)).astype(np.float32) ** 2
        out[a:b] = spec @ _BAND_MATRIX
    return out


def subfingerprints(x):
    """uint32 sub-fingerprint per HOP (the first frame has none: it needs the frame before)."""
    e = band_energies(x)
    if len(e) < 2:
        return np.zeros(0, np.uint32)
    d = e[:, :-1] - e[:, 1:]
    bits = (d[1:] - d[:-1]) > 0
    weights = (np.uint64(1) << np.arange(32, dtype=np.uint64))
    return (bits.astype(np.uint64) * weights).sum(1).astype(np.uint32)


def popcount32(a):
    return np.bitwise_count(a)


MIN_OVERLAP = 0.6
CLIP_OVERLAP = 0.5


def best_alignment(stream, ref, min_overlap=MIN_OVERLAP, clip_overlap=CLIP_OVERLAP, step=1):
    """lowest bit error rate of a sparse reference (every REF_STEP-th sub-fingerprint) over the stream: (ber, offset in HOPs, overlap share)."""
    L, n, R = len(ref), len(stream), REF_STEP
    if L == 0 or n == 0:
        return 1.0, 0, 0.0
    need = max(1, int(np.ceil(L * min_overlap)))
    need_clip = max(1, int(np.ceil(L * min(min_overlap, clip_overlap))))
    lo = -(L - need_clip) * R
    hi = n - 1 - (need_clip - 1) * R
    if hi < lo:
        return 1.0, 0, 0.0
    ref = np.ascontiguousarray(ref, np.uint32)
    padded = np.zeros(-lo + n + (L - 1) * R + step + 1, np.uint32)
    padded[-lo:-lo + n] = stream
    offs = np.arange(lo, hi + 1, step)
    pc = np.concatenate([[0], np.cumsum(popcount32(ref).astype(np.int64))])
    best = (1.0, 0, 0.0)
    rows = max(1, (1 << 21) // max(L, 1))
    for a in range(0, len(offs), rows):
        o = offs[a:a + rows]
        view = np.lib.stride_tricks.as_strided(padded[o[0] - lo:], shape=(len(o), L),
                                               strides=(4 * step, 4 * R), writeable=False)
        err = popcount32(view ^ ref[None, :]).sum(1, dtype=np.int64)
        first = np.where(o < 0, np.clip((-o + R - 1) // R, 0, L), 0)
        last = np.clip((n - 1 - o) // R, -1, L - 1)
        cnt = np.maximum(0, last - first + 1)
        err -= pc[first] + (pc[L] - pc[last + 1])
        both = (first > 0) & (last < L - 1)
        ber = np.where(cnt >= np.where(both, need_clip, need), err / np.maximum(1, 32 * cnt), 1.0)
        k = int(np.argmin(ber))
        if ber[k] < best[0]:
            best = (float(ber[k]), int(o[k]), float(cnt[k]) / L)
    return best
