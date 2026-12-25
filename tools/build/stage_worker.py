# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""A worker process of the build cache's stage groups (tools/build/build_cache.py, Cache.run_many)."""
import importlib
import os
import pickle
import sys
import time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tool_dirs
import trace_io


def main(argv):
    with open(argv[0], "rb") as f:
        job = pickle.load(f)
    trace_io.set_out(job["out"])
    ignore = job["ignore"]
    fill_paths = {}
    if job["fill"]:
        mod, fn, args = job["fill"]
        with trace_io.Trace(ignore) as trace:
            getattr(importlib.import_module(mod), fn)(*args)
        fill_paths = trace.paths()
    mod, fn = job["call"]
    call = getattr(importlib.import_module(mod), fn)
    out = []
    for name, args in job["stages"]:
        print("> %s" % name, flush=True)
        t0 = time.time()
        with trace_io.Trace(ignore) as trace:
            result = call(*args)
        out.append({"result": pickle.dumps(result, 4), "paths": trace.paths(), "seconds": round(time.time() - t0, 1),
                    "peak_mb": trace_io.peak_mb()})
    with open(argv[1] + ".tmp", "wb") as f:
        pickle.dump({"fill": fill_paths, "stages": out}, f, 4)
    os.replace(argv[1] + ".tmp", argv[1])


if __name__ == "__main__":
    main(sys.argv[1:])
