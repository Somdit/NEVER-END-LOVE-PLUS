# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The arcade's script motion table (lpac.dll .data) and its link to NLPP."""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ARC, REPO, out

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
DLL = os.path.join(ARC, "modules", "lpac.dll")
ENTRY = 0x70
NLPP_IMG = os.path.join(local_paths.WORK, "nlpp", "img")


class PE:
    def __init__(self, path=DLL):
        d = self.d = open(path, "rb").read()
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        nsec = struct.unpack_from("<H", d, pe + 6)[0]
        optsz = struct.unpack_from("<H", d, pe + 20)[0]
        self.base = struct.unpack_from("<I", d, pe + 24 + 28)[0]
        self.secs = []
        for i in range(nsec):
            o = pe + 24 + optsz + 40 * i
            vs, va, rs, ra = struct.unpack_from("<IIII", d, o + 8)
            self.secs.append((va, vs, ra, rs))

    def off2va(self, off):
        for va, vs, ra, rs in self.secs:
            if ra <= off < ra + rs:
                return self.base + va + off - ra
        return None

    def va2off(self, v):
        for va, vs, ra, rs in self.secs:
            if self.base + va <= v < self.base + va + rs:
                return v - self.base - va + ra
        return None

    def cstr(self, v):
        o = self.va2off(v)
        if o is None:
            return None
        e = self.d.index(b"\0", o)
        return self.d[o:e].decode("cp932", "replace")

    def u32(self, off):
        return struct.unpack_from("<I", self.d, off)[0]


NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]+_\d\d_\d\d$")
FILE_RE = re.compile(r"^[mrn]_\d{4}$")


def _entry(pe, off):
    name = pe.cstr(pe.u32(off))
    if not name or not NAME_RE.match(name):
        return None
    slots = []
    for k in range(9):
        fp, face, z = struct.unpack_from("<Iii", pe.d, off + 4 + 12 * k)
        f = pe.cstr(fp) if fp else None
        if f is not None and not FILE_RE.match(f):
            return None
        slots.append((f, face, z))
    return name, slots


def read_table(pe=None):
    """[(name, [(file, face, z)] * 9)] in table order."""
    pe = pe or PE()
    key = pe.d.find(b"\0AN_WARAU_02_00\0") + 1
    ref = pe.d.find(struct.pack("<I", pe.off2va(key)))
    start = ref
    while _entry(pe, start - ENTRY):
        start -= ENTRY
    rows = []
    p = start
    while True:
        e = _entry(pe, p)
        if not e:
            break
        rows.append(e)
        p += ENTRY
    return rows


def girl_file(f, girl):
    """table file name -> the girl's file stem, e.g."""
    if f is None:
        return None
    if f[0] == "m":
        return girl + f[1:]
    return f


def nlpp_tables():
    """NLPP: script motion name -> [file name per block] (9 blocks)."""
    import json
    ml = open(os.path.join(NLPP_IMG, "d00", "04075_MotionList", "MotionList.mobin"), "rb").read()
    s2m = open(os.path.join(NLPP_IMG, "d00", "04075_MotionList", "Script2Motion.mobin"), "rb").read()
    files = [struct.unpack_from("<2h", ml, 4 * i) for i in range(len(ml) // 4)]
    rec2name = {}
    for line in open(os.path.join(NLPP_IMG, "index.tsv"), encoding="utf-8"):
        r = line.rstrip("\n").split("\t")
        if r[0].isdigit() and r[5] == "mot" and r[3] == "0":
            rec2name[int(r[0])] = r[4][:-4]
    names = json.load(open(os.path.join(local_paths.WORK, "consts.json"), encoding="utf-8"))["ScriptMotionList"]
    n_ids = len(s2m) // 4 // 9
    out_ = {}
    for name, mid in names.items():
        if mid >= n_ids:
            continue
        row = []
        for b in range(9):
            fi, face = struct.unpack_from("<2h", s2m, 4 * (b * n_ids + mid))
            row.append(rec2name.get(files[fi][0]) if 0 <= fi < len(files) else None)
        out_[name] = (mid, row)
    return out_


def main(argv):
    if not argv:
        print(__doc__)
        return
    if argv[0] == "dump":
        rows = read_table()
        nl = nlpp_tables()
        p = out("motion_table.tsv")
        with open(p, "w", encoding="utf-8") as f:
            f.write("name\tarc_m\tarc_r\tarc_n\tface_m\tnlpp_id\tnlpp_m\tnlpp_r\tnlpp_n\tarc_slots\n")
            for name, slots in rows:
                arc = [girl_file(slots[g][0], "mrn"[g]) for g in range(3)]
                mid, nrow = nl.get(name, ("", [None] * 9))
                f.write("\t".join([name] + [a or "" for a in arc] + [str(slots[0][1]), str(mid)] +
                                  [x or "" for x in nrow[:3]] +
                                  [" ".join("%s/%d" % (s[0], s[1]) for s in slots)]) + "\n")
        print("%d entries (%d also in NLPP's ScriptMotionList) -> %s" % (
            len(rows), sum(1 for n, _ in rows if n in nl), p))


if __name__ == "__main__":
    main(sys.argv[1:])
