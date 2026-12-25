# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Writes the player's inputs into the work folder in the layout the pipeline reads."""
import hashlib
import os
import zipfile

from . import sources

XAPK = sources.EVERY_PACKAGE + ".apk"
OBB_DIR = "Android/obb/" + sources.EVERY_PACKAGE + "/"


def _same_file(a, b):
    """a and b are one file (through junctions and links too)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def write_file(dst, chunks, progress=None):
    """write chunks() to dst through dst.tmp -> [size, sha256]."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp"
    h = hashlib.sha256()
    n = 0
    with open(tmp, "wb") as f:
        for b in chunks():
            f.write(b)
            h.update(b)
            n += len(b)
            if progress:
                progress(len(b))
    os.replace(tmp, dst)
    return [n, h.hexdigest()]


def hash_file(path, progress=None):
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(sources.CHUNK), b""):
            h.update(b)
            n += len(b)
            if progress:
                progress(len(b))
    return [n, h.hexdigest()]


def place(dst, chunks, want, progress=None):
    """dst holding the bytes of chunks(), whose [size, sha256] the scan found (want): kept when it already has them, written otherwise -> ([size, sha256], written?)."""
    if os.path.isfile(dst) and os.path.getsize(dst) == want[0]:
        got = hash_file(dst, progress)
        if got == list(want):
            return got, False
    return write_file(dst, chunks, progress), True


def prune(folder, keep, previous, log):
    """remove files under folder that the previous ingest wrote and that are not in keep (both sets of absolute paths)."""
    removed, foreign = 0, []
    for r, _, fs in os.walk(folder):
        for f in fs:
            p = os.path.join(r, f)
            if p in keep:
                continue
            if p in previous:
                os.remove(p)
                removed += 1
            else:
                foreign.append(p)
    if removed:
        log("removed %d files of the previous ingest that the input no longer has" % removed)
    if foreign:
        log("%d files in %s are not from the input (left in place): %s%s" % (
            len(foreign), folder, ", ".join(os.path.relpath(p, folder) for p in foreign[:5]),
            " ..." if len(foreign) > 5 else ""))
    return removed, foreign


def nlpp(src, work, scanned, want_code_sha256, log, progress=None):
    """scanned: the input's scan {inner path: [size, sha256]}."""
    romfs = os.path.join(work, "nlpp", "romfs")
    code_path = os.path.join(work, "nlpp", "exefs", "code.bin")
    out, covered, wrote = {}, set(), 0
    for path, size, chunks in src.walk(want_code_sha256):
        if path == "code.bin":
            dst = code_path
        else:
            dst = os.path.join(romfs, *path[len("romfs/"):].split("/"))
        out[path], w = place(dst, chunks, scanned[path], progress)
        wrote += w
        covered.add(dst)
    if "code.bin" not in out:
        raise sources.SourceError("the input has no code (code.bin)")
    log("nlpp: %d files written, %d already in place" % (wrote, len(out) - wrote))
    return out, covered


def _every_target(work, path):
    if path == sources.IL2CPP:
        return os.path.join(work, "apk", "lib_arm64-v8a_libil2cpp.so")
    if path == sources.METADATA:
        return os.path.join(work, "apk", "assets_bin_Data_Managed_Metadata_global-metadata.dat")
    name = path[len("assets/bin/Data/"):]
    if name in sources.PLAYER_FILES:
        return os.path.join(work, "apkdata", *name.split("/"))
    return os.path.join(work, "bindata", name)


def _copy(src, dst, progress):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(src, "rb") as fi, open(dst + ".tmp", "wb") as fo:
        for b in iter(lambda: fi.read(sources.CHUNK), b""):
            fo.write(b)
            if progress:
                progress(len(b))
    os.replace(dst + ".tmp", dst)


def _write_xapk(src, dst, log, progress):
    """the XAPK the pipeline reads in place: the input's own file (copied unless it is already there with the same bytes), or for an APK + OBB folder a new one of its OBBs and its program APK (all stored)."""
    if src.kind in ("xapk", "work"):
        x = src.path if src.kind == "xapk" else os.path.join(src.work, "apk", XAPK)
        if _same_file(x, dst):
            return
        if os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(x) and \
                hash_file(dst, progress) == hash_file(x):
            log("%s already holds the same XAPK" % dst)
            return
        _copy(x, dst, progress)
        log("copied the XAPK to %s" % dst)
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    members = [(OBB_DIR + "%s.%s.obb" % (which, sources.EVERY_PACKAGE), z) for which, z in sorted(src.obbs.items())]
    if src.apks:
        members.append(("base.apk", src.apks[0]))
    with zipfile.ZipFile(dst + ".tmp", "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        for name, z in members:
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            raw = z._raw()
            try:
                with zf.open(info, "w", force_zip64=True) as w:
                    for b in iter(lambda: raw.read(sources.CHUNK), b""):
                        w.write(b)
                        if progress:
                            progress(len(b))
            finally:
                raw.close()
    os.replace(dst + ".tmp", dst)
    log("wrote %s (%s)" % (dst, ", ".join(n for n, _ in members)))


def every(src, work, scanned, log, progress=None):
    """scanned: the input's scan {inner path: [size, sha256]}."""
    out, covered, wrote = {}, set(), 0
    for path, size, chunks in src.walk():
        if path.startswith("obb/"):
            continue
        dst = _every_target(work, path)
        out[path], w = place(dst, chunks, scanned[path], progress)
        wrote += w
        covered.add(dst)
    log("every: %d files written, %d already in place" % (wrote, len(out) - wrote))
    xapk = os.path.join(work, "apk", XAPK)
    _write_xapk(src, xapk, log, progress)
    covered.add(xapk)
    return out, covered
