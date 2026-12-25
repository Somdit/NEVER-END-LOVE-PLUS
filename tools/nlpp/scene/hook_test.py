# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Builds a new LovePlus mode scene."""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(local_paths.WORK, "nlpp", "src")
EVERY = os.path.join(local_paths.WORK, "scripts")
GIRL_PREFIX = {"t": "tkn", "k": "kby", "a": "ang"}


def hook_source(text, stem, blocks, target, p):
    """Insert the call before the final exit of each chosen block's main section."""
    cond = "1 == 1" if p == 1 else "@getRandom(%d) == 0" % p
    hook = "\tif %s\n\t\tcall %%%s\n\tend\n" % (cond, target)
    for b in blocks:
        head = "%%%s_%s_0\n" % (stem, b)
        i = text.index(head)
        j = text.index("\texit\n", i)
        text = text[:j] + hook + text[j:]
    return text


def run(args):
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True, encoding="utf-8")
    out = (r.stdout + r.stderr).strip()
    if r.returncode:
        raise SystemExit("failed: %s\n%s" % (" ".join(args), out))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--girl", default="t", choices="tka")
    ap.add_argument("--scene", default=None, help="EVERY script name (default <girl>_kp03_301_0010_0)")
    ap.add_argument("--p", type=int, default=4)
    ap.add_argument("--blocks", default="0002")
    ap.add_argument("--file", type=int, default=200)
    ap.add_argument("--out", default=os.path.join(local_paths.WORK, "nlpp", "build", "hooktest"))
    a = ap.parse_args()

    stem = "%s057" % a.girl
    new = "%s%03d" % (a.girl, a.file)
    scene = a.scene or "%s_kp03_301_0010_0" % GIRL_PREFIX[a.girl]
    blocks = ["%04d" % i for i in range(10)] if a.blocks == "all" else a.blocks.split(",")
    target = "%s_0000_0" % new
    compile_py = os.path.join(HERE, "..", "script", "compile.py")

    for variant in ns.VARIANTS:
        out = os.path.join(a.out, variant)
        os.makedirs(out, exist_ok=True)
        src = os.path.join(SRC, variant, stem + ".txt")
        text = hook_source(open(src, encoding="utf-8").read(), stem, blocks, target, a.p)
        open(os.path.join(out, stem + ".txt"), "w", encoding="utf-8", newline="\n").write(text)
        shutil.copy(os.path.join(SRC, variant, stem + ".csv"), os.path.join(out, stem + ".csv"))
        print(run([compile_py, os.path.join(out, stem + ".txt"), "--out", out]))
        shutil.copy(os.path.join(EVERY, scene + ".txt"), os.path.join(out, "scene.txt"))
        shutil.copy(os.path.join(EVERY, scene + ".csv"), os.path.join(out, "scene.csv"))
        print(run([compile_py, os.path.join(out, "scene.txt"), "--out", out, "--stem", new,
                   "--auto-keys", new, "--compat", "--every-voices",
                   "--keymap", os.path.join(out, new + "_keymap.json")]))
        for f in ("scene.txt", "scene.csv"):
            os.remove(os.path.join(out, f))
    print("hooked %s blocks %s -> %%%s (p = 1/%d); scene %s" % (stem, ",".join(blocks), target, a.p, scene))
    print("install: copy <out>/<variant>/%s.{sbin2,dbin2} and %s.{sbin2,dbin2} to "
          "romfs/script/bin/<variant>/" % (stem, new))


if __name__ == "__main__":
    main()
