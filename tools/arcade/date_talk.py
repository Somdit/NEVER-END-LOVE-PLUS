# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Arcade date talk (data/img/script/date) -> inventory for the NLPP port."""
import collections
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import WORK, out

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATE_DIR = os.path.join(WORK, "script", "date")
NLPP_SRC = os.path.join(local_paths.WORK, "nlpp", "src", "script")
GIRLS = {"m": ("t", "高嶺", "tkn"), "r": ("k", "小早川", "kby"), "n": ("a", "姉ヶ崎", "ang")}
CATS = ("wait", "move", "arrive", "extend", "back", "bye")
PLAYER = "○○○○○○○○"

SPEAKER = re.compile(r"^\s*【/?([^】]*)】\s*$")
VOICE = re.compile(r"^\s*@(voicePlay|voiceAdd)\s+([^,\s#]+)\s*(?:,\s*([\d.]+))?")
CASE = re.compile(r"^\s*\[case\s+(\d+)\]")
FNAME = re.compile(r"^(\w)-(\w+?)(\d+)-(\d+)([ab]?)\.txt$")

KEYWORDS = {
    "place": r"駅|公園|部屋|お家|おうち|家|店|学校|教室|プール|海|湖|ゲームセンター|ゲーセン|"
             r"ブティック|ここ|この辺|このへん|商店街|街|道|電車|バス|映画|遊園地|神社|入ろう|着いた|到着",
    "meet": r"待ち合わせ|遅刻|遅れ|待たせ|待って|今来た|いま来た",
    "season": r"雪|雨|桜|紅葉|暑|寒|花火|梅雨|夏|冬|春|秋|クリスマス|正月|バレンタイン",
}


def girl_text(t, g):
    """Arcade placeholders -> NLPP's: her name for the player / the player's name for her."""
    t = t.replace("/n", "\n")
    t = t.replace("▲主人公二人称▲", "▲主人公＊▲")
    for k, (_, sur, _) in GIRLS.items():
        pad = "＊＊" if k == "m" else "＊"
        t = t.replace("▲%s二人称▲" % sur, "▲%s%s▲" % (sur, pad))
    return t


def parse(path):
    """-> (title comment, [beat]) with beat = (kind, speaker, voices, text, case) kind: line | choice."""
    title = ""
    beats = []
    voices = []
    speaker = None
    buf = []
    case = 0

    def flush():
        nonlocal voices, buf, speaker
        if speaker is not None and buf:
            if speaker == "主人公" and all(x.startswith("◆") for x in buf):
                beats.append(("choice", PLAYER, [], [x[1:] for x in buf], case))
            else:
                beats.append(("line", speaker, voices, "\n".join(buf), case))
                voices = []
        speaker, buf = None, []

    src = open(path, "rb").read().decode("utf-8", errors="replace")
    src = src.replace("\r\r\n", "\n").replace("\r\n", "\n").replace("\r", "\n")
    for raw in src.split("\n"):
        line = raw.rstrip()
        if not title and line.startswith("//") and "【" in line:
            title = line.strip("/ ")
        m = SPEAKER.match(line)
        if m:
            flush()
            speaker = m.group(1)
            if speaker == PLAYER:
                speaker = "主人公"
            continue
        s = line.strip()
        if speaker is not None:
            if s and s[0] not in "@#:[/":
                buf.append(s)
                continue
            flush()
        if s.startswith("◆"):
            if beats and beats[-1][0] == "choice" and beats[-1][4] == case and not voices:
                beats[-1][3].append(s[1:])
            else:
                beats.append(("choice", PLAYER, [], [s[1:]], case))
            continue
        m = CASE.match(line)
        if m:
            case = int(m.group(1))
        m = VOICE.match(line)
        if m:
            if m.group(1) == "voicePlay":
                voices = []
            voices.append((m.group(2), float(m.group(3) or 0)))
    flush()
    return title, beats


def move_table():
    """{(major, minor): (title, condition)} from lpac.dll's walking-talk table: each entry is [condition,] title, '?-moveA-B' (the strings sit in that order)."""
    path = os.path.join(WORK, "lpac_strings.txt")
    ss = []
    for line in open(path, encoding="utf-8", errors="replace"):
        p = line.rstrip("\n").split(" ", 1)
        if len(p) == 2:
            ss.append(p[1])
    out_ = {}
    for i, s in enumerate(ss):
        m = re.fullmatch(r"\?-move(\d+)-(\d+)", s)
        if not m or i < 2:
            continue
        title, cond = ss[i - 1], ss[i - 2]
        if not re.search(r"\(|==", cond) or cond.startswith("?-move"):
            cond = ""
        out_[(int(m.group(1)), int(m.group(2)))] = (title, cond)
    return out_


def nlpp_156():
    """{girl letter: set of 'MMNN'} walking talks NLPP already has (t/k/a156)."""
    res = {}
    for k, (g, _, _) in GIRLS.items():
        path = os.path.join(NLPP_SRC, "%s156.txt" % g)
        txt = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        res[k] = set(re.findall(r"^%%%s156_(\d{4})_0$" % g, txt, re.M))
    return res


def clip_names():
    """{clip name: seconds} of the arcade voice packs (lpa_*_voice*)."""
    res = {}
    path = os.path.join(WORK, "sdp_names.tsv")
    for r in csv.DictReader(open(path, encoding="utf-8"), delimiter="\t"):
        if r["pack"].startswith("lpa_"):
            res[r["name"]] = float(r["seconds"])
    return res


def fit(cat, a, b, suffix, have156):
    """-> (NLPP moment, verdict) for one arcade file."""
    if a == 0 or suffix:
        return "-", "skip: test / template file"
    if cat == "move":
        if "%02d%02d" % (a, b) in have156:
            return "walk (t900_3000) via the 156 walk-talk tree", "in NLPP already (<g>156)"
        if a == 99:
            return "-", "skip: attract-demo talk"
        if a == 14:
            return "-", "skip: AR-marker hair change (arcade only)"
        if a <= 12:
            return "walk, month / date window", "use"
        if a == 13:
            return "walk, birthday", "use"
        return "walk, any time, once", "use"
    if cat == "wait":
        lag = {1: "dateTimeLag 1", 2: "dateTimeLag 2", 3: "dateTimeLag 0", 4: "dateTimeLag 3"}[b]
        return "meeting t900_1000 (%s)" % lag, "use"
    if cat == "arrive":
        if b == 0:
            if a == 1:
                return "-", "skip: template"
            return {2: "player's room, first visit (t900_6000, counter <= 1, beside t107_0610)",
                    3: "her room, first visit (t900_7010)"}[a], "partial"
        return {1: "end of the walk there (t900_3000_1_001)",
                2: "player's room (t900_6000)",
                3: "her room (t900_7010)"}[a], "use"
    if cat == "extend":
        if a == 1:
            return {1: "free time, もう一か所 (t900_5012)",
                    2: "leaving: invite to the player's room (t900_5030_1_000)",
                    3: "parting: her-room invitation (t900_7000, part 26)"}[b], "use"
        if (a, b) == (2, 1):
            return "player's room -> go out (t900_6001, the dining branch)", "partial"
        return "-", "skip: room -> room / stay (NLPP has no such step)"
    if cat == "back":
        return {1: "leaving the spot (t900_5030)",
                2: "leaving the player's room (t900_6001_1_000)",
                3: "leaving her room (t900_7011)"}[a], "use"
    if cat == "bye":
        if a == 4:
            return "-", "skip: leads into the cosplay date (fashion show)"
        level = {1: "evaluation 2", 2: "evaluation 0-1", 3: "evaluation 3-4"}[a]
        where = {1: "parting t900_7000", 2: "parting t900_7000 after the player's room",
                 3: "parting t900_7020 (after her room)"}[b]
        return "%s, %s" % (where, level), "use"
    return "-", "?"


def rows():
    table = move_table()
    have = nlpp_156()
    clips = clip_names()
    res = []
    for g in "mrn":
        for cat in CATS:
            d = os.path.join(DATE_DIR, g, cat)
            if not os.path.isdir(d):
                continue
            for f in sorted(os.listdir(d)):
                m = FNAME.match(f)
                if not m:
                    continue
                a, b, suffix = int(m.group(3)), int(m.group(4)), m.group(5)
                title, beats = parse(os.path.join(d, f))
                her = [x for x in beats if x[0] == "line" and x[1] == GIRLS[g][1]]
                ply = [x for x in beats if x[0] == "line" and x[1] == "主人公"]
                other = [x for x in beats if x[0] == "line" and x[1] not in (GIRLS[g][1], "主人公")]
                cho = [x for x in beats if x[0] == "choice"]
                vs = [v for x in her for v, _ in x[2] if v != "EVS"]
                evs = sum(1 for x in her for v, _ in x[2] if v == "EVS")
                found = [v for v in vs if v in clips]
                secs = sum(clips[v] for v in found)
                text = "\n".join(x[3] if x[0] == "line" else "\n".join(x[3]) for x in beats)
                hits = {k: sorted(set(re.findall(p, text))) for k, p in KEYWORDS.items()}
                cond = table.get((a, b), ("", ""))[1] if cat == "move" else ""
                ttitle = table.get((a, b), ("", ""))[0] if cat == "move" else ""
                moment, verdict = fit(cat, a, b, suffix, have[g])
                note = NOTES.get("%s/%s/%s" % (g, cat, f))
                if note:
                    moment += "; " + note
                if other:
                    verdict = "skip: other speaker (%s)" % other[0][1] if verdict == "use" else verdict
                res.append({
                    "girl": g, "cat": cat, "file": "%s/%s/%s" % (g, cat, f), "a": a, "b": b,
                    "title": title or ttitle, "cond": cond, "her": len(her), "player": len(ply),
                    "choices": len(cho), "voices": len(vs), "found": len(found), "evs": evs,
                    "seconds": round(secs, 1),
                    "place": " ".join(hits["place"]), "meet": " ".join(hits["meet"]),
                    "season": " ".join(hits["season"]), "moment": moment, "verdict": verdict})
    return res


NOTES = {
    "m/move/m-move6-2.txt": "weather: sunny / cloudy (@dateGetWeather() <= 1)",
    "m/move/m-move7-1.txt": "weather: sunny / cloudy",
    "n/move/n-move6-2.txt": "weather: not sunny (it has been raining for days)",
    "n/move/n-move8-3.txt": "weather: no rain",
    "n/move/n-move12-2.txt": "weather: no rain / snow (forecast says clear)",
    "m/move/m-move7-3.txt": "destination: pool / beach (map of spots 85/86, 116)",
}


COLS = ("girl", "cat", "file", "title", "cond", "her", "player", "choices", "voices",
        "found", "evs", "seconds", "place", "meet", "season", "moment", "verdict")


def summary(rs):
    c = collections.Counter()
    v = collections.Counter()
    for r in rs:
        key = r["verdict"].split(":")[0]
        c[(r["girl"], r["cat"], key)] += 1
        if key in ("use", "partial"):
            v[(r["girl"], "files")] += 1
            v[(r["girl"], "voices")] += r["voices"]
            v[(r["girl"], "found")] += r["found"]
            v[(r["girl"], "seconds")] += r["seconds"]
    print("%-4s %-7s %5s %7s %6s %6s %5s" % ("girl", "cat", "use", "partial", "inNLPP", "skip", "all"))
    for g in "mrn":
        for cat in CATS:
            row = [c[(g, cat, k)] for k in ("use", "partial", "in NLPP already (<g>156)", "skip")]
            print("%-4s %-7s %5d %7d %6d %6d %5d" % (g, cat, row[0], row[1], row[2], row[3], sum(row)))
    for g in "mrn":
        print("%s: %d usable files, %d voiced lines (%d in the packs, %.0f s)" % (
            g, v[(g, "files")], v[(g, "voices")], v[(g, "found")], v[(g, "seconds")]))


def show(rel):
    g = rel.split("/")[0]
    _, sur, _ = GIRLS[g]
    title, beats = parse(os.path.join(DATE_DIR, rel))
    print("#", rel, title)
    case = 0
    for kind, spk, vs, text, cs in beats:
        if cs != case:
            print("  [choice %d]" % cs)
            case = cs
        ind = "    " if cs else ""
        if kind == "choice":
            print(ind + "  > " + " / ".join(girl_text(x, g) for x in text))
            continue
        who = PLAYER if spk == "主人公" else spk
        voice = ""
        if vs:
            parts = []
            for v, d in vs:
                parts.append("NLPV_%d" % (0xffff0000 + "mrn".index(g)) if v == "EVS" else "%s@%.1fs" % (v, d))
            voice = "   [" + ", ".join(parts) + "]"
        print("%s%s: %s%s" % (ind, who, girl_text(text, g).replace("\n", " "), voice))


def main(argv):
    cmd = argv[0] if argv else "summary"
    if cmd == "show":
        show(argv[1])
        return
    if cmd == "table":
        for (a, b), (t, c) in sorted(move_table().items()):
            print("move%d-%d\t%s\t%s" % (a, b, t, c))
        return
    rs = rows()
    if cmd == "inventory":
        p = out("date_talk", "inventory.tsv")
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(COLS)
            for r in rs:
                w.writerow([r[k] for k in COLS])
        print("%d files -> %s" % (len(rs), p))
    summary(rs)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
