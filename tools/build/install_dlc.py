# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Install the EVERY DLC build into Azahar's LayeredFS mod folder, or lay it out for a real 3DS (Luma3DS game patching)."""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import nlpscript as ns

TID = "00040000000F4E00"
DLC = os.path.join(local_paths.WORK, "nlpp", "dlc")
EVERY = os.path.join(DLC, "every")
HOOKS = os.path.join(DLC, "hooks", "romfs")
ARCADE = os.path.join(DLC, "arcade", "romfs")
IPS = os.path.join(DLC, "code_exvoice.ips")
LIST = "dlc_files.txt"


SKIP = (".bak", ".tmp", ".orig")
TREES = ((os.path.join(EVERY, "romfs"), "tools/every/dlc/build_every_dlc.py"),
         (ARCADE, "tools/arcade/build_arcade_dlc.py"),
         (HOOKS, "tools/every/dlc/dlc_hooks.py"))


def sources():
    """[(source path, path relative to the title folder)]."""
    out = []
    for sub in ("SoundEx", os.path.join("SystemData", "Lipsync")):
        d = os.path.join(EVERY, sub)
        for f in sorted(os.listdir(d)):
            if not f.endswith(SKIP):
                out.append((os.path.join(d, f), os.path.join("romfs", sub, f)))
    for base, tool in TREES:
        n = len(out)
        for root, _, files in os.walk(base):
            for f in sorted(files):
                if f.endswith(SKIP):
                    continue
                p = os.path.join(root, f)
                out.append((p, os.path.join("romfs", os.path.relpath(p, base))))
        if len(out) == n:
            raise FileNotFoundError("%s is missing or empty: make it with %s" % (base, tool))
    return out


def uninstall(dest):
    lp = os.path.join(dest, LIST)
    if not os.path.exists(lp):
        return 0
    n = 0
    for rel in open(lp, encoding="utf-8").read().split("\n"):
        p = os.path.join(dest, rel)
        if rel and os.path.isfile(p):
            os.remove(p)
            n += 1
    os.remove(lp)
    return n


def install(dest, ips_name):
    removed = uninstall(dest)
    placed = []
    for src, rel in sources():
        p = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copyfile(src, p)
        placed.append(rel)
    p = os.path.join(dest, ips_name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    shutil.copyfile(IPS, p)
    placed.append(ips_name)
    open(os.path.join(dest, LIST), "w", encoding="utf-8").write("\n".join(placed) + "\n")
    size = sum(os.path.getsize(os.path.join(dest, r)) for r in placed)
    print("removed %d old files, installed %d files (%.1f MB) into %s" % (removed, len(placed), size / 1e6, dest))


def main(argv):
    print("note: py tools/build/build_all.py --install / --luma DIR installs the complete mod (this DLC + the "
          "test package + the editor projects, one img.bin); this installs the EVERY DLC files alone")
    if "--luma" in argv:
        dest = os.path.join(argv[argv.index("--luma") + 1], "luma", "titles", TID)
        install(dest, "code.ips")
        return
    dest = os.path.join(os.environ["APPDATA"], "Azahar", "load", "mods", TID)
    if "--uninstall" in argv:
        print("removed %d files from %s" % (uninstall(dest), dest))
        return
    install(dest, os.path.join("exefs", "code.ips"))


if __name__ == "__main__":
    main(sys.argv[1:])
