# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Content-hash cache of the stages of tools/build/build_all.py."""
import os
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import contextlib
import hashlib
import json
import pickle
import re
import shutil
import site
import stat
import tempfile
import threading
import time
from importlib import metadata

import trace_io

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
CACHE = os.path.join(local_paths.WORK, "build_cache")
FORMAT = 2
LIBRARIES = ("Pillow", "numpy", "scipy", "UnityPy", "opencv-python", "fugashi", "unidic-lite", "pykakasi")


def _environment():
    """the Python version and each of LIBRARIES' versions ('-' when not installed)."""
    out = {"python": "%d.%d.%d" % sys.version_info[:3]}
    for lib in LIBRARIES:
        try:
            out[lib] = metadata.version(lib)
        except metadata.PackageNotFoundError:
            out[lib] = "-"
    return out


ENVIRONMENT = _environment()
KEEP = 3
LOCK_STALE = 3 * 3600
MTIME_GRAIN = 3 * 10 ** 9
TOOL_DIRS = [d for d in [os.path.join(tool_dirs.TOOLS, d) for d in ("arcade", "editor", "tts")] +
             [os.path.normpath(d) for d in tool_dirs.DIRS] if os.path.isdir(d)]
ALWAYS = (os.path.join(HERE, "build_all.py"), os.path.abspath(__file__), os.path.join(HERE, "trace_io.py"),
          os.path.join(HERE, "traced_run.py"))

MEMO_CONTAINERS = {
    "every_outfit": ("_packs",),
    "every_head": ("_hairs", "_hair_rules", "_head_surface", "_ombre_rules", "_ombre_cache", "_ha1"),
    "every_comm": ("_bundle_cache",),
    "every_skin": ("_OFFS",),
    "every_sounds": ("_USND",),
    "vr_adapt": ("_POSES",),
    "vr_motions": ("_ctx",),
    "date_command_reactions": ("_nlpp_files",),
    "lipsync": ("_mel_cache",),
    "catalog": ("_mem",),
    "pipeline": ("_mem",),
    "voicemodel": ("_fp_memo",),
}
MEMO_VALUES = {
    "compile": ("_CONSTS", "_FUNCS"),
    "room3d": ("_presets",),
    "date_command_reactions": ("_motion_names",),
    "today_framing": ("_cams", "_pool"),
}

IMPORT_RE = re.compile(r"^[ \t]*(?:from[ \t]+(\.*[\w.]*)[ \t]+import[ \t]+\(?([\w., \t]+)|import[ \t]+([\w., \t]+))",
                       re.M)


def _pid_alive(pid):
    """whether process `pid` still runs (a process that cannot be opened for lack of rights runs)."""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return ctypes.get_last_error() == 5
    code = ctypes.c_ulong()
    try:
        return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259
    finally:
        k.CloseHandle(h)


class CacheError(Exception):
    pass


_norm = trace_io.norm


def _tool_rel(path):
    """a tool source's name in a stage key: relative to the repo (an add-on's: its absolute path when it is on another drive)."""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return os.path.normpath(path)


def _sha1(data):
    return hashlib.sha1(data).hexdigest()


def canonical(value):
    """a stage key value as JSON data that is the same for equal values however they were made (unlike a pickle): bytes and numpy arrays by their sha1, dicts by sorted items."""
    if isinstance(value, (bytes, bytearray)):
        return "sha1:" + _sha1(bytes(value))
    if hasattr(value, "tobytes") and hasattr(value, "dtype"):
        return "array:%s:%s:%s" % (value.dtype.str, getattr(value, "shape", ()), _sha1(value.tobytes()))
    if isinstance(value, dict):
        return sorted(([canonical(k), canonical(v)] for k, v in value.items()), key=json.dumps)
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [canonical(v) for v in value]
        return sorted(items, key=json.dumps) if isinstance(value, (set, frozenset)) else items
    if isinstance(value, str) and os.path.isabs(value):
        return trace_io.name(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise CacheError("a stage key cannot hold %r" % type(value))


def reset_memos():
    """empty the tool modules' memos (MEMO_CONTAINERS, MEMO_VALUES) that are loaded."""
    for mod, names in MEMO_CONTAINERS.items():
        m = sys.modules.get(mod)
        for n in names:
            if hasattr(getattr(m, n, None), "clear"):
                getattr(m, n).clear()
    for mod, names in MEMO_VALUES.items():
        m = sys.modules.get(mod)
        for n in names:
            if hasattr(m, n):
                setattr(m, n, None)


Trace = trace_io.Trace


class Cache:
    """the stage cache of one build into `out` (see the module docstring)."""

    def __init__(self, out, log=print, clean=False, root=CACHE):
        self.out = os.path.abspath(out)
        trace_io.set_out(self.out)
        self.log = log
        self.clean = clean
        self.root = root
        self.ran, self.reused = [], []
        self._hashes = {}
        self._folders = None
        self._folders_lock = threading.Lock()
        self._closures = {}
        self._index = None
        self._group, self._group_inputs = None, {}
        self._extra = None
        self._tool_peak = 0
        self._lock = os.path.join(root, "build.lock")
        try:
            self._known = json.load(open(os.path.join(root, "files.json"), encoding="utf-8"))
        except (OSError, ValueError):
            self._known = {}
        self._ignore = [self.out, root, tempfile.gettempdir(), sys.prefix, sys.base_prefix, sys.exec_prefix,
                        site.getusersitepackages()]


    def _lock_held(self):
        """the lock file is there, younger than LOCK_STALE and its process still runs."""
        if not os.path.exists(self._lock) or time.time() - os.path.getmtime(self._lock) >= LOCK_STALE:
            return False
        try:
            with open(self._lock, encoding="utf-8") as f:
                pid = int(f.read().split()[0])
        except (OSError, ValueError, IndexError):
            return True
        return _pid_alive(pid)

    def __enter__(self):
        os.makedirs(self.root, exist_ok=True)
        if self._lock_held():
            raise CacheError("another build is running (or crashed): %s; delete it if no build runs" % self._lock)
        with open(self._lock, "w") as f:
            f.write("%d %s %s" % (os.getpid(), time.strftime("%Y-%m-%d %H:%M:%S"), self.out))
        return self

    def __exit__(self, exc_type, *exc):
        try:
            self._save_hashes()
            if exc_type is None:
                self._collect()
        finally:
            os.remove(self._lock)
        return False

    def summary(self):
        return "build cache: %d stages reused, %d run%s" % (
            len(self.reused), len(self.ran), (" (" + ", ".join(self.ran) + ")") if self.ran else "")


    @contextlib.contextmanager
    def listings(self):
        """inside, a file's size and time come from one listing of its folder, made when a file of it is first asked for (a stat of each file costs milliseconds on a USB drive, and the derived steps have 200 000 of them)."""
        self._folders = {}
        try:
            yield
        finally:
            self._folders = None

    def forget(self, paths):
        folders = {os.path.dirname(_norm(p)) for p in paths} if self._folders is not None else ()
        with self._folders_lock:
            for folder in folders:
                while os.path.dirname(folder) != folder:
                    self._folders.pop(folder, None)
                    folder = os.path.dirname(folder)

    @staticmethod
    def _listing(folder):
        names = {}
        try:
            with os.scandir(folder) as it:
                for e in it:
                    st = e.stat()
                    names[os.path.normcase(e.name)] = (e.is_dir(), st.st_size, st.st_mtime_ns)
        except OSError:
            pass
        return names

    def _stat(self, p):
        """(is a folder, size, mtime in ns) of a normalized path, None when it is missing."""
        if self._folders is not None and os.path.dirname(p) != p:
            folder, name = os.path.split(p)
            with self._folders_lock:
                names = self._folders.get(folder)
                if names is None:
                    names = self._folders[folder] = self._listing(folder)
            return names.get(name)
        try:
            st = os.stat(p)
        except OSError:
            return None
        return stat.S_ISDIR(st.st_mode), st.st_size, st.st_mtime_ns

    def file_state(self, path):
        """sha1 of a file, 'dir' for a folder, None for a missing path."""
        p = _norm(path)
        st = self._stat(p)
        if st is None:
            return None
        if st[0]:
            return "dir"
        sig = list(st[1:])
        known = self._known.get(p) or self._hashes.get(p)
        if known and len(known) == 4 and known[:2] == sig and known[1] + MTIME_GRAIN < known[3]:
            self._hashes[p] = known
            return known[2]
        hashed_at = time.time_ns()
        h = hashlib.sha1()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
        self._hashes[p] = sig + [h.hexdigest(), hashed_at]
        return h.hexdigest()

    def _input_state(self, path, kind):
        """a file's state."""
        state = self.file_state(path)
        if state == "dir" and kind == "list":
            names = sorted(n for n in os.listdir(path) if n != "__pycache__")
            return "dir:" + _sha1("\n".join(names).encode("utf-8"))
        return state

    def _save_hashes(self):
        """files.json: the hashes known before and this build's (the derived steps and the stages look at different files)."""
        tmp = os.path.join(self.root, "files.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({**self._known, **self._hashes}, f)
        os.replace(tmp, os.path.join(self.root, "files.json"))


    def _blob(self, sha):
        return os.path.join(self.root, "blobs", sha[:2], sha)

    def _put(self, data):
        sha = _sha1(data)
        path = self._blob(sha)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "wb") as f:
                f.write(data)
            os.replace(path + ".tmp", path)
        return sha

    def _put_file(self, src):
        sha = self.file_state(src)
        path = self._blob(sha)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.copyfile(src, path + ".tmp")
            os.replace(path + ".tmp", path)
        return sha

    def _restore(self, sha, dst):
        """dst holds blob `sha` (copied unless it already does)."""
        if self.file_state(dst) == sha:
            return
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(self._blob(sha), dst)
        st = os.stat(dst)
        self._hashes[_norm(dst)] = [st.st_size, st.st_mtime_ns, sha, time.time_ns()]


    def _module_index(self):
        """{module name: [source files]} of the tool folders and the python folders of the add-ons in use (tools/build/addons.py) (a package: all its files)."""
        if self._index is None:
            import addons
            self._index = {}
            for d in TOOL_DIRS + addons.python_dirs():
                for f in sorted(os.listdir(d)):
                    p = os.path.join(d, f)
                    if f.endswith(".py"):
                        self._index.setdefault(f[:-3], []).append(p)
                    elif os.path.isfile(os.path.join(p, "__init__.py")):
                        self._index.setdefault(f, []).extend(
                            os.path.join(r, x) for r, _, fs in os.walk(p) for x in sorted(fs) if x.endswith(".py"))
        return self._index

    def _imports(self, path):
        """the tool source files `path` imports (any name that could mean several files: all of them)."""
        index = self._module_index()
        text = open(path, encoding="utf-8", errors="replace").read()
        out = []
        for frm, names, plain in IMPORT_RE.findall(text):
            if plain:
                mods = [n.split()[0].split(".")[0] for n in plain.split(",") if n.split()]
            elif frm.startswith("."):
                base = os.path.dirname(path)
                mods = [os.path.join(base, n.split()[0] + ".py") for n in names.split(",") if n.split()]
                out += [m for m in mods if os.path.exists(m)]
                mods = [frm.strip(".").split(".")[0]] if frm.strip(".") else []
            else:
                mods = [frm.split(".")[0]]
            for m in mods:
                out += index.get(m, [])
        return out

    def tool_sources(self, modules):
        """{tool source path: sha1} for the import closure of `modules` (names in the tool folders) plus build_all.py and this file (not their imports: build_all imports every tool)."""
        return self.tool_closure(modules, ALWAYS)

    def tool_closure(self, modules, also=()):
        """{tool source path: sha1} for the static import closure of `modules` and the files `also`."""
        todo = [p for m in modules for p in self._module_index().get(m, [])]
        missing = [m for m in modules if m not in self._module_index()]
        if missing:
            raise CacheError("no tool module %s" % ", ".join(missing))
        seen = set(also)
        while todo:
            p = todo.pop()
            if p in seen:
                continue
            seen.add(p)
            if p not in self._closures:
                self._closures[p] = self._imports(p)
            todo += self._closures[p]
        return {_tool_rel(p): self.file_state(p) for p in sorted(seen)}


    def run(self, name, fn, key=(), modules=(), inputs=(), outputs=None, owned=None, group=None, fill=None):
        """fn()'s result, or the stored one when nothing it depends on changed."""
        key, entry_path = self._entry_path(name, key, modules, inputs)
        hit, result = self._reuse(name, entry_path, owned)
        if hit:
            return result
        self.log("> %s" % name)
        t0 = time.time()
        if group is None or group != self._group:
            reset_memos()
            self._group, self._group_inputs = group, {}
            if fill is not None:
                with Trace(self._ignore) as trace:
                    fill()
                self._group_inputs = trace.paths()
        self._extra, self._tool_peak = {}, 0
        try:
            with Trace(self._ignore) as trace:
                result = fn()
            files = self._output_files(result, outputs, owned)
            paths = dict(self._group_inputs, **trace.paths())
            paths.update(self._extra)
        finally:
            self._extra = None
        peak = {"build": trace_io.peak_mb(), "tools": self._tool_peak}
        self._store(name, key, entry_path, round(time.time() - t0, 1), peak, paths, result, files)
        return result

    def _entry_path(self, name, key, modules, inputs):
        """-> (the key as stored, the entry's path)."""
        declared = {trace_io.name(p): self.file_state(p) for p in inputs}
        key = canonical(key)
        k = _sha1(json.dumps([FORMAT, ENVIRONMENT, name, key, self.tool_sources(modules), declared],
                             sort_keys=True).encode())
        return key, os.path.join(self.root, "stages", name.replace("/", os.sep), k + ".json")

    def _reuse(self, name, entry_path, owned):
        """-> (True, the stored result) when the entry is there and its inputs are unchanged."""
        entry = None if self.clean else self._load_entry(entry_path)
        if entry is not None and all(self._input_state(trace_io.path(p), kind) == state
                                     for p, (kind, state) in entry["inputs"].items()):
            os.utime(entry_path)
            self._restore_outputs(entry, owned)
            self.reused.append(name)
            self.log("= %s (cached)" % name)
            return True, pickle.loads(open(self._blob(entry["result"]), "rb").read())
        return False, None

    def _store(self, name, key, entry_path, seconds, peak, paths, result, files):
        entry = {"name": name, "key": key, "seconds": seconds, "peak_mb": peak,
                 "inputs": {trace_io.name(p): [kind, self._input_state(p, kind)] for p, kind in sorted(paths.items())},
                 "result": self._put(pickle.dumps(result, 4)),
                 "files": {os.path.relpath(p, self.out): self._put_file(p) for p in files}}
        os.makedirs(os.path.dirname(entry_path), exist_ok=True)
        with open(entry_path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(entry, f, indent=0, sort_keys=True)
        os.replace(entry_path + ".tmp", entry_path)
        self.ran.append(name)
        self.log("< %s: %.1f s, peak %s MB (tools %d)" % (name, seconds, peak["build"], peak["tools"]))

    def run_many(self, stages, call, modules=(), group=None, fill=None, jobs=3, peak_mb=1500):
        """the stages [(name, key, args)] of one memo group, each call(*args) with call = (module, function) and args picklable."""
        import parallel
        import tool_run
        results, todo = [None] * len(stages), []
        for i, (name, key, args) in enumerate(stages):
            key, entry_path = self._entry_path(name, key, modules, ())
            hit, result = self._reuse(name, entry_path, None)
            if hit:
                results[i] = result
            else:
                todo.append((i, name, key, entry_path, args))
        if not todo:
            return results
        n = min(jobs, len(todo))
        shares = [todo[j::n] for j in range(n)]
        tmp = tempfile.mkdtemp(prefix="lpdlc_stages_")
        worker = os.path.join(HERE, "stage_worker.py")

        def run_worker(job_file, result_file, log):
            p = tool_run.popen([sys.executable, "-u", "-X", "utf8", worker, job_file, result_file])
            code, tail = tool_run.stream(p, log)
            if code != 0:
                raise CacheError("stage worker failed (exit code %s): %s" % (code, " / ".join(tail[-3:])))
            with open(result_file, "rb") as f:
                return pickle.load(f)

        try:
            work = []
            for j, share in enumerate(shares):
                job_file, result_file = os.path.join(tmp, "job%d.pkl" % j), os.path.join(tmp, "result%d.pkl" % j)
                with open(job_file, "wb") as f:
                    pickle.dump({"out": self.out, "ignore": self._ignore, "call": tuple(call), "fill": fill,
                                 "stages": [(name, args) for _, name, _, _, args in share]}, f, 4)
                work.append(("%s %d/%d" % (group or call[1], j + 1, n), peak_mb,
                             lambda log, a=job_file, b=result_file: run_worker(a, b, log)))
            outs = parallel.run(work, self.log, limit=jobs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        for share, out in zip(shares, outs):
            for (i, name, key, entry_path, _), st in zip(share, out["stages"]):
                result = pickle.loads(st["result"])
                self._store(name, key, entry_path, st["seconds"], {"build": st["peak_mb"], "tools": 0},
                            dict(out["fill"], **st["paths"]), result, [])
                results[i] = result
        self._group = None
        return results

    def add_inputs(self, read=(), listed=(), peak_mb=None):
        """inputs of the running stage that another process read (tools/build/tool_run.py): absolute paths."""
        if self._extra is None:
            raise CacheError("add_inputs outside a stage")
        self._tool_peak = max(self._tool_peak, peak_mb or 0)
        ignore = tuple(os.path.join(_norm(p), "") for p in self._ignore)
        for kind, paths in (("read", read), ("list", listed)):
            for p in trace_io.kept(paths):
                q = _norm(p)
                if not q.startswith(ignore) and not q.endswith((".py", ".pyc", ".pyd")):
                    self._extra.setdefault(q, kind)

    @staticmethod
    def _load_entry(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _output_files(self, result, outputs, owned):
        files = list(outputs(result)) if outputs else []
        if owned:
            files += [os.path.join(r, f) for r, _, fs in os.walk(owned) for f in sorted(fs)]
        for p in files:
            if not _norm(p).startswith(os.path.join(_norm(self.out), "")):
                raise CacheError("stage output %s is not under the output folder %s" % (p, self.out))
        return files

    def _restore_outputs(self, entry, owned):
        for rel, sha in entry["files"].items():
            self._restore(sha, os.path.join(self.out, rel))
        if owned:
            want = {_norm(os.path.join(self.out, rel)) for rel in entry["files"]}
            for r, _, fs in os.walk(owned):
                for f in fs:
                    if _norm(os.path.join(r, f)) not in want:
                        os.remove(os.path.join(r, f))


    def _collect(self):
        """keep the KEEP newest entries per stage name, delete blobs no entry uses."""
        used = set()
        for r, _, fs in os.walk(os.path.join(self.root, "stages")):
            entries = sorted((os.path.join(r, f) for f in fs if f.endswith(".json")), key=os.path.getmtime,
                             reverse=True)
            for p in entries[KEEP:]:
                os.remove(p)
            for p in entries[:KEEP]:
                e = self._load_entry(p) or {}
                used.add(e.get("result"))
                used.update(e.get("files", {}).values())
        removed = 0
        for r, _, fs in os.walk(os.path.join(self.root, "blobs")):
            for f in fs:
                if f not in used:
                    os.remove(os.path.join(r, f))
                    removed += 1
        if removed:
            self.log("build cache: %d unused blobs removed" % removed)
