# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The player's inputs against the input manifests (tools/build/manifests/*.json), and what that means for each feature of the release."""
import hashlib
import json
import os
import time

from . import ctr, sources

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFESTS = os.path.normpath(os.path.join(HERE, "..", "manifests"))
MANIFEST = {"nlpp": "nlpp-jpn-1.0.json", "every": "every-2.0.0.json", "arcade": "arcade-colorful-clip.json"}
NLPP_TITLE = "00040000000F4E00"
NLPP_PRODUCT = "CTR-P-BLPJ"
HASH_DIGITS = 16
REQUIRED = ("nlpp", "every", "arcade")

FEATURES = [
    ("Plugin core", ("nlpp:code", "nlpp:romfs")),
    ("EVERY heads and hair", ("nlpp:romfs", "every:player", "every:bindata")),
    ("Card mode", ("every:il2cpp", "every:player", "every:bindata")),
    ("Card art", ("cards",)),
    ("カード成長", ("every:il2cpp", "every:bindata")),
    ("Date plan and session", ("every:player", "every:bindata")),
    ("Date tutorial", ("every:obb:tutorial_navi",)),
    ("Communication", ("nlpp:romfs", "every:bindata")),
    ("School", ("every:bindata", "every:obb:command_school", "every:obb:mission_")),
    ("Fashion shop", ("every:obb:cloth_icon",)),
    ("EVERY sounds and voices", ("every:bindata",)),
    ("今日は何の日", ("arcade:read",)),
    ("Arcade date talk", ("arcade:read",)),
]


def tree_hash(entries):
    """entries: {path: [size, full sha256]}."""
    lines = "".join("%s\t%d\t%s\n" % (p, s, h) for p, (s, h) in sorted(entries.items()))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def load_manifest(name):
    with open(os.path.join(MANIFESTS, MANIFEST[name]), encoding="utf-8") as f:
        return json.load(f)


def group_of(manifest, path):
    """the manifest group a scanned path belongs to (the group whose prefix it starts with)."""
    best = None
    for g, spec in manifest["groups"].items():
        for prefix in spec["prefixes"]:
            if path == prefix or path.startswith(prefix):
                if best is None or len(prefix) > best[1]:
                    best = (g, len(prefix))
    return best[0] if best else None


def scan(src, progress=None, want_code_sha256=None):
    """{inner path: [size, sha256]} of a source (sources.py)."""
    out = {}
    done = 0
    walk = src.walk(want_code_sha256) if isinstance(src, sources.NlppSource) else src.walk()
    for path, size, chunks in walk:
        h = hashlib.sha256()
        for b in chunks():
            h.update(b)
            done += len(b)
            if progress:
                progress(done, path)
        out[path] = [size, h.hexdigest()]
    return out


class ScanCache:
    """scans by input identity (sources.identity), so an unchanged input is not read again."""

    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def get(self, name, ident):
        e = self.data.get(name)
        return e["files"] if e and e.get("identity") == ident else None

    def put(self, name, ident, files, info):
        self.data[name] = {"identity": ident, "files": files, "info": info, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)


def compare(manifest, scanned):
    """per manifest group: {'expected', 'found', 'missing': [...], 'different': [...], 'tree': bool}."""
    by_group = {g: {} for g in manifest["groups"]}
    for path, v in scanned.items():
        g = group_of(manifest, path)
        if g is not None:
            by_group[g][path] = v
    out = {}
    for g, spec in manifest["groups"].items():
        have = by_group[g]
        listed = spec.get("files", {})
        missing = sorted(p for p in listed if p not in have)
        different = sorted(p for p, v in listed.items()
                           if p in have and (have[p][0] != v[0] or have[p][1][:HASH_DIGITS] != v[1]))
        out[g] = {"expected": spec.get("count", len(listed)), "found": len(have), "missing": missing,
                  "different": different, "tree": tree_hash(have) == spec["tree"]}
    return out


def group_status(r):
    if r["missing"] or r["found"] < r["expected"]:
        return "Missing"
    if r["different"] or not r["tree"]:
        return "Wrong version"
    return "Ready"


def input_status(groups):
    """the worst group status of an input -> (status, short fact: how many files are missing or differ, and in which group when the input has more than one)."""
    rank = {"Ready": 0, "Wrong version": 1, "Missing": 2}
    worst, fact = "Ready", ""
    for g, r in groups.items():
        s = group_status(r)
        if rank[s] > rank[worst]:
            worst = s
            n = len(r["missing"]) or len(r["different"]) or abs(r["expected"] - r["found"])
            fact = "%d files" % n if n else "file list"
            if len(groups) > 1:
                fact = "%s: %s" % (g, fact)
    return worst, fact


def check_input(name, path, cache=None, progress=None):
    """{'status', 'fact', 'kind', 'groups', 'info'} for one input path."""
    if not path:
        return {"status": "Not set", "fact": "", "groups": {}}
    if not os.path.exists(path):
        return {"status": "Not found", "fact": "", "groups": {}}
    try:
        src = sources.open_source(name, path)
    except ctr.Encrypted:
        return {"status": "Encrypted", "fact": "decrypted dump needed", "groups": {}}
    except (sources.SourceError, ctr.FormatError) as e:
        return {"status": "Missing", "fact": str(e), "groups": {}}
    info = {"kind": src.kind}
    if name == "nlpp" and src.kind != "folder":
        info.update(title_id=src.title_id, product_code=src.product_code)
        if src.title_id != NLPP_TITLE or src.product_code != NLPP_PRODUCT:
            return {"status": "Wrong version", "fact": "title %s %s" % (src.title_id, src.product_code),
                    "groups": {}, "info": info}
    manifest = load_manifest(name)
    ident = sources.identity(path)
    scanned = cache.get(name, ident) if cache else None
    if scanned is None:
        want = manifest["groups"]["code"]["full"] if name == "nlpp" else None
        scanned = scan(src, progress, want) if name == "nlpp" else scan(src, progress)
        if cache:
            cache.put(name, ident, scanned, info)
    groups = compare(manifest, scanned)
    status, fact = input_status(groups)
    return {"status": status, "fact": fact, "groups": groups, "info": info, "files": len(scanned)}


def card_coverage(work):
    """{'art', 'cards', 'voices', 'voice_slots'} of the card matcher's mapping (<work>/card_match/card_mapping.json, tools/build/cardmatch/mapping.py): the entries the matcher took or the player chose whose file is still there with its size."""
    try:
        with open(os.path.join(work, "card_match", "card_mapping.json"), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        return None

    def live(e):
        try:
            return e.get("source") in ("auto", "confirmed", "manual") and os.path.getsize(e["path"]) == e.get("size")
        except (OSError, KeyError):
            return False
    totals = m.get("totals", {})
    return {"art": sum(1 for e in m.get("art", {}).values() if live(e)), "cards": totals.get("cards", 0),
            "voices": sum(1 for e in m.get("voices", {}).values() if live(e)),
            "voice_slots": totals.get("voices", 0)}


def card_folders(paths):
    """ under the card art folders, by extension (a count for the status line; the matcher reads the files by content)."""
    img = vid = aud = 0
    for p in paths:
        for _, _, fs in os.walk(p):
            for f in fs:
                low = f.lower()
                img += low.endswith((".jpg", ".jpeg", ".png", ".webp"))
                vid += low.endswith((".mp4", ".webm", ".mov", ".mkv"))
                aud += low.endswith((".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac", ".opus"))
    return img, vid, aud


def _requirement_ok(req, results):
    parts = req.split(":")
    name = parts[0]
    r = results.get(name)
    if name == "cards":
        cov = (r or {}).get("coverage")
        if cov and (cov["art"] or cov["voices"]):
            return True, "%d/%d cards, %d/%d voices" % (cov["art"], cov["cards"], cov["voices"], cov["voice_slots"])
        return False, "not matched" if r and r["status"] == "Found" else "needs card art"
    if r is None or r["status"] in ("Not set", "Not found", "Encrypted"):
        return False, "needs %s" % LABEL[name]
    if len(parts) == 2:
        g = r["groups"].get(parts[1])
        s = group_status(g) if g is not None else r["status"]
        return s == "Ready", "%s %s" % (LABEL[name], s.lower())
    prefix = parts[2]
    bad = 0
    for g in ("obb_main", "obb_patch"):
        r_g = r["groups"].get(g)
        if r_g is None:
            continue
        man = OBB_GROUPS.get(name, {}).get(g, {})
        for p in r_g["missing"] + r_g["different"]:
            if man.get(p, "").startswith(prefix):
                bad += 1
    return bad == 0, "%s %s: %d bundles" % (LABEL[name], prefix.rstrip("_"), bad) if bad else ""


LABEL = {"nlpp": "NLPP", "every": "EVERY", "arcade": "arcade", "cards": "card art"}
OBB_GROUPS = {}


def features(results):
    """[(feature, 'Ready' / 'Skipped', reason)] for the input results of check_input."""
    if "every" not in OBB_GROUPS:
        try:
            m = load_manifest("every")
            OBB_GROUPS["every"] = {g: {p: v[2] for p, v in m["groups"][g]["files"].items()}
                                   for g in ("obb_main", "obb_patch") if g in m["groups"]}
        except (OSError, ValueError, KeyError):
            OBB_GROUPS["every"] = {}
    out = []
    for feature, reqs in FEATURES:
        reason = ""
        ok = True
        for req in reqs:
            good, why = _requirement_ok(req, results)
            if not good:
                ok, reason = False, why
                break
            if req == "cards":
                reason = why
        out.append((feature, "Ready" if ok else "Skipped", reason))
    return out
