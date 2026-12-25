# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Build New Love Plus+ Siren14 voice banks (the DLC slot SoundEx/Siren14VoiceEx) from WAV / Ogg."""
import ctypes
import math
import os
import struct
import sys
import wave
from fractions import Fraction

import numpy as np

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
ENC_DLL = os.path.join(HERE, 'g7221', 'nlpp_g7221_enc.dll')
VORBIS_DLL = os.path.join(ROOT, 'tools', 'vorbis', 'bin', 'libvorbis.dll')
EVERY_VOICE = os.path.join(local_paths.WORK, 'sd', 'lpe', 'voice')

SAMPLE_RATE = 32000
FRAME_SAMPLES = SAMPLE_RATE // 50
BIT_RATE = 18400
FRAME_BYTES = BIT_RATE // 400
DPB_WORDS = (BIT_RATE // 800, 1, 1, 16)
EX_ID_BASE = 0x11000000
DEFAULT_NAME = 'Siren14VoiceEx'

sys.path.insert(0, HERE)

_enc = None
_vorbis = None


def _vorbis_dll():
    global _vorbis
    if _vorbis is None:
        if not os.path.exists(VORBIS_DLL):
            sys.exit("missing %s (committed; tools\\vorbis\\build_vorbis.bat rebuilds it)" % VORBIS_DLL)
        v = ctypes.CDLL(VORBIS_DLL)
        v.ov_fopen.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
        v.ov_fopen.restype = ctypes.c_int
        v.ov_info.argtypes = [ctypes.c_void_p, ctypes.c_int]
        v.ov_info.restype = ctypes.c_void_p
        v.ov_read.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        v.ov_read.restype = ctypes.c_long
        v.ov_clear.argtypes = [ctypes.c_void_p]
        v.ov_clear.restype = ctypes.c_int
        _vorbis = v
    return _vorbis


def read_ogg(path):
    """Decode an Ogg Vorbis file with our own libvorbis build -> (float32 mono, rate)."""
    v = _vorbis_dll()
    vf = ctypes.create_string_buffer(16384)
    if v.ov_fopen(os.fsencode(path), vf) != 0:
        raise IOError('ov_fopen failed: %s' % path)
    try:
        info = v.ov_info(vf, -1)
        channels = ctypes.c_int.from_address(info + 4).value
        rate = ctypes.c_long.from_address(info + 8).value
        chunks = []
        buf = ctypes.create_string_buffer(65536)
        bs = ctypes.c_int(0)
        while True:
            n = v.ov_read(vf, buf, len(buf), 0, 2, 1, ctypes.byref(bs))
            if n == 0:
                break
            if n < 0:
                raise IOError('ov_read error %d in %s' % (n, path))
            chunks.append(buf.raw[:n])
    finally:
        v.ov_clear(vf)
    x = np.frombuffer(b''.join(chunks), dtype='<i2').astype(np.float32) / 32768.0
    if channels > 1:
        x = x[:len(x) // channels * channels].reshape(-1, channels).mean(axis=1)
    return x, rate


def read_wav(path):
    """PCM WAV (8/16/24/32-bit int) -> (float32 mono, rate)."""
    with wave.open(path, 'rb') as w:
        ch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sw == 2:
        x = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
    elif sw == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float32) / float(1 << 23)
    elif sw == 4:
        x = np.frombuffer(raw, dtype='<i4').astype(np.float32) / float(1 << 31)
    else:
        raise ValueError('unsupported sample width %d' % sw)
    if ch > 1:
        x = x[:len(x) // ch * ch].reshape(-1, ch).mean(axis=1)
    return x, rate


def read_audio(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.ogg':
        return read_ogg(path)
    if ext == '.wav':
        return read_wav(path)
    raise ValueError('need .wav or .ogg: %s' % path)


def to_32k(x, rate):
    """Polyphase resampling (scipy.signal.resample_poly, Kaiser window) to 32 kHz."""
    if rate == SAMPLE_RATE:
        return x.astype(np.float32)
    from scipy.signal import resample_poly
    fr = Fraction(SAMPLE_RATE, rate).limit_denominator(1000)
    return resample_poly(x.astype(np.float64), fr.numerator, fr.denominator).astype(np.float32)


def trim(x, db):
    """Cut leading/trailing parts whose 10 ms RMS stays below db dBFS (keeps 30 ms margins)."""
    hop = SAMPLE_RATE // 100
    n = len(x) // hop
    if n == 0:
        return x
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    on = np.nonzero(20 * np.log10(rms) > db)[0]
    if len(on) == 0:
        return x[:hop]
    a = max(0, (on[0] - 3) * hop)
    b = min(len(x), (on[-1] + 4) * hop)
    return x[a:b]


def prepare(x, rate, gain_db=0.0, peak_db=None, trim_db=None, tail_frames=1, lufs=None):
    """float input -> int16 at 32 kHz, padded to whole frames (+tail_frames of silence)."""
    y = to_32k(x, rate)
    if trim_db is not None:
        y = trim(y, trim_db)
    if lufs is not None:
        import loudness
        q = np.clip(np.round(y.astype(np.float64) * 32768.0), -32768, 32767).astype(np.int16)
        y = (loudness.normalise(q, SAMPLE_RATE, lufs)[0][0] / 32768.0).astype(np.float32)
    if peak_db is not None:
        pk = float(np.abs(y).max()) if len(y) else 0.0
        if pk > 0:
            y = y * (10 ** (peak_db / 20.0) / pk)
    if gain_db:
        y = y * (10 ** (gain_db / 20.0))
    n = int(math.ceil(len(y) / float(FRAME_SAMPLES))) + tail_frames
    out = np.zeros(max(1, n) * FRAME_SAMPLES, dtype=np.float32)
    out[:len(y)] = y
    return np.clip(np.round(out * 32768.0), -32768, 32767).astype(np.int16)


def _encoder():
    global _enc
    if _enc is None:
        if not os.path.exists(ENC_DLL):
            sys.exit('missing %s - run tools\\nlpp\\sound\\g7221\\build_enc.bat first' % ENC_DLL)
        _enc = ctypes.CDLL(ENC_DLL)
        _enc.nlpp_g7221_encode.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_char_p]
        _enc.nlpp_g7221_encode.restype = ctypes.c_int
    return _enc


def encode(pcm16):
    """int16 32 kHz mono (length a multiple of 640) -> NLPP Siren14 payload (byte-swapped words)."""
    pcm16 = np.ascontiguousarray(pcm16, dtype=np.int16)
    if len(pcm16) % FRAME_SAMPLES:
        raise ValueError('length must be a multiple of %d samples' % FRAME_SAMPLES)
    out = ctypes.create_string_buffer(len(pcm16) // FRAME_SAMPLES * FRAME_BYTES)
    n = _encoder().nlpp_g7221_encode(pcm16.ctypes.data_as(ctypes.c_void_p), len(pcm16),
                                     BIT_RATE, SAMPLE_RATE, 1, out)
    if n < 0:
        raise RuntimeError('encoder error %d' % n)
    return out.raw[:n]


def bank_paths(out_dir, name=DEFAULT_NAME):
    """Paths of a bank under a romfs-shaped output dir: SoundEx/ for the Ex (DLC) bank, Plus/Sound/ for the cartridge bank."""
    if name == 'Siren14Voice':
        sub = os.path.join(out_dir, 'Plus', 'Sound')
    elif name.endswith('Ex'):
        sub = os.path.join(out_dir, 'SoundEx')
    else:
        sub = out_dir
    idx = 'Siren14voice.bin' if name == 'Siren14Voice' else name + '.bin'
    return dict(spp=os.path.join(sub, name + '.spp'), bin=os.path.join(sub, idx),
                dpb=os.path.join(sub, name + '.dpb'))


def write_bank(out_dir, name, payloads):
    """Write <name>.spp / .bin / .dpb."""
    p = bank_paths(out_dir, name)
    os.makedirs(os.path.dirname(p['spp']), exist_ok=True)
    off = 0
    index = bytearray()
    with open(p['spp'], 'wb') as f:
        for b in payloads:
            if len(b) % FRAME_BYTES:
                raise ValueError('payload is not whole frames')
            f.write(b)
            index += struct.pack('<II', off, len(b))
            off += len(b)
    index += struct.pack('<II', off, 0)
    with open(p['bin'], 'wb') as f:
        f.write(index)
    with open(p['dpb'], 'wb') as f:
        f.write(struct.pack('<4I', *DPB_WORDS))
    return p


def read_bank(out_dir, name=DEFAULT_NAME):
    """-> (list of (offset, size), spp path, dpb words) with layout checks."""
    p = bank_paths(out_dir, name)
    d = open(p['bin'], 'rb').read()
    e = list(struct.iter_unpack('<II', d))
    if not e or e[-1][1] != 0:
        raise ValueError('missing terminator')
    size = os.path.getsize(p['spp'])
    if e[-1][0] != size:
        raise ValueError('terminator %d != spp size %d' % (e[-1][0], size))
    pos = 0
    for o, s in e[:-1]:
        if o != pos or s % FRAME_BYTES:
            raise ValueError('bad entry (%d, %d)' % (o, s))
        pos += s
    dpb = struct.unpack('<4I', open(p['dpb'], 'rb').read(16))
    return e[:-1], p['spp'], dpb


def parse_list(path):
    """clips.tsv -> [(audio path, reading or None)]."""
    base = os.path.dirname(os.path.abspath(path))
    out = []
    for line in open(path, encoding='utf-8'):
        line = line.rstrip('\r\n')
        if not line or line.startswith('#'):
            continue
        parts = line.split('\t')
        a = parts[0] if os.path.isabs(parts[0]) else os.path.join(base, parts[0])
        out.append((a, parts[1].strip() if len(parts) > 1 and parts[1].strip() else None))
    return out


_lip_model = None


def lip_codes(played, ms, reading, align=True):
    """Mouth codes for one clip."""
    global _lip_model
    import lipsync
    if _lip_model is None:
        _lip_model = lipsync.load_model() or False
    model = _lip_model or None
    if reading:
        nib = lipsync.kana_to_nibbles(reading)
        if align and model is not None:
            return lipsync.retime(nib, played, ms, model), 'kana+align'
        return nib, 'kana'
    return lipsync.audio_to_nibbles(played, ms, model=model), 'audio'


def encode_items(items, first_id, gain_db=0.0, peak_db=None, trim_db=None, verbose=True, align=True, lufs=None):
    """Encode [(path, reading)] -> (payloads, lip entries [(value, bytes)], manifest rows)."""
    import lipsync
    payloads, lips, rows = [], [], []
    for k, (path, reading) in enumerate(items):
        x, rate = read_audio(path)
        pcm = prepare(x, rate, gain_db, peak_db, trim_db, lufs=lufs)
        data = encode(pcm)
        payloads.append(data)
        value = len(data) // 3
        nib, how = lip_codes(lipsync.played_pcm(pcm), len(data) // FRAME_BYTES * 20, reading, align)
        lips.append((value, lipsync.nibbles_to_bytes(nib)))
        vid = first_id + k
        rows.append((k, vid, os.path.basename(path), len(data) // FRAME_BYTES,
                     len(data) // FRAME_BYTES * 0.02, how, lipsync.nibbles_hex(nib)))
        if verbose and (len(items) <= 30 or k % 100 == 0):
            print('%5d  0x%08x  %-28s %6.2f s  lip:%s' % (k, vid, os.path.basename(path)[:28],
                                                        rows[-1][4], how))
    return payloads, lips, rows


def _manifest(out_dir, rows):
    with open(os.path.join(out_dir, 'manifest.tsv'), 'w', encoding='utf-8') as f:
        f.write('index\tvoice_id\tsource\tframes\tseconds\tlip_from\tlip_nibbles\n')
        for r in rows:
            f.write('%d\t0x%08x\t%s\t%d\t%.2f\t%s\t%s\n' % r)


def build(out_dir, items, name=DEFAULT_NAME, gain_db=0.0, peak_db=None, trim_db=None,
          lip=True, verbose=True, align=True, lufs=None):
    """Route 1 (DLC bank): encode items [(path, reading)] into SoundEx/Siren14VoiceEx.* + SystemData/Lipsync/lipsync_jpn_ex.lip + manifest.tsv."""
    import lipsync
    payloads, lips, rows = encode_items(items, EX_ID_BASE if name.endswith('Ex') else 0,
                                        gain_db, peak_db, trim_db, verbose, align, lufs)
    p = write_bank(out_dir, name, payloads)
    if lip:
        lp = os.path.join(out_dir, 'SystemData', 'Lipsync',
                          'lipsync_jpn_ex.lip' if name.endswith('Ex') else 'lipsync_jpn.lip')
        lipsync.write_lip(lp, lips)
        p['lip'] = lp
    _manifest(out_dir, rows)
    if verbose:
        for k_, v in p.items():
            print('%-4s %s (%d bytes)' % (k_, v, os.path.getsize(v)))
    return p


def relip(out_dir, items, name=DEFAULT_NAME, align=True, verbose=True):
    """Rebuild only the lip file of an existing bank: clip k of the bank (decoded, i.e. exactly what the game plays) gets codes from items[k] = (source path, reading or None)."""
    import lipsync
    voice = lipsync.nlpp_voice()
    idx, spp, _ = read_bank(out_dir, name)
    if len(idx) != len(items):
        raise ValueError('bank has %d clips, %d items given' % (len(idx), len(items)))
    man_path = os.path.join(out_dir, 'manifest.tsv')
    man = [l.rstrip('\n').split('\t') for l in open(man_path, encoding='utf-8')][1:]
    if len(man) != len(idx):
        raise ValueError('manifest has %d rows, bank %d clips' % (len(man), len(idx)))
    for k, ((path, _), r) in enumerate(zip(items, man)):
        if os.path.basename(path) != r[2]:
            raise ValueError('clip %d: item %s != manifest %s (order changed?)' % (k, os.path.basename(path), r[2]))
    lips, rows = [], []
    with open(spp, 'rb') as f:
        for k, ((o, s), (path, reading), r) in enumerate(zip(idx, items, man)):
            f.seek(o)
            played = voice.decode(f.read(s))
            nib, how = lip_codes(played, s // FRAME_BYTES * 20, reading, align)
            lips.append((s // 3, lipsync.nibbles_to_bytes(nib)))
            rows.append((int(r[0]), int(r[1], 16), r[2], int(r[3]), float(r[4]), how, lipsync.nibbles_hex(nib)))
            if verbose and k % 250 == 0:
                print('%5d  %-28s lip:%s' % (k, r[2][:28], how))
    lp = os.path.join(out_dir, 'SystemData', 'Lipsync',
                      'lipsync_jpn_ex.lip' if name.endswith('Ex') else 'lipsync_jpn.lip')
    lipsync.write_lip(lp, lips)
    _manifest(out_dir, rows)
    if verbose:
        print('lip  %s (%d entries, %d bytes)' % (lp, len(lips), os.path.getsize(lp)))
    return lp


def append(out_dir, items, base_romfs=None, gain_db=0.0, peak_db=None, trim_db=None, verbose=True, lufs=None):
    """Route 2 (extend the cartridge bank): write full replacements of Plus/Sound/Siren14Voice.spp, Siren14voice.bin, Siren14Voice.dpb and SystemData/Lipsync/lipsync_jpn.lip = the cartridge's clips followed by the new ones (IDs 92654, 92655, ...)."""
    import lipsync
    base_romfs = base_romfs or os.path.join(local_paths.WORK, 'nlpp', 'romfs')
    src = bank_paths(base_romfs, 'Siren14Voice')
    base_idx, base_spp, base_dpb = read_bank(base_romfs, 'Siren14Voice')
    base_lip = lipsync.read_lip(os.path.join(base_romfs, 'SystemData', 'Lipsync', 'lipsync_jpn.lip'))
    if len(base_lip) != len(base_idx):
        raise ValueError('lip count %d != bank count %d' % (len(base_lip), len(base_idx)))
    payloads, lips, rows = encode_items(items, len(base_idx), gain_db, peak_db, trim_db, verbose, lufs=lufs)
    dst = bank_paths(out_dir, 'Siren14Voice')
    if os.path.abspath(dst['spp']) == os.path.abspath(base_spp):
        raise ValueError('output would overwrite the cartridge bank')
    os.makedirs(os.path.dirname(dst['spp']), exist_ok=True)
    total = os.path.getsize(base_spp)
    with open(base_spp, 'rb') as fi, open(dst['spp'], 'wb') as fo:
        while True:
            chunk = fi.read(16 << 20)
            if not chunk:
                break
            fo.write(chunk)
        index = bytearray(open(src['bin'], 'rb').read()[:-8])
        off = total
        for b in payloads:
            fo.write(b)
            index += struct.pack('<II', off, len(b))
            off += len(b)
    index += struct.pack('<II', off, 0)
    with open(dst['bin'], 'wb') as f:
        f.write(index)
    with open(dst['dpb'], 'wb') as f:
        f.write(open(src['dpb'], 'rb').read())
    lp = os.path.join(out_dir, 'SystemData', 'Lipsync', 'lipsync_jpn.lip')
    lipsync.write_lip(lp, base_lip + lips)
    _manifest(out_dir, rows)
    n = len(base_idx) + len(payloads)
    if verbose:
        print('clips %d (cartridge %d + new %d); code patch: exvoice_patch.py base %d'
              % (n, len(base_idx), len(payloads), n))
    return dict(dst, lip=lp, count=n)


def _align_snr(ref, dec, max_lag=2 * FRAME_SAMPLES):
    """Best integer lag of dec vs ref (codec delay) and the SNR in dB at that lag."""
    ref = ref.astype(np.float64)
    dec = dec.astype(np.float64)
    best = (-1e9, 0)
    for lag in range(0, max_lag + 1, 1):
        n = min(len(ref), len(dec) - lag)
        if n <= FRAME_SAMPLES:
            break
        r, d = ref[:n], dec[lag:lag + n]
        c = float(np.dot(r, d)) / (math.sqrt(float(np.dot(r, r)) * float(np.dot(d, d))) + 1e-9)
        if c > best[0]:
            best = (c, lag)
    lag = best[1]
    n = min(len(ref), len(dec) - lag)
    r, d = ref[:n], dec[lag:lag + n]
    err = r - d
    snr = 10 * math.log10((float(np.dot(r, r)) + 1e-9) / (float(np.dot(err, err)) + 1e-9))
    m = n // FRAME_SAMPLES
    rs = r[:m * FRAME_SAMPLES].reshape(m, -1)
    es = err[:m * FRAME_SAMPLES].reshape(m, -1)
    pr = (rs ** 2).sum(axis=1)
    pe = (es ** 2).sum(axis=1)
    loud = pr > 1e-3 * pr.max() if m else np.array([], bool)
    seg = float(np.mean(np.clip(10 * np.log10((pr[loud] + 1e-9) / (pe[loud] + 1e-9)), -10, 35))) if loud.any() else 0.0
    return snr, seg, lag, best[0]


def lowpass14k(x):
    """The reference band-limited to Annex C's 14 kHz (zero-phase Butterworth), so the SNR measures coding noise rather than the band the codec drops by design."""
    from scipy.signal import butter, sosfiltfilt
    sos = butter(10, 14000, btype='low', fs=SAMPLE_RATE, output='sos')
    return sosfiltfilt(sos, x.astype(np.float64))


def rms_db(x):
    x = x.astype(np.float64) / 32768.0
    return 10 * math.log10(float(np.mean(x * x)) + 1e-12)


def roundtrip(pcm16):
    """Encode int16 32 kHz audio and decode it with voice.py."""
    import lipsync
    voice = lipsync.nlpp_voice()
    data = encode(pcm16)
    dec, bad = voice.decode(data, with_errors=True)
    snr, seg, lag, corr = _align_snr(pcm16, dec)
    snr_lp, seg_lp, _, _ = _align_snr(lowpass14k(pcm16), dec)
    return dict(bytes=len(data), frames=len(data) // FRAME_BYTES, samples_in=len(pcm16),
                samples_out=len(dec), bad_frames=bad, snr=snr, segsnr=seg, lag=lag, corr=corr,
                snr14=snr_lp, segsnr14=seg_lp, rms_in=rms_db(pcm16), rms_out=rms_db(dec))


def test(n_nlpp=6, n_every=6, seed=7):
    import random
    import lipsync
    voice = lipsync.nlpp_voice()
    rnd = random.Random(seed)
    print('kind   clip                         secs  frames  in/out samples  bad  lag    corr   SNR  segSNR'
          '  SNR14 seg14  RMS dBFS')
    results = []
    ids = rnd.sample(range(len(voice.clips())), n_nlpp)
    for i in ids:
        ref = voice.pcm(i)
        if np.abs(ref).max() < 64:
            continue
        r = roundtrip(ref)
        same_len = r['frames'] == voice.clips()[i][1] // FRAME_BYTES
        results.append(('nlpp', r))
        print('nlpp   %-26s %6.2f %7d  %7d/%-7d %4d %4d  %.4f %5.1f %6.1f  %5.1f %5.1f  %6.1f%s'
              % ('clip %d' % i, r['frames'] * 0.02, r['frames'], r['samples_in'], r['samples_out'],
                 r['bad_frames'], r['lag'], r['corr'], r['snr'], r['segsnr'], r['snr14'],
                 r['segsnr14'], r['rms_in'], '' if same_len else '  (frame count differs)'))
    names = sorted(f for f in os.listdir(EVERY_VOICE) if f.endswith('.ogg'))
    for f in rnd.sample(names, min(n_every, len(names))):
        x, rate = read_ogg(os.path.join(EVERY_VOICE, f))
        pcm = prepare(x, rate)
        r = roundtrip(pcm)
        r['rate'] = rate
        r['in_secs'] = len(x) / float(rate)
        results.append(('every', r))
        print('every  %-26s %6.2f %7d  %7d/%-7d %4d %4d  %.4f %5.1f %6.1f  %5.1f %5.1f  %6.1f   (%d Hz, %.2f s in)'
              % (f[:26], r['frames'] * 0.02, r['frames'], r['samples_in'], r['samples_out'],
                 r['bad_frames'], r['lag'], r['corr'], r['snr'], r['segsnr'], r['snr14'],
                 r['segsnr14'], r['rms_in'], rate, r['in_secs']))
    bad = sum(r['bad_frames'] for _, r in results)
    lens = all(r['samples_out'] == r['samples_in'] for _, r in results)
    print('decode errors (frames failing the reference checks): %d; output length == input length: %s'
          % (bad, lens))
    for kind in ('nlpp', 'every'):
        s = [r['snr'] for k, r in results if k == kind]
        g = [r['segsnr'] for k, r in results if k == kind]
        s14 = [r['snr14'] for k, r in results if k == kind]
        lv = [r['rms_in'] for k, r in results if k == kind]
        if s:
            print('%-5s mean SNR %.1f dB (vs. 14 kHz band-limited input %.1f dB), segmental %.1f dB, '
                  'mean RMS %.1f dBFS, lags %s'
                  % (kind, np.mean(s), np.mean(s14), np.mean(g), np.mean(lv),
                     sorted(set(r['lag'] for k, r in results if k == kind))))
    return results


def info(bank_dir, name=DEFAULT_NAME):
    import lipsync
    voice = lipsync.nlpp_voice()
    e, spp, dpb = read_bank(bank_dir, name)
    print('clips %d, spp %d bytes, dpb %r' % (len(e), os.path.getsize(spp), dpb))
    bad = 0
    with open(spp, 'rb') as f:
        for o, s in e:
            f.seek(o)
            _, b = voice.decode(f.read(s), with_errors=True)
            bad += b
    print('frames failing the decoder checks: %d' % bad)


def lufs_arg(v):
    if v == 'nlpp':
        import loudness
        return loudness.BANK_TARGET_LUFS
    return float(v)


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return
    cmd = argv[0]
    if cmd == 'build':
        if len(argv) < 2:
            sys.exit('build OUT_DIR [options] inputs...')
        out = argv[1]
        opts = dict(name=DEFAULT_NAME, gain_db=0.0, peak_db=None, trim_db=None, lip=True, lufs=None)
        items = []
        a = argv[2:]
        k = 0
        while k < len(a):
            t = a[k]
            if t == '--name':
                opts['name'] = a[k + 1]; k += 2
            elif t == '--gain-db':
                opts['gain_db'] = float(a[k + 1]); k += 2
            elif t == '--peak-db':
                opts['peak_db'] = float(a[k + 1]); k += 2
            elif t == '--trim-db':
                opts['trim_db'] = float(a[k + 1]); k += 2
            elif t == '--lufs':
                opts['lufs'] = lufs_arg(a[k + 1]); k += 2
            elif t == '--no-lip':
                opts['lip'] = False; k += 1
            elif t == '--list':
                items += parse_list(a[k + 1]); k += 2
            else:
                items.append((t, None)); k += 1
        if not items:
            sys.exit('no inputs')
        build(out, items, **opts)
    elif cmd == 'append':
        if len(argv) < 2:
            sys.exit('append OUT_DIR [--base ROMFS] [options] inputs...')
        out = argv[1]
        opts = dict(gain_db=0.0, peak_db=None, trim_db=None, base_romfs=None, lufs=None)
        items = []
        a = argv[2:]
        k = 0
        while k < len(a):
            t = a[k]
            if t == '--base':
                opts['base_romfs'] = a[k + 1]; k += 2
            elif t == '--gain-db':
                opts['gain_db'] = float(a[k + 1]); k += 2
            elif t == '--peak-db':
                opts['peak_db'] = float(a[k + 1]); k += 2
            elif t == '--trim-db':
                opts['trim_db'] = float(a[k + 1]); k += 2
            elif t == '--lufs':
                opts['lufs'] = lufs_arg(a[k + 1]); k += 2
            elif t == '--list':
                items += parse_list(a[k + 1]); k += 2
            else:
                items.append((t, None)); k += 1
        if not items:
            sys.exit('no inputs')
        append(out, items, **opts)
    elif cmd == 'test':
        test(int(argv[1]) if len(argv) > 1 else 6, int(argv[2]) if len(argv) > 2 else 6)
    elif cmd == 'info':
        info(argv[1], argv[2] if len(argv) > 2 else DEFAULT_NAME)
    else:
        sys.exit('unknown command %r (build, append, test, info)' % cmd)


if __name__ == '__main__':
    main(sys.argv[1:])
