# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Lists the classes and fields of EVERY's program."""
import os
import subprocess
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths

W = local_paths.WORK
EXE = os.path.join(W, "tools", "Il2CppDumper", "Il2CppDumper.exe")
SO = os.path.join(W, "apk", "lib_arm64-v8a_libil2cpp.so")
META = os.path.join(W, "apk", "assets_bin_Data_Managed_Metadata_global-metadata.dat")
OUT = os.path.join(W, "dump")
FILES = ("dump.cs", "script.json", "il2cpp.h", "stringliteral.json")


def main():
    if not os.path.isfile(EXE):
        raise SystemExit("Il2CppDumper is missing: py tools/build/fetch_tools.py il2cppdumper")
    os.makedirs(OUT, exist_ok=True)
    for f in FILES:
        if os.path.exists(os.path.join(OUT, f)):
            os.remove(os.path.join(OUT, f))
    r = subprocess.run([EXE, SO, META, OUT], cwd=os.path.dirname(EXE), stdin=subprocess.DEVNULL)
    missing = [f for f in FILES if not os.path.isfile(os.path.join(OUT, f))]
    if r.returncode or missing:
        raise SystemExit("Il2CppDumper failed (exit %d, missing %s)" % (r.returncode, ", ".join(missing)))


if __name__ == "__main__":
    main()
