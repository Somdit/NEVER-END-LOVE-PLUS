# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""How much of EVERY's script content can go into NLPP with voices."""
import collections
import csv
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns

WORK = local_paths.WORK
SCRIPTS = os.path.join(WORK, "scripts")
CLIENT_VOICES = os.path.join(WORK, "sd", "lpe", "voice")
COMPARE = os.path.join(WORK, "nlpp", "build", "every_compare.json")
NLPP_SRC = os.path.join(WORK, "nlpp", "src", "script")

GIRLS = ("tkn", "kby", "ang")


def category(stem):
    """tkn_kp03_301_0010_0 -> kp03, ang02_ss05_202_0001_1 -> ss05, t072_0085_0 -> nlpp-t, ang_premium-event-vr_222_0013_0 -> premium-event-vr."""
    if re.match(r"^[tka]\d{3}_", stem):
        return "nlpp-" + stem[0]
    parts = stem.split("_")
    if parts[0].rstrip("0123456789") in GIRLS:
        parts = parts[1:]
    return parts[0] if parts else stem


def girl(stem):
    p = stem[:3]
    if p in GIRLS:
        return p
    return {"t": "tkn", "k": "kby", "a": "ang"}.get(stem[0], "?")


def read_rows(path):
    if not os.path.exists(path):
        return []
    text = open(path, encoding="utf-8-sig").read().replace("\r\r\n", "\n")
    return [r for r in csv.reader(text.splitlines()) if r and r[0].startswith("TXN")]


def nlpp_texts():
    out = set()
    for p in glob.glob(os.path.join(NLPP_SRC, "*.csv")):
        for r in read_rows(p):
            if len(r) > 2:
                out.add(r[2].strip())
    return out


def nlpp_block_voices():
    """SD_T127_0067_0 -> NLPP clip, for blocks whose rows carry exactly one voice."""
    per_block = collections.defaultdict(list)
    for p in glob.glob(os.path.join(NLPP_SRC, "*.csv")):
        for r in read_rows(p):
            m = re.match(r"TXN_([TKAP]\d{3}_\d{4}_\d)_\d{3}$", r[0])
            if not m:
                continue
            per_block[m.group(1)] += [r[k].strip() for k in range(3, len(r), 2) if r[k].strip().startswith("NLPV_")]
    return {"SD_" + b: int(v[0][5:]) for b, v in per_block.items() if len(v) == 1}


def main(argv):
    client = {os.path.splitext(f)[0].upper() for f in os.listdir(CLIENT_VOICES)}
    paired = set(json.load(open(COMPARE, encoding="utf-8"))["voice_map"])
    by_name = nlpp_block_voices()
    known_text = nlpp_texts()
    cats = collections.defaultdict(collections.Counter)
    per_script = {}
    for path in sorted(glob.glob(os.path.join(SCRIPTS, "*.txt"))):
        stem = os.path.splitext(os.path.basename(path))[0]
        if stem.upper().startswith(("EVS_", "SD_")):
            continue
        src = open(path, encoding="utf-8-sig", errors="replace").read()
        if not src.lstrip().startswith(("%", "//")):
            continue
        rows = {r[0]: r for r in read_rows(os.path.splitext(path)[0] + ".csv")}
        shown = re.findall(r"\b(TXN_[A-Z0-9_\-]+)", src)
        voices = re.findall(r"^\s*voice>\s*(\S+)", src, re.M)
        new_lines = 0
        for t in shown:
            r = rows.get(t)
            if r is None:
                continue
            if len(r) > 2 and r[2].strip() not in known_text:
                new_lines += 1
            voices += [r[k].strip() for k in range(3, len(r), 2) if r[k].strip().upper().startswith("SD_")]
        c = collections.Counter()
        c["scripts"] = 1
        c["lines"] = len(shown)
        c["new_lines"] = new_lines
        for v in voices:
            v = v.upper()
            c["voices"] += 1
            c["client" if v in client else "nlpp" if v in paired or v in by_name else "missing"] += 1
        key = (category(stem), girl(stem))
        cats[key].update(c)
        per_script[stem] = dict(c)
    order = sorted(cats, key=lambda k: (-sum(cats[x]["lines"] for x in cats if x[0] == k[0]), k))
    print("%-22s %-4s %7s %7s %7s %7s %7s %7s %7s" % ("category", "girl", "scripts", "lines", "new",
                                                      "voices", "client", "nlpp", "missing"))
    tot = collections.Counter()
    for k in order:
        c = cats[k]
        tot.update(c)
        print("%-22s %-4s %7d %7d %7d %7d %7d %7d %7d" % (k[0], k[1], c["scripts"], c["lines"], c["new_lines"],
                                                          c["voices"], c["client"], c["nlpp"], c["missing"]))
    print("%-22s %-4s %7d %7d %7d %7d %7d %7d %7d" % ("total", "", tot["scripts"], tot["lines"], tot["new_lines"],
                                                      tot["voices"], tot["client"], tot["nlpp"], tot["missing"]))
    if "--json" in argv:
        json.dump(per_script, open(argv[argv.index("--json") + 1], "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main(sys.argv)
