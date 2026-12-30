# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""LovePlus Arcade date talk -> NLPP script stem <g>521."""
import csv
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import date_talk as dt
import today_to_nlpp as tn
import date_talk_hooks as hk
import nlpscript as ns

WORK = local_paths.WORK
OUT = os.path.join(WORK, "arcade", "date_talk")
CLIPS = os.path.join(WORK, "nlpp", "dlc", "extra_clips", "arcade_today_date.tsv")
PLUGIN_INC = os.path.join(local_paths.WP, "gen", "date_talk.inc")
GIRLS = {"m": ("t", "高嶺", 0), "r": ("k", "小早川", 1), "n": ("a", "姉ヶ崎", 2)}
NAME_CALL = 0xffff0000
CAM_MID = {0: 0, 1: 85, 2: 167}
CAM_FAR = {0: 59, 1: 142, 2: 226}

C_NONE, C_RANGE, C_MONTH, C_NTHDAY, C_PBDAY, C_HBDAY = 0, 1, 2, 3, 4, 5
X_ANY, X_FAIR, X_NOT_SUNNY, X_POOL = 0, 1, 2, 3
TERM_START = {1: 406, 2: 901, 3: 108}
TERM_END = {2: 1224}
WEEKDAYS = {"SUNDAY": 0, "MONDAY": 1, "TUESDAY": 2, "WEDNESDAY": 3, "THURSDAY": 4, "FRIDAY": 5, "SATURDAY": 6}
EXTRA = {"m-move6-2": X_FAIR, "m-move7-1": X_FAIR, "n-move6-2": X_NOT_SUNNY, "n-move8-3": X_FAIR,
         "n-move12-2": X_FAIR, "m-move7-3": X_POOL}
SAYS_ARRIVED = (1, 3, 4)


def move_cond(a, cond):
    """lpac.dll's condition string -> (type, p1, p2)."""
    if a == 13:
        return (C_PBDAY, 0, 0) if "playerBirthday" in cond else (C_HBDAY, 0, 0)
    if a == 15:
        return (C_NONE, 0, 0)
    m = re.search(r"schoolTermStartDate\((\d)\)", cond)
    if m:
        d = TERM_START[int(m.group(1))]
        return (C_RANGE, d, d)
    m = re.search(r"schoolTermEndDate\((\d)\)", cond)
    if m:
        d = TERM_END[int(m.group(1))]
        return (C_RANGE, d, d)
    m = re.search(r"mwdayDate\((\d+),\s*(\d+),\s*(\w+)\)", cond)
    if m:
        return (C_NTHDAY, int(m.group(1)), int(m.group(2)) << 8 | WEEKDAYS[m.group(3)])
    m = re.search(r"isToday\((\d{4})(?:,\s*(\d{4})(\+(\d+))?)?\)", cond)
    if m:
        lo = int(m.group(1))
        if m.group(3):
            hi = lo + int(m.group(4))
        elif m.group(2):
            hi = int(m.group(2))
        else:
            hi = lo
        return (C_RANGE, lo, hi)
    m = re.search(r"month\(\)\s*==\s*(\d+)", cond)
    if m:
        return (C_MONTH, int(m.group(1)), 0)
    if 1 <= a <= 12:
        return (C_MONTH, a, 0)
    raise ValueError("move %d: condition %r" % (a, cond))


def select():
    """-> {girl letter: [talk dict]} in table order (block numbers 1..)."""
    table = dt.move_table()
    out = {}
    for g in "mrn":
        talks = []
        for r in dt.rows():
            if r["girl"] != g:
                continue
            cat, a, b = r["cat"], int(r["a"]), int(r["b"])
            name = os.path.basename(r["file"])[:-4]
            v = r["verdict"]
            if not (v == "use" or (v == "partial" and (cat, a, b) == ("arrive", 2, 0))):
                continue
            if (cat, a) == ("arrive", 3) and b == 0:
                continue
            t = dict(file=r["file"], name=name, cat=cat, a=a, b=b, cond=(C_NONE, 0, 0), extra=X_ANY)
            if cat == "wait":
                t.update(kind=hk.K_WAIT, p=[{3: 0, 1: 1, 2: 2, 4: 3}[b]])
            elif cat == "move":
                t.update(kind=hk.K_MOVE, cond=move_cond(a, table.get((a, b), ("", ""))[1]),
                         extra=EXTRA.get(name, X_ANY))
            elif cat == "arrive":
                t.update(kind={1: hk.K_ARRIVE_OUT, 2: hk.K_ARRIVE_PROOM, 3: hk.K_ARRIVE_HROOM}[a],
                         p=[1 if b == 0 or (a == 1 and b in SAYS_ARRIVED) else 0])
            elif cat == "extend":
                t.update(kind={1: hk.K_EXTEND_SPOT, 2: hk.K_EXTEND_PROOM, 3: hk.K_EXTEND_HROOM}[b])
            elif cat == "back":
                t.update(kind={1: hk.K_BACK_OUT, 2: hk.K_BACK_PROOM, 3: hk.K_BACK_HROOM}[a])
            elif cat == "bye":
                t.update(kind=hk.K_BYE_HROOM if b == 3 else hk.K_BYE, p=[a, b])
            talks.append(t)
        out[g] = talks
    return out


def read_src(path):
    src = open(path, "rb").read().decode("utf-8", errors="replace")
    return src.replace("\r\r\n", "\n").replace("\r\n", "\n").replace("\r", "\n")


def secs(x, default=None):
    try:
        return int(round(float(x) * 1000))
    except (TypeError, ValueError):
        return default


def parse_ops(path):
    ops = []
    speaker, buf, voices = None, [], []
    motion = []
    choice = []

    def flush_motion():
        if motion:
            ops.append(("motion", "\n".join(motion)))
            del motion[:]

    def flush_choice():
        if choice:
            ops.append(("choice", list(choice)))
            del choice[:]

    def flush_line():
        nonlocal speaker, buf, voices
        if speaker is not None and buf:
            ops.append(("line", speaker, voices, "\n".join(buf)))
            voices = []
        speaker, buf = None, []

    for raw in read_src(path).split("\n"):
        s = raw.strip()
        if speaker is not None:
            if s and s[0] not in "@#:[/◆":
                buf.append(re.split(r"#|//", s)[0].rstrip())
                continue
            flush_line()
        if not s or s.startswith("#") or s.startswith("//"):
            continue
        m = dt.SPEAKER.match(s)
        if m:
            flush_motion()
            flush_choice()
            speaker = m.group(1)
            if speaker in (dt.PLAYER, "主人公"):
                speaker = "主人公"
            continue
        if s.startswith("◆"):
            flush_motion()
            choice.append(s[1:].strip())
            continue
        flush_choice()
        if s.startswith("["):
            flush_motion()
            if s.startswith("[switch"):
                ops.append(("switch",))
            elif s.startswith("[end"):
                ops.append(("end",))
            else:
                m = dt.CASE.match(s)
                if m:
                    ops.append(("case", int(m.group(1))))
            continue
        cmd = re.split(r"#|//", s)[0].strip()
        if re.match(r"@chrMotion(Set|Next)(Wait)?\b|@chrFaceSet\b", cmd):
            motion.append(cmd.replace("SetWait", "Set").replace("NextWait", "Next"))
            continue
        flush_motion()
        w = cmd.split(None, 1)
        word = w[0] if w else ""
        arg = [x.strip() for x in w[1].split(",")] if len(w) > 1 else []
        if word in ("@voicePlay", "@voiceAdd"):
            if word == "@voicePlay":
                voices = []
            voices.append((arg[0], float(arg[1]) if len(arg) > 1 and arg[1] else 0.0))
        elif word == "@fadein":
            ops.append(("fadein", secs(arg[0]) if arg and arg[0] else None))
        elif word == "@fadeout":
            if not any("LAYER" in x for x in arg):
                ops.append(("fadeout", secs(arg[0]) if arg and arg[0] else None))
        elif word == "@waitTime":
            ops.append(("wait", secs(arg[0], 0)))
        elif word == "@chrModelSetFashion":
            ops.append(("on",))
        elif word == "@camView":
            ops.append(("cam", "FAR" if arg and "FAR" in arg[0] else "MID"))
        elif word == "@bgSpeed":
            ops.append(("bg", 0 if arg and secs(arg[0], 1) == 0 else 1))
    flush_line()
    flush_motion()
    flush_choice()
    return ops


def motion_map(c):
    """arcade motion reference -> NLPP motion name (None: no NLPP id), group `date` first."""
    names = c.get("ScriptMotionList", {})
    by_id = {}
    for k, v in names.items():
        by_id.setdefault(v, k)
    out = {}
    rows = list(csv.DictReader(open(tn.MOT_MAP, encoding="utf-8"), delimiter="\t"))
    for row in sorted(rows, key=lambda r: r["script_group"] != "date"):
        ref = row["reference"]
        if ref in out:
            continue
        ids = [int(x) for x in row["nlpp_motion_ids"].split()]
        if row["status"] == "nlpp_file" and ids:
            out[ref] = by_id[min(ids)]
        elif row["status"] == "nlpp_symbolic" and ref in names:
            out[ref] = ref
        else:
            out[ref] = tn.FALLBACK.get(ref)
    return out


def girl_text(t, g):
    return dt.girl_text(t, g)


def pre_post(kind, letter, gid, ops):
    """the staging of the talk's NLPP moment: (lines before, lines after)."""
    has_on = any(o[0] == "on" for o in ops)
    front = ["\t@camSetType(%d)" % CAM_MID[gid]] + ([] if has_on and kind == hk.K_WAIT else [
        "\t@on(%d)" % gid, "\t@motion(LN_TSUUJYOU_01_00, 0)", "\t@setFace(FACE_EXPRESSION_TYPE_NORMAL)",
        "\t@waitTime(300)", "\t@cmdAllWait()"])
    if kind == hk.K_WAIT:
        return front, []
    if kind == hk.K_MOVE:
        return ["\tcall %%%s800_0002_0" % letter], ["\t@fadeout()", "\t@cmdAllWait()"]
    if kind == hk.K_ARRIVE_OUT:
        return ["\t@fadeout(500)", "\t@cmdAllWait()", "\t@bgMoveStop()", "\t@sdFootStepsEnd(500)"] + front, []
    if kind in (hk.K_ARRIVE_PROOM,):
        return front, ["\t@fadeout(2000)", "\t@cmdAllWait()"]
    if kind == hk.K_ARRIVE_HROOM:
        return [], ["\t@fadeout(2000)", "\t@cmdAllWait()"]
    if kind == hk.K_BACK_PROOM:
        return front, []
    if kind == hk.K_BACK_HROOM:
        return ["\tcall %%%s800_0000_0" % letter], ["\t@sdEnvStop(2000)", "\t@sdBgmStop(2000)", "\t@fadeout(2000)",
                                                    "\t@cmdAllWait()"]
    return [], []


def convert(talk, num, letter, gid, speaker, mmap, known, stats):
    """one talk -> (block lines, csv rows, [voice names])."""
    stem = "%s%03d" % (letter, hk.STEM_NUM)
    key = "%s_%04d_0" % (stem, num)
    g = talk["file"].split("/")[0]
    ops = parse_ops(os.path.join(dt.DATE_DIR, talk["file"]))
    pre, post = pre_post(talk["kind"], letter, gid, ops)
    body, rows, clips = [], [], []
    depth = 1
    sw = []
    k = 0
    faded_in = False
    shown = False
    fade_state = "?"
    stopped = False

    def tid():
        nonlocal k
        t = "TXN_%s_%04d_0_%03d" % (stem.upper(), num, k)
        k += 1
        return t

    for op in ops:
        ind = "\t" * depth
        if op[0] == "motion":
            lines = tn.emit_motions(tn.parse_motions(op[1]), mmap, known, stats)
            if not lines:
                faces = re.findall(r"@chrFaceSet\s+FACE_(\w+)", op[1])
                n = "FACE_EXPRESSION_TYPE_" + faces[-1] if faces else None
                lines = ["\t@setFace(%s)" % n] if n and n in known else []
            body += [ind + l[1:] for l in lines]
        elif op[0] == "fadein":
            body += [ind + ("@fadein(%d)" % op[1] if op[1] else "@fadein()"), ind + "@cmdAllWait()"]
            faded_in, fade_state = True, "in"
        elif op[0] == "fadeout":
            body += [ind + ("@fadeout(%d)" % max(op[1], 1) if op[1] is not None else "@fadeout()"),
                     ind + "@cmdAllWait()"]
            fade_state = "out"
        elif op[0] == "wait":
            if op[1]:
                body += [ind + "@waitTime(%d)" % op[1], ind + "@cmdAllWait()"]
        elif op[0] == "on":
            body.append(ind + "@on(%d)" % gid)
        elif op[0] == "cam":
            body.append(ind + "@camSetType(%d)" % (CAM_FAR if op[1] == "FAR" else CAM_MID)[gid])
        elif op[0] == "bg":
            if talk["kind"] == hk.K_MOVE:
                body += [ind + "@bgMoveStart()", ind + "@sdFootStepsStart(0)"] if op[1] else \
                        [ind + "@bgMoveStop()", ind + "@sdFootStepsEnd(500)"]
                stopped = not op[1]
        elif op[0] == "line":
            if not faded_in and not shown:
                body = ["\t@fadein()", "\t@cmdAllWait()"] + body
                fade_state = "in"
            shown = True
            spk, voices, text = op[1], op[2], girl_text(op[3], g)
            t = tid()
            if spk == "主人公":
                rows.append([t, dt.PLAYER, text])
            else:
                if spk != speaker:
                    stats["other_speaker"].add((talk["name"], spk))
                vs = []
                for v, d in voices:
                    if v == "EVS":
                        vs += ["NLPV_%d" % (NAME_CALL + gid), str(int(round(d * 1000)))]
                    else:
                        vs += [v.upper(), str(int(round(d * 1000)))]
                        clips.append((v.upper(), text))
                rows.append([t, speaker, text] + vs)
                if not voices:
                    stats["unvoiced"] += 1
            body.append(ind + "msgTextDisp %s" % t)
        elif op[0] == "choice":
            ids = []
            for c in op[1]:
                t = tid()
                rows.append([t, "", girl_text(c, g).replace("\n", "")])
                ids.append(t)
            body.append(ind + "selTextDisp %s" % ", ".join(ids))
        elif op[0] == "switch":
            body.append(ind + "case $select")
            sw.append(depth)
            depth += 1
        elif op[0] == "case":
            body.append("\t" * sw[-1] + "when %d" % op[1])
            depth = sw[-1] + 1
        elif op[0] == "end":
            depth = sw.pop()
            body.append("\t" * depth + "end")
    if depth != 1 or sw:
        raise ValueError("%s: unbalanced switch" % talk["file"])
    if fade_state == "out" and talk["kind"] not in (hk.K_MOVE, hk.K_ARRIVE_PROOM, hk.K_ARRIVE_HROOM, hk.K_BACK_HROOM):
        body += ["\t@fadein()", "\t@cmdAllWait()"]
    if stopped:
        body += ["\t@bgMoveStart()", "\t@sdFootStepsStart(0)"]
    head = ["", "// %s (%s, %s)" % (talk["name"], hk.KIND_NAMES[talk["kind"]], talk["file"]), "%" + key]
    return head + pre + body + post + ["\texit"], rows, clips


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["ＩＤ", "話者", "テキスト", "ボイス", "待ち"])
        for r in rows:
            w.writerow(r)


def plugin_table(sel):
    lines = ["// generated by tools/arcade/date_talk_to_nlpp.py - do not edit",
             "// {kind, p0, p1, cond, c1, c2, extra, name}: datetalk.cpp DtTalk"]
    for g, (letter, _, gid) in GIRLS.items():
        lines.append("static const DtTalk kTalks%d[] = {" % gid)
        for t in sel[g]:
            p = list(t.get("p", [])) + [0, 0]
            c, c1, c2 = t["cond"]
            lines.append('    {%d, %d, %d, %d, %d, %d, %d, "%s"},' % (t["kind"], p[0], p[1], c, c1, c2, t["extra"],
                                                                     t["name"]))
        lines.append("};")
    lines.append("static const DtTalk *const kTalks[3] = {kTalks0, kTalks1, kTalks2};")
    lines.append("static const u16 kTalkCount[3] = {%s};" % ", ".join(
        "sizeof(kTalks%d) / sizeof(kTalks%d[0])" % (i, i) for i in range(3)))
    os.makedirs(os.path.dirname(PLUGIN_INC), exist_ok=True)
    open(PLUGIN_INC, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def extract_wavs(names, log=print):
    import sdp
    packs = {}
    for row in csv.reader(io.StringIO(open(tn.NAMES, encoding="utf-8").read()), delimiter="\t"):
        if len(row) > 1:
            packs.setdefault(row[1].upper(), row[0])
    by_pack = {}
    missing = []
    for n in names:
        wav = os.path.join(OUT, "wav", n + ".wav")
        if os.path.exists(wav):
            continue
        if n not in packs:
            missing.append(n)
            continue
        by_pack.setdefault(packs[n], []).append(n)
    for pack, ns_ in sorted(by_pack.items()):
        kind, ents = sdp.read_pack(os.path.join(sdp.SOUND, pack))
        want = set(ns_)
        with open(os.path.join(sdp.SOUND, pack), "rb") as fh:
            for e in ents:
                if e.name.upper() in want:
                    fh.seek(e.off)
                    os.makedirs(os.path.join(OUT, "wav"), exist_ok=True)
                    sdp.write_wav(os.path.join(OUT, "wav", e.name.upper() + ".wav"), e.decode(fh.read(e.size)),
                                  e.channels, e.rate)
    return missing


def main_convert():
    c = tn.consts()
    known = tn.faces(c)
    mmap = motion_map(c)
    stats = dict(motions=0, motions_skipped=0, parts_joined=0, faces_unknown=set(), refs_unknown=set(),
                 other_speaker=set(), unvoiced=0)
    sel = select()
    os.makedirs(os.path.join(OUT, "src"), exist_ok=True)
    all_clips = []
    for g, (letter, speaker, gid) in GIRLS.items():
        stem = "%s%03d" % (letter, hk.STEM_NUM)
        src = ["//@stem dir=script stem=%s" % stem,
               "// LovePlus Arcade date talk (tools/arcade/date_talk_to_nlpp.py). Called by the hooks in",
               "// the date program %s900 (tools/every/comm/date_talk_hooks.py) when the DLC plugin picked a talk." % letter,
               "%%%s_%04d_0" % (stem, hk.DISPATCH_BLOCK),
               "\tcase @func_%d()" % hk.BI_TALK]
        talks = sel[g]
        for i in range(len(talks)):
            src += ["\twhen %d" % (i + 1), "\t\tcall %%%s_%04d_0" % (stem, i + 1)]
        src += ["\tend", "\t@func_%d()" % hk.BI_DONE, "\texit"]
        rows = []
        for i, t in enumerate(talks):
            blk, r, cl = convert(t, i + 1, letter, gid, speaker, mmap, known, stats)
            src += blk
            rows += r
            all_clips += cl
        open(os.path.join(OUT, "src", stem + ".txt"), "w", encoding="utf-8").write("\n".join(src) + "\n")
        write_csv(os.path.join(OUT, "src", stem + ".csv"), rows)
        kinds = {}
        for t in talks:
            kinds[hk.KIND_NAMES[t["kind"]]] = kinds.get(hk.KIND_NAMES[t["kind"]], 0) + 1
        print("%s: %d talks %s, %d lines" % (stem, len(talks), kinds, len(rows)))
    plugin_table(sel)
    print("plugin table -> %s" % PLUGIN_INC)
    print("motions: %d played, %d without an NLPP id (previous motion kept), %d part references joined" % (
        stats["motions"], stats["motions_skipped"], stats["parts_joined"]))
    if stats["faces_unknown"]:
        print("arcade faces NLPP lacks (dropped): %s" % " ".join(sorted(stats["faces_unknown"])))
    if stats["refs_unknown"]:
        print("motion references not in mapping.tsv (dropped): %s" % " ".join(sorted(stats["refs_unknown"])))
    if stats["other_speaker"]:
        print("lines of another speaker (shown as her): %s" % sorted(stats["other_speaker"]))
    print("unvoiced lines of hers: %d" % stats["unvoiced"])
    seen, order = set(), []
    for n, text in all_clips:
        if n not in seen:
            seen.add(n)
            order.append((n, text))
    missing = extract_wavs([n for n, _ in order])
    if missing:
        raise SystemExit("clips not in the arcade packs: %s" % " ".join(missing))
    import hiragana
    read_kana = hiragana.Reader()
    with open(CLIPS, "w", encoding="utf-8") as fh:
        fh.write("# arcade date talk clips (tools/arcade/date_talk_to_nlpp.py): path, kana reading, voice name\n")
        for n, text in order:
            reading = read_kana(re.sub(r"▲[^▲]*▲", "", text).replace("\n", ""))
            fh.write("%s\t%s\t%s\n" % (os.path.join(OUT, "wav", n + ".wav"), reading, n))
    print("%d clips -> %s" % (len(order), CLIPS))


def append_voices():
    """append the clips of CLIPS to the built Ex bank, as every_voices.py would place them in a full rebuild (extra lists in file-name order after EVERY's clips), then rewrite the voice map."""
    import every_voices as ev
    import lipsync
    import voice_pack as vp
    clips = ev.client_clips()
    extra = ev.extra_clips()
    items = [(os.path.join(ev.ec.CLIENT_VOICES, f), None) for f in clips] + [(p, r) for p, r, _ in extra]
    idx, spp, _ = vp.read_bank(ev.OUT)
    man_path = os.path.join(ev.OUT, "manifest.tsv")
    man = [l.rstrip("\n").split("\t") for l in open(man_path, encoding="utf-8")][1:]
    if len(man) != len(idx):
        raise SystemExit("manifest %d rows, bank %d clips" % (len(man), len(idx)))
    for k, r in enumerate(man):
        if k >= len(items) or os.path.basename(items[k][0]) != r[2]:
            raise SystemExit("bank clip %d (%s) is not the extra lists' clip %d: rebuild with every_voices.py"
                             % (k, r[2], k))
    new = items[len(idx):]
    print("bank: %d clips, %d to append" % (len(idx), len(new)))
    if new:
        enc = [(p, lipsync.read_numbers(r) if r else None) for p, r in new]
        payloads, lips, rows = vp.encode_items(enc, vp.EX_ID_BASE + len(idx), verbose=False)
        old = []
        with open(spp, "rb") as f:
            for o, s in idx:
                f.seek(o)
                old.append(f.read(s))
        lp = os.path.join(ev.OUT, "SystemData", "Lipsync", "lipsync_jpn_ex.lip")
        old_lips = lipsync.read_lip(lp)
        if len(old_lips) != len(idx):
            raise SystemExit("lip file has %d entries, bank %d" % (len(old_lips), len(idx)))
        tmp = os.path.join(ev.OUT, "_append_tmp")
        vp.write_bank(tmp, vp.DEFAULT_NAME, old + payloads)
        lipsync.write_lip(os.path.join(tmp, "lip.lip"), list(old_lips) + lips)
        bp = vp.bank_paths(ev.OUT)
        tp = vp.bank_paths(tmp)
        for k in ("spp", "bin", "dpb"):
            os.replace(tp[k], bp[k])
        os.replace(os.path.join(tmp, "lip.lip"), lp)
        with open(man_path, "a", encoding="utf-8") as f:
            for j, r in enumerate(rows):
                r = (len(idx) + j,) + r[1:]
                f.write("%d\t0x%08x\t%s\t%d\t%.2f\t%s\t%s\n" % r)
        print("appended %d clips (ids %#x..%#x)" % (len(new), vp.EX_ID_BASE + len(idx), vp.EX_ID_BASE + len(idx) + len(new) - 1))
    vm = ev.build_map(clips, extra)
    tmpm = ev.MAP + ".tmp"
    json.dump(vm, open(tmpm, "w", encoding="utf-8"), indent=0, sort_keys=True)
    os.replace(tmpm, ev.MAP)
    print("voice map: %d names -> %s" % (len(vm), ev.MAP))


def check():
    """every voice of the <g>521 tables resolves through the voice map to the Ex clip of the same name (manifest order), and the today clips kept their ids."""
    import every_voices as ev
    vm = json.load(open(ev.MAP, encoding="utf-8"))
    man = [l.rstrip("\n").split("\t") for l in open(os.path.join(ev.OUT, "manifest.tsv"), encoding="utf-8")][1:]
    by_name = {os.path.splitext(r[2])[0].upper(): int(r[1], 16) for r in man}
    bad = 0
    n = 0
    for letter in "tka":
        p = os.path.join(OUT, "src", "%s%03d.csv" % (letter, hk.STEM_NUM))
        for r in list(csv.reader(open(p, encoding="utf-8")))[1:]:
            for v in r[3::2]:
                v = v.strip()
                if not v or v.startswith("NLPV_"):
                    continue
                n += 1
                if vm.get(v) != by_name.get(v) or v not in vm:
                    bad += 1
                    print("voice %s (%s): map %s, bank %s" % (v, r[0], vm.get(v), by_name.get(v)))
    today = [l.split("\t")[2].strip() for l in open(tn.CLIPS, encoding="utf-8") if not l.startswith("#")]
    first = min(vm[x] for x in today)
    print("voices checked: %d, unresolved / wrong: %d; today clips at %#x.. (contiguous: %s)" % (
        n, bad, first, sorted(vm[x] for x in today) == list(range(first, first + len(today)))))
    return bad


class Chooser:
    """plugin/source/date/datetalk.cpp Choose / Eligible in Python (the same rules), for `simulate`."""

    def __init__(self, sel, seed=1):
        import random
        self.rnd = random.Random(seed)
        self.tab = {GIRLS[g][2]: sel[g] for g in sel}
        self.played = {g: set() for g in range(3)}
        self.last = {g: 0 for g in range(3)}
        self.last_talk = {}
        self.proom = False

    def eligible(self, t, a, year):
        import datetime
        k = t["kind"]
        p = list(t.get("p", [])) + [0, 0]
        if k == hk.K_WAIT:
            return a[0] == p[0]
        if k == hk.K_MOVE:
            part, weather, spot, pb, hb, mmdd = a
            if part != 6:
                return False
            c, c1, c2 = t["cond"]
            m, d = mmdd // 100, mmdd % 100
            ok = {C_NONE: True, C_RANGE: c1 <= mmdd <= c2, C_MONTH: m == c1, C_PBDAY: bool(pb), C_HBDAY: bool(hb),
                  C_NTHDAY: m == c1 and (datetime.date(year, m, d).isoweekday() % 7) == (c2 & 0xff)
                  and (d - 1) // 7 + 1 == c2 >> 8}[c]
            x = t["extra"]
            return ok and (x == X_ANY or (x == X_FAIR and weather <= 1) or (x == X_NOT_SUNNY and 1 <= weather <= 3)
                           or (x == X_POOL and spot in (85, 86, 116)))
        if k == hk.K_ARRIVE_OUT:
            return a[0] >= 2 and not p[0]
        if k == hk.K_ARRIVE_PROOM:
            return (p[0] == 1) == (a[0] <= 1)
        if k == hk.K_EXTEND_PROOM:
            return a[0] == 1 or a[1] >= 3
        if k == hk.K_EXTEND_HROOM:
            return a[0] == 0
        if k in (hk.K_BYE, hk.K_BYE_HROOM):
            cls = 3 if a[0] >= 3 else 1 if a[0] == 2 else 2
            where = 3 if k == hk.K_BYE_HROOM else 2 if self.proom else 1
            return p[0] == cls and p[1] == where
        return True

    def ask(self, kind, g, a=(), year=2026):
        """-> (talk number or 0, why) and the played / last bookkeeping of @func_32032."""
        if kind == hk.K_ARRIVE_PROOM:
            self.proom = True
        fresh, anyl, dated = [], [], []
        for i, t in enumerate(self.tab[g]):
            if t["kind"] != kind or not self.eligible(t, list(a), year):
                continue
            pl = (i + 1) in self.played[g]
            if kind == hk.K_MOVE and pl:
                continue
            anyl.append(i + 1)
            if not pl:
                fresh.append(i + 1)
                if kind == hk.K_MOVE and t["cond"][0]:
                    dated.append(i + 1)
        last = (self.last[g] >> kind) & 1
        if not anyl:
            t, why = 0, "x"
        elif dated:
            t, why = self.rnd.choice(dated), "d"
        elif last:
            t, why = 0, "n"
        elif fresh:
            t, why = self.rnd.choice(fresh), "f"
        elif self.rnd.randrange(3) == 0:
            t, why = self.rnd.choice(anyl), "r"
        else:
            t, why = 0, "n"
        if t:
            self.last[g] |= 1 << kind
            self.played[g].add(t)
        elif why in "nr":
            self.last[g] &= ~(1 << kind)
        return t, why


def simulate(girl="r", dates=6):
    """dates through every hook path: what plays at each moment (arcade talk or NLPP)."""
    sel = select()
    gid = GIRLS[girl][2]
    ch = Chooser(sel)
    tab = sel[girl]
    plan = [
        ("1000 meeting (lag 1)", hk.K_WAIT, (1,)),
        ("3000 walk there (L09a0), 10/08 sunny", hk.K_MOVE, (6, 0, 2, 0, 0, 1008)),
        ("3000_001 arrival (feeling 3)", hk.K_ARRIVE_OUT, (3,)),
        ("5012 she asks for one more place", hk.K_EXTEND_SPOT, ()),
        ("5030 leaving the spot", hk.K_BACK_OUT, ()),
        ("5030_000 his invitation (feeling 3)", hk.K_EXTEND_PROOM, (0, 3)),
        ("6000 his room (counter 2)", hk.K_ARRIVE_PROOM, (2,)),
        ("6001_000 leaving his room", hk.K_BACK_PROOM, ()),
        ("7000 parting (level 3)", hk.K_BYE, (3,)),
        ("7000 her invitation", hk.K_EXTEND_HROOM, (0,)),
        ("7010 her room", hk.K_ARRIVE_HROOM, ()),
        ("7011 leaving her room", hk.K_BACK_HROOM, ()),
        ("7020 parting after her room (level 3)", hk.K_BYE_HROOM, (3,)),
    ]
    count = {}
    for d in range(dates):
        ch.proom = False
        print("-- date %d (%s)" % (d + 1, girl))
        for label, kind, a in plan:
            t, why = ch.ask(kind, gid, a)
            name = tab[t - 1]["name"] if t else "NLPP's own lines"
            if t and tab[t - 1]["kind"] != kind:
                raise SystemExit("talk %d has kind %d, asked %d" % (t, tab[t - 1]["kind"], kind))
            count[(label, bool(t))] = count.get((label, bool(t)), 0) + 1
            print("  %-40s -> %-22s (%s)" % (label, name, why))
    print("-- arcade / NLPP per moment over %d dates:" % dates)
    for label, _, _ in plan:
        print("  %-40s arcade %d, NLPP %d" % (label, count.get((label, True), 0), count.get((label, False), 0)))
    import datetime
    print("-- dated walking talks of %s and their days (2026):" % girl)
    for i, t in enumerate(tab):
        if t["kind"] != hk.K_MOVE or not t["cond"][0]:
            continue
        days = []
        for n in range(365):
            dd = datetime.date(2026, 1, 1) + datetime.timedelta(n)
            for w in (0, 2):
                if Chooser(sel).eligible(t, [6, w, 2, 0, 0, dd.month * 100 + dd.day], 2026):
                    days.append(dd.strftime("%m/%d"))
                    break
        if t["cond"][0] in (C_PBDAY, C_HBDAY):
            days = ["(birthday flag)"]
        print("  %-12s %s%s" % (t["name"], " ".join(days[:3]), " ... %s (%d days)" % (days[-1], len(days))
                                if len(days) > 3 else ""))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "convert"
    if cmd == "convert":
        main_convert()
    elif cmd == "voices":
        append_voices()
    elif cmd == "check":
        sys.exit(1 if check() else 0)
    elif cmd == "simulate":
        simulate(sys.argv[2] if len(sys.argv) > 2 else "r", int(sys.argv[3]) if len(sys.argv) > 3 else 6)
