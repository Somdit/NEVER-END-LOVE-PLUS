# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""LovePlus Arcade '今日は何の日' (one line per calendar day, per girl) -> NLPP script source."""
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
import sdp
import nlpscript as ns
import local_paths

WORK = local_paths.WORK
SCRIPTS = os.path.join(WORK, "arcade", "script", "today")
OUT = os.path.join(WORK, "arcade", "today")
CLIPS = os.path.join(WORK, "nlpp", "dlc", "extra_clips", "arcade_today.tsv")
NAMES = os.path.join(WORK, "arcade", "sdp_names.tsv")
CONSTS = os.path.join(WORK, "consts.json")
MOT_DIR = local_paths.ARCADE_MOT
MOT_MAP = os.path.join(MOT_DIR, "mapping.tsv")
GIRLS = {"m": ("t", "高嶺", 0), "r": ("k", "小早川", 1), "n": ("a", "姉ヶ崎", 2)}
STEM = 520

ARCADE_MOTIONS = {
    "ds0_r_0010_5?": (1460, "ds0_r_0010", 0, ["ds0_r_0010_00"]),
    "ds0_r_0832_60": (1461, "ds0_r_0832p", 0, ["ds0_r_0832_60"]),
    "ds0_r_0834_60": (1462, "ds0_r_0834p", 0, ["ds0_r_0834_60"]),
    "ds0_r_0427_5?": (1463, "ds0_r_0427", 0, ["ds0_r_0427_00"]),
    "ds0_r_0832_6?": (1464, "ds0_r_0832", 2, ["ds0_r_0832_20", "ds0_r_0832_62"]),
    "ds0_n_0303_51": (1465, "ds0_n_0303p", 0, ["ds0_n_0303_51"]),
    "ds0_n_0830_60": (1466, "ds0_n_0830p", 0, ["ds0_n_0830_60"]),
}
FALLBACK = {ref: str(v[0]) for ref, v in ARCADE_MOTIONS.items()}

COORD_AUTO, COORD_UNIFORM, COORD_DATE = 0, 1, 3
STAGING_MODES = ("arcade", "keep")
STAGING = "arcade"
CAM_TODAY = {0: 59, 1: 142, 2: 226}
WALL_ANIM_ON = "@func_32010(1)"
BACKGROUNDS = {
    "wallpaper":     (359, ["bs_4210_99_00"], None),
    "autumn":        (96, ["bs_2032_99_01", "bs_2032_10_01"], 650),
    "spring_sakura": (216, ["bs_0007_02_01"], 640),
    "spring":        (280, ["bs_2070_99_01"], 380),
    "xmas":          (385, ["bs_5104_99_00"], 360),
    "newyear":       (399, ["bs_5401_09_01", "bs_5401_29_01"], 520),
    "winter":        (360, ["bs_4220_99_00"], 600),
}
TODAY_THEME = {
    0: (0x1000024, "STRM_BGM_NLPP_004", "today_theme.wav", 286364, 3951817, 100),
    1: (0x1000025, "STRM_BGM_NLPP_005", "today_theme_rinko.wav", 0, 3934579, 108),
    2: (0x1000026, "STRM_BGM_NLPP_006", "today_theme_nene.wav", 822857, 3908570, 101),
}


def read(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8", "cp932"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("cp932", "replace")


def consts():
    try:
        return json.load(open(CONSTS, encoding="utf-8"))
    except OSError:
        return {}


def faces(c):
    """NLPP face constant names (FACE_EXPRESSION_TYPE_*)."""
    return {k for k in c.get("CharacterFaceTypes", {}) if k.startswith("FACE_EXPRESSION_TYPE_")}


def motion_map(c):
    """arcade motion reference -> NLPP ScriptMotionList name (None: no NLPP id)."""
    names = c.get("ScriptMotionList", {})
    by_id = {}
    for k, v in names.items():
        by_id.setdefault(v, k)
    out = {}
    if os.path.exists(MOT_MAP):
        for row in csv.DictReader(open(MOT_MAP, encoding="utf-8"), delimiter="\t"):
            if row["script_group"] != "today":
                continue
            ref = row["reference"]
            ids = [int(x) for x in row["nlpp_motion_ids"].split()]
            if row["status"] == "nlpp_file" and ids:
                out[ref] = by_id[min(ids)]
            elif row["status"] == "nlpp_symbolic" and ref in names:
                out[ref] = ref
            else:
                out[ref] = FALLBACK.get(ref)
    for ref, name in FALLBACK.items():
        out.setdefault(ref, name)
    return out


def ms(x, default=None):
    try:
        return int(round(float(x) * 1000))
    except (TypeError, ValueError):
        return default


def parse_motions(text):
    """arcade motion/face commands -> [dict(ref, blend, time, faces=[(face, delay)])] (`@chrMotionSet/Next name[, blend s[, time s[, ?]]]`, `@chrFaceSet FACE_X[, delay s]`)."""
    steps = []
    pending = []
    for line in text.split("\n"):
        line = line.split("#")[0].strip()
        m = re.match(r"@chrMotion(?:Set|Next)\s+([^\s,]+)\s*(?:,\s*([\d.]+))?\s*(?:,\s*([\d.]+))?", line)
        if m:
            steps.append(dict(ref=m.group(1), blend=ms(m.group(2)), time=ms(m.group(3)), faces=pending))
            pending = []
            continue
        m = re.match(r"@chrFaceSet\s+FACE_(\w+)\s*(?:,\s*([\d.]+))?", line)
        if m:
            (steps[-1]["faces"] if steps else pending).append((m.group(1), ms(m.group(2), 0)))
    return steps


def parse_cases(text):
    """-> [(motion steps, wait ms before the voice, voice, line)] in file order."""
    out = []
    for blk in re.split(r"^\[case \d+\]", text, flags=re.M)[1:] if "[switch" in text else [text]:
        body = blk.split("【")[0]
        pm = re.search(r"@call\s+(\w_today_motion_\w+\.txt)", body)
        motion_text = read(os.path.join(SCRIPTS, pm.group(1))) if pm else body
        wm = re.search(r"@waitTime\s+([\d.]+)\s*\n\s*@voicePlay", body)
        vm = re.search(r"@voicePlay\s+(\S+)", blk)
        tm = re.search(r"【/[^】]*】\s*\n(.*?)(?:\n\s*\n|\Z|\n\[)", blk, re.S)
        if vm and tm:
            line = "".join(l.strip() for l in tm.group(1).split("\n") if l.strip() and not l.strip().startswith("@"))
            out.append((parse_motions(motion_text), ms(wm.group(1)) if wm else None, vm.group(1), line))
    return out


def emit_motions(steps, mmap, known, stats):
    """NLPP lines for an arcade motion chain, in NLPP's idiom: @motion + @setFace for the first, then @nextMotionQueue(m, 0, blend, time) + @setNextFaceQueue per following one."""
    def face_name(f):
        n = "FACE_EXPRESSION_TYPE_" + f
        if known and n not in known:
            stats["faces_unknown"].add(f)
            return None
        return n

    def base(ref):
        m = re.match(r"(ds0_\w_\d{4})_", ref)
        return m.group(1) if m else ref

    merged = []
    for st in steps:
        if st["ref"] not in mmap:
            stats["refs_unknown"].add(st["ref"])
        mot = mmap.get(st["ref"])
        fs = [n for n in (face_name(f) for f, _ in st["faces"]) if n]
        prev = merged[-1] if merged else None
        if prev and mot and prev["mot"] == mot and prev["base"] == base(st["ref"]):
            prev["faces"] += fs
            if prev["time"] and st["time"]:
                prev["time"] += st["time"]
            stats["parts_joined"] += 1
            continue
        merged.append(dict(mot=mot, base=base(st["ref"]), blend=st["blend"], time=st["time"], faces=fs))

    out = []
    first = True
    cur = None
    for st in merged:
        fs = st["faces"]
        face = fs[0] if fs else cur
        mot = st["mot"]
        if mot is None:
            stats["motions_skipped"] += 1
            if fs:
                out.append(("\t@setFace(%s)" if first else "\t@setNextFaceQueue(%s)") % face)
                cur = fs[-1]
            continue
        stats["motions"] += 1
        if first:
            blend = st["blend"] if st["blend"] is not None else 1000
            out.append("\t@motion(%s)" % ", ".join([mot, str(blend)] + ([str(st["time"])] if st["time"] else [])))
            if face:
                out.append("\t@setFace(%s)" % face)
            first = False
        else:
            if st["blend"] is None and st["time"] is None:
                out.append("\t@nextMotionQueue(%s)" % mot)
            else:
                blend = st["blend"] if st["blend"] is not None else 1000
                time = str(st["time"]) if st["time"] else "0x7fffffff"
                out.append("\t@nextMotionQueue(%s, 0, %d, %s)" % (mot, blend, time))
            if face:
                out.append("\t@setNextFaceQueue(%s)" % face)
        cur = fs[-1] if fs else face
    return out


def staging(stem, gid, mode=None):
    """<g>520_0000_0: the arcade's today_init / today_term around the dispatcher."""
    mode = mode or STAGING
    if mode not in STAGING_MODES:
        raise SystemExit("staging mode %r, expected one of %s" % (mode, ", ".join(STAGING_MODES)))
    g = "%d" % gid

    def bg(name):
        return "@setBackGround(%d)" % BACKGROUNDS[name][0]
    head = ["%%%s_0000_0" % stem] + ([
        "\t// arcade today_init: theme, camera, outfit, background by date (street clothes",
        "\t// only; the system wallpaper otherwise), fade in"] if mode == "arcade" else [
        "\t// arcade today_init without its outfit and background (staging keep): theme, camera, fade in"]) + [
        "\t@setInterruptSkinship(0)",
        "\t@setInterruptCamera(0)"]
    if mode == "keep":
        setup = [
            "\t@fadeout(500)",
            "\t@cmdAllWait()",
            "\t@sdBgmCall(%#x)" % TODAY_THEME[gid][0],
            "\t@func_32009(%s)" % g,
            "\t@camSetType(%d)" % CAM_TODAY[gid],
            "\t@func_32009()"]
    else:
        setup = arcade_setup(g, gid, bg)
    tail = [
        "\t@motion(LN_TSUUJYOU_01_00, 0)",
        "\t@setFace(FACE_EXPRESSION_TYPE_NORMAL)",
        "\t@waitTime(500)",
        "\t@cmdAllWait()",
        "\t@fadein()",
        "\t@cmdAllWait()",
        "\t@func_32006(@getDateTimeParameterMonth(), @getDateTimeParameterDay())",
        "\tcall %%%s_0001_0" % stem,
        "\t@func_32007()",
        "\t// arcade today_term: BGM out over 3 s, fade out",
        "\t@sdBgmStop(3000)",
        "\t@fadeout()",
        "\t@cmdAllWait()"]
    if mode == "arcade":
        tail += ["\t@func_32010(0)", "\t@func_32008(0)"]
    tail += [
        "\t@setInterruptSkinship(1)",
        "\t@setInterruptCamera(1)",
        "\texit"]
    return head + setup + tail


def arcade_setup(g, gid, bg):
    """staging 'arcade': fade out, model off, theme, camera, dated outfit and picture, on."""
    return [
        "\t@func_32008(1)",
        "\tVARL_0 = @getDateTimeParameterMonth()",
        "\tVARL_1 = @getDateTimeParameterDay()",
        "\t@fadeout(500)",
        "\t@cmdAllWait()",
        "\t@off()",
        "\t@waitTime(200)",
        "\t@cmdAllWait()",
        "\t@sdBgmCall(%#x)" % TODAY_THEME[gid][0],
        "\t@func_32009(%s)" % g,
        "\t@camSetType(%d)" % CAM_TODAY[gid],
        "\t@func_32009()",
        "\tif @isSchoolHoliday()",
        "\t\t@fashionCoordinate(%s, %d)" % (g, COORD_DATE),
        "\t\tif VARL_0 >= 9 && VARL_0 <= 11",
        "\t\t\t" + bg("autumn"),
        "\t\telsif VARL_0 == 3",
        "\t\t\t" + bg("spring_sakura"),
        "\t\telsif VARL_0 == 4 && VARL_1 <= 15",
        "\t\t\t" + bg("spring_sakura"),
        "\t\telsif VARL_0 == 4 || VARL_0 == 5",
        "\t\t\t" + bg("spring"),
        "\t\telsif VARL_0 == 12",
        "\t\t\t" + bg("xmas"),
        "\t\telsif VARL_0 == 1 && VARL_1 <= 15",
        "\t\t\t" + bg("newyear"),
        "\t\telsif VARL_0 <= 2",
        "\t\t\t" + bg("winter"),
        "\t\telse",
        "\t\t\t// summer: the arcade sets no background",
        "\t\t\t" + bg("wallpaper"),
        "\t\t\t" + WALL_ANIM_ON,
        "\t\tend",
        "\telse",
        "\t\t// school day: uniform, no background = the system wallpaper",
        "\t\t@fashionCoordinate(%s, %d)" % (g, COORD_UNIFORM),
        "\t\t" + bg("wallpaper"),
        "\t\t" + WALL_ANIM_ON,
        "\tend",
        "\t@on(%s)" % g]


def entry(stem, gid, mode=None):
    """<g>520_0002_0: the standby entry (TBIN, today_package.TODAY_GATE: her RTC tree, the plugin's once-per-3DS-day gate)."""
    mode = mode or STAGING
    out = ["", "%%%s_0002_0" % stem,
           "\t@func_32027(%d, 0)" % gid,
           "\t@setInterruptCamera(0)",
           "\tcall %%%s_0000_0" % stem]
    if mode == "arcade":
        out += ["\t// back to what the real-time screen showed (as the standby comm session does)",
                "\t@off()",
                "\tVARL_3 = @getNowSpotId()",
                "\t@setBackGround(VARL_3)",
                "\t@fashionCoordinate(%d, %d)" % (gid, COORD_AUTO)]
    out += ["\t@setInterruptCamera(1)",
            "\texit"]
    return out


def main():
    global STAGING
    if "--staging" in sys.argv:
        STAGING = sys.argv[sys.argv.index("--staging") + 1]
        if STAGING not in STAGING_MODES:
            raise SystemExit("--staging %s: expected one of %s" % (STAGING, ", ".join(STAGING_MODES)))
    print("staging: %s" % STAGING)
    c = consts()
    known = faces(c)
    mmap = motion_map(c)
    stats = dict(motions=0, motions_skipped=0, parts_joined=0, faces_unknown=set(), refs_unknown=set())
    packs = {}
    for row in csv.reader(io.StringIO(open(NAMES, encoding="utf-8").read()), delimiter="\t"):
        if len(row) > 1:
            packs.setdefault(row[1], row[0])
    import hiragana
    read_kana = hiragana.Reader()
    os.makedirs(os.path.join(OUT, "src"), exist_ok=True)
    os.makedirs(os.path.dirname(CLIPS), exist_ok=True)
    clips = []
    for g, (letter, speaker, gid) in GIRLS.items():
        stem = "%s%03d" % (letter, STEM)
        days, special = {}, []
        for f in sorted(os.listdir(SCRIPTS)):
            if not f.startswith(g + "_today_") or "motion" in f or "init" in f or "term" in f or "0sp" in f:
                continue
            for case in parse_cases(read(os.path.join(SCRIPTS, f))):
                m = re.search(r"(\d+)月(\d+)日", case[3])
                if m and "_sp" not in f:
                    days[(int(m.group(1)), int(m.group(2)))] = case
                else:
                    special.append(case)
        src = ["//@stem dir=script stem=%s" % stem] + staging(stem, gid) + entry(stem, gid) + [
            "", "%%%s_0001_0" % stem,
            "\tVARL_0 = @getDateTimeParameterMonth()", "\tVARL_1 = @getDateTimeParameterDay()",
            "\tcase VARL_0"]
        for mo in range(1, 13):
            ds = sorted(d for (mm, d) in days if mm == mo)
            if not ds:
                continue
            src += ["\twhen %d" % mo, "\t\tcase VARL_1"]
            for d in ds:
                src += ["\t\twhen %d" % d, "\t\t\tcall %%%s_%02d%02d_0" % (stem, mo, d)]
            src += ["\t\telse", "\t\t\tcall %%%s_1300_0" % stem, "\t\tend"]
        src += ["\telse", "\t\tcall %%%s_1301_0" % stem, "\tend", "\texit"]
        rows = []
        blocks = [("%02d%02d" % k, v) for k, v in sorted(days.items())] + \
                 [("13%02d" % i, v) for i, v in enumerate(special)]
        for num, (steps, wait, voice, line) in blocks:
            tid = "TXN_%s_%s_0_000" % (stem.upper(), num)
            src.append("%%%s_%s_0" % (stem, num))
            src += emit_motions(steps, mmap, known, stats)
            if wait:
                src += ["\t@waitTime(%d)" % wait, "\t@cmdAllWait()"]
            src += ["\tmsgTextDisp %s" % tid, "\texit"]
            rows.append((tid, speaker, line, voice))
            wav = os.path.join(OUT, "wav", voice + ".wav")
            if not os.path.exists(wav) and voice in packs:
                os.makedirs(os.path.dirname(wav), exist_ok=True)
                kind, ents = sdp.read_pack(os.path.join(sdp.SOUND, packs[voice]))
                e = next(x for x in ents if x.name == voice)
                with open(os.path.join(sdp.SOUND, packs[voice]), "rb") as fh:
                    fh.seek(e.off)
                    sdp.write_wav(wav, e.decode(fh.read(e.size)), e.channels, e.rate)
            if os.path.exists(wav):
                clips.append((wav, read_kana(line), voice))
        open(os.path.join(OUT, "src", stem + ".txt"), "w", encoding="utf-8").write("\n".join(src) + "\n")
        with open(os.path.join(OUT, "src", stem + ".csv"), "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["ＩＤ", "話者", "テキスト", "ボイス", "待ち"])
            for tid, sp, line, voice in rows:
                w.writerow([tid, sp, line, voice.upper(), 0])
        print("%s: %d days, %d special lines" % (stem, len(days), len(special)))
    print("motions: %d played, %d without an NLPP id (previous motion kept), %d part references joined" % (
        stats["motions"], stats["motions_skipped"], stats["parts_joined"]))
    if stats["faces_unknown"]:
        print("arcade faces NLPP lacks (dropped): %s" % " ".join(sorted(stats["faces_unknown"])))
    if stats["refs_unknown"]:
        print("motion references not in mapping.tsv (dropped): %s" % " ".join(sorted(stats["refs_unknown"])))
    with open(CLIPS, "w", encoding="utf-8") as fh:
        fh.write("# arcade 今日は何の日 clips: path, kana reading, voice name\n")
        for wav, reading, name in clips:
            fh.write("%s\t%s\t%s\n" % (wav, reading, name.upper()))
    print("%d clips -> %s" % (len(clips), CLIPS))


if __name__ == "__main__":
    main()
