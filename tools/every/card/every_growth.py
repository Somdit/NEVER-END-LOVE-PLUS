# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's card growth (カード成長) for the NLPP DLC."""
import json
import os
import random
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
MASTER = os.path.join(local_paths.WORK, "master", "json", "CardMaster.json")

ATTRS = ("Physical", "Knowledge", "Sensibility", "Appeal", "Date")
ATTR_JP = ("運動", "知識", "感性", "魅力", "デート")
CANDY_JP = ("青", "緑", "赤", "紫", "ピンク")
E_START, E_SKILL, E_IMAGE, E_VOICE, E_REWARD = 1, 2, 3, 4, 5
E_SCHOOL_POWER, E_SCHOOL_MENTAL, E_SCHOOL_APT = 11, 12, 13
E_DATE_LP, E_DATE_ATTR, E_DATE_CHOICE = 21, 22, 23
ICON_SCHOOL_START, ICON_DATE_START, ICON_SKILL = 101, 102, 201
ICON_VOICE, ICON_ITEM, ICON_COSTUME = 401, 501, 502
ICON_POWER = {1: 1101, 2: 1102, 3: 1103, 4: 1104}
ICON_APT_MAIN, ICON_APT_SUB = 1301, 1302
ICON_LOVEPOINT, ICON_CHOICE = 2101, 2301
LARGE_EFFECTS = (E_VOICE, E_REWARD, E_DATE_CHOICE)


def item_id(tier, attr):
    """CardPowerupItem_<tier>_<attr>: tier 1..4, attr 1..5 (EVERY ItemEnums.ItemID)."""
    return 2100 + 10 * tier + attr


ITEM_ENCYCLOPEDIA = 2191
ITEM_KEY = {2: 3121, 3: 3131, 4: 3141}
ITEM_KAKERA = {2: 4102, 3: 4103, 4: 4104}
ALL_ITEMS = ([item_id(t, a) for a in range(1, 6) for t in range(1, 5)] + [ITEM_ENCYCLOPEDIA]
             + sorted(ITEM_KEY.values()) + sorted(ITEM_KAKERA.values()))
TIER_JP = {1: "キャンディ", 2: "の本", 3: "の本（上）", 4: "の本（特）"}


def item_name(i):
    if i == ITEM_ENCYCLOPEDIA:
        return "百科事典"
    for r, k in ITEM_KEY.items():
        if k == i:
            return "ロック解除の鍵★%d" % r
    for r, k in ITEM_KAKERA.items():
        if k == i:
            return "才能のカケラ★%d" % r
    tier, attr = (i - 2100) // 10, (i - 2100) % 10
    if tier == 1:
        return CANDY_JP[attr - 1] + "のキャンディ"
    return ATTR_JP[attr - 1] + TIER_JP[tier]


def cards():
    m = json.load(open(MASTER, encoding="utf-8"))["card_info_list"]
    m.sort(key=lambda c: c["mc_id"])
    return m


def girl_of(c):
    return 0 if c["mc_girl_manaka"] else 1 if c["mc_girl_rinko"] else 2


def template_of(c):
    """(rarity, attr 1..4, variant 0..4, event) from mc_mcpmid."""
    p = c["mc_mcpmid"]
    return p // 10000, (p // 10) % 10, p % 10, (p // 100) % 10 == 1


COLS = 5
MAIN, SUB, LP = "main", "sub", "lp"
SHAPE = {
    "A": {(3, 1): "trunk", (2, 1): (3, 1), (4, 1): (3, 1),
          (2, 2): (2, 1), (4, 2): (4, 1), (3, 2): (4, 2), (5, 2): (4, 2),
          (2, 3): (2, 2), (3, 3): (2, 3), (5, 3): (5, 2),
          (3, 4): (3, 3)},
    "B": {(3, 1): "trunk", (2, 1): (3, 1), (4, 1): (3, 1),
          (2, 2): (2, 1), (1, 2): (2, 2), (3, 2): (2, 2), (4, 2): (4, 1), (5, 2): (4, 2),
          (1, 3): (1, 2), (4, 3): (4, 2), (3, 3): (4, 3), (5, 3): (5, 2),
          (3, 4): (3, 3)},
}
LOCKED_ARM = {"A": ((5, 2), (5, 3)), "B": ((1, 2), (1, 3))}
for _n in ("A", "B"):
    SHAPE[_n + "~"] = {(6 - x, y): (p if p == "trunk" else (6 - p[0], p[1])) for (x, y), p in SHAPE[_n].items()}
    LOCKED_ARM[_n + "~"] = tuple((6 - x, y) for x, y in LOCKED_ARM[_n])
LARGE_AT = (3, 2)
BLOCK_END = (3, 4)

A1 = {(3, 1): (MAIN, 5), (2, 1): (MAIN, 5), (4, 1): (LP, 5), (2, 2): (MAIN, 5), (4, 2): (LP, 5),
      (5, 2): (MAIN, 20), (2, 3): (MAIN, 5), (3, 3): (MAIN, 5), (5, 3): (MAIN, 20), (3, 4): (MAIN, 20)}
B2 = {(3, 1): (MAIN, 5), (2, 1): (SUB, 5), (4, 1): (LP, 5), (2, 2): (SUB, 5), (1, 2): (SUB, 20),
      (4, 2): (LP, 5), (5, 2): (LP, 20), (1, 3): (SUB, 20), (4, 3): (LP, 5), (3, 3): (MAIN, 5),
      (5, 3): (LP, 20), (3, 4): (MAIN, 20)}
B2_V1 = dict(B2)
B2_V1[(1, 2)] = B2_V1[(1, 3)] = (LP, 40)
A3 = {(3, 1): (MAIN, 5), (2, 1): (SUB, 5), (4, 1): (LP, 10), (2, 2): (SUB, 5), (4, 2): (LP, 10),
      (5, 2): (LP, 40), (2, 3): (SUB, 5), (3, 3): (MAIN, 5), (5, 3): (LP, 40), (3, 4): (MAIN, 20)}
B4 = {(3, 1): (MAIN, 5), (2, 1): (SUB, 5), (4, 1): (LP, 10), (2, 2): (SUB, 5), (1, 2): (SUB, 20),
      (4, 2): (LP, 10), (5, 2): (LP, 20), (1, 3): (SUB, 20), (4, 3): (LP, 10), (3, 3): (MAIN, 5),
      (5, 3): (LP, 20), (3, 4): (MAIN, 10)}
A5 = {(3, 1): (MAIN, 5), (2, 1): (SUB, 5), (4, 1): (LP, 15), (2, 2): (SUB, 5), (4, 2): (LP, 15),
      (5, 2): (LP, 50), (2, 3): (LP, 15), (3, 3): (MAIN, 5), (5, 3): (LP, 50), (3, 4): (MAIN, 5)}
A3_V1 = dict(A3)
A3_V1[(5, 2)] = A3_V1[(5, 3)] = (LP, 20)
B4_V1 = dict(B4)
B4_V1[(5, 2)] = B4_V1[(5, 3)] = (SUB, 20)
A3_EV = dict(A3)
A3_EV[(5, 2)] = A3_EV[(5, 3)] = (LP, 30)
A5_EV = dict(A5)
A5_EV[(5, 2)] = A5_EV[(5, 3)] = (LP, 30)
A1_3 = dict(A1)
A1_3.update({(5, 2): (MAIN, 15), (5, 3): (MAIN, 15), (3, 4): (MAIN, 10)})
B2_3 = dict(B2)
B2_3.update({(1, 2): (SUB, 10), (1, 3): (SUB, 10), (5, 2): (LP, 15), (5, 3): (LP, 15), (3, 4): (MAIN, 15)})
A3_3 = dict(A3)
A3_3.update({(5, 2): (LP, 20), (5, 3): (LP, 20), (3, 4): (MAIN, 10)})
B4_3 = {(3, 1): (MAIN, 5), (2, 1): (SUB, 5), (4, 1): (LP, 5), (2, 2): (SUB, 5), (1, 2): (LP, 5),
        (4, 2): (LP, 5), (5, 2): (LP, 10), (1, 3): (LP, 5), (4, 3): (LP, 5), (3, 3): (MAIN, 5),
        (5, 3): (LP, 10), (3, 4): (MAIN, 5)}
A1_2 = {(3, 1): (MAIN, 2), (2, 1): (MAIN, 2), (4, 1): (LP, 5), (2, 2): (MAIN, 2), (4, 2): (LP, 5),
        (5, 2): (MAIN, 5), (2, 3): (MAIN, 2), (3, 3): (MAIN, 3), (5, 3): (MAIN, 5), (3, 4): (MAIN, 5)}
B2_2 = {(3, 1): (MAIN, 2), (2, 1): (MAIN, 2), (4, 1): (LP, 5), (2, 2): (MAIN, 2), (1, 2): (MAIN, 5),
        (4, 2): (LP, 5), (5, 2): (LP, 5), (1, 3): (MAIN, 5), (4, 3): (LP, 5), (3, 3): (MAIN, 3),
        (5, 3): (LP, 10), (3, 4): (MAIN, 5)}

LARGE = {
    4: ((E_VOICE, 2), (E_VOICE, 3), (E_DATE_CHOICE, 1), (E_REWARD, ("tickets", 30)), (E_REWARD, ("key", 4))),
    3: ((E_VOICE, 2), (E_VOICE, 3), (E_DATE_CHOICE, 1), (E_REWARD, ("tickets", 30))),
    2: ((E_REWARD, ("key", 2)), (E_REWARD, ("tickets", 20))),
}
LOCKS = {4: (1, 2, 3, 4, 4), 3: (1, 2, 3, 4), 2: (2, 4)}
LOCKS_V1 = (1, 4, 2, 3, 3)

BLOCK_COST = {
    4: ([(1, 5)], [(1, 9)], [(2, 3)], [(3, 1), (1, 4)], [(3, 1), (2, 2)]),
    3: ([(1, 4)], [(1, 8)], [(2, 1), (1, 4)], [(2, 2), (1, 3)]),
    2: ([(1, 4)], [(2, 1), (1, 2)]),
}
FINAL_COST = {3: [(2, 2), (1, 3)]}
KAKERA_EARLY = {2: 2, 3: 4, 4: 6}
KAKERA_EARLY_BLOCKS = {2: 2, 3: 2, 4: 3}
KAKERA_LATE = {3: 2, 4: 1}
ENCYCLOPEDIA_BLOCKS = {4: (2, 3, 4), 3: (), 2: ()}
ENCYCLOPEDIA_PER_PANEL = 3
CE = {1: 1, 2: 5, 3: 20, 4: 60}


def blocks_of(rarity, variant, event):
    """[(shape, values)] of a template's blocks."""
    if rarity == 2:
        return [("A", A1_2), ("B", B2_2)]
    if rarity == 3:
        return [("A", A1_3), ("B", B2_3), ("A", A3_3), ("B", B4_3)]
    if event:
        return [("A", A1), ("B", B2), ("A", A3_EV), ("B", B4), ("A", A5_EV)]
    if variant == 1:
        return [("A", A1), ("B", B2_V1), ("A", A3_V1), ("B", B4_V1), ("A", A5)]
    return [("A", A1), ("B", B2), ("A", A3), ("B", B4), ("A", A5)]


SEEDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "every_growth_seeds.json")
EVIDENCED = (40042, 40023, 40012, 40031)


def tree_seeds():
    if not hasattr(tree_seeds, "memo"):
        tree_seeds.memo = json.load(open(SEEDS_FILE, encoding="utf-8")) if os.path.exists(SEEDS_FILE) else {}
    return tree_seeds.memo


def mirrored(vals):
    """a block's values with left and right swapped (column x -> 6 - x)."""
    return {(6 - x, y): v for (x, y), v in vals.items()}


VOICE_FROM_RIGHT = {"A": True, "B": False, "A~": False, "B~": True}


def variant_blocks(c, seed=None):
    """[(shape name, values)] of card c's template: the canonical blocks in the seeded order, each mirrored where its place needs the other side (see above)."""
    rarity, _attr, variant, event = template_of(c)
    base = blocks_of(rarity, variant, event)
    pid = c["mc_mcpmid"]
    if seed is None:
        seed = tree_seeds().get(str(pid), 0)
    if rarity == 4:
        fixed = 2 if (pid in EVIDENCED or (variant == 1 and not event)) else 1
    else:
        fixed = 0
    rng = random.Random("every_growth %d %d" % (pid, seed))
    free = base[fixed:]
    rng.shuffle(free)
    out = []
    for k, (name, vals) in enumerate(base[:fixed] + free):
        if VOICE_FROM_RIGHT[name] != (k % 2 == 0):
            name, vals = name + "~", mirrored(vals)
        out.append((name, vals))
    return out


def tree(c, seed=None):
    """the cells of card c's tree, in EVERY's CardPowerupMap terms: [dict(box, x, y, effect, target, value, icon, lock, cost=[(item, n)], parent)]."""
    rarity, attr, variant, event = template_of(c)
    blocks = blocks_of(rarity, variant, event) if seed == "canonical" else variant_blocks(c, seed)
    locks = LOCKS_V1 if (rarity == 4 and variant == 1 and not event) else LOCKS[rarity]
    raw = [dict(x=3, y=1, effect=E_START, target=0, value=0, icon=ICON_DATE_START, lock=0, cost=[],
                parent=None, dist=0)]
    at = {(3, 1): 0}
    trunk = 0
    for b, (shape_name, vals) in enumerate(blocks):
        shape = SHAPE[shape_name]
        y0 = 2 + 4 * b
        pending = sorted(shape, key=lambda p: (p[1], p[0]))
        while pending:
            for p in list(pending):
                par = shape[p]
                pk = trunk if par == "trunk" else at.get((par[0], y0 + par[1] - 1))
                if pk is None:
                    continue
                pending.remove(p)
                if p == LARGE_AT:
                    e, v = LARGE[rarity][b]
                    tgt = 0
                    icon = {E_VOICE: ICON_VOICE, E_DATE_CHOICE: ICON_CHOICE}.get(e, ICON_ITEM)
                else:
                    kind, v = vals[p]
                    if kind == SUB and not c["mc_school_sub_kind"]:
                        kind = MAIN
                    if kind == LP:
                        e, tgt, icon = E_DATE_LP, 0, ICON_LOVEPOINT
                    else:
                        e, tgt = E_SCHOOL_POWER, 6 if kind == MAIN else 7
                        icon = ICON_APT_MAIN if kind == MAIN else ICON_APT_SUB
                colour = 5 if e in (E_DATE_LP, E_DATE_CHOICE, E_VOICE) else attr
                cost = [(item_id(t, colour), n) for t, n in BLOCK_COST[rarity][b]]
                if p == LARGE_AT:
                    if b < KAKERA_EARLY_BLOCKS[rarity]:
                        cost.append((ITEM_KAKERA[2], KAKERA_EARLY[rarity]))
                    else:
                        cost.append((ITEM_KAKERA[rarity], KAKERA_LATE[rarity]))
                if p == LOCKED_ARM[shape_name][0] and b in ENCYCLOPEDIA_BLOCKS[rarity]:
                    cost.append((ITEM_ENCYCLOPEDIA, ENCYCLOPEDIA_PER_PANEL))
                x, y = p[0], y0 + p[1] - 1
                raw.append(dict(x=x, y=y, effect=e, target=tgt, value=v, icon=icon,
                                lock=locks[b] if p in LOCKED_ARM[shape_name] else 0, cost=cost, parent=pk,
                                dist=raw[pk]["dist"] + 1))
                at[(x, y)] = len(raw) - 1
        trunk = at[(3, y0 + 3)]
    if rarity == 3:
        y = 2 + 4 * len(blocks)
        cost = [(item_id(t, attr), n) for t, n in FINAL_COST[3]] + [(ITEM_ENCYCLOPEDIA, ENCYCLOPEDIA_PER_PANEL)]
        raw.append(dict(x=3, y=y, effect=E_REWARD, target=0, value=("key", 3), icon=ICON_ITEM, lock=0, cost=cost,
                        parent=trunk, dist=raw[trunk]["dist"] + 1))
    order = sorted(range(len(raw)), key=lambda k: (raw[k]["lock"], raw[k]["dist"], raw[k]["y"], raw[k]["x"]))
    box = {k: n + 1 for n, k in enumerate(order)}
    cells = []
    for k in order:
        x = dict(raw[k])
        del x["dist"]
        x["box"] = box[k]
        x["parent"] = 0 if x["parent"] is None else box[x["parent"]]
        cells.append(x)
    assert len(cells) == max_level(c), (len(cells), c["mc_id"])
    assert all(x["parent"] < x["box"] for x in cells[1:])
    if seed != "canonical":
        deal_costs(cells, tree(c, "canonical"))
    return cells


def deal_costs(cells, canon):
    """the canonical tree's candies and books per colour group (the card's colour, pink) in open order onto cells, so every template of a rarity costs the same."""
    def base(x):
        return [(i, n) for i, n in x["cost"] if 2111 <= i <= 2145]

    def pink(x):
        return x["effect"] in (E_DATE_LP, E_DATE_CHOICE, E_VOICE)
    for group in (True, False):
        seq = [base(x) for x in canon[1:] if pink(x) == group]
        dst = [x for x in cells[1:] if pink(x) == group]
        assert len(seq) == len(dst), (len(seq), len(dst))
        for x, b in zip(dst, seq):
            x["cost"] = b + [(i, n) for i, n in x["cost"] if not 2111 <= i <= 2145]


def rows_of(cells):
    """the grid's rows: the largest pos_y (EVERY's SkillTile[5, max pos_y])."""
    return max(x["y"] for x in cells)


def links_ok(cells):
    """every link joins grid neighbours (SkillTile draws only ConnectorRight / ConnectorDown)."""
    by = {x["box"]: x for x in cells}
    return all(abs(x["x"] - by[x["parent"]]["x"]) + abs(x["y"] - by[x["parent"]]["y"]) == 1
               for x in cells if x["parent"])


def totals(cells):
    """(main %, sub %, love points) of the cells."""
    main = sum(x["value"] for x in cells if x["effect"] == E_SCHOOL_POWER and x["target"] == 6)
    sub = sum(x["value"] for x in cells if x["effect"] == E_SCHOOL_POWER and x["target"] == 7)
    lp = sum(x["value"] for x in cells if x["effect"] == E_DATE_LP)
    return main, sub, lp


def max_level(c):
    return {2: 25, 3: 50, 4: 60}[c["mc_rarity"]]


def level_cap(cells, combine):
    """the level the card can reach with `combine` ロック解除 (START and the cells whose lock <= combine)."""
    return sum(1 for x in cells if x["lock"] <= combine)


def tree_cost(cells):
    tot = {}
    for x in cells:
        for i, n in x["cost"]:
            tot[i] = tot.get(i, 0) + n
    return tot


CONDITION_RATE = {"worst": 50, "bad": 75, "normal": 100, "special": 125}
CONDITION_BORDERS = (5, 10)
CONDITION_MAX = 15
CONDITION_START = 12
DATE_KINDS = ("afterschool", "weekend", "premium")
CONDITION_USE = {"afterschool": 0, "weekend": 2, "premium": 1}
CONDITION_AFTERSCHOOL = 5
CONDITION_REST = 6
DATES_PER_WEEK = {"light": 0.75, "typical": 1.0, "heavy": 1.5}
DATE_KIND_MIX = {"light": {"afterschool": 0.2, "weekend": 0.8, "premium": 0.0},
                 "typical": {"afterschool": 0.3, "weekend": 0.68, "premium": 0.02},
                 "heavy": {"afterschool": 0.4, "weekend": 0.57, "premium": 0.03}}
SPOT_PERIODS = (2, 3)
DATE_SPOTS_BY_KIND = {"afterschool": 1, "weekend": 1, "premium": 0}
DATE_PERIODS_MAX = 10
SECOND_SPOT_POINT = 120
MEAL_SITUATION = (40, 40, 20)
DATE_MAX = {2: 90, 3: 230, 4: 470}
LP_UNIT = 5
TENSION_SCALE = 100
GIRL_MATCH_PMD = 12500
PLAN_SLOTS = 6
PLAN_SLOTS_MAX = 8
SLOT_UNLOCK_VISITED = (3, 8)
CARD_COST = {2: 1, 3: 1, 4: 1}
COST_PER_SLOT_X2 = 2


def plan_slots(visited):
    """open plan slots with `visited` distinct date destinations (comm.cpp CommPlanSlots)."""
    return PLAN_SLOTS + sum(1 for d in SLOT_UNLOCK_VISITED if visited >= d)


def plan_cost_cap(slots):
    return slots * COST_PER_SLOT_X2 // 2

DATE_RANK_BORDERS = (240, 600, 1560, 1650)
RED_LINE_BY_KIND = {"afterschool": 600, "weekend": 950, "premium": 600}
GAUGE_MAX = 1817
SKINSHIP_LP = 52
OTHER_GIRL_PMD = 10000
EVAL_LP_REF = 650
EVAL_PERIOD_BASE = 16
EVAL_STEPS = ((60, 10), (40, 7), (25, 5), (10, 3))
EVAL_STEP_MAX = 10
EVAL_PERIOD_ADDS = 2
EVAL_PERIOD_MAX = EVAL_STEP_MAX * EVAL_PERIOD_ADDS


def condition_rate(raw, special=False):
    if special:
        return CONDITION_RATE["special"]
    if raw < CONDITION_BORDERS[0]:
        return CONDITION_RATE["worst"]
    return CONDITION_RATE["bad"] if raw < CONDITION_BORDERS[1] else CONDITION_RATE["normal"]


def card_gain(c, level=1, lp_cells=0, hers=True):
    """the gain of one command before the score rate: the card's power (EVERY: pdps_tension), then CalcLovePoint's ceil(power x match / 10000)."""
    power = card_power(c, level, lp_cells)
    return -(-power * (GIRL_MATCH_PMD if hers else OTHER_GIRL_PMD) // 10000)


def card_power(c, level=1, lp_cells=0):
    """the card's date command value (pdps_tension) with `lp_cells` love points of opened ♥ cells: CardMaster's base plus them (EVERY: no level term; `level` is kept for the callers)."""
    return (c["mc_base_add_tension"] + lp_cells) * TENSION_SCALE // 100


def eval_quality(lp):
    """a period's quality 0..100 from its love points."""
    return min(100, EVAL_PERIOD_BASE + 100 * lp // EVAL_LP_REF)


def eval_step(lp):
    """the NLPP choice value (of EVAL_STEP_MAX) of a period's love points."""
    q = eval_quality(lp)
    return next((v for at, v in EVAL_STEPS if q >= at), 0)


def eval_points(lp):
    return eval_step(lp) * EVAL_PERIOD_ADDS


def eval_level(p):
    """dateGetEvaluationLevel: p = 100 x sum / max."""
    return 4 if p >= 90 else 3 if p >= 70 else 2 if p >= 40 else 1 if p >= 10 else 0


def love_points(gain, success_level):
    """EVERY: ceil(GetScoreRate(level) x gain), score rates 0.25 / 1.0 / 1.25."""
    return -(-gain * (25, 100, 125)[success_level] // 100)


GROWTH_PLAYS_PER_DAY = 3
GROWTH_UNLOCK_DAYS = (0, 21, 60)
GROWTH_DROP = (
    dict(candy=9, t2=2, t3=0.0, t4=0.0, enc=0.0, key=0.0),
    dict(candy=9, t2=3, t3=0.75, t4=0.075, enc=0.09, key=0.12),
    dict(candy=6, t2=3, t3=1.0, t4=0.375, enc=0.18, key=0.24),
)
GROWTH_PINK_CANDY = (10, 9, 6)


def growth_candy(colour, level):
    """the candies of a 成長チャレンジ clear on the page of item colour `colour` (1..5) at `level`."""
    return GROWTH_PINK_CANDY[level] if colour == 5 else GROWTH_DROP[level]["candy"]


UPGRADE = {2: 5, 3: 4, 4: 3}
KAKERA_UP = {3: 5, 4: 4}
KAKERA4_TO_KEY = 5
KEY_UP = 3


def exchange_of(item):
    """EVERY's fixed exchange of an item (OURS mapping): (count used, target item) or None."""
    if 2111 <= item <= 2145:
        tier, colour = (item - 2100) // 10, (item - 2100) % 10
        return (UPGRADE[tier + 1], item_id(tier + 1, colour)) if tier < 4 else None
    if item == ITEM_KAKERA[2]:
        return KAKERA_UP[3], ITEM_KAKERA[3]
    if item == ITEM_KAKERA[3]:
        return KAKERA_UP[4], ITEM_KAKERA[4]
    if item == ITEM_KAKERA[4]:
        return KAKERA4_TO_KEY, ITEM_KEY[4]
    if item in (ITEM_KEY[2], ITEM_KEY[3]):
        return KEY_UP, item + 10
    return None


DATE_TICKETS = (0, 5, 10, 15, 20)


def date_tickets(level):
    """the tickets of a finished date at NLPP's evaluation level 0..4."""
    return DATE_TICKETS[max(0, min(4, level))]


SCHOOL_ADD = {2: (50, 0), 3: (125, 55), 4: (180, 125)}


def check_trees():
    """every template against the shape rules and the endpoints."""
    bad = []
    seen = {}
    for c in cards():
        seen.setdefault(c["mc_mcpmid"], c)
    for p, c in sorted(seen.items()):
        cells = tree(c)
        main, sub, lp = totals(cells)
        want = SCHOOL_ADD[c["mc_rarity"]]
        if not c["mc_school_sub_kind"]:
            want = (want[0] + want[1], 0)
        if (main, sub) != want or c["mc_base_add_tension"] + lp != DATE_MAX[c["mc_rarity"]]:
            bad.append("%d: +%d / +%d / ♥+%d" % (p, main, sub, lp))
        if not links_ok(cells) or len({(x["x"], x["y"]) for x in cells}) != len(cells):
            bad.append("%d: a link or a grid position" % p)
        if any(x["value"] % LP_UNIT for x in cells if x["effect"] == E_DATE_LP):
            bad.append("%d: a love-point value off the LP_UNIT steps" % p)
    return bad


def summary():
    m = cards()
    seen = {}
    for c in m:
        seen.setdefault(c["mc_mcpmid"], c)
    print("%d templates" % len(seen))
    for p, c in sorted(seen.items()):
        cells = tree(c)
        tot = tree_cost(cells)
        main, sub, lp = totals(cells)
        print("%5d r%d cells %2d rows %2d caps %s +%d / +%d / ♥+%d  %s" % (
            p, c["mc_rarity"], len(cells), rows_of(cells), "/".join(str(level_cap(cells, k)) for k in range(5)),
            main, sub, lp, " ".join("%s x%d" % (item_name(i), n) for i, n in sorted(tot.items()))))
    for b in check_trees():
        print("PROBLEM", b)


def main(argv):
    if "--card" in argv:
        c = cards()[int(argv[argv.index("--card") + 1])]
        for x in tree(c):
            print(x)
        return
    summary()


if __name__ == "__main__":
    main(sys.argv[1:])
