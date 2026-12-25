# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The weekly school challenge's marked 予定入力 icons."""
import os
import re
import struct
import sys
import zlib

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import every_school as es
from bclim import darc_files
import etc1p

WP = local_paths.WP
IMG = os.path.join(local_paths.WORK, "nlpp", "img", "d00")
ARCS = [(os.path.join(IMG, "05256_Schedule", "Schedule.arc"), 5256 << 16 | 1),
        (os.path.join(IMG, "04182_CmdJudge", "CmdJudge.arc"), 4182 << 16 | 1)]
CODE_BIN = local_paths.CODE_BIN
CODE_BASE = 0x100000
ICON_OF_COMMAND = 0x7c4c2c
COMMANDS_IN_TABLE = 41
MAGIC, VERSION = 0x43494b57, 3
TEX_PX, TEX_BYTES = 64, 4096
SETS = [(48, 20), (64, 27)]
FMT_ETC1A4 = 11
FRAMES_OF_ICON = {14: 13}
FRAME = re.compile(r"^Scd_Acticon_L_(\d\d)(?:_(\d\d))?\.bclim$")


def icon_table():
    b = open(CODE_BIN, "rb").read()
    o = ICON_OF_COMMAND - CODE_BASE
    return list(b[o:o + COMMANDS_IN_TABLE])


def arc_textures(path):
    """the arc's bytes and {(icon, frame or None): (offset, 4096 stock bytes)} of its Scd_Acticon textures."""
    arc = open(path, "rb").read()
    assert struct.unpack_from("<I", arc, 0xc)[0] == len(arc)
    out = {}
    for name, blob in darc_files(arc):
        m = FRAME.match(name)
        if not m:
            continue
        w, h, fmt, size = struct.unpack_from("<HHII", blob, len(blob) - 0x14 + 8)
        if fmt != FMT_ETC1A4 or size != TEX_BYTES:
            continue
        off = arc.index(blob)
        assert off % 8 == 0
        out[(int(m.group(1)), int(m.group(2)) if m.group(2) else None)] = (off, blob[:size])
    return arc, out


def decode(tex):
    """64 x 64 RGBA uint8 of an ETC1A4 texture (the GPU's tile order, as bclim.decode_etc)."""
    rgb = etc1p.decode(tex, TEX_PX, TEX_PX, alpha=True)
    words = np.frombuffer(tex, "<u8")[0::2]
    a = np.zeros((len(words), 16), np.uint8)
    for i in range(16):
        a[:, i] = ((words >> np.uint64(4 * i)) & np.uint64(15)).astype(np.uint8) * 17
    alpha = etc1p.image_of(a[..., None], TEX_PX, TEX_PX)[..., 0]
    return np.concatenate([rgb, alpha[..., None]], -1)


def block_offsets_under_mark(icon_px, mark_px):
    """byte offsets of the 4 x 4 blocks the mark touches (x, y >= icon_px - mark_px, inside the icon)."""
    lo = (icon_px - mark_px) // 4
    offs = []
    for ty in range(TEX_PX // 8):
        for tx in range(TEX_PX // 8):
            for k, (bx, by) in enumerate(((0, 0), (4, 0), (0, 4), (4, 4))):
                x, y = (tx * 8 + bx) // 4, (ty * 8 + by) // 4
                if lo <= x < icon_px // 4 and lo <= y < icon_px // 4:
                    offs.append(((ty * (TEX_PX // 8) + tx) * 4 + k) * 16)
    return offs


EDGE_GAIN = 1.3


def mark_pm(kind, size):
    """EVERY's command face at size px, premultiplied: one area (box) filter straight from command_face.face (130 px, float, no 8-bit step between), then the alpha edges steepened (EDGE_GAIN) with the colours kept in proportion."""
    import command_face as cf
    f = np.clip(cf.face(kind), 0, 1)
    out = np.zeros((size, size, 4))
    for c in range(4):
        im = Image.fromarray(f[..., c].astype(np.float32), "F")
        out[..., c] = np.asarray(im.resize((size, size), Image.BOX), np.float64)
    a = out[..., 3:4]
    a2 = np.clip((a - 0.5) * EDGE_GAIN + 0.5, 0, 1) * (a > 0)
    out[..., :3] = np.where(a > 0, out[..., :3] / np.maximum(a, 1e-6), 0) * a2
    out[..., 3:4] = a2
    return out


def marked(stock_rgba, kind, icon_px, mark_px):
    """the icon with the mark composited over its bottom-right corner, float."""
    t = stock_rgba[:icon_px, :icon_px].astype(np.float64) / 255
    m = mark_pm(kind, mark_px)
    o = icon_px - mark_px
    region = t[o:, o:].copy()
    region[..., :3] *= region[..., 3:4]
    region = m + region * (1 - m[..., 3:4])
    a = region[..., 3:4]
    region[..., :3] = np.where(a > 0, region[..., :3] / np.maximum(a, 1e-6), 0)
    t[o:, o:] = region
    return t


def encode_marked(stock, kind, icon_px, mark_px, offs):
    """(the marked texture's 4096 bytes, the float target): the blocks under the mark re-encoded, the rest stock."""
    dec = decode(stock)
    target = marked(dec, kind, icon_px, mark_px)
    full = dec.copy()
    t8 = np.round(np.clip(target, 0, 1) * 255).astype(np.uint8)
    clear = t8[..., 3] == 0
    t8[clear, :3] = dec[:icon_px, :icon_px][clear, :3]
    full[:icon_px, :icon_px] = t8
    full[..., 3] = np.clip(np.round(full[..., 3] / 17.0), 0, 15).astype(np.uint8) * 17
    new = etc1p.encode_a4(full, with_tex3ds=True)
    out = bytearray(stock)
    for off in offs:
        out[off:off + 16] = new[off:off + 16]
    return bytes(out), target


def build():
    table = icon_table()
    icons = {}
    for cmd, (name, kind, _) in sorted(es.COMMANDS.items()):
        if not kind:
            continue
        icon = table[cmd]
        if icon in icons:
            assert icons[icon][0] == kind, "icon %d shows two kinds" % icon
            continue
        icons[icon] = (kind, cmd)
    sets = [block_offsets_under_mark(px, mark) for px, mark in SETS]
    arcs, entries = [], []
    for a, (path, asset) in enumerate(ARCS):
        arc, tex = arc_textures(path)
        arcs.append((asset, arc))
        for (icon, frame), (off, stock) in sorted(tex.items(), key=lambda t: (t[0][0], -1 if t[0][1] is None else t[0][1])):
            if frame is None and a == 1:
                continue
            st = 0 if frame is None else 1
            if st == 1:
                icon = FRAMES_OF_ICON.get(icon, icon)
            if icon not in icons:
                continue
            kind, cmd = icons[icon]
            assert (st == 0) == (a == 0), (path, icon, frame)
            px, mark = SETS[st]
            repl, target = encode_marked(stock, kind, px, mark, sets[st])
            assert repl != stock, "icon %d frame %s: the mark changed nothing" % (icon, frame)
            entries.append(dict(arc=a, set=st, kind=kind, icon=icon, frame=0xff if frame is None else frame, cmd=cmd,
                                arc_off=off, crc=zlib.crc32(stock), stock=stock, repl=repl, target=target, px=px))
    assert all(any(e["icon"] == i and e["set"] == 0 for e in entries) for i in icons), "an icon without its 48 px texture"
    return sets, arcs, entries


def write(sets, arcs, entries):
    head = struct.pack("<IHHHHI", MAGIC, VERSION, len(entries), len(arcs), len(sets), TEX_BYTES)
    head += b"".join(struct.pack("<II", asset, len(arc)) for asset, arc in arcs)
    table = struct.pack("<%dH" % len(sets), *[len(s) for s in sets])
    for s in sets:
        table += struct.pack("<%dH" % len(s), *s)
    table += b"\0" * (-len(table) % 4)
    data_at = len(head) + len(table) + 24 * len(entries)
    ents, data = b"", b""
    for e in entries:
        ents += struct.pack("<BBBBBBHIIII", e["arc"], e["set"], e["kind"], e["icon"], e["frame"], e["cmd"], 0,
                            e["arc_off"], e["crc"], data_at + len(data), 0)
        data += b"".join(e["repl"][o:o + 16] for o in sets[e["set"]])
    blob = head + table + ents + data
    os.makedirs(os.path.join(WP, "ui"), exist_ok=True)
    open(os.path.join(WP, "ui", "weekly_icons.pak"), "wb").write(blob)
    per_icon = max(sum(1 for e in entries if e["icon"] == i) for i in set(e["icon"] for e in entries))
    L = ["// Generated by plugin/tools/gen/gen_weekly_icons.py - do not edit. The weekly challenge's marked 予定入力",
         "// icons (school_icons.cpp).",
         "constexpr const char *WKI_PAK = \"sdmc:/lpdlc/ui/weekly_icons.pak\";",
         "constexpr u32 WKI_MAGIC = 0x%08x, WKI_VERSION = %d;" % (MAGIC, VERSION),
         "constexpr u32 WKI_TEX_BYTES = %d;          // 64 x 64 ETC1A4" % TEX_BYTES,
         "constexpr u32 WKI_ARCS = %d;                 // Schedule.arc (the side icons), CmdJudge.arc (the centre's frames)" % len(arcs),
         "constexpr u32 WKI_ENTRIES = %d;             // textures of the icons with an EVERY kind" % len(entries),
         "constexpr u32 WKI_PER_ICON = %d;             // the most textures one icon has" % per_icon,
         "constexpr u32 WKI_BLOCKS_MAX = %d;          // the 16-byte blocks under the mark, the larger set" % max(len(s) for s in sets)]
    os.makedirs(os.path.join(WP, "gen"), exist_ok=True)
    open(os.path.join(WP, "gen", "weekly_icons.inc"), "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    with open(os.path.join(WP, "gen", "weekly_icons_arcs.bin"), "wb") as f:
        for asset, arc in arcs:
            f.write(struct.pack("<I", len(arc)) + arc)
    return len(blob)


def preview(entries, path):
    """stock | marked (decoded from the pack's bytes) | the float target, 2x, one row per texture, on grey."""
    S, cell = 2, TEX_PX * 2 + 8
    sheet = Image.new("RGBA", (3 * cell, len(entries) * cell), (150, 150, 150, 255))
    for r, e in enumerate(entries):
        px = e["px"]
        ims = [decode(e["stock"])[:px, :px], decode(e["repl"])[:px, :px],
               np.round(np.clip(e["target"], 0, 1) * 255).astype(np.uint8)]
        for c, a in enumerate(ims):
            im = Image.fromarray(a, "RGBA").resize((px * S, px * S), Image.NEAREST)
            sheet.alpha_composite(im, (c * cell + 4, r * cell + 4))
    sheet.save(path)


def main():
    sets, arcs, entries = build()
    n = write(sets, arcs, entries)
    worst = 0.0
    for e in entries:
        px = e["px"]
        got = decode(e["repl"])[:px, :px].astype(np.float64) / 255
        want = np.clip(e["target"], 0, 1)
        err = np.abs(got[..., :3] * got[..., 3:4] - want[..., :3] * want[..., 3:4]) * 255
        worst = max(worst, err.mean())
    print("weekly_icons.pak %d bytes: %d textures (%d side icons, %d centre frames), blocks %s, worst mean error %.2f"
          % (n, len(entries), sum(e["set"] == 0 for e in entries), sum(e["set"] == 1 for e in entries),
             [len(s) for s in sets], worst))
    if "--preview" in sys.argv:
        preview(entries, sys.argv[sys.argv.index("--preview") + 1])


if __name__ == "__main__":
    main()
