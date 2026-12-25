# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""card_fingerprints.bin."""
import hashlib
import json
import os
import struct

import numpy as np

from . import features as F

MAGIC = b"LPECFP"
VERSION = 5
KINDS = ("none", "visual", "order", "reviewed")
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "card_fingerprints.bin")


class Card:
    __slots__ = ("mc_id", "girl", "rarity", "attr", "kind", "phash", "dhash", "xy", "desc", "cover_bits",
                 "cover_mask")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


class Voice:
    __slots__ = ("mc_id", "slot", "duration_ms", "samples", "sub")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


class Thresholds:
    FIELDS = ("inl_floor", "inl_low", "inl_high", "hash_floor", "hash_low", "hash_high", "ber_floor", "ber_low",
              "ber_high", "clip_floor", "clip_low", "clip_high", "fit_outside", "fit_inside", "fit_flips",
              "inl_chance", "hash_chance", "ber_chance", "clip_chance", "fit_views", "measured_on")
    LEVELS = 15

    def __init__(self, d=None):
        d = d or {}
        for k in self.FIELDS:
            setattr(self, k, d.get(k))

    def ready(self):
        return all(getattr(self, k) is not None for k in self.FIELDS[:self.LEVELS])


class Fingerprints:
    def __init__(self, cards, voices, meta):
        self.cards, self.voices, self.meta = cards, voices, meta
        self.thresholds = Thresholds(meta.get("thresholds"))
        self.by_id = {c.mc_id: c for c in cards}
        self.sha1 = ""


def write(path, cards, voices, meta):
    out = bytearray(MAGIC + struct.pack("<H", VERSION))
    js = json.dumps(meta, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    out += struct.pack("<I", len(js)) + js
    out += struct.pack("<H", len(cards))
    for c in cards:
        k = 0 if c.desc is None else len(c.desc)
        out += struct.pack("<IBBBBQQ", c.mc_id, c.girl, c.rarity, c.attr, KINDS.index(c.kind),
                           c.phash or 0, c.dhash or 0)
        out += struct.pack("<H", k)
        if k:
            out += np.asarray(c.xy, np.uint8).tobytes() + np.asarray(c.desc, np.uint8).tobytes()
            out += np.asarray(c.cover_bits, "<u2").tobytes() + np.asarray(c.cover_mask, "<u2").tobytes()
    out += struct.pack("<H", len(voices))
    for v in voices:
        sub = np.asarray(v.sub, "<u4")
        out += struct.pack("<IBBIII", v.mc_id, v.slot, 0, v.duration_ms, v.samples, len(sub)) + sub.tobytes()
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(out)
    os.replace(tmp, path)
    return len(out)


def read(path=PATH):
    data = open(path, "rb").read()
    if data[:6] != MAGIC:
        raise ValueError("not a card fingerprint file")
    (ver,) = struct.unpack_from("<H", data, 6)
    if ver != VERSION:
        raise ValueError("card fingerprint file version %d, this builder reads %d" % (ver, VERSION))
    p = 8
    (n,) = struct.unpack_from("<I", data, p)
    meta = json.loads(data[p + 4:p + 4 + n].decode("ascii"))
    p += 4 + n
    (nc,) = struct.unpack_from("<H", data, p)
    p += 2
    cards = []
    for _ in range(nc):
        mc_id, girl, rarity, attr, kind, ph, dh = struct.unpack_from("<IBBBBQQ", data, p)
        p += struct.calcsize("<IBBBBQQ")
        (k,) = struct.unpack_from("<H", data, p)
        p += 2
        xy = np.frombuffer(data, np.uint8, 2 * k, p).reshape(k, 2).copy()
        p += 2 * k
        desc = np.frombuffer(data, np.uint8, 32 * k, p).reshape(k, 32).copy()
        p += 32 * k
        bits = mask = None
        if k:
            n = F.COVER_CELLS
            bits = np.frombuffer(data, "<u2", n, p).astype(np.uint16)
            mask = np.frombuffer(data, "<u2", n, p + 2 * n).astype(np.uint16)
            p += 4 * n
        cards.append(Card(mc_id=mc_id, girl=girl, rarity=rarity, attr=attr, kind=KINDS[kind], phash=ph,
                          dhash=dh, xy=xy, desc=desc if k else None, cover_bits=bits, cover_mask=mask))
    (nv,) = struct.unpack_from("<H", data, p)
    p += 2
    voices = []
    for _ in range(nv):
        mc_id, slot, _z, dur, samples, n = struct.unpack_from("<IBBIII", data, p)
        p += struct.calcsize("<IBBIII")
        sub = np.frombuffer(data, "<u4", n, p).astype(np.uint32)
        p += 4 * n
        voices.append(Voice(mc_id=mc_id, slot=slot, duration_ms=dur, samples=samples, sub=sub))
    fp = Fingerprints(cards, voices, meta)
    fp.sha1 = hashlib.sha1(data).hexdigest()
    return fp
