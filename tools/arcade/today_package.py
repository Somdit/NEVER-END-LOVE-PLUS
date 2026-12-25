# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Puts the arcade 今日は何の日 scene into the game's files."""
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths
import nlpscript as ns
import today_to_nlpp as tt
import event_test
import motion_dlc
import bg_replace
import bcsar
import repack_img
import unpack_img

WORK = local_paths.WORK
DLC = os.path.join(WORK, "nlpp", "dlc")
OUT = os.path.join(DLC, "today_test")
SRC_IMG = os.path.join(DLC, "event_test", "romfs", "img.bin")
MOT_DIR = tt.MOT_DIR
ARCADE_BIN = os.path.join(DLC, "arcade", "romfs", "script", "bin")
VR_BIN = os.path.join(DLC, "vr_events", "romfs", "script", "bin")
VR_STEMS = ("k510", "k511", "k512", "k513")
VR_MOTIONS = os.path.join(DLC, "vr_motions")
VR_GIRL = "kby"
RINKO_RTC_NODE = "?532b6d96"
SWEATER_REC = 1799
SWEATER_PACK = os.path.join(DLC, "outfit_test", "vr_02_417_prefab_as_1799.pack")
OUTFIT_PACKS = {}
TBIN_REC = 5379
TODAY_GATE_FLAG0 = 0x9000FF10
TODAY_PRIORITY = 230
TODAY_RTC_NODE = {"tkn": "?3b070abd", "kby": "?532b6d96", "ang": "?3e407886"}
TODAY_GIRLS = (("tkn", "t", 0), ("kby", "k", 1), ("ang", "a", 2))


def add_today_entries(w, log=print):
    """the 今日は何の日 standby entries (TODAY_GATE_FLAG0) -> [(key, TBIN name)]."""
    keys = []
    for girl, letter, gno in TODAY_GIRLS:
        key = "%s520_0002_0" % letter
        gate = (0x1E, 0, (1 << 32) | (TODAY_GATE_FLAG0 + gno))
        si = w.add_scene(TODAY_RTC_NODE[girl], key, TODAY_PRIORITY, 0, conds=[(0x06, 0, gno + 1), gate],
                         once=False)
        keys.append((key, TODAY_RTC_NODE[girl]))
        log("today %s: %s, gate %#x -> SINF %d (prio %d)" % (key, TODAY_RTC_NODE[girl], TODAY_GATE_FLAG0 + gno,
                                                             si, TODAY_PRIORITY))
    return keys
KIGAE = (1075, "kp_kigae_fin_a")
KIGAE_MOT = os.path.join(DLC, "motion_test", "mot", "kp_kigae_fin_a.mot")
ARCADE_BG = os.path.join(WORK, "arcade", "today", "bg")
ARCADE_BGM = os.path.join(WORK, "arcade", "today", "bgm")
SOUND = os.path.join(OUT, "romfs", "Plus", "Sound")
STREAM_RATE = 32728


def replace_raw_inplace(path, blobs, log=print):
    """Replace raw (non-PACK) records of the img.bin at `path` in place: each blob is appended (0x800 aligned), the record's size and its sector are updated (the same edit as scene_db_write.replace_raw_records, without the copy)."""
    img = unpack_img.Img(path)
    for rec in blobs:
        if img.records[rec][0] == b"PAK ":
            raise ValueError("record %d is a PACK" % rec)
    recbytes = img.hdr[5]
    _, count, pairs_off = struct.unpack_from("<3I", img.read(0x800 + recbytes, 12), 0)
    pairs = [struct.unpack_from("<2I", img.read(0x800 + pairs_off, count * 8), i * 8) for i in range(count)]
    img.f.close()
    with open(path, "r+b") as f:
        f.seek(0, 2)
        end = f.tell()
        for rec, data in sorted(blobs.items()):
            end = (end + 0x7FF) // 0x800 * 0x800
            f.seek(end)
            f.write(data)
            sector = end // 0x800 - 1
            f.seek(0x800 + rec * 20 + 8)
            f.write(struct.pack("<I", len(data)))
            k = next(i for i, (r, s) in enumerate(pairs) if r == rec)
            f.seek(0x800 + pairs_off + k * 8 + 4)
            f.write(struct.pack("<I", sector))
            log("record %d: %d bytes at sector %d" % (rec, len(data), sector))
            end += len(data)
        f.seek(0, 2)
        pad = (-f.tell()) % 0x800
        if pad:
            f.write(b"\0" * pad)


def vr_motion_specs(girl=VR_GIRL):
    """[(id, pack name, category, [.mot path per part], manifest record, [skirt .mot per part or none])] for one girl's EVERY VR motions."""
    lines = open(os.path.join(VR_MOTIONS, "manifest.tsv"), encoding="utf-8").read().splitlines()
    head = lines[0].split("\t")
    specs = []
    for line in lines[1:]:
        r = dict(zip(head, line.split("\t")))
        if r["girl"] == girl:
            parts = [os.path.join(VR_MOTIONS, f) for f in r["parts"].split(",")]
            skirts = [os.path.join(VR_MOTIONS, f) for f in r["skirts"].split(",") if f]
            specs.append((int(r["id"]), r["clip"], int(r["pack_category"]), parts, None, skirts))
    return specs


def kigae_record(t, log=print):
    """{record: PACK} of motion_test's change on tables `t` loaded from the stock img.bin, so that a build can start from the romfs dump instead of motion_test's img.bin."""
    mid, clip = KIGAE
    f = t.map[0][mid][0]
    users = {i for b in range(9) for i in range(t.n) if t.map[b][i][0] == f}
    if users - {mid}:
        raise SystemExit("file %d of motion %d is also used by ids %s" % (f, mid, sorted(users - {mid})))
    rec = t.files[f][0]
    t.files[f][1] = 0
    t.set_id(mid, f)
    data = open(KIGAE_MOT, "rb").read()
    log("motion %d -> file %d -> record %d: %s (motion_test's change)" % (mid, f, rec, clip))
    return {rec: motion_dlc.mot_pack(clip, data)}


def motion_records(img, log=print, kigae=False, vr=True):
    pk, t = motion_dlc.load_tables(img)
    t.extend(motion_dlc.N_IDS_EXT)
    specs = [(mid, name, cat, [os.path.join(MOT_DIR, p + ".mot") for p in parts])
             for ref, (mid, name, cat, parts) in sorted(tt.ARCADE_MOTIONS.items(), key=lambda x: x[1][0])]
    import hand_check
    hand_check.build_check([(os.path.basename(p), open(p, "rb").read()) for s in specs for p in s[3]], log,
                           "arcade motions")
    vr = vr_motion_specs() if vr else []
    clash = {s[0] for s in specs} & {v[0] for v in vr}
    if clash:
        raise SystemExit("arcade and VR motions share ids %s" % sorted(clash))
    specs += [v[:4] + (v[5],) for v in vr]
    rep, notes = motion_dlc.append_parts(t, sorted(specs, key=lambda x: x[0]), img.hdr[4],
                                         motion_dlc.motion_names())
    rep[motion_dlc.TABLE_RECORD] = motion_dlc.table_pack(pk, t)
    for n in notes:
        log(n)
    log("motions: %d arcade + %d VR (%s) on new ids, %d new records from %d" % (
        len(specs) - len(vr), len(vr), VR_GIRL, len(specs), img.hdr[4]))
    return rep, notes


def obj_px_arg(argv=None):
    argv = sys.argv if argv is None else argv
    return int(argv[argv.index("--obj-px") + 1]) if "--obj-px" in argv else 1024


def room_records(log=print, obj_px=None, src_img=SRC_IMG, meta_dir=OUT):
    """{record: built pack} for Rinko's EVERY room (240-242), room3d.room_records (the VR viewpoint cameras are appended types in the plugin: camext.inc checked current)."""
    import json
    import room3d
    import vr_motions
    obj_px = obj_px_arg() if obj_px is None else obj_px
    recs = list(room3d.ROOM_RECORDS["r"]) + [room3d.CAM_RECORD]
    a, b = unpack_img.Img(src_img), unpack_img.Img(unpack_img.DEFAULT_IMG)
    for r in recs:
        if a.records[r] != b.records[r] or a.raw_record(r) != b.raw_record(r):
            raise SystemExit("record %d differs between %s and the original img.bin" % (r, src_img))
    a.f.close()
    b.f.close()
    scene = set(json.load(open(vr_motions.STAGING, encoding="utf-8")).get("scene_space", ()))
    room = [s for s in vr_motion_specs() if vr_motions.scene_space(s[1])]
    stale = [s[1] for s in room if s[1] not in scene]
    if stale or not room:
        raise SystemExit("room clips not converted in scene space: %s (vr_motions.py convert --force --only ...)"
                         % (stale or "none found"))
    rep, meta = room3d.room_records(room3d.ROOM_RECORDS["r"], True, obj_px, log=log)
    meta["scene_space_clips"] = sorted(s[1] for s in room)
    os.makedirs(meta_dir, exist_ok=True)
    json.dump(meta, open(os.path.join(meta_dir, "room3d.json"), "w", encoding="utf-8"), indent=1)
    log("room: records %s (obj atlas %d px), %d scene-space room clips" % (sorted(rep), obj_px, len(room)))
    return rep, meta


def check_room(out, room, meta, log=print):
    """the room records read back as built."""
    import room3d
    print = log
    ok = True
    for rec, v in sorted(room.items()):
        data = v[0] if isinstance(v, tuple) else v
        same = out.read(out.offset(rec), len(data)) == data
        ok &= same
        print("record %d reads back as built: %s" % (rec, same))
    src = unpack_img.Img(unpack_img.DEFAULT_IMG)
    same = out.raw_record(room3d.CAM_RECORD) == src.raw_record(room3d.CAM_RECORD)
    src.f.close()
    ok &= same
    print("record %d (camera presets) stock: %s; VR cameras: types %s in the plugin" % (
        room3d.CAM_RECORD, same, [c["id"] for c in meta.get("cameras", ())]))
    return ok


def background_pictures(log=print):
    """{entry name: stored-orientation picture} for today_to_nlpp.BACKGROUNDS."""
    from PIL import Image
    out = {}
    for name, (spot, names, top) in tt.BACKGROUNDS.items():
        bg_replace.check_spot(spot, names)
        if top is None:
            src = os.path.join(ARCADE_BG, name + "_nlpp.png")
            im = Image.open(src).convert("RGB")
            if im.size != bg_replace.SHOWN:
                raise SystemExit("%s: %s, want %s" % (src, im.size, bg_replace.SHOWN))
            pic = bg_replace.to_storage(im)
        else:
            src = os.path.join(ARCADE_BG, name + ".png")
            pic = bg_replace.to_storage(bg_replace.landscape(Image.open(src), top))
        for n in names:
            out[n] = pic
        log("background %s: spot %d -> %s" % (name, spot, ", ".join(names)))
    import every_comm
    bg_replace.check_spot(every_comm.COORD_BG_SPOT, every_comm.COORD_BG_PICTURES)
    white = Image.new("RGB", bg_replace.STORED, every_comm.COORD_BG_RGB)
    for n in every_comm.COORD_BG_PICTURES:
        out[n] = white
    log("background coord_white: spot %d -> %s" % (every_comm.COORD_BG_SPOT, ", ".join(every_comm.COORD_BG_PICTURES)))
    return out


THEME_ENCODER = os.path.join(HERE, "..", "nlpp", "sound", "bcstm.py")


def theme_sources():
    """the today themes' WAVs (today_assets.py bgm), in TODAY_THEME order."""
    return [os.path.join(ARCADE_BGM, v[2]) for _, v in sorted(tt.TODAY_THEME.items())]


def themes(log=print, sound=SOUND):
    """the three today themes encoded as BCSTM into sound/stream, every call (bcstm.py encode in a subprocess: a build stage declares the WAVs and the encoder as its inputs) -> their paths relative to sound."""
    import subprocess
    d = os.path.join(sound, "stream")
    os.makedirs(d, exist_ok=True)
    files = []
    for (gid, (sid, name, wav, st, en, vol)), src in zip(sorted(tt.TODAY_THEME.items()), theme_sources()):
        dst = os.path.join(d, name + ".bcstm")
        subprocess.check_call([sys.executable, THEME_ENCODER, "encode", src, dst,
                               "--loop", str(st), str(en), "--rate", str(STREAM_RATE)])
        log("%s: %d bytes (girl %d, sound %#x)" % (dst, os.path.getsize(dst), gid, sid))
        files.append(os.path.join("stream", name + ".bcstm"))
    return files


def streams(log=print, sound=SOUND, extra_bgm=None, vr=True):
    import every_sounds
    d = os.path.join(sound, "stream")
    os.makedirs(d, exist_ok=True)
    sounds = every_sounds.build_sound_dir(sound, [VR_GIRL] if vr else None, log=log, extra_bgm=extra_bgm, vr=vr)
    out = os.path.join(sound, "LP2_CTR.bcsar")
    src = out
    for gid, (sid, name, wav, st, en, vol) in sorted(tt.TODAY_THEME.items()):
        s = bcsar.by_id(src)[sid]
        if s["name"] != name or s["type"] != "stream":
            raise SystemExit("%#x is %s, expected stream %s" % (sid, s["name"], name))
        bcsar.patch_stream(src, out, sid, channels=2, volume=vol)
    themes = {v[0] for v in tt.TODAY_THEME.values()}
    if vr:
        slot = event_test.SOUND_TEST_SLOT
        s = bcsar.by_id(out)[slot]
        if s["name"] != "STRM_BGM_NLPP_007" or s["type"] != "stream":
            raise SystemExit("%#x is %s, expected stream STRM_BGM_NLPP_007" % (slot, s["name"]))
        shutil.copy2(os.path.join(every_sounds.STREAM, "EVR_SAR_BG_VR_HER_ROOM_AFTERNOON.bcstm"),
                     os.path.join(d, "STRM_BGM_NLPP_007.bcstm"))
        bcsar.patch_stream(out, out, slot, channels=2, volume=127)
        themes.add(slot)
    if every_sounds.verify(sound, patched=themes, log=log, extra_bgm=extra_bgm):
        raise SystemExit("sound check failed")
    db = bcsar.by_id(out)
    for sid in sorted(themes):
        if db[sid]["channels"] != 2 or [t["channels"] for t in db[sid]["tracks"]] != [[0, 1]]:
            raise SystemExit("theme %#x lost its stereo patch" % sid)
    log("bcsar: every_sounds.verify 0 problems, %d patched streams stereo" % len(themes))
    files = ["LP2_CTR.bcsar", "LP2_CTR.csidbin"] + ([os.path.join("stream", "STRM_BGM_NLPP_007.bcstm")] if vr else [])
    files += [os.path.normpath(s["file"]) for s in sounds]
    return sorted(set(files))


SCRIPT_SOURCES = ((ARCADE_BIN, ("t520", "k520", "a520")), (VR_BIN, VR_STEMS))


def script_files(vr=True):
    """[(source path, path under romfs/)] of the compiled scripts this package copies (arcade t/k/a520, Rinko's VR events unless vr=False)."""
    out = []
    for variant in ns.VARIANTS:
        for src, stems in SCRIPT_SOURCES[:None if vr else 1]:
            for stem in stems:
                for ext in (".sbin2", ".dbin2"):
                    out.append((os.path.join(src, variant, stem + ext),
                                os.path.join("script", "bin", variant, stem + ext)))
    return out


def copy_scripts(log=print, out=OUT):
    """arcade t/k/a520 and Rinko's VR event scripts into the package."""
    n = 0
    for src, rel in script_files():
        dst = os.path.join(out, "romfs", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        n += 1
    log("copied %d compiled script files (t/k/a520, %s)" % (n, "/".join(VR_STEMS)))
    check_scripts(log, out)


def check_scripts(log=print, out=OUT):
    """bytecode check (vr_adapt.check_compiled: block sizes against the loader's buffers, jump targets, message indices, paths without exit) of every script in the package (out/romfs/script/bin/<variant>/)."""
    import vr_adapt
    bad, n = [], 0
    for variant in ns.VARIANTS:
        d = os.path.join(out, "romfs", "script", "bin", variant)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if name.endswith(".sbin2") and os.path.exists(os.path.join(d, name[:-6] + ".dbin2")):
                s = open(os.path.join(d, name), "rb").read()
                t = open(os.path.join(d, name[:-6] + ".dbin2"), "rb").read()
                bad += vr_adapt.check_compiled(s, t, "%s/%s" % (variant, name[:-6]))
                n += 1
    if bad:
        raise SystemExit("bytecode check failed:\n  " + "\n  ".join(bad))
    log("bytecode check: %d bundles ok (blocks <= %d / %d bytes)" % (n, vr_adapt.SOB_MAX, vr_adapt.SDL_MAX))
    return n


def add_tbin_entries(w, log=print, lpm=None, vr=True):
    """the event test entries (added like event_test.build_tbin does) and Rinko's VR event entries (unless vr=False) on TbinWriter w -> [(key, TBIN name)] for check_reachable."""
    import vr_adapt
    lpm = LPM_TALK if lpm is None else lpm
    keys = add_today_entries(w, log)
    for key, name, flag, what in event_test.HOOKS:
        si = w.add_scene(name, key, event_test.priority(key), flag, once=True)
        keys.append((key, name))
        log("event test %s: %s -> SINF %d (prio %d, flag %#x)" % (key, name, si, event_test.priority(key), flag))
    for girl, k, key, node, flag, si in (vr_adapt.add_tbin_entries(w, [VR_GIRL]) if vr else ()):
        keys.append((key, node))
        log("VR event %s (%s): %s -> SINF %d (prio %d, flag %#x)" % (
            key, k, node, si, vr_adapt.ENTRY_PRIORITY, flag))
    if lpm:
        import lpm_talk
        lpm_talk.add_tbin_entries(w, lpm_talk.GIRLS)
    return keys


def check_reachable(path, keys, log=print):
    """every (key, TBIN name) is a script of a node in that name's tree of TBIN `path`."""
    import scene_db
    db = scene_db.SceneDb(path)
    for key, name in keys:
        r = db.root(int(name[1:], 16))
        hits = [(d, i - r) for d, i, n in db.walk(r)
                if any(scene_db.key_to_name(db.sinf[s][0]) == key for s in db.scripts_of(n))]
        log("  %s in tree %s at %s" % (key, name, hits))
        if not hits:
            raise SystemExit("%s is not reachable in %s" % (key, name))


def build_tbin(log=print, out=OUT):
    """TBIN with the event test entries and Rinko's VR event entries on one writer (add_tbin_entries)."""
    import scene_db
    import scene_db_write as sw
    w = sw.TbinWriter()
    keys = add_tbin_entries(w, log)
    data = w.build()
    path = os.path.join(out, "05379_TBIN.tbin")
    open(path, "wb").write(data)
    if sw.verify_tbin(path, scene_db.TBIN, log):
        raise SystemExit("TBIN verification failed")
    check_reachable(path, keys, log)
    return data


README = """Rinko test package (tools/arcade/today_package.py; docs/research/arcade/arcade-today.md 5)
romfs/img.bin       event_test's img.bin + arcade backgrounds (record 2: spots 359, 96,
                    216, 280, 385, 399, 360), 7 arcade motions + Rinko's 90 VR motions
                    (record 4075 + new motion records), Rinko's 3D room = EVERY's VR room
                    (records 240-242), TBIN 5379: 今日は何の日 per girl (t/k/a520_0002_0,
                    plugin gate), the retired k290 tests' blocks, and Rinko's 4 VR events
                    (flags 0x8b003d2b-0x8b003d2e). The VR viewpoint cameras are appended
                    types 452-458 in the plugin (record 4067 stock).
romfs/script/bin/{script,NLP_01,NLP_02}/   k290 (event tests), t520/k520/a520 (today),
                                           k510-k513 (VR events)
romfs/Plus/Sound/stream/STRM_BGM_NLPP_00{4,5,6}.bcstm   today themes (Manaka/Rinko/Nene)
romfs/Plus/Sound/stream/EVR_*.bcstm                     EVERY's VR-event sounds (ambience,
                                                        SEs, Rinko's foley tracks)
romfs/Plus/Sound/LP2_CTR.bcsar                          + EVERY's sounds; the 3 themes stereo
romfs/Plus/Sound/LP2_CTR.csidbin                        + the new sounds' names

Install: py tools/build/build_all.py --install   (docs/build/build.md: this content + the EVERY DLC +
  the enabled editor projects in one mod with one TBIN / img.bin). Copying this romfs/
  over the mod folder by hand drops the editor projects' TBIN entries.
Test: girlfriend Rinko, real-time mode; the first standby check of each 3DS day plays
k520_0002_0 -> k520_0000_0 (today; plugin gate, Debug "Reset today's sessions + today
report" re-arms it; "Today report: every murmur" plays it in the LovePlus mode), then B (sweater scene), then the VR room test k290_0002_0 (k512 in EVERY's
room, EVERY's VR viewpoints), then the TGS test k290_0003_0 (k513), one per check; the
VR events' own entries (k510-k513 _0001_0) at their dates and times.
Sound test k290_0005_0 (priority 250, first; flag 0x90000d1b): marker lines テスト１-５ while
1 the room ambience in NLPP's placeholder STRM_BGM_NLPP_007, 2 the same ambience as the
appended EVERY sound, 3 the door SE, 4 the crow SE, 5 rh_a's foley track play.
Rinko's 3D room is EVERY's room everywhere (also in NLPP's own room scenes and the
LovePlus mode); her presents are not shown in it.
"""


LPM_TALK = "--lpm-talk" in sys.argv


def _on_img(src_img, fn):
    """fn(the img.bin `src_img` opened), closed afterwards."""
    img = unpack_img.Img(src_img)
    try:
        return fn(img)
    finally:
        img.f.close()


def outfit_packs(meta_dir, stage, log=print, ids=None):
    import hashlib
    import dev_checks
    import new_parts
    import layer_motion
    pack_dir = os.path.join(meta_dir, "outfits")
    packs = {}
    for p in new_parts.selected(ids):
        pid, path = p["id"], new_parts.pack_path(p, pack_dir)

        def convert(pid=pid):
            return hashlib.sha1(open(new_parts.convert_pack(pid, pack_dir), "rb").read()).hexdigest()
        packs[pid] = stage("outfits/%d" % pid, convert, key=[new_parts.CONVERT[pid]], modules=["new_parts", "every_outfit"],
                           outputs=lambda result, path=path: [path, path + ".json"])
    if not dev_checks.on():
        log("appended parts: checks skipped (build_all.py --dev-checks runs them)")
        return pack_dir, packs

    def skin():
        probs = new_parts.skin_problems(pack_dir, log)
        if probs:
            raise SystemExit("appended parts, own skin: " + "; ".join(probs))
    stage("check/outfits_skin", skin, key=[packs], modules=["new_parts"])

    def split():
        probs = new_parts.split_problems(pack_dir, log)
        if probs:
            raise SystemExit("appended parts, --split-legs changed the shape: " + "; ".join(probs))
    stage("check/outfits_split", split, key=[packs], modules=["new_parts", "every_outfit", "split_legs_check"])

    def rings():
        probs = new_parts.ring_problems(pack_dir, log)
        if probs:
            raise SystemExit("appended parts, rings round her legs: " + "; ".join(probs))
        probs = new_parts.free_problems(pack_dir, log)
        if probs:
            raise SystemExit("appended parts, free cloth against EVERY's: " + "; ".join(probs))
        probs = new_parts.physics_problems(pack_dir, log)
        if probs:
            raise SystemExit("appended parts, skirt physics: " + "; ".join(probs))
    stage("check/outfits_rings", rings, key=[packs], modules=["new_parts", "every_outfit"])

    def motion():
        probs = layer_motion.check(pack_dir, pack_dir, log=log)
        if probs:
            raise SystemExit("appended parts, motions: %d garment / piece pairs worse than the stock part: %s" % (
                len(probs), "; ".join(probs)))
    stage("check/outfits_motion", motion, key=[packs], modules=["layer_motion"],
          inputs=[unpack_img.DEFAULT_IMG, layer_motion.EVERY_REF, layer_motion.ACCEPTED,
                  layer_motion.KNOWN_OPEN])
    return pack_dir, packs


def content_records(src_img=SRC_IMG, log=print, obj_px=None, lpm=None, kigae=False, meta_dir=OUT, stage=None,
                    vr=True, room=True, parts=None):
    """every img.bin record of this package except the TBIN, built on `src_img`: -> (rep {record: PACK}, info for check_content)."""
    stage = stage or (lambda name, fn, **kw: fn())
    lpm = LPM_TALK if lpm is None else lpm
    obj_px = obj_px_arg() if obj_px is None else obj_px
    rep = stage("package/motions", lambda: _on_img(src_img, lambda img: motion_records(img, log, kigae=kigae,
                                                                                    vr=vr)[0]),
                key=[kigae, MOT_DIR] + ([] if vr else ["no VR"]),
                modules=["today_package"])

    def backgrounds():
        pics = background_pictures(log)
        return list(pics), _on_img(src_img, lambda img: bg_replace.build_records(img, pics))
    pic_names, bgrec = stage("package/backgrounds", backgrounds, modules=["today_package", "every_comm"])
    talk_rec = {}
    if lpm:
        import lpm_talk
        talk_rec = stage("package/talk_table", lambda: _on_img(src_img, lambda img: {
            lpm_talk.REC: lpm_talk.record_4073(img, lpm_talk.GIRLS, log=log)}), modules=["today_package", "lpm_talk"])
    if set(talk_rec) & (set(rep) | set(bgrec)):
        raise SystemExit("record collision with the talk table record %s" % sorted(talk_rec))
    rep.update(talk_rec)
    outfits = {rec: open(path, "rb").read() for rec, path in OUTFIT_PACKS.items()}
    if set(bgrec) & set(rep) or set(outfits) & (set(rep) | set(bgrec)):
        raise SystemExit("record collision: %s / %s / %s" % (sorted(rep), sorted(bgrec), sorted(outfits)))
    rep.update(bgrec)
    for rec, data in sorted(outfits.items()):
        rep[rec] = data
        log("record %d: outfit pack %s, %d bytes" % (rec, os.path.basename(OUTFIT_PACKS[rec]), len(data)))
    room_rec, room_meta = {}, None
    if room:
        room_rec, room_meta = stage("package/room", lambda: room_records(log, obj_px, src_img, meta_dir),
                                    key=[obj_px], modules=["today_package"],
                                    outputs=lambda result: [os.path.join(meta_dir, "room3d.json")])
    if set(room_rec) & set(rep):
        raise SystemExit("record collision with the room records: %s" % sorted(set(room_rec) & set(rep)))
    rep.update(room_rec)
    import new_parts
    pack_dir, packs = outfit_packs(meta_dir, stage, log, parts)
    first = max([_on_img(src_img, lambda img: img.hdr[4]) - 1] + list(rep)) + 1
    np_rec, parts_bin = stage("package/new_parts", lambda: _on_img(src_img, lambda img: new_parts.records(
        first, img, log, ids=parts, pack_dir=pack_dir)), key=[first, packs], modules=["new_parts"])
    rep.update(np_rec)
    return rep, {"pics": pic_names, "outfits": outfits, "room": room_rec, "room_meta": room_meta, "vr": bool(vr),
                 "talk": sorted(talk_rec), "base": src_img, "changed": sorted(rep),
                 "new_parts": {"records": sorted(np_rec), "parts_bin": parts_bin.hex()}}


def check_content(dst, info, log=print):
    """the records of content_records read back from the written img.bin `dst`: backgrounds, motion tables and parts, outfit packs, room + cameras -> ok."""
    ok = bg_replace.check_written(dst, info["pics"])
    out = unpack_img.Img(dst)
    t = motion_dlc.load_tables(out)[1]
    checks = [(mid, ref, cat, ["%s_%s.mot" % (name, x) for x in motion_dlc.SUFFIXES[cat]])
              for ref, (mid, name, cat, parts) in sorted(tt.ARCADE_MOTIONS.items())]
    checks += [(mid, "VR", cat, ["%s_%s.mot" % (name, x) for x in motion_dlc.SUFFIXES[cat]]
                + (["%s_%s_skirt.mot" % (name, x) for x in motion_dlc.SUFFIXES[cat]] if skirts else []))
               for mid, name, cat, parts, rec, skirts in (vr_motion_specs() if info.get("vr", True) else ())]
    bad = 0
    for mid, ref, cat, want in checks:
        f = t.map[0][mid][0]
        rec, c = t.files[f]
        names = [e["name"] for e in out.pack_header(rec)["entries"]]
        good = c == cat and names == want and all(t.map[b][mid][0] == f for b in range(9))
        bad += not good
        if ref != "VR" or not good:
            log("motion %d (%s): file %d record %d category %d %s %s" % (
                mid, ref, f, rec, c, names, "ok" if good else "BAD"))
    log("motions checked: %d, bad %d" % (len(checks), bad))
    src = unpack_img.Img(info.get("base", SRC_IMG))
    t0 = motion_dlc.load_tables(src)[1]
    stock_ids = all(t.map[b][i] == t0.map[b][i] for b in range(9) for i in range(t0.n))
    stock_files = t.files[:len(t0.files)] == t0.files
    used = {t0.files[f][0] for f in range(len(t0.files))}
    stock_recs = all(out.read(out.offset(r), 64) == src.read(src.offset(r), 64) for r in sorted(used)
                     if r not in info.get("changed", ()))
    src.f.close()
    log("NLPP motions untouched: ids %s, files %s, records %s (table %d ids)" % (
        stock_ids, stock_files, stock_recs, t.n))
    ok &= stock_ids and stock_files and stock_recs and t.n == motion_dlc.N_IDS_EXT
    ok &= bad == 0
    for rec, data in sorted(info["outfits"].items()):
        same = out.read(out.offset(rec), len(data)) == data
        ok &= same
        log("record %d reads back as its outfit pack: %s" % (rec, same))
    if info["room_meta"] is not None:
        ok &= check_room(out, info["room"], info["room_meta"], log)
    out.f.close()
    return ok


def main(argv):
    """the standalone test package."""
    print("note: for the Azahar / Luma install use py tools/build/build_all.py (docs/build/build.md); this "
          "builds the standalone test package only")
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "README.txt"), "w", encoding="utf-8", newline="\r\n").write(README)
    event_test.build_scripts(out=OUT)
    tbin = build_tbin()
    copy_scripts()
    themes()
    streams()
    if "--no-img" in argv:
        return
    rep, info = content_records(SRC_IMG, obj_px=obj_px_arg(argv))
    dst = os.path.join(OUT, "romfs", "img.bin")
    placed = repack_img.write_img(SRC_IMG, dst, rep)
    replace_raw_inplace(dst, {TBIN_REC: tbin})
    changed = set(rep) | {TBIN_REC}
    ok = check_content(dst, info)
    if "--verify" in argv:
        ok &= repack_img.cmd_verify(dst, SRC_IMG, changed)
    print("wrote", dst, len(placed), "records placed, checks", "ok" if ok else "FAILED")


if __name__ == "__main__":
    main(sys.argv[1:])
