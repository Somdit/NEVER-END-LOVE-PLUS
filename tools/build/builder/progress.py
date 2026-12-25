# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""How far the build is, from the lines its tools print, and what is being made."""
import json
import os
import re
import sys

TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage_times.json")
PHASES = ("Ingest", "Cards", "Build", "Install")
ENDS = (re.compile(r"^(<) (\S+): ([\d.]+) s"), re.compile(r"^(=) (\S+) \("), re.compile(r"^ +(plugin/\w+) took ([\d.]+) s"))
INSIDE = re.compile(r"^\.\. (.+?) (\d+)/(\d+) (MB|files)$")
STARTS = re.compile(r"^(?:\[\S+ \d+/\d+\] +)?> (\S+)")
NOW = (("ingest/nlpp|derive/nlpp|derive/code_|derive/lpac", "w_read_nlpp"), ("ingest/|derive/(il2cpp|masters|every_(png|index|streams|scripts)|sprite)", "w_read_every"),
       ("every_head|derive/(faces|every_head|girl_model|lipsync)", "w_heads"), ("outfits|package/new_parts|derive/outfit|plugin/(fashion|coord)", "w_outfits"),
       ("cards|derive/cards|plugin/(cards|gacha|growth|album|plan)", "w_cards"), ("derive/(card_voices|every_(voice|sound))|package/sound", "w_voices"),
       ("plugin/(school|cardpop|cmdsel|roundfx|kind|interrupt|weekly)", "w_school"), ("derive/(today|arcade)|today|plugin/today", "w_today"), ("install", "w_write"))


def kind(stage):
    """every_head/r/hair/1523 -> every_head/hair: the stages of one kind take about the same time."""
    return re.sub(r"/[rmn](?=/)|/\d+$", "", stage)


def ended(line):
    """(stage, reused, seconds) of a line that ends a stage, or None."""
    for k, pattern in enumerate(ENDS):
        m = pattern.match(line)
        if m and k == 2:
            return m.group(1), False, float(m.group(2))
        if m:
            return m.group(2), m.group(1) == "=", float(m.group(3)) if k == 0 else 0.0
    return None


def now_of(stage):
    return next((key for pattern, key in NOW if re.match(pattern, stage)), "w_other")


class Progress:
    """share: 0..1 of the whole."""

    def __init__(self, phases, clock):
        self.table = json.load(open(TABLE, encoding="utf-8"))
        self.phases = [p for p in PHASES if p in phases]
        self.whole = sum(self.table[p]["minutes"] for p in self.phases)
        self.clock, self.phase, self.before = clock, None, 0.0
        self.left, self.done, self.inside, self.worked = {}, 0.0, 0.0, 0.0
        self.key, self.started = "w_other", clock()

    def start(self, phase):
        if self.phase:
            self.before += self.table[self.phase]["minutes"]
        self.phase, self.done, self.inside = phase, 0.0, 0.0
        steps = self.table[phase]["stages"]
        total = sum(s for _n, s in steps.values()) or 1.0
        self.left = {k: [n, s / total / n] for k, (n, s) in steps.items()}
        if phase == "Install":
            self.key = "w_write"

    def line(self, text):
        m = INSIDE.match(text)
        if m:
            self.inside = int(m.group(2)) / max(1, int(m.group(3))) * self.left.get(kind(m.group(1)), (0, 0.0))[1]
            return
        m = STARTS.match(text)
        if m:
            self.key = now_of(m.group(1))
            return
        end = ended(text)
        step = self.left.get(kind(end[0])) if end else None
        if step and step[0]:
            step[0] -= 1
            self.done += step[1]
            self.inside = 0.0
            if not end[1]:
                self.worked += step[1] * self.table[self.phase]["minutes"]

    @property
    def share(self):
        here = min(1.0, self.done + self.inside) * self.table[self.phase]["minutes"] if self.phase else 0.0
        return min(1.0, (self.before + here) / self.whole)

    @property
    def minutes(self):
        """the table's minutes for what is left, at the pace of this PC once enough of it is known."""
        spent = (self.clock() - self.started) / 60.0
        pace = 1.0 if self.worked < 1.0 else max(0.4, min(5.0, spent / self.worked))
        trust = min(1.0, self.worked / 6.0)
        return max(1, int(round((1 - self.share) * self.whole * (1 + (pace - 1) * trust))))


def make(logs):
    names = {"ingest": "Ingest", "cards": "Cards", "release": "Build"}
    minutes, took, at = {p: 0.0 for p in PHASES}, {p: {} for p in PHASES}, None
    for path in logs:
        for line in open(path, encoding="utf-8", errors="replace"):
            m = re.match(r"^===== (\w+) (exit \d+ ([\d.]+) min|\d)", line)
            if m:
                at = names[m.group(1)]
                if m.group(3):
                    minutes[at] += float(m.group(3))
                continue
            end = ended(line)
            if end and at and not end[0].startswith("< plugin"):
                one = took[at].setdefault(end[0], 0.0)
                took[at][end[0]] = max(one, end[2])
    minutes["Install"] = 2.0
    out = {}
    for p in PHASES:
        kinds = {}
        for stage, s in took[p].items():
            n, t = kinds.get(kind(stage), (0, 0.0))
            kinds[kind(stage)] = (n + 1, round(t + s, 1))
        out[p] = {"minutes": round(minutes[p], 1), "stages": {k: list(kinds[k]) for k in sorted(kinds)}}
    return out


if __name__ == "__main__":
    print(json.dumps(make(sys.argv[1:]), indent=1))
