# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ voice bank (Siren14Voice) -> WAV."""
import ctypes
import os
import random
import struct
import sys
import wave

import numpy as np

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
SOUND = os.path.join(local_paths.WORK, 'nlpp', 'romfs', 'Plus', 'Sound')
LIPSYNC = os.path.join(local_paths.WORK, 'nlpp', 'romfs', 'SystemData', 'Lipsync', 'lipsync_jpn.lip')
OUT = os.path.join(local_paths.WORK, 'nlpp', 'voice')
DLL = os.path.join(HERE, 'g7221', 'nlpp_g7221.dll')

SAMPLE_RATE = 32000
FRAME_SAMPLES = SAMPLE_RATE // 50

_dll = None
_errs = None
_clips = None
_params = None
_spp = None
_lip = None


def params():
    """Decode parameters from Siren14Voice.dpb: dict(bit_rate, bandwidth, channels, frame_bytes)."""
    global _params
    if _params is None:
        with open(os.path.join(SOUND, 'Siren14Voice.dpb'), 'rb') as f:
            w = struct.unpack('<4I', f.read(16))
        bit_rate = w[0] * 800
        _params = dict(bit_rate=bit_rate, bandwidth=7000 << w[1], channels=w[2] & 0xFF,
                       frame_bytes=bit_rate // 400, raw=w)
        if _params['bandwidth'] != 14000 or _params['channels'] != 1:
            raise ValueError('unexpected dpb %r' % (w,))
    return _params


def clips():
    """List of (offset, size) for every clip (terminator entry dropped)."""
    global _clips
    if _clips is None:
        with open(os.path.join(SOUND, 'Siren14voice.bin'), 'rb') as f:
            d = f.read()
        e = list(struct.iter_unpack('<II', d))
        if e and e[-1][1] == 0:
            e = e[:-1]
        _clips = e
    return _clips


def lip_info():
    """lipsync_jpn.lip entries (offset, value) per clip."""
    global _lip
    if _lip is None:
        with open(LIPSYNC, 'rb') as f:
            d = f.read()
        if d[:8] != b'LIPSYNC\0':
            raise ValueError('not a LIPSYNC file')
        n = struct.unpack_from('>I', d, 12)[0]
        _lip = [struct.unpack_from('>II', d, 16 + 8 * i) for i in range(n)]
    return _lip


def payload(i):
    """Raw Siren14 bytes of clip i."""
    global _spp
    if _spp is None:
        _spp = open(os.path.join(SOUND, 'Siren14Voice.spp'), 'rb')
    off, size = clips()[i]
    _spp.seek(off)
    return _spp.read(size)


def _decoder():
    global _dll, _errs
    if _dll is None:
        if not os.path.exists(DLL):
            sys.exit('missing %s - run tools\\nlpp\\sound\\g7221\\build.bat first' % DLL)
        _dll = ctypes.CDLL(DLL)
        _dll.nlpp_g7221_decode.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        _dll.nlpp_g7221_decode.restype = ctypes.c_int
        _errs = ctypes.c_int.in_dll(_dll, 'nlpp_g7221_frame_errors')
    return _dll


def decode(data, with_errors=False):
    """Decode a Siren14 payload to int16 samples (optionally also the count of bad frames)."""
    dll = _decoder()
    p = params()
    fb = p['frame_bytes']
    if len(data) % fb:
        raise ValueError('payload is not a whole number of %d-byte frames' % fb)
    out = np.zeros(len(data) // fb * FRAME_SAMPLES, dtype=np.int16)
    _errs.value = 0
    n = dll.nlpp_g7221_decode(data, len(data), p['bit_rate'], SAMPLE_RATE, 1,
                              out.ctypes.data_as(ctypes.c_void_p))
    if n < 0:
        raise RuntimeError('decoder error %d' % n)
    out = out[:n]
    return (out, _errs.value) if with_errors else out


def pcm(i):
    """int16 samples (32 kHz mono) of clip i."""
    return decode(payload(i))


def duration(i):
    return clips()[i][1] // params()['frame_bytes'] * 0.02


def write_wav(i, path=None):
    if path is None:
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, '%05d.wav' % i)
    x = pcm(i)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(x.astype('<i2').tobytes())
    return path


def stats(x):
    """Sanity numbers: rms, peak, share of energy in 80-4000 Hz, mean spectral flatness."""
    x = x.astype(np.float64)
    if len(x) < FRAME_SAMPLES or not x.any():
        return dict(rms=0.0, peak=0, speech_band=0.0, flatness=1.0)
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    fr = np.fft.rfftfreq(len(x), 1.0 / SAMPLE_RATE)
    band = spec[(fr > 80) & (fr < 4000)].sum() / spec.sum()
    blk = x[:len(x) // FRAME_SAMPLES * FRAME_SAMPLES].reshape(-1, FRAME_SAMPLES)
    s = np.abs(np.fft.rfft(blk * np.hanning(FRAME_SAMPLES), axis=1)) ** 2 + 1e-9
    loud = blk.std(axis=1) > 0.1 * blk.std(axis=1).max()
    flat = np.exp(np.mean(np.log(s), axis=1)) / np.mean(s, axis=1)
    return dict(rms=float(np.sqrt(np.mean(x * x))), peak=int(np.abs(x).max()),
                speech_band=float(band), flatness=float(flat[loud].mean()))


def _parse_ids(args):
    n = len(clips())
    if args == ['all']:
        return range(n)
    ids = []
    for a in args:
        if '-' in a:
            lo, hi = a.split('-')
            ids.extend(range(int(lo), int(hi) + 1))
        else:
            ids.append(int(a))
    for i in ids:
        if not 0 <= i < n:
            sys.exit('clip %d out of range 0..%d' % (i, n - 1))
    return ids


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    c = clips()
    if cmd == 'info':
        p = params()
        sizes = np.array([s for _, s in c])
        secs = sizes // p['frame_bytes'] * 0.02
        print('dpb raw words   ', p['raw'])
        print('codec            G.722.1 Annex C, %d Hz, %d bit/s, %d-byte frames'
              % (SAMPLE_RATE, p['bit_rate'], p['frame_bytes']))
        print('clips            %d' % len(c))
        print('total            %.1f hours' % (secs.sum() / 3600))
        print('duration s       min %.2f  median %.2f  mean %.2f  max %.2f'
              % (secs.min(), np.median(secs), secs.mean(), secs.max()))
        print('whole frames     %s' % bool((sizes % p['frame_bytes'] == 0).all()))
        lip = lip_info()
        print('lipsync entries  %d (value == size//3 for all: %s)'
              % (len(lip), all(v == s // 3 for (_, v), (_, s) in zip(lip, c))))
    elif cmd == 'list':
        first = int(args[0]) if args else 0
        count = int(args[1]) if len(args) > 1 else 50
        lip = lip_info()
        print('index     offset    size frames    secs  lip_off')
        for i in range(first, min(first + count, len(c))):
            off, size = c[i]
            print('%5d %10d %7d %6d %7.2f %8x' % (i, off, size, size // params()['frame_bytes'],
                                                 duration(i), lip[i][0]))
    elif cmd == 'decode':
        ids = _parse_ids(args)
        for k, i in enumerate(ids):
            path = write_wav(i)
            if len(ids) <= 20 or k % 1000 == 0:
                print('%s  %.2f s' % (path, duration(i)))
    elif cmd == 'check':
        n = int(args[0]) if args else 20
        rnd = random.Random(int(args[1]) if len(args) > 1 else 1)
        ids = rnd.sample(range(len(c)), n)
        bad_total = frames_total = 0
        print('index   secs     rms   peak  80-4k  flat  badframes')
        for i in ids:
            x, bad = decode(payload(i), with_errors=True)
            st = stats(x)
            frames_total += len(x) // FRAME_SAMPLES
            bad_total += bad
            print('%5d %6.2f %7.0f %6d  %.2f  %.3f  %d' % (i, duration(i), st['rms'], st['peak'],
                                                         st['speech_band'], st['flatness'], bad))
        print('frames %d, frames failing the bitstream checks %d' % (frames_total, bad_total))
    else:
        sys.exit('unknown command %r (info, list, decode, check)' % cmd)


if __name__ == '__main__':
    main(sys.argv[1:])
