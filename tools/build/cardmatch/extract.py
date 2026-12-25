# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The mapped card art and card voices as the build reads them."""
import json
import os
import subprocess
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cardmatch import features as F, fpfile, mapping, matcher as M

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
VERSION = 1
NAME = "sources.json"


def log(text):
    print(text, flush=True)


def path_of(work):
    return os.path.join(work, "card_match", NAME)


def frame_at(path, t):
    import cv2
    info = F.probe_video(path)
    if info is None:
        return None
    vc = cv2.VideoCapture(path)
    try:
        w, h = info["video"]
        if info["frames"] * (w * h) / (640 * 480) > 200000:
            vc.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, fr = vc.read()
            return fr if ok else None
        fps = info["fps"] or 30.0
        k = 0
        best = None
        while True:
            ok = vc.grab()
            if not ok:
                break
            tf = vc.get(cv2.CAP_PROP_POS_MSEC) / 1000.0 or k / fps
            k += 1
            if round(tf, 2) >= t - 1e-6:
                ok, fr = vc.retrieve()
                best = fr if ok else best
                break
        return best
    finally:
        vc.release()


def card_cut(bgr, card, db, col):
    """the card upright out of a picture (colour), at its size there, or None when nothing places it."""
    import cv2
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    view, s, origin = F.query_view(gray)
    pts, des = F.view_orb(view)
    _inl, maps = db.inliers(pts, des, maps=True)
    if col not in maps:
        return None, None
    h, w = gray.shape[:2]
    A, fit = M.place(maps[col], view, s, origin, (w, h), card)
    out_w = max(2, fit[3])
    out_h = max(2, int(round(out_w * F.ART_H / float(F.ART_W))))
    k = F.ART_W / float(out_w)
    lin = A[:, :2]
    off = (lin @ np.full(2, 0.5 * k - 0.5) + A[:, 2] + 0.5) / s - 0.5 + np.float64(origin)
    to_file = np.hstack([lin * (k / s), off[:, None]])
    cut = cv2.warpAffine(bgr, to_file, (out_w, out_h), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REPLICATE)
    return cut, fit


def art_file(e, card, db, col, out_dir, th):
    """(the file the build reads for this art entry, a note for the log or None)."""
    import cv2
    if e.get("t") is None:
        bgr = F.read_image(e["path"], F.ffmpeg())
        if bgr is None:
            return None, "unreadable"
        cut, fit = card_cut(bgr, card, db, col)
        if fit is None or M.misfit(fit, th) is None:
            return e["path"], None
    else:
        bgr = frame_at(e["path"], e["t"])
        if bgr is None:
            return None, "no frame at %.2f s" % e["t"]
        cut, fit = card_cut(bgr, card, db, col)
        if cut is None:
            return None, "the card is not placed in the frame at %.2f s" % e["t"]
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "%d.png" % card.mc_id)
    cv2.imwrite(dst, cut)
    return dst, None


def decode_cut(path, ffmpeg):
    """the whole file as mono 16 bit at CUT_RATE, decoded as our clips were (every_card_voices.read_audio)."""
    for attempt in (1, 2):
        try:
            p = subprocess.run([ffmpeg, "-v", "error", "-threads", "1", "-i", path, "-vn", "-ac", "1",
                                "-ar", str(F.CUT_RATE), "-f", "s16le", "-"], capture_output=True, timeout=1800)
        except (OSError, subprocess.TimeoutExpired) as e:
            why = "ffmpeg: %s" % type(e).__name__
            continue
        if p.returncode == 0:
            return np.frombuffer(p.stdout[: len(p.stdout) // 2 * 2], np.int16)
        lines = [ln.strip() for ln in p.stderr.decode("utf-8", "replace").splitlines() if ln.strip()]
        why = "ffmpeg exit code %d%s" % (p.returncode, ": " + lines[-1] if lines else "")
    raise F.DecodeError(why)


def cut_range(start_ms, duration_ms, voice):
    """(first sample, count) of a mapped voice: the start on the cut grid, the clip's exact length when the mapped length is the shipped one (else the mapped length)."""
    k = int(round((start_ms / 1000.0 + F.CUT_PAD) / F.CUT_HOP))
    s = max(0.0, k * F.CUT_HOP - F.CUT_PAD)
    if duration_ms == voice.duration_ms and voice.samples:
        n = voice.samples
    else:
        n = int(round(duration_ms * F.CUT_RATE / 1000.0))
    return int(s * F.CUT_RATE), n


def write_wav(path, samples):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(F.CUT_RATE)
        w.writeframes(samples.tobytes())


def materialise(work, fp, m=None):
    """write the build's view of the mapping (sources.json and the cut files)."""
    m = m if m is not None else mapping.load(work)
    out = os.path.join(work, "card_match", "extract")
    try:
        old = json.load(open(path_of(work), encoding="utf-8"))
        if old.get("version") != VERSION:
            old = {}
    except (OSError, ValueError):
        old = {}
    res = {"version": VERSION, "art": {}, "voices": {}}
    ffmpeg = F.ffmpeg()
    th = fp.thresholds
    by_id = {c.mc_id: c for c in fp.cards}
    db = None
    notes = []
    for key in sorted(m["art"], key=int):
        e = m["art"][key]
        card = by_id.get(int(key))
        if card is None or not mapping.usable(e):
            continue
        ident = mapping.ident("art", e)
        prev = old.get("art", {}).get(key)
        if prev and prev["entry"] == ident and os.path.exists(prev["file"]):
            res["art"][key] = prev
            continue
        if db is None:
            import cv2
            cv2.setNumThreads(1)
            db = M.ImageDB(fp.cards)
            col = {cid: k for k, cid in enumerate(db.ids)}
        path, note = art_file(e, card, db, col.get(card.mc_id, -1), os.path.join(out, "art"), th)
        if path:
            res["art"][key] = {"entry": ident, "file": path}
        if note:
            notes.append("card %s: %s" % (key, note))
    voices = {"%d/%d" % (v.mc_id, v.slot): v for v in fp.voices}
    audio_path, audio = None, None
    for key in sorted(m["voices"], key=lambda k: (m["voices"][k]["path"], k)):
        e = m["voices"][key]
        v = voices.get(key)
        if v is None or not mapping.usable(e):
            continue
        ident = mapping.ident("voices", e)
        prev = old.get("voices", {}).get(key)
        if prev and prev["entry"] == ident and os.path.exists(prev["file"]):
            res["voices"][key] = prev
            continue
        if not ffmpeg:
            notes.append("voice %s: ffmpeg not found" % key)
            continue
        if e["path"] != audio_path:
            audio_path, audio, failed = e["path"], None, None
            try:
                audio = decode_cut(e["path"], ffmpeg)
            except F.DecodeError as ex:
                failed = str(ex)
        if audio is None:
            notes.append("voice %s: sound not decoded (%s), cut again next run" % (key, failed))
            continue
        i0, n = cut_range(e["start_ms"], e["duration_ms"], v)
        clip = audio[i0:i0 + n]
        if not len(clip):
            notes.append("voice %s: nothing at %d ms" % (key, e["start_ms"]))
            continue
        os.makedirs(os.path.join(out, "voices"), exist_ok=True)
        dst = os.path.join(out, "voices", key.replace("/", "_") + ".wav")
        write_wav(dst, clip)
        res["voices"][key] = {"entry": ident, "file": dst}
    tmp = path_of(work) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, path_of(work))
    for n in notes:
        log(n)
    log("build sources: card art %d, card voices %d" % (len(res["art"]), len(res["voices"])))
    return res


def main(argv):
    work = os.path.abspath(argv[argv.index("--work") + 1]) if "--work" in argv else os.path.join(ROOT, "work")
    fp_path = argv[argv.index("--fingerprints") + 1] if "--fingerprints" in argv else fpfile.PATH
    try:
        fp = fpfile.read(fp_path)
    except (OSError, ValueError) as ex:
        log("ERROR card fingerprints: %s" % ex)
        return 1
    materialise(work, fp)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
