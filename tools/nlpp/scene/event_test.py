# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Adds new scenes to the game's scene database."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import nlpscript as ns
import compile as cc
import scene_db
import scene_db_write as sw
import unpack_img

DLC = os.path.join(local_paths.WORK, "nlpp", "dlc")
OUT = os.path.join(DLC, "event_test")
SRC_IMG = os.path.join(DLC, "motion_test", "romfs", "img.bin")
STEM = "k290"
EVERY_SCENE = "k306_0013_0"

HOOKS = [
    ("k290_0000_0", "?532b6d96", 0x8b003d25, "RTC event (refine_condition_rtc_event_interrupt, R101)"),
    ("k290_0001_0", "?532b6d96", 0x8b003d26, "sweater test, RTC event after A (the walk talk was hard to reach)"),
    ("k290_0002_0", "?532b6d96", 0x94003cc5, "VR event test: her room (k512) at any time"),
    ("k290_0003_0", "?532b6d96", 0x8b003d2a, "VR event test: TGS classroom (k513) at any time"),
    ("k290_0004_0", "?532b6d96", 0x94003cc7, "outfit test: EVERY dress 172, cheer 195, china 193"),
    ("k290_0005_0", "?532b6d96", 0x90000d1b, "sound test: placeholder slot vs appended streams"),
]
RETIRED = {"k290_0000_0", "k290_0001_0", "k290_0002_0", "k290_0003_0", "k290_0004_0", "k290_0005_0"}
HOOKS = [h for h in HOOKS if h[0] not in RETIRED]
PRIORITY = 200
PRIORITIES = {"k290_0005_0": 250, "k290_0004_0": 240, "k290_0000_0": 230, "k290_0001_0": 220, "k290_0002_0": 210,
              "k290_0003_0": 200}


def priority(key):
    return PRIORITIES.get(key, PRIORITY)

SOURCE = """//@stem dir=script stem=k290
// DLC event test (tools/nlpp/scene/event_test.py). Started by the engine through TBIN.
%k290_0000_0
	@setBitFlag(0x8b003d25, 1)
	@setInterruptCamera(0)
	call %k520_0000_0
	@setInterruptCamera(1)
	exit

%k290_0001_0
	@setBitFlag(0x8b003d26, 1)
	@setInterruptCamera(0)
	@fadeout(500)
	@cmdAllWait()
	@off()
	@setBackGround(484)
	@camSetType(85)
	@fashionSetCloth(1, 214)
	@fashionSetCloth(1, 232)
	@on(1)
	@motion(LN_TSUUJYOU_01_00, 0)
	@setFace(FACE_EXPRESSION_TYPE_NORMAL)
	@waitTime(500)
	@cmdAllWait()
	@fadein()
	@cmdAllWait()
	msgTextDisp TXN_K290_0001_0_000
	call %k306_0013_0
	msgTextDisp TXN_K290_0001_0_001
	@fadeout()
	@cmdAllWait()
	@setInterruptCamera(1)
	exit

%k290_0002_0
	@setBitFlag(0x94003cc5, 1)
	@setInterruptCamera(0)
	call %k512_0000_0
	@setInterruptCamera(1)
	exit

%k290_0003_0
	@setBitFlag(0x8b003d2a, 1)
	@setInterruptCamera(0)
	call %k513_0000_0
	@setInterruptCamera(1)
	exit

%k290_0004_0
	@setBitFlag(0x94003cc7, 1)
	@setInterruptCamera(0)
	@fadeout(500)
	@cmdAllWait()
	@off()
	@setBackGround(484)
	@camSetType(85)
	@fashionSetCloth(1, 172)
	@on(1)
	@motion(LN_TSUUJYOU_01_00, 0)
	@setFace(FACE_EXPRESSION_TYPE_NORMAL)
	@waitTime(500)
	@cmdAllWait()
	@fadein()
	@cmdAllWait()
	msgTextDisp TXN_K290_0004_0_000
	@fadeout()
	@cmdAllWait()
	@fashionSetCloth(1, 195)
	@waitTime(300)
	@cmdAllWait()
	@fadein()
	@cmdAllWait()
	msgTextDisp TXN_K290_0004_0_001
	@fadeout()
	@cmdAllWait()
	@fashionSetCloth(1, 193)
	@waitTime(300)
	@cmdAllWait()
	@fadein()
	@cmdAllWait()
	msgTextDisp TXN_K290_0004_0_002
	msgTextDisp TXN_K290_0004_0_003
	@fadeout()
	@cmdAllWait()
	@setInterruptCamera(1)
	exit
"""

ROWS = [
    ["TXN_K290_0000_0_000", "小早川", "【ＤＬＣテスト】リアルタイムイベントから呼ばれたよ。", "", ""],
    ["TXN_K290_0000_0_001", "小早川", "（テスト終了。この場面は一度だけ出るよ）", "", ""],
    ["TXN_K290_0001_0_000", "小早川", "【ＤＬＣテスト】EVERYのセーター、似合う？", "", ""],
    ["TXN_K290_0001_0_001", "小早川", "（テスト終了。この場面は一度だけ出るよ）", "", ""],
    ["TXN_K290_0004_0_000", "小早川", "【ＤＬＣテスト】EVERYのワンピース、どうかな？", "", ""],
    ["TXN_K290_0004_0_001", "小早川", "チア部のユニフォームも着てみたよ。", "", ""],
    ["TXN_K290_0004_0_002", "小早川", "チャイナドレスも、なかなかっしょ？", "", ""],
    ["TXN_K290_0004_0_003", "小早川", "（テスト終了。この場面は一度だけ出るよ）", "", ""],
]

README = """DLC event test - the game starts a new scene from its own scene database
==========================================================================
Built by tools/nlpp/scene/event_test.py; background: docs/nlpp-events.md.

What changed
  romfs/img.bin   = work/nlpp/dlc/motion_test/romfs/img.bin (the one installed now,
                    motion 1075 = kp_kigae_fin_a) with record 5379 (TBIN, scene DB)
                    replaced: 2 SINF, 2 COND, 2 NODE, 2 U16B entries added and one
                    `next` link set in each of the two target trees (801172 -> 801252
                    bytes; all other records verified unchanged).
  romfs/script/bin/{script,NLP_01,NLP_02}/k290.{sbin2,dbin2}   two test scenes
  Rinko only (girlfriend = Rinko). Each hook plays once (seen flags 0x8b003d25/26).

  A "RTC event"  k290_0000_0 in TBIN ?532b6d96 (Rinko's k118 calendar events, asked by
                 refine_condition_rtc_event_interrupt when the girlfriend is Rinko).
                 Marker line: 【ＤＬＣテスト】リアルタイムイベントから呼ばれたよ。
  B "walk talk"  k290_0001_0 in TBIN ?db35ec53 (Rinko's k082 walk talks, asked by
                 refine_condition_school_talk when you walk to or from school with her).
                 Marker line: 【ＤＬＣテスト】EVERYのセーター、似合う？
  Both then play the EVERY line 「写真の出来、気になるかも。」 with its EVERY voice
  (Ex bank) and a closing line （テスト終了。この場面は一度だけ出るよ）.

Install (Azahar, LayeredFS), keeping the installed DLC (SoundEx, exefs patch, scripts):
  1. copy romfs/img.bin over
       %APPDATA%/Azahar/load/mods/00040000000F4E00/romfs/img.bin
     (713 MB; the file there now is byte-identical to motion_test's, so nothing else
     is lost; to undo, copy work/nlpp/dlc/motion_test/romfs/img.bin back)
  2. copy romfs/script/bin/<dir>/k290.sbin2 and k290.dbin2 into
       %APPDATA%/Azahar/load/mods/00040000000F4E00/romfs/script/bin/<dir>/
     for all three dirs script, NLP_01, NLP_02
  The Ex voice bank and the exefs code patch from the DLC install must stay in place
  (the EVERY line needs them; without them the line shows silently).

Test (the save: cleared, girlfriend Rinko, girlfriend part = real-time mode)
  1. Boot, load the save and go to the normal real-time screen (not LovePlus mode).
     Expected A: when the game reaches its idle state ("Standby": the point where it
     checks for wake-up / calendar events), the A scene plays: fade in to Rinko
     (reading pose), marker line A, the EVERY line, the closing line, fade out.
     It should come right after loading, or after the first wake-up / greeting event.
     If something else interrupts first (a real calendar event, a wake-up event),
     let it play; A should follow at the next check.
  2. Play on until Rinko walks with you to school or home (weekday; going to school in
     the morning or leaving school together). Expected B: the walk talk is the B scene
     (marker line B, EVERY line, closing line) instead of a normal walk talk.
  3. Both only once: save, reload and repeat - the normal events/talks come back.
  Optional: if you open LovePlus mode before A has played, the mode may show that an
  event is waiting (its home screen runs the same check but only raises a flag).

Report: which of A / B appeared and when (date/time on the 3DS clock, what you did
right before), anything frozen or a crash, and whether the EVERY voice played.
If A never appears: does the game ever play its own calendar events for you?
"""


SOUND_TEST_SLOT = 0x1000027
SOUND_TEST_ROWS = [
    ["TXN_K290_0005_0_000", "小早川", "【音テスト】これから音を順番に鳴らすよ。", "", ""],
    ["TXN_K290_0005_0_001", "小早川", "テスト１：NLPPの空き枠に入れた部屋の環境音。聞こえる？", "", ""],
    ["TXN_K290_0005_0_002", "小早川", "テスト２：追加した枠の同じ環境音。聞こえる？", "", ""],
    ["TXN_K290_0005_0_003", "小早川", "テスト３：追加した効果音、ドアの音。聞こえた？", "", ""],
    ["TXN_K290_0005_0_004", "小早川", "テスト４：追加した効果音、カラスの声。", "", ""],
    ["TXN_K290_0005_0_005", "小早川", "テスト５：足音と衣ずれ（２秒後から）。", "", ""],
    ["TXN_K290_0005_0_006", "小早川", "（テスト終了。この場面は一度だけ出るよ）", "", ""],
]


def sound_test_source():
    import every_sounds
    ids = every_sounds.symbol_ids()
    if not ids:
        return ""
    ids = {k: "%#x" % v for k, v in ids.items()}
    body = [
        "@setBitFlag(0x90000d1b, 1)", "@setInterruptCamera(0)",
        "@fadeout(500)", "@cmdAllWait()", "@sdBgmStop(500)", "@off()",
        "@setBackGround(484)", "@camSetType(85)", "@on(1)",
        "@motion(LN_TSUUJYOU_01_00, 0)", "@waitTime(500)", "@cmdAllWait()", "@fadein()", "@cmdAllWait()",
        "msgTextDisp TXN_K290_0005_0_000",
        "@sdBgmCall(%#x, 500)" % SOUND_TEST_SLOT,
        "msgTextDisp TXN_K290_0005_0_001",
        "@sdBgmStop(300)", "@waitTime(800)", "@cmdAllWait()",
        "@sdBgmCall(%s, 500)" % ids["EVR_SAR_BG_VR_HER_ROOM_AFTERNOON"],
        "msgTextDisp TXN_K290_0005_0_002",
        "@sdBgmStop(300)", "@waitTime(800)", "@cmdAllWait()",
        "@sdSeCall(%s)" % ids["EVR_SAR_SE_EV_VR_HOUSEDOOR_2"],
        "msgTextDisp TXN_K290_0005_0_003",
        "@sdSeCall(%s)" % ids["EVR_SAR_SE_EV_VR_CROW"],
        "msgTextDisp TXN_K290_0005_0_004",
        "@sdSeCall(%s)" % ids["EVR_FOLEY_RH_A"],
        "msgTextDisp TXN_K290_0005_0_005",
        "@sdSeCall(%s)" % ids["EVR_NONE"],
        "msgTextDisp TXN_K290_0005_0_006",
        "@fadeout()", "@cmdAllWait()", "@setInterruptCamera(1)", "exit"]
    return "%k290_0005_0" + "".join(chr(10) + chr(9) + x for x in body) + chr(10)


def build_scripts(log=print, out=OUT):
    rows = [list(r) for r in ROWS + SOUND_TEST_ROWS]
    res = cc.compile_text(SOURCE + chr(10) + sound_test_source(), rows, cc.Context(), plain=True)
    for variant in ns.VARIANTS:
        d = os.path.join(out, "romfs", "script", "bin", variant)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, STEM + ".sbin2"), "wb").write(res["sbin"])
        open(os.path.join(d, STEM + ".dbin2"), "wb").write(res["dbin"])
    log("k290: %d blocks -> romfs/script/bin/{%s}/" % (len(res["blocks"]), ",".join(ns.VARIANTS)))
    return res


def build_tbin(log=print, out=OUT):
    w = sw.TbinWriter()
    for key, name, flag, what in HOOKS:
        si = w.add_scene(name, key, priority(key), flag, once=True)
        log("hook %s: %s -> SINF %d (prio %d, flag %#x) %s" % (key, name, si, priority(key), flag, what))
    data = w.build()
    path = os.path.join(out, "05379_TBIN.tbin")
    open(path, "wb").write(data)
    if sw.verify_tbin(path, scene_db.TBIN, log):
        raise SystemExit("TBIN verification failed")
    db = scene_db.SceneDb(path)
    for key, name, flag, what in HOOKS:
        r = db.root(int(name[1:], 16))
        hits = [(d, i - r, db.cond_str(n[0])) for d, i, n in db.walk(r)
                if any(scene_db.key_to_name(db.sinf[s][0]) == key for s in db.scripts_of(n))]
        log("  %s now in tree %s at %s" % (key, name, hits))
    return data


def main(argv):
    src = SRC_IMG
    if "--src" in argv:
        src = argv[argv.index("--src") + 1]
    os.makedirs(OUT, exist_ok=True)
    build_scripts()
    data = build_tbin()
    if "--no-img" in argv:
        return
    dst = os.path.join(OUT, "romfs", "img.bin")
    sw.replace_raw_records(src, dst, {sw.TBIN_REC: data})
    img = unpack_img.Img(dst)
    back = img.raw_record(sw.TBIN_REC)
    img.f.close()
    print("img.bin record 5379 reads back identical:", back == data)
    if "--verify-img" in argv:
        import repack_img
        repack_img.cmd_verify(dst, src, {sw.TBIN_REC})
    open(os.path.join(OUT, "README.txt"), "w", encoding="utf-8", newline="\r\n").write(README)
    print("wrote", OUT)


if __name__ == "__main__":
    main(sys.argv[1:])
