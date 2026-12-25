# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""NLPP's real 2D background mapping, read from code.bin and img.bin record 5."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
CODE = local_paths.CODE_BIN
CODE_BASE = 0x100000
IMG_DIR = os.path.join(local_paths.WORK, "nlpp", "img")
BGPARAM = os.path.join(IMG_DIR, "d00", "00005_BGParam", "BGParam.bgp")
PIC_TABLE = (0x7dae5c, 10001, 1076)
PIC_TABLE2 = (0x7dcffc, 20000, 197)
SPECIAL_SPOTS = set(range(37, 46)) | {116, 142, 168, 169, 219, 221, 222, 223} | set(range(483, 491))


def code():
    return open(CODE, "rb").read()


def pic_resources(data=None):
    """{picture id: (record, entry)}."""
    data = data or code()
    out = {}
    for addr, first, n in (PIC_TABLE, PIC_TABLE2):
        for i in range(n):
            a, res = struct.unpack_from("<II", data, addr - CODE_BASE + i * 8)
            if res >> 16 in (1, 2, 3) and res & 0xffff:
                out[first + i] = (res >> 16, (res & 0xffff) - 1)
    return out


def bg_rows():
    """[(row, spot as compared by the code, mask byte, raw 8 bytes)]."""
    d = open(BGPARAM, "rb").read()
    out = []
    for i in range(len(d) // 8):
        r = d[i * 8:i * 8 + 8]
        s = struct.unpack_from("<H", r)[0]
        if s >= 467:
            s = s + 4533 if s - 467 < 0xab else -1
        out.append((i, s, r[2], r))
    return out


def row_pic(row):
    return 10001 + row if row < 1015 else 18985 + row


def entry_names():
    out = {}
    for line in open(os.path.join(IMG_DIR, "index.tsv"), encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if f[0] in ("1", "2", "3"):
            out[(int(f[0]), int(f[3]))] = f[4]
    return out


def spot_pictures():
    """{spot: [(row, mask, picture id, (record, entry), name)]}."""
    res = pic_resources()
    names = entry_names()
    out = {}
    for row, spot, mask, _ in bg_rows():
        pic = row_pic(row)
        where = res.get(pic)
        out.setdefault(spot, []).append((row, mask, pic, where, names.get(where)))
    return out


def map_spots():
    """spots named by MapParam.bgp (197 rows of 19 bytes {s16 map id, u16 spot, ...}): the date map reaches them from code, whatever the scripts say."""
    d = open(os.path.join(os.path.dirname(BGPARAM), "MapParam.bgp"), "rb").read()
    return {struct.unpack_from("<H", d, i * 19 + 2)[0] for i in range(len(d) // 19)}


def script_spots():
    import re
    pat = re.compile(r"@setBackGround(?:NameOnly)?\(\s*(0x[0-9a-fA-F]+|\d+)")
    out = set()
    src = os.path.join(local_paths.WORK, "nlpp", "src")
    for d in os.listdir(src):
        for f in os.listdir(os.path.join(src, d)):
            if f.endswith(".txt"):
                for m in pat.finditer(open(os.path.join(src, d, f), encoding="utf-8", errors="replace").read()):
                    out.add(int(m.group(1), 0))
    return out


def candidates(sp=None):
    """spots that are safe to take over: internal = script numbering (<= 452), not a room / special spot, no literal script use, not on the date map, and every picture of the spot belongs to it alone."""
    sp = sp or spot_pictures()
    users = {}
    for s, rows in sp.items():
        for r in rows:
            users.setdefault(r[3], set()).add(s)
    used = script_spots() | map_spots()
    out = {}
    for s, rows in sorted(sp.items()):
        if s < 0 or s > 452 or s in SPECIAL_SPOTS or s in used:
            continue
        if any(r[3] is None or users[r[3]] != {s} for r in rows):
            continue
        out[s] = rows
    return out


def main(argv):
    sp = spot_pictures()
    if argv and argv[0] == "--candidates":
        for s, rows in candidates(sp).items():
            print("spot %3d: %s" % (s, " ".join("%02x:%s" % (r[1], r[4]) for r in rows)))
        return
    if argv and argv[0] == "--users":
        users = {}
        for s, rows in sp.items():
            for r in rows:
                users.setdefault(r[3], set()).add(s)
        shared = {k: v for k, v in users.items() if len(v) > 1}
        print(len(users), "entries used,", len(shared), "shared")
        return
    for s in [int(a) for a in argv] or sorted(sp):
        for row, mask, pic, where, name in sp.get(s, []):
            print("spot %4d row %4d mask %02x pic %5d -> %s %s" % (s, row, mask, pic, where, name))


if __name__ == "__main__":
    main(sys.argv[1:])
