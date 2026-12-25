# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Writes an input manifest from our own copy of an input."""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ingest import check, sources

TITLES = {
    "nlpp": "New Love Plus+ (Japan), title 00040000000F4E00 (CTR-P-BLPJ), version 1.0: the decompressed code "
            "and the RomFS",
    "every": "LovePlus EVERY 2.0.0 (Android): the program APK's arm64 libil2cpp.so, global-metadata.dat and "
             "player files, the main OBB's bin data, and the asset bundles of both OBBs",
    "arcade": "LovePlus Arcade Colorful Clip (Konami PC, 2010-11 with the 2011-12 updates): the folders the "
              "pipeline reads",
}


def entries(files, digits=check.HASH_DIGITS):
    return {p: [s, h[:digits]] for p, (s, h) in sorted(files.items())}


def group(scanned, prefixes, listed=None, extra=None):
    have = {p: v for p, v in scanned.items() if any(p == x or p.startswith(x) for x in prefixes)}
    spec = {"prefixes": prefixes, "count": len(have), "bytes": sum(s for s, _ in have.values()),
            "tree": check.tree_hash(have)}
    files = entries(have if listed is None else {p: have[p] for p in listed if p in have})
    if extra:
        for p in files:
            files[p].append(extra[p])
    spec["files"] = files
    return spec


def nlpp_groups(scanned):
    code = {"code.bin": scanned["code.bin"]}
    g = {"code": group(code, ["code.bin"]), "romfs": group(scanned, ["romfs/"])}
    g["code"]["full"] = scanned["code.bin"][1]
    return g


def every_groups(scanned, inventory):
    inv = json.load(open(inventory, encoding="utf-8"))
    bundle_group = {}
    for b in inv["bundles"]:
        bundle_group["obb/%s/assets/AssetBundles/%s" % (b["obb"], b["file"])] = os.path.dirname(b["name"]) or "root"
    for b in inv["lists"]:
        bundle_group["obb/%s/assets/AssetBundles/%s" % (b["obb"], b["file"])] = "lists"
    player = ["assets/bin/Data/" + n for n in sources.PLAYER_FILES]
    g = {
        "il2cpp": group(scanned, [sources.IL2CPP, sources.METADATA]),
        "player": group(scanned, player),
        "bindata": group({p: v for p, v in scanned.items() if p not in player and p != sources.METADATA},
                         ["assets/bin/Data/"]),
    }
    for which in ("main", "patch"):
        prefix = "obb/%s/" % which
        listed = sorted(p for p in bundle_group if p.startswith(prefix))
        g["obb_" + which] = group(scanned, [prefix], listed, bundle_group)
    missing = [p for p in bundle_group if p not in scanned]
    if missing:
        raise SystemExit("the inventory names %d OBB members the input does not have (%s ...)" % (len(missing), missing[0]))
    return g


def main(argv):
    if len(argv) < 2 or argv[0] not in check.MANIFEST:
        print(__doc__)
        return 2
    name, path = argv[0], argv[1]
    out = argv[argv.index("--out") + 1] if "--out" in argv else os.path.join(HERE, check.MANIFEST[name])
    t0 = time.time()
    if "--from-listing" in argv:
        listing = json.load(open(argv[argv.index("--from-listing") + 1], encoding="utf-8"))["files"]
        scanned = {p: [v["size"], v["sha256"]] for p, v in listing.items()}
        kind = "listing"
    else:
        src = sources.open_source(name, path)
        kind = src.kind
        last = [0]

        def progress(done, p):
            if done - last[0] >= 256 << 20:
                last[0] = done
                print("  %d MB" % (done >> 20), flush=True)
        scanned = check.scan(src, progress)
    if name == "nlpp":
        groups = nlpp_groups(scanned)
    elif name == "every":
        if "--inventory" not in argv:
            raise SystemExit("every needs --inventory <work/every_decrypted/inventory.json>")
        groups = every_groups(scanned, argv[argv.index("--inventory") + 1])
    else:
        groups = {"read": group(scanned, ["data/"])}
    man = {"manifest": os.path.splitext(check.MANIFEST[name])[0], "input": name, "format": 1,
           "title": TITLES[name], "digits": check.HASH_DIGITS, "groups": groups}
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(man))
    os.replace(tmp, out)
    print("%s: %s, %d files scanned (%s) in %.0f s" % (out, ", ".join(
        "%s %d" % (g, v["count"]) for g, v in groups.items()), len(scanned), kind, time.time() - t0))
    return 0


def dump(man):
    """JSON with one file entry per line (readable diffs)."""
    head = {k: v for k, v in man.items() if k != "groups"}
    lines = ["{"]
    for k, v in head.items():
        lines.append(" %s: %s," % (json.dumps(k), json.dumps(v, ensure_ascii=False)))
    lines.append(' "groups": {')
    gs = list(man["groups"].items())
    for gi, (g, spec) in enumerate(gs):
        lines.append("  %s: {" % json.dumps(g))
        for k, v in spec.items():
            if k != "files":
                lines.append("   %s: %s," % (json.dumps(k), json.dumps(v, ensure_ascii=False)))
        files = list(spec["files"].items())
        lines.append('   "files": {')
        for i, (p, v) in enumerate(files):
            lines.append("    %s: %s%s" % (json.dumps(p, ensure_ascii=False), json.dumps(v, ensure_ascii=False),
                                          "," if i < len(files) - 1 else ""))
        lines.append("   }")
        lines.append("  }" + ("," if gi < len(gs) - 1 else ""))
    lines.append(" }")
    lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
