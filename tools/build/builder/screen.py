# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The builder's window as a console's own tools ask."""
import math
import os
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QWidget

from texts import LANG, LANGUAGES, t

W, H = 760, 570
INK, SOFT, PALE, NAVY, BLUE, RED = "#3c3c3c", "#858a91", "#b9bcc1", "#003f98", "#0090e0", "#d8364e"
HEART = ("0110110", "1111111", "1111111", "1111111", "0111110", "0011100", "0001000")
FAMILIES = {}
GIRLS = ("#1f9ad6", "#4db24a", "#ea4f78")
LOOK = ("info:", "card:")
SLIDE = 0.28


def load_fonts(folder):
    """the free faces nearest to the console's own: Glow Sans SC for Chinese, M PLUS 1p for Japanese and English."""
    for face, name in (("zh", "GlowSansSC-Normal-%s.otf"), ("", "MPLUS1p-%s.ttf")):
        for style, weight in (("Medium", 500), ("Bold", 700)):
            path = os.path.join(folder, name % style)
            if os.path.isfile(path):
                FAMILIES[face, weight] = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(path))[-1:]


def font(px, weight=500):
    f = QFont()
    face = "zh" if LANGUAGES[LANG["now"]][0] == "zh" else ""
    f.setFamilies(FAMILIES.get((face, weight), []) + ["Microsoft YaHei UI", "Yu Gothic UI"][::1 if face else -1] + ["Segoe UI"])
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(weight))
    return f


def write(p, rect, text, px, colour=INK, weight=500, align=Qt.AlignCenter):
    """the text in its rect, one size smaller until it fits."""
    r = QRectF(*rect)
    while px > 10:
        m = QFontMetricsF(font(px, weight))
        rows = text.split("\n")
        if max(m.horizontalAdvance(x) for x in rows) <= r.width() and m.lineSpacing() * len(rows) <= r.height() + 4:
            break
        px -= 1
    p.setFont(font(px, weight))
    p.setPen(QColor(colour))
    p.drawText(r, align, text)


def rounded(x, y, w, h, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def heart_picture(size, colour="#f0788c"):
    """the dotted heart alone, for the title bar."""
    q = QPixmap(size, size)
    q.fill(Qt.transparent)
    p, step = QPainter(q), size / 7.0
    for r, row in enumerate(HEART):
        for c, v in enumerate(row):
            if v == "1":
                p.fillRect(QRectF(c * step, r * step, step * 0.86, step * 0.86), QColor(colour))
    p.end()
    return q


def ease(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


class Art:
    """pictures out of the player's own files, as far as they are there."""

    def __init__(self):
        self.icons = {}
        self.girls = []
        self.items = []
        self.cards = []

    def icon(self, name, path):
        q = QPixmap(path)
        if not q.isNull():
            self.icons[name] = q


class Screen(QWidget):
    pressed = Signal(str)

    def __init__(self, logo, art, version="1.0", parent=None):
        super().__init__(parent)
        self.logo, self.art, self.version = QPixmap(logo), art, version
        self.page, self.old, self.since, self.way = {"kind": "title"}, None, 0.0, 1
        self.share, self.shown, self.now, self.minutes = 0.0, 0.0, "", None
        self.sound = None
        self.over = self.down = None
        self.hits, self.told = [], None
        self.clock = time.monotonic
        self.setMouseTracking(True)
        self.setMinimumSize(W, H)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

    def show_page(self, page, way=1):
        self.old, self.page, self.since, self.way = self.page, page, self.clock(), way
        self.update()

    def change(self, **state):
        """the page's own state, without a slide."""
        self.page = dict(self.page, **state)
        self.update()

    def progress(self, share, now, minutes):
        self.share, self.now, self.minutes = share, now, minutes

    def scale(self):
        k = min(self.width() / W, self.height() / H)
        return k, (self.width() - W * k) / 2, (self.height() - H * k) / 2

    def at(self, pos):
        k, x, y = self.scale()
        q = QPointF((pos.x() - x) / k, (pos.y() - y) / k)
        return next((name for r, name in self.hits if r.contains(q)), None)

    def mouseMoveEvent(self, e):
        self.over = self.at(e.position())
        self.setCursor(Qt.PointingHandCursor if self.over and not self.over.startswith(LOOK) else Qt.ArrowCursor)

    def mousePressEvent(self, e):
        self.down = self.at(e.position())

    def mouseReleaseEvent(self, e):
        name, self.down = self.down, None
        if name and name == self.at(e.position()) and not name.startswith(LOOK):
            self.pressed.emit(name)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        k, x, y = self.scale()
        self.backdrop(p, k, x, y)
        p.translate(x, y)
        p.scale(k, k)
        moved = (self.clock() - self.since) / SLIDE if self.old else 1.0
        self.hits, self.told = [], None
        if moved < 1.0:
            for page, at in ((self.old, -self.way * ease(moved)), (self.page, self.way * (1 - ease(moved)))):
                p.save()
                p.setOpacity(1 - 0.85 * abs(at))
                p.translate(at * 150, 0)
                self.draw(p, page)
                p.restore()
            self.hits = []
        else:
            self.old = None
            self.draw(p, self.page)
            if self.told:
                self.balloon(p, *self.told)

    def backdrop(self, p, k, x, y):
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#ffffff"))
        p.setPen(Qt.NoPen)
        pitch, drift = 8 * k, self.clock() * 0.10
        rows, cols = int(h / pitch) + 1, int(w / pitch) + 1
        for j in range(cols):
            c = h - (112 - 20 * math.sin(j / 95.0 * 5.65 + 2.6 + drift)) * k
            for i in range(int(c / pitch) + 1, rows):
                yy = i * pitch
                g = min(1.0, (yy - c) / (90 * k))
                q = QColor("#00c4ff" if yy < c + 28 * k else "#0096eb")
                q.setAlphaF(0.20 + 0.38 * g)
                p.fillRect(QRectF(j * pitch, yy, 5 * k, 5 * k), q)

    def panel(self, p, x, y, w, h, buttons):
        """the system's dialog."""
        p.setPen(Qt.NoPen)
        for s in range(7, 0, -1):
            p.setBrush(QColor(0, 30, 70, 9))
            p.drawPath(rounded(x - s, y - s + 4, w + 2 * s, h + 2 * s, 16 + s))
        body = rounded(x, y, w, h, 16)
        p.setBrush(QColor("#fbfbfb"))
        p.drawPath(body)
        p.save()
        p.setClipPath(body, Qt.IntersectClip)
        line = y + 2
        while line < y + h - 56:
            p.fillRect(QRectF(x, line, w, 1), QColor("#eeeeef"))
            line += 4
        top = y + h - 56
        for i, (name, text, live) in enumerate(buttons):
            bw = w / len(buttons)
            r = QRectF(x + i * bw, top, bw, 56)
            on = live and name == self.over
            g = QLinearGradient(0, r.top(), 0, r.bottom())
            for at, a, b in ((0, "#fdfdfd", "#f1f8fd"), (0.5, "#ececee", "#d9ecf8"), (1, "#d9dadd", "#bcdcf0")):
                g.setColorAt(1 - at if live and name == self.down else at, QColor(b if on else a))
            p.fillRect(r, g)
            write(p, (r.x() + 6, r.y(), bw - 12, 54), text, 20, INK if live else PALE, 700 if live and i == len(buttons) - 1 else 500)
            if i:
                p.fillRect(QRectF(r.x(), top, 1.4, 56), QColor("#c2c4c8"))
            if live:
                self.hits.append((r, name))
        p.fillRect(QRectF(x, top, w, 1.4), QColor("#c2c4c8"))
        p.restore()
        p.setPen(QPen(QColor("#d4d6da"), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(body)

    def button(self, p, x, y, w, h, name, text, chosen=False):
        on = name == self.over
        p.setPen(QPen(QColor(BLUE if on or chosen else "#b4b8be"), 2 if chosen else 1.3))
        g = QLinearGradient(0, y, 0, y + h)
        a, b = ("#f3f9fd", "#cfe6f5") if on or chosen else ("#ffffff", "#e3e5e8")
        g.setColorAt(0, QColor(b if name == self.down else a))
        g.setColorAt(1, QColor(a if name == self.down else b))
        p.setBrush(g)
        p.drawPath(rounded(x, y, w, h, 7))
        write(p, (x + 6, y - 1, w - 12, h), text, 17)
        self.hits.append((QRectF(x, y, w, h), name))

    def ask(self, p, rect, text, px, info=""):
        write(p, rect, text, px)
        if not info:
            return
        m, rows = QFontMetricsF(p.font()), text.split("\n")
        cx = rect[0] + rect[2] / 2 + m.horizontalAdvance(rows[-1]) / 2 + 17
        cy = rect[1] + rect[3] / 2 + (len(rows) - 1) * m.lineSpacing() / 2 + 1
        on = self.over == "info:" + info
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#7d838b" if on else "#b4b9c0"))
        p.drawEllipse(QPointF(cx, cy), 8.5, 8.5)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(cx, cy - 4.1), 1.35, 1.35)
        p.drawPath(rounded(cx - 1.15, cy - 1.6, 2.3, 6.6, 1.0))
        self.hits.append((QRectF(cx - 13, cy - 13, 26, 26), "info:" + info))
        if on:
            self.told = (cx, cy + 12, rect[0] - 12, rect[0] + rect[2] + 12, info)

    def balloon(self, p, cx, top, left, right, text):
        m, rows = QFontMetricsF(font(15)), text.split("\n")
        w, h = max(m.horizontalAdvance(r) for r in rows) + 32, m.lineSpacing() * len(rows) + 18
        x, y = max(left, min(right - w, cx - w / 2)), top + 8
        tip = QPainterPath(QPointF(cx - 7, y + 1))
        tip.lineTo(cx, y - 7)
        tip.lineTo(cx + 7, y + 1)
        tip.closeSubpath()
        path = rounded(x, y, w, h, 8).united(tip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 20, 50, 40))
        p.drawPath(path.translated(0, 2.5))
        p.setBrush(QColor("#4a4e54"))
        p.drawPath(path)
        write(p, (x, y, w, h), text, 15, "#ffffff")

    def speaker(self, p, cx, cy):
        c = QColor(INK if self.over == "sound" else SOFT)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(cx + x, cy + y) for x, y in ((-11, -4), (-6, -4), (1, -10), (1, 10), (-6, 4), (-11, 4))]))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, 2, Qt.SolidLine, Qt.RoundCap))
        if self.sound:
            for r in (5, 10):
                p.drawArc(QRectF(cx + 2 - r, cy - r, 2 * r, 2 * r), -48 * 16, 96 * 16)
        else:
            p.drawLine(QPointF(cx + 5, cy - 4), QPointF(cx + 13, cy + 4))
            p.drawLine(QPointF(cx + 13, cy - 4), QPointF(cx + 5, cy + 4))
        self.hits.append((QRectF(cx - 18, cy - 18, 38, 36), "sound"))

    def heart(self, p, cx, cy, pitch, colour):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        for r, row in enumerate(HEART):
            for c, v in enumerate(row):
                if v == "1":
                    p.drawRect(QRectF(cx + (c - 3.5) * pitch, cy + (r - 3.4) * pitch, pitch * 0.8, pitch * 0.8))

    def tile(self, p, name, cx, cy, s, waiting=False):
        """a software icon as the console's menu shows it."""
        x, y = cx - s / 2, cy - s / 2
        q = self.art.icons.get(name)
        if name in ("sd", "azahar"):
            return self.place(p, name, cx, cy, s)
        p.setPen(QPen(QColor("#c4c8ce"), 2, Qt.DashLine) if waiting else QPen(QColor("#c9ccd1"), 1.2))
        p.setBrush(QColor("#ffffff"))
        p.drawPath(rounded(x, y, s, s, s * 0.14))
        if waiting:
            write(p, (x, y - 2, s, s), "?", int(s * 0.5), "#c4c8ce")
        elif q:
            e = s * 0.045
            p.save()
            p.setClipPath(rounded(x + e, y + e, s - 2 * e, s - 2 * e, s * 0.10), Qt.IntersectClip)
            m = min(q.width(), q.height())
            p.drawPixmap(QRectF(x + e, y + e, s - 2 * e, s - 2 * e), q, QRectF((q.width() - m) / 2, 0, m, m))
            p.restore()
        else:
            self.heart(p, cx, cy, s * 0.085, {"arcade": "#5cbb8c", "cards": "#f0788c"}.get(name, "#6ca4e0"))
        return None

    def place(self, p, name, cx, cy, s):
        p.setPen(QPen(QColor("#6b7178"), s * 0.03, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(QColor("#ffffff"))
        if name == "sd":
            w, h = s * 0.68, s * 0.92
            x, y = cx - w / 2, cy - h / 2
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x + w * 0.68, y), QPointF(x + w, y + h * 0.22), QPointF(x + w, y + h), QPointF(x, y + h)]))
            for i in range(5):
                a = x + w * (0.14 + 0.135 * i)
                p.drawLine(QPointF(a, y + h * 0.09), QPointF(a, y + h * 0.24))
            write(p, (x, y + h * 0.42, w, h * 0.4), "SD", int(s * 0.22), "#6b7178", 700)
        else:
            w, h = s * 0.96, s * 0.66
            x, y = cx - w / 2, cy - s * 0.42
            p.drawPath(rounded(x, y, w, h, s * 0.05))
            p.drawLine(QPointF(cx, y + h), QPointF(cx, y + h + s * 0.12))
            p.drawLine(QPointF(cx - s * 0.2, y + h + s * 0.13), QPointF(cx + s * 0.2, y + h + s * 0.13))
            write(p, (x, y, w, h), "Azahar", int(s * 0.18), "#6b7178", 700)

    def draw_logo(self, p, x, y, h):
        p.drawPixmap(QRectF(x, y, h * self.logo.width() / self.logo.height(), h), self.logo, QRectF(self.logo.rect()))

    def draw(self, p, page):
        kind = page["kind"]
        if kind not in ("title", "found"):
            self.draw_logo(p, 22, 10, 92)
        getattr(self, "draw_" + kind)(p, page)
        if self.sound is not None and kind in ("carry", "done", "question"):
            self.speaker(p, W - 42, 40)

    def draw_title(self, p, page):
        h = 208.0
        self.draw_logo(p, (W - h * self.logo.width() / self.logo.height()) / 2, 46, h)
        if "start" not in page:
            write(p, (110, 268, 540, 62), t("intro"), 19)
        self.button(p, W / 2 - 120, 346 if "start" not in page else 312, 240, 52, "start", page.get("start") or t("start"))
        for i, (code, name) in enumerate(LANGUAGES):
            self.button(p, W / 2 - 186 + i * 126, 418, 120, 32, "lang:" + code, name, i == LANG["now"])
        write(p, (W - 96, 12, 80, 20), "Ver. " + self.version, 13, SOFT, 500, Qt.AlignRight | Qt.AlignVCenter)

    def draw_ask(self, p, page):
        """one thing to select."""
        x, y, w, h = 110, 118, 540, 370
        name, state = page["name"], page.get("state", "empty")
        live = state == "good" or (page.get("optional") and state == "empty")
        self.panel(p, x, y, w, h, [("back", t("back"), True), ("next", t("skip") if page.get("optional") and state == "empty" else t("next"), live)])
        if page["step"]:
            write(p, (x + w - 100, y + 10, 84, 22), "%d / 5" % page["step"], 14, SOFT, 500, Qt.AlignRight | Qt.AlignVCenter)
        cx = x + w / 2
        if name == "target":
            for i, place in enumerate(("sd", "azahar")):
                a, chosen = cx - 176 + i * 186, page.get("choice", 0) == i
                self.button(p, a, y + 32, 166, 112, "target:%d" % i, "", chosen)
                self.place(p, place, a + 83, y + 88, 84)
        else:
            self.tile(p, name, cx, y + 84, 88, state != "good")
        mid = y + (193 if name == "target" else 185)
        if state in ("empty", "checking"):
            hint = "" if state == "checking" or name == "target" else t("hint_" + name)
            self.ask(p, (x + 24, mid - 30, w - 48, 60), t("checking", page.get("part", 0)) if state == "checking" else t("ask_" + name), 20, hint)
        elif state == "good":
            write(p, (x + 24, mid - 30, w - 48, 60), page.get("title", ""), 22, INK, 700)
        else:
            note = page.get("note", "")
            nh = 25 * (note.count("\n") + 1)
            top = mid - (32 + nh) / 2
            write(p, (x + 24, top, w - 48, 28), page.get("title", ""), 22, INK, 700)
            write(p, (x + 24, top + 32, w - 48, nh), note, 17, RED)
        if state != "checking":
            self.button(p, cx - 90, y + 242, 180, 40, "select", t("change") if state in ("good", "bad") else t("select"))

    def draw_confirm(self, p, page):
        x, y, w, h = 110, 118, 540, 370
        self.panel(p, x, y, w, h, [("no", t("no"), True), ("yes", t("yes"), True)])
        names = page["names"]
        if not names:
            self.place(p, page["place"], x + w / 2, y + 96, 92)
            return self.ask(p, (x + 24, y + 172, w - 48, 66), page["text"], 21)
        step = 80.0
        a = x + w / 2 - (len(names) * step + 24 + 70) / 2 + step / 2
        for i, n in enumerate(names):
            self.tile(p, n, a + i * step, y + 86, 68)
        ax = a + (len(names) - 1) * step + 50
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#4db0ea"))
        for i in range(4):
            for j in range(-3 + i, 4 - i):
                p.drawRect(QRectF(ax + i * 5, y + 84 + j * 5, 4, 4))
        self.place(p, page["place"], ax + (66 if page["place"] == "azahar" else 58), y + 86, 74)
        self.ask(p, (x + 24, y + 172, w - 48, 66), t("confirm", page["to"]), 21, t("confirm_note"))

    def draw_notice(self, p, page):
        x, y, w, h = 150, 178, 460, 226
        self.panel(p, x, y, w, h, [("ok", t("ok"), True)])
        self.ask(p, (x + 24, y + 54, w - 48, 62), page["text"], 19, page["info"])

    def draw_question(self, p, page):
        x, y, w, h = 150, 178, 460, 226
        self.panel(p, x, y, w, h, [("no", t("no"), True), ("yes", t("yes"), True)])
        self.ask(p, (x + 24, y + 54, w - 48, 62), t("ask_stop"), 20, t("ask_stop_note"))

    def draw_done(self, p, page):
        x, y, w, h = 110, 118, 540, 370
        bad = page.get("failed")
        cards = self.art.cards if page.get("cards") else []
        found = [("found", "%s  %d / %d" % (t("cards"), sum(c[1] is not None for c in cards), len(cards)), True)] if cards else []
        self.panel(p, x, y, w, h, ([("log", t("log"), True)] if page.get("log", True) else []) + [("retry", t("retry"), True)] if bad else found + [("ok", t("ok"), True)])
        if not bad:
            now = self.clock()
            for i, (_stand, glad) in enumerate(self.art.girls):
                jump = abs(math.sin(now * 5.2 + i * 0.9)) * 12
                gh = 144.0
                gw = gh * glad.width() / glad.height()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 26))
                p.drawEllipse(QPointF(x + w / 2 + (i - 1) * 108, y + 182), 30 - jump * 0.6, 5)
                p.drawPixmap(QRectF(x + w / 2 + (i - 1) * 108 - gw / 2, y + 182 - gh - jump, gw, gh), glad, QRectF(glad.rect()))
            if not self.art.girls:
                self.heart(p, x + w / 2, y + 104, 15, "#f0788c")
        else:
            self.heart(p, x + w / 2, y + 104, 15, "#c4c8ce")
        write(p, (x + 24, y + 196, w - 48, 34), page.get("title") or t("failed" if bad else "done"), 22, INK, 700)
        self.ask(p, (x + 24, y + 236, w - 48, 56), page["note"], 17, page.get("info", ""))

    def draw_found(self, p, _page):
        """the gacha's cards girl by girl: the player's own picture, an empty place for a card without one."""
        x, y, w, h = 24, 22, W - 48, H - 40
        cw, ch, gap, columns = 33.0, 41.25, 3.0, 19
        left, right = x + (w - columns * (cw + gap) + gap) / 2, Qt.AlignRight | Qt.AlignVCenter
        self.panel(p, x, y, w, h, [("back", t("back"), True)])
        count = lambda some: "%d / %d" % (sum(c[1] is not None for c in some), len(some))
        p.fillRect(QRectF(x + 1, y + 18, w - 2, 38), QColor("#4a4e54"))
        write(p, (x + 20, y + 18, 300, 37), t("cards"), 18, "#ffffff", 700, Qt.AlignLeft | Qt.AlignVCenter)
        write(p, (x + w - 320, y + 18, 300, 37), count(self.art.cards), 22, "#ffffff", 700, right)
        shown = None
        for g, colour in enumerate(GIRLS):
            hers, top = [c for c in self.art.cards if c[0] == g], y + 70 + g * 132
            p.fillRect(QRectF(left, top + 3, 5, 15), QColor(colour))
            write(p, (left + 12, top, 200, 21), t("girl_%d" % g), 15, INK, 700, Qt.AlignLeft | Qt.AlignVCenter)
            write(p, (x + w - 240, top, 240 - (left - x), 21), count(hers), 15, SOFT, 500, right)
            for i, (_girl, small, large) in enumerate(hers):
                r = QRectF(left + i % columns * (cw + gap), top + 24 + i // columns * (ch + gap), cw, ch)
                if small is None:
                    self.no_card(p, r)
                    continue
                p.drawPixmap(r, small, QRectF(small.rect()))
                self.hits.append((r, "card:%d:%d" % (g, i)))
                if self.over == self.hits[-1][1]:
                    shown = r, large
        if shown:
            self.large_card(p, *shown, x, y, w)

    def no_card(self, p, r):
        p.setPen(QPen(QColor("#c9ced4"), 1, Qt.DashLine))
        p.setBrush(QColor("#f1f3f5"))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 2, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#d3d8de"))
        for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
            p.drawRect(QRectF(r.center().x() - 2 + dx * 5, r.center().y() - 2 + dy * 5, 4, 4))

    def large_card(self, p, r, picture, x, y, w):
        """the card the mouse is on, over it or under it, inside the dialog x, y, w."""
        bw, bh = 152.0, 190.0
        bx = min(max(r.center().x() - bw / 2, x + 14), x + w - bw - 14)
        by = r.top() - bh - 12 if r.top() - bh - 12 > y + 8 else r.bottom() + 12
        p.setPen(QPen(QColor(BLUE), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r.adjusted(-1, -1, 1, 1))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 30, 70, 14))
        for s in range(6, 0, -1):
            p.drawPath(rounded(bx - 5 - s, by - 2 - s, bw + 10 + 2 * s, bh + 10 + 2 * s, 6 + s))
        p.setBrush(QColor("#ffffff"))
        p.drawPath(rounded(bx - 5, by - 5, bw + 10, bh + 10, 6))
        p.drawPixmap(QRectF(bx, by, bw, bh), picture, QRectF(picture.rect()))

    def draw_carry(self, p, _page):
        x, y, w, h = 40, 118, 680, 392
        self.panel(p, x, y, w, h, [("log", t("log"), True), ("stop", t("stop"), True)])
        p.fillRect(QRectF(x + 1, y + 26, w - 2, 36), QColor("#4a4e54"))
        write(p, (x + 16, y + 25, w - 32, 36), self.now, 17, "#ffffff")
        self.shown += (self.share - self.shown) * 0.12
        base, n = y + 258.0, 76
        p.setPen(Qt.NoPen)
        for i in range(n):
            p.setBrush(QColor("#4db0ea" if i / n < self.shown else "#d5e6f2"))
            p.drawRect(QRectF(x + 36 + i * 8, base + 8, 5, 5))
        self.tile(p, "nlpp", x + 62, base - 34, 58)
        self.tile(p, "every", x + 126, base - 34, 58)
        end = x + w - 66
        self.place(p, "sd", end, base - 44, 88)
        self.walk(p, x + 176, end - 70, base, x + 126, end)
        if self.minutes:
            write(p, (x + 36, base + 26, 380, 30), t("left", self.minutes), 16, SOFT, 500, Qt.AlignLeft | Qt.AlignVCenter)
        write(p, (x + w - 200, base + 18, 162, 50), "%d%%" % int(self.shown * 100 + 0.5), 38, NAVY, 700, Qt.AlignRight | Qt.AlignVCenter)

    def walk(self, p, a, b, base, box, card):
        """three of them, one after the other: take a thing, carry it over, put it in, come back."""
        now = self.clock()
        go, give, back, take = 5.4, 0.75, 4.2, 0.65
        cycle = go + give + back + take
        order = []
        for i in range(3):
            s = (now + i * cycle / 3) % cycle
            turn = int((now + i * cycle / 3) / cycle)
            if s < go:
                order.append((1, i, turn, "go", s / go))
            elif s < go + give:
                order.append((1, i, turn, "give", (s - go) / give))
            elif s < go + give + back:
                order.append((0, i, turn, "back", (s - go - give) / back))
            else:
                order.append((0, i, turn, "take", (s - go - give - back) / take))
        for front, i, turn, what, k in sorted(order):
            size = 104.0 if front else 96.0
            foot = base if front else base - 7
            x = {"go": a + (b - a) * k, "give": b, "back": b + (a - b) * k, "take": a}[what]
            step = now * 9.0 + i
            moving = what in ("go", "back")
            hop, tilt = (abs(math.sin(step)) * 4.5, math.sin(step) * 4.0) if moving else (0.0, 0.0)
            if what == "give":
                hop = math.sin(k * math.pi) * 10
            item = self.art.items[(turn * 3 + i) % len(self.art.items)] if self.art.items else None
            girl = self.art.girls[i % len(self.art.girls)] if self.art.girls else None
            if girl:
                q = girl[1] if what == "give" else girl[0]
                gw = size * q.width() / q.height()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 26))
                p.drawEllipse(QPointF(x, foot + 1), 23, 4.5)
                p.save()
                p.translate(x, foot - hop)
                p.rotate(tilt)
                p.scale(-1 if what in ("back", "take") else 1, 1)
                p.drawPixmap(QRectF(-gw / 2, -size, gw, size), q, QRectF(q.rect()))
                p.restore()
            top = foot - size - 27 if girl else foot - 40
            if what == "go":
                self.item(p, item, x + tilt * 0.8, top - hop, 50)
            elif what == "give":
                e = ease(k)
                self.item(p, item, x + (card - x) * e, top + (base - 44 - top) * e * e - math.sin(k * math.pi) * 34, 50 * (1 - 0.75 * e))
            elif what == "take" and k > 0.25:
                e = ease((k - 0.25) / 0.75)
                nxt = self.art.items[((turn + 1) * 3 + i) % len(self.art.items)] if self.art.items else None
                self.item(p, nxt, box + (x - box) * e, base - 40 + (top - base + 40) * e - math.sin(e * math.pi) * 26, 50 * (0.3 + 0.7 * e))

    def item(self, p, q, cx, cy, s):
        p.setPen(QPen(QColor("#c9ccd1"), 1.2))
        p.setBrush(QColor("#ffffff"))
        p.drawPath(rounded(cx - s / 2, cy - s / 2, s, s, s * 0.15))
        if q:
            k = s * 0.84 / max(q.width(), q.height())
            p.drawPixmap(QRectF(cx - q.width() * k / 2, cy - q.height() * k / 2, q.width() * k, q.height() * k), q, QRectF(q.rect()))
        else:
            self.heart(p, cx, cy, s * 0.085, "#f0788c")
