# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Rebuild New Love Plus+ romfs:/img.bin with replaced or added records."""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unpack_img

DEFAULT_IMG = unpack_img.DEFAULT_IMG
SECTOR = 0x800
DIR_FLAG = 0x08000000


def align(x, a):
    return (x + a - 1) // a * a


class Entry:
    def __init__(self, tag, name, data, memflags=0, compress=False, zdata=None):
        self.tag = tag if isinstance(tag, bytes) else tag.encode('ascii')
        self.tag = (self.tag + b'    ')[:4]
        self.name = name
        self.data = data
        self.memflags = memflags
        self.compress = compress
        self.zdata = zdata
        self.layout = None


class Pack:
    def __init__(self, kind, entries, strtab=None, version=10):
        self.kind = kind
        self.entries = entries
        self.strtab = strtab
        self.version = version


def read_pack(img, rec):
    """PACK of record `rec` -> Pack (entries keep their zlib streams)."""
    p = img.pack_header(rec)
    out = []
    for e in p['entries']:
        if e['flags'] & 1:
            z = img.read(p['off'] + e['stored_off'], e['stored_size'])
            data = zlib.decompress(z)
            ent = Entry(e['tag'], e['name'], data, e['memflags'], True, z)
        else:
            data = img.read(p['off'] + e['raw_off'], e['raw_size']) if e['raw_size'] else b''
            ent = Entry(e['tag'], e['name'], data, e['memflags'], False)
        ent.layout = (e['raw_off'], e['stored_off'], e['raw_size'], e['stored_size'], e['flags'])
        out.append(ent)
    return Pack(p['kind'], out, p['strtab'], p['version'])


INLINE_TAGS = (b'MDL ', b'TEXI', b'YAML')


def build_pack(pack):
    """Pack -> (bytes, unpackedTotal, dataStart, recordFlags)."""
    n = len(pack.entries)
    ents = pack.entries
    if pack.strtab is not None:
        strtab = bytes(pack.strtab).rstrip(b'\0') + b'\0'
        if not strtab.startswith(b'\0'):
            strtab = b'\0' + strtab
    else:
        strtab = b'\0'
    name_off = []
    for e in ents:
        key = e.name.encode('utf-8') + b'\0'
        i = strtab.find(b'\0' + key)
        if i < 0:
            i = len(strtab) - 1
            strtab = strtab + key
        name_off.append(i + 1)
    strtab = strtab + b'\0' * (align(len(strtab), 16) - len(strtab))
    str_off = 0x20 + 32 * n
    names_at = str_off + len(strtab)
    pos = align(names_at + 4 * n, 16)
    fields = [(0, 0, 0, 0, 0)] * n
    for i, e in enumerate(ents):
        if e.data and e.tag in INLINE_TAGS:
            fields[i] = (len(e.data), pos, 0, 0, 0)
            pos = align(pos + len(e.data), 16)
    data_start = pos
    rpos = data_start
    zs = {}
    first = {}
    dup = {}
    for i, e in enumerate(ents):
        if e.data and e.tag not in INLINE_TAGS:
            k = (e.compress, e.memflags, e.data)
            if k in first:
                dup[i] = first[k]
            else:
                first[k] = i

    def ordered(idx):
        if all(ents[i].layout is not None for i in idx):
            return sorted(idx, key=lambda i: ents[i].layout[0])
        return idx
    for i in ordered([i for i, e in enumerate(ents) if e.data and e.tag not in INLINE_TAGS
                      and not e.compress and i not in dup]):
        e = ents[i]
        rpos = align(rpos, 0x80 if e.memflags >> 31 else 0x10)
        fields[i] = (len(e.data), rpos, len(e.data), rpos, 0)
        rpos += len(e.data)
    spos = rpos
    pads = []
    zent = ordered([i for i, e in enumerate(ents) if e.data and e.tag not in INLINE_TAGS
                    and e.compress and i not in dup])
    for i in zent:
        e = ents[i]
        z = e.zdata if e.zdata is not None else zlib.compress(e.data)
        zs[i] = z
        r16 = align(rpos, 16)
        rpos = align(rpos, 0x80 if e.memflags >> 31 else 0x10)
        if rpos > r16:
            spos = align(spos, 16)
            pad = zlib.compress(bytes(rpos - r16))
            pads.append((spos, pad))
            spos += len(pad)
        spos = align(spos, 16)
        fields[i] = (len(e.data), rpos, len(z), spos, 1)
        rpos += len(e.data)
        spos += len(z)
    for i, j in dup.items():
        fields[i] = fields[j]
        if j in zs:
            zs[i] = zs[j]
    raw_total = align(rpos, 16)
    stored_total = align(spos, 16)
    out = bytearray(stored_total)
    for so, pad in pads:
        out[so:so + len(pad)] = pad
    idx_yaml = next((i + 1 for i, e in enumerate(ents) if e.name == 'index.yaml'), 0)
    struct.pack_into('<4sBBH6I', out, 0, b'PACK', pack.version, pack.kind, n, names_at, str_off,
                     data_start, raw_total, stored_total, idx_yaml)
    for i, e in enumerate(ents):
        rs, ro, ss, so, fl = fields[i]
        struct.pack_into('<4s7I', out, 0x20 + 32 * i, e.tag, 0, rs, ro, e.memflags, fl, ss, so)
    out[str_off:str_off + len(strtab)] = strtab
    struct.pack_into('<%dI' % n, out, names_at, *name_off)
    for i, e in enumerate(ents):
        rs, ro, ss, so, fl = fields[i]
        if fl & 1:
            out[so:so + ss] = zs[i]
        elif rs:
            out[ro:ro + rs] = e.data
    flags = (pack.kind << 24) | (0x00800000 if any(e.memflags >> 31 for e in ents) else 0)
    return bytes(out), raw_total, data_start, flags


def pack_from_dir(path, kind=None):
    """folder -> Pack."""
    lst = os.path.join(path, 'entries.txt')
    rows = []
    if os.path.exists(lst):
        for line in open(lst, encoding='utf-8'):
            p = line.split()
            if p and not p[0].startswith('#'):
                rows.append(p)
    else:
        rows = [[f] for f in sorted(os.listdir(path)) if f != 'entries.txt']
    ents = []
    for r in rows:
        name = r[0]
        tag = r[1] if len(r) > 1 else os.path.splitext(name)[1][1:].upper()[:4]
        memflags = int(r[2], 16) if len(r) > 2 else 0
        z = len(r) > 3 and r[3] == 'z'
        ents.append(Entry(tag.replace('_', ' '), name, open(os.path.join(path, name), 'rb').read(), memflags, z))
    if kind is None:
        kind = 0x30 if any(e.compress for e in ents) else 0x20
    return Pack(kind, ents)


class Layout:

    def __init__(self, src, head, first_data, shift, src_size, blobs, end, placed):
        self.src, self.head, self.first_data, self.shift = src, head, first_data, shift
        self.src_size, self.blobs, self.end, self.placed = src_size, blobs, end, placed


def write_img(src, dst, replace=None, add=None, log=print):
    """replace: {record: pack bytes (or (bytes, rawTotal, dataStart, flags))}."""
    layout = plan_img(src, replace, add, log)
    write_layout(layout, dst)
    return layout.placed


def write_layout(layout, dst, present=None):
    """write `layout` to dst."""
    import hashlib
    written = []
    if present is None:
        with open(layout.src, 'rb') as f, open(dst, 'wb') as o:
            o.write(layout.head)
            f.seek(layout.first_data)
            left = layout.src_size - layout.first_data
            while left > 0:
                chunk = f.read(min(left, 1 << 24))
                o.write(chunk)
                left -= len(chunk)
            for off, rec, data in layout.blobs:
                o.seek(off)
                o.write(data)
                written.append(rec)
            o.truncate(layout.end)
        return written
    with open(dst, 'r+b') as o:
        o.write(layout.head)
        for off, rec, data in layout.blobs:
            if present.get(off) == (rec, hashlib.sha1(data).hexdigest(), len(data)):
                continue
            o.seek(off)
            o.write(data + bytes(align(len(data), SECTOR) - len(data)))
            written.append(rec)
        o.truncate(layout.end)
    return written


def plan_img(src, replace=None, add=None, log=print):
    """the Layout write_img(src, dst, replace, add) writes."""
    replace = dict(replace or {})
    add = list(add or [])
    img = unpack_img.Img(src)
    hdr = list(img.hdr)
    nrec = hdr[4]
    extra = sorted(r for r in replace if r >= nrec)
    if extra:
        if add or extra != list(range(nrec, nrec + len(extra))):
            raise ValueError('new records %s must follow the last record %d' % (extra, nrec - 1))
        add = [replace.pop(r) for r in extra]
    records = [list(r) for r in img.records]
    sectors = dict(img.sector)
    img.f.seek(0, 2)
    src_size = img.f.tell()
    img.f.seek(0)
    orig_head = img.f.read(0x800)
    img.f.close()

    def norm(v):
        if isinstance(v, tuple):
            return v
        if v[:4] == b'PACK':
            kind = v[5]
            data_start, raw_total = struct.unpack_from('<2I', v, 0x10)
            n = struct.unpack_from('<H', v, 6)[0]
            mem = [struct.unpack_from('<I', v, 0x20 + 32 * i + 16)[0] for i in range(n)]
            flags = (kind << 24) | (0x00800000 if any(m >> 31 for m in mem) else 0)
            return (v, raw_total, data_start, flags)
        raise ValueError('not a PACK')

    new_records = []
    for v in add:
        new_records.append(norm(v))
    total_rec = nrec + len(new_records)
    rec_bytes = total_rec * 20
    count = len(sectors) + len(new_records)
    index_end = 0x800 + rec_bytes + 12 + count * 8
    first_data = (min(sectors.values()) + 1) * SECTOR
    shift = 0
    if index_end > first_data:
        shift = (align(index_end, SECTOR) - first_data) // SECTOR
        log('record table grows past the first data sector: moving all data by %d sector(s)' % shift)
    end = align(src_size, SECTOR) + shift * SECTOR
    placed = {}
    blobs = []
    for rec, v in sorted(replace.items()):
        data, raw_total, data_start, flags = norm(v)
        records[rec][2], records[rec][3], records[rec][4] = raw_total, data_start, flags
        records[rec][0] = b'PAK '
        sec = end // SECTOR - 1
        sectors[rec] = sec - shift
        placed[rec] = (sec, len(data))
        blobs.append((end, rec, data))
        end = align(end + len(data), SECTOR)
    for k, (data, raw_total, data_start, flags) in enumerate(new_records):
        rec = nrec + k
        records.append([b'PAK ', 0, raw_total, data_start, flags])
        sec = end // SECTOR - 1
        sectors[rec] = sec - shift
        placed[rec] = (sec, len(data))
        blobs.append((end, rec, data))
        end = align(end + len(data), SECTOR)
    hdr[4], hdr[5] = total_rec, rec_bytes
    hdr[9] = rec_bytes + 12 + count * 8
    hdr[1] = (first_data + shift * SECTOR) // SECTOR - 1
    if hdr[1] * SECTOR < hdr[9]:
        raise ValueError('record table (%d bytes) does not fit in %d sectors' % (hdr[9], hdr[1]))
    head = bytearray(first_data + shift * SECTOR)
    struct.pack_into('<10I', head, 0, *hdr)
    head[0x28:0x800] = orig_head[0x28:0x800]
    for i, r in enumerate(records):
        struct.pack_into('<4s4I', head, 0x800 + 20 * i, r[0], r[1], r[2], r[3], r[4])
    pairs = sorted(sectors.items())
    struct.pack_into('<3I', head, 0x800 + rec_bytes, 0, count, rec_bytes + 12)
    for k, (rec, sec) in enumerate(pairs):
        struct.pack_into('<2I', head, 0x800 + rec_bytes + 12 + 8 * k, rec, sec + shift)
    return Layout(src, bytes(head), first_data, shift, src_size, blobs, end, placed)


def fix_header(path, log=print):
    """set hdr[1] of an img.bin written before write_img kept it (record table grown past its stock 79 sectors) in place -> the new value, or None if the table does not fit."""
    img = unpack_img.Img(path)
    want = min(img.sector.values())
    old, table = img.hdr[1], img.hdr[9]
    img.f.close()
    if want * SECTOR < table:
        log('%s: table %d bytes does not fit in front of the data (%d sectors)' % (path, table, want))
        return None
    if old != want:
        with open(path, 'r+b') as f:
            f.seek(4)
            f.write(struct.pack('<I', want))
    log('%s: hdr[1] %d -> %d sectors (table + index %d bytes)' % (path, old, want, table))
    return want


def cmd_check_packs(first=0, last=None):
    img = unpack_img.Img(DEFAULT_IMG)
    same = diff = 0
    bad = []
    last = len(img.records) - 1 if last is None else last
    for rec in range(first, last + 1):
        r = img.records[rec]
        if r[0] != b'PAK ' or img.offset(rec) is None:
            continue
        p = img.pack_header(rec)
        orig = img.read(p['off'], p['stored_total'])
        pk = read_pack(img, rec)
        built, raw_total, data_start, flags = build_pack(pk)
        if built == orig and raw_total == r[2] and data_start == r[3] and flags == r[4]:
            same += 1
        else:
            diff += 1
            if len(bad) < 12:
                n = next((i for i in range(min(len(built), len(orig))) if built[i] != orig[i]), None)
                bad.append((rec, pk.kind, len(pk.entries), len(orig), len(built), hex(n) if n is not None else None,
                            hex(raw_total), hex(r[2]), hex(data_start), hex(r[3])))
    print('rule-based rebuild identical: %d / %d packs' % (same, same + diff))
    for b in bad:
        print('  differs: rec %d kind %#x n=%d len %d -> %d first diff %s raw %s/%s dataStart %s/%s' % b)


def cmd_verify(new, src, changed, compare=None, listed=None):
    """every record of `new` outside `changed` against `src`: its table entry and, for the records in `compare` (default all), every entry's data."""
    a = unpack_img.Img(src)
    b = unpack_img.Img(new)
    nrec = len(a.records)
    print('records: %d -> %d' % (nrec, len(b.records)))
    same = differ = 0
    shifts = set()
    for rec in range(nrec):
        if rec in changed:
            continue
        ra, rb = a.records[rec], b.records[rec]
        if tuple(ra) != tuple(rb) or (a.offset(rec) is None) != (b.offset(rec) is None):
            print('record header differs', rec, ra, rb)
            differ += 1
            continue
        if a.offset(rec) is None:
            continue
        shifts.add(b.sector[rec] - a.sector[rec])
        if compare is not None and rec not in compare:
            continue
        if ra[0] != b'PAK ':
            if a.raw_record(rec) == b.raw_record(rec):
                same += 1
            else:
                print('raw record differs', rec)
                differ += 1
            continue
        pa, pb = a.pack_header(rec), b.pack_header(rec)
        for ea, eb in zip(pa['entries'], pb['entries']):
            if ea != eb:
                print('entry header differs', rec, ea['name'])
                differ += 1
                continue
            if ea['raw_size'] == 0 and ea['stored_size'] == 0:
                continue
            if a.entry_data(pa, ea) == b.entry_data(pb, eb):
                same += 1
            else:
                print('entry data differs', rec, ea['name'])
                differ += 1
    print('untouched entries identical: %d, different: %d%s' % (
        same, differ, '' if compare is None else ' (data compared for %d records)' % len(compare)))
    if len(shifts) > 1:
        print('untouched records moved by different numbers of sectors: %s' % sorted(shifts))
        differ += 1
    for rec in sorted(changed if listed is None else listed):
        if rec < len(b.records) and b.offset(rec) is not None and b.records[rec][0] == b'PAK ':
            p = b.pack_header(rec)
            print('changed record %d: %d entries %s' % (rec, p['count'], [e['name'] for e in p['entries']]))
            for e in p['entries']:
                d = b.entry_data(p, e)
                assert len(d) == e['raw_size']
    return differ == 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return
    cmd = argv[1]
    args = argv[2:]

    def opt(name, default=None, many=False):
        vals = []
        for i, x in enumerate(args):
            if x == name and i + 1 < len(args):
                vals.append(args[i + 1])
            elif x.startswith(name + '='):
                vals.append(x[len(name) + 1:])
        if many:
            return vals
        return vals[-1] if vals else default

    if cmd == 'check-packs':
        nums = [int(x) for x in args if x.isdigit()]
        cmd_check_packs(*nums)
    elif cmd == 'build':
        out = args[0]
        src = opt('--src', DEFAULT_IMG)
        rep = {}
        for spec in opt('--replace', many=True):
            rec, path = spec.split('=', 1)
            rep[int(rec)] = build_pack(pack_from_dir(path))[0] if os.path.isdir(path) else open(path, 'rb').read()
        add = []
        for path in opt('--add', many=True):
            add.append(build_pack(pack_from_dir(path))[0] if os.path.isdir(path) else open(path, 'rb').read())
        placed = write_img(src, out, rep, add)
        for rec, (sec, size) in sorted(placed.items()):
            print('record %d -> sector %d (%#x), %d bytes' % (rec, sec, (sec + 1) * SECTOR, size))
    elif cmd == 'fix-header':
        sys.exit(0 if fix_header(args[0]) is not None else 1)
    elif cmd == 'verify':
        new = args[0]
        src = opt('--src', DEFAULT_IMG)
        changed = {int(x) for x in (opt('--changed', '') or '').split(',') if x}
        ok = cmd_verify(new, src, changed)
        sys.exit(0 if ok else 1)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
