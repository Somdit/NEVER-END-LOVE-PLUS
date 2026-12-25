# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Nintendo 3DS containers of the game, read in place."""
import os
import struct

MEDIA = 0x200
NO_CRYPTO = 0x04
EXEFS_NAMES = (b".code", b"banner", b"icon", b"logo")


class FormatError(Exception):
    pass


class Encrypted(FormatError):
    pass


class Window:
    """a part of a file as a file of its own (read only)."""

    def __init__(self, f, start, size):
        self.f, self.start, self.size = f, start, size

    def read_at(self, off, n):
        if off < 0 or off + n > self.size:
            raise FormatError("read past the end of a region (%#x + %#x > %#x)" % (off, n, self.size))
        self.f.seek(self.start + off)
        data = self.f.read(n)
        if len(data) != n:
            raise FormatError("file is shorter than its header says")
        return data

    def sub(self, off, size):
        if off < 0 or off + size > self.size:
            raise FormatError("region past the end of its container")
        return Window(self.f, self.start + off, size)


class Ncch:
    def __init__(self, win):
        self.win = win
        h = win.read_at(0, 0x200)
        if h[0x100:0x104] != b"NCCH":
            raise FormatError("not an NCCH (no NCCH magic)")
        self.program_id = struct.unpack_from("<Q", h, 0x118)[0]
        self.product_code = h[0x150:0x160].split(b"\0")[0].decode("ascii", "replace")
        self.flags = h[0x188:0x190]
        self.unit = MEDIA << self.flags[6]
        self.exheader_size = struct.unpack_from("<I", h, 0x180)[0]
        exefs_off, exefs_size = struct.unpack_from("<II", h, 0x1A0)
        romfs_off, romfs_size = struct.unpack_from("<II", h, 0x1B0)
        self.exefs = (exefs_off * self.unit, exefs_size * self.unit)
        self.romfs = (romfs_off * self.unit, romfs_size * self.unit)
        self._exefs_files = None

    @property
    def title_id(self):
        return "%016X" % self.program_id

    def check_decrypted(self):
        """raise Encrypted unless the content reads as plain data."""
        if self.flags[7] & NO_CRYPTO:
            return
        if self.exefs[1] and self._plain_exefs():
            return
        raise Encrypted("the game data is encrypted (NCCH crypto method %d); use a decrypted dump"
                        % self.flags[3])

    def _plain_exefs(self):
        h = self.win.read_at(self.exefs[0], 0x200)
        names = [h[16 * i:16 * i + 8].rstrip(b"\0") for i in range(10)]
        return names[0] in EXEFS_NAMES and all(n == b"" or n.isascii() for n in names)

    def compressed_code(self):
        """the exheader's CompressExefsCode flag."""
        if self.exheader_size < 0x0E:
            raise FormatError("NCCH has no exheader")
        return bool(self.win.read_at(0x200 + 0x0D, 1)[0] & 1)

    def exefs_files(self):
        """{name: (offset in the NCCH, size)}."""
        if self._exefs_files is None:
            if not self.exefs[1]:
                raise FormatError("NCCH has no ExeFS")
            h = self.win.read_at(self.exefs[0], 0x200)
            out = {}
            for i in range(10):
                name, off, size = struct.unpack_from("<8sII", h, 16 * i)
                name = name.rstrip(b"\0").decode("ascii", "replace")
                if name and size:
                    out[name] = (self.exefs[0] + 0x200 + off, size)
            self._exefs_files = out
        return self._exefs_files

    def code(self):
        """the program code as the game runs it (.code, decompressed when the exheader says so)."""
        files = self.exefs_files()
        if ".code" not in files:
            raise FormatError("ExeFS has no .code")
        off, size = files[".code"]
        data = self.win.read_at(off, size)
        return decompress_code(data) if self.compressed_code() else data

    def romfs_level3(self):
        """the RomFS level 3 (the file system itself) as a Window."""
        off, size = self.romfs
        if not size:
            raise FormatError("NCCH has no RomFS")
        h = self.win.read_at(off, 0x60)
        if h[:4] != b"IVFC":
            raise Encrypted("the RomFS has no IVFC header (encrypted or damaged)")
        master_size = struct.unpack_from("<I", h, 0x08)[0]
        l3_size, l3_bs = struct.unpack_from("<QI", h, 0x44)
        block = 1 << l3_bs
        l3_off = (0x60 + master_size + block - 1) // block * block
        return self.win.sub(off + l3_off, l3_size)


def romfs_files(l3):
    """[(path with '/', data offset in l3, size)] of a RomFS level 3, in table order."""
    h = l3.read_at(0, 0x28)
    hlen, _, _, dmeta_off, dmeta_len, _, _, fmeta_off, fmeta_len, data_off = struct.unpack_from("<10I", h, 0)
    if hlen != 0x28:
        raise FormatError("RomFS level 3 header length %#x, expected 0x28" % hlen)
    dmeta = l3.read_at(dmeta_off, dmeta_len)
    fmeta = l3.read_at(fmeta_off, fmeta_len)
    none = 0xFFFFFFFF
    out = []

    def name_at(table, off, base):
        n = struct.unpack_from("<I", table, off + base)[0]
        return table[off + base + 4:off + base + 4 + n].decode("utf-16-le")

    def walk(doff, prefix, depth):
        if depth > 64:
            raise FormatError("RomFS directories nest too deep")
        _, _, child, first_file = struct.unpack_from("<4I", dmeta, doff)
        f = first_file
        while f != none:
            _, sibling, data, size = struct.unpack_from("<IIQQ", fmeta, f)
            out.append((prefix + name_at(fmeta, f, 0x1C), data_off + data, size))
            f = sibling
        c = child
        while c != none:
            walk(c, prefix + name_at(dmeta, c, 0x14) + "/", depth + 1)
            c = struct.unpack_from("<I", dmeta, c + 4)[0]
    walk(0, "", 0)
    return out


def decompress_code(data):
    """the 3DS ExeFS .code compression (LZ77 run backwards from the end of the file)."""
    if len(data) < 8:
        raise FormatError(".code is too short")
    top_bottom, extra = struct.unpack_from("<II", data, len(data) - 8)
    out_size = len(data) + extra
    out = bytearray(out_size)
    out[:len(data)] = data
    index = len(data) - (top_bottom >> 24)
    stop = len(data) - (top_bottom & 0xFFFFFF)
    if not 0 <= stop <= index <= len(data):
        raise FormatError(".code compression footer is out of range")
    pos = out_size
    src = data
    while index > stop:
        index -= 1
        control = src[index]
        for _ in range(8):
            if index <= stop:
                break
            if control & 0x80:
                if index < 2:
                    raise FormatError(".code compression runs past its start")
                index -= 2
                pair = src[index] | (src[index + 1] << 8)
                length = ((pair >> 12) & 0xF) + 3
                back = (pair & 0x0FFF) + 2
                if pos < length or pos + back >= out_size:
                    raise FormatError(".code compression is out of bounds")
                if back + 1 >= length:
                    s = pos + back + 1 - length
                    out[pos - length:pos] = out[s:s + length]
                    pos -= length
                else:
                    for _ in range(length):
                        out[pos - 1] = out[pos + back]
                        pos -= 1
            else:
                if pos < 1:
                    raise FormatError(".code compression is out of bounds")
                index -= 1
                pos -= 1
                out[pos] = src[index]
            control = (control << 1) & 0xFF
    return bytes(out)


def _ncsd_program(win):
    h = win.read_at(0, 0x200)
    unit = MEDIA << h[0x188 + 6]
    off, size = struct.unpack_from("<II", h, 0x120)
    if not size:
        raise FormatError("NCSD has no program partition")
    return win.sub(off * unit, size * unit)


def _cia_program(win):
    h = win.read_at(0, 0x20)
    hsize, _, _, cert, ticket, tmd, _, content = struct.unpack("<IHHIIIIQ", h)

    def align(x):
        return (x + 63) // 64 * 64
    tmd_off = align(hsize) + align(cert) + align(ticket)
    content_off = tmd_off + align(tmd)
    t = win.read_at(tmd_off, tmd)
    sig_type = struct.unpack_from(">I", t, 0)[0]
    sig = {0x10000: 0x200 + 0x3C, 0x10001: 0x100 + 0x3C, 0x10002: 0x3C + 0x40,
           0x10003: 0x200 + 0x3C, 0x10004: 0x100 + 0x3C, 0x10005: 0x3C + 0x40}.get(sig_type)
    if sig is None:
        raise FormatError("CIA TMD has an unknown signature type %#x" % sig_type)
    head = 4 + sig
    count = struct.unpack_from(">H", t, head + 0x9E)[0]
    chunks = head + 0xC4 + 0x900
    if count < 1 or chunks + 0x30 > len(t):
        raise FormatError("CIA TMD lists no content")
    _, index, ctype, size = struct.unpack_from(">IHHQ", t, chunks)
    if index != 0:
        raise FormatError("CIA's first content is not content 0")
    if ctype & 1:
        raise Encrypted("the CIA's content is encrypted with its title key; use a decrypted CIA")
    if content_off + size > win.size:
        raise FormatError("CIA is shorter than its contents")
    return win.sub(content_off, size)


def kind_of(path):
    """'ncsd', 'ncch' or 'cia' by the file's header."""
    with open(path, "rb") as f:
        h = f.read(0x200)
    if len(h) >= 0x104 and h[0x100:0x104] == b"NCSD":
        return "ncsd"
    if len(h) >= 0x104 and h[0x100:0x104] == b"NCCH":
        return "ncch"
    if len(h) >= 0x20 and struct.unpack_from("<I", h, 0)[0] == 0x2020:
        return "cia"
    raise FormatError("not a 3DS game file")


def open_program(path):
    """(open file, Ncch of the program content) of a .3ds / .cci / .cxi / .cia."""
    kind = kind_of(path)
    f = open(path, "rb")
    try:
        win = Window(f, 0, os.path.getsize(path))
        if kind == "ncsd":
            win = _ncsd_program(win)
        elif kind == "cia":
            win = _cia_program(win)
        return f, Ncch(win)
    except Exception:
        f.close()
        raise
