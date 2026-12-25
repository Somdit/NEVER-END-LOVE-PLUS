# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Scores of a player's file against the shipped fingerprints, and the confidence model."""
import numpy as np
import cv2

from . import features as F

RATIO = 0.8
LSH = (dict(algorithm=6, table_number=6, key_size=12, multi_probe_level=1), dict(checks=32))
LSH_SEED = 5
RANSAC_PX = 8.0
MIN_SPAN = 0.18
MAX_TURN = 0.6
SCALE_RANGE = (0.12, 12.0)


class ImageDB:
    """the shipped art fingerprints stacked for one nearest-neighbour search."""

    def __init__(self, cards):
        self.ids, rows, pts, owner = [], [], [], []
        for k, c in enumerate(cards):
            self.ids.append(c.mc_id)
            if c.desc is not None and len(c.desc):
                rows.append(c.desc)
                pts.append(F.grid_to_art(c.xy))
                owner.append(np.full(len(c.desc), k, np.int32))
        self.desc = np.concatenate(rows) if rows else np.zeros((0, 32), np.uint8)
        self.pts = np.concatenate(pts) if pts else np.zeros((0, 2), np.float32)
        self.owner = np.concatenate(owner) if owner else np.zeros(0, np.int32)
        self.phash = np.array([c.phash for c in cards], np.uint64)
        self.dhash = np.array([c.dhash for c in cards], np.uint64)
        self.has_art = np.array([c.desc is not None and len(c.desc) > 0 for c in cards])

    def inliers(self, qpts, qdes, maps=False):
        """inlier count per card (len(self.ids)) for one query image's features."""
        n = len(self.ids)
        out = np.zeros(n, np.int32)
        found = {}
        if qdes is None or len(qdes) < 8 or not len(self.desc):
            return (out, found) if maps else out
        cv2.setRNGSeed(LSH_SEED)
        knn = cv2.FlannBasedMatcher(*LSH).knnMatch(self.desc, qdes, k=2)
        good_q, good_t = [], []
        for m in knn:
            if len(m) == 2 and m[0].distance < RATIO * m[1].distance:
                good_q.append(m[0].queryIdx)
                good_t.append(m[0].trainIdx)
        if good_q:
            good_q = np.array(good_q)
            good_t = np.array(good_t)
            own = self.owner[good_q]
            counts = np.bincount(own, minlength=n)
            for k in np.nonzero(counts >= 4)[0]:
                sel = own == k
                out[k], M = similarity(self.pts[good_q[sel]], qpts[good_t[sel]])
                if M is not None:
                    found[int(k)] = M
        return (out, found) if maps else out

    def hash_distance(self, ph, dh):
        """pHash + dHash Hamming distance per card (0..128)."""
        a = np.bitwise_count(self.phash ^ np.uint64(ph)).astype(np.int32)
        b = np.bitwise_count(self.dhash ^ np.uint64(dh)).astype(np.int32)
        d = a + b
        d[~self.has_art] = 128
        return d


def similarity(src, dst):
    """(inliers, 2x3 map from the art view to the image) of one similarity transform from the art to the image."""
    if len(src) < 4:
        return 0, None
    M, mask = cv2.estimateAffinePartial2D(src.reshape(-1, 1, 2), dst.reshape(-1, 1, 2), method=cv2.RANSAC,
                                          ransacReprojThreshold=RANSAC_PX, maxIters=500, confidence=0.995,
                                          refineIters=5)
    if M is None or mask is None:
        return 0, None
    inl = mask.ravel().astype(bool)
    k = int(inl.sum())
    if k < 4:
        return 0, None
    a, b = M[0, 0], M[1, 0]
    scale = float(np.hypot(a, b))
    turn = abs(float(np.arctan2(b, a)))
    if not (SCALE_RANGE[0] <= scale <= SCALE_RANGE[1]) or turn > MAX_TURN:
        return 0, None
    p = src[inl]
    if np.ptp(p[:, 0]) < MIN_SPAN * F.ART_W or np.ptp(p[:, 1]) < MIN_SPAN * F.ART_H:
        return 0, None
    return min(k, len({(int(x), int(y)) for x, y in dst[inl]})), M


ART_CORNERS = np.float32([[-0.5, -0.5], [F.ART_W - 0.5, -0.5], [F.ART_W - 0.5, F.ART_H - 0.5], [-0.5, F.ART_H - 0.5]])


def placement(M, view, s, origin, file_wh, card):
    return place(M, view, s, origin, file_wh, card)[1]


def place(M, view, s, origin, file_wh, card):
    """(the similarity map refined by the cover bits, art view -> query view, 2 x 3; placement())."""
    flips = 0
    M = np.float64(M)
    if card.cover_bits is not None:
        art, valid = F.to_art(view, M)
        flips, T = F.cover_flips(art, valid, card.cover_bits, card.cover_mask)
        M = np.hstack([M[:, :2] @ T[:, :2], (M[:, :2] @ T[:, 2] + M[:, 2])[:, None]])
    quad = (ART_CORNERS @ M[:, :2].T + M[:, 2]).astype(np.float32)
    W, H = file_wh
    x0, y0 = origin
    frame = np.float32([[-x0, -y0], [W - x0, -y0], [W - x0, H - y0], [-x0, H - y0]]) * s
    inter, _poly = cv2.intersectConvexConvex(quad, frame)
    card_area = abs(float(cv2.contourArea(quad)))
    file_area = float(W * H) * s * s
    return M, [round(max(0.0, 1.0 - inter / file_area), 4), round(min(1.0, inter / max(card_area, 1e-6)), 4), flips,
               int(round(F.ART_W * float(np.hypot(M[0, 0], M[1, 0])) / s))]


def misfit(fit, th):
    if fit is None:
        return "unplaced"
    if fit[0] > th.fit_outside:
        return "framed"
    if fit[2] > th.fit_flips:
        return "covered"
    if fit[1] < th.fit_inside:
        return "cropped"
    return None


def ramp(x, lo, hi):
    if hi <= lo:
        return 1.0 if x >= hi else 0.0
    return float(min(1.0, max(0.0, (x - lo) / (hi - lo))))


def judge_image(n1, n2, d1, d2, th):
    """(state, confidence) of a file's best card: n1, n2 the inliers of the best and the runner-up card, d1, d2 their hash distances (the best card by hash may be another one: the caller passes the values of the card it judges)."""
    by_inl = n1 >= th.inl_high and n2 < th.inl_low
    by_hash = d1 <= th.hash_high and d2 > th.hash_low
    if by_inl or by_hash:
        state = "auto"
    elif (n1 >= th.inl_low and n1 > n2) or (d1 <= th.hash_low and d1 < d2):
        state = "suggest"
    else:
        state = "none"
    c_inl = ramp(n1 - max(0, n2 - th.inl_floor), th.inl_floor, th.inl_high)
    c_hash = ramp(th.hash_floor - d1 - max(0, th.hash_floor - d2), 0, th.hash_floor - th.hash_high)
    return state, max(c_inl, c_hash)


def overlaps(a_off, a_len, b_off, b_len):
    """two voice placements (offset and length in HOPs) share a part of the file."""
    return max(a_off, b_off) < min(a_off + a_len, b_off + b_len)


def judge_voice(ber, other, th, clip=False):
    """(state, confidence) of a card voice found in a file at bit error rate ber."""
    if clip:
        floor, low, high = th.clip_floor, th.clip_low, th.clip_high
    else:
        floor, low, high = th.ber_floor, th.ber_low, th.ber_high
    if ber < high <= other + 1e-6:
        state = "auto"
    elif ber < low and ber < other:
        state = "suggest"
    else:
        state = "none"
    c = ramp(floor - ber - max(0.0, floor - other), 0, floor - high)
    return state, c
