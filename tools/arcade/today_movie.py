# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The arcade's 今日は何の日 movie 'today' (tex_today.bin, parsed by bemaniutils as afp_today.py does)."""
import json
import os

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import afp_today

SPR_TAB, SPR_ROW, SPR_RING, SPR_HEART, SPR_STAGE = 61, 65, 130, 132, 133
SHAPE_OBI, SHAPE_DAY, SHAPE_TODAY = 62, 63, 64


def _sprite(swf, sid):
    return [t for t in swf["tags"] if t.get("type") == "AP2DefineSpriteTag" and t.get("id") == sid][0]


def replay(sprite):
    """[{depth: {'src', 'x', 'y', 's', 'a'}}] per frame: place / update / remove applied in order (an update keeps what it does not set; s = the matrix's x scale, a = the multiply alpha)."""
    out, state = [], {}
    for f in sprite["frames"]:
        for t in sprite["tags"][f["start_tag_offset"]:f["start_tag_offset"] + f["num_tags"]]:
            if t["type"] == "AP2RemoveObjectTag":
                state.pop(t["depth"], None)
            elif t["type"] == "AP2PlaceObjectTag":
                o = dict(state.get(t["depth"], {"src": None, "x": 0.0, "y": 0.0, "s": 1.0, "a": 1.0}))
                if not t.get("update"):
                    o = {"src": None, "x": 0.0, "y": 0.0, "s": 1.0, "a": 1.0}
                if t.get("source_tag_id") is not None:
                    o["src"] = t["source_tag_id"]
                tr = t.get("transform")
                if tr:
                    o.update(x=tr.get("tx", 0.0), y=tr.get("ty", 0.0), s=tr.get("a", 1.0))
                if t.get("mult_color"):
                    o["a"] = t["mult_color"].get("a", 1.0)
                state[t["depth"]] = o
        out.append({k: dict(v) for k, v in state.items()})
    return out


def movie():
    """the movie's data as bemaniutils prints it (the dump afp_today.py writes to today_swf.json)."""
    return json.loads(afp_today.afputils("print", afp_today.SRC, capture=True))["swfdata"][0]


def numbers():
    """the calendar's numbers in arcade px (gen_today.py's names)."""
    swf = movie()
    stage = replay(_sprite(swf, SPR_STAGE))[0]
    root_y = [o["y"] for o in stage.values() if o["src"] in (SPR_TAB, SPR_ROW)]
    assert len(set(root_y)) == 1, root_y
    tab = replay(_sprite(swf, SPR_TAB))
    row = replay(_sprite(swf, SPR_ROW))
    labels = _sprite(swf, SPR_ROW)["labels"]
    stop0 = labels["today_scroll_stop"]
    first = row[0]
    day_x = sorted(o["x"] for o in first.values() if o["src"] == SHAPE_DAY)
    pitch = {b - a for a, b in zip(day_x, day_x[1:])}
    assert len(pitch) == 1, pitch
    ring = [o for o in stage.values() if o["src"] == SPR_RING][0]
    end = row[-1]
    today_depth = [d for d, o in end.items() if o["src"] in (SHAPE_DAY, SHAPE_TODAY) and o["x"] == ring["x"]][0]
    ring_tl = replay(_sprite(swf, SPR_RING))
    heart_tl = replay(_sprite(swf, SPR_HEART))
    hearts = sorted((o["x"], o["y"]) for o in stage.values() if o["src"] == SPR_HEART)
    pitch = pitch.pop()
    slots = [(int(round((x - ring["x"]) / pitch)), x - (ring["x"] + round((x - ring["x"]) / pitch) * pitch)) for x, _ in hearts]
    heart_dy = {y - ring["y"] for _, y in hearts}
    assert len(heart_dy) == 1, heart_dy
    return {
        "ROOT_Y": root_y[0],
        "BAND_TOP": tab[0][1]["y"] + root_y[0],
        "TAB_X": tab[0][1]["x"],
        "TAB_Y": [tab[f][1]["y"] for f in range(1, 11)],
        "ARCADE_CX": ring["x"],
        "STOP_X": [row[f][today_depth]["x"] for f in range(stop0, len(row))],
        "SLOT_PITCH": pitch,
        "SCROLL_SPEED": pitch / (labels["today_scroll_stop"] - labels["today_scroll"]),
        "CIRCLE_Y": [o["y"] for o in first.values() if o["src"] == SHAPE_DAY][0] + root_y[0],
        "OBI_Y": [o["y"] for o in first.values() if o["src"] == SHAPE_OBI][0] + root_y[0],
        "RING_S": [ring_tl[f][1]["s"] for f in range(1, len(ring_tl))],
        "RING_A": [ring_tl[f][1]["a"] for f in range(1, len(ring_tl))],
        "HEART_S": [heart_tl[f][1]["s"] for f in range(1, len(heart_tl))],
        "HEART_SLOTS": slots,
        "HEART_DY": heart_dy.pop(),
    }


if __name__ == "__main__":
    for k, v in numbers().items():
        print(k, v)
