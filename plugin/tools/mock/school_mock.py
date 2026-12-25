# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the school missions on NLPP's 予定入力 for the 3DS held like a book."""
import math
import os
import struct
import sys

import contextlib

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import growth_mock as gm
import every_growth as eg
import every_school as es
import school_rewards as sr
import layout as lay

S, BW, BH, TW, TH = gm.S, gm.BW, gm.BH, gm.TW, gm.TH
OUT = os.path.join(local_paths.WORK, "cards", "school_mock")
SCENE = "SceneSchool_SceneObject/SceneSchool/Canvas/UIBase"
F_RESULT = "28ec025c22a158e44b1b42fc4faff07f"
PREVIEW = os.path.join(local_paths.WORK, "nlpp", "dlc", "outfit_test", "preview_sweater_idle.png")
RESULT = "SceneSchoolMissionResult_SceneObject/SceneSchoolMissionResult/Canvas/SchoolEffect/Result"
TOP_UNITS = TH / S


MOCK = dict(level=1, budget=12, targets=(1, 2), bonus=(5, 9), played=5, progress=(1480, 960),
            cleared=9, reached=(6, 9), best=8)
TIME_ZONE_KEYS = ("TEXT_SchoolHeader_TimeZone_Morning", "TEXT_SchoolHeader_TimeZone_Afternoon",
                  "TEXT_SchoolHeader_TimeZone_Evening", "TEXT_SchoolHeader_TimeZone_Night")
NORMA = "MissionResultNorma"
ITEM_ICON = "SchoolResultItemIcon"
OUTSIDE = 120


def bonus_text(bonus):
    """CommandBonus.SetValue: 「＋ {0}%」, or _noBonusFormat 「…」 when the bonus is 0."""
    if bonus == 0:
        return gm.ed.loc("LABEL_School_CommandInfo_NoBonusFormat", "…")
    return gm.ed.loc("LABEL_School_CommandInfo_BonusFormat", "＋ {0}%").replace("{0}", str(bonus))

def mock_school():
    sc = es.School.__new__(es.School)
    sc.s = dict(level=MOCK["level"], budget=MOCK["budget"], target=list(MOCK["targets"]))
    return sc


def goals():
    sc = mock_school()
    return sc.goal(0), sc.goal(1)


def rank_turns():
    """the last turn of each rank C, B, A, S (every_school.School.turn: turns x 100 <= RANK_PCT x T)."""
    return [es.RANK_PCT[r] * MOCK["budget"] // 100 for r in range(4)]


def rank_of(turns):
    return max(r for r in range(4) if turns <= rank_turns()[r])


def rewards():
    rank, lv = rank_of(MOCK["cleared"]), MOCK["level"]
    amt = {k: (es.REWARD[k][rank] * es.LEVEL_REWARD_PM[lv] + 500) // 1000
           for k in ("candies", "book_t2", "book_t3", "pink_candies", "pink_book_t2")}
    t1 = MOCK["targets"][0]
    out = [("icon_shojisozai_%d" % (200000000 + eg.item_id(1, a)), amt["candies"]) for a in MOCK["targets"]]
    out += [("icon_shojisozai_%d" % (200000000 + eg.item_id(2, t1)), amt["book_t2"]),
            ("icon_shojisozai_%d" % (200000000 + eg.item_id(3, t1)), amt["book_t3"])]
    out = [(icon, gm.ed.loc("LABEL_ItemIcon_Large_Count", "×{0}").replace("{0}", str(n))) for icon, n in out if n]
    if es.LEVEL_POWER[lv] and es.REWARD["boy_power"][rank]:
        out.append(("icon_school_zokusei_%02d" % t1, "+%d" % es.REWARD["boy_power"][rank]))
    pink = [("icon_shojisozai_%d" % (200000000 + eg.item_id(t, es.COLOUR_PINK)), amt[k])
            for t, k in ((1, "pink_candies"), (2, "pink_book_t2"))]
    out += [(icon, gm.ed.loc("LABEL_ItemIcon_Large_Count", "×{0}").replace("{0}", str(n))) for icon, n in pink if n]
    return out


RANK_KEYS = ("", "LABEL_SchoolHeader_ClearRank1", "LABEL_SchoolHeader_ClearRank2", "LABEL_SchoolHeader_ClearRank3",
             "LABEL_SchoolHeader_ClearRank4")
RING_RADIUS = 70.0


def ring_state(T, played):
    """what RestTurnIndicator's code sets on its ring (level4 SchoolHeader/RestTurnIndicator), as gm.prefab overrides {values, fills, positions, texts}."""
    rest = T - played
    ratio = max(0.0, min(1.0, rest / float(T)))
    b = rank_turns()
    fills = {}
    for k, name in enumerate(("Gauge_C", "Gauge_B", "Gauge_A", "Gauge_S")):
        edge = 0.0 if k == 3 else max(0.0, min(1.0, b[k + 1] / float(T)))
        fills[name] = min(ratio, 1.0 - edge)
    ahead = [r for r in range(4) if b[r] >= played + 1]
    rank = (min(ahead, key=lambda r: (b[r], r)) + 1) if ahead else 0
    th = 2.0 * math.pi * (ratio - 0.75)
    return dict(values={"RestTurnPane/SpriteValueIndicator": rest}, fills=fills,
                positions={"RestTurnIndicator/MovingRank": (RING_RADIUS * math.cos(th), RING_RADIUS * math.sin(th))},
                texts={"MovingRank/RankText": gm.ed.loc(RANK_KEYS[rank], "")})


PARAM_FILE = "sharedassets4.assets"
PARAM_ROOT = "Parameter"
PARAM_PAD = 24
GAUGE_W = 246.0
HUD = dict(weekday="水曜日", slot=1, command=11, ap=22, ap_max=30)
HUD_STATES = (
    ("1_turn.png", "1 気力 満タン (大UP)", dict(weekday="水曜日", slot=0, command=11, fatigue=0, earlier=())),
    ("1b_turn_planned.png", "1b 3枠予定後 (小DOWN)",
     dict(weekday="水曜日", slot=3, command=11, fatigue=8, earlier=(11, 4, 3))),
    ("1c_turn_rest.png", "1c 何もしない (+50)", dict(weekday="水曜日", slot=2, command=1, fatigue=4, earlier=(11, 4))),
)


def ring_small(scale):
    """RestTurnIndicator alone at `scale`, its 残ターン label left out (below the 8 px minimum at a strip's height)."""
    r = ring_state(MOCK["budget"], MOCK["played"])
    texts = r.pop("texts")
    return gm.prefab("level4", path=SCENE + "/SchoolHeader/RestTurnIndicator", scale=scale, pad=0, exact=True,
                     min_px=8, active={"RestTurnText": False}, texts=texts, **r)


def _name_end(raw):
    """offset after a MonoBehaviour's header (m_GameObject, m_Enabled, m_Script, m_Name)."""
    n = struct.unpack_from("<i", raw, 28)[0]
    return 32 + ((n + 3) & ~3)


def param_defines():
    """UIBase._definitions (level4): per attribute 1..4 its BoyFriendParameterDefine, which ParamBase.Initialize applies: _normaBgColor -> NormaBg's colour, _iconSprite -> IconImage, _patternSprite -> PatternImage, _maxSprite -> MaxImage."""
    L = gm.gc.L()
    env = L.env
    for o in env.objects("level4").values():
        if o.type.name != "MonoBehaviour":
            continue
        raw = bytes(o.get_raw_data())
        if len(raw) < 128 or L.script_class("level4", raw) != "UIBase":
            continue
        off = _name_end(raw) + 12 * 7
        out = {}
        for k in range(struct.unpack_from("<i", raw, off)[0]):
            tf, so = env.resolve("level4", *struct.unpack_from("<iq", raw, off + 4 + 24 * k + 12))
            r = bytes(so.get_raw_data())
            e = _name_end(r)
            col = tuple(c / 255.0 for c in struct.unpack_from("<4B", r, e))
            names = [env.resolve(tf, *struct.unpack_from("<iq", r, e + 4 + 12 * j))[1].read().name for j in range(3)]
            out[k + 1] = dict(color=col, icon=names[0], pattern=names[1], max=names[2])
        return out
    raise KeyError("UIBase")


def spirit_face(pct):
    """SpiritGauge.Thresholds (level4: 0 / 1-20 / 21-50 / 51-80 / 81-100 %) -> faceSprite icon_face_05 .. 01, balloonHelpKey LABEL_SchoolHeader_GaugeRank1 .. 5 (CalcThresholdIndex)."""
    k = 0 if pct <= 0 else 1 if pct <= 20 else 2 if pct <= 50 else 3 if pct <= 80 else 4
    return "icon_face_%02d" % (5 - k), "LABEL_SchoolHeader_GaugeRank%d" % (k + 1)


def spirit_delta(n):
    """ParamAdd.SetPredictionValue: the gauge's change through its UIFormattedLocalizer, LABEL_SchoolHeader_SpiritRatePrediction: +n in <color=#A1F577>, -n (and 0) in <color=#FF8380>."""
    return ("<color=#A1F577>+%d</color>" if n > 0 else "<color=#FF8380>-%d</color>") % abs(n)


def view_ours(m, deck, state=HUD_STATES[0][2]):
    sc = es.School(m)
    sc.s.update(level=MOCK["level"], budget=MOCK["budget"], target=list(MOCK["targets"]),
                bonusKind=list(MOCK["bonus"]), weekDeck=0, progress=list(MOCK["progress"]),
                state=es.STATE_RUNNING)
    sc.s["decks"][0] = [i + 1 for i in deck]
    owned = [True] * len(m)
    row = sc.lookup(state["command"], 0, 0)
    fat = row[2]
    pred = [sc.turn_points(j, row, owned, 0) for j in (0, 1)]
    bonus = sc.command_bonus(row, owned, 0)
    clamp = lambda f: min(es.SPIRIT_F_MAX, max(0, f))
    before = state["fatigue"]
    for c in state["earlier"]:
        before = clamp(before + sc.lookup(c, 0, 0)[2])
    cur, nxt = es.spirit_pct(before), es.spirit_pct(clamp(before + fat))
    params = {k: None for k in range(1, 5)}
    for j, t in enumerate(MOCK["targets"]):
        params[t] = (MOCK["progress"][j], sc.goal(j), pred[j])
    face, balloon = spirit_face(cur)
    return dict(name="今週のミッション " + es.LEVELS[MOCK["level"]][0], weekday=state["weekday"],
                zone=gm.ed.loc(TIME_ZONE_KEYS[state["slot"]], ("MORNING", "AFTERNOON", "EVENING", "NIGHT")[state["slot"]]),
                T=MOCK["budget"], played=MOCK["played"], label=None,
                rate_text="<cspace=2>%d<cspace=-3> %%" % cur, cur=cur / 100.0, nxt=nxt / 100.0,
                delta=spirit_delta(nxt - cur), face=face, balloon=balloon, params=params,
                command=es.COMMANDS[state["command"]][0], bonus=bonus, deck=deck)


VIEW_EVERY = dict(name="ひとりのマナカ", weekday="月曜日", zone="MORNING", T=12, played=0, label=None,
                  rate_text="<cspace=2>70<cspace=-3> %", cur=0.70, nxt=0.64, delta=spirit_delta(-6),
                  face=spirit_face(70)[0], balloon=spirit_face(70)[1],
                  params={1: (0, 15, 0), 2: (0, 15, 14), 3: (0, 15, 0), 4: (0, 5, 9)}, command=None, bonus=None, deck=())


def param(attr, define, scale, value=None, goal=None, pred=0, ss=None, at_max=False):
    """one BoyFriendParameters box: EVERY's ParamBase prefab (the Parameter root UIBase._paramBase instantiates into Param01..04) with what its code sets: - Initialize(def): NormaBg colour, IconImage, PatternImage, MaxImage (param_defines)."""
    target = value is not None
    active = {"CurrentValueLargeIndicator": False, "MaxValuePane": target and at_max, "GrayOutImage": not target,
              "PredictionPane": target and pred > 0, "AddValueIndicator": target and pred > 0,
              "CurrentValueIndicator": target and not at_max, "NormaValueText": target}
    values = None
    if target:
        values = {"CurrentValueIndicator": value}
        if pred > 0:
            values["AddValueIndicator"] = pred
    kw = dict(path=PARAM_ROOT, scale=scale, pad=PARAM_PAD, exact=True, colors={"NormaBg": define["color"]},
              sprites={"IconImage": define["icon"], "PatternImage": define["pattern"], "MaxImage": define["max"]},
              texts={"NormaValueText": str(goal)} if target else None, active=active, values=values)
    if ss == 1:
        return gm.prefab(PARAM_FILE, **kw)
    return supersampled(PARAM_FILE, PARAM_UNITS, ss=ss or PARAM_SS, **kw)


PARAM_UNITS = (358.0, 107.0)
PARAM_SS = 4


def supersampled(fn, units, scale, pad, ss=PARAM_SS, min_px=8, **kw):
    """gm.prefab of a root `units` (w, h) wide, rendered at scale x ss and area-averaged down by exactly ss into the canvas gm.prefab(scale, pad) returns (same size, root centred)."""
    W = int(round(units[0] * scale)) + 2 * pad
    H = int(round(units[1] * scale)) + 2 * pad
    big = gm.prefab(fn, scale=scale * ss, pad=pad * ss + ss, min_px=min_px * ss, **kw).astype(np.float32)
    M = np.float32([[1, 0, (W * ss - big.shape[1]) / 2.0], [0, 1, (H * ss - big.shape[0]) / 2.0]])
    big = cv2.warpAffine(big, M, (W * ss, H * ss), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    return cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float64)


@contextlib.contextmanager
def only_kind(text):
    """the renderer draws only its text items (text=True) or only the others (text=False): Renderer.keep, the bake filter of every_date_ui.Renderer.render."""
    gm.ed.Renderer.keep = staticmethod(lambda node, anc, kind: (kind == "text") == text)
    try:
        yield
    finally:
        del gm.ed.Renderer.keep


GAUGE_PATH = SCENE + "/SchoolHeader/SpiritGauge"
GAUGE_UNITS = (424.0, 60.0)
GAUGE_PAD = 40
GAUGE_SS = 4
LINE_GAP = 1
BALLOON_K = 1.25
BALLOON_RECT = (250.5, -1.5, 93.0, 63.0)
HELP_RECT = (6.5, 1.5, 78.0, 45.0)
TEXT_SS = 8
TEXT_MARGIN = 1


def balloon_geometry(scale, k=BALLOON_K):
    """BalloonHelp's and HelpText's rects (x0, y0, w, h, px, y down) relative to the SpiritGauge's centre with the balloon x k about its left edge."""
    bx0 = (BALLOON_RECT[0] - BALLOON_RECT[2] / 2.0) * scale
    bw, bh = BALLOON_RECT[2] * k * scale, BALLOON_RECT[3] * k * scale
    bcx, bcy = bx0 + bw / 2.0, -BALLOON_RECT[1] * scale
    tw, th = HELP_RECT[2] * k * scale, HELP_RECT[3] * k * scale
    tcx, tcy = bcx + HELP_RECT[0] * k * scale, bcy - HELP_RECT[1] * k * scale
    return (bx0, bcy - bh / 2.0, bw, bh), (tcx - tw / 2.0, tcy - th / 2.0, tw, th)


_SDF_LINES = {}


def sdf_line(text, em, ss=TEXT_SS):
    if (text, em, ss) not in _SDF_LINES:
        _SDF_LINES[text, em, ss] = _sdf_line(text, em, ss)
    return _SDF_LINES[text, em, ss]


def _sdf_line(text, em, ss):
    s_big = em * ss / 20.0
    big = gm.prefab("level4", path=GAUGE_PATH + "/BalloonHelp/HelpText", texts={"HelpText": text},
                    size=(40.0 * (len(text) + 2), 80.0), scale=s_big, pad=2 * ss, min_px=1)
    best = None
    for dy in range(ss):
        for dx in range(ss):
            b = big[dy:, dx:]
            h, w = b.shape[0] // ss * ss, b.shape[1] // ss * ss
            sm_ = cv2.resize(b[:h, :w].astype(np.float32), (w // ss, h // ss), interpolation=cv2.INTER_AREA)
            a = sm_[..., 3]
            score = float((a * a).sum() / max(1e-9, a.sum()))
            if best is None or score > best[0]:
                best = (score, sm_)
    score, img = best
    ys, xs = np.where(img[..., 3] > 0.02)
    return img[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.float64), score


def ink_box(img, thr=0.02):
    ys, xs = np.where(img[..., 3] > thr)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def band_lines(key):
    return [l.strip() for l in gm.ed.loc(key, "").replace("\r", "").split("\n") if l.strip()]


def balloon_lines(key, scale):
    """the balloon's HelpText for balloon key `key` (LABEL_SchoolHeader_GaugeRankN): its two line images (premultiplied, each cropped to its ink), placed by place_lines, and the em used."""
    lines = band_lines(key)
    _, (tx, ty, tw, th) = balloon_geometry(scale)
    room_w, room_h = tw - 2 * TEXT_MARGIN, th - 2 * TEXT_MARGIN
    ref = [sdf_line(l, 20.0)[0].shape for l in lines]
    fit = min(room_w * 20.0 / max(s[1] for s in ref),
              (room_h - LINE_GAP * (len(lines) - 1)) * 20.0 / sum(s[0] for s in ref))
    em = math.floor(fit * 4) / 4.0
    while em > 4.0:
        imgs = [sdf_line(l, em)[0] for l in lines]
        if (max(i.shape[1] for i in imgs) <= room_w
                and sum(i.shape[0] for i in imgs) + LINE_GAP * (len(imgs) - 1) <= room_h):
            return imgs, em
        em -= 0.25
    raise ValueError("balloon %r does not fit" % key)


def place_lines(dst, imgs, rect):
    """the line images stacked LINE_GAP px apart, the block and each line centred in rect (x0, y0, w, h in dst px) on whole pixels."""
    x0, y0, w, h = rect
    tot = sum(i.shape[0] for i in imgs) + LINE_GAP * (len(imgs) - 1)
    y = int(round(y0 + (h - tot) / 2.0))
    box = [1e9, 1e9, -1e9, -1e9]
    for i in imgs:
        x = int(round(x0 + (w - i.shape[1]) / 2.0))
        gm.over(dst, i, x, y)
        box = [min(box[0], x), min(box[1], y), max(box[2], x + i.shape[1]), max(box[3], y + i.shape[0])]
        y += i.shape[0] + LINE_GAP
    return tuple(box)


def daily_title(colour, level):
    """a daily challenge's mission name (colour 1..4 an attribute, 5 デート)."""
    return "%s %sの成長チャレンジ" % (es.LEVELS[level][0], eg.ATTR_JP[colour - 1] if colour < 5 else "デート")


HEADER_PLATES = ("NameAndDayBg/MissionNameBg", "NameAndDayBg/TimeZoneBg")
_HEADER_SCALES = []


def header_scales():
    """{plate_kind: k} for the header's mission name plate and time zone plate, as plate_fixed: each the largest scale its own fit gives over every name the header shows (the week's missions and the daily challenges) and every time zone."""
    if _HEADER_SCALES:
        return _HEADER_SCALES[0]
    roots = gm.gc.L().load("level4")
    head, _, rest = SCENE.partition("/")
    scene = next(r for r in roots if r.name == head).find(rest)
    pre = ["%s:%s;" % (scene.find("SchoolHeader/" + p).fn, scene.find("SchoolHeader/" + p).pid) for p in HEADER_PLATES]
    names = ["今週のミッション " + lv[0] for lv in es.LEVELS] + [daily_title(c, lv) for c in range(1, 6) for lv in range(3)]
    zones = [gm.ed.loc(k, z) for k, z in zip(TIME_ZONE_KEYS, ("MORNING", "AFTERNOON", "EVENING", "NIGHT"))]
    hide = ["SelectCommand", "StartCover", "CommandResult", "SchoolFooter", "AutoButtonPosition", "MenuButtonPosition",
            "TreasureBoxes", "CommandResult_BackImage", "DebugButtonPosiiton", "DebugClearButtonPosiiton",
            "DebugMarathonClearButtonPosiiton", "CommandCursor", "YohouEffectPosition", "SpiritGauge",
            "CardAndCommandInformations", "BoyFriendParameters"]
    out = {}
    for k, (name, zone) in enumerate([(n, zones[0]) for n in names] + [(names[0], z) for z in zones[1:]]):
        kinds = {}
        gm.prefab("level4", texts={"NameAndDayBg/MissionNameText": name, "NameAndDayBg/TimeZoneText": zone},
                  active={h: False for h in hide}, size=(750, TOP_UNITS), path=SCENE, scale=S, pad=0, exact=True,
                  plate_kinds=kinds)
        for kind, s in kinds.items():
            if any(kind.startswith(p) for p in pre):
                out[kind] = max(out.get(kind, 1.0), s)
    _HEADER_SCALES.append(out)
    return out


def hud(v, scale=S, units_h=None, cards=True, param_ss=None, info=None):
    units_h = units_h or TOP_UNITS
    hide = ["SelectCommand", "StartCover", "CommandResult", "SchoolFooter", "AutoButtonPosition", "MenuButtonPosition",
            "TreasureBoxes", "CommandResult_BackImage", "DebugButtonPosiiton", "DebugClearButtonPosiiton",
            "DebugMarathonClearButtonPosiiton", "CommandCursor", "YohouEffectPosition"]
    rise = v["nxt"] >= v["cur"]
    hide.append("DecreaseMask" if rise else "IncreaseMask")
    if not cards:
        hide.append("CardAndCommandInformations")
    active = {k: False for k in hide}
    texts = {"NameAndDayBg/MissionNameText": v["name"], "NameAndDayBg/DayOfWeekText": v["weekday"],
             "NameAndDayBg/TimeZoneText": v["zone"]}
    gtexts = {"SpiritRateText": v["rate_text"], "ParamAdd/PredictionText": v["delta"]}
    if v["label"]:
        gtexts["SpiritLabelText"] = v["label"]
    if cards:
        texts["CommandBonus/CommandNameText"] = v["command"]
        texts["CommandBonus/BonusValueText"] = bonus_text(v["bonus"])
    ring = ring_state(v["T"], v["played"])
    texts.update(ring.pop("texts"))
    if rise:
        sizes = {"CurrentGaugeMask": (GAUGE_W * v["cur"], 26.0), "IncreaseMask": (GAUGE_W * v["nxt"], 26.0)}
    else:
        sizes = {"CurrentGaugeMask": (GAUGE_W * v["nxt"], 26.0), "DecreaseMask": (GAUGE_W * v["cur"], 26.0)}
    W = int(round(750 * scale))
    H = int(round(units_h * scale))
    kw = dict(size=(750, units_h), path=SCENE, scale=scale, pad=0, exact=True, plate_fixed=header_scales())
    _, found = gm.prefab("level4", rects=["SchoolHeader/SpiritGauge"], active=active, **kw)
    gr = found["SchoolHeader/SpiritGauge"]
    gcx, gcy = (gr.x + gr.w / 2.0), (gr.y + gr.h / 2.0)
    ui = gm.prefab("level4", texts=texts, active=dict(active, SpiritGauge=False), **dict(kw, **ring))
    out = np.zeros((H, W, 4))
    ox = (W - ui.shape[1]) / 2.0
    gm.over(out, ui, ox, 0)
    gactive = {k: False for k in ("YohouEffectPosition", "DecreaseMask" if rise else "IncreaseMask", "BalloonHelp/HelpText")}
    gactive["BalloonHelp"] = v["balloon"] is not None
    gkw = dict(path=GAUGE_PATH, exact=True, active=gactive, sizes=sizes, sprites={"SpritGaugeImages/FaceIcon": v["face"]})
    k = BALLOON_K
    left = BALLOON_RECT[0] - BALLOON_RECT[2] / 2.0
    gsup = dict(gkw, sizes=dict(sizes, BalloonHelp=(BALLOON_RECT[2] * k, BALLOON_RECT[3] * k)),
                positions={"BalloonHelp": (left + BALLOON_RECT[2] * k / 2.0, BALLOON_RECT[1])})
    with only_kind(False):
        g = supersampled("level4", GAUGE_UNITS, scale, GAUGE_PAD, ss=GAUGE_SS, **gsup)
    with only_kind(True):
        gm.over(g, gm.prefab("level4", scale=scale, pad=GAUGE_PAD, texts=gtexts, **gkw), 0, 0)
    gx, gy = ox + gcx - g.shape[1] / 2.0, gcy - g.shape[0] / 2.0
    gm.over(out, g, gx, gy)
    gcx_px, gcy_px = round(gx) + g.shape[1] / 2.0, round(gy) + g.shape[0] / 2.0
    if info is not None:
        f = 26.0 * scale
        info["face"] = (gcx_px + 182 * scale - f, gcy_px - 25 * scale, gcx_px + 182 * scale + f, gcy_px + 25 * scale)
    if v["balloon"]:
        (bx, by, bw, bh), (tx, ty, tw, th) = balloon_geometry(scale, k)
        imgs, em = balloon_lines(v["balloon"], scale)
        trect = (gcx_px + tx, gcy_px + ty, tw, th)
        ink = place_lines(out, imgs, trect)
        if info is not None:
            info.update(balloon=(gcx_px + bx, gcy_px + by, gcx_px + bx + bw, gcy_px + by + bh),
                        text_rect=(trect[0], trect[1], trect[0] + tw, trect[1] + th), ink=ink, em=em,
                        lines=[i.shape[1::-1] for i in imgs])
    defs = param_defines()
    for k, (dx, dy) in enumerate(((-175, -74), (175, -74), (-175, -209), (175, -209))):
        p = v["params"][k + 1] or (None, None, 0)
        gm.centered(out, param(k + 1, defs[k + 1], scale, *p[:3], ss=param_ss, at_max=len(p) > 3 and p[3]),
                    W / 2.0 + dx * scale, (200 - dy) * scale)
    if cards:
        top_edge = units_h - 825
        for (dx, dy), i in zip(((-257, -154), (-127, -108), (0, -154), (127, -108), (257, -154)), v["deck"]):
            d = int(round(100 * scale))
            gm.centered(out, gm.gc.resample_arr(gm.card_thumb(i), d, d), W / 2.0 + dx * scale, (top_edge - dy) * scale)
    return out


SEASONS = ("spring", "summer", "autumn", "winter")
HUD_PICTURES = ("bg_0020_00", "bg_0020_10", "bg_0020_20", "bg_0020_30")


def season_of_month(month):
    """NLPP's Season_FromMonth: month 1..12 -> 0 spring (Mar-May), 1 summer, 2 autumn, 3 winter (Dec-Feb)."""
    return 3 if month < 3 or month > 11 else (month - 3) // 3


HUD_BLUR_UNITS = 8.0


def hud_backdrop(w, h, season=0):
    """the scene's picture behind the HUD in `season`: w x h px (the top screen), the canvas's centre at 667 units from the top, blurred (HUD_BLUR_UNITS)."""
    import cv2
    out = gm.blank(w, h, (1, 1, 1))
    name = HUD_PICTURES[season]
    im, _ = gm.gc.sprite(name)
    pic = gm.spr(name, int(round(im.width * S)), int(round(im.height * S)))
    pic = cv2.GaussianBlur(pic.astype(np.float64), (0, 0), HUD_BLUR_UNITS * S, borderType=cv2.BORDER_REFLECT)
    gm.over(out, pic, int(round(w / 2.0 - pic.shape[1] / 2.0)), int(round(667 * S - pic.shape[0] / 2.0)))
    return out


def top_turn(m, deck, param_ss=None, state=HUD_STATES[0][2], season=0):
    """the top screen: the HUD (hud, our contents in 予定入力 state `state`) over the classroom of `season`."""
    top = hud_backdrop(TW, TH, season)
    h = hud(view_ours(m, deck, state), param_ss=param_ss)
    gm.over(top, h, (TW - h.shape[1]) / 2.0, 0)
    return top


def screen_turn(m, deck, state=HUD_STATES[0][2], season=0):
    top = top_turn(m, deck, state=state, season=season)
    bot = gm.blank(BW, BH, (0.32, 0.34, 0.38))
    lay.place(bot, gm.text("NLPP の 予定入力（そのまま）", 10, gm.WHITE, True), lay.Rect(0, 0, BW, BH))
    return gm.pair(top, bot)


def gauge_colours():
    """MissionResultGauge._gaugeColors (level68), per rank D, C, B, A, S: (bar, shadow) colours (the component's raw bytes: header, _gaugeImage, _shadowImage, then the array)."""
    env = gm.gc.L().env
    for o in env.objects("level68").values():
        if o.type.name != "MonoBehaviour":
            continue
        raw = bytes(o.get_raw_data())
        if len(raw) < 60 or gm.gc.L().script_class("level68", raw) != "MissionResultGauge":
            continue
        n = struct.unpack_from("<i", raw, 56)[0]
        return [(struct.unpack_from("<4f", raw, 60 + 32 * k), struct.unpack_from("<4f", raw, 76 + 32 * k))
                for k in range(n)]
    raise KeyError("MissionResultGauge")


def gauge_length(turn):
    """MissionResultScore.BorderArgument.GaugeLengh: clamp01((max - turn) / (max - 1)) x 538 units, truncated to int."""
    T = MOCK["budget"]
    return int(max(0.0, min(1.0, (T - turn) / float(T - 1))) * 538.0)


def screen_result(m):
    frames = ["ResultP01Frame01", "ResultP01Frame02"]
    others = ["ResultP01Frame02Connect", "ResultP01Frame02Marathon", "ResultP02Frame01", "ResultP03Frame01",
              "ResultP03Frame02", "ResultP04Frame01", "ResultP04Frame02", "ResultP05Frame01"]
    rank = rank_of(MOCK["cleared"])
    texts = {"ResultP01Frame01/Frame_SRT/TypeBg/TypeText": es.LEVELS[MOCK["level"]][0],
             "ResultP01Frame01/Frame_SRT/Title": "今週のミッション",
             "BestResult/Count": str(MOCK["best"])}
    active = {k: False for k in others}
    positions = {"ResultP01Frame01": (0, 338 - 42), "ResultP01Frame02": (0, -84.5 - 42)}
    for r, name in enumerate(("RankC", "RankB", "RankA", "RankS")):
        positions["BorderBase/" + name] = (gauge_length(rank_turns()[r]), 0.0)
    bar, shadow = gauge_colours()[rank + 1]
    top = gm.background(TW, TH)
    ui, pos = gm.prefab("level68", texts=texts, active=active, size=(750, TOP_UNITS), path=RESULT, positions=positions,
                        sizes={"RankGauge/Gauge": (gauge_length(MOCK["cleared"]), 28.0)},
                        colors={"Gauge/GaugeBar": bar, "GaugeBar/GaugeBarShadow": shadow},
                        values={"TurnCount/SpriteValueIndicator": MOCK["cleared"]}, pad=0, exact=True,
                        rects=["MissionResultNormas/Pos1", "MissionResultNormas/Pos2"])
    ox = (TW - ui.shape[1]) / 2.0
    gm.over(top, ui, ox, 0)
    c = TOP_UNITS / 2.0
    bx, by = (375 + 247.5) * S, (c - (338 - 42) + 1.5) * S
    gm.centered(top, gm.spr("icon_rank_budge_bg", 64, 64), bx, by)
    gm.centered(top, gm.spr("icon_rank_budge_%s" % "cbas"[rank], 61, 61), bx, by)
    for k, (a, turn) in enumerate(zip(MOCK["targets"], MOCK["reached"])):
        row = gm.prefab("sharedassets68.assets", path=NORMA, pad=OUTSIDE, exact=True,
                        texts={"Label": eg.ATTR_JP[a - 1], "Count": str(turn)},
                        active={"Icons/Icon%d" % j: j == a for j in range(1, 5)})
        p = pos["MissionResultNormas/Pos%d" % (k + 1)]
        gm.centered(top, row, ox + p.cx, p.cy)
    bot = gm.background(BW, BH)
    active = {k: False for k in frames + others if k != "ResultP04Frame02"}
    cells = ["Rewards/Reward%d" % k for k in range(10)]
    ui2, cpos = gm.prefab("level68", texts={"ResultP04Frame02/Frame_SRT/Rewards/Title": "クリア報酬"}, active=active,
                          size=(750, BH / S), path=RESULT, positions={"ResultP04Frame02": (0, 0)}, pad=0, exact=True,
                          rects=cells)
    bx0 = (BW - ui2.shape[1]) / 2.0
    gm.over(bot, ui2, bx0, 0)
    for k, (icon, count) in enumerate(rewards()):
        cell = gm.prefab("sharedassets68.assets", path=ITEM_ICON, pad=OUTSIDE, exact=True,
                         sprites={"Icon_SRT/Icon_img": icon}, texts={"AddBg/CountText": count},
                         active={"RewardMask": False, "CountMask": False, "FailureLabel": False})
        p = cpos[cells[k]]
        gm.centered(bot, cell, bx0 + p.cx, p.cy)
    return gm.pair(top, bot)


def thumb_image(path, w, h):
    """an offline render, cover-cropped to w x h px (premultiplied)."""
    im = Image.open(path).convert("RGBA")
    sw = im.width * h // im.height
    a = np.asarray(im.resize((sw, h), Image.LANCZOS), dtype=np.float64) / 255.0
    a[..., :3] *= a[..., 3:4]
    return a[:, max(0, (sw - w) // 2):max(0, (sw - w) // 2) + w]


def item_icon(row):
    """EVERY's icon of a pool row's kind: btn_skilltree_costume for fashion, icon_ticket_premium for a VR event (EVERY sold its premium VR scenarios for premium tickets)."""
    return gm.spr("btn_skilltree_costume" if row["kind"] in ("outfit", "hairstyle") else "icon_ticket_premium",
                  *((24, 24) if row["kind"] in ("outfit", "hairstyle") else (24, 17)))


def stars(r):
    """the card rarity stars (thumbnail_ic_rarity<r>_m, 62 / 48 x 21 units)."""
    im, _ = gm.gc.sprite("thumbnail_ic_rarity%d_m" % r)
    return gm.spr("thumbnail_ic_rarity%d_m" % r, int(round(im.width * S)), int(round(im.height * S)))


def screen_box(rows, owned, tickets):
    """EVERY's ticket shop (SceneCostumeShop: LABEL_CostumeShop ファッションショップ, an item traded for tickets, a set not twice)."""
    top = gm.background(TW, TH)
    gm.over(top, thumb_image(PREVIEW, TW, 300), 0, 0)
    pane = gm.gc.nine_px("album_maisuu", int(270 * S), int(36 * S))
    gm.over(pane, gm.text("所持", 8, gm.WHITE, True), 6, 1)
    t = gm.text("%d / %d" % (len(owned), len(rows)), 8, gm.WHITE, True)
    gm.over(pane, t, pane.shape[1] - t.shape[1] - 6, 1)
    gm.centered(top, pane, TW / 2.0, 315)
    bot = gm.background(BW, BH)
    gm.header(bot, gm.ed.loc("LABEL_CostumeShop", "ファッションショップ"))
    tp = gm.gc.nine_px("list_contents_bg", int(690 * S), 18)
    gm.over(tp, gm.text(gm.ed.loc("LABEL_Gacha_TicketAmount", "所持チケット"), 8, gm.TEAL, True), 6, 4)
    gm.over(tp, gm.spr("icon_ticket_costume", 17, 13), tp.shape[1] - 46, 3)
    v = gm.text("×%d" % tickets, 8, gm.INK, True)
    gm.over(tp, v, tp.shape[1] - v.shape[1] - 6, 4)
    gm.centered(bot, tp, BW / 2.0, 48)
    y = 62
    for r in rows:
        row = gm.gc.nine_px("list_contents_bg", int(690 * S), 30)
        gm.centered(row, item_icon(r), 16, 15)
        gm.over(row, gm.text(r["name"], 8, gm.INK, True, max_w=80), 32, 9)
        st = stars(r["rarity"])
        gm.over(row, st, 125 - st.shape[1] // 2, 11)
        got = r["id"] in owned
        if got:
            t = gm.text(gm.ed.loc("LABEL_Album_CostumeFilterDialog_Registered", "入手済み"), 8, gm.TEAL, True)
            gm.over(row, t, row.shape[1] - t.shape[1] - 6, 9)
            row = gm.dim(row, 0.8)
        else:
            b = gm.button("btn_primary_m_9slice", 34, 18, gm.ed.loc("LABEL_Shop_Exchange", "交換"), gm.WHITE)
            gm.over(row, b, row.shape[1] - b.shape[1] - 4, 6)
            v = gm.text("×%d" % es.SHOP_PRICE[r["rarity"]], 8, gm.INK, True)
            gm.over(row, v, row.shape[1] - b.shape[1] - v.shape[1] - 8, 9)
            gm.over(row, gm.spr("icon_ticket_costume", 14, 11), row.shape[1] - b.shape[1] - v.shape[1] - 24, 10)
        gm.centered(bot, row, BW / 2.0, y + 15)
        y += 32
    gm.footer(bot)
    return gm.pair(top, bot)


def screen_draw(box_pair, row):
    top = gm.background(TW, TH)
    gm.over(top, thumb_image(PREVIEW, TW, 300), 0, 0)
    bot = box_pair[TH + 6:].copy()
    gm.dimmer(bot, 0.6)
    W, H = 232, 170
    win = gm.window(W, H)
    msg = gm.ed.loc("LABEL_CardPowerupResultDialog_GetCostume_MessageFormat", "{0}を獲得しました。")
    texts = {"CostumePane/MessageText": msg.replace("<color=#32c1db>{0}</color>", row["name"]).replace("{0}", row["name"]),
             "NoticeBg/NoticeText": "カノジョが次に会うときに着てきます。"}
    dlg = gm.prefab(F_RESULT, texts=texts, size=(W / S, H / S), pad=0,
                    active={"CostumePane": True, "ChoicePane": False, "OverlayHeader": False})
    gm.over(win, dlg, 0, 0)
    glow = gm.spr("Eff_CircleIconLight01", 54, 54)
    glow[..., :3] *= np.array((1.0, 0.82, 0.3) if row["rarity"] == 4 else (1.0, 0.55, 0.75))
    cy = H / 2.0 - (53.5 + 50) * S + 4
    gm.centered(win, glow, W / 2.0, cy)
    gm.centered(win, gm.spr("btn_skilltree_costume", 40, 40), W / 2.0, cy)
    gm.centered(win, stars(row["rarity"]), W / 2.0, cy + 24)
    gm.centered(win, gm.button("btn_primary_m_9slice", 64, 20, "OK", gm.WHITE), W / 2.0, H - 58 * S)
    title = gm.spr("text_clear_title", int(690 * S), int(90 * S))
    gm.centered(title, gm.text(gm.ed.loc("LABEL_CardPowerupResultDialog_GetCostume_Title", "ファッション獲得！"), 12,
                               gm.WHITE, True), title.shape[1] / 2.0, title.shape[0] / 2.0)
    gm.centered(bot, win, BW / 2.0, BH / 2.0 + 8)
    gm.centered(bot, title, BW / 2.0, BH / 2.0 + 8 - H / 2.0 + 2)
    return gm.pair(top, bot)


SEASONS_OUT = os.path.join(local_paths.WORK, "plugin", "host_m2bg", "seasons")


def seasons_write(out_dir):
    """the HUD (school_1_turn_hud's state) over the classroom of each season: school_1_turn_hud_<season>.png and _2x.png."""
    os.makedirs(out_dir, exist_ok=True)
    m = eg.cards()
    deck = sorted([i for i, c in enumerate(m) if eg.girl_of(c) == 0],
                  key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    shots = []
    for k, name in enumerate(SEASONS):
        img = screen_turn(m, deck, season=k)
        gm.save(img, os.path.join(out_dir, "school_1_turn_hud_%s.png" % name))
        gm.two_x(img, os.path.join(out_dir, "school_1_turn_hud_%s_2x.png" % name))
        shots.append(("%s %s (month %s)" % (k, name, ", ".join(str(mo) for mo in range(1, 13) if season_of_month(mo) == k)), img))
    gm.contact(shots, os.path.join(out_dir, "contact_seasons.png"))
    print("wrote", out_dir)


def main(argv):
    if "--seasons" in argv:
        k = argv.index("--seasons") + 1
        seasons_write(argv[k] if k < len(argv) else SEASONS_OUT)
        return
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    m = eg.cards()
    mine = [i for i, c in enumerate(m) if eg.girl_of(c) == 0]
    deck = sorted(mine, key=lambda i: -es.card_attr_pct(m[i], 1))[:5]
    res = screen_result(m)
    rows = sr.load()
    pool = sr.pool(rows, 1)
    box = screen_box(pool, {10, 13}, 14)
    shots = [(cap, screen_turn(m, deck, st)) for _name, cap, st in HUD_STATES]
    shots += [("2 ミッション結果", res), ("3 ファッションショップ", box),
              ("4 交換結果", screen_draw(box, next(r for r in pool if r["id"] == 20)))]
    names = tuple(name for name, _cap, _st in HUD_STATES) + ("2_result.png", "3_box.png", "4_draw.png")
    for (cap, p), name in zip(shots, names):
        gm.save(p, os.path.join(out, name))
    gm.contact(shots, os.path.join(out, "contact.png"))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])
