# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Reads the spoken lines of the arcade scripts."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import out
from scripts import iter_scripts

SPEAKER = re.compile(r"^\s*【/?([^】]*)】\s*$")
CSPEAKER = re.compile(r"^\s*#\s*【?/([^】#]*)】\s*$")
VOICE = re.compile(r"^\s*@(voicePlay|voiceAdd)\s+([^,\s#]+)[^#]*(?:#+\s*(.*))?$")


def parse(text):
    """Yield (kind, speaker, voices, text) for one script."""
    voices = []
    speaker = None
    kind = None
    buf = []
    out_rows = []
    pending = ""

    def flush():
        nonlocal voices, pending
        if speaker is not None and buf:
            out_rows.append((kind, speaker, voices, "\n".join(buf)))
            voices = []

    for raw in text.splitlines():
        line = raw.rstrip()
        m = SPEAKER.match(line)
        c = CSPEAKER.match(line) if not m else None
        if m or c:
            flush()
            speaker, buf = (m or c).group(1), []
            kind = "text" if m else "comment"
            continue
        if speaker is not None:
            s = line.strip()
            if kind == "text":
                if s and s[0] not in "@#:":
                    buf.append(s)
                    continue
            else:
                body = s.lstrip("#").strip()
                if s.startswith("#") and body and not set(body) <= set("-=*"):
                    buf.append(body)
                    continue
            flush()
            speaker, buf = None, []
        m = VOICE.match(line)
        if m:
            if m.group(1) == "voicePlay":
                if voices and not (len(voices) == 1 and voices[0] == "EVS"):
                    out_rows.append(("voice-only", "", voices, pending))
                voices = []
                pending = ""
            voices.append(m.group(2))
            if m.group(3):
                pending = (pending + " " + m.group(3).strip()).strip()
    flush()
    if voices:
        out_rows.append(("voice-only", "", voices, pending))
    return out_rows


def main():
    n = 0
    with open(out("lines.tsv"), "w", encoding="utf-8") as f:
        f.write("archive\tfile\tkind\tspeaker\tvoice\ttext\n")
        for stem, name, text in iter_scripts():
            for kind, spk, voices, t in parse(text):
                f.write("%s\t%s\t%s\t%s\t%s\t%s\n" % (
                    stem, name, kind, spk, "+".join(voices),
                    t.replace("\t", " ").replace("\n", "\\n")))
                n += 1
    print("%d rows -> %s" % (n, out("lines.tsv")))


if __name__ == "__main__":
    main()
