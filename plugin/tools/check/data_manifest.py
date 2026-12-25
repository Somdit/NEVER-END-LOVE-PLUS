# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""sdmc:/lpdlc/manifest.txt."""
import os
import sys
import zlib

NAME = "manifest.txt"
VERSION = 1
CHECKED = (
    "ui/fashion.bin",
    "ui/coord.bin",
    "ui/texts.bin",
    "cards/growth.bin",
)
HEADER = "# lpdlc data manifest %d: crc32 size path" % VERSION


def entry(path):
    """(crc32, size) of a file."""
    data = open(path, "rb").read()
    return zlib.crc32(data) & 0xffffffff, len(data)


def read(folder):
    """{path: (crc32, size)} of folder/manifest.txt."""
    path = os.path.join(folder, NAME)
    if not os.path.isfile(path):
        return None
    out = {}
    for n, line in enumerate(open(path, encoding="ascii").read().splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split(" ")
        if len(parts) != 3 or len(parts[0]) != 8 or not parts[1].isdigit():
            raise ValueError("%s line %d: %r" % (NAME, n, line))
        out[parts[2]] = (int(parts[0], 16), int(parts[1]))
    return out


def _write(folder, entries):
    lines = [HEADER] + ["%08x %d %s" % (entries[rel][0], entries[rel][1], rel) for rel in CHECKED if rel in entries]
    path = os.path.join(folder, NAME)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    return path


def write(folder, log=print):
    """folder/manifest.txt listing every CHECKED file the folder holds."""
    entries = {rel: entry(os.path.join(folder, *rel.split("/"))) for rel in CHECKED
               if os.path.isfile(os.path.join(folder, *rel.split("/")))}
    path = _write(folder, entries)
    log("%s: %d files (%s)" % (path, len(entries), ", ".join(sorted(entries)) or "none"))
    return path


def check(folder):
    """problems of folder's CHECKED files against its manifest: no manifest, a listed file missing or different, a file the manifest does not list."""
    try:
        entries = read(folder)
    except ValueError as e:
        return [str(e)]
    if entries is None:
        return ["%s is missing (data_manifest.py write %s)" % (NAME, folder)]
    probs = []
    for rel, (crc, size) in sorted(entries.items()):
        if rel not in CHECKED:
            probs.append("%s: listed, but the plugin does not check it" % rel)
            continue
        p = os.path.join(folder, *rel.split("/"))
        if not os.path.isfile(p):
            probs.append("%s: listed, but missing" % rel)
            continue
        got = entry(p)
        if got != (crc, size):
            probs.append("%s: %d bytes crc %08x, the manifest says %d bytes crc %08x" % (rel, got[1], got[0], size, crc))
    for rel in CHECKED:
        if rel not in entries and os.path.isfile(os.path.join(folder, *rel.split("/"))):
            probs.append("%s: present, but not in %s (the plugin refuses it)" % (rel, NAME))
    return probs


def main(argv):
    if len(argv) != 3 or argv[1] not in ("write", "check"):
        print(__doc__)
        return 2
    folder = argv[2]
    if not os.path.isdir(folder):
        print("FAIL: %s is not a folder" % folder)
        return 1
    if argv[1] == "write":
        write(folder)
        return 0
    probs = check(folder)
    for p in probs:
        print("FAIL " + p)
    if not probs:
        print("ok   %s: %d files match" % (os.path.join(folder, NAME), len(read(folder))))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
