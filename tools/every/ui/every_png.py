# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The pictures of EVERY's decrypted bundles that the build reads, as PNG."""
import json
import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import every_decrypt


def main(groups):
    if not groups:
        raise SystemExit(__doc__)
    with open(os.path.join(every_decrypt.OUT, "inventory.json"), encoding="utf-8") as f:
        names = [b["name"] for b in json.load(f)["bundles"]]
    for group in groups:
        own = [n for n in names if os.path.dirname(n) == group]
        if not own:
            raise SystemExit("no decrypted bundle in %s" % group)
        n = sum(every_decrypt.export_png(every_decrypt.quiet_load(os.path.join(every_decrypt.OUT, "bundles", b)), group)
                for b in own)
        print("%s: %d bundles, %d pictures written" % (group, len(own), n))


if __name__ == "__main__":
    main(sys.argv[1:])
