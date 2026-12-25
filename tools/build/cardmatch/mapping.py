# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""card_mapping.json."""
import functools
import hashlib
import json
import os

NAME = "card_mapping.json"
KEEP = ("confirmed", "manual")


def path_of(work):
    return os.path.join(work, "card_match", NAME)


def empty():
    return {"version": 1, "totals": {}, "art": {}, "voices": {}, "rejected": {"art": {}, "voices": {}}}


def load(work):
    try:
        with open(path_of(work), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        return empty()
    base = empty()
    for k in base:
        m.setdefault(k, base[k])
    m["rejected"].setdefault("art", {})
    m["rejected"].setdefault("voices", {})
    return m


def save(work, m):
    p = path_of(work)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, p)


@functools.lru_cache(maxsize=1024)
def _hash(path, size, mtime_ns):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


def file_hash(path):
    """the first 16 hex digits of the file's sha256."""
    st = os.stat(path)
    return _hash(os.path.abspath(path), st.st_size, st.st_mtime_ns)


def entry(path, source, confidence, **extra):
    st = os.stat(path)
    e = {"path": os.path.abspath(path), "size": st.st_size, "mtime": st.st_mtime_ns, "sha256": file_hash(path),
         "source": source, "confidence": round(float(confidence), 3)}
    e.update(extra)
    return e


def current(e):
    """the entry's file is still the one it names (same size and time, or same content)."""
    try:
        st = os.stat(e["path"])
    except OSError:
        return False
    if st.st_size == e.get("size") and st.st_mtime_ns == e.get("mtime"):
        return True
    if st.st_size != e.get("size"):
        return False
    try:
        return file_hash(e["path"]) == e.get("sha256")
    except OSError:
        return False


def usable(e):
    """the entry may go into the build: taken by the matcher or confirmed or chosen by the player (a suggestion is not in the mapping until the player confirms it), and its file unchanged."""
    return e.get("source") in ("auto",) + KEEP and current(e)


def ident(what, e):
    """what identifies an entry's use for the build: the file and the frame time (art) or the voice's place (voices)."""
    if what == "art":
        return [e["path"], e["size"], e["mtime"], e["sha256"], e.get("t")]
    return [e["path"], e["size"], e["mtime"], e["sha256"], e["start_ms"], e["duration_ms"]]


def is_rejected(m, what, key, path):
    return os.path.normcase(os.path.abspath(path)) in {
        os.path.normcase(p) for p in m["rejected"][what].get(key, [])}


def reject(m, what, key, path):
    lst = m["rejected"][what].setdefault(key, [])
    p = os.path.abspath(path)
    if p not in lst:
        lst.append(p)


def coverage(m, n_cards, n_voices):
    """(art taken, cards, voices taken, voices): suggestions do not count."""
    art = sum(1 for e in m["art"].values() if usable(e))
    voc = sum(1 for e in m["voices"].values() if usable(e))
    return art, n_cards, voc, n_voices
