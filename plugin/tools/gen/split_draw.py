# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""A page's pictures drawn by several processes."""
import os
import pickle

EMPTY = (None, 0, 0)
_part = tuple(int(v) for v in os.environ["LPDLC_PART"].split("/")) if os.environ.get("LPDLC_PART") else None
_parts = 0 if _part else int(os.environ.get("LPDLC_PARTS") or 0)
_files = {}
_count = 0


def _open(k, mode):
    if k not in _files:
        _files[k] = open(os.path.join(os.environ["LPDLC_PARTS_DIR"], "part%d.pickles" % k), mode)
    return _files[k]


def part():
    """this process is one of the parts."""
    return _part is not None


def split():
    """the pictures are drawn by parts (this process is one of them or reads theirs)."""
    return part() or _parts > 0


def picture(draw, empty=EMPTY):
    """the next picture: draw()'s result."""
    global _count
    n, _count = _count, _count + 1
    if _part:
        k, of = _part
        if n % of != k:
            return empty
        v = draw()
        pickle.dump((n, v), _open(k, "wb"), protocol=4)
        return v
    if _parts:
        m, v = pickle.load(_open(n % _parts, "rb"))
        if m != n:
            raise SystemExit("split_draw: picture %d asked for, the part has %d" % (n, m))
        return v
    return draw()


def end():
    """after the last picture."""
    if _part:
        pickle.dump((-1, _count), _open(_part[0], "wb"), protocol=4)
        print("part %d/%d: %d of %d pictures" % (_part[0] + 1, _part[1], len(range(_part[0], _count, _part[1])), _count))
    for k in range(_parts):
        if pickle.load(_open(k, "rb")) != (-1, _count):
            raise SystemExit("split_draw: part %d drew other pictures than the %d asked for" % (k, _count))
    for f in _files.values():
        f.close()
    _files.clear()
