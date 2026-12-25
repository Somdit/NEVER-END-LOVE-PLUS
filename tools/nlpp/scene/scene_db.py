# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ scene-selection database (img.bin record 5379, the raw `TBIN`)."""
import collections
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns

TBIN = os.path.join(local_paths.WORK, "nlpp", "img", "d02", "05379_TBIN.tbin")
CODE = local_paths.CODE_BIN
GIRLS = ("tkn", "kby", "ang")

FORMATTED = (
    "condition_057%s_love_plus_talk_%03d",
    "condition_040%s_love_plus_%03d",
    "condition_954%s_program_%03d",
)

OPS = {0: "==", 1: "!=", 2: ">=", 3: "<=", 4: ">", 5: "<"}

COND_TYPES = {
    0x00: "always",
    0x06: "girlfriend: 0 none (friend part), 1 Manaka, 2 Rinko, 3 Nene (0x406830)",
    0x12: "t-script seen flag (value = state << 32 | LP2_FLAG_BIT_SCRIPT_T*)",
    0x13: "Manaka bit flag (0x01xxxxxx; value = state << 32 | id)",
    0x14: "byte flag (value low 32 bits = U8 flag id) OP value bits 32-39 (0x406a0c)",
    0x16: "k-script seen flag",
    0x17: "Rinko bit flag (0x02xxxxxx)",
    0x18: "byte flag (as 0x14)",
    0x1a: "a-script seen flag",
    0x1b: "Nene bit flag (0x03xxxxxx)",
    0x1c: "byte flag (as 0x14)",
    0x1e: "p-script seen flag",
    0x1f: "common bit flag (0x04xxxxxx)",
    0x20: "byte flag (as 0x14)",
    0x23: "time band of the query time: same codes as 0x2e (hour at context +0xf)",
    0x24: "month 1-12 of the query date (context +0xc)",
    0x25: "week index of the query date: month*5 + week of month - 6 (0x4070a8; formula partly inferred)",
    0x28: "calendar event (0..0x80) is today (op 0) / is not (op 1) (0x405f54, ids: docs/nlpp-events.md)",
    0x29: "calendar event, negated 0x28 (0x408504)",
    0x2c: "day type of the query date (0x40bcd4, as 0x32)",
    0x2d: "season of the game date: 0 Mar-May, 1 Jun-Aug, 2 Sep-Nov, 3 Dec-Feb (0x70d52c)",
    0x2e: "time-of-day band of the game clock (0x70d4d0 + 0x72a85c)",
    0x32: "weekday of the game date (0x733340; values >6 are groups, 0x40bcd4)",
    0x44: "Manaka level 0-4 (points -> thresholds, 0x726a30)",
    0x45: "Rinko level 0-4",
    0x46: "Nene level 0-4",
    0xe2: "per-girl daily byte counter (value bits 32+ = girl 0-2; U8 0x01000018/0x0200001a/0x03000017)",
    0xe3: "per-girl daily byte counter: walks to school today (U8 0x01000019/0x0200001b/0x03000018)",
    0xe4: "byte flag 0x04000815 (raised by each walk / cafe talk scene)",
}

LMB_DIR = os.path.join(local_paths.WORK, "nlpp", "img", "d00", "04073_conditionvoice_0")


def fnv1(s):
    h = 0x811c9dc5
    for c in s.encode():
        h = ((h * 0x01000193) & 0xFFFFFFFF) ^ c
    return h


def key_to_name(k):
    return ns.key_name(k.to_bytes(8, "big"))


class SceneDb:
    def __init__(self, path=TBIN):
        b = open(path, "rb").read()
        self.raw = b
        self.chunks = {}
        o = 0
        while o + 8 <= len(b):
            tag = b[o:o + 4]
            if tag == b"\0\0\0\0":
                break
            if tag == b"STAT":
                o += 8
                continue
            size = struct.unpack_from("<I", b, o + 4)[0]
            self.chunks[tag.decode()] = (o + 8, size)
            o += 8 + size
        so, ss = self.chunks["SINF"]
        self.sinf = [struct.unpack_from("<QIh", b, so + i * 16) for i in range(ss // 16)]
        co, cs = self.chunks["COND"]
        self.cond = [struct.unpack_from("<HHQ", b, co + i * 12) for i in range(cs // 12)]
        po, ps = self.chunks["NPOS"]
        self.npos = [struct.unpack_from("<II", b, po + i * 8) for i in range(ps // 8)]
        no, nsz = self.chunks["NODE"]
        self.node = [struct.unpack_from("<5H", b, no + i * 10) for i in range(nsz // 10)]
        uo, us = self.chunks["U16B"]
        self.u16 = struct.unpack_from("<%dH" % (us // 2), b, uo)
        self.names = {}

    def load_names(self, code_path=CODE):
        """Resolve NPOS hashes: UTF-16 'condition_...' literals in code.bin plus the snprintf families in FORMATTED."""
        cands = set()
        if code_path and os.path.exists(code_path):
            data = open(code_path, "rb").read()
            pat = re.compile(rb"c\x00o\x00n\x00d\x00i\x00t\x00i\x00o\x00n\x00_\x00(?:[ -~]\x00)+")
            for m in pat.finditer(data):
                cands.add(m.group(0).decode("utf-16le"))
        for fmt in FORMATTED:
            for g in GIRLS:
                for i in range(1000):
                    cands.add(fmt % (g, i))
        hashes = {h for h, _ in self.npos}
        for c in cands:
            h = fnv1(c)
            if h in hashes:
                self.names[h] = c
        return self.names

    def name_of(self, h):
        return self.names.get(h, "?%08x" % h)

    def root(self, name_or_hash):
        if isinstance(name_or_hash, str) and not name_or_hash.startswith("?"):
            h = fnv1(name_or_hash)
        elif isinstance(name_or_hash, str):
            h = int(name_or_hash[1:], 16)
        else:
            h = name_or_hash
        for hh, off in self.npos:
            if hh == h:
                return off // 10
        return None

    def walk(self, root):
        out = []

        def rec(idx, depth):
            n = self.node[root + idx]
            out.append((depth, root + idx, n))
            c = n[3]
            while c:
                rec(c, depth + 1)
                c = self.node[root + c][4]

        i = 0
        while True:
            rec(i, 0)
            i = self.node[root + i][4]
            if not i:
                break
        return out

    def scripts_of(self, n):
        return [self.u16[n[2] + j] for j in range(n[1])]

    def cond_str(self, ci):
        t, op, v = self.cond[ci]
        s = "c%d:T%#x %s %#x" % (ci, t, OPS.get(op, "op%d" % op), v)
        if t in COND_TYPES and t != 0:
            s += " [%s]" % COND_TYPES[t].split(" (")[0]
        return s

    def sinf_str(self, si):
        k, flag, prio = self.sinf[si]
        return "%s(p%d)" % (key_to_name(k), prio)

    def stems_under(self, root):
        st = collections.Counter()
        for _, _, n in self.walk(root):
            for si in self.scripts_of(n):
                st[key_to_name(self.sinf[si][0])[:4]] += 1
        return st


def keyword_table(girl, lmb_dir=LMB_DIR):
    """LovePlus-mode talk table keyword_<girl>.lmb (img.bin record 4073, girl 0/1/2): {u32 n, n x 88-byte entries}."""
    b = open(os.path.join(lmb_dir, "keyword_%d.lmb" % girl), "rb").read()
    n = struct.unpack_from("<I", b, 0)[0]
    out = []
    for i in range(n):
        e = b[4 + i * 88:4 + (i + 1) * 88]
        tid = struct.unpack_from("<H", e, 0)[0]
        lo, hi = struct.unpack_from("<II", e, 0x10)
        k = (hi << 32) | lo
        out.append((tid, key_to_name(k) if k else None, e))
    return out


def main(argv):
    path, code = TBIN, CODE
    depth = 99
    args = []
    i = 0
    while i < len(argv):
        if argv[i] == "--tbin":
            path = argv[i + 1]; i += 2; continue
        if argv[i] == "--code":
            code = argv[i + 1]; i += 2; continue
        if argv[i] == "--depth":
            depth = int(argv[i + 1]); i += 2; continue
        args.append(argv[i]); i += 1
    db = SceneDb(path)
    db.load_names(code)
    cmd = args[0] if args else "summary"

    if cmd == "summary":
        print("SINF %d, COND %d, NPOS %d (%d named), NODE %d, U16B %d" % (
            len(db.sinf), len(db.cond), len(db.npos), len(db.names), len(db.node), len(db.u16)))
        rows = []
        for h, off in db.npos:
            r = off // 10
            nodes = db.walk(r)
            nscr = sum(n[1] for _, _, n in nodes)
            st = db.stems_under(r)
            rows.append((db.name_of(h), r, len(nodes), nscr,
                         " ".join("%s:%d" % kv for kv in st.most_common(6))))
        rows.sort(key=lambda x: (x[0].startswith("?"), x[0]))
        for row in rows:
            print("%-48s node %6d  nodes %4d  scripts %5d  %s" % row)
        return

    if cmd == "tree":
        target = args[1]
        try:
            target = int(target, 16) if re.fullmatch(r"[0-9a-fA-F]{8}", target) else target
        except ValueError:
            pass
        r = db.root(target)
        if r is None:
            print("no such name/hash")
            return
        for d, idx, n in db.walk(r):
            if d > depth:
                continue
            scr = db.scripts_of(n)
            s = " ".join(db.sinf_str(x) for x in scr[:12]) + (" ...+%d" % (len(scr) - 12) if len(scr) > 12 else "")
            print("%s[%d] %s  %s" % ("  " * d, idx - r, db.cond_str(n[0]), s))
        return

    if cmd == "script":
        want = args[1]
        hits = [i for i, (k, _, _) in enumerate(db.sinf) if key_to_name(k).startswith(want)]
        print("SINF entries:", [(i, db.sinf_str(i), hex(db.sinf[i][1])) for i in hits[:20]])
        hs = set(hits)
        for h, off in db.npos:
            r = off // 10
            for d, idx, n in db.walk(r):
                if hs & set(db.scripts_of(n)):
                    print(db.name_of(h), "node", idx - r, "depth", d, db.cond_str(n[0]))
        return

    if cmd == "keywords":
        girl = GIRLS.index(args[1]) if len(args) > 1 else 0
        tab = {tid: name for tid, name, _ in keyword_table(girl)}
        ids = None
        if len(args) > 2:
            r = db.root("condition_057%s_love_plus_talk_%03d" % (GIRLS[girl], int(args[2])))
            ids = []
            for d, idx, n in db.walk(r):
                for s in db.scripts_of(n):
                    ids.append((int(key_to_name(db.sinf[s][0])[5:9]), d, db.cond_str(n[0])))
        if ids is None:
            for tid in sorted(tab):
                print(tid, tab[tid])
        else:
            for tid, d, c in ids:
                print("%s%4d -> %s   %s" % ("  " * d, tid, tab.get(tid, "(no entry)"), c))
        return

    if cmd == "json":
        out = {"sinf": [{"key": key_to_name(k), "flag": "%#x" % f, "prio": p} for k, f, p in db.sinf],
               "cond": [{"type": t, "op": op, "value": v} for t, op, v in db.cond],
               "named": {}}
        for h, off in db.npos:
            r = off // 10
            out["named"][db.name_of(h)] = [
                {"depth": d, "node": idx - r, "cond": n[0], "scripts": db.scripts_of(n)}
                for d, idx, n in db.walk(r)]
        with open(args[1], "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
        print("wrote", args[1])
        return


if __name__ == "__main__":
    main(sys.argv[1:])
