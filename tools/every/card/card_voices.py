# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's card voices (the album's voice button) as BCSTM streams in LP2_CTR.bcsar."""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
OUT = os.path.join(local_paths.WORK, "nlpp", "dlc", "card_voices")
PLAN = os.path.join(OUT, "plan.json")
ENABLED = os.path.join(OUT, "ENABLED")
STREAM = os.path.join(OUT, "stream_r128")
CARD_MASTER = os.path.join(local_paths.WORK, "master", "json", "CardMaster.json")
RATE = 32000
SILENT_MS = 100
sys.path.insert(0, HERE)
import card_sources
import loudness
KIND = dict(player=5, priority=64, user=0x301, channels=1, rate=RATE, volume=loudness.CARD_VOLUME)


def symbol(stem):
    return "EVR_CV_" + (stem[3:] if stem.startswith("SD_") else stem)


def work_rel(path):
    """a path under the work folder relative to it, any other path as it is."""
    work = os.path.join(os.path.normcase(os.path.abspath(local_paths.WORK)), "")
    if not os.path.normcase(os.path.abspath(path)).startswith(work):
        return path
    return os.path.relpath(path, local_paths.WORK).replace("\\", "/")


def make_plan():
    master = json.load(open(CARD_MASTER, encoding="utf-8"))["card_info_list"]
    clips = {stem: wav for c in card_sources.load().values() for stem, wav in c["voices"].items()}
    sounds = []
    seen = set()
    for c in sorted(master, key=lambda c: c["mc_id"]):
        stems = [c.get("mc_voice%d" % k) or "" for k in (1, 2, 3)]
        for stem in sorted(s for s in stems if s and s != "0"):
            if stem in seen:
                continue
            seen.add(stem)
            sym = symbol(stem)
            wav = clips.get(stem)
            sounds.append(dict(symbol=sym, kind="cardvoice", girl=None, loop=False, card=c["mc_id"],
                               wav=work_rel(wav) if wav and os.path.isfile(wav) else None,
                               file="stream/%s.bcstm" % sym, src=work_rel(os.path.join(STREAM, sym + ".bcstm")),
                               **KIND))
    return dict(note="tools/every/card/card_voices.py: EVERY card voices, appended after every_sounds' UI sounds",
                sounds=sounds)


def _abs(path):
    return path if path is None or os.path.isabs(path) else os.path.join(local_paths.WORK, *path.split("/"))


def load_plan(force=False):
    """the planned card voices ([] before `plan` ran or while not enabled): every_sounds.select appends them."""
    if not os.path.exists(PLAN) or not (force or os.path.exists(ENABLED)):
        return []
    return [dict(s, wav=_abs(s["wav"]), src=_abs(s["src"]), **KIND)
            for s in json.load(open(PLAN, encoding="utf-8"))["sounds"]]


def stream_key(wav):
    """what a converted stream depends on: the source bytes (None: silence) and the normaliser's parameters."""
    h = hashlib.sha1(open(wav, "rb").read()).hexdigest() if wav else "silent %d ms" % SILENT_MS
    return dict(wav_sha1=h, rate=RATE, target=loudness.PCM_TARGET_LUFS, ceiling=loudness.CEILING_DBTP,
                step=loudness.GAIN_STEP_DB, window=loudness.LIMIT_WINDOW_MS, passes=loudness.LIMIT_PASSES,
                lpasses=loudness.LOUDNESS_PASSES)


def convert(wav):
    """a WAV (any rate, mono or stereo; None: SILENT_MS of silence, not normalised) -> (BCSTM bytes, encoded PCM, decoded PCM, normaliser report)."""
    import bcstm
    import numpy as np
    if wav is None:
        pcm = np.zeros((1, RATE * SILENT_MS // 1000), np.int16)
        data, pcm, dec = bcstm.encode_pcm(pcm, RATE, log=lambda *a: None)
        return data, pcm, dec, dict(gain_db=0.0, limited=False, lufs=float("-inf"), dbtp=float("-inf"))
    rate, pcm, _ = bcstm.read_wav(wav)
    if pcm.shape[0] > 1:
        pcm = pcm.mean(axis=0, keepdims=True).astype(pcm.dtype)
    pcm = bcstm.resample(pcm, rate, RATE)
    pcm, rep = loudness.normalise(pcm, RATE)
    data, pcm, dec = bcstm.encode_pcm(pcm, RATE, log=lambda *a: None)
    return data, pcm, dec, rep


def cmd_plan():
    os.makedirs(OUT, exist_ok=True)
    plan = make_plan()
    json.dump(plan, open(PLAN, "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
    print("%s: %d card voices" % (PLAN, len(plan["sounds"])))


def cmd_streams(force=False, part=0, parts=1):
    import bcstm
    os.makedirs(STREAM, exist_ok=True)
    total = 0
    t0 = time.time()
    for s in load_plan(force=True)[part::parts]:
        dst = s["src"]
        side = dst + ".json"
        key = stream_key(s["wav"])
        if not force and os.path.exists(dst) and os.path.exists(side) and json.load(open(side)).get("key") == key:
            total += os.path.getsize(dst)
            continue
        data, pcm, dec, rep = convert(s["wav"])
        open(dst, "wb").write(data)
        json.dump(dict(key=key, norm=rep), open(side, "w", newline="\n"), indent=1)
        total += len(data)
        print("%s: %.2f s, %d bytes, %+.2f dB%s -> %.2f LUFS %.2f dBTP, SNR %.1f dB (%.0f s)" % (
            s["symbol"], pcm.shape[1] / float(RATE), len(data), rep["gain_db"], " limited" if rep["limited"] else "",
            rep["lufs"], rep["dbtp"], bcstm.snr(pcm[:, :dec.shape[1]], dec), time.time() - t0), flush=True)
    print("card voice streams: %d bytes" % total)


def main(argv):
    if not argv:
        print(__doc__)
    elif argv[0] == "plan":
        cmd_plan()
    elif argv[0] == "streams":
        numbers = [int(a) for a in argv[1:] if a.isdigit()]
        cmd_streams("--force" in argv, *numbers[:2])
    elif argv[0] == "enable":
        missing = [s["src"] for s in load_plan(force=True) if not os.path.exists(s["src"])]
        if missing:
            raise SystemExit("%d streams missing: run `streams` first" % len(missing))
        open(ENABLED, "w").close()
        print("card voices enabled for the romfs build")
    elif argv[0] == "disable":
        if os.path.exists(ENABLED):
            os.remove(ENABLED)
        print("card voices disabled")


if __name__ == "__main__":
    main(sys.argv[1:])
