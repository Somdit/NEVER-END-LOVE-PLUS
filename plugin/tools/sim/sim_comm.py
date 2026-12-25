# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Offline simulator of the communication session rules (the plugin's comm.cpp mirrors these functions line by line."""
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import every_comm as ec

LOC_SPOT = {"room": {1: 10037, 2: 10041, 3: 10044}, "school": 10157}


def suit(card, sit):
    """Situation.GetSuitRate with CalcSuit100, fractionFactor 100."""
    s = []
    for k in range(3):
        d = sit[k] - card["sit"][k]
        coeff = card["up"][k] if d > 0 else card["lo"][k]
        s.append(max(100.0 - (coeff / 10000.0) * abs(d), 0.0))
    w = card["w"]
    tw = w[0] + w[1] + w[2]
    if tw <= 0:
        return 100
    x = (w[0] * s[0] + w[1] * s[1] + w[2] * s[2]) / tw / 100.0
    v = math.ceil(x * x * 100.0) / 100.0 * 100.0
    return int(math.ceil(min(v, 100.0)))


def cond_holds(cid, val, ctx, seasons):
    if cid == ec.COND_LP_UPPER:
        return ctx["lp"] >= val
    if cid == ec.COND_LP_LOWER:
        return ctx["lp"] <= val
    if cid == ec.COND_FEELING5:
        return ctx["level"] + 1 == val
    if cid == ec.COND_SEASON:
        return bool(seasons.get(val, 0) >> (ctx["month"] - 1) & 1)
    if cid == ec.COND_TIMEZONE:
        return ec.time_zone(ctx["hour"]) == val
    if cid == ec.COND_SPOT:
        return ctx["spot"] == val
    if cid == ec.COND_NOT_SPOT:
        return ctx["spot"] != val
    if cid == ec.COND_INDOOR:
        return ctx["indoor"] == val
    return False


def success_rate(card, level, rules, ctx, seasons):
    r = ec.RATE_BASE[card["rarity"]] + ec.RATE_PER_LEVEL * (level - 1)
    for rule in rules.get((card["gid"], card["cmd"]), ()):
        if rule["effect"] is None:
            continue
        if all(cond_holds(c, v, ctx, seasons) for c, v in rule["conds"]):
            eid, ev = rule["effect"]
            if eid == 1:
                r += ev
            elif eid == 2:
                r = r * ev // 10000
            elif eid == 3:
                r = ev
            break
    return max(0, min(10000, r))


def success_level(rate_pct, roll):
    """DateSceneManager.CalcSuccessLevel: roll 1..100 -> 0 Normal 1 Good 2 Special."""
    if rate_pct <= 9:
        return 1 if roll <= rate_pct else 0
    if rate_pct == 100:
        return 2 if roll < 11 else 1
    if rate_pct // 10 >= roll:
        return 2
    return 1 if roll <= rate_pct else 0


def gain(card, level, s, lv):
    t100 = card["tension"] * (100 + 4 * (level - 1))
    g = ec.GAIN_K * t100 * s * ec.SCORE_RATE[lv] // (100 * 100 * 100 * 100)
    return max(1, g)


def shift(sit, ctype):
    d = ec.SIT_DELTA[ctype]
    return tuple(max(0, min(100, sit[k] + d[k])) for k in range(3))


def rank_of(lp):
    r = 0
    for b in ec.RANK_BORDERS:
        if lp >= b:
            r += 1
    return r


def chances(lp):
    return sum(1 for b in ec.BORDERS if lp >= b)


def deal(rng, deck, cards):
    hand = []
    for t in range(1, 6):
        mine = [i for i in deck if cards[i]["type"] == t]
        rng.shuffle(mine)
        hand += mine[:ec.DECK_PER_TYPE]
    return hand


def expected_gain(card, level, rate, s):
    p = rate // 100
    pr = [0, 0, 0]
    for roll in range(1, 101):
        pr[success_level(p, roll)] += 1
    return sum(pr[lv] / 100.0 * gain(card, level, s, lv) for lv in range(3))


def session(rng, m, gid, deck, ctx0, policy="greedy", levels=None):
    cards = m.cards
    levels = levels or {}
    hand = deal(rng, deck, cards)
    ctx = dict(ctx0, lp=0)
    sit = ec.SIT_START[ec.time_zone(ctx["hour"])]
    used_chances = 0
    for turn in range(ec.TURNS):
        while chances(ctx["lp"]) > used_chances:
            used_chances += 1
            ctx["lp"] = min(ec.LP_MAX, ctx["lp"] + ec.SKINSHIP_GAIN)
        avail = []
        for i in hand:
            lvl = levels.get(i, 1)
            rate = success_rate(cards[i], lvl, m.rules, ctx, m.seasons)
            if rate > 0:
                avail.append((i, lvl, rate))
        if not avail:
            sit = shift(sit, 0)
            continue
        if policy == "greedy":
            i, lvl, rate = max(avail, key=lambda a: expected_gain(cards[a[0]], a[1], a[2], suit(cards[a[0]], sit)))
        else:
            i, lvl, rate = rng.choice(avail)
        hand.remove(i)
        s = suit(cards[i], sit)
        lv = success_level(rate // 100, rng.randint(1, 100))
        ctx["lp"] = min(ec.LP_MAX, ctx["lp"] + gain(cards[i], lvl, s, lv))
        sit = shift(sit, cards[i]["type"])
    while chances(ctx["lp"]) > used_chances:
        used_chances += 1
        ctx["lp"] = min(ec.LP_MAX, ctx["lp"] + ec.SKINSHIP_GAIN)
    return ctx["lp"]


def run(m, girl="kby", runs=5000, hour=20, month=10, weekday=2, level=3, policy="greedy", seed=1, deck=None):
    g = ec.GIRL_BY_PREFIX[girl]
    gid = g[3]
    rng = random.Random(seed)
    deck = deck or ec.starter_cards(m.cards, gid)
    ind = ec.indoor(weekday, hour)
    spot = LOC_SPOT["room"][gid] if ind else LOC_SPOT["school"]
    ctx0 = dict(hour=hour, month=month, level=level, indoor=ind, spot=spot)
    lps = [session(rng, m, gid, deck, ctx0, policy) for _ in range(runs)]
    ranks = [0] * 5
    for lp in lps:
        ranks[rank_of(lp)] += 1
    clear = sum(1 for lp in lps if lp >= ec.TARGET) / runs
    return dict(clear=clear, mean=sum(lps) / runs, ranks=[r / runs for r in ranks])


def main(argv):
    m = ec.Model()
    runs = int(argv[argv.index("--runs") + 1]) if "--runs" in argv else 4000
    girl = argv[argv.index("--girl") + 1] if "--girl" in argv else "kby"
    hour = int(argv[argv.index("--hour") + 1]) if "--hour" in argv else 20
    level = int(argv[argv.index("--level") + 1]) if "--level" in argv else 3
    if "--calibrate" in argv:
        keep = ec.GAIN_K
        for k in (150, 200, 250, 300, 350, 400, 500):
            ec.GAIN_K = k
            rows = []
            for g in ("tkn", "kby", "ang"):
                for h in (8, 13, 17, 21):
                    rows.append(run(m, g, runs // 4, h, level=level)["clear"])
            rnd = run(m, girl, runs // 4, hour, level=level, policy="random")["clear"]
            print("GAIN_K %3d: greedy clear %.2f (min %.2f max %.2f)  random %.2f" % (
                k, sum(rows) / len(rows), min(rows), max(rows), rnd))
        ec.GAIN_K = keep
        return
    print("GAIN_K %d, target %d, %d turns, %d runs per row" % (ec.GAIN_K, ec.TARGET, ec.TURNS, runs))
    for g in ("tkn", "kby", "ang"):
        for h in (8, 13, 17, 21):
            for pol in ("greedy", "random"):
                r = run(m, g, runs, h, level=level, policy=pol)
                print("%s %02d h %-6s clear %.2f  mean LP %5.1f  ranks D/C/B/A/S %s" % (
                    g, h, pol, r["clear"], r["mean"], " ".join("%.2f" % x for x in r["ranks"])))


if __name__ == "__main__":
    main(sys.argv[1:])
