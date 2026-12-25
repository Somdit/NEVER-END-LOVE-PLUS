# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Build the table of NLPP script 'seen' flags (EVERY's LP2_FLAG_BIT_SCRIPT_<name>)."""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nlpscript as ns

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
OUT = os.path.join(local_paths.WORK, "nlpp", "build", "script_flags.json")
SET_BIT_FLAG = 76


def first_flag(code):
    """setBitFlag(F, 1) as the first statement: ldi 1."""
    head = bytes.fromhex("32010001" "0100")
    tail = bytes.fromhex("0100" "32010002" "0100" "8702%08x" % SET_BIT_FLAG + "03010003")
    if not code.startswith(head) or code[6:8] != b"\x33\x02":
        return None
    if code[12:12 + len(tail)] != tail:
        return None
    return struct.unpack_from(">I", code, 8)[0]


def main():
    table = {}
    shared = {}
    by_value = {}
    for stem in sorted(os.listdir(os.path.join(ns.SCRIPT_ROOT, "script"))):
        if not stem.endswith(".sbin2"):
            continue
        b = ns.read_bundle(os.path.join(ns.SCRIPT_ROOT, "script", stem))
        for kb, blk in b.records:
            sob = ns.Sob2.parse(blk)
            for lid, off in sob.labels:
                f = first_flag(sob.code[off:])
                if f is None:
                    continue
                k = kb[:6] + struct.pack(">H", lid)
                name = "LP2_FLAG_BIT_SCRIPT_" + ns.key_name(k).upper()
                if f in by_value:
                    shared.setdefault(by_value[f], []).append(name)
                    continue
                by_value[f] = name
                table[name] = f
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"flags": table, "shared": shared}, open(OUT, "w", encoding="utf-8"), indent=0)
    print("%d script flags, %d values set first by several blocks -> %s" % (len(table), len(shared), OUT))


if __name__ == "__main__":
    main()
