# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Tool processes side by side within the machine's free memory."""
import contextlib
import os
import threading
import time

RESERVE_MB = 1024
POLL_S = 2.0


def free_mb():
    """the machine's free (available) physical memory in MB."""
    if os.name == "nt":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        s = Status()
        s.dwLength = ctypes.sizeof(Status)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return s.ullAvailPhys // (1 << 20)
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // (1 << 20)


class Slots:
    """at most `limit` holders at once within the memory free when it was made, by run()'s rule."""

    def __init__(self, limit, free=free_mb):
        self.limit, self.free = limit, free
        self.budget = free() - RESERVE_MB
        self.held = []
        self.cond = threading.Condition()

    @contextlib.contextmanager
    def hold(self, peak_mb):
        with self.cond:
            while self.held and not (len(self.held) < self.limit and sum(self.held) + peak_mb <= self.budget
                                     and self.free() >= peak_mb + RESERVE_MB):
                self.cond.wait(POLL_S)
            self.held.append(peak_mb)
        try:
            yield
        finally:
            with self.cond:
                self.held.remove(peak_mb)
                self.cond.notify_all()


def graph(jobs):
    """jobs {name: (names, fn)} -> {name: fn()}: each fn starts, in the order of `jobs`, once the jobs it names have ended (names that are no job count as done)."""
    results, errors, running, todo = {}, [], {}, list(jobs)
    cond = threading.Condition()

    def body(name, fn):
        try:
            r = fn()
            with cond:
                results[name] = r
        except BaseException as e:
            with cond:
                errors.append(e)
        with cond:
            del running[name]
            cond.notify_all()

    with cond:
        while todo or running:
            ready = [] if errors else [n for n in todo if all(a in results or a not in jobs for a in jobs[n][0])]
            for n in ready:
                todo.remove(n)
                running[n] = threading.Thread(target=body, args=(n, jobs[n][1]), name=n, daemon=True)
                running[n].start()
            if errors:
                todo = []
            elif todo and not running and not ready:
                raise ValueError("jobs that wait for each other: %s" % ", ".join(todo))
            if running:
                cond.wait(1.0)
    if errors:
        raise errors[0]
    return results


def run(jobs, log=print, limit=3, free=free_mb):
    """the jobs [(label, peak_mb, fn(log))] -> their results in order."""
    jobs = list(jobs)
    results = [None] * len(jobs)
    errors = []
    running = {}
    lock = threading.Lock()
    budget = free() - RESERVE_MB
    log("parallel: %d jobs, at most %d at once, %d MB free for them" % (len(jobs), limit, max(0, budget)))

    def start(i):
        label, peak, fn = jobs[i]

        def job_log(line):
            with lock:
                log("[%s] %s" % (label, line))

        def body():
            try:
                results[i] = fn(job_log)
            except BaseException as e:
                errors.append((i, e))

        t = threading.Thread(target=body, name=label, daemon=True)
        running[i] = (t, peak)
        t.start()

    todo = list(range(len(jobs)))
    while todo or running:
        for i, (t, _) in list(running.items()):
            if not t.is_alive():
                t.join()
                del running[i]
        if errors:
            todo = []
        elif todo and len(running) < limit:
            peak = jobs[todo[0]][1]
            held = sum(p for _, p in running.values())
            if not running or (held + peak <= budget and free() >= peak + RESERVE_MB):
                start(todo.pop(0))
                continue
        if running:
            time.sleep(POLL_S if todo else 0.2)
    if errors:
        raise errors[0][1]
    return results
