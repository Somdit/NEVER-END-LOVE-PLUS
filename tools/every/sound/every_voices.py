# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Pack all of EVERY's client voices into NLPP's Ex voice bank and write the voice map the compiler needs for EVERY scripts."""
import glob
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import every_coverage as ec

OUT = os.path.join(ec.WORK, "nlpp", "dlc", "every")
MAP = os.path.join(OUT, "voice_map.json")
EX_ID_BASE = 0x11000000


def client_clips():
    return sorted(f for f in os.listdir(ec.CLIENT_VOICES) if f.lower().endswith(".ogg"))


def voice_texts():
    """EVERY voice name -> line text, for rows that carry exactly one voice."""
    out = {}
    for p in glob.glob(os.path.join(ec.SCRIPTS, "*.csv")):
        for r in ec.read_rows(p):
            vs = [r[k].strip().upper() for k in range(3, len(r), 2) if r[k].strip()]
            if len(vs) == 1 and len(r) > 2 and r[2].strip():
                out.setdefault(vs[0], r[2].strip())
    return out


def make_reader():
    """-> reading(text): kana reading of a script line for kana_to_nibbles."""
    import re
    import lipsync
    import fugashi
    tagger = fugashi.Tagger()

    def reading(text):
        text = lipsync.read_numbers(re.sub(r"<[^>]*>", "", text))
        text = re.sub(r"[A-ZＡ-Ｚ]", lambda m: LETTERS[(ord(m.group(0)) - (0xFF21 if m.group(0) >= "Ａ" else 65))],
                      text)
        out = []
        for w in tagger(text):
            k = w.feature.kana
            out.append(k if k and k != "*" else w.surface)
        return "".join(out)
    return reading


LETTERS = ("エー ビー シー ディー イー エフ ジー エイチ アイ ジェー ケー エル エム エヌ オー ピー キュー "
           "アール エス ティー ユー ブイ ダブリュー エックス ワイ ゼット").split()
EXTRA_TEXTS = [os.path.join(ec.WORK, "arcade", "today", "src", "*.csv")]


def extra_texts():
    """voice name (upper case) -> line text from the EXTRA_TEXTS CSVs."""
    import csv
    out = {}
    for pat in EXTRA_TEXTS:
        for p in sorted(glob.glob(pat)):
            rows = list(csv.reader(open(p, encoding="utf-8")))
            if not rows or "ボイス" not in rows[0] or "テキスト" not in rows[0]:
                continue
            vi, ti = rows[0].index("ボイス"), rows[0].index("テキスト")
            for r in rows[1:]:
                if len(r) > max(vi, ti) and r[vi].strip() and r[ti].strip():
                    out.setdefault(r[vi].strip().upper(), r[ti].strip())
    return out


EXTRA = os.path.join(ec.WORK, "nlpp", "dlc", "extra_clips")


def extra_clips(log=print):
    """[(wav path, reading or None, voice name)] from the extra clip lists (synthetic SYN_ clips left out, see the module docstring)."""
    out = []
    syn = 0
    if not os.path.isdir(EXTRA):
        return out
    for f in sorted(os.listdir(EXTRA)):
        if not f.endswith(".tsv"):
            continue
        for line in open(os.path.join(EXTRA, f), encoding="utf-8"):
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) >= 3 and not line.startswith("#"):
                if parts[2].upper().startswith("SYN_") or "synthetic" in parts[3:]:
                    syn += 1
                    continue
                out.append((parts[0], parts[1] or None, parts[2].upper()))
    if syn:
        log("%d synthetic clips skipped (local-only bank: tools/tts/exbank.py)" % syn)
    return out


def build_map(clips, extra=()):
    vm = {}
    for k, f in enumerate(clips):
        vm[os.path.splitext(f)[0].upper()] = EX_ID_BASE + k
    for j, (_, _, name) in enumerate(extra):
        vm[name] = EX_ID_BASE + len(clips) + j
    paired = json.load(open(ec.COMPARE, encoding="utf-8"))["voice_map"]
    for name, ids in paired.items():
        if name.startswith("SD_") and ids:
            vm.setdefault(name, ids[0])
    for name, clip in ec.nlpp_block_voices().items():
        vm.setdefault(name, clip)
    return vm


def map_for_girl(vm, girl):
    """voice map for one girl's scripts: SD_T... names fall back to her letter."""
    letter = {"tkn": "T", "kby": "K", "ang": "A"}.get(girl)
    if letter in (None, "T"):
        return vm
    out = dict(vm)
    for name in vm:
        if name.startswith("SD_T"):
            own = "SD_" + letter + name[4:]
            if own in vm:
                out[name] = vm[own]
    return out


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    clips = client_clips()
    extra = extra_clips()
    if "--lip-only" not in argv:
        vm = build_map(clips, extra)
        json.dump(vm, open(MAP, "w", encoding="utf-8"), indent=0, sort_keys=True)
        ex = sum(1 for v in vm.values() if v >= EX_ID_BASE)
        print("voice map: %d names (%d Ex clips, %d NLPP clips) -> %s" % (len(vm), ex, len(vm) - ex, MAP))
    if "--map-only" in argv:
        return
    import lipsync
    import voice_pack
    reading = make_reader()
    texts = voice_texts()
    items = []
    for f in clips:
        t = texts.get(os.path.splitext(f)[0].upper())
        items.append((os.path.join(ec.CLIENT_VOICES, f), reading(t) if t else None))
    etexts = extra_texts()
    from_text = 0
    for p, r, name in extra:
        if name in etexts:
            items.append((p, reading(etexts[name])))
            from_text += 1
        else:
            items.append((p, lipsync.read_numbers(r) if r else None))
    print("clips %d (%d extra, %d of them read from their script text), with a kana reading %d"
          % (len(items), len(extra), from_text, sum(1 for i in items if i[1])))
    align = "--no-align" not in argv
    if "--lip-only" in argv:
        lp = os.path.join(OUT, "SystemData", "Lipsync", "lipsync_jpn_ex.lip")
        for src in (lp, os.path.join(OUT, "manifest.tsv")):
            if os.path.exists(src) and not os.path.exists(src + ".bak"):
                shutil.copyfile(src, src + ".bak")
        voice_pack.relip(OUT, items, align=align)
        return
    voice_pack.build(OUT, items, align=align)


if __name__ == "__main__":
    main(sys.argv[1:])
