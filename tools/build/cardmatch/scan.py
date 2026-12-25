# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The media files of any folders, by content."""
import os

from . import features as F

MIN_BYTES = 1024
AUDIO_EXT = (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wma", ".aif", ".aiff",
             ".caf", ".amr", ".mka", ".ac3", ".weba")
VIDEO_EXT = (".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".wmv", ".3gp", ".ts", ".mts",
             ".m2ts", ".mpg", ".mpeg", ".ogv")


def sniff(head):
    """image / media / bundle / None from a file's first bytes."""
    if head[:3] == b"\xff\xd8\xff" or head[:8] == b"\x89PNG\r\n\x1a\n" or head[:4] in (b"GIF8",) or \
            head[:4] in (b"II*\0", b"MM\0*") or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        return "image"
    if head[:2] == b"BM" and len(head) >= 18 and head[14] in (12, 40, 52, 56, 108, 124):
        return "image"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"msf1", b"avif", b"avis"):
            return "image"
        return "media"
    if head[:4] in (b"\x1a\x45\xdf\xa3", b"OggS", b"fLaC", b"FLV\x01", b"#!AM", b"caff") or \
            head[:4] == b"\x30\x26\xb2\x75" or head[:3] == b"ID3" or \
            (head[:4] == b"RIFF" and head[8:12] in (b"WAVE", b"AVI ")) or \
            (head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC")) or \
            head[:4] in (b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3"):
        return "media"
    if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        return "media"
    if len(head) > 188 and head[0] == 0x47 and head[188] == 0x47:
        return "media"
    if head[:7] in (b"UnityFS", b"UnityWe", b"UnityRa"):
        return "bundle"
    return None


def walk(folders):
    """(path, size, mtime_ns) of every file below the folders, each file once."""
    seen_dirs, seen_files = set(), set()
    for top in folders:
        if not top or not os.path.isdir(top):
            continue
        for dirpath, dirnames, filenames in os.walk(top):
            try:
                st = os.stat(dirpath)
            except OSError:
                dirnames[:] = []
                continue
            key = (st.st_dev, st.st_ino) if st.st_ino else os.path.normcase(os.path.realpath(dirpath))
            if key in seen_dirs:
                dirnames[:] = []
                continue
            seen_dirs.add(key)
            dirnames.sort()
            for f in sorted(filenames):
                p = os.path.join(dirpath, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                fk = os.path.normcase(os.path.abspath(p))
                if fk in seen_files:
                    continue
                seen_files.add(fk)
                yield p, st.st_size, st.st_mtime_ns


def classify(path, size):
    if size < MIN_BYTES:
        return None, None
    try:
        with open(path, "rb") as f:
            head = f.read(200)
    except OSError:
        return None, None
    kind = sniff(head)
    ext = os.path.splitext(path)[1].lower()
    if kind is None and ext in F.IMAGE_EXT:
        kind = "image"
    if kind is None and ext in AUDIO_EXT + VIDEO_EXT:
        kind = "media"
    if kind != "media":
        return kind, None
    info = F.probe_video(path)
    if info is not None:
        return "video", info
    return "audio", None
