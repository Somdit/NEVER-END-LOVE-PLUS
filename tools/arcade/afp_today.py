# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The arcade's 今日は何の日 2D UI (data/graphic/tex_today.bin)."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import DATA

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import pythons
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
BEMANI = os.path.join(local_paths.WORK, "tools", "bemaniutils")
OUT = os.path.join(local_paths.WORK, "arcade", "today", "afp")
SRC = os.path.join(DATA, "graphic", "tex_today.bin")
PY = pythons.command("3.10")


def afputils(*args, capture=False):
    cmd = PY + ["-m", "bemani.utils.afputils"] + list(args)
    if capture:
        return subprocess.run(cmd, cwd=BEMANI, check=True, stdout=subprocess.PIPE).stdout
    subprocess.run(cmd, cwd=BEMANI, check=True)


def tf(t):
    if not t:
        return ""
    a, b, c, d, tx, ty = (t.get(k, 0) for k in "a b c d tx ty".split())
    s = "@(%.1f,%.1f)" % (tx, ty)
    if (a, b, c, d) != (1, 0, 0, 1):
        s += " m(%.3f %.3f %.3f %.3f)" % (a, b, c, d)
    return s


def tag_line(t):
    ty = t["type"]
    if ty == "AP2PlaceObjectTag":
        parts = ["place d%s" % t.get("depth")]
        if t.get("source_tag_id") is not None:
            parts.append("src=%s" % t["source_tag_id"])
        if t.get("label_name"):
            parts.append("name=%s" % t["label_name"])
        if t.get("update"):
            parts.append("upd")
        parts.append(tf(t.get("transform")))
        if t.get("mult_color"):
            parts.append("alpha=%.2f" % t["mult_color"].get("a", 1))
        if t.get("add_color") and any(t["add_color"].get(k) for k in "rgb"):
            parts.append("add(r=%.2f g=%.2f b=%.2f)" % tuple(t["add_color"][k] for k in "rgb"))
        return " ".join(p for p in parts if p)
    if ty == "AP2RemoveObjectTag":
        return "remove d%s" % t.get("depth")
    if ty == "AP2DoActionTag":
        acts = (t.get("bytecode") or {}).get("actions", [])
        return "action " + " ".join(a["action"] + ("(%s)" % ",".join(a["objects"]) if a.get("objects") else "")
                                    for a in acts if a["action"] != "END")
    keys = {k: v for k, v in t.items() if k not in ("tags", "frames", "labels", "type")}
    return ty + " " + json.dumps(keys)[:200]


def timeline(tags, frames, ind=""):
    out = []
    for fi, f in enumerate(frames):
        sub = tags[f["start_tag_offset"]:f["start_tag_offset"] + f["num_tags"]]
        sub = [t for t in sub if t["type"] != "AP2ShapeTag"]
        if not sub:
            continue
        out.append("%sframe %d:" % (ind, fi))
        for t in sub:
            if t["type"] == "AP2DefineSpriteTag":
                out.append("%s  sprite %s: %d frames, labels %s" % (ind, t["id"], len(t["frames"]), t.get("labels")))
                out += timeline(t["tags"], t["frames"], ind + "    ")
            else:
                out.append(ind + "  " + tag_line(t))
    return out


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    d = json.loads(afputils("print", SRC, capture=True))
    swf = d["swfdata"][0]
    json.dump(swf, open(os.path.join(OUT, "today_swf.json"), "w"), indent=1)
    head = ["movie %s: %dx%d, %.0f fps, %d frames" % (
        swf["name"], swf["location"]["right"], swf["location"]["bottom"], swf["fps"], len(swf["frames"])),
        "texture regions: " + " ".join(d["regionmap"]["entries"]), ""]
    text = "\n".join(head + timeline(swf["tags"], swf["frames"])) + "\n"
    open(os.path.join(OUT, "today_afp.txt"), "w", encoding="utf-8").write(text)
    afputils("extract", SRC, os.path.join(OUT, "extract"))
    tex = os.path.join(OUT, "extract", "tex000.png")
    if os.path.exists(tex):
        os.replace(tex, os.path.join(OUT, "tex_today_rgb.png"))
    print("%d lines -> %s" % (text.count("\n"), os.path.join(OUT, "today_afp.txt")))
    if argv and argv[0] == "render":
        afputils("render", SRC, "--path", "today", "--output", os.path.join(OUT, "today.png"),
                 "--background-color", "64,64,64", "--disable-threads")


if __name__ == "__main__":
    main(sys.argv[1:])
