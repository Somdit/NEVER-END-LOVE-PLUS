# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Compare EVERY's line scripts with the NLPP blocks they descend from."""
import collections
import difflib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns
import decompile as dc
import compile as cc

EVERY = os.path.join(local_paths.WORK, "scripts")
OUT = os.path.join(local_paths.WORK, "nlpp", "build", "every_compare.json")
NAME = re.compile(r"^([a-z])(\d{3})_(\d{4})_(\d)\.txt$")


def const_classes():
    """constant name -> [class, ...] (a name can sit in several classes)."""
    out = collections.defaultdict(list)
    for cls, vals in json.load(open(cc.CONSTS, encoding="utf-8")).items():
        for k, v in vals.items():
            out[k].append((cls, v))
    return out


def walk_calls(body, out):
    """Calls in source order: (name, [arg trees])."""
    def ex(e):
        if e[0] == "call":
            out.append((e[1], e[2]))
            for a in e[2]:
                ex(a)
        elif e[0] in ("bin", "log"):
            ex(e[2])
            ex(e[3])
        elif e[0] in ("neg", "not", "bool"):
            ex(e[1])
    for s in body:
        k = s[0]
        if k == "do":
            ex(s[1])
        elif k == "set":
            ex(s[2])
        elif k == "if":
            for c, b in s[1]:
                ex(c)
                walk_calls(b, out)
            if s[2] is not None:
                walk_calls(s[2], out)
        elif k == "case":
            ex(s[1])
            for v, b in s[2]:
                walk_calls(b, out)
            if s[3] is not None:
                walk_calls(s[3], out)


def walk_msgs(body, out):
    for s in body:
        k = s[0]
        if k == "msg":
            out.append(s[1])
        elif k == "sel":
            out.extend(s[1])
        elif k == "if":
            for c, b in s[1]:
                walk_msgs(b, out)
            if s[2] is not None:
                walk_msgs(s[2], out)
        elif k == "case":
            for v, b in s[2]:
                walk_msgs(b, out)
            if s[3] is not None:
                walk_msgs(s[3], out)


def source_blocks(text):
    """source text -> {base key: [statement trees of all sections]}."""
    stem, blocks, common = cc.parse_source(text)
    res = {}
    for b in blocks:
        trees = []
        for sec in b["sections"]:
            try:
                trees.append(cc.parse_statements(sec.lines, sec.name))
            except cc.CompileError:
                pass
        res[b["key"]] = trees
    return res


def norm(t):
    """Text normalisation for pairing lines across the games."""
    t = t.replace("\\n", "").replace("\n", "").replace("▼", "").replace("　", "").replace(" ", "")
    return t


def main():
    funcs = ns.load_funclist()
    classes = const_classes()
    namer = dc.Namer(False)
    import tempfile
    tmp = tempfile.mkdtemp()
    pairs = []
    for f in sorted(os.listdir(EVERY)):
        m = NAME.match(f)
        if m:
            pairs.append((f, m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))))
    stems = sorted({"%s%03d" % (p[1], p[2]) for p in pairs})
    nlpp = {}
    nlpp_rows = {}
    for st in stems:
        if not os.path.exists(os.path.join(ns.SCRIPT_ROOT, "script", st + ".sbin2")):
            continue
        dc.decompile_stem("script", st, funcs, namer, tmp)
        text = open(os.path.join(tmp, "script", st + ".txt"), encoding="utf-8").read()
        nlpp.update(source_blocks(text))
        for r in cc.read_csv(os.path.join(tmp, "script", st + ".csv")):
            nlpp_rows[r[0]] = r
    agree = collections.defaultdict(lambda: [0, 0])
    diff_ex = collections.defaultdict(list)
    vpairs = collections.defaultdict(list)
    flag_pairs = collections.defaultdict(set)
    voice_map = collections.defaultdict(set)
    line_stats = collections.Counter()
    matched_scripts = 0
    for f, letter, fileno, block, kind in pairs:
        key = ns.make_key(letter, fileno, block, kind)
        if key not in nlpp:
            line_stats["every_scripts_without_nlpp_block"] += 1
            continue
        matched_scripts += 1
        text = open(os.path.join(EVERY, f), encoding="utf-8", errors="replace").read()
        try:
            eb = source_blocks(text)
        except cc.CompileError:
            line_stats["every_parse_error"] += 1
            continue
        etrees = [t for k, ts in eb.items() for t in ts]
        ntrees = nlpp[key]
        ecalls, ncalls = [], []
        for t in etrees:
            walk_calls(t, ecalls)
        for t in ntrees:
            walk_calls(t, ncalls)
        sm = difflib.SequenceMatcher(None, [c[0] for c in ecalls], [c[0] for c in ncalls], autojunk=False)
        for a, b, size in sm.get_matching_blocks():
            for d in range(size):
                en, eargs = ecalls[a + d]
                nn, nargs = ncalls[b + d]
                for i, (ea, na) in enumerate(zip(eargs, nargs)):
                    if en == "setBitFlag" and i == 0 and ea[0] == "name" and na[0] == "num" \
                            and ea[1].startswith("LP2_FLAG_BIT_SCRIPT_"):
                        flag_pairs[ea[1]].add(na[1])
                    if ea[0] != "name" or na[0] != "num" or ea[1] not in classes:
                        continue
                    for cls, v in classes[ea[1]]:
                        same = (v & 0xFFFFFFFF) == na[1]
                        vpairs[(en, i, cls)].append((v & 0xFFFFFFFF, na[1]))
                        agree[(en, i, cls)][0 if same else 1] += 1
                        if not same and len(diff_ex[(en, i, cls)]) < 5:
                            diff_ex[(en, i, cls)].append("%s: %s=%d vs NLPP %d" % (f[:-4], ea[1], v, na[1]))
        csvp = os.path.join(EVERY, f[:-4] + ".csv")
        if not os.path.exists(csvp):
            continue
        erows = {r[0]: r for r in cc.read_csv(csvp)}
        emsgs, nmsgs = [], []
        for t in etrees:
            walk_msgs(t, emsgs)
        for t in ntrees:
            walk_msgs(t, nmsgs)
        ntexts = collections.defaultdict(list)
        for tid in nmsgs:
            r = nlpp_rows.get(tid)
            if r:
                ntexts[norm(r[2])].append(r)
        for tid in emsgs:
            r = erows.get(tid)
            if not r:
                continue
            line_stats["every_lines"] += 1
            cand = ntexts.get(norm(r[2]))
            if not cand:
                line_stats["every_lines_not_in_nlpp"] += 1
                continue
            line_stats["every_lines_same_text"] += 1
            evoices = [r[k] for k in range(3, len(r), 2) if r[k].strip()]
            nvoices = [cand[0][k] for k in range(3, len(cand[0]), 2) if cand[0][k].strip()]
            if evoices and len(evoices) == len(nvoices):
                for ev, nv in zip(evoices, nvoices):
                    voice_map[ev.strip().upper()].add(int(nv[5:]))
            elif evoices:
                line_stats["voice_count_differs"] += 1
    print("EVERY scripts with an NLPP-style name: %d, with the NLPP block present: %d"
          % (len(pairs), matched_scripts))
    for k, v in sorted(line_stats.items()):
        print("  %-36s %d" % (k, v))
    print("\nconstant agreement (aligned calls, EVERY constant name vs NLPP number):")
    table = []
    import random
    rnd = random.Random(1)
    for (fn, i, cls), (same, diff) in sorted(agree.items(), key=lambda x: -sum(x[1])):
        pr = vpairs[(fn, i, cls)]
        ev, nv = [a for a, b in pr], [b for a, b in pr]
        base = 0.0
        for _ in range(20):
            rnd.shuffle(nv)
            base += sum(1 for a, b in zip(ev, nv) if a == b)
        base /= 20
        table.append({"func": fn, "arg": i, "class": cls, "same": same, "different": diff,
                      "chance_same": round(base, 1), "examples": diff_ex[(fn, i, cls)]})
        if same + diff >= 3:
            print("  %-26s arg%d %-22s same %5d  different %4d  chance %6.1f  %s" % (
                fn, i, cls, same, diff, base, "; ".join(diff_ex[(fn, i, cls)][:1])))
    own = {}
    for key, trees in nlpp.items():
        if trees and trees[0] and trees[0][0][0] == "do" and trees[0][0][1][1] == "setBitFlag":
            args = trees[0][0][1][2]
            if len(args) == 2 and args[0][0] == "num" and args[1] == ("num", 1, 16):
                own["LP2_FLAG_BIT_SCRIPT_" + ns.key_name(key).upper()] = args[0][1]
    ok = sum(1 for k, v in flag_pairs.items() if own.get(k) in v and len(v) == 1)
    print("\nLP2_FLAG_BIT_SCRIPT_* names EVERY uses at an aligned setBitFlag: %d; "
          "equal to the flag the NLPP block of that name sets first: %d" % (len(flag_pairs), ok))
    for k, v in list(flag_pairs.items()):
        if not (own.get(k) in v and len(v) == 1):
            print("   differs:", k, sorted(hex(x) for x in v), hex(own[k]) if k in own else None)
            break
    vm = {k: sorted(v) for k, v in sorted(voice_map.items())}
    amb = sum(1 for v in vm.values() if len(v) > 1)
    print("\nEVERY voice names paired with NLPP clips: %d (%d ambiguous)" % (len(vm), amb))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"agreement": table, "lines": dict(line_stats), "voice_map": vm,
               "script_flags_checked": {k: sorted(v) for k, v in flag_pairs.items()}},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
