# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""BCSTM (CSTM 2.2, DSP-ADPCM) reader, decoder, encoder and writer for NLPP streams."""
import argparse
import math
import struct
import time

import numpy as np

CODEC_DSP = 2
BLOCK_SIZE = 0x2000
BLOCK_SAMPLES = 0x3800
SEEK_INTERVAL = 0x3800
VERSION = 0x02020000


def _align(n, a):
    return (n + a - 1) // a * a


def parse(data):
    """Parse a CSTM file into a dict (header fields, stream info, tracks, per channel ADPCM info, seek table, per channel ADPCM byte strings)."""
    if data[:4] != b'CSTM':
        raise ValueError('not a CSTM file')
    bom, hsize, ver, fsize, nblk = struct.unpack_from('<HHIIH', data, 4)
    blocks = {}
    for i in range(nblk):
        t, _, off, size = struct.unpack_from('<HHII', data, 0x14 + i * 12)
        blocks[t] = (off, size)
    io, isz = blocks[0x4000]
    assert data[io:io + 4] == b'INFO'
    I = io + 8
    refs = [struct.unpack_from('<HHi', data, I + k * 8) for k in range(3)]
    si = I + refs[0][2]
    (codec, loop, ch, regions, rate, loop_start, nsamples, nblocks, bsize, bsamples,
     last_size, last_samples, last_padded, seek_size, seek_interval) = \
        struct.unpack_from('<BBBBIIIIIIIIIII', data, si)
    dref_t, _, dref_o = struct.unpack_from('<HHi', data, si + 0x30)
    extra = data[si + 0x38:si + 0x44]
    tracks = []
    if refs[1][0] == 0x0101:
        tt = I + refs[1][2]
        for k in range(struct.unpack_from('<I', data, tt)[0]):
            _, _, o = struct.unpack_from('<HHi', data, tt + 4 + k * 8)
            te = tt + o
            vol, pan = data[te], data[te + 1]
            _, _, co = struct.unpack_from('<HHi', data, te + 4)
            n = struct.unpack_from('<I', data, te + co)[0]
            tracks.append({'volume': vol, 'pan': pan,
                           'channels': list(data[te + co + 4:te + co + 4 + n]),
                           'raw': data[te:te + 0x10]})
    chans = []
    ct = I + refs[2][2]
    for k in range(struct.unpack_from('<I', data, ct)[0]):
        _, _, o = struct.unpack_from('<HHi', data, ct + 4 + k * 8)
        ce = ct + o
        at, _, ao = struct.unpack_from('<HHi', data, ce)
        a = ce + ao
        coefs = struct.unpack_from('<16h', data, a)
        ps, h1, h2, lps, lh1, lh2 = struct.unpack_from('<HhhHhh', data, a + 32)
        chans.append({'coefs': coefs, 'ps': ps, 'h1': h1, 'h2': h2,
                      'loop_ps': lps, 'loop_h1': lh1, 'loop_h2': lh2,
                      'ref_type': at, 'info_off': a})
    so, ssz = blocks.get(0x4001, (0, 0))
    seek = None
    if so:
        n = nblocks * ch * 2
        seek = np.frombuffer(data, '<i2', n, so + 8).reshape(nblocks, ch, 2)
    do, dsz = blocks[0x4002]
    base = do + 8 + dref_o
    streams = []
    for c in range(ch):
        parts = []
        for b in range(nblocks):
            last = b == nblocks - 1
            off = base + b * bsize * ch + c * (last_padded if last else bsize)
            parts.append(data[off:off + (last_size if last else bsize)])
        streams.append(b''.join(parts))
    return {'version': ver, 'file_size': fsize, 'blocks': blocks, 'codec': codec,
            'loop': loop, 'channels': ch, 'regions': regions, 'rate': rate,
            'loop_start': loop_start, 'samples': nsamples, 'block_count': nblocks,
            'block_size': bsize, 'block_samples': bsamples, 'last_size': last_size,
            'last_samples': last_samples, 'last_padded': last_padded,
            'seek_size': seek_size, 'seek_interval': seek_interval,
            'data_ref': (dref_t, dref_o), 'info_refs': refs, 'stream_info_extra': extra,
            'tracks': tracks, 'chans': chans, 'seek': seek, 'adpcm': streams}


def decode_adpcm(adpcm, coefs, nsamples, h1=0, h2=0, return_ctx_at=None):
    """Decode one channel."""
    nfr = (nsamples + 13) // 14
    if len(adpcm) < nfr * 8:
        adpcm = bytes(adpcm) + b'\0' * (nfr * 8 - len(adpcm))
    raw = np.frombuffer(adpcm, np.uint8, nfr * 8).reshape(nfr, 8)
    hdr = raw[:, 0]
    nib = np.empty((nfr, 14), np.int32)
    nib[:, 0::2] = raw[:, 1:] >> 4
    nib[:, 1::2] = raw[:, 1:] & 15
    nib[nib >= 8] -= 16
    scale = (hdr & 15).astype(np.int64)
    res = (nib.astype(np.int64) << scale[:, None]) << 11
    res += 1024
    cidx = (hdr >> 4).astype(np.int64)
    c1 = np.array(coefs[0::2], np.int64)[cidx]
    c2 = np.array(coefs[1::2], np.int64)[cidx]
    out = np.empty(nfr * 14, np.int16)
    resl = res.tolist()
    c1l = c1.tolist()
    c2l = c2.tolist()
    o = 0
    for f in range(nfr):
        a, b, r = c1l[f], c2l[f], resl[f]
        for s in range(14):
            v = (r[s] + a * h1 + b * h2) >> 11
            if v > 32767:
                v = 32767
            elif v < -32768:
                v = -32768
            h2 = h1
            h1 = v
            out[o] = v
            o += 1
    return out[:nsamples]


def decode(info):
    """[channels][samples] int16 of a parsed file."""
    out = []
    for c, ci in enumerate(info['chans']):
        out.append(decode_adpcm(info['adpcm'][c], ci['coefs'], info['samples'],
                                ci['h1'], ci['h2']))
    return np.stack(out)


def _matrix_filter(src):
    """MatrixFilter for order 2."""
    m21 = -src[..., 1]
    m22 = -src[..., 2]
    with np.errstate(divide='ignore', invalid='ignore'):
        m11 = (m22 * m21 + m21) / (1.0 - m22 * m22)
    dst = np.empty_like(src)
    dst[..., 0] = 1.0
    dst[..., 1] = m11
    dst[..., 2] = m21 * m11 + m22
    return dst


def _finish_record(v):
    v = v.copy()
    v[..., 1:] = np.clip(v[..., 1:], -0.9999999999, 0.9999999999)
    out = np.empty_like(v)
    out[..., 0] = 1.0
    out[..., 1] = v[..., 2] * v[..., 1] + v[..., 1]
    out[..., 2] = v[..., 2]
    return out


def _merge_finish_record(src):
    src = list(src)
    dst = [1.0, 0.0, 0.0]
    tmp = [0.0, 0.0, 0.0]
    val = src[0]
    for i in (1, 2):
        v2 = sum(dst[y] * src[i - y] for y in range(1, i))
        dst[i] = -(v2 + src[i]) / val if val > 0.0 else 0.0
        tmp[i] = dst[i]
        for y in range(1, i):
            dst[y] += dst[i] * dst[i - y]
        val *= 1.0 - dst[i] * dst[i]
    return _finish_record(np.array(tmp))


def _contrast(best, rec):
    """ContrastVectors(best[k], rec[z]) for all k, z -> (Z, K)."""
    s1 = best[None, :, :]
    s2 = rec[:, None, :]
    val = (s2[..., 2] * s2[..., 1] - s2[..., 1]) / (1.0 - s2[..., 2] * s2[..., 2])
    v1 = s1[..., 0] ** 2 + s1[..., 1] ** 2 + s1[..., 2] ** 2
    v2 = s1[..., 0] * s1[..., 1] + s1[..., 1] * s1[..., 2]
    v3 = s1[..., 0] * s1[..., 2]
    return v1 + 2.0 * val * v2 + 2.0 * (-s2[..., 1] * val - s2[..., 2]) * v3


def correlate_coefs(pcm):
    """8 coefficient pairs (list of 16 ints) for one channel of int16 PCM."""
    x = np.asarray(pcm, np.float64)
    n = len(x)
    nfr = (n + 13) // 14
    buf = np.zeros(nfr * 14 + 2)
    buf[2:2 + n] = x
    fr0 = buf[2:].reshape(nfr, 14)
    fr1 = buf[1:-1].reshape(nfr, 14)
    fr2 = buf[:-2].reshape(nfr, 14)
    vec = np.stack([-(fr0 * fr0).sum(1), -(fr1 * fr0).sum(1), -(fr2 * fr0).sum(1)], 1)
    m11 = (fr1 * fr1).sum(1)
    m12 = (fr1 * fr2).sum(1)
    m22 = (fr2 * fr2).sum(1)
    ok = np.abs(vec[:, 0]) > 10.0
    rmax1 = np.maximum(np.abs(m11), np.abs(m12))
    rmax2 = np.maximum(np.abs(m12), np.abs(m22))
    ok &= (rmax1 >= np.finfo(float).eps) & (rmax2 >= np.finfo(float).eps)
    det = m11 * m22 - m12 * m12
    with np.errstate(divide='ignore', invalid='ignore'):
        d1 = np.abs(m11)
        d2 = np.abs(det / np.where(m11 == 0, 1, m11))
        ok &= (np.minimum(d1, d2) / np.maximum(d1, d2)) >= 1e-10
        ok &= det != 0
        a1 = (vec[:, 1] * m22 - vec[:, 2] * m12) / det
        a2 = (vec[:, 2] * m11 - vec[:, 1] * m12) / det
    v = np.stack([np.ones(nfr), a1, a2], 1)
    v2 = v[:, 2]
    t = 1.0 - v2 * v2
    ok &= t != 0.0
    with np.errstate(divide='ignore', invalid='ignore'):
        q0 = (v[:, 0] - v2 * v2) / t
        q1 = (v[:, 1] - v[:, 1] * v2) / t
    ok &= ~(np.abs(q1) > 1.0)
    v = np.stack([q0, q1, v2], 1)
    ok &= np.isfinite(v).all(1)
    rec = _finish_record(v[ok])
    if len(rec) == 0:
        return [0] * 16
    mf = _matrix_filter(rec)
    v1 = np.array([1.0, mf[:, 1].mean(), mf[:, 2].mean()])
    best = np.zeros((8, 3))
    best[0] = _merge_finish_record(v1)
    exp = 1
    for w in range(3):
        for i in range(exp):
            best[exp + i] = best[i] + 0.01 * np.array([0.0, -1.0, 0.0])
        exp = 1 << (w + 1)
        for _ in range(2):
            idx = np.argmin(_contrast(best[:exp], rec), 1)
            for i in range(exp):
                sel = idx == i
                if sel.any():
                    acc = mf[sel].mean(0)
                else:
                    acc = np.zeros(3)
                best[i] = _merge_finish_record(acc)
    out = []
    for z in range(8):
        for k in (1, 2):
            d = -best[z][k] * 2048.0
            d = max(-32768.0, min(32767.0, d))
            out.append(int(math.floor(d + 0.5)) if d > 0 else -int(math.floor(-d + 0.5)))
    return out


_SCALES = np.arange(12, dtype=np.int64)


def _choose_open_loop(x, cf, chunk=8192):
    n = len(x)
    nfr = (n + 13) // 14
    buf = np.zeros(nfr * 14 + 2)
    buf[2:2 + n] = x
    c1 = np.array(cf[0::2], np.float64)[:, None, None]
    c2 = np.array(cf[1::2], np.float64)[:, None, None]
    pair = np.empty(nfr, np.int64)
    shift = np.empty(nfr, np.int64)
    for f0 in range(0, nfr, chunk):
        f1 = min(nfr, f0 + chunk)
        s0 = buf[2 + f0 * 14:2 + f1 * 14].reshape(-1, 14)
        s1 = buf[1 + f0 * 14:1 + f1 * 14].reshape(-1, 14)
        s2 = buf[f0 * 14:f1 * 14].reshape(-1, 14)
        e = s0[None] - np.trunc((c1 * s1[None] + c2 * s2[None]) / 2048.0)
        m = np.abs(e).max(2)
        smin = np.ceil(np.log2(np.maximum(m, 1e-9) / 7.4999)).clip(0, 11)
        best_err = np.full(f1 - f0, np.inf)
        bp = np.zeros(f1 - f0, np.int64)
        bs = np.zeros(f1 - f0, np.int64)
        for d in (-1, 0):
            s = (smin + d).clip(0, 11)
            st = (2.0 ** s)[..., None]
            q = np.clip(np.round(e / st), -8, 7)
            err = ((e - q * st) ** 2).sum(2)
            k = err.argmin(0)
            ek = err[k, np.arange(f1 - f0)]
            better = ek < best_err
            best_err[better] = ek[better]
            bp[better] = k[better]
            bs[better] = s[k, np.arange(f1 - f0)][better]
        pair[f0:f1] = bp
        shift[f0:f1] = bs
    return pair, shift


def encode_adpcm_fast(pcm, coefs, h1=0, h2=0, progress=None):
    """Same interface as encode_adpcm."""
    pcm = np.asarray(pcm, np.int16)
    C, N = pcm.shape
    nfr = (N + 13) // 14
    streams, decs, hdrs = [], [], []
    t0 = time.time()
    for c in range(C):
        pair, shift = _choose_open_loop(pcm[c], coefs[c])
        xs = np.zeros(nfr * 14, np.int64)
        xs[:N] = pcm[c]
        xl = xs.tolist()
        pl = pair.tolist()
        sl = shift.tolist()
        cf = coefs[c]
        out = bytearray(nfr * 8)
        dec = [0] * (nfr * 14)
        hdr = [0] * nfr
        a1, a2 = h1, h2
        for f in range(nfr):
            k = pl[f]
            s = sl[f]
            c1 = cf[2 * k]
            c2 = cf[2 * k + 1]
            base = f * 14
            while True:
                step = float(1 << s)
                s11 = s + 11
                y1, y2 = a1, a2
                over = 0
                codes = []
                recs = []
                for i in range(14):
                    x = xl[base + i]
                    pred = c1 * y1 + c2 * y2
                    d = (x << 11) - pred
                    v2 = d >> 11 if d >= 0 else -((-d) >> 11)
                    if v2 > 0:
                        q = int(v2 / step + 0.4999999)
                    else:
                        q = int(v2 / step - 0.4999999)
                    if q > 7:
                        if q - 7 > over:
                            over = q - 7
                        q = 7
                    elif q < -8:
                        if -8 - q > over:
                            over = -8 - q
                        q = -8
                    r = (pred + (q << s11) + 1024) >> 11
                    if r > 32767:
                        r = 32767
                    elif r < -32768:
                        r = -32768
                    codes.append(q)
                    recs.append(r)
                    y2 = y1
                    y1 = r
                if over > 1 and s < 11:
                    s += 1
                    continue
                break
            a1, a2 = y1, y2
            dec[base:base + 14] = recs
            h = (k << 4) | s
            hdr[f] = h
            o = f * 8
            out[o] = h
            for j in range(7):
                out[o + 1 + j] = ((codes[2 * j] & 15) << 4) | (codes[2 * j + 1] & 15)
            if progress and f % 100000 == 0 and f:
                el = time.time() - t0
                done = c * nfr + f
                progress('  ch%d %d / %d frames, %.0f s, ~%.0f s left' % (
                    c, f, nfr, el, el / done * (C * nfr - done)))
        streams.append(bytes(out))
        decs.append(np.array(dec[:N], np.int16))
        hdrs.append(hdr)
    return streams, np.stack(decs), np.array(hdrs)


def encode_adpcm(pcm, coefs, h1=0, h2=0, progress=None):
    """Encode int16 PCM channels with their coefficient sets."""
    pcm = np.asarray(pcm, np.int64)
    C, N = pcm.shape
    nfr = (N + 13) // 14
    x = np.zeros((C, nfr * 14), np.int64)
    x[:, :N] = pcm
    x = x.reshape(C, nfr, 14).transpose(1, 0, 2).copy()
    cf = np.array(coefs, np.int64).reshape(C, 8, 2)
    K = 8 * len(_SCALES)
    c1 = np.repeat(cf[:, :, 0], len(_SCALES), 1)
    c2 = np.repeat(cf[:, :, 1], len(_SCALES), 1)
    sh = np.tile(_SCALES, 8)[None, :].repeat(C, 0)
    step = (np.int64(1) << sh).astype(np.float64)
    shift11 = sh + 11
    hdr_of = (np.repeat(np.arange(8), len(_SCALES)) << 4) | np.tile(_SCALES, 8)
    out_codes = np.zeros((nfr, C, 14), np.int64)
    out_hdr = np.zeros((nfr, C), np.int64)
    dec = np.zeros((nfr, C, 14), np.int64)
    hist1 = np.full((C, 1), h1, np.int64)
    hist2 = np.full((C, 1), h2, np.int64)
    ar = np.arange(C)
    codes = np.empty((C, K, 14), np.int64)
    recs = np.empty((C, K, 14), np.int64)
    t0 = time.time()
    for f in range(nfr):
        xf = x[f]
        a1 = np.broadcast_to(hist1, (C, K))
        a2 = np.broadcast_to(hist2, (C, K))
        err = np.zeros((C, K))
        for s in range(14):
            pred = c1 * a1 + c2 * a2
            xs = xf[:, s:s + 1]
            d = (xs << 11) - pred
            v2 = np.where(d >= 0, d >> 11, -((-d) >> 11))
            q = v2 / step
            q = np.where(v2 > 0, q + 0.4999999, q - 0.4999999).astype(np.int64)
            np.clip(q, -8, 7, out=q)
            r = (pred + (q << shift11) + 1024) >> 11
            np.clip(r, -32768, 32767, out=r)
            e = xs - r
            err += e * e
            codes[:, :, s] = q
            recs[:, :, s] = r
            a2 = a1
            a1 = r
        best = np.argmin(err, 1)
        out_codes[f] = codes[ar, best]
        dec[f] = recs[ar, best]
        out_hdr[f] = hdr_of[best]
        hist1 = dec[f][:, 13:14]
        hist2 = dec[f][:, 12:13]
        if progress and f % 20000 == 0 and f:
            el = time.time() - t0
            progress('  %d / %d frames, %.0f s, ~%.0f s left' % (f, nfr, el, el / f * (nfr - f)))
    nibs = (out_codes & 15).astype(np.uint8)
    packed = np.empty((nfr, C, 8), np.uint8)
    packed[:, :, 0] = out_hdr.astype(np.uint8)
    packed[:, :, 1:] = (nibs[:, :, 0::2] << 4) | nibs[:, :, 1::2]
    streams = [packed[:, c, :].tobytes() for c in range(C)]
    decoded = dec.transpose(1, 0, 2).reshape(C, nfr * 14)[:, :N].astype(np.int16)
    return streams, decoded, out_hdr.T


def adpcm_size(n):
    """bytes holding n samples: whole frames, a partial frame keeps its header and the nibbles used."""
    return n // 14 * 8 + ((n % 14 + 1) // 2 + 1 if n % 14 else 0)


def loop_tail(last_samples):
    """samples stored after the loop end in the last block."""
    return min(LOOP_TAIL, BLOCK_SAMPLES - last_samples)


LOOP_TAIL = 128


def build(streams, decoded, coefs, rate, nsamples, loop_start=None, track=None):
    """CSTM bytes in NLPP's layout."""
    C = len(streams)
    loop = loop_start is not None
    nblocks = max(1, (nsamples + BLOCK_SAMPLES - 1) // BLOCK_SAMPLES)
    last_samples = nsamples - (nblocks - 1) * BLOCK_SAMPLES
    last_size = adpcm_size(last_samples + (loop_tail(last_samples) if loop else 0))
    last_padded = _align(last_size, 0x20)
    info = bytearray()
    info += struct.pack('<HHi', 0x4100, 0, 0x18)
    trk_off = 0x18 + 0x44
    trk = b''
    if track:
        chlist = bytes(range(C))
        trk = bytearray(struct.pack('<I', 1) + struct.pack('<HHi', 0x4101, 0, 0x0C))
        trk += struct.pack('<BBH', track[0], track[1], 0) + struct.pack('<HHi', 0x0100, 0, 0x0C)
        trk += struct.pack('<I', C) + chlist
        trk += b'\0' * (_align(len(trk), 4) - len(trk))
        info += struct.pack('<HHi', 0x0101, 0, trk_off)
    else:
        info += struct.pack('<HHi', 0, 0, -1)
    ch_off = trk_off + len(trk)
    info += struct.pack('<HHi', 0x0101, 0, ch_off)
    loop_start_v = loop_start if loop else 0
    info += struct.pack('<BBBBIIIIIIIIIII', CODEC_DSP, 1 if loop else 0, C, 0, rate,
                        loop_start_v, nsamples, nblocks, BLOCK_SIZE, BLOCK_SAMPLES,
                        last_size, last_samples, last_padded, 4, SEEK_INTERVAL)
    info += struct.pack('<HHi', 0x1F00, 0, 0x18)
    info += struct.pack('<HHHHi', 0x100, 0, 0, 0, -1)
    assert len(info) == trk_off
    info += trk
    tab = bytearray(struct.pack('<I', C))
    first_ref = 4 + 8 * C
    for c in range(C):
        tab += struct.pack('<HHi', 0x4102, 0, first_ref + 8 * c)
    ainfo_base = first_ref + 8 * C
    for c in range(C):
        tab += struct.pack('<HHi', 0x0300, 0, ainfo_base + 0x2E * c - (first_ref + 8 * c))
    for c in range(C):
        st = streams[c]
        ps = st[0]
        lps, lh1, lh2 = ps, 0, 0
        if loop:
            lps = st[(loop_start // 14) * 8]
            if loop_start >= 1:
                lh1 = int(decoded[c][loop_start - 1])
            if loop_start >= 2:
                lh2 = int(decoded[c][loop_start - 2])
        tab += struct.pack('<16h', *coefs[c])
        tab += struct.pack('<HhhHhhH', ps, 0, 0, lps, lh1, lh2, 0)
    info += tab
    info_size = _align(8 + len(info), 0x20)
    info_blk = b'INFO' + struct.pack('<I', info_size) + bytes(info)
    info_blk += b'\0' * (info_size - len(info_blk))
    seek = bytearray()
    for b in range(nblocks):
        p = b * BLOCK_SAMPLES
        for c in range(C):
            v1 = int(decoded[c][p - 1]) if p >= 1 else 0
            v2 = int(decoded[c][p - 2]) if p >= 2 else 0
            seek += struct.pack('<hh', v1, v2)
    seek_size = _align(8 + len(seek), 0x20)
    seek_blk = b'SEEK' + struct.pack('<I', seek_size) + bytes(seek)
    seek_blk += b'\0' * (seek_size - len(seek_blk))
    body = bytearray()
    for b in range(nblocks):
        last = b == nblocks - 1
        for c in range(C):
            o = b * BLOCK_SIZE
            chunk = streams[c][o:o + (last_size if last else BLOCK_SIZE)]
            want = last_padded if last else BLOCK_SIZE
            body += chunk + b'\0' * (want - len(chunk))
    data_size = 0x20 + len(body)
    data_blk = b'DATA' + struct.pack('<I', data_size) + b'\0' * 0x18 + bytes(body)
    io = 0x40
    so = io + len(info_blk)
    do = so + len(seek_blk)
    total = do + len(data_blk)
    hdr = struct.pack('<4sHHIIHH', b'CSTM', 0xFEFF, 0x40, VERSION, total, 3, 0)
    hdr += struct.pack('<HHII', 0x4000, 0, io, len(info_blk))
    hdr += struct.pack('<HHII', 0x4001, 0, so, len(seek_blk))
    hdr += struct.pack('<HHII', 0x4002, 0, do, len(data_blk))
    hdr += b'\0' * (0x40 - len(hdr))
    return hdr + info_blk + seek_blk + data_blk


def read_wav(path):
    """(rate, (C, N) int16, loop (start, end) from a smpl chunk or None)."""
    raw = open(path, 'rb').read()
    if raw[:4] != b'RIFF' or raw[8:12] != b'WAVE':
        raise ValueError('not a RIFF WAVE file')
    pos = 12
    fmt = None
    data = None
    loop = None
    while pos + 8 <= len(raw):
        cid, size = raw[pos:pos + 4], struct.unpack_from('<I', raw, pos + 4)[0]
        body = raw[pos + 8:pos + 8 + size]
        if cid == b'fmt ':
            fmt = struct.unpack_from('<HHIIHH', body)
            if fmt[0] == 0xFFFE and len(body) >= 40:
                fmt = (struct.unpack_from('<H', body, 24)[0],) + fmt[1:]
        elif cid == b'data':
            data = body
        elif cid == b'smpl' and len(body) >= 36:
            nl = struct.unpack_from('<I', body, 28)[0]
            if nl:
                _, _, st, en, _, _ = struct.unpack_from('<IIIIII', body, 36)
                loop = (st, en + 1)
        pos += 8 + size + (size & 1)
    tag, ch, rate, _, _, bits = fmt
    if tag == 1 and bits == 16:
        a = np.frombuffer(data[:len(data) // (2 * ch) * 2 * ch], '<i2').reshape(-1, ch)
    elif tag == 1 and bits == 24:
        b = np.frombuffer(data[:len(data) // (3 * ch) * 3 * ch], np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        a = (v >> 8).astype(np.int16).reshape(-1, ch)
    elif tag == 1 and bits == 8:
        a = ((np.frombuffer(data, np.uint8).astype(np.int16) - 128) << 8).reshape(-1, ch)
    elif tag == 3 and bits == 32:
        f = np.frombuffer(data[:len(data) // (4 * ch) * 4 * ch], '<f4').reshape(-1, ch)
        a = np.clip(np.round(f * 32767.0), -32768, 32767).astype(np.int16)
    else:
        raise ValueError('unsupported WAV format tag %d / %d bits' % (tag, bits))
    return rate, np.ascontiguousarray(a.T), loop


def write_wav(path, rate, pcm, loop=None):
    pcm = np.asarray(pcm, np.int16)
    C, N = pcm.shape
    data = np.ascontiguousarray(pcm.T).astype('<i2').tobytes()
    chunks = b'fmt ' + struct.pack('<IHHIIHH', 16, 1, C, rate, rate * C * 2, C * 2, 16)
    chunks += b'data' + struct.pack('<I', len(data)) + data
    if len(data) & 1:
        chunks += b'\0'
    if loop:
        smpl = struct.pack('<9I', 0, 0, int(1e9 / rate), 60, 0, 0, 0, 1, 0)
        smpl += struct.pack('<6I', 0, 0, loop[0], loop[1] - 1, 0, 0)
        chunks += b'smpl' + struct.pack('<I', len(smpl)) + smpl
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', 4 + len(chunks)) + b'WAVE' + chunks)


def resample(pcm, src, dst):
    if src == dst:
        return pcm
    from scipy.signal import resample_poly
    g = math.gcd(src, dst)
    y = resample_poly(pcm.astype(np.float64), dst // g, src // g, axis=1)
    return np.clip(np.round(y), -32768, 32767).astype(np.int16)


def align_loop(pcm, st, en, align):
    """Move the loop start up to a multiple of `align` without changing what is heard: the loop end moves by the same amount and the samples appended after the old end are the loop's own continuation."""
    delta = (-st) % align
    if delta:
        body = pcm[:, st:en]
        idx = np.arange(delta) % (en - st)
        pcm = np.concatenate([pcm[:, :en], body[:, idx]], 1)
        st, en = st + delta, en + delta
    return pcm[:, :en], st, en


def encode_pcm(pcm, rate, loop=None, log=print, align=BLOCK_SAMPLES, exhaustive=False):
    """(C, N) int16 -> (CSTM bytes, the PCM actually encoded (C, samples), decoded (C, samples))."""
    C, N = pcm.shape
    tail = 0
    if loop:
        st, en = loop
        en = min(en, N)
        if not 0 <= st < en:
            raise ValueError('bad loop %r' % (loop,))
        pcm, st, en = align_loop(pcm, st, en, align)
        if (st, en) != tuple(loop):
            log('loop %d-%d -> %d-%d (start on a %d-sample boundary)' % (loop[0], loop[1], st, en, align))
        N = en
        nb = (N + BLOCK_SAMPLES - 1) // BLOCK_SAMPLES
        tail = loop_tail(N - (nb - 1) * BLOCK_SAMPLES)
        idx = st + np.arange(tail) % (en - st)
        full = np.concatenate([pcm, pcm[:, idx]], 1)
    else:
        full = pcm
    t0 = time.time()
    coefs = [correlate_coefs(full[c]) for c in range(C)]
    log('coefficients: %.1f s' % (time.time() - t0))
    t0 = time.time()
    enc = encode_adpcm if exhaustive else encode_adpcm_fast
    streams, dec, _ = enc(full, coefs, progress=log)
    log('ADPCM: %.1f s for %d samples x %d ch' % (time.time() - t0, full.shape[1], C))
    return build(streams, dec, coefs, rate, N, st if loop else None), pcm, dec[:, :N]


def snr(ref, test):
    ref = np.asarray(ref, np.float64)
    test = np.asarray(test, np.float64)
    noise = ((ref - test) ** 2).sum()
    return float('inf') if noise == 0 else 10 * math.log10((ref ** 2).sum() / noise)


def cmd_info(a):
    d = open(a.file, 'rb').read()
    p = parse(d)
    for k in ('version', 'file_size', 'codec', 'loop', 'channels', 'regions', 'rate',
              'loop_start', 'samples', 'block_count', 'block_size', 'block_samples',
              'last_size', 'last_samples', 'last_padded', 'seek_size', 'seek_interval',
              'data_ref'):
        v = p[k]
        print('%-14s %s' % (k, ('%#x' % v) if k == 'version' else v))
    print('%-14s %s' % ('blocks', {('%#x' % t): (hex(o), hex(s)) for t, (o, s) in p['blocks'].items()}))
    print('%-14s %s' % ('info refs', [(hex(t), hex(o)) for t, _, o in p['info_refs']]))
    print('%-14s %s' % ('si extra', p['stream_info_extra'].hex(' ')))
    print('%-14s %.2f s, loop %.2f s' % ('duration', p['samples'] / p['rate'], p['loop_start'] / p['rate']))
    for t in p['tracks']:
        print('track          vol %d pan %d channels %s' % (t['volume'], t['pan'], t['channels']))
    for c, ci in enumerate(p['chans']):
        print('ch%d coefs %s' % (c, list(ci['coefs'])))
        print('    ps %#04x h %d %d  loop ps %#04x h %d %d' % (ci['ps'], ci['h1'], ci['h2'],
              ci['loop_ps'], ci['loop_h1'], ci['loop_h2']))
    if a.seek and p['seek'] is not None:
        print('seek', p['seek'][:4].tolist(), '...')


def cmd_decode(a):
    p = parse(open(a.file, 'rb').read())
    pcm = decode(p)
    write_wav(a.out, p['rate'], pcm, (p['loop_start'], p['samples']) if p['loop'] else None)
    print('%s: %d ch, %d Hz, %d samples' % (a.out, p['channels'], p['rate'], p['samples']))


def cmd_encode(a):
    rate, pcm, wloop = read_wav(a.inp)
    print('%s: %d ch, %d Hz, %d samples (%.2f s)%s' % (a.inp, pcm.shape[0], rate, pcm.shape[1],
          pcm.shape[1] / rate, ', smpl loop %d-%d' % wloop if wloop else ''))
    if a.channels and a.channels != pcm.shape[0]:
        if a.channels == 1:
            pcm = np.round(pcm.astype(np.float64).mean(0, keepdims=True)).astype(np.int16)
        elif pcm.shape[0] == 1:
            pcm = np.repeat(pcm, a.channels, 0)
        else:
            raise SystemExit('cannot map %d channels to %d' % (pcm.shape[0], a.channels))
    loop = None
    if not a.no_loop:
        loop = tuple(a.loop) if a.loop else (wloop or (0, pcm.shape[1]))
    out_rate = a.rate or rate
    if out_rate != rate:
        pcm = resample(pcm, rate, out_rate)
        if loop:
            loop = (int(round(loop[0] * out_rate / rate)), int(round(loop[1] * out_rate / rate)))
        print('resampled to %d Hz: %d samples' % (out_rate, pcm.shape[1]))
    data, src, dec = encode_pcm(pcm, out_rate, loop, align=14 if a.frame_align else BLOCK_SAMPLES,
                                exhaustive=a.exhaustive)
    open(a.out, 'wb').write(data)
    p = parse(data)
    print('%s: %d bytes, %d ch, %d Hz, %d samples (%.2f s), loop %s, SNR vs input %.1f dB' % (
        a.out, len(data), p['channels'], p['rate'], p['samples'], p['samples'] / p['rate'],
        (p['loop_start'], p['samples']) if p['loop'] else 'off', snr(src, dec)))
    check(data, dec)


def check(data, dec_expected=None, seek_from_decode=True, log=print):
    """Re-parse a file and check that every header field agrees with the data (sizes, offsets, block alignment, start / loop contexts, seek table)."""
    p = parse(data)
    C, N = p['channels'], p['samples']
    bad = []
    nb = (N + p['block_samples'] - 1) // p['block_samples']

    def want(name, a, b):
        if a != b:
            bad.append('%s %r != %r' % (name, a, b))
    want('file size', p['file_size'], len(data))
    want('block count', p['block_count'], nb)
    want('last samples', p['last_samples'], N - (nb - 1) * p['block_samples'])
    ls = p['last_samples']
    want('last size', p['last_size'], adpcm_size(ls + (loop_tail(ls) if p['loop'] else 0)))
    want('last padded', p['last_padded'], _align(p['last_size'], 0x20))
    do, dsz = p['blocks'][0x4002]
    want('data size', dsz, 0x20 + (nb - 1) * C * p['block_size'] + C * p['last_padded'])
    want('INFO at 0x40', p['blocks'][0x4000][0], 0x40)
    want('SEEK follows INFO', p['blocks'][0x4001][0], p['blocks'][0x4000][0] + p['blocks'][0x4000][1])
    want('DATA follows SEEK', do, p['blocks'][0x4001][0] + p['blocks'][0x4001][1])
    want('DATA ends the file', do + dsz, len(data))
    want('SEEK size', p['blocks'][0x4001][1], _align(8 + nb * C * 4, 0x20))
    for t, (o, s) in p['blocks'].items():
        want('block %x align' % t, o % 0x20, 0)
    for k, v in (('version', VERSION), ('codec', CODEC_DSP), ('block_size', BLOCK_SIZE),
                 ('block_samples', BLOCK_SAMPLES), ('seek_size', 4),
                 ('seek_interval', SEEK_INTERVAL), ('data_ref', (0x1F00, 0x18))):
        want(k, p[k], v)
    dec = decode(p)
    if dec_expected is not None:
        want('decode == encoder reconstruction', bool(np.array_equal(dec, dec_expected[:, :N])), True)
    for c, ci in enumerate(p['chans']):
        st = p['adpcm'][c]
        want('ch%d ps' % c, ci['ps'], st[0])
        want('ch%d start history' % c, (ci['h1'], ci['h2']), (0, 0))
        if p['loop']:
            L = p['loop_start']
            want('loop start frame aligned', L % 14, 0)
            want('ch%d loop ps' % c, ci['loop_ps'], st[L // 14 * 8])
            want('ch%d loop h1' % c, ci['loop_h1'], int(dec[c][L - 1]) if L else 0)
            want('ch%d loop h2' % c, ci['loop_h2'], int(dec[c][L - 2]) if L > 1 else 0)
        if seek_from_decode:
            for b in range(nb):
                pos = b * p['block_samples']
                want('ch%d seek %d' % (c, b), tuple(int(v) for v in p['seek'][b, c]),
                     (int(dec[c][pos - 1]) if pos else 0, int(dec[c][pos - 2]) if pos > 1 else 0))
    if bad:
        raise SystemExit('check failed:\n  ' + '\n  '.join(bad[:20]))
    if p['loop'] and p['loop_start'] % BLOCK_SAMPLES:
        log('note: loop start %d is not on a block boundary (all NLPP files have it on one)'
            % p['loop_start'])
    log('check: sizes, offsets, contexts%s consistent' % (' and seek table' if seek_from_decode else ''))
    return p, dec


def compare_layout(p, q):
    """field differences between two parsed files (q = ours)."""
    diffs = []
    for k in ('version', 'codec', 'loop', 'channels', 'regions', 'rate', 'loop_start',
              'samples', 'block_count', 'block_size', 'block_samples', 'last_size',
              'last_samples', 'last_padded', 'seek_size', 'seek_interval', 'data_ref',
              'stream_info_extra', 'file_size', 'blocks', 'info_refs'):
        if p[k] != q[k]:
            diffs.append('%s: orig %r, ours %r' % (k, p[k], q[k]))
    if [t['raw'] for t in p['tracks']] != [t['raw'] for t in q['tracks']]:
        diffs.append('track tables differ')
    if [c['info_off'] for c in p['chans']] != [c['info_off'] for c in q['chans']]:
        diffs.append('ADPCM info offsets: orig %s ours %s' % ([hex(c['info_off']) for c in p['chans']],
                                                            [hex(c['info_off']) for c in q['chans']]))
    return diffs


def cmd_verify(a):
    d = open(a.file, 'rb').read()
    p, pcm = check(d, seek_from_decode=False)
    t0 = time.time()
    data, src, dec = encode_pcm(pcm, p['rate'], (p['loop_start'], p['samples']) if p['loop'] else None,
                                exhaustive=a.exhaustive)
    print('total encode time %.1f s' % (time.time() - t0))
    q, dec2 = check(data, dec)
    print('re-encode SNR vs first decode: %.2f dB (per channel %s)' % (
        snr(pcm, dec2), ', '.join('%.2f' % snr(pcm[c], dec2[c]) for c in range(pcm.shape[0]))))
    if a.out:
        open(a.out, 'wb').write(data)
    diffs = compare_layout(p, q)
    print('layout vs original: %s' % ('identical' if not diffs else '\n  ' + '\n  '.join(diffs)))
    same = [k for k in range(0, 0x40) if d[k] == data[k]]
    print('header bytes 0x00-0x3f identical: %s' % (len(same) == 0x40))
    io = 0x40
    first_coef = min(c['info_off'] for c in p['chans'])
    print('INFO bytes up to the first coefficient table identical: %s' % (
        d[io:first_coef] == data[io:first_coef]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('info')
    s.add_argument('file')
    s.add_argument('--seek', action='store_true')
    s = sub.add_parser('decode')
    s.add_argument('file')
    s.add_argument('out')
    s = sub.add_parser('encode')
    s.add_argument('inp')
    s.add_argument('out')
    s.add_argument('--loop', nargs=2, type=int, metavar=('START', 'END'))
    s.add_argument('--no-loop', action='store_true')
    s.add_argument('--rate', type=int)
    s.add_argument('--channels', type=int)
    s.add_argument('--frame-align', action='store_true',
                   help='align the loop start to a frame (14) instead of a block like NLPP')
    s.add_argument('--exhaustive', action='store_true',
                   help='closed-loop search of all 8 pairs x 12 shifts per frame (slow)')
    s = sub.add_parser('verify')
    s.add_argument('file')
    s.add_argument('--exhaustive', action='store_true')
    s.add_argument('--out')
    a = ap.parse_args()
    {'info': cmd_info, 'decode': cmd_decode, 'encode': cmd_encode, 'verify': cmd_verify}[a.cmd](a)


if __name__ == '__main__':
    main()
