# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The builder."""
import json
import os
import shutil
import sys
import tempfile

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import pythons
pythons.add_ui_packages()
try:
    from PySide6.QtCore import QLocale, QProcess, QProcessEnvironment, Qt
    from PySide6.QtGui import QFont, QIcon, QPixmap
    from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QPlainTextEdit
except ImportError as e:
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, "The window cannot open.\nPlease unpack the package again.\n\n%s" % e, "NEVER END LOVE PLUS", 0x10)
    sys.exit(1)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
import art
import job
import local_paths
import music
import progress
import record
import screen
import texts
from texts import t

CARDMATCH_RUN = os.path.join(os.path.dirname(HERE), "cardmatch", "run.py")
WORK = local_paths.WORK
BUILD_ALL = os.path.join(ROOT, "tools", "build", "build_all.py")
INSTALL = os.path.join(HERE, "install.py")
ART = os.path.join(HERE, "art.py")
OUT = os.path.join(WORK, "build", "release")
PLUGIN = os.path.join(ROOT, "plugin", "lpdlc_release.3gx")
CHECK_JSON = os.path.join(WORK, "ingest", "check.json")
INPUTS_JSON = os.path.join(WORK, "ingest", "inputs.json")
OUTPUT_JSON = os.path.join(WORK, "ingest", "output.json")
PICTURES = os.path.join(WORK, "ingest", "pictures")
MUSIC = os.path.join(WORK, "ingest", "music")
VERSION = "1.0.3"
ROOT_MAX = 80
GB = 1 << 30
WORK_GB, TARGET_GB = 30, 2

ORDER = ("nlpp", "every", "arcade", "cards", "target")
FILTER = {"nlpp": "*.3ds *.cci *.cxi *.cia", "every": "*.xapk *.apk", "arcade": None, "cards": None, "target": None}
OPTIONAL = ("cards",)


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def is_drive_root(path):
    p = os.path.abspath(path)
    return os.path.dirname(p) == p


def free_gb(path):
    try:
        return shutil.disk_usage(path).free / GB
    except OSError:
        return 0.0


def first_picture(folder):
    """a card picture of the folder for its icon."""
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            if f.lower().endswith((".png", ".jpg", ".jpeg")):
                return os.path.join(root, f)
    return ""


class Builder(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NEVER END LOVE PLUS")
        self.resize(screen.W, screen.H)
        self.output = read_json(OUTPUT_JSON, {})
        self.output.setdefault("azahar", False)
        remembered = read_json(INPUTS_JSON, {})
        cards = remembered.get("cards") or []
        self.path = {"nlpp": remembered.get("nlpp") or "", "every": remembered.get("every") or "",
                     "arcade": remembered.get("arcade") or "", "cards": cards[0] if cards else "", "target": self.output.get("target") or ""}
        self.state = {k: {"state": "empty"} for k in ORDER}
        self.proc = self.job = None
        self.phase, self.queue, self.env, self.buf, self.error, self.kept = "", [], {}, "", "", ""
        self.check_again = False
        self.record = record.Record(ROOT)
        self.at = "title"
        self.end = {"kind": "done", "note": ""}
        self.pace = None
        self.painter, self.to_paint = None, []
        self.player, self.pieces = music.Player(), {}
        self.player.quiet = bool(self.output.get("quiet"))

        self.art = screen.Art()
        self.screen = screen.Screen(os.path.join(ROOT, "images", "logo.png"), self.art, VERSION)
        self.screen.pressed.connect(self.pressed)
        self.setCentralWidget(self.screen)
        self.setMinimumSize(screen.W, screen.H)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(20000)
        self.log.setWindowTitle("NEVER END LOVE PLUS")
        self.log.resize(860, 520)
        mono = QFont()
        mono.setFamilies(["Consolas", "MS Gothic", "Microsoft YaHei UI"])
        mono.setPointSize(9)
        self.log.setFont(mono)
        self.load_pictures()
        self.load_music()
        self.look_at_target()
        if any(self.path[k] for k in ORDER[:4]):
            self.run_check()

    def show(self):
        super().show()
        problem = folder_problem(ROOT)
        self.at = "notice" if problem else "title"
        self.screen.show_page({"kind": "notice", "text": t(problem), "info": t("folder_info", ROOT)} if problem else {"kind": "title"})

    def page_of(self, key):
        page = {"kind": "ask", "name": key, "step": ORDER.index(key) + 1, "optional": key in OPTIONAL}
        if key == "target":
            page["choice"] = int(self.output["azahar"])
        return dict(page, **self.state[key])

    def go(self, at, way=1):
        self.at = at
        if at == "target" and not os.path.isdir(self.path["target"]):
            self.find_target()
        if at in ORDER:
            page = self.page_of(at)
        elif at == "confirm":
            page = {"kind": "confirm", "names": [k for k in ORDER[:4] if self.path[k]], "place": "azahar" if self.output["azahar"] else "sd",
                    "to": self.place_name()}
        elif at == "done":
            page = self.end
        else:
            page = {"kind": at}
        self.screen.show_page(page, way)

    def set_state(self, key, **state):
        self.state[key] = state
        if self.at == key:
            self.screen.page = self.page_of(key)
            self.screen.update()

    def ready(self, key):
        return self.state[key]["state"] == "good" or (key in OPTIONAL and not self.path[key])

    def pressed(self, name):
        if name != "sound" and not self.player.quiet:
            music.click(MUSIC, "cancel" if name in ("back", "no", "stop") else "choose" if name.startswith(("lang:", "target:")) or
                        name == "log" else "decide")
        if name.startswith("lang:"):
            texts.set_language(name[5:])
            self.output["language"] = name[5:]
            self.save_output()
            self.look_at_target()
            self.read_check()
        elif name == "start":
            self.go("confirm" if all(self.ready(k) for k in ORDER) and self.path["nlpp"] else ORDER[0])
        elif name == "select":
            self.select(self.at)
        elif name.startswith("target:"):
            self.output["azahar"] = name[7:] == "1"
            self.path["target"] = ""
            self.find_target()
            self.save_output()
        elif name == "found":
            self.go("found")
        elif name == "back" and self.at == "found":
            self.go("done", -1)
        elif name in ("next", "back"):
            k = ORDER.index(self.at) + (1 if name == "next" else -1)
            self.go("confirm" if k == len(ORDER) else ORDER[k] if k >= 0 else "title", 1 if name == "next" else -1)
        elif name == "sound":
            self.player.quiet = self.output["quiet"] = not self.player.quiet
            self.screen.sound = not self.player.quiet
            if not self.player.quiet:
                music.click(MUSIC, "choose")
            self.save_output()
        elif name == "log":
            self.log.show()
            self.log.raise_()
        elif name == "stop":
            self.go("question")
        elif name in ("yes", "retry") and self.at != "question":
            self.build()
        elif name == "yes":
            self.stop()
            self.go("title", -1)
        elif name == "no":
            if self.at == "question" and self.proc is None:
                self.go("done")
            else:
                self.go("carry" if self.at == "question" else ORDER[-1], -1)
        elif name == "ok":
            self.close()

    def fail(self, key, *args):
        self.play(None)
        self.end = {"kind": "done", "failed": True, "title": t("failed"), "note": t(key, *args)}
        self.go("done")

    def select(self, key):
        start = self.path[key] or os.path.expanduser("~")
        if FILTER[key]:
            path, _ = QFileDialog.getOpenFileName(self, t("select"), start, "%s;;*.*" % FILTER[key])
        else:
            path = QFileDialog.getExistingDirectory(self, t("select"), start)
        if not path:
            return
        self.path[key] = os.path.normpath(path)
        if key == "target":
            self.save_output()
            self.look_at_target()
        else:
            if key == "cards":
                self.art.icon("cards", first_picture(path))
            self.set_state(key, state="checking")
            self.run_check()

    def place_name(self):
        """where the mod goes, for the question before the start."""
        path = self.path["target"]
        if self.output["azahar"]:
            return t("to_azahar")
        if is_drive_root(path):
            return t("to_sd", os.path.splitdrive(path)[0])
        name = os.path.basename(os.path.normpath(path))
        return t("to_folder", name if len(name) <= 12 else name[:11].rstrip() + "…")

    def find_target(self):
        azahar = os.path.join(os.environ.get("APPDATA", ""), "Azahar")
        found = [azahar] if self.output["azahar"] and os.path.isdir(azahar) else [] if self.output["azahar"] else sd_cards()
        self.path["target"] = found[0] if len(found) == 1 else ""
        self.look_at_target()

    def look_at_target(self):
        path, azahar = self.path["target"], self.output["azahar"]
        if not path or not os.path.isdir(path):
            return self.set_state("target", state="empty")
        free = free_gb(path)
        name = "Azahar" if azahar else os.path.splitdrive(path)[0] if is_drive_root(path) else os.path.basename(path)
        if azahar and not os.path.isdir(os.path.join(path, "sdmc")):
            self.set_state("target", state="bad", title=name, note=t("bad_azahar"))
        elif free < TARGET_GB:
            self.set_state("target", state="bad", title=name, note=t("bad_space"))
        else:
            self.set_state("target", state="good", title=t("free", name, int(free)))

    def save_output(self):
        self.output["target"] = self.path["target"]
        os.makedirs(os.path.dirname(OUTPUT_JSON), exist_ok=True)
        with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
            json.dump(self.output, f, indent=1, ensure_ascii=False)

    def input_args(self):
        args = []
        for key in ("nlpp", "every", "arcade"):
            args += ["--" + key, self.path[key]]
        return args + (["--cards", self.path["cards"]] if self.path["cards"] else ["--no-cards"])

    def run_check(self):
        for key in ORDER[:4]:
            if self.path[key] and self.state[key]["state"] == "empty":
                self.set_state(key, state="checking")
        if self.proc is not None:
            self.check_again = True
            return
        self.queue = [("Check", [BUILD_ALL, "ingest", "--check"] + self.input_args())]
        self.next_phase()

    def read_check(self):
        """the pages' states from the last check."""
        result = read_json(CHECK_JSON, {})
        for key in ORDER[:4]:
            path = result.get("paths", {}).get(key)
            path = (path or [""])[0] if key == "cards" else path or ""
            r = result.get("inputs", {}).get(key)
            if not self.path[key]:
                self.set_state(key, state="empty")
            elif r and os.path.normcase(path) == os.path.normcase(self.path[key]) and not self.check_again:
                self.show_result(key, r)

    def show_result(self, key, r):
        status = r["status"]
        if status in ("Ready", "Found"):
            n = [int(x.split()[0]) for x in r.get("fact", "").split(", ") if x.split()[0].isdigit()] if key == "cards" else []
            self.set_state(key, state="good", title=t("found_cards", *n[:2]) if len(n) > 1 else t("name_" + key))
            if key == "cards" and "cards" not in self.art.icons:
                self.art.icon("cards", first_picture(self.path["cards"]))
        else:
            why = {"Encrypted": "bad_encrypted", "Wrong version": "bad_version" if key == "every" else "bad_file"}.get(status, "bad_file" if FILTER[key] else "bad_folder")
            self.set_state(key, state="bad", title=os.path.basename(self.path[key]), note=t(why))

    def build(self):
        free = free_gb(ROOT)
        if free < WORK_GB and not os.path.isdir(OUT):
            return self.fail("failed_space", WORK_GB, os.path.splitdrive(ROOT)[0])
        install = [INSTALL, OUT, self.path["target"], "--plugin", PLUGIN, "--inputs", CHECK_JSON] + (["--azahar"] if self.output["azahar"] else [])
        self.env = {"LPAC_ROOT": self.path["arcade"]}
        self.queue = [("Ingest", [BUILD_ALL, "ingest"] + self.input_args())]
        if self.path["cards"]:
            self.queue.append(("Cards", [CARDMATCH_RUN, "--work", WORK]))
        self.queue += [("Build", [BUILD_ALL, "--release", "--out", OUT]), ("Install", install)]
        self.log.clear()
        self.record.start(VERSION)
        self.pace = progress.Progress([p for p, _ in self.queue], self.screen.clock)
        self.screen.shown = 0.0
        self.screen.progress(0.0, t("w_other"), None)
        job.stay_awake(True)
        self.play("menu")
        self.go("carry")
        if self.proc is None:
            self.next_phase()

    def next_phase(self):
        self.phase, script = self.queue.pop(0)
        self.buf = self.error = ""
        if self.phase != "Check":
            self.pace.start(self.phase)
            self.log.appendPlainText("== %s" % self.phase.lower())
            self.record.phase(self.phase.lower())
        self.proc = self.run(script, sys.executable if self.phase == "Cards" else None)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.read_output)
        self.proc.finished.connect(self.finished)
        self.proc.start()
        if not self.proc.waitForStarted(20000):
            self.proc = None
            self.queue = []
            return self.fail("failed_start")
        self.job = job.Job(self.proc.processId())

    def run(self, script, program=None, version="3.10"):
        """a QProcess for one of the tools, not started."""
        p = QProcess(self)
        pe = QProcessEnvironment.systemEnvironment()
        pe.insert("PYTHONIOENCODING", "utf-8")
        for k, v in self.env.items():
            pe.insert(k, v)
        p.setProcessEnvironment(pe)
        p.setWorkingDirectory(ROOT)
        command = [program] if program else pythons.command(version)
        p.setProgram(command[0])
        p.setArguments(command[1:] + ["-u", "-X", "utf8", "-X", "faulthandler"] + script)
        return p

    def read_output(self):
        self.buf += bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        *lines, self.buf = self.buf.replace("\r\n", "\n").split("\n")
        for line in lines:
            self.line(line)

    def line(self, text):
        if self.phase == "Check":
            m = progress.INSIDE.match(text)
            if m and self.state.get(self.at, {}).get("state") == "checking":
                self.set_state(self.at, state="checking", part=100 * int(m.group(2)) // max(1, int(m.group(3))))
            return
        self.record.line(text)
        self.pace.line(text)
        self.screen.progress(self.pace.share, t(self.pace.key), self.pace.minutes)
        self.play("menu" if self.pace.share < 0.5 else "school")
        if text.startswith("ERROR"):
            self.error = text
        if text.startswith("KEPT "):
            self.kept = text.split(": ", 1)[1]
        if not text.startswith(".. "):
            self.log.appendPlainText(text)
        if text.startswith(("< tools/vgmstream", "= tools/vgmstream")) and not self.pieces:
            self.paint(["music", MUSIC], "3.7")
        elif text.startswith(("< derive/", "= derive/")) and not self.art.girls and self.painter is None:
            self.paint(["figures", PICTURES], "3.7")

    def finished(self, code, status):
        if self.proc is None:
            return
        self.read_output()
        if self.buf:
            self.line(self.buf)
        self.proc = None
        self.job.close()
        if self.phase == "Check":
            again, self.check_again = self.check_again, False
            self.read_check()
            if self.path["nlpp"] or self.path["every"]:
                self.paint(["icons", self.path["nlpp"], self.path["every"], PICTURES])
            if self.queue:
                self.next_phase()
            elif again:
                self.run_check()
            return
        self.record.end(code, status == QProcess.CrashExit)
        if self.phase == "Cards" and code:
            code = 0
        if code:
            self.queue = []
            job.stay_awake(False)
            gone = self.phase == "Install" and not os.path.isdir(self.path["target"])
            space = "No space left" in self.error or "WinError 112" in self.error or free_gb(ROOT) < 1
            return self.fail("failed_target" if gone else "failed_space" if space else "failed_note",
                             *([WORK_GB, os.path.splitdrive(ROOT)[0]] if space and not gone else []))
        if self.phase == "Build" and self.path["cards"]:
            self.paint(["cards", PICTURES])
        if self.queue:
            return self.next_phase()
        job.stay_awake(False)
        self.play("clear")
        self.end = {"kind": "done", "note": t("done_azahar" if self.output["azahar"] else "done_note" if is_drive_root(self.path["target"]) else "done_folder"),
                    "info": t("kept_info", self.kept) if self.kept else "", "cards": bool(self.path["cards"])}
        self.go("done")

    def stop(self):
        proc, self.proc, self.queue = self.proc, None, []
        if proc is not None and self.phase != "Check":
            self.record.write("== stopped in the window")
        self.play(None)
        job.stay_awake(False)
        if proc is not None:
            if not self.job.end():
                proc.kill()
            proc.waitForFinished(5000)

    def paint(self, args, version="3.10"):
        """art.py with args, one after the other."""
        self.to_paint.append((args, version))
        self.painted() if self.painter is None else None

    def painted(self):
        self.painter = None
        self.load_pictures()
        self.load_music()
        if self.to_paint:
            args, version = self.to_paint.pop(0)
            self.painter = self.run([ART] + args, version=version)
            self.painter.finished.connect(self.painted)
            self.painter.start()

    def load_music(self):
        if not self.pieces:
            pieces = {n: music.load(MUSIC, n) for n in art.MUSIC}
            self.pieces = pieces if all(pieces.values()) else {}

    def play(self, name):
        self.player.play(self.pieces.get(name))
        self.screen.sound = not self.player.quiet if name and self.pieces else None

    def load_pictures(self):
        name = lambda n: os.path.join(PICTURES, n + ".png")
        for n in ("nlpp", "every"):
            if self.path[n]:
                self.art.icon(n, name(n))
        girls = [(QPixmap(name("stand_" + g)), QPixmap(name("glad_" + g))) for g in art.GIRLS]
        self.art.girls = [] if any(q.isNull() for pair in girls for q in pair) else girls
        self.art.items = [q for q in (QPixmap(name("item_%d" % k)) for k in range(len(art.ITEMS))) if not q.isNull()]
        found, sheet = read_json(os.path.join(PICTURES, "cards.json"), []), QPixmap(name("cards"))
        (w, h), columns = art.CARD, art.CARD_COLUMNS
        large = [sheet.copy(i % columns * w, i // columns * h, w, h) if have else None for i, (_girl, have) in enumerate(found)]
        self.art.cards = [(girl, q and q.scaled(w // 2, h // 2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation), q) for (girl, _have), q in zip(found, large)]

    def closeEvent(self, ev):
        if self.proc is not None and self.phase != "Check" and self.at != "question":
            ev.ignore()
            return self.go("question")
        self.stop()
        self.record.close()
        self.player.close()
        self.log.close()
        ev.accept()


def sd_cards():
    """the removable drives with a 3DS's folder at their root: a hard disk may hold a copy of a card."""
    if os.name != "nt":
        return []
    import ctypes
    k = ctypes.windll.kernel32
    own = os.path.splitdrive(os.environ.get("SystemRoot", "C:"))[0].upper()
    drives = [chr(65 + i) + ":" for i in range(26) if k.GetLogicalDrives() >> i & 1]
    return [d + os.sep for d in drives if d != own and k.GetDriveTypeW(d + os.sep) == 2 and os.path.isdir(os.path.join(d + os.sep, "Nintendo 3DS"))]


def folder_problem(folder):
    """why the build would fail in this folder (a word of texts.py), '' when it is good."""
    if not folder.isascii():
        return "folder_letters"
    if len(folder) > ROOT_MAX:
        return "folder_long"
    try:
        os.makedirs(os.path.join(folder, "work"), exist_ok=True)
        tempfile.TemporaryFile(dir=os.path.join(folder, "work")).close()
    except OSError:
        return "folder_locked"
    return ""


def main(argv, window=Builder):
    app = QApplication([sys.argv[0]] + argv)
    screen.load_fonts(os.path.join(pythons.UI, "fonts"))
    app.setWindowIcon(QIcon(screen.heart_picture(64)))
    system = {QLocale.Japanese: "ja", QLocale.Chinese: "zh"}.get(QLocale.system().language(), "en")
    texts.set_language(read_json(OUTPUT_JSON, {}).get("language") or system)
    w = window()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
