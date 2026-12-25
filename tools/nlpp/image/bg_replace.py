# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Replace NLPP 2D background pictures (img.bin JPG entries) with new pictures."""
import io
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import repack_img
import unpack_img

STORED = (512, 672)
SHOWN = (672, 512)
BG_RECORDS = (1, 2, 3)


def landscape(img, top=None, left=0, width=None):
    """Band of `img` with the displayed aspect (672:512), `width` px wide (default: all) starting at (left, top) (default: vertically centred), scaled to 672x512."""
    img = img.convert("RGB")
    w = width or img.width - left
    h = int(round(w * SHOWN[1] / SHOWN[0]))
    if top is None:
        top = (img.height - h) // 2
    top = max(0, min(top, img.height - h))
    return img.crop((left, top, left + w, top + h)).resize(SHOWN, Image.LANCZOS)


def to_storage(img):
    """displayed landscape -> stored orientation (the picture's top goes to the right)."""
    if img.size != SHOWN:
        img = img.resize(SHOWN, Image.LANCZOS)
    return img.rotate(-90, expand=True)


def from_storage(img):
    return img.rotate(90, expand=True)


def encode_like(orig, img):
    """JPEG bytes of `img` (stored orientation) with the quantisation tables of the original JPEG `orig` (bytes), 4:4:4, JFIF 1.0 density 1:1 like NLPP's files."""
    o = Image.open(io.BytesIO(orig))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", qtables=o.quantization, subsampling=0,
                            optimize=False, progressive=False, dpi=(1, 1))
    return buf.getvalue()


def check_spot(spot, names):
    """raise unless `spot` is a bg_map candidate and `names` are exactly its pictures."""
    import bg_map
    cand = bg_map.candidates()
    if spot not in cand:
        raise SystemExit("spot %d is not safe to take over (tools/nlpp/image/bg_map.py --candidates)" % spot)
    real = sorted(r[4][:-4] for r in cand[spot])
    if sorted(names) != real:
        raise SystemExit("spot %d shows %s, not %s" % (spot, real, sorted(names)))
    return real


def find_entries(img, names):
    """{entry name: (record, index)} for JPG entries of the background records."""
    out = {}
    for rec in BG_RECORDS:
        p = img.pack_header(rec)
        for i, e in enumerate(p["entries"]):
            n = e["name"]
            for want in names:
                if n == want or n == want + ".jpg":
                    out[want] = (rec, i)
    missing = set(names) - set(out)
    if missing:
        raise SystemExit("background pictures not found: %s" % sorted(missing))
    return out


def build_records(img_path, pictures, log=print):
    """pictures: {entry name: PIL image in stored orientation (512x672) or JPEG bytes} -> {record: PACK bytes}."""
    img = unpack_img.Img(img_path) if isinstance(img_path, str) else img_path
    where = find_entries(img, list(pictures))
    out = {}
    for rec in sorted({r for r, _ in where.values()}):
        pk = repack_img.read_pack(img, rec)
        for name, (r, i) in where.items():
            if r != rec:
                continue
            e = pk.entries[i]
            new = pictures[name]
            if not isinstance(new, (bytes, bytearray)):
                if new.size != STORED:
                    raise ValueError("%s: %s, want %s (stored orientation)" % (name, new.size, STORED))
                new = encode_like(e.data, new)
            log("record %d entry %d %s: %d -> %d bytes" % (rec, i, e.name, len(e.data), len(new)))
            e.data = new
            e.zdata = None
        for e in pk.entries:
            e.layout = None
        out[rec] = repack_img.build_pack(pk)[0]
    return out


def check_written(img_path, names, log=print):
    """after repack_img.write_img: the replaced pictures of the written img.bin decode as 512x672 JPEGs (untouched records: repack_img.cmd_verify)."""
    img = unpack_img.Img(img_path)
    where = find_entries(img, names)
    bad = 0
    for name, (rec, i) in sorted(where.items()):
        p = img.pack_header(rec)
        im = Image.open(io.BytesIO(img.entry_data(p, p["entries"][i])))
        ok = im.format == "JPEG" and im.size == STORED
        bad += not ok
        log("record %d entry %d %s: %s %s %s" % (rec, i, name, im.format, im.size, "ok" if ok else "BAD"))
    img.f.close()
    return bad == 0


def main(argv):
    if len(argv) < 4 or argv[1] != "preview":
        print(__doc__)
        return
    img = unpack_img.Img(unpack_img.DEFAULT_IMG)
    pairs = [a.split("=", 1) for a in argv[2:-1]]
    where = find_entries(img, [n for n, _ in pairs])
    rows = []
    for name, path in pairs:
        rec, i = where[name]
        p = img.pack_header(rec)
        orig = img.entry_data(p, p["entries"][i])
        im = Image.open(path).convert("RGB")
        new = encode_like(orig, to_storage(im if im.size == SHOWN else landscape(im)))
        rows.append((from_storage(Image.open(io.BytesIO(orig))), from_storage(Image.open(io.BytesIO(new))), len(orig), len(new)))
        print(name, len(orig), "->", len(new), "bytes")
    sheet = Image.new("RGB", (2 * SHOWN[0] + 8, len(rows) * (SHOWN[1] + 8)), "white")
    for k, (a, b, _, _) in enumerate(rows):
        sheet.paste(a, (0, k * (SHOWN[1] + 8)))
        sheet.paste(b, (SHOWN[0] + 8, k * (SHOWN[1] + 8)))
    sheet.save(argv[-1])


if __name__ == "__main__":
    main(sys.argv)
