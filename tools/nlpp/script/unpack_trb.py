# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Decode a New Love Plus+ STRI text resource (romfs:/SystemData/TextResource/ textresource_jpn.trb, also record 5373 of img.bin) to a UTF-8 TSV."""
import os
import struct
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
DEFAULT_IN = os.path.join(local_paths.WORK, "nlpp", "romfs", "SystemData", "TextResource", "textresource_jpn.trb")
DEFAULT_OUT = os.path.join(local_paths.WORK, "nlpp", "text", "textresource_jpn.tsv")


def decode_stri(b):
    assert b[:4] == b"STRI", "not a STRI file"
    tsz = struct.unpack_from("<I", b, 4)[0]
    ents = [struct.unpack_from("<IHH", b, 8 + i * 8) for i in range(tsz // 8)]
    chunks = {}
    o = 8 + tsz
    while o + 8 <= len(b):
        tag, sz = b[o:o + 4], struct.unpack_from("<I", b, o + 4)[0]
        chunks[tag] = b[o + 8:o + 8 + sz]
        o += 8 + sz
    cdei, cdeb, strb = chunks[b"CDEI"], chunks[b"CDEB"], chunks[b"STRB"]
    codes = []
    for i in range(len(cdei) // 2):
        p = struct.unpack_from("<H", cdei, i * 2)[0]
        e = cdeb.find(b"\0", p)
        codes.append(cdeb[p:e if e >= 0 else len(cdeb)].decode("utf-8", "replace"))
    out = []
    for off, ln, fl in ents:
        s, i = [], off
        while i < len(strb):
            c = strb[i]
            i += 1
            if c & 0x80:
                c = ((c & 0x7F) << 8) | strb[i]
                i += 1
            if c == 0:
                break
            s.append(codes[c] if c < len(codes) else "<%x>" % c)
        out.append((ln, fl, "".join(s)))
    return out


def main(argv):
    src = argv[1] if len(argv) > 1 else DEFAULT_IN
    dst = argv[2] if len(argv) > 2 else DEFAULT_OUT
    rows = decode_stri(open(src, "rb").read())
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        f.write("index\tflag\ttext\n")
        for i, (ln, fl, s) in enumerate(rows):
            f.write("%d\t%d\t%s\n" % (i, fl, s.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")))
    print("%d strings -> %s" % (len(rows), dst))


if __name__ == "__main__":
    main(sys.argv)
