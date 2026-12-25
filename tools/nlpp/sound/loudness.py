# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Loudness (ITU-R BS.1770-4 / EBU R128) and the voice normaliser of the DLC's sound tools."""
import math
import os
import sys

import numpy as np
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))

TARGET_LUFS = -11.2
MIXER_PEAK_DBTP = 2.8
CEILING_DBTP = -1.0
CARD_VOLUME = 197
PCM_TARGET_LUFS = round(TARGET_LUFS - 20 * math.log10(CARD_VOLUME / 127.0), 2)
BANK_TARGET_LUFS = -13.6
GAIN_STEP_DB = 0.01
LIMIT_WINDOW_MS = 8.0
LIMIT_PASSES = 6
LOUDNESS_PASSES = 3
TOLERANCE_LU = 1.0
BGM_TARGET_LUFS = -23.2

_SHELF = dict(gain_db=3.999843853973347, q=0.7071752369554196, fc=1681.974450955533)
_HPASS = dict(q=0.5003270373238773, fc=38.13547087602444)


def k_filters(rate):
    """[(b, a), (b, a)] of the K-weighting at `rate`."""
    K = math.tan(math.pi * _SHELF["fc"] / rate)
    Q = _SHELF["q"]
    Vh = 10 ** (_SHELF["gain_db"] / 20.0)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    shelf = ([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0],
             [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    K = math.tan(math.pi * _HPASS["fc"] / rate)
    Q = _HPASS["q"]
    a0 = 1 + K / Q + K * K
    hp = ([1.0, -2.0, 1.0], [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    return [shelf, hp]


def integrated(x, rate):
    """integrated loudness (LUFS) of mono float PCM: 400 ms blocks, 75 % overlap, absolute gate -70 LUFS, relative gate -10 LU."""
    from scipy.signal import lfilter
    y = np.asarray(x, np.float64)
    for b, a in k_filters(rate):
        y = lfilter(b, a, y)
    n, step = int(round(0.4 * rate)), int(round(0.1 * rate))
    sq = y * y
    if len(sq) < n:
        z = np.array([sq.mean()]) if len(sq) else np.zeros(0)
    else:
        cs = np.concatenate([[0.0], np.cumsum(sq)])
        st = np.arange(0, len(sq) - n + 1, step)
        z = (cs[st + n] - cs[st]) / n
    lk = lambda v: -0.691 + 10 * np.log10(np.maximum(v, 1e-30))
    z = z[lk(z) > -70.0]
    if not len(z):
        return float("-inf")
    rel = lk(z.mean()) - 10.0
    z = z[lk(z) > rel]
    return float(lk(z.mean()))


def true_peak(x):
    """true peak, dBTP: the sample peak of the signal oversampled 4x."""
    from scipy.signal import resample_poly
    x = np.asarray(x, np.float64)
    if not len(x):
        return float("-inf")
    p = max(float(np.abs(resample_poly(x, 4, 1)).max()), float(np.abs(x).max()))
    return 20 * math.log10(p) if p > 0 else float("-inf")


def to_float(pcm16):
    """(C, N) or (N,) int16 -> mono float64 (channels averaged)."""
    a = np.asarray(pcm16, np.float64)
    if a.ndim == 2:
        a = a.mean(axis=0)
    return a / 32768.0


def measure(pcm16, rate):
    x = to_float(pcm16)
    return dict(lufs=integrated(x, rate), dbtp=true_peak(x), seconds=len(x) / float(rate))


def quant_gain(g):
    return round(round(g / GAIN_STEP_DB) * GAIN_STEP_DB, 2)


def limit(x, rate, ceiling_db=CEILING_DBTP):
    """deterministic look-ahead peak limiter."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    w = max(1, int(round(LIMIT_WINDOW_MS * rate / 1000.0)))
    for k in range(LIMIT_PASSES):
        if true_peak(x) <= ceiling_db:
            break
        aim = 10 ** ((ceiling_db - 0.1 * (k + 1)) / 20.0)
        need = np.minimum(1.0, aim / np.maximum(np.abs(x), 1e-12))
        g = minimum_filter1d(need, 2 * w + 1, mode="nearest")
        g = uniform_filter1d(g, w, mode="nearest")
        x = x * g
    return x


def normalise(pcm16, rate, target_lufs=None, ceiling_db=CEILING_DBTP):
    """(C, N) or (N,) int16 -> ((1, N) int16 mono at target_lufs with true peak <= ceiling_db, report)."""
    if target_lufs is None:
        target_lufs = PCM_TARGET_LUFS
    x = to_float(pcm16)
    src = integrated(x, rate)
    rep = dict(src_lufs=round(src, 2), src_dbtp=round(true_peak(x), 2), gain_db=0.0, limited=False)
    if not math.isfinite(src):
        y = x
    else:
        g = quant_gain(target_lufs - src)
        y = x * 10 ** (g / 20.0)
        if true_peak(y) > ceiling_db:
            rep["limited"] = True
            for _ in range(LOUDNESS_PASSES):
                y = limit(x * 10 ** (g / 20.0), rate, ceiling_db)
                short = quant_gain(target_lufs - integrated(y, rate))
                if abs(short) < 0.05:
                    break
                g = quant_gain(g + short)
        rep["gain_db"] = g
    out = np.clip(np.round(y * 32768.0), -32768, 32767).astype(np.int16)
    m = measure(out, rate)
    rep.update(lufs=round(m["lufs"], 2), dbtp=round(m["dbtp"], 2))
    return out[None, :], rep


def read_any(path):
    """(rate, (C, N) int16) of a WAV or a BCSTM file."""
    sys.path.insert(0, HERE)
    import bcstm
    if path.lower().endswith(".bcstm"):
        info = bcstm.parse(open(path, "rb").read())
        return info["rate"], bcstm.decode(info)
    rate, pcm, _ = bcstm.read_wav(path)
    return rate, pcm


def measure_file(path):
    rate, pcm = read_any(path)
    return measure(pcm, rate)


def selftest():
    (b1, a1), (b2, a2) = k_filters(48000)
    ref1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])
    ref2 = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])
    err = max(abs(p - q) for p, q in zip(b1 + a1 + b2 + a2, ref1[0] + ref1[1] + ref2[0] + ref2[1]))
    t = np.arange(48000 * 20) / 48000.0
    s = 10 ** (-23 / 20.0) * np.sin(2 * np.pi * 1000 * t)
    l1 = integrated(s, 48000) + 10 * math.log10(2)
    print("coefficient error %.2e; 1 kHz -23 dBFS stereo: %.2f LUFS" % (err, l1))
    if err > 1e-8 or abs(l1 + 23.0) > 0.05:
        raise SystemExit("loudness selftest FAILED")
    print("loudness selftest ok")


NLPP_STREAMS = os.path.join(local_paths.WORK, "nlpp", "romfs", "Plus", "Sound", "stream")
GF_STREAM = ("STRM_VX_MANAKA_", "STRM_VX_RINKO_", "STRM_VX_NENE_", "STRM_VX_P1_MANAKA_", "STRM_VX_P1_RINKO_",
             "STRM_VX_P1_NENE_", "STRM_VX_P2_MANAKA_", "STRM_VX_P2_RINKO_", "STRM_VX_P2_NENE_")
NLPP_TODAY_SLOTS = ("STRM_BGM_NLPP_004", "STRM_BGM_NLPP_005", "STRM_BGM_NLPP_006")
BANK_STEP = 250
SURVEY = os.path.join(local_paths.WORK, "nlpp", "voice_loudness.json")


def vol_db(volume):
    return 20 * math.log10(max(volume, 1) / 127.0)


def spread(vals):
    v = sorted(x for x in vals if math.isfinite(x))
    if not v:
        return "n 0"
    return "n %d  min %.2f  median %.2f  max %.2f  (range %.2f LU)" % (
        len(v), v[0], float(np.median(v)), v[-1], v[-1] - v[0])


def nlpp_streams():
    """[(name, LUFS in the file, volume byte, LUFS at the mixer, dBTP)] of NLPP's girlfriend voice streams, read from the cartridge's own LP2_CTR.bcsar and stream files."""
    sys.path.insert(0, HERE)
    import bcsar
    rows = []
    for s in bcsar.load()["sounds"]:
        if s["type"] != "stream" or not s["name"].startswith(GF_STREAM):
            continue
        m = measure_file(os.path.join(NLPP_STREAMS, s["name"] + ".bcstm"))
        rows.append(dict(name=s["name"], lufs=round(m["lufs"], 2), dbtp=round(m["dbtp"], 2), volume=s["volume"],
                         mixer_lufs=round(m["lufs"] + vol_db(s["volume"]), 2),
                         mixer_dbtp=round(m["dbtp"] + vol_db(s["volume"]), 2)))
    return rows


def nlpp_bgm():
    """[(name, LUFS in the file, volume byte, LUFS at the mixer)] of NLPP's own BGM streams (STRM_BGM_*; STRM_BGM_NLPP_004..006 left out: the DLC puts the arcade's today themes there)."""
    sys.path.insert(0, HERE)
    import bcsar
    rows = []
    for s in bcsar.load()["sounds"]:
        if s["type"] != "stream" or not s["name"].startswith("STRM_BGM_") or s["name"] in NLPP_TODAY_SLOTS:
            continue
        path = os.path.join(NLPP_STREAMS, s["name"] + ".bcstm")
        if not os.path.exists(path):
            continue
        m = measure_file(path)
        if not math.isfinite(m["lufs"]):
            continue
        rows.append(dict(name=s["name"], lufs=round(m["lufs"], 2), volume=s["volume"],
                         mixer_lufs=round(m["lufs"] + vol_db(s["volume"]), 2)))
    return rows


def nlpp_bank():
    sys.path.insert(0, HERE)
    import voice
    rows = []
    for i in range(0, len(voice.clips()), BANK_STEP):
        x = voice.pcm(i)
        if len(x) < 3200:
            continue
        m = measure(x, 32000)
        rows.append(dict(clip=i, lufs=round(m["lufs"], 2), dbtp=round(m["dbtp"], 2)))
    return rows


def card_voices(volume_of=None):
    """[(symbol, card, source LUFS / dBTP, converted LUFS / dBTP, volume, mixer LUFS)] of every planned card voice."""
    sys.path.insert(0, HERE)
    import card_voices as cv
    rows = []
    for s in cv.load_plan(force=True):
        r = dict(symbol=s["symbol"], card=s["card"])
        m = measure_file(s["wav"])
        r.update(src_lufs=round(m["lufs"], 2), src_dbtp=round(m["dbtp"], 2))
        if os.path.exists(s["src"]):
            m = measure_file(s["src"])
            vol = s["volume"]
            r.update(lufs=round(m["lufs"], 2), dbtp=round(m["dbtp"], 2), volume=vol,
                     mixer_lufs=round(m["lufs"] + vol_db(vol), 2))
        rows.append(r)
    return rows


def survey(out=SURVEY, bank=True):
    import json
    res = dict(nlpp_streams=nlpp_streams(), card_voices=card_voices())
    if bank:
        res["nlpp_bank"] = nlpp_bank()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(res, open(out, "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
    ns, cv = res["nlpp_streams"], res["card_voices"]
    print("NLPP girlfriend streams, in the file: " + spread([r["lufs"] for r in ns]))
    print("NLPP girlfriend streams, at the mixer: " + spread([r["mixer_lufs"] for r in ns]))
    print("NLPP girlfriend streams, true peak at the mixer: " + spread([r["mixer_dbtp"] for r in ns]))
    if bank:
        print("NLPP Siren14 bank (every %dth clip), in the file: %s" % (BANK_STEP, spread([r["lufs"] for r in res["nlpp_bank"]])))
    print("card voices, source WAV: " + spread([r["src_lufs"] for r in cv]))
    print("card voices, source true peak: " + spread([r["src_dbtp"] for r in cv]))
    conv = [r for r in cv if "lufs" in r]
    print("card voices, converted: " + spread([r["lufs"] for r in conv]))
    print("card voices, converted at the mixer: " + spread([r["mixer_lufs"] for r in conv]))
    print("card voices, converted true peak: " + spread([r["dbtp"] for r in conv]))
    med = float(np.median([r["src_lufs"] for r in cv]))
    far = sorted((r for r in cv if abs(r["src_lufs"] - med) > 6), key=lambda r: r["src_lufs"])
    print("source outliers, more than 6 LU from the median (%d):" % len(far))
    for r in far:
        print("  card %6d  %-28s %7.2f LUFS %7.2f dBTP" % (r["card"], r["symbol"], r["src_lufs"], r["src_dbtp"]))
    print(out)
    return res


def main(argv):
    if not argv:
        print(__doc__)
    elif argv[0] == "selftest":
        selftest()
    elif argv[0] == "survey":
        survey(bank="--no-bank" not in argv)
    elif argv[0] == "bgm":
        rows = nlpp_bgm()
        print("NLPP BGM streams, in the file: " + spread([r["lufs"] for r in rows]))
        print("NLPP BGM streams, at the mixer: " + spread([r["mixer_lufs"] for r in rows]))
    else:
        for p in argv:
            m = measure_file(p)
            print("%-60s %7.2f LUFS %7.2f dBTP %6.2f s" % (os.path.basename(p), m["lufs"], m["dbtp"], m["seconds"]))


if __name__ == "__main__":
    main(sys.argv[1:])
