# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ motion files (img.bin entry tag 'MOT ', extension .mot)."""
import os
import struct
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
IMG_DIR = os.path.join(local_paths.WORK, 'nlpp', 'img')
FPS = 30.0

CHANNEL_NAMES = ['sz', 'sy', 'sx', 'rz', 'ry', 'rx', 'tz', 'ty', 'tx']
CH = {n: b for b, n in enumerate(CHANNEL_NAMES)}
STORE_ORDER = [8, 7, 6, 5, 4, 3, 2, 1, 0]
TRANS = (CH['tx'], CH['ty'], CH['tz'])
ROT = (CH['rx'], CH['ry'], CH['rz'])
SCALE = (CH['sx'], CH['sy'], CH['sz'])
CONST = 0x80000000


def channels_of(mask):
    """channel bits present in `mask`, in storage order."""
    return [b for b in STORE_ORDER if mask >> b & 1]


class Track:
    def __init__(self, bone, mask, frames, refs):
        self.bone = bone
        self.mask = mask
        self.frames = list(frames)
        self.refs = list(refs)

    @property
    def channels(self):
        return channels_of(self.mask)


class Mot:
    def __init__(self, tracks, hermite, const, last_frame):
        self.tracks = tracks
        self.hermite = hermite
        self.const = const
        self.last_frame = last_frame

    def keys(self, t, ch):
        """[(frame, value, slopeIn, slopeOut)] of channel bit `ch` of track t (constant channels give one key per stored key with zero slopes)."""
        tr = self.tracks[t]
        chs = tr.channels
        if ch not in chs:
            return None
        j = chs.index(ch)
        n = len(chs)
        out = []
        for k, f in enumerate(tr.frames):
            r = tr.refs[k * n + j]
            if r & CONST:
                v = self.const[r & 0x7fffffff]
                out.append((f, v, 0.0, 0.0, True))
            else:
                v, a, b = self.hermite[r]
                out.append((f, v, a, b, False))
        return out

    def curves(self):
        """[(bone, {ch: keys})] - see keys()."""
        return [(tr.bone, {ch: self.keys(t, ch) for ch in tr.channels}) for t, tr in enumerate(self.tracks)]

    def sample(self, t, ch, frame):
        return eval_keys(self.keys(t, ch), frame)

    def encode(self):
        nt = len(self.tracks)
        out = bytearray(0x1c + 4 * nt)
        offs = []
        for tr in self.tracks:
            offs.append(len(out))
            out += struct.pack('<HH', len(tr.frames), tr.mask)
            out += struct.pack('<%dH' % len(tr.frames), *tr.frames)
            out += b'\xa0' * (-len(out) % 4)
            out += struct.pack('<%dI' % len(tr.refs), *tr.refs)
        hoff = len(out) if self.hermite else 0
        for h in self.hermite:
            out += struct.pack('<3f', *h)
        coff = len(out) if self.const else 0
        out += struct.pack('<%df' % len(self.const), *self.const)
        boff = len(out)
        out += struct.pack('<%dI' % nt, *[tr.bone for tr in self.tracks])
        struct.pack_into('<4s6I', out, 0, b'MOT ', 0, nt, boff, self.last_frame, hoff, coff)
        struct.pack_into('<%dI' % nt, out, 0x1c, *offs)
        return bytes(out)


def eval_keys(keys, frame):
    """value of a channel at `frame` (cubic Hermite, slopes per frame)."""
    if not keys:
        return None
    if frame <= keys[0][0]:
        return keys[0][1]
    for i in range(len(keys) - 1):
        f0, v0, _, m0 = keys[i][:4]
        f1, v1, m1, _ = keys[i + 1][:4]
        if frame <= f1:
            d = float(f1 - f0)
            if d <= 0:
                return v1
            s = (frame - f0) / d
            s2, s3 = s * s, s * s * s
            return ((2 * s3 - 3 * s2 + 1) * v0 + (s3 - 2 * s2 + s) * d * m0 +
                    (-2 * s3 + 3 * s2) * v1 + (s3 - s2) * d * m1)
    return keys[-1][1]


def parse(d):
    magic, z, nt, boff, last, hoff, coff = struct.unpack_from('<4s6I', d, 0)
    if magic != b'MOT ':
        raise ValueError('not a MOT file')
    offs = struct.unpack_from('<%dI' % nt, d, 0x1c)
    bones = struct.unpack_from('<%dI' % nt, d, boff)
    hend = coff if coff else boff
    nh = (hend - hoff) // 12 if hoff else 0
    nc = (boff - coff) // 4 if coff else 0
    hermite = [struct.unpack_from('<3f', d, hoff + 12 * i) for i in range(nh)]
    const = list(struct.unpack_from('<%df' % nc, d, coff)) if nc else []
    tracks = []
    for t in range(nt):
        o = offs[t]
        nk, mask = struct.unpack_from('<HH', d, o)
        frames = struct.unpack_from('<%dH' % nk, d, o + 4)
        p = o + 4 + 2 * nk
        p += -p % 4
        n = nk * bin(mask).count('1')
        refs = struct.unpack_from('<%dI' % n, d, p)
        tracks.append(Track(bones[t], mask, frames, refs))
    return Mot(tracks, hermite, const, last)


def build(tracks, last_frame):
    """New Mot from curves."""
    hermite, hidx, const, cidx = [], {}, [], {}

    def f32(x):
        return struct.unpack('<f', struct.pack('<f', x))[0]

    def href(v, a, b):
        k = (f32(v), f32(a), f32(b))
        kb = struct.pack('<3f', *k)
        if kb not in hidx:
            hidx[kb] = len(hermite)
            hermite.append(k)
        return hidx[kb]

    def cref(v):
        kb = struct.pack('<f', v)
        if kb not in cidx:
            cidx[kb] = len(const)
            const.append(f32(v))
        return CONST | cidx[kb]

    out = []
    for bone, chans in tracks:
        mask = 0
        for ch in chans:
            mask |= 1 << ch
        order = channels_of(mask)
        frames = None
        for ch in order:
            c = chans[ch]
            if not isinstance(c, (int, float)):
                fr = [k[0] for k in c]
                if frames is None:
                    frames = fr
                elif fr != frames:
                    raise ValueError('bone %d: channels keyed at different frames' % bone)
        if frames is None:
            frames = [0] if order else []
        refs = []
        for k in range(len(frames)):
            for ch in order:
                c = chans[ch]
                if isinstance(c, (int, float)):
                    refs.append(cref(c))
                else:
                    refs.append(href(*c[k][1:4]))
        out.append(Track(bone, mask, frames, refs))
    return Mot(out, hermite, const, last_frame)


def parse_bone(d):
    """BONE entry -> [(id, parentIndex, t(3), r(3), s(3))] by local index."""
    magic, n, ido, po, to = struct.unpack_from('<4s4I', d, 0)
    if magic != b'BONE':
        raise ValueError('not a BONE file')
    ids = struct.unpack_from('<%dI' % n, d, ido)
    par = struct.unpack_from('<%di' % n, d, po)
    out = []
    for i in range(n):
        v = struct.unpack_from('<9f', d, to + 0x24 * i)
        out.append((ids[i], par[i], v[0:3], v[3:6], v[6:9]))
    return out


def mot_entries(index_tsv):
    rows = [l.rstrip('\n').split('\t') for l in open(index_tsv, encoding='utf-8')][1:]
    return [r for r in rows if r[5] == 'mot']


def cmd_roundtrip(index_tsv):
    base = os.path.dirname(index_tsv)
    ok = bad = 0
    for r in mot_entries(index_tsv):
        d = open(os.path.join(base, r[7]), 'rb').read()
        e = parse(d).encode()
        if e == d:
            ok += 1
        else:
            bad += 1
            if bad <= 10:
                n = next((i for i in range(min(len(d), len(e))) if d[i] != e[i]), min(len(d), len(e)))
                print('MISMATCH', r[7], 'len', len(d), len(e), 'first diff at', hex(n))
    print('identical: %d / %d' % (ok, ok + bad))
    return bad == 0


def cmd_info(path):
    m = parse(open(path, 'rb').read())
    print('%s: %d tracks, last frame %d (%.2f s at 30 fps), %d hermite keys, %d constants' % (
        os.path.basename(path), len(m.tracks), m.last_frame, m.last_frame / FPS, len(m.hermite), len(m.const)))
    for t, tr in enumerate(m.tracks):
        print('  %3d bone %4d keys %3d  %s' % (t, tr.bone, len(tr.frames),
                                           ' '.join(CHANNEL_NAMES[c] for c in tr.channels)))


def cmd_dump(path, only=None):
    m = parse(open(path, 'rb').read())
    for t, tr in enumerate(m.tracks):
        if only is not None and t != only:
            continue
        print('track %d bone %d frames %s' % (t, tr.bone, tr.frames))
        for ch in tr.channels:
            ks = m.keys(t, ch)
            if all(k[4] for k in ks):
                print('   %s const %.6g' % (CHANNEL_NAMES[ch], ks[0][1]))
            else:
                print('   %s %s' % (CHANNEL_NAMES[ch], ' '.join('%d:%.5g/%.3g/%.3g' % k[:4] for k in ks)))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd = argv[1]
    if cmd == 'roundtrip':
        ok = cmd_roundtrip(argv[2] if len(argv) > 2 else os.path.join(IMG_DIR, 'index.tsv'))
        sys.exit(0 if ok else 1)
    elif cmd == 'info':
        cmd_info(argv[2])
    elif cmd == 'dump':
        cmd_dump(argv[2], int(argv[3]) if len(argv) > 3 else None)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
