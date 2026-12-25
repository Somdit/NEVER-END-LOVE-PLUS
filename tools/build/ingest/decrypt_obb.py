# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Runs tools/every/ui/every_decrypt.py (bundles, localization, font) on one work folder."""
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "every", "ui"))
sys.path.insert(0, os.path.join(ROOT, "tools", "every", "client"))


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    work = os.path.abspath(argv[0])
    import lpe
    import every_decrypt
    lpe.XAPK = os.path.join(work, "apk", "jp.konami.loveplusevery.apk")
    every_decrypt.OUT = os.path.join(work, "every_decrypted")
    every_decrypt.BINDATA = os.path.join(work, "bindata")
    every_decrypt.main([])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
