# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The file-access trace of a build stage, and the names under which the stage cache stores the paths it saw."""
import builtins
import io
import os
import pathlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))


def norm(path):
    return os.path.normcase(os.path.abspath(os.fsdecode(path)))


_OUT = []


def set_out(folder):
    """the output folder of the running build: paths under it are named out:<rel>."""
    global _ROOTS
    _OUT[:] = [folder] if folder else []
    _ROOTS = None


def roots():
    """[(prefix, root)] in matching order: the deepest root first (the output folder and the arcade dump can lie inside the work folder, the work folder inside the repo)."""
    import local_paths
    out = [("out", f) for f in _OUT] + [("work", local_paths.WORK), ("arcade", local_paths.ARCADE),
                                        ("repo", ROOT)]
    out = [(k, os.path.join(norm(r), "")) for k, r in out]
    return sorted(out, key=lambda kr: -len(kr[1]))


_ROOTS = None


def name(path):
    """the stored name of a path (see the module docstring)."""
    global _ROOTS
    if _ROOTS is None:
        _ROOTS = roots()
    p = norm(path)
    for prefix, root in _ROOTS:
        if p.startswith(root) or p + os.sep == root:
            return "%s:%s" % (prefix, p[len(root):].replace(os.sep, "/"))
    return p


def peak_mb():
    """the largest memory this process has committed so far, in MB (None off Windows)."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes as w

    class Counters(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("PageFaultCount", w.DWORD)] + [(n, ctypes.c_size_t) for n in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
            "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = w.HANDLE
    k.K32GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]
    if not k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb):
        return None
    return round(c.PeakPagefileUsage / (1 << 20))


def kept(paths):
    """the paths of a trace a stage depends on: a path outside the roots that does not exist was a lookup (a library searching the PATH folders for a program or a DLL), not an input."""
    return [p for p in paths if name(p) != norm(p) or os.path.exists(p)]


def path(stored):
    """the path a stored name stands for here."""
    global _ROOTS
    if _ROOTS is None:
        _ROOTS = roots()
    prefix, sep, rest = stored.partition(":")
    for k, root in _ROOTS:
        if sep and prefix == k:
            return os.path.join(root, *rest.split("/")) if rest else root[:-1]
    return stored


def fs_order(names, key=None):
    """names (str or bytes) sorted as NTFS lists them: compared upper-cased."""
    key = key or (lambda n: n)
    return sorted(names, key=lambda n: (key(n).upper(), key(n)))


class _SortedScandir:
    """os.scandir's iterator with its entries in fs_order (a context manager, as os.scandir's)."""

    def __init__(self, it):
        with it:
            self.entries = iter(fs_order(it, key=lambda e: e.name))

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.entries)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def close(self):
        self.entries = iter(())


class Trace:
    """records the paths read, listed, stat'ed and written while installed (a context manager)."""

    def __init__(self, ignore, journal=None):
        self.ignore = tuple(os.path.join(norm(p), "") for p in ignore)
        self.read, self.listed, self.written = set(), set(), set()
        self.saved = None
        self.journal = open(journal, "a", encoding="utf-8", buffering=1) if journal else None

    def _note(self, bucket, path):
        if isinstance(path, int):
            return
        try:
            p = norm(path)
        except (TypeError, ValueError):
            return
        if not p.startswith(self.ignore) and not p.endswith((".py", ".pyc", ".pyd")):
            if self.journal is not None and bucket is self.written and p not in bucket:
                self.journal.write(p + "\n")
            bucket.add(p)

    def __enter__(self):
        o = self.saved = {"open": builtins.open, "listdir": os.listdir, "scandir": os.scandir, "stat": os.stat,
                          "replace": os.replace, "rename": os.rename}
        tests = ("exists", "isfile", "isdir", "lexists")
        for t in tests:
            o[t] = getattr(os.path, t)

        def traced_test(name):
            def test(path):
                self._note(self.read, path)
                return o[name](path)
            return test

        def traced_open(file, mode="r", *a, **kw):
            self._note(self.written if any(c in mode for c in "wax+") else self.read, file)
            try:
                return o["open"](file, mode, *a, **kw)
            except FileNotFoundError:
                if not any(c in mode for c in "wax") or not name(os.path.dirname(norm(file))).startswith(("work:", "out:")):
                    raise
            make_folder(os.path.dirname(norm(file)))
            return o["open"](file, mode, *a, **kw)

        def make_folder(folder):
            try:
                os.mkdir(folder)
            except FileExistsError:
                pass
            except FileNotFoundError:
                make_folder(os.path.dirname(folder))
                make_folder(folder)

        def traced_listdir(path="."):
            self._note(self.listed, path)
            return fs_order(o["listdir"](path))

        def traced_scandir(path="."):
            self._note(self.listed, path)
            return _SortedScandir(o["scandir"](path))

        def traced_stat(path, *a, **kw):
            self._note(self.read, path)
            return o["stat"](path, *a, **kw)

        def traced_replace(src, dst, *a, **kw):
            self._note(self.written, dst)
            return o["replace"](src, dst, *a, **kw)

        def traced_rename(src, dst, *a, **kw):
            self._note(self.written, dst)
            return o["rename"](src, dst, *a, **kw)
        builtins.open = io.open = traced_open
        os.listdir, os.scandir, os.stat = traced_listdir, traced_scandir, traced_stat
        os.replace, os.rename = traced_replace, traced_rename
        for t in tests:
            setattr(os.path, t, traced_test(t))
        return self

    def __exit__(self, *exc):
        o = self.saved
        builtins.open = io.open = o["open"]
        os.listdir, os.scandir, os.stat = o["listdir"], o["scandir"], o["stat"]
        os.replace, os.rename = o["replace"], o["rename"]
        for t in ("exists", "isfile", "isdir", "lexists"):
            setattr(os.path, t, o[t])
        if self.journal is not None:
            self.journal.close()
        return False

    def paths(self):
        """{path: 'list' or 'read'} of the stage's inputs (written files left out)."""
        out = {p: "read" for p in kept(self.read - self.written)}
        out.update({p: "list" for p in kept(self.listed - self.written)})
        return out
