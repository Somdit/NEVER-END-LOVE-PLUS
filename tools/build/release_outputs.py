# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The release build's installed files by sha1."""
import fnmatch
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
REFERENCE = os.path.join(HERE, "manifests", "release_outputs.json")
TID = "00040000000F4E00"
TITLE = "luma/titles/%s/" % TID
CARD_FILES = ("lpdlc/cards/c[0-9][0-9][0-9].bin", "lpdlc/cards/thumbs.bin", "lpdlc/ui/school_cardart.pak",
              "lpdlc/ui/school_text.pak", "lpdlc/ui/growth_text.pak", "lpdlc/ui/plan_text.pak",
              "lpdlc/ui/cmode_bg.pak",
              TITLE + "romfs/Plus/Sound/stream/EVR_CV_*.bcstm")
CARD = "card"


class OutputsError(Exception):
    pass


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def is_card(name):
    return any(fnmatch.fnmatchcase(name, pat) for pat in CARD_FILES)


def installed(out, man=None):
    """{SD path: file under out} of the release build in out (install.package without the plugin)."""
    if man is None:
        try:
            with open(os.path.join(out, "build.json"), encoding="utf-8") as f:
                man = json.load(f)
        except (OSError, ValueError) as e:
            raise OutputsError("no build in %s (%s)" % (out, e))
    files = {}
    for rel in man["files"]:
        r = rel.replace(os.sep, "/")
        if r == "exefs/code.ips":
            files[TITLE + "code.ips"] = os.path.join(out, rel)
        elif r.startswith("romfs/"):
            files[TITLE + r] = os.path.join(out, rel)
    sd = os.path.join(out, "sdmc", "lpdlc")
    for r, _, fs in os.walk(sd):
        for f in fs:
            p = os.path.join(r, f)
            files["lpdlc/" + os.path.relpath(p, sd).replace(os.sep, "/")] = p
    return files


def listing(out, man=None):
    """{SD path: sha1, or CARD for a card file}."""
    return {name: CARD if is_card(name) else sha1(p) for name, p in sorted(installed(out, man).items())}


def write(out, path=REFERENCE):
    have = listing(out)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"note": "the release build's installed files (tools/build/release_outputs.py); "
                           "card files by name only", "files": have}, f, indent=0, sort_keys=True)
        f.write("\n")
    return have


def compare(want, have):
    """-> (missing, extra, different) lists of SD paths."""
    missing = sorted(n for n in want if n not in have)
    extra = sorted(n for n in have if n not in want)
    different = sorted(n for n in want if n in have and want[n] != have[n])
    return missing, extra, different


def check(out, log=print, man=None, path=REFERENCE, strict=True):
    """out's files against the reference."""
    if not os.path.isfile(path):
        log("release outputs: no %s to compare with" % os.path.relpath(path, ROOT))
        return None
    want = json.load(open(path, encoding="utf-8"))["files"]
    have = listing(out, man)
    missing, extra, different = compare(want, have)
    if missing or extra or (different and strict):
        lines = ["%s %s" % (kind, n) for kind, names in (("missing", missing), ("extra", extra),
                                                         ("different", different)) for n in names]
        raise OutputsError("the build is not the reference release (%d missing, %d extra, %d different):\n  %s"
                           % (len(missing), len(extra), len(different), "\n  ".join(lines[:20])))
    cards = sum(1 for v in want.values() if v == CARD)
    if different:
        log("release outputs: all %d files are there; %d of them not byte for byte the reference's (rounding in the "
            "image work): %s" % (len(want), len(different), ", ".join(different[:20])))
    else:
        log("release outputs: the %d files are the reference's (%d card files from the player's own art and voices "
            "not compared)" % (len(want), cards))
    return different


def main(argv):
    if len(argv) == 2 and argv[0] == "write":
        have = write(argv[1])
        print("%s: %d files" % (REFERENCE, len(have)))
        return 0
    if len(argv) == 2 and argv[0] == "check":
        try:
            check(argv[1])
            return 0
        except OutputsError as e:
            print("ERROR:", e)
            return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
