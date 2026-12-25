# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Side-by-side comparison of a rendered UI frame against a reference frame."""
import sys

import numpy as np
from PIL import Image


def compare(ours, ref, prefix, crop=None, scale=1):
    a = Image.open(ours).convert("RGB")
    b = Image.open(ref).convert("RGB")
    if a.size != b.size:
        raise SystemExit("size mismatch: %s vs %s" % (a.size, b.size))
    if crop:
        a, b = a.crop(crop), b.crop(crop)
    if scale != 1:
        a = a.resize((a.width * scale, a.height * scale), Image.NEAREST)
        b = b.resize((b.width * scale, b.height * scale), Image.NEAREST)
    side = Image.new("RGB", (a.width * 2 + 8, a.height), (40, 40, 48))
    side.paste(b, (0, 0))
    side.paste(a, (a.width + 8, 0))
    side.save(prefix + "_side.png")
    Image.blend(a, b, 0.5).save(prefix + "_blend.png")
    x = np.asarray(a, dtype=np.int32)
    y = np.asarray(b, dtype=np.int32)
    d = np.clip(np.abs(x - y) * 4, 0, 255).astype(np.uint8)
    Image.fromarray(d, "RGB").save(prefix + "_diff.png")
    m = np.abs(x - y).mean(axis=(0, 1))
    print("%s: mean |diff| R %.1f G %.1f B %.1f" % (prefix, m[0], m[1], m[2]))
    return m


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return
    crop = None
    scale = 1
    if "--crop" in argv:
        crop = tuple(int(v) for v in argv[argv.index("--crop") + 1].split(","))
    if "--scale" in argv:
        scale = int(argv[argv.index("--scale") + 1])
    compare(argv[0], argv[1], argv[2], crop, scale)


if __name__ == "__main__":
    main(sys.argv[1:])
