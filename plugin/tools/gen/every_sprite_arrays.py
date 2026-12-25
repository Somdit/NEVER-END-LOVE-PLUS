# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's SpriteArray assets (ScriptableObject."""
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
CACHE = os.path.join(local_paths.WORK, "cards", "sprite_arrays.json")


def _arrays(env, rx=None):
    out = {}
    for fn in env.files:
        for pid, o in env.objects(fn).items():
            if o.type.name != "MonoBehaviour":
                continue
            raw = bytes(o.get_raw_data())
            if len(raw) < 36:
                continue
            n = struct.unpack_from("<i", raw, 28)[0]
            if not 0 < n < 128 or 32 + n > len(raw):
                continue
            try:
                name = raw[32:32 + n].decode("utf-8")
            except UnicodeDecodeError:
                continue
            if rx and not re.search(rx, name):
                continue
            off = 32 + ((n + 3) & ~3)
            if off + 4 > len(raw):
                continue
            cnt = struct.unpack_from("<i", raw, off)[0]
            if not 0 < cnt < 64 or off + 4 + cnt * 12 != len(raw):
                continue
            names = []
            for k in range(cnt):
                fid, p = struct.unpack_from("<iq", raw, off + 4 + k * 12)
                if not p:
                    names.append(None)
                    continue
                _, so = env.resolve(fn, fid, p)
                if so is None or so.type.name != "Sprite":
                    names = None
                    break
                names.append(so.read().name)
            if names and any(names):
                out[name] = names
    return out


def scan():
    import every_ui
    arrays = _arrays(every_ui.Env())
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = "%s.%d" % (CACHE, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(arrays, f, ensure_ascii=False, indent=1, sort_keys=True)
    try:
        os.replace(tmp, CACHE)
    except PermissionError:
        os.remove(tmp)
    return arrays


def sprite_array(name, cache={}):
    """the sprite names of EVERY's SpriteArray `name`, in order (None: an empty slot)."""
    if "all" not in cache:
        cache["all"] = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else scan()
    return cache["all"][name]


if __name__ == "__main__":
    rx = sys.argv[1] if len(sys.argv) > 1 else None
    for k, v in sorted(scan().items()):
        if not rx or re.search(rx, k):
            print(k, v)
