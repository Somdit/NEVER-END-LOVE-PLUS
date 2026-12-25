# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The fashion-ticket pool of the school missions."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
SRC = os.path.join(HERE, "school_rewards.tsv")
OUT = os.path.join(local_paths.WP, "school_rewards.bin")
sys.path.insert(0, os.path.join(HERE, "..", "..", "nlpp"))

FORMAT = 1
ID_MAX = 512
KINDS = {"vr_event": 1, "outfit": 3, "hairstyle": 4, "card": 5}
GIRL_BIT = {"m": 1, "r": 2, "n": 4}
HDR = struct.Struct("<4sHHHH")
ROW = struct.Struct("<HBBIHHHBBI")


def load(path=SRC):
    rows = []
    for ln, line in enumerate(open(path, encoding="utf-8"), 1):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.rstrip("\n").split("\t")
        if len(f) < 8:
            raise SystemExit("%s:%d: %d fields" % (path, ln, len(f)))
        rid, status, kind, rarity, payload, girls, window, name = f[:8]
        win = None if window == "-" else tuple(int(x) for x in window.split("-"))
        rows.append(dict(id=int(rid), status=status, kind=kind, rarity=int(rarity), payload=int(payload), girls=girls,
                         window=win, name=name, line=ln))
    return rows


def pool(rows, girl, statuses=("available",)):
    """the rows a girl's draw can give."""
    return [r for r in rows if r["status"] in statuses and "mrn"[girl] in r["girls"]]


def validate(rows):
    import new_parts
    parts = {p["id"]: p["girl"] for p in new_parts.NEW_PARTS}
    errs, seen = [], set()
    for r in rows:
        at = "line %d id %d" % (r["line"], r["id"])
        if not 0 < r["id"] < ID_MAX or r["id"] in seen:
            errs.append(at + ": id must be unique, 1..%d" % (ID_MAX - 1))
        seen.add(r["id"])
        if r["status"] not in ("available", "planned", "retired"):
            errs.append(at + ": status")
        if r["status"] == "retired":
            continue
        if r["kind"] not in KINDS or r["rarity"] not in (2, 3, 4):
            errs.append(at + ": kind / rarity")
        if not r["girls"] or set(r["girls"]) - set(GIRL_BIT):
            errs.append(at + ": girls")
        if r["window"] and not all(101 <= w <= 1231 and 1 <= w % 100 <= 31 for w in r["window"]):
            errs.append(at + ": window MMDD-MMDD")
        if r["status"] != "available":
            continue
        k, p = r["kind"], r["payload"]
        if k == "vr_event" and not 510 <= p <= 513:
            errs.append(at + ": vr_event 510-513 (docs/research/every/every-vr-events.md)")
        if k == "outfit" and (p not in parts or len(r["girls"]) != 1 or GIRL_BIT[r["girls"]] != 1 << parts[p]):
            errs.append(at + ": outfit must be an appended part of tools/every/outfit/new_parts.py for that girl")
        if k == "hairstyle":
            errs.append(at + ": no hairstyle is built yet (every-head-feasibility.md 6.17)")
        if k == "card" and not 0 <= p < 198:
            errs.append(at + ": card index 0..197 (CardMaster order)")
    return errs


def pack(rows, rev):
    avail = [r for r in rows if r["status"] == "available"]
    strings = bytearray()
    body = bytearray()
    for r in avail:
        off = len(strings)
        strings += r["name"].encode("utf-8") + b"\0"
        w0, w1 = r["window"] or (0, 0)
        body += ROW.pack(r["id"], KINDS[r["kind"]], sum(GIRL_BIT[g] for g in r["girls"]), r["payload"],
                         w0, w1, off, r["rarity"], 0, 0)
    return HDR.pack(b"LPSR", FORMAT, rev, len(avail), len(strings)) + bytes(body) + bytes(strings)


def unpack(blob):
    magic, fmt, rev, n, _ = HDR.unpack_from(blob, 0)
    rows = {}
    for k in range(n):
        v = ROW.unpack_from(blob, HDR.size + k * ROW.size)
        rows[v[0]] = v[1:6] + (v[7],)
    return fmt, rev, rows


def main(argv):
    cmd = argv[0] if argv else "check"
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    rows = load()
    errs = validate(rows)
    old = open(out, "rb").read() if os.path.exists(out) else None
    old_rev = unpack(old)[1] if old else 0
    rev = int(argv[argv.index("--rev") + 1]) if "--rev" in argv else old_rev + (1 if cmd == "build" else 0)
    blob = pack(rows, max(rev, 1))
    if old:
        new = unpack(blob)[2]
        bad = [i for i, v in unpack(old)[2].items() if new.get(i) != v]
        if bad:
            errs.append("rows of the last .bin dropped or changed (ids are append-only): %s" % bad)
    for e in errs:
        print("ERROR", e)
    n = sum(1 for r in rows if r["status"] == "available")
    print("%d rows (%d available), rev %d; pool per girl m / r / n: %s" % (
        len(rows), n, max(rev, 1), " / ".join(str(len(pool(rows, g))) for g in range(3))))
    if errs:
        return 1
    if cmd == "build":
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "wb").write(blob)
        print("wrote", out, len(blob), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
