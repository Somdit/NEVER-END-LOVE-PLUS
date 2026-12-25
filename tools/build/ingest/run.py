# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The ingest command."""
import hashlib
import json
import os
import subprocess
import time

from . import check, ctr, derive, extract, sources

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import pythons
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
WORK = local_paths.WORK
EVERY_DECRYPT = os.path.join(ROOT, "tools", "every", "ui", "every_decrypt.py")
LPE = os.path.join(ROOT, "tools", "every", "client", "lpe.py")
PY37 = pythons.command("3.7")
INPUTS = ("nlpp", "every", "arcade")


class IngestError(Exception):
    pass


def log(msg):
    print(msg, flush=True)


def sha1_file(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def tool_sources(extra=()):
    """{repo path: sha1} of the ingest package and the tools a step runs."""
    files = [os.path.join(HERE, f) for f in sorted(os.listdir(HERE)) if f.endswith(".py")] + list(extra)
    return {os.path.relpath(p, ROOT).replace(os.sep, "/"): sha1_file(p) for p in files}


class Progress:
    """'.. <step> <done>/<total> MB' lines, about every 2 % and at least every 64 MB."""

    def __init__(self, step, total):
        self.step, self.total, self.done, self.last = step, max(total, 1), 0, -1

    def __call__(self, n):
        self.done += n
        mb = self.done >> 20
        if mb - self.last >= max(64, (self.total >> 20) // 50) or self.done >= self.total:
            self.last = mb
            log(".. %s %d/%d MB" % (self.step, mb, self.total >> 20))


def _outputs(written, work):
    out = {}
    for p in sorted(written):
        st = os.stat(p)
        out[os.path.relpath(p, work).replace(os.sep, "/")] = [st.st_size, st.st_mtime_ns]
    return out


def _current(fp_path, want, work):
    try:
        with open(fp_path, encoding="utf-8") as f:
            fp = json.load(f)
    except (OSError, ValueError):
        return None
    if {k: fp.get(k) for k in want} != want:
        return None
    for rel, (size, mtime) in fp["outputs"].items():
        try:
            st = os.stat(os.path.join(work, *rel.split("/")))
        except OSError:
            return None
        if st.st_size != size or st.st_mtime_ns != mtime:
            return None
    return fp


def _previous(fp_path, work):
    try:
        with open(fp_path, encoding="utf-8") as f:
            return {os.path.join(work, *rel.split("/")) for rel in json.load(f)["outputs"]}
    except (OSError, ValueError, KeyError):
        return set()


def step(name, work, want, fn, force=False):
    """run fn() -> (written paths, info) unless the step's fingerprint is current."""
    fp_path = os.path.join(work, "ingest", name + ".json")
    if not force:
        fp = _current(fp_path, want, work)
        if fp is not None:
            log("= ingest/%s (current: %s, %d files)" % (name, fp.get("time"), len(fp["outputs"])))
            return fp
    log("> ingest/%s" % name)
    t0 = time.time()
    written, info = fn(_previous(fp_path, work))
    fp = dict(want, outputs=_outputs(written, work), info=info, time=time.strftime("%Y-%m-%d %H:%M:%S"),
              seconds=round(time.time() - t0, 1))
    os.makedirs(os.path.dirname(fp_path), exist_ok=True)
    with open(fp_path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(fp, f, indent=0, ensure_ascii=False)
    os.replace(fp_path + ".tmp", fp_path)
    log("< ingest/%s: %.1f s" % (name, fp["seconds"]))
    return fp


def verify_written(name, got, scanned):
    """the files written hash as the input's inner files did."""
    bad = [p for p, v in got.items() if scanned.get(p) != v]
    if bad:
        raise IngestError("%s: %d files were not written as read (%s)" % (name, len(bad), bad[0]))


def ingest_nlpp(path, work, scanned, force):
    src = sources.open_source("nlpp", path)
    want_code = check.load_manifest("nlpp")["groups"]["code"]["full"]
    total = sum(v[0] for v in scanned.values())

    def run(previous):
        got, covered = extract.nlpp(src, work, scanned, want_code, log, Progress("nlpp", total))
        verify_written("nlpp", got, scanned)
        extract.prune(os.path.join(work, "nlpp", "romfs"), covered, previous, log)
        return covered, {"kind": src.kind, "title_id": src.title_id, "files": len(got)}
    return step("nlpp", work, {"input": sources.identity(path), "tools": tool_sources()}, run, force)


def ingest_every(path, work, scanned, force):
    src = sources.open_source("every", path)
    total = sum(v[0] for p, v in scanned.items() if not p.startswith("obb/"))
    if src.kind != "work":
        total += os.path.getsize(src.path) if src.kind == "xapk" else sum(
            z.size for z in list(src.obbs.values()) + src.apks[:1])

    def run(previous):
        got, covered = extract.every(src, work, scanned, log, Progress("every", total))
        verify_written("every", got, {p: v for p, v in scanned.items() if not p.startswith("obb/")})
        for d in ("bindata", "apkdata"):
            extract.prune(os.path.join(work, d), covered, previous, log)
        return covered, {"kind": src.kind, "files": len(got)}
    return step("every", work, {"input": sources.identity(path), "tools": tool_sources()}, run, force)


def ingest_decrypt(work, every_scan, force):
    """every_decrypt.py (Python 3.7, UnityPy) over the work folder's XAPK and bin data."""
    out = os.path.join(work, "every_decrypted")

    def run(previous):
        cmd = PY37 + ["-u", "-X", "utf8", os.path.join(HERE, "decrypt_obb.py"), work]
        log("running: %s" % " ".join(cmd))
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace")
        for line in p.stdout:
            log("   " + line.rstrip())
        if p.wait() != 0:
            raise IngestError("every_decrypt.py failed (exit code %d)" % p.returncode)
        written = set()
        for sub in ("bundles", "lists", "font"):
            for r, _, fs in os.walk(os.path.join(out, sub)):
                written |= {os.path.join(r, f) for f in fs}
        written |= {os.path.join(out, f) for f in ("inventory.json", "localization.json", "localization_en.json",
                                                   "date_ui.json")}
        inv = json.load(open(os.path.join(out, "inventory.json"), encoding="utf-8"))
        return written, {"bundles": len(inv["bundles"]), "lists": len(inv["lists"]), "verified": inv.get("verified")}
    want = {"input": check.tree_hash(every_scan), "tools": tool_sources((EVERY_DECRYPT, LPE))}
    return step("every_decrypt", work, want, run, force)


def parse(argv):
    opts = {"cards": None, "check": False, "force": False, "work": WORK, "no_cards": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--nlpp", "--every", "--arcade", "--work"):
            if i + 1 >= len(argv):
                raise IngestError("%s needs a path" % a)
            opts[a[2:]] = argv[i + 1]
            i += 2
        elif a == "--cards":
            if i + 1 >= len(argv):
                raise IngestError("--cards needs a folder")
            opts["cards"] = (opts["cards"] or []) + [argv[i + 1]]
            i += 2
        elif a == "--dev-checks":
            import dev_checks
            dev_checks.turn_on()
            i += 1
        elif a in ("--check", "--force", "--no-cards"):
            opts[a[2:].replace("-", "_")] = True
            i += 1
        elif a in ("-h", "--help"):
            print(__doc__)
            raise SystemExit(0)
        else:
            raise IngestError("unknown option %s (see --help)" % a)
    return opts


def remembered(work):
    try:
        with open(os.path.join(work, "ingest", "inputs.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def check_all(paths, work):
    """{input: check_input result} with progress lines."""
    cache = check.ScanCache(os.path.join(work, "ingest", "scans.json"))
    results = {}
    for name in INPUTS:
        p = paths.get(name)
        prog = {"last": -1}
        total = sum(g["bytes"] for g in check.load_manifest(name)["groups"].values())

        def progress(done, path, name=name, prog=prog, total=total):
            mb = done >> 26
            if mb != prog["last"]:
                prog["last"] = mb
                log(".. check %s %d/%d MB" % (name, min(done, total) >> 20, total >> 20))
        log("> check/%s" % name if p else "= check/%s (not set)" % name)
        results[name] = check.check_input(name, p, cache, progress)
        r = results[name]
        log("%s: %s%s" % (name, r["status"], " (%s)" % r["fact"] if r.get("fact") else ""))
    cards = paths.get("cards") or []
    img, vid, aud = check.card_folders(cards)
    results["cards"] = {"status": "Found" if img or vid or aud else ("Not set" if not cards else "Missing"),
                        "fact": "%d images, %d videos, %d audio" % (img, vid, aud) if cards else "", "groups": {},
                        "coverage": check.card_coverage(work) if cards else None}
    return results


def main(argv):
    try:
        opts = parse(argv)
        work = os.path.abspath(opts["work"])
        paths = remembered(work)
        for name in INPUTS:
            if name in opts:
                paths[name] = os.path.abspath(opts[name]) if opts[name] else None
        if opts["no_cards"]:
            paths["cards"] = []
        if opts["cards"]:
            paths["cards"] = [os.path.abspath(p) for p in opts["cards"]]
        save_json(os.path.join(work, "ingest", "inputs.json"), paths)
        if paths.get("arcade"):
            local_paths.ARCADE = paths["arcade"]
        log("== ingest: inputs into %s" % work)
        results = check_all(paths, work)
        feats = check.features(results)
        for f, s, why in feats:
            log("feature %s: %s%s" % (f, s, " (%s)" % why if why else ""))
        save_json(os.path.join(work, "ingest", "check.json"), {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"), "paths": paths,
            "inputs": {k: {x: v[x] for x in ("status", "fact", "info", "files") if x in v} for k, v in results.items()},
            "groups": {k: {g: check.group_status(r) for g, r in v["groups"].items()} for k, v in results.items()},
            "features": feats, "required": list(check.REQUIRED)})
        if opts["check"]:
            return 0
        cache = check.ScanCache(os.path.join(work, "ingest", "scans.json"))
        if results["nlpp"]["status"] == "Ready":
            ingest_nlpp(paths["nlpp"], work, cache.data["nlpp"]["files"], opts["force"])
        if results["every"]["status"] == "Ready":
            ingest_every(paths["every"], work, cache.data["every"]["files"], opts["force"])
            ingest_decrypt(work, cache.data["every"]["files"], opts["force"])
        bad = [n for n in check.REQUIRED if results[n]["status"] != "Ready"]
        if bad:
            raise IngestError("not ready: %s" % ", ".join("%s (%s)" % (n, results[n]["status"]) for n in bad))
        if os.path.normcase(work) != os.path.normcase(WORK):
            raise IngestError("the derived steps write $LPDLC_WORK (%s), not --work %s: set LPDLC_WORK instead"
                              % (WORK, work))
        import fetch_tools
        try:
            for name in fetch_tools.BUILD:
                fetch_tools.fetch(name, log)
        except fetch_tools.FetchError as e:
            raise IngestError("fetching the tools: %s" % e)
        with derive.open_cache(log) as cache:
            derive.run_all(cache, log, force=opts["force"])
        log("ingest done: %s" % work)
        return 0
    except (IngestError, sources.SourceError, ctr.FormatError, derive.DeriveError) as e:
        log("ERROR: %s" % e)
        return 1
