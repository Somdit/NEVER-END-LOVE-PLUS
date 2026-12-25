# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The card art and card voices the generators build from."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "build"))
sys.path.append(os.path.join(ROOT, "tools"))
import tool_dirs
import local_paths
from cardmatch import mapping
WORK = local_paths.WORK


def _stems(work):
    """{(mc_id, slot): voice stem} from CardMaster (mc_voice1-3)."""
    master = json.load(open(os.path.join(work, "master", "json", "CardMaster.json"), encoding="utf-8"))
    out = {}
    for c in master["card_info_list"]:
        for k in (1, 2, 3):
            v = c.get("mc_voice%d" % k) or ""
            if v and v != "0":
                out[(c["mc_id"], k)] = v
    return out


def _in_work(path, work):
    """an absolute path the index names under another checkout's work folder, taken to the same file under work when it is not where the index says (the index keeps the path of the checkout that wrote it)."""
    if not path or os.path.exists(path):
        return path
    p = path.replace("\\", "/")
    i = p.find("/work/")
    if i < 0:
        return path
    here = os.path.join(work, *p[i + len("/work/"):].split("/"))
    return here if os.path.exists(here) else path


def _from_index(work):
    base = os.path.join(work, "every_cards")
    idx = json.load(open(os.path.join(base, "index.json"), encoding="utf-8"))
    return {c["mc_id"]: {"image": _in_work(c.get("image"), work),
                         "voices": {stem: os.path.join(base, rel) for stem, rel in sorted(c.get("voices", {}).items())}}
            for c in idx["cards"]}


def _from_mapping(work, m, log):
    try:
        src = json.load(open(os.path.join(work, "card_match", "sources.json"), encoding="utf-8"))
    except (OSError, ValueError):
        src = {"art": {}, "voices": {}}
    stems = _stems(work)
    out = {}
    stale = []
    for key, e in m["art"].items():
        if not mapping.usable(e):
            continue
        s = src.get("art", {}).get(key)
        if s and s["entry"] == mapping.ident("art", e) and os.path.exists(s["file"]):
            out.setdefault(int(key), {"image": None, "voices": {}})["image"] = s["file"]
        else:
            stale.append(key)
    for key, e in m["voices"].items():
        if not mapping.usable(e):
            continue
        mc, slot = (int(x) for x in key.split("/"))
        stem = stems.get((mc, slot))
        s = src.get("voices", {}).get(key)
        if stem and s and s["entry"] == mapping.ident("voices", e) and os.path.exists(s["file"]):
            out.setdefault(mc, {"image": None, "voices": {}})["voices"][stem] = s["file"]
        elif stem:
            stale.append(key)
    if stale:
        log("card_sources: %d mapped entries have no extracted file (run tools/build/cardmatch/run.py): %s"
            % (len(stale), " ".join(sorted(stale))))
    for c in out.values():
        c["voices"] = dict(sorted(c["voices"].items()))
    return out


def load(work=WORK, log=print):
    """{mc_id: {'image': path or None, 'voices': {stem: WAV path}}} of the cards that have any ({} with neither a card mapping nor our matched copy: every card gets the card back, every voice silence)."""
    if os.path.exists(mapping.path_of(work)):
        return _from_mapping(work, mapping.load(work), log)
    if not os.path.exists(os.path.join(work, "every_cards", "index.json")):
        return {}
    return _from_index(work)


def source(work=WORK):
    """which source load() reads: 'mapping' or 'index'."""
    return "mapping" if os.path.exists(mapping.path_of(work)) else "index"
