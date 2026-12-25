# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The record of the work as a file beside builder.bat (builder_log.txt)."""
import ctypes
import os
import platform
import re
import shutil
import time

NAME = "builder_log.txt"
SIZE_MAX = 8 << 20


class _Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (n, ctypes.c_uint64) for n in ("total", "free", "page_total", "page_free", "virtual", "virtual_free", "extended")]


def memory():
    """(total, free) physical memory in GB."""
    if os.name != "nt":
        return None
    m = _Memory()
    m.length = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    return m.total / (1 << 30), m.free / (1 << 30)


def room(folder):
    """the memory and the disk space at this moment, as a line."""
    m, parts = memory(), []
    if m:
        parts.append("memory %.1f GB, %.1f GB free" % m)
    try:
        parts.append("disk %.0f GB free" % (shutil.disk_usage(folder).free / (1 << 30)))
    except OSError:
        pass
    return "; ".join(parts)


class Record:
    def __init__(self, folder):
        self.folder, self.path = folder, os.path.join(folder, NAME)
        self.file, self.inside = None, ""
        home = os.path.expanduser("~").rstrip("\\/")
        self.home = re.compile("[\\\\/]+".join(map(re.escape, re.split(r"[\\/]+", home))), re.I) if len(home) > 3 else None

    def start(self, version):
        """a new run."""
        self.close()
        try:
            new = not os.path.isfile(self.path) or os.path.getsize(self.path) > SIZE_MAX
            self.file = open(self.path, "w" if new else "a", encoding="utf-8")
        except OSError:
            self.file = None
        if self.file is not None and not new:
            self.write("")
        self.write("######## NEVER END LOVE PLUS %s  %s" % (version, time.strftime("%Y-%m-%d")))
        self.write("Windows %s; %s processors; %s" % (platform.version(), os.cpu_count(), room(self.folder)))

    def phase(self, name):
        self.inside = ""
        self.write("== %s" % name)

    def line(self, text):
        """a tool's line."""
        if text.startswith(".. "):
            self.inside = text
        else:
            self.inside = ""
            self.write(text)

    def end(self, code, crashed):
        """the phase's process ended."""
        if self.inside:
            self.write(self.inside)
        self.inside = ""
        self.write("== exit %s%s; %s" % ("0x%08X" % (code & 0xFFFFFFFF) if crashed or not 0 <= code < 256 else code,
                                          " (ended suddenly)" if crashed else "", room(self.folder)))

    def write(self, text):
        if self.file is None:
            return
        if self.home:
            text = self.home.sub("~", text)
        try:
            self.file.write("%s %s\n" % (time.strftime("%H:%M:%S"), text) if text.strip() else "\n")
            self.file.flush()
        except (OSError, ValueError):
            self.file = None

    def close(self):
        if self.file is not None:
            self.file.close()
            self.file = None
