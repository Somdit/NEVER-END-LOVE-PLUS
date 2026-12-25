# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Compiles the converted LovePlus Arcade scripts."""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import nlpscript as ns
import compile as cc

WORK = local_paths.WORK
VOICE_MAP = os.path.join(WORK, "nlpp", "dlc", "every", "voice_map.json")
OUT = os.path.join(WORK, "nlpp", "dlc", "arcade", "romfs", "script", "bin")


def main():
    vm = json.load(open(VOICE_MAP, encoding="utf-8"))
    built = {}
    for src in sorted(glob.glob(os.path.join(WORK, "arcade", "*", "src", "*.txt"))):
        stem = os.path.splitext(os.path.basename(src))[0]
        csvp = os.path.splitext(src)[0] + ".csv"
        ctx = cc.Context(vm, strict_voices=True)
        res = cc.compile_text(open(src, encoding="utf-8").read(),
                              cc.read_csv(csvp) if os.path.exists(csvp) else [], ctx, plain=True)
        built[stem] = res
        print("%s: %d blocks, %d+%d bytes" % (stem, len(res["blocks"]), len(res["sbin"]), len(res["dbin"])))
    for variant in ns.VARIANTS:
        od = os.path.join(OUT, variant)
        os.makedirs(od, exist_ok=True)
        for stem, res in built.items():
            open(os.path.join(od, stem + ".sbin2"), "wb").write(res["sbin"])
            open(os.path.join(od, stem + ".dbin2"), "wb").write(res["dbin"])
    print("written to", OUT)


if __name__ == "__main__":
    main()
