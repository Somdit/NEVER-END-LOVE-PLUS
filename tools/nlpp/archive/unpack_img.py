# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""List / extract New Love Plus+ (CTR-P-BLPJ) romfs:/img.bin."""
import collections
import os
import struct
import sys
import zlib

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
DEFAULT_IMG = os.path.join(local_paths.WORK, "nlpp", "romfs", "img.bin")
DEFAULT_OUT = os.path.join(local_paths.WORK, "nlpp", "img")

DIR_FLAG = 0x08000000

MAGICS = [
    (b"\xff\xd8\xff", "jpg"), (b"\x89PNG", "png"), (b"CGFX", "bcres"),
    (b"BCH\x00", "bch"), (b"CFNU", "bcfnt"), (b"CFNT", "bcfnt"),
    (b"SARC", "sarc"), (b"darc", "darc"), (b"CTPK", "ctpk"), (b"CLAN", "bclan"),
    (b"CLYT", "bclyt"), (b"CWAV", "bcwav"), (b"CSTM", "bcstm"),
    (b"SMDH", "smdh"), (b"STRI", "stri"), (b"PACK", "pack"), (b"RIFF", "riff"),
    (b"OggS", "ogg"), (b"\x1bLua", "luac"), (b"DVLB", "shbin"), (b"%YAML", "yaml"),
]


def guess_ext(data, tag):
    for m, ext in MAGICS:
        if data.startswith(m):
            return ext
    if data[-0x28:-0x24] in (b"CLIM", b"FLIM") or data[-0x14:-0x10] == b"imag":
        return "bclim"
    t = tag.decode("latin-1").strip().lower()
    return t or "bin"


class Img:
    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        h = self.f.read(0x800)
        self.hdr = struct.unpack_from("<10I", h, 0)
        nrec, recbytes = self.hdr[4], self.hdr[5]
        self.f.seek(0x800)
        tab = self.f.read(recbytes + 12)
        self.records = [struct.unpack_from("<4s4I", tab, i * 20) for i in range(nrec)]
        _, cnt, poff = struct.unpack_from("<3I", tab, recbytes)
        self.f.seek(0x800 + poff)
        pairs = self.f.read(cnt * 8)
        self.sector = dict(struct.unpack_from("<2I", pairs, i * 8) for i in range(cnt))
        self.dirno = []
        d = -1
        for r in self.records:
            if r[4] == DIR_FLAG and r[0] == b"\0\0\0\0":
                d += 1
            self.dirno.append(max(d, 0))

    def offset(self, i):
        s = self.sector.get(i)
        return None if s is None else (s + 1) * 0x800

    def read(self, off, n):
        self.f.seek(off)
        return self.f.read(n)

    def pack_header(self, i):
        off = self.offset(i)
        d = self.read(off, 0x20)
        if d[:4] != b"PACK":
            raise ValueError("record %d: no PACK at %#x" % (i, off))
        ver, kind, n = d[4], d[5], struct.unpack_from("<H", d, 6)[0]
        nameoff, stroff, datastart, rawtot, stored, _ = struct.unpack_from("<6I", d, 8)
        hd = self.read(off, datastart)
        entries = []
        for e in range(n):
            tag, _z, rs, ro, align, fl, ss, so = struct.unpack_from("<4s7I", hd, 0x20 + e * 32)
            no = struct.unpack_from("<I", hd, nameoff + e * 4)[0] if nameoff else 0
            end = hd.find(b"\0", stroff + no)
            name = hd[stroff + no:end].decode("utf-8", "replace") if stroff else ""
            entries.append(dict(tag=tag, raw_size=rs, raw_off=ro, memflags=align, flags=fl,
                                stored_size=ss, stored_off=so, name=name))
        strtab = hd[stroff:nameoff] if stroff and nameoff > stroff else hd[stroff:] if stroff else b""
        return dict(off=off, version=ver, kind=kind, count=n, data_start=datastart,
                    raw_total=rawtot, stored_total=stored, entries=entries, strtab=strtab)

    def entry_data(self, pack, e):
        base = pack["off"]
        if e["flags"] & 1:
            comp = self.read(base + e["stored_off"], e["stored_size"])
            data = zlib.decompress(comp)
        else:
            data = self.read(base + e["raw_off"], e["raw_size"])
        return data

    def raw_record(self, i):
        r = self.records[i]
        return self.read(self.offset(i), r[2])


def tagstr(t):
    return t.decode("latin-1").replace("\0", ".")


def cmd_list(img):
    print("header:", img.hdr)
    for i, r in enumerate(img.records):
        off = img.offset(i)
        if off is None:
            print("%5d  ---- dir separator (dir %d)" % (i, img.dirno[i] + (0 if i == 0 else 0)))
            continue
        line = "%5d d%02d %s @%#010x size=%#x hdr=%#x flags=%#010x" % (
            i, img.dirno[i], tagstr(r[0]), off, r[2], r[3], r[4])
        if r[0] == b"PAK ":
            p = img.pack_header(i)
            kinds = collections.Counter(tagstr(e["tag"]) for e in p["entries"])
            first = next((e["name"] for e in p["entries"] if e["name"]), "")
            line += " n=%d stored=%#x first=%s %s" % (
                p["count"], p["stored_total"], first,
                ",".join("%s*%d" % kv for kv in kinds.most_common(5)))
        print(line)


def cmd_ls(img, i):
    p = img.pack_header(i)
    print("record %d PACK @%#x v%d kind=%#x n=%d dataStart=%#x raw=%#x stored=%#x" % (
        i, p["off"], p["version"], p["kind"], p["count"], p["data_start"],
        p["raw_total"], p["stored_total"]))
    for k, e in enumerate(p["entries"]):
        print("  %4d %s fl=%d raw=%#8x@%#9x stored=%#8x@%#9x memflags=%#x %s" % (
            k, tagstr(e["tag"]), e["flags"], e["raw_size"], e["raw_off"],
            e["stored_size"], e["stored_off"], e["memflags"], e["name"]))


def safe(name):
    for c in '<>:"\\|?*':
        name = name.replace(c, "_")
    return name.strip("/") or "noname"


def entry_filenames(pk):
    """Unique output file name per entry."""
    used, out = set(), []
    for k, e in enumerate(pk["entries"]):
        t = tagstr(e["tag"]).strip(". ").lower() or "bin"
        name = safe(e["name"]) if e["name"] else "%04d.%s" % (k, t)
        if e["tag"] == b"TEX " and name.endswith(".texi"):
            name = name[:-1]
        while name in used:
            name = "%s.%s" % (name, t)
        used.add(name)
        out.append(name)
    return out


def seri_parse(d, strtab):
    def s_at(o):
        e = strtab.find(b"\0", o)
        return strtab[o:e if e >= 0 else len(strtab)].decode("utf-8", "replace")
    n = struct.unpack_from("<H", d, 8)[0]
    va = 10 + 5 * n

    def value(t, o, depth=0):
        if t == "s":
            return s_at(o)
        if t == "i":
            return struct.unpack_from("<i", d, va + o)[0]
        if t == "f":
            return struct.unpack_from("<f", d, va + o)[0]
        if t == "a":
            et, cnt = chr(d[va + o]), struct.unpack_from("<H", d, va + o + 2)[0]
            offs = [struct.unpack_from("<H", d, va + o + 4 + 2 * j)[0] for j in range(cnt)]
            return (et, [value(et, x, depth + 1) for x in offs])
        if t == "h" and depth < 32:
            return members(va + o, depth + 1)
        return d[va + o:va + o + 8].hex()

    def members(p, depth=0):
        """{u16 n, n x {u16 keyOff, u16 valueOff}, n x char type}."""
        m = struct.unpack_from("<H", d, p)[0]
        prs = [struct.unpack_from("<HH", d, p + 2 + 4 * k) for k in range(m)]
        tys = d[p + 2 + 4 * m:p + 2 + 5 * m].decode("latin-1")
        return [(s_at(ko), t, value(t, vo, depth)) for (ko, vo), t in zip(prs, tys)]

    return members(8)


_REF_KEYS = {"bone", "smes", "smat", "tex", "texi"}


def seri_to_xml(d, strtab, names, tag):
    """Ohana3DS-Rebirth 'NewLovePlus' Serialization.SERI XML (XmlSerializer layout)."""
    from xml.sax.saxutils import escape

    def ref(v):
        return names[v - 1] if isinstance(v, int) and 1 <= v <= len(names) else str(v)

    def param(key, t, val, ind, tagname="Parameter"):
        k = escape(key, {'"': "&quot;"})
        pad = " " * ind
        if t == "h":
            out = ['%s<%s xsi:type="NestedArray" Name="%s"><Values>' % (pad, tagname, k)]
            for kk, tt, vv in val:
                out += param(kk, tt, vv, ind + 2)
            return out + ["%s</Values></%s>" % (pad, tagname)]
        if t == "a":
            et, vals = val
            if et == "h":
                out = ['%s<%s xsi:type="NestedArray" Name="%s"><Values>' % (pad, tagname, k)]
                for j, sub in enumerate(vals):
                    out += param("%s[%d]" % (key, j), "h", sub, ind + 2)
                return out + ["%s</Values></%s>" % (pad, tagname)]
            if key in _REF_KEYS and et == "i":
                kind, vals = "StringArray", [ref(v) for v in vals]
            else:
                kind = {"i": "IntegerArray", "f": "FloatArray", "s": "StringArray"}.get(et, "StringArray")
            inner = "".join("<Value>%s</Value>" % escape(str(v)) for v in vals)
            return ['%s<%s xsi:type="%s" Name="%s"><Values>%s</Values></%s>' % (pad, tagname, kind, k, inner, tagname)]
        if key in _REF_KEYS and t == "i":
            kind, val = "String", ref(val)
        else:
            kind = {"i": "Integer", "f": "Float", "s": "String"}.get(t, "String")
        return ['%s<%s xsi:type="%s" Name="%s"><Value>%s</Value></%s>' % (pad, tagname, kind, k, escape(str(val)), tagname)]

    lines = ['<?xml version="1.0"?>',
             '<SERI xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
             'xmlns:xsd="http://www.w3.org/2001/XMLSchema">', '  <Parameters>']
    for key, t, val in seri_parse(d, strtab):
        lines += param(key, t, val, 4)
    lines += ["  </Parameters>", "</SERI>", ""]
    return "\n".join(lines)


def cmd_extract(img, out, only=None, raw_packs=False):
    os.makedirs(out, exist_ok=True)
    stats = collections.Counter()
    idx = open(os.path.join(out, "index.tsv"), "w", encoding="utf-8")
    idx.write("record\tdir\ttag\tentry\tname\text\tsize\tpath\n")
    for i, r in enumerate(img.records):
        if img.offset(i) is None or (only and i not in only):
            continue
        ddir = os.path.join(out, "d%02d" % img.dirno[i])
        if r[0] != b"PAK ":
            data = img.raw_record(i)
            if r[0] == b"NGBI":
                data = bytes(c ^ 0x5C for c in data)
            ext = guess_ext(data, r[0])
            os.makedirs(ddir, exist_ok=True)
            p = os.path.join(ddir, "%05d_%s.%s" % (i, tagstr(r[0]).strip(".").strip(), ext))
            open(p, "wb").write(data)
            idx.write("%d\t%d\t%s\t-\t-\t%s\t%d\t%s\n" % (i, img.dirno[i], tagstr(r[0]), ext, len(data), os.path.relpath(p, out)))
            stats[ext] += 1
            continue
        pk = img.pack_header(i)
        first = next((e["name"] for e in pk["entries"] if e["name"]), "")
        pdir = os.path.join(ddir, "%05d_%s" % (i, safe(os.path.splitext(first)[0])[:40]))
        os.makedirs(pdir, exist_ok=True)
        if raw_packs:
            open(pdir + ".pack", "wb").write(img.read(pk["off"], pk["stored_total"]))
        names = entry_filenames(pk)
        for k, e in enumerate(pk["entries"]):
            if e["raw_size"] == 0 and e["stored_size"] == 0:
                continue
            data = img.entry_data(pk, e)
            ext = guess_ext(data, e["tag"])
            name = names[k]
            p = os.path.join(pdir, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(data)
            if data[:4] == b"SERI":
                try:
                    xml = seri_to_xml(data, pk["strtab"], names, e["tag"])
                    open(p + ".xml", "w", encoding="utf-8").write(xml)
                except Exception as ex:
                    print("SERI decode failed: record %d %s: %s" % (i, name, ex))
            idx.write("%d\t%d\t%s\t%d\t%s\t%s\t%d\t%s\n" % (i, img.dirno[i], tagstr(e["tag"]), k, e["name"], ext, len(data), os.path.relpath(p, out)))
            stats[ext] += 1
    idx.close()
    print("extracted:", dict(stats.most_common()))


def cmd_verify(img):
    bad = 0
    tags = collections.Counter()
    for i, r in enumerate(img.records):
        if img.offset(i) is None or r[0] != b"PAK ":
            continue
        pk = img.pack_header(i)
        if pk["data_start"] != r[3] or pk["raw_total"] != r[2] or pk["kind"] != r[4] >> 24:
            print("record/header mismatch", i, r)
            bad += 1
        for e in pk["entries"]:
            if e["raw_size"] == 0 and e["stored_size"] == 0:
                continue
            d = img.entry_data(pk, e)
            tags[(tagstr(e["tag"]), guess_ext(d, e["tag"]))] += 1
            if len(d) != e["raw_size"]:
                print("size mismatch rec %d %s %d != %d" % (i, e["name"], len(d), e["raw_size"]))
                bad += 1
    print("errors:", bad)
    for k, v in tags.most_common():
        print("  %-6s -> %-6s %d" % (k[0], k[1], v))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd = argv[1]
    rest = [a for a in argv[2:] if not a.startswith("--")]
    opts = [a for a in argv[2:] if a.startswith("--")]
    if cmd == "ls":
        img = Img(rest[1] if len(rest) > 1 else DEFAULT_IMG)
        cmd_ls(img, int(rest[0], 0))
        return
    img = Img(rest[0] if rest else DEFAULT_IMG)
    if cmd == "list":
        cmd_list(img)
    elif cmd == "verify":
        cmd_verify(img)
    elif cmd == "extract":
        only = None
        for o in opts:
            if o.startswith("--only="):
                only = {int(x, 0) for x in o[7:].split(",")}
        cmd_extract(img, rest[1] if len(rest) > 1 else DEFAULT_OUT, only, "--raw-packs" in opts)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
