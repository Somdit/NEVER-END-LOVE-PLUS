# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The DLC's hooks."""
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
import compile as cc
import hook_test

DLC = os.path.join(local_paths.WORK, "nlpp", "dlc")
KEYMAP = os.path.join(DLC, "every", "keymap.json")
OUT = os.path.join(DLC, "hooks", "romfs", "script", "bin")
GIRLS = {"t": "tkn", "k": "kby", "a": "ang"}
PICKER = 298
TALK = re.compile(r"^(tkn|kby|ang)\d*_kp03_[239]\d\d_\d{4}_\d$")
MURMUR = re.compile(r"^(tkn|kby|ang)\d*_kp03_9\d\d_\d{4}_\d$")


def picker(g, keys, pattern=TALK):
    names = sorted(n for n in keys if pattern.match(n) and n.startswith(GIRLS[g]))
    lines = ["//@stem dir=script stem=%s%03d" % (g, PICKER), "%%%s%03d_0000_0" % (g, PICKER),
             "\tcase @getRandom(%d)" % len(names)]
    for i, n in enumerate(names):
        lines += ["\twhen %d" % i, "\t\tcall %%%s" % keys[n]]
    lines += ["\tend", "\texit"]
    return "\n".join(lines) + "\n", len(names)


def main(argv):
    p = int(argv[argv.index("--p") + 1]) if "--p" in argv else 3
    today = "--today-test" in argv
    pattern = MURMUR if "--murmurs-only" in argv else TALK
    keys = json.load(open(KEYMAP, encoding="utf-8"))["keys"]
    for variant in ns.VARIANTS:
        od = os.path.join(OUT, variant)
        os.makedirs(od, exist_ok=True)
        for f in glob.glob(os.path.join(od, "*")):
            os.remove(f)
        for g in GIRLS:
            text, n = picker(g, keys, pattern)
            res = cc.compile_text(text, [], cc.Context(), plain=True)
            open(os.path.join(od, "%s%03d.sbin2" % (g, PICKER)), "wb").write(res["sbin"])
            open(os.path.join(od, "%s%03d.dbin2" % (g, PICKER)), "wb").write(res["dbin"])
            prog = g + "954"
            src = os.path.join(hook_test.SRC, variant, prog)
            hook = r"\1if @getRandom(%d) == 0\n\1\tcall %%%s%03d_0000_0\n\1end\n\1\2" % (p, g, PICKER)
            if today:
                hook = r"\1call %%%s520_0000_0\n" % g + hook
            text, m = re.subn(r"^(\t+)(case @getRandom\()", hook,
                              open(src + ".txt", encoding="utf-8").read(), flags=re.M)
            res = cc.compile_text(text, cc.read_csv(src + ".csv"), cc.Context())
            open(os.path.join(od, prog + ".sbin2"), "wb").write(res["sbin"])
            open(os.path.join(od, prog + ".dbin2"), "wb").write(res["dbin"])
            if variant == "script":
                print("%s%03d: %d EVERY talks; %s: %d murmur picks call it with p = 1/%d" % (
                    g, PICKER, n, prog, m, p))
    print("written to", OUT)


if __name__ == "__main__":
    main(sys.argv[1:])
