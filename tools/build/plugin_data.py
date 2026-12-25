# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The plugin's data files, as stages of the build cache."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.append(os.path.dirname(HERE))
import tool_dirs
import local_paths
import dev_checks
import parallel
import tool_run
import trace_io

GEN = "plugin/tools/gen/"
TABLES = ("album_detail", "camext", "cards_ui", "cmode_ui", "comm", "comm_cmd_react", "comm_entry", "comm_layout",
          "coord_ui", "date_talk", "date_ui", "fashion_ui", "growth", "growth_ui", "home_ui", "osd_ui", "plan_ui",
          "school", "school_cardpop", "school_cmdsel", "school_info", "school_intr", "school_kind", "school_place",
          "school_roundfx", "school_ui", "texts", "today_camera", "today_layout", "weekly_icons")
RELEASE_TABLES = os.path.join(ROOT, "plugin", "lpdlc_release.tables.json")
DERIVED_TABLES = ("comm_cmd_react.inc", "date_talk.inc")
SD_LEFT_OUT = ("ui/sms_ui.pak",)
OUT_DIRS = ("ui", "cards", "gen")
JOBS = 4
LOAD = {"growth_ui": (1400, 1951), "school_ui": (700, 2365), "coord_ui": (1200, 1400), "fashion_ui": (350, 2139),
        "gacha_book": (200, 1225), "cards_ui": (200, 1300), "date_ui": (55, 1649), "roundfx_ui": (30, 1272)}
PARTS = {"growth_ui": 1100, "coord_ui": 1100, "school_ui": 1100}
PARTS_MAX = 6


class PluginDataError(Exception):
    pass


class Gen:
    """a stage: commands [(python, script relative to the repo, [args])]."""

    def __init__(self, name, commands, deps=(), inputs=()):
        self.name, self.commands, self.deps, self.inputs = name, commands, tuple(deps), tuple(inputs)
        self.seconds, self.peak_mb = LOAD.get(name, (30, 1200))


def g(name, script, args=(), python="3.7", deps=(), inputs=()):
    return Gen(name, [(python, script, list(args))], deps, inputs)


GENS = [
    g("font", GEN + "gen_font.py", python="3.10"),
    g("texts", GEN + "gen_texts.py", deps=["font"]),
    g("growth", GEN + "gen_growth.py"),
    g("school", GEN + "gen_school.py"),
    g("comm", GEN + "gen_comm.py"),
    g("comm_ui", GEN + "gen_comm_ui.py", deps=["comm"]),
    g("osd_ui", GEN + "gen_osd_ui.py", deps=["comm_ui"]),
    g("cards_ui", GEN + "gen_cards_ui.py"),
    g("gacha_ui", GEN + "gen_gacha_ui.py"),
    Gen("gacha_book", [("3.7", GEN + "gacha_book.py", ["preview"]), ("3.7", GEN + "gacha_book.py", ["pack"])]),
    g("album_detail", GEN + "gen_album_detail.py"),
    g("plan_ui", GEN + "gen_plan_ui.py"),
    g("date_ui", GEN + "gen_date_ui.py"),
    g("growth_ui", GEN + "gen_growth_ui.py", deps=["growth", "cards_ui"]),
    g("school_ui", GEN + "gen_school_ui.py", deps=["school", "cards_ui"]),
    g("cardpop_ui", GEN + "gen_cardpop_ui.py", deps=["cards_ui"]),
    g("cmdsel_ui", GEN + "gen_cmdsel_ui.py"),
    g("roundfx_ui", GEN + "gen_roundfx_ui.py"),
    g("kind_ui", GEN + "gen_kind_ui.py"),
    g("school_info", GEN + "gen_school_info.py"),
    g("weekly_icons", GEN + "gen_weekly_icons.py"),
    g("boot", GEN + "gen_boot.py"),
    g("interrupt", "plugin/tools/mock/interrupt_mock.py", ["--bake", "WP"]),
    g("fashion_ui", GEN + "gen_fashion_ui.py"),
    g("coord_ui", GEN + "gen_coord_ui.py", deps=["fashion_ui"]),
    g("today", GEN + "gen_today.py", python="3.10",
      inputs=["arcade:data/graphic/tex_today.bin", "work:tools/bemaniutils/.fetched"]),
    g("today_pak", GEN + "today_pak.py", deps=["today"]),
    g("today_camera", GEN + "gen_today_camera.py"),
    g("camext", "tools/nlpp/model/room3d.py", ["plugin-cameras"], python="3.10"),
]


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _input(a):
    if a.startswith("work:"):
        return os.path.join(local_paths.WORK, *a[5:].split("/"))
    if a.startswith("arcade:"):
        return os.path.join(local_paths.ARCADE, *a[7:].split("/"))
    return a


def _closure(gen, by_name):
    seen, todo = set(), list(gen.deps)
    while todo:
        d = todo.pop()
        if d not in seen:
            seen.add(d)
            todo += by_name[d].deps
    return seen


class Reads:
    """stands in for the cache while a stage's tools run in a process of their own: keeps what they report."""

    def __init__(self):
        self.calls = []

    def add_inputs(self, read=(), listed=(), peak_mb=None):
        self.calls.append([sorted(read), sorted(listed), peak_mb])


def parts_of(gen):
    """how many parts draw gen's pictures: what the memory free now and the processors hold (1: the stage alone)."""
    if gen.name not in PARTS:
        return 1
    room = (parallel.free_mb() - parallel.RESERVE_MB) // PARTS[gen.name]
    n = min(PARTS_MAX, room, (os.cpu_count() or 1) // 2)
    return n if n > 1 else 1


def drawing(out, gen):
    """the file that is there from the start of a stage of PARTS until its parts are done."""
    return os.path.join(out, "plugin_logs", gen.name + ".drawing")


def draw_parts(gen, scratch, env, reads, log):
    """the stage's tool once per part, side by side -> (the writing run's environment, their traces)."""
    n = parts_of(gen)
    if n == 1:
        return env, []
    (python, script, args), = gen.commands
    kept = os.path.join(scratch, "parts")
    os.makedirs(kept)
    wp, jobs = env["LPDLC_WP"], []
    for k in range(n):
        own = os.path.join(scratch, "part%d" % k)
        os.makedirs(own)
        e = dict(env, LPDLC_SCRATCH=own, LPDLC_PARTS_DIR=kept, LPDLC_PART="%d/%d" % (k, n))
        jobs.append(("part %d/%d" % (k + 1, n), PARTS[gen.name], lambda part_log, e=e: tool_run.run(
            python, script, [wp if a == "WP" else a for a in args], part_log, cache=reads, env=e, ignore=[scratch])))
    traces = parallel.run(jobs, log, limit=n)
    wrote = sorted({p for t in traces for p in t["written"]})
    if wrote:
        raise PluginDataError("plugin/%s: a part wrote %s" % (gen.name, wrote[0]))
    return dict(env, LPDLC_PARTS_DIR=kept, LPDLC_PARTS=str(n)), traces


def run_tools(gen, out, log):
    """the stage's commands -> {'read', 'written': paths, 'inputs': the calls of Cache.add_inputs}."""
    wp = os.path.join(out, "plugin")
    scratch = os.path.join(out, "plugin_scratch", gen.name)
    if os.path.isdir(scratch):
        shutil.rmtree(scratch)
    os.makedirs(scratch)
    env = {"LPDLC_WP": wp, "LPDLC_SCRATCH": scratch}
    reads, read, written = Reads(), set(), set()
    env, traces = draw_parts(gen, scratch, env, reads, log)
    if os.path.exists(drawing(out, gen)):
        os.remove(drawing(out, gen))
    for tr in traces:
        read |= {_norm(p) for p in tr["read"]}
    for python, script, args in gen.commands:
        tr = tool_run.run(python, script, [wp if a == "WP" else a for a in args], log, cache=reads, env=env,
                          ignore=[scratch] if traces else ())
        read |= {_norm(p) for p in tr["read"]} - written
        written |= {_norm(p) for p in tr["written"]}
    shutil.rmtree(scratch)
    return {"read": sorted(read), "written": sorted(written), "inputs": reads.calls}


def undeclared(gen, read, out, results):
    """the stages outside gen's deps whose files it read."""
    wp = os.path.join(out, "plugin")
    deps = _closure(gen, {x.name: x for x in GENS}) | {gen.name}
    producer = {_norm(os.path.join(wp, *rel.split("/"))): name for name, files in results.items() for rel in files}
    return sorted({producer[p] for p in read if p in producer} - deps)


def fail_undeclared(gen, bad):
    if bad:
        raise PluginDataError("plugin/%s reads the files of %s: add them to its deps (tools/build/plugin_data.py)"
                              % (gen.name, ", ".join(bad)))


def stage_of(gen, results):
    """the stage's name, key, tool modules and declared inputs, as the cache takes them."""
    deps = _closure(gen, {x.name: x for x in GENS})
    key = [gen.commands, {d: results[d] for d in sorted(deps)}] + (["dev checks"] if dev_checks.on() else [])
    mods = sorted({os.path.splitext(os.path.basename(s))[0] for _, s, _ in gen.commands})
    return "plugin/" + gen.name, key, mods, [_input(a) for a in gen.inputs]


def is_cached(gen, cache, results):
    name, key, mods, inputs = stage_of(gen, results)
    entry = None if cache.clean else cache._load_entry(cache._entry_path(name, key, mods, inputs)[1])
    return entry is not None and all(cache._input_state(trace_io.path(p), kind) == state
                                     for p, (kind, state) in entry["inputs"].items())


def run_gen(gen, out, cache, results, tools, reads):
    """one stage, its tools' run already done (tools; None: its entry is valid) -> {path under OUT/plugin: sha1} of the files it wrote under ui/, cards/, gen/."""
    wp = os.path.join(out, "plugin")

    def run():
        t = tools if tools is not None else run_tools(gen, out, cache.log)
        for read, listed, peak in t["inputs"]:
            cache.add_inputs(read, listed, peak)
        fail_undeclared(gen, undeclared(gen, t["read"], out, results))
        reads[gen.name] = t["read"]
        files = {}
        for p in t["written"]:
            rel = os.path.relpath(p, _norm(wp)).replace(os.sep, "/")
            if rel.split("/")[0] in OUT_DIRS and os.path.isfile(p):
                files[rel] = _sha1(p)
        return files

    name, key, mods, inputs = stage_of(gen, results)
    return cache.run(name, run, key=key, modules=mods, inputs=inputs,
                     outputs=lambda files: [os.path.join(wp, *rel.split("/")) for rel in files])


def committed_mb(pid):
    """the memory the process and the ones it started have committed now."""
    import psutil
    try:
        p = psutil.Process(pid)
        return sum(q.memory_info().vms for q in [p] + p.children(recursive=True)) // (1 << 20)
    except psutil.Error:
        return 0


def fits(gen, running):
    """the free memory holds gen's peak, what the running stages may still take of theirs, and the reserve."""
    still = sum(max(0, g.peak_mb - committed_mb(p.pid)) for p, g, _, _ in running.values())
    return parallel.free_mb() - still >= gen.peak_mb + parallel.RESERVE_MB


def chain_seconds(gen):
    """gen's seconds and those of the longest chain of stages that wait for it."""
    return gen.seconds + max([chain_seconds(x) for x in GENS if gen.name in x.deps] or [0])


def run_all(out, cache, log, results):
    """the stages, each as soon as its deps are done, up to JOBS at once while the memory lasts (a process of its own per stage, so that no thread of this one opens files while a stage is traced)."""
    todo, running, reads, writer = sorted(GENS, key=lambda x: -chain_seconds(x)), {}, {}, {}
    logs = os.path.join(out, "plugin_logs")
    os.makedirs(logs, exist_ok=True)
    for d in OUT_DIRS:
        os.makedirs(os.path.join(out, "plugin", d), exist_ok=True)
    try:
        while todo or running:
            for name in [n for n, (p, _, _, _) in running.items() if p.poll() is not None]:
                p, gen, base, t0 = running.pop(name)
                p.log.close()
                with open(base + ".log", encoding="utf-8", errors="replace") as f:
                    lines = f.read().splitlines()
                for line in lines:
                    log("   [%s] %s" % (name, line))
                if p.returncode != 0:
                    raise PluginDataError("plugin/%s: %s" % (name, " / ".join(lines[-3:])))
                with open(base + ".json", encoding="utf-8") as f:
                    tools = json.load(f)
                for f in tools["written"]:
                    if writer.setdefault(f, name) != name:
                        log("  WARNING: %s is written by plugin/%s and plugin/%s" % (f, writer[f], name))
                results[name] = run_gen(gen, out, cache, results, tools, reads)
                log("  plugin/%s took %.1f s" % (name, time.time() - t0))
            ready = [x for x in todo if all(d in results for d in x.deps)]
            for gen in ready:
                if is_cached(gen, cache, results):
                    results[gen.name] = run_gen(gen, out, cache, results, None, reads)
                    todo.remove(gen)
                    break
                if any(os.path.exists(drawing(out, x)) for _, x, _, _ in running.values()):
                    continue
                if gen.name in PARTS and running:
                    time.sleep(1.0)
                    break
                if running and (len(running) >= JOBS or not fits(gen, running)):
                    continue
                base = os.path.join(logs, gen.name)
                for ext in (".json", ".log"):
                    if os.path.exists(base + ext):
                        os.remove(base + ext)
                if gen.name in PARTS:
                    with open(drawing(out, gen), "w"):
                        pass
                f = open(base + ".log", "w", encoding="utf-8")
                p = subprocess.Popen([sys.executable, "-u", "-X", "utf8", os.path.abspath(__file__), "run-tools", out,
                                      gen.name, base + ".json"], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
                p.log = f
                running[gen.name] = (p, gen, base, time.time())
                todo.remove(gen)
                log("  plugin/%s started (%d at once)" % (gen.name, len(running)))
                break
            else:
                if running:
                    time.sleep(1.0)
    finally:
        for p, _, _, _ in running.values():
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
            else:
                p.kill()
    for gen in GENS:
        if gen.name in reads:
            fail_undeclared(gen, undeclared(gen, reads[gen.name], out, results))


def copy_derived_tables(out, cache, log):
    """the tables ingest's steps wrote into the work folder's plugin/gen -> OUT/plugin/gen."""
    src_dir = os.path.join(local_paths.WORK, "plugin", "gen")
    dst_dir = os.path.join(out, "plugin", "gen")

    def run():
        files = {}
        os.makedirs(dst_dir, exist_ok=True)
        for fn in DERIVED_TABLES:
            src = os.path.join(src_dir, fn)
            if not os.path.isfile(src):
                raise PluginDataError("%s is missing: run `build_all.py ingest` (its derived steps)" % src)
            shutil.copyfile(src, os.path.join(dst_dir, fn))
            files["gen/" + fn] = _sha1(src)
        return files
    return cache.run("plugin/derived_tables", run, inputs=[os.path.join(src_dir, fn) for fn in DERIVED_TABLES],
                     outputs=lambda files: [os.path.join(out, "plugin", *rel.split("/")) for rel in files])


def sd_files(results):
    """{path under sdmc:/lpdlc: path under OUT/plugin} of the packs the release installs."""
    out = {}
    for files in results.values():
        for rel in files:
            top = rel.split("/")[0]
            if top in ("ui", "cards") and rel not in SD_LEFT_OUT:
                out[rel] = rel
    if "gen/growth.bin" in {r for files in results.values() for r in files}:
        out["cards/growth.bin"] = "gen/growth.bin"
    return out


def assemble(out, results, log):
    """OUT/sdmc/lpdlc/{ui,cards} = this build's packs."""
    import build_all
    sys.path.insert(0, os.path.join(ROOT, "plugin", "tools", "check"))
    import data_manifest
    sd = os.path.join(out, "sdmc", "lpdlc")
    want = sd_files(results)
    copied = 0
    for rel, src in sorted(want.items()):
        copied += build_all.sync_file(os.path.join(out, "plugin", *src.split("/")), os.path.join(sd, *rel.split("/")))
    stale = []
    for top in ("ui", "cards"):
        for r, _, fs in os.walk(os.path.join(sd, top)):
            for f in fs:
                rel = os.path.relpath(os.path.join(r, f), sd).replace(os.sep, "/")
                if rel not in want:
                    os.remove(os.path.join(r, f))
                    stale.append(rel)
    data_manifest.write(sd, log)
    log("sdmc/lpdlc: %d data files (%d copied, %d stale removed%s)" % (
        len(want), copied, len(stale), (": " + ", ".join(stale[:8])) if stale else ""))
    return want


def table_hashes(out):
    gen = os.path.join(out, "plugin", "gen")
    return {n + ".inc": _sha1(os.path.join(gen, n + ".inc")) for n in TABLES if os.path.isfile(os.path.join(gen, n + ".inc"))}


def check_tables(out, log):
    """this build's tables against the prebuilt plugin's (RELEASE_TABLES)."""
    have = table_hashes(out)
    missing = [n + ".inc" for n in TABLES if n + ".inc" not in have]
    if missing:
        raise PluginDataError("tables missing from %s: %s" % (os.path.join(out, "plugin", "gen"), ", ".join(missing)))
    if not os.path.isfile(RELEASE_TABLES):
        log("tables: %d (no %s to check them against)" % (len(have), os.path.relpath(RELEASE_TABLES, ROOT)))
        return have
    want = json.load(open(RELEASE_TABLES, encoding="utf-8"))["tables"]
    diff = sorted(n for n in set(want) | set(have) if want.get(n) != have.get(n))
    if diff:
        raise PluginDataError("the data does not fit the prebuilt plugin: tables %s differ from %s"
                              % (", ".join(diff), os.path.relpath(RELEASE_TABLES, ROOT)))
    log("tables: the %d tables are the prebuilt plugin's" % len(have))
    return have


def build(out, cache, log=print):
    """every stage, then the SD folder."""
    log("== plugin data")
    results = {"derived_tables": copy_derived_tables(out, cache, log)}
    run_all(out, cache, log, results)
    results = {n: results[n] for n in ["derived_tables"] + [x.name for x in GENS]}
    assemble(out, results, log)
    check_tables(out, log)
    return results


def main(argv):
    if len(argv) == 2 and argv[0] == "tables":
        tables = table_hashes(argv[1])
        missing = [n for n in TABLES if n + ".inc" not in tables]
        if missing:
            print("ERROR: tables missing: %s" % ", ".join(missing))
            return 1
        with open(RELEASE_TABLES, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"note": "the tables plugin/lpdlc_release.3gx was compiled with (tools/build/plugin_data.py)",
                       "tables": tables}, f, indent=1, sort_keys=True)
            f.write("\n")
        print("%s: %d tables" % (RELEASE_TABLES, len(tables)))
        return 0
    if len(argv) == 4 and argv[0] == "run-tools":
        try:
            t = run_tools(next(x for x in GENS if x.name == argv[2]), argv[1], print)
        except tool_run.ToolError as e:
            print("ERROR: %s" % e)
            return 1
        with open(argv[3], "w", encoding="utf-8") as f:
            json.dump(t, f)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
