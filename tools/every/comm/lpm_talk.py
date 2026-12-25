# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's LovePlus-mode talk (kp03 204/207/208/301."""
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns
import scene_db
import scene_db_write as sw

DLC = os.path.join(local_paths.WORK, "nlpp", "dlc")
KEYMAP = os.path.join(DLC, "every", "keymap.json")
EVERY_BIN = os.path.join(DLC, "every", "romfs", "script", "bin", "script")
OUT = os.path.join(DLC, "lpm_talk")
REC = 4073
GIRLS = ("tkn", "kby", "ang")
LETTER = {"tkn": "t", "kby": "k", "ang": "a"}
ENTRY = 88

HUBS = ((2528, "オハナシシヨウ"),
        (2534, "ナニカキキタイコトアル"))
N_OLD = 2655
SLOTS = range(2585, 2685)
PAD_TEMPLATE = 2654
CATEGORY = 48
MASK = 1
F_TOPIC = 0x36
F_TALK = 0x32
GROUP = 27
TBIN_NAME = "condition_057%s_love_plus_talk_%03d"
COMM_STEM, COMM_TALK_BLOCK = 297, 101
COMM_BIN = os.path.join(DLC, "comm", "romfs", "script", "bin", "script")
MAX_AUTO_NODES = 80

TOPICS = (
    ("romance", ("204", "207", "208")),
    ("everyday", ("301",)),
)
TALK_RE = r"^%s\d*_kp03_(\d{3})_\d{4}_\d$"


def talks(girl, keys):
    """[(topic, [(EVERY name, NLPP key)])] for one girl, in name order."""
    out = []
    for topic, groups in TOPICS:
        rows = []
        for n in sorted(keys):
            m = re.match(TALK_RE % girl, n)
            if m and m.group(1) in groups:
                rows.append((n, keys[n]))
        out.append((topic, rows))
    return out


def load_keys():
    return json.load(open(KEYMAP, encoding="utf-8"))["keys"]


def plan(girl, keys=None):
    """id layout for one girl: {'appended': [ids added after the stock entries], 'reused': [stock placeholder ids that are rewritten], 'topics': [(topic, id, [(id, name, key)])]}."""
    keys = keys or load_keys()
    tl = talks(girl, keys)
    need = len(tl) + sum(len(r) for _, r in tl)
    if need > len(SLOTS):
        raise ValueError("%s: %d ids needed, %d slots" % (girl, need, len(SLOTS)))
    tl = tl + [("comm", [("comm", "%s%03d_%04d_0" % (LETTER[girl], COMM_STEM, COMM_TALK_BLOCK))])]
    need = len(tl) + sum(len(r) for _, r in tl)
    if need > len(SLOTS):
        raise ValueError("%s: %d ids needed, %d slots" % (girl, need, len(SLOTS)))
    it = iter(SLOTS)
    tids = [next(it) for _ in tl]
    topics = []
    for (topic, rows), tid in zip(tl, tids):
        topics.append((topic, tid, [(next(it), name, key) for name, key in rows]))
    return {"appended": list(range(N_OLD, SLOTS[-1] + 1)),
            "reused": [i for i in range(SLOTS[0], N_OLD)], "topics": topics, "used": need}


def _entry(tid, cat, link_start, flags, n_links, wait, mask, key=None):
    e = bytearray([0xFF] * ENTRY)
    struct.pack_into("<HHHBBBbh", e, 0, tid, cat, link_start, flags, 0, n_links, wait, mask)
    struct.pack_into("<I", e, 0xc, 0)
    struct.pack_into("<Q", e, 0x10, sw.key_int(key) if key else 0)
    return bytes(e)


def is_placeholder(e):
    return (e[6] == 0x12 and e[7] == 0 and e[8] == 0 and struct.unpack_from("<h", e, 0xa)[0] == 0
            and not any(e[0x10:0x18]))


def build_tables(girl, keyword, link, keys=None):
    """(new keyword_<g>.lmb, new keyword_link_<g>.lmb, plan) from the stock files."""
    n = struct.unpack_from("<I", keyword, 0)[0]
    if n != N_OLD or len(keyword) != 4 + n * ENTRY or len(link) % 2:
        raise ValueError("%s: unexpected talk table (n %d, %d bytes)" % (girl, n, len(keyword)))
    ents = [bytearray(keyword[4 + i * ENTRY:4 + (i + 1) * ENTRY]) for i in range(n)]
    ids = [struct.unpack_from("<H", e, 0)[0] for e in ents]
    if sorted(ids) != list(range(n)):
        raise ValueError("%s: talk ids are not 0..%d" % (girl, n - 1))
    by_id = {t: i for i, t in enumerate(ids)}
    arr = list(struct.unpack_from("<%dH" % (len(link) // 2), link, 0))
    p = plan(girl, keys)
    linked = set(arr)
    for tid in p["reused"]:
        if not is_placeholder(ents[by_id[tid]]) or tid in linked:
            raise ValueError("%s: entry %d is no longer an unused placeholder" % (girl, tid))
    tmpl = ents[by_id[PAD_TEMPLATE]]
    new = {}
    for hid, _ in HUBS:
        hub = ents[by_id[hid]]
        hs, hn = struct.unpack_from("<H", hub, 4)[0], hub[8]
        hub_links = arr[hs:hs + hn] + [tid for _, tid, _ in p["topics"]]
        if len(hub_links) > 255:
            raise ValueError("hub %d link count %d does not fit a byte" % (hid, len(hub_links)))
        struct.pack_into("<H", hub, 4, len(arr))
        hub[8] = len(hub_links)
        arr += hub_links
    for topic, tid, rows in p["topics"]:
        if len(rows) > MAX_AUTO_NODES - 4:
            raise ValueError("%s %s: %d talks, the conversation holds %d" % (girl, topic, len(rows), MAX_AUTO_NODES))
        new[tid] = _entry(tid, CATEGORY, len(arr), F_TOPIC, len(rows), -1, MASK)
        arr += [i for i, _, _ in rows]
        for i, name, key in rows:
            new[i] = _entry(i, CATEGORY, 0, F_TALK, 0, -1, MASK, key)
    if len(arr) > 0xFFFF:
        raise ValueError("link array too long")
    for tid in p["reused"]:
        if tid in new:
            ents[by_id[tid]] = bytearray(new[tid])
    tail = []
    for tid in p["appended"]:
        if tid in new:
            tail.append(new[tid])
        else:
            e = bytearray(tmpl)
            struct.pack_into("<H", e, 0, tid)
            tail.append(bytes(e))
    total = n + len(tail)
    kw = struct.pack("<I", total) + b"".join(bytes(e) for e in ents) + b"".join(tail)
    ln = struct.pack("<%dH" % len(arr), *arr)
    return kw, ln, p


def add_tbin_entries(w=None, girls=("kby",), keys=None):
    """Nothing to add any more: the ids used (2585-2684) are already always-true candidates of each girl's condition_057<g>_love_plus_talk_027 tree."""
    return []


def record_4073(img, girls=("kby",), keys=None, log=print):
    """PACK bytes of record 4073 with the talk tables of `girls` extended (the other girls' tables and all other entries unchanged)."""
    import repack_img
    import unpack_img
    own = isinstance(img, str)
    if own:
        img = unpack_img.Img(img)
    pk = repack_img.read_pack(img, REC)
    if own:
        img.f.close()
    names = {e.name: e for e in pk.entries}
    for g in girls:
        gi = GIRLS.index(g)
        ek, el = names["keyword_%d.lmb" % gi], names["keyword_link_%d.lmb" % gi]
        kw, ln, p = build_tables(g, ek.data, el.data, keys)
        log("record %d: %s talk table %d -> %d entries, links %d -> %d u16" % (
            REC, g, N_OLD, struct.unpack_from("<I", kw, 0)[0], len(el.data) // 2, len(ln) // 2))
        for e, data in ((ek, kw), (el, ln)):
            e.data, e.zdata = data, None
    return repack_img.build_pack(pk)[0]


def parse_table(kw):
    n = struct.unpack_from("<I", kw, 0)[0]
    return [kw[4 + i * ENTRY:4 + (i + 1) * ENTRY] for i in range(n)]


def code_groups(code=scene_db.CODE):
    if not code or not os.path.exists(code):
        return None
    d = open(code, "rb").read()
    out = {}
    for i in range(0xae2):
        a, b = struct.unpack_from("<HH", d, 0x7d65d8 - 0x100000 + i * 4)
        out.setdefault(a, b)
    return out


def bundle_keys(stem):
    path = os.path.join(COMM_BIN if stem[1:] == "%03d" % COMM_STEM else EVERY_BIN, stem + ".sbin2")
    if not os.path.exists(path):
        return None
    return {ns.key_name(kb)[:11] for kb, _ in ns.read_bundle(path).records}


def verify(pack, tbin_path, girls=("kby",), stock_img=None, keys=None, log=print):
    """Old entries unchanged (the hubs only relinked), new entries as planned and reachable: hub -> topic nodes -> talks (flags, mask, scripts present in the DLC bundles), ids < count, ids in talk group 0 (code table), ids in TBIN group 000."""
    import repack_img
    import unpack_img
    keys = keys or load_keys()
    bad = 0

    def check(what, ok):
        nonlocal bad
        if not ok:
            bad += 1
            log("PROBLEM:", what)
    stock = unpack_img.Img(stock_img or unpack_img.DEFAULT_IMG)
    old = {e.name: e.data for e in repack_img.read_pack(stock, REC).entries}
    stock.f.close()
    new = dict(_parse_pack(pack))
    changed = {f % GIRLS.index(g) for g in girls for f in ("keyword_%d.lmb", "keyword_link_%d.lmb")}
    check("PACK entry names", sorted(new) == sorted(old))
    for name in old:
        if name not in changed:
            check("entry %s unchanged" % name, new.get(name) == old[name])
    groups = code_groups()
    db = scene_db.SceneDb(tbin_path)
    hub_ids = [h for h, _ in HUBS]
    for g in girls:
        gi = GIRLS.index(g)
        okw, nkw = old["keyword_%d.lmb" % gi], new["keyword_%d.lmb" % gi]
        oln, nln = old["keyword_link_%d.lmb" % gi], new["keyword_link_%d.lmb" % gi]
        oe, ne = parse_table(okw), parse_table(nkw)
        arr_o = struct.unpack_from("<%dH" % (len(oln) // 2), oln, 0)
        arr = struct.unpack_from("<%dH" % (len(nln) // 2), nln, 0)
        check("%s links: old array is a prefix" % g, arr[:len(arr_o)] == arr_o)
        reading = [x.decode("cp932", "replace") for x in new["keyword_strings_%d.lmb" % gi].split(bytes(1))]
        pl = plan(g, keys)
        used = {tid for _, tid, _ in pl["topics"]} | {i for _, _, r in pl["topics"] for i, _, _ in r}
        for i, (a, b) in enumerate(zip(oe, ne)):
            tid = struct.unpack_from("<H", a, 0)[0]
            if tid in hub_ids:
                check("%s hub %d: only +4/+8 changed" % (g, i), a[:4] + a[6:8] + a[9:] == b[:4] + b[6:8] + b[9:])
            elif tid in used:
                check("%s entry %d (id %d) was an unused placeholder" % (g, i, tid),
                      is_placeholder(a) and tid not in arr_o and struct.unpack_from("<H", b, 0)[0] == tid)
            else:
                check("%s entry %d unchanged" % (g, i), a == b)
        count = len(ne)
        by_id = {struct.unpack_from("<H", e, 0)[0]: e for e in ne}
        old_by_id = {struct.unpack_from("<H", e, 0)[0]: e for e in oe}
        check("%s ids unique" % g, len(by_id) == count)
        check("%s every id < count %d" % (g, count), max(by_id) < count)

        def links(e, a=arr):
            s = struct.unpack_from("<H", e, 4)[0]
            return list(a[s:s + e[8]])
        hub_n = []
        for hid, want in HUBS:
            h = by_id[hid]
            kw = struct.unpack_from("<%dH" % h[7], h, 0x18) if h[7] else ()
            check("%s hub %d is the keyword %s" % (g, hid, want), bool(kw) and reading[kw[0]] == want)
            check("%s hub %d keyword entry for state 2 (flags 0x52)" % (g, hid), h[6] == 0x52)
            check("%s hub %d keeps its links and adds the topics" % (g, hid),
                  links(h) == links(old_by_id[hid], arr_o) + [t for _, t, _ in pl["topics"]])
            hub_n.append("%d: %d links" % (hid, h[8]))
        tbin_ids = set()
        r = db.root(TBIN_NAME % (g, GROUP))
        for d, idx, nd in db.walk(r):
            if d == 0 and db.cond[nd[0]][0] == 0:
                for s in db.scripts_of(nd):
                    tbin_ids.add((db.sinf[s][0] >> 24) & 0xFFFF)
        n_talks = 0
        for topic, tid, rows in pl["topics"]:
            e = by_id[tid]
            check("%s topic %d flags/mask" % (g, tid), e[6] == F_TOPIC and struct.unpack_from("<h", e, 0xa)[0] == MASK)
            check("%s topic %d links = its talks" % (g, tid), links(e) == [i for i, _, _ in rows])
            check("%s topic %d in TBIN group %d (always)" % (g, tid, GROUP), tid in tbin_ids)
            if groups is not None:
                check("%s topic %d in code group %d" % (g, tid, GROUP), groups.get(tid, GROUP) == GROUP)
            for i, name, key in rows:
                t = by_id[i]
                k = struct.unpack_from("<Q", t, 0x10)[0]
                check("%s talk %d script %s" % (g, i, key), scene_db.key_to_name(k) == key)
                check("%s talk %d flags/mask" % (g, i), t[6] == F_TALK and struct.unpack_from("<h", t, 0xa)[0] == MASK)
                check("%s talk %d in TBIN group %d (always)" % (g, i, GROUP), i in tbin_ids)
                if groups is not None:
                    check("%s talk %d in code group %d" % (g, i, GROUP), groups.get(i, GROUP) == GROUP)
                bk = bundle_keys(key[:4])
                check("%s talk %d: %s in the DLC bundle %s" % (g, i, key, key[:4]), bk is not None and key[:11] in bk)
                n_talks += 1
        for tid in SLOTS:
            if tid not in used:
                check("%s unused slot %d is a placeholder" % (g, tid), is_placeholder(by_id[tid]))
        check("%s count = %d" % (g, SLOTS[-1] + 1), count == SLOTS[-1] + 1)
        log("%s: %d entries (%d rewritten placeholders, %d appended), %d topic nodes, %d talks, "
            "links %d -> %d, hubs %s" % (
                g, count, len(used & set(pl["reused"])), len(pl["appended"]), len(pl["topics"]), n_talks,
                len(arr_o), len(arr), ", ".join(hub_n)))
    log("lpm_talk verify: problems %d" % bad)
    return bad


def _parse_pack(pack):
    """[(entry name, inflated data)] of a PACK built by repack_img.build_pack."""
    import zlib
    magic, ver, kind, n, names_at, str_off = struct.unpack_from("<4sBBH2I", pack, 0)
    out = []
    for i in range(n):
        tag, _, rs, ro, mem, fl, ss, so = struct.unpack_from("<4s7I", pack, 0x20 + 32 * i)
        name_off = struct.unpack_from("<I", pack, names_at + 4 * i)[0]
        name = pack[str_off + name_off:pack.index(b"\0", str_off + name_off)].decode()
        if fl & 1:
            data = zlib.decompress(pack[so:so + ss])
        else:
            data = pack[ro:ro + rs]
        out.append((name, data))
    return out


def main(argv):
    girls = tuple(argv[argv.index("--girls") + 1].split(",")) if "--girls" in argv else GIRLS
    src = argv[argv.index("--src") + 1] if "--src" in argv else None
    import unpack_img
    os.makedirs(OUT, exist_ok=True)
    keys = load_keys()
    for g in girls:
        p = plan(g, keys)
        print("%s: %d of %d slot ids, %s" % (g, p["used"], len(SLOTS), ", ".join(
            "%s node %d + %d talks (%d-%d)" % (t, tid, len(r), r[0][0], r[-1][0]) for t, tid, r in p["topics"])))
    img = unpack_img.Img(src or unpack_img.DEFAULT_IMG)
    pack = record_4073(img, girls, keys)
    img.f.close()
    open(os.path.join(OUT, "%05d_conditionvoice_0.pack" % REC), "wb").write(pack)
    for name, data in _parse_pack(pack):
        if re.match(r"keyword_(link_)?\d\.lmb$", name):
            open(os.path.join(OUT, name), "wb").write(data)
    old_tbin = os.path.join(OUT, "05379_TBIN.tbin")
    if os.path.exists(old_tbin):
        os.remove(old_tbin)
    bad = verify(pack, scene_db.TBIN, girls, src, keys)
    print("wrote", OUT, "- problems", bad)
    return bad


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
