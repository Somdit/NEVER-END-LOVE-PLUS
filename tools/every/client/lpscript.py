# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""LovePlus EVERY's script language."""
import csv
import io
import json
import os
import re

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
W = local_paths.WORK
SC = os.path.join(W, 'scripts')


class ScriptError(Exception):
    pass


TOK = re.compile(r'\s*(?:(\d+\.\d+|\d+)|([@#]?\$?[A-Za-z_][\w]*)|(==|!=|<=|>=|&&|\|\||[-+*/%<>!(),]))')


def tokenize(s):
    out, pos = [], 0
    s = s.strip()
    while pos < len(s):
        m = TOK.match(s, pos)
        if not m or m.end() == pos:
            raise ScriptError('bad expression %r at %d' % (s, pos))
        pos = m.end()
        if m.group(1):
            out.append(('num', float(m.group(1)) if '.' in m.group(1) else int(m.group(1))))
        elif m.group(2):
            out.append(('name', m.group(2)))
        else:
            out.append(('op', m.group(3)))
    return out


def parse_expr(s):
    """expression text -> tree: ('num', v) | ('var', name) | ('call', name, [args]) | ('un', op, a) | ('bin', op, a, b)."""
    toks = tokenize(s)
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else ('end', None)

    def take():
        t = peek()
        pos[0] += 1
        return t

    prec = [('||',), ('&&',), ('==', '!='), ('<', '>', '<=', '>='), ('+', '-'), ('*', '/', '%')]

    def binary(level):
        if level == len(prec):
            return unary()
        a = binary(level + 1)
        while peek()[0] == 'op' and peek()[1] in prec[level]:
            op = take()[1]
            a = ('bin', op, a, binary(level + 1))
        return a

    def unary():
        t = peek()
        if t == ('op', '-') or t == ('op', '!'):
            take()
            return ('un', t[1], unary())
        return atom()

    def atom():
        t = take()
        if t[0] == 'num':
            return t
        if t == ('op', '('):
            a = binary(0)
            if take() != ('op', ')'):
                raise ScriptError('missing ) in %r' % s)
            return a
        if t[0] == 'name':
            name = t[1]
            if name[0] in '@#':
                args = []
                if peek() == ('op', '('):
                    take()
                    while peek() != ('op', ')'):
                        args.append(binary(0))
                        if peek() == ('op', ','):
                            take()
                    take()
                return ('call', name[1:], args)
            return ('var', name)
        raise ScriptError('unexpected %r in %r' % (t, s))

    tree = binary(0)
    if pos[0] != len(toks):
        raise ScriptError('trailing %r in %r' % (toks[pos[0]:], s))
    return tree


def split_args(s):
    """'a, b(c,d), e' -> ['a', 'b(c,d)', 'e'] (top-level commas)."""
    out, depth, cur = [], 0, ''
    for ch in s:
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
            continue
        depth += ch == '('
        depth -= ch == ')'
        cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def strip_comments(text):
    text = re.sub(r'/\*.*?\*/', '', text.replace('\x1a', ''), flags=re.S)
    lines = []
    for line in text.splitlines():
        lines.append(line.split('//', 1)[0].rstrip().replace('　', ' '))
    return lines


def compile_file(text):
    """{script name: [op]} for every %name in a file."""
    scripts, cur, name = {}, None, None
    in_proc = False
    for n, line in enumerate(strip_comments(text), 1):
        s = line.strip()
        if not s:
            continue
        if s.startswith('%%'):
            in_proc = True
            continue
        if s.startswith('%') or re.match(r'\W%\w', s):
            name = (s[s.index('%') + 1:].split() or [""])[0]
            cur = scripts.setdefault(name, [])
            in_proc = False
            continue
        if in_proc or cur is None:
            continue
        cur.append((n, s))
    return {k: assemble(k, v) for k, v in scripts.items()}


def assemble(name, lines):
    ops, labels, fix, stack = [], {}, [], []
    for n, s in lines:
        m = re.match(r'(\w+)\b\s*(.*)$', s)
        word, rest = (m.group(1), m.group(2)) if m else ('', s)
        if s.startswith(':'):
            labels[s[1:].strip()] = len(ops)
        elif word == 'if':
            stack.append(['if', [len(ops)], []])
            ops.append(['jf', parse_expr(rest), None])
        elif word == 'elsif':
            blk = stack[-1]
            blk[2].append(len(ops))
            ops.append(['j', None])
            ops[blk[1][-1]][2] = len(ops)
            blk[1].append(len(ops))
            ops.append(['jf', parse_expr(rest), None])
        elif word == 'case':
            stack.append(['case', [], []])
            ops.append(['case', parse_expr(rest)])
        elif word == 'when':
            blk = stack[-1]
            if blk[1]:
                blk[2].append(len(ops))
                ops.append(['j', None])
                ops[blk[1][-1]][2] = len(ops)
            blk[1].append(len(ops))
            ops.append(['when', parse_expr(rest), None])
        elif word == 'else':
            blk = stack[-1]
            blk[2].append(len(ops))
            ops.append(['j', None])
            if blk[1]:
                ops[blk[1][-1]][2] = len(ops)
            blk[1] = []
        elif word == 'end':
            if not stack:
                raise ScriptError('%s:%d end without block' % (name, n))
            blk = stack.pop()
            if blk[1]:
                ops[blk[1][-1]][2] = len(ops)
            for j in blk[2]:
                ops[j][1] = len(ops)
            if blk[0] == 'case':
                ops.append(['endcase'])
        elif word == 'goto':
            fix.append(len(ops))
            ops.append(['j', rest.strip()])
        elif word == 'call':
            ops.append(['call', rest.strip().lstrip('%')])
        elif word == 'exit':
            ops.append(['exit'])
        elif word == 'msgTextDisp':
            ops.append(['msg', rest.strip()])
        elif word in ('selTextDisp', 'selTextDispWithTimeout'):
            args = split_args(rest)
            t = int(args.pop(0)) if word == 'selTextDispWithTimeout' else 0
            ops.append(['sel', t, args])
        elif word == 'vrmode':
            ops.append(['vr', rest.strip()])
        elif re.match(r'\$?\w+\s*=[^=]', s):
            k, e = s.split('=', 1)
            ops.append(['set', k.strip(), parse_expr(e)])
        elif s[0] in '@#':
            ops.append(['do', parse_expr(s)])
        elif word == 'voice':
            ops.append(['voice', s.split('>', 1)[-1].strip()])
        else:
            raise ScriptError('%s:%d unknown statement %r' % (name, n, s))
    while stack:
        blk = stack.pop()
        if blk[1]:
            ops[blk[1][-1]][2] = len(ops)
        for j in blk[2]:
            ops[j][1] = len(ops)
        if blk[0] == 'case':
            ops.append(['endcase'])
    for i in fix:
        if ops[i][1] not in labels:
            raise ScriptError('%s: no label %s' % (name, ops[i][1]))
        ops[i][1] = labels[ops[i][1]]
    ops.append(['exit'])
    return ops


class Library:

    def __init__(self):
        self.files = {f[:-4] for f in os.listdir(SC) if f.endswith('.txt')}
        self.ops, self.lines = {}, {}
        self.consts = {'TRUE': 1, 'FALSE': 0}
        for cls, vals in json.load(open(os.path.join(W, 'consts.json'), encoding='utf-8')).items():
            for k, v in vals.items():
                self.consts.setdefault(k, v)

    def script(self, name):
        if name not in self.ops:
            if name not in self.files:
                raise ScriptError('no script %s' % name)
            self.ops.update(compile_file(open(os.path.join(SC, name + '.txt'), encoding='utf-8').read()))
        return self.ops[name]

    def line(self, tid):
        """text id -> (speaker, text, voice)."""
        if not self.lines:
            for f in os.listdir(SC):
                if not f.endswith('.csv'):
                    continue
                raw = open(os.path.join(SC, f), encoding='utf-8', newline='').read()
                raw = raw.replace('\r\r\n', '\n').replace('\r\n', '\n')
                for c in list(csv.reader(io.StringIO(raw)))[1:]:
                    if len(c) >= 4 and c[0]:
                        self.lines.setdefault(c[0], (c[1], c[2].replace('\\n', '\n'), c[3]))
        self.lines.setdefault(tid, ('', tid, ''))
        return self.lines[tid]


class VM:
    def __init__(self, lib, host):
        self.lib, self.host = lib, host
        self.vars = {}
        self.select = 0
        self.frames = []

    def start(self, name):
        self.frames = [[name, self.lib.script(name), 0, []]]

    def value(self, t):
        k = t[0]
        if k == 'num':
            return t[1]
        if k == 'var':
            n = t[1]
            if n == '$select':
                return self.select
            if n in self.vars:
                return self.vars[n]
            return self.lib.consts.get(n, 0)
        if k == 'call':
            return self.host(t[1], [self.value(a) for a in t[2]])
        if k == 'un':
            v = self.value(t[2])
            return -v if t[1] == '-' else int(not v)
        a = self.value(t[2])
        op = t[1]
        if op == '&&':
            return int(bool(a) and bool(self.value(t[3])))
        if op == '||':
            return int(bool(a) or bool(self.value(t[3])))
        b = self.value(t[3])
        return {'+': lambda: a + b, '-': lambda: a - b, '*': lambda: a * b,
                '/': lambda: a // b if b else 0, '%': lambda: a % b if b else 0,
                '==': lambda: int(a == b), '!=': lambda: int(a != b), '<': lambda: int(a < b),
                '>': lambda: int(a > b), '<=': lambda: int(a <= b), '>=': lambda: int(a >= b)}[op]()

    def run(self):
        """run to the next event."""
        while self.frames:
            f = self.frames[-1]
            name, ops, pc, cases = f
            op = ops[pc]
            f[2] = pc + 1
            k = op[0]
            if k == 'exit':
                self.frames.pop()
            elif k == 'j':
                f[2] = op[1]
            elif k == 'jf':
                if not self.value(op[1]):
                    f[2] = op[2]
            elif k == 'case':
                cases.append(self.value(op[1]))
            elif k == 'when':
                if cases[-1] != self.value(op[1]):
                    f[2] = op[2]
            elif k == 'endcase':
                cases.pop()
            elif k == 'call':
                try:
                    self.frames.append([op[1], self.lib.script(op[1]), 0, []])
                except ScriptError as e:
                    return ('missing', op[1], str(e))
            elif k == 'msg':
                return ('msg', op[1])
            elif k == 'sel':
                return ('sel', op[2], op[1])
            elif k == 'set':
                self.vars[op[1]] = self.value(op[2])
            elif k == 'do':
                self.value(op[1])
                ev = getattr(self.host, 'event', None)
                if ev:
                    self.host.event = None
                    return ev
            elif k == 'voice':
                return ('voice', op[1])
            elif k == 'vr':
                return ('vr', op[1])
        return None


def check_all():
    """compile every script."""
    import collections
    lib = Library()
    errs = collections.Counter()
    ex = {}
    ok = 0
    for name in sorted(lib.files):
        text = open(os.path.join(SC, name + '.txt'), encoding='utf-8', errors='replace').read()
        if not text.lstrip('﻿ \t\r\n').startswith(('%', '//')):
            continue
        try:
            compile_file(text)
            ok += 1
        except (ScriptError, IndexError, TypeError) as e:
            k = re.sub(r'^\S+:\d* ?', '', str(e))[:40]
            errs[k] += 1
            ex.setdefault(k, str(e)[:160])
    print('compiled', ok, 'failed', sum(errs.values()))
    for k, v in errs.most_common(20):
        print(' %5d  %s' % (v, ex[k]))


if __name__ == '__main__':
    check_all()
