# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The matching window."""
import json
import os
import re
import sys
import threading

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import pythons
pythons.add_ui_packages()
from PySide6.QtCore import QMimeData, QObject, QPoint, QProcess, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLayout,
                               QMainWindow, QProgressBar, QPushButton, QScrollArea, QSplitter, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cardmatch import features as F, fpfile, mapping

ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
RUN = os.path.join(HERE, "run.py")
STYLE = os.path.join(HERE, "style.qss")
GIRL_JP = ("マナカ", "リンコ", "ネネ")
TYPE_JP = ("聞く", "話す", "見る", "ふれあう", "キメる")
STATE_COLOUR = {"matched": "ok", "suggested": "warn", "empty": "dim", "missing": "error"}
SLOT_W, SLOT_H, THUMB_H = 112, 196, 128
PROGRESS = "^\\.\\. (.+?) (\\d+)/(\\d+) (MB|files)$"


def load_style(path):
    """(stylesheet with the palette filled in, {palette name: value})."""
    text = open(path, encoding="utf-8").read()
    pal = dict(re.findall(r"^@([\w-]+)\s*:\s*([^;]+);", text, re.M))
    text = re.sub(r"^@[\w-]+\s*:[^;]+;\s*$", "", text, flags=re.M)
    for k in sorted(pal, key=len, reverse=True):
        text = text.replace("@" + k, pal[k].strip())
    return text, {k: v.strip() for k, v in pal.items()}


def card_titles(work):
    """{mc_id: title} from the player's CardMaster, if it is there."""
    p = os.path.join(work, "master", "json", "CardMaster.json")
    try:
        rows = json.load(open(p, encoding="utf-8"))["card_info_list"]
    except (OSError, ValueError, KeyError):
        return {}
    out = {}
    for r in rows:
        n = r.get("card_name", "")
        out[r["mc_id"]] = n[1:n.index("］")] if n.startswith("［") and "］" in n else n
    return out


class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self.items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, i):
        return self.items[i] if 0 <= i < len(self.items) else None

    def takeAt(self, i):
        return self.items.pop(i) if 0 <= i < len(self.items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._place(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self.items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _place(self, rect, test):
        x, y, line = rect.x(), rect.y(), 0
        sp = self.spacing()
        for it in self.items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + sp, 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + sp
            line = max(line, hint.height())
        return y + line - rect.y()


class Thumbs(QObject):
    ready = Signal(str, QImage)

    def __init__(self):
        super().__init__()
        self.cache, self.queue, self.busy = {}, [], False
        self.lock = threading.Lock()
        self.ffmpeg = F.ffmpeg()

    def get(self, path, t):
        key = "%s|%s" % (path, t)
        if key in self.cache:
            return self.cache[key]
        with self.lock:
            if key not in [k for k, _p, _t in self.queue]:
                self.queue.append((key, path, t))
            if not self.busy:
                self.busy = True
                threading.Thread(target=self._work, daemon=True).start()
        return None

    def stop(self):
        with self.lock:
            self.queue = []

    def _work(self):
        import cv2
        import numpy as np
        while True:
            with self.lock:
                if not self.queue:
                    self.busy = False
                    return
                key, path, t = self.queue.pop(0)
            img = None
            if os.path.splitext(path)[1].lower() in F.IMAGE_EXT or t is None:
                img = F.read_image(path, self.ffmpeg)
            if img is None and self.ffmpeg:
                code, out = F.run([self.ffmpeg, "-v", "error", "-ss", "%.2f" % max(0.0, t or 0.0), "-i", path,
                                   "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], timeout=60)
                if code == 0 and out:
                    img = cv2.imdecode(np.frombuffer(out, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            h, w = img.shape[:2]
            s = min((SLOT_W - 8) / w, THUMB_H / h)
            img = cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            q = QImage(img.data, img.shape[1], img.shape[0], img.strides[0], QImage.Format_RGB888).copy()
            self.cache[key] = q
            try:
                self.ready.emit(key, q)
            except RuntimeError:
                return


class Slot(QFrame):
    def __init__(self, win, card):
        super().__init__()
        self.win, self.card = win, card
        self.setObjectName("slot")
        self.setFixedSize(SLOT_W, SLOT_H)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(1)
        self.pic = QLabel()
        self.pic.setFixedHeight(THUMB_H)
        self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setObjectName("thumb")
        lay.addWidget(self.pic)
        self.line1 = QLabel()
        self.line2 = QLabel()
        self.line2.setObjectName("dimText")
        lay.addWidget(self.line1)
        lay.addWidget(self.line2)
        btns = QHBoxLayout()
        btns.setSpacing(2)
        self.ok = QPushButton("✓")
        self.no = QPushButton("✗")
        for b in (self.ok, self.no):
            b.setObjectName("small")
            b.setFixedHeight(18)
            btns.addWidget(b)
        self.ok.clicked.connect(lambda: win.confirm_art(card.mc_id))
        self.no.clicked.connect(lambda: win.reject_art(card.mc_id))
        lay.addLayout(btns)
        self.key = None

    def update_view(self, state, path, t, title):
        c = self.card
        self.line1.setText('<span style="color:%s">■</span> %d' % (self.win.pal[STATE_COLOUR[state]], c.mc_id))
        self.line2.setText("%s %s %s" % ("★" * c.rarity, TYPE_JP[c.attr - 1] if 1 <= c.attr <= 5 else "",
                                         title or ""))
        self.line2.setToolTip(title or "")
        self.ok.setVisible(state == "suggested")
        self.no.setVisible(state == "suggested")
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)
        self.key = None
        self.pic.clear()
        if path and os.path.exists(path):
            self.key = "%s|%s" % (path, t)
            img = self.win.thumbs.get(path, t)
            if img is not None:
                self.pic.setPixmap(QPixmap.fromImage(img))
            else:
                self.pic.setText("…")
        elif path:
            self.pic.setText("file gone")

    def thumb_ready(self, key, img):
        if key == self.key:
            self.pic.setPixmap(QPixmap.fromImage(img))

    def mousePressEvent(self, ev):
        self.win.select_card(self.card.mc_id)

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.win.manual_art(self.card.mc_id, paths[0])
            ev.acceptProposedAction()


class VoiceRow(QFrame):
    """one voice slot of the card pane."""

    def __init__(self, win, slot):
        super().__init__()
        self.win, self.slot = win, slot
        self.setAcceptDrops(True)
        self.setObjectName("voiceRow")
        g = QGridLayout(self)
        g.setContentsMargins(4, 2, 4, 2)
        g.setHorizontalSpacing(6)
        self.name = QLabel("ボイス%d" % slot)
        self.file = QLabel("")
        self.file.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info = QLabel("")
        self.info.setObjectName("dimText")
        self.play = QPushButton("Play")
        self.ok = QPushButton("✓")
        self.no = QPushButton("✗")
        self.clear = QPushButton("Clear")
        for b in (self.play, self.ok, self.no, self.clear):
            b.setObjectName("small")
        g.addWidget(self.name, 0, 0)
        g.addWidget(self.file, 0, 1, 1, 4)
        g.addWidget(self.info, 1, 1)
        g.addWidget(self.play, 1, 2)
        g.addWidget(self.ok, 1, 3)
        g.addWidget(self.no, 1, 4)
        g.addWidget(self.clear, 1, 5)
        g.setColumnStretch(1, 1)
        self.play.clicked.connect(lambda: win.play_voice(self.slot))
        self.ok.clicked.connect(lambda: win.confirm_voice(self.slot))
        self.no.clicked.connect(lambda: win.reject_voice(self.slot))
        self.clear.clicked.connect(lambda: win.clear_voice(self.slot))

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.win.manual_voice(self.slot, paths[0])
            ev.acceptProposedAction()


class FileList(QTreeWidget):
    def mimeData(self, items):
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(it.data(0, Qt.UserRole)) for it in items])
        return md


class MatchWindow(QMainWindow):
    changed = Signal()

    def __init__(self, pal, work, folders, python=None):
        super().__init__()
        self.pal, self.work, self.folders = pal, work, folders
        self.python = python or sys.executable
        self.setWindowTitle("Card matching")
        self.resize(1180, 820)
        self.fp = fpfile.read()
        if not self.fp.thresholds.ready():
            raise ValueError("no measured thresholds")
        self.voice_dur = {(v.mc_id, v.slot): v.duration_ms for v in self.fp.voices}
        self.slots_of = {}
        for v in self.fp.voices:
            self.slots_of.setdefault(v.mc_id, []).append(v.slot)
        self.titles = card_titles(work)
        self.thumbs = Thumbs()
        self.thumbs.ready.connect(self.thumb_ready)
        self.proc = None
        self.player = None
        self.ffplay = F.ffplay()
        self.current = None
        self.buf = ""

        body = QWidget()
        self.setCentralWidget(body)
        top = QVBoxLayout(body)
        top.setContentsMargins(8, 8, 8, 8)
        top.setSpacing(6)
        bar = QHBoxLayout()
        self.cover = QLabel("")
        self.cover.setObjectName("result")
        bar.addWidget(self.cover)
        self.stage = QLabel("")
        self.stage.setObjectName("stage")
        bar.addWidget(self.stage, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(220)
        bar.addWidget(self.progress)
        self.scan_button = QPushButton("Scan")
        self.scan_button.setObjectName("build")
        self.scan_button.clicked.connect(self.scan)
        bar.addWidget(self.scan_button)
        top.addLayout(bar)

        split = QSplitter(Qt.Horizontal)
        grid_box = QWidget()
        gl = QVBoxLayout(grid_box)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(2)
        self.slots = {}
        for g in range(3):
            head = QLabel(GIRL_JP[g])
            head.setObjectName("paneTitle")
            gl.addWidget(head)
            for r in (2, 3, 4):
                cards = [c for c in self.fp.cards if c.girl == g and c.rarity == r]
                if not cards:
                    continue
                sub = QLabel("★" * r)
                sub.setObjectName("dimText")
                gl.addWidget(sub)
                holder = QWidget()
                flow = FlowLayout(holder, 4)
                for c in cards:
                    s = Slot(self, c)
                    flow.addWidget(s)
                    self.slots[c.mc_id] = s
                gl.addWidget(holder)
        gl.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(grid_box)
        scroll.setObjectName("slots")
        split.addWidget(scroll)

        side = QSplitter(Qt.Vertical)
        fw = QWidget()
        fl = QVBoxLayout(fw)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        t = QLabel("Files")
        t.setObjectName("paneTitle")
        fl.addWidget(t)
        self.files = FileList()
        self.files.setHeaderLabels(["File", "Card", "Conf.", "State"])
        self.files.setRootIsDecorated(False)
        self.files.setAlternatingRowColors(True)
        self.files.setDragEnabled(True)
        self.files.setSelectionMode(QTreeWidget.SingleSelection)
        hdr = self.files.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for k in (1, 2, 3):
            hdr.setSectionResizeMode(k, QHeaderView.ResizeToContents)
        self.files.itemClicked.connect(self.file_clicked)
        fl.addWidget(self.files)
        side.addWidget(fw)

        cw = QWidget()
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(2)
        t = QLabel("Card")
        t.setObjectName("paneTitle")
        cl.addWidget(t)
        self.card_title = QLabel("")
        self.card_title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cl.addWidget(self.card_title)
        art = QHBoxLayout()
        self.art_file = QLabel("")
        self.art_file.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.art_file.setWordWrap(True)
        art.addWidget(self.art_file, 1)
        self.art_clear = QPushButton("Clear")
        self.art_clear.setObjectName("small")
        self.art_clear.clicked.connect(self.clear_art)
        art.addWidget(self.art_clear)
        cl.addLayout(art)
        self.voice_rows = []
        for k in (1, 2, 3):
            row = VoiceRow(self, k)
            cl.addWidget(row)
            self.voice_rows.append(row)
        cl.addStretch(1)
        side.addWidget(cw)
        side.setSizes([480, 300])
        split.addWidget(side)
        split.setSizes([760, 420])
        top.addWidget(split, 1)

        self.load()


    def load(self):
        self.m = mapping.load(self.work)
        try:
            self.matches = json.load(open(os.path.join(self.work, "card_match", "matches.json"), encoding="utf-8"))
        except (OSError, ValueError):
            self.matches = {"files": {}}
        self.refresh()

    def save(self):
        mapping.save(self.work, self.m)
        self.refresh()
        self.changed.emit()

    def suggestions(self, mc_id):
        """[(confidence, path, t, why)] of the files whose best card is mc_id and that are not rejected."""
        out = []
        for path, row in self.matches.get("files", {}).items():
            a = row.get("art")
            if a and a["card"] == mc_id and a["state"] != "none" and \
                    not mapping.is_rejected(self.m, "art", str(mc_id), path):
                out.append((a["confidence"], path, a.get("t"), a.get("why")))
        out.sort(key=lambda x: (x[3] is not None, -x[0], x[1]))
        return out

    def voice_suggestions(self, mc_id, slot):
        key = "%d/%d" % (mc_id, slot)
        out = []
        for path, row in self.matches.get("files", {}).items():
            for v in row.get("voices", []):
                if v["slot"] == key and not mapping.is_rejected(self.m, "voices", key, path):
                    out.append((v["confidence"], path, v))
        out.sort(key=lambda x: (-x[0], x[1]))
        return out

    def art_state(self, mc_id):
        """(state, path, t)."""
        e = self.m["art"].get(str(mc_id))
        if e:
            if not mapping.current(e):
                return "missing", e["path"], e.get("t")
            return "matched", e["path"], e.get("t")
        s = self.suggestions(mc_id)
        if s:
            return "suggested", s[0][1], s[0][2]
        return "empty", None, None

    def refresh(self):
        for mc_id, slot in self.slots.items():
            state, path, t = self.art_state(mc_id)
            slot.update_view(state, path, t, self.titles.get(mc_id))
        art, nc, voc, nv = mapping.coverage(self.m, len(self.fp.cards), len(self.fp.voices))
        self.cover.setText("Card art %d/%d   Voices %d/%d" % (art, nc, voc, nv))
        taken = {os.path.normcase(e["path"]) for e in self.m["art"].values()}
        taken |= {os.path.normcase(e["path"]) for e in self.m["voices"].values()}
        self.files.clear()
        rows = []
        for path, row in self.matches.get("files", {}).items():
            if os.path.normcase(path) in taken or row["kind"] == "bundle":
                continue
            a = row.get("art")
            if row.get("error"):
                state = "unreadable"
            elif not a or a["state"] == "none" or mapping.is_rejected(self.m, "art", str(a["card"]), path):
                state = "unmatched"
            else:
                state = "suggestion" if a["state"] == "suggest" else "alternative"
            shown = a if state in ("suggestion", "alternative") else None
            rows.append((("suggestion", "alternative", "unmatched", "unreadable").index(state),
                         -(shown["confidence"] if shown else 0), os.path.basename(path), path, shown, state))
        for _o, _c, name, path, a, state in sorted(rows):
            if a and a.get("why"):
                state += " (%s)" % a["why"]
            it = QTreeWidgetItem([name, "%d" % a["card"] if a else "", "%.2f" % a["confidence"] if a else "", state])
            it.setToolTip(0, path)
            it.setData(0, Qt.UserRole, path)
            it.setForeground(3, QColor(self.pal["warn" if state.startswith("suggestion") else "dim"]))
            self.files.addTopLevelItem(it)
        if self.current is not None:
            self.select_card(self.current)

    def thumb_ready(self, key, img):
        for s in self.slots.values():
            s.thumb_ready(key, img)


    def confirm_art(self, mc_id):
        s = self.suggestions(mc_id)
        if s:
            conf, path, t, _why = s[0]
            extra = {"t": t} if t is not None else {}
            self.m["art"][str(mc_id)] = mapping.entry(path, "confirmed", conf, **extra)
            self.save()

    def reject_art(self, mc_id):
        s = self.suggestions(mc_id)
        if s:
            mapping.reject(self.m, "art", str(mc_id), s[0][1])
            self.save()

    def clear_art(self):
        if self.current is None:
            return
        e = self.m["art"].pop(str(self.current), None)
        if e:
            mapping.reject(self.m, "art", str(self.current), e["path"])
            self.save()

    def manual_art(self, mc_id, path):
        if not os.path.isfile(path):
            return
        t = None
        row = self.matches.get("files", {}).get(path)
        if row and row.get("art") and row["art"]["card"] == mc_id:
            t = row["art"].get("t")
        for k, e in list(self.m["art"].items()):
            if os.path.normcase(e["path"]) == os.path.normcase(os.path.abspath(path)) and k != str(mc_id):
                del self.m["art"][k]
        extra = {"t": t} if t is not None else {}
        self.m["art"][str(mc_id)] = mapping.entry(path, "manual", 1.0, **extra)
        self.select_card(mc_id)
        self.save()


    def select_card(self, mc_id):
        for k in {self.current, mc_id} - {None}:
            s = self.slots[k]
            s.setProperty("current", k == mc_id)
            s.style().unpolish(s)
            s.style().polish(s)
        self.current = mc_id
        c = self.fp.by_id[mc_id]
        title = self.titles.get(mc_id, "")
        self.card_title.setText("%d  %s  %s %s  %s" % (mc_id, GIRL_JP[c.girl], "★" * c.rarity,
                                                         TYPE_JP[c.attr - 1] if 1 <= c.attr <= 5 else "", title))
        state, path, t = self.art_state(mc_id)
        e = self.m["art"].get(str(mc_id))
        if e:
            self.art_file.setText("%s  %s %.2f%s" % (e["path"], e["source"], e["confidence"],
                                                     "  %.1f s" % e["t"] if e.get("t") is not None else ""))
        elif state == "suggested":
            why = self.suggestions(mc_id)[0][3]
            self.art_file.setText("%s  suggestion%s" % (path, " (%s)" % why if why else ""))
        else:
            self.art_file.setText("no file" if c.kind != "none" else "no file  (no fingerprint: drop a file)")
        self.art_clear.setEnabled(bool(e))
        slots = self.slots_of.get(mc_id, [])
        for row in self.voice_rows:
            row.setVisible(row.slot in slots)
            if row.slot not in slots:
                continue
            key = "%d/%d" % (mc_id, row.slot)
            shipped = self.voice_dur[(mc_id, row.slot)] / 1000.0
            e = self.m["voices"].get(key)
            sugg = self.voice_suggestions(mc_id, row.slot) if not e else []
            if e:
                row.file.setText(os.path.basename(e["path"]))
                row.file.setToolTip(e["path"])
                row.info.setText("%s  %.2f  at %.1f s  %.1f s / %.1f s" % (
                    e["source"], e["confidence"], e["start_ms"] / 1000.0, shipped, e["duration_ms"] / 1000.0))
            elif sugg:
                conf, path, v = sugg[0]
                row.file.setText(os.path.basename(path) + "  (suggestion)")
                row.file.setToolTip(path)
                row.info.setText("%.2f  at %.1f s  %.1f s" % (conf, max(0, v["start_ms"]) / 1000.0, shipped))
            else:
                row.file.setText("no file")
                row.file.setToolTip("")
                row.info.setText("%.1f s" % shipped)
            row.play.setEnabled(bool(self.ffplay) and bool(e or sugg))
            row.ok.setVisible(bool(sugg))
            row.no.setVisible(bool(sugg))
            row.clear.setEnabled(bool(e))

    def file_clicked(self, item):
        path = item.data(0, Qt.UserRole)
        a = self.matches.get("files", {}).get(path, {}).get("art")
        if a and a["state"] != "none":
            self.select_card(a["card"])


    def voice_target(self, slot):
        key = "%d/%d" % (self.current, slot)
        e = self.m["voices"].get(key)
        if e:
            return e["path"], e["start_ms"], e["duration_ms"]
        s = self.voice_suggestions(self.current, slot)
        if s:
            v = s[0][2]
            return s[0][1], max(0, v["start_ms"]), self.voice_dur[(self.current, slot)]
        return None

    def play_voice(self, slot):
        self.stop_voice()
        tgt = self.voice_target(slot)
        if not tgt or not self.ffplay:
            return
        path, start, dur = tgt
        self.player = QProcess(self)
        self.player.start(self.ffplay, ["-nodisp", "-autoexit", "-loglevel", "quiet", "-ss", "%.3f" % (start / 1000.0),
                                        "-t", "%.3f" % (dur / 1000.0), path])

    def stop_voice(self):
        if self.player is not None:
            self.player.kill()
            self.player.waitForFinished(2000)
            self.player = None

    def confirm_voice(self, slot):
        s = self.voice_suggestions(self.current, slot)
        if s:
            conf, path, v = s[0]
            dur = self.voice_dur[(self.current, slot)]
            self.m["voices"]["%d/%d" % (self.current, slot)] = mapping.entry(
                path, "confirmed", conf, start_ms=max(0, v["start_ms"]), duration_ms=dur)
            self.save()

    def reject_voice(self, slot):
        s = self.voice_suggestions(self.current, slot)
        if s:
            mapping.reject(self.m, "voices", "%d/%d" % (self.current, slot), s[0][1])
            self.save()

    def clear_voice(self, slot):
        key = "%d/%d" % (self.current, slot)
        e = self.m["voices"].pop(key, None)
        if e:
            mapping.reject(self.m, "voices", key, e["path"])
            self.save()

    def manual_voice(self, slot, path):
        """a dropped file: the voice is looked for inside it."""
        if self.current is None or not os.path.isfile(path):
            return
        ffmpeg = F.ffmpeg()
        sub = next(v.sub for v in self.fp.voices if v.mc_id == self.current and v.slot == slot)
        dur = self.voice_dur[(self.current, slot)]
        start, conf = 0, 1.0
        try:
            x = F.decode_audio(path, ffmpeg)
        except F.DecodeError:
            x = None
        if x is not None:
            ber, off, _ov = F.best_alignment(F.subfingerprints(x), sub)
            if ber <= self.fp.thresholds.ber_low:
                start = max(0, int(round(off * F.HOP * 1000 / F.SR)))
            dur = min(dur, int(len(x) * 1000 / F.SR) - start) if start else min(dur, int(len(x) * 1000 / F.SR))
        self.m["voices"]["%d/%d" % (self.current, slot)] = mapping.entry(path, "manual", conf, start_ms=start,
                                                                       duration_ms=int(dur))
        self.save()


    def scan(self):
        if self.proc is not None:
            return
        args = ["-X", "utf8", RUN, "--work", self.work]
        for f in self.folders:
            args += ["--cards", f]
        self.proc = QProcess(self)
        env = self.proc.processEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.read_output)
        self.proc.finished.connect(self.scan_done)
        self.scan_button.setEnabled(False)
        self.stage.setText("Scan")
        self.buf = ""
        self.proc.start(self.python, args)

    def read_output(self):
        import re
        self.buf += bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        *lines, self.buf = self.buf.replace("\r\n", "\n").split("\n")
        for line in lines:
            m = re.match(PROGRESS, line)
            if m:
                self.stage.setText("%s  %s/%s" % (m.group(1), m.group(2), m.group(3)))
                self.progress.setValue(int(1000 * int(m.group(2)) / max(1, int(m.group(3)))))
            elif line.startswith(".. "):
                self.stage.setText(line[3:])
            elif line.startswith("ERROR"):
                self.stage.setText(line)

    def scan_done(self, code, _status):
        self.proc = None
        self.scan_button.setEnabled(True)
        self.progress.setValue(0 if code else 1000)
        if code == 0:
            self.stage.setText("")
        self.load()
        self.changed.emit()

    def closeEvent(self, ev):
        self.thumbs.stop()
        self.stop_voice()
        if self.proc is not None:
            self.proc.kill()
            self.proc.waitForFinished(5000)
            self.proc = None
        ev.accept()


def main(argv):
    work = os.path.join(ROOT, "work")
    folders = []
    i = 0
    while i < len(argv):
        if argv[i] == "--work":
            work = argv[i + 1]
        elif argv[i] == "--cards":
            folders.append(argv[i + 1])
        i += 2
    if not folders:
        try:
            folders = json.load(open(os.path.join(work, "ingest", "inputs.json"), encoding="utf-8")).get("cards") or []
        except (OSError, ValueError):
            folders = []
    app = QApplication([sys.argv[0]])
    qss, pal = load_style(STYLE)
    app.setStyleSheet(qss)
    w = MatchWindow(pal, os.path.abspath(work), [os.path.abspath(f) for f in folders])
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
