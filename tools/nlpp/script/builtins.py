# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Reference table of NLPP's script builtins."""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nlpscript as ns
import decompile as dc

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
OUT = os.path.join(local_paths.WORK, "nlpp", "build", "builtins.tsv")
COMMANDS = os.path.join(local_paths.WORK, "commands.txt")


def every_uses():
    out = {}
    try:
        lines = open(COMMANDS, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    kind = None
    for line in lines:
        if line.startswith("== #commands"):
            kind = "#"
        elif line.startswith("== @functions"):
            kind = "@"
        elif line.startswith("=="):
            kind = None
        elif kind:
            m = re.match(r"\s+(\w+)\s+(\d+)\s+(\d+)", line)
            if m:
                out[m.group(1)] = "%s%s" % (kind, m.group(2))
    return out


def main():
    names = ns.load_funclist()
    uses = collections.Counter()
    arity = collections.defaultdict(collections.Counter)
    blocks = collections.Counter()
    d = os.path.join(ns.SCRIPT_ROOT, "script")
    for f in sorted(os.listdir(d)):
        if not f.endswith(".sbin2"):
            continue
        for kb, blk in ns.read_bundle(os.path.join(d, f)).records:
            seen = set()
            prev = []
            for pc, op, w in ns.iter_code(ns.Sob2.parse(blk).code):
                if op == 0x87:
                    fid = (w[0] << 16) | w[1]
                    uses[fid] += 1
                    seen.add(fid)
                    if len(prev) >= 2 and prev[-1][0] == 0x01 and prev[-2][0] == 0x32:
                        arity[fid][prev[-2][1][0]] += 1
                prev = (prev + [(op, w)])[-2:]
            for fid in seen:
                blocks[fid] += 1
    ev = every_uses()
    rows = ["id\tname\tcalls\targc\tblocks\tevery\tnamed_args"]
    for fid in sorted(names):
        nm = names[fid]
        ar = " ".join("%d:%d" % kv for kv in sorted(arity[fid].items()))
        named = " ".join("arg%d=%s" % kv for kv in sorted(dc.ARG_CLASSES.get(nm, {}).items()))
        rows.append("%d\t%s\t%d\t%s\t%d\t%s\t%s" % (fid, nm, uses[fid], ar, blocks[fid], ev.get(nm, ""), named))
    for nm, u in sorted(ev.items()):
        if nm not in names.values():
            rows.append("-\t%s\t0\t\t0\t%s\t(EVERY only)" % (nm, u))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(rows) + "\n")
    used = sum(1 for f in names if uses[f])
    print("%d builtins, %d used by the script variant -> %s" % (len(names), used, OUT))


if __name__ == "__main__":
    main()
