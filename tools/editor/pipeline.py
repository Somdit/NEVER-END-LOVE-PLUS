# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""What the build adds to the original New Love Plus+, for the scene editor."""
import glob
import json
import os
import re
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
NLPP_TOOLS = os.path.join(ROOT, "tools", "nlpp")
ARCADE_TOOLS = os.path.join(ROOT, "tools", "arcade")
if NLPP_TOOLS not in sys.path:
    sys.path.insert(0, NLPP_TOOLS)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths

WORK = local_paths.WORK
BUILD_DIR = os.path.join(WORK, "build")
FULL = os.path.join(BUILD_DIR, "full")
CONFIG = os.path.join(WORK, "editor", "pipeline.json")
TID = "00040000000F4E00"
MOD_DIR = os.path.join(os.environ.get("APPDATA", ""), "Azahar", "load", "mods", TID)
INSTALL_INFO = os.path.join(MOD_DIR, "build_install.json")
SLOTS = os.path.join(ROOT, "tools", "every", "vr", "vr_events", "motion_slots.json")
VR_MANIFEST = os.path.join(WORK, "nlpp", "dlc", "vr_motions", "manifest.tsv")
EX_MANIFEST = os.path.join(WORK, "nlpp", "dlc", "every", "manifest.tsv")
EXTRA_CLIPS = os.path.join(WORK, "nlpp", "dlc", "extra_clips")
PLUGIN_SRC = os.path.join(ROOT, "plugin", "source")
PLUGIN_DOC = os.path.join(ROOT, "docs", "plugin", "plugin.md")
CODE_BIN = local_paths.CODE_BIN
CODE_BASE = 0x100000
HAIR_TABLE = 0x7abaf4
HAIR_DEFAULT = 0x7abb30

FIRST_NEW_MOTION = 1370
FIRST_NEW_PART = 1024
GIRL_KEYS = ("tkn", "kby", "ang")
GIRL_LETTER = {"tkn": "t", "kby": "k", "ang": "a"}
BUILD_FLAGS = ("every_head", "street3d", "room_r", "tbin_heap")

_lock = threading.RLock()
_mem = {}


def _stamp(*paths):
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            out.append((p, st.st_size, int(st.st_mtime)))
        except OSError:
            out.append((p, None, None))
    return tuple(out)


def _memo(key, deps, fn):
    with _lock:
        k = (key, _stamp(*deps))
        if k not in _mem:
            _mem[k] = fn()
        return _mem[k]


def _json(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def config():
    return _json(CONFIG, {}) or {}


def set_config(**kw):
    c = config()
    c.update({k: v for k, v in kw.items() if v is not None})
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    json.dump(c, open(CONFIG, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return c


def installed():
    """{out, build time, projects} of the build installed in Azahar, or None."""
    d = _json(INSTALL_INFO)
    if not d or not d.get("out"):
        return None
    out = d["out"] if os.path.isabs(d["out"]) else os.path.join(ROOT, d["out"])
    return dict(d, out=os.path.normpath(out))


def build_info(out):
    """{dir, name, time, options, projects, img, cfg, parts_bin, bcsar} of a build output."""
    out = os.path.normpath(out)
    bj = _json(os.path.join(out, "build.json"), {}) or {}
    img = os.path.join(out, "romfs", "img.bin")
    cfg = os.path.join(out, "sdmc", "lpdlc", "every_head.cfg")
    pb = os.path.join(out, "sdmc", "lpdlc", "parts.bin")
    snd = os.path.join(out, "romfs", "Plus", "Sound", "LP2_CTR.bcsar")
    return {"dir": out, "name": os.path.relpath(out, BUILD_DIR) if out.startswith(BUILD_DIR) else out,
            "time": bj.get("time", ""), "options": bj.get("options") or {}, "projects": bj.get("projects") or [],
            "img": img if os.path.exists(img) else None,
            "cfg": cfg if os.path.exists(cfg) and (bj.get("options") or {}).get("every_head") else None,
            "parts_bin": pb if os.path.exists(pb) else None,
            "bcsar": snd if os.path.exists(snd) else None}


def builds():
    out = []
    for d in glob.glob(os.path.join(BUILD_DIR, "*")):
        if os.path.exists(os.path.join(d, "romfs", "img.bin")) and os.path.exists(os.path.join(d, "build.json")):
            out.append(build_info(d))
    out.sort(key=lambda b: b["time"], reverse=True)
    return out


def source():
    want = os.environ.get("NLPP_EDITOR_BUILD") or config().get("build", "installed")
    if want == "stock":
        return None
    if want == "installed":
        inst = installed()
        if inst and os.path.isdir(inst["out"]):
            b = build_info(inst["out"])
            if b["img"]:
                b["installed"] = True
                return b
        b = build_info(FULL)
        return b if b["img"] else None
    p = want if os.path.isabs(want) else os.path.join(BUILD_DIR, want)
    b = build_info(p)
    return b if b["img"] else None


def addon_meta(name):
    """what the build the editor reads keeps of add-on `name` (build.json 'addons'[name], tools/build/addons.py manifest: the records and motion ids it gave it), or None."""
    b = source()
    if not b:
        return None
    return ((_json(os.path.join(b["dir"], "build.json"), {}) or {}).get("addons") or {}).get(name)


def _shown_path(p):
    """a build folder as the editor shows it: relative to the repo, or as it is when on another drive."""
    try:
        return os.path.relpath(p, ROOT)
    except ValueError:
        return p


def source_summary():
    b = source()
    inst = installed()
    return {"choice": config().get("build", "installed"),
            "source": None if b is None else {k: b[k] for k in ("name", "time", "options", "projects")},
            "installed": None if not inst else {"out": _shown_path(inst["out"]), "build": inst.get("build"),
                                                "projects": inst.get("projects")},
            "builds": [{k: x[k] for k in ("name", "time", "options")} for x in builds()]}


def default_build_options():
    """the options an editor install / Luma export uses unless the dialog changes them: those of the installed build (else the last full build), so the editor never drops the EVERY head or street from the mod."""
    inst = installed()
    for d in ([inst["out"]] if inst else []) + [FULL]:
        o = build_info(d)["options"]
        if o:
            return {k: o[k] for k in BUILD_FLAGS if o.get(k)}
    return {}


def clean_build_options(opts):
    """dialog / CLI values -> keyword arguments of build_all.build."""
    opts = opts or {}
    out = {}
    if opts.get("every_head"):
        out["every_head"] = str(opts["every_head"]) if str(opts["every_head"]) not in ("1", "True", "true") else "b"
    if opts.get("street3d"):
        out["street3d"] = True
    if opts.get("room_r"):
        out["room_r"] = True
    if opts.get("tbin_heap") in ("main", "linear"):
        out["tbin_heap"] = opts["tbin_heap"]
    return out


def _vr_built():
    """{motion id: set of girls with a converted file} from vr_motions' manifest."""
    out = {}
    try:
        lines = open(VR_MANIFEST, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    head = lines[0].split("\t")
    for line in lines[1:]:
        r = dict(zip(head, line.split("\t")))
        try:
            out.setdefault(int(r["id"]), set()).add(r["girl"])
        except (KeyError, ValueError):
            pass
    return out


def _arcade_const(fname, name):
    """a literal module-level constant of tools/arcade/<fname> (ast, no import)."""
    import ast
    try:
        tree = ast.parse(open(os.path.join(ARCADE_TOOLS, fname), encoding="utf-8").read())
    except (OSError, SyntaxError):
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return None
    return None


def dlc_motions():
    """[{id, name, gloss, prefix, loop[3], girls, source, seconds}] of the appended ids."""
    def build():
        out = []
        slots = (_json(SLOTS, {}) or {}).get("slots", {})
        vr_girls = [_arcade_const("today_package.py", "VR_GIRL") or "kby"]
        built = _vr_built()
        for slot, s in sorted(slots.items(), key=lambda x: x[1]["id"]):
            gs = s.get("girls", {})
            loop = [bool((gs.get(g) or {}).get("loop")) for g in GIRL_KEYS]
            have = sorted(g for g in GIRL_KEYS if g in vr_girls and g in built.get(s["id"], {g}))
            sec = max(((gs.get(g) or {}).get("seconds") or 0) for g in GIRL_KEYS)
            post = next(((gs.get(g) or {}).get("posture") for g in GIRL_KEYS if gs.get(g)), "")
            out.append({"id": s["id"], "name": str(s["id"]), "gloss": "VR %s (EVERY, %s)" % (slot, post),
                        "prefix": "DLC", "loop": loop, "girls": have, "source": "vr", "seconds": round(sec, 1),
                        "slot": slot, "uses": 0, "sample": ""})
        try:
            arcade = _arcade_const("today_to_nlpp.py", "ARCADE_MOTIONS") or {}
            for ref, (mid, pack, cat, parts) in sorted(arcade.items(), key=lambda x: x[1][0]):
                g = {"m": "tkn", "r": "kby", "n": "ang"}.get(ref.split("_")[1], "kby")
                out.append({"id": mid, "name": str(mid), "gloss": "arcade %s" % ref.replace("?", "x"),
                            "prefix": "DLC", "loop": [cat >= 2] * 3, "girls": [g], "source": "arcade",
                            "seconds": None, "slot": ref, "uses": 0, "sample": ""})
        except Exception:
            pass
        return out
    return _memo("dlc_motions", [SLOTS, VR_MANIFEST, os.path.join(ARCADE_TOOLS, "today_to_nlpp.py"),
                                         os.path.join(ARCADE_TOOLS, "today_package.py")], build)


def dlc_motion(ident):
    s = str(ident)
    return next((m for m in dlc_motions() if m["name"] == s), None)


def dlc_parts():
    """[{id, girl, girl_key, fallback, name, record?}] of the appended parts (>= 1024)."""
    def build():
        try:
            import new_parts
            specs = list(new_parts.NEW_PARTS)
        except Exception:
            specs = []
        recs = {}
        b = source()
        if b and b.get("parts_bin"):
            try:
                import new_parts
                for e in new_parts.read_parts_bin(open(b["parts_bin"], "rb").read()):
                    recs[e["id"]] = e["asset"] >> 16
            except Exception:
                pass
        return [{"id": p["id"], "girl": p["girl"], "girl_key": GIRL_KEYS[p["girl"]], "fallback": p["fallback"],
                 "name": p.get("name", ""), "record": recs.get(p["id"])} for p in specs]
    b = source()
    return _memo("dlc_parts", [os.path.join(ROOT, "tools", "every", "outfit", "new_parts.py")] + ([b["parts_bin"]] if b and b.get("parts_bin") else []), build)


def part_record(pid):
    return next((p["record"] for p in dlc_parts() if p["id"] == int(pid) and p["record"]), None)


def _hex(s):
    s = s.strip()
    return [int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)]


def hair_rules(cfg_path=None):
    """every_head.cfg -> {'h': [{k1, dark, mid, light, key}], 'o': [{id, k1, ...}], 'k0': [{girl, orig, repl}]} (the plugin's render.cpp rules; colours as [r, g, b] bytes)."""
    if cfg_path is None:
        b = source()
        cfg_path = b and b.get("cfg")
    out = {"h": [], "o": [], "k0": []}
    if not cfg_path or not os.path.exists(cfg_path):
        return out
    for line in open(cfg_path, encoding="ascii", errors="replace").read().splitlines():
        f = line.split()
        if not f or f[0].startswith("#"):
            continue
        try:
            if f[0] == "h" and len(f) >= 5:
                out["h"].append({"k1": _hex(f[1]), "dark": _hex(f[2]), "mid": _hex(f[3]), "light": _hex(f[4]),
                                 "key": _hex(f[5]) if len(f) > 5 else None})
            elif f[0] == "o" and len(f) >= 9:
                out["o"].append({"id": int(f[1]), "k1": _hex(f[2]), "dark": _hex(f[3]), "mid": _hex(f[4]),
                                 "light": _hex(f[5]), "delta": _hex(f[6]), "fallback": int(f[7]),
                                 "fallback_rgb": _hex(f[8])})
            elif len(f) == 3 and len(f[0]) == 1 and f[0] in "mrn":
                out["k0"].append({"girl": "mrn".index(f[0]), "orig": _hex(f[1]), "repl": _hex(f[2])})
        except ValueError:
            continue
    return out


def hair_colours():
    """[{id, name, rgb[3] or None (girl default), kind}] : 0 = her default, 1-19 NLPP's options (code.bin table), 20.. the build's ombre options (cfg o lines)."""
    def build():
        out = [{"id": 0, "name": "默认（她自己的发色）", "rgb": None, "kind": "default"}]
        try:
            code = open(CODE_BIN, "rb").read()
            for i in range(1, 20):
                o = HAIR_TABLE - CODE_BASE + 3 * i
                out.append({"id": i, "name": "HAIR_COLOR%02d" % (i - 1), "rgb": list(code[o:o + 3]), "kind": "nlpp"})
        except OSError:
            pass
        return out
    base = _memo("hair_nlpp", [CODE_BIN], build)
    om = [{"id": o["id"], "name": "渐变 %d（ombre，插件）" % o["id"], "rgb": o["k1"], "kind": "ombre",
           "fallback": o["fallback"]} for o in hair_rules()["o"]]
    return base + om


def girl_default_hair(gno):
    try:
        code = open(CODE_BIN, "rb").read()
        o = HAIR_DEFAULT - CODE_BASE + 3 * gno
        return list(code[o:o + 3])
    except OSError:
        return None


def ex_category(name):
    """Ex bank clip name -> category key."""
    n = (name or "").upper()
    if n.startswith("SYN_"):
        return "syn"
    m = re.match(r"SDA_[TKA](\d{3})_", n)
    if m:
        return "arcade_today" if m.group(1) == "001" else "arcade_date"
    if n.startswith("SD_"):
        return "every"
    return "other"


EX_CATEGORIES = {"every": "EVERY 台词", "arcade_today": "街机 今日は何の日", "arcade_date": "街机 约会对话",
                 "syn": "合成语音", "other": "其它"}


def ex_girl_ok(name, girl):
    """whether an Ex clip belongs to girl (tkn / kby / ang): SD_T.., SDA_T.., or the synthetic clips' girl key."""
    n = (name or "").upper()
    letter = GIRL_LETTER[girl].upper()
    return (n.startswith("SD_" + letter) or n.startswith("SDA_" + letter)
            or {"tkn": "TKN", "kby": "KBY", "ang": "ANG"}[girl] in n)


def extra_clip_texts():
    """voice name -> reading (kana) of the arcade clips (extra_clips/*.tsv), for search."""
    def build():
        out = {}
        for p in glob.glob(os.path.join(EXTRA_CLIPS, "*.tsv")):
            for line in open(p, encoding="utf-8").read().splitlines():
                if line.startswith("#"):
                    continue
                f = line.split("\t")
                if len(f) >= 3:
                    out[f[2].strip().upper()] = f[1].strip()
        return out
    return _memo("extra_texts", glob.glob(os.path.join(EXTRA_CLIPS, "*.tsv")), build)


def bcsar_path():
    b = source()
    return b["bcsar"] if b and b.get("bcsar") else None


_ENUM = re.compile(r"^\s*(BI_[A-Z0-9_]+)\s*=\s*(320\d\d)\s*,?\s*(?://\s*(.*))?$")
_DOC_ROW = re.compile(r"^\|\s*(320\d\d)\s*\|\s*`([^`]*)`\s*\|\s*(.*?)\s*\|\s*$")


def plugin_builtins():
    def build():
        found = {}
        for p in sorted(glob.glob(os.path.join(PLUGIN_SRC, "**", "*.hpp"), recursive=True), key=os.path.basename):
            for line in open(p, encoding="utf-8", errors="replace").read().splitlines():
                m = _ENUM.match(line)
                if m and not m.group(1).endswith(("_FIRST", "_LAST")):
                    i = int(m.group(2))
                    e = found.setdefault(i, {"id": i, "name": "func_%d" % i, "sym": m.group(1), "usage": "", "doc": ""})
                    if m.group(3) and not e["doc"]:
                        e["doc"] = m.group(3).strip()
        try:
            for line in open(PLUGIN_DOC, encoding="utf-8").read().splitlines():
                m = _DOC_ROW.match(line)
                if m:
                    i = int(m.group(1))
                    e = found.setdefault(i, {"id": i, "name": "func_%d" % i, "sym": "", "usage": "", "doc": ""})
                    e["usage"] = m.group(2)
                    e["doc"] = re.sub(r"`", "", m.group(3))
        except OSError:
            pass
        return [found[k] for k in sorted(found)]
    return _memo("plugin_builtins", glob.glob(os.path.join(PLUGIN_SRC, "**", "*.hpp"), recursive=True) + [PLUGIN_DOC], build)


_PLUGIN_CALL = re.compile(r"[@#]func_(320\d\d)\s*\(")


def plugin_calls(code):
    """the plugin builtin ids a raw step calls."""
    return sorted({int(x) for x in _PLUGIN_CALL.findall(code or "")})


ENTRY_POINTS = [
    {"id": "standby", "name": "实时画面待机检查（TBIN）", "kind": "trigger",
     "doc": "docs/tools/editor.md 4.2", "note": "编辑器的「待机检查」触发：每个时段一次，经调度块 %<stem>_0000_0_00b"},
    {"id": "lpm_talk", "name": "LovePlus 模式谈话（record 4073）", "kind": "engine",
     "doc": "tools/every/comm/lpm_talk.py", "stems": [],
     "note": "完整构建会写 4073 表（--no-lpm-talk 关闭）；编辑器场景尚未接入，可从钩子 call %<stem>_0000_0"},
    {"id": "today", "name": "今日は何の日（街机日报）", "kind": "dlc", "doc": "docs/research/arcade/arcade-today.md",
     "stems": ["t520", "k520", "a520"], "call": "{g}520_0002_0",
     "note": "待机入口 <g>520_0002_0：@func_32027(g, 0) 标记当天，再 call <g>520_0000_0"},
    {"id": "date_talk", "name": "街机约会对话（约会钩子）", "kind": "dlc", "doc": "docs/features/arcade-date-talk.md 7",
     "stems": ["t521", "k521", "a521"], "call": "{g}521_0000_0",
     "note": "t/k/a900 的约会时刻问插件 @func_32030(kind, girl, ...)，>= 0x40000 时 call <g>521_0000_0"},
    {"id": "date_hooks", "name": "约会模式钩子 H1-H6（EVERY 约会会话）", "kind": "dlc", "doc": "docs/research/every/every-modes.md 6.14-6.15",
     "stems": ["t900", "k900", "a900"],
     "note": "H1 见面 / H2 地点场景后 / H3 自由时间前 / H4 用餐后 / H5 追加地点 / H6 分别前；"
             "if @func_32026(seg, @getNowSpotId(), girl) > 0 → call %<g>297_0300_0"},
    {"id": "comm", "name": "EVERY 交流会话（实时画面）", "kind": "dlc", "doc": "docs/research/every/every-modes.md 6",
     "stems": ["t297", "k297", "a297"], "call": "{g}297_0000_0",
     "note": "每个女孩一个带门控的 TBIN 条目（插件回答门控）；@func_32020..32024"},
    {"id": "vr", "name": "VR 事件 k510-k513", "kind": "dlc", "doc": "docs/research/every/every-vr-events.md",
     "stems": ["t510", "k510", "a510", "t511", "k511", "a511", "t512", "k512", "a512", "t513", "k513", "a513"],
     "note": "TBIN 优先级 150（编辑器场景 140）；动作 id 1370-1459"},
    {"id": "event_test", "name": "事件测试 k290", "kind": "dlc", "doc": "tools/nlpp/scene/event_test.py",
     "stems": ["k290"], "note": "测试包；优先级 200+"},
    {"id": "request", "name": "插件请求邮箱（调试桥）", "kind": "plugin", "doc": "docs/plugin/plugin.md 5.2",
     "note": "DLC 脚本在安全时刻 @func_32001() 取请求 id，@func_32002() 取参数；（@func_32005 直接启动已移除）"},
    {"id": "murmur", "name": "t/k/a954 自言自语钩子", "kind": "dlc", "doc": "docs/research/every/every-modes.md 6",
     "stems": ["t954", "k954", "a954"], "note": "完整构建覆盖 954（交流会话的测试入口）"},
]


def entry_points():
    return ENTRY_POINTS


def dlc_stems():
    return sorted({s for e in ENTRY_POINTS for s in e.get("stems", ())})


def summary():
    """everything the editor UI needs at start (GET /api/pipeline)."""
    return {"source": source_summary(), "build_options": default_build_options(),
            "motions": len(dlc_motions()), "parts": dlc_parts(), "hair": hair_colours(),
            "entry_points": entry_points(), "plugin_builtins": len(plugin_builtins()),
            "guests": guest_looks()}


def guest_looks():
    import addons
    out = {}
    for a, fn in addons.hooks("editor_look"):
        meta = addon_meta(a.name)
        for girl, look in ((fn(meta) if meta else None) or {}).items():
            out[girl] = look
    return out


if __name__ == "__main__":
    print(json.dumps(summary(), ensure_ascii=False, indent=1)[:4000])
