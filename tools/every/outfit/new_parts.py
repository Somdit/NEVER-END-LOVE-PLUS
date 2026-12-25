# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Appended outfit parts."""
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import arm_leaf
import parts
import unpack_img

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
DLC = os.path.join(local_paths.WORK, "nlpp", "dlc")

PART_NEW_FIRST = 1024
PART_LIMIT = 0x800
MAGIC = 0x504e504c
VERSION = 4
ENTRY = struct.Struct("<HHBxHII20s")
RELEASE = (1024, 1025) + tuple(range(1032, 1041))
GIRLS = "mrn"
FSP_ENTRY = {0: 0, 1: 2, 2: 1}
FSP_RECORD = 87
ROW_SIZE = (18, 12, 14)

CLASSIFIERS = {"hair": 0x201358, "top": 0x201234, "bottom": 0x201488, "legs": 0x2011ac, "hair2": 0x2010bc}
ASSET_SWITCHES = {"clothes attribute 0x42419c": 0x42419c, "hair companion 0x201588": 0x201588}
VARIANT_TABLE = 0x7a7640
KIMONO_CLASS = 0x422d9c

SPRING, SUMMER, AUTUMN, WINTER = 1, 2, 4, 8
ALL_SEASONS = SPRING | SUMMER | AUTUMN | WINTER
ROW_KEYS = ("kind", "category", "season", "bright", "warm")
ONE_PIECE_KEYS = ("skirt", "length", "legs")
LEGS = (range(660, 753), range(753, 850), range(851, 945))
SHAPE = ["--smooth-map", "--fit-widths", "--rigid-pieces", "--layer-gaps", "--free-cloth", "--skirt-physics"]
CONVERT = {
    1024: ["vr_02_417_prefab", "--template", "1799"],
    1025: ["vr_02_420_prefab", "--template", "1799"],
    1026: ["vr_02_426_prefab", "--template", "1799", "--leg-follow-above", "20", "--leg-follow-far", "12"],
    1027: ["vr_01_422_prefab", "--template", "1609", "--skirt-weights", "1706", "--skirt-weights-from", "6",
           "--split-legs"],
    1028: ["vr_01_239_prefab", "--template", "1609", "--keep", "444", "--arm-only-sleeves",
           "--smooth-skirt-refit", "--drop-gloves", "--skirt-weights", "1719", "--skirt-weights-from", "6"],
    1029: ["vm_01_203_prefab", "--template", "341", "--neck-collar", "--untangle", "--skirt-weights", "438",
           "--leg-follow-far", "12", *SHAPE, "--fit-lengths"],
    1030: ["vr_01_203_prefab", "--template", "1720", "--neck-collar", "--skirt-weights", "1734",
           "--skirt-weights-from", "6", "--leg-follow-above", "16", "--leg-follow-far", "12", *SHAPE, "--fit-lengths"],
    1031: ["vn_01_203_prefab", "--template", "1078", "--neck-collar", "--untangle", "--skirt-weights", "5495", *SHAPE, "--fit-lengths"],
    1032: ["vm_01_223_prefab", "--template", "453", "--neck-collar", "--untangle", "--skirt-weights", "463", *SHAPE, "--fit-lengths"],
    1033: ["vr_01_223_prefab", "--template", "1724", "--neck-collar", "--skirt-weights", "1734",
           "--skirt-weights-from", "6", "--leg-follow-far", "16", *SHAPE, "--fit-lengths", "--arm-skin-weights",
           "--seam-weights"],
    1034: ["vn_01_223_prefab", "--template", "1118", "--neck-collar", "--untangle", "--skirt-weights", "1123", *SHAPE, "--fit-lengths",
           "--chain", "mesh_vn_01_223_03,mesh_vn_01_223_04"],
    1035: ["vm_01_231_prefab", "--template", "341", "--neck-collar", "--untangle", "--skirt-weights", "463",
           "--leg-follow-far", "16", *SHAPE, "--fit-lengths", "--fit-gloves"],
    1036: ["vr_01_231_prefab", "--template", "1683", "--neck-collar", "--skirt-weights", "1734", "--skirt-weights-from", "6",
           *SHAPE, "--fit-lengths", "--fit-gloves"],
    1037: ["vn_01_231_prefab", "--template", "1078", "--neck-collar", "--untangle", "--skirt-weights", "1121", *SHAPE, "--fit-lengths"],
    1038: ["vm_01_229_prefab", "--template", "332", "--neck-collar", "--untangle", "--kimono-sleeves",
           "--cloth-size", "512x512", "--skirt-weights", "5491", "--leg-follow-far", "8", *SHAPE, "--fit-lengths"],
    1039: ["vr_01_229_prefab", "--template", "1606", "--neck-collar", "--kimono-sleeves", "--cloth-size", "512x512",
           "--skirt-weights", "1734", "--leg-follow-far", "5", *SHAPE, "--fit-lengths"],
    1040: ["vn_01_229_prefab", "--template", "990", "--neck-collar", "--untangle", "--kimono-sleeves",
           "--cloth-size", "512x512", "--skirt-weights", "5495", *SHAPE, "--fit-lengths"],
    1041: ["vm_01_233_prefab", "--template", "428", "--drop-gloves", "--neck-fit", "6", "--untangle", "--skirt-weights", "424"],
    1042: ["vr_01_233_prefab", "--template", "1699", "--drop-gloves", "--skirt-weights", "1731"],
    1043: ["vn_01_233_prefab", "--template", "1093", "--drop-gloves", "--neck-fit", "6", "--untangle", "--skirt-weights", "988",
           "--skirt-weights-far", "10"],
    1044: ["vm_02_417_prefab", "--template", "502", "--neck-fit", "6", "--untangle"],
    1045: ["vn_02_417_prefab", "--template", "1212", "--neck-fit", "6", "--untangle"],
    1046: ["vm_02_420_prefab", "--template", "490", "--neck-fit", "6", "--untangle"],
    1047: ["vn_02_420_prefab", "--template", "1212", "--neck-fit", "6", "--untangle"],
    1048: ["vm_02_426_prefab", "--template", "502", "--neck-fit", "6", "--untangle"],
    1049: ["vn_02_426_prefab", "--template", "1212", "--neck-fit", "6", "--untangle"],
    1050: ["vm_01_422_prefab", "--template", "406", "--neck-fit", "6", "--untangle", "--skirt-weights", "438"],
    1051: ["vn_01_422_prefab", "--template", "1136", "--neck-fit", "6", "--untangle", "--skirt-weights", "986"],
}
NEW_PARTS = [
    dict(id=1024, girl=1, fallback=214, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_02_417_prefab_as_1799_clear.pack"),
         name="vr_02_417 EVERY sweater (Rinko), built on r_02_021",
         row=dict(kind=1, category=1, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1025, girl=1, fallback=214, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_02_420_prefab_as_1799_clear.pack"),
         name="vr_02_420 EVERY top, Cute (Rinko), built on r_02_021",
         row=dict(kind=1, category=1, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1026, girl=1, fallback=214, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_02_426_prefab_as_1799_clear.pack"),
         name="vr_02_426 EVERY top, Casual (Rinko), built on r_02_021",
         row=dict(kind=1, category=2, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1027, girl=1, fallback=172, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_01_422_prefab_as_1609.pack"),
         name="vr_01_422 EVERY dress, Casual (Rinko), built on record 1609",
         row=dict(kind=0, category=2, season=AUTUMN | WINTER, bright=0, warm=0, skirt=0, length=0, legs=-1)),
    dict(id=1028, girl=1, fallback=172, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_01_239_prefab_as_1609.pack"),
         name="vr_01_239 EVERY wedding gown, gloves dropped (Rinko), built on record 1609",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=1, warm=0, skirt=0, length=3, legs=-1)),
    dict(id=1029, girl=0, fallback=89, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_01_203_prefab_as_341.pack"),
         name="vm_01_203 EVERY ミニスカサンタ (Manaka), built on m_01_012",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=0, legs=701)),
    dict(id=1030, girl=1, fallback=191, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_01_203_prefab_as_1720.pack"),
         name="vr_01_203 EVERY ミニスカサンタ (Rinko), built on r_01_203",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=0, legs=786)),
    dict(id=1031, girl=2, fallback=600, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_01_203_prefab_as_1078.pack"),
         name="vn_01_203 EVERY ミニスカサンタ (Nene), built on n_01_110",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=0, legs=892)),
    dict(id=1032, girl=0, fallback=113, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_01_223_prefab_as_453.pack"),
         name="vm_01_223 EVERY 聖夜のダンスパーティーコーデ (Manaka), built on m_01_206",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=0, skirt=0, length=3, legs=-1)),
    dict(id=1033, girl=1, fallback=194, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_01_223_prefab_as_1724.pack"),
         name="vr_01_223 EVERY 聖夜のダンスパーティーコーデ (Rinko), built on r_01_206",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=0, skirt=0, length=1, legs=-1)),
    dict(id=1034, girl=2, fallback=279, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_01_223_prefab_as_1118.pack"),
         name="vn_01_223 EVERY 聖夜のダンスパーティーコーデ (Nene), built on n_01_206",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=1, warm=1, skirt=0, length=1, legs=-1)),
    dict(id=1035, girl=0, fallback=89, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_01_231_prefab_as_341.pack"),
         name="vm_01_231 EVERY プラスマスコーデ (Manaka), built on m_01_012",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=0, legs=-1)),
    dict(id=1036, girl=1, fallback=534, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_01_231_prefab_as_1683.pack"),
         name="vr_01_231 EVERY プラスマスコーデ (Rinko), built on r_01_110",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=0, legs=-1)),
    dict(id=1037, girl=2, fallback=600, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_01_231_prefab_as_1078.pack"),
         name="vn_01_231 EVERY プラスマスコーデ (Nene), built on n_01_110",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=0, legs=-1)),
    dict(id=1038, girl=0, fallback=478, colour=0, stands_for=84,
         pack=os.path.join(DLC, "fashion", "vm_01_229_prefab_as_332_legs.pack"),
         name="vm_01_229 EVERY 振袖セット (Manaka), built on m_01_007",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=3, legs=699)),
    dict(id=1039, girl=1, fallback=542, colour=0, stands_for=169,
         pack=os.path.join(DLC, "fashion", "vr_01_229_prefab_as_1606_legs.pack"),
         name="vr_01_229 EVERY 振袖セット (Rinko), built on r_01_009",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=0, length=3, legs=775)),
    dict(id=1040, girl=2, fallback=608, colour=0, stands_for=249,
         pack=os.path.join(DLC, "fashion", "vn_01_229_prefab_as_990_legs.pack"),
         name="vn_01_229 EVERY 振袖セット (Nene), built on n_01_007",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=1, warm=1, skirt=0, length=3, legs=868)),
    dict(id=1041, girl=0, fallback=478, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_01_233_prefab_as_428.pack"),
         name="vm_01_233 EVERY アイドル衣装 (Manaka), built on m_01_118",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=0, skirt=255, length=255, legs=-1)),
    dict(id=1042, girl=1, fallback=542, colour=0,
         pack=os.path.join(DLC, "fashion", "vr_01_233_prefab_as_1699_legs.pack"),
         name="vr_01_233 EVERY アイドル衣装 (Rinko), built on r_01_118",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=0, skirt=255, length=255, legs=-1)),
    dict(id=1043, girl=2, fallback=608, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_01_233_prefab_as_1093.pack"),
         name="vn_01_233 EVERY アイドル衣装 (Nene), built on n_01_118",
         row=dict(kind=0, category=255, season=ALL_SEASONS, bright=0, warm=1, skirt=255, length=255, legs=-1)),
    dict(id=1044, girl=0, fallback=121, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_02_417_prefab_as_502.pack"),
         name="vm_02_417 EVERY sweater (Manaka), built on m_02_005",
         row=dict(kind=1, category=1, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1045, girl=2, fallback=308, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_02_417_prefab_as_1212.pack"),
         name="vn_02_417 EVERY sweater (Nene), built on n_02_027",
         row=dict(kind=1, category=1, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1046, girl=0, fallback=117, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_02_420_prefab_as_490.pack"),
         name="vm_02_420 EVERY top, Cute (Manaka), built on m_02_001",
         row=dict(kind=1, category=1, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1047, girl=2, fallback=308, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_02_420_prefab_as_1212.pack"),
         name="vn_02_420 EVERY top, Cute (Nene), built on n_02_027",
         row=dict(kind=1, category=1, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1048, girl=0, fallback=121, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_02_426_prefab_as_502.pack"),
         name="vm_02_426 EVERY top, Casual (Manaka), built on m_02_005",
         row=dict(kind=1, category=2, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1049, girl=2, fallback=308, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_02_426_prefab_as_1212.pack"),
         name="vn_02_426 EVERY top, Casual (Nene), built on n_02_027",
         row=dict(kind=1, category=2, season=AUTUMN | WINTER, bright=1, warm=1)),
    dict(id=1050, girl=0, fallback=101, colour=0,
         pack=os.path.join(DLC, "fashion", "vm_01_422_prefab_as_406.pack"),
         name="vm_01_422 EVERY dress, Casual (Manaka), built on m_01_101",
         row=dict(kind=0, category=2, season=AUTUMN | WINTER, bright=0, warm=0, skirt=0, length=0, legs=-1)),
    dict(id=1051, girl=2, fallback=621, colour=0,
         pack=os.path.join(DLC, "fashion", "vn_01_422_prefab_as_1136.pack"),
         name="vn_01_422 EVERY dress, Casual (Nene), built on n_01_503",
         row=dict(kind=0, category=2, season=AUTUMN | WINTER, bright=0, warm=0, skirt=0, length=0, legs=-1)),
]
DEFERRED = {1026, 1027, 1028, 1029, 1030, 1031, 1041, 1042, 1043, 1044, 1045, 1046, 1047, 1048, 1049, 1050, 1051}
ALL_PARTS = NEW_PARTS
NEW_PARTS = [p for p in ALL_PARTS if p["id"] not in DEFERRED]


def fsp_rows(img, girl):
    """[(category 0/1/2, row bytes)] of fashion_cloth_param_<girl>.fsp."""
    p = img.pack_header(FSP_RECORD)
    e = p["entries"][FSP_ENTRY[girl]]
    if e["name"] != "fashion_cloth_param_%s.fsp" % GIRLS[girl]:
        raise SystemExit("record 87 entry %d is %s" % (FSP_ENTRY[girl], e["name"]))
    d = img.entry_data(p, e)
    counts = struct.unpack_from("<3h", d, 0)
    o, rows = 6, []
    for cat, (cnt, size) in enumerate(zip(counts, ROW_SIZE)):
        for _ in range(cnt):
            rows.append((cat, d[o:o + size]))
            o += size
    if o != len(d):
        raise SystemExit("fashion_cloth_param_%s.fsp: %d rows end at %d of %d" % (GIRLS[girl], len(rows), o, len(d)))
    return rows


def variant_parts():
    out, a = set(), VARIANT_TABLE
    while True:
        pid = struct.unpack_from("<h", arm_leaf.code(), a - arm_leaf.BASE)[0]
        if pid == -1:
            return out
        out.add(pid)
        a += 8


def selected(ids=None):
    """the NEW_PARTS specs whose id is in `ids` (None: all), in NEW_PARTS order."""
    if ids is None:
        return list(NEW_PARTS)
    unknown = sorted(set(ids) - {p["id"] for p in NEW_PARTS})
    if unknown:
        raise SystemExit("new parts: %s are not in NEW_PARTS" % unknown)
    return [p for p in NEW_PARTS if p["id"] in set(ids)]


def record_size(pack):
    """the record size img.bin's table gives a PACK (its raw total at +0x14, repack_img.plan_img): what the plugin compares with the installed img.bin's record (parts.bin from version 3)."""
    return struct.unpack_from("<I", pack, 0x14)[0]


def pack_path(p, pack_dir):
    """the PACK of spec p in pack_dir: a build's converted packs (convert_pack, `packs --out`)."""
    if not pack_dir:
        raise SystemExit("new parts: no pack folder given (a build's <out>/outfits, or new_parts.py packs --out DIR)")
    return os.path.join(pack_dir, os.path.basename(p["pack"]))


def convert_pack(pid, pack_dir):
    """every_outfit convert with CONVERT[pid] into pack_dir (the pack and the converter's .json report) -> the pack's path."""
    import every_outfit
    spec = next(p for p in NEW_PARTS if p["id"] == pid)
    out = pack_path(spec, pack_dir)
    os.makedirs(pack_dir, exist_ok=True)
    every_outfit.main(["every_outfit.py", "convert"] + CONVERT[pid] + ["--out", out])
    return out


def skin_problems(pack_dir=None, log=print):
    import every_outfit
    probs = []
    for p in NEW_PARTS:
        ents = every_outfit.pack_entries(open(pack_path(p, pack_dir), "rb").read())[1]
        n, depth, seam = every_outfit.own_skin_over_cloth(ents, GIRLS[p["girl"]])
        en, edepth = every_outfit.every_skin_over_cloth(CONVERT[p["id"]][0])
        log("part %d: own skin over its cloth %d vertices (deepest %.2f cm; %d more by the face / hand seams), "
            "in EVERY %d (%.2f cm)" % (p["id"], n, depth, seam, en, edepth))
        if n > en:
            probs.append("part %d (%s): %d own skin vertices over its cloth, EVERY's mesh has %d" % (
                p["id"], p["name"], n, en))
    return probs


def ring_problems(pack_dir, log=print):
    import every_outfit
    probs = []
    for p in NEW_PARTS:
        rings = (json.load(open(pack_path(p, pack_dir) + ".json")).get("fit") or {}).get("rings")
        if not rings:
            continue
        step = rings.get("step")
        log("part %d: lowest point per direction off EVERY's by up to %s cm, %d of %d rings below her crotch not "
            "outside her legs in every direction; ring step %s" % (
                p["id"], rings["lowest_off_cm"], rings["gap_rings"], rings["rings"],
                "not recorded" if step is None else "%d rings between her legs, %d vertices moved (max %s cm), %d "
                "left" % (step["between"], step["moved"], step["max_cm"], step["left"])))
        if step is None:
            probs.append("part %d (%s): no record of the ring step (packed before it)" % (p["id"], p["name"]))
        elif not rings["ok"]:
            probs.append("part %d (%s): lowest point off EVERY's by %s cm (tolerance %.1f), %d rings inside her "
                         "legs, first at %s; ring step moved %d vertices for %d rings between her legs, %d left" % (
                             p["id"], p["name"], rings["lowest_off_cm"], every_outfit.RING_TOL, rings["gap_rings"],
                             rings["gap_samples"][:1], step["moved"], step["between"], step["left"]))
    return probs


def free_problems(pack_dir, log=print):
    import every_outfit
    probs = []
    for p in NEW_PARTS:
        fit = json.load(open(pack_path(p, pack_dir) + ".json")).get("fit") or {}
        free = fit.get("free")
        if free is None:
            probs.append("part %d (%s): no record of the free-cloth check (packed before it)" % (p["id"], p["name"]))
            continue
        if not free["free"]:
            continue
        log("part %d: free cloth %d vertices, outline off EVERY's by up to %s cm, remainder's local part RMS %s cm, "
            "factors %s" % (p["id"], free["vertices"], free["outline_off_cm"], free["local_rms_cm"], free["factors"]))
        if not free["ok"]:
            probs.append("part %d (%s): free cloth's outline off EVERY's by %s cm at %s (tolerance %.1f), local "
                         "remainder RMS %s cm (tolerance %.2f)" % (
                             p["id"], p["name"], free["outline_off_cm"], free["outline_off_at"],
                             every_outfit.FREE_OUTLINE_TOL, free["local_rms_cm"], every_outfit.FREE_LOCAL_TOL))
    return probs


def physics_problems(pack_dir, log=print):
    """the parts converted with --skirt-physics, their skirt yaml read back from the pack: no chain bone's radius past its room off the leg colliders at rest, the springs at SKIRT_SPRING (every_outfit.skirt_physics_report)."""
    import every_outfit
    probs = []
    for p in NEW_PARTS:
        if "--skirt-physics" not in CONVERT[p["id"]]:
            continue
        st, ents = every_outfit.pack_entries(open(pack_path(p, pack_dir), "rb").read())
        bad = every_outfit.skirt_physics_report(st, ents)
        log("part %d: skirt physics: %s" % (p["id"], "no skirt yaml (nothing on the chain)" if bad is None else "ok" if not bad else bad))
        if bad:
            probs.append("part %d (%s): %s" % (p["id"], p["name"], ", ".join(bad)))
    return probs


def split_problems(pack_dir, log=print):
    import every_outfit
    import split_legs_check
    probs = []
    for p in NEW_PARTS:
        args = CONVERT[p["id"]]
        if "--split-legs" not in args:
            continue
        plain = pack_path(p, os.path.join(pack_dir, "plain"))
        os.makedirs(os.path.dirname(plain), exist_ok=True)
        every_outfit.main(["every_outfit.py", "convert"] + [a for a in args if a != "--split-legs"] + ["--out", plain])
        log("part %d, --split-legs against the plain conversion:" % p["id"])
        probs += ["part %d: %s" % (p["id"], s) for s in split_legs_check.compare(
            plain, pack_path(p, pack_dir), lambda s: log("  " + s))]
    return probs


def check(img=None, log=print, ids=None, pack_dir=None):
    arm_leaf.selftest()
    own = img is None
    img = img or unpack_img.Img(unpack_img.DEFAULT_IMG)
    table = parts.part_table()
    probs = []
    try:
        all_ids = [p["id"] for p in NEW_PARTS]
        if len(set(all_ids)) != len(all_ids):
            probs.append("duplicate new part ids")
        variants = variant_parts()
        for p in selected(ids):
            tag = "part %d (%s)" % (p["id"], p["name"])
            if not PART_NEW_FIRST <= p["id"] < PART_LIMIT:
                probs.append("%s: id outside %d..%d" % (tag, PART_NEW_FIRST, PART_LIMIT - 1))
            fb = p["fallback"]
            if fb not in table or fb >= 996:
                probs.append("%s: fallback %d is not a stock table part" % (tag, fb))
                continue
            rows = [r for c, r in fsp_rows(img, p["girl"]) if struct.unpack_from("<h", r)[0] == fb and r[6] == p["colour"]]
            if len(rows) != 1:
                probs.append("%s: fallback %d has %d rows of colour %d" % (tag, fb, len(rows), p["colour"]))
            cls =[w for w, fn in CLASSIFIERS.items() if arm_leaf.run(fn, [fb, p["girl"]])]
            if not cls:
                probs.append("%s: fallback %d is in no part class of girl %d" % (tag, fb, p["girl"]))
            fb_asset = table[fb] << 16 | 1
            for what, fn in ASSET_SWITCHES.items():
                a, b = arm_leaf.run(fn, [fb_asset]), arm_leaf.run(fn, [0x7fff0001])
                if a != b:
                    probs.append("%s: %s gives %#x for the fallback, %#x for a new asset" % (tag, what, a, b))
            probs += ["%s: %s" % (tag, e) for e in row_problems(p, rows[0] if len(rows) == 1 else None, pack_dir)]
            if p["colour"] != 0:
                probs.append("%s: new parts have colour 0 only (no variant table entry)" % tag)
            probs += ["%s: %s" % (tag, e) for e in stand_in_problems(p, table, variants)]
            pk = open(pack_path(p, pack_dir), "rb").read()
            n = struct.unpack_from("<H", pk, 6)[0] if pk[:4] == b"PACK" else 0
            if not n or pk[0x20:0x24] != b"MDL ":
                probs.append("%s: %s is not a PACK with the MDL first" % (tag, pack_path(p, pack_dir)))
            log("%s: girl %s, fallback %d (%s), classes %s, pack %d bytes" % (
                tag, GIRLS[p["girl"]], fb, "has colour variants" if fb in variants else "no variants",
                ",".join(cls), len(pk)))
        probs += layer_problems(log, pack_dir, ids)
    finally:
        if own:
            img.f.close()
    stands = [p["stands_for"] for p in NEW_PARTS if p.get("stands_for")]
    if len(set(stands)) != len(stands):
        probs.append("two new parts stand for the same stock part")
    return probs


def stand_in_problems(p, table, variants):
    """spec p's stands_for: a stock part of her top class in the kimono class, with no colour variants, whose record is the part's CONVERT template (so the shown model has the skeleton, chains and yaml NLPP's part has) -> problems."""
    sf = p.get("stands_for")
    if not sf:
        return []
    probs = []
    if sf not in table or sf >= 996:
        return ["stands_for %d is not a stock table part" % sf]
    if not arm_leaf.run(KIMONO_CLASS, [sf]):
        probs.append("stands_for %d is not in the kimono class" % sf)
    if not arm_leaf.run(CLASSIFIERS["top"], [sf, p["girl"]]):
        probs.append("stands_for %d is not a top or one-piece of girl %d" % (sf, p["girl"]))
    if sf in variants:
        probs.append("stands_for %d has colour variants (another asset would be loaded)" % sf)
    args = CONVERT.get(p["id"], [])
    tpl = int(args[args.index("--template") + 1]) if "--template" in args else None
    if table[sf] != tpl:
        probs.append("stands_for %d is record %d, the part is built on %s" % (sf, table[sf], tpl))
    return probs


def layer_problems(log=print, pack_dir=None, ids=None):
    import every_outfit
    probs = []
    for p in selected(ids):
        if p["row"]["kind"] == 0:
            ents = every_outfit.pack_entries(open(pack_path(p, pack_dir), "rb").read())[1]
            rows = every_outfit.legs_cover(ents, GIRLS[p["girl"]])
            bad = [r for r in rows if r[1]]
            clear = [r[4] for r in rows if r[4] is not None]
            log("part %d over her %d legs parts: %s, smallest clearance %s" % (
                p["id"], len(rows), "none through" if not bad else "%d through" % len(bad),
                "%.2f cm" % min(clear) if clear else "-"))
            for b, n, cov, depth, c in bad:
                probs.append("part %d (%s): %d vertices of legs part %d come through (up to %.2f cm)" % (
                    p["id"], p["name"], n, b, depth))
            continue
        if p["row"]["kind"] != 1:
            continue
        ents = every_outfit.pack_entries(open(pack_path(p, pack_dir), "rb").read())[1]
        rows = every_outfit.bottoms_cover(ents, GIRLS[p["girl"]])
        bad = [r for r in rows if r[1] or r[5]]
        clear = min(r[4] for r in rows if r[4] is not None)
        log("part %d over her %d bottoms: %s, smallest clearance %.2f cm" % (
            p["id"], len(rows), "none through" if not bad else "%d pairs through" % len(bad), clear))
        for b, n, cov, depth, c, ns, ds in bad:
            if n:
                probs.append("part %d (%s): %d vertices of bottom %d come through (up to %.2f cm)" % (
                    p["id"], p["name"], n, b, depth))
            if ns:
                probs.append("part %d (%s): %d of its skin vertices lie outside bottom %d (up to %.2f cm)" % (
                    p["id"], p["name"], ns, b, ds))
    return probs


def measured_keys(r):
    """the keys of a declared row that date_tags.py measures on the pack: bright, warm, and a one-piece's skirt and length unless declared 255 (unspecified) on a category-255 part, as on NLPP's own costume rows."""
    keys = ("bright", "warm") + (("skirt", "length") if r["kind"] == 0 else ())
    return [k for k in keys if not (k in ("skirt", "length") and r[k] == 255 and r["category"] == 255)]


def measured_rows(pack_dir, ids=None):
    """[(spec, {key:} where they differ, date_tags' measures)] for NEW_PARTS (of ids)."""
    import date_tags
    out = []
    for p in NEW_PARTS:
        if ids and p["id"] not in ids:
            continue
        r = p["row"]
        got = date_tags.measure_pack(pack_path(p, pack_dir), GIRLS[p["girl"]], r["kind"] == 0)
        out.append((p, {k: (r[k], got[k]) for k in measured_keys(r) if r[k] != got[k]}, got))
    return out


def write_rows(changes, path=os.path.abspath(__file__)):
    src = open(path, encoding="utf-8", newline="").read()
    for pid, kv in changes.items():
        m = re.search(r"dict\(id=%d,.*?row=dict\(([^)]*)\)" % pid, src, re.S)
        row = m.group(1)
        for k, v in kv.items():
            row, n = re.subn(r"\b%s=[^,)]*" % k, "%s=%d" % (k, v), row)
            if n != 1:
                raise SystemExit("part %d: row key %s not found once" % (pid, k))
        src = src[:m.start(1)] + row + src[m.end(1):]
    open(path, "w", encoding="utf-8", newline="").write(src)


def row_problems(p, fb_row, pack_dir=None):
    """the declared row of spec p against the ranges, the fallback's colour-0 row (its kind) and what date_tags.py measures on the pack -> problems."""
    import date_tags
    r = p.get("row") or {}
    keys = ROW_KEYS + (ONE_PIECE_KEYS if r.get("kind") == 0 else ())
    missing = [k for k in keys if k not in r]
    if missing:
        return ["row: %s not declared" % ", ".join(missing)]
    probs = []
    if r["kind"] not in (0, 1):
        probs.append("row: kind %r is not 0 (one-piece) or 1 (top)" % r["kind"])
    elif fb_row is not None and fb_row[4] != r["kind"]:
        probs.append("row: kind %d, the fallback's is %d" % (r["kind"], fb_row[4]))
    if r["category"] not in (0, 1, 2, 3, 255):
        probs.append("row: category %r is not 0..3 or 255" % r["category"])
    if not 0 <= r["season"] <= ALL_SEASONS or (r["category"] != 255 and not r["season"]):
        probs.append("row: season %r (a date category needs at least one season)" % r["season"])
    if r["kind"] == 0:
        if r["legs"] != -1 and r["legs"] not in LEGS[p["girl"]]:
            probs.append("row: legs %r is not -1 or one of her legs parts" % r["legs"])
        if r["skirt"] not in (0, 1, 255) or r["length"] not in (0, 1, 2, 3, 255):
            probs.append("row: skirt %r / length %r out of range" % (r["skirt"], r["length"]))
    got = date_tags.measure_pack(pack_path(p, pack_dir), GIRLS[p["girl"]], r["kind"] == 0)
    for k in measured_keys(r):
        if r[k] != got[k]:
            probs.append("row: %s %r, the pack measures %r (%s)" % (
                k, r[k], got[k], ", ".join("%s %s" % kv for kv in sorted(got.items()) if kv[0] not in ROW_KEYS + ONE_PIECE_KEYS)))
    return probs


def build_row(p, fb_row):
    """the new part's fsp row (18 bytes for a one-piece, 12 for a top) from its declaration."""
    r = p["row"]
    out = bytearray(fb_row[:18 if r["kind"] == 0 else 12])
    struct.pack_into("<hhBBBB", out, 0, p["id"], -1, r["kind"], r["category"], 0,
                     r["season"] | r["bright"] << 4 | r["warm"] << 5)
    if r["kind"] == 0:
        struct.pack_into("<h", out, 12, r["legs"])
        out[15], out[16] = r["skirt"], r["length"]
    return bytes(out)


def decode_row(row, kind):
    """-> the row's tags as text (the inverse of build_row's declared bytes)."""
    seasons = "+".join(n for b, n in ((SPRING, "spring"), (SUMMER, "summer"), (AUTUMN, "autumn"), (WINTER, "winter"))
                       if row[7] & b) or "none"
    out = "%s, category %d, %s, %s %s" % ("one-piece" if kind == 0 else "top", row[5], seasons,
                                          "bright" if row[7] & 0x10 else "dark", "warm" if row[7] & 0x20 else "cool")
    if kind == 0:
        legs = struct.unpack_from("<h", row, 12)[0]
        out += ", %s, %s, legs %s" % ({0: "skirt", 1: "pants"}.get(row[15], row[15]),
                                      {0: "mini/short", 1: "knee", 2: "long", 3: "full"}.get(row[16], row[16]),
                                      legs if legs >= 0 else "none")
    return out


def parts_bin(first_record, img=None, ids=None, pack_dir=None):
    """parts.bin for the NEW_PARTS of `ids` (None: all) on records first_record.. (newparts.cpp Entry: u16 id, u16 fallback, u8 girl, pad, u16 stands_for (0: none), u32 asset, u32 the record's size in img.bin, 20-byte fsp row, build_row)."""
    own = img is None
    img = img or unpack_img.Img(unpack_img.DEFAULT_IMG)
    try:
        specs = selected(ids)
        out = struct.pack("<IHH", MAGIC, VERSION, len(specs))
        for k, p in enumerate(specs):
            fb_row = [r for c, r in fsp_rows(img, p["girl"])
                      if struct.unpack_from("<h", r)[0] == p["fallback"] and r[6] == p["colour"]][0]
            size = record_size(open(pack_path(p, pack_dir), "rb").read())
            out += ENTRY.pack(p["id"], p["fallback"], p["girl"], p.get("stands_for", 0), (first_record + k) << 16 | 1,
                              size, build_row(p, fb_row).ljust(20, b"\0"))
        return out
    finally:
        if own:
            img.f.close()


def records(first_record, img=None, log=print, ids=None, pack_dir=None):
    """-> ({record: PACK bytes} numbered from first_record, parts.bin bytes) for the NEW_PARTS of `ids` (None: all)."""
    probs = check(img, log, ids, pack_dir)
    if probs:
        raise SystemExit("new parts: " + "; ".join(probs))
    specs = selected(ids)
    rep = {first_record + k: open(pack_path(p, pack_dir), "rb").read() for k, p in enumerate(specs)}
    for k, p in enumerate(specs):
        log("new part %d -> record %d (asset %#x), fallback %d: %s" % (
            p["id"], first_record + k, (first_record + k) << 16 | 1, p["fallback"], p["name"]))
    return rep, parts_bin(first_record, img, ids, pack_dir)


def read_parts_bin(data):
    magic, ver, n = struct.unpack_from("<IHH", data, 0)
    if magic != MAGIC or ver != VERSION or len(data) != 8 + ENTRY.size * n:
        raise ValueError("not a parts.bin v%d" % VERSION)
    out = []
    for i in range(n):
        pid, fb, girl, sf, asset, size, row = ENTRY.unpack_from(data, 8 + ENTRY.size * i)
        out.append(dict(id=pid, fallback=fb, girl=girl, stands_for=sf, asset=asset, record_size=size, row=row))
    return out


def _opt(argv, name):
    """(value of `name VALUE` in argv or None, argv without the two)."""
    if name not in argv:
        return None, argv
    i = argv.index(name)
    if i + 1 >= len(argv):
        raise SystemExit("%s needs a folder" % name)
    return argv[i + 1], argv[:i] + argv[i + 2:]


def main(argv):
    release = "--release" in argv
    argv = [a for a in argv if a != "--release"]
    ids = RELEASE if release else None
    packs, argv = _opt(argv, "--packs")
    out_dir, argv = _opt(argv, "--out")
    if len(argv) >= 2 and argv[1] == "rows":
        write = "--write" in argv
        ids = {int(a) for a in argv[2:] if a != "--write"} or (set(RELEASE) if release else None)
        changes = {}
        for p, diff, got in measured_rows(packs, ids):
            print("%d  %-44s  %s%s" % (p["id"], p["name"][:44], ", ".join(
                "%s %s" % kv for kv in sorted(got.items())), "".join(
                "  [%s %r -> %r]" % (k, a, b) for k, (a, b) in sorted(diff.items()))))
            if diff:
                changes[p["id"]] = {k: b for k, (a, b) in diff.items()}
        if write and changes:
            write_rows(changes)
            print("wrote the measured values of %d parts into %s" % (len(changes), os.path.abspath(__file__)))
        return 0
    if len(argv) >= 2 and argv[1] == "check":
        probs = check(ids=ids, pack_dir=packs)
        for p in probs:
            print("PROBLEM:", p)
        print("new parts: %d, %s" % (len(selected(ids)), "ok" if not probs else "%d problems" % len(probs)))
        return 1 if probs else 0
    if len(argv) >= 2 and argv[1] == "packs":
        import subprocess
        want = {int(a) for a in argv[2:]} or set(CONVERT)
        tool = os.path.join(HERE, "every_outfit.py")
        if not out_dir:
            raise SystemExit("packs: give the folder to convert into (--out DIR)")
        os.makedirs(out_dir, exist_ok=True)
        for spec in NEW_PARTS:
            if spec["id"] in want:
                cmd = [sys.executable, tool, "convert"] + CONVERT[spec["id"]] + ["--out", pack_path(spec, out_dir)]
                print(" ".join(cmd))
                subprocess.run(cmd, check=True)
        return 0
    if len(argv) >= 3 and argv[1] == "tags":
        names = {p["id"]: p["name"] for p in NEW_PARTS}
        for e in read_parts_bin(open(argv[2], "rb").read()):
            print("%d  %-44s  %s" % (e["id"], names.get(e["id"], "(not in NEW_PARTS)")[:44], decode_row(e["row"], e["row"][4])))
        return 0
    if len(argv) >= 4 and argv[1] == "parts-bin":
        data = parts_bin(int(argv[2]), ids=ids, pack_dir=packs)
        open(argv[3], "wb").write(data)
        print("%s: %d parts, %d bytes" % (argv[3], len(selected(ids)), len(data)))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
