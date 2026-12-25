# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Shared helpers for the LovePlus Arcade Colorful Clip tools."""
import os

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
ARC = local_paths.ARCADE
DATA = os.path.join(ARC, "data")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.path.join(local_paths.WORK, "arcade")


def out(*parts):
    p = os.path.join(WORK, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def lz77_decompress(src, limit=None):
    """Konami LZ77 (the one used by IFS 'raw' data, eAmusement, photo .bin)."""
    dst = bytearray()
    i = 0
    n = len(src)
    while i < n:
        flags = src[i]
        i += 1
        for bit in range(8):
            if i >= n:
                break
            if flags & (1 << bit):
                dst.append(src[i])
                i += 1
            else:
                if i + 1 >= n:
                    return bytes(dst)
                b0, b1 = src[i], src[i + 1]
                i += 2
                dist = (b0 << 4) | (b1 >> 4)
                length = (b1 & 15) + 3
                if dist == 0:
                    return bytes(dst)
                pos = len(dst) - dist
                for k in range(length):
                    p = pos + k
                    dst.append(dst[p] if p >= 0 else 0)
            if limit and len(dst) >= limit:
                return bytes(dst[:limit])
    return bytes(dst)
