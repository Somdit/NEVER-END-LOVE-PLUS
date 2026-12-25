# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Catalogs for the scene editor (tools/editor/server.py), built from the existing pipeline's data and cached under work/editor/cache/."""
import collections
import csv
import functools
import glob
import hashlib
import io
import json
import os
import re
import struct
import sys
import threading

import pipeline

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
NLPP_TOOLS = os.path.join(ROOT, "tools", "nlpp")
if NLPP_TOOLS not in sys.path:
    sys.path.insert(0, NLPP_TOOLS)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import addons

WORK = local_paths.WORK
CACHE = os.path.join(WORK, "editor", "cache")
CONSTS = os.path.join(WORK, "consts.json")
SRC = os.path.join(WORK, "nlpp", "src")
EVERY_SCRIPTS = os.path.join(WORK, "scripts")
EX_DIR = os.path.join(WORK, "nlpp", "dlc", "every")
EX_MANIFEST = os.path.join(EX_DIR, "manifest.tsv")
EX_BANK = os.path.join(EX_DIR, "SoundEx")
EVERY_OGG = os.path.join(WORK, "sd", "lpe", "voice")
IMG_DIR = os.path.join(WORK, "nlpp", "img")
SOUND_DIR = os.path.join(WORK, "nlpp", "romfs", "Plus", "Sound")
MOTIONS_JSON = os.path.join(WORK, "tables", "motions.json")
EX_ID_BASE = 0x11000000

STOCK_GIRLS = {
    "tkn": dict(no=0, letter="t", name="高嶺愛花", short="愛花", speaker="高嶺", cam="TKN"),
    "kby": dict(no=1, letter="k", name="小早川凛子", short="凛子", speaker="小早川", cam="KBY"),
    "ang": dict(no=2, letter="a", name="姉ヶ崎寧々", short="寧々", speaker="姉ヶ崎", cam="ANG"),
}
GIRLS = dict(STOCK_GIRLS)
GUEST_MOTION_WORDS = {}


def _addons_changed():
    GIRLS.clear()
    GIRLS.update(STOCK_GIRLS)
    added = addons.merged("GIRLS")
    clash = sorted(set(added) & set(STOCK_GIRLS))
    if clash:
        raise addons.AddonError("an add-on gives heroine %s again" % ", ".join(clash))
    GIRLS.update(added)
    GUEST_MOTION_WORDS.clear()
    GUEST_MOTION_WORDS.update({m[0]: m[1] for m in addons.listed("MOTIONS")})
    _mem.clear()


PLAYER_SPEAKER = "○○○○○○○○"

_lock = threading.RLock()
_mem = {}
addons.on_change(_addons_changed)


def _cache_path(name):
    os.makedirs(CACHE, exist_ok=True)
    return os.path.join(CACHE, name)


def _cached_json(name, build, deps=()):
    """memory + disk cache."""
    with _lock:
        if name in _mem:
            return _mem[name]
        p = _cache_path(name)
        fresh = os.path.exists(p) and all(
            not os.path.exists(d) or os.path.getmtime(d) <= os.path.getmtime(p) for d in deps)
        if fresh:
            try:
                _mem[name] = json.load(open(p, encoding="utf-8"))
                return _mem[name]
            except ValueError:
                pass
        data = build()
        tmp = "%s.%d.tmp" % (p, threading.get_ident())
        json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, p)
        _mem[name] = data
        return data


def consts():
    with _lock:
        if "consts" not in _mem:
            _mem["consts"] = json.load(open(CONSTS, encoding="utf-8"))
        return _mem["consts"]


GLOSS = {
    "TSUUJYOU": "通常", "TUUJYOU": "通常", "TUUJYOUTAIKI": "通常待机", "TAIKI": "待机", "YOROKOBU": "高兴",
    "TOTEMOYOROKOBU": "非常高兴", "WARAU": "笑", "TOKIMEKI": "心动", "KANDOUSURU": "感动", "KYUNTOSURU": "揪心心动",
    "TERERU": "害羞", "TOTEMOTERERU": "非常害羞", "TEREWARAI": "害羞笑", "TEREOKORI": "害羞生气",
    "TERETANOSHII": "害羞开心", "TERESOWASOWA": "害羞不安", "HAZUKASII": "难为情", "HAZUKASHII": "难为情",
    "KOMARU": "为难", "TOTEMOKOMARU": "非常为难", "SOWASOWA": "坐立不安", "SOWASOWASURU": "坐立不安",
    "IKARI": "愤怒", "OKORU": "生气", "TOTEMOOKORU": "非常生气", "SUNERU": "闹别扭", "PUI": "扭头",
    "KANASHII": "悲伤", "KANASHIMU": "悲伤", "TOTEMOKANASHIMU": "非常悲伤", "KANASHIMI": "悲伤",
    "ODOROKU": "惊讶", "TOTEMOODOROKU": "非常惊讶", "ODOROKI": "惊讶", "TANOSHII": "开心", "AKIRERU": "无语",
    "AKIRE": "无语", "KUBIWOHURU": "摇头", "UNADUKU": "点头", "KYOUMINORU": "感兴趣", "TYOUHATSU": "挑衅",
    "GOMAKASU": "敷衍", "SHIKARU": "责备", "MUXTUTOSURU": "不高兴", "NAYAMU": "烦恼", "KIKIKAESU": "反问",
    "ARIGATOU": "谢谢", "FRAMEIN": "入镜", "FRAMEOUT": "出镜", "JYANKEN": "猜拳", "HOMERU": "夸奖",
    "HOXTUTOSURU": "松口气", "KAWAIIPLAYER": "觉得玩家可爱", "KAWAIISONOTA": "觉得可爱", "AMAERU": "撒娇",
    "NEDARU": "央求", "TASHINAMERU": "劝诫", "RIKAIDEKINAI": "无法理解", "FUNIOCHINAI": "想不通",
    "IRAIRASURU": "烦躁", "SHINPAISURU": "担心", "SYOXTUKUWOUKERU": "受打击", "GAXTUKARISURU": "失望",
    "OCHIKOMU": "沮丧", "ASERU": "着急", "UTAGAU": "怀疑", "ZANNENGARU": "遗憾", "KUYASHIGARU": "不甘心",
    "TAIKUTSU": "无聊", "HOUKERU": "发呆", "RIKAISURU": "理解", "NAGUSAMERU": "安慰", "HAGEMASU": "鼓励",
    "HIRAMEKU": "灵光一闪", "KOXTUSORIHANASU": "悄悄说", "KOTOBAERANDESYABERU": "斟酌着说",
    "TOKUIGENIHANASU": "得意地说", "GUTSOPOSE": "握拳", "TEMAEIDOU": "走近", "YOBU": "呼唤",
    "TEWOHURU": "挥手", "KISSTAIKI": "等接吻", "KISSTYUU": "接吻中", "FOREVERKISS": "长吻", "REFRAINKISS": "忍住接吻",
    "KISSHANNOU": "接吻反应", "BOKERU": "装傻", "TOBOKERU": "装糊涂", "KARAKAU": "捉弄", "IXTUSYOUKENMEI": "拼命",
    "ENRYOSURU": "客气", "KIKINAGASU": "当耳边风", "GOMENNASAI": "道歉", "AISATSU": "打招呼", "PANICK": "慌乱",
    "KIGATSUKU": "注意到", "PRESENTS": "礼物", "WALK": "走路", "ARUKI": "走路", "TUUJYOUARUKI": "通常走路",
    "USHIROARUKI": "背后走路", "MOVE": "移动", "SUWARI": "坐", "STRETCH": "伸展", "SHOWER": "淋浴", "BATH": "洗澡",
    "COOKING": "做饭", "FOOD": "吃饭", "CAKE": "蛋糕", "PHOTO": "拍照", "DATEEDIT": "约会编辑", "ACTION": "动作",
    "TACHIHANNOU": "站立反应", "YOKOHANNNOU": "侧面反应", "HANNNOU": "反应", "HANNOU": "反应",
    "JYOUTAIHENKA": "状态变化", "TOPS": "上衣", "BOTTOMS": "下装", "FASHIONCHECK": "换装确认", "FASHION": "换装",
    "TOUCHREACTION": "触摸反应", "ENDSERIFU": "结束台词", "TACHIGARDLOOP": "站立防御循环", "SYUUSHIN": "睡觉",
    "SHIGUSA": "小动作", "BUSTSHOT": "半身", "YOKOGARDLOOP": "侧面防御循环", "CPLAY": "情侣游戏",
    "WAKAREGIWA": "分别时", "WAKAREGIWAKAIWA": "分别时对话", "KIDOUKAIWA": "启动对话", "INTERACTIVE": "互动",
    "TACHIGARD": "站立防御", "KUCHIBIRU": "嘴唇", "KIDOUTHRU": "启动略过", "TABLE": "桌边", "USHIROTAIKI": "背后待机",
    "SEATMAIL": "坐着发邮件", "WALKMAIL": "边走边发邮件", "UDE": "手臂", "ATAMA": "头", "KAHANSHIN": "下半身",
    "FACECARE": "护肤", "CHOOSE": "选择", "LIEMAIL": "躺着发邮件", "MAGAZINE": "杂志", "SITMAIL": "坐着发邮件",
    "ICECANDY": "冰棍", "RING": "戒指", "FCHECK": "换装确认", "KAIGUI": "买零食吃", "TENNIS": "网球",
    "MONOOMOI": "沉思", "BURIXTUKO": "装可爱", "TUXTUKOMI": "吐槽", "KOWAGARU": "害怕",
    "CHIBIXTUKOATSUKAI": "当小孩看", "LOWKICK": "低踢", "MUNE": "胸", "TE": "手", "KARAOKE": "卡拉OK",
    "TOILET": "洗手间", "STUDY": "学习", "COCOA": "可可", "CHEER": "加油", "UDETATE": "俯卧撑", "FUXTUKIN": "仰卧起坐",
    "KASA": "伞", "SBAG": "书包", "TENKI": "天气", "BICYCLE": "自行车", "TACHITAIKI": "站立待机",
    "YOKOSUWARITAIKI": "侧坐待机", "IDOUTAIKI": "移动待机", "DOKUSHO": "读书", "URESHINAKI": "喜极而泣",
    "USONAKI": "假哭", "INEMURI": "打瞌睡", "ODEKO": "额头", "MIMI": "耳朵", "ATSUI": "热", "SAMUI": "冷",
    "KURAI": "暗", "YOROKOBI": "喜悦", "HAJIRAI": "羞涩", "ANSHIN": "安心", "RENAI": "恋爱", "HEISEI": "平静",
    "GIMON": "疑问", "OSORE": "恐惧", "KENO": "厌恶", "ATAMANADERU": "摸头", "KAOSAWARU": "摸脸", "UDEKUMU": "挽手",
    "TOUTYAKU": "到达", "COME": "过来", "SITTOILET": "坐", "DATETAIKI": "约会待机", "NOBI": "伸懒腰",
    "IDOUGARDLOOP": "移动防御循环", "MOROKOSHI": "玉米", "SOCKS": "袜子", "GLASSES": "眼镜", "WATCH": "手表",
    "EARRING": "耳环", "NECKLACE": "项链", "HAT": "帽子", "HEAD": "头", "KIMONOTAIKI": "和服待机", "CAT": "猫",
    "SEATTV": "坐着看电视", "SITTV": "坐着看电视", "SUWARINAOSU": "重新坐好", "SUWARINAOSHI": "重新坐好",
    "TONTON": "轻拍", "WAKEUP": "起床", "FUROAGARI": "出浴", "MEGANE": "眼镜", "NECK": "脖子", "EAR": "耳朵",
    "GAXTUSYOU": "合掌", "ORDER": "点单", "HAIR": "头发", "OJIGI": "鞠躬", "KYOROKYORO": "东张西望",
    "YOSOMI": "看别处", "HONYOMI": "看书", "KOSIKAKE": "坐下", "KOSHIKAKE": "坐下", "BURABURA": "晃腿",
    "KEITAI": "手机", "NEKOROBI": "躺下", "UTSUBUSE": "趴着", "USTUBUSE": "趴着", "MADOROMI": "打盹",
    "AOMUKE": "仰躺", "SITOYATSU": "坐着吃零食", "GUITAR": "吉他", "PIANO": "钢琴", "IDOUHANNNOU": "移动反应",
    "IKIAGARU": "得意", "PAFE": "芭菲", "STAND": "站", "FOODC": "吃饭(C)", "FOODP": "吃饭(P)",
    "TUUJYOUKIDUKI": "通常注意到", "USHIROKIDUKI": "背后注意到", "WAKAREMODORI": "分别后回头",
    "NORMAL": "普通", "OKORI01": "生气1", "OKORI02": "生气2", "WARAU_TERE": "害羞笑", "IKARI_TERE": "害羞生气",
    "SHOCK": "震惊", "KOMARI_WARAI": "苦笑", "NIKKORI": "微笑", "KISS": "接吻", "CLOSE": "闭眼", "WINK": "眨眼",
    "YOKO": "侧脸", "TSUYOKI": "强势", "KANDOU": "感动", "BIXTUKURI": "吓一跳", "KIAI": "鼓劲", "TERE": "害羞",
    "CHEEK": "脸红", "FREQUENT": "频繁眨眼", "HALF": "半闭", "URUURU": "泪汪汪", "KEEP": "保持",
    "KUCHIWARAITOJI": "闭嘴笑", "NOCHEEK": "无脸红", "YUUI": "优越", "SHIKAME": "皱眉", "TOJI": "闭",
}


def gloss(name, strip):
    """'AN_KANDOUSURU_01_00' -> '感动'."""
    core = name[len(strip):] if name.startswith(strip) else name
    if strip == "":
        parts = core.split("_")
        core = "_".join(parts[1:-2]) if len(parts) > 3 else core
    if core in GLOSS:
        return GLOSS[core]
    out = []
    for w in core.split("_"):
        if w in GLOSS:
            out.append(GLOSS[w])
        elif w.isdigit():
            out.append(w)
    return " ".join(out)


_STAT_RE = re.compile(r"@(motion|nextMotion|setFace|setNextFace|camSetType|camMoveType|setBackGround|"
                      r"sdBgmCall|sdEnvCall|sdSeCall|fashionSetCloth|fashionCoordinate)\(([^)]*)\)")


def usage():
    """{builtin: {first argument (text): count}} over NLPP's script/ sources, plus one sample line text after each motion."""
    def build():
        out = {k: collections.Counter() for k in ("motion", "face", "camera", "spot", "bgm", "env", "se",
                                                  "cloth", "coord")}
        sample = {}
        fmap = {"motion": "motion", "nextMotion": "motion", "setFace": "face", "setNextFace": "face",
                "camSetType": "camera", "camMoveType": "camera", "setBackGround": "spot", "sdBgmCall": "bgm",
                "sdEnvCall": "env", "sdSeCall": "se", "fashionSetCloth": "cloth", "fashionCoordinate": "coord"}
        for p in sorted(glob.glob(os.path.join(SRC, "script", "*.txt"))):
            stem = os.path.splitext(os.path.basename(p))[0]
            rows = {}
            cp = p[:-4] + ".csv"
            if os.path.exists(cp):
                for r in read_csv_rows(cp):
                    if len(r) > 2:
                        rows[r[0]] = r[2]
            pending = []
            for line in open(p, encoding="utf-8"):
                for m in _STAT_RE.finditer(line):
                    kind = fmap[m.group(1)]
                    args = [a.strip() for a in m.group(2).split(",")]
                    if kind in ("cloth", "coord"):
                        key = ",".join(args[:2])
                    else:
                        key = args[0]
                    out[kind][key] += 1
                    if kind == "motion" and key not in sample:
                        pending.append(key)
                if "msgTextDisp" in line and pending:
                    tid = line.split()[-1]
                    if tid in rows:
                        for k in pending:
                            sample.setdefault(k, "%s: %s" % (stem, rows[tid][:40]))
                    pending = []
        return {"counts": {k: dict(v) for k, v in out.items()}, "sample": sample}
    return _cached_json("usage.json", build, [os.path.join(SRC, "script", "t072.txt")])


def read_csv_rows(path):
    raw = open(path, encoding="utf-8-sig", newline="").read().replace("\r\r\n", "\n").replace("\r\n", "\n")
    rows = list(csv.reader(io.StringIO(raw)))
    return [r for r in rows[1:] if r and r[0]]


def motions():
    """stock ScriptMotionList motions + the pipeline's appended ids (>= 1370, `dlc`) + the add-ons' heroines' own (tools/build/addons.py MOTIONS; `guest`, with the ids of the build the editor reads, None without them)."""
    out = list(_stock_motions())
    for m in pipeline.dlc_motions():
        out.append(dict(m, dlc=True))
    for a, ms in addons.hooks("MOTIONS"):
        meta = pipeline.addon_meta(a.name)
        ids_of = a.hook("editor_motion_ids")
        ids = (ids_of(meta) if ids_of and meta else None) or {}
        for n, w, gloss_, loops, girl in ms:
            out.append({"name": n, "id": ids.get(w), "gloss": gloss_, "prefix": n.split("_")[0], "loop": [loops] * 3,
                        "girls": [girl], "guest": True, "uses": 0, "sample": ""})
    return out


def _stock_motions():
    def build():
        names = consts()["ScriptMotionList"]
        info = json.load(open(MOTIONS_JSON, encoding="utf-8")) if os.path.exists(MOTIONS_JSON) else {}
        u = usage()
        cnt, sample = u["counts"]["motion"], u["sample"]
        out = []
        for n, v in sorted(names.items(), key=lambda x: x[1]):
            if v < 0 or n.startswith("SCRIPT_") or v >= pipeline.FIRST_NEW_MOTION:
                continue
            i = info.get(n, {})
            out.append({"name": n, "id": v, "gloss": gloss(n, ""), "prefix": n.split("_")[0],
                        "loop": i.get("loop"), "face": i.get("face"), "uses": cnt.get(n, 0),
                        "sample": sample.get(n, "")})
        return out
    return _cached_json("motions_nlpp.json", build, [CONSTS, MOTIONS_JSON])


STANDBY_IDLE = "LN_TSUUJYOU_01_00"
_MOTION_RE = re.compile(r"^\s*@motion\(([A-Z0-9_]+)")
_NEXT_RE = re.compile(r"^\s*@nextMotion\(([A-Z0-9_]+)")


def motion_pairs():
    def build():
        pairs = collections.defaultdict(collections.Counter)
        for p in sorted(glob.glob(os.path.join(SRC, "script", "*.txt"))):
            lines = [x for x in open(p, encoding="utf-8") if x.strip()]
            for i, x in enumerate(lines):
                m = _MOTION_RE.match(x)
                if not m:
                    continue
                for y in lines[i + 1:i + 4]:
                    n = _NEXT_RE.match(y)
                    if n:
                        pairs[m.group(1)][n.group(1)] += 1
                        break
                    if _MOTION_RE.match(y) or "msgTextDisp" in y:
                        break
        prefix = collections.defaultdict(collections.Counter)
        for a, c in pairs.items():
            prefix[a.split("_")[0]].update(c)
        return {"pairs": {a: c.most_common(8) for a, c in pairs.items()},
                "prefix": {a: c.most_common(8) for a, c in prefix.items()}}
    return _cached_json("motion_pairs.json", build, [os.path.join(SRC, "script", "t072.txt")])


def motion_loops(name, girl):
    """True / False: whether the motion loops for that girl (motions.json loop flags)."""
    gno = GIRLS[girl]["no"] if girl in GIRLS else 1
    with _lock:
        idx = _mem.get("motion_index")
        if idx is None:
            idx = {}
            for m in motions():
                idx[m["name"]] = idx[str(m["id"])] = m.get("loop") or []
            _mem["motion_index"] = idx
    lp = idx.get(str(name))
    if lp is None:
        return None
    return bool(lp[gno]) if gno < len(lp) else bool(any(lp))


def suggest_next(name, girl):
    """the looping idle NLPP usually queues after a one-shot motion (for that girl), or None when the motion loops itself / is unknown."""
    if motion_loops(name, girl) is not False:
        return None
    t = motion_pairs()
    for cands in (t["pairs"].get(name) or [], t["prefix"].get(name.split("_")[0]) or []):
        for n, _ in cands:
            if motion_loops(n, girl):
                return n
    return STANDBY_IDLE


def next_suggestions():
    """{motion: {girl: suggested idle}} for every one-shot motion (editor UI)."""
    def build():
        out = {}
        for m in motions():
            d = {g: suggest_next(m["name"], g) for g in GIRLS}
            d = {g: v for g, v in d.items() if v}
            if d:
                out[m["name"]] = d
        return out
    return _cached_json("motion_next.json", build, [os.path.join(SRC, "script", "t072.txt"), MOTIONS_JSON])


def faces():
    def build():
        names = consts()["CharacterFaceTypes"]
        cnt = usage()["counts"]["face"]
        seen = set()
        out = []
        for n, v in sorted(names.items(), key=lambda x: x[1]):
            if not n.startswith("FACE_EXPRESSION_TYPE_") or v < 0 or n.endswith("_MAX") or v in seen:
                continue
            seen.add(v)
            out.append({"name": n, "id": v, "gloss": gloss(n, "FACE_EXPRESSION_TYPE_"),
                        "uses": cnt.get(n, 0)})
        return out
    return _cached_json("faces.json", build, [CONSTS])


def cameras():
    def build():
        names = consts()["CameraTypes"]
        cnt = usage()["counts"]["camera"]
        out = []
        for n, v in sorted(names.items(), key=lambda x: x[1]):
            if not n.startswith("CAMERA_TYPE_") or v < 0:
                continue
            g = next((k for k, x in GIRLS.items() if n.startswith("CAMERA_TYPE_%s_" % x["cam"])), "")
            out.append({"name": n, "id": v, "girl": g, "uses": cnt.get(str(v), 0)})
        return out
    return _cached_json("cameras.json", build, [CONSTS])


def script_spot_to_table(s):
    """script spot numbering -> BGParam spot (tools/nlpp/image/bg_map.py docstring)."""
    if s > 452:
        s += 14
        if s >= 482:
            s += 1
    return s


def _img_paths():
    out = {}
    p = os.path.join(IMG_DIR, "index.tsv")
    for line in open(p, encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if f[0] in ("1", "2", "3"):
            out["%s:%s" % (f[0], f[3])] = f[7]
    return out


def spots():
    def build():
        import bg_map
        sp = bg_map.spot_pictures()
        paths = _img_paths()
        names = {}
        for n, v in consts()["Spot"].items():
            if n.startswith("SPOT_") and v >= 0:
                names.setdefault(v, n)
        cnt = usage()["counts"]["spot"]
        out = []
        for s, n in sorted(names.items()):
            t = script_spot_to_table(s)
            rows = sp.get(t) or (sp.get(t + 4533) if t >= 467 else None) or []
            pics = []
            for row, mask, pic, where, ename in rows:
                if where:
                    k = "%d:%d" % where
                    if k in paths:
                        pics.append({"row": row, "mask": mask, "path": paths[k], "name": ename})
            special = s in bg_map.SPECIAL_SPOTS or s in (483, 484, 485)
            out.append({"spot": s, "name": n, "uses": cnt.get(str(s), 0), "special": special,
                        "pics": pics[:8]})
        return out
    return _cached_json("spots.json", build, [CONSTS])


@functools.lru_cache(maxsize=None)
def _pic_resources():
    import bg_map
    return bg_map.pic_resources()


def bg_jpeg(spot, thumb=False, pic=0):
    """landscape JPEG bytes of the spot's picture (thumbnail 168x128), or of the picture when `spot` is a picture id setBackGround takes as it is (bg_map.pic_resources)."""
    import bg_map
    s = next((x for x in spots() if x["spot"] == spot), None)
    if s is None and spot >= bg_map.PIC_TABLE[1]:
        where = _pic_resources().get(spot)
        path = _img_paths().get("%d:%d" % where) if where else None
        s = {"pics": [{"path": path}]} if path else None
    if not s or not s["pics"]:
        return None
    pic = max(0, min(pic, len(s["pics"]) - 1))
    name = "bg_%d_%d_%s.jpg" % (spot, pic, "t" if thumb else "f")
    p = _cache_path(os.path.join("bg", name))
    if not os.path.exists(p):
        from PIL import Image
        os.makedirs(os.path.dirname(p), exist_ok=True)
        im = Image.open(os.path.join(IMG_DIR, s["pics"][pic]["path"])).convert("RGB")
        im = im.rotate(90, expand=True)
        if thumb:
            im = im.resize((168, 128), Image.BILINEAR)
        im.save(p, "JPEG", quality=85 if thumb else 92)
    return open(p, "rb").read()


def sounds():
    """stock sounds + the sounds the source build's bcsar adds (EVR_*: VR ambience / SE / foley / BGM, the date UI, card voices; `dlc`)."""
    st = _stock_sounds()
    path = pipeline.bcsar_path()
    if not path:
        return st
    have = {s["name"] for k in st for s in st[k]}
    key = "sounds_dlc_%s.json" % hashlib.md5(os.path.normcase(path).encode("utf-8")).hexdigest()[:10]

    def build():
        import bcsar
        import bcseq
        ar = bcseq.Archive(path)
        out = {"bgm": [], "env": [], "se": []}
        for s in bcsar.load(path)["sounds"]:
            name = s["name"] or ""
            if not name or name in have or name.startswith("STRM_VX") or name.endswith("DUMMY"):
                continue
            if name.startswith(("EVR_BGM", "BGM", "STRM_BGM")):
                kind = "bgm"
            elif name.startswith(("EVR_SAR_BG_", "SAR_BG_")):
                kind = "env"
            else:
                kind = "se"
            out[kind].append({"name": name, "id": s["id"], "type": s["type"], "uses": 0, "file": s.get("file", ""),
                              "preview": _previewable(s, ar), "volume": s["volume"], "dlc": True,
                              "dir": os.path.dirname(path)})
        for k in out:
            out[k].sort(key=lambda x: x["name"])
        return out
    dlc = _cached_json(key, build, [path, _BCSEQ, __file__])
    extra = addons.stream_bgm()
    return {k: st[k] + [dict(s, rev=extra[s["name"]]["sha256"][:12], volume=extra[s["name"]]["volume"])
                        if s["name"] in extra else s
                        for s in dlc.get(k, [])] for k in st}


def _stock_sounds():
    def build():
        import bcsar
        import bcseq
        db = bcsar.load()
        ar = bcseq.Archive()
        c = usage()["counts"]
        use = {k: collections.Counter() for k in ("bgm", "env", "se")}
        for k in use:
            for a, n in c[k].items():
                try:
                    use[k][int(a, 0)] += n
                except ValueError:
                    pass
        out = {"bgm": [], "env": [], "se": []}
        for s in db["sounds"]:
            name = s["name"] or ""
            sid = s["id"]
            if name.startswith("STRM_VX") or not name or name.endswith("DUMMY"):
                continue
            n = {k: use[k].get(sid, 0) for k in use}
            if name.startswith(("BGM", "STRM_BGM")):
                kind = "bgm"
            elif name.startswith("SAR_BG_"):
                kind = "env"
            elif name.startswith(("SAR_", "SAE_", "STRM_EV")):
                kind = "se"
            else:
                kind = max(n, key=n.get) if any(n.values()) else "se"
            if any(n.values()):
                kind = max(n, key=n.get)
            out[kind].append({"name": name, "id": sid, "type": s["type"], "uses": sum(n.values()),
                              "file": s.get("file", ""), "preview": _previewable(s, ar),
                              "volume": s["volume"]})
        for k in out:
            out[k].sort(key=lambda x: (-x["uses"], x["name"]))
        return out
    return _cached_json("sounds.json", build, [os.path.join(SOUND_DIR, "LP2_CTR.bcsar"), _BCSEQ, __file__])


_BCSEQ = os.path.join(NLPP_TOOLS, "sound", "bcseq.py")


def _previewable(s, archive):
    """a stream, or a sequence whose code and banks the archive holds."""
    if s["type"] == "stream":
        return True
    import bcseq
    return s["type"] == "seq" and bcseq.renderable(archive, s["index"])


def sound_by_name():
    return {s["name"]: s for k in ("bgm", "env", "se") for s in sounds()[k]}


def sound_wav(sid):
    s = next((x for k in ("bgm", "env", "se") for x in sounds()[k] if x["id"] == sid), None)
    if not s or not s.get("preview"):
        return None
    extra = addons.stream_bgm().get(s["name"])
    src = os.path.join(s.get("dir") or SOUND_DIR, s["file"]) if s["type"] == "stream" else None
    if extra:
        name = "%s_%s.wav" % (s["name"], extra["sha256"][:12])
    elif src:
        if not s["file"] or not os.path.exists(src):
            return None
        st = os.stat(src)
        name = "%08x_%s.wav" % (sid, hashlib.md5(("%s|%d|%d" % (os.path.normcase(src), st.st_size,
                                                                 st.st_mtime_ns)).encode()).hexdigest()[:10])
    else:
        name = "%08x.wav" % sid
    p = _cache_path(os.path.join("sound", name))
    if not os.path.exists(p) or (s["type"] == "seq" and os.path.getmtime(p) < os.path.getmtime(_BCSEQ)):
        import bcstm
        import numpy as np
        loop = None
        if extra:
            rate, pcm, _ = bcstm.read_wav(extra["wav"])
            loop = tuple(extra["loop"])
        elif src:
            info = bcstm.parse(open(src, "rb").read())
            rate, pcm = info["rate"], np.asarray(bcstm.decode(info))
            loop = (info["loop_start"], info["samples"]) if info["loop"] else None
        else:
            import bcseq
            path = pipeline.bcsar_path() if s.get("dlc") else os.path.join(SOUND_DIR, "LP2_CTR.bcsar")
            r = bcseq.render(bcseq.Archive(path), sid & 0xFFFFFF) if path else None
            if r is None:
                return None
            rate, pcm = bcseq.RATE, r[0]
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = "%s.%d.tmp" % (p, threading.get_ident())
        bcstm.write_wav(tmp, rate, pcm, loop=loop)
        os.replace(tmp, p)
    return open(p, "rb").read()


def variant_sound_map():
    def build():
        hexre = re.compile(r"0x0?1[0-9a-f]{6}")
        votes = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
        for p in sorted(glob.glob(os.path.join(SRC, "script", "*.txt"))):
            stem = os.path.basename(p)
            a = open(p, encoding="utf-8").read().splitlines()
            for var in ("NLP_01", "NLP_02"):
                q = os.path.join(SRC, var, stem)
                if not os.path.exists(q):
                    continue
                b = open(q, encoding="utf-8").read().splitlines()
                if len(a) != len(b):
                    continue
                for la, lb in zip(a, b):
                    if la == lb or "@sd" not in la:
                        continue
                    for u, v in zip(hexre.findall(la), hexre.findall(lb)):
                        votes[int(u, 16)][var][int(v, 16)] += 1
        out = {}
        for u, per in votes.items():
            out[str(u)] = {var: c.most_common(1)[0][0] for var, c in per.items()}
        return out
    return _cached_json("variant_sounds.json", build, [os.path.join(SRC, "NLP_01", "t072.txt")])


def sound_id_for(sid, variant):
    if variant == "script":
        return sid
    return variant_sound_map().get(str(sid), {}).get(variant, sid)


def outfits():
    def build():
        f = consts()["Fashion"]
        coords = [{"name": n, "id": v} for n, v in sorted(f.items(), key=lambda x: x[1])
                  if n.startswith("COORDINATE_TYPE_") and n != "COORDINATE_TYPE_AUTO"]
        c = usage()["counts"]
        cloth = {g: [] for g in GIRLS}
        for k, n in c["cloth"].items():
            try:
                g, item = [int(x, 0) for x in k.split(",")]
            except ValueError:
                continue
            gk = next((x for x, v in GIRLS.items() if v["no"] == g), None)
            if gk:
                cloth[gk].append({"item": item, "uses": n})
        for g in cloth:
            cloth[g].sort(key=lambda x: -x["uses"])
        return {"coordinates": coords, "cloth": cloth}
    out = dict(_cached_json("outfits.json", build, [CONSTS]))
    out["new_parts"] = pipeline.dlc_parts()
    return out


def nlpp_lines():
    """[[clip, speaker, text, stem, line id]] for every NLPP line with exactly one or more voices (first voice), script/ variant."""
    def build():
        out = []
        for p in sorted(glob.glob(os.path.join(SRC, "script", "*.csv"))):
            stem = os.path.splitext(os.path.basename(p))[0]
            for r in read_csv_rows(p):
                if len(r) < 4:
                    continue
                m = re.match(r"NLPV_(\d+)$", r[3].strip())
                if m:
                    out.append([int(m.group(1)), r[1], r[2], stem, r[0]])
        return out
    return _cached_json("nlpp_lines.json", build, [os.path.join(SRC, "script", "t072.csv")])


def ex_clips():
    """[[voice id, source, seconds, text, voice name]] of the Ex bank."""
    def build():
        texts = {}
        try:
            import every_voices
            texts = every_voices.voice_texts()
        except Exception:
            pass
        out = []
        if not os.path.exists(EX_MANIFEST):
            return out
        lines = open(EX_MANIFEST, encoding="utf-8").read().splitlines()
        head = lines[0].split("\t")
        for line in lines[1:]:
            r = dict(zip(head, line.split("\t")))
            src = r.get("source", "")
            name = os.path.splitext(os.path.basename(src))[0].upper()
            text = texts.get(name) or extra.get(name, "")
            out.append([int(r["voice_id"], 16), src, float(r.get("seconds") or 0), text, name])
        return out
    extra = pipeline.extra_clip_texts()
    return _cached_json("ex_clips2.json", build, [EX_MANIFEST] + glob.glob(os.path.join(pipeline.EXTRA_CLIPS, "*.tsv")))


def search_voices(q="", girl="", src="nlpp", limit=80, cat=""):
    """src nlpp: NLPP's line tables."""
    q = (q or "").strip()
    res = []
    if src == "ex":
        for vid, source, sec, text, name in ex_clips():
            c = pipeline.ex_category(name)
            if cat and c != cat:
                continue
            if girl and girl in GIRLS and not pipeline.ex_girl_ok(name, girl):
                continue
            if q and q not in text and q.upper() not in name:
                continue
            res.append({"kind": "ex", "id": vid, "name": name, "text": text, "seconds": sec, "cat": c,
                        "label": "Ex %#x %s" % (vid, name)})
            if len(res) >= limit:
                break
        return res
    spk = GIRLS[girl]["speaker"] if girl else None
    for clip, speaker, text, stem, tid in nlpp_lines():
        if spk and speaker != spk:
            continue
        if q:
            if q.startswith("#"):
                if str(clip) != q[1:]:
                    continue
            elif q not in text and q != stem:
                continue
        res.append({"kind": "nlpp", "clip": clip, "speaker": speaker, "text": text, "stem": stem, "tid": tid,
                    "label": "NLPV_%d %s" % (clip, stem)})
        if len(res) >= limit:
            break
    return res


def voice_text(kind, vid):
    if kind == "ex":
        for v, source, sec, text, name in ex_clips():
            if v == vid:
                return text
        return ""
    for clip, speaker, text, stem, tid in nlpp_lines():
        if clip == vid:
            return text
    return ""


def _wav_bytes(pcm, rate=32000):
    import wave
    b = io.BytesIO()
    w = wave.open(b, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(pcm.astype("<i2").tobytes())
    w.close()
    return b.getvalue()


def voice_wav(vid):
    """WAV bytes of a voice id: NLPP clip (< 92654) or Ex id (0x11xxxxxx), cached."""
    p = _cache_path(os.path.join("voice", "%08x.wav" % vid))
    if os.path.exists(p):
        return open(p, "rb").read()
    import voice
    if vid >= EX_ID_BASE:
        k = vid - EX_ID_BASE
        with open(os.path.join(EX_BANK, "Siren14VoiceEx.bin"), "rb") as f:
            f.seek(k * 8)
            off, size = struct.unpack("<II", f.read(8))
        with open(os.path.join(EX_BANK, "Siren14VoiceEx.spp"), "rb") as f:
            f.seek(off)
            data = f.read(size)
        pcm = voice.decode(data)
    else:
        pcm = voice.pcm(vid)
    b = _wav_bytes(pcm)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(b)
    return b


def builtin_names():
    def build():
        out = []
        p = os.path.join(WORK, "nlpp", "build", "builtins.tsv")
        for line in open(p, encoding="utf-8").read().splitlines()[1:]:
            f = line.split("\t")
            if f[0].isdigit():
                out.append({"id": int(f[0]), "name": f[1], "calls": int(f[2] or 0) if f[2].isdigit() else 0, "argc": f[3] if len(f) > 3 else ""})
        return out
    out = list(_cached_json("builtins.json", build, [os.path.join(WORK, "nlpp", "build", "builtins.tsv")]))
    have = {b["name"] for b in out}
    for b in pipeline.plugin_builtins():
        if b["name"] not in have:
            out.append({"id": b["id"], "name": b["name"], "calls": 0, "argc": "", "plugin": True,
                        "usage": b["usage"], "doc": b["doc"], "sym": b["sym"]})
    return out


def warm(log=print):
    """build every cache (first start)."""
    for f in (usage, _stock_motions, motions, motion_pairs, next_suggestions, faces, cameras, spots, sounds, outfits,
              nlpp_lines, ex_clips, variant_sound_map, builtin_names):
        f()
        log("catalog %s ready" % f.__name__)


if __name__ == "__main__":
    warm()
