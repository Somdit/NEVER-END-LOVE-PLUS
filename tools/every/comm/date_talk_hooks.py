# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""LovePlus Arcade date talk inside NLPP's dates."""
import re

STEM_NUM = 521
DISPATCH_BLOCK = 0
BI_PICK = 32030
BI_TALK = 32031
BI_DONE = 32032
PICK_BASE = 0x40000

K_BEGIN = 0
K_WAIT = 1
K_MOVE = 2
K_ARRIVE_OUT = 3
K_ARRIVE_PROOM = 4
K_ARRIVE_HROOM = 5
K_EXTEND_SPOT = 6
K_EXTEND_PROOM = 7
K_EXTEND_HROOM = 8
K_BACK_OUT = 9
K_BACK_PROOM = 10
K_BACK_HROOM = 11
K_BYE = 12
K_BYE_HROOM = 13
KIND_NAMES = {K_BEGIN: "begin", K_WAIT: "wait", K_MOVE: "move", K_ARRIVE_OUT: "arrive_out",
              K_ARRIVE_PROOM: "arrive_proom", K_ARRIVE_HROOM: "arrive_hroom", K_EXTEND_SPOT: "extend_spot",
              K_EXTEND_PROOM: "extend_proom", K_EXTEND_HROOM: "extend_hroom", K_BACK_OUT: "back_out",
              K_BACK_PROOM: "back_proom", K_BACK_HROOM: "back_hroom", K_BYE: "bye", K_BYE_HROOM: "bye_hroom"}

GNO = {"t": 0, "k": 1, "a": 2}
EXPECTED = {"dt_begin": 3, "dt_wait": 4, "dt_move": 1, "dt_arrive_out": 1, "dt_arrive_proom": 1,
            "dt_arrive_hroom": 1, "dt_extend_spot": 1, "dt_extend_proom": 1, "dt_extend_hroom": 1,
            "dt_back_out": 2, "dt_back_proom": 1, "dt_back_hroom": 2, "dt_bye": 5, "dt_bye_hroom": 1}
COPIES = 3


class MissingHook(Exception):
    pass


def dispatcher(letter):
    return "%%%s%03d_%04d_0" % (letter, STEM_NUM, DISPATCH_BLOCK)


def gate(kind, letter, args=()):
    return "@func_%d(%s)" % (BI_PICK, ", ".join([str(kind), str(GNO[letter])] + [str(a) for a in args]))


def indent(block, n=1):
    return "".join(("\t" * n + l if l.strip() else l) for l in block.splitlines(True))


def wrap(original, kind, letter, args=(), ind="\t"):
    """original lines (at indentation `ind`) -> if gate: arcade talk, else the original."""
    return ("%sif %s >= %d\n%s\tcall %s\n%selse\n%s%send\n" % (
        ind, gate(kind, letter, args), PICK_BASE, ind, dispatcher(letter), ind, indent(original), ind))


def _sub(pattern, repl, sec, counts, name, flags=re.M):
    sec, n = re.subn(pattern, repl, sec, flags=flags)
    counts[name] += n
    return sec


def _wait(sec, letter, counts):
    """1000: the four lag branches of `case @dateTimeLag(0)` (0 player first, 1 on time, 2 player a little late, 3 player late; 4 joins 3)."""
    m = re.search(r"\tcase @dateTimeLag\(\d\)\n((?:\t(?:when \d|\t.*)\n)+)\tend\n", sec)
    if not m:
        return sec
    labels = dict(re.findall(r"\twhen (\d)\n(?:\t\t.*\n)*?\t\tgoto (L\w+)\n", m.group(0)))
    for lag in (0, 1, 2, 3):
        lab = labels.get(str(lag))
        if not lab:
            continue
        pat = (r"(^:%s\n\t@sdBgmSpot\(\)\n\tcase VARL_0\n(?:\t(?:when \d|\t.*)\n)+\tend\n)"
               r"((?:\t(?!goto ).*\n)+?)(\tgoto L\w+\n)" % lab)
        sec = _sub(pat, lambda mm, lag=lag: mm.group(1) + wrap(mm.group(2), K_WAIT, letter, [lag]) + mm.group(3),
                   sec, counts, "dt_wait")
    return sec


def apply(text, letter):
    """the date program's text -> (text, counts)."""
    import collections
    counts = collections.Counter()
    g = letter
    gno = GNO[letter]
    secs = re.split(r"(?m)^(?=%)", text)
    out = []
    for sec in secs:
        m = re.match(r"%(\w+)", sec)
        name = m.group(1) if m else ""
        bm = re.match(r"[tka]900_(\d{4})_(\d)(?:_(\d{3}))?$", name)
        if not bm:
            out.append(sec)
            continue
        b, sub = bm.group(1), bm.group(3)
        if b in ("1000", "1100", "1200") and sub is None:
            sec = _sub(r"\A(%\S+\n)", lambda mm: mm.group(1) + "\t%s\n" % gate(
                K_BEGIN, g, ["@isReplayEvent()", "@isSkipMode()"]), sec, counts, "dt_begin", flags=0)
            if b == "1000":
                sec = _wait(sec, g, counts)
        elif b == "3000" and sub is None:
            args = ["@getDatePart()", "@dateGetWeather()", "@getSpotIdFromMapId(@dateGetMapIdDestinations())",
                    "@isTodaySpecialDay(1)", "@isTodaySpecialDay(2)",
                    "@getDateTimeParameterMonth() * 100 + @getDateTimeParameterDay()"]
            sec = _sub(r"^(\tcall %%%s025_0500_0\n)" % g, lambda mm: wrap(mm.group(1), K_MOVE, g, args),
                       sec, counts, "dt_move")
        elif b == "3000" and sub == "001":
            sec = _sub(r"^(:L\w+\n)(\tcase @getGirlFeeling5\(%d\)\n)" % gno,
                       lambda mm: mm.group(1) + "\tif %s >= %d\n\t\tcall %s\n\t\texit\n\tend\n" % (
                           gate(K_ARRIVE_OUT, g, ["@getGirlFeeling5(%d)" % gno]), PICK_BASE, dispatcher(g))
                       + mm.group(2), sec, counts, "dt_arrive_out")
        elif b == "6000" and sub is None:
            sec = _sub(r"^(\tif .*\n\t\tcall %%%s107_0610_0\n\telsif .*\n\t\tcall %%%s107_0611_0\n"
                       r"\telse\n\t\tcall %%%s107_0612_0\n\tend\n)" % (g, g, g),
                       lambda mm: wrap(mm.group(1), K_ARRIVE_PROOM, g, ["@dateGetPlayerRoomCounter()"]), sec, counts, "dt_arrive_proom")
        elif b == "7010" and sub is None:
            sec = _sub(r"^(\tif VARL_0 >= 30\n\t\tcall %%%s107_0001_\d\n\telse\n\t\tcall %%%s107_0002_\d\n\tend\n)"
                       % (g, g), lambda mm: wrap(mm.group(1), K_ARRIVE_HROOM, g), sec, counts, "dt_arrive_hroom")
        elif b == "5012" and sub is None:
            sec = _sub(r"^(:L\w+\n)(\tif @getRandom\(2\)\n\t\tcall %%%s011_0300_\d\n)" % g,
                       lambda mm: mm.group(1) + "\tif %s >= %d\n\t\tcall %s\n\t\t@dateAddedSetAskedPerson(1)\n"
                       "\t\t@addPlayerActive(8)\n\t\t@setDatePart(16)\n\t\texit\n\tend\n" % (
                           gate(K_EXTEND_SPOT, g), PICK_BASE, dispatcher(g)) + mm.group(2),
                       sec, counts, "dt_extend_spot")
        elif b == "5030" and sub == "000":
            sec = _sub(r"^((?:\tcall %%%s800_0000_0\n)?)(\tcall %%%s104_1300_0\n)" % (g, g),
                       lambda mm: mm.group(1) + "\tif %s >= %d\n\t\tcall %s\n\t\t@dateAddEvaluationPoint(5, 5)\n"
                       "\t\tVARG_53 = 2\n\t\texit\n\tend\n" % (
                           gate(K_EXTEND_PROOM, g, ["VARL_4", "@getGirlFeeling5(%d)" % gno]), PICK_BASE,
                           dispatcher(g)) + mm.group(2), sec, counts, "dt_extend_proom")
        elif b == "5030" and sub is None:
            for n in ("0020", "0021"):
                sec = _sub(r"^(\tif @getRandom\(2\)\n\t\tcall %%%s011_%s_\d\n\telse\n\t\tcall %%%s095_%s_\d\n\tend\n)"
                           % (g, n, g, n), lambda mm: wrap(mm.group(1), K_BACK_OUT, g), sec, counts, "dt_back_out")
        elif b == "6001" and sub == "000":
            sec = _sub(r"^(\tif @dateGetEvaluationLevel\(\) >= 3\n\t\tcall %%%s107_0900_0\n\telse\n"
                       r"\t\tcall %%%s107_0901_0\n\tend\n)" % (g, g),
                       lambda mm: wrap(mm.group(1), K_BACK_PROOM, g), sec, counts, "dt_back_proom")
        elif b == "7011" and sub is None:
            for pat in (r"^(\tcall %%%s107_0512_0\n\tcall %%%s107_0513_0\n)" % (g, g),
                        r"^(\tcall %%%s107_0501_0\n)" % g):
                sec = _sub(pat, lambda mm: wrap(mm.group(1), K_BACK_HROOM, g), sec, counts, "dt_back_hroom")
        elif b == "7000" and sub is None:
            for n, level in (("0000", 4), ("0010", 3), ("0020", 2), ("0030", 1), ("0040", 0)):
                sec = _sub(r"^(\t\tif VARL_0 == 0\n\t\t\tcall %%%s010_%s_\d\n\t\telse\n\t\t\tcall %%%s094_%s_\d\n\t\tend\n)"
                           % (g, n, g, n),
                           lambda mm, level=level: wrap(mm.group(1), K_BYE, g, [level], ind="\t\t"),
                           sec, counts, "dt_bye")
            sec = _sub(r"^(:L\w+\n)(\tif @dateIsGirlFamilyAtHome\(\) == 1\n)",
                       lambda mm: mm.group(1) + "\tif %s >= %d\n\t\tcall %s\n\t\t@fadeout()\n\t\t@cmdAllWait()\n"
                       "\t\t@setDatePart(26)\n\t\texit\n\tend\n" % (
                           gate(K_EXTEND_HROOM, g, ["@isReplayEvent()"]), PICK_BASE, dispatcher(g))
                       + mm.group(2), sec, counts, "dt_extend_hroom")
        elif b == "7020" and sub is None:
            hook = lambda mm: mm.group(1) + "\tif %s >= %d\n\t\tcall %s\n\tend\n" % (
                gate(K_BYE_HROOM, g, ["@dateGetEvaluationLevel()"]), PICK_BASE, dispatcher(g)) + mm.group(2)
            n0 = counts["dt_bye_hroom"]
            sec = _sub(r"^(\tcall %%%s800_0000_0\n)(\tcall %%%s900_7020_\d_000\n)" % (g, g), hook,
                       sec, counts, "dt_bye_hroom")
            if counts["dt_bye_hroom"] == n0:
                sec = _sub(r"^(\t@waitTime\(700\)\n\t@cmdAllWait\(\)\n)(\tVARL_0 = 0\n\tVARL_1 = 0\n)", hook,
                           sec, counts, "dt_bye_hroom")
        out.append(sec)
    return "".join(out), counts


def check(counts, where):
    """every hook in each of the three copies -> MissingHook."""
    bad = ["%s %d (expected %d)" % (k, counts[k], v * COPIES) for k, v in EXPECTED.items() if counts[k] != v * COPIES]
    if bad:
        raise MissingHook("date talk hooks in %s: %s" % (where, ", ".join(bad)))
