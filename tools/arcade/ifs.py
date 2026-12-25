# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Konami IFS archives as used by LovePlus Arcade (data/img/**/*.ifs)."""
import os
import struct
import sys
import xml.etree.ElementTree as ET

MAGIC = 0x6CAD8F89


def unescape(name):
    out = []
    i = 0
    if len(name) > 1 and name[0] == "_" and name[1].isdigit():
        i = 1
    while i < len(name):
        c = name[i]
        if c == "_" and i + 1 < len(name):
            d = name[i + 1]
            if d == "E":
                out.append(".")
                i += 2
                continue
            if d == "D":
                out.append("-")
                i += 2
                continue
            if d == "_":
                out.append("_")
                i += 2
                continue
        out.append(c)
        i += 1
    return "".join(out)


class IFS:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            head = f.read(0x14)
            magic, ver, nver, ts, tree, dstart = struct.unpack(">IHHIII", head)
            if magic != MAGIC:
                raise ValueError("not an IFS: %s" % path)
            if ver != 1:
                raise ValueError("IFS version %d not supported: %s" % (ver, path))
            self.version = ver
            self.data_start = dstart
            manifest = f.read(dstart - 0x14)
        manifest = manifest.split(b"\0", 1)[0].decode("cp932")
        root = ET.fromstring(manifest)
        self.files = []
        self._walk(root, "")

    def _walk(self, node, prefix):
        for ch in node:
            name = unescape(ch.tag)
            typ = ch.get("__type")
            if typ == "3s32":
                off, size, ts = (int(x) for x in ch.text.split())
                self.files.append((prefix + name, off, size, ts))
            else:
                self._walk(ch, prefix + name + "/")

    def read(self, entry):
        _, off, size, _ = entry
        with open(self.path, "rb") as f:
            f.seek(self.data_start + off)
            return f.read(size)

    def get(self, name):
        for e in self.files:
            if e[0] == name or e[0].endswith("/" + name):
                return self.read(e)
        raise KeyError(name)

    def items(self):
        with open(self.path, "rb") as f:
            for e in self.files:
                f.seek(self.data_start + e[1])
                yield e[0], f.read(e[2])


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd, path = argv[0], argv[1]
    ifs = IFS(path)
    if cmd == "list":
        for name, off, size, ts in ifs.files:
            print("%10d %10d  %s" % (off, size, name))
        print("%d files" % len(ifs.files))
    elif cmd == "extract":
        outdir = argv[2]
        sub = argv[3] if len(argv) > 3 else ""
        n = 0
        for name, data in ifs.items():
            if sub and sub not in name:
                continue
            p = os.path.join(outdir, name)
            os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
            n += 1
        print("extracted %d files to %s" % (n, outdir))


if __name__ == "__main__":
    main(sys.argv[1:])
