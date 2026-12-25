# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ lip sync files (SystemData/Lipsync/lipsync_jpn[_ex].lip)."""
import os
import random
import re
import struct
import sys

import numpy as np

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
LIP_BASE = os.path.join(local_paths.WORK, 'nlpp', 'romfs', 'SystemData', 'Lipsync', 'lipsync_jpn.lip')
LIP_EX = os.path.join(local_paths.WORK, 'nlpp', 'romfs', 'SystemData', 'Lipsync', 'lipsync_jpn_ex.lip')
MODEL = os.path.join(local_paths.WORK, 'nlpp', 'dlc', 'lipsync_model.npz')
SCRIPTS = os.path.join(local_paths.WORK, 'nlpp', 'scripts', 'script')

SAMPLE_RATE = 32000
MAX_BYTES = 255

SHAPE = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 0, 7: None, 8: 3, 9: 3, 10: 3, 11: 3, 12: 0, 13: 2}
SHAPE_NAMES = ['closed', 'a', 'i', 'u', 'e', 'o']


def nlpp_voice():
    """tools/nlpp/sound/voice.py as a module, loaded by path: tools/ has its own voice.py, which wins when a caller (every_coverage via nlpscript) has put tools/ first on sys.path."""
    m = sys.modules.get('nlpp_voice')
    if m is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location('nlpp_voice', os.path.join(HERE, 'voice.py'))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.modules['nlpp_voice'] = m
    return m


def read_lip(path=LIP_BASE):
    """-> list of (value, data bytes) per clip."""
    d = open(path, 'rb').read()
    if d[:8] != b'LIPSYNC\0':
        raise ValueError('not a LIPSYNC file')
    size, n = struct.unpack_from('>II', d, 8)
    if size != len(d):
        raise ValueError('size field %d != file size %d' % (size, len(d)))
    e = [struct.unpack_from('>II', d, 16 + 8 * i) for i in range(n + 1)]
    if e[-1] != (len(d), 0):
        raise ValueError('bad terminator %r' % (e[-1],))
    return [(e[i][1], d[e[i][0]:e[i + 1][0]]) for i in range(n)]


def write_lip(path, entries):
    """entries: list of (value, data bytes)."""
    n = len(entries)
    head = 16 + 8 * (n + 1)
    body = b''.join(b for _, b in entries)
    size = head + len(body)
    out = bytearray(b'LIPSYNC\0' + struct.pack('>II', size, n))
    off = head
    for v, b in entries:
        out += struct.pack('>II', off, v)
        off += len(b)
    out += struct.pack('>II', size, 0)
    out += body
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(out)
    return size


def bytes_to_nibbles(b):
    """Codes as the game counts them: 2 per byte, last dropped if the last byte is 0."""
    b = b[:256]
    nib = []
    for x in b:
        nib += [x >> 4, x & 15]
    if b and b[-1] == 0:
        nib = nib[:-1]
    return nib


def nibbles_to_bytes(nib):
    nib = [v for v in nib][:2 * MAX_BYTES - 2]
    while nib and nib[-1] == 0:
        nib.pop()
    nib.append(0)
    if len(nib) % 2:
        nib.append(0)
    return bytes((nib[i] << 4) | nib[i + 1] for i in range(0, len(nib), 2))


def nibbles_hex(nib):
    return ''.join('%x' % v for v in nib)


def value_to_ms(value):
    return value * 240 // 184


def timeline(nib, ms):
    """Mouth shape events [(t_ms, shape)] exactly as the game schedules them."""
    keys = sum(1 for v in nib if v <= 7)
    k_valid = sum(1 for v in nib if 1 <= v <= 7)
    if k_valid == 0:
        return [(0.0, 0)]
    out = []
    ip = 0
    shape = 0
    holds = 0
    for n, v in enumerate(nib):
        adj = 0
        if n > 0 and nib[n - 1] > 7:
            adj = 2
        if v > 7:
            adj = -2
        t = ms * (10 * ip + adj) / (10.0 * k_valid)
        if v == 7:
            if holds < 2:
                holds += 1
                s = shape
            else:
                s = 0
        else:
            holds = 0
            s = SHAPE.get(v, shape)
        shape = s
        out.append((max(0.0, t), s))
        if v <= 7:
            ip += 1
    del keys
    return out


def shape_track(nib, ms, step=20):
    """Shape per step-ms tick (for comparisons)."""
    ev = timeline(nib, ms)
    n = max(1, int(ms // step))
    track = np.zeros(n, dtype=np.int8)
    j = 0
    cur = 0
    for k in range(n):
        t = k * step
        while j < len(ev) and ev[j][0] <= t:
            cur = ev[j][1]
            j += 1
        track[k] = cur
    return track


_ROWS = [('あいうえお', None), ('かきくけこ', 8), ('がぎぐげご', 8), ('さしすせそ', 8), ('ざじずぜぞ', 8),
         ('たちつてと', 9), ('だぢづでど', 9), ('なにぬねの', 9), ('はひふへほ', None), ('ばびぶべぼ', 12),
         ('ぱぴぷぺぽ', 12), ('まみむめも', 12), ('らりるれろ', 8), ('ぁぃぅぇぉ', None)]
KANA = {}
for _row, _cons in _ROWS:
    for _k, _c in enumerate(_row):
        KANA[_c] = (_cons, _k + 1)
KANA.update({'や': (8, 1), 'ゆ': (8, 3), 'よ': (8, 5), 'ゃ': (8, 1), 'ゅ': (8, 3), 'ょ': (8, 5),
             'わ': (10, 1), 'ゎ': (10, 1), 'を': (None, 5), 'ゐ': (10, 2), 'ゑ': (10, 4),
             'ふ': (11, 3), 'ゔ': (11, 3)})
SMALL_Y = {'ゃ': 1, 'ゅ': 3, 'ょ': 5}
SMALL_V = {'ぁ': 1, 'ぃ': 2, 'ぅ': 3, 'ぇ': 4, 'ぉ': 5}
PAUSE2 = set('、，,')
PAUSE4 = set('。．')
PAUSE_Q = set('！？!?')
PAUSE_DOTS = set('…‥')
LONG = set('ー－〜～')


def _hira(s):
    return ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in s)


def kana_to_nibbles(text, strict=False):
    """Hiragana/katakana reading -> codes, following the cartridge's conventions."""
    s = _hira(text.replace('　', '').replace(' ', ''))
    out = []
    pending = 0
    last_vowel = None
    i = 0
    while i < len(s):
        c = s[i]
        if c in PAUSE2 or c in PAUSE4 or c in PAUSE_Q or c in PAUSE_DOTS or c == '・':
            if c in PAUSE_DOTS:
                run = 1
                while i + 1 < len(s) and s[i + 1] in PAUSE_DOTS:
                    i += 1
                    run += 1
                pending += 2 * max(1, run // 2)
            elif c == '・':
                pending += 1
            else:
                pending += 4 if c in PAUSE4 else 2
            i += 1
            continue
        if c in KANA or c in 'んっ' or c in LONG:
            if pending:
                out += [[7]] * pending
            pending = 0
        if c == 'ん':
            out.append([6])
            last_vowel = None
        elif c == 'っ':
            out.append([7])
        elif c in LONG:
            out.append([last_vowel] if last_vowel else [7])
        elif c in SMALL_V and out and out[-1][-1] in (1, 2, 3, 4, 5):
            v = SMALL_V[c]
            prev = out[-1]
            if v == prev[-1]:
                out.append([v])
            elif prev == [3]:
                out[-1] = [10, v]
            elif prev[-1] == 3 or s[i - 1] in 'てでしじちぢ':
                prev[-1] = v
            else:
                out.append([v])
            last_vowel = v
        elif c in KANA:
            cons, v = KANA[c]
            if i + 1 < len(s) and s[i + 1] in SMALL_Y and c not in SMALL_Y:
                v = SMALL_Y[s[i + 1]]
                if cons != 12:
                    cons = 13
                i += 1
            elif i + 1 < len(s) and s[i + 1] == 'ぇ' and c in 'しじち':
                v = 4
                cons = 13
                i += 1
            elif i + 1 < len(s) and s[i + 1] == 'ぃ' and c in 'てで':
                v = 2
                cons = 13
                i += 1
            elif c in 'しじ' and last_vowel == 2:
                cons = None
            out.append([cons, v] if cons is not None else [v])
            last_vowel = v
        elif strict:
            raise ValueError('not kana: %r' % c)
        i += 1
    if out and out[-1] == [7] and s.rstrip('、，,・。．！？!?…‥').endswith('っ'):
        out.pop()
    nib = [x for g in out for x in g]
    return nib


_mel_cache = {}


def _mel_fb(n_fft=1024, n_mel=24, fmin=100.0, fmax=7000.0, sr=SAMPLE_RATE):
    key = (n_fft, n_mel, fmin, fmax)
    if key not in _mel_cache:
        def hz2mel(f):
            return 2595.0 * np.log10(1.0 + f / 700.0)

        def mel2hz(m):
            return 700.0 * (10 ** (m / 2595.0) - 1.0)
        pts = mel2hz(np.linspace(hz2mel(fmin), hz2mel(fmax), n_mel + 2))
        bins = np.fft.rfftfreq(n_fft, 1.0 / sr)
        fb = np.zeros((n_mel, len(bins)))
        for m in range(n_mel):
            lo, c, hi = pts[m], pts[m + 1], pts[m + 2]
            fb[m] = np.clip(np.minimum((bins - lo) / (c - lo), (hi - bins) / (hi - c)), 0, None)
        _mel_cache[key] = fb
    return _mel_cache[key]


def frames(pcm, hop=320, n_fft=1024):
    """Per 10 ms: log energy (dB), log-mel vector, high-band share (>3 kHz)."""
    x = pcm.astype(np.float64) / 32768.0
    n = max(1, len(x) // hop)
    pad = np.concatenate([np.zeros(n_fft // 2), x, np.zeros(n_fft)])
    win = np.hanning(n_fft)
    idx = np.arange(n)[:, None] * hop + np.arange(n_fft)[None, :]
    spec = np.abs(np.fft.rfft(pad[idx] * win, axis=1)) ** 2
    fb = _mel_fb(n_fft)
    mel = np.log10(spec @ fb.T + 1e-10)
    bins = np.fft.rfftfreq(n_fft, 1.0 / SAMPLE_RATE)
    tot = spec[:, (bins > 80) & (bins < 8000)].sum(axis=1) + 1e-12
    hi = spec[:, (bins > 3000) & (bins < 8000)].sum(axis=1) / tot
    edb = 10 * np.log10(tot)
    return edb, mel, hi


CLASSES = [0, 1, 2, 3, 4, 5, 6]


def frame_features(pcm):
    """Per 10 ms frame: features (log-mel minus the clip's voiced mean, plus relative energy), energy in dB, voiced mask, high-band share."""
    edb, mel, hi = frames(pcm)
    peak = edb.max() if len(edb) else -100.0
    voiced = edb > max(peak - 35.0, -75.0)
    vm = mel[voiced].mean(axis=0) if voiced.any() else mel.mean(axis=0)
    rel = ((edb - peak) / 10.0)[:, None]
    return np.hstack([mel - vm, rel]), edb, voiced, hi


def key_class(code):
    return code if 1 <= code <= 6 else 0


def load_model(path=MODEL):
    if not os.path.exists(path):
        return None
    z = np.load(path)
    return dict(W=z['W'], b=z['b'], classes=[int(c) for c in z['classes']], logprior=z['logprior'])


def frame_logpost(model, F):
    """Log posteriors (n_frames x n_classes) from the LDA model."""
    s = F @ model['W'].T + model['b']
    s -= s.max(axis=1, keepdims=True)
    return s - np.log(np.exp(s).sum(axis=1, keepdims=True))


def frame_loglik(model, F):
    """Scaled log likelihoods (posteriors divided by the class priors) - used for alignment so that the most frequent class does not swallow its neighbours."""
    return frame_logpost(model, F) - model['logprior']


def _heuristic_vowel(f):
    """Fallback without a trained model: crude vowel guess from the normalised log-mel shape (low bands ~ F1, upper-middle bands ~ F2)."""
    n = len(f) - 1
    low = f[:n // 4].mean()
    mid = f[n // 4:n // 2].mean()
    high = f[n // 2:3 * n // 4].mean()
    if high - low > 0.25:
        return 2
    if mid - low > 0.15:
        return 4
    if low - mid > 0.25:
        return 3 if high < mid else 5
    return 1


def audio_to_nibbles(pcm, ms=None, model='auto', return_debug=False):
    """Plausible mouth codes for a voice clip from its audio (int16, 32 kHz)."""
    if model == 'auto':
        model = load_model()
    if ms is None:
        ms = int(len(pcm) * 1000 // SAMPLE_RATE)
    F, edb, voiced, hi = frame_features(pcm)
    n_frames = len(edb)
    if not voiced.any():
        return ([6], {}) if return_debug else [6]
    thr = max(edb.max() - 35.0, -75.0)
    k = np.hanning(9)
    env = np.convolve(np.where(voiced, edb, thr), k / k.sum(), mode='same')
    peaks = [i for i in range(1, n_frames - 1)
             if env[i] >= env[i - 1] and env[i] > env[i + 1] and voiced[i]]
    sel = []
    for p in sorted(peaks, key=lambda i: -env[i]):
        if all(abs(p - q) >= 8 for q in sel):
            lo = env[max(0, p - 12):p + 13].min()
            if env[p] - lo >= 3.0 or not sel:
                sel.append(p)
    voiced_ms = voiced.sum() * 10.0
    slot = min(200.0, max(110.0, voiced_ms / max(1, len(sel))))
    n_slots = max(1, int(round(ms / slot)))
    while n_slots * 1.6 > 2 * MAX_BYTES:
        n_slots -= 1
    lp = frame_logpost(model, F) if model is not None else None
    nib = []
    silent_run = 0
    prev_voiced = False
    n_frames = min(n_frames, int(round(ms / 10.0)))
    for j in range(n_slots):
        a = int(j * n_frames / n_slots)
        b = max(a + 1, int((j + 1) * n_frames / n_slots))
        if voiced[a:b].mean() < 0.4:
            silent_run += 1
            nib.append(7 if (prev_voiced and silent_run <= 2) else 6)
            if silent_run > 2:
                prev_voiced = False
            continue
        ca = a + (b - a) // 4
        cb = max(ca + 1, a + 3 * (b - a) // 4)
        if lp is not None:
            sc = lp[ca:cb].mean(axis=0)
            order = np.argsort(-sc)
            v = next(model['classes'][o] for o in order if model['classes'][o] != 0)
        else:
            v = _heuristic_vowel(F[ca:cb].mean(axis=0))
        c0 = max(0, a - 2)
        c1 = min(n_frames, a + max(2, (b - a) // 3))
        dip = edb[(a + b) // 2] - edb[c0:c1].min()
        if dip > 6.0 and v != 6:
            bright = hi[c0:c1].max() > 0.35
            nib.append(12 if (dip > 15.0 and not bright) else (8 if bright else 9))
        nib.append(v)
        silent_run = 0
        prev_voiced = True
    if return_debug:
        return nib, dict(slot_ms=round(slot, 1), slots=n_slots, peaks=len(sel), voiced_ms=voiced_ms)
    return nib


CODEC_DELAY = 640
FRAME_MS = 10.0
SLOT_MS = 90.0
MIN_PAUSE_MS = 80.0
LEAD_MS = 0.0


def played_pcm(pcm):
    """What the game plays for an encoded input clip: the codec delays it by one frame."""
    return np.concatenate([np.zeros(CODEC_DELAY, dtype=pcm.dtype), pcm[:len(pcm) - CODEC_DELAY]])


def key_groups(nib):
    """Codes -> mora groups [(consonant code or None, key)] for keys 1..7 (0 codes dropped)."""
    out = []
    cons = None
    for v in nib:
        if v > 7:
            cons = v
        elif v >= 1:
            out.append((cons, v))
            cons = None
    return out


def align_groups(pcm, groups, model, min_frames=3, F=None):
    """Forced alignment of mora groups to the audio (Viterbi over the frame classifier's scaled likelihoods)."""
    if F is None:
        F = frame_features(pcm)[0]
    n = F.shape[0]
    speech = [g for g, (_, k) in enumerate(groups) if 1 <= k <= 6]
    if not speech or n < len(speech) + 2:
        return None
    if len(speech) * min_frames > 0.9 * n:
        min_frames = 1
    units = [(0, 1, True, None)]
    for g in speech:
        units.append((key_class(groups[g][1]), min_frames, False, g))
        units.append((0, 1, True, None))
    cls, unit_of, last = [], [], []
    for u, (c, m, _, _) in enumerate(units):
        for j in range(m):
            cls.append(c)
            unit_of.append(u)
            last.append(j == m - 1)
    S = len(cls)
    cls = np.array(cls)
    unit_of = np.array(unit_of)
    last = np.array(last)
    first_sub = np.r_[True, unit_of[1:] != unit_of[:-1]]
    base = np.nonzero(first_sub)[0]
    skip_src = np.full(S, -1)
    for u in range(2, len(units)):
        if units[u - 1][2]:
            skip_src[base[u]] = base[u - 1] - 1
    E = frame_loglik(model, F)[:, cls]
    NEG = -1e18
    score = np.full(S, NEG)
    score[base[0]] = E[0, base[0]]
    score[base[1]] = E[0, base[1]]
    bp = np.zeros((n, S), dtype=np.int8)
    has_skip = skip_src >= 0
    for t in range(1, n):
        stay = np.where(last, score, NEG)
        adv = np.concatenate([[NEG], score[:-1]])
        skp = np.where(has_skip, score[skip_src], NEG)
        best = stay
        ch = np.zeros(S, dtype=np.int8)
        m = adv > best
        best = np.where(m, adv, best)
        ch[m] = 1
        m = skp > best
        best = np.where(m, skp, best)
        ch[m] = 2
        bp[t] = ch
        score = best + E[t]
    end_a = S - 1
    end_b = base[-1] - 1
    s = end_a if score[end_a] >= score[end_b] else end_b
    total = score[s]
    path = np.zeros(n, dtype=np.int32)
    for t in range(n - 1, -1, -1):
        path[t] = s
        c = bp[t, s]
        if c == 1:
            s -= 1
        elif c == 2:
            s = skip_src[s]
    up = unit_of[path]
    start = [None] * len(groups)
    end = [None] * len(groups)
    for u, (_, _, opt, g) in enumerate(units):
        if g is None:
            continue
        fr = np.nonzero(up == u)[0]
        start[g] = int(fr[0])
        end[g] = int(fr[-1]) + 1
    return dict(start=start, end=end, unit=up, sil=(up % 2 == 0), score=float(total) / n, n=n)


def _place(targets, K, cons, d):
    n = len(targets)
    slots = np.arange(K)
    cost = None
    back = []
    for g in range(n):
        shown = (slots + (0.2 if cons[g] else 0.0)) * d
        c = np.abs(shown - targets[g])
        if g == 0:
            tot = c
        else:
            pm = np.minimum.accumulate(cost)
            new_min = cost < np.concatenate([[np.inf], pm[:-1]])
            arg = np.maximum.accumulate(np.where(new_min, slots, 0))
            prev = np.concatenate([[np.inf], pm[:-1]])
            back.append(np.concatenate([[0], arg[:-1]]))
            tot = c + prev
        tot[:g] = np.inf
        if n - 1 - g > 0:
            tot[K - (n - 1 - g):] = np.inf
        cost = tot
    s = int(np.argmin(cost))
    out = [s]
    for g in range(n - 1, 0, -1):
        s = int(back[g - 1][s])
        out.append(s)
    return out[::-1]


def retime(nib, pcm, ms, model='auto', slot_ms=None, lead_ms=None, return_info=False):
    """Re-time a code string to the audio it belongs to (pcm = int16 32 kHz as the game plays it, i.e. decoded or played_pcm(input))."""
    if model == 'auto':
        model = load_model()
    slot_ms = slot_ms or SLOT_MS
    lead_ms = LEAD_MS if lead_ms is None else lead_ms
    groups = key_groups(nib)
    if model is None or not groups:
        return (nib, None) if return_info else nib
    al = align_groups(pcm, groups, model)
    if al is None:
        return (nib, None) if return_info else nib
    sp = [g for g, (_, k) in enumerate(groups) if 1 <= k <= 6]
    cons = [groups[g][0] for g in sp]
    n_cons = sum(1 for c in cons if c is not None)
    budget = 2 * MAX_BYTES - 2 - n_cons
    K = min(max(len(sp), int(round(ms / slot_ms))), budget)
    if K < len(sp):
        return (nib, None) if return_info else nib
    d = ms / float(K)
    targets = np.array([al['start'][g] * FRAME_MS - lead_ms for g in sp])
    slots = _place(targets, K, cons, d)
    sil = al['sil'].copy()
    n = len(sil)
    t = 0
    while t < n:
        if sil[t]:
            u = t
            while u < n and sil[u]:
                u += 1
            if (u - t) * FRAME_MS < MIN_PAUSE_MS and t > 0 and u < n:
                sil[t:u] = False
            t = u
        else:
            t += 1
    out = []
    owner = {s: i for i, s in enumerate(slots)}
    cur = None
    pause = 0
    for j in range(K):
        if j in owner:
            i = owner[j]
            c, k = groups[sp[i]]
            if c is not None:
                out.append(c)
            out.append(k)
            cur = k
            pause = 0
            continue
        f = min(n - 1, int((j + 0.5) * d / FRAME_MS))
        if sil[f] or cur is None:
            out.append(7 if pause == 0 else 6)
            pause += 1
        else:
            out.append(cur)
    if return_info:
        shown = [(s + (0.2 if c else 0.0)) * d for s, c in zip(slots, cons)]
        return out, dict(slots=slots, K=K, slot_ms=d, targets=targets, shown=shown, align=al, groups=sp)
    return out


def shown_times(nib, ms):
    """Time (ms) at which each speech key (1..6) of a code string shows its vowel shape."""
    k_valid = sum(1 for v in nib if 1 <= v <= 7)
    if not k_valid:
        return []
    d = ms / float(k_valid)
    out = []
    ip = 0
    for n, v in enumerate(nib):
        if v <= 7:
            if 1 <= v <= 6:
                out.append((ip + (0.2 if n > 0 and nib[n - 1] > 7 else 0.0)) * d)
            ip += 1
    return out


_DIG = 'ぜろ いち に さん よん ご ろく なな はち きゅう'.split()
_MONTH = {4: 'し', 7: 'しち', 9: 'く'}
_DAY = {1: 'ついたち', 2: 'ふつか', 3: 'みっか', 4: 'よっか', 5: 'いつか', 6: 'むいか', 7: 'なのか',
        8: 'ようか', 9: 'ここのか', 10: 'とおか', 14: 'じゅうよっか', 20: 'はつか', 24: 'にじゅうよっか'}
_HOUR = {4: 'よ', 7: 'しち', 9: 'く'}
_PEOPLE = {1: 'ひとり', 2: 'ふたり'}
_TSU = {1: 'ひとつ', 2: 'ふたつ', 3: 'みっつ', 4: 'よっつ', 5: 'いつつ', 6: 'むっつ', 7: 'ななつ',
        8: 'やっつ', 9: 'ここのつ'}
_MINUTE = {1: 'いっぷん', 2: 'にふん', 3: 'さんぷん', 4: 'よんぷん', 5: 'ごふん', 6: 'ろっぷん',
           7: 'ななふん', 8: 'はっぷん', 9: 'きゅうふん'}


def number_kana(n):
    """Plain Japanese reading of 0 <= n < 100 000 000 in hiragana."""
    if n == 0:
        return 'ぜろ'
    out = ''
    man, n = divmod(n, 10000)
    if man:
        out += number_kana(man) + 'まん'
    th, n = divmod(n, 1000)
    if th:
        out += {1: 'せん', 3: 'さんぜん', 8: 'はっせん'}.get(th, _DIG[th] + 'せん')
    h, n = divmod(n, 100)
    if h:
        out += {1: 'ひゃく', 3: 'さんびゃく', 6: 'ろっぴゃく', 8: 'はっぴゃく'}.get(h, _DIG[h] + 'ひゃく')
    t, n = divmod(n, 10)
    if t:
        out += 'じゅう' if t == 1 else _DIG[t] + 'じゅう'
    if n:
        out += _DIG[n]
    return out


_NUM_RE = re.compile(r'([0-9０-９]+)(月|がつ|ガツ|日|にち|ニチ|時|じ|ジ|人|にん|ニン|つ|ツ|分|ふん|フン)?')


def read_numbers(text):
    """Replace digit runs (ASCII or full-width) with their kana reading, using the counter that follows when it changes the reading (1月 いちがつ, 1日 ついたち, 4時 よじ, 2人 ふたり, 5つ いつつ, 3分 さんぷん)."""
    def special_units(n, table):
        tens = number_kana(n - n % 10) if n >= 10 else ''
        return tens + table.get(n % 10, _DIG[n % 10] if n % 10 else '')

    def rep(m):
        n = int(m.group(1).translate(str.maketrans('０１２３４５６７８９', '0123456789')))
        c = m.group(2) or ''
        if c in ('月', 'がつ', 'ガツ'):
            return special_units(n, _MONTH) + 'がつ'
        if c in ('日', 'にち', 'ニチ'):
            return _DAY.get(n, number_kana(n) + 'にち')
        if c in ('時', 'じ', 'ジ'):
            return (special_units(n, _HOUR) if n else 'れい') + 'じ'
        if c in ('人', 'にん', 'ニン'):
            return _PEOPLE.get(n, number_kana(n) + 'にん')
        if c in ('つ', 'ツ'):
            return _TSU.get(n, number_kana(n) + 'つ')
        if c in ('分', 'ふん', 'フン'):
            if n % 10 == 0:
                r = number_kana(n)
                return (r[:-1] + 'っぷん') if r.endswith('じゅう') else r + 'ふん'
            return special_units(n, _MINUTE)
        return number_kana(n) + c
    return _NUM_RE.sub(rep, text)


def _weak_labels(nib):
    """Key codes (0..7) of an entry, in order (consonant codes dropped)."""
    keys = [v for v in nib if v <= 7]
    while keys and keys[-1] == 0:
        keys.pop()
    return keys


def _clip_data(i, entries):
    voice = nlpp_voice()
    pcm = voice.pcm(i)
    value, data = entries[i]
    return pcm, value_to_ms(value), bytes_to_nibbles(data)


def _uniform_labels(keys, n_frames, voiced):
    """Frame labels from the game's even spread of the keys (centre half of each slot only)."""
    y = np.full(n_frames, -1, dtype=np.int16)
    K = len(keys)
    for j, k in enumerate(keys):
        a = int((j + 0.25) * n_frames / K)
        b = max(a + 1, int((j + 0.75) * n_frames / K))
        y[a:b] = key_class(k)
    y[~voiced] = 0
    return y


def _viterbi_labels(lp, keys):
    """Align the key sequence (with optional silence at both ends) to the frames: monotonic, each state stays or advances by one per frame."""
    cls = [0] + [key_class(k) for k in keys] + [0]
    S = len(cls)
    n = lp.shape[0]
    if n < S:
        return None
    E = lp[:, cls]
    NEG = -1e18
    score = np.full(S, NEG)
    score[0] = E[0, 0]
    score[1] = E[0, 1]
    back = np.zeros((n, S), dtype=bool)
    for t in range(1, n):
        adv = np.concatenate([[NEG], score[:-1]])
        back[t] = adv > score
        score = np.maximum(score, adv) + E[t]
    s = S - 1 if score[S - 1] >= score[S - 2] else S - 2
    y = np.zeros(n, dtype=np.int16)
    for t in range(n - 1, -1, -1):
        y[t] = cls[s]
        if t > 0 and back[t, s]:
            s -= 1
    return y


def _fit_lda(X, Y, classes, reg=1e-3):
    mu = np.array([X[Y == c].mean(axis=0) for c in classes])
    Xc = X - mu[np.searchsorted(classes, Y)]
    S = Xc.T @ Xc / len(X)
    S += reg * np.trace(S) / S.shape[0] * np.eye(S.shape[0])
    Si = np.linalg.inv(S)
    pri = np.array([(Y == c).mean() for c in classes])
    W = mu @ Si
    b = -0.5 * np.sum(W * mu, axis=1) + np.log(pri)
    return W.astype(np.float32).astype(np.float64), b.astype(np.float32).astype(np.float64)


def save_model(path, **arrays):
    """np.savez with a fixed time stamp on the zip entries: the same arrays give the same bytes."""
    import io
    import zipfile
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        for k, a in arrays.items():
            buf = io.BytesIO()
            np.lib.format.write_array(buf, np.asanyarray(a), allow_pickle=False)
            z.writestr(zipfile.ZipInfo(k + ".npy", date_time=(1980, 1, 1, 0, 0, 0)), buf.getvalue())


def train(n=3000, seed=1, out=MODEL, iters=3, n_test=300):
    """Fit the frame classifier (LDA over 7 classes: silence, a i u e o, ん) on cartridge clips."""
    voice = nlpp_voice()
    entries = read_lip(LIP_BASE)
    rnd = random.Random(seed)
    ids = rnd.sample(range(len(voice.clips())), n + n_test)
    data = []
    for c, i in enumerate(ids):
        pcm, ms, nib = _clip_data(i, entries)
        keys = _weak_labels(nib)
        if len(keys) < 3 or np.abs(pcm).max() < 256:
            continue
        F, edb, voiced, _ = frame_features(pcm)
        data.append((F.astype(np.float32), keys, voiced, c >= n))
        if c % 500 == 0:
            print('  features: %d/%d clips' % (c, n + n_test))
    tr = [d for d in data if not d[3]]
    te = [d for d in data if d[3]]
    classes = np.array(CLASSES)

    def fit(labels):
        X = np.vstack([d[0][lab >= 0] for d, lab in zip(tr, labels)])
        Y = np.concatenate([lab[lab >= 0] for lab in labels])
        if len(X) > 400000:
            sel = np.random.RandomState(seed).choice(len(X), 400000, replace=False)
            X, Y = X[sel], Y[sel]
        W, b = _fit_lda(X.astype(np.float64), Y, classes)
        pri = np.array([(Y == c).mean() for c in classes])
        return dict(W=W, b=b, classes=list(CLASSES), logprior=np.log(pri + 1e-9))

    def test_acc(model, label):
        ok = tot = 0
        conf = np.zeros((7, 7), dtype=int)
        prior = np.zeros(7)
        for F, keys, voiced, _ in te:
            lp = frame_logpost(model, F)
            y = _viterbi_labels(frame_loglik(model, F), keys)
            if y is None:
                continue
            pred = np.argmax(lp[:, 1:], axis=1) + 1
            m = (y >= 1) & voiced
            ok += int((pred[m] == y[m]).sum())
            tot += int(m.sum())
            np.add.at(conf, (y[m], pred[m]), 1)
            np.add.at(prior, y[m], 1)
        p = prior[1:] / prior[1:].sum()
        print('  [%s] held-out speech frames %d: accuracy %.3f (chance: majority %.3f, prior-matched %.3f)'
              % (label, tot, ok / float(max(1, tot)), p.max(), float((p ** 2).sum())))
        return conf

    labels = [_uniform_labels(keys, len(F), voiced) for F, keys, voiced, _ in tr]
    model = fit(labels)
    test_acc(model, 'even spread')
    for it in range(iters):
        labels = []
        for F, keys, voiced, _ in tr:
            y = _viterbi_labels(frame_loglik(model, F), keys)
            labels.append(y if y is not None else np.full(len(F), -1, dtype=np.int16))
        model = fit(labels)
        conf = test_acc(model, 'alignment %d' % (it + 1))
    print('  confusion on held-out speech frames (rows = aligned label a i u e o N, cols = predicted):')
    print(conf[1:, 1:])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    save_model(out, W=model['W'], b=model['b'], classes=np.array(CLASSES), logprior=model['logprior'])
    print('wrote', out)
    return model

def _edit(a, b):
    """Levenshtein distance between two code sequences."""
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        prev = cur
    return prev[-1]


def evaluate(n=300, seed=99):
    """Generated (audio) entries vs."""
    voice = nlpp_voice()
    entries = read_lip(LIP_BASE)
    model = load_model()
    rnd = random.Random(seed)
    ids = rnd.sample(range(len(voice.clips())), n)
    kinds = ('gen', 'env_a', 'const_a', 'other')
    tot = 0
    agree = dict((k, 0) for k in kinds)
    agree_oc = dict((k, 0) for k in kinds)
    err = dict(gen=0, env_a=0, other=0)
    ref_len = 0
    keys_ratio = []
    prev = None
    for i in ids:
        pcm, ms, nib = _clip_data(i, entries)
        if len(_weak_labels(nib)) < 3 or np.abs(pcm).max() < 256:
            continue
        g = audio_to_nibbles(pcm, ms, model=model)
        ga = [1 if 2 <= v <= 5 else v for v in g]
        truth = shape_track(nib, ms)
        tracks = dict(gen=shape_track(g, ms), env_a=shape_track(ga, ms), const_a=np.ones_like(truth),
                      other=shape_track(prev, ms) if prev is not None else np.ones_like(truth))
        m = len(truth)
        tot += m
        for k in kinds:
            tr = tracks[k][:m]
            agree[k] += int((tr == truth).sum())
            agree_oc[k] += int(((tr > 0) == (truth > 0)).sum())
        tv = [v for v in nib if 1 <= v <= 6]
        for k, seq in (('gen', g), ('env_a', ga), ('other', prev or [])):
            err[k] += _edit([v for v in seq if 1 <= v <= 6], tv)
        ref_len += len(tv)
        keys_ratio.append(sum(1 for v in g if v <= 7) / float(len(_weak_labels(nib))))
        prev = nib
    print('ticks %d over %d clips (model: %s)' % (tot, len(keys_ratio), 'trained' if model else 'heuristic'))
    for k in kinds:
        print('  %-8s shape agreement %.3f   open/closed agreement %.3f%s'
              % (k, agree[k] / float(tot), agree_oc[k] / float(tot),
                 ('   vowel-sequence error %.3f' % (err[k] / float(ref_len))) if k in err else ''))
    print('  generated keys / cartridge keys: median %.2f (p10 %.2f, p90 %.2f)'
          % tuple([np.median(keys_ratio)] + list(np.percentile(keys_ratio, [10, 90]))))


APERTURE = np.array([0.0, 1.0, 0.45, 0.35, 0.7, 0.65])
EVAL_MODEL = os.path.join(local_paths.WORK, 'nlpp', 'dlc', 'lipsync_model_eval.npz')
EX_BANK = os.path.join(local_paths.WORK, 'nlpp', 'dlc', 'every')


def timing_metrics(nib, ms, pcm, ref, sp_groups, edb=None, shown=None):
    """How well a code string's mouth timeline (as the game spreads it) follows the audio."""
    if edb is None:
        edb = frames(pcm)[0]
    n = len(edb)
    tr = shape_track(nib, ms, step=FRAME_MS)
    mo = np.zeros(n, dtype=np.int8)
    m = min(n, len(tr))
    mo[:m] = tr[:m]
    pk = edb.max()
    env = np.clip((edb - (pk - 40.0)) / 40.0, 0, 1)
    ap = APERTURE[mo]
    voiced = edb > max(pk - 35.0, -75.0)
    out = dict(oc=float(((mo > 0) == voiced).mean()))
    best = (-2.0, 0)
    c0 = np.nan
    for lag in range(-30, 31):
        x, y = (ap[lag:], env[:n - lag]) if lag >= 0 else (ap[:lag], env[-lag:])
        if len(x) < 10 or x.std() == 0 or y.std() == 0:
            continue
        c = float(np.corrcoef(x, y)[0, 1])
        if lag == 0:
            c0 = c
        if c > best[0]:
            best = (c, lag * FRAME_MS)
    out['corr0'] = c0
    out['lag'] = best[1] if best[0] > -2 else np.nan
    st = shown if shown is not None else shown_times(nib, ms)
    if ref is not None and len(st) == len(sp_groups):
        tgt = np.array([ref['start'][g] * FRAME_MS for g in sp_groups])
        out['onset'] = np.array(st) - tgt
    return out


def _summary(name, rows):
    on = np.concatenate([r['onset'] for r in rows if 'onset' in r]) if rows else np.zeros(0)
    a = np.abs(on)
    c0 = np.array([r['corr0'] for r in rows if not np.isnan(r['corr0'])])
    lg = np.array([r['lag'] for r in rows if not np.isnan(r['lag'])])
    print('  %-26s onset |err| median %4.0f ms  mean %4.0f  <=50ms %.2f  <=100ms %.2f  bias %+4.0f | '
          'env corr %.3f  peak lag median %+4.0f ms (IQR %.0f) | open/closed %.3f'
          % (name, np.median(a), a.mean(), (a <= 50).mean(), (a <= 100).mean(), np.median(on),
             c0.mean(), np.median(lg), np.subtract(*np.percentile(lg, [75, 25])),
             np.mean([r['oc'] for r in rows])))


def _ex_clips(bank=EX_BANK):
    """(pcm as played, ms, current codes) of every clip of a built Ex bank."""
    voice = nlpp_voice()
    import voice_pack
    idx, spp, _ = voice_pack.read_bank(bank)
    lips = read_lip(os.path.join(bank, 'SystemData', 'Lipsync', 'lipsync_jpn_ex.lip'))
    if len(lips) != len(idx):
        raise ValueError('lip count %d != bank count %d' % (len(lips), len(idx)))
    with open(spp, 'rb') as f:
        for (o, s), (v, b) in zip(idx, lips):
            if v != s // 3:
                raise ValueError('lip value %d != size//3 %d' % (v, s // 3))
            f.seek(o)
            yield voice.decode(f.read(s)), value_to_ms(v), bytes_to_nibbles(b)


def evaluate_timing(n_nlpp=300, n_ex=400, slots=(60, 90, 120, 180), seed=99):
    """Even spread vs retime(), on held-out cartridge clips (their own key sequence: the cartridge entry vs. the same sequence retimed) and on the built Ex bank (its entries vs. the same sequences retimed)."""
    voice = nlpp_voice()
    model = load_model()
    ref_model = load_model(EVAL_MODEL) if os.path.exists(EVAL_MODEL) else model
    if ref_model is model:
        print('(no %s: the reference alignment uses the production model)' % EVAL_MODEL)
    N = len(voice.clips())
    used = set(random.Random(1).sample(range(N), 3300)) | set(random.Random(2).sample(range(N), 2700))
    ids = [i for i in random.Random(seed).sample(range(N), n_nlpp + 200) if i not in used][:n_nlpp]
    entries = read_lip(LIP_BASE)

    def run(label, clips):
        res = dict((k, []) for k in ['even'] + ['retime %d' % s for s in slots])
        keys_per_s = []
        lens = []
        for pcm, ms, nib in clips:
            groups = key_groups(nib)
            sp = [g for g, (_, k) in enumerate(groups) if 1 <= k <= 6]
            if len(sp) < 3 or np.abs(pcm).max() < 256:
                continue
            F, edb, _, _ = frame_features(pcm)
            ref = align_groups(pcm, groups, ref_model, F=F)
            if ref is None:
                continue
            res['even'].append(timing_metrics(nib, ms, pcm, ref, sp, edb))
            keys_per_s.append(sum(1 for v in nib if 1 <= v <= 7) * 1000.0 / ms)
            for s in slots:
                new, info = retime(nib, pcm, ms, model, slot_ms=s, return_info=True)
                res['retime %d' % s].append(timing_metrics(new, ms, pcm, ref, sp, edb,
                                                           info['shown'] if info else None))
                if s == slots[1]:
                    lens.append(len(nibbles_to_bytes(new)))
        print('%s: %d clips, even-spread keys/s median %.1f (= %.0f ms per key); retimed entry '
              'bytes median %d, max %d' % (label, len(res['even']), np.median(keys_per_s),
                                          1000.0 / np.median(keys_per_s), np.median(lens), max(lens)))
        for k, rows in res.items():
            _summary(k, rows)
        return res

    run('NLPP cartridge (held out)', ((voice.pcm(i), value_to_ms(entries[i][0]), bytes_to_nibbles(entries[i][1]))
                                       for i in ids))
    if n_ex and os.path.exists(os.path.join(EX_BANK, 'SoundEx')):
        allc = list(_ex_clips())
        pick = random.Random(seed).sample(range(len(allc)), min(n_ex, len(allc)))
        run('Ex bank (EVERY + extra)', (allc[i] for i in sorted(pick)))


def script_lines():
    out = []
    if not os.path.isdir(SCRIPTS):
        return out
    for d in sorted(os.listdir(SCRIPTS)):
        p = os.path.join(SCRIPTS, d, d + '.txt')
        if not os.path.exists(p):
            continue
        for line in open(p, encoding='utf-8'):
            m = re.search(r'\[voice (0x[0-9a-f]+)\] (.*)', line)
            if m:
                t = m.group(2)
                if ': ' in t:
                    t = t.split(': ', 1)[1]
                out.append((int(m.group(1), 16), t.strip()))
    return out


def check_kana(n=0):
    entries = read_lip(LIP_BASE)
    pat = re.compile(r'^[ぁ-ゖァ-ヺー、。！？…‥・　～〜!?]+$')
    lines = [(i, t) for i, t in script_lines() if i < len(entries) and pat.match(t)]
    if n:
        lines = lines[:n]
    exact = keys_same = 0
    shape_agree = shape_tot = 0
    for i, t in lines:
        value, data = entries[i]
        truth = bytes_to_nibbles(data)
        mine = kana_to_nibbles(t)
        a = [v for v in truth if v != 0]
        b = [v for v in mine if v != 0]
        exact += a == b
        keys_same += len(_weak_labels(a)) == len(_weak_labels(b))
        ms = value_to_ms(value)
        tr = shape_track(truth, ms)
        mi = shape_track(mine, ms)[:len(tr)]
        shape_agree += int((tr == mi).sum())
        shape_tot += len(tr)
    print('kana-only lines %d: identical codes %.3f, same key count %.3f, shape agreement per '
          '20 ms tick %.3f' % (len(lines), exact / float(len(lines)), keys_same / float(len(lines)),
                               shape_agree / float(shape_tot)))


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    if cmd == 'show':
        entries = read_lip(LIP_BASE)
        text = dict(script_lines())
        for a in args:
            i = int(a, 0)
            v, b = entries[i]
            nib = bytes_to_nibbles(b)
            print('%d  %d ms  %s  %s' % (i, value_to_ms(v), nibbles_hex(nib), text.get(i, '')))
            print('    timeline:', ' '.join('%d:%s' % (t, SHAPE_NAMES[s]) for t, s in timeline(nib, value_to_ms(v))))
    elif cmd == 'kana':
        nib = kana_to_nibbles(' '.join(args))
        print(nibbles_hex(nib), nibbles_to_bytes(nib).hex())
    elif cmd == 'audio':
        sys.path.insert(0, HERE)
        import voice_pack
        x, rate = voice_pack.read_audio(args[0])
        pcm = voice_pack.prepare(x, rate)
        nib, dbg = audio_to_nibbles(pcm, return_debug=True)
        print(nibbles_hex(nib), dbg)
    elif cmd == 'train':
        train(int(args[0]) if args else 3000)
    elif cmd == 'eval':
        evaluate(int(args[0]) if args else 300)
    elif cmd == 'timing':
        evaluate_timing(*[int(a) for a in args[:2]])
    elif cmd == 'check-kana':
        check_kana(int(args[0]) if args else 0)
    else:
        sys.exit('unknown command %r' % cmd)


if __name__ == '__main__':
    main(sys.argv[1:])
