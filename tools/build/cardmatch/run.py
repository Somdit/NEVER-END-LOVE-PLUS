# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Match the player's card art and card voices."""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", ".."))
import pythons
pythons.add_ui_packages()
sys.path.insert(0, os.path.dirname(HERE))
from cardmatch import extract, features as F, fpfile, mapping, matcher as M, scan

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
VERSION = 3
GIRL_JP = ("マナカ", "リンコ", "ネネ")
KEEP_VOICES = 8


def log(text):
    print(text, flush=True)


_W = {}


def _init(fp_path):
    import cv2
    cv2.setNumThreads(1)
    fp = fpfile.read(fp_path)
    _W["fp"] = fp
    _W["db"] = M.ImageDB(fp.cards)
    _W["refs"] = [(v.mc_id, v.slot, v.sub) for v in fp.voices]
    _W["ffmpeg"] = F.ffmpeg()


def _art_scores(inl, hd, fits, when=None):
    import numpy as np
    db = _W["db"]
    top = list(np.argsort(-inl, kind="stable")[:6]) + list(np.argsort(hd, kind="stable")[:3])
    seen, out = set(), []
    for k in top:
        if k in seen:
            continue
        seen.add(k)
        out.append([db.ids[k], int(inl[k]), int(hd[k]), None if when is None else when[k], fits.get(int(k))])
    return out


def _image_features(gray, bgr=None):
    """(inliers per card, hash distance per card, {card index: placement}) of one picture."""
    db = _W["db"]
    view, s, origin = F.query_view(gray)
    q_pts, q_des = F.view_orb(view)
    inl, maps = db.inliers(q_pts, q_des, maps=True)
    h, w = gray.shape[:2]
    fits = {k: M.placement(Mk, view, s, origin, (w, h), _W["fp"].cards[k]) for k, Mk in maps.items()}
    if bgr is None:
        img = F.strip_borders(gray)
        ph, dh = F.phash(img), F.dhash(img)
    else:
        ph, dh = F.hashes(bgr)
    return inl, db.hash_distance(ph, dh), fits


def _voices(x):
    stream = F.subfingerprints(x)
    res = []
    for mc, slot, sub in _W["refs"]:
        ber, off, ov = F.best_alignment(stream, sub)
        res.append([mc, slot, round(ber, 4), int(off), round(ov, 3)])
    res.sort(key=lambda r: r[2])
    th = _W["fp"].thresholds
    keep = [r for r in res if r[2] <= max(th.ber_low, th.clip_low)]
    keep = res[:max(KEEP_VOICES, len(keep))]
    floor = res[len(keep)][2] if len(res) > len(keep) else 1.0
    return {"voices": keep, "voice_floor": floor, "audio_s": round(len(x) / F.SR, 3)}


def _decode(path):
    """the file's sound (features.decode_audio), tried a second time when ffmpeg fails on it."""
    try:
        return F.decode_audio(path, _W["ffmpeg"])
    except F.DecodeError:
        if not _W["ffmpeg"]:
            raise
    return F.decode_audio(path, _W["ffmpeg"])


def analyse(job):
    """the scores of one file: {'kind', ...}."""
    path, kind, info = job
    try:
        if kind == "image":
            import cv2
            bgr = F.read_image(path, _W["ffmpeg"])
            if bgr is None:
                return {"kind": kind, "error": "unreadable"}
            h, w = bgr.shape[:2]
            if min(h, w) < 48:
                return {"kind": kind, "error": "too small", "size": [w, h]}
            inl, hd, fits = _image_features(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), bgr)
            return {"kind": kind, "size": [w, h], "art": _art_scores(inl, hd, fits)}
        if kind == "video":
            import numpy as np
            out = {"kind": kind, "duration": info["duration"], "size": list(info["video"])}
            best = None
            when = None
            fits = {}
            frames = 0
            for t, fr in F.video_frames(path):
                inl, hd, fit = _image_features(fr)
                frames += 1
                t = -1.0 if t is None else t
                if best is None:
                    best, besth, when = inl.copy(), hd.copy(), np.full(len(inl), t)
                    up = inl > 0
                else:
                    up = inl > best
                    best[up] = inl[up]
                    when[up] = t
                    besth = np.minimum(besth, hd)
                for k in np.nonzero(up)[0]:
                    fits[int(k)] = fit.get(int(k))
            out["frames"] = frames
            if best is not None:
                out["art"] = _art_scores(best, besth, {k: f for k, f in fits.items() if f},
                                         [float(x) for x in when])
            try:
                x = _decode(path)
            except F.DecodeError as e:
                out.update({"sound_error": str(e), "retry": True})
                return out
            if x is not None:
                out.update(_voices(x))
            return out
        if kind == "audio":
            try:
                x = _decode(path)
            except F.DecodeError as e:
                return {"kind": kind, "error": "sound not decoded", "sound_error": str(e), "retry": True}
            if x is None:
                return {"kind": kind, "error": "no sound"}
            out = {"kind": kind, "duration": round(len(x) / F.SR, 3)}
            out.update(_voices(x))
            return out
    except Exception as e:
        return {"kind": kind, "error": "%s: %s" % (type(e).__name__, e)}
    return {"kind": kind}


def whole_clip(r, dur_ms):
    """a separate audio file about as long as the voice (within 1.5 s or 30 %): one clip of it, judged by the clip levels."""
    return r["kind"] == "audio" and abs(r.get("audio_s", 0) * 1000 - dur_ms) <= max(1500, 0.3 * dur_ms)


def choose(fp, files, m):
    """fill m (the mapping) from the per-file results."""
    th = fp.thresholds
    span = {(v.mc_id, v.slot): len(v.sub) * F.REF_STEP for v in fp.voices}
    dur = {"%d/%d" % (v.mc_id, v.slot): v.duration_ms for v in fp.voices}
    rows = {}
    art_cand = {}
    for path, r in files.items():
        row = {"kind": r["kind"], "art": None, "voices": []}
        if r.get("error"):
            row["error"] = r["error"]
        scores = r.get("art") or []
        if scores:
            best = None
            for s in scores:
                mc, n1, d1, t, fit = s
                n2 = max([x[1] for x in scores if x[0] != mc] or [0])
                d2 = min([x[2] for x in scores if x[0] != mc] or [128])
                state, conf = M.judge_image(n1, n2, d1, d2, th)
                why = None
                if state == "auto":
                    why = "order" if fp.by_id[mc].kind == "order" else M.misfit(fit, th)
                    if why:
                        state = "suggest"
                cand = (("none", "suggest", "auto").index(state), conf, n1, s, why)
                if best is None or cand[:3] > best[:3]:
                    best = cand
            rank, conf, _n, s, why = best
            mc, n1, d1, t, fit = s
            if mapping.is_rejected(m, "art", str(mc), path):
                rank = 0
            row["art"] = {"card": mc, "state": ("none", "suggest", "auto")[rank], "confidence": round(conf, 3),
                          "inliers": n1, "hash": d1, "t": t, "why": why if rank else None, "fit": fit}
            if rank > 0:
                art_cand.setdefault(mc, []).append((rank, r["kind"] != "image", fit[2] if fit else 128,
                                                    -(fit[3] if fit else 0), conf, path, t))
        voices = r.get("voices") or []
        for v in voices:
            other = min([x[2] for x in voices if x[0] != v[0] and
                         M.overlaps(v[3], span[(v[0], v[1])], x[3], span[(x[0], x[1])])] +
                        [r.get("voice_floor", 1.0)])
            key = "%d/%d" % (v[0], v[1])
            state, conf = M.judge_voice(v[2], other, th, whole_clip(r, dur[key]))
            if mapping.is_rejected(m, "voices", key, path):
                state = "none"
            if state != "none":
                row["voices"].append({"slot": key, "state": state, "confidence": round(conf, 3), "ber": v[2],
                                      "start_ms": int(round(v[3] * F.HOP * 1000 / F.SR))})
        rows[path] = row

    for e_key in [k for k, e in m["art"].items() if e.get("source") == "auto"]:
        del m["art"][e_key]
    for mc, cands in art_cand.items():
        key = str(mc)
        if key in m["art"]:
            continue
        cands.sort(key=lambda c: (-c[0], c[1], c[2], c[3], -c[4], c[5]))
        rank, _vid, _flips, _w, conf, path, t = cands[0]
        if rank == 2:
            extra = {"t": t} if t is not None else {}
            m["art"][key] = mapping.entry(path, "auto", conf, **extra)
        for c in cands:
            rows[c[5]]["art"]["alternative"] = c is not cands[0] or rank != 2

    for e_key in [k for k, e in m["voices"].items() if e.get("source") == "auto"]:
        del m["voices"][e_key]
    vc = {}
    for path, row in rows.items():
        for v in row["voices"]:
            vc.setdefault(v["slot"], []).append((v["state"] == "auto", v["confidence"], -v["ber"], path, v))
    for key, cands in vc.items():
        if key in m["voices"]:
            continue
        cands.sort(key=lambda c: (-c[0], -c[1], -c[2], c[3]))
        auto, conf, _b, path, v = cands[0]
        r = files[path]
        start = max(0, v["start_ms"])
        length = dur[key] - (start - v["start_ms"])
        if r["kind"] == "audio" and not whole_clip(r, dur[key]):
            auto = False
            v["state"] = "suggest"
        if auto:
            m["voices"][key] = mapping.entry(path, "auto", conf, start_ms=start, duration_ms=int(length))
    return rows


def report(fp, m):
    """(coverage line, lines of the cards and voices without a file)."""
    art, nc, voc, nv = mapping.coverage(m, len(fp.cards), len(fp.voices))
    lines = ["Card art: %d/%d, card voices: %d/%d" % (art, nc, voc, nv)]
    missing = {}
    for c in fp.cards:
        e = m["art"].get(str(c.mc_id))
        if not (e and mapping.usable(e)):
            missing.setdefault((c.girl, c.rarity), []).append(c.mc_id)
    for (g, r), ids in sorted(missing.items()):
        lines.append("no art  %s %s  %d: %s" % (GIRL_JP[g], "★" * r, len(ids), " ".join(map(str, ids))))
    vmiss = {}
    for v in fp.voices:
        e = m["voices"].get("%d/%d" % (v.mc_id, v.slot))
        if not (e and mapping.usable(e)):
            c = fp.by_id[v.mc_id]
            vmiss.setdefault((c.girl, c.rarity), []).append("%d/%d" % (v.mc_id, v.slot))
    for (g, r), ids in sorted(vmiss.items()):
        lines.append("no voice  %s %s  %d: %s" % (GIRL_JP[g], "★" * r, len(ids), " ".join(ids)))
    return lines


def parse(argv):
    o = {"cards": [], "work": os.path.join(ROOT, "work"), "jobs": max(1, min(4, (os.cpu_count() or 2) // 2)),
         "force": False, "fingerprints": fpfile.PATH}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--cards", "--work", "--jobs", "--fingerprints"):
            if i + 1 >= len(argv):
                raise SystemExit("%s needs a value" % a)
            v = argv[i + 1]
            if a == "--cards":
                o["cards"].append(v)
            elif a == "--jobs":
                o["jobs"] = max(1, int(v))
            else:
                o[a[2:]] = v
            i += 2
        elif a == "--force":
            o["force"] = True
            i += 1
        else:
            raise SystemExit("unknown option %s" % a)
    return o


def main(argv):
    o = parse(argv)
    work = os.path.abspath(o["work"])
    out = os.path.join(work, "card_match")
    os.makedirs(out, exist_ok=True)
    try:
        fp = fpfile.read(o["fingerprints"])
    except (OSError, ValueError) as e:
        log("ERROR: card fingerprints: %s" % e)
        return 1
    if not fp.thresholds.ready():
        log("ERROR: card fingerprints: no measured thresholds")
        return 1
    folders = o["cards"]
    if not folders:
        try:
            folders = json.load(open(os.path.join(work, "ingest", "inputs.json"), encoding="utf-8")).get("cards") or []
        except (OSError, ValueError):
            folders = []
    folders = [os.path.abspath(f) for f in folders]
    ffmpeg = F.ffmpeg()

    t0 = time.time()
    log("> cards/scan")
    cache_path = os.path.join(out, "cache.json")
    try:
        cache = json.load(open(cache_path, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if cache.get("fingerprints") != fp.sha1 or cache.get("version") != VERSION or o["force"]:
        cache = {"fingerprints": fp.sha1, "version": VERSION, "files": {}}
    old = cache["files"]
    found, jobs, kinds = {}, [], {"image": 0, "video": 0, "audio": 0, "bundle": 0}
    no_tool = 0
    n_seen = 0
    for path, size, mtime in scan.walk(folders):
        n_seen += 1
        if n_seen % 200 == 0:
            log(".. cards/scan %d files" % n_seen)
        key = "%s|%d|%d" % (os.path.normcase(os.path.abspath(path)), size, mtime)
        if key in old:
            found[path] = (key, old[key])
            kinds[old[key]["kind"]] = kinds.get(old[key]["kind"], 0) + 1
            continue
        kind, info = scan.classify(path, size)
        if kind is None:
            continue
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind == "bundle":
            found[path] = (key, {"kind": "bundle", "error": "Unity bundle: not read"})
            continue
        if kind == "audio" and not ffmpeg:
            no_tool += 1
            continue
        jobs.append((key, path, kind, info))
    log("folders %d, files %d: images %d, videos %d, audio %d%s" % (
        len(folders), n_seen, kinds["image"], kinds["video"], kinds["audio"],
        ", Unity bundles %d (not read)" % kinds["bundle"] if kinds["bundle"] else ""))
    if no_tool:
        log("ffmpeg not found: %d audio files not read" % no_tool)
    log("< cards/scan: %.0f s" % (time.time() - t0))

    t1 = time.time()
    if jobs:
        log("> cards/match")
        new = {}
        if o["jobs"] > 1 and len(jobs) > 1:
            try:
                with ProcessPoolExecutor(o["jobs"], initializer=_init, initargs=(o["fingerprints"],)) as ex:
                    for k, res in enumerate(ex.map(analyse, [(p, kd, info) for _k, p, kd, info in jobs], chunksize=1)):
                        new[jobs[k][0]] = (jobs[k][1], res)
                        log(".. cards/match %d/%d files" % (k + 1, len(jobs)))
            except (BrokenProcessPool, OSError, MemoryError) as e:
                log("cards/match: the worker processes stopped (%s: %s), the other files one at a time"
                    % (type(e).__name__, e))
        rest = [job for job in jobs if job[0] not in new]
        if rest:
            _init(o["fingerprints"])
            for key, p, kd, info in rest:
                new[key] = (p, analyse((p, kd, info)))
                log(".. cards/match %d/%d files" % (len(new), len(jobs)))
        for key, (p, res) in new.items():
            found[p] = (key, res)
        log("< cards/match: %.0f s" % (time.time() - t1))
    else:
        log("= cards/match (current)")
    cache["files"] = {key: res for key, res in found.values() if not res.get("retry")}
    failed = sorted((p, res["sound_error"]) for p, (key, res) in found.items() if res.get("retry"))
    if failed and not ffmpeg:
        log("ffmpeg not found: the sound of %d videos not read, read again next run" % len(failed))
    elif failed:
        log("sound not decoded, read again next run: %d files" % len(failed))
        for p, why in failed:
            log("  %s: %s" % (p, why))
    tmp = cache_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    os.replace(tmp, cache_path)

    files = {p: res for p, (key, res) in found.items()}
    m = mapping.load(work)
    rows = choose(fp, files, m)
    m["totals"] = {"cards": len(fp.cards), "voices": len(fp.voices)}
    mapping.save(work, m)
    with open(os.path.join(out, "matches.json"), "w", encoding="utf-8") as f:
        json.dump({"folders": folders, "fingerprints": fp.sha1, "files": rows}, f, ensure_ascii=False, indent=0)
    lines = report(fp, m)
    with open(os.path.join(out, "coverage.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    errors = sum(1 for r in files.values() if r.get("error") and r["kind"] != "bundle")
    unmatched = sum(1 for r in rows.values() if r["kind"] != "bundle" and not r.get("error") and
                    (r["art"] is None or r["art"]["state"] == "none") and not r["voices"])
    suggested = sum(1 for r in rows.values() if r["art"] and r["art"]["state"] == "suggest")
    log("files: %d with a card, %d suggestions, %d unmatched, %d unreadable" % (
        len(rows) - unmatched - errors, suggested, unmatched, errors))
    for line in lines:
        log(line)
    log("> cards/extract")
    t2 = time.time()
    extract.materialise(work, fp, m)
    log("< cards/extract: %.0f s" % (time.time() - t2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
