# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's own sounds for the VR events (k/t/a510-513, tools/every/vr/vr_adapt.py) in New Love Plus+."""
import json
import os
import re
import struct
import subprocess
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
WORK = local_paths.WORK
OUT = os.path.join(WORK, "nlpp", "dlc", "vr_sounds")
FSB = os.path.join(OUT, "fsb")
STREAM = os.path.join(OUT, "stream")
ROMFS_SOUND = os.path.join(OUT, "romfs", "Plus", "Sound")
SRC_SOUND = os.path.join(WORK, "nlpp", "romfs", "Plus", "Sound")
BCSAR = os.path.join(SRC_SOUND, "LP2_CTR.bcsar")
CSIDBIN = os.path.join(SRC_SOUND, "LP2_CTR.csidbin")
CLIPS = os.path.join(HERE, "..", "vr", "vr_events", "clip_events.json")
SLOTS = os.path.join(HERE, "..", "vr", "vr_events", "motion_slots.json")
PLAN = os.path.join(HERE, "..", "vr", "vr_events", "sound_ids.json")
VGMSTREAM = os.path.join(WORK, "tools", "vgmstream", "vgmstream-cli.exe")
USND_NAMES = os.path.join(WORK, "bindata", "41d8b8689ddbffa47b39842128710726")
USND_INDICES = os.path.join(WORK, "bindata", "f044f7fafabba7a42a264caf5c0cacb4")

GIRL_ORDER = ("kby", "tkn", "ang")
GIRL_LETTER = {"tkn": "m", "kby": "r", "ang": "n"}

AMBIENCE = {
    "SAR_BG_VR_BEACH": "bg_vr_beach_mrn",
    "SAR_BG_VR_SCHOOL_STAIRS": "bg_vr_school_stairs",
    "SAR_BG_CLASSROOM_AFTERSCHOOL": "bg_classroom_afterschool",
    "SAR_BG_VR_HER_ROOM_AFTERNOON": "sar_bg_vr_her_room_afternoon",
    "SAR_BG_VR_HER_ROOM_EVENING": "sar_bg_vr_her_room_evening",
}
SE = {
    "SAR_SE_EV_VR_HOUSEDOOR_2": "sar_se_ev_vr_housedoor_2",
    "SAR_SE_EV_VR_CROW": "sar_se_ev_vr_crow",
    "SAR_SE_EV_VR_DREAM": "sar_se_ev_vr_dream",
    "SAR_SE_CLASSROOM_DOOR_OPEMCLOSE_NRM": "sar_se_classroom_door_opemclose_nrm",
    "SAR_SE_CLASSROOM_DOOR_OPEMCLOSE_HRD": "sar_se_classroom_door_opemclose_hrd",
    "SAR_SE_EV_CHIME": "sar_se_ev_chime",
}

KIND = {
    "none": dict(player=4, priority=32, user=0x101, channels=1, rate=22050),
    "env": dict(player=2, priority=64, user=0x101, channels=2, rate=32000),
    "se": dict(player=3, priority=80, user=0x101, channels=1, rate=32000),
    "foley": dict(player=4, priority=32, user=0x101, channels=1, rate=22050),
    "ui": dict(player=7, priority=48, user=0x101, channels=1, rate=32000),
    "bgm": dict(player=0, priority=64, user=0x201, channels=2, rate=32000),
}
VOLUME = {"none": 127, "env": 127, "se": 127, "foley": 127, "ui": 233, "bgm": 127}
UI_VOLUME = {"EVR_UI_CANCEL": 255, "EVR_UI_CURSOL": 255, "EVR_UI_TGS_2D_SLIDE": 232}
BGM_VOLUME = {"EVR_BGM_LPVR_003": 123, "EVR_BGM_LPVR_009": 93, "EVR_BGM_LPVR_004": 115, "EVR_BGM_LPVR_007": 92}
FOLEY_LIFT_DB = 0.0
FOLEY_LEAD_MS = 0
PEAK = 32000
LIMIT_KNEE = 0.7
USND_TEMPLATES = os.path.join(WORK, "bindata", "59d1878418bcd0b4f971c5125039e89f")
USND_RESIDENT = os.path.join(WORK, "bindata", "3531cb5c21faf024187ba66fdc7633a9")
UI_SE = {
    "EVR_UI_KETTEI": ("Decide", "SAR_SE_SYS_KETTEI", "4ceaa259968c6e047ae7270187da54c2"),
    "EVR_UI_CANCEL": ("Cancel", "SAR_SE_SYS_CANCEL", "f2cf870e0ec8965458018799bf529229"),
    "EVR_UI_APR_W_CLOSE": ("CloseDialog", "SAR_SE_SYS_APR_W_CLOSE", "58698b7bb28d899469efbf9eec4ba883"),
    "EVR_UI_TGS_2D_SLIDE": ("TGS2DSlide", "SAR_SE_SYS_TGS_2D_SLIDE", "5dc0d479d2058744984df10627ef9f90"),
    "EVR_UI_CURSOL": ("Select", "SAR_SE_SYS_CURSOL", "fad422810f2671b4aad3a64d386eeb27"),
    "EVR_UI_DATE_COMMAND_GAGE": ("DateGauge", "SAR_SE_SYS_DATE_COMMAND_GAGE", "b8b70c2381cd01945ba0ce24dc79b2e7"),
    "EVR_UI_GATYA_START": ("GachaStart", "SAR_SE_SYS_GATYA_START", "9a8f5fad2b7325d4f9bed3c45950f3f6"),
    "EVR_UI_GATYA_STAR2": ("GachaStar2", "SAR_SE_SYS_GATYA_STAR2", "109226a005b0f42459e0f4384a642c29"),
    "EVR_UI_GATYA_STAR3": ("GachaStar3", "SAR_SE_SYS_GATYA_STAR3", "7ab3cbd5daea45948a7cfb6b51fd9e41"),
    "EVR_UI_GATYA_STAR4": ("GachaStar4", "SAR_SE_SYS_GATYA_STAR4", "1fac919312d696d43a228ada2fd2b4f8"),
    "EVR_UI_GATYA_STAR2_SKIP": ("GachaStar2Skip", "SAR_SE_SYS_GATYA_STAR2_SKIP", "ac38cbf7ea2950a459d09502ff245a7f"),
    "EVR_UI_GATYA_STAR3_SKIP": ("GachaStar3Skip", "SAR_SE_SYS_GATYA_STAR3_SKIP", "cfa3aa16399aeeb4980cf04adb9060ed"),
    "EVR_UI_GATYA_STAR4_SKIP": ("GachaStar4Skip", "SAR_SE_SYS_GATYA_STAR4_SKIP", "06275394758d09549adbd87dc9c4ce1c"),
    "EVR_UI_GATYA_END": ("GachaEnd", "SAR_SE_SYS_GATYA_END", "e0f81b63e520f6747abcc5c4447a2fa5"),
    "EVR_UI_SKINSHIP_MAX": ("SkinshipMax", "SAR_SE_SYS_SKINSHIP_MAX", "32db32ef9b1b96a4ebc6bf638867c2ff"),
    "EVR_UI_DATE_COMMAND_DAISEIKO": ("DateGreat", "SAR_SE_SYS_DATE_COMMAND_DAISEIKO", "a45ff9a54fb31824c805e27dfb88d41e"),
    "EVR_UI_DATE_COMMAND_SEIKO": ("DateSuccess", "SAR_SE_SYS_DATE_COMMAND_SEIKO", "ae959d7293e13da4ab40aceaf1d8eb12"),
    "EVR_UI_DATE_COMMAND_SIPPAI": ("DateFailure", "SAR_SE_SYS_DATE_COMMAND_SIPPAI", "bed8f91914e0bc34b89bd975d7f85e99"),
}
CARD_BGM = {
    "EVR_BGM_LPVR_003": ("BGM_LPVR_003", "d9563f9ab90cf10428f8d655a4b659a0"),
    "EVR_BGM_LPVR_009": ("BGM_LPVR_009", "d3af797921677e043aa33404dbe65da8"),
    "EVR_BGM_LPVR_004": ("BGM_LPVR_004", "0fc4d485e91e21d44896fb9f4403c07a"),
    "EVR_BGM_LPVR_007": ("BGM_LPVR_007", "706764394be95114f8c988aebbec01ac"),
}
AUDIO3D = {"SE_3D": "ee9e75383c5777f41a8b46e093bff22e",
           "SE_3D_VALENTINE": "60124e8a224a5f9468e1af2d60676d7d",
           "SE_3D_KAISUI": "58af6054807a95245b8a1f3157937d4f",
           "SE_3D_VOICE_DEFAULT": "baa0d98ef99b1c748b11115902c38a8f"}
LISTEN_DIST = {"head": 1.1, "Spine1": 1.1, "LeftHand": 1.1, "RightHand": 1.1, "LeftLeg": 1.35,
               "RightLeg": 1.35}


def foley_symbol(clip):
    return "EVR_FOLEY_" + clip.upper()


def label_symbol(label):
    return "EVR_" + label


def usnd_files(labels):
    """EVERY's USnd label -> AudioClip file name, from the OptimizeNameList / OptimizeIndicesList bindata (see module doc)."""
    if not (os.path.exists(USND_NAMES) and os.path.exists(USND_INDICES)):
        return {}
    a = open(USND_NAMES, "rb").read()
    o = a.index(b"OptimizeNameList") + 16
    o = (o + 3) & ~3
    o += 4
    n = struct.unpack_from("<I", a, o)[0]
    o += 4
    names = []
    for _ in range(n):
        ln = struct.unpack_from("<I", a, o)[0]
        names.append(a[o + 4:o + 4 + ln].decode("ascii", "replace"))
        o += 4 + ln
    b = open(USND_INDICES, "rb").read()
    o = b.index(b"OptimizeIndicesList") + 19
    o = (o + 3) & ~3
    o += 4
    _fmt, _ver, _nlabels, cnt = struct.unpack_from("<4I", b, o)
    o += 16
    idx = {nm: i for i, nm in enumerate(names)}
    out = {}
    for lab in labels:
        i = idx.get(lab)
        if i is not None and i < cnt:
            fi, _tpl = struct.unpack_from("<2i", b, o + 8 * i)
            out[lab] = names[fi]
    return out


_USND = {}


def _usnd_index():
    """(names, {name: index}, indices bytes, offset of the pairs, pair count)."""
    if "idx" not in _USND:
        a = open(USND_NAMES, "rb").read()
        o = a.index(b"OptimizeNameList") + 16
        o = (o + 3) & ~3
        o += 4
        n = struct.unpack_from("<I", a, o)[0]
        o += 4
        names = []
        for _ in range(n):
            ln = struct.unpack_from("<I", a, o)[0]
            names.append(a[o + 4:o + 4 + ln].decode("ascii", "replace"))
            o += 4 + ln
        b = open(USND_INDICES, "rb").read()
        o = b.index(b"OptimizeIndicesList") + 19
        o = (o + 3) & ~3
        o += 4
        cnt = struct.unpack_from("<4I", b, o)[3]
        _USND["idx"] = (names, {nm: i for i, nm in enumerate(names)}, b, o + 16, cnt)
    return _USND["idx"]


def usnd_label(label):
    """EVERY label -> (AudioClip file name, template index) or None."""
    names, idx, b, o, cnt = _usnd_index()
    i = idx.get(label.upper())
    if i is None or i >= cnt:
        return None
    fi, tpl = struct.unpack_from("<2i", b, o + 8 * i)
    return names[fi], tpl


_LABEL_FIELDS = ([("LabelName", "s"), ("FileName", "s"), ("Loop", "i"), ("Volume", "f"), ("Behaviour", "i"),
                  ("Priority", "i"), ("Category", "s"), ("SingleGroup", "s"), ("MaxNum", "i"),
                  ("StealOldest", "i"), ("Mixer", "s"), ("Spatial", "s")] +
                 [(n, "f") for n in ("Delay", "Interval", "Pan")] + [("Pitch", "i")] +
                 [(n, "f") for n in ("FadeIn", "FadeOut", "FadeInOld", "FadeOutOnPause", "FadeInOffPause")] +
                 [("IsVolRnd", "i"), ("IncVol", "i")] + [(n, "f") for n in ("VolRndMin", "VolRndMax", "VolRndUnit")] +
                 [("IsPitchRnd", "i"), ("IncPitch", "i")] +
                 [(n, "f") for n in ("PitchRndMin", "PitchRndMax", "PitchRndUnit")] +
                 [("IsPanRnd", "i"), ("IncPan", "i")] + [(n, "f") for n in ("PanRndMin", "PanRndMax", "PanRndUnit")] +
                 [("IsRndSrc", "i"), ("IncSrc", "i"), ("RndSrc", "l"), ("IsMovePitch", "i"), ("PitchStart", "i"),
                  ("PitchEnd", "i"), ("PitchMoveTime", "f"), ("IsMovePan", "i"), ("PanStart", "f"), ("PanEnd", "f"),
                  ("PanMoveTime", "f"), ("Ducking", "l"), ("DuckStart", "f"), ("DuckEnd", "f"), ("DuckVol", "f"),
                  ("AutoRestore", "i"), ("RestoreTime", "f"), ("IsAndroidNative", "i")])


def usnd_templates():
    """EVERY's 125 USnd label templates (LabelSettings_NoName; the second number of an OptimizeIndicesList pair indexes them): [dict]."""
    if "tpl" not in _USND:
        _USND["tpl"] = usnd_label_settings(USND_TEMPLATES, b"LabelSettings_NoNamelbl ")
    return _USND["tpl"]


def usnd_resident():
    """EVERY's resident labels (LabelSettings_Resident: the system SEs, BGM): {label: dict}."""
    if "res" not in _USND:
        _USND["res"] = {d["LabelName"]: d for d in usnd_label_settings(USND_RESIDENT, b"LabelSettings_Residentlbl ")}
    return _USND["res"]


def usnd_label_settings(path, tag):
    """a USnd LabelSettings TextAsset (Reader.ReadLabel records): [dict]."""
    b = open(path, "rb").read()
    o = b.index(tag) + len(tag)
    n = struct.unpack_from("<i", b, o)[0]
    o += 4
    out = []

    def string(o):
        ln = struct.unpack_from("<i", b, o)[0]
        return b[o + 4:o + 4 + ln].decode("utf-8", "replace"), o + 4 + ln
    for _ in range(n):
        d = {}
        for name, t in _LABEL_FIELDS:
            if t == "f":
                d[name] = struct.unpack_from("<f", b, o)[0]
                o += 4
            elif t == "i":
                d[name] = struct.unpack_from("<i", b, o)[0]
                o += 4
            elif t == "s":
                d[name], o = string(o)
            else:
                cnt = struct.unpack_from("<i", b, o)[0]
                o += 4
                vals = []
                for _k in range(cnt):
                    v, o = string(o)
                    vals.append(v)
                d[name] = vals
        out.append(d)
    if len(b) - o > 8:
        raise SystemExit("USnd label settings %s: %d bytes left over (layout changed?)" % (path, len(b) - o))
    return out


def audio3d(name):
    key = "a3d " + name
    if key not in _USND:
        b = open(os.path.join(WORK, "bindata", AUDIO3D[name]), "rb").read()
        nm = name.encode()
        i = b.index(struct.pack("<I", len(nm)) + nm)
        o = (i + 4 + len(nm) + 3) & ~3
        ln = struct.unpack_from("<I", b, o)[0]
        o = (o + 4 + ln + 3) & ~3
        blend = struct.unpack_from("<f", b, o)[0]
        mode = struct.unpack_from("<i", b, o + 16)[0]
        dmin, dmax = struct.unpack_from("<2f", b, o + 20)
        nk = struct.unpack_from("<I", b, o + 28)[0]
        keys = [struct.unpack_from("<4fi2f", b, o + 32 + 28 * k) for k in range(nk)]
        _USND[key] = dict(blend=blend, mode=mode, min=dmin, max=dmax, rolloff=keys)
    return _USND[key]


def _hermite(keys, x):
    if x <= keys[0][0]:
        return keys[0][1]
    for k0, k1 in zip(keys, keys[1:]):
        if k0[0] <= x <= k1[0]:
            dt = k1[0] - k0[0]
            t = (x - k0[0]) / dt
            return ((2 * t ** 3 - 3 * t ** 2 + 1) * k0[1] + (t ** 3 - 2 * t ** 2 + t) * k0[3] * dt +
                    (-2 * t ** 3 + 3 * t ** 2) * k1[1] + (t ** 3 - t ** 2) * k1[2] * dt)
    return keys[-1][1]


def rolloff(spatial, distance):
    """Unity custom rolloff gain of an EVERY spatial group at a distance (curve x = d / max)."""
    if not spatial:
        return 1.0
    a = audio3d(spatial)
    if a["blend"] == 0 or a["mode"] != 2:
        return 1.0
    return max(0.0, _hermite(a["rolloff"], min(1.0, distance / a["max"])))


def every_gain(label, bone=None, voice_group=None):
    """EVERY's runtime gain of a label relative to EVERY's voices: template volume x rolloff at the bone (3D sounds) / (voice template 1.0 x rolloff at her head in the event's voice group)."""
    r = usnd_label(label)
    if r is None:
        raise SystemExit("EVERY has no USnd label %s" % label)
    t = usnd_templates()[r[1]]
    g = t["Volume"] * rolloff(t["Spatial"], LISTEN_DIST.get(bone, LISTEN_DIST["head"]))
    return g / rolloff(voice_group if voice_group is not None else t["Spatial"], LISTEN_DIST["head"])


EVENT_VOICE_LABEL = {"premium-event-vr_222_0013_0": "SD_K222_0013_0_001",
                     "premium-event-vr_222_0015_0": "SD_K222_0015_0_001",
                     "premium-event-vr_222_0016_0": "SD_K222_0016_0_001",
                     "tgs_219_0000_0": "SD_K219_0000_0_001"}


def voice_group(event):
    return usnd_templates()[usnd_label(EVENT_VOICE_LABEL[event])[1]]["Spatial"]


def label_events():
    """{EVERY label: event} for the script sounds (the VR script that calls it)."""
    import glob
    out = {}
    for ev in EVENT_VOICE_LABEL:
        for p in glob.glob(os.path.join(WORK, "scripts", "*_%s.txt" % ev)):
            for lab in re.findall(r"@sd(?:Env|Se)Call\((\w+)", open(p, encoding="utf-8-sig").read()):
                out.setdefault(lab, ev)
    return out


def take_events(src, event):
    """[(t s, AudioClip, gain)] of a clip's VRM_PlaySE events, gain = every_gain of the take."""
    out = []
    vg = voice_group(event)
    for e in src["events"]:
        if e[1] != "VRM_PlaySE":
            continue
        bone, name = e[2].split(",", 1)
        out.append((round(e[0], 4), name.lower(), round(every_gain(name, bone, vg), 4)))
    return out


def foley_events():
    """{girl: {base clip: dict(events [(t s, AudioClip)], length s, loop)}} for the clips the VR events play (the base clip is the one whose motion the slot uses, vr_motions.role_of)."""
    import vr_motions as vm
    import vr_adapt
    staging = json.load(open(vm.STAGING, encoding="utf-8")) if os.path.exists(vm.STAGING) else {}
    room = set(staging.get("scene_space", ()))
    clips = json.load(open(CLIPS, encoding="utf-8"))["clips"]
    ev_name = {(g, slot): name for name, slot in vm.EVENTS.items() for g in GIRL_ORDER}
    out = {g: {} for g in GIRL_ORDER}
    for (girl, ev), prefix in vm.PREFIX.items():
        for name in sorted(clips):
            if not name.startswith(prefix + "_"):
                continue
            r = vm.role_of(girl, ev, name)
            if r is None:
                continue
            base = r[1]
            src = clips.get(base, clips[name])
            evs = take_events(src, ev_name[(girl, ev)])
            if not evs or base in out[girl]:
                continue
            loops = bool(src["loop"]) and girl in vr_adapt.ROOM_VR and base in room
            out[girl][base] = dict(events=evs, length=src["length"], loop=loops)
    return out


def chained_pairs():
    """[(girl, clip A, idle B)]: the room clips whose FinishMotion idle vr_adapt queues with @nextMotion at A's end (Adapter.play: ROOM_VR girls, EVERY scene-space clips, a looping idle)."""
    import vr_adapt
    import vr_motions as vm
    staging = json.load(open(vm.STAGING, encoding="utf-8")) if os.path.exists(vm.STAGING) else {}
    room = set(staging.get("scene_space", ()))
    clips = json.load(open(CLIPS, encoding="utf-8"))["clips"]
    data = vr_adapt.load_data()
    out = []
    for girl in GIRL_ORDER:
        if girl not in vr_adapt.ROOM_VR:
            continue
        for ev in vr_adapt.EVENTS:
            ad = vr_adapt.Adapter(girl, ev, data)
            for key in sorted(k for k in ad.secs if isinstance(k, tuple) and k[0] == "FinishMotion"):
                a = key[1]
                b = ad.handler_clip(a)
                if not b or a not in clips or b not in clips or a not in room or b not in room:
                    continue
                if clips[a]["loop"] or not clips[b]["loop"]:
                    continue
                if not any(e[1] == "VRM_PlaySE" for e in clips[a]["events"] + clips[b]["events"]):
                    continue
                out.append((girl, a, b))
    return out


def needed_clips():
    names = set(AMBIENCE.values()) | set(SE.values())
    clips = json.load(open(CLIPS, encoding="utf-8"))["clips"]
    for v in clips.values():
        for e in v["events"]:
            if e[1] == "VRM_PlaySE":
                names.add(e[2].split(",", 1)[1].lower())
    return sorted(names)


def extract_ui(log=print):
    """EVERY's resident UI SE clips (bindata AudioClips) -> FSB/<label>.fsb."""
    import UnityPy
    os.makedirs(FSB, exist_ok=True)
    todo = [(label, f) for _se, label, f in UI_SE.values()] + list(CARD_BGM.values())
    for label, f in todo:
        dst = os.path.join(FSB, label.lower() + ".fsb")
        if os.path.exists(dst):
            continue
        env = UnityPy.load(os.path.join(WORK, "bindata", f))
        clips = [o.read() for o in env.objects if o.type.name == "AudioClip"]
        want = usnd_resident()[label]["FileName"]
        clip = next((c for c in clips if c.m_Name == want), None)
        if clip is None:
            raise SystemExit("%s: no AudioClip %s in bindata %s" % (label, want, f))
        open(dst, "wb").write(bytes(clip.m_AudioData))
        log("%s: %s, %d bytes" % (label, want, os.path.getsize(dst)))


def cmd_extract(argv):
    sys.path.insert(0, os.path.join(HERE, "..", ".."))
    import every_audio as voice
    extract_ui()
    os.makedirs(FSB, exist_ok=True)
    names = needed_clips()
    todo = [n for n in names if not os.path.exists(os.path.join(FSB, n + ".fsb"))]
    print("%d clips, %d to extract" % (len(names), len(todo)))
    missing = []
    for i, n in enumerate(todo):
        b = voice.where(n)
        if b is None:
            missing.append(n)
            continue
        got = False
        for ob in voice.inner_env(b).objects:
            if ob.type.name != "AudioClip":
                continue
            clip = ob.read()
            if clip.m_Name.lower() != n:
                continue
            open(os.path.join(FSB, n + ".fsb"), "wb").write(bytes(clip.m_AudioData))
            got = True
            break
        if not got:
            missing.append(n)
        if i % 100 == 0:
            print("  %d / %d" % (i, len(todo)))
    print("missing:", missing)


def source_sound_count(path=BCSAR):
    import bcsar
    return len(bcsar.load(path)["sounds"])


def make_plan():
    base = source_sound_count()
    labels = list(AMBIENCE) + list(SE) + ["SAR_BG_VR_SCHOOL_HALLWAY_IN"]
    found = usnd_files(labels)
    for lab, clip in list(AMBIENCE.items()) + list(SE.items()):
        if found and found.get(lab, "").lower() != clip:
            raise SystemExit("EVERY maps %s to %s, not %s" % (lab, found.get(lab), clip))
    sounds = [dict(symbol="EVR_NONE", kind="none", girl=None, loop=False)]
    for lab, clip in AMBIENCE.items():
        sounds.append(dict(symbol=label_symbol(lab), kind="env", label=lab, clip=clip, girl=None, loop=True))
    for lab, clip in SE.items():
        sounds.append(dict(symbol=label_symbol(lab), kind="se", label=lab, clip=clip, girl=None, loop=False))
    fe = foley_events()
    pairs = chained_pairs()
    clips = json.load(open(CLIPS, encoding="utf-8"))["clips"]

    room_event = "premium-event-vr_222_0016_0"

    def evs(c):
        return take_events(clips[c], room_event)
    for g in GIRL_ORDER:
        for clip in sorted(fe[g]):
            f = fe[g][clip]
            sounds.append(dict(symbol=foley_symbol(clip), kind="foley", clip=clip, girl=g, loop=f["loop"],
                               length=f["length"], events=f["events"]))
        for girl, a, b in pairs:
            if girl == g:
                sounds.append(dict(symbol="%s__%s" % (foley_symbol(a), b.upper()), kind="foley", clip=a, girl=g,
                                   loop=True, length=clips[a]["length"], events=evs(a),
                                   chain=dict(clip=b, length=clips[b]["length"], events=evs(b))))
    for sym, (se, label, _f) in UI_SE.items():
        sounds.append(dict(symbol=sym, kind="ui", label=label, se=se, clip=label.lower(), girl=None, loop=False))
    for sym, (label, _f) in CARD_BGM.items():
        sounds.append(dict(symbol=sym, kind="bgm", label=label, clip=label.lower(), girl=None, loop=True))
    levents = label_events()
    for i, s in enumerate(sounds):
        k = KIND[s["kind"]]
        s.update(index=base + i, id=0x1000000 | (base + i), file="stream/%s.bcstm" % s["symbol"],
                 player=k["player"], priority=k["priority"], user=k["user"], channels=k["channels"],
                 rate=k["rate"], volume=VOLUME[s["kind"]])
        if s["kind"] in ("env", "se"):
            ev = levents.get(s["label"])
            s["gain"] = round(every_gain(s["label"], None, voice_group(ev) if ev else ""), 4)
            s["volume"] = min(255, int(round(VOLUME[s["kind"]] * s["gain"])))
        elif s["kind"] == "bgm":
            s["volume"] = BGM_VOLUME.get(s["symbol"], VOLUME["bgm"])
        elif s["kind"] == "ui":
            s["gain"] = round(usnd_resident()[s["label"]]["Volume"], 4)
            s["volume"] = UI_VOLUME.get(s["symbol"], min(255, int(round(VOLUME["ui"] * s["gain"]))))
    plan = {"note": "tools/every/sound/every_sounds.py plan: EVERY's VR-event sounds as streams appended to "
                    "LP2_CTR.bcsar (ids the same in all script variants)",
            "base_count": base, "usnd": found, "sounds": sounds}
    return plan


def load_plan():
    return json.load(open(PLAN, encoding="utf-8"))


def symbol_ids():
    """{symbol: sound id} of the planned sounds ({} before `plan` ran)."""
    if not os.path.exists(PLAN):
        return {}
    return {s["symbol"]: s["id"] for s in load_plan()["sounds"]}


def addon_bgm_sounds(extra_bgm):
    """the add-ons' stream BGMs (tools/build/addons.py STREAM_BGM) as planned sounds, without index and id."""
    return [dict(symbol=sym, kind="bgm", source="wav", wav=b["wav"], wav_loop=list(b["loop"]), sha256=b["sha256"],
                 girl=None, loop=True, file="stream/%s.bcstm" % sym, volume=b["volume"], **KIND["bgm"])
            for sym, b in (extra_bgm or {}).items()]


def wav_loop(loop, src_rate, rate):
    """an add-on BGM's loop points at the stream's rate (both must be whole samples there)."""
    for v in loop:
        if v * rate % src_rate:
            raise SystemExit("loop point %d at %d Hz is no whole sample at %d Hz" % (v, src_rate, rate))
    return loop[0] * rate // src_rate, loop[1] * rate // src_rate


def select(plan, girls, extra_bgm=None, vr=True, cards=True):
    ui = [s for s in plan["sounds"] if s["kind"] in ("ui", "bgm")]
    rest = [s for s in plan["sounds"] if s["kind"] not in ("ui", "bgm")]
    if not vr:
        out = []
    elif not girls:
        out = list(rest)
    else:
        last = max(GIRL_ORDER.index(g) for g in girls)
        keep = set(GIRL_ORDER[:last + 1])
        out = []
        for s in rest:
            if s["girl"] is not None and s["girl"] not in keep:
                break
            out.append(s)
    base = plan["base_count"]
    for s in ui:
        k = base + len(out)
        out.append(dict(s, index=k, id=0x1000000 | k))
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import card_voices
    for s in (card_voices.load_plan() if cards else []) + addon_bgm_sounds(extra_bgm):
        k = base + len(out)
        out.append(dict(s, index=k, id=0x1000000 | k))
    return out


def cmd_plan(argv):
    plan = make_plan()
    with open(PLAN, "w", encoding="utf-8", newline="\n") as f:
        json.dump(plan, f, indent=1, ensure_ascii=False)
    import collections
    c = collections.Counter((s["kind"], s["girl"]) for s in plan["sounds"])
    print("%s: %d sounds (ids %#x-%#x): %s" % (PLAN, len(plan["sounds"]), plan["sounds"][0]["id"],
                                               plan["sounds"][-1]["id"], dict(c)))
    print("EVERY label -> AudioClip:", plan["usnd"])


def decode_fsb(name, tmp, once=False):
    """AudioClip -> (rate, (C, N) float32) via vgmstream."""
    import bcstm
    src = os.path.join(FSB, name + ".fsb")
    if not os.path.exists(src):
        raise SystemExit("missing %s (run `python tools/every/sound/every_sounds.py extract`)" % src)
    wav = os.path.join(tmp, name + ".wav")
    subprocess.run([VGMSTREAM] + (["-i"] if once else []) + ["-o", wav, src], check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    rate, pcm, _ = bcstm.read_wav(wav)
    os.remove(wav)
    import numpy as np
    return rate, pcm.astype(np.float32)


def fsb_loop(name):
    """the clip's own loop (start, end) in samples of its rate, from its FSB5 header (vgmstream -m), or None."""
    src = os.path.join(FSB, name + ".fsb")
    out = subprocess.run([VGMSTREAM, "-m", src], check=True, capture_output=True, text=True, errors="replace").stdout
    m0 = re.search(r"loop start: (\d+) samples", out)
    m1 = re.search(r"loop end: (\d+) samples", out)
    return (int(m0.group(1)), int(m1.group(1))) if m0 and m1 else None


def to_rate(x, src, dst):
    import numpy as np
    if src == dst:
        return x
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(src, dst)
    return resample_poly(x.astype(np.float64), dst // g, src // g, axis=1).astype(np.float32)


def to_channels(x, c):
    import numpy as np
    if x.shape[0] == c:
        return x
    if c == 1:
        return x.mean(axis=0, keepdims=True)
    return np.repeat(x[:1], c, axis=0)


def stream_pcm(s, tmp, log=print):
    """(C, N) int16 PCM of one planned sound and its loop (start, end) or None."""
    import numpy as np
    R, C = s["rate"], s["channels"]
    if s["kind"] == "none":
        return np.zeros((1, 14 * 160), np.int16), None
    if s.get("source") == "wav":
        import hashlib
        import bcstm
        if hashlib.sha256(open(s["wav"], "rb").read()).hexdigest() != s["sha256"]:
            raise SystemExit("%s: sha256 differs from the add-on's (%s)" % (s["wav"], s["sha256"]))
        rate, raw, _ = bcstm.read_wav(s["wav"])
        x = to_channels(to_rate(np.asarray(raw, np.float32), rate, R), C)
        pcm = np.clip(np.round(x), -32768, 32767).astype(np.int16)
        a, b = wav_loop(s["wav_loop"], rate, R)
        return pcm[:, :b], (a, b)
    if s["kind"] in ("env", "se", "ui", "bgm"):
        rate, x = decode_fsb(s["clip"], tmp, once=s["kind"] == "bgm")
        loop = fsb_loop(s["clip"]) if s["kind"] == "bgm" else None
        x = to_channels(to_rate(x, rate, R), C)
        x = x * s.get("pcm_gain", 1.0)
        pcm = np.clip(np.round(x), -32768, 32767).astype(np.int16)
        if loop:
            a, b = int(round(loop[0] * R / float(rate))), int(round(loop[1] * R / float(rate)))
            pcm = pcm[:, :b]
            return pcm, (a, b)
        return pcm, ((0, pcm.shape[1]) if s["loop"] else None)
    lead = int(round(FOLEY_LEAD_MS * R / 1000.0))

    def takes_of(events):
        out = []
        lift = 10.0 ** (FOLEY_LIFT_DB / 20.0)
        for t, name, gain in events:
            rate, x = decode_fsb(name, tmp)
            out.append((max(0, int(round(t * R)) - lead), to_channels(to_rate(x, rate, R), 1)[0] * (gain * lift)))
        return out

    def loop_mix(takes, n):
        mix = np.zeros(n, np.float32)
        for p, x in takes:
            for k in range(0, len(x), n):
                seg = x[k:k + n]
                q = (p + k) % n
                first = min(len(seg), n - q)
                mix[q:q + first] += seg[:first]
                mix[:len(seg) - first] += seg[first:]
        return mix
    takes = takes_of(s["events"])
    loop = None
    if s.get("chain"):
        la = int(round(s["length"] * R))
        lb = int(round(s["chain"]["length"] * R))
        st = max([la] + [p + len(x) for p, x in takes])
        n = st + lb
        mix = np.zeros(n, np.float32)
        for p, x in takes:
            mix[p:p + len(x)] += x
        b = loop_mix(takes_of(s["chain"]["events"]), lb)
        mix[la:] += np.resize(b, n - la)
        loop = (st, n)
    elif s["loop"]:
        n = int(round(s["length"] * R))
        mix = loop_mix(takes, n)
        loop = (0, n)
    else:
        n = max(p + len(x) for p, x in takes)
        mix = np.zeros(n, np.float32)
        for p, x in takes:
            mix[p:p + len(x)] += x
    mix = soft_limit(mix)
    pcm = np.clip(np.round(mix), -32768, 32767).astype(np.int16)[None, :]
    return pcm, loop


def soft_limit(x):
    """samples above LIMIT_KNEE * PEAK are compressed smoothly towards PEAK (tanh knee), so a lifted foley mix never clips."""
    import numpy as np
    knee = LIMIT_KNEE * PEAK
    a = np.abs(x)
    over = a > knee
    if over.any():
        y = x.copy()
        y[over] = np.sign(x[over]) * (knee + (PEAK - knee) * np.tanh((a[over] - knee) / (PEAK - knee)))
        return y
    return x


def stream_key(s):
    """what a stream file depends on (cache key)."""
    k = {x: s.get(x) for x in ("kind", "clip", "events", "length", "loop", "rate", "channels", "chain")}
    if s.get("source"):
        k.update(source=s["source"], sha256=s["sha256"], wav_loop=s["wav_loop"])
    k["lead"] = FOLEY_LEAD_MS if s["kind"] == "foley" else 0
    k["lift"] = FOLEY_LIFT_DB if s["kind"] == "foley" else 0
    k["limit"] = LIMIT_KNEE
    k["peak"] = PEAK
    if s["kind"] == "bgm":
        k["bgm"] = 2
    if s.get("pcm_gain", 1.0) != 1.0:
        k["gain"] = s["pcm_gain"]
    return k


def encode_stream(s, tmp, force=False, log=print):
    """STREAM/<symbol>.bcstm of one planned sound, encoded unless its sidecar key is current."""
    import time
    import bcstm
    dst = os.path.join(STREAM, s["symbol"] + ".bcstm")
    side = dst + ".json"
    key = stream_key(s)
    if not force and os.path.exists(dst) and os.path.exists(side) and json.load(open(side)) == key:
        return os.path.getsize(dst)
    t0 = time.time()
    os.makedirs(STREAM, exist_ok=True)
    pcm, loop = stream_pcm(s, tmp)
    data, pcm, dec = bcstm.encode_pcm(pcm, s["rate"], loop=loop, log=lambda *a: None)
    open(dst, "wb").write(data)
    json.dump(key, open(side, "w"))
    log("%s: %.2f s x %d ch, %d bytes, SNR %.1f dB (%.0f s)" % (
        s["symbol"], pcm.shape[1] / s["rate"], pcm.shape[0], len(data),
        bcstm.snr(pcm[:, :dec.shape[1]], dec) if pcm.any() else 0.0, time.time() - t0))
    return len(data)


def _cli_extra_bgm(argv):
    """--addons: the stream BGMs of the add-ons in use (LPE_ADDONS, tools/build/addons.py)."""
    if "--addons" not in argv:
        return None
    import addons
    return addons.stream_bgm()


def cmd_streams(argv):
    import tempfile
    girls = argv[argv.index("--girls") + 1].split(",") if "--girls" in argv else None
    force = "--force" in argv
    plan = load_plan()
    tmp = tempfile.mkdtemp(prefix="evr_")
    total = 0
    for s in select(plan, girls, _cli_extra_bgm(argv), cards=False):
        total += encode_stream(s, tmp, force)
    os.rmdir(tmp)
    print("streams: %d bytes" % total)


def _ref(d, o):
    return struct.unpack_from("<HHi", d, o)


def _align(n, a):
    return (n + a - 1) // a * a


def stream_template(d, I, sound_table, channels):
    """(3D block, detail blob) copied from an existing stream sound with this channel count and one track: STRM_BGM_NLPP_007 (mono placeholder) / STRM_BGM_LP2_056 (stereo, played by @sdSeCall)."""
    import bcsar
    want = {1: "STRM_BGM_NLPP_007", 2: "STRM_BGM_LP2_056"}[channels]
    names = bcsar.strings(d)
    n = struct.unpack_from("<I", d, sound_table)[0]
    ents = [sound_table + _ref(d, sound_table + 4 + 8 * i)[2] for i in range(n)]
    for i, e in enumerate(ents):
        flags = struct.unpack_from("<I", d, e + 0x14)[0]
        if not flags & 1 or names[struct.unpack_from("<I", d, e + 0x18)[0]] != want:
            continue
        if flags != 0x80000107:
            raise SystemExit("%s: unexpected option flags %#x" % (want, flags))
        dt, _, do = _ref(d, e + 0x0C)
        off3d = struct.unpack_from("<I", d, e + 0x24)[0]
        if dt != 0x2201 or off3d != 0x2C or do != 0x3C:
            raise SystemExit("%s: unexpected entry layout" % want)
        nxt = min(x for x in ents if x > e)
        detail = bytes(d[e + do:nxt])
        tracks, ch = struct.unpack_from("<HH", detail, 0)
        if ch != channels or tracks != 1:
            raise SystemExit("%s: %d channels, track mask %d" % (want, ch, tracks))
        return bytes(d[e + off3d:e + do]), detail
    raise SystemExit("template %s not found" % want)


def strg_parse(blk):
    if blk[:4] != b"STRG":
        raise ValueError("not a STRG block")
    b = 8
    st = b + struct.unpack_from("<i", blk, b + 4)[0]
    pt = b + struct.unpack_from("<i", blk, b + 12)[0]
    n = struct.unpack_from("<I", blk, st)[0]
    strings = []
    for i in range(n):
        _, _, off, size = struct.unpack_from("<HHII", blk, st + 4 + 12 * i)
        strings.append(bytes(blk[st + off:st + off + size]).rstrip(b"\0"))
    root, cnt = struct.unpack_from("<II", blk, pt)
    nodes = [list(struct.unpack_from("<HHIIII", blk, pt + 8 + 20 * i)) for i in range(cnt)]
    return strings, root, nodes


def _bit(key, b):
    p = b >> 3
    return 1 if p < len(key) and key[p] & (0x80 >> (b & 7)) else 0


def strg_find(strings, root, nodes, key):
    """leaf node of `key` as the game's search reaches it."""
    node = nodes[root]
    while not node[0] & 1:
        node = nodes[node[3] if _bit(key, node[1]) else node[2]]
    return node


def strg_insert(strings, root, nodes, key, item):
    """add a leaf (key -> item) to the crit-bit tree."""
    leaf = strg_find(strings, root, nodes, key)
    other = strings[leaf[4]]
    if other == key:
        raise SystemExit("name %s already in STRG" % key.decode())
    d = next(b for b in range(8 * (max(len(key), len(other)) + 1)) if _bit(key, b) != _bit(other, b))
    strings.append(key)
    li = len(nodes)
    nodes.append([1, 0xFFFF, 0xFFFFFFFF, 0xFFFFFFFF, len(strings) - 1, item])
    ii = len(nodes)
    parent, side, cur = None, None, root
    while not nodes[cur][0] & 1 and nodes[cur][1] < d:
        parent = cur
        side = 3 if _bit(key, nodes[cur][1]) else 2
        cur = nodes[cur][side]
    if _bit(key, d):
        nodes.append([0, d, cur, li, 0xFFFFFFFF, 0xFFFFFFFF])
    else:
        nodes.append([0, d, li, cur, 0xFFFFFFFF, 0xFFFFFFFF])
    if parent is None:
        return ii
    nodes[parent][side] = ii
    return root


def strg_build(strings, root, nodes):
    tab = bytearray(struct.pack("<I", len(strings)))
    body = bytearray()
    first = 4 + 12 * len(strings)
    for st in strings:
        tab += struct.pack("<HHII", 0x1F01, 0, first + len(body), len(st) + 1)
        body += st + b"\0"
    table = tab + body
    table += bytearray(_align(len(table), 4) - len(table))
    tree = bytearray(struct.pack("<II", root, len(nodes)))
    for n in nodes:
        tree += struct.pack("<HHIIII", *n)
    blk = bytearray(b"STRG") + bytearray(4)
    blk += struct.pack("<HHiHHi", 0x2400, 0, 0x10, 0x2401, 0, 0x10 + len(table))
    blk += table + tree
    blk += bytearray(_align(len(blk), 0x20) - len(blk))
    struct.pack_into("<I", blk, 4, len(blk))
    return bytes(blk)


def extend_strg(blk, names_ids):
    """STRG block with the names (-> item ids) added."""
    strings, root, nodes = strg_parse(blk)
    for st in strings:
        if strings[strg_find(strings, root, nodes, st)[4]] != st:
            raise SystemExit("STRG search does not find %r" % st)
    idx = []
    for name, item in names_ids:
        root = strg_insert(strings, root, nodes, name.encode("ascii"), item)
        idx.append(len(strings) - 1)
    out = strg_build(strings, root, nodes)
    s2, r2, n2 = strg_parse(out)
    for i, st in enumerate(s2):
        if s2[strg_find(s2, r2, n2, st)[4]] != st:
            raise SystemExit("extended STRG does not find %r" % st)
    return out, idx


def extend_bcsar(src, sounds, log=print):
    """bytes of LP2_CTR.bcsar `src` with the planned stream sounds appended (module doc)."""
    d = bytearray(src)
    if d[:4] != b"CSAR":
        raise ValueError("not a CSAR")
    nblk = struct.unpack_from("<H", d, 0x10)[0]
    blocks = [list(struct.unpack_from("<HHII", d, 0x14 + 12 * i)) for i in range(nblk)]
    kinds = [b[0] for b in blocks]
    if kinds != [0x2000, 0x2001, 0x2002]:
        raise SystemExit("unexpected block order %s" % [hex(k) for k in kinds])
    io, isz = blocks[1][2], blocks[1][3]
    fo, fsz = blocks[2][2], blocks[2][3]
    if fo != io + isz:
        raise SystemExit("FILE does not follow INFO")
    info = bytearray(d[io:io + isz])
    I = 8
    heads = [_ref(info, I + 8 * k) for k in range(8)]
    tab = {t: I + off for t, _, off in heads}
    S, F = tab[0x2100], tab[0x2106]
    ns = struct.unpack_from("<I", info, S)[0]
    nf = struct.unpack_from("<I", info, F)[0]
    S_end, F_end = S + 4 + 8 * ns, F + 4 + 8 * nf
    sound_ents = [S + _ref(info, S + 4 + 8 * i)[2] for i in range(ns)]
    file_ents = [F + _ref(info, F + 4 + 8 * i)[2] for i in range(nf)]
    if not (S_end <= min(sound_ents) and max(sound_ents) < F):
        raise SystemExit("sound entries are not between the two tables")
    if min(file_ents) < F_end:
        raise SystemExit("file entries before the end of the file table")
    for t, p in tab.items():
        if t in (0x2100, 0x2106):
            continue
        if t == 0x220B:
            if p < F_end:
                raise SystemExit("project info before the file table end")
            continue
        if not S_end <= p < F:
            raise SystemExit("table %#x outside the moved range" % t)
        n = struct.unpack_from("<I", info, p)[0]
        for i in range(n):
            q = p + _ref(info, p + 4 + 8 * i)[2]
            if not S_end <= q < F:
                raise SystemExit("table %#x entry %d at %#x outside the moved range" % (t, i, q))
    N, M = len(sounds), len(sounds)
    first_file = nf
    if any(s["index"] != ns + i for i, s in enumerate(sounds)):
        raise SystemExit("planned indices start at %d, the bcsar has %d sounds" % (sounds[0]["index"], ns))
    tpl = {c: stream_template(bytes(d), io + I, io + S, c) for c in sorted({s["channels"] for s in sounds})}
    so, blocks0_size = blocks[0][2], blocks[0][3]
    if so + blocks0_size != io:
        raise SystemExit("INFO does not follow STRG")
    strg, str_ids = extend_strg(bytes(d[so:so + blocks0_size]),
                                [(x["symbol"], x["id"]) for x in sounds])
    out = bytearray(info[:S_end]) + bytearray(8 * N) + info[S_end:F_end] + bytearray(8 * M) + info[F_end:]
    shift = lambda p: p + (8 * N if p >= S_end else 0) + (8 * M if p >= F_end else 0)
    for k, (t, pad, off) in enumerate(heads):
        struct.pack_into("<HHi", out, I + 8 * k, t, pad, shift(I + off) - I)
    struct.pack_into("<I", out, S, ns + N)
    for i in range(ns):
        t, pad, off = _ref(info, S + 4 + 8 * i)
        struct.pack_into("<HHi", out, S + 4 + 8 * i, t, pad, shift(S + off) - S)
    F2 = shift(F)
    struct.pack_into("<I", out, F2, nf + M)
    for i in range(nf):
        t, pad, off = _ref(info, F + 4 + 8 * i)
        struct.pack_into("<HHi", out, F2 + 4 + 8 * i, t, pad, shift(F + off) - F2)
    out += bytearray(_align(len(out), 4) - len(out))
    ent_pos = []
    for s in sounds:
        ent_pos.append(len(out))
        out += bytearray(0x3C)
    detail_pos = {}
    for c, (blk3d, detail) in tpl.items():
        out += bytearray(_align(len(out), 4) - len(out))
        detail_pos[c] = len(out)
        out += detail
    for i, s in enumerate(sounds):
        e = ent_pos[i]
        blk3d = tpl[s["channels"]][0]
        struct.pack_into("<IIB3x", out, e, first_file + i, 0x04000000 | s["player"], s["volume"])
        struct.pack_into("<HHi", out, e + 0x0C, 0x2201, 0, detail_pos[s["channels"]] - e)
        struct.pack_into("<IIIIII", out, e + 0x14, 0x80000107, str_ids[i], 1, s["priority"], 0x2C, s["user"])
        out[e + 0x2C:e + 0x3C] = blk3d
        struct.pack_into("<HHi", out, S + 4 + 8 * (ns + i), 0x2200, 0, e - S)
    for i, s in enumerate(sounds):
        out += bytearray(_align(len(out), 4) - len(out))
        e = len(out)
        path = s["file"].encode("ascii") + b"\0"
        out += struct.pack("<HHiI", 0x220D, 0, 0x0C, 0) + path
        struct.pack_into("<HHi", out, F2 + 4 + 8 * (nf + i), 0x220A, 0, e - F2)
    out += bytearray(_align(len(out), 0x20) - len(out))
    struct.pack_into("<I", out, 4, len(out))
    hdr = bytearray(d[:blocks[0][2]])
    blocks[0][3] = len(strg)
    blocks[1][2] = blocks[0][2] + len(strg)
    blocks[1][3] = len(out)
    blocks[2][2] = blocks[1][2] + len(out)
    for i, b in enumerate(blocks):
        struct.pack_into("<HHII", hdr, 0x14 + 12 * i, *b)
    res = hdr + strg + out + d[fo:fo + fsz]
    struct.pack_into("<I", res, 0x0C, len(res))
    log("bcsar: %d sounds + %d, %d files + %d; STRG %#x -> %#x, INFO %#x -> %#x bytes, file %d -> %d bytes" % (
        ns, N, nf, M, blocks0_size, len(strg), isz, len(out), len(d), len(res)))
    return bytes(res)


def extend_csidbin(src, sounds):
    d = src
    if d[:4] != b"SDNM":
        raise ValueError("not an SDNM file")
    n = struct.unpack_from(">H", d, 12)[0]
    offs = [int.from_bytes(d[14 + 3 * i:17 + 3 * i], "big") for i in range(n)]
    names = [d[o:d.index(b"\0", o)] for o in offs]
    if any(s["index"] != n + i for i, s in enumerate(sounds)):
        raise SystemExit("csidbin has %d names, the plan starts at %d" % (n, sounds[0]["index"]))
    names += [s["symbol"].encode("ascii") for s in sounds]
    m = len(names)
    if m > 0xFFFF:
        raise SystemExit("too many names")
    body = bytearray()
    start = 14 + 3 * m
    tab = bytearray()
    for nm in names:
        tab += (start + len(body)).to_bytes(3, "big")
        body += nm + b"\0"
    out = bytearray(b"SDNM") + struct.pack(">I", 0) + d[8:12] + struct.pack(">H", m) + tab + body
    struct.pack_into(">I", out, 4, len(out))
    return bytes(out)


def build_sound_dir(out_dir, girls=None, src_bcsar=BCSAR, src_csidbin=CSIDBIN, copy_streams=True, log=print,
                    extra_bgm=None, vr=True):
    """out_dir/LP2_CTR.bcsar, LP2_CTR.csidbin and stream/*.bcstm for the selected sounds (extra_bgm: with the add-ons' stream BGMs, encoded here from their WAVs; vr: `select`)."""
    import shutil
    plan = load_plan()
    sounds = select(plan, girls, extra_bgm, vr)
    for s in sounds:
        if s.get("source") == "wav":
            encode_stream(s, None, log=log)
    os.makedirs(out_dir, exist_ok=True)
    data = extend_bcsar(open(src_bcsar, "rb").read(), sounds, log)
    open(os.path.join(out_dir, "LP2_CTR.bcsar"), "wb").write(data)
    open(os.path.join(out_dir, "LP2_CTR.csidbin"), "wb").write(
        extend_csidbin(open(src_csidbin, "rb").read(), sounds))
    if copy_streams:
        sd = os.path.join(out_dir, "stream")
        os.makedirs(sd, exist_ok=True)
        size = 0
        for s in sounds:
            src = s.get("src") or os.path.join(STREAM, s["symbol"] + ".bcstm")
            if not os.path.exists(src):
                raise SystemExit("missing %s (run `py tools/every/sound/every_sounds.py streams`)" % src)
            dst = os.path.join(out_dir, s["file"])
            if not (os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src)
                    and open(dst, "rb").read() == open(src, "rb").read()):
                shutil.copyfile(src, dst)
            size += os.path.getsize(src)
        log("%d streams, %d bytes -> %s" % (len(sounds), size, sd))
    return sounds


def cmd_bcsar(argv):
    girls = argv[argv.index("--girls") + 1].split(",") if "--girls" in argv else None
    src = argv[argv.index("--src") + 1] if "--src" in argv else BCSAR
    out = argv[argv.index("--out") + 1] if "--out" in argv else ROMFS_SOUND
    extra = _cli_extra_bgm(argv)
    build_sound_dir(out, girls, src, extra_bgm=extra)
    verify(out, extra_bgm=extra)


def verify(sound_dir, src_bcsar=BCSAR, patched=(), log=print, extra_bgm=None):
    """the bcsar re-parses with every original sound and file unchanged (except the ids in `patched`, e.g. the today themes' stereo patch) and the new ones as planned."""
    import bcsar
    import bcstm
    bad = 0
    path = os.path.join(sound_dir, "LP2_CTR.bcsar")
    old, new = bcsar.load(src_bcsar), bcsar.load(path)
    full = load_plan()
    n_added = len(new["sounds"]) - len(old["sounds"])
    sel = next((x for x in [select(full, None, extra, vr=False) for extra in (None, extra_bgm)]
                + [select(full, list(GIRL_ORDER[:k]), extra) for extra in (None, extra_bgm)
                   for k in range(1, len(GIRL_ORDER) + 1)]
                if len(x) == n_added), full["sounds"])
    plan = {s["id"]: s for s in sel}
    keys = ("name", "file_id", "player", "volume", "type", "file", "channels", "track_mask", "pitch")
    for a, b in zip(old["sounds"], new["sounds"]):
        if a["id"] in patched:
            continue
        if any(a.get(k) != b.get(k) for k in keys) or \
                [t["channels"] for t in a.get("tracks", [])] != [t["channels"] for t in b.get("tracks", [])]:
            log("changed: %#x %s" % (a["id"], a["name"]))
            bad += 1
    if old["files"] != new["files"][:len(old["files"])]:
        log("original file entries changed")
        bad += 1
    added = new["sounds"][len(old["sounds"]):]
    d = open(path, "rb").read()
    s_old = open(src_bcsar, "rb").read()
    fo_old, fo_new = struct.unpack_from("<I", s_old, 0x30)[0], struct.unpack_from("<I", d, 0x30)[0]
    if s_old[fo_old:] != d[fo_new:fo_new + len(s_old) - fo_old] or len(d) != fo_new + len(s_old) - fo_old:
        log("FILE block differs")
        bad += 1
    so_old, sz_old = struct.unpack_from("<II", s_old, 0x18)
    so_new, sz_new = struct.unpack_from("<II", d, 0x18)
    s1, r1, n1 = strg_parse(s_old[so_old:so_old + sz_old])
    s2, r2, n2 = strg_parse(d[so_new:so_new + sz_new])
    want_items = {st: strg_find(s1, r1, n1, st)[5] for st in s1}
    want_items.update({p["symbol"].encode(): i for i, p in plan.items() if i < 0x1000000 + len(new["sounds"])})
    if s2[:len(s1)] != s1:
        log("STRG: NLPP's strings changed")
        bad += 1
    for st, item in want_items.items():
        got = strg_find(s2, r2, n2, st)
        if s2[got[4]] != st or got[5] != item:
            log("STRG: %s -> %#x, want %#x" % (st.decode(), got[5], item))
            bad += 1
    names = []
    cs = open(os.path.join(sound_dir, "LP2_CTR.csidbin"), "rb").read()
    n = struct.unpack_from(">H", cs, 12)[0]
    for i in range(n):
        o = int.from_bytes(cs[14 + 3 * i:17 + 3 * i], "big")
        names.append(cs[o:cs.index(b"\0", o)].decode())
    if struct.unpack_from(">I", cs, 4)[0] != len(cs) or n != len(new["sounds"]):
        log("csidbin size / count wrong")
        bad += 1
    for i, s in enumerate(new["sounds"][:len(old["sounds"])]):
        if names[i] != s["name"]:
            bad += 1
    total = 0
    for s in added:
        p = plan.get(s["id"])
        if p is None:
            log("unplanned sound %#x" % s["id"])
            bad += 1
            continue
        if names[s["index"]] != p["symbol"]:
            log("csidbin name %s != %s" % (names[s["index"]], p["symbol"]))
            bad += 1
        want = dict(type="stream", file=p["file"], player=0x04000000 | p["player"], volume=p["volume"],
                    channels=p["channels"])
        got = {k: s.get(k) for k in want}
        trk = [t["channels"] for t in s["tracks"]]
        if got != want or trk != [list(range(p["channels"]))]:
            log("sound %#x %s: %s, tracks %s; want %s" % (s["id"], p["symbol"], got, trk, want))
            bad += 1
        e = s["entry_off"]
        fl, sid, pan, prio, o3d, user = struct.unpack_from("<6I", d, e + 0x14)
        if s["name"] != p["symbol"]:
            log("sound %#x: STRG name %s" % (s["id"], s["name"]))
            bad += 1
        if (fl, prio, user) != (0x80000107, p["priority"], p["user"]):
            log("sound %#x options %#x %d %#x" % (s["id"], fl, prio, user))
            bad += 1
        f = os.path.join(sound_dir, p["file"])
        if not os.path.exists(f):
            log("missing stream %s" % f)
            bad += 1
            continue
        try:
            st, dec = bcstm.check(open(f, "rb").read(), log=lambda *a: None)
        except SystemExit as e:
            log("stream %s: %s" % (p["file"], e))
            bad += 1
            continue
        ch, rate, loop = st["channels"], st["rate"], st["loop"]
        if (ch, rate, bool(loop)) != (p["channels"], p["rate"], bool(p.get("loop"))):
            log("stream %s: %s ch %s Hz loop %s" % (p["file"], ch, rate, loop))
            bad += 1
        total += dec.shape[1] / float(rate)
        if p.get("source") == "wav":
            rate = bcstm.read_wav(p["wav"])[0]
            a, b = wav_loop(p["wav_loop"], rate, p["rate"])
            if st["samples"] - st["loop_start"] != b - a or st["loop_start"] < a:
                log("stream %s: loop %d-%d, the WAV's is %d-%d" % (p["file"], st["loop_start"], st["samples"], a, b))
                bad += 1
        if p["kind"] == "foley" and not p["loop"]:
            want_n = max(int(round(e[0] * p["rate"])) for e in p["events"])
            if dec.shape[1] < want_n:
                log("stream %s shorter than its last event" % p["file"])
                bad += 1
        if p["kind"] == "foley" and p["loop"]:
            secs = p["chain"]["length"] if p.get("chain") else p["length"]
            got = st["samples"] - st["loop_start"]
            if abs(got - secs * p["rate"]) > 1:
                log("stream %s: loop of %d samples for a %.3f s clip" % (p["file"], got, secs))
                bad += 1
            if p.get("chain") and st["loop_start"] < int(round(p["length"] * p["rate"])):
                log("stream %s: loop starts inside the first clip" % p["file"])
                bad += 1
    log("verify %s: %d original sounds unchanged, %d added (%.0f s of audio), %d problems" % (
        path, len(old["sounds"]), len(added), total, bad))
    return bad


def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd = argv[0]
    sys.path.insert(0, HERE)
    if cmd == "extract":
        cmd_extract(argv[1:])
    elif cmd == "plan":
        cmd_plan(argv[1:])
    elif cmd == "streams":
        cmd_streams(argv[1:])
    elif cmd == "bcsar":
        cmd_bcsar(argv[1:])
    elif cmd == "verify":
        if verify(argv[1] if len(argv) > 1 else ROMFS_SOUND):
            raise SystemExit(1)
    else:
        raise SystemExit("unknown command " + cmd)


if __name__ == "__main__":
    main(sys.argv[1:])
