# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""ui/boot.pak."""
import os
import struct
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "..", "..", "tools"))
import tool_dirs
import local_paths

ART = os.path.join(HERE, "..", "..", "data", "boot")
WP = local_paths.WP
SCREENS = (("top.png", 400), ("bottom.png", 320))
FMT_MASK, FMT_565 = 1, 2
STRIPS = (130, 72)
FRAMES = 97
PARTS = 5
PART_W, PART_H = 256, 255
ACROSS = 10
GAP = 3
RUNS_END = 0xffff


def rgb565(a):
    a = a.astype(np.uint32)
    r, g, b = ((a[..., k] * m + 127) // 255 for k, m in enumerate((31, 63, 31)))
    return (r << 11 | g << 5 | b).astype("<u2")


def screen(name, height):
    a = np.asarray(Image.open(os.path.join(ART, name)).convert("RGB"))
    assert a.shape == (height, 240, 3), (name, a.shape)
    return rgb565(a).tobytes()


def movement():
    """logo.png -> the parts' bytes."""
    sheet = rgb565(np.asarray(Image.open(os.path.join(ART, "logo.png")).convert("RGB")))
    h = sum(STRIPS)
    assert sheet.shape[1] == ACROSS * 240 and sheet.shape[0] >= -(-FRAMES // ACROSS) * h, sheet.shape
    shown = [np.full(n * 240, 0xffff, "<u2") for n in STRIPS]
    parts, words = [], []
    for f in range(FRAMES):
        cell = sheet[f // ACROSS * h:(f // ACROSS + 1) * h, f % ACROSS * 240:(f % ACROSS + 1) * 240]
        picture = []
        for old, new in zip(shown, (cell[:STRIPS[0]].ravel(), cell[STRIPS[0]:].ravel())):
            changed = np.nonzero(old != new)[0]
            runs = np.split(changed, np.nonzero(np.diff(changed) > GAP)[0] + 1) if len(changed) else []
            picture.append(len(runs))
            for r in runs:
                first, n = int(r[0]), int(r[-1] - r[0] + 1)
                picture += [first, n] + new[first:first + n].tolist()
            old[:] = new
        if len(words) + len(picture) + 1 > PART_W * PART_H // 2:
            parts.append(words)
            words = []
        words += picture
    parts.append(words)
    assert len(parts) == PARTS, "the logo takes %d parts" % len(parts)
    size = PART_W * PART_H // 2
    return [np.array(p + [RUNS_END] * (size - len(p)), "<u2").tobytes() for p in parts]


def main():
    sprites = [(240, height, FMT_565, screen(name, height)) for name, height in SCREENS]
    sprites += [(PART_W, PART_H, FMT_MASK, p) for p in movement()]
    head, data = b"", b""
    first = 24 + 16 * len(sprites)
    for w, h, fmt, pixels in sprites:
        head += struct.pack("<HHhhIB3x", w, h, 0, 0, first + len(data), fmt)
        data += pixels
    out = os.path.join(WP, "ui", "boot.pak")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(struct.pack("<4sHHHHIII", b"CMPK", 1, len(sprites), 0, 0, 24, first, len(data)) + head + data)
    print("wrote %s (%d bytes)" % (out, first + len(data)))


if __name__ == "__main__":
    main()
