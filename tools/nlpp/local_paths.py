# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Files outside the repo that the tools read, each from an environment variable with a default inside the repo."""
import json
import os
import shutil

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
WORK = os.path.abspath(os.environ.get("LPDLC_WORK") or os.path.join(ROOT, "work"))
WP = os.path.abspath(os.environ.get("LPDLC_WP") or os.path.join(WORK, "plugin"))
CODE_BIN = os.environ.get("NLPP_CODE_BIN") or os.path.join(WORK, "nlpp", "exefs", "code.bin")
SCRATCH = os.environ.get("LPDLC_SCRATCH") or WORK
ARCADE_MOT = os.environ.get("LPE_ARCADE_MOT") or os.path.join(WORK, "arcade", "mot")
SMS_MODEL = os.environ.get("LPDLC_SMS_MODEL") or os.path.join(SCRATCH, "sms_model")


def _ingested_arcade():
    try:
        with open(os.path.join(WORK, "ingest", "inputs.json"), encoding="utf-8") as f:
            return json.load(f).get("arcade") or ""
    except (OSError, ValueError, AttributeError):
        return ""


ARCADE = (os.environ.get("LPAC_ROOT") or _ingested_arcade()
          or os.path.join(SCRATCH, "Love Plus Arcade Colorful Clip"))
FONTS = os.path.join(os.environ.get("WINDIR") or os.environ.get("SystemRoot") or "", "Fonts")
NOTO_JP = os.path.join(WORK, "fonts", "noto_sans_jp", "NotoSansJP-wght.ttf")
BLENDER = os.environ.get("BLENDER") or "blender"


def ffmpeg():
    """ffmpeg: $FFMPEG, else the pinned copy tools/build/fetch_tools.py puts in the work folder, else ffmpeg on PATH."""
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    pinned = os.path.join(WORK, "tools", "ffmpeg", exe)
    return os.environ.get("FFMPEG") or (pinned if os.path.isfile(pinned) else shutil.which("ffmpeg") or "ffmpeg")


def font(name):
    """a font of the Windows font folder."""
    return os.path.join(FONTS, name)


def devkitpro(required=True):
    """devkitPro's folder as a path this Python can open ('' when it is not found and not required)."""
    d = os.environ.get("DEVKITPRO_WIN")
    if d:
        return d
    d = os.environ.get("DEVKITPRO", "")
    if d and os.path.isdir(d):
        return d
    for p in os.environ.get("PATH", "").split(os.pathsep):
        parts = os.path.normpath(p).split(os.sep)
        if len(parts) > 3 and [x.lower() for x in parts[-3:]] == ["msys2", "usr", "bin"]:
            d = os.sep.join(parts[:-3])
            if os.path.isdir(os.path.join(d, "devkitARM")):
                return d
    if not required:
        return ""
    raise SystemExit("devkitPro not found: set DEVKITPRO_WIN to its folder")


def tex3ds():
    """tex3ds: $TEX3DS, else the pinned copy of tools/build/fetch_tools.py, else devkitPro's, else tex3ds on PATH."""
    if os.environ.get("TEX3DS"):
        return os.environ["TEX3DS"]
    pinned = os.path.join(WORK, "tools", "tex3ds", "tex3ds.exe")
    if os.path.isfile(pinned):
        return pinned
    d = devkitpro(required=False)
    return os.path.join(d, "tools", "bin", "tex3ds.exe") if d else "tex3ds"
