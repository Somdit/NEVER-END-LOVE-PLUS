# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Shared container code for New Love Plus+ scripts (used by decompile.py / compile.py)."""
import os
import struct

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SCRIPT_ROOT = os.path.join(local_paths.WORK, "nlpp", "romfs", "script", "bin")
FUNCLIST = os.path.join(SCRIPT_ROOT, "script", "lp2_scriptsys_funclist.bin")
VARIANTS = ("script", "NLP_01", "NLP_02")


def keystream(key, n):
    """Keystream bytes for block positions 0..n-1 (positions 0..7 are never XORed)."""
    k0, k1, k2, s = key[0], key[1], key[2], key[3]
    if s == 0 and k0 == k1 == k2 == 0:
        return bytes(n)
    ks = bytearray(n)
    for r, k in ((0, k0), (1, k1), (2, k2)):
        ks[r::3] = bytes((k + s * j) & 0xFF for j in range(len(range(r, n, 3))))
    return bytes(ks)


def xor_block(blk, key=None):
    """XOR bytes 8.. of a block with its keystream."""
    blk = bytearray(blk)
    if key is not None:
        blk[4:8] = key
    ks = keystream(bytes(blk[4:8]), len(blk))
    n = len(blk) - 8
    if n > 0:
        body = int.from_bytes(blk[8:], "big") ^ int.from_bytes(ks[8:], "big")
        blk[8:] = body.to_bytes(n, "big")
    return bytes(blk)


def ks_byte(key, i):
    return (key[i % 3] + key[3] * (i // 3)) & 0xFF


def read_enc(buf, base, off, n=4):
    key = buf[base + 4:base + 8]
    v = 0
    for j in range(n):
        v = (v << 8) | (buf[off + j] ^ ks_byte(key, off - base + j))
    return v


LETTERS = {chr(0x60 + i): i for i in range(1, 27)}


def key_fields(kb):
    """8-byte script key -> (letter, file, block, kind, label)."""
    return kb[0], (kb[1] << 8) | kb[2], (kb[3] << 8) | kb[4], kb[5], (kb[6] << 8) | kb[7]


def make_key(letter, fileno, block, kind=0, label=0):
    if isinstance(letter, str):
        letter = LETTERS[letter]
    return bytes([letter, fileno >> 8, fileno & 0xFF, block >> 8, block & 0xFF, kind,
                  label >> 8, label & 0xFF])


def key_name(kb):
    """Script key -> EVERY-style script name: a001_0000_4, p900_0000_0_000 (label 1)."""
    letter, fileno, block, kind, label = key_fields(kb)
    ch = chr(0x60 + letter) if 1 <= letter <= 26 else "x%02x" % letter
    s = "%s%03d_%04d_%d" % (ch, fileno, block, kind)
    if label:
        s += "_%03d" % (label - 1)
    return s


def parse_key_name(name):
    """Inverse of key_name."""
    name = name.lstrip("%")
    parts = name.split("_")
    head = parts[0]
    letter = head[0]
    if letter == "x":
        letter_v, fileno = int(head[1:3], 16), int(head[3:])
    else:
        letter_v, fileno = LETTERS[letter], int(head[1:])
    block = int(parts[1])
    kind = int(parts[2]) if len(parts) > 2 else 0
    label = int(parts[3]) + 1 if len(parts) > 3 else 0
    return make_key(letter_v, fileno, block, kind, label)


def load_funclist(path=FUNCLIST):
    """NDDC: {magic, u32 n (LE), n x {u32 id, u32 nameOff}} + NUL-terminated names."""
    names = {}
    b = open(path, "rb").read()
    assert b[:4] == b"NDDC"
    n = struct.unpack_from("<I", b, 4)[0]
    for i in range(n):
        fid, off = struct.unpack_from("<II", b, 8 + i * 8)
        names[fid] = b[off:b.index(b"\0", off)].decode("ascii")
    return names


class Bundle:
    """A parsed SBN2/DBN2 file."""

    def __init__(self, magic=b"SBN2", key=b"\0\0\0\0"):
        self.magic = magic
        self.key = key
        self.records = []
        self.pads = []
        self.n2 = None

    @classmethod
    def parse(cls, data):
        b = cls(data[:4], data[4:8])
        n = read_enc(data, 0, 8)
        b.n2 = read_enc(data, 0, 12)
        recs = []
        for i in range(n):
            o = 16 + i * 16
            recs.append((data[o:o + 8], read_enc(data, 0, o + 8), read_enc(data, 0, o + 12)))
        order = sorted(range(n), key=lambda i: recs[i][1])
        assert order == list(range(n)), "blocks not in record order"
        assert n == 0 or recs[0][1] == 16 + 16 * n
        for i, (kb, off, size) in enumerate(recs):
            end = recs[i + 1][1] if i + 1 < n else len(data)
            b.records.append((kb, xor_block(data[off:off + size])))
            b.pads.append(data[off + size:end])
        return b

    def build(self, plain=False, block_keys=None):
        n = len(self.records)
        out = bytearray(self.magic + (b"\0\0\0\0" if plain else self.key))
        out += struct.pack(">II", n, n if self.n2 is None else self.n2)
        table = len(out)
        out += bytes(16 * n)
        offs = []
        for i, (kb, blk) in enumerate(self.records):
            off = len(out)
            if plain:
                k = b"\0\0\0\0"
            elif block_keys is not None:
                k = block_keys[i]
            else:
                k = blk[4:8]
            enc = xor_block(blk, k)
            out += enc
            offs.append((kb, off, len(enc)))
            pad = self.pads[i] if i < len(self.pads) else None
            want = (-len(out)) % 8
            if pad is None or len(pad) != want:
                pad = bytes(want)
            out += pad
        for i, (kb, off, size) in enumerate(offs):
            o = table + 16 * i
            out[o:o + 8] = kb
            out[o + 8:o + 16] = struct.pack(">II", off, size)
        hdr_end = table + 16 * n
        if not plain:
            ks = keystream(self.key, hdr_end)
            for p in range(8, hdr_end):
                if table <= p and (p - table) % 16 < 8:
                    continue
                out[p] ^= ks[p]
        return bytes(out)


def read_bundle(path):
    return Bundle.parse(open(path, "rb").read())


class Sob2:
    """Decoded SOB2 block."""

    def __init__(self):
        self.key = b"\0\0\0\0"
        self.salt = bytes(28)
        self.labels = []
        self.vars_a = []
        self.vars = []
        self.code = b""
        self.hdr = None
        self.gap = b""
        self.trailer = b"\0"

    @staticmethod
    def table_size(descs):
        size = 0
        for v in descs:
            t, w, off = v >> 28, (v >> 24) & 0xF, v & 0xFFFFFF
            size = max(size, off + (w if t == 4 else 1))
        return size

    def header(self):
        nl = len(self.labels)
        a_off = 0x40 + 8 * nl
        b_off = a_off + 4 * len(self.vars_a)
        return [nl, a_off, self.table_size(self.vars_a), len(self.vars_a),
                b_off, self.table_size(self.vars), len(self.vars)]

    @classmethod
    def parse(cls, d):
        s = cls()
        s.key = d[4:8]
        u32 = lambda o: struct.unpack_from(">I", d, o)[0]
        h = [u32(o) for o in range(8, 0x24, 4)]
        nl = h[0]
        s.salt = d[0x24:0x40]
        lab = [(u32(0x40 + 8 * i), u32(0x44 + 8 * i)) for i in range(nl)]
        s.vars_a = [u32(h[1] + 4 * k) for k in range(h[3])]
        s.vars = [u32(h[4] + 4 * k) for k in range(h[6])]
        s.labels = lab
        if h != s.header():
            s.hdr = h
        code_start = 0x40 + 8 * nl + 4 * (h[3] + h[6])
        if lab and min(o for _, o in lab) > code_start:
            first = min(o for _, o in lab)
            s.gap = d[code_start:first]
            code_start = first
        s.labels = [(lid, off - code_start) for lid, off in lab]
        pc = code_start
        if nl:
            while pc + 2 <= len(d):
                nxt = pc + 2 + 2 * d[pc + 1]
                if nxt > len(d):
                    break
                pc = nxt
        s.code = d[code_start:pc]
        s.trailer = d[pc:]
        return s

    def build(self):
        h = self.hdr or self.header()
        code_start = 0x40 + 8 * len(self.labels) + 4 * (len(self.vars_a) + len(self.vars)) + len(self.gap)
        out = bytearray(b"SOB2" + self.key)
        out += struct.pack(">7I", *h)
        out += self.salt
        for lid, off in self.labels:
            out += struct.pack(">II", lid, off + code_start)
        for v in self.vars_a + self.vars:
            out += struct.pack(">I", v)
        out += self.gap
        out += self.code
        out += self.trailer
        return bytes(out)


def iter_code(code):
    """Yield (offset, op, words) for a code byte string."""
    pc = 0
    n = len(code)
    while pc + 2 <= n:
        op, nw = code[pc], code[pc + 1]
        words = struct.unpack_from(">%dH" % nw, code, pc + 2)
        yield pc, op, words
        pc += 2 + 2 * nw


class Sdl2:
    """Decoded SDL2 dialogue block."""

    def __init__(self):
        self.key = b"\0\0\0\0"
        self.msgs = []
        self.strings = []
        self.raw = None

    @classmethod
    def parse(cls, d):
        s = cls()
        s.key = d[4:8]
        u16 = lambda o: struct.unpack_from(">H", d, o)[0]
        u32 = lambda o: struct.unpack_from(">I", d, o)[0]
        nmsg, nstr = u16(8), u16(10)
        st = 0xC + nmsg * 8
        for j in range(nstr):
            so = u32(st + 4 * j)
            s.strings.append(d[so + 2:so + 2 + u16(so)].decode("utf-8"))
        for i in range(nmsg):
            lo, vo = u32(0xC + 8 * i), u32(0x10 + 8 * i)
            n = u16(lo)
            fields = tuple(u16(lo + 2 + 2 * k) for k in range(n))
            nv = u32(vo)
            voices = tuple(struct.unpack_from(">II", d, vo + 4 + 8 * k) for k in range(nv))
            s.msgs.append((fields, voices))
        if s.build() != d:
            s.raw = d
        return s

    def build(self):
        if self.raw is not None:
            return self.raw
        nmsg, nstr = len(self.msgs), len(self.strings)
        pos = 0xC + 8 * nmsg + 4 * nstr
        voice_blob = bytearray()
        voff = []
        for fields, voices in self.msgs:
            voff.append(pos + len(voice_blob))
            voice_blob += struct.pack(">I", len(voices))
            for vid, w in voices:
                voice_blob += struct.pack(">II", vid, w)
        pos += len(voice_blob)
        line_blob = bytearray()
        loff = []
        for fields, voices in self.msgs:
            loff.append(pos + len(line_blob))
            rec = struct.pack(">H%dH" % len(fields), len(fields), *fields)
            rec += bytes((-len(rec)) % 4)
            line_blob += rec
        pos += len(line_blob)
        str_blob = bytearray()
        soff = []
        for t in self.strings:
            soff.append(pos + len(str_blob))
            b = t.encode("utf-8")
            rec = struct.pack(">H", len(b)) + b
            rec += bytes((-len(rec)) % 4)
            str_blob += rec
        out = bytearray(b"SDL2" + self.key)
        out += struct.pack(">HH", nmsg, nstr)
        for i in range(nmsg):
            out += struct.pack(">II", loff[i], voff[i])
        for o in soff:
            out += struct.pack(">I", o)
        out += voice_blob + line_blob + str_blob
        return bytes(out)
