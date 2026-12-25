# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ 'refine' database (img.bin record 5378, the raw `FBIN`)."""
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns
import scene_db
from scene_db import fnv1

FBIN = os.path.join(local_paths.WORK, "nlpp", "img", "d02", "05378_FBIN.fbin")

REFINE = ("wakeup_soon", "schedule_main", "sleep_lovermode", "rtc_event_interrupt",
          "fixed_icon", "add_command_quest", "add_command_study_session",
          "add_command_reading_month", "add_command_school_event", "youthful",
          "school_talk", "face_to_face_talk", "boot_message")

ASKED_BY = {
    "school_talk": "builtin 315 goSchoolSearchWalikgTalk (k935/k940: walking to/from school "
                   "with her) -> 0x3f3428 -> selector 0x40c7bc (lover mode; friend part uses "
                   "condition_142G_friend_going_school instead)",
    "face_to_face_talk": "builtin 203 cafeTalkSearchScript (t/k/a900, 940, 941: talk across "
                         "the table on a date) -> 0x3f0624 -> 0x40dc20",
    "wakeup_soon": "schedule finder 0x3b3d50 (index 0), first check of the RTM task 'Standby'",
    "rtc_event_interrupt": "schedule finder 0x3b4420 (index list 0x7a3c34 = [3]); task "
                           "'Standby' (0x4a2dd0, after wakeup_soon; a hit is played), "
                           "'LoveplusModeHome' (0x4a7b98, only raises a flag) and 0x4b8630",
    "schedule_main": "schedule finder 0x3b42b4 / 0x3b5298 (index 1)",
    "fixed_icon": "schedule finder 0x3b4600 (index list 0x7a3c2c = [4])",
    "sleep_lovermode": "selector index 2 (caller not traced)",
    "youthful": "selector index 9 (caller not traced)",
    "add_command_quest": "selector index 5 (caller not traced)",
    "add_command_study_session": "selector index 6 (caller not traced)",
    "add_command_reading_month": "selector index 7 (caller not traced)",
    "add_command_school_event": "selector index 8 (caller not traced)",
    "boot_message": "no caller in this build: the boot message asks condition_044/113G_"
                    "boot_message_* directly (0x405cc8)",
}


class FlowDb:
    def __init__(self, path=FBIN):
        b = open(path, "rb").read()
        self.raw = b
        self.chunks = {}
        self.order = []
        o = 0
        while o + 8 <= len(b):
            tag = b[o:o + 4]
            if tag == b"\0\0\0\0" or not tag.isalnum():
                break
            size = struct.unpack_from("<I", b, o + 4)[0]
            self.chunks[tag.decode()] = (o + 8, size)
            self.order.append(tag.decode())
            o += 8 + size
        self.tail = b[o:]
        io = self.chunks["INFO"][0]
        self.info = struct.unpack_from("<4H", b, io)
        so, sz = self.chunks["NODE"]
        self.node = [struct.unpack_from("<5H", b, so + i * 10) for i in range(sz // 10)]
        so, sz = self.chunks["U16B"]
        self.u16 = list(struct.unpack_from("<%dH" % (sz // 2), b, so))
        so, sz = self.chunks["U32B"]
        self.u32 = list(struct.unpack_from("<%dI" % (sz // 4), b, so))
        so, sz = self.chunks["RBIN"]
        self.rbin = [struct.unpack_from("<3H", b, so + i * 6) for i in range(sz // 6)]
        so, sz = self.chunks["COND"]
        self.cond = [struct.unpack_from("<HHQ", b, so + i * 12) for i in range(sz // 12)]
        so, sz = self.chunks["NPOS"]
        self.npos = [struct.unpack_from("<II", b, so + i * 8) for i in range(sz // 8)]
        self.names = {fnv1("refine_condition_" + n): n for n in REFINE}

    def name_of(self, h):
        return self.names.get(h, "?%08x" % h)

    def root(self, name):
        if name.startswith("?"):
            h = int(name[1:], 16)
        else:
            h = fnv1(name if name.startswith("refine_") else "refine_condition_" + name)
        for hh, off in self.npos:
            if hh == h:
                return off // 10
        return None

    def walk(self, root):
        out = []

        def rec(i, d):
            n = self.node[root + i]
            out.append((d, root + i, n))
            c = n[3]
            while c:
                rec(c, d + 1)
                c = self.node[root + c][4]
        i = 0
        while True:
            rec(i, 0)
            i = self.node[root + i][4]
            if not i:
                break
        return out

    def results_of(self, n):
        return [self.u16[n[2] + j] for j in range(n[1])]

    def rbin_names(self, ri):
        kind, n, st = self.rbin[ri]
        return kind, [self.u32[st + j] for j in range(n)]


_RAW = {h: (1 if 5 <= h < 8 else 2 if h < 12 else 3 if h < 15 else 4 if h < 18 else 5 if h < 21 else 6)
        for h in range(5, 24)}
_RAW.update({h: 0 for h in range(0, 5)})
_BANDS = {0: {1}, 1: {2}, 2: {3}, 3: {4}, 4: {5}, 5: {0, 6}, 6: {0, 1}, 9: {1, 2}, 0xd: {2, 4},
          0xe: {2, 3, 4}, 0xf: {3, 4}, 0x10: {2, 3, 4, 5}, 0x11: {2, 3}}
_BAND_HOURS = {7: range(3, 8), 8: range(6, 8), 0xa: range(21, 24), 0xb: range(0, 3), 0xc: range(3, 5)}


def band_holds(code, hour):
    """does the hour fall in time-band code `code` (types 0x23 / 0x2e)."""
    if code in _BANDS:
        return _RAW[hour] in _BANDS[code]
    if code in _BAND_HOURS:
        return hour in _BAND_HOURS[code]
    if code == 0x12:
        return _RAW[hour] == 5 or 21 <= hour <= 23
    if code == 0x13:
        return _RAW[hour] in (4, 5) or 21 <= hour <= 23
    return False


class State:
    """a game state for the dry run."""

    def __init__(self, gf=None, level=None, hour=None, month=None, events=(), seen=(), u8=None, values=None):
        self.gf, self.level, self.hour, self.month = gf, level, hour, month
        self.events, self.seen = set(events), set(seen)
        self.u8 = dict(u8 or {})
        self.values = dict(values or {})
        self.unknown = collections.Counter()

    def holds(self, c):
        t, op, v = c
        lo, hi = v & 0xFFFFFFFF, v >> 32
        cmp_ = {0: lambda a, b: a == b, 1: lambda a, b: a != b, 2: lambda a, b: a >= b,
                3: lambda a, b: a <= b, 4: lambda a, b: a > b, 5: lambda a, b: a < b}.get(op)
        if t in (0, 0xad):
            return True
        if t in self.values:
            return cmp_(self.values[t], v)
        if t in (0x12, 0x13, 0x16, 0x17, 0x1a, 0x1b, 0x1e, 0x1f):
            return (1 if lo in self.seen else 0) == (hi == 1)
        if t in (0x14, 0x18, 0x1c, 0x20):
            return cmp_(self.u8.get(lo, 0), hi & 0xFF)
        if t in (0xe2, 0xe3) and hi < 3:
            ids = {0xe2: (0x01000018, 0x0200001a, 0x03000017), 0xe3: (0x01000019, 0x0200001b, 0x03000018)}
            return cmp_(self.u8.get(ids[t][hi], 0), lo)
        if t == 0xe4:
            return cmp_(self.u8.get(0x04000815, 0), lo)
        if t == 0x06 and self.gf is not None:
            return cmp_(self.gf, lo)
        if t in (0x44, 0x45, 0x46) and self.level is not None:
            return cmp_(self.level, lo)
        if t in (0x23, 0x2e) and self.hour is not None:
            r = band_holds(lo, self.hour)
            return r if op == 0 else not r
        if t == 0x24 and self.month is not None:
            return cmp_(self.month, lo)
        if t in (0x28, 0x29):
            r = (lo in self.events) == (op == 0)
            return r if t == 0x28 else not r
        self.unknown[t] += 1
        return False


def dry_run(fdb, tdb, refine, st, log=print):
    """FBIN tree -> (kind, TBIN name) list -> TBIN candidates -> highest priority."""
    r = fdb.root(refine)
    rset = set()

    def frec(i, pre):
        n = fdb.node[r + i]
        if not st.holds(fdb.cond[n[0]]):
            return
        rset.update(x for x in fdb.results_of(n) if x < 0x100)
        c = n[3]
        while c:
            frec(c, pre)
            c = fdb.node[r + c][4]
    i = 0
    while True:
        frec(i, [])
        i = fdb.node[r + i][4]
        if not i:
            break
    names = []
    for ri in sorted(rset):
        kind, hs = fdb.rbin_names(ri)
        names += [(kind, h) for h in hs][:64 - len(names)]
    cands, best = [], -100
    for kind, h in names:
        root = tdb.root(h)
        if root is None:
            continue
        got, visited = [], set()

        def trec(idx):
            n = tdb.node[idx]
            if not st.holds(tdb.cond[n[0]]):
                return
            for s in tdb.scripts_of(n):
                if s not in visited and len(visited) < 256:
                    visited.add(s)
                    got.append(s)
            c = n[3]
            while c:
                trec(root + c)
                c = tdb.node[root + c][4]
        j = 0
        while True:
            trec(root + j)
            j = tdb.node[root + j][4]
            if not j:
                break
        for s in got:
            key, flag, prio = tdb.sinf[s]
            if prio < best:
                continue
            if prio > best:
                best, cands = prio, []
            cands.append((tdb.name_of(h), kind, scene_db.key_to_name(key), prio, flag in st.seen))
    log("refine_condition_%s: results %s -> %d TBIN names" % (
        fdb.name_of(fdb.npos[[x for x, (hh, off) in enumerate(fdb.npos) if off // 10 == r][0]][0]),
        sorted(rset), len(names)))
    for k, h in names:
        log("   k%-3d %s" % (k, tdb.name_of(h)))
    fresh = [c for c in cands if not c[4]] or cands
    log("top priority %s: %d candidate(s), %d not seen -> one of them at random:" % (best, len(cands), len(fresh)))
    for c in fresh[:20]:
        log("   %s (kind %d) from %s, prio %d" % (c[2], c[1], c[0], c[3]))
    if st.unknown:
        log("conditions of untraced types counted as false: %s" % ", ".join(
            "T%#x x%d" % kv for kv in st.unknown.most_common()))
    return fresh


def cond_str(c):
    t, op, v = c
    s = "T%#x %s %#x" % (t, scene_db.OPS.get(op, "op%d" % op), v)
    d = scene_db.COND_TYPES.get(t)
    if d and t:
        s += " [%s]" % d.split(" (")[0]
    return s


def main(argv):
    opts, args, multi = {}, [], {"--seen": [], "--u8": [], "--set": [], "--event": []}
    i = 0
    while i < len(argv):
        if argv[i] in multi:
            multi[argv[i]].append(argv[i + 1]); i += 2
        elif argv[i].startswith("--"):
            opts[argv[i]] = argv[i + 1]; i += 2
        else:
            args.append(argv[i]); i += 1
    argv = args
    fdb = FlowDb(opts.get("--fbin", FBIN))
    tdb = scene_db.SceneDb(opts.get("--tbin", scene_db.TBIN))
    tdb.load_names()
    cmd = argv[0] if argv else "summary"
    if cmd == "query":
        num = lambda s: int(s, 0)
        st = State(gf=num(opts["--gf"]) if "--gf" in opts else None,
                   level=num(opts["--level"]) if "--level" in opts else None,
                   hour=num(opts["--hour"]) if "--hour" in opts else None,
                   month=num(opts["--month"]) if "--month" in opts else None,
                   events=[num(x) for x in multi["--event"]], seen=[num(x) for x in multi["--seen"]],
                   u8={num(a): num(b) for a, b in (x.split("=") for x in multi["--u8"])},
                   values={num(a): num(b) for a, b in (x.split("=") for x in multi["--set"])})
        dry_run(fdb, tdb, argv[1], st)
        return

    def tname(h):
        return tdb.name_of(h).replace("condition_", "")

    def stems(h):
        r = tdb.root(h)
        if r is None:
            return "(not in TBIN)"
        return " ".join("%s:%d" % kv for kv in tdb.stems_under(r).most_common(4))

    if cmd == "summary":
        print("FBIN: INFO %s, %d nodes, %d results, %d TBIN names, %d conditions" % (
            fdb.info, len(fdb.node), len(fdb.rbin), len(fdb.u32), len(fdb.cond)))
        for h, off in sorted(fdb.npos, key=lambda x: fdb.name_of(x[0])):
            nm = fdb.name_of(h)
            hs = []
            for _, _, n in fdb.walk(off // 10):
                for ri in fdb.results_of(n):
                    hs += fdb.rbin_names(ri)[1]
            st = collections.Counter()
            for x in set(hs):
                r = tdb.root(x)
                if r is not None:
                    for k, v in tdb.stems_under(r).items():
                        st[k[1:]] += v
            print("refine_condition_%-26s root %4d  %3d TBIN names  stems %s" % (
                nm, off // 10, len(set(hs)), " ".join("%s:%d" % kv for kv in st.most_common(12))))
            print("    asked by: %s" % ASKED_BY.get(nm, "?"))
        return
    if cmd == "tree":
        r = fdb.root(argv[1])
        if r is None:
            print("no such refine name")
            return
        for d, idx, n in fdb.walk(r):
            res = []
            for ri in fdb.results_of(n):
                kind, hs = fdb.rbin_names(ri)
                res.append("R%d(k%d: %s)" % (ri, kind, ", ".join("%s{%s}" % (tname(x), stems(x)) for x in hs)))
            print("%s[%d] %s  %s" % ("  " * d, idx - r, cond_str(fdb.cond[n[0]]), "  ".join(res)))
        return
    if cmd == "results":
        for ri in range(len(fdb.rbin)):
            kind, hs = fdb.rbin_names(ri)
            print("R%d kind %d: %s" % (ri, kind, "  ".join("%s{%s}" % (tname(x), stems(x)) for x in hs)))
        return
    if cmd == "uses":
        want = argv[1]
        h = int(want[1:], 16) if want.startswith("?") else fnv1(want)
        rset = {ri for ri in range(len(fdb.rbin)) if h in fdb.rbin_names(ri)[1]}
        for hh, off in fdb.npos:
            r = off // 10
            path = []
            for d, idx, n in fdb.walk(r):
                path = path[:d] + [cond_str(fdb.cond[n[0]])]
                hit = rset & set(fdb.results_of(n))
                if hit:
                    print("refine_condition_%s: %s -> %s" % (
                        fdb.name_of(hh), " & ".join(path), ", ".join("R%d(k%d)" % (x, fdb.rbin[x][0]) for x in hit)))
        return
    if cmd == "json":
        out = {"info": fdb.info, "rbin": [{"kind": k, "names": ["%08x" % x for x in fdb.rbin_names(i)[1]]}
                                          for i, (k, n, s) in enumerate(fdb.rbin)],
               "trees": {}}
        for h, off in fdb.npos:
            r = off // 10
            out["trees"][fdb.name_of(h)] = [
                {"depth": d, "cond": fdb.cond[n[0]][:2] + (fdb.cond[n[0]][2],), "results": fdb.results_of(n)}
                for d, idx, n in fdb.walk(r)]
        with open(argv[1], "w", encoding="utf-8") as f:
            json.dump(out, f)
        print("wrote", argv[1])
        return
    print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
