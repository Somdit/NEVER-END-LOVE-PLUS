# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Run a tool script under the build's file-access trace, in whatever Python runs this file."""
import json
import os
import runpy
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
import trace_io


def memory_job():
    """Windows: a job object holding this process and the ones it starts (with the limit of LPDLC_MEM_LIMIT_MB per process) -> a function that returns the largest commit of any of them in MB."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.GetCurrentProcess.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job = k.CreateJobObjectW(None, None)
    if not job:
        return None
    info = Extended()
    limit = int(os.environ.get("LPDLC_MEM_LIMIT_MB") or 0)
    if limit:
        info.Basic.LimitFlags = 0x100
        info.ProcessMemoryLimit = limit << 20
    if not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) or \
            not k.AssignProcessToJobObject(job, k.GetCurrentProcess()):
        return None

    def peak():
        q = Extended()
        if not k.QueryInformationJobObject(job, 9, ctypes.byref(q), ctypes.sizeof(q), None):
            return None
        return round(q.PeakProcessMemoryUsed / (1 << 20))
    return peak


def main(argv):
    if "--" not in argv or len(argv) < 3:
        print(__doc__)
        return 2
    sep = argv.index("--")
    opts, cmd = argv[:sep], argv[sep + 1:]
    out, ignore, journal = opts[0], [], None
    i = 1
    while i < len(opts):
        if opts[i] == "--ignore" and i + 1 < len(opts):
            ignore.append(opts[i + 1])
            i += 2
        elif opts[i] == "--journal" and i + 1 < len(opts):
            journal = opts[i + 1]
            i += 2
        else:
            print("unknown option %s" % opts[i])
            return 2
    script = os.path.abspath(cmd[0])
    sys.argv = [script] + cmd[1:]
    sys.path.insert(0, os.path.dirname(script))
    code = 0
    import site
    own = [sys.prefix, sys.base_prefix, sys.exec_prefix, site.getusersitepackages()]
    peak = memory_job()
    trace = trace_io.Trace(ignore + own + [os.path.dirname(os.path.abspath(out))], journal)
    with trace:
        try:
            runpy.run_path(script, run_name="__main__")
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
            if not isinstance(e.code, (int, type(None))):
                print(e.code, file=sys.stderr)
        except BaseException:
            traceback.print_exc()
            code = 1
    sys.stdout.flush()
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"read": sorted(trace.read - trace.written), "listed": sorted(trace.listed - trace.written),
                   "written": sorted(trace.written), "code": code, "peak_mb": peak() if peak else None}, f)
    os.replace(tmp, out)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
