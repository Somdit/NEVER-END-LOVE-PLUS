# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The Python programs the tools start."""
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FOLDER = os.path.join(ROOT, "python")
UI = os.path.join(FOLDER, "ui")


def bundled(version):
    exe = os.path.join(FOLDER, version, "python.exe")
    return exe if os.path.isfile(exe) else ""


def command(version):
    exe = bundled(version)
    if exe:
        return [exe]
    return ["py", "-" + version] if os.name == "nt" else ["python" + version]


def add_ui_packages():
    if os.path.isdir(UI) and UI not in sys.path:
        sys.path.insert(0, UI)


os.environ["PYTHONUTF8"] = "1"
if bundled("3.10"):
    os.environ["PYTHONNOUSERSITE"] = "1"
    for _name in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP"):
        os.environ.pop(_name, None)
    try:
        TMP = os.path.join(ROOT, "work", "tmp")
        os.makedirs(TMP, exist_ok=True)
        os.environ["TEMP"] = os.environ["TMP"] = TMP
    except OSError:
        pass
