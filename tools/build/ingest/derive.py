# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The derived trees of the work folder."""
import hashlib
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.append(os.path.dirname(os.path.dirname(HERE)))
import tool_dirs
import local_paths
import dev_checks
import parallel
import tool_run
import trace_io


class DeriveError(Exception):
    pass


class Step:

    def __init__(self, name, commands, outputs=(), inputs=(), after=(), env=None, what="", dev=False,
                 peak_mb=700):
        self.name, self.commands, self.outputs, self.inputs = name, commands, outputs, inputs
        self.after, self.env, self.what, self.dev = after, env or {}, what, dev
        self.peak_mb = peak_mb

    def flat(self):
        """every command, the groups' in their order."""
        return [c for x in self.commands for c in (x if isinstance(x, list) else [x])]


def W(*parts):
    return os.path.join(local_paths.WORK, *parts)


PROCESSES = max(3, min(8, (os.cpu_count() or 4) // 2))

GIRLS = ("r", "m", "n")
PREFABS = ["vr_01_004_prefab", "vm_01_000_prefab", "vn_01_000_prefab", "vr_02_417_prefab",
           "vr_02_420_prefab", "vr_02_426_prefab", "vr_01_422_prefab", "vr_01_239_prefab"]
HEAD = "tools/every/head/every_head.py"
TREES = ["level5", "level8", "level12", "level35", "level49", "7be2e7843b367a148a5bc9868d3f20ec",
         "7e631f496fbb7bc419cfe8926c2d02c5"]
def outfit_converts():
    """the converter runs of tools/every/outfit/new_parts.py packs, one traced command each (packs itself starts them as plain processes, which the trace does not see)."""
    import new_parts
    work = os.path.join(os.path.normcase(os.path.abspath(local_paths.WORK)), "")
    out = []
    for spec in new_parts.NEW_PARTS:
        if spec["id"] in new_parts.CONVERT:
            rel = os.path.normcase(os.path.abspath(spec["pack"]))[len(work):].replace(os.sep, "/")
            out.append(("3.10", "tools/every/outfit/every_outfit.py",
                        ["convert"] + new_parts.CONVERT[spec["id"]] + ["--out", "work:" + rel]))
    return out


def vr_room_dumps():
    """tools/every/vr/every_scene.py dump of each VR room scene tools/nlpp/model/room3d.py places the VR cameras in (room3d.SCENES), one process each."""
    import room3d
    return [("3.7", "tools/every/vr/every_scene.py", ["dump", s]) for s in sorted(room3d.SCENES.values())]


APK = ["work:apk/lib_arm64-v8a_libil2cpp.so", "work:apk/assets_bin_Data_Managed_Metadata_global-metadata.dat"]

STEPS = [
    Step("every_index", [("3.7", "tools/every/client/index.py", [])],
         what="every bundle's objects -> work/index.json"),
    Step("nlpp_img", [("3.10", "tools/nlpp/archive/unpack_img.py", ["extract"])],
         what="img.bin's records -> work/nlpp/img"),
    Step("nlpp_text", [("3.10", "tools/nlpp/script/unpack_trb.py", [])],
         what="NLPP's text resource -> work/nlpp/text/textresource_jpn.tsv"),
    Step("script_flags", [("3.10", "tools/nlpp/script/flags.py", [])],
         what="the scripts' seen flags -> work/nlpp/build/script_flags.json"),
    Step("code_exvoice", [("3.10", "tools/nlpp/code/exvoice_patch.py", ["ex"])],
         what="code.bin patch for the Ex voice bank -> work/nlpp/dlc/code_exvoice.ips"),
    Step("lipsync_model", [("3.10", "tools/nlpp/sound/lipsync.py", ["train"])],
         what="the lip-sync vowel classifier (seed 1) -> work/nlpp/dlc/lipsync_model.npz"),
    Step("il2cpp_dump", [("3.10", "tools/every/client/il2cpp_dump.py", [])],
         outputs=["dump/dump.cs", "dump/script.json", "dump/il2cpp.h", "dump/stringliteral.json"],
         inputs=APK + ["work:tools/Il2CppDumper/Il2CppDumper.exe", "work:tools/Il2CppDumper/config.json"],
         peak_mb=1000, what="Il2CppDumper -> work/dump"),
    Step("masters_raw", [("3.7", "tools/every/client/masters.py", ["raw"])],
         what="the master tables' TextAssets -> work/master/*.raw"),
    Step("consts", [("3.7", "tools/every/client/consts.py", [])],
         after=["il2cpp_dump"], peak_mb=1300, what="the scripts' constants -> work/consts.json"),
    Step("girl_model_table", [("3.7", "tools/every/client/cctor.py", ["GirlModelTable"])],
         after=["il2cpp_dump"], peak_mb=900, what="-> work/tables/GirlModelTable.json"),
    Step("faces", [("3.10", "tools/every/client/faces.py", [])],
         after=["consts", "girl_model_table"],
         what="the facial expression table and blend shape weights -> work/tables/faces.json"),
    Step("masters", [("3.7", "tools/every/client/masters.py", [])],
         after=["il2cpp_dump", "masters_raw"], what="the decrypted masters -> work/master/json"),
    Step("every_scripts", [[("3.7", "tools/every/client/closure.py", ["part", str(k), "6"]) for k in range(6)],
                           ("3.7", "tools/every/client/closure.py", ["merge", "6"])],
         outputs=["scripts", "closure.txt", "ingest/derive/every_scripts_parts"], peak_mb=400,
         after=["every_index"], what="EVERY's scripts and line tables -> work/scripts"),
    Step("every_head_dump", [[("3.7", HEAD, ["dump+dump_hairs+dump_hair_textures", g]) for g in GIRLS]],
         peak_mb=1200, after=["every_index"], what="EVERY's heads and hairs -> work/nlpp/every_head/cache"),
    Step("outfit_dump", [("3.7", "tools/every/outfit/every_outfit.py", ["dump"] + PREFABS)],
         after=["every_head_dump"], peak_mb=1000,
         what="EVERY's uniform and new-part prefabs -> work/nlpp/outfits/cache"),
    Step("vr_rooms", vr_room_dumps(),
         after=["every_index"],
         what="EVERY's VR room scenes the plugin's VR cameras are placed in -> work/nlpp/room3d/<scene>"),
    Step("every_sounds_extract", [("3.7", "tools/every/sound/every_sounds.py", ["extract"])],
         outputs=["nlpp/dlc/vr_sounds/fsb"], after=["every_index"], what="EVERY's FSB5 sounds"),
    Step("every_voice_ogg", [("3.7", "tools/every/client/export_media.py", ["--voice"])],
         after=["consts", "every_scripts"], what="EVERY's voices as Ogg -> work/sd/lpe/voice"),
    Step("arcade_scripts", [("3.10", "tools/arcade/scripts.py", ["extract"])],
         what="the arcade's scripts -> work/arcade/script"),
    Step("sdp_names", [("3.10", "tools/arcade/sdp.py", ["names"])],
         what="-> work/arcade/sdp_names.tsv"),
    Step("lpac_strings", [("3.10", "tools/arcade/strings.py", ["modules/lpac.dll", "4", "--out",
                                                             "work:arcade/lpac_strings.txt"])],
         what="lpac.dll's strings (its walking-talk table) -> work/arcade/lpac_strings.txt"),
    Step("today_bgm", [("3.10", "tools/arcade/today_assets.py", ["bgm"])],
         what="the today themes -> work/arcade/today/bgm"),
    Step("nlpp_src", [("3.10", "tools/nlpp/script/decompile.py", [])],
         after=["script_flags", "consts"], what="NLPP's scripts decompiled -> work/nlpp/src"),
    Step("cards_trees", [("3.7", "tools/every/ui/every_ui.py", ["tree"] + TREES + ["--out-dir", "work:cards/trees"])],
         peak_mb=850, what="EVERY's prefab trees the card generators place by -> work/cards/trees"),
    Step("every_png", [("3.7", "tools/every/ui/every_png.py", ["cloth_icon", "tutorial_navi"])],
         what="EVERY's clothes thumbnails and tutorial pages -> work/every_decrypted/png"),
    Step("sprite_arrays", [("3.7", "plugin/tools/gen/every_sprite_arrays.py", [])],
         peak_mb=850, what="EVERY's sprite arrays -> work/cards/sprite_arrays.json"),
    Step("sprite_usage", [("3.7", "plugin/tools/gen/sprite_guard.py", ["scan"])], dev=True,
         after=["il2cpp_dump", "sprite_arrays"], peak_mb=1700,
         what="where EVERY uses each sprite (bindata, the player files) -> work/cards/sprite_usage.json"),
    Step("home_page2", [("3.7", "tools/nlpp/image/home_page2.py", ["every_home"]),
                        ("3.10", "tools/nlpp/image/home_page2.py", ["fonts"])],
         after=["nlpp_img"], peak_mb=1100,
         what="the home menu's page 2: EVERY's home, the label font -> work/cards/home_page2_mock"),
    Step("arcade_mot", [("3.10", "tools/arcade/arcade_mot.py", ["batch"])],
         after=["nlpp_img", "consts", "arcade_scripts"],
         what="the arcade motions converted -> work/arcade/mot (build_all's stage arcade/mot)"),
    Step("today_bg", [("3.10", "tools/arcade/today_assets.py", ["bg"]), ("3.10", "tools/arcade/today_assets.py", ["wallpaper"])],
         peak_mb=750, what="the today backgrounds and wallpaper -> work/arcade/today/bg"),
    Step("every_streams", [("3.10", "tools/every/sound/every_sounds.py", ["streams", "--girls", "kby"])],
         after=["every_sounds_extract"], what="EVERY's sounds as streams"),
    Step("every_head_rig", [[("3.10", HEAD, ["rig+hairs+rank_donors", g]) for g in GIRLS]], peak_mb=900,
         after=["nlpp_img", "faces", "every_head_dump"],
         what="face rigs, hair lists, field donors -> work/nlpp/every_head"),
    Step("outfit_packs", outfit_converts(),
         after=["nlpp_img", "outfit_dump"], peak_mb=950, what="the new parts' packs -> work/nlpp/dlc/fashion"),
    Step("every_compare", [("3.10", "tools/every/dlc/compare_every.py", [])],
         after=["consts", "every_scripts"],
         what="EVERY scripts against NLPP's -> work/nlpp/build/every_compare.json"),
    Step("today_talk", [("3.10", "tools/arcade/today_to_nlpp.py", [])],
         after=["sdp_names", "arcade_mot"], what="the arcade's 今日は何の日 as NLPP scripts and clips"),
    Step("date_talk", [("3.10", "tools/arcade/date_talk_to_nlpp.py", [])],
         after=["sdp_names", "lpac_strings", "nlpp_src", "arcade_mot"],
         what="the arcade's date talks as NLPP scripts and clips"),
    Step("every_voices", [("3.10", "tools/every/sound/every_voices.py", [])],
         after=["lipsync_model", "every_voice_ogg", "every_compare", "today_talk", "date_talk"],
         what="the Ex voice bank and lip data -> work/nlpp/dlc/every"),
    Step("every_dlc", [("3.10", "tools/every/dlc/build_every_dlc.py", [])],
         after=["every_voices"], what="EVERY's talks as NLPP scripts -> work/nlpp/dlc/every/romfs"),
    Step("arcade_dlc", [("3.10", "tools/arcade/build_arcade_dlc.py", [])],
         after=["today_bgm", "today_bg", "every_voices"], what="-> work/nlpp/dlc/arcade/romfs"),
    Step("dlc_hooks", [("3.10", "tools/every/dlc/dlc_hooks.py", [])],
         after=["every_dlc"], what="-> work/nlpp/dlc/hooks/romfs"),
    Step("comm_reactions", [("3.10", "tools/every/comm/date_command_reactions.py", ["gen"])],
         after=["masters", "every_dlc"], what="-> work/nlpp/dlc/comm/cmd_react_extra.tsv"),
    Step("comm", [("3.10", "tools/every/comm/every_comm.py", ["build"])],
         after=["comm_reactions"], what="the comm sessions -> work/nlpp/dlc/comm/romfs"),
    Step("card_voices", [("3.10", "tools/every/card/card_voices.py", ["plan"]),
                         [("3.10", "tools/every/card/card_voices.py", ["streams", str(k), "4"]) for k in range(4)],
                         ("3.10", "tools/every/card/card_voices.py", ["enable"])],
         after=["masters"], what="the card voices as streams -> work/nlpp/dlc/card_voices"),
]


def arg(a):
    return W(*a[5:].split("/")) if isinstance(a, str) and a.startswith("work:") else a


def fp_path(name):
    return W("ingest", "derive", name + ".json")


def load_fp(name):
    try:
        with open(fp_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def tools_of(cache, step):
    """the step's tool sources: its scripts' import closure and the process they run in (tools/build/traced_run.py and its trace, which also fixes the order of folder listings)."""
    mods = sorted({os.path.splitext(os.path.basename(c[1]))[0] for c in step.flat()} | {"traced_run"})
    return cache.tool_closure(mods)


def definition(step):
    """sha1 of what the step runs and declares."""
    d = [step.commands, list(step.outputs), list(step.inputs), sorted(step.env.items())]
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()


def owned_files(step):
    out = []
    for rel in step.outputs:
        p = W(*rel.split("/"))
        if os.path.isdir(p):
            out += [os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs]
        elif os.path.isfile(p):
            out.append(p)
    return out


def stale(cache, step, tools):
    """why the step must run ([] when it is current)."""
    fp = load_fp(step.name)
    if fp is None:
        return ["never ran"]
    why = []
    if fp.get("step") != definition(step):
        why.append("step definition changed")
    if fp.get("tools") != tools:
        changed = sorted(os.path.basename(k) for k in set(tools) | set(fp.get("tools", {}))
                         if tools.get(k) != fp.get("tools", {}).get(k))
        why.append("tools changed (%s)" % ", ".join(changed[:4]))
    if why:
        return why
    bad = [n for n, (kind, state) in fp.get("inputs", {}).items()
           if cache._input_state(trace_io.path(n), kind) != state]
    if bad:
        why.append("%d inputs changed (%s)" % (len(bad), bad[0]))
    gone = [n for n, sha in fp.get("outputs", {}).items() if cache.file_state(trace_io.path(n)) != sha]
    if gone:
        why.append("%d outputs changed or missing (%s)" % (len(gone), gone[0]))
    return why


def journal_path(name, k=None):
    """the paths a running step's tools have written so far (left behind when the run was stopped)."""
    return fp_path(name) + ".writing" + ("" if k is None else ".%d" % k)


def journals(name):
    folder = os.path.dirname(fp_path(name))
    stem = os.path.basename(journal_path(name))
    if not os.path.isdir(folder):
        return []
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f == stem or f.startswith(stem + ".")]


def remove_previous(cache, step, log):
    """the files the step's previous run wrote: the ones its fingerprint lists, the ones the journal of a stopped run lists, and every file under its declared outputs (a tool that skips what exists would otherwise keep a stopped run's files)."""
    fp = load_fp(step.name)
    previous = [trace_io.path(name) for name in (fp or {}).get("outputs", {})]
    for jp in journals(step.name):
        with open(jp, encoding="utf-8") as f:
            previous += [p for p in f.read().splitlines() if p]
    work = os.path.join(trace_io.norm(local_paths.WORK), "")
    n = 0
    for p in previous + owned_files(step):
        if trace_io.norm(p).startswith(work) and os.path.isfile(p):
            os.remove(p)
            n += 1
    for p in [fp_path(step.name)] + journals(step.name):
        if os.path.exists(p):
            os.remove(p)
    if n:
        log("   %d files of the previous run removed" % n)
    cache.forget(previous)


def run_step(cache, step, log, force=False, slots=None):
    slots = slots or parallel.Slots(PROCESSES)
    tools = tools_of(cache, step)
    why = ["forced"] if force else stale(cache, step, tools)
    if not why:
        log("= derive/%s (current)" % step.name)
        return False
    log("> derive/%s: %s" % (step.name, "; ".join(why[:3])))
    t0 = time.time()
    remove_previous(cache, step, log)
    read, listed, written, peak = set(), set(), set(), 0
    ignore = [W("ingest"), W("build_cache")]
    os.makedirs(os.path.dirname(fp_path(step.name)), exist_ok=True)
    k = 0
    for item in step.commands:
        group = item if isinstance(item, list) else [item]
        jobs = {}
        for python, script, args in group:
            def job(python=python, script=script, args=args, jp=journal_path(step.name, k)):
                lines = log if len(group) == 1 else (
                    lambda line, label=" ".join(map(str, args)): log("[%s] %s" % (label, line)))
                with slots.hold(step.peak_mb):
                    return tool_run.run(python, script, [arg(a) for a in args], lines, env=step.env, ignore=ignore,
                                        journal=jp)
            jobs[k] = ((), job)
            k += 1
        try:
            traces = list(parallel.graph(jobs).values())
        except tool_run.ToolError as e:
            raise DeriveError("derive/%s: %s" % (step.name, e))
        for tr in traces:
            read |= set(trace_io.kept(tr["read"]))
            listed |= set(trace_io.kept(tr["listed"]))
            peak = max(peak, tr.get("peak_mb") or 0)
            written |= set(tr["written"])
    work = os.path.join(trace_io.norm(local_paths.WORK), "")
    outs = {trace_io.norm(p) for p in written if os.path.isfile(p)} | {trace_io.norm(p) for p in owned_files(step)}
    cache.forget(outs)
    outside = sorted(p for p in outs if not p.startswith(work))
    if outside:
        raise DeriveError("derive/%s wrote outside the work folder: %s" % (step.name, outside[0]))
    inputs = {}
    declared = (arg(x) for x in step.inputs)
    for p in sorted(read | {trace_io.norm(x if os.path.isabs(x) else os.path.join(ROOT, x)) for x in declared}):
        if p not in outs:
            inputs[trace_io.name(p)] = ["read", cache._input_state(p, "read")]
    for p in sorted(listed):
        if p not in outs:
            inputs[trace_io.name(p)] = ["list", cache._input_state(p, "list")]
    fp = {"step": definition(step), "tools": tools, "inputs": inputs, "outputs": {trace_io.name(p): cache.file_state(p) for p in sorted(outs)},
          "seconds": round(time.time() - t0, 1), "peak_mb": peak, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    os.makedirs(os.path.dirname(fp_path(step.name)), exist_ok=True)
    with open(fp_path(step.name) + ".tmp", "w", encoding="utf-8") as f:
        json.dump(fp, f, indent=0, sort_keys=True)
    os.replace(fp_path(step.name) + ".tmp", fp_path(step.name))
    for jp in journals(step.name):
        os.remove(jp)
    log("< derive/%s: %.1f s, %d files written, %d inputs, peak %d MB"
        % (step.name, fp["seconds"], len(outs), len(inputs), peak))
    return True


def run_all(cache, log=print, only=None, force=False):
    """every step (only: these names), each once the steps it waits for are current."""
    steps, lock = [], threading.Lock()
    for step in STEPS:
        if only and step.name not in only:
            continue
        if step.dev and not dev_checks.on():
            log("- derive/%s (a developer's check: --dev-checks)" % step.name)
            continue
        steps.append(step)
        tools_of(cache, step)
    slots = parallel.Slots(PROCESSES)

    def job(step):
        def lines(text):
            with lock:
                log(text if text[:2] in ("> ", "< ", "= ") else "%-18s %s" % (step.name, text.strip()))
        return lambda: run_step(cache, step, lines, force, slots)

    waits = {s.name: s.after for s in STEPS}
    with cache.listings():
        done = parallel.graph({s.name: (upstream(s.name, waits), job(s)) for s in steps})
    ran = [s.name for s in steps if done[s.name]]
    if ran:
        check_after(log)
    return ran


def upstream(name, waits):
    """every step `name` waits for, directly or through others."""
    seen, todo = set(), list(waits[name])
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += waits[n]
    return seen


def check_after(log=print):
    """the steps whose fingerprints show that they read a file, or listed a folder, of a step they do not wait for (one of the two may then have run first): a warning, an error with the developer's checks."""
    fps = {s.name: load_fp(s.name) for s in STEPS}
    waits = {s.name: s.after for s in STEPS}
    maker, folders = {}, {}
    for name, fp in fps.items():
        for p in (fp or {}).get("outputs", {}):
            maker[p] = name
            while "/" in p:
                p = p.rsplit("/", 1)[0]
                if name in folders.setdefault(p, set()):
                    break
                folders[p].add(name)
    bad = []
    for name, fp in fps.items():
        up = upstream(name, waits)
        met = set()
        for p, (kind, _) in (fp or {}).get("inputs", {}).items():
            met |= folders.get(p, set()) if kind == "list" else {maker[p]} if p in maker else set()
        bad += ["%s reads %s's files" % (name, m) for m in sorted(met - up - {name}) if name not in upstream(m, waits)]
    if bad and dev_checks.on():
        raise DeriveError("steps that do not wait for what they read (Step.after): %s" % "; ".join(bad))
    for b in bad:
        log("WARNING: derive: %s and does not wait for it" % b)


def open_cache(log=print):
    """the cache whose file hashes and tool closures the steps use (its stage records stay unused)."""
    import build_cache
    return build_cache.Cache(out=W("ingest", "derive"), log=log)


def main(argv):
    """py tools/build/ingest/derive.py [STEP ...] [--force] [--dev-checks] [--list]."""
    if "--dev-checks" in argv:
        dev_checks.turn_on()
    if "--list" in argv:
        for s in STEPS:
            fp = load_fp(s.name)
            print("%-22s %-8s %s" % (s.name, "%.0f s" % fp["seconds"] if fp else "-", s.what))
        return 0
    only = [a for a in argv if not a.startswith("--")]
    bad = [a for a in only if a not in {s.name for s in STEPS}]
    if bad:
        print("unknown step: %s (--list)" % ", ".join(bad))
        return 1
    try:
        with open_cache() as cache:
            run_all(cache, only=only or None, force="--force" in argv)
    except DeriveError as e:
        print("ERROR:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
