# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""NLPP's bitmap fonts as plugin font files, and the glyph coverage of the plugin's strings."""
import argparse
import ast
import glob
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import unpack_img

RECORDS = {"font12.fnt": 5370, "font14.fnt": 5371}
DEFAULT_OUT = os.path.join(local_paths.WP, "ui")
ALIASES = {
    0x301C: 0xFF5E,
    0x2016: 0x2225,
    0x2212: 0xFF0D,
    0x2014: 0x2015,
    0x00A2: 0xFFE0,
    0x00A3: 0xFFE1,
    0x00AC: 0xFFE2,
}


def utf8_value_to_cp(v):
    return ord(v.to_bytes((v.bit_length() + 7) // 8, "big").decode("utf-8"))


def parse_fntb(d):
    """(cell w, cell h, [(code point, x offset, advance, 4 bpp bytes)]) of a FNTB record."""
    bo, n, cw, ch, pp = struct.unpack_from("<IHHHH", d, 0)
    if pp != cw * ch or (cw * ch) & 1:
        raise ValueError("FNTB: unexpected cell %dx%d / %d px" % (cw, ch, pp))
    out = []
    for i in range(n):
        v, size, xo, adv, off = struct.unpack_from("<IHBBI", d, 0x10 + 12 * i)
        if size != pp // 2:
            raise ValueError("FNTB: glyph %d has %d bytes" % (i, size))
        out.append((utf8_value_to_cp(v), xo, adv, d[bo + off:bo + off + size]))
    return cw, ch, out


def build_fnt(cw, ch, glyphs):
    by_cp = {}
    for g in glyphs:
        if g[0] not in by_cp or g[2] > by_cp[g[0]][2]:
            by_cp[g[0]] = g
    for src, dst in ALIASES.items():
        if src not in by_cp and dst in by_cp:
            by_cp[src] = (src,) + by_cp[dst][1:]
    cps = sorted(by_cp)
    if cps[-1] > 0xFFFF:
        raise ValueError("code point above the BMP: %#x" % cps[-1])
    classes = sorted({(g[1], g[2]) for g in by_cp.values()}, key=lambda m: -m[1])
    if len(classes) != 2:
        raise ValueError("expected two metric classes, found %r" % classes)
    full, half = classes
    n = len(cps)
    rec = cw * ch // 2
    half_off = 0x20 + 2 * n
    rec_off = (half_off + (n + 7) // 8 + 3) & ~3
    out = bytearray(b"LPFN" + struct.pack("<BBBBHH", 1, cw, ch, 0, n, rec))
    out += bytes(full) + bytes(half) + struct.pack("<4I", half_off, rec_off, 0, 0)
    out += struct.pack("<%dH" % n, *cps)
    bits = bytearray((n + 7) // 8)
    for i, cp in enumerate(cps):
        if (by_cp[cp][1], by_cp[cp][2]) == half:
            bits[i >> 3] |= 1 << (i & 7)
    out += bits
    out += b"\0" * (rec_off - len(out))
    for cp in cps:
        out += by_cp[cp][3]
    return bytes(out), n


def read_fnt(path):
    """{code point: (x offset, advance, 4 bpp bytes)}, cell w, h of a .fnt (tests)."""
    d = open(path, "rb").read()
    if d[:4] != b"LPFN" or d[4] != 1:
        raise ValueError("%s: not a v1 LPFN" % path)
    cw, ch = d[5], d[6]
    n, rec = struct.unpack_from("<HH", d, 8)
    full, half = (d[12], d[13]), (d[14], d[15])
    half_off, rec_off = struct.unpack_from("<II", d, 0x10)
    cps = struct.unpack_from("<%dH" % n, d, 0x20)
    out = {}
    for i, cp in enumerate(cps):
        m = half if d[half_off + (i >> 3)] >> (i & 7) & 1 else full
        out[cp] = m + (d[rec_off + i * rec:rec_off + (i + 1) * rec],)
    return out, cw, ch


def cmd_build(img_path, out_dir):
    img = unpack_img.Img(img_path)
    os.makedirs(out_dir, exist_ok=True)
    for name, rec in RECORDS.items():
        if img.records[rec][0] != b"FNTB":
            raise SystemExit("img.bin record %d is %r, not FNTB" % (rec, img.records[rec][0]))
        cw, ch, glyphs = parse_fntb(img.raw_record(rec))
        for cp, xo, adv, bm in glyphs:
            for y in range(ch):
                for x in list(range(0, xo)) + list(range(xo + adv, cw)):
                    k = y * cw + x
                    if (bm[k >> 1] >> (0 if k & 1 else 4)) & 15:
                        print("note: U+%04X has ink outside its advance (x %d)" % (cp, x))
        data, n = build_fnt(cw, ch, glyphs)
        path = os.path.join(out_dir, name)
        open(path, "wb").write(data)
        print("%s: %d glyphs (%d aliases), %dx%d, %d bytes" % (path, n, n - len({g[0] for g in glyphs}), cw, ch, len(data)))


def py_strings(path):
    import tokenize
    with open(path, "rb") as f:
        for tok in tokenize.tokenize(f.readline):
            if tok.type == tokenize.STRING:
                try:
                    s = ast.literal_eval(tok.string)
                except (ValueError, SyntaxError):
                    continue
                if isinstance(s, str):
                    yield tok.start[0], s


C_STR = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def c_unescape(body):
    """a C string literal's bytes (\\x, octal and simple escapes) decoded as UTF-8."""
    out = bytearray()
    i = 0
    while i < len(body):
        c = body[i]
        if c != "\\":
            out += c.encode("utf-8")
            i += 1
            continue
        e = body[i + 1]
        if e == "x":
            m = re.match(r"[0-9a-fA-F]{1,2}", body[i + 2:])
            out.append(int(m.group(0), 16))
            i += 2 + len(m.group(0))
        elif e in "01234567":
            m = re.match(r"[0-7]{1,3}", body[i + 1:])
            out.append(int(m.group(0), 8))
            i += 1 + len(m.group(0))
        else:
            out += {"n": b"\n", "t": b"\t", "r": b"\r", "0": b"\0"}.get(e, e.encode("utf-8"))
            i += 2
    return out.decode("utf-8", "replace")


BYTE_RUN = re.compile(r"(?:\b\d{1,3},\s*){8,}")


def c_strings(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    for ln, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("//"):
            continue
        for m in C_STR.finditer(line):
            yield ln, c_unescape(m.group(1))
    for m in BYTE_RUN.finditer(text):
        vals = [int(v) for v in re.findall(r"\d+", m.group(0))]
        if max(vals) > 255:
            continue
        ln = text.count("\n", 0, m.start()) + 1
        for part in bytes(vals).split(b"\0"):
            try:
                yield ln, part.decode("utf-8")
            except UnicodeDecodeError:
                pass


def rel(p):
    try:
        return os.path.relpath(p, ROOT).replace(os.sep, "/")
    except ValueError:
        return p


def ui_strings():
    """(where, text) of the strings the plugin's screens show: the generators' tables, the generated tables and the strings in the plugin sources (the CTRPF menus are ASCII)."""
    for p in sorted(glob.glob(os.path.join(HERE, "gen_*.py"))):
        if os.path.basename(p) == "gen_font.py":
            continue
        for ln, s in py_strings(p):
            yield "%s:%d" % (rel(p), ln), s
    for p in sorted(glob.glob(os.path.join(local_paths.WP, "gen", "*.inc"))):
        for ln, s in c_strings(p):
            yield "%s:%d" % (rel(p), ln), s
    for p in sorted(glob.glob(os.path.join(local_paths.WP, "gen", "*_chars.txt"))):
        yield rel(p), open(p, encoding="utf-8").read()
    for p in sorted(glob.glob(os.path.join(local_paths.WORK, "master", "json", "*.json"))):
        if os.path.basename(p) in ("BlackWordMaster.json", "WhiteWordMaster.json"):
            continue
        for key, s in json_texts(json.load(open(p, encoding="utf-8"))):
            yield "%s %s" % (os.path.basename(p), key), s
    every = glob.glob(os.path.join(ROOT, "tools", "every", "*", "every_*.py")) +         glob.glob(os.path.join(ROOT, "tools", "blender", "every_*.py"))
    every = [p for p in every if os.path.basename(os.path.dirname(p)) not in ("card", "client", "ui", "school")]
    for p in sorted(every, key=os.path.basename):
        for ln, s in py_strings(p):
            yield "%s:%d" % (rel(p), ln), s


def json_texts(o, key=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from json_texts(v, k)
    elif isinstance(o, list):
        for v in o:
            yield from json_texts(v, key)
    elif isinstance(o, str) and re.search(r"name|text|title", key) and "sort" not in key:
        yield key, o


def cmd_coverage(out_dir):
    fonts = {name: read_fnt(os.path.join(out_dir, name))[0] for name in RECORDS}
    seen = {}
    for where, s in ui_strings():
        if not any(ord(c) >= 0x3000 for c in s):
            continue
        for c in s:
            if ord(c) >= 0x21 and c not in "\x7f　﻿":
                seen.setdefault(c, (where, s))
    print("UI strings use %d distinct characters" % len(seen))
    for name, f in fonts.items():
        miss = sorted(c for c in seen if ord(c) not in f)
        print("%s: %d missing" % (name, len(miss)))
        for c in miss:
            where, s = seen[c]
            print("  U+%04X %s  %s  %s" % (ord(c), c, where, s.replace("\n", " ")[:40]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="build", help="build (default) | coverage | an img.bin path")
    ap.add_argument("img", nargs="?", default=unpack_img.DEFAULT_IMG)
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "coverage":
        cmd_coverage(a.out)
    elif a.cmd == "build":
        cmd_build(a.img, a.out)
    else:
        cmd_build(a.cmd, a.out)


if __name__ == "__main__":
    main()
