# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's communication screen (the ラブポイント commands) in New Love Plus+."""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns

ROOT = ns.ROOT
MASTER = os.path.join(local_paths.WORK, "master", "json")
KEYMAP = os.path.join(local_paths.WORK, "nlpp", "dlc", "every", "keymap.json")
EVERY_BIN = os.path.join(local_paths.WORK, "nlpp", "dlc", "every", "romfs", "script", "bin", "script")
OUT = os.path.join(local_paths.WORK, "nlpp", "dlc", "comm")

GIRLS = (("tkn", "t", 0, 1, 0), ("kby", "k", 1, 2, 85), ("ang", "a", 2, 3, 167))
GIRL_BY_PREFIX = {g[0]: g for g in GIRLS}

STEM_NUM = 297
PRIORITY = 160
GATE_FLAG = 0x9000FF01
GATE = (0x1E, 0, (1 << 32) | GATE_FLAG)

TURNS = 6
TARGET = 250
LP_MAX = 1000
BORDERS = (250, 500, 750)
SKINSHIP_GAIN = 30
RANK_BORDERS = (250, 400, 550, 750)
NO_REPEAT_DAYS = 7
DECK_PER_TYPE = 2
GAIN_K = 265
SCORE_RATE = (25, 100, 125)
RATE_BASE = {2: 3000, 3: 4000, 4: 5000}
RATE_PER_LEVEL = 50
SIT_START = {1: (50, 30, 20), 2: (40, 50, 25), 3: (35, 35, 50), 4: (30, 25, 60)}
SIT_DELTA = {1: (12, 0, -4), 2: (0, 12, 0), 3: (4, -4, 8), 4: (-4, 4, 12), 5: (-6, 0, 16), 0: (-3, -3, -3)}
REWARD_FEELING = (0, 3, 5, 8, 12)
REWARD_TOKIMEKI = (0, 1, 2, 3, 5)
REWARD_POINTS = (2, 5, 8, 12, 20)

PLACE_SCHOOL, PLACE_PARK, PLACE_ROOM, PLACE_ROOM_NIGHT = 1, 2, 3, 4
SPOT_SCHOOL = 157
SPOT_PARK = 2
ROOM_SPOT = {"tkn": 483, "kby": 484, "ang": 485}
COORD_AUTO, COORD_UNIFORM, COORD_DATE, COORD_PAJAMA, COORD_ROOMWEAR = 0, 1, 3, 6, 10


def place_bgm():
    import collections
    import vr_adapt
    names = vr_adapt.bcsar_names()
    rows = json.load(open(os.path.join(MASTER, "MapMaster.json"), encoding="utf-8"))["map_info_list"]["master_spot_manage"]

    def bgm(spot):
        c = collections.Counter(r["msm_bgm"] for r in rows if r["msm_spot_id"] == spot and r["msm_bgm"]
                                and r["msm_love_each_other"])
        if not c:
            c = collections.Counter(r["msm_bgm"] for r in rows if r["msm_spot_id"] == spot and r["msm_bgm"])
        name = c.most_common(1)[0][0]
        if name not in names:
            raise ValueError("BGM %s of spot %d is not in NLPP's bcsar" % (name, spot))
        return names[name]
    room = {"tkn": bgm(37), "kby": bgm(41), "ang": bgm(44)}
    return {PLACE_SCHOOL: bgm(SPOT_SCHOOL), PLACE_PARK: bgm(SPOT_PARK), PLACE_ROOM: room, PLACE_ROOM_NIGHT: room}


def place(weekday, hour):
    """EVERY's MstLovePlusTimeTable by the hour (same for all girls): school days 8-17 (Sat 8-15) at school in uniform."""
    if indoor(weekday, hour) == 0:
        return PLACE_SCHOOL
    if hour >= 22 or hour <= 5:
        return PLACE_ROOM_NIGHT
    if (weekday == 0 or weekday == 6) and 9 <= hour <= 17:
        return PLACE_PARK
    return PLACE_ROOM


TYPE_NAMES = {1: "聞く", 2: "話す", 3: "見る", 4: "ふれあう", 5: "キメる"}
TYPE_ROMAJI = {1: "kaiwa", 2: "sasou", 3: "miru", 4: "hureai", 5: "kimeru"}

COND_LP_UPPER, COND_LP_LOWER, COND_FEELING5 = 2, 3, 11
COND_SEASON, COND_TIMEZONE, COND_SPOT, COND_NOT_SPOT, COND_INDOOR = 21, 22, 31, 32, 33
COND_NEVER = (12, 13, 14, 15, 51, 52, 53, 54, 55, 56, 57, 58)


def time_zone(hour):
    """EVERY's Timezone condition / MstLovePlusTimeTable term: 1 morning .. 4 night."""
    if 5 <= hour <= 10:
        return 1
    if 11 <= hour <= 15:
        return 2
    if 16 <= hour <= 18:
        return 3
    return 4


def indoor(weekday, hour):
    """her place by MstLovePlusTimeTable (same for all girls): school (outdoor: courtyard or rooftop) Mon-Fri 8-17 and Sat 8-15, else her room."""
    if 1 <= weekday <= 5 and 8 <= hour <= 17:
        return 0
    if weekday == 6 and 8 <= hour <= 15:
        return 0
    return 1


def _load(name):
    return json.load(open(os.path.join(MASTER, name + ".json"), encoding="utf-8"))


def indoor_spots():
    rows = _load("MapMaster")["map_info_list"]["master_spot_manage"]
    return sorted({r["msm_spot_id"] for r in rows if r["msm_inhouse"] > 0})


def season_masks():
    """SeasonMaster ms_id -> 12-bit month mask (bit 0 = January)."""
    d = _load("SeasonMaster")
    rows = next(v for v in d.values() if isinstance(v, list))
    out = {}
    keys = ("ms_jan", "ms_feb", "ms_mar", "ms_apl", "ms_may", "ms_jun", "ms_jul", "ms_aug", "ms_sep", "ms_oct",
            "ms_nov", "ms_dec")
    for r in rows:
        out[r["ms_id"]] = sum(1 << i for i, k in enumerate(keys) if r[k])
    return out


def commands():
    """{(gid, cmd id): dict(name, category, type, label)}."""
    d = _load("DateCommandMaster")
    out = {}
    for r in d["date_command_list"]:
        out[(r["mcdc_gid"], r["mcdc_id"])] = dict(name=r["mcdc_name"], category=r["mcdc_category"],
                                                  type=r["mcdc_id"] // 1000, label=r["mcdc_label"])
    return out


def rules():
    """{(gid, cmd id): [rule]} sorted by priority."""
    d = _load("DateCommandMaster")
    out = collections.defaultdict(list)
    for r in d["date_command_condition_control_list"]:
        conds = [(r["mdcc_condition_id%d" % i], r["mdcc_condition_value%d" % i]) for i in range(1, 6)
                 if r["mdcc_condition_id%d" % i]]
        eff = next(((r["mdcc_result_id%d" % i], r["mdcc_result_value%d" % i]) for i in range(1, 4)
                    if r["mdcc_result_id%d" % i]), None)
        out[(r["mdcc_gid"], r["mdcc_mcdcid"])].append((r["mdcc_priority"], conds, eff))
    return {k: [dict(conds=c, effect=e) for _, c, e in sorted(v, key=lambda x: x[0])] for k, v in out.items()}


def card_title(name):
    """'［ちょっと一息］高嶺愛花' -> 'ちょっと一息'."""
    m = re.match(r"[［\[](.*?)[］\]]", name)
    return m.group(1) if m else name


def cards():
    """CardMaster rows in its order (the order of cards.inc and of the save's counters)."""
    d = _load("CardMaster")
    out = []
    for r in d["card_info_list"]:
        gid = 1 if r["mc_girl_manaka"] else 2 if r["mc_girl_rinko"] else 3 if r["mc_girl_nene"] else 0
        out.append(dict(
            id=r["mc_id"], gid=gid, rarity=r["mc_rarity"], type=r["mc_attr_date"], cmd=r["mc_mcdcid"],
            title=card_title(r["card_name"]), tension=r["mc_base_add_tension"],
            sit=(r["mc_situation_happy"], r["mc_situation_aggressive"], r["mc_situation_romantic"]),
            up=(r["mc_st_happy_upper"], r["mc_st_aggressive_upper"], r["mc_st_romantic_upper"]),
            lo=(r["mc_st_happy_lower"], r["mc_st_aggressive_lower"], r["mc_st_romantic_lower"]),
            w=(r["mc_st_happy_weight"], r["mc_st_aggressive_weight"], r["mc_st_romantic_weight"]),
            max_level=r["max_card_level"]))
    return out


def starter_cards(all_cards, gid):
    """the deck before the card mode (mode 2) exists: per command type her two cards of the lowest rarity (ties: CardMaster order), so every button has cards."""
    out = []
    for t in range(1, 6):
        mine = sorted((i for i, c in enumerate(all_cards) if c["gid"] == gid and c["type"] == t),
                      key=lambda i: (all_cards[i]["rarity"], i))
        out += mine[:DECK_PER_TYPE]
    return out


POOL_GREET = 0
POOL_TALK = 5
POOL_ASK = 6
POOL_LOOK = 7
POOL_TOUCH = 8
POOL_FINISH = 9
POOL_KISS = 10
POOL_END = 11
END_BY_HOUR = ("tkn_kp09_102_0020", "tkn_kp09_103_0040", "tkn_kp09_104_0040", "tkn_kp09_104_0050", "tkn_kp09_104_0060",
               "kby_kp09_103_0040", "kby_kp09_104_0020",
               "ang_kp09_103_0040", "ang_kp09_104_0040", "ang_kp09_104_0050", "ang_kp09_104_0060")
POOL_PART_HIT = 14
POOL_PART_MISS = 20
POOL_COUNT = 26
PARTS = ("頭", "額", "耳", "頬", "口", "肩")
PART_WORDS = ((0, ("頭", "髪")), (1, ("額", "おでこ")), (2, ("耳",)), (3, ("頬", "ほっぺ", "つつく")),
              (4, ("唇", "口")), (5, ("肩",)))
KISS_COMMANDS = ("抱きしめる", "キスをしようとする", "好きな気持ちを伝える", "甘える")


def part_of(cmd_name):
    for p, words in PART_WORDS:
        if any(w in cmd_name for w in words):
            return p
    return -1


def load_keymap():
    return json.load(open(KEYMAP, encoding="utf-8"))["keys"]


_bundle_cache = {}


def bundle_keys(stem):
    if stem not in _bundle_cache:
        p = os.path.join(EVERY_BIN, stem + ".sbin2")
        _bundle_cache[stem] = ({ns.key_name(kb) for kb, _ in ns.read_bundle(p).records}
                               if os.path.exists(p) else set())
    return _bundle_cache[stem]


def compiled(key):
    """the key's block exists in the DLC bundles (scenes that failed to compile do not)."""
    return key in bundle_keys(key[:4])


def reactions(girl, keymap=None):
    """[(pool, level, key, every name)] of one girl."""
    keymap = keymap or load_keymap()
    pre = girl
    out = []

    def add(pool, level, name):
        key = keymap.get(name)
        if key and compiled(key):
            out.append((pool, level, key, name))
    for name in sorted(keymap):
        m = re.match(r"^%s_kp(\d\d)_(\d{3})_\d{4}_\d$" % pre, name)
        if m:
            kp, grp = m.group(1), int(m.group(2))
            if kp == "02" and 205 <= grp <= 209:
                add(POOL_GREET + grp - 205, 0, name)
            elif kp == "03" and grp == 301:
                add(POOL_TALK, 0, name)
            elif kp == "03" and grp in (204, 207, 208):
                add(POOL_ASK, 0, name)
            elif kp == "03" and 401 <= grp <= 405:
                add(POOL_TOUCH, 0, name)
            elif kp == "06":
                add(POOL_LOOK, 0, name)
            elif kp == "08" and grp <= 302:
                add(POOL_FINISH, 0, name)
            elif kp == "09":
                add(POOL_GREET if name[:-2] in END_BY_HOUR else POOL_END + {101: 2, 102: 0, 103: 1, 104: 2}[grp], 0, name)
            continue
        m = re.match(r"^%s(\d\d)_(ss|ks)(\d\d)_(\d)\d\d_\d{4}_\d$" % pre, name)
        if m:
            lv, fam, cat, kind = int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4))
            if lv < 1:
                continue
            if fam == "ss" and 5 <= cat <= 10 and kind in (1, 2):
                add((POOL_PART_HIT if kind == 1 else POOL_PART_MISS) + cat - 5, lv, name)
            elif fam == "ks" and cat == 2 and kind == 1:
                add(POOL_KISS, lv, name)
    return out


class Model:
    """everything the plugin, the simulator and the scripts share."""

    def __init__(self):
        self.cards = cards()
        self.commands = commands()
        self.rules = rules()
        self.seasons = season_masks()
        self.indoor_spots = indoor_spots()
        km = load_keymap()
        self.react = {g[0]: reactions(g[0], km) for g in GIRLS}


def strings(model):
    """every Japanese string the plugin draws at run time (the glyph subset of the UI pack)."""
    s = set(TYPE_NAMES.values())
    for (gid, cid), c in model.commands.items():
        s.add(c["name"])
    for c in model.cards:
        s.add(c["title"])
    s.update(UI_TEXT.values())
    return s


UI_TEXT = {
    "turns": "残りターン", "rate": "成功率", "gain": "ラブポイント", "back": "もどる", "skinship": "スキンシップ",
    "nocard": "カードがありません", "sessions": "今日はもうおしまい", "result": "デート結果", "next": "つぎへ",
    "level": "なかよし度", "target": "目標", "points": "ポイント", "feeling": "気持ち", "pick": "カードをえらんでね",
}


def stem(girl):
    return "%s%03d" % (GIRL_BY_PREFIX[girl][1], STEM_NUM)


def key(girl, block, kind=0):
    return "%s_%04d_%d" % (stem(girl), block, kind)


SESSION_BLOCK = 0
DISPATCH_BLOCK = 1
DISPATCH_CHUNK = 120
LOOP_BLOCK = 90
LPM_BLOCK = 100
TALK_BLOCK = 101
END_CODE = 10000
CAMERA_CODE = 9000
CAMERA_BLOCK = 330
PHOTO_STEM = 973
LPM_STEM = 954
DLC_PICKER, DLC_P = 298, 3
DATE_BLOCK = 300
DATE_STEM = 900
SEG_BEGIN, SEG_SPOT, SEG_FREE, SEG_END = 1, 2, 3, 4
SEG_TEST = 5
DATE_TEST_BLOCK = 310
PLAN_BLOCK = 320
SEG_PLANNED = 6
SEG_MEAL = 7
CMD_REACT_EXTRA = os.path.join(local_paths.WORK, "nlpp", "dlc", "comm", "cmd_react_extra.tsv")
CMD_REACT_LINE_BLOCK = 700
SPEAKER = {"tkn": "高嶺", "kby": "小早川", "ang": "姉ヶ崎"}


def cmd_react_extra(girl):
    """the extra cases of `girl` in dispatcher order: [(case, call or None, txn row or None, face, stand motion)]."""
    import csv as _csv
    if not os.path.exists(CMD_REACT_EXTRA):
        return []
    out = []
    with open(CMD_REACT_EXTRA, encoding="utf-8", newline="") as f:
        for r in _csv.DictReader(f, delimiter="\t"):
            if r["girl"] != girl:
                continue
            out.append((int(r["case"]), r["call"] or None, r))
    out.sort(key=lambda x: x[0])
    return out


def cmd_react_rows(girl):
    """the line table rows of the one-line blocks: [id, speaker, text, voice, wait]."""
    rows = []
    for k, (case, call, r) in enumerate(cmd_react_extra(girl)):
        if call:
            continue
        rows.append([line_txn(girl, k), SPEAKER[girl], r["text"], r["voice"], "0"])
    return rows


def line_txn(girl, k):
    return "TXN_%s_%04d_0_000" % (stem(girl).upper(), CMD_REACT_LINE_BLOCK + k)


def _outfit_test(gno, vr=True):
    """the plugin's Debug outfit test (comm.cpp OutfitTest) inside a debug request: @func_32024(14..17) = top part, top colour, bottom part (0 = keep), bottom colour."""
    return _outfit_apply(gno, "\t\t") + _coord_hold(gno) + _hair_test(gno) + (_vr_test(gno) if vr else [])


def _scene_pose(gno, cam=True):
    t = [g[4] for g in GIRLS if g[2] == gno][0]
    return (["@camSetType(%d)" % t] if cam else []) + [
            "@on(%d)" % gno,
            "@motion(LN_TSUUJYOU_01_00, 0)",
            "@setFace(FACE_EXPRESSION_TYPE_NORMAL)",
            "@waitTime(500)",
            "@cmdAllWait()"]


def _outfit_apply(gno, ind, pose=False):
    """put on what @func_32024(14..18) ask (nothing when (14) and (18) are 0)."""
    lines = pose if isinstance(pose, list) else _scene_pose(gno) if pose else None
    on = ["\t" + s for s in lines] if lines else ["\t@on(%d)" % gno]
    return [ind + s for s in [
            "VARL_1 = @func_32024(14)",
            "VARL_2 = @func_32024(18)",
            "if VARL_1 > 0 || VARL_2 > 0",
            "\t@fadeout(300)",
            "\t@cmdAllWait()",
            "\t@off()"] + ["\t" + s for s in _outfit_set(gno)] + on + [
            "\t@fadein()",
            "\t@cmdAllWait()",
            "end"]]


def _outfit_set(gno):
    """the clothes change itself, with VARL_1 = (14) and VARL_2 = (18) already read: (18) her own outfit (@fashionCoordinate auto), (14..17) up to two parts."""
    return ["if VARL_2 > 0",
            "\t@fashionCoordinate(%d, %d)" % (gno, COORD_AUTO),
            "end",
            "if VARL_1 > 0",
            "\tVARL_2 = @func_32024(15)",
            "\t@fashionSetCloth(%d, VARL_1, VARL_2)" % gno,
            "\tVARL_1 = @func_32024(16)",
            "\tif VARL_1 > 0",
            "\t\tVARL_2 = @func_32024(17)",
            "\t\t@fashionSetCloth(%d, VARL_1, VARL_2)" % gno,
            "\tend",
            "end"]


def _coord_put_off(gno, ind):
    """a put the plugin has handed over ((30) = 1, the parts in (14..18)) goes on while she is off (the opening, the way out, the hold without a scene), then is acknowledged with (28)."""
    return [ind + s for s in [
            "VARL_1 = @func_32024(30)",
            "if VARL_1 > 0",
            "\tVARL_1 = @func_32024(14)",
            "\tVARL_2 = @func_32024(18)"] + ["\t" + s for s in _outfit_set(gno)] + [
            "\t@func_32024(28)",
            "end"]]


def _coord_hold(gno):
    return ["\t\tVARL_3 = @func_32024(26)",
            "\t\tif VARL_3 > 0",
            "\t\t\t@setInterruptSkinship(0)",
            "\t\t\t@setInterruptCamera(0)",
            ":L0901",
            "\t\t\tif VARL_3 > 1"] + _coord_open(gno, "\t\t\t\t") + [
            ":L0900",
            "\t\t\t\tVARL_3 = @func_32024(26)",
            "\t\t\t\tif VARL_3 > 1",
            "\t\t\t\t\tVARL_1 = @func_32024(27)",
            "\t\t\t\t\tif VARL_1 > 0"] + _outfit_apply(gno, "\t\t\t\t\t\t", pose=_scene_pose(gno, cam=False)) + [
            "\t\t\t\t\t\t@motion(AN_WARAU_01_00)",
            "\t\t\t\t\t\t@setFace(FACE_EXPRESSION_TYPE_NIKKORI)",
            "\t\t\t\t\t\t@nextMotion(LN_TSUUJYOU_01_00)",
            "\t\t\t\t\t\t@setNextFace(FACE_EXPRESSION_TYPE_NORMAL)",
            "\t\t\t\t\t\t@func_32024(28)",
            "\t\t\t\t\tend",
            "\t\t\t\t\t@waitTime(100)",
            "\t\t\t\t\t@cmdAllWait()",
            "\t\t\t\t\tgoto L0900",
            "\t\t\t\tend",
            "\t\t\t\t@fadeout()",
            "\t\t\t\t@cmdAllWait()",
            "\t\t\t\t@off()"] + _coord_put_off(gno, "\t\t\t\t") + [
            "\t\t\t\t@func_32008(0)",
            "\t\t\t\tVARL_1 = @getNowSpotId()",
            "\t\t\t\t@setBackGround(VARL_1)",
            "\t\t\tend",
            "\t\t\tif VARL_3 > 0"] + _coord_put_off(gno, "\t\t\t\t") + [
            "\t\t\t\t@waitTime(100)",
            "\t\t\t\t@cmdAllWait()",
            "\t\t\t\tVARL_3 = @func_32024(26)",
            "\t\t\t\tgoto L0901",
            "\t\t\tend",
            "\t\t\t@setInterruptSkinship(1)",
            "\t\t\t@setInterruptCamera(1)",
            "\t\tend"]


COORD_BG_SPOT = 262
COORD_BG_PICTURES = ["bs_1082_92_17"]
COORD_BG_RGB = (255, 255, 255)


def _coord_open(gno, ind):
    return [ind + s for s in [
            "@fadeout(500)",
            "@cmdAllWait()",
            "@off()",
            "@func_32008(2)",
            "@setBackGround(%d)" % COORD_BG_SPOT,
            "@setUmbrellaType(0)"]] + _coord_put_off(gno, ind) + [ind + s for s in [
            "@waitTime(100)",
            "@cmdAllWait()"]] + _coord_put_off(gno, ind) + [ind + s for s in _scene_pose(gno, cam=False) + [
            "@fadein()",
            "@cmdAllWait()"]]


LETTER_BY_GNO = {0: "t", 1: "k", 2: "a"}
VR_TEST_EVENTS = {1: 512, 2: 513}
VR_TEST_GIRLS = (1,)


def _hair_test(gno):
    """the plugin's Debug hair cycle (comm.cpp HairTest): @func_32024(19) = a stock hair part id to put on (fashionSetCloth's two-argument form, as NLPP's own a050_0212 calls; her hair colour stays), faded out and shown again so the model reloads."""
    return ["\t\tVARL_1 = @func_32024(19)",
            "\t\tif VARL_1 > 0",
            "\t\t\t@fadeout(300)",
            "\t\t\t@cmdAllWait()",
            "\t\t\t@off()",
            "\t\t\t@fashionSetCloth(%d, VARL_1)" % gno,
            "\t\t\t@on(%d)" % gno,
            "\t\t\t@fadein()",
            "\t\t\t@cmdAllWait()",
            "\t\tend"]


def _vr_test(gno):
    """the plugin's Debug VR event test: @func_32024(20) = 1 her room (<g>512), 2 the TGS classroom (<g>513)."""
    if gno not in VR_TEST_GIRLS:
        return []
    out = ["\t\tVARL_1 = @func_32024(20)"]
    for v, num in sorted(VR_TEST_EVENTS.items()):
        out += ["\t\tif VARL_1 == %d" % v,
                "\t\t\t@setInterruptCamera(0)",
                "\t\t\tcall %%%s%03d_0000_0" % (LETTER_BY_GNO[gno], num),
                "\t\t\t@setInterruptCamera(1)",
                "\t\tend"]
    return out


def _date_test(gno):
    girl = next(g[0] for g in GIRLS if g[2] == gno)
    return ["\t\tVARL_1 = @func_32024(21)",
            "\t\tif VARL_1 > 0",
            "\t\t\tif @func_32026(%d, @getNowSpotId(), %d, 0) > 0" % (SEG_TEST, gno),
            "\t\t\t\tcall %%%s" % key(girl, DATE_TEST_BLOCK),
            "\t\t\tend",
            "\t\tend"]


def _date_real_test(gno):
    girl = next(g for g in GIRLS if g[2] == gno)
    out = ["\t\tVARL_1 = @func_32024(23)"]
    for k, blk in ((1, 1000), (2, 1100), (3, 1200)):
        out += ["\t\tif VARL_1 == %d" % k,
                "\t\t\tcall %%%s%03d_%04d_1" % (girl[1], DATE_STEM, blk),
                "\t\tend"]
    return out + ["\t\tif VARL_1 > 0",
                  "\t\t\t@fadeout()",
                  "\t\t\t@cmdAllWait()",
                  "\t\t\t@off()",
                  "\t\t\tVARL_3 = @getNowSpotId()",
                  "\t\t\t@setBackGround(VARL_3)",
                  "\t\t\t@on(%d)" % gno,
                  "\t\t\t@fadein()",
                  "\t\t\t@cmdAllWait()",
                  "\t\t\t@setInterruptSkinship(1)",
                  "\t\t\t@setInterruptCamera(1)",
                  "\t\tend"]


STREET_SPOT = 467
WALK_CAM = {0: 7, 1: 92, 2: 174}
STREET_SPEED = 7000
STREET_MS = 45000


def _street_test(gno):
    return ["\t\tVARL_1 = @func_32024(22)",
            "\t\tif VARL_1 > 0",
            "\t\t\t@setInterruptSkinship(0)",
            "\t\t\t@setInterruptCamera(0)",
            "\t\t\t@fadeout(300)",
            "\t\t\t@cmdAllWait()",
            "\t\t\t@setBackGround(%d)" % STREET_SPOT,
            "\t\t\t@bgMove3DSpeed(%d)" % STREET_SPEED,
            "\t\t\t@bgMove3DResetOffset()",
            "\t\t\t@camSetType(%d)" % WALK_CAM[gno],
            "\t\t\t@on(%d)" % gno,
            "\t\t\t@motion(LW_TSUUJYOU_01_00, 0)",
            "\t\t\t@waitTime(500)",
            "\t\t\t@cmdAllWait()",
            "\t\t\t@fadein()",
            "\t\t\t@cmdAllWait()",
            "\t\t\t@bgMoveStart()",
            "\t\t\t@waitTime(%d)" % STREET_MS,
            "\t\t\t@cmdAllWait()",
            "\t\t\t@bgMoveStop()",
            "\t\t\t@fadeout()",
            "\t\t\t@cmdAllWait()",
            "\t\t\t@off()",
            "\t\t\tVARL_3 = @getNowSpotId()",
            "\t\t\t@setBackGround(VARL_3)",
            "\t\t\t@on(%d)" % gno,
            "\t\t\t@fadein()",
            "\t\t\t@cmdAllWait()",
            "\t\t\t@setInterruptSkinship(1)",
            "\t\t\t@setInterruptCamera(1)",
            "\t\tend"]


def _scene_open(girl, ind):
    _, _, gno, _, cam = GIRL_BY_PREFIX[girl]
    bgms = place_bgm()

    def bgm(p):
        b = bgms[p]
        return "\t@sdBgmCall(%#x)" % (b[girl] if isinstance(b, dict) else b)
    return [ind + s for s in [
            "@setInterruptSkinship(0)",
            "@setInterruptCamera(0)",
            "@fadeout(500)",
            "@cmdAllWait()",
            "@off()",
            "@waitTime(200)",
            "@cmdAllWait()",
            "@sdBgmStop(500)",
            "VARL_2 = @func_32024(4)",
            "if VARL_2 == %d" % PLACE_SCHOOL,
            "\t@setBackGround(%d)" % SPOT_SCHOOL,
            "\t@fashionCoordinate(%d, %d)" % (gno, COORD_UNIFORM),
            bgm(PLACE_SCHOOL),
            "elsif VARL_2 == %d" % PLACE_PARK,
            "\t@setBackGround(%d)" % SPOT_PARK,
            "\t@fashionCoordinate(%d, %d)" % (gno, COORD_DATE),
            bgm(PLACE_PARK),
            "elsif VARL_2 == %d" % PLACE_ROOM_NIGHT,
            "\t@setBackGround(%d)" % ROOM_SPOT[girl],
            "\t@fashionCoordinate(%d, %d)" % (gno, COORD_PAJAMA),
            bgm(PLACE_ROOM_NIGHT),
            "else",
            "\t@setBackGround(%d)" % ROOM_SPOT[girl],
            "\t@fashionCoordinate(%d, %d)" % (gno, COORD_ROOMWEAR),
            bgm(PLACE_ROOM),
            "end"] + _scene_pose(gno) + [
            "@fadein()",
            "@cmdAllWait()"]]


def _take(gno, ctx, base=None, fallback=None, addon_lines=None, vr=True):
    """take the request (girl + 1, 256 + girl + 1 = debug, 0 = none)."""
    arg = "" if ctx == 0 else str(ctx)
    base = base or (1 if ctx == 0 else 101)
    return ["\t@func_32025(%d, 0)" % base,
            "\tVARL_0 = @func_32020(%s)" % arg,
            "\t@func_32025(%d, VARL_0)" % (base + 1),
            "\tif VARL_0 == 0"] + (["\t\tcall %%%s" % fallback] if fallback else []) + [
            "\t\texit",
            "\tend",
            "\tif VARL_0 >= 256",
            "\t\tVARL_1 = @func_32024(1)",
            "\t\tif VARL_1 > 0",
            "\t\t\t@addGirlFeelingPoint(%d, VARL_1)" % gno,
            "\t\tend",
            "\t\tVARL_1 = @func_32024(2)",
            "\t\tif VARL_1 > 0",
            "\t\t\t@addTokimekiPoint(%d, VARL_1)" % gno,
            "\t\tend"] + _outfit_test(gno, vr) + (_date_test(gno) + _date_real_test(gno) if ctx == 0 else []) + \
        _street_test(gno) + (addon_lines(gno) if addon_lines else []) + [
            "\t\t@func_32021()",
            "\t\texit",
            "\tend"]


def source(girl, model=None, addon_lines=None, vr=True):
    model = model or Model()
    _, letter, gno, gid, cam = GIRL_BY_PREFIX[girl]
    react = model.react[girl]
    st = stem(girl)
    bgms = place_bgm()

    def bgm(p):
        b = bgms[p]
        return "\t\t@sdBgmCall(%#x)" % (b[girl] if isinstance(b, dict) else b)
    lines = ["//@stem dir=script stem=%s" % st,
             "// EVERY communication session (tools/every/comm/every_comm.py). Started by the game's real-time",
             "// RTC event check through the TBIN entry this module adds (the DLC plugin answers the",
             "// gate), or for tests from the LovePlus-mode murmur loop; the plugin drives the turns",
             "// (plugin/source/date/comm.cpp, builtins 32020-32024).",
             "%%%s" % key(girl, SESSION_BLOCK)] + _take(gno, 0, addon_lines=addon_lines, vr=vr) + _scene_open(girl, "\t") + [
             "\tcall %%%s" % key(girl, LOOP_BLOCK),
             "\t@sdBgmStop(2000)",
             "\t@fadeout()",
             "\t@cmdAllWait()",
             "\t@off()",
             "\tVARL_3 = @getNowSpotId()",
             "\t@setBackGround(VARL_3)",
             "\t@fashionCoordinate(%d, %d)" % (gno, COORD_AUTO),
             "\t@setInterruptSkinship(1)",
             "\t@setInterruptCamera(1)",
             "\t@func_32021()",
             "\texit",
             "",
             "%%%s" % key(girl, LPM_BLOCK)] + _take(gno, 1, addon_lines=addon_lines, vr=vr) + [
             "\tcall %%%s" % key(girl, LOOP_BLOCK),
             "\t@func_32021()",
             "\texit",
             "",
             "%%%s" % key(girl, TALK_BLOCK)] + _take(gno, 1, 201, "%s%03d_0000_0" % (letter, DLC_PICKER), addon_lines=addon_lines, vr=vr) + [
             "\tcall %%%s" % key(girl, LOOP_BLOCK),
             "\t@func_32021()",
             "\texit",
             "",
             "%%%s" % key(girl, LOOP_BLOCK),
             ":L0001",
             "\tVARL_4 = 0",
             "\tif @isSkipMode() == 0",
             "\t\tVARL_4 = 1",
             "\tend",
             "\tVARL_0 = @func_32022(VARL_4)",
             "\tif VARL_0 == 0",
             "\t\t@waitTime(100)",
             "\t\t@cmdAllWait()",
             "\t\tgoto L0001",
             "\tend",
             "\tif VARL_0 >= %d" % END_CODE,
             "\t\tgoto L0002",
             "\tend",
             "\tif VARL_0 == %d" % CAMERA_CODE,
             "\t\tcall %%%s" % key(girl, CAMERA_BLOCK),
             "\t\t@setInterruptCamera(0)",
             "\t\t@func_32023()",
             "\t\tgoto L0001",
             "\tend"]
    extra = cmd_react_extra(girl)
    targets = [r[2] for r in react]
    for k, (case, call, r) in enumerate(extra):
        if case != len(targets) + 1:
            raise SystemExit("cmd_react_extra.tsv: %s case %d, expected %d (regenerate with "
                             "date_command_reactions.py gen)" % (girl, case, len(targets) + 1))
        targets.append(call if call else key(girl, CMD_REACT_LINE_BLOCK + k))
    n_chunks = (len(targets) + DISPATCH_CHUNK - 1) // DISPATCH_CHUNK
    for c in range(n_chunks):
        lo = c * DISPATCH_CHUNK + 1
        hi = min(len(targets), (c + 1) * DISPATCH_CHUNK)
        lines += ["\tif VARL_0 >= %d && VARL_0 <= %d" % (lo, hi),
                  "\t\tcall %%%s" % key(girl, DISPATCH_BLOCK + c),
                  "\tend"]
    lines += [
        "\t@cmdAllWait()",
        "\t@fadein()",
        "\t@cmdAllWait()",
        "\t@motion(LN_TSUUJYOU_01_00, 300)",
        "\t@setFace(FACE_EXPRESSION_TYPE_NORMAL)",
        "\t@func_32023()",
        "\tgoto L0001",
        ":L0002",
        "\tVARL_1 = @func_32024(1)",
        "\tif VARL_1 > 0",
        "\t\t@addGirlFeelingPoint(%d, VARL_1)" % gno,
        "\tend",
        "\tVARL_1 = @func_32024(2)",
        "\tif VARL_1 > 0",
        "\t\t@addTokimekiPoint(%d, VARL_1)" % gno,
        "\tend",
        "\tVARL_1 = @func_32024(3)",
        "\tif VARL_1 > 0",
        "\t\t@func_32003(VARL_1)",
        "\tend",
        "\texit",
        ""]
    lines += date_block(girl)
    lines += camera_block(girl)
    lines += date_test_block(girl)
    lines += plan_block(girl)
    for c in range(n_chunks):
        lines.append("%%%s" % key(girl, DISPATCH_BLOCK + c))
        lines.append("\tcase @func_32022()")
        for i in range(c * DISPATCH_CHUNK, min(len(targets), (c + 1) * DISPATCH_CHUNK)):
            lines.append("\twhen %d" % (i + 1))
            lines.append("\t\tcall %%%s" % targets[i])
        lines.append("\tend")
        lines.append("\texit")
        lines.append("")
    for k, (case, call, r) in enumerate(extra):
        if call:
            continue
        lines += ["%%%s" % key(girl, CMD_REACT_LINE_BLOCK + k),
                  "\t@motion(%s, 0)" % (r["stand_motion"] or "LN_TSUUJYOU_01_00"),
                  "\t@setFace(%s)" % (r["face"] or "FACE_EXPRESSION_TYPE_NORMAL"),
                  "\tmsgTextDisp %s" % line_txn(girl, k),
                  "\texit",
                  ""]
    return "\n".join(lines)


def date_block(girl):
    """<g>297_0300_0: one date segment."""
    return ["%%%s" % key(girl, DATE_BLOCK),
            "\t@func_32025(300, 0)",
            "\t@setInterruptSkinship(0)",
            "\t@setInterruptCamera(0)",
            ] + stage_her(girl) + [
            "\tcall %%%s" % key(girl, LOOP_BLOCK),
            "\tVARL_1 = @func_32024(5)",
            "\tVARL_2 = @func_32024(6)",
            "\tif VARL_2 > 0",
            "\t\t@dateAddEvaluationPoint(VARL_1, VARL_2)",
            "\tend",
            "\t@setInterruptSkinship(1)",
            "\t@setInterruptCamera(1)",
            "\tif @func_32024(13) == 0",
            "\t\t@fadeout()",
            "\t\t@cmdAllWait()",
            "\tend",
            "\t@func_32021()",
            "\texit",
            ""]


def stage_her(girl):
    """She is staged as NLPP's own free time stages her (t900_5012: camSetType(<girl's>), on, normal motion and face) and the picture fades in: a date segment's start and the return from the カメラ."""
    _, letter, gno, gid, cam = GIRL_BY_PREFIX[girl]
    return ["\t@camSetType(%d)" % cam,
            "\t@on(%d)" % gno,
            "\t@motion(LN_TSUUJYOU_01_00, 0)",
            "\t@setFace(FACE_EXPRESSION_TYPE_NORMAL)",
            "\t@fadein()",
            "\t@cmdAllWait()"]


def photo_key(girl):
    import hook_test
    letter = GIRL_BY_PREFIX[girl][1]
    name = "%s%03d_0000_0" % (letter, PHOTO_STEM)
    text = open(os.path.join(hook_test.SRC, "script", "%s%03d.txt" % (letter, PHOTO_STEM)),
                encoding="utf-8").read()
    m = re.search(r"(?m)^%%%s\n(.*?)^\texit\n" % name, text, re.S)
    if not m:
        raise SystemExit("camera: %s not found" % name)
    body = m.group(1)
    for need in ("@createVRCamera(", "@startCameraMode(", "@startSpotPict2D(", "@waitSpotPictEnd(",
                 "@endSpotPict2D(", "@VRCameraFadeIn("):
        if need not in body:
            raise SystemExit("camera: %s has no %s" % (name, need))
    for bad in ("@dateSetFlag(", "@setDatePart("):
        if bad in body:
            raise SystemExit("camera: %s touches the date (%s)" % (name, bad))
    return name


PHOTO_LEAVE = "@setInterruptCamera(1)"


def photo_leave_evidence():
    """the stock callers of <l>973_0000_0 (t/k/a 151, 152): how many calls, how many followed by PHOTO_LEAVE on the next line."""
    import hook_test
    calls = left = 0
    for letter in ("t", "k", "a"):
        for stem in (151, 152):
            path = os.path.join(hook_test.SRC, "script", "%s%03d.txt" % (letter, stem))
            lines = [ln.strip() for ln in open(path, encoding="utf-8").read().split("\n")]
            for i, ln in enumerate(lines):
                if ln == "call %%%s%03d_0000_0" % (letter, PHOTO_STEM):
                    calls += 1
                    left += i + 1 < len(lines) and lines[i + 1] == PHOTO_LEAVE
    if not calls or left * 2 < calls:
        raise SystemExit("camera: the stock callers of 973_0000_0 do not leave it with %s (%d of %d)"
                         % (PHOTO_LEAVE, left, calls))
    return calls, left


def camera_leave_check(text, girl):
    lines = [ln.strip() for ln in text.split("\n")]
    photo, block = "call %%%s" % photo_key(girl), "call %%%s" % key(girl, CAMERA_BLOCK)
    for i, ln in enumerate(lines):
        if ln == photo and (i + 1 >= len(lines) or lines[i + 1] != PHOTO_LEAVE):
            raise SystemExit("camera %s: %s is not followed by %s" % (girl, photo, PHOTO_LEAVE))
        if ln == block and (i + 1 >= len(lines) or lines[i + 1] != "@setInterruptCamera(0)"):
            raise SystemExit("camera %s: the loop's %s does not put the camera interrupt back off" % (girl, block))
    if photo not in lines or block not in lines:
        raise SystemExit("camera %s: the camera block or its call is missing" % girl)


def camera_block(girl):
    """<g>297_0330_0: the date screen's カメラ, called from the turn loop on CAMERA_CODE."""
    photo_leave_evidence()
    return (["%%%s" % key(girl, CAMERA_BLOCK), "\t@func_32025(330, 0)",
             "\tcall %%%s" % photo_key(girl), "\t" + PHOTO_LEAVE] + stage_her(girl) +
            ["\t@func_32025(331, 0)", "\texit", ""])


def photo_files(out, log=print):
    """<l>973 exists only in script/ (NLP_01 and NLP_02 have no 973; which variant the game loads is not traced, nlpp-crypto.md 1.5)."""
    for g in GIRLS:
        name = "%s%03d" % (g[1], PHOTO_STEM)
        for ext in (".sbin2", ".dbin2"):
            data = open(os.path.join(ns.SCRIPT_ROOT, "script", name + ext), "rb").read()
            for variant in ns.VARIANTS:
                if os.path.exists(os.path.join(ns.SCRIPT_ROOT, variant, name + ext)):
                    continue
                d = os.path.join(out, "romfs", "script", "bin", variant)
                os.makedirs(d, exist_ok=True)
                open(os.path.join(d, name + ext), "wb").write(data)
    log("comm: stock %s%03d copied into the variants without it" % ("/".join(g[1] for g in GIRLS), PHOTO_STEM))


def plan_block(girl):
    """<g>297_0320_0: the date's start after the begin hook."""
    _, letter, gno, gid, cam = GIRL_BY_PREFIX[girl]
    return ["%%%s" % key(girl, PLAN_BLOCK),
            "	if @func_32024(24) == 0",
            "		exit",
            "	end",
            ":L0001",
            "	if @func_32024(25) == 0",
            "		@waitTime(100)",
            "		@cmdAllWait()",
            "		goto L0001",
            "	end",
            "	if @func_32026(%d, @dateGetMapIdDestinations(), %d, 0) > 0" % (SEG_PLANNED, gno),
            "		call %%%s" % key(girl, DATE_BLOCK),
            "	end",
            "	exit",
            ""]


def date_test_block(girl):
    _, letter, gno, gid, cam = GIRL_BY_PREFIX[girl]
    return ["%%%s" % key(girl, DATE_TEST_BLOCK),
            "\t@func_32025(310, 0)",
            "\t@setInterruptSkinship(0)",
            "\t@setInterruptCamera(0)",
            "\tVARL_3 = @func_32024(21)",
            "\tif VARL_3 == 2",
            "\t\t@fadeout(300)",
            "\t\t@cmdAllWait()",
            "\telse",
            "\t\t@camSetType(%d)" % cam,
            "\t\t@on(%d)" % gno,
            "\t\t@motion(LN_TSUUJYOU_01_00, 0)",
            "\t\t@setFace(FACE_EXPRESSION_TYPE_NORMAL)",
            "\t\t@fadein()",
            "\t\t@cmdAllWait()",
            "\tend",
            "\t@func_32025(311, VARL_3)",
            "\tcall %%%s" % key(girl, LOOP_BLOCK),
            "\t@func_32025(312, 0)",
            "\t@fadeout()",
            "\t@cmdAllWait()",
            "\t@off()",
            "\tVARL_3 = @getNowSpotId()",
            "\t@setBackGround(VARL_3)",
            "\t@setInterruptSkinship(1)",
            "\t@setInterruptCamera(1)",
            "\texit",
            ""]


BONUS_NOTICE = ("\tif @func_32024(31) > 0\n"
                "\t\t@fadein()\n"
                "\t\t@cmdAllWait()\n"
                "\t\t@popupSystemMessage(45, 1, 1, 8)\n"
                "\t\t@cmdAllWait()\n"
                "\t\t@fadeout()\n"
                "\t\t@cmdAllWait()\n"
                "\tend\n")


def date_hook_source(letter, variant):
    import re
    import hook_test
    src = os.path.join(hook_test.SRC, variant, "%s%03d" % (letter, DATE_STEM))
    girl = next(g[0] for g in GIRLS if g[1] == letter)
    gno = GIRL_BY_PREFIX[girl][2]
    text = open(src + ".txt", encoding="utf-8").read()
    secs = re.split(r"(?m)^(?=%)", text)
    counts = collections.Counter()

    def call(seg, ind):
        return ("%sif @func_32026(%d, @getNowSpotId(), %d, @isSkipMode() + 2 * @dateAddedGetCount()) > 0\n"
                "%s\tcall %%%s\n%send\n" % (ind, seg, gno, ind, key(girl, DATE_BLOCK), ind))
    out = []
    for sec in secs:
        m = re.match(r"%(\w+)", sec)
        name = m.group(1) if m else ""
        blk = re.match(r"[tka]900_(\d{4})_\d$", name)
        b = blk.group(1) if blk else None
        if b in ("1000", "1100", "1200"):
            part = {"1100": 1, "1000": 2, "1200": 3}[b]
            sec, n = re.subn(r"^(%\S+\n)", lambda mm: mm.group(1) + call(SEG_BEGIN, "\t").replace(
                "@getNowSpotId()", "@dateGetMapIdDestinations()").replace(
                "@isSkipMode() + 2 * @dateAddedGetCount())", "@isSkipMode() + %d)" % (16 * part))
                + "\tcall %%%s\n" % key(girl, PLAN_BLOCK), sec, count=1)
            counts["begin"] += n
        elif b in ("5010", "5011"):
            sec, n = re.subn(r"^(\t+)(@dateSpotSetResult\()", lambda mm: call(SEG_SPOT, mm.group(1)) + mm.group(1)
                             + mm.group(2), sec, flags=re.M)
            counts["spot"] += n
        elif b == "5012":
            sec, n = re.subn(r"^(\t+)(@freetimeStart\()", lambda mm: call(SEG_FREE, mm.group(1)) + mm.group(1)
                             + mm.group(2), sec, flags=re.M)
            counts["free"] += n
            sec, n = re.subn(r"(@getGirlFeeling5\(\d\) >= 3 && @dateGetEvaluationLevel\(\d*\) >= 3)$",
                             r"\1 && @func_32024(11) == 0", sec, flags=re.M)
            counts["offer"] += n
        elif b == "4000":
            sec, n = re.subn(r"^(%\S+\n)", lambda mm: mm.group(1) + "\t@func_32026(%d, @getNowSpotId(), %d, "
                             "@isSkipMode())\n" % (SEG_MEAL, gno), sec, count=1)
            counts["meal"] += n
        elif b in ("7000", "7100"):
            sec, n = re.subn(r"^(\t+)(.*@dateGetEvaluationLevel\(\d*\))", lambda mm: call(SEG_END, mm.group(1))
                             + mm.group(1) + mm.group(2), sec, count=1, flags=re.M)
            counts["end"] += n
        elif re.match(r"[tka]900_7[01]20_\d(_\d{3})?$", name):
            sec, n = re.subn(r"^(\t)@off\(\)\n(?=\t@setDatePart\(39\)\n)", lambda mm: mm.group(0) + BONUS_NOTICE, sec, flags=re.M)
            counts["bonus"] += n
        out.append(sec)
    import date_talk_hooks
    text, dcounts = date_talk_hooks.apply("".join(out), letter)
    date_talk_hooks.check(dcounts, "%s%03d (%s)" % (letter, DATE_STEM, variant))
    counts.update(dcounts)
    return text, src + ".csv", counts


def lpm_hook_source(letter, variant):
    import re
    import hook_test
    src = os.path.join(hook_test.SRC, variant, "%s%03d" % (letter, LPM_STEM))
    girl, gno = next((g[0], g[2]) for g in GIRLS if g[1] == letter)
    hook = (r"\1if @func_32027(%d, 1) > 0\n\1\tcall %%%s520_0000_0\n\1end\n" % (gno, letter)
            + r"\1@func_32025(100, 0)\n\1call %%%s\n" % key(girl, LPM_BLOCK)
            + r"\1if @getRandom(%d) == 0\n\1\tcall %%%s%03d_0000_0\n\1end\n\1\2" % (DLC_P, letter, DLC_PICKER))
    text, m = re.subn(r"^(\t+)(case @getRandom\()", hook, open(src + ".txt", encoding="utf-8").read(), flags=re.M)
    return text, src + ".csv", m


def build_scripts(log=print, out=OUT, model=None, addon_lines=None, vr=True):
    """compile <g>297 for the three girls into out/romfs/script/bin/<variant>/ (the blocks hold no sound ids, so one compile serves all variants)."""
    import compile as cc
    import vr_adapt
    model = model or Model()
    bh = open(os.path.join(ROOT, "plugin", "source", "core", "builtins.hpp"), encoding="utf-8").read()
    m = re.search(r"COMM_CAMERA_CODE = (\d+);", bh)
    if not m or int(m.group(1)) != CAMERA_CODE:
        raise SystemExit("comm: builtins.hpp COMM_CAMERA_CODE differs from CAMERA_CODE %d" % CAMERA_CODE)
    res_all = {}
    for g in GIRLS:
        girl = g[0]
        vm_path = os.path.join(local_paths.WORK, "nlpp", "dlc", "every", "voice_map.json")
        vm = json.load(open(vm_path, encoding="utf-8")) if os.path.exists(vm_path) else {}
        ctx = cc.Context(voice_map=vm)
        text = source(girl, model, addon_lines, vr)
        camera_leave_check(text, girl)
        res = cc.compile_text(text, cmd_react_rows(girl), ctx, plain=True)
        if ctx.unresolved_voices:
            raise SystemExit("comm %s: voices without a clip: %s" % (girl, ctx.unresolved_voices[:5]))
        bad = vr_adapt.check_compiled(res["sbin"], res["dbin"], stem(girl))
        if bad:
            raise SystemExit("comm script check failed:\n  " + "\n  ".join(bad))
        for variant in ns.VARIANTS:
            d = os.path.join(out, "romfs", "script", "bin", variant)
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, stem(girl) + ".sbin2"), "wb").write(res["sbin"])
            open(os.path.join(d, stem(girl) + ".dbin2"), "wb").write(res["dbin"])
        res_all[girl] = res
        log("comm %s: %d blocks, %d reactions, %d+%d bytes" % (stem(girl), len(res["blocks"]),
                                                              len(model.react[girl]), len(res["sbin"]),
                                                              len(res["dbin"])))
        letter = g[1]
        for variant in ns.VARIANTS:
            text, csv, m = lpm_hook_source(letter, variant)
            r = cc.compile_text(text, cc.read_csv(csv), cc.Context())
            name = "%s%03d" % (letter, LPM_STEM)
            bad = vr_adapt.check_compiled(r["sbin"], r["dbin"], name)
            if bad:
                raise SystemExit("comm hook check failed:\n  " + "\n  ".join(bad))
            d = os.path.join(out, "romfs", "script", "bin", variant)
            open(os.path.join(d, name + ".sbin2"), "wb").write(r["sbin"])
            open(os.path.join(d, name + ".dbin2"), "wb").write(r["dbin"])
            if variant == "script":
                log("comm %s: %d murmur picks call %s first (the DLC picker kept, p = 1/%d)" % (
                    name, m, key(girl, LPM_BLOCK), DLC_P))
            text, csv, counts = date_hook_source(letter, variant)
            want = dict(begin=3, spot=2, free=1, offer=1, meal=1, end=2, bonus=2)
            for k, v in want.items():
                if counts[k] < v * 3:
                    raise SystemExit("date hook %s: %d places in %s%03d (%s), expected %d" % (
                        k, counts[k], letter, DATE_STEM, variant, v * 3))
            r = cc.compile_text(text, cc.read_csv(csv), cc.Context())
            name = "%s%03d" % (letter, DATE_STEM)
            bad = vr_adapt.check_compiled(r["sbin"], r["dbin"], name)
            if bad:
                raise SystemExit("date hook check failed:\n  " + "\n  ".join(bad))
            open(os.path.join(d, name + ".sbin2"), "wb").write(r["sbin"])
            open(os.path.join(d, name + ".dbin2"), "wb").write(r["dbin"])
            if variant == "script":
                log("comm %s: date hooks %s" % (name, dict(counts)))
    photo_files(out, log)
    return res_all


RTC_NODE = {"tkn": "?3b070abd", "kby": "?532b6d96", "ang": "?3e407886"}


def add_tbin(writer, log=print):
    """one entry per girl under her RTC tree's girlfriend node: GATE -> <g>297_0000_0, priority PRIORITY, no seen flag (repeatable; the gate itself is the plugin's request) -> [(key, TBIN name)] for the reachability check."""
    done = []
    gate = writer.add_cond(*GATE)
    for g in GIRLS:
        girl, gno = g[0], g[2]
        root = writer.root(RTC_NODE[girl])
        gf = (0x06, 0, gno + 1)
        if tuple(writer.cond[writer.node[root][0]]) == gf:
            parent = root
        else:
            parent = writer.add_node(root, writer.add_cond(*gf), [], None)
        si = writer.add_sinf(key(girl, SESSION_BLOCK), 0, PRIORITY)
        writer.add_node(root, gate, [si], parent)
        done.append((key(girl, SESSION_BLOCK), RTC_NODE[girl]))
        log("comm TBIN %s: gate %#x -> %s (SINF %d, priority %d)" % (RTC_NODE[girl], GATE_FLAG,
                                                                     key(girl, SESSION_BLOCK), si, PRIORITY))
    return done


def summary(model):
    for g in GIRLS:
        girl, gid = g[0], g[3]
        pools = collections.Counter(p for p, *_ in model.react[girl])
        print("%s (%s): %d reactions" % (girl, stem(girl), len(model.react[girl])))
        print("   pools:", dict(sorted(pools.items())))
        st = starter_cards(model.cards, gid)
        print("   starter deck:", [(model.cards[i]["id"], model.cards[i]["type"], model.cards[i]["rarity"])
                                   for i in st])
        nr = sum(len(v) for (gg, _), v in model.rules.items() if gg == gid)
        print("   rules: %d" % nr)


def main(argv):
    if not argv:
        print(__doc__)
        return
    model = Model()
    if argv[0] == "summary":
        summary(model)
    elif argv[0] == "source":
        print(source(argv[1] if len(argv) > 1 else "kby", model))
    elif argv[0] == "build":
        build_scripts(out=argv[1] if len(argv) > 1 else OUT, model=model)


if __name__ == "__main__":
    main(sys.argv[1:])
