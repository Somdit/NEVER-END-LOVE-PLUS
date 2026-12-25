# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""LovePlus EVERY's client data (the player's own XAPK, 2.0.0), read in place."""
import io
import struct
import zipfile

import numpy as np

import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
XAPK = os.environ.get('LPE_XAPK') or os.path.join(local_paths.WORK, 'apk',
                                               'jp.konami.loveplusevery.apk')
KEY = np.frombuffer(b'20160915xx', np.uint8)


class Window(io.RawIOBase):
    """a stored member of a zip as a file of its own."""

    def __init__(self, f, start, size):
        self.f, self.start, self.size, self.pos = f, start, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = max(0, min(n, self.size - self.pos))
        self.f.seek(self.start + self.pos)
        b = self.f.read(n)
        self.pos += len(b)
        return b

    def readinto(self, b):
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)


def _member(f, info):
    f.seek(info.header_offset)
    h = f.read(30)
    nlen, xlen = struct.unpack_from('<HH', h, 26)
    return Window(f, info.header_offset + 30 + nlen + xlen, info.compress_size)


def obbs():
    """{'main': ZipFile, 'patch': ZipFile}."""
    z = zipfile.ZipFile(open(XAPK, 'rb'))
    out = {}
    for i in z.infolist():
        if i.filename.endswith('.obb'):
            out['main' if '/main.' in i.filename else 'patch'] = zipfile.ZipFile(_member(open(XAPK, 'rb'), i))
    return out


def xor(b):
    a = np.frombuffer(b, np.uint8)
    return (a ^ np.resize(KEY, a.size)).tobytes()


def script_bytes(textasset):
    s = textasset.m_Script
    return s.encode('utf-8', 'surrogateescape') if isinstance(s, str) else bytes(s)
