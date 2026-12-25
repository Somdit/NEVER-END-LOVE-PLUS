# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Run a repo tool as its own process under the file-access trace (tools/build/traced_run.py), at below-normal priority, its output streamed into the build log."""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.append(os.path.dirname(HERE))
import tool_dirs
import local_paths
import pythons

BELOW_NORMAL = 0x00004000


class ToolError(Exception):
    pass


def child_env(env=None):
    e = dict(os.environ)
    e["LPDLC_WORK"] = local_paths.WORK
    e["LPDLC_WP"] = local_paths.WP
    e["LPAC_ROOT"] = local_paths.ARCADE
    e["PYTHONIOENCODING"] = "utf-8"
    for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        e.setdefault(v, "1")
    e.update(env or {})
    return e


def popen(cmd, env=None, cwd=ROOT):
    """a process at below-normal priority, stdout and stderr as one text stream."""
    kw = {"creationflags": BELOW_NORMAL} if os.name == "nt" else {"preexec_fn": lambda: os.nice(5)}
    if os.environ.get("LPDLC_PRIORITY") == "normal":
        kw = {}
    return subprocess.Popen(cmd, cwd=cwd, env=child_env(env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", **kw)


def stream(p, log, prefix="   "):
    """the process's lines into the log."""
    tail = []
    for line in p.stdout:
        line = line.rstrip()
        log(prefix + line)
        tail = (tail + [line])[-20:]
    return p.wait(), tail


def run(python, script, args=(), log=print, cache=None, env=None, ignore=(), journal=None):
    """the tool `script` (a path, or relative to the repo) with `args` -> its trace."""
    script = script if os.path.isabs(script) else os.path.join(ROOT, script)
    fd, trace_path = tempfile.mkstemp(suffix=".json", prefix="trace_")
    os.close(fd)
    cmd = pythons.command(python) + ["-u", "-X", "utf8", os.path.join(HERE, "traced_run.py"), trace_path]
    for d in ignore:
        cmd += ["--ignore", d]
    if journal:
        cmd += ["--journal", journal]
    cmd += ["--", script] + [str(a) for a in args]
    t0 = time.time()
    log("running: py %s %s %s" % (python, os.path.relpath(script, ROOT), " ".join(str(a) for a in args)))
    try:
        code, tail = stream(popen(cmd, env), log)
        try:
            with open(trace_path, encoding="utf-8") as f:
                trace = json.load(f)
        except (OSError, ValueError):
            trace = None
    finally:
        if os.path.exists(trace_path):
            os.remove(trace_path)
    if code != 0 or trace is None:
        raise ToolError("%s %s failed (exit code %s): %s" % (os.path.relpath(script, ROOT), " ".join(map(str, args)),
                                                            code, " / ".join(tail[-3:])))
    if cache is not None:
        cache.add_inputs(trace["read"], trace["listed"], trace.get("peak_mb"))
    trace["seconds"] = round(time.time() - t0, 1)
    return trace
