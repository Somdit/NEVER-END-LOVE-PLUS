# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Build, install and export an editor project (tools/editor/server.py calls these)."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

import pipeline

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import catalog
import codegen

ROOT = catalog.ROOT
WORK = catalog.WORK
EDITOR = os.path.join(WORK, "editor")
BUILD = os.path.join(EDITOR, "build")
TID = "00040000000F4E00"
MOD_DIR = os.path.join(os.environ.get("APPDATA", ""), "Azahar", "load", "mods", TID)
LIST = "editor_files.txt"
FULL_LIST = "build_files.txt"
STATE = "editor_install.json"
DLC = os.path.join(WORK, "nlpp", "dlc")
BASE_IMGS = [os.path.join(DLC, "today_test", "romfs", "img.bin"),
             os.path.join(DLC, "event_test", "romfs", "img.bin"),
             os.path.join(WORK, "nlpp", "romfs", "img.bin")]
AZAHAR = os.environ.get("AZAHAR") or shutil.which("azahar") or "azahar.exe"
ROM = os.path.join(WORK, "nlpp", "nlpp_nocrypto.3ds")
TBIN_REC = 5379


class BuildError(Exception):
    pass


def safe_name(name):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in name) or "project"


def out_dir(project):
    return os.path.join(BUILD, safe_name(project.get("name", "project")))


def base_img(project):
    p = (project.get("settings") or {}).get("base_img")
    if p:
        return p
    return next((x for x in BASE_IMGS if os.path.exists(x)), BASE_IMGS[-1])


def used_stems(project=None):
    """{stem: where} of every script file NLPP or a DLC build already uses."""
    out = {}
    d = os.path.join(WORK, "nlpp", "romfs", "script", "bin", "script")
    for f in os.listdir(d) if os.path.isdir(d) else ():
        out.setdefault(f.split(".")[0], "romfs")
    if os.path.isdir(DLC):
        for sub in sorted(os.listdir(DLC)):
            p = os.path.join(DLC, sub, "romfs", "script", "bin", "script")
            if os.path.isdir(p):
                for f in os.listdir(p):
                    out.setdefault(f.split(".")[0], "dlc/" + sub)
    mine = set()
    for name in (LIST, FULL_LIST):
        lp = os.path.join(MOD_DIR, name)
        if os.path.exists(lp):
            mine |= {os.path.basename(x).split(".")[0] for x in open(lp, encoding="utf-8").read().split("\n") if x}
    try:
        inc = json.load(open(os.path.join(MOD_DIR, "editor_incremental.json"), encoding="utf-8"))
        mine |= {os.path.basename(x).split(".")[0] for x in inc.get("files") or {}}
    except (OSError, ValueError):
        pass
    p = os.path.join(MOD_DIR, "romfs", "script", "bin", "script")
    if os.path.isdir(p):
        for f in os.listdir(p):
            s = f.split(".")[0]
            if s not in mine:
                out.setdefault(s, "installed mod")
    return out


def check_stems(project):
    """problems with the project's stems (in use elsewhere, wrong letter, outside 600-699)."""
    s = codegen.settings(project)
    used = used_stems()
    probs = []
    for g, stem in s["stems"].items():
        letter = codegen.GIRLS[g]["letter"]
        if len(stem) != 4 or stem[0] != letter or not stem[1:].isdigit():
            probs.append("%s: stem %r must be %s + 3 digits" % (g, stem, letter))
            continue
        if not 600 <= int(stem[1:]) <= 699:
            probs.append("%s: stem %s is outside the editor range 600-699" % (g, stem))
        if stem in used:
            probs.append("%s: stem %s is already used (%s)" % (g, stem, used[stem]))
    return probs


def suggest_stems():
    used = used_stems()
    out = {}
    for g, v in codegen.GIRLS.items():
        out[g] = next(("%s%03d" % (v["letter"], n) for n in range(600, 700)
                       if "%s%03d" % (v["letter"], n) not in used), None)
    return out


def _sha1(b):
    return hashlib.sha1(b).hexdigest()


def check_bundle(project, res, label):
    import lint
    names = lint.key_names(project)
    try:
        import vr_adapt
        bad = vr_adapt.check_compiled(res["sbin"], res["dbin"], label)
    except ImportError:
        import nlpscript as ns
        bad = []
        for kb, sob, sdl in res["blocks"]:
            if not codegen.fits((len(sob), len(sdl))):
                bad.append("%s %s: code block %d bytes / text block %d bytes > %d / %d" % (
                    label, ns.key_name(kb), len(sob), len(sdl), codegen.SOB_MAX, codegen.SDL_MAX))
    out = []
    for b in bad:
        key = next((k for k in sorted(names, key=len, reverse=True) if k in b), None)
        scene = ("场景「%s」 " % names[key]) if key else ""
        if "bytes >" in b:
            b += "（加载器的缓冲区上限，超出部分被截断，游戏会卡死）"
        out.append(scene + b)
    return out


def compile_all(project, out, log=print):
    import compile as cc
    files = []
    keys = {}
    stats = []
    for g in codegen.GIRLS:
        for variant in codegen.VARIANTS:
            gen = codegen.generate(project, g, variant)
            if gen is None:
                break
            src, rows, notes = gen
            stem = codegen.settings(project)["stems"][g]
            sd = os.path.join(out, "src", variant)
            os.makedirs(sd, exist_ok=True)
            open(os.path.join(sd, stem + ".txt"), "w", encoding="utf-8", newline="\n").write(src)
            open(os.path.join(sd, stem + ".csv"), "w", encoding="utf-8", newline="").write(codegen.csv_text(rows))
            ctx = cc.Context()
            try:
                res = cc.compile_text(src, rows, ctx, plain=True)
            except cc.CompileError as e:
                raise BuildError("compile %s (%s): %s" % (stem, variant, e))
            if ctx.unresolved_voices:
                log("warning: %s unresolved voices %s" % (stem, ctx.unresolved_voices[:5]))
            bad = check_bundle(project, res, "%s/%s" % (variant, stem))
            if bad:
                raise BuildError("脚本 %s（%s）不能用：\n%s" % (stem, variant, "\n".join("- " + b for b in bad)))
            bd = os.path.join(out, "romfs", "script", "bin", variant)
            os.makedirs(bd, exist_ok=True)
            for ext, data in ((".sbin2", res["sbin"]), (".dbin2", res["dbin"])):
                open(os.path.join(bd, stem + ext), "wb").write(data)
                files.append(os.path.join("romfs", "script", "bin", variant, stem + ext))
            if variant == "script":
                import nlpscript as ns
                stats.append("%s: %d blocks, %d lines, %d + %d bytes" % (
                    stem, len(res["blocks"]), len(rows), len(res["sbin"]), len(res["dbin"])))
                for sc in project["scenes"]:
                    if sc.get("girl") == g:
                        keys[sc["id"]] = codegen.scene_key(project, sc)
                log("compiled %s: %s" % (stem, ", ".join(ns.key_name(b[0]) for b in res["blocks"])))
    for s in stats:
        log(s)
    return files, keys


def check_project(project, log=print, label=None):
    """the checks that stop a build: stems (in use elsewhere, wrong letter, range) and the 检查 panel's rules (lint.py: errors stop, warnings go to the log)."""
    codegen.normalize(project)
    pre = "[%s] " % label if label else ""
    probs = check_stems(project)
    if probs:
        raise BuildError(pre + "; ".join(probs))
    import lint
    rep = lint.run(project)
    for it in rep["items"]:
        if it["level"] == "warn":
            log("%s检查 警告: %s%s" % (pre, "[%s] " % it["scene_name"] if it.get("scene") else "", it["msg"]))
    split = ["%s -> %d 块" % (s["key"], len(s["blocks"])) for s in rep["scenes"].values() if s["split"]]
    if split:
        log("%s自动拆分（块大小上限 %d / %d 字节）: %s" % (pre, codegen.SOB_MAX, codegen.SDL_MAX, ", ".join(split)))
    if rep["errors"]:
        raise BuildError("%s检查发现 %d 个错误，没有构建：\n%s" % (pre, rep["errors"], lint.format_errors(rep)))
    return rep


def _build_all():
    tools = os.path.normpath(os.path.join(HERE, ".."))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import build_all
    return build_all


def build(project, log=print, with_img=None):
    """check + compile one project and check the merged TBIN with it (no img.bin: the full build makes the only one)."""
    check_project(project, log)
    out = out_dir(project)
    os.makedirs(out, exist_ok=True)
    for sub in ("romfs", "src"):
        p = os.path.join(out, sub)
        if os.path.isdir(p):
            shutil.rmtree(p)
    for f in ("img_state.json",):
        if os.path.exists(os.path.join(out, f)):
            os.remove(os.path.join(out, f))
    files, keys = compile_all(project, out, log)
    ba = _build_all()
    others = [ba.load_project(n) for n in ba.enabled_projects() if n != project.get("name")]
    for p in others:
        codegen.normalize(p)
    try:
        base, binfo = ba.merged_tbin(others, lambda *a: None, path=os.path.join(out, "05379_TBIN.base.tbin"))
        data, info = ba.tbin_preview(project, log)
    except (ba.BuildError, SystemExit) as e:
        raise BuildError(str(e))
    open(os.path.join(out, "05379_TBIN.tbin"), "wb").write(data)
    growth = len(data) - len(base)
    log("TBIN with this project: %d bytes (+%d by this project, +%d over the stock record in all; projects %s)" % (
        len(data), growth, info["growth"], ", ".join(info["projects"])))
    enabled = project.get("name") in ba.enabled_projects()
    log("this project is %s the full build (安装 adds it)" % ("in" if enabled else "NOT YET in"))
    info = {"project": project.get("name"), "time": time.strftime("%Y-%m-%d %H:%M:%S"), "files": files,
            "keys": keys, "tbin_growth": growth, "tbin_total_growth": info["growth"], "img": False,
            "enabled": enabled, "tbin_entries": [list(e) for e in codegen.tbin_entries(project)],
            "gate_flags": ["%#x" % f for f in codegen.GATE_FLAGS[:len(codegen.BANDS[codegen.settings(project)["bands"]])]]}
    json.dump(info, open(os.path.join(out, "build.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    log("build done: %d files in %s" % (len(files), out))
    return info


def _projects_with(project, projects=None):
    """the enabled list (or `projects`) with this project added."""
    ba = _build_all()
    names = list(ba.enabled_projects() if projects is None else projects)
    if project is not None and project.get("name") not in names:
        names.append(project.get("name"))
    return names


def build_options(options=None):
    """dialog / CLI options -> build_all.build keyword arguments (None: the installed build's options)."""
    return pipeline.clean_build_options(pipeline.default_build_options() if options is None else options)


def install_plan(project, projects=None):
    """what install() would do, for the confirm dialog."""
    ba = _build_all()
    names = _projects_with(project, projects)
    plan = ba.plan_summary(names)
    plan["build_options"] = pipeline.default_build_options()
    try:
        import incremental
        plan["incremental"] = incremental.status()
    except Exception as e:
        plan["incremental"] = {"ok": False, "reason": str(e)}
    plan["installed"] = pipeline.source_summary()["installed"]
    if project is not None and project.get("name") not in ba.enabled_projects():
        plan["notes"].insert(0, "%s is added to the projects of the full build (work/editor/enabled_projects.json)"
                             % project.get("name"))
    import synthetic
    nsyn = sum(len(synthetic.synthetic_voices(ba.load_project(n))) for n in names if n != project.get("name"))
    nsyn += len(synthetic.synthetic_voices(project))
    if nsyn:
        plan["notes"].append("%d SYNTHETIC voices: the local Ex bank (standard + synthetic clips, local use only) "
                             "goes into romfs/SoundEx and lipsync_jpn_ex.lip" % nsyn)
    plan["enabled"] = ba.enabled_projects()
    return plan


def install(project, log=print, dest=MOD_DIR, projects=None, options=None):
    """full build with this project enabled (plus the enabled list or `projects`), then the install into Azahar's mod folder."""
    ba = _build_all()
    names = ba.set_enabled(_projects_with(project, projects))
    kw = build_options(options)
    log("full build options: %s" % (", ".join("%s=%s" % kv for kv in sorted(kw.items())) or "(none)"))
    try:
        ba.build(names, log, **kw)
        return ba.install(ba.OUT, dest, log=log)
    except ba.BuildError as e:
        raise BuildError(str(e))


def install_incremental(project, log=print, projects=None):
    """the editor's default install (incremental.py): only this project + the enabled ones (or `projects`) into the build already installed in Azahar - scripts and the TBIN record."""
    import incremental
    ba = _build_all()
    names = ba.set_enabled(_projects_with(project, projects))
    projs = []
    for n in names:
        if n == project.get("name"):
            p = project
        else:
            p = ba.load_project(n)
            p["name"] = n
        projs.append(p)
    try:
        return incremental.install(projs, log)
    except incremental.IncrementalError as e:
        raise BuildError("增量安装没有进行：%s" % e)


def uninstall_incremental(log=print):
    import incremental
    try:
        return incremental.uninstall(log)
    except incremental.IncrementalError as e:
        raise BuildError("卸载没有进行：%s" % e)


def export_luma(project, target, log=print, include_synthetic=False, projects=None, options=None):
    """the full build (this project + the enabled ones) as a Luma3DS package in TARGET."""
    if not target:
        raise BuildError("no target directory")
    ba = _build_all()
    names = ba.set_enabled(_projects_with(project, projects))
    kw = build_options(options)
    log("full build options: %s" % (", ".join("%s=%s" % kv for kv in sorted(kw.items())) or "(none)"))
    try:
        ba.build(names, log, dist=True, **kw)
        ba.export_luma(target, ba.OUT, include_synthetic, log)
    except ba.BuildError as e:
        raise BuildError(str(e))
    return os.path.join(target, "luma", "titles", TID)


def uninstall(dest=MOD_DIR, log=print):
    """remove the files an older per-project install listed in editor_files.txt (the full build's install replaces that list with build_files.txt)."""
    lp = os.path.join(dest, LIST)
    if not os.path.exists(lp):
        return 0
    n = 0
    for rel in open(lp, encoding="utf-8").read().split("\n"):
        p = os.path.join(dest, rel)
        if rel and rel != os.path.join("romfs", "img.bin") and os.path.isfile(p):
            os.remove(p)
            n += 1
    os.remove(lp)
    log("removed %d editor files from %s" % (n, dest))
    return n


def launch(log=print):
    if not os.path.exists(AZAHAR):
        raise BuildError("Azahar not found: %s" % AZAHAR)
    if not os.path.exists(ROM):
        raise BuildError("ROM not found: %s" % ROM)
    subprocess.Popen([AZAHAR, ROM], cwd=os.path.dirname(AZAHAR))
    log("started %s %s" % (AZAHAR, ROM))


def cli_options(argv):
    """the build flags of argv on top of the installed build's options."""
    o = dict(pipeline.default_build_options())
    if "--every-head" in argv:
        v = argv[argv.index("--every-head") + 1]
        o["every_head"] = None if v in ("none", "0", "off") else v
    for flag, key in (("--street3d", "street3d"), ("--room-r", "room_r")):
        if flag in argv:
            o[key] = True
        if "--no-" + flag[2:] in argv:
            o[key] = False
    if "--tbin-heap" in argv:
        o["tbin_heap"] = argv[argv.index("--tbin-heap") + 1]
    return o


def main(argv):
    """py tools/editor/build.py PROJECT [--install] [--luma DIR [--with-synthetic]] [--every-head b|none] [--street3d|--no-street3d] [--room-r] [--tbin-heap H] PROJECT alone: check + compile."""
    if not argv:
        print(main.__doc__)
        return 1
    path = os.path.join(EDITOR, "projects", argv[0] + ".json")
    project = json.load(open(path, encoding="utf-8"))
    project["name"] = argv[0]
    options = cli_options(argv)
    try:
        build(project)
        if "--install" in argv:
            for n in install_plan(project).get("notes", ()):
                print("note:", n)
            install(project, options=options)
        if "--luma" in argv:
            export_luma(project, argv[argv.index("--luma") + 1], include_synthetic="--with-synthetic" in argv,
                        options=options)
    except BuildError as e:
        print("ERROR:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
