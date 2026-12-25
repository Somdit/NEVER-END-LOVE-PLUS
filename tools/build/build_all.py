# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""One build of the complete mod."""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
for _d in ("nlpp", "editor", "tts"):
    _p = os.path.join(TOOLS, _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)
ARCADE = os.path.join(TOOLS, "arcade")
if ARCADE not in sys.path:
    sys.path.append(ARCADE)
for _p in (HERE, TOOLS):
    if _p not in sys.path:
        sys.path.append(_p)
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
try:
    import synthetic
    import exbank
except ImportError:
    synthetic = exbank = None
import nlpscript as ns


def arcade_module(name):
    """a module of tools/arcade, imported with tools/arcade's common.py."""
    if name in sys.modules:
        return sys.modules[name]
    import importlib
    saved = sys.modules.pop("common", None)
    sys.path.insert(0, ARCADE)
    try:
        return importlib.import_module(name)
    finally:
        sys.path.remove(ARCADE)
        sys.modules.pop("common", None)
        if saved is not None:
            sys.modules["common"] = saved


def package():
    return arcade_module("today_package")

WORK = local_paths.WORK
OUT = os.path.join(WORK, "build", "full")
EDITOR = os.path.join(WORK, "editor")
PROJECTS = os.path.join(EDITOR, "projects")
ENABLED = os.path.join(EDITOR, "enabled_projects.json")
TID = "00040000000F4E00"
AZAHAR = os.path.join(os.environ["APPDATA"], "Azahar") if os.environ.get("APPDATA") else None
MOD_DIR = os.path.join(AZAHAR, "load", "mods", TID) if AZAHAR else None
AZAHAR_LPDLC = os.path.join(AZAHAR, "sdmc", "lpdlc") if AZAHAR else None
SD_REL = os.path.join("sdmc", "lpdlc")
SD_FILES = ("parts.bin", "every_head.cfg")
LIST = "build_files.txt"
OLD_LISTS = ("dlc_files.txt", "editor_files.txt")
OLD_STATE = "editor_install.json"
LUMA_LIST = "luma_files.txt"
TBIN_REC = 5379
TOTAL_TBIN_BUDGET = 32 * 1024
VARIANTS = ("script", "NLP_01", "NLP_02")
EX_BANK = (os.path.join("romfs", "SoundEx", "Siren14VoiceEx.spp"), os.path.join("romfs", "SoundEx", "Siren14VoiceEx.bin"),
           os.path.join("romfs", "SoundEx", "Siren14VoiceEx.dpb"),
           os.path.join("romfs", "SystemData", "Lipsync", "lipsync_jpn_ex.lip"))
IMG_REL = os.path.join("romfs", "img.bin")
IPS_REL = os.path.join("exefs", "code.ips")


class BuildError(Exception):
    pass


def _sha1(b):
    return hashlib.sha1(b).hexdigest()


CODE_BIN_SHA256 = "a83d349d0a000a127f93f743c038921903a2aae111b4b9005aadd446324ab890"


def nlpp_code_bin():
    """NLPP's code.bin ($NLPP_CODE_BIN): required, and it must be the v1.0 file."""
    path = local_paths.CODE_BIN
    if not os.path.isfile(path):
        raise BuildError("NLPP's code.bin is missing: %s (set NLPP_CODE_BIN)" % path)
    data = open(path, "rb").read()
    if hashlib.sha256(data).hexdigest() != CODE_BIN_SHA256:
        raise BuildError("%s is not NLPP JPN v1.0's code.bin (sha256 %s)" % (path, CODE_BIN_SHA256))
    return data


def file_sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def project_names():
    return sorted(f[:-5] for f in os.listdir(PROJECTS) if f.endswith(".json")) if os.path.isdir(PROJECTS) else []


def enabled_projects():
    try:
        return list(json.load(open(ENABLED, encoding="utf-8")).get("projects", []))
    except (OSError, ValueError):
        return []


def set_enabled(names):
    names = [n for n in dict.fromkeys(names) if n]
    missing = [n for n in names if n not in project_names()]
    if missing:
        raise BuildError("no such editor project: %s" % ", ".join(missing))
    os.makedirs(EDITOR, exist_ok=True)
    tmp = ENABLED + ".tmp"
    json.dump({"projects": names, "note": "editor projects in the full build (tools/build/build_all.py)"},
              open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, ENABLED)
    return names


def load_project(name):
    return json.load(open(os.path.join(PROJECTS, name + ".json"), encoding="utf-8"))


class Plan:
    """rel path (under the output root) -> (source path, origin)."""

    def __init__(self, log):
        self.files = {}
        self.log = log
        self.same = []
        self.overridden = []

    def add(self, rel, src, origin, override=False):
        rel = os.path.normpath(rel)
        if rel in self.files and override:
            self.overridden.append((rel, self.files[rel][0], self.files[rel][1], origin))
        if rel in self.files and not override:
            psrc, porig = self.files[rel]
            if os.path.normcase(os.path.abspath(psrc)) == os.path.normcase(os.path.abspath(src)):
                return
            if os.path.getsize(psrc) == os.path.getsize(src) and file_sha1(psrc) == file_sha1(src):
                self.same.append((rel, porig, origin))
                return
            raise BuildError("%s comes from %s and from %s with different contents" % (rel, porig, origin))
        self.files[rel] = (src, origin)

    def add_tree(self, root, prefix, origin, override=False):
        for r, _, fs in os.walk(root):
            for f in sorted(fs):
                p = os.path.join(r, f)
                self.add(os.path.join(prefix, os.path.relpath(p, root)), p, origin, override)

    def check_overrides(self, log):
        """an override of a compiled script (.sbin2) must keep every `call` target of the file it replaces: a hook another step put into a shared program (dlc_hooks.py's murmur picker, the 今日は何の日 call ...) must not get lost -> BuildError."""
        bad = []
        for rel, old, old_origin, origin in self.overridden:
            if not rel.endswith(".sbin2"):
                continue
            lost = sorted(script_calls(old) - script_calls(self.files[rel][0]))
            if lost:
                bad.append("%s (%s over %s) loses calls %s" % (rel, origin, old_origin, ", ".join(lost)))
        n = sum(1 for o in self.overridden if o[0].endswith(".sbin2"))
        log("overridden scripts: %d, every call target kept: %s" % (n, not bad))
        if bad:
            raise BuildError("hooks lost in overridden scripts:\n  " + "\n  ".join(bad))


def script_calls(path):
    """the `call` targets (callscr keys, by name) of a compiled .sbin2 bundle."""
    import struct
    import nlpscript as ns
    out = set()
    for _, blk in ns.read_bundle(path).records:
        for _, op, w in ns.iter_code(ns.Sob2.parse(blk).code):
            if op == 0x16:
                out.add(ns.key_name(struct.pack(">4H", *w)))
    return out


def sync_file(src, dst):
    """copy src to dst unless dst already holds it: same size and modification time (copy2 keeps the time), or for files up to 64 MB the same bytes."""
    if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dst)):
        return False
    try:
        a, b = os.stat(src), os.stat(dst)
        if a.st_size == b.st_size:
            if int(a.st_mtime) == int(b.st_mtime):
                return False
            if a.st_size <= 64 << 20 and open(src, "rb").read() == open(dst, "rb").read():
                os.utime(dst, (a.st_atime, a.st_mtime))
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    return True


def check_projects(projects, log):
    """each project's own checks (build.check_project: stems, 检查 rules) plus the merge rules: stems and flags unique across the projects and the package."""
    import build as eb
    import codegen
    import event_test
    import vr_adapt
    for p in projects:
        eb.check_project(p, log, label=p.get("name"))
    stems = {}
    for p in projects:
        for g, s in codegen.settings(p)["stems"].items():
            if any(sc.get("girl") == g and not sc.get("disabled") for sc in p.get("scenes", ())):
                if s in stems:
                    raise BuildError("stem %s is used by the projects %s and %s (change it in 设置)" % (
                        s, stems[s], p.get("name")))
                stems[s] = p.get("name")
    pkg = {f: "event test %s" % k for k, _, f, _ in event_test.HOOKS}
    for k, e in vr_adapt.ENTRY.items():
        for g, f in e["flags"].items():
            pkg[f] = "VR event %s (%s)" % (k, g)
    import addons
    for a, flags in addons.hooks("FLAGS"):
        for f, what in flags.items():
            pkg[f] = "add-on %s: %s" % (a.name, what)
    owner = {}
    gates = {}
    for p in projects:
        name = p.get("name")
        for f in codegen.used_flags(p):
            if f in pkg:
                raise BuildError("project %s uses flag %#x, which the package uses (%s)" % (name, f, pkg[f]))
            if f in owner:
                raise BuildError("flag %#x is used by the projects %s and %s: give one of them another flag "
                                 "(clear the seen flag / flag id in the project and save to re-assign)" % (
                                     f, owner[f], name))
            if f in codegen.GATE_FLAGS:
                raise BuildError("project %s uses the band gate flag %#x as a scene / user flag" % (name, f))
            owner[f] = name
        for g, b, code, key, flag in codegen.tbin_entries(p):
            gates.setdefault(g, set()).add(name)
    for g, names in gates.items():
        if len(names) > 1:
            log("note: %s has standby scenes in %d projects (%s): they share the band gate flags, so per time "
                "band only one of their dispatchers runs (the higher priority one, or a random one)"
                % (g, len(names), ", ".join(sorted(names))))


def compile_projects(projects, stage, log, cache, drop_synthetic=False):
    """compile every project into stage/<name>/ (a build cache stage each) -> {name: (folder, files, keys)}."""
    import build as eb
    out = {}
    for p in projects:
        if drop_synthetic:
            p = synthetic.without_synthetic(p)
            p["name"] = p["name"][:-len("__nosyn")]
        d = os.path.join(stage, eb.safe_name(p.get("name", "project")))
        files, keys = cache.run("editor/%s%s" % (eb.safe_name(p["name"]), "/dist" if drop_synthetic else ""),
                                lambda: eb.compile_all(p, fresh_dir(d), log), key=[p],
                                modules=["build"], owned=d)
        out[p["name"]] = (d, files, keys)
    return out


def fresh_dir(d):
    """d, emptied (created if missing)."""
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d


def merged_tbin(projects, log, lpm=True, path=None, vr=True):
    """ONE TBIN: the stock record + the package entries (event tests, VR events) + each project's dispatcher entries."""
    import scene_db
    import scene_db_write as sw
    import codegen
    tp = package()
    w = sw.TbinWriter()
    stock = os.path.getsize(scene_db.TBIN)
    keys = tp.add_tbin_entries(w, log, lpm, vr=vr)
    sizes = [("package", len(w.build()))]
    import every_comm
    keys += every_comm.add_tbin(w, log)
    sizes.append(("comm", len(w.build())))
    import addons
    for a, fn in addons.hooks("tbin"):
        keys += fn(w, log)
        sizes.append((a.name, len(w.build())))
    for p in projects:
        codegen.add_tbin(w, p, log)
        keys += codegen.query_keys(p)
        sizes.append((p.get("name"), len(w.build())))
    data = w.build()
    info = {"stock": stock, "size": len(data), "growth": len(data) - stock, "by_source": {}}
    prev = stock
    for name, n in sizes:
        info["by_source"][name] = n - prev
        prev = n
    info["editor_growth"] = len(data) - sizes[1][1]
    if path:
        open(path, "wb").write(data)
        tmp = path
    else:
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".tbin")
        os.close(fd)
        open(tmp, "wb").write(data)
    try:
        bad = sw.verify_tbin(tmp, scene_db.TBIN, log)
        if bad:
            raise BuildError("TBIN verification failed (%d problems)" % bad)
        info["verify_problems"] = bad
        tp.check_reachable(tmp, keys, log)
        db = scene_db.SceneDb(tmp)
        for p in projects:
            for g, b, code, key, flag in codegen.tbin_entries(p):
                r = db.root(int(codegen.RTC_NODE[g][1:], 16))
                if not any(any(scene_db.key_to_name(db.sinf[s][0]) == key for s in db.scripts_of(n))
                           for _, i, n in db.walk(r)):
                    raise BuildError("%s (%s) is not reachable in %s" % (key, p.get("name"), codegen.RTC_NODE[g]))
        info["sinf_new"] = len(db.sinf) - len(scene_db.SceneDb(scene_db.TBIN).sinf)
    finally:
        if not path:
            os.remove(tmp)
    return data, info


def check_tbin_budget(info, projects, total_budget, log, heap="main"):
    import codegen
    import tbin_heap
    heap_budget = tbin_heap.tbin_budget(info["stock"], heap)
    if heap_budget < total_budget:
        total_budget = heap_budget
    ed_budget = min([int(codegen.settings(p).get("tbin_budget", 1024)) for p in projects] or [1024])
    log("TBIN: stock %d bytes -> %d bytes, growth +%d (%s); editor +%d of %d, total budget %d" % (
        info["stock"], info["size"], info["growth"],
        ", ".join("%s +%d" % kv for kv in info["by_source"].items()), info["editor_growth"], ed_budget, total_budget))
    if info["editor_growth"] > ed_budget:
        raise BuildError("the editor projects grow the TBIN by %d bytes, over their budget of %d (the game allocates "
                         "the record from its main heap at boot: docs/research/nlpp/nlpp-scene-entry.md 8.5). Use bands = coarse, fewer girls "
                         "or fewer projects." % (info["editor_growth"], ed_budget))
    if info["growth"] > total_budget:
        raise BuildError("the TBIN grows by %d bytes in all, over the budget of %d for the %s heap (+4 KB in the "
                         "main heap crashed at boot; tools/nlpp/code/tbin_heap.py, docs/research/nlpp/nlpp-scene-entry.md 8.5)"
                         % (info["growth"], total_budget, heap))


def tbin_preview(project, log=print, lpm=True):
    """the merged TBIN check for the editor's build button: the package entries, the other enabled projects and `project` (budget, verification, reachability) -> info."""
    others = [load_project(n) for n in enabled_projects() if n != project.get("name")]
    import codegen
    for p in others:
        codegen.normalize(p)
    data, info = merged_tbin(others + [project], log, lpm)
    check_tbin_budget(info, others + [project], TOTAL_TBIN_BUDGET, log)
    info["projects"] = [p.get("name") for p in others + [project]]
    return data, info


def _records_index(path):
    """(record table entries, {record: sector}) of an img.bin."""
    import unpack_img
    img = unpack_img.Img(path)
    try:
        return [tuple(r) for r in img.records], dict(img.sector)
    finally:
        img.f.close()


def swap_last_raw(path, rec, data, log=print):
    """replace raw record `rec` that is the last thing in the img.bin `path` in place: truncate at its sector, write `data`, pad to 0x800, update its size (its sector stays)."""
    _, sectors = _records_index(path)
    sec = sectors[rec]
    if sec != max(sectors.values()):
        raise BuildError("record %d is not the last record of %s" % (rec, path))
    off = (sec + 1) * 0x800
    with open(path, "r+b") as f:
        f.truncate(off)
        f.seek(off)
        f.write(data)
        pad = (-f.tell()) % 0x800
        if pad:
            f.write(b"\0" * pad)
        f.seek(0x800 + rec * 20 + 8)
        f.write(struct.pack("<I", len(data)))
    log("record %d: swapped in place (%d bytes at sector %d)" % (rec, len(data), sec))


PARTS_BIN_REL = os.path.join(SD_REL, "parts.bin")
EVERY_HEAD_CFG_REL = os.path.join(SD_REL, "every_head.cfg")


def write_parts_bin(out, data, log):
    """OUT/sdmc/lpdlc/parts.bin (copy to the SD card's sdmc:/lpdlc/): the appended parts of this img.bin for the plugin (newparts.cpp)."""
    path = os.path.join(out, PARTS_BIN_REL)
    if not data:
        if os.path.exists(path):
            os.remove(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    log("%s: %d appended parts -> copy to sdmc:/lpdlc/parts.bin" % (PARTS_BIN_REL, struct.unpack_from("<H", data, 6)[0]))


def write_every_head_cfg(out, text, log):
    """OUT/sdmc/lpdlc/every_head.cfg (sdmc:/lpdlc/ on the SD card)."""
    path = os.path.join(out, EVERY_HEAD_CFG_REL)
    old = os.path.join(out, "every_head.cfg")
    if os.path.exists(old):
        os.remove(old)
    if text is None:
        if os.path.exists(path):
            os.remove(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    log("%s (plugin skin tint rules, hair colours) -> sdmc:/lpdlc/every_head.cfg" % EVERY_HEAD_CFG_REL)


def sync_sd(out, dest, log):
    """the plugin folder `dest` (sdmc:/lpdlc/) gets this build's SD_FILES: copied when the build in `out` has the file, removed there when it has none."""
    os.makedirs(dest, exist_ok=True)
    done = []
    for name in SD_FILES:
        src, dst = os.path.join(out, SD_REL, name), os.path.join(dest, name)
        if os.path.isfile(src):
            if sync_file(src, dst):
                done.append("%s copied" % name)
        elif os.path.isfile(dst):
            os.remove(dst)
            done.append("%s removed (this build has none)" % name)
    log("%s: %s" % (dest, ", ".join(done) if done else "plugin files up to date"))


class AddonContext:
    """what the build hooks of one add-on get (tools/build/addons.py): its Addon, the output folder, the stage folder, the build cache, the log."""

    def __init__(self, addon, out, cache, log):
        self.addon, self.out, self.cache, self.log = addon, out, cache, log
        self.stage = os.path.join(out, "stage")
        self.state = {}

    sha1 = staticmethod(_sha1)

    def script_stage(self, name, folder, compile_into, modules, key=()):
        """a stage that compiles scripts into `folder` (build_all.script_stage)."""
        script_stage(self.cache, name, folder, compile_into, modules, key)


def addon_manifest(ctx, content_info):
    """build.json 'addons'[name]: the add-on's folder and what its manifest hook keeps."""
    fn = ctx.addon.hook("manifest")
    return dict(path=ctx.addon.root, **((fn(ctx, content_info) if fn else None) or {}))


def image_records(out, opts, cache, log, actx=()):
    """every package record of the img.bin (the TBIN aside), each part from its build cache stage -> (rep {record: pack}, content info for check_content)."""
    import unpack_img
    tp = package()
    base = unpack_img.DEFAULT_IMG
    release = bool(opts.get("release"))
    import new_parts
    rep, info = tp.content_records(base, log, obj_px=opts["obj_px"], lpm=opts["lpm_talk"], kigae=True,
                                   meta_dir=out, stage=cache.run, vr=not release, room=not release,
                                   parts=new_parts.RELEASE if release else None)
    if opts.get("every_head"):
        import every_head
        log("img.bin: EVERY head option %s (tools/every/head/every_head.py)" % opts["every_head"])
        eh, eh_info = every_head.build_records(opts["every_head"], log=log, stage=cache.run, stage_many=cache.run_many)
        clash = sorted(set(eh) & set(rep))
        if clash:
            raise BuildError("--every-head: records %s are also changed by the package" % clash)
        rep.update(eh)
        json.dump({str(k): v for k, v in eh_info.items()}, open(os.path.join(out, "every_head.json"), "w"), indent=1)
    write_every_head_cfg(out, every_head.plugin_cfg(ombre=not release) if opts.get("every_head") else None, log)
    for ctx in actx:
        fn = ctx.addon.hook("img_records")
        if fn:
            fn(ctx, base, rep, info)
    if opts.get("street3d"):
        import street3d
        rep.update(cache.run("street3d", lambda: street3d.records(base, rep, log), key=[max(rep)],
                             modules=["street3d"]))
    if opts.get("room_r"):
        import room_r
        rep.update(cache.run("room_r", lambda: room_r.records(base, rep, log), key=[max(rep)], modules=["room_r"]))
    return rep, info


def build_img(out, tbin, opts, cache, log, actx=()):
    """romfs/img.bin = stock dump + package records + TBIN (last)."""
    import repack_img
    import tbin_heap
    import unpack_img
    t0 = time.time()
    rep, info = image_records(out, opts, cache, log, actx)
    base = unpack_img.DEFAULT_IMG
    dst = os.path.join(out, IMG_REL)
    stp = os.path.join(out, "img_state.json")
    layout = repack_img.plan_img(base, rep, log=log)
    base_sha = cache.file_state(base)
    try:
        st = json.load(open(stp, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    same_file = (os.path.exists(dst) and st.get("file") == [os.path.getsize(dst), os.stat(dst).st_mtime_ns])
    in_place = not cache.clean and same_file and st.get("base") == base_sha and st.get("head") == len(layout.head)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if in_place:
        os.remove(stp)
        present = {off: (rec, sha, size) for off, rec, sha, size in st["blobs"]}
        written = repack_img.write_layout(layout, dst, present)
        log("img.bin: updated in place, %d of %d packs written" % (len(written), len(layout.blobs)))
    else:
        log("img.bin: writing the whole file on %s" % base)
        written = repack_img.write_layout(layout, dst + ".tmp")
        os.replace(dst + ".tmp", dst)
    tp = package()
    tp.replace_raw_inplace(dst, {TBIN_REC: tbin}, log)
    if tbin_heap.set_tbin_heap(dst, opts.get("tbin_heap", "main")):
        log("record %d: loaded into the %s heap" % (TBIN_REC, opts.get("tbin_heap", "main")))
    write_parts_bin(out, bytes.fromhex(info["new_parts"]["parts_bin"]), log)
    records = {rec: [_sha1(v[0] if isinstance(v, tuple) else v), len(v[0] if isinstance(v, tuple) else v)]
               for rec, v in rep.items()}
    records[TBIN_REC] = [_sha1(tbin), len(tbin)]
    new = {"base": base_sha, "head": len(layout.head),
           "blobs": [[off, rec, _sha1(data), len(data)] for off, rec, data in layout.blobs],
           "records": sorted(records), "verified": bool(in_place and st.get("verified")),
           "file": [os.path.getsize(dst), os.stat(dst).st_mtime_ns]}
    json.dump(new, open(stp, "w", encoding="utf-8"), indent=0)
    log("img.bin: %s, %d bytes, %d records changed (%.1f s)" % (dst, new["file"][0], len(records), time.time() - t0))
    return {"records": records, "content_info": info, "written": written, "whole": not in_place, "base": base,
            "before": set(st.get("records", ())) if in_place else None, "state": stp}


def check_img(out, img, log):
    """the img.bin's header, the records written by this build (and the TBIN) read back against the sha1 of the bytes built."""
    import unpack_img
    tp = package()
    dst = os.path.join(out, IMG_REL)
    ok = True
    if img["written"]:
        ok &= bool(tp.check_content(dst, img["content_info"], log))
    im = unpack_img.Img(dst)
    check = set(img["written"]) | {TBIN_REC}
    try:
        if im.hdr[1] * 0x800 < im.hdr[9] or min(im.sector.values()) != im.hdr[1]:
            ok = False
            log("img.bin header: table %d bytes in hdr[1] = %d sectors, first data sector %d: MISMATCH"
                % (im.hdr[9], im.hdr[1], min(im.sector.values()) + 1))
        for rec in sorted(check):
            h, n = img["records"][rec]
            if im.records[rec][0] == b"PAK ":
                got = im.read(im.offset(rec), n)
            else:
                got = im.raw_record(rec)
            good = len(got) == n and _sha1(got) == h
            ok &= good
            if not good:
                log("record %d does NOT read back as built" % rec)
    finally:
        im.f.close()
    log("img.bin read-back: %d of %d changed records (the ones written now), %s" % (
        len(check), len(img["records"]), "ok" if ok else "FAILED"))
    return ok


def verify_img(out, img, full, log):
    """--verify: the records outside the build against the stock dump (repack_img.cmd_verify)."""
    import repack_img
    path = os.path.join(out, IMG_REL)
    changed = set(img["records"])
    st = json.load(open(img["state"], encoding="utf-8"))
    whole = full or img["whole"] or not st.get("verified")
    if whole:
        log("== --verify: every untouched record of the stock img.bin")
        ok = repack_img.cmd_verify(path, img["base"], changed)
    else:
        back = img["before"] - changed
        log("== --verify (incremental): records back at stock %s, the record table, the %d records written now"
            % (sorted(back) or "none", len(img["written"])))
        ok = repack_img.cmd_verify(path, img["base"], changed, compare=back, listed=set(img["written"]))
    if whole and ok:
        st["verified"] = True
        json.dump(st, open(img["state"], "w", encoding="utf-8"), indent=0)
    return ok


def build(*args, **kw):
    """the complete mod into `out` -> manifest dict (arguments: _build)."""
    import build_cache
    try:
        return _build(*args, **kw)
    except SystemExit as e:
        raise BuildError(str(e))
    except build_cache.CacheError as e:
        raise BuildError(str(e))


def script_stage(cache, name, folder, compile_into, modules, key=()):
    """a build cache stage that compiles scripts into `folder` (emptied first; restored as a whole when reused)."""
    def run():
        compile_into(fresh_dir(folder))
    cache.run(name, run, key=key, modules=modules, owned=folder)


def _build(projects=None, log=print, synthetic_local=True, lpm=True, obj_px=1024, clean=False, verify=False,
           verify_full=False, out=OUT, tbin_budget=TOTAL_TBIN_BUDGET, dist=False, every_head=None,
           tbin_heap="main", street3d=False, room_r=False, addons=None, release=False):
    """projects: names (None: the enabled list)."""
    if release:
        if projects or street3d or room_r or addons or (every_head or "b") != "b":
            raise BuildError("--release builds no editor project, add-on, street3d or room-r and EVERY heads 'b'")
        projects, addons, every_head, synthetic_local = [], [], "b", False
    import addons as addon_mod
    import build_cache
    import codegen
    import dev_checks
    import event_test
    import every_comm
    import install_dlc
    import motion_dlc
    tp = package()
    names = enabled_projects() if projects is None else list(projects)
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    used = addon_mod.active() if addons is None else addon_mod.use(addons)
    if release:
        from ingest import derive
        try:
            with derive.open_cache(log) as dcache:
                derive.run_all(dcache, log)
        except derive.DeriveError as e:
            raise BuildError(str(e))
    with build_cache.Cache(out, log, clean) as cache:
        actx = [AddonContext(a, out, cache, log) for a in used]
        if used:
            log("add-ons: %s" % ", ".join("%s (%s)" % (a.name, a.root) for a in used))
        arcade_module("arcade_mot_batch").ensure(cache, log)
        projs = []
        for n in names:
            p = load_project(n)
            p["name"] = n
            codegen.normalize(p)
            projs.append(p)
        log("== full build: projects %s -> %s%s" % (", ".join(names) or "(none)", out, " (--clean)" if clean else ""))
        check_projects(projs, log)
        plan = Plan(log)
        stage = os.path.join(out, "stage")
        os.makedirs(stage, exist_ok=True)
        try:
            base = install_dlc.sources()
        except FileNotFoundError as e:
            raise BuildError(str(e))
        for src, rel in base:
            plan.add(rel, src, "dlc:" + os.path.relpath(src, install_dlc.DLC).split(os.sep)[0])
        log("== test package")
        pkg = os.path.join(stage, "package")
        if not release:
            script_stage(cache, "package/k290", pkg, lambda d: event_test.build_scripts(log, out=d), ["event_test"])
            plan.add_tree(os.path.join(pkg, "romfs"), "romfs", "package:k290")
        for src, rel in tp.script_files(vr=not release):
            plan.add(os.path.join("romfs", rel), src, "package:" + os.path.relpath(src, tp.DLC).split(os.sep)[0])
        sound = os.path.join(out, "romfs", "Plus", "Sound")
        extra_bgm = addon_mod.stream_bgm()
        theme_files = cache.run("package/themes", lambda: tp.themes(log, sound=sound),
                                modules=["today_package", "bcstm"], inputs=tp.theme_sources(),
                                outputs=lambda files: [os.path.join(sound, rel) for rel in files])
        sound_files = cache.run("package/sound", lambda: tp.streams(log, sound=sound, extra_bgm=extra_bgm,
                                                                   vr=not release),
            key=[sorted((sym, b["sha256"], b["loop"], b["volume"]) for sym, b in extra_bgm.items())]
            + (["release"] if release else []),
            modules=["today_package"],
            outputs=lambda files: [os.path.join(sound, rel) for rel in files])
        for rel in theme_files + sound_files:
            plan.add(os.path.join("romfs", "Plus", "Sound", rel), os.path.join(sound, rel), "package:sound")
        log("== communication session scripts")
        commd = os.path.join(stage, "comm")
        comm_hooks = [(a, fn) for a, fn in addon_mod.hooks("comm_debug_lines")]

        def comm_lines(gno):
            return [ln for _, fn in comm_hooks for ln in fn(gno)]
        script_stage(cache, "comm", commd, lambda d: every_comm.build_scripts(
                         log, out=d, addon_lines=comm_lines if comm_hooks else None, vr=not release),
                     ["every_comm"] + [a.module_name for a, _ in comm_hooks],
                     key=[[a.name for a, _ in comm_hooks]] + (["release"] if release else []))
        plan.add_tree(os.path.join(commd, "romfs"), "romfs", "comm:297", override=True)
        ex_bank = None
        for ctx in actx:
            fn = ctx.addon.hook("ex_bank")
            bank = fn(ctx) if fn else None
            if bank:
                if ex_bank:
                    raise BuildError("two add-ons give an Ex voice bank")
                ex_bank = bank
                for rel in EX_BANK:
                    plan.add(rel, os.path.join(bank, os.path.relpath(rel, "romfs")), "%s:bank" % ctx.addon.name,
                             override=True)
                exbank.STD = bank
        comp = {}
        if projs:
            log("== editor projects")
            comp = compile_projects(projs, os.path.join(stage, "editor"), log, cache)
            for name, (d, files, keys) in comp.items():
                plan.add_tree(os.path.join(d, "romfs"), "romfs", "editor:" + name)
        distc = {}
        syn = {p["name"]: len(synthetic.synthetic_voices(p)) for p in projs}
        if dist and any(syn.values()):
            log("== editor scripts without synthetic voices (Luma)")
            distc = compile_projects([p for p in projs if syn[p["name"]]], os.path.join(stage, "dist"), log, cache,
                                     drop_synthetic=True)
        synthetic_in = synthetic_local and any(syn.values())
        if synthetic_in:
            info = exbank.build(log)
            for rel in EX_BANK:
                plan.add(rel, os.path.join(info["dir"], os.path.relpath(rel, "romfs")), "synthetic:local bank",
                         override=True)
            log("Ex bank: local bank with %d SYNTHETIC clips (local use only)" % info["synthetic"])
        plan.check_overrides(log)
        log("== scene database (TBIN)")
        tbin_path = os.path.join(out, "05379_TBIN.tbin")
        tbin, tinfo = cache.run("tbin", lambda: merged_tbin(projs, log, lpm, path=tbin_path, vr=not release),
                                key=[bool(lpm), projs, [a.name for a in addon_mod.active()]]
                                + (["release"] if release else []),
                                modules=["scene_db_write", "codegen", "every_comm", "today_package", "lpm_talk"]
                                + [a.module_name for a, _ in addon_mod.hooks("tbin")],
                                outputs=lambda result: [tbin_path])
        check_tbin_budget(tinfo, projs, tbin_budget, log, tbin_heap)
        log("== img.bin")
        opts = {"obj_px": obj_px, "lpm_talk": bool(lpm)}
        if release:
            opts["release"] = True
        if every_head:
            opts["every_head"] = every_head
        if street3d:
            opts["street3d"] = True
        if room_r:
            opts["room_r"] = True
        if used:
            opts["addons"] = [a.name for a in used]
        if tbin_heap != "main":
            opts["tbin_heap"] = tbin_heap
        img = build_img(out, tbin, opts, cache, log, actx)
        plan.files[IMG_REL] = (os.path.join(out, IMG_REL), "img:stock+package+TBIN")
        for ctx in actx:
            fn = ctx.addon.hook("scripts")
            d = fn(ctx, img["content_info"]) if fn else None
            if d:
                plan.add_tree(os.path.join(d, "romfs"), "romfs", "%s:scripts" % ctx.addon.name)
        ips = os.path.join(stage, "code.ips")

        def code_ips():
            motion_dlc.ips_with_code_patches(install_dlc.IPS, ips, nlpp_code_bin())
            if street3d:
                import street3d as _street3d
                _street3d.add_code_patches(ips, os.path.join(out, IMG_REL), log)
            if room_r:
                import room_r as _room_r
                _room_r.add_code_patches(ips, os.path.join(out, IMG_REL), log)
        cache.run("code.ips", code_ips, key=[bool(street3d), bool(room_r), sorted(img["records"])],
                  modules=["motion_dlc", "install_dlc", "street3d", "room_r"], outputs=lambda result: [ips])
        plan.add(IPS_REL, ips, "dlc:code_exvoice.ips + motion ids")
        log("== output")
        copied = 0
        for rel, (src, origin) in sorted(plan.files.items()):
            copied += sync_file(src, os.path.join(out, rel))
        stale = []
        for top in ("romfs", "exefs"):
            for r, _, fs in os.walk(os.path.join(out, top)):
                for f in fs:
                    rel = os.path.relpath(os.path.join(r, f), out)
                    if rel not in plan.files and not rel.endswith(".tmp"):
                        os.remove(os.path.join(out, rel))
                        stale.append(rel)
        log("output: %d files (%d copied, %d stale removed%s)" % (
            len(plan.files), copied, len(stale), (": " + ", ".join(stale[:8])) if stale else ""))
        for rel, a, b in plan.same:
            log("same file from two sources: %s (%s = %s)" % (rel, a, b))
        log("== checks")
        ok = check_img(out, img, log)
        import tbin_heap as _th
        _th.log_resident(os.path.join(out, IMG_REL), log)
        scripts = sorted(os.path.join(r, f) for v in VARIANTS
                         for r, _, fs in os.walk(os.path.join(out, "romfs", "script", "bin", v)) for f in fs)
        n_bundles = cache.run("check/bytecode", lambda: tp.check_scripts(log, out), inputs=scripts,
                              modules=["today_package"])
        if lpm:
            import lpm_talk
            import unpack_img
            im = unpack_img.Img(os.path.join(out, IMG_REL))
            pk = im.read(im.offset(lpm_talk.REC), img["records"][lpm_talk.REC][1])
            im.f.close()
            problems = cache.run("check/talk_table", lambda: lpm_talk.verify(pk, tbin_path, lpm_talk.GIRLS, log=log),
                                 key=[_sha1(pk), _sha1(tbin)], modules=["lpm_talk"])
            ok &= problems == 0
        miss = missing_stems(out, tbin_path)
        if miss:
            ok = False
            log("PROBLEM: the TBIN starts scripts that are not in the mod: %s" % ", ".join(miss))
        if verify or verify_full:
            ok &= verify_img(out, img, verify_full, log)
        if not ok:
            raise BuildError("checks failed (see the log)")
        sd_data = {}
        if release:
            import plugin_data
            try:
                sd_data = plugin_data.build(out, cache, log)
            except plugin_data.PluginDataError as e:
                raise BuildError(str(e))
        man = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"), "out": out, "base_img": img["base"],
            "options": dict(opts, synthetic_local=bool(synthetic_local), tbin_budget=tbin_budget),
            "projects": [{"name": p["name"], "stems": codegen.settings(p)["stems"], "keys": comp[p["name"]][2],
                          "tbin_entries": [list(e) for e in codegen.tbin_entries(p)],
                          "synthetic_voices": syn[p["name"]]} for p in projs],
            "synthetic_in_local_bank": bool(synthetic_in),
            "addons": {ctx.addon.name: addon_manifest(ctx, img["content_info"]) for ctx in actx},
            "ex_bank": os.path.relpath(ex_bank, out) if ex_bank else None,
            "tbin": tinfo, "img": {"whole": img["whole"], "written": sorted(img["written"]),
                                   "records": {str(k): v for k, v in sorted(img["records"].items())}},
            "cache": {"ran": cache.ran, "reused": len(cache.reused)},
            "bundles_checked": n_bundles,
            "plugin_data": sd_data,
            "dev_checks": dev_checks.on(),
            "files": {rel: {"origin": origin, "size": os.path.getsize(os.path.join(out, rel))}
                      for rel, (src, origin) in sorted(plan.files.items())},
            "dist": {rel: os.path.relpath(os.path.join(d, rel), out) for name, (d, files, keys) in distc.items()
                     for rel in files},
        }
        json.dump(man, open(os.path.join(out, "build.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        open(os.path.join(out, "files.txt"), "w", encoding="utf-8").write("\n".join(sorted(plan.files)) + "\n")
        open(os.path.join(out, "README.txt"), "w", encoding="utf-8", newline="\r\n").write(README % {
            "time": man["time"], "projects": ", ".join(names) or "(none)", "mod": MOD_DIR})
        by = {}
        for rel, (src, origin) in plan.files.items():
            by.setdefault(origin.split(":")[0], [0, 0])
            by[origin.split(":")[0]][0] += 1
            by[origin.split(":")[0]][1] += os.path.getsize(os.path.join(out, rel))
        log("files by source: %s" % ", ".join("%s %d (%.1f MB)" % (k, n, s / 1e6) for k, (n, s) in sorted(by.items())))
        log("records changed: %s" % ", ".join(str(r) for r in sorted(img["records"])))
        log(cache.summary())
        if release:
            import release_outputs
            try:
                differs = release_outputs.check(out, log, man, strict=dev_checks.on())
            except release_outputs.OutputsError as e:
                raise BuildError(str(e))
            if differs:
                man["differs"] = differs
                json.dump(man, open(os.path.join(out, "build.json"), "w", encoding="utf-8"), indent=1,
                          ensure_ascii=False)
        log("build done in %.1f s: %s" % (time.time() - t0, out))
        return man


README = """NLPP + EVERY mod, full build (tools/build/build_all.py; docs/build/build.md) - %(time)s
Editor projects: %(projects)s

romfs/   the complete LayeredFS romfs (EVERY DLC, test package, editor projects, img.bin)
exefs/   code.ips (Ex voice bank patch)
build.json / files.txt   what is in it and where each file comes from

Install into Azahar (close the game first):
  py tools/build/build_all.py --install-only
  (-> %(mod)s ; files of earlier installs that are not in this build are removed)
Real 3DS (Luma3DS game patching):
  py tools/build/build_all.py --luma-only SDROOT      (synthetic voices left out)
"""


def missing_stems(out, tbin_path):
    """stems of the script keys the TBIN adds over the stock one that neither the mod nor the stock romfs provide."""
    import scene_db
    stock = {k for k, *_ in scene_db.SceneDb(scene_db.TBIN).sinf}
    need = {scene_db.key_to_name(k)[:4] for k, *_ in scene_db.SceneDb(tbin_path).sinf if k not in stock}
    dirs = [os.path.join(out, "romfs", "script", "bin", "script"), os.path.join(WORK, "nlpp", "romfs", "script",
                                                                                 "bin", "script")]
    return sorted(s for s in need if not any(os.path.exists(os.path.join(d, s + ".sbin2")) for d in dirs))


def _manifest(out):
    p = os.path.join(out, "build.json")
    if not os.path.exists(p):
        raise BuildError("no build in %s (run py tools/build/build_all.py first)" % out)
    return json.load(open(p, encoding="utf-8"))


def _owned(dest, names):
    out = set()
    for n in names:
        p = os.path.join(dest, n)
        if os.path.exists(p):
            out |= {os.path.normpath(x) for x in open(p, encoding="utf-8").read().split("\n") if x.strip()}
    return out


def azahar_running():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq azahar.exe", "/NH"], capture_output=True, text=True,
                           errors="replace", timeout=10)
        return "azahar.exe" in r.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return False


def _sync_tree(out, files, dest, lists, list_name, clean, log, rename=None, overrides=None):
    """files: rel paths in `out`."""
    rename = rename or {}
    overrides = overrides or {}
    want = {}
    for rel in files:
        want[os.path.normpath(rename.get(rel, rel))] = os.path.join(out, rel)
    want.update({os.path.normpath(k): v for k, v in overrides.items()})
    owned = _owned(dest, lists)
    removed = 0
    for rel in sorted(owned - set(want)):
        p = os.path.join(dest, rel)
        if os.path.isfile(p):
            os.remove(p)
            removed += 1
    copied = 0
    for rel, src in sorted(want.items()):
        t = time.time()
        if sync_file(src, os.path.join(dest, rel)):
            copied += 1
            if os.path.getsize(src) > 50e6:
                log("copied %s (%.0f MB, %.1f s)" % (rel, os.path.getsize(src) / 1e6, time.time() - t))
    unlisted = []
    for top in ("romfs", "exefs"):
        for r, _, fs in os.walk(os.path.join(dest, top)):
            for f in fs:
                rel = os.path.normpath(os.path.relpath(os.path.join(r, f), dest))
                if rel not in want:
                    unlisted.append(rel)
    if clean:
        for rel in unlisted:
            os.remove(os.path.join(dest, rel))
    for n in lists:
        p = os.path.join(dest, n)
        if os.path.exists(p) and n != list_name:
            os.remove(p)
    open(os.path.join(dest, list_name), "w", encoding="utf-8").write("\n".join(sorted(want)) + "\n")
    log("%s: %d files (%d copied, %d old ones removed)" % (dest, len(want), copied, removed))
    if unlisted:
        log("%d files there are not part of this build%s: %s%s" % (
            len(unlisted), " - removed (--clean)" if clean else " (left in place; --clean removes them)",
            ", ".join(unlisted[:10]), " ..." if len(unlisted) > 10 else ""))
    return sorted(want)


def install(out=OUT, dest=MOD_DIR, clean=False, log=print, sd=AZAHAR_LPDLC):
    """the build in `out` into Azahar's mod folder and its SD_FILES into Azahar's sdmc/lpdlc/ (see the module docstring)."""
    if not dest or not sd:
        raise BuildError("APPDATA is not set, so Azahar's folder is unknown: nothing installed")
    man = _manifest(out)
    if azahar_running():
        log("WARNING: Azahar is running; the game keeps reading the old files until it is restarted")
    os.makedirs(dest, exist_ok=True)
    placed = _sync_tree(out, list(man["files"]), dest, (LIST,) + OLD_LISTS, LIST, clean, log)
    if os.path.exists(os.path.join(dest, OLD_STATE)):
        os.remove(os.path.join(dest, OLD_STATE))
    json.dump({"build": man["time"], "projects": [p["name"] for p in man["projects"]], "out": out},
              open(os.path.join(dest, "build_install.json"), "w", encoding="utf-8"), indent=1)
    sync_sd(out, sd, log)
    log("installed the build of %s (projects: %s) into %s" % (
        man["time"], ", ".join(p["name"] for p in man["projects"]) or "none", dest))
    return placed


def export_luma(target, out=OUT, with_synthetic=False, log=print):
    """the build in `out` as DIR/luma/titles/<TID>/ (code.ips at its root)."""
    if not target:
        raise BuildError("no target directory")
    man = _manifest(out)
    dest = os.path.join(target, "luma", "titles", TID)
    os.makedirs(dest, exist_ok=True)
    syn = sum(p["synthetic_voices"] for p in man["projects"])
    overrides = {}
    if syn and not with_synthetic:
        if not man.get("dist"):
            raise BuildError("the build has synthetic voices but no dist scripts: build with --luma (or dist=True)")
        overrides = {rel: os.path.join(out, src) for rel, src in man["dist"].items()}
        import install_dlc
        bank = os.path.join(out, man["ex_bank"]) if man.get("ex_bank") else install_dlc.EVERY
        for rel in EX_BANK:
            sub = os.path.relpath(rel, "romfs")
            overrides[rel] = os.path.join(bank, sub)
        log("%d synthetic voices left out of the Luma package (those lines play without voice); "
            "--with-synthetic includes them (personal use only)" % syn)
    elif syn and not man.get("synthetic_in_local_bank"):
        raise BuildError("the build was made with --no-synthetic; rebuild without it to export synthetic voices")
    placed = _sync_tree(out, list(man["files"]), dest, (LUMA_LIST,), LUMA_LIST, False, log,
                        rename={IPS_REL: "code.ips"}, overrides=overrides)
    sync_sd(out, os.path.join(target, "lpdlc"), log)
    marker = os.path.join(dest, "SYNTHETIC_VOICES.txt")
    if syn and with_synthetic:
        for name in [p["name"] for p in man["projects"] if p["synthetic_voices"]]:
            synthetic.mark_package(dest, load_project(name), log)
    elif os.path.exists(marker):
        os.remove(marker)
    log("Luma package: %s (copy the luma folder to the SD card root; enable game patching in Luma)" % dest)
    return placed


def plan_summary(projects=None, out=OUT):
    """what an install would do, for the editor's confirm dialog."""
    names = enabled_projects() if projects is None else list(projects)
    notes = []
    try:
        man = _manifest(out)
        notes.append("last full build: %s (projects: %s)" % (man["time"], ", ".join(
            p["name"] for p in man["projects"]) or "none"))
    except BuildError:
        man = None
        notes.append("no full build yet: the first one builds the package records (a few minutes)")
    if azahar_running():
        notes.append("Azahar is running: close the game before installing")
    return {"ok": True, "dest": MOD_DIR, "out": out, "projects": names, "all_projects": project_names(),
            "files": ["romfs/   EVERY DLC + test package (今日は何の日, event tests, VR events, sounds) + projects: "
                      + (", ".join(names) or "none"), "romfs/img.bin   stock + package records + one TBIN",
                      "exefs/code.ips"],
            "notes": notes}


def _img_records(path):
    import unpack_img
    img = unpack_img.Img(path)
    out = {}
    for rec, r in enumerate(img.records):
        if img.offset(rec) is None:
            out[rec] = (tuple(r), None)
            continue
        if r[0] == b"PAK ":
            ph = img.pack_header(rec)
            data = img.read(ph["off"], ph["stored_total"])
        else:
            data = img.raw_record(rec)
        out[rec] = (tuple(r), _sha1(data))
    img.f.close()
    return out


def compare(out=OUT, log=print):
    import scene_db
    tp = package()
    import build as eb
    man = _manifest(out)
    today = tp.OUT
    bad = 0
    n = same = 0
    for r, _, fs in os.walk(os.path.join(today, "romfs")):
        for f in fs:
            p = os.path.join(r, f)
            rel = os.path.relpath(p, today)
            if rel == IMG_REL:
                continue
            n += 1
            q = os.path.join(out, rel)
            if os.path.exists(q) and file_sha1(p) == file_sha1(q):
                same += 1
            else:
                bad += 1
                log("today_test file differs or is missing: %s" % rel)
    log("today_test files: %d, identical in the full build: %d" % (n, same))
    a, b = _img_records(os.path.join(today, IMG_REL)), _img_records(os.path.join(out, IMG_REL))
    diff = [rec for rec in sorted(set(a) | set(b)) if a.get(rec) != b.get(rec)]
    log("img.bin records: today_test %d, full %d; differing: %s" % (len(a), len(b), diff))
    for rec in diff:
        if rec != TBIN_REC:
            bad += 1
            log("  record %d differs: today_test %s / full %s" % (rec, a.get(rec), b.get(rec)))
    stock = scene_db.SceneDb(scene_db.TBIN)
    n0 = len(stock.sinf)

    def entries(db, start):
        return [(scene_db.key_to_name(k), f, pr) for k, f, pr, *_ in db.sinf[start:]]
    full = entries(scene_db.SceneDb(os.path.join(out, "05379_TBIN.tbin")), n0)
    t_ent = entries(scene_db.SceneDb(os.path.join(today, "05379_TBIN.tbin")), n0)
    want = list(t_ent)
    for p in man["projects"]:
        bj = os.path.join(eb.BUILD, eb.safe_name(p["name"]))
        tb, base = os.path.join(bj, "05379_TBIN.tbin"), os.path.join(bj, "05379_TBIN.base.tbin")
        if os.path.exists(tb) and os.path.exists(base):
            e = entries(scene_db.SceneDb(tb), len(scene_db.SceneDb(base).sinf))
            want += e
            log("editor build %s: %d TBIN entries %s" % (p["name"], len(e), [x[0] for x in e]))
        else:
            log("editor build %s: no TBIN files to compare in %s" % (p["name"], bj))
        for variant in VARIANTS:
            for stem in sorted(set(k[:4] for k in p["keys"].values())):
                for ext in (".sbin2", ".dbin2"):
                    x = os.path.join(bj, "romfs", "script", "bin", variant, stem + ext)
                    y = os.path.join(out, "romfs", "script", "bin", variant, stem + ext)
                    if not os.path.exists(x):
                        log("  editor build %s has no %s/%s%s" % (p["name"], variant, stem, ext))
                    elif not os.path.exists(y) or file_sha1(x) != file_sha1(y):
                        bad += 1
                        log("  %s/%s%s differs from the editor build %s" % (variant, stem, ext, p["name"]))
    log("TBIN entries: full %d, today_test %d + editor builds -> %d expected; same list: %s" % (
        len(full), len(t_ent), len(want), full == want))
    if full != want:
        bad += 1
        log("  full: %s\n  expected: %s" % (full, want))
    log("compare: %d differences beyond the intended merge (TBIN record 5379 = package + editor entries)" % bad)
    return bad


ARGS = [
    ("--out", dict(metavar="DIR", default=OUT), "the output folder (default work/build/full)"),
    ("--release", dict(action="store_true"), "the release build (docs/release-1.md 3): implies --every-head b "
     "--no-projects --no-synthetic; no VR events, room, k290 tests; the parts of new_parts.RELEASE"),
    ("--dev-checks", dict(action="store_true"), "the developer's checks (tools/build/dev_checks.py): the sprite "
     "guard and its usage index, the generators' preview images, the intro's unplayed clip"),
    ("--clean", dict(action="store_true"), "run every stage and write the whole img.bin; with --install / "
     "--install-only also remove unlisted files under romfs/ and exefs/ of the mod folder"),
    ("--install", dict(action="store_true"), "after the build: install into Azahar (mod folder + sdmc/lpdlc)"),
    ("--install-only", dict(action="store_true"), "install the existing output, build nothing"),
    ("--luma", dict(metavar="DIR"), "after the build: export for Luma3DS into DIR (luma/titles/<TID>, lpdlc/)"),
    ("--luma-only", dict(metavar="DIR"), "export the existing output for Luma3DS, build nothing"),
    ("--with-synthetic", dict(action="store_true"), "Luma export: keep the synthetic voices (personal use)"),
    ("--projects", dict(metavar="A,B"), "these editor projects instead of the enabled list"),
    ("--no-projects", dict(action="store_true"), "no editor project"),
    ("--no-synthetic", dict(action="store_true"), "the standard Ex bank even when a project has synthetic voices"),
    ("--no-lpm-talk", dict(action="store_true"), "leave out EVERY's LovePlus-mode talks (record 4073)"),
    ("--obj-px", dict(metavar="N", type=int, default=1024), "the room objects' atlas size"),
    ("--verify", dict(action="store_true"), "compare the records back to stock with the dump"),
    ("--verify-full", dict(action="store_true"), "compare every record"),
    ("--compare", dict(action="store_true"), "after the build: compare with the separate builds"),
    ("--tbin-budget", dict(metavar="N", type=int, default=TOTAL_TBIN_BUDGET), "the TBIN size limit in bytes"),
    ("--tbin-heap", dict(choices=("main", "linear"), default="main"), "the heap the game loads the TBIN into"),
    ("--every-head", dict(choices=("b",)), "EVERY's heads, faces and hair (option b)"),
    ("--street3d", dict(action="store_true"), "EVERY's walking street (stages 300 / 305 / 306)"),
    ("--room-r", dict(action="store_true"), "Rinko's room with re-baked lighting"),
    ("--addon", dict(metavar="DIR", action="append", default=[]), "an add-on folder (repeatable)"),
    ("--enable", dict(metavar="A,B"), "add editor projects to the enabled list, build nothing"),
    ("--disable", dict(metavar="A,B"), "remove editor projects from the enabled list, build nothing"),
    ("--list", dict(action="store_true"), "list the editor projects, build nothing"),
]


def arg_parser():
    import argparse
    p = argparse.ArgumentParser(prog="build_all.py", allow_abbrev=False,
                                description="One build of the complete mod (docs/build/build.md).")
    for name, kw, text in ARGS:
        p.add_argument(name, help=text, **kw)
    return p


def main(argv):
    a = arg_parser().parse_args(argv)
    try:
        if a.list:
            en = enabled_projects()
            for n in project_names():
                print("%s %s" % ("[x]" if n in en else "[ ]", n))
            return 0
        if a.enable or a.disable:
            en = enabled_projects()
            if a.enable:
                en += a.enable.split(",")
            if a.disable:
                drop = set(a.disable.split(","))
                en = [n for n in en if n not in drop]
            print("enabled projects:", ", ".join(set_enabled(en)) or "(none)")
            return 0
        out = a.out
        if a.install_only:
            install(out, clean=a.clean)
            return 0
        if a.luma_only:
            export_luma(a.luma_only, out, a.with_synthetic)
            return 0
        projects = None
        if a.projects:
            projects = [x for x in a.projects.split(",") if x]
        if a.no_projects:
            projects = []
        if a.dev_checks:
            import dev_checks
            dev_checks.turn_on()
        if a.release and (a.projects or a.street3d or a.room_r or a.addon or a.with_synthetic):
            raise BuildError("--release takes no --projects, --street3d, --room-r, --addon or --with-synthetic")
        build(projects, synthetic_local=not a.no_synthetic, lpm=not a.no_lpm_talk,
              obj_px=a.obj_px, clean=a.clean, verify=a.verify,
              verify_full=a.verify_full, out=out, tbin_budget=a.tbin_budget,
              every_head=a.every_head, tbin_heap=a.tbin_heap,
              dist=bool(a.luma), street3d=a.street3d, room_r=a.room_r, addons=a.addon, release=a.release)
        if a.compare:
            compare(out)
        if a.install:
            install(out, clean=a.clean)
        if a.luma:
            export_luma(a.luma, out, a.with_synthetic)
        return 0
    except Exception as e:
        if type(e).__name__ in ("BuildError", "GenError", "CompileError"):
            print("ERROR:", e)
            return 1
        raise


if __name__ == "__main__":
    if sys.argv[1:2] == ["ingest"]:
        import ingest
        sys.exit(ingest.main(sys.argv[2:]))
    sys.exit(main(sys.argv[1:]))
