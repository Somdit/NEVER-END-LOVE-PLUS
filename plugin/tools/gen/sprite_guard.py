# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Build-time guard for the sprites the card mode's bakers take from EVERY's client."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import dev_checks
USAGE = os.path.join(local_paths.WORK, "cards", "sprite_usage.json")
VERSION = 2

OURS = {}


def scan():
    import every_date_ui
    import every_fields
    import every_ui
    from every_sprite_arrays import scan as scan_arrays
    env = every_date_ui.make_env()
    use = {}
    for fn in sorted(env.files):
        try:
            roots = every_ui.load_tree(env, fn)
        except Exception:
            continue
        for r in roots:
            for path, n in every_ui.walk(r):
                if n.image and n.image.get("sprite"):
                    use.setdefault(n.image["sprite"], []).append("%s:%s" % (fn, path))
    for name, sprites in scan_arrays().items():
        for i, s in enumerate(sprites):
            if s:
                use.setdefault(s, []).append("SpriteArray:%s[%d]" % (name, i))
    fields, read, not_read = every_fields.sprite_fields(env)
    for s, where in fields.items():
        use.setdefault(s, []).extend(where)
    print("sprite usage: %d sprites; Sprite fields of %d components, %d not read (%s)" % (
        len(use), read, sum(not_read.values()), ", ".join(sorted(not_read)) or "none"))
    with open(USAGE, "w", encoding="utf-8") as f:
        json.dump({"version": VERSION, "sprites": use}, f, ensure_ascii=False, indent=0, sort_keys=True)
    return use


def usage(cache={}):
    """the usage index ({} when the developer's checks are off)."""
    if not dev_checks.on():
        return {}
    if "u" not in cache:
        try:
            d = json.load(open(USAGE, encoding="utf-8"))
        except (OSError, ValueError):
            d = None
        cache["u"] = d["sprites"] if isinstance(d, dict) and d.get("version") == VERSION else scan()
    return cache["u"]


def _family(names):
    """None if the names differ in exactly one '_' token (or are all equal), else why not."""
    parts = [n.split("_") for n in names]
    if len(set(len(p) for p in parts)) != 1:
        return "different name shapes: " + ", ".join(names)
    diff = [i for i in range(len(parts[0])) if len(set(p[i] for p in parts)) > 1]
    if len(diff) > 1:
        return "the names differ in more than one part: " + ", ".join(names)
    return None


def check(baked, sets, size_of):
    """baked: sprite names read."""
    if not dev_checks.on():
        return
    use = usage()
    errors = []
    for n in sorted(baked):
        if n not in use and n not in OURS:
            errors.append("%s: not used by EVERY's UI (no Image, SpriteArray or Sprite field); list it in OURS "
                          "with a reason" % n)
    for label, names, mixed in sets:
        names = list(names)
        if mixed:
            continue
        why = _family(names)
        if why:
            errors.append("%s: %s" % (label, why))
        sizes = {n: size_of(n) for n in names}
        if len(set(sizes.values())) > 1:
            errors.append("%s: different sizes: %s" % (label, ", ".join("%s %dx%d" % (n, w, h) for n, (w, h) in
                                                                       sizes.items())))
    if errors:
        raise SystemExit("sprite guard:\n  " + "\n  ".join(errors))
    print("sprite guard: %d sprites used by EVERY, %d sets consistent" % (len(baked), len(sets)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["scan"]:
        u = scan()
        print(len(u), "sprites")
    elif sys.argv[1:2] == ["where"]:
        dev_checks.turn_on()
        for w in usage().get(sys.argv[2], []):
            print(w)
