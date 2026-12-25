# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Arcade event scripts (data/img/script/*.ifs, script/minigame/*.ifs)."""
import collections
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA, out
from ifs import IFS

SCRIPT_DIR = os.path.join(DATA, "img", "script")


def script_archives():
    files = sorted(glob.glob(os.path.join(glob.escape(SCRIPT_DIR), "*.ifs")))
    files += sorted(glob.glob(os.path.join(glob.escape(SCRIPT_DIR), "minigame", "*.ifs")))
    return files


def iter_scripts():
    """Yield (archive stem, entry path, text)."""
    for p in script_archives():
        stem = os.path.splitext(os.path.basename(p))[0]
        for name, data in IFS(p).items():
            yield stem, name, decode(data)


def decode(data):
    """Most scripts are Shift-JIS."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    lines = []
    for ln in data.split(b"\n"):
        try:
            lines.append(ln.decode("utf-8"))
        except UnicodeDecodeError:
            lines.append(ln.decode("cp932", errors="replace"))
    return "\n".join(lines)


CMD = re.compile(r"^\s*@(\w+)\s*(.*)$")


def main(argv):
    cmd = argv[0] if argv else "extract"
    if cmd == "extract":
        n = 0
        for stem, name, text in iter_scripts():
            with open(out("script", stem, name), "w", encoding="utf-8") as f:
                f.write(text)
            n += 1
        print("%d scripts" % n)
    elif cmd == "commands":
        hist = collections.Counter()
        example = {}
        for stem, name, text in iter_scripts():
            for line in text.splitlines():
                m = CMD.match(line)
                if m:
                    hist[m.group(1)] += 1
                    example.setdefault(m.group(1), (stem + "/" + name, m.group(2)[:90]))
        for k, v in hist.most_common():
            print("%6d %-28s %s  | %s" % (v, k, example[k][1], example[k][0]))
    elif cmd == "lines":
        import parse_lines
        parse_lines.main()


if __name__ == "__main__":
    main(sys.argv[1:])
