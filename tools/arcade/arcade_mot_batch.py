# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Batch conversion of arcade motions for NLPP."""
import json
import os
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import arcade_mot as am
import motion_table
import mot
from common import WORK

SCRIPTS = os.path.join(WORK, "script")
FINGERPRINT = "converter.json"
CMD_RE = re.compile(r"@chrMotion\w*\s+([^\s,#]+)")
FILE_RE = re.compile(r"^(ds0|am[af]\d\d)_([mrn])_(\d{4})_(\d)([0-9?])$")

CATEGORY = {("00",): 0, ("10",): 1, ("20", "21"): 2, ("30", "31", "32"): 3, ("40", "41", "42", "43"): 4}
MERGE = {
    ("50", "51"): (0, [("00", ["50", "51"])]),
    ("60", "61", "62"): (2, [("20", ["60", "61"]), ("21", ["62"])]),
    ("70", "71", "72", "73"): (3, [("30", ["70", "71"]), ("31", ["72"]), ("32", ["73"])]),
}


def group_of(path):
    rel = os.path.relpath(path, SCRIPTS).replace("\\", "/")
    return rel.split("/")[0]


def girl_of_script(path):
    base = os.path.basename(path)
    m = re.match(r"^([mrn])_", base)
    if m:
        return [m.group(1)]
    parts = os.path.relpath(path, SCRIPTS).replace("\\", "/").split("/")
    for p in parts[1:-1]:
        if p in ("m", "r", "n"):
            return [p]
    return ["m", "r", "n"]


def read_text(p):
    b = open(p, "rb").read()
    for enc in ("utf-8", "cp932"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("cp932", errors="replace")


def scan_scripts():
    """[(script path, group, girls, raw reference)]."""
    out = []
    for root, dirs, files in os.walk(SCRIPTS):
        for fn in sorted(files):
            if not fn.endswith(".txt"):
                continue
            p = os.path.join(root, fn)
            for line in read_text(p).splitlines():
                s = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
                m = CMD_RE.search(s)
                if m:
                    out.append((p, group_of(p), girl_of_script(p), m.group(1)))
    return out


def normalise(ref):
    r = ref.replace("\\", "/").split("/")[-1]
    if r.endswith(".pc.anm"):
        r = r[:-7]
    m = re.match(r"^(am)([AF])(\d\d)(_.*)$", r)
    if m:
        r = m.group(1) + m.group(2).lower() + m.group(3) + m.group(4)
    return r


def resolve(ref, girls, aidx, table, nlpp_ids):
    """-> (kind, [arcade files] or NLPP info)."""
    r = normalise(ref)
    if FILE_RE.match(r):
        if "?" in r:
            pat = re.compile("^" + re.escape(r).replace(r"\?", r"\d") + "$")
            files = sorted(n for n in aidx.items if pat.match(n))
        else:
            files = [r] if r in aidx.items else []
        return ("file", r, files)
    if r in nlpp_ids:
        return ("symbolic", r, nlpp_ids[r])
    return ("unknown", r, [])


def motion_base(name):
    """the motion a part belongs to: ama01_m_0001_31 -> ama01_m_0001_3 (the part group digit tells the motion: _10 and _30.._32 are two motions)."""
    return name[:-1]


def ensure(cache, log=print, force=False):
    """the stage arcade/mot: convert (run) when the folder's fingerprint is missing or stale."""
    import build_cache
    import trace_io
    tools = cache.tool_closure(["arcade_mot_batch"])
    if force:
        reasons = ["forced"]
    else:
        with cache.listings():
            reasons = stale(cache, tools)
    if not reasons:
        log("= arcade/mot (current: %s)" % am.OUT)
        return []
    log("> arcade/mot: %s" % "; ".join(reasons[:4] + (["..."] if len(reasons) > 4 else [])))
    os.makedirs(am.OUT, exist_ok=True)
    fp = os.path.join(am.OUT, FINGERPRINT)
    if os.path.exists(fp):
        os.remove(fp)
    with build_cache.Trace(cache._ignore + [am.OUT]) as trace:
        aidx, nidx = am.ArcadeIndex(), am.NlppIndex()
        written = run(aidx, nidx, am.NlppSkeleton(), nidx.load(am.TEMPLATE), am.load_hands(), log)
    inputs = {trace_io.name(p): [kind, cache._input_state(p, kind)] for p, kind in sorted(trace.paths().items())}
    files = {n: cache.file_state(os.path.join(am.OUT, n)) for n in sorted(written)}
    with open(fp + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"tools": tools, "inputs": inputs, "files": files}, f, indent=0, sort_keys=True)
    os.replace(fp + ".tmp", fp)
    log("< arcade/mot: %d files, fingerprint of %d tool sources and %d inputs" % (len(files), len(tools), len(inputs)))
    return reasons


def stale(cache, tools):
    """why the converted folder does not match its fingerprint ([] when it does)."""
    import trace_io
    try:
        fp = json.load(open(os.path.join(am.OUT, FINGERPRINT), encoding="utf-8"))
    except (OSError, ValueError):
        return ["no %s in %s" % (FINGERPRINT, am.OUT)]
    out = []
    if fp.get("tools") != tools:
        out.append("tool sources changed (%s)" % ", ".join(sorted(
            os.path.basename(k) for k in set(tools) | set(fp.get("tools", {}))
            if tools.get(k) != fp.get("tools", {}).get(k))))
    changed = [p for p, (kind, state) in fp.get("inputs", {}).items()
               if cache._input_state(trace_io.path(p), kind) != state]
    if changed:
        out.append("%d inputs changed (%s)" % (len(changed), os.path.basename(changed[0])))
    bad = [n for n, sha in fp.get("files", {}).items() if cache.file_state(os.path.join(am.OUT, n)) != sha]
    if bad:
        out.append("%d output files changed or missing (%s)" % (len(bad), bad[0]))
    return out


def write_index(aidx, nidx):
    p = os.path.join(am.OUT, "arcade_index.tsv")
    with open(p, "w", encoding="utf-8") as f:
        f.write("name\tgirl\tifs\tnlpp_same\n")
        for name in sorted(aidx.items):
            girl, ip, e, ve = aidx.items[name]
            n = am.nlpp_name(name)
            f.write("%s\t%s\t%s\t%s\n" % (name, girl, os.path.relpath(ip, am.anm.MOTION_DIR),
                                          n if n and n in nidx.path else ""))


def run(aidx, nidx, nsk, template, hands, log=print):
    """convert the selection into am.OUT -> the names of the files written."""
    os.makedirs(am.OUT, exist_ok=True)
    write_index(aidx, nidx)
    nl = motion_table.nlpp_tables()
    nlpp_ids = {k: v[0] for k, v in nl.items()}
    stem_ids = defaultdict(set)
    for k, (mid, row) in nl.items():
        for g in range(3):
            if row[g]:
                stem_ids[row[g][:-1]].add(mid)
    refs = scan_scripts()
    used = defaultdict(lambda: defaultdict(int))
    mapping = {}
    for p, grp, girls, raw in refs:
        kind, norm, res = resolve(raw, girls, aidx, None, nlpp_ids)
        key = (norm, grp)
        if key not in mapping:
            mapping[key] = [kind, res, 0, set()]
        mapping[key][2] += 1
        mapping[key][3].add(os.path.basename(p))
        if kind == "file":
            for f in res:
                used[f][grp] += 1
    sel = []
    for name in sorted(aidx.items):
        shared = am.nlpp_name(name)
        has_nlpp = bool(shared and shared in nidx.path)
        if has_nlpp:
            continue
        sel.append(name)
    motions = defaultdict(list)
    for name in sel:
        motions[motion_base(name)].append(name)
    manifest, mrows = [], []
    done = 0
    for base in sorted(motions):
        parts = sorted(motions[base])
        mid = base + "x"
        stem = base[:-1]
        sufs = tuple(n[-2:] for n in parts)
        loaded = {}
        for n in parts:
            loaded[n] = aidx.load(n)
        groups = sorted(set(g for n in parts for g in used.get(n, {})))
        uses = ";".join("%s:%d" % (g, sum(used[n].get(g, 0) for n in parts)) for g in groups)
        girl = am.girl_of(parts[0])
        outs = []
        for n in parts:
            a, v = loaded[n]
            m = am.convert(a, v, nsk, template, hands, girl)
            data = m.encode()
            open(os.path.join(am.OUT, n + ".mot"), "wb").write(data)
            manifest.append(row_of(n, n, girl, a, m, data, uses, mid, am.is_loop(n), nidx))
            outs.append(n)
            done += 1
        if sufs in CATEGORY:
            cat, plist = CATEGORY[sufs], outs
        elif sufs in MERGE:
            cat, plan = MERGE[sufs]
            plist = []
            for new_suf, srcs in plan:
                srcn = [stem + s for s in srcs]
                if len(srcn) == 1:
                    plist.append(srcn[0])
                    continue
                a, v = concat([loaded[s] for s in srcn], stem + new_suf)
                m = am.convert(a, v, nsk, template, hands, girl, loop=False)
                data = m.encode()
                out = stem + new_suf
                open(os.path.join(am.OUT, out + ".mot"), "wb").write(data)
                manifest.append(row_of(out, "+".join(srcn), girl, a, m, data, uses, mid, False, nidx))
                plist.append(out)
        elif len(outs) == 1 and not am.is_loop(outs[0]):
            cat, plist = 0, outs
        else:
            cat, plist = None, outs
        mrows.append((mid, girl, "" if cat is None else str(cat), " ".join(plist),
                      " ".join(p for p in plist if am.is_loop(p)), uses, suggest(stem, groups)))
        if done % 50 < len(parts):
            log("  %d files..." % done)
    write_tsv(os.path.join(am.OUT, "manifest.tsv"),
              ["file", "arcade_source", "girl", "arcade_frames", "nlpp_last_frame", "loop", "root_motion", "bytes",
               "used_by", "motion", "nlpp_same"], manifest)
    write_tsv(os.path.join(am.OUT, "motions.tsv"),
              ["motion", "girl", "category", "parts", "loop_parts", "used_by", "suggested_use"], mrows)
    mp = []
    for (norm, grp), (kind, res, cnt, files) in sorted(mapping.items()):
        if kind == "symbolic":
            target, status = "NLPP id %d (%s)" % (res, norm), "nlpp_symbolic"
        elif kind == "file":
            outs, nl_files = [], []
            for f in res:
                n = am.nlpp_name(f)
                if n and n in nidx.path:
                    nl_files.append(n)
                else:
                    outs.append(f + ".mot")
            if not res:
                status, target = "missing_in_dump", ""
            elif nl_files and not outs:
                status, target = "nlpp_file", " ".join(nl_files)
            elif outs and not nl_files:
                status, target = "converted", " ".join(outs)
            else:
                status, target = "mixed", " ".join(outs + nl_files)
        else:
            status, target = "unknown", ""
        ids = ""
        if status in ("nlpp_file", "mixed"):
            ids = " ".join(str(i) for i in sorted(set().union(*[stem_ids.get(f[:-1], set()) for f in nl_files])))
        mp.append((norm, grp, str(cnt), status, target, ids,
                   " ".join(sorted(files)[:6]) + (" ..." if len(files) > 6 else "")))
    write_tsv(os.path.join(am.OUT, "mapping.tsv"),
              ["reference", "script_group", "uses", "status", "target", "nlpp_motion_ids", "scripts"], mp)
    log("%d part files + %d merged written, %d motions; %d script references (%d distinct per group)" % (
        done, len(manifest) - done, len(mrows), len(refs), len(mapping)))
    return [r[0] + ".mot" for r in manifest] + ["manifest.tsv", "motions.tsv", "mapping.tsv", "arcade_index.tsv"]


def suggest(base, groups):
    """suggested category of use, from the scripts that play it."""
    names = {"today": "today (今日は何の日)", "mg01": "minigame だるまさんがころんだ", "mg02": "minigame スイカ割り",
             "mg03": "minigame ノット30", "mg04": "minigame マシュマロ", "mg05": "minigame ダーツ",
             "mg06": "minigame しゃぼん玉", "mg07": "minigame 叩いて被ってジャンケンポン", "mg08": "minigame スピード",
             "mg09": "minigame シルエットクイズ", "fs01": "fashion show", "fs02": "fashion show",
             "ks01": "kiss", "skinship": "skinship", "date": "date", "prologue": "prologue", "result": "result",
             "qc": "qc"}
    if groups:
        return ", ".join(names.get(g, g) for g in groups)
    m = re.match(r"^am([af])(\d\d)_", base)
    if m:
        return "unreferenced arcade %s%s set" % (m.group(1), m.group(2))
    return "unreferenced"


def row_of(out, src, girl, a, m, data, uses, base, loop, nidx):
    root = any(tr.bone == 11 for tr in m.tracks)
    shared = am.nlpp_name(src) if "+" not in src else None
    return (out, src, girl, str(a.last_frame), str(m.last_frame), str(int(loop)), str(int(root)), str(len(data)),
            uses, base, shared if shared and shared in nidx.path else "")


def write_tsv(p, header, rows):
    with open(p, "w", encoding="utf-8") as f:
        f.write("\t".join(header) + "\n")
        for r in rows:
            f.write("\t".join(r) + "\n")


class ConcatTrack:
    def __init__(self, parts, getter):
        self.parts = parts
        self.getter = getter

    def sample(self, f):
        for a, off in reversed(self.parts):
            if f >= off:
                t = self.getter(a)
                if t is None:
                    return None
                return t.sample(min(f - off, a.last_frame))
        return None


class ConcatAnm:
    def __init__(self, anms, name):
        self.parts = []
        off = 0
        for a in anms:
            self.parts.append((a, off))
            off += a.last_frame
        self.last_frame = off
        self.name = name

    def rot(self, bone):
        if all(a.rot(bone) is None for a, _ in self.parts):
            return None
        return _Fallback(ConcatTrack(self.parts, lambda a: a.rot(bone)), (0.0, 0.0, 0.0, 1.0))

    def trans(self, bone):
        if all(a.trans(bone) is None for a, _ in self.parts):
            return None
        return ConcatTrack(self.parts, lambda a: a.trans(bone))

    def hands(self, f):
        for a, off in reversed(self.parts):
            if f >= off:
                return a.hands(min(f - off, a.last_frame))
        return (None, None)


class _Fallback:
    def __init__(self, track, default):
        self.track, self.default = track, default

    def sample(self, f):
        v = self.track.sample(f)
        return self.default if v is None else v


def concat(loaded, name):
    anms = [a for a, v in loaded]
    vanms = [v for a, v in loaded]
    a = ConcatAnm(anms, name)
    v = None
    if all(x is not None for x in vanms):
        v = ConcatAnm(vanms, name + ".vanm")
    return a, v
