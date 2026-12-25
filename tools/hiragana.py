# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Readings of Japanese text through the separate filter program tools/kana/hira_filter.py."""
import json
import os
import subprocess

import pythons

FILTER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kana", "hira_filter.py")


class Reader:
    def __init__(self):
        self.p = subprocess.Popen(pythons.command("3.10") + ["-u", FILTER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, encoding="utf-8")

    def __call__(self, text):
        self.p.stdin.write(json.dumps(text, ensure_ascii=False) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise SystemExit("%s stopped (exit code %s)" % (FILTER, self.p.wait()))
        return json.loads(line)
