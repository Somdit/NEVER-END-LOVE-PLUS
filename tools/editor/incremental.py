# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Incremental install of editor projects into the build that is already installed in Azahar."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import catalog
import codegen

ROOT = catalog.ROOT
WORK = catalog.WORK
STATE_DIR = os.path.join(WORK, "editor", "incremental")
MANIFEST = "editor_incremental.json"
TBIN_REC = 5379
TID = "00040000000F4E00"
MOD_DIR = os.path.join(os.environ.get("APPDATA", ""), "Azahar", "load", "mods", TID)
IMG_REL = os.path.join("romfs", "img.bin")
VERSION = 1


class IncrementalError(Exception):
    pass


def _ba():
    tools = os.path.normpath(os.path.join(HERE, ".."))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import build_all
    return build_all


def sha1(b):
    return hashlib.sha1(b).hexdigest()


def file_sha1(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def read_index(img_path):
    """(header bytes 0x800, [record table entries], {record: sector})."""
    import unpack_img
    img = unpack_img.Img(img_path)
    try:
        img.f.seek(0)
        hdr = img.f.read(0x800)
        return hdr, [tuple(r) for r in img.records], dict(img.sector)
    finally:
        img.f.close()


def read_tbin(img_path):
    import unpack_img
    img = unpack_img.Img(img_path)
    try:
        if img.offset(TBIN_REC) is None:
            raise IncrementalError("%s has no record %d (TBIN)" % (img_path, TBIN_REC))
        return img.raw_record(TBIN_REC)
    finally:
        img.f.close()


def check_last(img_path):
    _, recs, sectors = read_index(img_path)
    if TBIN_REC not in sectors:
        raise IncrementalError("record %d (TBIN) is missing in %s" % (TBIN_REC, img_path))
    if sectors[TBIN_REC] != max(sectors.values()):
        raise IncrementalError("the TBIN is not the last record of %s (not a tools/build/build_all.py image): use the "
                               "full build" % img_path)
    end = (sectors[TBIN_REC] + 1) * 0x800 + recs[TBIN_REC][2]
    if os.path.getsize(img_path) < end:
        raise IncrementalError("%s is shorter than its TBIN record (truncated?)" % img_path)


def user_azahar_running():
    """paths of running azahar.exe processes outside this project."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-Process azahar -ErrorAction SilentlyContinue | ForEach-Object { $_.Path }"],
                           capture_output=True, text=True, errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    paths = [x.strip() for x in r.stdout.splitlines() if x.strip()]
    work = os.path.normcase(os.path.normpath(WORK))
    return [p for p in paths if not os.path.normcase(os.path.normpath(p)).startswith(work)]


def load_manifest(dest=MOD_DIR):
    p = os.path.join(dest, MANIFEST)
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _save_manifest(dest, m):
    os.makedirs(STATE_DIR, exist_ok=True)
    for p in (os.path.join(dest, MANIFEST), os.path.join(STATE_DIR, MANIFEST)):
        tmp = p + ".tmp"
        json.dump(m, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        os.replace(tmp, p)


def installed_build(dest=MOD_DIR):
    p = os.path.join(dest, "build_install.json")
    try:
        d = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d


def _base(dest, cur, log):
    """-> (base TBIN bytes, manifest or None): the installed TBIN without editor entries."""
    m = load_manifest(dest)
    if m and m.get("written_sha1") == sha1(cur):
        p = os.path.join(STATE_DIR, m["base_file"])
        if not os.path.exists(p):
            raise IncrementalError("the base TBIN backup %s is missing: cannot remove the previous editor entries" % p)
        base = open(p, "rb").read()
        if sha1(base) != m["base_sha1"]:
            raise IncrementalError("the base TBIN backup %s does not match the manifest" % p)
        return base, m
    if m:
        log("the installed TBIN changed since the last editor install (a full build was installed?): "
            "it becomes the new base")
    return cur, None


def _project_keys_in(tbin_bytes, projects):
    """dispatcher keys of `projects` already present in a TBIN."""
    import tempfile
    import scene_db
    fd, tmp = tempfile.mkstemp(suffix=".tbin")
    os.close(fd)
    try:
        open(tmp, "wb").write(tbin_bytes)
        db = scene_db.SceneDb(tmp)
        have = {scene_db.key_to_name(s[0]) for s in db.sinf}
    finally:
        os.remove(tmp)
    hits = []
    for p in projects:
        for g, b, code, key, flag in codegen.tbin_entries(p):
            if key in have:
                hits.append((p.get("name"), key))
    return hits


def status(dest=MOD_DIR):
    out = {"dest": dest, "installed": installed_build(dest), "manifest": load_manifest(dest), "ok": False,
           "reason": ""}
    img = os.path.join(dest, IMG_REL)
    try:
        if not out["installed"] or not os.path.exists(img):
            raise IncrementalError("no installed build in %s (install a full build once first)" % dest)
        check_last(img)
        cur = read_tbin(img)
        m = out["manifest"]
        out["tbin_size"] = len(cur)
        out["state"] = ("editor entries installed" if m and m.get("written_sha1") == sha1(cur)
                        else "stale manifest (installed build changed)" if m else "no editor entries")
        out["ok"] = True
    except IncrementalError as e:
        out["reason"] = str(e)
    return out


def _load(projects):
    ba = _ba()
    out = []
    for p in projects:
        if isinstance(p, str):
            q = ba.load_project(p)
            q["name"] = p
            p = q
        codegen.normalize(p)
        out.append(p)
    return out


def _budget(installed, data_len, base_len, projects):
    import scene_db
    import tbin_heap
    ba = _ba()
    stock = os.path.getsize(scene_db.TBIN)
    heap = ((installed or {}).get("options") or {}).get("tbin_heap", "main")
    total = min(ba.TOTAL_TBIN_BUDGET, tbin_heap.tbin_budget(stock, heap))
    ed = min([int(codegen.settings(p).get("tbin_budget", 1024)) for p in projects] or [1024])
    growth, ed_growth = data_len - stock, data_len - base_len
    if ed_growth > ed:
        raise IncrementalError("the editor projects grow the TBIN by %d bytes, over their budget of %d "
                               "(docs/research/nlpp/nlpp-scene-entry.md 8.5)" % (ed_growth, ed))
    if growth > total:
        raise IncrementalError("the TBIN would grow by %d bytes over stock, over the budget of %d for the %s heap"
                               % (growth, total, heap))
    return {"stock": stock, "size": data_len, "growth": growth, "editor_growth": ed_growth, "budget": total,
            "editor_budget": ed, "heap": heap, "steps_over_stock": (data_len // 0x800 + 1) - (stock // 0x800 + 1)}


def _verify(data, base, projects, log):
    import tempfile
    import scene_db
    import scene_db_write as sw
    fd, tmp = tempfile.mkstemp(suffix=".tbin")
    os.close(fd)
    fd, tb = tempfile.mkstemp(suffix=".tbin")
    os.close(fd)
    try:
        open(tmp, "wb").write(data)
        open(tb, "wb").write(base)
        bad = sw.verify_tbin(tmp, scene_db.TBIN, lambda *a: None)
        bad += sw.verify_tbin(tmp, tb, lambda *a: None)
        if bad:
            raise IncrementalError("TBIN verification failed (%d problems against stock / the installed base)" % bad)
        db = scene_db.SceneDb(tmp)
        for p in projects:
            for g, b, code, key, flag in codegen.tbin_entries(p):
                r = db.root(int(codegen.RTC_NODE[g][1:], 16))
                if not any(any(scene_db.key_to_name(db.sinf[s][0]) == key for s in db.scripts_of(n))
                           for _, i, n in db.walk(r)):
                    raise IncrementalError("%s (%s) is not reachable in %s" % (key, p.get("name"), codegen.RTC_NODE[g]))
    finally:
        os.remove(tmp)
        os.remove(tb)
    log("TBIN verified: stock and installed entries unchanged, new entries reachable")


def _write_tbin(img, data, log):
    """swap the TBIN in place and check that nothing else of the image changed."""
    ba = _ba()
    hdr0, recs0, sec0 = read_index(img)
    off = (sec0[TBIN_REC] + 1) * 0x800
    with open(img, "rb") as f:
        f.seek(max(0, off - (1 << 20)))
        tail0 = f.read(off - max(0, off - (1 << 20)))
    try:
        ba.swap_last_raw(img, TBIN_REC, data, log)
    except ba.BuildError as e:
        raise IncrementalError(str(e))
    hdr1, recs1, sec1 = read_index(img)
    with open(img, "rb") as f:
        f.seek(max(0, off - (1 << 20)))
        tail1 = f.read(off - max(0, off - (1 << 20)))
    pos = 0x800 + TBIN_REC * 20 + 8 - max(0, off - (1 << 20))
    if 0 <= pos < len(tail0):
        tail0 = tail0[:pos] + tail0[pos + 4:]
        tail1 = tail1[:pos] + tail1[pos + 4:]
    same = (hdr0 == hdr1 and sec0 == sec1 and tail0 == tail1
            and all(a == b for i, (a, b) in enumerate(zip(recs0, recs1)) if i != TBIN_REC)
            and recs0[TBIN_REC][:2] + recs0[TBIN_REC][3:] == recs1[TBIN_REC][:2] + recs1[TBIN_REC][3:])
    if not same:
        raise IncrementalError("img.bin check failed after the TBIN write: other records / the header changed")
    if read_tbin(img) != data:
        raise IncrementalError("img.bin check failed: the TBIN read back differs")


def _bank_files():
    return list(_ba().EX_BANK)


def install(projects, log=print, dest=MOD_DIR, check_azahar=True):
    """(re)install exactly `projects` (dicts or names) into the installed build -> manifest."""
    import build as eb
    import synthetic
    import scene_db_write as sw
    ba = _ba()
    projects = _load(projects)
    if check_azahar:
        run = user_azahar_running()
        if run:
            raise IncrementalError("Azahar is running (%s): close the game before installing (it keeps the mod's "
                                   "img.bin open)" % run[0])
    inst = installed_build(dest)
    img = os.path.join(dest, IMG_REL)
    if not inst or not os.path.exists(img):
        raise IncrementalError("no installed build in %s: install a full build once (tools/build/build_all.py --install)" % dest)
    check_last(img)
    full = set(inst.get("projects") or [])
    clash = sorted(full & {p["name"] for p in projects})
    if clash:
        raise IncrementalError("the installed full build already contains %s: rebuild it with the full build, or "
                               "install a full build without them first" % ", ".join(clash))
    cur = read_tbin(img)
    base, old = _base(dest, cur, log)
    dup = _project_keys_in(base, projects)
    if dup:
        raise IncrementalError("the installed TBIN already has entries of %s (%s): it was built with these projects"
                               % (dup[0][0], dup[0][1]))
    ba.check_projects(projects, log)
    stage = os.path.join(STATE_DIR, "stage")
    shutil.rmtree(stage, ignore_errors=True)
    files = {}
    for p in projects:
        d = os.path.join(stage, eb.safe_name(p["name"]))
        os.makedirs(d)
        fl, keys = eb.compile_all(p, d, log)
        for rel in fl:
            files[os.path.normpath(rel)] = os.path.join(d, rel)
    os.makedirs(STATE_DIR, exist_ok=True)
    base_file = "tbin_base_%s.tbin" % sha1(base)[:16]
    bp = os.path.join(STATE_DIR, base_file)
    if not os.path.exists(bp):
        open(bp, "wb").write(base)
    w = sw.TbinWriter(bp)
    entries = []
    for p in projects:
        entries += [[g, key, si] for g, key, si in codegen.add_tbin(w, p, log)]
    data = w.build()
    info = _budget(inst, len(data), len(base), projects)
    _verify(data, base, projects, log)
    owned = set()
    for n in (ba.LIST,) + ba.OLD_LISTS:
        lp = os.path.join(dest, n)
        if os.path.exists(lp):
            owned |= {os.path.normpath(x) for x in open(lp, encoding="utf-8").read().split("\n") if x.strip()}
    prev = load_manifest(dest) or {}
    mine_before = {os.path.normpath(x) for x, h in (prev.get("files") or {}).items()
                   if os.path.isfile(os.path.join(dest, x)) and file_sha1(os.path.join(dest, x)) == h}
    for rel in files:
        if rel in owned:
            raise IncrementalError("%s belongs to the full build's install: change the project's stem" % rel)
        if os.path.exists(os.path.join(dest, rel)) and rel not in mine_before:
            raise IncrementalError("%s exists in the mod and was not placed by the editor: change the stem" % rel)
    bank = dict((old or {}).get("bank") or {})
    nsyn = sum(len(synthetic.synthetic_voices(p)) for p in projects)
    if nsyn:
        bank = _install_bank(dest, bank, log)
    elif bank.get("backups"):
        _restore_bank(dest, bank, log)
        bank = {}
    for rel in sorted(mine_before - set(files)):
        p = os.path.join(dest, rel)
        if os.path.isfile(p):
            os.remove(p)
    placed = {}
    for rel, src in sorted(files.items()):
        dst = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        placed[rel] = file_sha1(dst)
    _write_tbin(img, data, log)
    m = {"format": "nlpp-editor-incremental", "version": VERSION, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
         "installed_build": inst, "projects": [p["name"] for p in projects], "base_sha1": sha1(base),
         "base_file": base_file, "base_size": len(base), "written_sha1": sha1(data), "written_size": len(data),
         "entries": entries, "files": placed, "bank": bank, "budget": info}
    _save_manifest(dest, m)
    log("editor scenes installed incrementally: %d projects, %d script files, TBIN %d -> %d bytes (+%d editor, "
        "+%d over stock of %d)" % (len(projects), len(placed), len(base), len(data), info["editor_growth"],
                                   info["growth"], info["budget"]))
    return m


def _install_bank(dest, bank, log):
    import exbank
    info = exbank.build(log)
    n_std = exbank.std_count()
    mod_bin = os.path.join(dest, "romfs", "SoundEx", "Siren14VoiceEx.bin")
    loc_bin = os.path.join(info["dir"], "SoundEx", "Siren14VoiceEx.bin")
    if not os.path.exists(mod_bin):
        raise IncrementalError("the installed build has no Ex bank (romfs/SoundEx): use the full build")
    src = bank.get("backups", {}).get(os.path.join("romfs", "SoundEx", "Siren14VoiceEx.bin"))
    ref = open(os.path.join(STATE_DIR, src), "rb").read() if src else open(mod_bin, "rb").read()
    if open(loc_bin, "rb").read()[:8 * n_std] != ref[:8 * n_std]:
        raise IncrementalError("the installed Ex bank's standard clips differ from the local bank's: synthetic voices "
                               "need the full build")
    backups = dict(bank.get("backups") or {})
    if not backups:
        bd = os.path.join(STATE_DIR, "bank_backup")
        os.makedirs(bd, exist_ok=True)
        for rel in _bank_files():
            p = os.path.join(dest, rel)
            if os.path.exists(p):
                shutil.copyfile(p, os.path.join(bd, os.path.basename(rel)))
                backups[rel] = os.path.join("bank_backup", os.path.basename(rel))
    exbank.install_into(os.path.join(dest, "romfs"), log)
    return {"backups": backups, "synthetic": info["synthetic"]}


def _restore_bank(dest, bank, log):
    for rel, b in (bank.get("backups") or {}).items():
        shutil.copyfile(os.path.join(STATE_DIR, b), os.path.join(dest, rel))
    log("restored the installed Ex bank (%d files)" % len(bank.get("backups") or {}))


def uninstall(log=print, dest=MOD_DIR, check_azahar=True):
    m = load_manifest(dest)
    if not m:
        raise IncrementalError("no editor scenes are installed incrementally in %s" % dest)
    if check_azahar:
        run = user_azahar_running()
        if run:
            raise IncrementalError("Azahar is running (%s): close the game first" % run[0])
    img = os.path.join(dest, IMG_REL)
    check_last(img)
    cur = read_tbin(img)
    if sha1(cur) != m["written_sha1"]:
        raise IncrementalError("the installed TBIN is not the one the editor wrote (a full build was installed "
                               "since?): nothing to restore; the manifest is kept for inspection")
    base = open(os.path.join(STATE_DIR, m["base_file"]), "rb").read()
    if sha1(base) != m["base_sha1"]:
        raise IncrementalError("the base TBIN backup does not match the manifest")
    _write_tbin(img, base, log)
    removed = 0
    for rel, h in (m.get("files") or {}).items():
        p = os.path.join(dest, rel)
        if os.path.isfile(p) and file_sha1(p) == h:
            os.remove(p)
            removed += 1
    if (m.get("bank") or {}).get("backups"):
        _restore_bank(dest, m["bank"], log)
    for p in (os.path.join(dest, MANIFEST), os.path.join(STATE_DIR, MANIFEST)):
        if os.path.exists(p):
            os.remove(p)
    log("editor scenes uninstalled: TBIN restored (%d bytes), %d script files removed" % (len(base), removed))
    return {"removed": removed, "tbin_size": len(base)}


def main(argv):
    """py tools/editor/incremental.py status | install NAME... | uninstall."""
    if not argv:
        print(main.__doc__)
        return 1
    try:
        if argv[0] == "status":
            print(json.dumps(status(), indent=1, ensure_ascii=False)[:3000])
        elif argv[0] == "install":
            install(argv[1:])
        elif argv[0] == "uninstall":
            uninstall()
    except IncrementalError as e:
        print("REFUSED:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
