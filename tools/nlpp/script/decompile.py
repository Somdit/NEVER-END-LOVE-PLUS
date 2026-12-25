# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Decompile New Love Plus+ scripts (SOB2 bytecode + SDL2 dialogue) into source in LovePlus EVERY's script syntax plus an EVERY-style line table (CSV)."""
import csv
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nlpscript as ns

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
OUT_ROOT = os.path.join(local_paths.WORK, "nlpp", "src")
CONSTS = os.path.join(local_paths.WORK, "consts.json")
FLAGS = os.path.join(local_paths.WORK, "nlpp", "build", "script_flags.json")

END, PUSH, POP, DROP = 0x00, 0x01, 0x02, 0x03
JMP, JT, JF, EXIT, NOP, CALLSCR = 0x10, 0x11, 0x12, 0x13, 0x14, 0x16
TEST, CASE = 0x20, 0x21
LD0, LD1, LDI, LDI32, BOOL, NEG = 0x30, 0x31, 0x32, 0x33, 0x34, 0x35
LDSYS, LDG, LDL, STSYS, STG, STL = 0x40, 0x41, 0x42, 0x43, 0x44, 0x45
BINOPS = {0x50: "+", 0x51: "-", 0x52: "*", 0x53: "/", 0x54: "&", 0x55: "|", 0x56: "^",
          0x57: "==", 0x58: "!=", 0x59: ">=", 0x5A: ">", 0x5B: "<=", 0x5C: "<"}
MSG, CHOICE, CALL = 0x83, 0x84, 0x87
LOADS = (LDI, LDI32, LDSYS, LDG, LDL)

PREC = {"||": 1, "&&": 2, "|": 3, "^": 4, "&": 5, "==": 6, "!=": 6,
        "<": 7, ">": 7, "<=": 7, ">=": 7, "+": 8, "-": 8, "*": 9, "/": 9}

ARG_CLASSES = {
    "motion": {0: "ScriptMotionList"},
    "nextMotion": {0: "ScriptMotionList", 1: "LOOP"},
    "nextMotionQueue": {0: "ScriptMotionList"},
    "setFace": {0: "FACE"},
    "setNextFace": {0: "FACE"},
    "setNextFaceQueue": {0: "FACE"},
    "doseSheWearJapaneseCloth": {0: "GIRL"},
    "setBitFlag": {0: "SCRIPTFLAG"},
    "getBitFlag": {0: "SCRIPTFLAG"},
}
CLASS_SOURCES = {
    "ScriptMotionList": ("ScriptMotionList", ""),
    "FACE": ("CharacterFaceTypes", "FACE_EXPRESSION_TYPE_"),
    "GIRL": {0: "GIRL_TKN", 1: "GIRL_KBY", 2: "GIRL_ANG"},
    "LOOP": {0x7FFFFFFF: "LOOP_LOCK_TIME"},
}


class DecompileError(Exception):
    pass


def load_consts():
    try:
        return json.load(open(CONSTS, encoding="utf-8"))
    except OSError:
        return {}


class Namer:
    """number -> constant name for the arguments listed in ARG_CLASSES."""

    def __init__(self, enabled=True):
        self.rev = {}
        if not enabled:
            return
        consts = load_consts()
        for cls, src in CLASS_SOURCES.items():
            if isinstance(src, dict):
                self.rev[cls] = dict(src)
                continue
            table, prefix = src
            r = {}
            for name, v in consts.get(table, {}).items():
                if isinstance(v, int) and v >= 0 and name.startswith(prefix):
                    r.setdefault(v, name)
            self.rev[cls] = r
        try:
            fl = json.load(open(FLAGS, encoding="utf-8"))["flags"]
            self.rev["SCRIPTFLAG"] = {v: k for k, v in fl.items()}
        except OSError:
            pass

    def name(self, func, argi, value):
        cls = ARG_CLASSES.get(func, {}).get(argi)
        if cls is None:
            return None
        return self.rev.get(cls, {}).get(value)


class Block:
    """Structure one SOB2 block into statements."""

    def __init__(self, sob, funcs):
        self.sob = sob
        self.funcs = funcs
        self.ins = list(ns.iter_code(sob.code))
        self.pcs = [p for p, _, _ in self.ins]
        self.idx = {p: i for i, p in enumerate(self.pcs)}
        self.idx[len(sob.code)] = len(self.ins)
        self.target = {}
        self.sources = {}
        for i, (pc, op, w) in enumerate(self.ins):
            if op in (JMP, JT, JF):
                rel = (w[0] << 16) | w[1]
                if rel & 0x80000000:
                    rel -= 1 << 32
                t = pc + 4 + 2 + rel
                if t not in self.idx:
                    raise DecompileError("jump into an instruction at %#x" % pc)
                self.target[i] = self.idx[t]
                self.sources.setdefault(self.idx[t], []).append(i)


    def leaf(self, op, w):
        if op == LDI:
            return ("num", w[0], 16)
        if op == LDI32:
            return ("num", (w[0] << 16) | w[1], 32)
        return ("var", {LDSYS: "sys", LDG: "g", LDL: "l"}[op], w[0])

    def run(self, i, end, stack):
        """Evaluate expression instructions from i."""
        acc = None
        free = i
        ins = self.ins
        while i < end:
            if i != free and i in self.sources:
                break
            pc, op, w = ins[i]
            if op in LOADS:
                if acc is not None:
                    break
                acc = self.leaf(op, w)
                i += 1
            elif op == PUSH:
                if acc is None:
                    break
                stack.append(acc)
                acc = None
                i += 1
            elif op in BINOPS:
                if acc is not None or len(stack) < 2:
                    break
                r = stack.pop()
                l_ = stack.pop()
                acc = ("bin", BINOPS[op], l_, r)
                i += 1
            elif op == NEG:
                if acc is None:
                    break
                acc = ("neg", acc)
                i += 1
            elif op == BOOL:
                if acc is None:
                    break
                acc = ("bool", acc)
                i += 1
            elif op == CALL:
                if acc is not None or not stack:
                    break
                argc = stack[-1]
                if argc[0] != "num" or argc[2] != 16 or len(stack) < argc[1] + 1:
                    break
                n = argc[1]
                if i + 1 >= end or ins[i + 1][1] != DROP or ins[i + 1][2] != (n + 1,) \
                        or (i + 1) in self.sources:
                    break
                args = stack[len(stack) - 1 - n:len(stack) - 1][::-1]
                del stack[len(stack) - 1 - n:]
                acc = ("call", (w[0] << 16) | w[1], args)
                i += 2
            elif op == TEST:
                if acc is None or i + 1 >= end or ins[i + 1][1] not in (JT, JF):
                    break
                L = self.target[i + 1]
                if not (i + 2 < L - 1 and L <= end and ins[L - 1][1] == TEST
                        and self.sources.get(L) == [i + 1] and (i + 1) not in self.sources):
                    break
                b, st2, j2 = self.run(i + 2, L - 1, [])
                if j2 != L - 1 or st2 or b is None:
                    break
                acc = ("log", "||" if ins[i + 1][1] == JT else "&&", acc, b)
                i = free = L
            else:
                break
        self.last_free = free
        return acc, stack, i


    def block(self, i, end, tail_label=True):
        out = []
        ins = self.ins
        while i < end:
            if i in self.sources:
                out.append(("label", i))
            pc, op, w = ins[i]
            if op == LD0 and i + 1 < end and ins[i + 1][1] == EXIT and (i + 1) not in self.sources:
                out.append(("exit",))
                i += 2
                continue
            if op == MSG:
                out.append(("msg", w[0]))
                i += 1
                continue
            if op == CHOICE:
                if not w or w[0] != len(w) - 1:
                    raise DecompileError("odd choice operand at %#x" % pc)
                out.append(("sel", list(w[1:])))
                i += 1
                continue
            if op == CALLSCR:
                out.append(("callscr", struct.pack(">4H", *w)))
                i += 1
                continue
            if op == JMP:
                out.append(("goto", self.target[i]))
                i += 1
                continue
            acc, stack, j = self.run(i, end, [])
            nxt = ins[j][1] if j < end else None
            if acc is not None and not stack:
                if nxt in (STL, STG, STSYS) and (j not in self.sources or j == self.last_free):
                    kind = {STL: "l", STG: "g", STSYS: "sys"}[nxt]
                    out.append(("set", (kind, ins[j][2][0]), acc))
                    i = j + 1
                    continue
                if nxt == TEST and j + 1 < end and ins[j + 1][1] == JF \
                        and (j not in self.sources or j == self.last_free) \
                        and (j + 1) not in self.sources:
                    i = self.parse_if(acc, j, end, out)
                    continue
                if acc[0] == "call":
                    out.append(("do", acc))
                    i = j
                    continue
            if acc is not None and len(stack) == 1 and nxt == CASE:
                i = self.parse_case(stack[0], acc, j, end, out)
                continue
            raise DecompileError("cannot structure at %#x (%s)" % (pc, ns_op(op)))
        if tail_label and end in self.sources and end < len(ins):
            out.append(("label", end))
        return out

    def parse_if(self, cond, j, end, out):
        """cond test jf T."""
        T = self.target[j + 1]
        if not (j + 2 <= T <= end):
            raise DecompileError("if with backward/outer jf at %#x" % self.pcs[j])
        if T - 1 >= j + 2 and self.ins[T - 1][1] == JMP:
            e = self.target[T - 1]
            if T <= e <= end:
                try:
                    then = self.block(j + 2, T - 1)
                    if not [x for x in then if x[0] != "label"]:
                        out.append(("if", cond, then + [("goto", e)], None))
                        return T
                    els = self.block(T, e)
                    out.append(("if", cond, then, els))
                    return e
                except DecompileError:
                    pass
        then = self.block(j + 2, T)
        out.append(("if", cond, then, None))
        return T

    def parse_case(self, value, k, j, end, out):
        """value push K case pop jf T ...; j = index of the case instruction."""
        res = self.case_from(value, k, j, end, None)
        if res is None:
            raise DecompileError("cannot structure case at %#x" % self.pcs[j])
        whens, els, nxt = res
        out.append(("case", value, whens, els))
        return nxt

    def case_from(self, value, k, j, end, END):
        """Structure the when at instruction j (its case op) and everything after it."""
        ins = self.ins
        if not (j + 2 < end and ins[j + 1][1] == POP and ins[j + 2][1] == JF
                and not {j, j + 1, j + 2} & set(self.sources)):
            return None
        T = self.target[j + 2]
        if not (j + 3 <= T <= end):
            return None
        options = []
        if T - 1 >= j + 3 and ins[T - 1][1] == JMP:
            t = self.target[T - 1]
            if T <= t <= end and (END is None or t == END):
                options.append((T - 1, t))
        options.append((T, None))
        for body_end, e in options:
            try:
                body = self.block(j + 3, body_end)
            except DecompileError:
                continue
            end2 = END if END is not None else e
            if e is not None and T < end2 and T < end and ins[T][1] == PUSH:
                acc, st, j2 = self.run(T + 1, end, [value])
                if acc is not None and len(st) == 1 and j2 < end and ins[j2][1] == CASE:
                    res = self.case_from(value, acc, j2, end, end2)
                    if res is not None:
                        whens, els, nxt = res
                        return [(k, body)] + whens, els, nxt
            if e is not None:
                try:
                    els = self.block(T, end2)
                except DecompileError:
                    continue
                return [(k, body)], els, end2
            if end2 is None or end2 == T:
                return [(k, body)], None, T
        return None


def ns_op(op):
    return "op%02x" % op


class Renderer:
    def __init__(self, funcs, namer, txn_prefix):
        self.funcs = funcs
        self.namer = namer
        self.txn = txn_prefix
        self.used_labels = set()
        self.rendered = set()

    def num(self, v, width):
        if width == 32 and v < 0x10000:
            return "0x%08x" % v
        if width == 32:
            return "0x%x" % v
        return str(v)

    def expr(self, e, ctx=None):
        k = e[0]
        if k == "num":
            if ctx is not None and not (e[2] == 32 and e[1] < 0x10000):
                nm = self.namer.name(ctx[0], ctx[1], e[1])
                if nm:
                    return nm
            return self.num(e[1], e[2])
        if k == "var":
            kind, n = e[1], e[2]
            if kind == "l":
                return "VARL_%d" % n
            if kind == "g":
                return "VARG_%d" % n
            return "$select" if n == 0 else "$sys%d" % n
        if k in ("neg", "bool"):
            a = e[1]
            s = self.expr(a)
            pre = "-" if k == "neg" else "!!"
            return pre + s if a[0] in ("num", "var", "call", "neg", "bool") else pre + "(%s)" % s
        if k == "call":
            name = self.funcs.get(e[1], "func_%d" % e[1])
            args = [self.expr(a, (name, i)) for i, a in enumerate(e[2])]
            return "@%s(%s)" % (name, ", ".join(args))
        if k in ("bin", "log"):
            op = e[1]
            p = PREC[op]
            l_ = self.expr(e[2])
            r = self.expr(e[3])
            if e[2][0] in ("bin", "log") and PREC[e[2][1]] < p:
                l_ = "(%s)" % l_
            if e[3][0] in ("bin", "log") and PREC[e[3][1]] <= p:
                r = "(%s)" % r
            return "%s %s %s" % (l_, op, r)
        raise DecompileError("bad expr %r" % (e,))

    def label(self, i, pcs, code_len):
        pc = pcs[i] if i < len(pcs) else code_len
        return "L%04x" % pc

    def stmts(self, body, ind, pcs, code_len, lines):
        tab = "\t" * ind
        for s in body:
            k = s[0]
            if k == "label":
                if s[1] in self.used_labels and self.sites.get(s[1]) == id(s):
                    lines.append(":%s" % self.label(s[1], pcs, code_len))
            elif k == "exit":
                lines.append(tab + "exit")
            elif k == "msg":
                lines.append(tab + "msgTextDisp %s_%03d" % (self.txn, s[1]))
            elif k == "sel":
                lines.append(tab + "selTextDisp " + ", ".join("%s_%03d" % (self.txn, m) for m in s[1]))
            elif k == "callscr":
                lines.append(tab + "call %" + ns.key_name(s[1]))
            elif k == "goto":
                lines.append(tab + "goto " + self.label(s[1], pcs, code_len))
            elif k == "set":
                (kind, n), e = s[1], s[2]
                lhs = {"l": "VARL_%d", "g": "VARG_%d", "sys": "$sys%d"}[kind] % n
                if kind == "sys" and n == 0:
                    lhs = "$select"
                lines.append(tab + "%s = %s" % (lhs, self.expr(e)))
            elif k == "do":
                lines.append(tab + self.expr(s[1]))
            elif k == "if":
                self.render_if(s, ind, pcs, code_len, lines, "if")
                lines.append(tab + "end")
            elif k == "case":
                lines.append(tab + "case " + self.expr(s[1]))
                for kv, b in s[2]:
                    lines.append(tab + "when " + self.expr(kv))
                    self.stmts(b, ind + 1, pcs, code_len, lines)
                if s[3] is not None:
                    lines.append(tab + "else")
                    self.stmts(s[3], ind + 1, pcs, code_len, lines)
                lines.append(tab + "end")
            else:
                raise DecompileError("bad stmt %r" % (s,))

    def render_if(self, s, ind, pcs, code_len, lines, word):
        tab = "\t" * ind
        _, cond, then, els = s
        lines.append(tab + "%s %s" % (word, self.expr(cond)))
        self.stmts(then, ind + 1, pcs, code_len, lines)
        if els is None:
            return
        real = [x for x in els if not (x[0] == "label" and x[1] not in self.used_labels)]
        if len(real) == 1 and real[0][0] == "if":
            self.render_if(real[0], ind, pcs, code_len, lines, "elsif")
            return
        lines.append(tab + "else")
        self.stmts(els, ind + 1, pcs, code_len, lines)


def collect_gotos(body, acc):
    for s in body:
        if s[0] == "goto":
            acc.add(s[1])
        elif s[0] == "if":
            collect_gotos(s[2], acc)
            if s[3] is not None:
                collect_gotos(s[3], acc)
        elif s[0] == "case":
            for _, b in s[2]:
                collect_gotos(b, acc)
            if s[3] is not None:
                collect_gotos(s[3], acc)


def collect_labels(body, acc, depth=0, sites=None):
    for s in body:
        if s[0] == "label":
            acc.add(s[1])
            if sites is not None and (s[1] not in sites or sites[s[1]][0] > depth):
                sites[s[1]] = (depth, id(s))
        elif s[0] == "if":
            collect_labels(s[2], acc, depth + 1, sites)
            if s[3] is not None:
                collect_labels(s[3], acc, depth + 1, sites)
        elif s[0] == "case":
            for _, b in s[2]:
                collect_labels(b, acc, depth + 1, sites)
            if s[3] is not None:
                collect_labels(s[3], acc, depth + 1, sites)


def decompile_block(kb, sob, sdl, funcs, namer):
    """Returns (source lines, csv rows) for one block."""
    name = ns.key_name(kb)
    txn = "TXN_" + name.upper()
    blk = Block(sob, funcs)
    if [l for l, _ in sob.labels] != sorted(l for l, _ in sob.labels):
        raise DecompileError("%s: label table not sorted by id" % name)
    labs = sorted(sob.labels, key=lambda x: (x[1], x[0]))
    offs = [o for _, o in labs]
    starts = [blk.idx.get(o) for o in offs]
    if None in starts:
        raise DecompileError("%s: label inside an instruction" % name)
    sections = []
    for n, (lid, off) in enumerate(labs):
        a = starts[n]
        b = starts[n + 1] if n + 1 < len(labs) else len(blk.ins)
        body = blk.block(a, b, tail_label=False)
        sections.append((lid, body))
    gotos = set()
    labels = set()
    for _, body in sections:
        collect_gotos(body, gotos)
        collect_labels(body, labels)
    missing = gotos - labels
    for i in list(missing):
        if i in starts:
            n = starts.index(i)
            sections[n] = (sections[n][0], [("label", i)] + sections[n][1])
            missing.discard(i)
        elif i == len(blk.ins):
            sections[-1] = (sections[-1][0], sections[-1][1] + [("label", i)])
            missing.discard(i)
    if missing:
        raise DecompileError("%s: goto into the middle of a statement" % name)
    r = Renderer(funcs, namer, txn)
    r.used_labels = gotos
    sites = {}
    for _, body in sections:
        collect_labels(body, set(), 0, sites)
    r.sites = {i: v[1] for i, v in sites.items()}
    lines = []
    meta = "//@block %s sob=%s sdl=%s salt=%s" % (name, sob.key.hex(), sdl.key.hex() if sdl else "-",
                                                 sob.salt.hex())
    default_vars = [0x44000000 | (4 * k) for k in range(len(sob.vars))]
    if sob.vars and sob.vars != default_vars:
        meta += " vars=" + ",".join("%08x" % v for v in sob.vars)
    elif sob.vars:
        meta += " nvars=%d" % len(sob.vars)
    if sob.gap:
        meta += " gap=" + sob.gap.hex()
    if sob.trailer != b"\0":
        meta += " trailer=" + sob.trailer.hex()
    lines.append(meta)
    for lid, body in sections:
        sec = name if lid == 0 else "%s_%03d" % (name, lid - 1)
        lines.append("%" + sec)
        r.stmts(body, 1, blk.pcs, len(sob.code), lines)
        if not body_ends_with_exit(body):
            lines.append("\t//@fallthrough")
        lines.append("")
    rows = []
    if sdl is not None:
        for i, (fields, voices) in enumerate(sdl.msgs):
            if len(fields) == 2 and fields[0] & 0x4000:
                spk = sdl.strings[fields[0] & 0x3FFF]
                text = sdl.strings[fields[1]]
            elif len(fields) == 1 and not fields[0] & 0x4000:
                spk = ""
                text = sdl.strings[fields[0]]
            else:
                raise DecompileError("%s: odd line record %r" % (name, fields))
            row = ["%s_%03d" % (txn, i), spk, text]
            for vid, wait in voices:
                row += ["NLPV_%d" % vid, str(wait)]
            rows.append(row)
    return lines, rows


def body_ends_with_exit(body):
    real = [s for s in body if s[0] != "label"]
    return bool(real) and real[-1][0] == "exit" and body[-1][0] != "label"


def decompile_stem(variant, stem, funcs, namer, out_root=OUT_ROOT, src_dir=None):
    base = os.path.join(src_dir or os.path.join(ns.SCRIPT_ROOT, variant), stem)
    od = os.path.join(out_root, variant)
    os.makedirs(od, exist_ok=True)
    errors = []
    if stem == "common":
        sob = ns.Sob2.parse(ns.xor_block(open(base + ".sobj2", "rb").read()))
        lines = ["// New Love Plus+ common.sobj2: declarations of the %d global variables" % len(sob.vars_a),
                 "// (VARG_0 .. VARG_%d, read with ldg / written with stg)." % (len(sob.vars_a) - 1),
                 "//@common key=%s salt=%s varsa=%s" % (sob.key.hex(), sob.salt.hex(),
                                                        ",".join("%08x" % v for v in sob.vars_a))]
        open(os.path.join(od, "common.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
        return 1, errors
    sb = ns.read_bundle(base + ".sbin2")
    db = ns.read_bundle(base + ".dbin2")
    sdls = {kb: ns.Sdl2.parse(blk) for kb, blk in db.records}
    if [k for k, _ in sb.records] != [k for k, _ in db.records]:
        errors.append("%s: sbin2/dbin2 record keys differ" % stem)
    lines = ["// New Love Plus+ %s/%s, decompiled by tools/nlpp/script/decompile.py" % (variant, stem),
             "//@stem dir=%s stem=%s sbn=%s dbn=%s sbntail=%s dbntail=%s" % (
                 variant, stem, sb.key.hex(), db.key.hex(),
                 (sb.pads[-1] if sb.pads else b"").hex() or "-",
                 (db.pads[-1] if db.pads else b"").hex() or "-"), ""]
    rows = [["ＩＤ", "話者", "テキスト", "ボイス", "待ち"]]
    for n, (kb, blk) in enumerate(sb.records):
        sob = ns.Sob2.parse(blk)
        sdl = sdls.get(kb)
        try:
            bl, br = decompile_block(kb, sob, sdl, funcs, namer)
        except DecompileError as e:
            errors.append("%s: %s" % (ns.key_name(kb), e))
            bl, br = raw_block(kb, sob, sdl), sdl_rows(kb, sdl)
        spad = sb.pads[n].hex() if n + 1 < len(sb.records) else ""
        dpad = db.pads[n].hex() if n + 1 < len(db.records) else ""
        if spad or dpad:
            bl[0] += " spad=%s dpad=%s" % (spad or "-", dpad or "-")
        lines += bl
        rows += br
    open(os.path.join(od, stem + ".txt"), "w", encoding="utf-8", newline="\n").write("\n".join(lines))
    with open(os.path.join(od, stem + ".csv"), "w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\r\n").writerows(rows)
    return len(sb.records), errors


def sdl_rows(kb, sdl):
    if sdl is None:
        return []
    txn = "TXN_" + ns.key_name(kb).upper()
    rows = []
    for i, (fields, voices) in enumerate(sdl.msgs):
        spk = sdl.strings[fields[0] & 0x3FFF] if len(fields) == 2 else ""
        row = ["%s_%03d" % (txn, i), spk, sdl.strings[fields[-1]]]
        for vid, wait in voices:
            row += ["NLPV_%d" % vid, str(wait)]
        rows.append(row)
    return rows


def raw_block(kb, sob, sdl):
    """Fallback for a block the structurer cannot handle: the code as hex."""
    name = ns.key_name(kb)
    meta = "//@block %s sob=%s sdl=%s salt=%s" % (name, sob.key.hex(), sdl.key.hex() if sdl else "-",
                                                 sob.salt.hex())
    if sob.vars:
        meta += " vars=" + ",".join("%08x" % v for v in sob.vars)
    if sob.gap:
        meta += " gap=" + sob.gap.hex()
    lines = [meta]
    for lid, off in sob.labels:
        lines.append("//@label %d %d" % (lid, off))
    lines.append("%" + name)
    lines.append("\t//@raw " + sob.code.hex())
    lines.append("")
    return lines


def stems_of(variant):
    d = os.path.join(ns.SCRIPT_ROOT, variant)
    out = sorted({os.path.splitext(f)[0] for f in os.listdir(d) if f.endswith(".sbin2")})
    if os.path.exists(os.path.join(d, "common.sobj2")):
        out.append("common")
    return out


def main(argv):
    names = "--no-names" not in argv
    funcs = ns.load_funclist()
    namer = Namer(names)
    if "--file" in argv:
        path = argv[argv.index("--file") + 1]
        out = argv[argv.index("--out") + 1] if "--out" in argv else OUT_ROOT
        stem = os.path.splitext(os.path.basename(path))[0]
        n, e = decompile_stem("file", stem, funcs, namer, out, os.path.dirname(os.path.abspath(path)))
        print("decompiled %s (%d blocks) into %s" % (stem, n, os.path.join(out, "file")))
        for x in e:
            print("  ", x)
        return
    args = [a for a in argv[1:] if not a.startswith("--")]
    if args and args[0] in ns.VARIANTS:
        jobs = [(args[0], s) for s in (args[1:] or stems_of(args[0]))]
    else:
        jobs = [(v, s) for v in ns.VARIANTS for s in stems_of(v)]
    nb = 0
    errs = []
    for v, s in jobs:
        n, e = decompile_stem(v, s, funcs, namer)
        nb += n
        errs += ["%s/%s" % (v, x) for x in e]
    print("decompiled %d stems, %d blocks into %s" % (len(jobs), nb, OUT_ROOT))
    print("%d blocks left as raw code" % len(errs))
    for e in errs[:40]:
        print("  ", e)


if __name__ == "__main__":
    main(sys.argv)
