# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Where NLPP keeps the scene database TBIN (img.bin record 5379) in memory, and how much the boot-resident records may grow."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import unpack_img

import local_paths
CODE_BIN = local_paths.CODE_BIN
TBIN_REC = 5379
STEP = 0x800
LINEAR_FLAG = 0x10000000
RESIDENT = (6, 4069, 4070, 5371, 5370, 5365, 5361, 5360, 5363, 5364, 5368, 4138, 4075, 3564, 3585, 3565, 87, 93, 92,
            5, 91, 5378, 5379, 5259, 5268) + tuple(range(5320, 5357)) + (4090, 4146)

MAIN_VERIFIED_EXTRA = 0x7000
TBIN_STEP_VERIFIED_EXTRA = 0
MAIN_CRASHED_EXTRA = 0x1000
LINEAR_TBIN_BUDGET = 32 * 1024
HEAPS = ("main", "linear")


def alloc(size):
    return size + STEP - size % STEP


def heap_of(flags):
    return 1 if (flags >> 24) & 0x10 and not (flags >> 24) & 4 else 0


def tbin_budget(stock_size, heap):
    """TBIN growth (bytes) allowed in `heap` ('main' or 'linear')."""
    if heap == "linear":
        return LINEAR_TBIN_BUDGET
    if heap != "main":
        raise ValueError("TBIN heap is 'main' or 'linear', not %r" % heap)
    return alloc(stock_size) - 1 - stock_size + TBIN_STEP_VERIFIED_EXTRA


def set_tbin_heap(path, heap):
    flags = LINEAR_FLAG if heap == "linear" else 0
    off = 0x800 + TBIN_REC * 20 + 16
    with open(path, "r+b") as f:
        f.seek(off)
        old = struct.unpack("<I", f.read(4))[0]
        if old == flags:
            return False
        if old & ~LINEAR_FLAG:
            raise ValueError("record %d has unexpected flags %08x" % (TBIN_REC, old))
        f.seek(off)
        f.write(struct.pack("<I", flags))
    return True


def resident_report(path, base=unpack_img.DEFAULT_IMG):
    """-> {'rows': [(rec, tag, size, steps, heap, stock size, stock heap)], 'growth': [heap0, heap1]} growth = allocation bytes over the stock img.bin, per heap (a record that moved heap counts as removed from one and added to the other)."""
    a, b = unpack_img.Img(base), unpack_img.Img(path)
    try:
        rows, growth = [], [0, 0]
        for rec in RESIDENT:
            s, n = a.records[rec], b.records[rec]
            hs, hn = heap_of(s[4]), heap_of(n[4])
            growth[hn] += alloc(n[2])
            growth[hs] -= alloc(s[2])
            rows.append((rec, n[0].decode("latin-1").strip(), n[2], alloc(n[2]), hn, s[2], hs))
    finally:
        a.f.close()
        b.f.close()
    return {"rows": rows, "growth": growth}


def log_resident(path, log, base=unpack_img.DEFAULT_IMG):
    """build log lines for the resident records of `path`."""
    r = resident_report(path, base)
    changed = [x for x in r["rows"] if x[2] != x[5] or x[4] != x[6]]
    log("resident records (boot heap allocations, 0x800 steps): heap 0 %+d, heap 1 %+d bytes over stock%s" % (
        r["growth"][0], r["growth"][1], "" if not changed else ": " + ", ".join(
            "%d %s %d -> %d bytes (%+d alloc%s)" % (rec, tag, ss, size, steps - alloc(ss),
                                                    ", heap %d -> %d" % (sh, h) if h != sh else "")
            for rec, tag, size, steps, h, ss, sh in changed)))
    if r["growth"][0] > MAIN_VERIFIED_EXTRA:
        log("note: the boot-resident records take %d more bytes of the main heap than stock; +%d is known "
            "to boot (heap 0 then had 13.6 MB free). Check sdmc:/lpdlc/heap.log after a boot."
            % (r["growth"][0], MAIN_VERIFIED_EXTRA))
    tb = [x for x in r["rows"] if x[0] == TBIN_REC][0]
    if tb[4] == 0 and tb[3] > alloc(tb[5]) + TBIN_STEP_VERIFIED_EXTRA:
        log("WARNING: the TBIN leaves its stock 0x800 step (%#x -> %#x). The one build that did (+%#x) "
            "crashed at boot for a reason not found; heap 0 was ruled out (docs/research/nlpp/nlpp-scene-entry.md 8.5)."
            % (alloc(tb[5]), tb[3], MAIN_CRASHED_EXTRA))
    if r["growth"][1] > 0:
        log("note: heap 1 (linear) takes %d more bytes at boot; check the heap1 lines of sdmc:/lpdlc/heap.log"
            % r["growth"][1])
    return r


def code_checks(w):
    """(name, ok) pairs for plugin/tools/check/check_addrs.py."""
    res = [w(0x890d38 + 4 * i) >> 16 for i in range(64)]
    return [
        ("tbin_heap: resident list 0x890d38 (64 records, loop 0x16c6b0 cmp r4,#0x40) = tbin_heap.RESIDENT",
         tuple(res) == RESIDENT and w(0x16c6b0) == 0xe59f61a0 and w(0x16c858) == 0x890d38 and w(0x16c6cc) == 0xe3540040),
        ("tbin_heap: record size rounded to [mgr+0x30] (0x120084 ldr fp,[r0,#0x30]; 0x120090 bl uidivmod 0x122d48), "
         "= 0x800 (0x1056e4 mov r1,#0x800 -> 0x107548 str r1,[r5,#0x30])",
         w(0x120084) == 0xe590b030 and w(0x120090) == 0xeb000b2c and w(0x1056e4) == 0xe3a01b02
         and w(0x107580) == 0xe5851030),
        ("tbin_heap: heap select = flags byte 3 bit 0x10 (0x120190 tst r0,#0x10; movne r2,#1) -> 0x120510 tail alloc "
         "in 0x9a3d00 + 20*heap; free 0x129d5c tests the same bit",
         w(0x120190) == 0xe3100010 and w(0x120194) == 0x13a02001 and w(0x1201ac) == 0xeb0000d7
         and w(0x120530) == 0x9a3d00 and w(0x129d5c) == 0xe3100010),
        ("tbin_heap: record data pointer = record entry +4 (0x1201c4 str r0,[r4,#4]); record table [0x9a3dcc+0xc]",
         w(0x1201c4) == 0xe5840004 and w(0x120318) == 0x9a3dcc and w(0x11ffbc) == 0xe590300c),
        ("tbin_heap: heap 0 = APPMEMALLOC (0x105308: [0x1ff80040]) - used - 32 MB linear (0x104ff0 add r4,r3,#0xfe000000)",
         w(0x105314) == 0x1ff80000 and w(0x10530c) == 0xe5900040 and w(0x104ff0) == 0xe28344fe),
        ("tbin_heap: heap block magic 0x2a52502a, stats walk 0x69aa54 ldrh [r0,#0x1c] / tst #1 (heapinfo.cpp)",
         w(0x10df90) == 0x2a52502a and w(0x69aa54) == 0xe1d011bc and w(0x69aa5c) == 0xe3110001),
    ]


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "report":
        path = argv[1] if len(argv) > 1 else unpack_img.DEFAULT_IMG
        r = resident_report(path)
        for rec, tag, size, steps, h, ss, sh in r["rows"]:
            mark = "" if (size, h) == (ss, sh) else "   (stock %d, heap %d)" % (ss, sh)
            print("%5d %-4s %9d bytes  alloc 0x%06x  heap %d%s" % (rec, tag, size, steps, h, mark))
        print("growth over stock: heap 0 %+d, heap 1 %+d bytes" % tuple(r["growth"]))
        tb = [x for x in r["rows"] if x[0] == TBIN_REC][0]
        print("TBIN budget: main heap %d bytes of growth (stock step), linear heap %d" % (
            tbin_budget(tb[5], "main"), tbin_budget(tb[5], "linear")))
        return 0
    if argv[0] == "check":
        d = open(CODE_BIN, "rb").read()
        bad = 0
        for name, ok in code_checks(lambda a: struct.unpack_from("<I", d, a - 0x100000)[0]):
            print("%s  %s" % ("ok  " if ok else "FAIL", name))
            bad += not ok
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
