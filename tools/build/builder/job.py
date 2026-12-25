# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""A Windows job object for the build's processes."""
import ctypes
import os

KILL_ON_CLOSE, EXTENDED_LIMITS = 0x2000, 9
TERMINATE_AND_QUOTA = 0x0101
AWAKE, NORMAL = 0x80000001, 0x80000000


class _Basic(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32),
                ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t), ("processes", ctypes.c_uint32),
                ("affinity", ctypes.c_size_t), ("priority", ctypes.c_uint32), ("scheduling", ctypes.c_uint32)]


class _Extended(ctypes.Structure):
    _fields_ = [("basic", _Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


class Job:
    def __init__(self, pid):
        """the running process pid and everything it starts from now on."""
        self.handle = None
        if os.name != "nt":
            return
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = k.OpenProcess.restype = ctypes.c_void_p
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        job = k.CreateJobObjectW(None, None)
        limits = _Extended()
        limits.basic.flags = KILL_ON_CLOSE
        k.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
        process = k.OpenProcess(TERMINATE_AND_QUOTA, 0, pid)
        if process and k.AssignProcessToJobObject(job, process):
            self.handle = job
        else:
            k.CloseHandle(job)
        if process:
            k.CloseHandle(process)

    def end(self):
        """every process of the job ends now."""
        if not self.handle:
            return False
        self.k.TerminateJobObject(self.handle, 1)
        self.close()
        return True

    def close(self):
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None


def stay_awake(on):
    """the PC does not go to sleep while the mod is made."""
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(AWAKE if on else NORMAL))
