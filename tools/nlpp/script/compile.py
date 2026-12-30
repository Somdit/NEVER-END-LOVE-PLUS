# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Compile script source in LovePlus EVERY syntax (+ an EVERY-style line table) into New Love Plus+ SOB2/SDL2 blocks and SBN2/DBN2 bundles."""
import collections
import csv
import io
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nlpscript as ns

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
BUILD_ROOT = os.path.join(local_paths.WORK, "nlpp", "build")
CONSTS = os.path.join(local_paths.WORK, "consts.json")
FLAGS = os.path.join(local_paths.WORK, "nlpp", "build", "script_flags.json")

PUSH, POP, DROP = 0x01, 0x02, 0x03
JMP, JT, JF, EXIT, CALLSCR = 0x10, 0x11, 0x12, 0x13, 0x16
TEST, CASE = 0x20, 0x21
LD0, LDI, LDI32, BOOL, NEG = 0x30, 0x32, 0x33, 0x34, 0x35
LDSYS, LDG, LDL, STSYS, STG, STL = 0x40, 0x41, 0x42, 0x43, 0x44, 0x45
BINOP = {"+": 0x50, "-": 0x51, "*": 0x52, "/": 0x53, "&": 0x54, "|": 0x55, "^": 0x56,
         "==": 0x57, "!=": 0x58, ">=": 0x59, ">": 0x5A, "<=": 0x5B, "<": 0x5C}
MSG, CHOICE, CALL = 0x83, 0x84, 0x87

GLOBAL_NAMES = {"VARG_RETURN": 0}

UNRESOLVED_VOICE = 0xFFFFFFFF


class CompileError(Exception):
    pass


_CONSTS = None


def consts():
    global _CONSTS
    if _CONSTS is None:
        c = {"TRUE": 1, "FALSE": 0}
        try:
            for cls, vals in json.load(open(CONSTS, encoding="utf-8")).items():
                for k, v in vals.items():
                    if isinstance(v, int):
                        c.setdefault(k, v)
        except OSError:
            pass
        try:
            fl = json.load(open(FLAGS, encoding="utf-8"))
            for k, v in fl["flags"].items():
                c.setdefault(k, v)
            for first, others in fl["shared"].items():
                for k in others:
                    c.setdefault(k, fl["flags"][first])
        except OSError:
            pass
        _CONSTS = c
    return _CONSTS


_FUNCS = None


def func_ids():
    global _FUNCS
    if _FUNCS is None:
        _FUNCS = {name: fid for fid, name in ns.load_funclist().items()}
    return _FUNCS


TOK = re.compile(r"\s*(?:(0[xX][0-9a-fA-F]+|\d+\.\d+|\d+)|([@#]?\$?[A-Za-z_]\w*)"
                 r"|(==|!=|<=|>=|&&|\|\||[-+*/%<>!(),&|^]))")
PREC = [("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!="), ("<", ">", "<=", ">="),
        ("+", "-"), ("*", "/", "%")]


def parse_expr(s):
    """text -> ('num', v, width) | ('name', n) | ('call', name, [args]) | ('neg', a) | ('not', a) | ('bin', op, a, b) | ('log', op, a, b)."""
    toks = []
    pos = 0
    s = s.strip()
    while pos < len(s):
        m = TOK.match(s, pos)
        if not m or m.end() == pos:
            raise CompileError("bad expression %r at %d" % (s, pos))
        pos = m.end()
        if m.group(1):
            t = m.group(1)
            if "." in t:
                raise CompileError("fractional number %s in %r (the NLPP VM has integers only)" % (t, s))
            if t[:2].lower() == "0x":
                v = int(t, 16)
                toks.append(("num", ("num", v, 32 if len(t) == 10 or v >= 0x10000 else 16)))
            else:
                v = int(t)
                toks.append(("num", ("num", v, 32 if v >= 0x10000 else 16)))
        elif m.group(2):
            toks.append(("name", m.group(2)))
        else:
            toks.append(("op", m.group(3)))
    p = [0]

    def peek():
        return toks[p[0]] if p[0] < len(toks) else ("end", None)

    def take():
        t = peek()
        p[0] += 1
        return t

    def binary(level):
        if level == len(PREC):
            return unary()
        a = binary(level + 1)
        while peek()[0] == "op" and peek()[1] in PREC[level]:
            op = take()[1]
            b = binary(level + 1)
            a = ("log" if op in ("&&", "||") else "bin", op, a, b)
        return a

    def unary():
        t = peek()
        if t == ("op", "-"):
            take()
            return ("neg", unary())
        if t == ("op", "!"):
            take()
            if peek() == ("op", "!"):
                take()
                return ("bool", unary())
            return ("not", unary())
        return atom()

    def atom():
        t = take()
        if t[0] == "num":
            return t[1]
        if t == ("op", "("):
            a = binary(0)
            if take() != ("op", ")"):
                raise CompileError("missing ) in %r" % s)
            return a
        if t[0] == "name":
            name = t[1]
            if name[0] in "@#":
                args = []
                if peek() == ("op", "("):
                    take()
                    while peek() != ("op", ")"):
                        if peek()[0] == "end":
                            raise CompileError("missing ) in %r" % s)
                        args.append(binary(0))
                        if peek() == ("op", ","):
                            take()
                    take()
                return ("call", name[1:], args)
            return ("name", name)
        raise CompileError("unexpected %r in %r" % (t, s))

    tree = binary(0)
    if p[0] != len(toks):
        raise CompileError("trailing %r in %r" % (toks[p[0]:], s))
    return tree


def split_args(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
            continue
        depth += ch == "("
        depth -= ch == ")"
        cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def strip_line(line):
    """Remove // comments (keeping //@ pragmas separately)."""
    pragma = None
    if "//" in line:
        code, com = line.split("//", 1)
        if com.startswith("@"):
            pragma = com[1:].strip()
        line = code
    return line.rstrip().replace("　", " "), pragma


class Section:
    def __init__(self, name, line):
        self.name = name
        self.line = line
        self.lines = []
        self.fallthrough = False
        self.raw = None


def parse_source(text, ctx=None):
    """-> (stem pragma dict, [block dict], common pragma or None)."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text.replace("\x1a", ""), flags=re.S)
    text = text.lstrip("﻿")
    stem = {}
    common = None
    blocks = []
    block_meta = {}
    labels_raw = []
    cur = None
    in_proc = False
    for n, raw in enumerate(text.splitlines(), 1):
        code, pragma = strip_line(raw)
        if pragma:
            word, _, rest = pragma.partition(" ")
            kv = dict(x.split("=", 1) for x in rest.split() if "=" in x)
            if word == "stem":
                stem = kv
            elif word == "common":
                common = kv
            elif word == "block":
                nm = rest.split()[0]
                block_meta[nm] = kv
            elif word == "fallthrough" and cur is not None:
                cur.fallthrough = True
            elif word == "raw" and cur is not None:
                cur.raw = bytes.fromhex(rest.strip())
            elif word == "label":
                a, b = rest.split()
                labels_raw.append((int(a), int(b)))
        s = code.strip()
        if not s:
            continue
        if s.startswith("%%"):
            in_proc = True
            continue
        if s.startswith("%") or re.match(r"\W%\w", s):
            name = (s[s.index("%") + 1:].split() or [""])[0]
            in_proc = False
            cur = Section(name, n)
            try:
                kb = resolve_key(name, ctx)
            except CompileError as e:
                raise CompileError("line %d: %s" % (n, e))
            base = kb[:6] + b"\0\0"
            if not blocks or blocks[-1]["key"] != base:
                blocks.append({"key": base, "sections": [], "labels_raw": None})
            cur.label = (kb[6] << 8) | kb[7]
            blocks[-1]["sections"].append(cur)
            if labels_raw:
                blocks[-1]["labels_raw"] = labels_raw
                labels_raw = []
            continue
        if in_proc or cur is None:
            continue
        cur.lines.append((n, s))
    for b in blocks:
        b["meta"] = block_meta.get(ns.key_name(b["key"]), {})
    return stem, blocks, common


def parse_statements(lines, where):
    """[(lineno, text)] -> statement tree."""
    root = []
    stack = [("root", root)]

    def body():
        return stack[-1][1]

    for n, s in lines:
        m = re.match(r"(\w+)\b\s*(.*)$", s)
        word, rest = (m.group(1), m.group(2)) if m else ("", s)
        try:
            if s.startswith(":"):
                body().append(("label", s[1:].strip()))
            elif word == "if":
                node = ["if", [(parse_expr(rest), [])], None]
                body().append(node)
                stack.append(("if", node[1][0][1], node))
            elif word == "elsif":
                fr = stack.pop()
                node = fr[2]
                if fr[0] != "if" or node[2] is not None:
                    raise CompileError("elsif outside if")
                node[1].append((parse_expr(rest), []))
                stack.append(("if", node[1][-1][1], node))
            elif word == "else":
                fr = stack.pop()
                node = fr[2]
                if fr[0] == "if":
                    if node[2] is not None:
                        raise CompileError("second else")
                    node[2] = []
                    stack.append(("else", node[2], node))
                elif fr[0] in ("when", "case"):
                    node[3] = []
                    stack.append(("else", node[3], node))
                else:
                    raise CompileError("else outside if/case")
            elif word == "case":
                node = ["case", parse_expr(rest), [], None]
                body().append(node)
                stack.append(("case", None, node))
            elif word == "when":
                fr = stack[-1]
                if fr[0] == "when":
                    stack.pop()
                    fr = stack[-1]
                if fr[0] != "case":
                    raise CompileError("when outside case")
                node = fr[2]
                node[2].append((parse_expr(rest), []))
                stack.append(("when", node[2][-1][1], node))
            elif word == "end":
                if len(stack) < 2:
                    raise CompileError("end without block")
                fr = stack.pop()
                if fr[0] == "when" or (fr[0] == "else" and fr[2][0] == "case"):
                    if stack[-1][0] == "case":
                        stack.pop()
            elif word == "goto":
                body().append(("goto", rest.strip()))
            elif word == "call":
                body().append(("callscr", rest.strip().lstrip("%")))
            elif word == "exit":
                body().append(("exit",))
            elif word == "msgTextDisp":
                body().append(("msg", rest.strip()))
            elif word == "selTextDisp":
                body().append(("sel", split_args(rest)))
            elif word == "selTextDispWithTimeout":
                args = split_args(rest)
                body().append(("sel", args[1:], args[0]))
            elif word == "vrmode":
                raise CompileError("vrmode: EVERY VR statement, no NLPP equivalent")
            elif word == "voice":
                name = s.split(">", 1)[-1].strip()
                if name:
                    body().append(("voice", name))
            elif re.match(r"\$?\w+\s*=[^=]", s):
                k, e = s.split("=", 1)
                body().append(("set", k.strip(), parse_expr(e)))
            elif s[0] in "@#":
                e = parse_expr(s)
                if e[0] != "call":
                    raise CompileError("statement is not a call")
                body().append(("do", e))
            else:
                raise CompileError("unknown statement %r" % s)
        except CompileError as e:
            raise CompileError("%s line %d: %s" % (where, n, e))
    return root


class Asm:
    def __init__(self):
        self.code = bytearray()
        self.labels = {}
        self.fix = []

    def op(self, op, *words):
        self.code += bytes([op, len(words)]) + struct.pack(">%dH" % len(words), *words)

    def jump(self, op, label):
        self.code += bytes([op, 2, 0, 0, 0, 0])
        self.fix.append((len(self.code) - 4, len(self.code), label))

    def mark(self, label):
        if label in self.labels:
            raise CompileError("label %s defined twice" % label)
        self.labels[label] = len(self.code)

    def resolve(self):
        for at, nxt, label in self.fix:
            if label not in self.labels:
                raise CompileError("no label %s" % label)
            rel = (self.labels[label] - nxt) & 0xFFFFFFFF
            self.code[at:at + 4] = struct.pack(">I", rel)


class BlockCompiler:
    def __init__(self, ctx, name, msg_index):
        self.ctx = ctx
        self.name = name
        self.msg_index = msg_index
        self.a = Asm()
        self.nlab = 0
        self.locals = {}
        self.used_lit = set()

    def newlab(self):
        self.nlab += 1
        return " %d" % self.nlab

    def var(self, name, store=False):
        if name == "$select":
            return "sys", 0
        m = re.match(r"\$sys(\d+)$", name)
        if m:
            return "sys", int(m.group(1))
        m = re.match(r"VARG_(\d+)$", name)
        if m:
            return "g", int(m.group(1))
        if name in GLOBAL_NAMES:
            return "g", GLOBAL_NAMES[name]
        if name.startswith("VARG_"):
            raise CompileError("unknown global variable %s (index in common.sobj2 unknown)" % name)
        m = re.match(r"VARL_(\d+)$", name)
        if m:
            idx = int(m.group(1))
            self.locals[name] = idx
            return "l", idx
        if name in self.locals:
            return "l", self.locals[name]
        if store or name.startswith("VARL_"):
            idx = max(list(self.locals.values()) + [-1]) + 1
            self.locals[name] = idx
            return "l", idx
        return None

    def num(self, v, width=16):
        if v < 0:
            self.num(-v, 16 if -v < 0x10000 else 32)
            self.a.op(NEG)
        elif width == 32 or v >= 0x10000:
            self.a.op(LDI32, (v >> 16) & 0xFFFF, v & 0xFFFF)
        else:
            self.a.op(LDI, v)

    def expr(self, e):
        k = e[0]
        a = self.a
        if k == "num":
            self.num(e[1], e[2])
        elif k == "name":
            v = self.var(e[1])
            if v is not None:
                a.op({"l": LDL, "g": LDG, "sys": LDSYS}[v[0]], v[1])
            elif e[1] in consts():
                self.num(consts()[e[1]])
            else:
                raise CompileError("unknown name %s" % e[1])
        elif k == "neg":
            self.expr(e[1])
            a.op(NEG)
        elif k == "bool":
            self.expr(e[1])
            a.op(BOOL)
        elif k == "not":
            self.expr(e[1])
            a.op(PUSH)
            a.op(LDI, 0)
            a.op(PUSH)
            a.op(BINOP["=="])
        elif k == "call":
            fid = func_ids().get(e[1])
            if fid is None:
                m = re.match(r"func_(\d+)$", e[1])
                if not m:
                    self.ctx.missing_funcs[e[1]] = self.ctx.missing_funcs.get(e[1], 0) + 1
                    raise CompileError("builtin %s does not exist in NLPP" % e[1])
                fid = int(m.group(1))
            for arg in reversed(e[2]):
                self.expr(arg)
                a.op(PUSH)
            a.op(LDI, len(e[2]))
            a.op(PUSH)
            a.op(CALL, fid >> 16, fid & 0xFFFF)
            a.op(DROP, len(e[2]) + 1)
        elif k == "bin":
            if e[1] == "%":
                raise CompileError("%% has no NLPP opcode")
            self.expr(e[2])
            a.op(PUSH)
            self.expr(e[3])
            a.op(PUSH)
            a.op(BINOP[e[1]])
        elif k == "log":
            L = self.newlab()
            self.expr(e[2])
            a.op(TEST)
            a.jump(JT if e[1] == "||" else JF, L)
            self.expr(e[3])
            a.op(TEST)
            a.mark(L)
        else:
            raise CompileError("bad expression %r" % (e,))

    def stmts(self, body):
        a = self.a
        for s in body:
            k = s[0]
            if k == "label":
                a.mark(s[1])
            elif k == "goto":
                a.jump(JMP, s[1])
            elif k == "exit":
                a.op(LD0)
                a.op(EXIT)
            elif k == "msg":
                a.op(MSG, self.msg(s[1]))
            elif k == "sel":
                if len(s) > 2:
                    if not self.ctx.compat:
                        raise CompileError("selTextDispWithTimeout: NLPP's choice opcode has no timeout")
                    self.ctx.compat_used["selTextDispWithTimeout (timeout dropped)"] += 1
                ids = [self.msg(x) for x in s[1]]
                a.op(CHOICE, len(ids), *ids)
            elif k == "callscr":
                kb = resolve_key(s[1], self.ctx)
                a.op(CALLSCR, *struct.unpack(">4H", kb))
                self.ctx.calls.add(s[1])
            elif k == "set":
                v = self.var(s[1], store=True)
                if v is None:
                    raise CompileError("cannot assign to %s" % s[1])
                self.expr(s[2])
                a.op({"l": STL, "g": STG, "sys": STSYS}[v[0]], v[1])
            elif k == "do":
                if self.ctx.compat and s[1][1] in COMPAT and s[1][1] not in func_ids():
                    for call in COMPAT[s[1][1]](s[1][2]):
                        self.expr(call)
                    self.ctx.compat_used[s[1][1]] += 1
                else:
                    self.expr(s[1])
            elif k == "voice":
                clip = resolve_voice(s[1], self.ctx, "%" + self.name)
                self.expr(("call", "sdVoiceCall", [("num", clip, 32 if clip >= 0x10000 else 16),
                                                   ("num", 0, 16)]))
            elif k == "if":
                branches, els = s[1], s[2]
                END = self.newlab()
                for n, (cond, b) in enumerate(branches):
                    last = n == len(branches) - 1
                    NEXT = self.newlab()
                    self.expr(cond)
                    a.op(TEST)
                    a.jump(JF, NEXT)
                    self.stmts(b)
                    if not last or els is not None:
                        a.jump(JMP, END)
                    a.mark(NEXT)
                if els is not None:
                    self.stmts(els)
                a.mark(END)
            elif k == "case":
                value, whens, els = s[1], s[2], s[3]
                END = self.newlab()
                self.expr(value)
                for n, (kv, b) in enumerate(whens):
                    last = n == len(whens) - 1
                    NEXT = self.newlab()
                    a.op(PUSH)
                    self.expr(kv)
                    a.op(CASE)
                    a.op(POP)
                    a.jump(JF, NEXT)
                    self.stmts(b)
                    if not last or els is not None:
                        a.jump(JMP, END)
                    a.mark(NEXT)
                if els is not None:
                    self.stmts(els)
                a.mark(END)
            else:
                raise CompileError("bad statement %r" % (s,))

    def msg(self, tid):
        if tid not in self.msg_index:
            raise CompileError("no line %s in the line table" % tid)
        return self.msg_index[tid]


def read_csv(path):
    """EVERY line table -> [row]."""
    raw = open(path, encoding="utf-8-sig", newline="").read()
    raw = raw.replace("\r\r\n", "\n").replace("\r\n", "\n")
    rows = list(csv.reader(io.StringIO(raw)))
    out = []
    for r in rows[1:]:
        if r and r[0]:
            out.append(r)
    return out


class Context:
    def __init__(self, voice_map=None, strict_voices=False):
        self.voice_map = voice_map or {}
        self.strict_voices = strict_voices
        self.unresolved_voices = []
        self.missing_funcs = {}
        self.calls = set()
        self.keymap = {}
        self.auto_file = None
        self.compat = False
        self.compat_used = collections.Counter()


def _c(name, *args):
    return ("call", name, list(args))


def _motion(fn, args):
    """a motion call, or nothing for EVERY's MOTION_INHERIT (-1, keep the current motion): NLPP's scripts never pass -1 to motion, so it is not sent."""
    if args and args[0] in (("name", "MOTION_INHERIT"), ("num", -1)):
        return []
    return [_c(fn, *args)]


COMPAT = {
    "facelessMotion": lambda a: _motion("motion", a[:3]),
    "nextFacelessMotion": lambda a: _motion("nextMotion", a[:3]),
    "cheeklessFace": lambda a: [_c("setFace", *a[:1])],
    "nextCheeklessFace": lambda a: [_c("setNextFace", *a[:1])],
    "setMotionFull": lambda a: _motion("motion", [a[0]] + a[2:3]) + [_c("setFace", a[1])] if len(a) > 1
    else _motion("motion", a),
    "blankTime": lambda a: [_c("waitTime", *a[:1])],
    "turnFaceInKanojyoPlus": lambda a: [_c("turnFaceTowardCamera", *a[:1]), _c("turnEyesTowardCamera", *a[:1])],
    "setCheek": lambda a: [],
    "resetMotion": lambda a: [],
    "showParticle": lambda a: [],
    "hideParticle": lambda a: [],
    "playSingleMotion": lambda a: [],
    "playNextSingleMotion": lambda a: [],
    "preloadSingleMotion": lambda a: [],
}


KEY_NAME = re.compile(r"[a-z]\d{3}_\d{4}(_\d+(_\d{3})?)?$")


def resolve_key(name, ctx):
    """Script name -> 8-byte NLPP key."""
    name = name.lstrip("%")
    if KEY_NAME.match(name):
        return ns.parse_key_name(name)
    if ctx is not None and name in ctx.keymap:
        return ns.parse_key_name(ctx.keymap[name])
    if ctx is None or not ctx.auto_file:
        raise CompileError("%%%s is not an NLPP script name (x000_0000_k[_nnn]); use --auto-keys" % name)
    ctx.keymap[name] = "%s_%04d_0" % (ctx.auto_file, len(ctx.keymap))
    return ns.parse_key_name(ctx.keymap[name])


def build_sdl(ids, rows_by_id, ctx):
    sdl = ns.Sdl2()
    strings = {}

    def sidx(t):
        if t not in strings:
            strings[t] = len(sdl.strings)
            sdl.strings.append(t)
        return strings[t]

    for tid in ids:
        r = rows_by_id[tid] + ["", ""]
        spk, text = r[1], r[2].replace("\\n", "\n")
        if spk:
            fields = (0x4000 | sidx(spk), sidx(text))
        else:
            fields = (sidx(text),)
        voices = []
        rest = rows_by_id[tid][3:]
        for j in range(0, len(rest), 2):
            vname = rest[j].strip()
            if not vname:
                continue
            wait = rest[j + 1].strip() if j + 1 < len(rest) else ""
            clip = resolve_voice(vname, ctx, tid)
            check_name_call(clip, spk, tid)
            voices.append((clip, resolve_int(wait or "0")))
        sdl.msgs.append((fields, tuple(voices)))
    return sdl


NAME_CALLS = range(0xffff0000, 0xffff0018)
SPEAKERS = {"高嶺": 0, "小早川": 1, "姉ヶ崎": 2}


def check_name_call(clip, speaker, tid):
    """'she calls him by name' is another voice id for each girl: with another girl's, that girl speaks and uses his family name -> CompileError."""
    girl = SPEAKERS.get(speaker)
    if clip in NAME_CALLS and girl is not None and clip & 7 != girl:
        raise CompileError("%s: %s calls the player with the name voice of girl %d (NLPV_%d)" % (
            tid, speaker, clip & 7, clip))


def resolve_voice(name, ctx, tid):
    m = re.match(r"NLPV_(\d+)$", name)
    if m:
        return int(m.group(1))
    if name in ctx.voice_map:
        return int(ctx.voice_map[name])
    if name.upper() in ctx.voice_map:
        return int(ctx.voice_map[name.upper()])
    if ctx.strict_voices:
        raise CompileError("%s: voice %s has no NLPP clip id (use --voice-map)" % (tid, name))
    ctx.unresolved_voices.append((tid, name))
    return UNRESOLVED_VOICE


def every_voice_map():
    """EVERY voice name -> NLPP clip id for lines both games share."""
    p = os.path.join(local_paths.WORK, "nlpp", "build", "every_compare.json")
    try:
        vm = json.load(open(p, encoding="utf-8"))["voice_map"]
    except OSError:
        return {}
    return {k: v[0] for k, v in vm.items() if len(v) == 1}


def resolve_int(s):
    s = s.strip()
    if re.match(r"-?\d+$", s):
        return int(s) & 0xFFFFFFFF
    if re.match(r"0[xX][0-9a-fA-F]+$", s):
        return int(s, 16)
    if s in consts():
        return consts()[s] & 0xFFFFFFFF
    raise CompileError("unknown wait value %r" % s)


def hexb(s, n=None):
    if s is None or s == "-":
        return b"" if n is None else bytes(n)
    return bytes.fromhex(s)


def collect_ids(body, out):
    for s in body:
        k = s[0]
        if k == "msg":
            out.append(s[1])
        elif k == "sel":
            out.extend(s[1])
        elif k == "if":
            for _, b in s[1]:
                collect_ids(b, out)
            if s[2] is not None:
                collect_ids(s[2], out)
        elif k == "case":
            for _, b in s[2]:
                collect_ids(b, out)
            if s[3] is not None:
                collect_ids(s[3], out)


def compile_block(blk, rows, rows_by_id, ctx):
    """-> (key8, Sob2, Sdl2)."""
    name = ns.key_name(blk["key"])
    meta = blk["meta"]
    trees = []
    for sec in blk["sections"]:
        trees.append((sec, parse_statements(sec.lines, "%" + sec.name)))
    prefix = "TXN_" + name.upper() + "_"
    ids = [r[0] for r in rows if r[0].startswith(prefix)]
    seen = set(ids)
    used = []
    for _, t in trees:
        collect_ids(t, used)
    for tid in used:
        if tid not in seen and tid in rows_by_id:
            ids.append(tid)
            seen.add(tid)
    msg_index = {tid: i for i, tid in enumerate(ids)}
    bc = BlockCompiler(ctx, name, msg_index)
    sob = ns.Sob2()
    labels = []
    for sec, tree in trees:
        if sec.raw is not None:
            bc.a.code += sec.raw
            continue
        labels.append((sec.label, len(bc.a.code)))
        bc.stmts(tree)
        real = [s for s in tree if s[0] != "label"]
        if not sec.fallthrough and not (real and real[-1][0] == "exit" and tree[-1][0] != "label"):
            bc.a.op(LD0)
            bc.a.op(EXIT)
    bc.a.resolve()
    if blk["labels_raw"]:
        labels = blk["labels_raw"]
    sob.labels = sorted(labels, key=lambda x: x[0])
    sob.code = bytes(bc.a.code)
    if "vars" in meta:
        sob.vars = [int(x, 16) for x in meta["vars"].split(",")]
    else:
        n = int(meta.get("nvars", 0))
        n = max([n] + [i + 1 for i in bc.locals.values()])
        sob.vars = [0x44000000 | (4 * k) for k in range(n)]
    sob.key = hexb(meta.get("sob"), 4)
    sob.salt = hexb(meta.get("salt"), 28)
    sob.gap = hexb(meta.get("gap"))
    if "trailer" in meta:
        sob.trailer = hexb(meta["trailer"])
    sdl = build_sdl(ids, rows_by_id, ctx)
    if meta.get("sdl") not in (None, "-"):
        sdl.key = hexb(meta["sdl"])
    return blk["key"], sob, sdl


def compile_text(text, rows, ctx=None, plain=False):
    """Compile source text + line-table rows."""
    ctx = ctx or Context()
    stem, blocks, common = parse_source(text, ctx)
    if common is not None:
        sob = ns.Sob2()
        sob.key = hexb(common.get("key"), 4)
        sob.salt = hexb(common.get("salt"), 28)
        sob.vars_a = [int(x, 16) for x in common["varsa"].split(",")]
        sob.trailer = b"\0"
        blk = sob.build()
        return {"common": ns.xor_block(blk, b"\0\0\0\0" if plain else None), "plain": blk}
    rows_by_id = {}
    for r in rows:
        rows_by_id.setdefault(r[0], r)
    sb = ns.Bundle(b"SBN2", hexb(stem.get("sbn"), 4))
    db = ns.Bundle(b"DBN2", hexb(stem.get("dbn"), 4))
    out_blocks = []
    for blk in blocks:
        kb, sob, sdl = compile_block(blk, rows, rows_by_id, ctx)
        sblk, dblk = sob.build(), sdl.build()
        out_blocks.append((kb, sblk, dblk))
        sb.records.append((kb, sblk))
        db.records.append((kb, dblk))
        meta = blk["meta"]
        sb.pads.append(hexb(meta.get("spad")) if meta.get("spad") not in (None, "-") else None)
        db.pads.append(hexb(meta.get("dpad")) if meta.get("dpad") not in (None, "-") else None)
    if sb.pads:
        sb.pads[-1] = hexb(stem.get("sbntail")) if stem.get("sbntail") not in (None, "-") else None
        db.pads[-1] = hexb(stem.get("dbntail")) if stem.get("dbntail") not in (None, "-") else None
    return {"stem": stem.get("stem"), "dir": stem.get("dir"), "blocks": out_blocks,
            "sbin": sb.build(plain=plain), "dbin": db.build(plain=plain)}


def main(argv):
    args = argv[1:]
    opts = {}
    pos = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--out", "--stem", "--voice-map", "--csv", "--auto-keys", "--keymap"):
            opts.setdefault(a, []).append(args[i + 1])
            i += 2
        elif a.startswith("--"):
            opts[a] = True
            i += 1
        else:
            pos.append(a)
            i += 1
    if not pos:
        print(__doc__)
        return 1
    src = pos[0]
    csvs = pos[1:] + opts.get("--csv", [])
    if not csvs and os.path.exists(os.path.splitext(src)[0] + ".csv"):
        csvs = [os.path.splitext(src)[0] + ".csv"]
    rows = []
    for c in csvs:
        rows += read_csv(c)
    vm = {}
    if "--every-voices" in opts:
        vm.update(every_voice_map())
    for m in opts.get("--voice-map", []):
        vm.update(json.load(open(m, encoding="utf-8")))
    ctx = Context(vm, "--strict-voices" in opts)
    ctx.compat = "--compat" in opts
    if opts.get("--auto-keys"):
        ctx.auto_file = opts["--auto-keys"][0]
    keymap = (opts.get("--keymap") or [None])[0]
    if keymap and os.path.exists(keymap):
        ctx.keymap.update(json.load(open(keymap, encoding="utf-8")))
    try:
        res = compile_text(open(src, encoding="utf-8-sig").read(), rows, ctx, plain="--plain" in opts)
    except CompileError as e:
        print("error:", e)
        return 2
    stem = (opts.get("--stem") or [None])[0] or res.get("stem") or os.path.splitext(os.path.basename(src))[0]
    out = (opts.get("--out") or [None])[0] or os.path.join(BUILD_ROOT, res.get("dir") or "new")
    os.makedirs(out, exist_ok=True)
    if "common" in res:
        open(os.path.join(out, "common.sobj2"), "wb").write(res["common"])
        print("wrote", os.path.join(out, "common.sobj2"))
        return 0
    open(os.path.join(out, stem + ".sbin2"), "wb").write(res["sbin"])
    open(os.path.join(out, stem + ".dbin2"), "wb").write(res["dbin"])
    print("wrote %s.sbin2/.dbin2 (%d blocks) to %s" % (stem, len(res["blocks"]), out))
    if ctx.unresolved_voices:
        print("%d voices without an NLPP clip id (written as 0xFFFFFFFF):" % len(ctx.unresolved_voices))
        for tid, v in ctx.unresolved_voices[:20]:
            print("   %s %s" % (tid, v))
    for name, key in ctx.keymap.items():
        print("   key %s = %%%s" % (key, name))
    if keymap:
        json.dump(ctx.keymap, open(keymap, "w", encoding="utf-8"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
