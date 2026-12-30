# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The package of one build and its install on an SD card, in a folder or in Azahar's user folder."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
TID = "00040000000F4E00"
PLUGIN = os.path.join(ROOT, "plugin", "lpdlc_release.3gx")
GEN = os.path.join(local_paths.WP, "gen")
CHECK_INSTALL = os.path.join(ROOT, "plugin", "tools", "check", "check_install.py")
LIST = "lpdlc/install_files.txt"
REPORT = "BUILD_REPORT.txt"
BACKUP = "NEVER END LOVE PLUS backup %d"
ROOTS = ("luma/plugins/%s/" % TID, "luma/titles/%s/" % TID, "lpdlc/")
PROTECTED = re.compile(
    r"(^|/)(nintendo 3ds|nand|sysdata)/|"
    r"(^|/)lpdlc/(save\.bin|save\.bak|save\.tmp|save[^/]*\.bak|exchange\.bin|date_talks\.(bin|bak|tmp)|toon\.cfg|[^/]*\.log|[^/]*\.log\.old|"
    r"render_log\.txt|render_cmd\.bin|render_fault\.txt|ref_state\.txt|ref_go\.txt|street\.req|date\.req)$",
    re.I)


class InstallError(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def package(out, plugin=PLUGIN):
    """{SD path: source file} of the build in out."""
    try:
        with open(os.path.join(out, "build.json"), encoding="utf-8") as f:
            man = json.load(f)
    except (OSError, ValueError) as e:
        raise InstallError("no build in %s (%s)" % (out, e))
    if not os.path.isfile(plugin):
        raise InstallError("no plugin %s" % plugin)
    files = {"luma/plugins/%s/lpdlc.3gx" % TID: plugin}
    title = "luma/titles/%s/" % TID
    for rel in man["files"]:
        r = rel.replace(os.sep, "/")
        if r == "exefs/code.ips":
            files[title + "code.ips"] = os.path.join(out, rel)
        elif r.startswith("romfs/"):
            files[title + r] = os.path.join(out, rel)
        else:
            raise InstallError("build.json lists %s, which has no place on the SD card" % r)
    sd = os.path.join(out, "sdmc", "lpdlc")
    for r, _, fs in os.walk(sd):
        for f in fs:
            p = os.path.join(r, f)
            files["lpdlc/" + os.path.relpath(p, sd).replace(os.sep, "/")] = p
    for p, src in files.items():
        if not os.path.isfile(src):
            raise InstallError("the build has no %s" % src)
    validate(files)
    return files, man


def validate(files):
    for p in files:
        if not p.startswith(ROOTS) and p != REPORT:
            raise InstallError("%s is outside the package's folders" % p)
        if PROTECTED.search(p):
            raise InstallError("%s is a file the game or the plugin writes; a package never holds it" % p)


def target_path(sd_path, azahar):
    """where an SD path goes in the target."""
    if not azahar:
        return sd_path
    title = "luma/titles/%s/" % TID
    if sd_path == title + "code.ips":
        return "load/mods/%s/exefs/code.ips" % TID
    if sd_path.startswith(title + "romfs/"):
        return "load/mods/%s/%s" % (TID, sd_path[len(title):])
    return "sdmc/" + sd_path


def build_gen(out):
    """the tables the build made (OUT/plugin/gen), or the work folder's plugin tables."""
    own = os.path.join(out, "plugin", "gen")
    return own if os.path.isdir(own) else GEN


def check(files, out, gen=GEN, release=False, log=print):
    """check_install.py on the plugin and the lpdlc files of the package (--release for a release build) -> (ok, output lines)."""
    if not os.path.isdir(gen):
        return False, ["no gen folder %s (the tables the plugin was built with)" % gen]
    stage = os.path.join(out, "install_check")
    listed = set()
    for p, src in files.items():
        if p.startswith(("luma/plugins/", "lpdlc/")):
            dst = os.path.join(stage, "sdmc", *p.split("/"))
            listed.add(os.path.normcase(dst))
            _sync(src, dst)
    for r, _, fs in os.walk(stage):
        for f in fs:
            p = os.path.join(r, f)
            if os.path.normcase(p) not in listed:
                os.remove(p)
    cmd = [sys.executable, CHECK_INSTALL, stage, gen] + (["--release"] if release else [])
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace")
    lines = proc.stdout.splitlines()
    return proc.returncode == 0, lines


def _same(src, dst):
    try:
        a, b = os.stat(src), os.stat(dst)
    except OSError:
        return False
    return a.st_size == b.st_size and sha256(src) == sha256(dst)


def _sync(src, dst):
    """copy src to dst (through dst.tmp) unless dst holds it already -> copied?."""
    if _same(src, dst):
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp"
    if os.path.isdir(tmp) or os.path.isdir(dst):
        raise InstallError("a folder is in the place of the file %s" % dst)
    shutil.copyfile(src, tmp)
    shutil.copystat(src, tmp)
    os.replace(tmp, dst)
    return True


def target_roots(azahar):
    return tuple(target_path(r + "x", azahar)[:-1] for r in ROOTS) + (
        ("load/mods/%s/" % TID,) if azahar else ())


def protected_state(target):
    """{target path: (size, sha256)} of the protected files in the folders an install writes to (the game's own save folders, 'Nintendo 3DS', are outside them)."""
    out = {}
    for top in ("lpdlc", "sdmc/lpdlc", "luma", "sdmc/luma", "load/mods/" + TID):
        base = os.path.join(target, *top.split("/"))
        for r, _, fs in os.walk(base):
            for f in fs:
                p = os.path.join(r, f)
                rel = os.path.relpath(p, target).replace(os.sep, "/")
                if PROTECTED.search(rel):
                    out[rel] = (os.path.getsize(p), sha256(p))
    return out


def previous_files(list_path):
    """the files the last install listed."""
    try:
        with open(list_path, encoding="utf-8") as f:
            lines = [x.strip() for x in f.read().split("\n")]
    except (OSError, UnicodeDecodeError):
        return []
    return [x for x in lines if x and not re.search(r"(^|/)\.\.?(/|$)|[\\:]", x)]


def put_aside(target, places):
    """the files at these places moved to a new backup folder of the target -> its name (None: nothing to move)."""
    if not places:
        return None
    n = 1
    while os.path.exists(os.path.join(target, BACKUP % n)):
        n += 1
    for rel in places:
        dst = os.path.join(target, BACKUP % n, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(os.path.join(target, *rel.split("/")), dst)
    return BACKUP % n


def install(files, man, target, azahar=False, inputs=None, log=print):
    """the package files ({SD path: source}) into target -> summary dict."""
    if not os.path.isdir(target):
        raise InstallError("no folder %s" % target)
    validate(files)
    t0 = time.time()
    before = protected_state(target)
    list_path = os.path.join(target, *target_path(LIST, azahar).split("/"))
    previous = previous_files(list_path)
    want = {target_path(p, azahar): src for p, src in files.items()}
    report = target_path(REPORT, azahar)
    ours = {p.lower() for p in previous}
    others = [rel for rel, src in sorted(want.items()) if rel.lower() not in ours and
              os.path.isfile(os.path.join(target, *rel.split("/"))) and not _same(src, os.path.join(target, *rel.split("/")))]
    if os.path.isfile(os.path.join(target, *report.split("/"))) and not previous:
        others.append(report)
    aside = put_aside(target, others)
    if aside:
        log("KEPT %d files of another mod: %s" % (len(others), aside))
    os.makedirs(os.path.dirname(list_path), exist_ok=True)
    with open(list_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(sorted(set(previous) | set(want))) + "\n")
    removed = 0
    roots = target_roots(azahar)
    for rel in previous:
        if rel in want or rel == report or PROTECTED.search(rel) or not rel.startswith(roots):
            continue
        p = os.path.join(target, *rel.split("/"))
        if os.path.isfile(p):
            os.remove(p)
            removed += 1
    copied = 0
    total = len(want)
    for i, (rel, src) in enumerate(sorted(want.items())):
        dst = os.path.join(target, *rel.split("/"))
        if _sync(src, dst):
            copied += 1
            if sha256(src) != sha256(dst):
                raise InstallError("%s was not written as built" % rel)
        if i % 100 == 0 or i + 1 == total:
            log(".. install %d/%d files" % (i + 1, total))
    with open(list_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(sorted(want)) + "\n")
    with open(os.path.join(target, *report.split("/")), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(build_report(man, files, inputs, aside))
    after = protected_state(target)
    if after != before:
        changed = sorted(set(before) ^ set(after) | {p for p in before if after.get(p) != before[p]})
        raise InstallError("files the game or the plugin wrote changed during the install: %s" % ", ".join(changed))
    log("installed into %s: %d files (%d copied, %d of the previous install removed) in %.0f s; "
        "%d save and log files left as they were" % (target, total, copied, removed, time.time() - t0, len(before)))
    return {"target": target, "files": total, "copied": copied, "removed": removed, "kept": len(before),
            "azahar": azahar, "aside": aside, "others": others}


def build_report(man, files, inputs=None, aside=None):
    lines = ["NEVER END LOVE PLUS build", "",
             "Built: %s" % man.get("time", "-"),
             "Options: %s" % json.dumps(man.get("options", {}), sort_keys=True)]
    for name, v in sorted((inputs or {}).items()):
        lines.append("Input %s: %s" % (name, v))
    if aside:
        lines += ["", "Files of another mod that were in the way are kept in: %s" % aside]
    lines += ["", "Copy luma/ and lpdlc/ to the SD card root; enable game patching and the plugin loader "
              "in Luma3DS.", "", "Files:"]
    for p, src in sorted(files.items()):
        lines.append("%12d  %s" % (os.path.getsize(src), p))
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) < 2 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    out, target = argv[0], argv[1]
    plugin = argv[argv.index("--plugin") + 1] if "--plugin" in argv else PLUGIN
    gen = argv[argv.index("--gen") + 1] if "--gen" in argv else build_gen(out)
    inputs = {}
    if "--inputs" in argv:
        try:
            with open(argv[argv.index("--inputs") + 1], encoding="utf-8") as f:
                chk = json.load(f)
            inputs = {k: "%s  %s" % (v.get("status"), chk.get("paths", {}).get(k) or "-")
                      for k, v in chk.get("inputs", {}).items()}
        except (OSError, ValueError):
            pass
    try:
        files, man = package(out, plugin)
        ok, lines = check(files, out, gen, release=man.get("options", {}).get("release", False))
        for line in lines:
            print(line)
        if not ok:
            raise InstallError("check_install failed: nothing was installed")
        install(files, man, target, azahar="--azahar" in argv, inputs=inputs)
        return 0
    except InstallError as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
