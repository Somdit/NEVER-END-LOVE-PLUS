# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Compile EVERY's new scenes into NLPP script bundles (the DLC's scripts)."""
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import compile as cc
import every_coverage as ec
import every_voices as ev

OUT = ev.OUT
KEYMAP = os.path.join(OUT, "keymap.json")
REPORT = os.path.join(OUT, "build_report.txt")
VARIANTS = ("script", "NLP_01", "NLP_02")
STUB_FILE = "p799"
EXTRA_FILES = {"premium-event-vr": 501, "tgs": 502, "appearance": 503}
LETTER = {"tkn": "t", "kby": "k", "ang": "a"}
BASE = re.compile(r"^(.*_\d)$")
SUB = re.compile(r"^(.*_\d)_(\d{3})$")


def file_number(cat):
    m = re.match(r"(kp|ss|ks)(\d\d)$", cat)
    if m:
        return {"kp": 300, "ss": 400, "ks": 450}[m.group(1)] + int(m.group(2))
    return EXTRA_FILES.get(cat)


def nlpp_blocks():
    out = set()
    for p in glob.glob(os.path.join(ec.NLPP_SRC, "*.txt")):
        for line in open(p, encoding="utf-8"):
            if line.startswith("%"):
                out.add(line.strip()[1:])
    return out


def every_scripts():
    """[(stem, text, csv path)] of EVERY's real scripts."""
    out = []
    for p in sorted(glob.glob(os.path.join(ec.SCRIPTS, "*.txt"))):
        stem = os.path.splitext(os.path.basename(p))[0]
        if stem.upper().startswith(("EVS_", "SD_")):
            continue
        text = open(p, encoding="utf-8-sig", errors="replace").read()
        if not text.lstrip().startswith(("%", "//")):
            continue
        out.append((stem, text, os.path.splitext(p)[0] + ".csv"))
    return out


def block_names(text):
    return [line.strip()[1:] for line in text.splitlines() if line.startswith("%")]


def call_targets(text):
    return set(re.findall(r"%([A-Za-z0-9_\-]+)", "\n".join(
        line for line in text.splitlines() if not line.startswith("%"))))


def assign_keys(scripts, in_nlpp):
    """-> (keymap EVERY name -> key name, {target stem: [script stems]}, skipped {stem: why})."""
    keymap = {}
    groups = collections.defaultdict(list)
    skipped = {}
    per_file = collections.defaultdict(list)
    for stem, text, _ in scripts:
        names = block_names(text)
        if not names:
            skipped[stem] = "no blocks"
            continue
        if all(cc.KEY_NAME.match(n) for n in names):
            skipped[stem] = "NLPP scene" if all(n in in_nlpp for n in names) else "NLPP-style name not in NLPP"
            continue
        girl = stem[:3]
        cat = ec.category(stem)
        num = file_number(cat)
        if girl not in LETTER or num is None:
            skipped[stem] = "no girl/category file (%s)" % cat
            continue
        target = "%s%03d" % (LETTER[girl], num)
        groups[target].append(stem)
        per_file[target] += [n for n in names if BASE.match(n) and not SUB.match(n)]
    for target, names in per_file.items():
        for i, n in enumerate(sorted(set(names))):
            keymap[n] = "%s_%04d_%s" % (target, i, n[-1])
    for stem, text, _ in scripts:
        for n in block_names(text):
            m = SUB.match(n)
            if m and m.group(1) in keymap:
                keymap[n] = keymap[m.group(1)] + "_" + m.group(2)
    return keymap, groups, skipped


def compile_group(target, stems, by_stem, vm, keymap, stub_map, plain):
    """compile the scripts of one target stem."""
    ctx_args = dict(vm=vm, keymap=keymap, stub_map=stub_map)
    good, failed = [], {}
    for s in stems:
        text, csvp = by_stem[s]
        try:
            _compile([(text, csvp)], target, plain=True, **ctx_args)
            good.append(s)
        except cc.CompileError as e:
            failed[s] = str(e)
    if not good:
        return None, failed, None
    res, ctx = _compile([by_stem[s] for s in good], target, plain=plain, **ctx_args)
    return res, failed, ctx


def _compile(items, target, vm, keymap, stub_map, plain):
    text = "//@stem dir=script stem=%s\n" % target
    rows = []
    for t, csvp in items:
        text += _redirect(t, stub_map) + "\n"
        if os.path.exists(csvp):
            rows += [list(r[:2]) + [re.sub(r"<disp:[^>]*>", "", r[2])] + list(r[3:]) if len(r) > 2 else r
                     for r in cc.read_csv(csvp)]
    ctx = cc.Context(vm)
    ctx.compat = True
    ctx.keymap = dict(keymap)
    ctx.keymap.update(stub_map)
    return cc.compile_text(text, rows, ctx, plain=plain), ctx


def _redirect(text, stub_map):
    """calls to lost scenes -> their stubs (NLPP-style names cannot be remapped by keymap)."""
    text = re.sub(r"\bVARG_NO_BAG_DATE\b", "0", text)
    text = re.sub(r"(?<=[,(])(\s*\d+)_(\d+)(?=\s*[,)])", r"\1, \2", text)
    if not stub_map:
        return text
    out = []
    for line in text.splitlines():
        if not line.startswith("%"):
            line = re.sub(r"%([A-Za-z0-9_\-]+)", lambda m: "%" + stub_map[m.group(1)]
                          if m.group(1) in stub_map else m.group(0), line)
        out.append(line)
    return "\n".join(out)


def main(argv):
    plain = "--plain" in argv
    scripts = every_scripts()
    in_nlpp = nlpp_blocks()
    keymap, groups, skipped = assign_keys(scripts, in_nlpp)
    by_stem = {s: (t, c) for s, t, c in scripts}
    defined = set(keymap) | in_nlpp
    lost = set()
    for target, stems in groups.items():
        for s in stems:
            lost |= {n for n in call_targets(by_stem[s][0]) if n not in defined}
    stub_map = {n: "%s_%04d_0" % (STUB_FILE, i) for i, n in enumerate(sorted(lost))}
    vm_all = json.load(open(ev.MAP, encoding="utf-8"))
    report = []
    totals = collections.Counter()
    written = {}
    for target in sorted(groups):
        girl = {"t": "tkn", "k": "kby", "a": "ang"}[target[0]]
        res, failed, ctx = compile_group(target, groups[target], by_stem, ev.map_for_girl(vm_all, girl),
                                         keymap, stub_map, plain)
        totals["scripts"] += len(groups[target])
        totals["failed"] += len(failed)
        line = "%s: %d scripts" % (target, len(groups[target]))
        if res:
            written[target] = res
            totals["blocks"] += len(res["blocks"])
            totals["unresolved_voices"] += len(ctx.unresolved_voices)
            line += ", %d blocks, %d+%d bytes, %d voices without clip" % (
                len(res["blocks"]), len(res["sbin"]), len(res["dbin"]), len(ctx.unresolved_voices))
        if failed:
            line += ", %d failed" % len(failed)
        report.append(line)
        for s, why in sorted(failed.items()):
            report.append("    FAILED %s: %s" % (s, why[:200]))
            totals["fail:" + re.sub(r"[\w\-]+: ", "", why)[:60]] += 1
    if stub_map:
        text = "//@stem dir=script stem=%s\n" % STUB_FILE + "".join(
            "%%%s\n\texit\n" % k for k in sorted(stub_map.values()))
        written[STUB_FILE] = cc.compile_text(text, [], cc.Context(), plain=plain)
    for d in VARIANTS:
        od = os.path.join(OUT, "romfs", "script", "bin", d)
        os.makedirs(od, exist_ok=True)
        for target, res in written.items():
            open(os.path.join(od, target + ".sbin2"), "wb").write(res["sbin"])
            open(os.path.join(od, target + ".dbin2"), "wb").write(res["dbin"])
    json.dump({"keys": keymap, "stubs": stub_map}, open(KEYMAP, "w", encoding="utf-8"), indent=0, sort_keys=True)
    why = collections.Counter(skipped.values())
    head = ["EVERY -> NLPP DLC scripts",
            "scripts compiled: %d of %d in %d files (+ %s with %d stubs for lost scenes)" % (
                totals["scripts"] - totals["failed"], totals["scripts"], len(written) - bool(stub_map),
                STUB_FILE, len(stub_map)),
            "blocks: %d, voices without a clip: %d" % (totals["blocks"], totals["unresolved_voices"]),
            "skipped: " + ", ".join("%s %d" % kv for kv in why.most_common()),
            "failures by reason:"] + ["    %4d  %s" % (v, k[5:]) for k, v in totals.most_common()
                                      if k.startswith("fail:")] + [""]
    open(REPORT, "w", encoding="utf-8").write("\n".join(head + report) + "\n")
    print("\n".join(head))
    print("report:", REPORT)


if __name__ == "__main__":
    main(sys.argv[1:])
