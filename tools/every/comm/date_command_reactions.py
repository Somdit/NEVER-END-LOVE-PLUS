# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Per-command reactions of EVERY's date commands."""
import collections
import csv
import glob
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns

if os.environ.get("LPE_DATA_ROOT"):
    ns.ROOT = os.path.normpath(os.environ["LPE_DATA_ROOT"])
    ns.SCRIPT_ROOT = os.path.join(local_paths.WORK, "nlpp", "romfs", "script", "bin")
    ns.FUNCLIST = os.path.join(ns.SCRIPT_ROOT, "script", "lp2_scriptsys_funclist.bin")
import every_comm as ec

ROOT = ns.ROOT
EVERY_SRC = os.path.join(local_paths.WORK, "scripts")
NLPP_SRC = os.path.join(local_paths.WORK, "nlpp", "src", "script")
ARCADE_SRC = {"521": os.path.join(local_paths.WORK, "arcade", "date_talk", "src")}
TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "date_command_reactions.tsv")
CORPUS_OUT = os.path.join(local_paths.WORK, "nlpp", "dlc", "comm")
INC_OUT = os.path.join(local_paths.WP, "gen", "comm_cmd_react.inc")

GIRL_PREFIX = {"tkn": "t", "kby": "k", "ang": "a"}
GIRL_NAME = {"tkn": "Manaka", "kby": "Rinko", "ang": "Nene"}
GID = {"tkn": 1, "kby": 2, "ang": 3}
CONF = ("good", "ok", "weak")

EVERY_FAMILIES = (r"_kp03_\d{3}_", r"_kp06_", r"_kp08_", r"\d\d_ss\d\d_", r"\d\d_ks\d\d_")

SAFE_BUILTINS = {
    "motion", "nextMotion", "nextMotionQueue", "setFace", "setNextFace", "setNextFaceQueue", "waitTime",
    "cmdAllWait", "setBitFlag", "getSituation", "getGirlLevel", "getNowSpotId",
    "setMotionFull", "blankTime", "cheeklessFace", "facelessMotion", "playSingleMotion", "resetMotion",
    "random", "rand", "getRandom", "setLookAt", "lookAt", "setEyeLookAt", "faceTo", "doseSheWearJapaneseCloth",
    "isTalkingTime", "sdSeCall", "setCheek", "cheek", "setBlush", "getTimeZone", "getSeason",
    "turnFaceInKanojyoPlus", "turnFaceTowardCamera", "turnEyesTowardCamera",
}

STMT_FACE = re.compile(r"(FACE_EXPRESSION_TYPE_\w+)")
STMT_MOTION = re.compile(r"[@#](?:motion|setMotionFull|nextMotion\w*|facelessMotion|playSingleMotion)\(\s*([A-Z][A-Z0-9_]+)")
STMT_TXN = re.compile(r"\b(TXN_\w+)")
STMT_VOICE = re.compile(r"voice>\s*(SD_\w+)")
STMT_CALL = re.compile(r"\bcall\s+%(\w+)")
STMT_BUILTIN = re.compile(r"[@#](\w+)\(")
NLPP_KEY = re.compile(r"^[tka]\d{3}_\d{4}_\d$")


def _strip(line):
    return line.split("//", 1)[0].rstrip()


def _read_csv(path):
    """{TXN id: (text, voice)} of an EVERY or NLPP line table."""
    out = {}
    if not os.path.exists(path):
        return out
    raw = open(path, encoding="utf-8-sig", errors="replace").read()
    for row in csv.reader(io.StringIO(raw)):
        if row and row[0].startswith("TXN_"):
            text = row[2].replace("\n", "") if len(row) > 2 else ""
            voice = row[3] if len(row) > 3 else ""
            out[row[0]] = (text, voice)
    return out


_nlpp_files = {}


def nlpp_file(stem):
    if stem not in _nlpp_files:
        blocks, cur = {}, None
        src_dir = ARCADE_SRC.get(stem[1:], NLPP_SRC)
        p = os.path.join(src_dir, stem + ".txt")
        if os.path.exists(p):
            for line in open(p, encoding="utf-8", errors="replace"):
                s = _strip(line)
                if s.startswith("%"):
                    cur = blocks.setdefault(s[1:].strip(), [])
                elif cur is not None and s.strip():
                    cur.append(s.strip())
        _nlpp_files[stem] = (blocks, _read_csv(os.path.join(src_dir, stem + ".csv")))
    return _nlpp_files[stem]


def nlpp_text_of_voice(sd):
    """SD_T127_0097_0 -> the NLPP line with that voice (ss / ks scripts name only the voice)."""
    m = re.match(r"SD_([TKA]\d{3})_(\d{4})_(\d)", sd)
    if not m:
        return ""
    stem = m.group(1).lower()
    _, tab = nlpp_file(stem)
    t = tab.get("TXN_%s_%s_%s_000" % (m.group(1), m.group(2), m.group(3)))
    return t[0] if t else ""


def every_statements(name):
    p = os.path.join(EVERY_SRC, name + ".txt")
    if not os.path.exists(p):
        return None, {}
    st = [_strip(x).strip() for x in open(p, encoding="utf-8-sig", errors="replace")]
    return [s for s in st if s], _read_csv(os.path.join(EVERY_SRC, name + ".csv"))


def split_ref(ref):
    """'a120_0072_0@NLPV_78899' -> ('a120_0072_0', 'NLPV_78899')."""
    base, _, voice = ref.partition("@")
    return base, voice


def source_of(ref):
    """EVERY (scene name), ARCADE (<g>521 key) or NLPP (NLPP key)."""
    base = split_ref(ref)[0]
    if not NLPP_KEY.match(base):
        return "EVERY"
    return "ARCADE" if base[1:4] in ARCADE_SRC else "NLPP"


def statements(ref):
    """(statements, line table) of an EVERY scene name or an NLPP key, or (None, {})."""
    if NLPP_KEY.match(ref):
        blocks, tab = nlpp_file(ref[:4])
        return blocks.get(ref), tab
    return every_statements(ref)


Line = collections.namedtuple("Line", "ref txn text voice face motion")


def lines(ref, depth=0, seen=None):
    """the voiced/text lines of a reference in order, following calls (EVERY's kp03 scenes are wrappers around NLPP blocks)."""
    base, voice = split_ref(ref)
    if voice:
        ls = [ln for ln in lines(base)[0] if ln.voice == voice][:1]
        return [ln._replace(ref=ref) for ln in ls], set(), []
    seen = seen if seen is not None else set()
    out, used, calls = [], set(), []
    if ref in seen or depth > 3:
        return out, used, calls
    seen.add(ref)
    st, tab = statements(ref)
    if st is None:
        return out, used, calls
    face = motion = ""
    for s in st:
        for b in STMT_BUILTIN.findall(s):
            used.add(b)
        m = STMT_MOTION.search(s)
        if m and m.group(1) != "MOTION_INHERIT":
            motion = m.group(1)
        f = STMT_FACE.findall(s)
        if f:
            face = f[-1]
        c = STMT_CALL.search(s)
        if c:
            calls.append(c.group(1))
            o, u, _ = lines(c.group(1), depth + 1, seen)
            out += o
            used |= u
            continue
        v = STMT_VOICE.search(s)
        if v:
            out.append(Line(ref, "", nlpp_text_of_voice(v.group(1)), v.group(1), face, motion))
            continue
        if s.startswith(("msgTextDisp", "msgText")):
            for t in STMT_TXN.findall(s):
                text, voice = tab.get(t, ("", ""))
                out.append(Line(ref, t, text, voice, face, motion))
        elif s.startswith("selTextDisp"):
            opts = [tab.get(t, ("", ""))[0] for t in STMT_TXN.findall(s)]
            out.append(Line(ref, "", "[choice] " + " / ".join(opts), "", "", ""))
    return out, used, calls


def every_scenes(girl):
    """EVERY scene names of one girl in the searched families, compiled into the DLC."""
    km = ec.load_keymap()
    pat = re.compile("^%s(%s)" % (girl, "|".join(EVERY_FAMILIES)))
    return sorted(n for n in km if pat.match(n) and ec.compiled(km[n]))


def corpus(girl, out_dir=CORPUS_OUT):
    """write <girl>: one row per line of every candidate scene (EVERY) and of every NLPP block of that girl (NLPP), for searching by keyword."""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "date_cmd_corpus_%s.tsv" % girl)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        f.write("src\tref\tvoice\tface\tmotion\ttext\n")
        for name in every_scenes(girl):
            for ln in lines(name)[0]:
                f.write("EVERY\t%s\t%s\t%s\t%s\t%s\n" % (name, ln.voice, ln.face, ln.motion, ln.text))
                n += 1
        letter = GIRL_PREFIX[girl]
        for num in ARCADE_SRC:
            blocks, _ = nlpp_file(letter + num)
            for key in blocks:
                if key.endswith("_0000_0"):
                    continue
                for ln in lines(key)[0]:
                    if ln.ref == key and ln.voice:
                        f.write("ARCADE\t%s\t%s\t%s\t%s\t%s\n" % (key, ln.voice, ln.face, ln.motion, ln.text))
                        n += 1
        for p in sorted(glob.glob(os.path.join(NLPP_SRC, letter + "[0-9][0-9][0-9].txt"))):
            stem = os.path.basename(p)[:-4]
            blocks, tab = nlpp_file(stem)
            for key in blocks:
                for ln in lines(key)[0]:
                    if ln.ref == key:
                        f.write("NLPP\t%s\t%s\t%s\t%s\t%s\n" % (key, ln.voice, ln.face, ln.motion, ln.text))
                        n += 1
            _nlpp_files.pop(stem, None)
    print("%s: %d lines" % (path, n))


Pick = collections.namedtuple("Pick", "cmd name girl ref src conf note")


def load_table(path=TABLE):
    out = []
    for i, row in enumerate(open(path, encoding="utf-8")):
        row = row.rstrip("\n")
        if not row or row.startswith("#") or row.startswith("cmd\t"):
            continue
        f = row.split("\t")
        if len(f) != 7:
            raise ValueError("%s:%d: %d fields" % (path, i + 1, len(f)))
        out.append(Pick(int(f[0]), f[1], f[2], f[3], f[4], f[5], f[6]))
    return out


def card_commands():
    """the command ids the 198 cards carry -> name."""
    m = ec.Model()
    names = {c: v["name"] for (g, c), v in m.commands.items()}
    return {c["cmd"]: names[c["cmd"]] for c in m.cards}


def check(picks):
    """every ref exists for its girl, is callable (EVERY: compiled in the DLC), has voiced lines, uses only state-free builtins."""
    km = ec.load_keymap()
    pooled = {g: {name for *_, name in ec.reactions(g, km)} for g in GIRL_PREFIX}
    errors, warns = [], []
    cmds = card_commands()
    have = collections.defaultdict(list)
    for p in picks:
        have[(p.cmd, p.girl)].append(p)
        where = "%d %s %s" % (p.cmd, p.girl, p.ref)
        if p.cmd not in cmds:
            errors.append("%s: not a card command" % where)
        elif cmds[p.cmd] != p.name:
            errors.append("%s: name %s != %s" % (where, p.name, cmds[p.cmd]))
        if p.conf not in CONF or p.src != source_of(p.ref):
            errors.append("%s: bad conf/src (%s is %s)" % (where, p.ref, source_of(p.ref)))
        base, voice = split_ref(p.ref)
        if p.src != "EVERY":
            if base[0] != GIRL_PREFIX[p.girl]:
                errors.append("%s: not a key of this girl" % where)
        else:
            if not base.startswith(p.girl):
                errors.append("%s: not an EVERY scene of this girl" % where)
            elif base not in km or not ec.compiled(km[base]):
                errors.append("%s: not compiled into the DLC" % where)
        ls, used, _ = lines(p.ref)
        if not ls:
            errors.append("%s: no lines%s" % (where, " (voice not in the block)" if voice else ""))
        elif not any(ln.voice for ln in ls):
            errors.append("%s: no voiced line" % where)
        bad = sorted(b for b in used if b not in SAFE_BUILTINS)
        if bad and p.ref not in pooled[p.girl]:
            errors.append("%s: block uses %s (pick a line: key@VOICE)" % (where, ",".join(bad)))
    for c in cmds:
        for g in GIRL_PREFIX:
            n = len(have.get((c, g), ()))
            if not 1 <= n <= 6:
                errors.append("%d %s %s: %d picks" % (c, cmds[c], g, n))
    return errors, warns


def best_conf(ps):
    return min((CONF.index(p.conf) for p in ps), default=len(CONF))


SOURCES = ("EVERY", "ARCADE", "NLPP")


def stats(picks):
    """per girl: commands whose best pick is good / ok / weak."""
    by = collections.defaultdict(list)
    for p in picks:
        by[(p.girl, p.cmd)].append(p)
    rows = []
    for g in GIRL_PREFIX:
        cnt, best, src = collections.Counter(), collections.Counter(), collections.Counter()
        for (gg, c), ps in by.items():
            if gg != g:
                continue
            b = best_conf(ps)
            cnt[CONF[b]] += 1
            top = [p for p in ps if CONF.index(p.conf) == b]
            best[min(SOURCES.index(p.src) for p in top)] += 1
            for p in ps:
                src[p.src] += 1
        rows.append((g, cnt, collections.Counter({SOURCES[k]: v for k, v in best.items()}), src))
    return rows


def plugin_rows(picks, model=None):
    """per girl: ({cmd: [(case index, conf, level)]}, [(extra ref, key to call or None)], count of every_comm.reactions())."""
    model = model or ec.Model()
    km = ec.load_keymap()
    out = {}
    for g in GIRL_PREFIX:
        react = model.react[g]
        index = {name: i + 1 for i, (_, _, _, name) in enumerate(react)}
        level = {name: lv for (_, lv, _, name) in react}
        extra = []
        per = collections.OrderedDict()
        for p in picks:
            if p.girl != g:
                continue
            if p.ref not in index:
                extra.append(p.ref)
                index[p.ref] = len(react) + len(extra)
            lv = level.get(p.ref)
            if lv is None:
                m = re.match(r"^[a-z]{3}(\d\d)_(?:ss|ks)", p.ref)
                lv = int(m.group(1)) if m else 0
            per.setdefault(p.cmd, []).append((index[p.ref], CONF.index(p.conf), lv))
        out[g] = (per, [(r, None if split_ref(r)[1] else r if NLPP_KEY.match(r) else km[r]) for r in extra],
                  len(react))
    return out


LINES_OUT = os.path.join(CORPUS_OUT, "cmd_react_extra.tsv")
STAND_DEFAULT = "LN_TSUUJYOU_01_00"
_motion_names = None


def stand_motion(motion):
    global _motion_names
    if _motion_names is None:
        import json
        consts = json.load(open(os.path.join(local_paths.WORK, "consts.json"), encoding="utf-8"))
        _motion_names = set(consts["ScriptMotionList"])
    if not motion:
        return ""
    if motion.startswith(("LS_WALK", "LP_TABLE")):
        return STAND_DEFAULT
    for a, b in (("LW_", "LN_"), ("LS_", "LN_"), ("AW_", "AN_")):
        if motion.startswith(a):
            m = b + motion[len(a):]
            return m if m in _motion_names else STAND_DEFAULT
    return motion


def gen(picks, path=INC_OUT, lines_path=LINES_OUT):
    """comm_cmd_react.inc: kCmdReact (per girl, per card command: start/count into kCmdReactIdx) and the count of extra dispatcher cases per girl."""
    rows = plugin_rows(picks)
    cmds = sorted(card_commands())
    L = ["// Generated by tools/every/comm/date_command_reactions.py from date_command_reactions.tsv - do not edit.",
         "// Per date command, per girl: the reactions picked for that action (case indices of the",
         "// session script's dispatcher: every_comm.reactions() order, then the extra cases of",
         "// work/nlpp/dlc/comm/cmd_react_extra.tsv in its order).", "",
         "struct CmdReactIdx { u16 index; u8 conf, level; };   // conf 0 good, 1 ok, 2 weak; level 0 any, 1..5 ss/ks",
         "struct CmdReactRef { u16 cmd; u16 start; u8 count; };",
         "constexpr u16 kCmdReactCmds = %d;" % len(cmds)]
    idx, refs, extra_counts = [], [], []
    for g in GIRL_PREFIX:
        per, extra, _ = rows[g]
        gref = []
        for c in cmds:
            start = len(idx)
            for i, conf, lv in per.get(c, ()):
                idx.append("{%d,%d,%d}" % (i, conf, lv))
            gref.append("{%d,%d,%d}" % (c, start, len(idx) - start))
        refs.append("{%s}" % ",".join(gref))
        extra_counts.append(len(extra))
    L.append("const CmdReactIdx kCmdReactIdx[%d] = {%s};" % (len(idx), ",".join(idx)))
    L.append("const CmdReactRef kCmdReact[3][%d] = {\n    %s};" % (len(cmds), ",\n    ".join(refs)))
    L.append("constexpr u16 kCmdReactExtraCount[3] = {%s};" % ",".join(map(str, extra_counts)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")
    os.makedirs(os.path.dirname(lines_path), exist_ok=True)
    with open(lines_path, "w", encoding="utf-8") as f:
        f.write("girl\tcase\tref\tcall\ttxn\tvoice\tface\tmotion\tstand_motion\ttext\n")
        for g in GIRL_PREFIX:
            _, extra, base = rows[g]
            for n, (ref, key) in enumerate(extra):
                ln = lines(ref)[0][0] if key is None else Line(ref, "", "", "", "", "")
                f.write("%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (
                    g, base + n + 1, ref, key or "", ln.txn, ln.voice, ln.face, ln.motion,
                    stand_motion(ln.motion), ln.text))
    print("%s: %d commands x 3 girls, %d picks; extra cases %s -> %s" % (
        path, len(cmds), len(idx), extra_counts, lines_path))


def main(argv):
    out = io.TextIOWrapper(open(sys.stdout.fileno(), "wb", closefd=False), encoding="utf-8")
    cmd = argv[0] if argv else "check"
    if cmd == "corpus":
        for g in (argv[1:] or GIRL_PREFIX):
            corpus(g)
        return 0
    if cmd == "show":
        for ref in argv[1:]:
            ls, used, calls = lines(ref)
            out.write("%s [%s] builtins: %s\n" % (ref, source_of(ref), ",".join(sorted(used))))
            for ln in ls:
                out.write("    %-20s %-18s %-24s %s\n" % (ln.voice or "-", ln.face.replace("FACE_EXPRESSION_TYPE_", ""),
                                                        ln.motion, ln.text))
        out.flush()
        return 0
    picks = load_table()
    if cmd == "check":
        errors, warns = check(picks)
        for w in warns:
            out.write("warn: %s\n" % w)
        for e in errors:
            out.write("ERROR: %s\n" % e)
        out.write("%d picks, %d errors, %d warnings\n" % (len(picks), len(errors), len(warns)))
        out.flush()
        return 1 if errors else 0
    if cmd == "lines":
        want = int(argv[1]) if len(argv) > 1 else None
        for p in picks:
            if want is not None and p.cmd != want:
                continue
            out.write("%d %s %s %s [%s/%s] %s\n" % (p.cmd, p.name, p.girl, p.ref, p.src, p.conf, p.note))
            for ln in lines(p.ref)[0]:
                out.write("    %-22s %-34s %-24s %s\n" % (ln.voice or "-", ln.face.replace("FACE_EXPRESSION_TYPE_", ""),
                                                        ln.motion, ln.text))
        out.flush()
        return 0
    if cmd == "stats":
        for g, cnt, best, src in stats(picks):
            out.write("%s %-6s commands: good %2d  ok %2d  weak %2d | best pick from EVERY %2d, ARCADE %2d,"
                      " NLPP %2d | picks EVERY %d, ARCADE %d, NLPP %d\n" % (
                          g, GIRL_NAME[g], cnt["good"], cnt["ok"], cnt["weak"], best["EVERY"], best["ARCADE"],
                          best["NLPP"], src["EVERY"], src["ARCADE"], src["NLPP"]))
        out.flush()
        return 0
    if cmd == "gen":
        errors, _ = check(picks)
        if errors:
            print("table has %d errors (run check)" % len(errors))
            return 1
        gen(picks)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
