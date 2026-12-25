# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""A filter: each line of the input, a JSON string of Japanese text, comes back as a JSON string in hiragana.

    python hira_filter.py < LINES > LINES

This one file is free software under the GNU General Public License, version 3 or later
(https://www.gnu.org/licenses/gpl-3.0.html), as pykakasi is, which it uses.
"""
import json
import sys

import pykakasi


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    kks = pykakasi.kakasi()
    for line in sys.stdin:
        text = "".join(x["hira"] for x in kks.convert(json.loads(line)))
        sys.stdout.write(json.dumps(text, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
