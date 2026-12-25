# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Editor project (JSON) -> NLPP script source (.txt) + line table (.csv) per girl, the dispatcher block, and the scene-database (TBIN) entries that start it."""
import copy
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import catalog
import addons

GIRLS = catalog.GIRLS
VARIANTS = ("script", "NLP_01", "NLP_02")
RTC_NODE = {"tkn": "?3b070abd", "kby": "?532b6d96", "ang": "?3e407886"}

BANDS = {
    "fine": [(0, "5-7"), (1, "8-11"), (2, "12-14"), (3, "15-17"), (4, "18-20"), (5, "21-4")],
    "coarse": [(0, "5-7"), (0x10, "8-20"), (5, "21-4")],
}


def _range(a, b):
    return list(range(a, b + 1))


FLAG_POOL = (_range(0x94003cb0, 0x94003cc4) + [0x94003cc6] + _range(0x81003c9e, 0x81003cb3)
             + _range(0x8b003d17, 0x8b003d1c))
GATE_FLAGS = FLAG_POOL[:6]

DEFAULT_SETTINGS = {
    "stems": {"tkn": "t600", "kby": "k600", "ang": "a600"},
    "bands": "fine",
    "priority": 140,
    "trigger_standby": True,
    "tbin_budget": 1024,
    "auto_next": True,
}

SOB_MAX = 0x4940
SDL_MAX = 0x3fe0
SPLIT_HEADROOM = (1024, 512)
PART_BASE = 5000
PART_MAX = 20
PROBE_BASE = 8999
RESHOW_FADE_MS = 300
SEEN_TOKEN = "$SEEN_FLAG"
LINE_SOURCES = {}
DOTS_TEXT = "\n".join(["　" * 7 + "・"] * 3)
INTRO_MS = 8000
INTRO_BACK_MS = 1333
STOCK_STEMS = dict(DEFAULT_SETTINGS["stems"])


def intro_cameras(st, girl):
    """an intro step's start and end cameras: its own, else her slot's FASHION_START and NORMAL_MID (a guest heroine's are the cameras of the slot she is shown in)."""
    cam = GIRLS[girl]["cam"]
    return (st.get("start") or "CAMERA_TYPE_%s_FASHION_START" % cam,
            st.get("camera") or "CAMERA_TYPE_%s_NORMAL_MID" % cam)


def _addons_changed():
    LINE_SOURCES.clear()
    LINE_SOURCES.update(addons.merged("LINE_SOURCES"))
    st = dict(STOCK_STEMS)
    st.update({g: d["stem"] for g, d in GIRLS.items() if d.get("stem")})
    DEFAULT_SETTINGS["stems"] = st


addons.on_change(_addons_changed)

COND_KINDS = ("month", "day", "date", "hour", "level", "flag", "seen", "random", "weekday")
OPS = ("==", "!=", ">=", "<=", ">", "<")


class GenError(Exception):
    pass


def new_project(name):
    return {"format": "nlpp-editor-project", "version": 1, "name": name,
            "settings": copy.deepcopy(DEFAULT_SETTINGS), "flags": [], "scenes": []}


def settings(project):
    s = copy.deepcopy(DEFAULT_SETTINGS)
    s.update(project.get("settings") or {})
    st = dict(DEFAULT_SETTINGS["stems"])
    st.update((project.get("settings") or {}).get("stems") or {})
    s["stems"] = st
    return s


def walk_steps(steps):
    """every step, depth first (choice options and condition branches included)."""
    for st in steps or ():
        yield st
        t = st.get("type")
        if t == "choice":
            for o in st.get("options", ()):
                yield from walk_steps(o.get("steps"))
        elif t == "cond":
            yield from walk_steps(st.get("then"))
            yield from walk_steps(st.get("else"))


def used_flags(project):
    out = set()
    for f in project.get("flags", ()):
        if f.get("id"):
            out.add(int(str(f["id"]), 0))
    for sc in project.get("scenes", ()):
        if sc.get("seen_flag"):
            out.add(int(str(sc["seen_flag"]), 0))
    return out


def alloc_flag(project):
    used = used_flags(project) | set(GATE_FLAGS)
    for f in FLAG_POOL:
        if f not in used:
            return f
    raise GenError("no free script flag left (%d in the pool)" % len(FLAG_POOL))


def normalize(project):
    """fill ids, block numbers and seen flags (stable once assigned)."""
    project.setdefault("settings", {})
    project.setdefault("flags", [])
    project.setdefault("scenes", [])
    for g in GIRLS:
        blocks = {sc.get("block") for sc in project["scenes"] if sc.get("girl") == g and sc.get("block")}
        nxt = 1
        for sc in project["scenes"]:
            if sc.get("girl") != g or sc.get("block"):
                continue
            while nxt in blocks:
                nxt += 1
            sc["block"] = nxt
            blocks.add(nxt)
    for sc in project["scenes"]:
        tr = sc.setdefault("trigger", {"kind": "standby", "once": True, "conds": [], "order": 0})
        if tr.get("once") and not sc.get("seen_flag"):
            sc["seen_flag"] = "%#x" % alloc_flag(project)
    for f in project["flags"]:
        if not f.get("id"):
            f["id"] = "%#x" % alloc_flag(project)
    return project


def scene_key(project, sc, label=None):
    stem = settings(project)["stems"][sc["girl"]]
    k = "%s_%04d_0" % (stem, int(sc["block"]))
    if label is not None:
        k += "_%03d" % label
    return k


def flag_id(project, name_or_id):
    s = str(name_or_id).strip()
    for f in project.get("flags", ()):
        if f.get("name") == s:
            return int(str(f["id"]), 0)
    try:
        return int(s, 0)
    except ValueError:
        raise GenError("unknown flag %r (define it in the project's flag list)" % s)


def find_scene(project, sid):
    for sc in project.get("scenes", ()):
        if sc.get("id") == sid:
            return sc
    return None


def cond_expr(project, girl, c):
    k = c.get("kind")
    op = c.get("op", "==")
    if op not in OPS:
        raise GenError("bad operator %r" % op)
    v = c.get("value", 0)
    if k == "month":
        return "@getDateTimeParameterMonth() %s %d" % (op, int(v))
    if k == "day":
        return "@getDateTimeParameterDay() %s %d" % (op, int(v))
    if k == "date":
        m, d = [int(x) for x in str(v).replace("/", "-").split("-")[:2]]
        if op not in ("==", "!="):
            raise GenError("date conditions support == and != only")
        e = "(@getDateTimeParameterMonth() == %d && @getDateTimeParameterDay() == %d)" % (m, d)
        return e if op == "==" else "(%s) == 0" % e
    if k == "hour":
        return "@getHour() %s %d" % (op, int(v))
    if k == "level":
        g = GIRLS[c.get("girl") or girl]["no"]
        return "@getGirlFeeling5(%d) %s %d" % (g, op, int(v))
    if k == "flag":
        state = 1 if str(v) in ("1", "set", "true", "True") else 0
        return "@getBitFlag(%#x) == %d" % (flag_id(project, c.get("flag")), state)
    if k == "seen":
        sc = find_scene(project, c.get("scene"))
        if not sc or not sc.get("seen_flag"):
            raise GenError("seen condition: scene %r has no seen flag (make it one-time)" % c.get("scene"))
        state = 1 if str(v) in ("1", "set", "true", "True") else 0
        return "@getBitFlag(%s) == %d" % (sc["seen_flag"], state)
    if k == "random":
        return "@getRandom(100) < %d" % int(v)
    if k == "weekday":
        return "@getDateTimeParameterWeek() %s %d" % (op, int(v))
    if k == "raw":
        return str(v)
    raise GenError("unknown condition kind %r" % k)


def conds_expr(project, girl, conds):
    parts = [cond_expr(project, girl, c) for c in conds or ()]
    if not parts:
        return "1 == 1"
    return " && ".join(("(%s)" % p if "||" in p else p) for p in parts)


_MOVABLE = ("bg", "comment")
HEAD_KINDS = [("fade_out", "淡出"), ("off", "隐藏模型"), ("bg", "背景"), ("camera", "镜头"),
              ("on", "显示模型"), ("motion", "动作"), ("fade_in", "淡入")]


def _merge(states):
    """state after branches: a value all branches agree on, else None (unknown)."""
    out = dict(states[0])
    for k in out:
        if any(s[k] != out[k] for s in states[1:]):
            out[k] = None
    return out


class Prep:
    """Rewrites a copy of one scene's steps for what NLPP does in game and records rule hits for the 检查 panel."""

    def __init__(self, project, sc):
        self.p, self.sc = project, sc
        self.girl = sc["girl"]
        self.speaker = GIRLS[self.girl]["speaker"]
        self.auto_next = settings(project).get("auto_next", True)
        self.items = []
        self.info = {}

    def item(self, level, rule, msg, st=None, fix=None):
        self.items.append({"level": level, "rule": rule, "msg": msg, "scene": self.sc.get("id"),
                           "scene_name": self.sc.get("name", ""), "girl": self.girl,
                           "step": (st or {}).get("id"), "fix": fix})

    def note(self, st, **kw):
        if st.get("id"):
            self.info.setdefault(st["id"], {}).update(kw)

    def run(self):
        standby = (self.sc.get("trigger") or {}).get("kind") == "standby"
        state = {"vis": True if standby else None, "faded": False if standby else None,
                 "idle": None, "face": None}
        steps = self.steps(copy.deepcopy(self.sc.get("steps") or []), state)
        if standby:
            self.check_head(steps)
            if self.sc.get("frame") is False:
                self.item("info", "frame", "待机触发的场景：分派器在 call 前后加 @setInterruptCamera(0)/(1)（场景本身未勾选包裹）")
        return steps

    def steps(self, steps, state):
        out = []
        for i, st in enumerate(steps):
            if st.get("disabled"):
                out.append(st)
                continue
            t = st.get("type")
            if t == "outfit":
                self.outfit(st, out, state, steps[i + 1:])
                continue
            out.append(st)
            if state.get("bare") and (t in ("line", "choice", "intro") or (t == "fade" and st.get("dir") == "in")):
                self.item("warn", "model", "显示女主角之后、画面亮起或台词之前没有动作：游戏里这段时间她的姿势未验证"
                          "（NLPP 的脚本都在 @on 后紧接一个动作）。把动作移到「显示女主角」后面", state["bare"])
                state["bare"] = None
            if t == "model":
                state["vis"] = st.get("action") != "off"
                state["bare"] = st if st.get("action") != "off" else None
            elif t == "fade":
                state["faded"] = st.get("dir") != "in"
            elif t == "motion":
                state["bare"] = None
                self.motion(st, steps[i + 1:], state)
            elif t == "face":
                state["face"] = st.get("face")
            elif t == "dots":
                if state["vis"] is not False:
                    st["_reshow"] = {"idle": state["idle"], "face": state["face"]}
                if st.get("restore", True):
                    state["faded"] = False
                else:
                    state["vis"] = False
            elif t == "intro":
                if state["faded"] is False:
                    st["_fade_out"] = True
                if state["vis"] is False:
                    self.item("warn", "model", "登场镜头时她是隐藏的（之前没有「显示女主角」）：白底上看不到她", st)
                state["faded"] = False
            elif t == "line":
                if state["vis"] is False and state["faded"] is False and (st.get("speaker") or "") == self.speaker:
                    self.item("warn", "model", "她的台词出现时模型是隐藏的（@off 之后没有 @on）：画面上看不到她", st)
            elif t == "choice":
                ends = []
                for o in st.get("options") or ():
                    s2 = dict(state)
                    o["steps"] = self.steps(o.get("steps") or [], s2)
                    ends.append(s2)
                if ends:
                    state.update(_merge(ends))
            elif t == "cond":
                s1, s2 = dict(state), dict(state)
                st["then"] = self.steps(st.get("then") or [], s1)
                st["else"] = self.steps(st.get("else") or [], s2)
                state.update(_merge([s1, s2]))
            elif t == "call":
                state.update(vis=None, faded=None, idle=None, face=None)
            elif t == "raw":
                code = st.get("code") or ""
                if re.search(r"^\s*:|\bgoto\b", code, re.M):
                    state.update(vis=None, faded=None, idle=None, face=None)
                    continue
                if "@off(" in code:
                    state["vis"] = False
                if "@on(" in code:
                    state["vis"] = True
                if "@fadeout(" in code:
                    state["faded"] = True
                if "@fadein(" in code:
                    state["faded"] = False
                if "@motion(" in code:
                    state["idle"] = None
        return out

    @staticmethod
    def _passive(s):
        """steps that may stand between an outfit change and the @on that applies it."""
        t = s.get("type")
        if s.get("disabled") or t in _MOVABLE or t == "outfit" or (t == "camera" and s.get("mode") != "move"):
            return True
        return t == "raw" and all(x.strip().startswith(("@fashion", "//")) for x in (s.get("code") or "").splitlines()
                                  if x.strip())

    def outfit(self, st, out, state, rest=()):
        what = st.get("item") if st.get("mode") == "cloth" else (st.get("coordinate") or "").replace("COORDINATE_TYPE_", "")
        nxt = next((s for s in rest if not self._passive(s)), None)
        if nxt is not None and nxt.get("type") == "model" and nxt.get("action") != "off":
            self.note(st, outfit="before_on")
            out.append(st)
            return
        if state["vis"] is False:
            self.note(st, outfit="hidden")
            out.append(st)
            return
        if state["vis"] is None:
            self.note(st, outfit="unknown")
            self.item("warn", "outfit", "服装 %s：这里不知道她是否已显示（在调用之后 / 仅调用的场景）。NLPP 只在 @on 读入模型时换装，"
                      "显示中的换装无效——请在它前面加「隐藏」、后面加「显示」" % what, st)
            out.append(st)
            return
        j = len(out) - 1
        while j >= 0 and (out[j].get("disabled") or out[j].get("type") in _MOVABLE or
                          (out[j].get("type") == "camera" and out[j].get("mode") != "move")):
            j -= 1
        if j >= 0 and out[j].get("type") == "model" and out[j].get("action") != "off":
            out.insert(j, st)
            self.note(st, outfit="before_on", moved=True)
            self.item("info", "outfit", "服装 %s 在「显示」之后：生成时移到 @on 之前（NLPP 在 @on 时穿衣）" % what, st)
            return
        st["_reshow"] = {"fade": state["faded"] is not True, "idle": state["idle"], "face": state["face"]}
        self.note(st, outfit="reshow", fade=st["_reshow"]["fade"])
        self.item("info", "outfit", "服装 %s 在她显示时更换：生成 %s@off → 换装 → @on%s（预览同样）" % (
            what, "淡出 → " if st["_reshow"]["fade"] else "", " → 淡入" if st["_reshow"]["fade"] else ""), st)
        out.append(st)

    def waits_ahead(self, rest):
        """does the player wait (text box / choice) before the next motion starts?."""
        for s in rest:
            if s.get("disabled"):
                continue
            t = s.get("type")
            if t == "motion":
                return False
            if t in ("line", "choice") or (t == "voice" and s.get("wait")) or \
                    (t == "wait" and int(s.get("ms") or 0) >= 1500):
                return True
            if t == "cond":
                return self.waits_ahead(s.get("then") or []) or self.waits_ahead(s.get("else") or [])
            if t in ("call", "raw"):
                return False
        return False

    def motion(self, st, rest, state):
        name = str(st.get("motion") or "")
        loops = catalog.motion_loops(name, self.girl)
        nxt = st.get("next")
        if loops:
            state["idle"] = name
            return
        if nxt:
            if catalog.motion_loops(nxt, self.girl) is False:
                self.item("warn", "motion", "动作 %s 的后续 %s 不是循环动作：它结束后仍会回到待机动作" % (name, nxt), st)
                self.note(st, fallback=True)
                state["idle"] = None
            else:
                state["idle"] = nxt
            return
        if loops is None:
            state["idle"] = None
            return
        state["idle"] = None
        if not self.waits_ahead(rest):
            return
        sug = catalog.suggest_next(name, self.girl)
        if st.get("no_next"):
            self.note(st, fallback=True)
            return
        if self.auto_next and sug:
            st["_auto_next"] = sug
            state["idle"] = sug
            self.note(st, auto_next=sug)
            self.item("info", "motion", "动作 %s 不循环、之后要等玩家：自动补 @nextMotion(%s)（NLPP 的常用搭配）" % (name, sug),
                      st, fix={"kind": "set_next", "next": sug})
        else:
            self.note(st, fallback=True)
            self.item("warn", "motion", "动作 %s 不循环、之后没有循环动作：玩家看台词时她会跳回待机姿势。建议后续：%s" % (name, sug),
                      st, fix={"kind": "set_next", "next": sug} if sug else None)

    def check_head(self, steps):
        seen = set()
        for st in steps:
            if st.get("disabled"):
                continue
            t = st.get("type")
            if t in ("line", "choice", "voice", "call", "dots"):
                break
            if t == "fade":
                seen.add("fade_in" if st.get("dir") == "in" else "fade_out")
            elif t == "intro":
                seen.update(("fade_out", "camera", "fade_in") if st.get("_fade_out") else ("camera", "fade_in"))
            elif t == "model":
                seen.add("off" if st.get("action") == "off" else "on")
            elif t in ("bg", "camera", "motion"):
                if "fade_out" not in seen and t in ("bg", "camera"):
                    seen.add("cut_" + t)
                seen.add(t)
        miss = [label for k, label in HEAD_KINDS if k not in seen]
        if miss:
            self.item("warn", "head", "待机检查启动的场景开头缺少：%s（第一句台词之前；参考 vr_adapt：淡出、隐藏、背景、镜头、服装、显示、动作、表情、淡入）"
                      % "、".join(miss), None, fix={"kind": "insert_head"})
        elif "fade_out" in seen and "fade_in" not in seen:
            self.item("warn", "head", "第一句台词时画面还是黑的（淡出之后没有淡入）")
        for t in ("bg", "camera"):
            if "cut_" + t in seen:
                self.item("warn", "head", "开场在淡出之前就切换了%s：玩家会看到画面跳变" % ("背景" if t == "bg" else "镜头"))


class SceneGen:
    """one scene block -> source lines + CSV rows."""

    def __init__(self, project, sc, variant, notes, key=None, main=True):
        self.p, self.sc, self.variant, self.notes = project, sc, variant, notes
        self.girl = sc["girl"]
        self.gno = GIRLS[self.girl]["no"]
        self.block = key or scene_key(project, sc)
        self.main = main
        self.framed = sc.get("frame", True)
        self.rows = []
        self.lines = []
        self.motion_ids = {m["name"]: m["id"] for m in catalog.motions()}
        self.face_ids = {f["name"]: f["id"] for f in catalog.faces()}
        self.cams = {c["name"]: c["id"] for c in catalog.cameras()}
        self.snd = catalog.sound_by_name()

    def tid(self):
        t = "TXN_%s_%03d" % (self.block.upper(), len(self.rows))
        return t

    def row(self, speaker, text, voice=None, more=()):
        t = self.tid()
        r = [t, speaker or "", (text or "").replace("\r\n", "\n")]
        for v in ([voice] if voice else []) + list(more or ()):
            vid = self.voice_id(v)
            if vid is not None:
                r += ["NLPV_%d" % vid, str(int(v.get("wait") or 0))]
        self.rows.append(r)
        return t

    def wrap(self):
        """(lines before, lines after) the scene's steps for a girl shown in another's model slot (GIRLS[girl]['wrap']: module, function(scene block) -> (head, tail))."""
        w = GIRLS[self.girl].get("wrap")
        if not w:
            return [], []
        import importlib
        return getattr(importlib.import_module(w[0]), w[1])(int(self.sc["block"]))

    def ref_row(self, ref):
        """a line whose text lives outside the project (LINE_SOURCES)."""
        src = (ref or {}).get("source")
        if src not in LINE_SOURCES:
            raise GenError("unknown line source %r" % src)
        import importlib
        mod, fn = LINE_SOURCES[src]
        try:
            rest = getattr(importlib.import_module(mod), fn)(ref)
        except (KeyError, IndexError, FileNotFoundError) as e:
            raise GenError("line %r: %s" % (ref, e))
        t = self.tid()
        self.rows.append([t] + list(rest))
        return t

    def voice_id(self, v):
        """voice object -> script voice id, None for no voice."""
        if not v or v.get("kind") not in ("nlpp", "ex", "syn"):
            return None
        if v.get("kind") == "syn":
            if self.p.get("_drop_synthetic"):
                note = "synthetic voice %s left out (the line plays without voice)" % v.get("name")
                if note not in self.notes:
                    self.notes.append(note)
                return None
            import synthetic
            try:
                return synthetic.voice_id(v.get("name"))
            except (KeyError, FileNotFoundError) as e:
                raise GenError(str(e))
        return int(v.get("clip") if v.get("kind") == "nlpp" else v.get("id"))

    def emit(self, depth, s):
        self.lines.append("\t" * depth + s)

    def sound(self, name):
        s = self.snd.get(name)
        if s is None:
            try:
                sid = int(str(name), 0)
            except ValueError:
                raise GenError("unknown sound %r" % name)
        else:
            sid = s["id"]
        return "%#x" % catalog.sound_id_for(sid, self.variant)

    def cam_id(self, cam):
        cid = self.cams.get(cam)
        if cid is None:
            try:
                cid = int(str(cam), 0)
            except ValueError:
                raise GenError("unknown camera %r" % cam)
        return cid

    def motion(self, name):
        if name in catalog.GUEST_MOTION_WORDS:
            return "$" + catalog.GUEST_MOTION_WORDS[name]
        if name in self.motion_ids:
            return name
        try:
            return str(int(str(name), 0))
        except ValueError:
            raise GenError("unknown motion %r" % name)

    def face(self, f):
        if f in self.face_ids:
            return f
        try:
            return str(int(str(f), 0))
        except ValueError:
            raise GenError("unknown face %r" % f)

    def steps(self, steps, d):
        for st in steps or ():
            self.step(st, d)

    def step(self, st, d):
        t = st.get("type")
        if st.get("disabled"):
            return
        if t == "line":
            if st.get("ref"):
                tid = self.ref_row(st["ref"])
            else:
                tid = self.row(st.get("speaker"), st.get("text"), st.get("voice"), st.get("more_voices"))
            if st.get("lips") is False:
                self.emit(d, "@setLipSync(1)")
            self.emit(d, "msgTextDisp %s" % tid)
            if st.get("lips") is False:
                self.emit(d, "@setLipSync(0)")
        elif t == "motion":
            m = self.motion(st.get("motion"))
            blend = st.get("blend")
            self.emit(d, "@motion(%s%s)" % (m, "" if blend in (None, "") else ", %d" % int(blend)))
            if st.get("next") and st.get("next_lock") is False:
                self.emit(d, "@nextMotion(%s)" % self.motion(st["next"]))
            elif st.get("next"):
                self.emit(d, "@nextMotion(%s, LOOP_LOCK_TIME)" % self.motion(st["next"]))
            elif st.get("_auto_next"):
                self.emit(d, "@nextMotion(%s, LOOP_LOCK_TIME)    // auto: NLPP's usual idle after %s" % (
                    self.motion(st["_auto_next"]), st.get("motion")))
            if st.get("wait"):
                self.emit(d, "@cmdAllWait()")
        elif t == "face":
            self.emit(d, "@setFace(%s)" % self.face(st.get("face")))
            if st.get("next"):
                self.emit(d, "@setNextFace(%s)" % self.face(st.get("face")))
        elif t == "_part":
            self.emit(d, "call %%%s    // continued in a part block (block size limit)" % st["key"])
        elif t == "camera":
            cam = st.get("camera")
            cid = self.cam_id(cam)
            if st.get("mode") == "move":
                ms = st.get("ms")
                self.emit(d, "@camMoveType(%d%s)    // %s" % (cid, "" if ms in (None, "") else ", %d" % int(ms), cam))
            else:
                self.emit(d, "@camSetType(%d)    // %s" % (cid, cam))
            if st.get("wait"):
                self.emit(d, "@cmdAllWait()")
        elif t == "dots":
            rs = st.get("_reshow")
            if rs:
                self.emit(d, "@off()")
            self.emit(d, "@bgFadeOut(0, 1)")
            self.emit(d, "@cmdAllWait()")
            self.emit(d, "@setLipSync(1)")
            self.emit(d, "msgTextDisp %s" % self.row("", DOTS_TEXT))
            self.emit(d, "@setLipSync(0)")
            if st.get("restore", True):
                self.emit(d, "@fadeout(0, 1)")
                self.emit(d, "@cmdAllWait()")
                self.emit(d, "@bgFadeIn(0, 1)")
                self.emit(d, "@cmdAllWait()")
                if rs:
                    self.emit(d, "@on(%d)" % self.gno)
                    if rs.get("idle"):
                        self.emit(d, "@motion(%s, 0)" % self.motion(rs["idle"]))
                    if rs.get("face"):
                        self.emit(d, "@setFace(%s)" % self.face(rs["face"]))
                    self.emit(d, "@waitTime(300)")
                    self.emit(d, "@cmdAllWait()")
                self.emit(d, "@fadein()")
                self.emit(d, "@cmdAllWait()")
        elif t == "intro":
            start, end = intro_cameras(st, self.girl)
            if st.get("_fade_out"):
                self.emit(d, "@fadeout(500, 1)")
                self.emit(d, "@cmdAllWait()")
            self.emit(d, "@bgFadeOut(1, 1)")
            self.emit(d, "@cmdAllWait()")
            self.emit(d, "@camSetType(%d)    // %s" % (self.cam_id(start), start))
            if st.get("sound"):
                self.emit(d, "@sdBgmStop(500)")
                self.emit(d, "@cmdAllWait()")
                self.emit(d, "@sdBgmCall(%s)    // %s" % (self.sound(st["sound"]), st["sound"]))
            self.emit(d, "@fadein()")
            self.emit(d, "@cmdAllWait()")
            self.emit(d, "@camMoveType(%d, %d)    // %s" % (self.cam_id(end), int(st.get("ms") or INTRO_MS), end))
            self.emit(d, "@cmdAllWait()")
            self.emit(d, "@bgFadeIn(%d, 1)" % int(st.get("back_ms") or INTRO_BACK_MS))
            self.emit(d, "@cmdAllWait()")
        elif t == "bg":
            self.emit(d, "@setBackGround(%d)" % int(st.get("spot")))
        elif t == "model":
            if st.get("action") == "off":
                self.emit(d, "@off()")
            else:
                self.emit(d, "@on(%d)" % self.gno)
        elif t in ("bgm", "env"):
            call, stop = ("sdBgmCall", "sdBgmStop") if t == "bgm" else ("sdEnvCall", "sdEnvStop")
            if st.get("action") == "stop":
                fade = st.get("fade")
                self.emit(d, "@%s(%s)" % (stop, "" if fade in (None, "") else int(fade)))
            else:
                fade = st.get("fade")
                extra = "" if fade in (None, "", 0) else ", %d" % int(fade)
                self.emit(d, "@%s(%s%s)    // %s" % (call, self.sound(st.get("sound")), extra, st.get("sound")))
        elif t == "se":
            if st.get("action") == "stop":
                self.emit(d, "@sdSeStop(%s)" % self.sound(st.get("sound")))
            else:
                self.emit(d, "@sdSeCall(%s)    // %s" % (self.sound(st.get("sound")), st.get("sound")))
        elif t == "fade":
            fn = "fadein" if st.get("dir") == "in" else "fadeout"
            ms = st.get("ms")
            col = 1 if st.get("color") == "white" else 0
            if ms in (None, ""):
                args = "" if not col else "%d, 1" % 500
            else:
                args = "%d%s" % (int(ms), ", %d" % col if col or st.get("color_arg") else "")
            self.emit(d, "@%s(%s)" % (fn, args))
            if st.get("wait", True):
                self.emit(d, "@cmdAllWait()")
        elif t == "wait":
            if st.get("ms"):
                self.emit(d, "@waitTime(%d)" % int(st["ms"]))
            if st.get("all", True):
                self.emit(d, "@cmdAllWait()")
        elif t == "outfit":
            rs = st.get("_reshow")
            if rs:
                self.emit(d, "// outfit change while she is shown: hide her, dress, show her again")
                if rs.get("fade"):
                    self.emit(d, "@fadeout(%d)" % RESHOW_FADE_MS)
                    self.emit(d, "@cmdAllWait()")
                self.emit(d, "@off()")
            if st.get("mode") == "cloth":
                self.emit(d, "@fashionSetCloth(%d, %d)" % (self.gno, int(st.get("item"))))
            else:
                v = st.get("coordinate", "COORDINATE_TYPE_UNIFORM")
                cid = catalog.consts()["Fashion"].get(v)
                if cid is None:
                    cid = int(str(v), 0)
                self.emit(d, "@fashionCoordinate(%d, %d)    // %s" % (self.gno, cid, v))
            if rs:
                self.emit(d, "@on(%d)" % self.gno)
                if rs.get("idle"):
                    self.emit(d, "@motion(%s, 0)" % self.motion(rs["idle"]))
                if rs.get("face"):
                    self.emit(d, "@setFace(%s)" % self.face(rs["face"]))
                self.emit(d, "@waitTime(300)")
                self.emit(d, "@cmdAllWait()")
                if rs.get("fade"):
                    self.emit(d, "@fadein(%d)" % RESHOW_FADE_MS)
                    self.emit(d, "@cmdAllWait()")
        elif t == "choice":
            opts = st.get("options") or []
            if not 2 <= len(opts) <= 3:
                raise GenError("a choice needs 2 or 3 options")
            ids = [self.row("", o.get("text", "")) for o in opts]
            self.emit(d, "selTextDisp %s" % ", ".join(ids))
            if not any(o.get("steps") for o in opts):
                return
            self.emit(d, "case $select")
            for k, o in enumerate(opts, 1):
                self.emit(d, "when %d" % k)
                self.steps(o.get("steps"), d + 1)
            self.emit(d, "end")
        elif t == "cond":
            word = "if"
            while True:
                self.emit(d, "%s %s" % (word, conds_expr(self.p, self.girl, st.get("conds"))))
                self.steps(st.get("then"), d + 1)
                els = [x for x in st.get("else") or () if not x.get("disabled")]
                if len(els) == 1 and els[0].get("type") == "cond" and els[0].get("elsif"):
                    st, word = els[0], "elsif"
                    continue
                if els:
                    self.emit(d, "else")
                    self.steps(els, d + 1)
                break
            self.emit(d, "end")
        elif t == "flag":
            self.emit(d, "@setBitFlag(%#x, %d)" % (flag_id(self.p, st.get("flag")),
                                                   0 if st.get("action") == "clear" else 1))
        elif t == "call":
            tgt = str(st.get("target") or "")
            callee = None
            if tgt.startswith("scene:"):
                callee = find_scene(self.p, tgt[6:])
                if not callee:
                    raise GenError("call: unknown scene %r" % tgt)
                key = scene_key(self.p, callee)
            else:
                key = tgt[4:] if tgt.startswith("key:") else tgt
                if not re.match(r"[a-z]\d{3}_\d{4}_\d+(_\d{3})?$", key):
                    raise GenError("call: %r is not a script key (t072_0085_0)" % key)
            self.emit(d, "call %%%s" % key)
            if callee is not None and self.framed and callee.get("frame", True):
                self.emit(d, "@setInterruptCamera(0)    // the called scene re-enabled it")
        elif t == "voice":
            vid = self.voice_id(st.get("voice"))
            if vid is None:
                return
            extra = st.get("args")
            self.emit(d, "@sdVoiceCall(%d, %s)" % (vid, ", ".join(extra) if extra is not None else "0, 127, 0"))
            if st.get("wait"):
                self.emit(d, "@sdWaitVoice()")
        elif t == "raw":
            code = str(st.get("code") or "")
            if SEEN_TOKEN in code:
                if self.sc.get("seen_flag"):
                    code = code.replace(SEEN_TOKEN, str(self.sc["seen_flag"]))
                else:
                    code = "\n".join(x for x in code.splitlines() if SEEN_TOKEN not in x)
            for r in st.get("rows") or ():
                new = self.row(r[1], r[2])
                self.rows[-1] += list(r[3:])
                code = re.sub(r"\b%s\b" % re.escape(r[0]), new, code)
            for ln in code.splitlines():
                if ln.strip():
                    self.emit(d, ln.rstrip())
        elif t == "comment":
            for ln in str(st.get("text") or "").splitlines():
                self.emit(d, "// " + ln)
        else:
            raise GenError("unknown step type %r" % t)

    def build(self, steps=None):
        """steps: the scene's steps as Prep rewrote them (default: the raw steps)."""
        sc = self.sc
        steps = sc.get("steps") if steps is None else steps
        if not self.main:
            self.lines.append("// %s (%s), part block - generated by tools/editor" % (sc.get("name", ""), self.girl))
            self.lines.append("%" + self.block)
            self.steps(steps, 1)
            self.emit(1, "exit")
            self.lines.append("")
            return self.lines, self.rows
        self.lines.append("// %s (%s) - generated by tools/editor" % (sc.get("name", ""), self.girl))
        self.lines.append("%" + self.block)
        head, tail = self.wrap()
        for ln in head:
            self.emit(1, ln)
        if sc.get("seen_flag"):
            self.emit(1, "@setBitFlag(%s, 1)" % sc["seen_flag"])
        if self.framed:
            self.emit(1, "@setInterruptCamera(0)")
        self.steps(steps, 1)
        if self.framed:
            self.emit(1, "@setInterruptCamera(1)")
        for ln in tail:
            self.emit(1, ln)
        self.emit(1, "exit")
        self.lines.append("")
        return self.lines, self.rows


def dispatcher(project, girl):
    """source lines of the girl's dispatcher block (block 0)."""
    s = settings(project)
    stem = s["stems"][girl]
    base = "%s_0000_0" % stem
    bands = BANDS[s["bands"]]
    scenes = [sc for sc in project["scenes"] if sc.get("girl") == girl
              and (sc.get("trigger") or {}).get("kind") == "standby" and not sc.get("disabled")]
    scenes.sort(key=lambda sc: (int((sc.get("trigger") or {}).get("order") or 0), int(sc["block"])))
    L = ["// dispatcher for %s (tools/editor/codegen.py): TBIN band entries -> picker" % girl,
         "%" + base, "\tcall %%%s_010" % base, "\texit", ""]
    for b, (code, label) in enumerate(bands):
        L.append("%%%s_%03d    // band %s h" % (base, b, label))
        for k, f in enumerate(GATE_FLAGS[:len(bands)]):
            L.append("\t@setBitFlag(%#x, %d)" % (f, 1 if k == b else 0))
        L += ["\tcall %%%s_010" % base, "\texit", ""]
    L.append("%%%s_010    // picker" % base)
    for sc in scenes:
        tr = sc.get("trigger") or {}
        e = conds_expr(project, girl, tr.get("conds"))
        if tr.get("once") and sc.get("seen_flag"):
            e = "@getBitFlag(%s) == 0 && %s" % (sc["seen_flag"], e) if tr.get("conds") else \
                "@getBitFlag(%s) == 0" % sc["seen_flag"]
        L += ["\tif %s    // %s" % (e, sc.get("name", "")), "\t\t@setInterruptCamera(0)",
              "\t\tcall %%%s" % scene_key(project, sc), "\t\t@setInterruptCamera(1)", "\t\texit", "\tend"]
    L += ["\texit", ""]
    return L, scenes


def fits(size):
    return size[0] <= SOB_MAX and size[1] <= SDL_MAX


def measure(project, girl, variant, blocks, rows):
    """compile [(key, lines)] with their rows -> {key: (code bytes, text bytes)}, the sizes the loader's buffers see (vr_adapt.check_compiled measures the same records)."""
    import compile as cc
    import nlpscript as ns
    src = "//@stem dir=%s stem=%s\n" % (variant, settings(project)["stems"][girl])
    src += "\n".join(ln for _, lines in blocks for ln in lines) + "\n"
    src = re.sub(r"\$(?!SEEN_FLAG\b)[A-Za-z_]\w*", "0x7fffffff", src)
    try:
        res = cc.compile_text(src, rows, cc.Context(), plain=True)
    except cc.CompileError as e:
        raise GenError("编译失败: %s" % e)
    return {ns.key_name(kb): (len(s), len(d)) for kb, s, d in res["blocks"]}


class Prober:
    """byte cost of single steps: each step compiled as a block of its own, minus an empty block (one compile for up to 900 steps)."""

    def __init__(self, project, sc, variant):
        self.p, self.sc, self.variant = project, sc, variant
        self.stem = settings(project)["stems"][sc["girl"]]

    def key(self, n):
        return "%s_%04d_0" % (self.stem, n)

    def costs(self, steps):
        out = []
        for i in range(0, len(steps), 900):
            chunk = steps[i:i + 900]
            blocks, rows = [], []
            base = SceneGen(self.p, self.sc, self.variant, [], key=self.key(PROBE_BASE), main=False)
            blocks.append((base.block, base.build([])[0]))
            for j, st in enumerate(chunk):
                g = SceneGen(self.p, self.sc, self.variant, [], key=self.key(PROBE_BASE + 1 + j), main=False)
                lines, r = g.build([st])
                blocks.append((g.block, lines))
                rows += r
            sz = measure(self.p, self.sc["girl"], self.variant, blocks, rows)
            b0 = sz[self.key(PROBE_BASE)]
            for j in range(len(chunk)):
                s = sz[self.key(PROBE_BASE + 1 + j)]
                out.append((max(0, s[0] - b0[0]), max(0, s[1] - b0[1])))
        return out


def plan_split(project, sc, variant, notes, steps):
    """split a scene over the loader's limits into its main block and part blocks: top-level steps are packed into blocks of at most the budget, the later ones called from the main block in order (`call %part` ... the part's `exit` returns)."""
    stem = settings(project)["stems"][sc["girl"]]
    key = scene_key(project, sc)
    base_no = PART_BASE + int(sc["block"]) * PART_MAX
    if base_no + PART_MAX > 9999:
        raise GenError("场景块号 %s 太大，无法拆分" % sc["block"])
    probe = Prober(project, sc, variant)
    last = None
    for factor in (1.0, 0.8, 0.6, 0.45, 0.3):
        bc = (SOB_MAX - SPLIT_HEADROOM[0]) * factor
        bt = (SDL_MAX - SPLIT_HEADROOM[1]) * factor
        parts = []

        def new_part(lst):
            if len(parts) + 1 >= PART_MAX:
                raise GenError("场景太大：拆分后超过 %d 块" % (PART_MAX - 1))
            n = base_no + len(parts) + 1
            k = "%s_%04d_0" % (stem, n)
            parts.append([n, k, None])
            slot = parts[-1]
            slot[2] = outline(lst)
            return k

        def over(c):
            return c[0] > bc or c[1] > bt

        def outline(lst):
            lst = list(lst)
            costs = probe.costs(lst)
            if not over((sum(c[0] for c in costs), sum(c[1] for c in costs))):
                return lst
            for i, st in enumerate(lst):
                if not over(costs[i]) or st.get("disabled"):
                    continue
                t = st.get("type")
                if t not in ("choice", "cond"):
                    raise GenError("一个「%s」步骤本身就超过块大小上限（代码 %d / 文字 %d 字节），请把它拆开" % (
                        t, costs[i][0], costs[i][1]))
                st = dict(st)
                if t == "choice":
                    st["options"] = [dict(o, steps=[{"type": "_part", "key": new_part(o["steps"])}])
                                     if o.get("steps") else o for o in st.get("options") or ()]
                else:
                    for br in ("then", "else"):
                        if st.get(br):
                            st[br] = [{"type": "_part", "key": new_part(st[br])}]
                lst[i] = st
                costs[i] = probe.costs([st])[0]
            chunks, cur, cc_, ct_ = [], [], 0, 0
            for st, c in zip(lst, costs):
                if cur and (cc_ + c[0] > bc or ct_ + c[1] > bt):
                    chunks.append(cur)
                    cur, cc_, ct_ = [], 0, 0
                cur.append(st)
                cc_ += c[0]
                ct_ += c[1]
            chunks.append(cur)
            out = chunks[0]
            for ch in chunks[1:]:
                out = out + [{"type": "_part", "key": new_part(ch)}]
            return out

        top = outline(steps)
        blocks = []
        g = SceneGen(project, sc, variant, notes)
        lines, rows = g.build(top)
        blocks.append((int(sc["block"]), key, lines, rows))
        for n, k, lst in parts:
            lines, rows = SceneGen(project, sc, variant, notes, key=k, main=False).build(lst)
            blocks.append((n, k, lines, rows))
        sz = measure(project, sc["girl"], variant, [(b[1], b[2]) for b in blocks], [r for b in blocks for r in b[3]])
        last = sz
        if all(fits(sz[b[1]]) for b in blocks):
            return blocks, sz
    raise GenError("自动拆分后仍有块超过上限: %s" % ", ".join(
        "%s %d/%d" % (k, v[0], v[1]) for k, v in (last or {}).items() if not fits(v)))


def generate(project, girl, variant="script", report=None):
    """-> (source text, csv rows, notes) of one girl's stem, or None if she has no scene."""
    normalize(project)
    scenes = [sc for sc in project["scenes"] if sc.get("girl") == girl and not sc.get("disabled")]
    if not scenes:
        return None
    s = settings(project)
    notes = []
    if report is not None:
        for k in ("items", "steps", "scenes"):
            report.setdefault(k, [] if k == "items" else {})
    blocks = [] if GIRLS[girl].get("guest") else [(0, dispatcher(project, girl)[0], [])]
    for sc in sorted(scenes, key=lambda x: int(x["block"])):
        prep = Prep(project, sc)
        try:
            steps = prep.run()
            key = scene_key(project, sc)
            lines, rows = SceneGen(project, sc, variant, notes).build(steps)
            sz = measure(project, girl, variant, [(key, lines)], rows)
            parts = [(int(sc["block"]), key, lines, rows)]
            if not fits(sz[key]):
                total = sz[key]
                parts, sz = plan_split(project, sc, variant, notes, steps)
                prep.item("info", "size", "场景太大（代码 %d / %d 字节，文字 %d / %d 字节），已自动拆成 %d 块（用 call 串起来）" % (
                    total[0], SOB_MAX, total[1], SDL_MAX, len(parts)))
                if any(re.search(r"\bVARL_|\bgoto\b|^\s*:", st.get("code") or "", re.M)
                       for st in walk_steps(steps) if st.get("type") == "raw"):
                    prep.item("warn", "size", "场景被拆分：原始脚本里的局部变量 (VARL_) / goto 标签不能跨块，请确认它们在同一块里")
        except GenError as e:
            if report is None:
                raise GenError("scene %r: %s" % (sc.get("name"), e))
            prep.item("error", "gen", "生成失败: %s" % e)
            report["items"] += prep.items
            report["steps"].update(prep.info)
            continue
        if report is not None:
            report["items"] += prep.items
            report["steps"].update(prep.info)
            report["scenes"][sc["id"]] = {
                "key": scene_key(project, sc), "split": len(parts) > 1,
                "blocks": [[k, sz[k][0], sz[k][1]] for _, k, _, _ in parts],
                "code": sum(sz[k][0] for _, k, _, _ in parts), "text": sum(sz[k][1] for _, k, _, _ in parts)}
        for n, k, lines, rows in parts:
            blocks.append((n, lines, rows))
    blocks.sort(key=lambda b: b[0])
    L = ["//@stem dir=%s stem=%s" % (variant, s["stems"][girl]),
         "// NLPP scene editor project %r, girl %s - generated, do not edit" % (project.get("name"), girl), ""]
    rows = []
    for _, lines, r in blocks:
        L += lines
        rows += r
    return "\n".join(L) + "\n", rows, notes


def csv_text(rows):
    import csv
    import io
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\r\n")
    w.writerow(["ＩＤ", "話者", "テキスト", "ボイス", "待ち"])
    for r in rows:
        w.writerow(r)
    return b.getvalue()


def tbin_entries(project):
    """[(girl, band index, band code, key, gate flag)] the build adds to TBIN."""
    s = settings(project)
    if not s.get("trigger_standby", True):
        return []
    out = []
    bands = BANDS[s["bands"]]
    for g in GIRLS:
        if not any(sc.get("girl") == g and (sc.get("trigger") or {}).get("kind") == "standby"
                   and not sc.get("disabled") for sc in project.get("scenes", ())):
            continue
        for b, (code, label) in enumerate(bands):
            out.append((g, b, code, "%s_0000_0_%03d" % (s["stems"][g], b), GATE_FLAGS[b]))
    return out


def flag_cond_type(flag):
    return {0x94: 0x12, 0x8b: 0x16, 0x81: 0x1a, 0x90: 0x1e}[flag >> 24]


QUERIES = {
    "first_meeting": ("condition_000%s_appearance_00", "选好当天日程后（初次见面查询，p000）", 100),
    "arrival": ("condition_922%s_friend_go_school_encounter", "早上到校（到校遇见查询，t922）", 0),
    "adv": ("condition_001%s_adv_00", "放学后的社团事件（t001，只在选了社团时被问）", 8),
}
QUERY_PRIORITY = 200
QUERY_GIRLS = ("tkn", "kby", "ang")
TBIN_OPS = {"==": 0, "!=": 1, ">=": 2, "<=": 3, ">": 4, "<": 5}
TBIN_CONDS = {
    "addon_gate": ("扩展包开关（插件回答）", 0x1E, ("==",)),
    "no_girlfriend": ("没有女朋友（友达部分）", 0x06, ("==",)),
    "friend_days": ("经过日数（友达部分，数据选择上的「経過日数」）", 0x65, tuple(TBIN_OPS)),
    "slot_days": ("槽位女主角的计数 0x68-0x6a（不是日数）", None, tuple(TBIN_OPS)),
    "band": ("查询时段", 0x23, ("==",)),
    "seen": ("已看过场景", None, ("==",)),
    "raw": ("TBIN 原始条件 (type, op, value)", None, tuple(TBIN_OPS)),
}
ADDON_GATE_FLAG0 = 0x9000FF20
ADDON_GATES = 8


def _num(v):
    return int(str(v), 0)


def tbin_cond(project, sc, c):
    """one condition of a query trigger -> (type, op, value) of TBIN's COND chunk."""
    k = c.get("kind")
    if k not in TBIN_CONDS:
        raise GenError("unknown query-trigger condition %r" % k)
    op = c.get("op") or "=="
    if op not in TBIN_CONDS[k][2]:
        raise GenError("condition %s takes %s, not %s" % (k, "/".join(TBIN_CONDS[k][2]), op))
    if k == "addon_gate":
        g = _num(c.get("value", 0))
        if not 0 <= g < ADDON_GATES:
            raise GenError("add-on gate %d out of 0-%d" % (g, ADDON_GATES - 1))
        return 0x1E, 0, (1 << 32) | (ADDON_GATE_FLAG0 + g)
    if k == "no_girlfriend":
        return 0x06, 0, 0
    if k == "band":
        codes = [code for code, _ in BANDS["fine"]]
        b = _num(c.get("value", 0))
        if b not in codes:
            raise GenError("time band %r: one of %s" % (b, codes))
        return 0x23, 0, b
    if k == "slot_days":
        return 0x68 + GIRLS[sc["girl"]]["no"], TBIN_OPS[op], _num(c.get("value", 0))
    if k == "seen":
        other = find_scene(project, c.get("scene"))
        if not other or not other.get("seen_flag"):
            raise GenError("seen: scene %r has no seen flag (make it 只播放一次)" % c.get("scene"))
        f = _num(other["seen_flag"])
        return flag_cond_type(f), 0, (int(bool(_num(c.get("value", 1)))) << 32) | f
    if k == "raw":
        return _num(c["type"]), TBIN_OPS[op], _num(c.get("value", 0))
    return TBIN_CONDS[k][1], TBIN_OPS[op], _num(c.get("value", 0))


def query_entries(project):
    """[(scene, [TBIN names], key, priority, seen flag or 0, [(type, op, value)])] of the scenes with a query trigger."""
    out = []
    for sc in project.get("scenes", ()):
        tr = sc.get("trigger") or {}
        if tr.get("kind") != "query" or sc.get("disabled"):
            continue
        q = QUERIES.get(tr.get("query"))
        if not q:
            raise GenError("scene %r: unknown query %r" % (sc.get("name"), tr.get("query")))
        girls = tr.get("girls") or QUERY_GIRLS
        names = [q[0] % g for g in girls]
        flag = _num(sc["seen_flag"]) if tr.get("once") and sc.get("seen_flag") else 0
        conds = [tbin_cond(project, sc, c) for c in tr.get("conds") or ()]
        out.append((sc, names, scene_key(project, sc), int(tr.get("priority", QUERY_PRIORITY)), flag, conds))
    return out


def query_checks(project):
    """[(level, scene, message)]: query triggers that can never fire or lose to NLPP's own entries."""
    out = []
    try:
        ents = query_entries(project)
    except GenError as e:
        return [("error", None, str(e))]
    by_id = {sc["id"]: sc for sc in project.get("scenes", ())}
    for sc, names, key, prio, flag, conds in ents:
        tr = sc["trigger"]
        q = QUERIES[tr["query"]]
        if prio <= q[2]:
            out.append(("warn", sc, "优先级 %d 不高于 NLPP 在这个查询里的条目（最高 %d）：它们先播放" % (prio, q[2])))
        if tr.get("once") and not flag:
            out.append(("error", sc, "只播放一次但没有已看标志"))
        seen = {}
        bands = set()
        for c in tr.get("conds") or ():
            if c.get("kind") == "seen":
                need = int(bool(_num(c.get("value", 1))))
                if c.get("scene") == sc["id"] and need == 1:
                    out.append(("error", sc, "条件要求它自己已看过：永远不会触发"))
                if seen.get(c.get("scene"), need) != need:
                    out.append(("error", sc, "同一个场景既要求已看又要求没看：永远不会触发"))
                seen[c.get("scene")] = need
                other = by_id.get(c.get("scene"))
                if need == 1 and other is not None and other.get("disabled"):
                    out.append(("error", sc, "要求已看过的场景「%s」已停用：永远不会触发" % other.get("name")))
            elif c.get("kind") == "band":
                bands.add(_num(c.get("value", 0)))
        if len(bands) > 1:
            out.append(("error", sc, "要求两个不同的时段：永远不会触发"))
        if tr["query"] == "arrival" and bands - {1}:
            out.append(("warn", sc, "到校查询在 8-11 时段被问（NLPP 自己的条目只问 8-11）"))
        if tr["query"] == "adv":
            out.append(("info", sc, "放学后的社团事件查询只在晚上选了社团时被问；新存档前几天常常不被问"))
        if any(c.get("kind") == "slot_days" for c in tr.get("conds") or ()):
            out.append(("info", sc, "槽位计数 0x68-0x6a 不按天增长（她的存档第 3 天读到 1）；按天用「经过日数」"))
    return out


def add_tbin(writer, project, log=print):
    """add the dispatcher entries to a scene_db_write.TbinWriter (see module docstring)."""
    s = settings(project)
    prio = int(s["priority"])
    done = []
    by_girl = {}
    for g, b, code, key, flag in tbin_entries(project):
        by_girl.setdefault(g, []).append((b, code, key, flag))
    for g, ents in by_girl.items():
        root = writer.root(RTC_NODE[g])
        gf = (0x06, 0, GIRLS[g]["no"] + 1)
        if tuple(writer.cond[writer.node[root][0]]) == gf:
            parent = root
        else:
            parent = writer.add_node(root, writer.add_cond(*gf), [], None)
        for b, code, key, flag in ents:
            si = writer.add_sinf(key, flag, prio)
            n1 = writer.add_node(root, writer.add_cond(flag_cond_type(flag), 0, flag), [], parent)
            writer.add_node(root, writer.add_cond(0x23, 0, code), [si], n1)
            done.append((g, key, si))
            log("TBIN %s: %s band code %#x gate %#x -> SINF %d (priority %d)" % (
                RTC_NODE[g], key, code, flag, si, prio))
    for sc, names, key, qprio, flag, conds in query_entries(project):
        for name in names:
            si = writer.add_scene(name, key, prio=qprio, flag=flag, conds=conds, once=bool(flag))
            done.append((sc["girl"], key, si))
        log("TBIN %s: scene %r under %s (priority %d, seen flag %#x, %d conditions)" % (
            key, sc.get("name"), ", ".join(names), qprio, flag, len(conds)))
    return done


def query_keys(project):
    """[(key, TBIN name)] of the query-trigger entries, for the build's reachability check."""
    import scene_db_write as sw
    return [(key, "?%08x" % sw.name_hash(name)) for _, names, key, _, _, _ in query_entries(project) for name in names]
