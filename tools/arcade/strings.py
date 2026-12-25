# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Printable strings of a binary (ASCII and Shift-JIS), with file offsets."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import ARC

PAT = re.compile(rb"(?:[\x20-\x7e]|[\x81-\x84\x88-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc])+")
DBCS = re.compile(rb"[\x81-\x84\x88-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]")


def strings(data, minlen=5):
    for m in PAT.finditer(data):
        s = m.group(0)
        if len(s) < minlen:
            continue
        nd = len(DBCS.findall(s))
        if 0 < nd < 3 and nd * 2 != len(s) and len(s) - 2 * nd < max(minlen, 8):
            continue
        try:
            t = s.decode("cp932")
        except UnicodeDecodeError:
            continue
        yield m.start(), t


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = None
    if "--out" in argv:
        i = argv.index("--out")
        out = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    path = argv[0] if os.path.isabs(argv[0]) else os.path.join(ARC, argv[0])
    minlen = int(argv[1]) if len(argv) > 1 else 5
    filt = argv[2] if len(argv) > 2 else None
    data = open(path, "rb").read()
    lines = ["%08x %s\n" % (off, t) for off, t in strings(data, minlen) if not filt or filt in t]
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(lines)
    else:
        sys.stdout.writelines(lines)


if __name__ == "__main__":
    main(sys.argv[1:])
