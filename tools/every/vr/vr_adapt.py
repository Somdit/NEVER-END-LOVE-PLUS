# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's VR events (premium-event-vr 222_0013/15/16) and TGS (219_0000) as plain New Love Plus+ scenes."""
import collections
import copy
import glob
import json
import math
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import compile as cc
import every_voices as ev
import vr_motions as vm
import numpy as np

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
WORK = local_paths.WORK
SCRIPTS = os.path.join(WORK, "scripts")
OUT = os.path.join(WORK, "nlpp", "dlc", "vr_events")
BCSAR = os.path.join(WORK, "nlpp", "romfs", "Plus", "Sound", "LP2_CTR.bcsar")
NLPP_SRC = os.path.join(WORK, "nlpp", "src")
VARIANTS = ("script", "NLP_01", "NLP_02")
GIRLS = ("tkn", "kby", "ang")
LETTER = {"tkn": "t", "kby": "k", "ang": "a"}
GIRL_NO = {"tkn": 0, "kby": 1, "ang": 2}

EVENTS = {
    "premium-event-vr_222_0013_0": dict(num=510, key="13", slot="u", outfit=4,
                                       title="VR beach (海水浴): buried in the sand"),
    "premium-event-vr_222_0015_0": dict(num=511, key="15", slot="v", outfit=1,
                                       title="VR Valentine's day on the school stairs"),
    "premium-event-vr_222_0016_0": dict(num=512, key="16", slot="h", outfit=None,
                                       title="VR in her room (fashion show, evening, bedside)"),
    "tgs_219_0000_0": dict(num=513, key="tgs", slot="p1", outfit=1,
                           title="TGS: the classroom after school"),
}

RTC_NODE = {"tkn": "?3b070abd", "kby": "?532b6d96", "ang": "?3e407886"}
ENTRY_PRIORITY = 150
ENTRY = {
    "13": dict(conds=[(0x24, 2, 7), (0x24, 3, 8), (0x23, 0, 0x10)], why="July or August, 8-20 h (beach)",
               flags={"tkn": 0x94003cc8, "kby": 0x8b003d2b, "ang": 0x81003cb4}),
    "15": dict(conds=[(0x24, 0, 2), (0x23, 0, 0xf)], why="February, 12-17 h (Valentine's day, after school)",
               flags={"tkn": 0x94003cc9, "kby": 0x8b003d2c, "ang": 0x81003cb5}),
    "16": dict(conds=[(0x23, 0, 0xf), ("level", 2, 2)],
               why="12-17 h, level >= 2 (afternoon until evening at her place; ends with a kiss)",
               flags={"tkn": 0x94003cca, "kby": 0x8b003d2d, "ang": 0x81003cb6}),
    "tgs": dict(conds=[(0x23, 0, 3), (0x24, 1, 8)], why="15-17 h, not in August (after school)",
                flags={"tkn": 0x94003ccb, "kby": 0x8b003d2e, "ang": 0x81003cb7}),
}


def entry_conds(key, girl):
    g = GIRL_NO[girl]
    out = [(0x06, 0, g + 1)]
    for t, op, v in ENTRY[key]["conds"]:
        out.append((0x44 + g if t == "level" else t, op, v))
    return out


def add_tbin_entries(writer, girls=GIRLS, events=None):
    """add the entries of these girls/events to a scene_db_write.TbinWriter."""
    done = []
    for ev_name, cfg in EVENTS.items():
        k = cfg["key"]
        if events and k not in events:
            continue
        for girl in girls:
            key = "%s%03d_0001_0" % (LETTER[girl], cfg["num"])
            flag = ENTRY[k]["flags"][girl]
            si = writer.add_scene(RTC_NODE[girl], key, ENTRY_PRIORITY, flag, entry_conds(k, girl), once=True)
            done.append((girl, k, key, RTC_NODE[girl], flag, si))
    return done


def build_tbin(log=print):
    """05379_TBIN_kby.tbin (Rinko's four entries, as asked) and 05379_TBIN_all.tbin (all twelve), both on the original record."""
    import scene_db
    import scene_db_write as sw
    out = {}
    for tag, girls in (("kby", ["kby"]), ("all", list(GIRLS))):
        w = sw.TbinWriter()
        done = add_tbin_entries(w, girls)
        data = w.build()
        path = os.path.join(OUT, "05379_TBIN_%s.tbin" % tag)
        open(path, "wb").write(data)
        bad = sw.verify_tbin(path, scene_db.TBIN, log)
        if bad:
            raise SystemExit("TBIN verification failed: " + path)
        out[tag] = (path, done)
        log("%s: %d entries, %d bytes" % (path, len(done), len(data)))
    return out


VR_SPOTS = {
    "VR_SPOT_SEA_SIDE_SEA_RESORT_02": "116, 0, 2",
    "VR_SPOT_SCHOOL_STAIRS": "141, 32",
    "VR_SPOT_SCHOOL_CLASSROOM_TGS_TKN": "142, 32, 0",
    "VR_SPOT_SCHOOL_CLASSROOM_TGS_KBY": "142, 32, 0",
    "VR_SPOT_SCHOOL_CLASSROOM_TGS_ANG": "142, 32, 0",
}
ROOM_3D = {"TKN": 483, "KBY": 484, "ANG": 485}

SOUNDS = {
    "SAR_BG_VR_BEACH": "SAR_BG_UMI_00",
    "SAR_BG_VR_SCHOOL_STAIRS": "SAR_BG_KAIDAN",
    "SAR_BG_VR_SCHOOL_HALLWAY_IN": "SAR_BG_SCHOOL_04",
    "SAR_BG_CLASSROOM_AFTERSCHOOL": "SAR_BG_SCHOOL_03",
    "SAR_BG_VR_HER_ROOM_AFTERNOON": None,
    "SAR_BG_VR_HER_ROOM_EVENING": None,
    "SAR_SE_CLASSROOM_DOOR_OPEMCLOSE_NRM": "SAR_SE_EV_SCHOOL_DOOR",
    "SAR_SE_CLASSROOM_DOOR_OPEMCLOSE_HRD": "SAR_SE_EV_SCHOOL_DOOR",
    "SAR_SE_EV_CHIME": "SAR_SE_EV_CHIME",
    "SAR_SE_EV_VR_HOUSEDOOR_2": "SAR_SE_DOOR_HOUSE_2",
    "SAR_SE_EV_VR_CROW": None,
    "SAR_SE_EV_VR_DREAM": None,
}

COSTUME = {1: "cheer", 2: "china", 3: 4, 4: "room", 5: "room_phone"}
OUTFIT_CLOTH = {"cheer": {"tkn": 114, "kby": 195, "ang": 280},
                "china": {"tkn": 112, "kby": 193, "ang": 278}}
OUTFIT_ITEM = {"room": ("fashionRemoveItem", {"kby": 114}), "room_phone": ("fashionAddItem", {"kby": 114})}
COSTUME_FALLBACK = {"room": 2, "room_phone": 2}

VISIBLE_BLEND = 1000
BLEND_DEG_PER_S = 90.0
BLEND_CM_PER_S = 40.0
MAX_BLEND = 2500
UNKNOWN_BLEND = 1500
POSE_BONES = (12, 19, 20, 21, 32, 33, 22, 23, 28, 31, 34, 35, 40, 43, 13, 14, 15, 16, 17, 18)
_POSES = {}


def pose_of(clip, t):
    """world rotations of POSE_BONES and the hips position of a converted VR clip at t (s)."""
    path = os.path.join(vm.OUT, clip + ".mot")
    if not os.path.exists(path):
        return None
    if clip not in _POSES:
        import every_mot
        import mot as motmod
        if "nsk" not in _POSES:
            _POSES["nsk"] = every_mot.NlppSkeleton()
        _POSES[clip] = motmod.parse(open(path, "rb").read())
    import every_mot
    m, nsk = _POSES[clip], _POSES["nsk"]
    R, T = every_mot.mot_pose(m, nsk, min(m.last_frame, int(round(t * 30.0))))
    return {b: R[nsk.index[b]] for b in POSE_BONES}, np.array(T[nsk.index[12]])


def rot_angle(A, B):
    c = (np.trace(A @ B.T) - 1) / 2
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))
MIN_CAMERA_PHASE = 2.5
CAMERA = {"tkn": {"stand": 0, "sit": 10, "low": 10},
          "kby": {"stand": 85, "sit": 95, "low": 95},
          "ang": {"stand": 167, "sit": 177, "low": 177}}

ROOM_VR = {"kby"}
ROOM_VIEW_DEFAULT = {"sit": 452, "bedside": 456}

CAM_MOVE_MS = (900, 2500)
CAM_MOVE_DEFAULT = 1500
CAM_MOVE_MS_PER_DEG = 25.0
CAM_MOVE_MS_PER_CM = 6.0

LOOP_BLEND = 300


def fashion_before_on(lines):
    """Move each @on(g) below the outfit change that EVERY's script puts right after it."""
    out = list(lines)
    skip = ("@camSetType(", "@setBackGround(", "//")
    i = 0
    while i < len(out):
        if not out[i].strip().startswith("@on("):
            i += 1
            continue
        j = i + 1
        while j < len(out) and out[j].strip().startswith(skip):
            j += 1
        if j >= len(out):
            break
        s = out[j].strip()
        end = None
        if s.startswith("@fashion"):
            end = j
            while end + 1 < len(out) and out[end + 1].strip().startswith("@fashion"):
                end += 1
        elif s.startswith("case "):
            ind = out[j][:len(out[j]) - len(out[j].lstrip("\t"))]
            k = j + 1
            while k < len(out) and not (out[k] == ind + "end"):
                t = out[k].strip()
                if not (t.startswith(("when ", "@fashion", "//")) or t == "else"):
                    break
                k += 1
            if k < len(out) and out[k] == ind + "end":
                end = k
        if end is None:
            i += 1
            continue
        on = out.pop(i)
        out.insert(end, on)
        i = end + 1
    return reshow_for_fashion(out)


def reshow_for_fashion(lines):
    """Wrap an outfit change made while she is already shown in @off() ... @on(g)."""
    out = []
    shown = None
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("@on("):
            shown = s
        elif s.startswith("@off("):
            shown = None
        if s.startswith("@fashion") and shown:
            j = i
            while j + 1 < len(lines) and lines[j + 1].strip().startswith("@fashion"):
                j += 1
            if not (j + 1 < len(lines) and lines[j + 1].strip().startswith("@on(")):
                ind = lines[i][:len(lines[i]) - len(lines[i].lstrip("\t"))]
                out.append(ind + "@off()")
                out.extend(lines[i:j + 1])
                out.append(ind + shown)
                i = j + 1
                continue
        out.append(lines[i])
        i += 1
    return out

LABEL_LOOK = "カノジョを見つめる"
LABEL_TURN = "カノジョの方を見る"
LABEL_BODY = "カノジョの体を見る"
LABEL_AWAY = "よそ見をする"
LABEL_NOTHING = "ぼーっとする"
ASK = {"tgs": {"Scene_2_2"}}
AFTER_FINISH = {"13": {"Scene_A_IDLE_2"}}

CONSTS = {"VR_MOTION_BLEND": 1000, "TGS_MOTION_BLEND": 1000, "DEFAULT_GAZE_TIME": 500,
          "WAIT_TIME_OPENING": 1000, "WHITE_FADE": 1, "BLACK_FADE": 0}
VR_FUNC_VALUES = {"getIsVirtualReality": 0, "getGirlFrameinState": 0, "getCountup": 0}
DROP = {"removeAllVrSelection", "setVirtualReality_Start", "setGyromodeViewAngle", "dbgShowMotionStatus",
        "dbgHideMotionStatus", "activeRootMotion", "clearPreload", "preloadSingleMotion", "preloadVoice",
        "preloadSound", "setVirtualRealityRotation", "setVirtualRealityCameraTiltSwipe", "setVrGazeTgtArea",
        "inactiveVrGazeTgt", "activeVrGazeTgt", "showVrGazeTgtTalkicon", "hideVrGazeTgtTalkicon",
        "setGirlJustWarpTo", "setGirlJustDirection", "hideSkirtSpringBone", "showSkirtSpringBone",
        "removeCountup", "startCountup", "removeVrSightExpect", "setGadgetGirlId", "addLocalGadget",
        "readyGadgetSource", "generateGadget", "setGadgetPosition", "setGadgetRotation",
        "playGadgetSingleMotion", "removePartsModel"}
FLAT_CALLS = {"fashionCoordinate"}
FADE_MS = 1000
READ_MS_PER_CHAR = 120


def strip_disp(text):
    return re.sub(r"<disp:[^>]*>", "", text)


def bcsar_names():
    """LP2_CTR.bcsar symbol names -> sound id (0x0100xxxx = sound index, as scripts use them)."""
    d = open(BCSAR, "rb").read(0x40 + 0x40000)
    strg = struct.unpack_from("<I", d, 0x18)[0]
    base = strg + 8
    st_off, pt_off = struct.unpack_from("<I", d, base + 4)[0], struct.unpack_from("<I", d, base + 12)[0]
    st = base + st_off
    n = struct.unpack_from("<I", d, st)[0]
    names = []
    for i in range(n):
        _, _, off, sz = struct.unpack_from("<HHII", d, st + 4 + i * 12)
        names.append(d[st + off:st + off + sz].rstrip(b"\0").decode("ascii", "replace"))
    pt = base + pt_off
    _, cnt = struct.unpack_from("<II", d, pt)
    out = {}
    for i in range(cnt):
        flags, _, _, _, sid, item = struct.unpack_from("<HHIIII", d, pt + 8 + i * 20)
        if flags & 1:
            out[names[sid]] = item
    return out


def variant_sound_ids(ids):
    want = set(ids)
    res = {i: {"script": i} for i in ids}
    hexre = re.compile(r"0x0?1[0-9a-f]{6}")
    for p in sorted(glob.glob(os.path.join(NLPP_SRC, "script", "*.txt"))):
        stem = os.path.basename(p)
        a = open(p, encoding="utf-8").read().splitlines()
        if not any(("%#x" % i) in "\n".join(a) for i in want - {k for k, v in res.items() if len(v) == 3}):
            continue
        for var in VARIANTS[1:]:
            q = os.path.join(NLPP_SRC, var, stem)
            if not os.path.exists(q):
                continue
            b = open(q, encoding="utf-8").read().splitlines()
            if len(a) != len(b):
                continue
            for la, lb in zip(a, b):
                if la == lb or "@sd" not in la:
                    continue
                xa, xb = hexre.findall(la), hexre.findall(lb)
                for u, v in zip(xa, xb):
                    u = int(u, 16)
                    if u in want:
                        res[u].setdefault(var, int(v, 16))
        if all(len(v) == 3 for v in res.values()):
            break
    return res


def voice_seconds():
    out = {}
    for line in open(os.path.join(ev.OUT, "manifest.tsv"), encoding="utf-8").read().splitlines()[1:]:
        r = line.split("\t")
        out[int(r[1], 16)] = float(r[4])
    return out


SEC_RE = re.compile(r"^(Proc|Expect|Selection|FinishMotion|Event|CallSub|Callsub)\[([^\]]+)\]")


def parse_vr(path):
    """-> {name: (kind, tree)}."""
    raw = open(path, encoding="utf-8-sig").read()
    raw = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), raw, flags=re.S)
    lines = raw.splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip().startswith("%%"))
    secs = {}
    cur = None
    for line in lines[start + 1:]:
        s = line.replace("　", " ").strip()
        m = SEC_RE.match(s)
        if m:
            kind = "CallSub" if m.group(1) == "Callsub" else m.group(1)
            cur = (kind, m.group(2).strip(), [])
            continue
        if s.startswith("<<<"):
            if cur:
                secs.setdefault(cur[1], (cur[0], build_tree(cur[2])))
                secs[(cur[0], cur[1])] = (cur[0], build_tree(cur[2]))
            cur = None
            continue
        if cur is None:
            continue
        code, _, com = s.partition("//")
        code = code.strip()
        if code:
            cur[2].append((code, com.strip()))
    return secs


def build_tree(items):
    root = []
    stack = [("root", root, None)]
    for code, com in items:
        w = code.split()[0]
        rest = code[len(w):].strip()
        top = stack[-1]
        if w == "if":
            node = ["if", [(rest, [])], None]
            top[1].append(node)
            stack.append(("if", node[1][0][1], node))
        elif w == "elsif":
            fr = stack.pop()
            fr[2][1].append((rest, []))
            stack.append(("if", fr[2][1][-1][1], fr[2]))
        elif w == "else":
            fr = stack.pop()
            node = fr[2]
            if node[0] == "if":
                node[2] = []
                stack.append(("else", node[2], node))
            else:
                node[3] = []
                stack.append(("else", node[3], node))
        elif w == "case":
            node = ["case", rest, [], None]
            top[1].append(node)
            stack.append(("case", None, node))
        elif w == "when":
            if top[0] == "when":
                stack.pop()
            node = stack[-1][2]
            node[2].append((rest, []))
            stack.append(("when", node[2][-1][1], node))
        elif w == "end":
            fr = stack.pop()
            if fr[0] in ("when", "else") and fr[2][0] == "case" and stack[-1][0] == "case":
                stack.pop()
        else:
            if top[0] == "case":
                continue
            top[1].append(("stmt", code, com))
    return root


CALL_RE = re.compile(r"^([#@])(\w+)\s*(?:\((.*)\))?\s*$")


def split_args(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
            continue
        depth += ch == "("
        depth -= ch == ")"
        cur += ch
    if cur.strip() or out:
        out.append(cur.strip())
    return out


def walk(tree):
    for n in tree:
        if n[0] == "stmt":
            yield n
        elif n[0] == "if":
            for _, b in n[1]:
                yield from walk(b)
            if n[2]:
                yield from walk(n[2])
        else:
            for _, b in n[2]:
                yield from walk(b)
            if n[3]:
                yield from walk(n[3])


class EverySounds:
    """mixin of Adapter: EVERY's sounds (needs self.d['evr'] = every_sounds.symbol_ids())."""

    def evr(self, symbol):
        return ("<<%s>>" % symbol) if symbol in self.d.get("evr", {}) else None

    def evr_label(self, name):
        """EVERY ambience / SE label -> <<EVR_...>> or None."""
        s = self.evr("EVR_" + name)
        if s:
            self.log["EVERY sound " + name] += 1
        return s

    def evr_env_call(self, args, st, ind):
        """@sdEnvCall(label, fade) of an EVERY ambience: True if emitted."""
        s = self.evr_label(args[0])
        if not s:
            return False
        self.emit(ind, "@sdBgmCall(%s%s)" % (s, ", " + args[1] if len(args) > 1 else ""))
        return True

    def evr_env_stop(self, args, ind):
        """@sdEnvStop(fade): @sdBgmStop for EVERY's ambience, and @sdEnvStop only if the event also plays an NLPP ambience (24 bytes per call: the blocks are near the loader's limit) -> True if handled."""
        if not self.d.get("evr"):
            return False
        if "evr_nlpp_env" not in self.__dict__:
            self.evr_nlpp_env = False
            for kind, tree in self.secs.values():
                for n in walk(tree):
                    m = CALL_RE.match(n[1])
                    if m and m.group(2) == "sdEnvCall" and not self.evr("EVR_" + split_args(m.group(3))[0]):
                        self.evr_nlpp_env = True
        if self.evr_nlpp_env:
            self.emit(ind, "@sdEnvStop(%s)" % ", ".join(args))
        self.emit(ind, "@sdBgmStop(%s)" % ", ".join(args))
        return True

    def evr_foley(self, base, st, ind, start, clip=None):
        """the foley track of the clip that starts now (its motion is `base`)."""
        if not self.d.get("evr"):
            return
        queued = bool(st.queued and st.queued[0] == clip and self.lines and "@motion(" not in self.lines[-1])
        if queued and getattr(st, "evr_chain", None) == base:
            st.evr_chain = None
            self.log["foley: queued idle inside its combined track"] += 1
            return
        s, chain = None, None
        if clip and self.girl in ROOM_VR and st.view is not None and ("FinishMotion", clip) in self.secs:
            nxt = self.handler_clip(clip)
            if nxt:
                s = self.evr("EVR_FOLEY_%s__%s" % (base.upper(), nxt.upper()))
                chain = nxt if s else None
        s = s or self.evr("EVR_FOLEY_" + base.upper())
        if s is None and any(e[1] == "VRM_PlaySE" for e in self.d["clips"]["clips"].get(base, {}).get("events", ())):
            self.log["foley track missing for " + base] += 1
        st.evr_chain = chain
        if s is None and getattr(st, "evr_foley", None) is None and st.clip is not None:
            return
        self.emit(ind, "@sdSeCall(%s)    // foley" % (s or self.evr("EVR_NONE")))
        st.evr_foley = s
        if s:
            self.log["foley tracks started"] += 1
            if st.now - start > 300:
                self.log["foley started %.1f s after its clip (queued clip)" % ((st.now - start) / 1000.0)] += 1

    def evr_end(self, st, ind):
        if self.d.get("evr"):
            self.emit(ind, "@sdSeCall(%s)    // foley off" % self.evr("EVR_NONE"))
            self.emit(ind, "@sdBgmStop(1000)")


def evr_symbol_ids():
    """{EVR symbol: sound id} (every_sounds.py plan), the same id in every script variant."""
    try:
        import every_sounds
    except ImportError:
        return {}
    return every_sounds.symbol_ids()


class St:
    """state of one path through the VR state machine."""

    def __init__(self):
        self.now = 0.0
        self.clip = None
        self.proc = None
        self.events = []
        self.ses = []
        self.expects = []
        self.expect_on = False
        self.sel = []
        self.sel_on = False
        self.sel_timeout = None
        self.known = {}
        self.cam = None
        self.anchor = None
        self.black = True
        self.ended = False
        self.visiting = ()
        self.targets = {}
        self.seq = 0
        self.voice_until = 0.0
        self.view = None
        self.queued = None

    def clean(self):
        return (not self.events and not self.ses and self.proc is None and
                (self.clip is None or (not self.clip["lines"] and not self.clip["finish"])))

    def reset_for_label(self):
        self.now = 0.0
        self.clip = None
        self.proc = None
        self.events = []
        self.ses = []
        self.expects = []
        self.expect_on = False
        self.sel = []
        self.sel_on = False
        self.sel_timeout = None
        self.known = {}
        self.cam = None
        self.anchor = None
        self.voice_until = 0.0
        self.queued = None


class Adapter(EverySounds):
    def __init__(self, girl, event, data):
        self.girl, self.event = girl, event
        self.cfg = EVENTS[event]
        self.d = data
        stem = "%s_%s" % (girl, event)
        self.secs = parse_vr(os.path.join(SCRIPTS, stem + ".txt"))
        self.rows = cc.read_csv(os.path.join(SCRIPTS, stem + ".csv"))
        self.rows = [list(r[:2]) + [strip_disp(r[2])] + list(r[3:]) if len(r) > 2 else r for r in self.rows]
        self.row = {r[0]: r for r in self.rows}
        self.vmap = ev.map_for_girl(data["voice_map"], girl)
        self.file = "%s%03d" % (LETTER[girl], self.cfg["num"])
        self.block = "%s_0000_0" % self.file
        self.lines = []
        self.labels = {}
        self.new_rows = {}
        self.used = set()
        self.log = collections.Counter()
        self.menus = []
        self.vars_assigned = set()
        for k, (kind, tree) in self.secs.items():
            for n in walk(tree):
                m = re.match(r"^(\$?\w+)\s*=[^=]", n[1])
                if m:
                    self.vars_assigned.add(m.group(1))

    def emit(self, ind, s):
        self.lines.append("\t" * ind + s)

    def sec(self, name, kind=None):
        if kind and (kind, name) in self.secs:
            return self.secs[(kind, name)][1]
        v = self.secs.get(name)
        return v[1] if v else None

    def var(self, name):
        if name in CONSTS:
            return str(CONSTS[name])
        if name.startswith("VARL_"):
            return name
        if name in self.vars_assigned:
            return "VARL_" + name
        return name

    def expr(self, s):
        s = re.sub(r"#(\w+)\(([^()]*)\)", lambda m: str(VR_FUNC_VALUES.get(m.group(1), m.group(0))), s)
        return re.sub(r"(?<![@#\w])([A-Za-z_]\w*)", lambda m: self.var(m.group(1)), s)

    def evaluate(self, s, st):
        """value of an expression from constants and known locals, or None."""
        try:
            tree = cc.parse_expr(self.expr(s))
        except cc.CompileError:
            return None

        def ev_(e):
            k = e[0]
            if k == "num":
                return e[1]
            if k == "name":
                if e[1] in st.known:
                    return st.known[e[1]]
                raise KeyError
            if k == "neg":
                return -ev_(e[1])
            if k == "not":
                return int(ev_(e[1]) == 0)
            if k == "bin":
                a, b = ev_(e[2]), ev_(e[3])
                return {"+": a + b, "-": a - b, "*": a * b, "/": a // b if b else 0, "==": int(a == b),
                        "!=": int(a != b), "<": int(a < b), ">": int(a > b), "<=": int(a <= b),
                        ">=": int(a >= b), "&": a & b, "|": a | b}[e[1]]
            if k == "log":
                a = ev_(e[2])
                if e[1] == "&&":
                    return int(bool(a) and bool(ev_(e[3])))
                return int(bool(a) or bool(ev_(e[3])))
            raise KeyError
        try:
            return ev_(tree)
        except (KeyError, ZeroDivisionError):
            return None

    def interesting(self, node):
        for n in walk([node]):
            m = CALL_RE.match(n[1])
            if n[1].startswith(("msgTextDisp", "selTextDisp")):
                return True
            if m and m.group(2) not in DROP and m.group(2) != "getRandom":
                return True
        return False

    def menu_kind(self, name):
        """'menu' for a section that asks the player, 'auto' when its expects are all taken automatically, None when it has no interaction."""
        tree = self.sec(name)
        if tree is None:
            return None
        exp = []
        for n in walk(tree):
            m = CALL_RE.match(n[1])
            if not m:
                continue
            if m.group(2) == "startVrSelection":
                return "menu"
            if m.group(2) == "addVrSightExpect":
                a = split_args(m.group(3))
                exp.append((a[0], int(self.evaluate(a[1], St()) or 0)))
        if not exp:
            return None
        opts = [e for e in exp if not self.is_auto(e[0], e[1], name)]
        return "menu" if len(opts) > 1 else "auto"

    def is_auto(self, target, ms, section):
        if "BUTTERFLY" in target:
            return True
        if target == "STRID_VR_STAY_FRAMEIN" and ms <= 1000:
            return section not in ASK.get(self.cfg["key"], ())
        return False

    def run_section(self, name, st, ind, k, kind=None):
        tree = self.sec(name, kind)
        if tree is None:
            self.log["missing section " + name] += 1
            return k(st, ind)
        return self.run(list(tree), st, ind, k, name)

    def run(self, stmts, st, ind, k, where):
        for i, node in enumerate(stmts):
            rest = stmts[i + 1:]
            if node[0] == "stmt":
                m = CALL_RE.match(node[1])
                if m and m.group(2) == "vrCallSub":
                    body = self.sec(split_args(m.group(3))[0], "CallSub") or []
                    return self.run(list(body) + rest, st, ind, k, where)
                self.stmt(node, st, ind, where)
                continue
            if node[0] == "if":
                choice = None
                for cond, body in node[1]:
                    v = self.evaluate(cond, st)
                    if v is None:
                        break
                    if v:
                        choice = body
                        break
                else:
                    choice = node[2] or []
                if choice is not None:
                    return self.run(list(choice) + rest, st, ind, k, where)
                if not self.interesting(node):
                    self.plain(node, st, ind)
                    continue
                for j, (cond, body) in enumerate(node[1]):
                    self.emit(ind, ("if " if j == 0 else "elsif ") + self.expr(cond))
                    self.run(list(body) + rest, copy.deepcopy(st), ind + 1, k, where)
                self.emit(ind, "else")
                self.run(list(node[2] or []) + rest, copy.deepcopy(st), ind + 1, k, where)
                self.emit(ind, "end")
                return
            if node[0] == "case":
                v = self.evaluate(node[1], st)
                if v is not None:
                    chosen = node[3] or []
                    for val, body in node[2]:
                        if self.evaluate(val, st) == v:
                            chosen = body
                            break
                    return self.run(list(chosen) + rest, st, ind, k, where)
                if not self.interesting(node):
                    self.plain(node, st, ind)
                    continue
                if self.flat_case(node):
                    self.emit(ind, "case " + self.expr(node[1]))
                    for val, body in node[2]:
                        self.emit(ind, "when " + self.expr(val))
                        for n in body:
                            self.stmt(n, st, ind + 1, where)
                    self.emit(ind, "else")
                    for n in node[3] or []:
                        self.stmt(n, st, ind + 1, where)
                    self.emit(ind, "end")
                    continue
                self.emit(ind, "case " + self.expr(node[1]))
                for val, body in node[2]:
                    self.emit(ind, "when " + self.expr(val))
                    self.run(list(body) + rest, copy.deepcopy(st), ind + 1, k, where)
                self.emit(ind, "else")
                self.run(list(node[3] or []) + rest, copy.deepcopy(st), ind + 1, k, where)
                self.emit(ind, "end")
                return
        return k(st, ind)

    def flat_case(self, node):
        """a case whose branches are only FLAT_CALLS statements (no timeline, no transfer)."""
        for body in [b for _, b in node[2]] + [node[3] or []]:
            for n in body:
                m = CALL_RE.match(n[1]) if n[0] == "stmt" else None
                if not m or m.group(2) not in FLAT_CALLS:
                    return False
        return True

    def plain(self, node, st, ind):
        """an if/case of plain assignments: emit as it is."""
        out = []

        def body(b, d):
            for n in b:
                if n[0] == "stmt":
                    m = re.match(r"^(\$?\w+)\s*=([^=].*)$", n[1])
                    if m and "#" not in m.group(2) and self.var(m.group(1)).startswith("VARL_"):
                        out.append("\t" * d + "%s = %s" % (self.var(m.group(1)), self.expr(m.group(2).strip())))
                        st.known.pop(self.var(m.group(1)), None)
                    else:
                        self.drop(n[1])
                elif n[0] == "if":
                    for j, (c, b2) in enumerate(n[1]):
                        out.append("\t" * d + ("if " if j == 0 else "elsif ") + self.expr(c))
                        body(b2, d + 1)
                    if n[2] is not None:
                        out.append("\t" * d + "else")
                        body(n[2], d + 1)
                    out.append("\t" * d + "end")
                else:
                    out.append("\t" * d + "case " + self.expr(n[1]))
                    for v, b2 in n[2]:
                        out.append("\t" * d + "when " + self.expr(v))
                        body(b2, d + 1)
                    if n[3] is not None:
                        out.append("\t" * d + "else")
                        body(n[3], d + 1)
                    out.append("\t" * d + "end")
        body([node], ind)
        if any(re.match(r"\s*VARL_\w+ =", l) for l in out):
            self.lines += out

    def drop(self, text):
        m = CALL_RE.match(text)
        self.log["dropped " + (m.group(2) if m else text.split()[0])] += 1

    def stmt(self, node, st, ind, where):
        text, com = node[1], node[2]
        if text.startswith("msgTextDisp"):
            self.say(text.split()[1].strip(), st, ind)
            return
        if text.startswith("selTextDisp"):
            self.log["dropped selTextDispWithTimeout (VR leftover; the VR selection is used)"] += 1
            return
        m = re.match(r"^(\$?\w+)\s*=([^=].*)$", text)
        if m:
            name, e = m.group(1), m.group(2).strip()
            if name in CONSTS:
                return
            if "#" in self.expr(e):
                self.log["dropped VR-only assignment " + name] += 1
                return
            v = self.var(name)
            self.emit(ind, "%s = %s" % (v, self.expr(e)))
            val = self.evaluate(e, st)
            if val is None:
                st.known.pop(v, None)
            else:
                st.known[v] = val
            return
        m = CALL_RE.match(text)
        if not m:
            self.log["unknown statement " + text] += 1
            return
        fn, args = m.group(2), split_args(m.group(3) or "")
        if fn in DROP:
            if fn == "setVrGazeTgtArea" and com:
                st.targets[args[0]] = com
            self.log["dropped " + fn] += 1
            return
        if fn == "playSingleMotion":
            blend = self.evaluate(args[1], st) if len(args) > 1 and args[1] else 0
            self.play(args[0], int(blend or 0), st, ind)
        elif fn == "vrProcScript":
            st.proc = (args[0], st.now + (self.evaluate(args[1], st) or 0 if len(args) > 1 else 0))
            if len(args) > 1 and self.evaluate(args[1], st) is None:
                st.proc = (args[0], st.now + self.fallback_delay(args[1]))
        elif fn == "vrEventScript":
            delay = self.evaluate(args[1], st) if len(args) > 1 else 0
            st.seq += 1
            st.events.append((st.now + (delay or 0), st.seq, args[0]))
        elif fn == "addVrSightExpect":
            st.expects.append((args[0], self.evaluate(args[1], st) or 0, args[2]))
        elif fn == "startVrSightExpect":
            st.expect_on = True
        elif fn == "removeAllVrSightExpect":
            st.expects, st.expect_on = [], False
        elif fn == "addVrSelection":
            st.sel.append((args[0], args[1]))
        elif fn == "startVrSelection":
            st.sel_on = True
        elif fn == "setVrSelectionTimelimit":
            st.sel_timeout = args[1]
        elif fn == "vrEnd":
            self.end_event(st, ind)
        elif fn == "setBackGroundVirtualReality":
            spot = args[0]
            if spot in VR_SPOTS:
                self.emit(ind, "@setBackGround(%s)" % VR_SPOTS[spot])
            else:
                g = re.match(r"VR_SPOT_CENTER_(TKN|KBY|ANG)_ROOM", spot)
                if not g:
                    self.log["unknown VR spot " + spot] += 1
                    return
                self.emit(ind, "@setBackGround(%d)" % ROOM_3D[g.group(1)])
                if self.girl in ROOM_VR:
                    st.view = "bedside" if "BED_SIDE" in spot else "sit"
                    self.camera(ROOM_VIEW_DEFAULT[st.view], st, ind)
                    return
            self.camera(CAMERA[self.girl]["stand"], st, ind)
        elif fn == "setBackGround":
            self.emit(ind, "@setBackGround(%s)" % ", ".join(args))
        elif fn in ("fadein", "fadeout"):
            ms = self.evaluate(args[0], st) if args and args[0] else None
            a = [str(ms)] if ms is not None else []
            if len(args) > 1:
                a.append(str(CONSTS.get(args[1], args[1])))
            self.emit(ind, "@%s(%s)" % (fn, ", ".join(a)))
            self.emit(ind, "@cmdAllWait()")
            st.now += FADE_MS if ms is None else ms
            st.black = fn == "fadeout"
        elif fn == "on":
            self.emit(ind, "@on(%d)" % GIRL_NO[self.girl])
        elif fn == "off":
            self.emit(ind, "@off()")
        elif fn == "sdEnvCall":
            if self.evr_env_call(args, st, ind):
                return
            snd = self.sound(args[0])
            if snd:
                self.emit(ind, "@sdEnvCall(%s%s)" % (snd, ", " + args[1] if len(args) > 1 else ""))
        elif fn == "sdEnvStop":
            if not self.evr_env_stop(args, ind):
                self.emit(ind, "@sdEnvStop(%s)" % ", ".join(args))
        elif fn == "sdSeCall":
            snd = self.evr_label(args[0]) or self.sound(args[0])
            if snd:
                delay = self.evaluate(args[2], st) if len(args) > 2 and args[2] else 0
                if delay:
                    st.ses.append((st.now + delay, snd))
                else:
                    self.emit(ind, "@sdSeCall(%s)" % snd)
        elif fn == "fashionCoordinate":
            self.fashion(args, ind)
        else:
            self.log["unknown command " + fn] += 1

    def fallback_delay(self, s):
        m = re.search(r"\d+", s)
        return int(m.group(0)) if m else 0

    def sound(self, name):
        if name not in SOUNDS:
            self.log["unknown sound " + name] += 1
            return None
        if SOUNDS[name] is None:
            self.log["dropped sound " + name] += 1
            return None
        return "<<%s>>" % SOUNDS[name]

    def fashion(self, args, ind):
        g = GIRL_NO[self.girl]
        t = args[1]
        if t == "COORDINATE_TYPE_COSTUME":
            c = COSTUME.get(int(args[2]))
            if isinstance(c, int):
                self.emit(ind, "@fashionCoordinate(%d, %d)" % (g, c))
            elif OUTFIT_CLOTH.get(c, {}).get(self.girl) is not None:
                self.emit(ind, "@fashionSetCloth(%d, %d)" % (g, OUTFIT_CLOTH[c][self.girl]))
                fn, items = OUTFIT_ITEM.get(c, (None, {}))
                if self.girl in items:
                    self.emit(ind, "@%s(%d, %d)" % (fn, g, items[self.girl]))
            elif c in COSTUME_FALLBACK:
                self.emit(ind, "@fashionCoordinate(%d, %d)" % (g, COSTUME_FALLBACK[c]))
                fn, items = OUTFIT_ITEM.get(c, (None, {}))
                if self.girl in items:
                    self.emit(ind, "@%s(%d, %d)" % (fn, g, items[self.girl]))
            else:
                self.emit(ind, "@fashionCoordinate(%d, 1)" % g)
                self.log["outfit %s not in NLPP terms yet: uniform instead" % c] += 1
        else:
            self.emit(ind, "@fashionCoordinate(%d, %s)" % (g, cc.consts().get(t, t)))

    def camera(self, cam, st, ind):
        if cam == st.cam:
            return
        if st.black:
            if self.lines and self.lines[-1].startswith("\t" * ind + "@camSetType("):
                self.lines.pop()
            self.emit(ind, "@camSetType(%d)" % cam)
        else:
            if self.lines and self.lines[-1].startswith("\t" * ind + "@camMoveType("):
                self.lines.pop()
            self.emit(ind, "@camMoveType(%d, %d)" % (cam, self.move_ms(st.cam, cam)))
            self.log["camera moves on screen"] += 1
        st.cam = cam

    def move_ms(self, a, b):
        """camera move time (ms) from preset a to b: by the view's turn and the eye's travel (room presets), CAM_MOVE_DEFAULT otherwise."""
        pre = {p[1]: p for p in self.d.get("room_presets", ())}
        if a not in pre or b not in pre:
            return CAM_MOVE_DEFAULT
        ea, ta, eb, tb = pre[a][4], pre[a][5], pre[b][4], pre[b][5]
        fa, fb = (ta - ea) / np.linalg.norm(ta - ea), (tb - eb) / np.linalg.norm(tb - eb)
        deg = math.degrees(math.acos(max(-1.0, min(1.0, float(fa @ fb)))))
        ms = CAM_MOVE_MS[0] + CAM_MOVE_MS_PER_DEG * deg + CAM_MOVE_MS_PER_CM * float(np.linalg.norm(eb - ea))
        return int(round(min(CAM_MOVE_MS[1], max(CAM_MOVE_MS[0], ms)) / 100.0) * 100)

    def play(self, clip, blend, st, ind):
        if "_item_" in clip:
            self.log["dropped gadget clip"] += 1
            return
        self.flush_lines(st, ind)
        slot = vm.role_of(self.girl, self.cfg["slot"], clip)[0]
        ent = self.d["slots"]["slots"][slot]
        info = ent["girls"][self.girl]
        base = info["clip"]
        phases = self.d.get("staging", {}).get(base)
        room = (self.girl in ROOM_VR and st.view is not None and phases
                and base in self.d.get("scene_space", ()))
        if room:
            pcam = [self.room_camera(st.view, p, base) for p in phases]
            self.camera(pcam[0], st, ind)
            cams = [(st.now + p[0] * 1000.0, c) for p, c in zip(phases[1:], pcam[1:])
                    if p[1] - p[0] >= MIN_CAMERA_PHASE or p is phases[-1]]
        elif phases:
            self.camera(CAMERA[self.girl][phases[0][2]], st, ind)
            cams = [(st.now + p[0] * 1000.0, CAMERA[self.girl][p[2]]) for p in phases[1:]
                    if p[1] - p[0] >= MIN_CAMERA_PHASE or p is phases[-1]]
        else:
            self.camera(CAMERA[self.girl][info["posture"]], st, ind)
            cams = []
        a = (info["anchor"][0], info["anchor"][1], info["yaw"])
        if phases:
            if not st.black:
                need = self.blend_for(st, base)
                if blend <= 0 or blend < need:
                    blend = max(blend, need)
        elif st.anchor is not None:
            dyaw = abs((a[2] - st.anchor[2] + 180) % 360 - 180)
            if math.hypot(a[0] - st.anchor[0], a[1] - st.anchor[1]) > 0.35 or dyaw > 20:
                blend = 0
        st.anchor = a
        cl = self.d["clips"]["clips"][clip]
        start = st.now
        by_queue = bool(room and st.queued and st.queued[0] == clip and st.now >= st.queued[1] - 1.0)
        if by_queue:
            self.emit(ind, "// %s: started by @nextMotion at the previous clip's end" % clip)
            start = st.queued[1]
        else:
            self.emit(ind, "@motion(%d, %d)    // %s" % (ent["id"], blend, clip))
        self.evr_foley(base, st, ind, start, clip)
        st.queued = None
        chained = False
        if room:
            if cl["loop"] and by_queue:
                pass
            elif cl["loop"]:
                self.emit(ind, "@nextMotion(%d, LOOP_LOCK_TIME, %d)" % (ent["id"], LOOP_BLEND))
            elif ("FinishMotion", clip) in self.secs:
                nxt = self.handler_clip(clip)
                if nxt:
                    nent = self.d["slots"]["slots"][vm.role_of(self.girl, self.cfg["slot"], nxt)[0]]
                    loop = self.d["clips"]["clips"][nxt]["loop"]
                    self.emit(ind, "@nextMotion(%d, %s, %d)    // %s at the end of %s" % (
                        nent["id"], "LOOP_LOCK_TIME" if loop else "0", VISIBLE_BLEND, nxt, clip))
                    st.queued = (nxt, start + cl["length"] * 1000.0)
                    chained = True
        lines = [(start + e[0] * 1000.0, e[2]) for e in cl["events"] if e[1] in ("VRM_GirlTalk", "VRM_PlayerTalk")]
        for e in cl["events"]:
            if e[1] == "VRM_GirlAction":
                self.log["dropped VRM_GirlAction (blush)"] += 1
        st.clip = {"name": clip, "end": start + cl["length"] * 1000.0, "lines": lines,
                   "finish": (not cl["loop"]) and ("FinishMotion", clip) in self.secs, "cams": cams,
                   "chained": chained}

    def handler_clip(self, clip):
        """the first clip a FinishMotion[clip] handler plays (its idle loop), or None."""
        for n in walk(self.sec(clip, "FinishMotion") or []):
            m = CALL_RE.match(n[1])
            if m and m.group(2) == "playSingleMotion":
                return split_args(m.group(3))[0]
        return None

    def wait_clip_end(self, st, ind):
        """wait for the running clip's end: @waitTime for a chained clip (the engine plays the queued idle at its end; @motionWait would wait on that loop), else @motionWait."""
        if st.clip.get("chained"):
            self.wait_until(st.clip["end"], st, ind)
        else:
            self.emit(ind, "@motionWait()")
        st.now = max(st.now, st.clip["end"])

    def room_camera(self, view, phase, clip):
        import room3d
        if "room_presets" not in self.d:
            self.d["room_presets"] = room3d.vr_camera_presets()
        tid, ang = room3d.vr_room_camera(view, phase[4], self.d["room_presets"])
        self.log["room camera %d (%s view)" % (tid, view)] += 1
        if ang > 20:
            self.log["room camera %d: %s at %.1f s is %.0f deg off its axis" % (tid, clip, phase[0], ang)] += 1
        return tid

    def blend_for(self, st, clip):
        """blend (ms) from the running clip's pose at st.now to `clip`'s first frame."""
        if st.clip is None:
            return UNKNOWN_BLEND
        cur = self.d["slots"]["slots"][vm.role_of(self.girl, self.cfg["slot"], st.clip["name"])[0]]
        cur_base = cur["girls"][self.girl]["clip"]
        cl = self.d["clips"]["clips"][st.clip["name"]]
        t = (st.now - (st.clip["end"] - cl["length"] * 1000.0)) / 1000.0
        if cl["loop"]:
            t %= max(cl["length"], 1e-3)
        a = pose_of(cur_base, max(0.0, min(t, cl["length"])))
        b = pose_of(clip, 0.0)
        if a is None or b is None:
            return VISIBLE_BLEND
        ang = max(rot_angle(a[0][k], b[0][k]) for k in a[0])
        dist = float(np.linalg.norm(a[1] - b[1]))
        ms = 1000.0 * max(ang / BLEND_DEG_PER_S, dist / BLEND_CM_PER_S)
        return int(round(min(MAX_BLEND, max(VISIBLE_BLEND, ms)) / 100.0) * 100)

    def say(self, txn, st, ind):
        r = self.row.get(txn)
        if r is None:
            self.log["line missing in table " + txn] += 1
            return
        self.used.add(txn)
        text = r[2].strip() if len(r) > 2 else ""
        voice = r[3].strip() if len(r) > 3 else ""
        vid = self.vmap.get(voice.upper()) if voice else None
        if st.voice_until - st.now > 100:
            self.emit(ind, "@sdWaitVoice()")
            st.now = st.voice_until
        if not text and voice:
            self.emit(ind, "voice>%s" % voice)
            st.voice_until = st.now + self.d["seconds"].get(vid, 0.0) * 1000.0
            return
        self.emit(ind, "msgTextDisp %s" % txn)
        if vid is not None and vid in self.d["seconds"]:
            st.now += self.d["seconds"][vid] * 1000.0
        else:
            st.now += max(1500, len(text) * READ_MS_PER_CHAR)

    def wait_until(self, t, st, ind):
        cams = st.clip.get("cams") if st.clip else None
        while cams and cams[0][0] <= t:
            tc, cam = cams.pop(0)
            if cam == st.cam:
                continue
            if tc - st.now >= 50:
                self.emit(ind, "@waitTime(%d)" % int(round(tc - st.now)))
                self.emit(ind, "@cmdAllWait()")
                st.now = tc
            self.camera(cam, st, ind)
        dt = t - st.now
        if dt >= 50:
            self.emit(ind, "@waitTime(%d)" % int(round(dt)))
            self.emit(ind, "@cmdAllWait()")
            if dt > 10000:
                self.log["waits over 10 s"] += 1
            st.now = t

    def flush_lines(self, st, ind):
        """remaining lines of the running clip (kept even where VR would cut them)."""
        if st.clip:
            for t, txn in st.clip["lines"]:
                self.wait_until(t, st, ind)
                self.say(txn, st, ind)
            st.clip["lines"] = []
            st.clip["finish"] = False

    def next_item(self, st):
        c = []
        if st.clip and st.clip["lines"]:
            c.append((st.clip["lines"][0][0], 0, "line"))
        if st.ses:
            c.append((min(s[0] for s in st.ses), 1, "se"))
        if st.events:
            c.append((min(e[0] for e in st.events), 2, "event"))
        if st.clip and st.clip["finish"] and not st.clip["lines"]:
            c.append((st.clip["end"], 3, "finish"))
        if st.proc:
            c.append((st.proc[1], 4, "proc"))
        return min(c) if c else None

    def resolve(self, st, ind):
        while True:
            if st.ended:
                return
            if st.sel_on or st.expect_on:
                return self.interaction(st, ind)
            it = self.next_item(st)
            if it is None:
                self.log["path without continuation (ends the event)"] += 1
                return self.end_event(st, ind)
            t, _, kind = it
            if kind == "line":
                t, txn = st.clip["lines"].pop(0)
                self.wait_until(t, st, ind)
                self.say(txn, st, ind)
            elif kind == "se":
                st.ses.sort()
                t, snd = st.ses.pop(0)
                self.wait_until(t, st, ind)
                self.emit(ind, "@sdSeCall(%s)" % snd)
            elif kind == "event":
                st.events.sort()
                t, _, target = st.events.pop(0)
                self.wait_until(t, st, ind)
                return self.run_section(target, st, ind, self.resolve, "Event")
            elif kind == "finish":
                self.wait_clip_end(st, ind)
                name = st.clip["name"]
                st.clip["finish"] = False
                return self.run_section(name, st, ind, self.resolve, "FinishMotion")
            else:
                target = st.proc[0]
                self.wait_until(t, st, ind)
                st.proc = None
                return self.transfer(target, st, ind)

    def transfer(self, target, st, ind):
        mk = self.menu_kind(target)
        if mk == "menu":
            self.flush_for_menu(st, ind)
            return self.label(target, st, ind)
        if st.clean() or target in st.visiting:
            if not st.clean():
                self.flush_for_menu(st, ind)
            return self.label(target, st, ind)
        st.visiting = st.visiting + (target,)
        return self.run_section(target, st, ind, self.resolve, "Proc")

    def label(self, target, st, ind):
        if target in self.labels:
            self.emit(ind, "goto " + self.labels[target])
            return
        lab = "L_" + re.sub(r"\W", "_", target)
        self.labels[target] = lab
        self.emit(ind, ":" + lab)
        black = st.black
        st.reset_for_label()
        st.black = black
        st.visiting = (target,)
        return self.run_section(target, st, ind, self.resolve, "Proc")

    def flush_for_menu(self, st, ind):
        self.flush_lines_keep_finish(st, ind)
        for t, snd in sorted(st.ses):
            self.wait_until(t, st, ind)
            self.emit(ind, "@sdSeCall(%s)" % snd)
        st.ses = []
        if st.clip and st.clip["finish"]:
            body = self.sec(st.clip["name"], "FinishMotion") or []
            simple = all(n[0] == "stmt" and not n[1].startswith(("#vrProcScript", "#vrEventScript"))
                         for n in body)
            if simple:
                self.wait_clip_end(st, ind)
                st.clip["finish"] = False
                for n in body:
                    self.stmt(n, st, ind, "finish")
            else:
                self.log["finish handler skipped before a menu"] += 1
                st.clip["finish"] = False
        if st.events:
            self.log["timer events dropped before a menu"] += len(st.events)
            st.events = []
        st.proc = None

    def flush_lines_keep_finish(self, st, ind):
        if st.clip:
            for t, txn in st.clip["lines"]:
                self.wait_until(t, st, ind)
                self.say(txn, st, ind)
            st.clip["lines"] = []

    def option_text(self, target, ms, st):
        if target == "STRID_VR_STAY_FRAMEIN":
            return LABEL_TURN if ms <= 1000 else LABEL_LOOK
        if target in ("STRID_VR_GIRLBODY_UPPER", "STRID_VR_GIRLBODY_LOWER"):
            return LABEL_BODY
        if target == "STRID_VR_STAY_FRAMEOUT":
            return LABEL_AWAY
        if target == "STRID_VR_NOTHING":
            return LABEL_NOTHING
        com = st.targets.get(target, "").split("//")[-1]
        com = re.sub(r"■[^■]*■", "", com)
        word = re.split(r"[\s　（(]", com.strip())[0] if com.strip() else target[-8:]
        if "改め" in word:
            word = word.split("改め")[-1]
        word = word.replace("＆", "と")
        if word == "カノジョ":
            return LABEL_LOOK
        return word + "を見る"

    def option_row(self, text):
        if text not in self.new_rows:
            self.new_rows[text] = "TXN_%s_%03d" % (self.block.upper(), 900 + len(self.new_rows))
        return self.new_rows[text]

    def interaction(self, st, ind):
        where = st.visiting[-1] if st.visiting else "?"
        if st.sel_on:
            opts = list(st.sel)
            pre = self.timeout_lines(st.sel_timeout) if st.sel_timeout else []
            for txn in pre:
                self.say(txn, st, ind)
            for txn, _ in opts:
                self.used.add(txn)
            self.menus.append((where, [self.row.get(t, [t, "", t])[2] for t, _ in opts]))
            self.emit(ind, "selTextDisp " + ", ".join(t for t, _ in opts))
            self.choose([h for _, h in opts], st, ind, "Selection")
            return
        exps = list(st.expects)
        st.expects, st.expect_on = [], False
        autos = [e for e in exps if self.is_auto(e[0], e[1], where)]
        if autos:
            return self.take_auto(min(autos, key=lambda e: e[1])[2], st, ind, where)
        opts, seen = [], {}
        for target, ms, handler in exps:
            text = self.option_text(target, ms, st)
            if text in seen:
                if ms < seen[text][0]:
                    seen[text] = (ms, handler)
                continue
            seen[text] = (ms, handler)
            opts.append(text)
        opts = [(t, seen[t][1]) for t in opts]
        if not opts:
            self.log["expect without options"] += 1
            return self.end_event(st, ind)
        if len(opts) == 1:
            return self.take_auto(opts[0][1], st, ind, where)
        ids = [self.option_row(t) for t, _ in opts]
        self.menus.append((where, [t for t, _ in opts]))
        self.emit(ind, "selTextDisp " + ", ".join(ids))
        self.choose([h for _, h in opts], st, ind, "Expect")

    def choose(self, handlers, st, ind, kind):
        self.emit(ind, "case $select")
        for n, h in enumerate(handlers, 1):
            self.emit(ind, "when %d" % n)
            st2 = copy.deepcopy(st)
            st2.sel, st2.sel_on, st2.sel_timeout = [], False, None
            st2.expects, st2.expect_on = [], False
            self.run_section(h, st2, ind + 1, self.resolve, kind)
        self.emit(ind, "end")
        self.emit(ind, "exit")

    def take_auto(self, handler, st, ind, where):
        if where in AFTER_FINISH.get(self.cfg["key"], ()) and st.clip and st.clip["finish"]:
            name = st.clip["name"]
            st.clip["finish"] = False

            def then(st2, ind2):
                return self.run_section(handler, st2, ind2, self.resolve, "Expect")
            self.flush_lines_keep_finish(st, ind)
            self.emit(ind, "@motionWait()")
            st.now = max(st.now, st.clip["end"])
            return self.run_section(name, st, ind, then, "FinishMotion")
        return self.run_section(handler, st, ind, self.resolve, "Expect")

    def timeout_lines(self, handler):
        """lines of a selection's timeout path (Selection -> Proc stay: msg, back to the choice)."""
        out = []
        tree = self.sec(handler, "Selection") or []
        for n in walk(tree):
            m = CALL_RE.match(n[1])
            if m and m.group(2) == "vrProcScript":
                for n2 in walk(self.sec(split_args(m.group(3))[0], "Proc") or []):
                    if n2[1].startswith("msgTextDisp"):
                        out.append(n2[1].split()[1])
            elif n[1].startswith("msgTextDisp"):
                out.append(n[1].split()[1])
        return out

    def end_event(self, st, ind):
        """the event's end: ambience off, fade out (if not black), @off, exit."""
        self.flush_lines_keep_finish(st, ind)
        st.ended = True
        ends = self.__dict__.setdefault("end_labels", set())
        if not st.black:
            if "L_END_FADE" in ends:
                self.emit(ind, "goto L_END_FADE")
                return
            ends.add("L_END_FADE")
            self.emit(ind, ":L_END_FADE")
            self.emit(ind, "@fadeout()")
            self.emit(ind, "@cmdAllWait()")
        if "L_END" in ends:
            self.emit(ind, "goto L_END")
            return
        ends.add("L_END")
        self.emit(ind, ":L_END")
        self.emit(ind, "@sdEnvStop(1000)")
        self.evr_end(st, ind)
        self.emit(ind, "@off()")
        self.emit(ind, "exit")

    def build(self):
        g = GIRL_NO[self.girl]
        head = ["// %s (%s), EVERY %s_%s, generated by tools/every/vr/vr_adapt.py" % (
            self.cfg["title"], self.girl, self.girl, self.event), "%" + self.block,
            "\t@fadeout(500)", "\t@cmdAllWait()", "\t@sdBgmStop(1000)", "\t@off()"]
        if self.cfg["outfit"] is not None:
            head.append("\t@fashionCoordinate(%d, %d)" % (g, self.cfg["outfit"]))
        st = St()
        self.run_section("Start", st, 1, self.resolve, "Proc")
        body = self.prune(fashion_before_on(self.lines))
        used_vars = sorted(set(re.findall(r"\bVARL_\w+", "\n".join(body))))
        if len(used_vars) > 30:
            raise SystemExit("%s: %d locals (NLPP blocks use at most 30)" % (self.block, len(used_vars)))
        init = ["\t%s = 0" % v for v in used_vars]
        self.n_vars = len(used_vars)
        return "\n".join(head + init + body) + "\n" + self.entry_block()

    def entry_block(self):
        """block <file>_0001_0: what the scene database starts (ENTRY): sets the event's seen flag (so the TBIN node drops it afterwards) and plays the event as an interrupt scene, as NLPP's own calendar events and the event test do."""
        flag = ENTRY[self.cfg["key"]]["flags"][self.girl]
        self.entry_key = "%s_0001_0" % self.file
        return ("\n// TBIN entry (tools/every/vr/vr_adapt.py ENTRY): seen flag, then the event\n"
                "%%%s\n\t@setBitFlag(%#x, 1)\n\t@setInterruptCamera(0)\n\tcall %%%s\n"
                "\t@setInterruptCamera(1)\n\texit\n" % (self.entry_key, flag, self.block))

    def prune(self, lines):
        """drop assignments to locals nothing reads (VR timing, preload flags ...)."""
        while True:
            text = "\n".join(lines)
            reads = collections.Counter()
            for l in lines:
                s = l.strip()
                m = re.match(r"(VARL_\w+) = (.*)$", s)
                for v in re.findall(r"\bVARL_\w+", m.group(2) if m else s):
                    if m and v == m.group(1):
                        continue
                    reads[v] += 1
            dead = {re.match(r"(VARL_\w+) =", l.strip()).group(1) for l in lines
                    if re.match(r"\s*VARL_\w+ =", l) and reads[re.match(r"\s*(VARL_\w+)", l).group(1)] == 0}
            if not dead:
                return lines
            lines = [l for l in lines if not (re.match(r"\s*(VARL_\w+) =", l) and
                                              re.match(r"\s*(VARL_\w+)", l).group(1) in dead)]
            del text

    def csv_rows(self):
        rows = [r for r in self.rows]
        for text, tid in self.new_rows.items():
            rows.append([tid, "", text])
        return rows


class Sim:

    def __init__(self, text, rows, vmap, seconds, motion_sec):
        self.ops, self.labels = self.flatten(text)
        self.row = {r[0]: r for r in rows}
        self.by_voice = {r[3].strip().upper(): r[0] for r in rows if len(r) > 3 and r[3].strip()}
        self.vmap, self.seconds, self.motion_sec = vmap, seconds, motion_sec

    @staticmethod
    def flatten(text):
        ops, labels, stack, n = [], {}, [], [0]

        def new():
            n[0] += 1
            return "#%d" % n[0]

        def place(lab):
            labels[lab] = len(ops)
        for raw in text.splitlines():
            s = raw.split("//")[0].strip() if not raw.strip().startswith("msgTextDisp") else raw.strip()
            if not s or s.startswith("%"):
                continue
            w = s.split()[0]
            rest = s[len(w):].strip()
            if w == "if":
                fr = {"t": "if", "end": new(), "next": new()}
                stack.append(fr)
                ops.append(("jz", rest, fr["next"]))
            elif w == "elsif":
                fr = stack[-1]
                ops.append(("jmp", fr["end"]))
                place(fr["next"])
                fr["next"] = new()
                ops.append(("jz", rest, fr["next"]))
            elif w == "else":
                fr = stack[-1]
                ops.append(("jmp", fr["end"]))
                if fr["next"]:
                    place(fr["next"])
                fr["next"] = None
            elif w == "case":
                fr = {"t": "case", "end": new(), "next": None, "tmp": "$case%d" % len(stack)}
                stack.append(fr)
                ops.append(("set", fr["tmp"], rest))
            elif w == "when":
                fr = stack[-1]
                if fr["next"]:
                    ops.append(("jmp", fr["end"]))
                    place(fr["next"])
                fr["next"] = new()
                ops.append(("jz", "%s == %s" % (fr["tmp"], rest), fr["next"]))
            elif w == "end":
                fr = stack.pop()
                if fr["next"]:
                    place(fr["next"])
                place(fr["end"])
            elif s.startswith(":"):
                place(s[1:])
            elif w == "goto":
                ops.append(("jmp", rest))
            elif w == "exit":
                ops.append(("exit",))
            elif re.match(r"^(VARL_\w+|\$\w+)\s*=", s):
                v, e = s.split("=", 1)
                ops.append(("set", v.strip(), e.strip()))
            else:
                ops.append(("do", s, raw.strip()))
        if stack:
            raise ValueError("unbalanced if/case")
        return ops, labels

    def value(self, e, env, rnd):
        e = re.sub(r"@getRandom\((\d+)\)", lambda m: str(rnd.randrange(int(m.group(1)))), e)
        e = e.replace("&&", " and ").replace("||", " or ")
        e = re.sub(r"!(?!=)", " not ", e)
        e = re.sub(r"(VARL_\w+|\$\w+)", lambda m: "env.get(%r, 0)" % m.group(1), e)
        return int(eval(e, {"env": env}))

    def run(self, rnd, max_steps=20000, trace=None):
        env, pc, t = {}, 0, 0.0
        motion_end = 0.0
        shown, motions, menus = [], [], []
        for _ in range(max_steps):
            if pc >= len(self.ops):
                return dict(ok=False, why="fell off the end", shown=shown, motions=motions, menus=menus, t=t)
            op = self.ops[pc]
            pc += 1
            if op[0] == "exit":
                return dict(ok=True, shown=shown, motions=motions, menus=menus, t=t)
            if op[0] == "jmp":
                pc = self.labels[op[1]]
            elif op[0] == "jz":
                if not self.value(op[1], env, rnd):
                    pc = self.labels[op[2]]
            elif op[0] == "set":
                env[op[1]] = self.value(op[2], env, rnd)
            else:
                s = op[1]
                if trace is not None:
                    trace.append((t, op[2], env.get("$select")))
                if s.startswith("msgTextDisp") or s.startswith("voice>"):
                    tid = s.split()[1] if s.startswith("msgTextDisp") else None
                    voice = s[6:].strip() if tid is None else (self.row.get(tid, ["", "", "", ""]) + [""])[3]
                    if tid:
                        shown.append(tid)
                    elif voice.upper() in self.by_voice:
                        shown.append(self.by_voice[voice.upper()])
                    vid = self.vmap.get(voice.upper()) if voice else None
                    if vid in self.seconds:
                        t += self.seconds[vid] if tid else 0.0
                    elif tid:
                        t += 2.0
                elif s.startswith("selTextDisp"):
                    n = len(s.split(","))
                    menus.append(s)
                    shown.extend(x.strip() for x in s[len("selTextDisp"):].split(","))
                    env["$select"] = rnd.randrange(n) + 1
                    t += 1.5
                elif s.startswith("@motion("):
                    mid = int(re.match(r"@motion\((\d+)", s).group(1))
                    motions.append(mid)
                    motion_end = t + self.motion_sec.get(mid, 0.0)
                elif s.startswith("@motionWait"):
                    t = max(t, motion_end)
                elif s.startswith("@waitTime("):
                    t += int(re.match(r"@waitTime\((\d+)", s).group(1)) / 1000.0
        return dict(ok=False, why="step limit", shown=shown, motions=motions, menus=menus, t=t)


SOB_MAX = 0x4940
SDL_MAX = 0x3fe0


def check_compiled(sbin, dbin, label=""):
    """problems of a compiled bundle pair: block sizes over the loader's buffers, jumps that do not land on an instruction, message / choice indices beyond the block's SDL2, and paths from an entry label that run off the code without exit -> [str]."""
    import nlpscript as ns
    bad = []
    sb, db = ns.Bundle.parse(sbin), ns.Bundle.parse(dbin)
    if len(sb.records) != len(db.records):
        bad.append("%s: %d code blocks, %d text blocks" % (label, len(sb.records), len(db.records)))
    for bi, (kb, blk) in enumerate(sb.records):
        name = "%s %s" % (label, ns.key_name(kb))
        if len(blk) > SOB_MAX:
            bad.append("%s: code block %d bytes > %d (the loader cuts it off)" % (name, len(blk), SOB_MAX))
        sdl_raw = db.records[bi][1] if bi < len(db.records) else b""
        if len(sdl_raw) > SDL_MAX:
            bad.append("%s: text block %d bytes > %d" % (name, len(sdl_raw), SDL_MAX))
        nmsg = len(ns.Sdl2.parse(sdl_raw).msgs) if sdl_raw else 0
        sob = ns.Sob2.parse(blk)
        ins = list(ns.iter_code(sob.code))
        at = {pc: k for k, (pc, op, w) in enumerate(ins)}

        def target(pc, w):
            rel = (w[0] << 16) | w[1]
            return pc + 6 + (rel - (1 << 32) if rel & 0x80000000 else rel)
        for pc, op, w in ins:
            if op in (0x10, 0x11, 0x12) and target(pc, w) not in at:
                bad.append("%s: jump at %#x to %#x, not an instruction" % (name, pc, target(pc, w)))
            elif op == 0x83 and w[0] >= nmsg:
                bad.append("%s: message %d of %d at %#x" % (name, w[0], nmsg, pc))
            elif op == 0x84 and any(m >= nmsg for m in w[1:]):
                bad.append("%s: choice %s of %d messages at %#x" % (name, list(w[1:]), nmsg, pc))
        seen, todo = set(), [off for lid, off in sob.labels]
        while todo:
            pc = todo.pop()
            while pc not in seen:
                if pc not in at:
                    bad.append("%s: a path runs off the code at %#x" % (name, pc))
                    break
                seen.add(pc)
                _, op, w = ins[at[pc]]
                if op == 0x13:
                    break
                if op in (0x10, 0x11, 0x12):
                    if op == 0x10:
                        pc = target(pc, w)
                        continue
                    todo.append(target(pc, w))
                pc += 2 + 2 * len(w)
    return bad


def simulate(ad, text, rows, runs=300, seed=1):
    import random
    rnd = random.Random(seed)
    msec = {}
    for ent in ad.d["slots"]["slots"].values():
        g = ent["girls"].get(ad.girl)
        if g:
            msec[ent["id"]] = g["seconds"]
    sim = Sim(text, rows, ad.vmap, ad.d["seconds"], msec)
    res = collections.Counter()
    seen, times, bad = set(), [], []
    for _ in range(runs):
        r = sim.run(rnd)
        res["ok" if r["ok"] else r["why"]] += 1
        seen.update(r["shown"])
        times.append(r["t"])
        if not r["ok"] and len(bad) < 3:
            bad.append(r)
    times.sort()
    return {"runs": runs, "result": dict(res), "lines_seen": seen,
            "minutes": (times[0] / 60, times[len(times) // 2] / 60, times[-1] / 60), "bad": bad}


def print_trace(ad, text, rows, seed):
    """one simulated run, readable: time, statement, line text / menu options."""
    import random
    msec = {e["id"]: e["girls"][ad.girl]["seconds"] for e in ad.d["slots"]["slots"].values() if ad.girl in e["girls"]}
    sim = Sim(text, rows, ad.vmap, ad.d["seconds"], msec)
    tr = []
    r = sim.run(random.Random(seed), trace=tr)
    row = {x[0]: x for x in rows}
    print("== %s (%s) seed %d: %s, %.1f min" % (ad.block, ad.girl, seed, "ok" if r["ok"] else r["why"], r["t"] / 60))
    for t, s, sel in tr:
        if s.startswith("msgTextDisp"):
            x = row.get(s.split()[1], ["", "", "?"])
            s = "%s  %s: %s" % (s.split()[1][-3:], x[1], x[2].replace("\n", " "))
        elif s.startswith("selTextDisp"):
            s = "MENU " + " / ".join(row.get(i.strip(), ["", "", i])[2].replace("\n", "") for i in s[11:].split(","))
        elif s.startswith("voice>"):
            s = "(voice %s)" % s[6:]
        if s.startswith(("@cmdAllWait",)):
            continue
        print("%7.1f  %s" % (t, s))


def write_csv(path, rows):
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["ＩＤ", "話者", "テキスト", "ボイス", "待ち"])
    for r in rows:
        w.writerow(r)
    open(path, "w", encoding="utf-8", newline="").write(buf.getvalue())


def load_data():
    staging = json.load(open(vm.STAGING, encoding="utf-8")) if os.path.exists(vm.STAGING) else {}
    return {"clips": json.load(open(os.path.join(HERE, "vr_events", "clip_events.json"), encoding="utf-8")),
            "slots": json.load(open(vm.SLOTS, encoding="utf-8")),
            "staging": staging.get("clips", {}),
            "scene_space": set(staging.get("scene_space", ())),
            "voice_map": json.load(open(ev.MAP, encoding="utf-8")),
            "seconds": voice_seconds(),
            "evr": evr_symbol_ids()}


def main(argv):
    girls = [argv[argv.index("--girl") + 1]] if "--girl" in argv else list(GIRLS)
    evs = list(EVENTS)
    if "--event" in argv:
        k = argv[argv.index("--event") + 1]
        evs = [e for e in EVENTS if EVENTS[e]["key"] == k]
    data = load_data()
    names = bcsar_names()
    os.makedirs(os.path.join(OUT, "src"), exist_ok=True)
    report, keys = [], {}
    built = []
    for event in evs:
        for girl in girls:
            ad = Adapter(girl, event, data)
            text = ad.build()
            rows = ad.csv_rows()
            open(os.path.join(OUT, "src", ad.file + ".txt"), "w", encoding="utf-8").write(text)
            write_csv(os.path.join(OUT, "src", ad.file + ".csv"), rows)
            built.append((ad, text, rows))
    if "--trace" in argv:
        import random
        seed = int(argv[argv.index("--trace") + 1])
        for ad, text, rows in built:
            print_trace(ad, text, rows, seed)
        return
    snd_names = sorted({m for _, t, _ in built for m in re.findall(r"<<(\w+)>>", t)})
    names.update(data["evr"])
    sid = {n: names[n] for n in snd_names}
    per_var = variant_sound_ids([i for n, i in sid.items() if n not in data["evr"]])
    per_var.update({i: {v: i for v in VARIANTS} for n, i in sid.items() if n in data["evr"]})
    totals = collections.Counter()
    for ad, text, rows in built:
        for var in VARIANTS:
            src = []
            for line in text.splitlines():
                m = re.search(r"<<(\w+)>>", line)
                if m:
                    vid = per_var[sid[m.group(1)]].get(var)
                    if vid is None:
                        continue
                    line = line.replace(m.group(0), "%#x" % vid)
                src.append(line)
            ctx = cc.Context(ad.vmap)
            ctx.compat = True
            res = cc.compile_text("\n".join(src) + "\n", rows, ctx)
            od = os.path.join(OUT, "romfs", "script", "bin", var)
            os.makedirs(od, exist_ok=True)
            open(os.path.join(od, ad.file + ".sbin2"), "wb").write(res["sbin"])
            open(os.path.join(od, ad.file + ".dbin2"), "wb").write(res["dbin"])
            bad = check_compiled(res["sbin"], res["dbin"], "%s/%s" % (var, ad.file))
            if bad:
                raise SystemExit("bytecode check failed:\n  " + "\n  ".join(bad))
            if var == "script":
                unresolved = ctx.unresolved_voices
                size = (len(res["sbin"]), len(res["dbin"]))
        lines_all = [r[0] for r in ad.rows]
        missing = [t for t in lines_all if t not in ad.used]
        k = ad.cfg["key"]
        keys.setdefault(ad.event, {})[ad.girl] = {
            "event_block": ad.block, "entry_block": ad.entry_key, "tbin_name": RTC_NODE[ad.girl],
            "priority": ENTRY_PRIORITY, "seen_flag": "%#x" % ENTRY[k]["flags"][ad.girl],
            "conditions": ["seen flag not set"] + ["T%#x %s %#x" % (t, {0: "==", 1: "!=", 2: ">=", 3: "<=", 4: ">", 5: "<"}[op], v)
                           for t, op, v in entry_conds(k, ad.girl)],
            "why": ENTRY[k]["why"], "title": ad.cfg["title"]}
        totals["lines"] += len(lines_all)
        totals["used"] += len(lines_all) - len(missing)
        n_voice = sum(1 for r in ad.rows if len(r) > 3 and r[3].strip())
        report.append("%s  %-28s %s: %d/%d lines, %d voiced, %d menus, %d labels, %d locals, %d+%d bytes, "
                      "unresolved voices %d" % (
                          ad.block, ad.event, ad.girl, len(lines_all) - len(missing), len(lines_all), n_voice,
                          len(ad.menus), len(ad.labels), ad.n_vars, size[0], size[1], len(unresolved)))
        sim = simulate(ad, text, rows)
        never = [t for t in lines_all if t in ad.used and t not in sim["lines_seen"]
                 and not t.startswith("TXN_%s_" % ad.block.upper())]
        for t in never:
            report.append("    never shown in a run: %s %s" % (t, ad.row[t][2].replace("\n", " ")[:40]))
        report.append("    simulated %d runs: %s; minutes min/median/max %.1f / %.1f / %.1f; "
                      "emitted lines never shown in a run: %d" % (
                          sim["runs"], sim["result"], sim["minutes"][0], sim["minutes"][1], sim["minutes"][2],
                          len(never)))
        for b in sim["bad"]:
            report.append("    BAD RUN: %s after %d lines, last %s" % (b["why"], len(b["shown"]), b["shown"][-3:]))
        totals["sim_bad"] += sum(v for k, v in sim["result"].items() if k != "ok")
        for t in missing:
            r = ad.row[t]
            report.append("    not reached: %s %s %s" % (t, r[1], r[2].replace("\n", " ")[:40]))
        for where, opts in ad.menus:
            report.append("    menu %-24s %s" % (where, " / ".join(o.replace("\n", "") for o in opts)))
        for k2, v in sorted(ad.log.items()):
            if not k2.startswith("dropped ") or "sound" in k2 or "outfit" in k2:
                report.append("    note: %s x%d" % (k2, v))
        totals.update({"drop:" + k2[8:]: v for k2, v in ad.log.items() if k2.startswith("dropped ")})
    head = ["EVERY VR events -> NLPP (tools/every/vr/vr_adapt.py)",
            "lines reached: %d of %d" % (totals["used"], totals["lines"]),
            "sounds: " + ", ".join("%s=%s" % (n, {v: "%#x" % i for v, i in per_var[sid[n]].items()})
                                   for n in snd_names if n not in data["evr"]),
            "EVERY's sounds (every_sounds.py, same id in all variants): %d used, %s" % (
                sum(n in data["evr"] for n in snd_names),
                ", ".join("%s=%#x" % (n, sid[n]) for n in snd_names if n in data["evr"] and "FOLEY" not in n)),
            "VR-only commands dropped: " + ", ".join("%s %d" % (k[5:], v) for k, v in sorted(totals.items())
                                                     if k.startswith("drop:")), ""]
    head.insert(3, "simulated runs that did not end: %d" % totals["sim_bad"])
    if "--no-tbin" not in argv and girls == list(GIRLS) and evs == list(EVENTS):
        tb = build_tbin(log=lambda *a: report.append("    tbin: " + " ".join(str(x) for x in a)))
        report.append("TBIN records: " + ", ".join(p for p, _ in tb.values()))
    open(os.path.join(OUT, "report.txt"), "w", encoding="utf-8").write("\n".join(head + report) + "\n")
    json.dump(keys, open(os.path.join(OUT, "keys.json"), "w"), indent=1)
    if girls == list(GIRLS) and evs == list(EVENTS):
        json.dump(keys, open(os.path.join(HERE, "vr_events", "entries.json"), "w", encoding="utf-8", newline="\n"),
                  indent=1, ensure_ascii=False)
    print("\n".join(head + [l for l in report if not l.startswith("    ")]))


if __name__ == "__main__":
    main(sys.argv[1:])
