# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Write New Love Plus+'s scene database TBIN (img.bin record 5379) and refine database FBIN (record 5378)."""
import os
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import nlpscript as ns
import scene_db
import unpack_img
from scene_db import fnv1

TBIN_REC = 5379
FBIN_REC = 5378
OPS = {"==": 0, "!=": 1, ">=": 2, "<=": 3, ">": 4, "<": 5}


def key_int(key):
    """script key as SINF stores it: the 8 key bytes read big-endian."""
    if isinstance(key, int):
        return key
    if isinstance(key, (bytes, bytearray)):
        return int.from_bytes(key, "big")
    return int.from_bytes(ns.parse_key_name(key), "big")


def name_hash(name):
    if isinstance(name, int):
        return name
    if name.startswith("?"):
        return int(name[1:], 16)
    return fnv1(name)


FREE_FLAGS = {
    "t": (0x94003cb0, 0x94003ccb),
    "k": (0x8b003d17, 0x8b003d2e),
    "a": (0x81003c9e, 0x81003cb7),
    "p": (0x90000d1b, 0x90000d1b),
}


def parse_cond(s):
    s = s.replace(" ", ":") if ":" not in s else s
    t, op, v = [x for x in s.split(":") if x]
    op = OPS[op] if op in OPS else int(op)
    return int(t, 0), op, int(v, 0)


class _Chunks:
    """generic chunk container shared by TBIN and FBIN."""

    def __init__(self, raw):
        self.items = []
        o = 0
        while o + 8 <= len(raw):
            tag = raw[o:o + 4]
            if tag == b"\0\0\0\0" or not tag.isalnum():
                break
            size = struct.unpack_from("<I", raw, o + 4)[0]
            self.items.append((tag.decode(), raw[o + 8:o + 8 + size]))
            o += 8 + size
        self.tail = raw[o:]

    def get(self, tag):
        return next(d for t, d in self.items if t == tag)

    def build(self, new):
        out = bytearray()
        for tag, data in self.items:
            data = new.get(tag, data)
            if len(data) % 4:
                raise ValueError("chunk %s size %d is not a multiple of 4" % (tag, len(data)))
            out += tag.encode() + struct.pack("<I", len(data)) + data
        return bytes(out + self.tail)


class _TreeWriter:
    """NODE / COND / U16B / NPOS handling common to TBIN and FBIN."""

    def _load_tree(self):
        c = self.chunks
        d = c.get("COND")
        self.cond = [struct.unpack_from("<HHQ", d, i * 12) for i in range(len(d) // 12)]
        d = c.get("NPOS")
        self.npos = [list(struct.unpack_from("<II", d, i * 8)) for i in range(len(d) // 8)]
        d = c.get("NODE")
        self.node = [list(struct.unpack_from("<5H", d, i * 10)) for i in range(len(d) // 10)]
        d = c.get("U16B")
        self.u16 = list(struct.unpack_from("<%dH" % (len(d) // 2), d, 0))
        self.n_cond0, self.n_node0, self.n_u160 = len(self.cond), len(self.node), len(self.u16)
        self.changed_nodes = set()

    def add_cond(self, ctype, op, value):
        """index of an identical existing COND, else a new one."""
        c = (ctype, op, value)
        try:
            return self.cond.index(c)
        except ValueError:
            self.cond.append(c)
            if len(self.cond) > 0xFFFF:
                raise ValueError("COND count exceeds 65535")
            return len(self.cond) - 1

    def always(self):
        return self.add_cond(0, 0, 0)

    def root(self, name):
        h = name_hash(name)
        for hh, off in self.npos:
            if hh == h:
                return off // 10
        raise KeyError("name %r (%08x) not in this database" % (name, h))

    def add_node(self, root, cond, items, parent=None):
        """append a node {cond, items} to the tree of `root` (absolute node index)."""
        new = len(self.node)
        rel = new - root
        if not 0 < rel <= 0xFFFF:
            raise ValueError("node %d is out of u16 range of root %d" % (new, root))
        start = len(self.u16)
        self.u16 += list(items)
        if len(self.u16) > 0x10000:
            raise ValueError("U16B exceeds 65536 entries")
        self.node.append([cond, len(items), start if items else 0, 0, 0])
        if parent is None:
            i = 0
            while self.node[root + i][4]:
                i = self.node[root + i][4]
            self._link(root + i, 4, rel)
        elif self.node[parent][3] == 0:
            self._link(parent, 3, rel)
        else:
            i = self.node[parent][3]
            while self.node[root + i][4]:
                i = self.node[root + i][4]
            self._link(root + i, 4, rel)
        return new

    def _link(self, idx, field, rel):
        assert self.node[idx][field] == 0
        self.node[idx][field] = rel
        if idx < self.n_node0:
            self.changed_nodes.add(idx)

    def _tree_chunks(self):
        node = [list(n) for n in self.node]
        if len(node) % 2:
            node.append([self.always(), 0, 0, 0, 0])
        u16 = list(self.u16) + ([0] if len(self.u16) % 2 else [])
        return {
            "COND": b"".join(struct.pack("<HHQ", *c) for c in self.cond),
            "NPOS": b"".join(struct.pack("<II", *p) for p in self.npos),
            "NODE": b"".join(struct.pack("<5H", *n) for n in node),
            "U16B": struct.pack("<%dH" % len(u16), *u16),
        }


class TbinWriter(_TreeWriter):
    def __init__(self, path=scene_db.TBIN):
        self.path = path
        self.chunks = _Chunks(open(path, "rb").read())
        d = self.chunks.get("SINF")
        self.sinf = [d[i:i + 16] for i in range(0, len(d), 16)]
        self.n_sinf0 = len(self.sinf)
        self.info = list(struct.unpack("<4H", self.chunks.get("INFO")))
        self._load_tree()
        self.log = []

    def add_sinf(self, key, flag=0, prio=0):
        """new SINF entry {u64 key, u32 seenFlag, s16 priority, 0, 0}."""
        self.sinf.append(struct.pack("<QIhBB", key_int(key), flag, prio, 0, 0))
        if len(self.sinf) > 0xFFFF:
            raise ValueError("SINF count exceeds 65535")
        return len(self.sinf) - 1

    def add_scene(self, name, key, prio=200, flag=0, conds=(), once=True):
        """Make `key` a candidate of the query `name`."""
        root = self.root(name)
        chain = []
        if once:
            if not flag:
                raise ValueError("once=True needs a seen flag")
            ctype = {0x94: 0x12, 0x8b: 0x16, 0x81: 0x1a, 0x90: 0x1e}.get(flag >> 24, 0x1f)
            chain.append(self.add_cond(ctype, 0, flag & 0xFFFFFFFF))
        chain += [self.add_cond(*c) for c in conds]
        if not chain:
            chain = [self.always()]
        si = self.add_sinf(key, flag, prio)
        parent = None
        for k, ci in enumerate(chain):
            last = k == len(chain) - 1
            parent = self.add_node(root, ci, [si] if last else [], parent)
        self.log.append((name, key, prio, flag, chain, si))
        return si

    def build(self):
        new = self._tree_chunks()
        new["SINF"] = b"".join(self.sinf)
        info = list(self.info)
        info[0] = 0
        info[1], info[2], info[3] = len(self.cond), len(self.sinf), len(self.npos)
        new["INFO"] = struct.pack("<4H", *info)
        return self.chunks.build(new)


class FbinWriter(_TreeWriter):
    """FBIN: refine trees whose results are (kind, TBIN name hash) lists."""

    def __init__(self, path=None):
        import flow_db
        self.path = path or flow_db.FBIN
        self.chunks = _Chunks(open(self.path, "rb").read())
        d = self.chunks.get("RBIN")
        self.rbin = [struct.unpack_from("<3H", d, i * 6) for i in range(len(d) // 6)]
        d = self.chunks.get("U32B")
        self.u32 = list(struct.unpack_from("<%dI" % (len(d) // 4), d, 0))
        self.info = list(struct.unpack("<4H", self.chunks.get("INFO")))
        self._load_tree()

    def add_result(self, kind, tbin_names):
        """new RBIN entry: these TBIN names, reported with `kind`."""
        start = len(self.u32)
        self.u32 += [name_hash(n) for n in tbin_names]
        self.rbin.append((kind, len(tbin_names), start))
        if len(self.rbin) > 0x100:
            raise ValueError("FBIN results are a 256-bit set in the walker (0x6f2d70)")
        return len(self.rbin) - 1

    def build(self):
        new = self._tree_chunks()
        r = b"".join(struct.pack("<3H", *x) for x in self.rbin)
        new["RBIN"] = r + b"\0" * (-len(r) % 4)
        new["U32B"] = struct.pack("<%dI" % len(self.u32), *self.u32)
        info = list(self.info)
        info[0] = 0
        info[1], info[2], info[3] = len(self.rbin), len(self.cond), len(self.npos)
        new["INFO"] = struct.pack("<4H", *info)
        return self.chunks.build(new)


def verify_tbin(new_path, orig_path=scene_db.TBIN, log=print):
    """All original entries unchanged (except the relinked next/child fields), the new ones parse, and every named tree still walks."""
    a = scene_db.SceneDb(orig_path)
    b = scene_db.SceneDb(new_path)
    bad = 0

    def check(what, ok):
        nonlocal bad
        if not ok:
            bad += 1
            log("DIFF:", what)
    check("SINF prefix", b.sinf[:len(a.sinf)] == a.sinf)
    check("COND prefix", b.cond[:len(a.cond)] == a.cond)
    check("U16B prefix", tuple(b.u16[:len(a.u16)]) == tuple(a.u16))
    check("NPOS (old names keep offsets)", set(a.npos) <= set(b.npos))
    check("NPOS sorted", [h for h, _ in b.npos] == sorted(h for h, _ in b.npos))
    relinked = []
    for i, (x, y) in enumerate(zip(a.node, b.node)):
        if x != y:
            if x[:3] == y[:3] and ((x[3] == 0 and y[3] and x[4] == y[4]) or (x[4] == 0 and y[4] and x[3] == y[3])):
                relinked.append(i)
            else:
                check("node %d changed beyond a link: %s -> %s" % (i, x, y), False)
    info_a = struct.unpack_from("<4H", a.raw, a.chunks["INFO"][0])
    info_b = struct.unpack_from("<4H", b.raw, b.chunks["INFO"][0])
    check("INFO counts", info_b[1:] == (len(b.cond), len(b.sinf), len(b.npos)) and info_b[0] == 0)
    hb = dict(b.npos)
    for h, off in a.npos:
        ra, rb = off // 10, hb[h] // 10
        wa = [idx for _, idx, _ in a.walk(ra)]
        wb = [idx for _, idx, _ in b.walk(rb)]
        old_part = [i for i in wb if i < len(a.node)]
        check("tree %08x keeps its nodes" % h, old_part == wa)
        for i in wb:
            if i >= len(a.node):
                n = b.node[i]
                ok = n[0] < len(b.cond) and all(s < len(b.sinf) for s in b.scripts_of(n))
                check("new node %d in tree %08x parses" % (i, h), ok)
    log("verify: SINF %d -> %d, COND %d -> %d, NODE %d -> %d, U16B %d -> %d, NPOS %d -> %d; "
        "relinked old nodes %s; INFO %s -> %s; problems %d" % (
            len(a.sinf), len(b.sinf), len(a.cond), len(b.cond), len(a.node), len(b.node),
            len(a.u16), len(b.u16), len(a.npos), len(b.npos), relinked, info_a, info_b, bad))
    return bad


def replace_raw_records(src, dst, blobs, log=print):
    """Copy img.bin `src` to `dst` with raw (non-PACK) records replaced: each blob is appended at the end (0x800 aligned), the record's size and its sector in the index are updated."""
    img = unpack_img.Img(src)
    for rec in blobs:
        r = img.records[rec]
        if r[0] == b"PAK ":
            raise ValueError("record %d is a PACK; use repack_img" % rec)
    nrec, recbytes = img.hdr[4], img.hdr[5]
    _, count, pairs_off = struct.unpack_from("<3I", img.read(0x800 + recbytes, 12), 0)
    pairs = [struct.unpack_from("<2I", img.read(0x800 + pairs_off, count * 8), i * 8) for i in range(count)]
    img.f.close()
    shutil.copyfile(src, dst)
    placed = {}
    with open(dst, "r+b") as f:
        f.seek(0, 2)
        end = f.tell()
        for rec, data in sorted(blobs.items()):
            end = (end + 0x7FF) // 0x800 * 0x800
            f.seek(end)
            f.write(data)
            sector = end // 0x800 - 1
            f.seek(0x800 + rec * 20 + 8)
            f.write(struct.pack("<I", len(data)))
            k = next(i for i, (r, s) in enumerate(pairs) if r == rec)
            f.seek(0x800 + pairs_off + k * 8 + 4)
            f.write(struct.pack("<I", sector))
            placed[rec] = (sector, len(data))
            log("record %d: %d bytes at sector %d (file offset %#x)" % (rec, len(data), sector, end))
            end += len(data)
        f.seek(0, 2)
        pad = (-f.tell()) % 0x800
        if pad:
            f.write(b"\0" * pad)
    return placed


def main(argv):
    args, opts, multi = [], {}, {"--cond": []}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in multi:
            multi[a].append(argv[i + 1]); i += 2
        elif a in ("--once", "--verify"):
            opts[a] = True; i += 1
        elif a.startswith("--"):
            opts[a] = argv[i + 1]; i += 2
        else:
            args.append(a); i += 1
    cmd = args[0] if args else ""
    if cmd == "add":
        w = TbinWriter(opts.get("--tbin", scene_db.TBIN))
        flag = int(opts.get("--flag", "0"), 0)
        si = w.add_scene(opts["--name"], opts["--key"], int(opts.get("--prio", "200")), flag,
                         [parse_cond(c) for c in multi["--cond"]], once="--once" in opts)
        open(opts["--out"], "wb").write(w.build())
        print("added SINF %d (%s) to %s -> %s" % (si, opts["--key"], opts["--name"], opts["--out"]))
        verify_tbin(opts["--out"], opts.get("--tbin", scene_db.TBIN))
    elif cmd == "verify":
        verify_tbin(args[1], opts.get("--tbin", scene_db.TBIN))
    elif cmd == "img":
        blobs = {TBIN_REC: open(opts["--tbin"], "rb").read()}
        if "--fbin" in opts:
            blobs[FBIN_REC] = open(opts["--fbin"], "rb").read()
        replace_raw_records(opts["--src"], opts["--out"], blobs)
        if "--verify" in opts:
            import repack_img
            repack_img.cmd_verify(opts["--out"], opts["--src"], set(blobs))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
