# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's school missions on NLPP's 予定入力."""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import every_growth as eg

KINDS = {1: "理系", 2: "文系", 3: "美術", 4: "音楽", 5: "体育", 6: "部活", 7: "委員会", 8: "バイト",
         9: "予習復習", 10: "ワークアウト", 11: "おしゃれ", 12: "趣味", 13: "外出", 14: "休む"}

LOG = "text 0x0500 line id; slot and icon seen in game"
TEXT = "text 0x0500 line id; action.btbl gains"
COMMANDS = {
    1: ("何もしない", 0, "text 0x0500 line id; action.btbl: no gains, 0 行動ポイント, 0 疲労"),
    2: ("外出", 13, TEXT), 3: ("予習・復習", 9, LOG), 4: ("ワークアウト", 10, TEXT),
    5: ("おしゃれ", 11, TEXT), 6: ("趣味", 12, TEXT + "; slot seen in game"),
    7: ("理系", 1, LOG), 8: ("文系", 2, TEXT),
    9: ("美術", 3, TEXT + "; slot seen in game"),
    10: ("音楽", 4, TEXT + "; slot seen in game"),
    11: ("体育", 5, LOG), 12: ("部活", 6, LOG), 13: ("委員会", 7, TEXT),
    14: ("バイト", 8, TEXT + "; slot seen in game"),
    15: ("部活", 6, TEXT), 16: ("委員会", 7, TEXT), 17: ("バイト", 8, TEXT),
    18: ("水泳", 0, TEXT), 19: ("講習会", 0, TEXT), 20: ("勉強会", 0, TEXT),
    22: ("休養", 0, TEXT), 23: ("お見舞い", 0, TEXT),
}
CMD_NAME_KEY = 0x0500
STRI = os.path.join(local_paths.WORK, "nlpp", "img", "d00", "05373_TRB.stri")
TEXT_TSV = os.path.join(local_paths.WORK, "nlpp", "text", "textresource_jpn.tsv")


def nlpp_command_names(stri=STRI, tsv=TEXT_TSV):
    """NLPP's 予定入力 command names, line = command id: the STRI INDX chunk at CMD_NAME_KEY, the texts from textresource_jpn.tsv."""
    import struct
    b = open(stri, "rb").read()
    d = b.index(b"INDX") + 8
    cat = d + struct.unpack_from("<I", b, d + 4 * (CMD_NAME_KEY >> 8))[0]
    rec = cat + struct.unpack_from("<I", b, cat + 4 + 4 * (CMD_NAME_KEY & 0xff))[0]
    n = struct.unpack_from("<H", b, rec)[0]
    ids = struct.unpack_from("<%dH" % n, b, rec + 4)
    text = {}
    for line in open(tsv, encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 3 and p[0].isdigit():
            text[int(p[0])] = p[2]
    return [text[i] for i in ids]

ACTION_BTBL = os.path.join(local_paths.WORK, "nlpp", "img", "d00", "00091_action", "action.btbl")


def action_table(path=ACTION_BTBL):
    import struct
    b = open(path, "rb").read()

    def chunk(tag):
        i = b.index(tag)
        return i + 8, struct.unpack_from("<I", b, i + 4)[0]

    lo, _ = chunk(b"LIST")
    nl = struct.unpack_from("<I", b, lo)[0]
    ents = [struct.unpack_from("<II", b, lo + 4 + 8 * k) for k in range(nl)]
    pool = lo + 4 + 8 * nl

    def arr(j):
        c, o = ents[j]
        return [struct.unpack_from("<H", b, pool + o + 2 * k)[0] for k in range(c)]

    po, pn = chunk(b"PRAM")
    pram = [struct.unpack_from("<bb", b, po + 2 * k) for k in range(pn // 2)]
    do, dn = chunk(b"DATA")
    rows = [struct.unpack_from("<6b", b, do + 6 * k) for k in range(dn // 6)]
    out = {}

    def walk(v, path):
        if v & 0x8000:
            for k, x in enumerate(arr(v & 0x7fff)):
                walk(x, path + (k,))
        else:
            r = rows[v]
            out[path] = (tuple(pram[i] for i in r[:4]), r[4], r[5])

    for c, v in enumerate(arr(0)):
        walk(v, (c,))
    return out


KIND_ATTRS = {1: (2, 4), 2: (2, 3), 3: (3, 4), 4: (3, 4), 5: (1,), 6: (1, 2), 7: (2, 3), 8: (3, 4),
              9: (2,), 10: (1,), 11: (4,), 12: (3,), 13: (1, 2, 3, 4)}
KIND_OUTING = 13


def command_credit(kind, gains):
    """what a turn of a command credits: (attrs, main, second_pm)."""
    tot = [g[0] + g[1] for g in gains]
    best = max(tot)
    if best <= 0:
        return 0, 0, 0
    main = 1 + tot.index(best)
    if kind and kind != KIND_OUTING:
        credited = KIND_ATTRS[kind]
        others = [tot[a - 1] for a in credited if a != main]
        second = (2000 * others[0] + best) // (2 * best) if others else 0
    else:
        credited = [a + 1 for a in range(4) if tot[a] == best]
        second = 1000 if len(credited) > 1 else 0
    return sum(1 << (a - 1) for a in credited), main, second


def command_kind(cmd):
    """EVERY kind of an NLPP command id (0 = none: no EVERY kind, or not named yet)."""
    return COMMANDS[cmd][1] if cmd in COMMANDS else 0


def command_rows(table=None):
    table = table or action_table()
    out = []
    for path, (gains, _ap, fat) in sorted(table.items()):
        kind = command_kind(path[0])
        attrs, main, second = command_credit(kind, gains)
        fat = FATIGUE_OVERRIDE.get(path, fat)
        if attrs or kind or fat:
            p = path + (0,) * (3 - len(path))
            out.append((p[0], p[1], p[2], len(path), attrs, kind, fat, main, second))
    return out


def kind_weights(commands):
    w = [[0] * 4 for _ in range(15)]
    for c, _a, _b, depth, attrs, kind, _f, main, second in commands:
        if not kind or (kind != KIND_OUTING and (depth != 1 or any(w[kind]))):
            continue
        for a in KIND_ATTRS[kind]:
            w[kind][a - 1] = 1000 if kind == KIND_OUTING or a == main else second
    return w


DAY_TYPE_NAMES = ("日曜・休日・長期休暇", "月", "火", "水", "木", "金", "土", "体育祭", "文化祭", "試験", "講習会")
CMD_TAIIKU, CMD_SUIEI = 11, 18
EXAM_WEEKS = ((2, 4), (5, 4), (7, 1), (10, 3), (12, 2))
EXAM_DAYS = 5
WEEK_DAYS_MIN = 4


def schedule_table(path=ACTION_BTBL):
    """action.btbl's STBL chunk: per day type 0..10 the four slots' (朝 昼 夕 夜) command ids."""
    import struct
    b = open(path, "rb").read()
    i = b.index(b"STBL") + 8
    n = struct.unpack_from("<I", b, i)[0]
    ents = [struct.unpack_from("<II", b, i + 4 + 8 * k) for k in range(4 * n)]
    base = i + 4 + 8 * 4 * n
    return [[list(b[base + o:base + o + c]) for c, o in ents[4 * t:4 * t + 4]] for t in range(n)]


def civil(day):
    """DaysSince2000 -> (year, month, day of month, weekday 0 = Sunday)."""
    z = day - 1 + 10957 + 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (m <= 2), m, d, (day + 5) % 7


def day_of(y, m, d):
    """(year, month, day of month) -> DaysSince2000."""
    y -= m <= 2
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m - 3 if m > 2 else m + 9) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468 - 10957 + 1


def nth_sunday(y, m, n):
    """DaysSince2000 of the n-th Sunday of the month."""
    first = day_of(y, m, 1)
    return first + (7 - civil(first)[3]) % 7 + 7 * (n - 1)


def day_type(day):
    """NLPP's day type of a 3DS date as modelled: the exam weeks, the vacations and Sundays."""
    y, _m, _d, wd = civil(day)
    for mo, n in EXAM_WEEKS:
        start = nth_sunday(y, mo, n) + 1
        if start <= day < start + EXAM_DAYS:
            return 9
    if (nth_sunday(y, 3, 3) + 7 <= day < day_of(y, 4, 7) or nth_sunday(y, 7, 4) <= day < day_of(y, 9, 1)
            or day >= day_of(y, 12, 22) or day < day_of(y, 1, 7) or wd == 0):
        return 0
    return wd


def pool_season(day):
    y = civil(day)[0]
    return nth_sunday(y, 6, 2) + 1 <= day < nth_sunday(y, 7, 3) + 7


def offered(day, slot, table=None):
    """the command ids NLPP's 予定入力 offers in `slot` (0..3) on `day` (her events' extra commands and the 15-17 swaps left out: they add no EVERY kind and change none)."""
    ids = (table or SCHEDULE)[day_type(day)][slot]
    return [CMD_SUIEI if c == CMD_TAIIKU and pool_season(day) else c for c in ids]


SLOT_KINDS_MAX = 4
KIND_GAISYUTU = 13


def slot_kinds(day, zone, table=None):
    """the EVERY kinds the 成長チャレンジ offers in slot zone (0..3) of `day`, ascending."""
    tab = table or SCHEDULE

    def of(t):
        ids = tab[t][zone]
        ids = [CMD_SUIEI if c == CMD_TAIIKU and pool_season(day) else c for c in ids]
        return sorted({command_kind(c) for c in ids} - {0})
    ks = of(day_type(day))
    if not ks:
        ks = of(civil(day)[3])
    if len(ks) > SLOT_KINDS_MAX and KIND_GAISYUTU in ks:
        ks.remove(KIND_GAISYUTU)
    assert len(ks) <= SLOT_KINDS_MAX, (day, zone, ks)
    return ks


def day_kinds(day, table=None):
    """the EVERY kinds 予定入力 offers on `day` (any slot)."""
    return {command_kind(c) for s in range(4) for c in offered(day, s, table)} - {0}


def week_kinds(monday_day, table=None):
    """the kinds a week's bonus can be drawn from: offered on at least WEEK_DAYS_MIN of its days."""
    cnt = collections.Counter()
    for k in range(7):
        cnt.update(day_kinds(monday_day + k, table))
    return {k for k, n in cnt.items() if n >= WEEK_DAYS_MIN}


SCHEDULE = schedule_table()


SCHOOL_GIRL_MATCH_PMD = 15000


def card_bonus_pct(card, cells_opened=None, kind=None, hers=True):
    cells = eg.tree(card)
    opened = cells[:cells_opened] if cells_opened is not None else []
    main_cells = sum(x["value"] for x in opened if x["effect"] == eg.E_SCHOOL_POWER and x["target"] == 6)
    sub_cells = sum(x["value"] for x in opened if x["effect"] == eg.E_SCHOOL_POWER and x["target"] == 7)
    if not card["mc_school_sub_kind"]:
        main_cells, sub_cells = main_cells + sub_cells, 0
    pct = 0.0
    if card["mc_school_main_kind"] == kind:
        pct += card["mc_school_main_val"] / 100.0 + main_cells
    if card["mc_school_sub_kind"] and card["mc_school_sub_kind"] == kind:
        pct += card["mc_school_sub_val"] / 100.0 + sub_cells
    return pct * SCHOOL_GIRL_MATCH_PMD / 10000 if hers else pct


def card_attr_pct(card, attr, hers=True):
    return sum(card_bonus_pct(card, None, k, hers) for k in {card["mc_school_main_kind"], card["mc_school_sub_kind"]}
               if k and attr in KIND_ATTRS.get(k, ()))


SCHOOL_DECK_CARDS = 5

MISSION = dict(
    turns_min=5,
    turns_fixed=12,
    goal1=1.9,
    goal2=1.1,
    bonus_pct=30,
    rank_turns=(0.60, 0.75, 0.90, 1.00),
)
LEVELS = (("初級", 0.30, 0.5, False), ("中級", 0.62, 1.0, True), ("上級", 1.24, 1.5, True))
REWARD = dict(
    candies=(2, 3, 4, 6),
    book_t2=(0, 1, 1, 2),
    book_t3=(0, 0, 1, 1),
    pink_candies=(4, 5, 6, 8),
    pink_book_t2=(1, 1, 2, 2),
    points=(5, 8, 12, 20),
    boy_power=(0, 1, 1, 2),
)
BOY_POWER_CAP = 32

SPIRIT_F_MAX = 16
SPIRIT_BAND_MIN = (0, 1, 21, 51, 81)
SUCCESS_PCT = (
    (30, 40, 30, 0, 0), (10, 30, 60, 0, 0), (0, 10, 80, 10, 0), (0, 0, 80, 15, 5), (0, 0, 65, 25, 10))
SUCCESS_MULT_PM = (400, 700, 1000, 1200, 1500)
CMD_NOTHING = 1
REST_NOTHING = 8
FATIGUE_OVERRIDE = {(CMD_NOTHING,): -REST_NOTHING}
NIGHT_RECOVERY = 4
assert all(sum(r) == 100 for r in SUCCESS_PCT)


def spirit_pct(f):
    """the 気力 % shown for the counter F."""
    return 100 * (SPIRIT_F_MAX - f) // SPIRIT_F_MAX


def spirit_band(f):
    """EVERY's GaugeRank 1..5 (大DOWN .. 大UP) of the counter F."""
    pct = spirit_pct(f)
    return max(r + 1 for r in range(5) if pct >= SPIRIT_BAND_MIN[r])


PRICE_HAIR_COLOUR = 30
PRICE_OUTFIT = 60
START_TICKETS = 120
SHOP_PRICE = {4: 90, 3: 60, 2: 40}
TICKET_CAP = 300

SHOP_GOODS = (
    (1024, "vr_02_417", 10220251, "ノルディックセーター", "sweety"),
    (1025, "vr_02_420", 10220265, "刺繍ニット", "sweety"),
    (1026, "vr_02_426", 10220254, "カーディガンコーデ", "cajumo"),
    (1027, "vr_01_422", 10120287, "ゆるニットワンピース（青）", "cajumo"),
    (1028, "vr_01_239", 10120311, "ウェディングドレス", "drim"),
    (1029, "vm_01_203", 10110156, "ミニスカサンタ", "drim"),
    (1030, "vr_01_203", 10120154, "ミニスカサンタ", "drim"),
    (1031, "vn_01_203", 10130163, "ミニスカサンタ", "drim"),
    (1032, "vm_01_223", 10110284, "聖夜のダンスパーティーコーデ", "drim"),
    (1033, "vr_01_223", 10120284, "聖夜のダンスパーティーコーデ", "drim"),
    (1034, "vn_01_223", 10130294, "聖夜のダンスパーティーコーデ", "drim"),
    (1035, "vm_01_231", 10110281, "プラスマスコーデ", "drim"),
    (1036, "vr_01_231", 10120281, "プラスマスコーデ", "drim"),
    (1037, "vn_01_231", 10130291, "プラスマスコーデ", "drim"),
    (1038, "vm_01_229", 10110277, "振袖セット", "drim"),
    (1039, "vr_01_229", 10120278, "振袖セット", "drim"),
    (1040, "vn_01_229", 10130286, "振袖セット", "drim"),
    (1041, "vm_01_233", 10110283, "アイドル衣装", "drim"),
    (1042, "vr_01_233", 10120283, "アイドル衣装", "drim"),
    (1043, "vn_01_233", 10130293, "アイドル衣装", "drim"),
    (1044, "vm_02_417", 10210238, "ノルディックセーター", "sweety"),
    (1045, "vn_02_417", 10230241, "ノルディックセーター", "sweety"),
    (1046, "vm_02_420", 10210249, "刺繍ニット", "sweety"),
    (1047, "vn_02_420", 10230245, "刺繍ニット", "sweety"),
    (1048, "vm_02_426", 10210241, "カーディガンコーデ", "cajumo"),
    (1049, "vn_02_426", 10230236, "カーディガンコーデ", "cajumo"),
    (1050, "vm_01_422", 10110287, "ゆるニットワンピース（青）", "cajumo"),
    (1051, "vn_01_422", 10130297, "ゆるニットワンピース（青）", "cajumo"),
)
KEY_WEIGHT_PCT = (50, 33, 17)

DAILY = dict(ap=(3, 4, 5), turns=(5, 6, 7), spirit_cost=2, rest_f=8)
DAILY_REST = 14
DAILY_GOALS = (
    ((590, 720, 570, 570), (590, 590, 600, 560), (690, 600, 720, 750), (650, 620, 620, 750), (200, 200, 200, 200)),
    ((1610, 1700, 1610, 1430), (1650, 1670, 1710, 1570), (1490, 1390, 1610, 1540), (1760, 1750, 1790, 1790),
     (310, 320, 330, 300)),
    ((3840, 3910, 3740, 4350), (4050, 4700, 3970, 3810), (3490, 3090, 3880, 3680), (4470, 4280, 4460, 4520),
     (600, 570, 780, 580)))


def daily_goal(page, level, girl):
    """the goal of a (page 1..5, level 0..2) play for the girlfriend girl (-1 none, 0..2)."""
    return DAILY_GOALS[level][page - 1][girl + 1 if 0 <= girl <= 2 else 0]


def daily_goal_values():
    """every goal value, ascending (the screens' text families)."""
    return sorted({g for lv in DAILY_GOALS for page in lv for g in page})


GOAL_PM = tuple(int(round(MISSION[k] * 1000)) for k in ("goal1", "goal2"))
LEVEL_GOAL_PM = tuple(int(round(gf * 1000)) for _, gf, _, _ in LEVELS)
LEVEL_REWARD_PM = tuple(int(round(rf * 1000)) for _, _, rf, _ in LEVELS)
LEVEL_POWER = tuple(bp for _, _, _, bp in LEVELS)
RANK_PCT = tuple(int(round(x * 100)) for x in reversed(MISSION["rank_turns"]))
RANK_FAIL = 4
HISTORY_WEEKS = 4
TURN_CAP = 255
ITEM_SLOTS = 32
ITEM_MAX = 9999
PM_DROP = {k: tuple(int(round(d[k] * 1000)) for d in eg.GROWTH_DROP) for k in ("t3", "t4", "enc", "key")}
COLOUR_PINK = 5

SAVE_FIELDS = (
    ("decks", "25s"), ("weekDeck", "B"), ("level", "B"), ("state", "B"), ("target", "2s"),
    ("bonusKind", "2s"), ("weekStart", "H"), ("turns", "H"), ("budget", "B"), ("missionTurns", "B"),
    ("history", "4s"), ("bestTurns", "3s"), ("growthColour", "B"), ("day", "H"), ("progress", "2I"),
    ("rankCount", "5H"), ("playDay", "H"), ("playDays", "H"), ("dailyDone", "B"),
    ("growthToday", "B"), ("bonusGiven", "4s"), ("pendPower", "4s"), ("tickets", "H"),
    ("lastLevel", "B"), ("lastRank", "B"), ("lastTurns", "B"), ("lastSeen", "B"), ("pad", "2x"),
    ("items", "32H"), ("ticketsEarned", "I"), ("growthPlays", "I"), ("dailyClears", "I"),
    ("fatigue", "B"), ("growthLevel", "B"), ("reached", "2s"), ("lastTarget", "2s"), ("lastBudget", "B"),
    ("slotsRun", "B"), ("startWeek", "H"), ("slotDay", "H"))
SAVE_FORMAT = "<" + "".join(f for _, f in SAVE_FIELDS)
STATE_NONE, STATE_RUNNING, STATE_CLEARED, STATE_FAILED = 0, 1, 2, 3


def h32(x):
    """the plugin's hash for its deterministic draws (school_logic.cpp Hash32; lowbias32)."""
    x &= 0xffffffff
    x ^= x >> 16
    x = (x * 0x7feb352d) & 0xffffffff
    x ^= x >> 15
    x = (x * 0x846ca68b) & 0xffffffff
    return x ^ (x >> 16)


def success_of(h, band):
    """the success level 1..5 of a scored turn at GaugeRank `band`, drawn from the hash h (school_logic.cpp SuccessOf): the band's rates over Debacle .. GreatSuccess."""
    roll, level = h % 100, 1
    for p in SUCCESS_PCT[band - 1]:
        if roll < p:
            break
        roll -= p
        level += 1
    return level


CLOCK_AHEAD = 7


def monday(day):
    """DaysSince2000 of the Monday of `day`'s week."""
    return day - (day + 4) % 7


def item_index(tier, colour):
    return eg.ALL_ITEMS.index(eg.item_id(tier, colour))


class School:
    """one save's school block and its turn logic (school_logic.cpp)."""

    def __init__(self, cards=None, commands=None):
        m = cards or eg.cards()
        self.cards = [(eg.girl_of(c), c["mc_school_main_kind"], c["mc_school_main_val"],
                       c["mc_school_sub_kind"], c["mc_school_sub_val"] if c["mc_school_sub_kind"] else 0) for c in m]
        self.commands = commands if commands is not None else command_rows()
        self.bonus_kinds = bonus_kinds(self.commands)
        self.kind_w = kind_weights(self.commands)
        self.s = dict(decks=[[0] * 5 for _ in range(5)], weekDeck=0, level=0, state=STATE_NONE,
                      target=[0, 0], bonusKind=[0, 0], weekStart=0, turns=0, budget=0, missionTurns=0,
                      history=[0] * 4, bestTurns=[0] * 3, growthColour=0, day=0, progress=[0, 0],
                      rankCount=[0] * 5, playDay=0, playDays=0, dailyDone=0, growthToday=0,
                      bonusGiven=[0] * 4, pendPower=[0] * 4, tickets=0, lastLevel=0, lastRank=0,
                      lastTurns=0, lastSeen=0, items=[0] * ITEM_SLOTS, ticketsEarned=0, growthPlays=0,
                      dailyClears=0, fatigue=0, growthLevel=0, reached=[0, 0], lastTarget=[0, 0], lastBudget=0, slotsRun=0,
                      startWeek=0, slotDay=0)
        self.band = self.success = 0
        self.grow = [(0, 0)] * len(m)

    def pack(self):
        import struct
        vals = []
        for name, f in SAVE_FIELDS:
            if f.endswith("x"):
                continue
            v = self.s[name]
            if name == "decks":
                vals.append(bytes(x for d in v for x in d))
            elif f.endswith("s"):
                vals.append(bytes(v))
            elif len(f) > 1:
                vals.extend(v)
            else:
                vals.append(v)
        return struct.pack(SAVE_FORMAT, *vals)

    def budget_of(self):
        """T: MISSION turns_fixed for every mission (the plugin's Budget)."""
        return MISSION["turns_fixed"]

    def finish(self, rank):
        s = self.s
        s["state"] = STATE_FAILED if rank == RANK_FAIL else STATE_CLEARED
        s["rankCount"][rank] = min(0xffff, s["rankCount"][rank] + 1)
        s["lastLevel"], s["lastRank"], s["lastTurns"], s["lastSeen"] = s["level"], rank, s["missionTurns"], 0
        s["lastTarget"], s["lastBudget"] = list(s["target"]), s["budget"]

    def draw_offer(self, mon):
        """the offer of the week from `mon`: T, the two targets, their bonus kinds."""
        s = self.s
        s["budget"] = self.budget_of()
        h = h32(mon)
        t1 = 1 + h % 4
        t2 = [a for a in (1, 2, 3, 4) if a != t1][(h >> 8) % 3]
        s["target"] = [t1, t2]
        avail = week_kinds(mon)
        for j, a in enumerate((t1, t2)):
            ks = [k for k in self.bonus_kinds[a - 1] if k in avail]
            s["bonusKind"][j] = ks[(h >> (16 + 8 * j)) % len(ks)] if ks else 0

    def end_offer(self):
        """a mission's end: one started in an earlier week ran on with its own offer, so the current week's is drawn now."""
        if self.s["startWeek"] != self.s["weekStart"]:
            self.draw_offer(self.s["weekStart"])

    def rollover(self, day):
        """a new calendar week: the turns go to the history."""
        s = self.s
        mon = monday(day)
        if s["weekStart"] and mon <= s["weekStart"]:
            return
        if s["weekStart"]:
            for k in range(min(HISTORY_WEEKS, (mon - s["weekStart"]) // 7)):
                s["history"] = [min(TURN_CAP, s["turns"]) if k == 0 else 0] + s["history"][:-1]
        s["weekStart"], s["turns"] = mon, 0
        if s["state"] == STATE_RUNNING:
            return
        unseen = s["state"] in (STATE_CLEARED, STATE_FAILED) and not s["lastSeen"] and s["startWeek"]
        if not unseen:
            s["state"] = STATE_NONE
        s["level"], s["missionTurns"], s["progress"] = 0, 0, [0, 0]
        self.draw_offer(mon)

    def start(self, day, level, deck):
        """チャレンジ開始: a mission of the week's offer at `level` with school deck `deck`."""
        self.rollover(day)
        s = self.s
        if s["state"] == STATE_RUNNING or not 0 <= level < 3 or not 0 <= deck < 5:
            return False
        if s["startWeek"] == s["weekStart"] or (not s["startWeek"] and s["state"] != STATE_NONE):
            return False
        s["state"], s["level"], s["weekDeck"], s["missionTurns"], s["progress"] = STATE_RUNNING, level, deck, 0, [0, 0]
        s["startWeek"], s["reached"] = s["weekStart"], [0, 0]
        return True

    def retire(self, day):
        """リタイア of the running mission: no result, no record, the start given back."""
        self.rollover(day)
        s = self.s
        if s["state"] != STATE_RUNNING:
            return False
        self.end_offer()
        s["state"], s["startWeek"], s["level"], s["missionTurns"] = STATE_NONE, 0, 0, 0
        s["progress"], s["reached"] = [0, 0], [0, 0]
        return True

    def goal(self, j):
        s = self.s
        return (GOAL_PM[j] * LEVEL_GOAL_PM[s["level"]] * s["budget"] * 100 + 500000) // 1000000

    def kind_value(self, i, kind):
        """card i's value on turns of `kind`, per myriad, without the girl match (EVERY matches the kind: its main value when its main kind is `kind`, its sub value when its sub kind is; the grown values)."""
        _g, mk, mv, sk, sv = self.cards[i]
        gm, gs = self.grow[i]
        return (mv + 100 * gm if mk == kind else 0) + (sv + 100 * gs if sk and sk == kind else 0)

    def deck_bonus(self, kind, owned, girl, deck=None):
        """the school deck's card bonus on a turn of EVERY kind `kind`, per myriad (kind_value, her cards x SCHOOL_GIRL_MATCH_PMD)."""
        tot = 0
        for c in self.s["decks"][self.s["weekDeck"] if deck is None else deck]:
            if not c or not owned[c - 1]:
                continue
            v = self.kind_value(c - 1, kind)
            tot += v * SCHOOL_GIRL_MATCH_PMD // 10000 if self.cards[c - 1][0] == girl else v
        return tot

    def lookup(self, cmd, sub1, sub2):
        """the slot's command row: (attrs, kind, fatigue, main, second_pm)."""
        for c, a, b, depth, attrs, kind, fat, main, second in self.commands:
            if c == cmd and (depth < 2 or a == sub1) and (depth < 3 or b == sub2):
                return attrs, kind, fat, main, second
        return 0, 0, 0, 0, 0

    def turn_points(self, j, row, owned, girl):
        attrs, kind, _fat, main, second = row
        a = self.s["target"][j]
        if not a or not attrs & (1 << (a - 1)):
            return 0
        pts = 100 + (self.deck_bonus(kind, owned, girl) // 100 if kind else 0)
        if kind and kind == self.s["bonusKind"][j]:
            pts += MISSION["bonus_pct"]
        return (pts * (1000 if a == main else second) + 500) // 1000

    def command_bonus(self, row, owned, girl):
        """the HUD's 総合ボーナス of command row `row` (school_logic.cpp SchoolCommandBonus): the deck's card bonus on its kind in %, + the bonus kind's % when the row credits a target whose bonus kind it is."""
        attrs, kind = row[0], row[1]
        if not attrs or not kind:
            return 0
        bonus = self.deck_bonus(kind, owned, girl) // 100
        if any(a and attrs >> (a - 1) & 1 and kind == self.s["bonusKind"][j] for j, a in enumerate(self.s["target"])):
            bonus += MISSION["bonus_pct"]
        return bonus

    def auto_deck(self, owned, girl):
        s = self.s
        avail = week_kinds(s["weekStart"])
        keys = []
        for i in range(len(self.cards)):
            if not owned[i]:
                continue
            g, mk, _mv, sk, _sv = self.cards[i]
            ks = {k for k in (mk, sk) if k and k in avail}
            if not ks:
                continue
            score = 0
            for k in ks:
                v = self.kind_value(i, k)
                v = v * SCHOOL_GIRL_MATCH_PMD // 10000 if g == girl else v
                tw = sum(GOAL_PM[j] * self.kind_w[k][a - 1] for j, a in enumerate(s["target"]) if a)
                score += v * tw // 1000
            keys.append((-score, i))
        deck = [i + 1 for _k, i in sorted(keys)[:SCHOOL_DECK_CARDS]]
        return deck + [0] * (SCHOOL_DECK_CARDS - len(deck))

    def add_item(self, idx, n):
        self.s["items"][idx] = min(ITEM_MAX, self.s["items"][idx] + n)

    def count_play_day(self, day):
        """a day the school was played (a turn or a 成長チャレンジ play), counted once."""
        s = self.s
        if day > s["playDay"]:
            s["playDay"] = day
            s["playDays"] = min(0xffff, s["playDays"] + 1)

    def growth_drops(self, base, colour, level):
        """a 成長チャレンジ clear's drops (school_logic.cpp GrowthDrops): [(item index, count)] as added."""
        drop, out = eg.GROWTH_DROP[level], []

        def add(item, n):
            if n:
                self.add_item(item, n)
                out.append((item, n))
        add(item_index(1, colour), eg.growth_candy(colour, level))
        add(item_index(2, colour), drop["t2"])
        rolls = (("t3", item_index(3, colour)), ("t4", item_index(4, colour)),
                 ("enc", eg.ALL_ITEMS.index(eg.ITEM_ENCYCLOPEDIA)))
        for k, (key, item) in enumerate(rolls):
            if h32(base + k) % 1000 < PM_DROP[key][level]:
                add(item, 1)
        if h32(base + 3) % 1000 < PM_DROP["key"][level]:
            roll, r = h32(base + 4) % 100, 0
            while r < 2 and roll >= KEY_WEIGHT_PCT[r]:
                roll -= KEY_WEIGHT_PCT[r]
                r += 1
            add(eg.ALL_ITEMS.index(eg.ITEM_KEY[2 + r]), 1)
        return out[:6]

    def turn(self, day, cmd, sub1, sub2, girl, owned):
        """one real-time slot NLPP ran (skip mode, the friends' part and the retrospect count no turns)."""
        self.rollover(day)
        s = self.s
        s["turns"] = min(0xffff, s["turns"] + 1)
        if day > s["day"]:
            s["fatigue"] = max(0, s["fatigue"] - NIGHT_RECOVERY * (day - s["day"]))
            s["day"] = day
            self.count_play_day(day)
        row = self.lookup(cmd, sub1, sub2)
        self.band, self.success = spirit_band(s["fatigue"]), 0
        s["fatigue"] = min(SPIRIT_F_MAX, max(0, s["fatigue"] + row[2]))
        if s["state"] != STATE_RUNNING:
            return 0
        s["missionTurns"] += 1
        self.success = success_of(h32(day << 16 | s["turns"]), self.band)
        mult = SUCCESS_MULT_PM[self.success - 1]
        for j in (0, 1):
            pts = (self.turn_points(j, row, owned, girl) * mult + 500) // 1000
            s["progress"][j] = min(0xffffffff, s["progress"][j] + pts)
            if not s["reached"][j] and s["progress"][j] >= self.goal(j):
                s["reached"][j] = min(TURN_CAP, s["missionTurns"])
        T = s["budget"]
        if all(s["progress"][j] >= self.goal(j) for j in (0, 1)):
            rank = max(r for r in range(4) if s["missionTurns"] * 100 <= RANK_PCT[r] * T)
            self.finish(rank)
            lv = s["level"]
            best = s["bestTurns"][lv]
            s["bestTurns"][lv] = s["missionTurns"] if not best or s["missionTurns"] < best else best
            amt = {k: (REWARD[k][rank] * LEVEL_REWARD_PM[lv] + 500) // 1000
                   for k in ("candies", "book_t2", "book_t3", "pink_candies", "pink_book_t2", "points")}
            for a in s["target"]:
                self.add_item(item_index(1, a), amt["candies"])
            self.add_item(item_index(2, s["target"][0]), amt["book_t2"])
            self.add_item(item_index(3, s["target"][0]), amt["book_t3"])
            self.add_item(item_index(1, COLOUR_PINK), amt["pink_candies"])
            self.add_item(item_index(2, COLOUR_PINK), amt["pink_book_t2"])
            a = s["target"][0] - 1
            if LEVEL_POWER[lv]:
                n = min(REWARD["boy_power"][rank], BOY_POWER_CAP - s["bonusGiven"][a])
                s["bonusGiven"][a] += n
                s["pendPower"][a] += n
            self.end_offer()
            return amt["points"]
        if s["missionTurns"] >= T:
            self.finish(RANK_FAIL)
            self.end_offer()
        return 0


DAILY_FIELDS = (
    ("state", "B"), ("colour", "B"), ("level", "B"), ("deck", "B"), ("turn", "B"), ("fatigue", "B"),
    ("apSpent", "B"), ("bonusKind", "B"), ("day", "H"), ("countDay", "H"), ("clears", "B"), ("reached", "B"),
    ("refund", "B"), ("startZone", "B"), ("seed", "I"), ("progress", "4I"), ("started", "I"), ("cleared", "I"),
    ("failed", "I"), ("retired", "I"), ("reserved", "12x"))
DAILY_FORMAT = "<" + "".join(f for _, f in DAILY_FIELDS)
DAILY_NONE, DAILY_PLAYING = 0, 1
(DAILY_OK, DAILY_LOCKED, DAILY_CAPPED, DAILY_NO_AP, DAILY_AP_SHORT, DAILY_BUSY, DAILY_BAD) = range(7)
DAILY_GOES_ON, DAILY_CLEAR, DAILY_FAIL = 0, 1, 2


class Daily:
    """the playable 成長チャレンジ (school_logic.cpp Daily*), on a School (its SchoolSave and items)."""

    def __init__(self, school):
        self.school = school
        self.d = dict(state=DAILY_NONE, colour=0, level=0, deck=0, turn=0, fatigue=0, apSpent=0, bonusKind=0,
                      day=0, countDay=0, clears=0, reached=0, refund=0, startZone=0, seed=0, progress=[0] * 4, started=0,
                      cleared=0, failed=0, retired=0)

    def pack(self):
        import struct
        vals = []
        for name, f in DAILY_FIELDS:
            if f.endswith("x"):
                continue
            v = self.d[name]
            vals.extend(v) if len(f) > 1 else vals.append(v)
        return struct.pack(DAILY_FORMAT, *vals)

    @staticmethod
    def goal_bits(colour):
        return 0xf if colour >= 5 else (1 << (colour - 1)) if colour >= 1 else 0

    def clock_put_right(self, today):
        """the school's days more than CLOCK_AHEAD days after the 3DS day `today`: the clock ran ahead and was put right."""
        d, s, last, changed = self.d, self.school.s, today + CLOCK_AHEAD, False
        for row, key in ((s, "day"), (s, "playDay"), (d, "countDay")):
            if row[key] > last:
                row[key], changed = today, True
        if s["slotDay"] > last:
            s["slotDay"], s["slotsRun"], changed = today, 0xf, True
        if s["weekStart"] > last:
            s["weekStart"], changed = monday(today), True
            s["startWeek"] = min(s["startWeek"], s["weekStart"])
        return changed

    def roll_day(self, day):
        d = self.d
        if day > d["countDay"]:
            d["countDay"], d["clears"] = day, 0

    def play_days(self, day):
        s = self.school.s
        return s["playDays"] + (1 if day > s["playDay"] else 0)

    @staticmethod
    def level_open(play_days, level):
        return 0 <= level < 3 and play_days >= eg.GROWTH_UNLOCK_DAYS[level]

    def clears_left(self, day):
        done = 0 if day > self.d["countDay"] else self.d["clears"]
        return max(0, eg.GROWTH_PLAYS_PER_DAY - done)

    @staticmethod
    def goal(colour, level, a, girl):
        if not 0 <= level < 3 or not 1 <= a <= 4 or not 1 <= colour <= 5 or not Daily.goal_bits(colour) >> (a - 1) & 1:
            return 0
        return daily_goal(colour, level, girl)

    def can_start(self, day, colour, level, ap):
        if not 1 <= colour <= 5 or not 0 <= level < 3:
            return DAILY_BAD
        if self.d["state"] == DAILY_PLAYING:
            return DAILY_BUSY
        if not self.level_open(self.play_days(day), level):
            return DAILY_LOCKED
        if not self.clears_left(day):
            return DAILY_CAPPED
        if ap < 0:
            return DAILY_NO_AP
        if ap < DAILY["ap"][level]:
            return DAILY_AP_SHORT
        return DAILY_OK

    def start(self, day, colour, level, deck, zone=0):
        """zone: the 3DS time zone (0..3) at チャレンジ開始, the play's first slot."""
        if not 0 <= deck < 5 or not 0 <= zone < 4 or \
                self.can_start(day, colour, level, DAILY["ap"][level] if 0 <= level < 3 else 0) != DAILY_OK:
            return False
        d, s = self.d, self.school.s
        self.roll_day(day)
        self.school.count_play_day(day)
        self.refund_due(day)
        d.update(state=DAILY_PLAYING, colour=colour, level=level, deck=deck, turn=0, fatigue=0,
                 apSpent=DAILY["ap"][level], day=day, startZone=zone, reached=0,
                 seed=h32(day << 16 | (d["started"] & 0xffff)), progress=[0] * 4)
        kinds = sorted({k for t in range(DAILY["turns"][level]) for k in slot_kinds(*self.slot(t))})
        d["bonusKind"] = kinds[h32(day * 2 + 1) % len(kinds)] if kinds else 0
        d["started"] += 1
        s["growthColour"], s["growthLevel"] = colour, level + 1
        return True

    def slot(self, turn=None):
        """(3DS day, zone 0..3) of the play's turn (default the current one): the start slot + turn."""
        d = self.d
        k = d["startZone"] + (d["turn"] if turn is None else turn)
        return d["day"] + k // 4, k % 4

    def offer(self):
        """the turn's buttons: its slot's kinds + 休む (2 to 5)."""
        return slot_kinds(*self.slot()) + [DAILY_REST]

    def points(self, kind, a, owned, girl):
        d = self.d
        if not 1 <= kind <= 13 or not self.goal_bits(d["colour"]) >> (a - 1) & 1 or a not in KIND_ATTRS[kind]:
            return 0
        return (100 + self.school.deck_bonus(kind, owned, girl, d["deck"]) // 100
                + (MISSION["bonus_pct"] if kind == d["bonusKind"] else 0))

    def preview(self, kind, owned, girl):
        """(予想 per attribute 1..4, 総合ボーナス %, 気力 F after)."""
        d = self.d
        if kind == DAILY_REST:
            return [0] * 4, 0, max(0, d["fatigue"] - DAILY["rest_f"])
        after = min(SPIRIT_F_MAX, d["fatigue"] + DAILY["spirit_cost"])
        if not 1 <= kind <= 13:
            return [0] * 4, 0, after
        bonus = self.school.deck_bonus(kind, owned, girl, d["deck"]) // 100 + (
            MISSION["bonus_pct"] if kind == d["bonusKind"] else 0)
        return [self.points(kind, a, owned, girl) for a in (1, 2, 3, 4)], bonus, after

    def turn(self, kind, owned, girl, today):
        """one command played: (band, success, gains[4], newly reached bits, end, drops)."""
        d, s = self.d, self.school.s
        if d["state"] != DAILY_PLAYING:
            return 0, 0, [0] * 4, 0, DAILY_GOES_ON, []
        band, success, gains, new = spirit_band(d["fatigue"]), 0, [0] * 4, 0
        if kind == DAILY_REST:
            d["fatigue"] = max(0, d["fatigue"] - DAILY["rest_f"])
        else:
            success = success_of(h32((d["seed"] + 0x1000 + d["turn"]) & 0xffffffff), band)
            for a in (1, 2, 3, 4):
                pts = self.points(kind, a, owned, girl)
                if not pts:
                    continue
                gains[a - 1] = (pts * SUCCESS_MULT_PM[success - 1] + 500) // 1000
                d["progress"][a - 1] = min(0xffffffff, d["progress"][a - 1] + gains[a - 1])
                if not d["reached"] >> (a - 1) & 1 and d["progress"][a - 1] >= self.goal(d["colour"], d["level"], a, girl):
                    d["reached"] |= 1 << (a - 1)
                    new |= 1 << (a - 1)
            d["fatigue"] = min(SPIRIT_F_MAX, d["fatigue"] + DAILY["spirit_cost"])
        d["turn"] += 1
        end, drops = DAILY_GOES_ON, []
        if d["reached"] == self.goal_bits(d["colour"]):
            self.roll_day(today)
            d["clears"] += 1
            d["cleared"] += 1
            s["growthPlays"] += 1
            drops = self.school.growth_drops(h32((d["seed"] + 0x2000) & 0xffffffff), d["colour"], d["level"])
            d["state"], end = DAILY_NONE, DAILY_CLEAR
        elif d["turn"] >= DAILY["turns"][d["level"]]:
            d["refund"] = (d["refund"] + d["apSpent"]) & 0xff
            d["failed"] += 1
            d["state"], end = DAILY_NONE, DAILY_FAIL
        return band, success, gains, new, end, drops

    def retire(self):
        if self.d["state"] != DAILY_PLAYING:
            return False
        self.d["state"] = DAILY_NONE
        self.d["retired"] += 1
        return True

    def refund_due(self, today):
        """the 行動ポイント a 未達成 still owes, due only on the 3DS day the plays took them (d.day): NLPP refills the points at a new day, so an older refund is void (set to 0)."""
        d = self.d
        if d["refund"] and d["day"] != today:
            d["refund"] = 0
        return d["refund"]


def bonus_kinds(commands):
    """per attribute 1..4 (index 0..3): the EVERY kinds that train it (KIND_ATTRS; 外出 under every attribute) and that a known NLPP command runs, sorted."""
    known = {r[5] for r in commands if r[5]}
    return [sorted(k for k in known if a in KIND_ATTRS[k]) for a in (1, 2, 3, 4)]
