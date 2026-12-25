# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The builder's window shows the player's own games."""
import io
import json
import os
import re
import struct
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", ".."))
import tool_dirs

GIRLS = ("manaka", "rinko", "nene")
STAND, GLAD = "sd_chara_%s_02", "sd_chara_%s_03"
ITEMS = ("icon_shojisozai_200002111", "icon_ticket_costume", "icon_shojisozai_200002134", "icon_shojisozai_200004104",
         "icon_shojisozai_200003141", "icon_shojisozai_200002191")
MUSIC = {"menu": "EVR_BGM_LPVR_003", "school": "EVR_BGM_LPVR_004", "clear": "EVR_BGM_LPVR_007"}
SOUNDS = {"decide": "EVR_UI_KETTEI", "cancel": "EVR_UI_CANCEL", "choose": "EVR_UI_CURSOL"}
SOUND_LEVEL = 0.5
CARD, CARD_COLUMNS = (168, 210), 16
SMDH_LARGE = 0x24C0


def smdh_icon(data):
    from PIL import Image
    im = Image.new("RGB", (48, 48))
    for i, (v,) in enumerate(struct.iter_unpack("<H", data[SMDH_LARGE:SMDH_LARGE + 48 * 48 * 2])):
        tile, k = divmod(i, 64)
        x = (tile % 6) * 8 + (k & 1 | k >> 1 & 2 | k >> 2 & 4)
        y = tile // 6 * 8 + (k >> 1 & 1 | k >> 2 & 2 | k >> 3 & 4)
        im.putpixel((x, y), ((v >> 11) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31))
    return im.resize((192, 192), Image.NEAREST)


def nlpp_icon(path):
    from ingest import ctr
    f, ncch = ctr.open_program(path)
    with f:
        off, size = ncch.exefs_files()["icon"]
        return smdh_icon(ncch.win.read_at(off, size))


def every_icon(path):
    """the largest launcher icon of the program's APK, in an XAPK or alone."""
    from PIL import Image
    with zipfile.ZipFile(path) as z:
        apks = [n for n in z.namelist() if n.lower().endswith(".apk")]
        for data in [z.read(n) for n in apks] or [None]:
            with (zipfile.ZipFile(io.BytesIO(data)) if data else zipfile.ZipFile(path)) as a:
                found = [Image.open(io.BytesIO(a.read(n))).convert("RGBA") for n in a.namelist() if n.endswith("/ic_launcher.png")]
            if found:
                return max(found, key=lambda im: im.width)
    raise KeyError("ic_launcher.png")


def save(out, name, make, *args):
    try:
        im = make(*args)
        os.makedirs(out, exist_ok=True)
        im.save(os.path.join(out, name + ".png"))
    except Exception as e:
        print("%s: %s: %s" % (name, type(e).__name__, e))


def figures(out):
    sys.path[:0] = [os.path.join(HERE, "..", "..", "..", "plugin", "tools", d) for d in ("gen", "mock")]
    import growth_mock
    import gen_cards_ui as gc
    sprite = lambda name: gc.sprite(name)[0]
    for g in GIRLS:
        save(out, "stand_" + g, sprite, STAND % g)
        save(out, "glad_" + g, sprite, GLAD % g)
    for k, name in enumerate(ITEMS):
        save(out, "item_%d" % k, sprite, name)


def cards(out):
    """cards.png, the pictures of the gacha's cards as the build takes them, and cards.json: [girl, found] of each."""
    from PIL import Image, ImageOps
    import card_pool
    import card_sources
    import local_paths
    os.makedirs(out, exist_ok=True)
    listed = os.path.join(out, "cards.json")
    if os.path.exists(listed):
        os.remove(listed)
    with open(os.path.join(local_paths.WORK, "master", "json", "CardMaster.json"), encoding="utf-8") as f:
        pool = [c for c in json.load(f)["card_info_list"] if card_pool.is_open(c)]
    girl = lambda c: next(i for i, g in enumerate(GIRLS) if c["mc_girl_" + g])
    pool.sort(key=lambda c: (girl(c), -c["mc_rarity"], c["mc_id"]))
    files = card_sources.load(log=lambda _text: None)
    w, h = CARD
    sheet, found = Image.new("RGB", (w * CARD_COLUMNS, h * -(-len(pool) // CARD_COLUMNS)), "white"), []
    for i, c in enumerate(pool):
        path = files.get(c["mc_id"], {}).get("image")
        try:
            sheet.paste(ImageOps.fit(Image.open(path).convert("RGB"), CARD, Image.LANCZOS), (i % CARD_COLUMNS * w, i // CARD_COLUMNS * h))
            found.append([girl(c), True])
        except (AttributeError, OSError):
            found.append([girl(c), False])
    sheet.save(os.path.join(out, "cards.png"))
    with open(listed, "w") as f:
        json.dump(found, f)


def music(out):
    """<name>.wav, the whole clip once, and for the music <name>.json, its loop in samples."""
    import numpy as np
    import UnityPy
    import wave
    import every_sounds as es
    import local_paths
    os.makedirs(out, exist_ok=True)
    files = {n: es.CARD_BGM[s][1] for n, s in MUSIC.items()}
    files.update({n: es.UI_SE[s][2] for n, s in SOUNDS.items()})
    for name, bundle in files.items():
        path = lambda ext: os.path.join(out, name + ext)
        try:
            env = UnityPy.load(os.path.join(local_paths.WORK, "bindata", bundle))
            clip = next(o.read() for o in env.objects if o.type.name == "AudioClip")
            with open(path(".fsb"), "wb") as f:
                f.write(bytes(clip.m_AudioData))
            subprocess.run([es.VGMSTREAM, "-i", "-o", path(".tmp.wav"), path(".fsb")], check=True, stdout=subprocess.DEVNULL)
            if name in SOUNDS:
                with wave.open(path(".tmp.wav"), "rb") as f:
                    form, pcm = f.getparams(), np.frombuffer(f.readframes(f.getnframes()), np.int16)
                with wave.open(path(".tmp.wav"), "wb") as f:
                    f.setparams(form)
                    f.writeframes((pcm * SOUND_LEVEL).astype(np.int16).tobytes())
                os.replace(path(".tmp.wav"), path(".wav"))
                os.remove(path(".fsb"))
                continue
            told = subprocess.run([es.VGMSTREAM, "-m", path(".fsb")], check=True, stdout=subprocess.PIPE, universal_newlines=True, errors="replace").stdout
            loop = [int(m.group(1)) for m in (re.search("loop %s: (\\d+) samples" % k, told) for k in ("start", "end")) if m]
            with open(path(".json"), "w") as f:
                json.dump(loop if len(loop) == 2 else None, f)
            os.replace(path(".tmp.wav"), path(".wav"))
            os.remove(path(".fsb"))
        except Exception as e:
            print("%s: %s: %s" % (name, type(e).__name__, e))


if __name__ == "__main__":
    if sys.argv[1] == "icons":
        save(sys.argv[4], "nlpp", nlpp_icon, sys.argv[2])
        save(sys.argv[4], "every", every_icon, sys.argv[3])
    elif sys.argv[1] == "music":
        music(sys.argv[2])
    elif sys.argv[1] == "cards":
        cards(sys.argv[2])
    else:
        figures(sys.argv[2])
