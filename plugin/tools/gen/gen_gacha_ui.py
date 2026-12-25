# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's gacha and リッチショップ screens baked for the 3DS book grip."""
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import gen_cards_ui as gc
import dev_checks
from gen_cards_ui import S, over, scaled, nine_px, tiled, text_img, text_width, prefab_img, find_rect
import gacha_banner
import layout as lay
from gen_comm_ui import Pak

UI = os.path.join(gc.WORK, "ui")
INC = os.path.join(gc.WORK, "gen", "cmode_ui.inc")
PREVIEW = gc.PREVIEW
BW, BH, TW, TH = 240, 320, 240, 400
HEADER_H = 37
FOOT_Y = 297
INK = (0.24, 0.20, 0.25, 1)
WHITE = (1, 1, 1, 1)
BLUE = (0x32 / 255.0, 0xC1 / 255.0, 0xDB / 255.0, 1)
PINK = (0xEF / 255.0, 0x38 / 255.0, 0x88 / 255.0, 1)
GIRL_JP = gc.GIRL_JP
TYPE_JP = gc.TYPE_JP

COST1, COST10 = 200, 2000
RATE = 50
EXCHANGE_DAY = 100
PRODUCTS = (200, 1000, 2000, 5000)

def u(v):
    return int(round(v * S))


G_TAB = (120 - u(292) // 2, 41, u(292), u(179))
G_DESC = (120 - u(587) // 2, FOOT_Y - u(507) - u(185) // 2, u(587), u(185))
G_PERIOD = (120 - u(560) // 2, FOOT_Y - u(430) - 6, u(560), 12)
G_RES_CY = FOOT_Y - u(379.5)
G_BTN_W, G_BTN_H = u(200), u(95)
G_BTN_Y = FOOT_Y - u(285) - G_BTN_H // 2
G_BTN_X = (120 - u(150) - G_BTN_W // 2, 120 + u(150) - G_BTN_W // 2)
G_DOWN_CY = FOOT_Y - u(159.5)
G_DOWN_DX = u(112.5)
G_CAUTION = (120 - 78, FOOT_Y - u(77.3) - 12, 156, 24)
FOOT_TAB_W = 43
FOOT_TABS = (0, 1, 3, 10)
FOOT_TAB_X = (26 + 214 - ((len(FOOT_TABS) - 1) * FOOT_TAB_W + FOOT_TAB_W - 1)) // 2
DLG_W = 224
CELL = gc.CELL
SHOP_ROW_Y0, SHOP_ROW_H, SHOP_ROW_GAP = 46, u(164), 5
SHOP_ROW_X = 120 - u(690) // 2
DECK_COUNT = lay.Rect(3, 41, 234, 15)
DECK_PANEL = lay.Rect(3, 60, 234, 208)
DECK_BOARD = lay.Rect(DECK_PANEL.x, DECK_PANEL.y, DECK_PANEL.w, FOOT_Y - 2 - DECK_PANEL.y)
RESULT_PANEL = lay.Rect(3, 44, 234, 196)
FOOTER_ICONS = ("icon_footer_card", "icon_footer_gacha", "icon_menu_rich_shop", "icon_menu_item")
TREES = gc.TREES


def tree(name, cache={}):
    if name not in cache:
        cache[name] = lay.Tree(os.path.join(TREES, name))
    return cache[name]


def scaled_rect(r, k, origin=(0, 0)):
    """a rect in units -> px at k, moved to origin (its source kept)."""
    return lay.sourced(lay.Rect(origin[0] + r.x * k, origin[1] + r.y * k, r.w * k, r.h * k), lay.source(r, None))


def header(cv, title):
    hdr = scaled("header_bg_Pixel", u(1279), u(210))
    over(cv, hdr, (cv.shape[1] - hdr.shape[1]) // 2, HEADER_H - hdr.shape[0])
    t = text_img(title, 11, WHITE, bold=True)
    over(cv, t, (cv.shape[1] - t.shape[1]) // 2, (HEADER_H - t.shape[0]) // 2)


def screen(h, title=None):
    cv = np.zeros((h, 240, 4))
    bg = scaled("common_bg", u(1000), u(1334))
    over(cv, bg, (240 - bg.shape[1]) // 2, (h - bg.shape[0]) // 2)
    if title:
        header(cv, title)
    return cv


def panel(cv, x, y, w, h, alpha=1.0):
    """EVERY's list panel (ListBg9slice1024): list_mask + list_tile, list_header, list_footer, list_frame (as the album's)."""
    over(cv, nine_px("list_mask", w, h) * alpha, x, y)
    tile = tiled("list_tile", w - 6, h - 6)
    tm = nine_px("list_mask", w, h)[3:-3, 3:-3, 3:4]
    over(cv, tile * tm * alpha, x + 3, y + 3)
    over(cv, nine_px("list_header", w, 10) * alpha, x, y)
    over(cv, nine_px("list_footer", w, 10) * 0.82 * alpha, x, y + h - 10)
    over(cv, nine_px("list_frame", w, h) * 0.5 * alpha, x, y)


def hcat(parts, gap=0):
    """premultiplied images side by side on one line box."""
    h = max(p.shape[0] for p in parts)
    w = sum(p.shape[1] for p in parts) + gap * (len(parts) - 1)
    out = np.zeros((h, w, 4))
    x = 0
    for p in parts:
        over(out, p, x, (h - p.shape[0]) // 2)
        x += p.shape[1] + gap
    return out


def vcat(parts, gap=1, align=1):
    w = max(p.shape[1] for p in parts)
    h = sum(p.shape[0] for p in parts) + gap * (len(parts) - 1)
    out = np.zeros((h, w, 4))
    y = 0
    for p in parts:
        x = (w - p.shape[1]) // 2 if align == 1 else 0
        over(out, p, x, y)
        y += p.shape[0] + gap
    return out


def rich(segs, px, bold=False):
    """one line of coloured segments [(text, color)]."""
    return hcat([text_img(t, px, c, bold=bold) for t, c in segs if t])


def centered(cv, img, cx, cy):
    over(cv, img, int(round(cx - img.shape[1] / 2.0)), int(round(cy - img.shape[0] / 2.0)))


RICH_PANEL = "37328b7e77371224f804185ba0f09b4c"
RICH_S = 0.36
POPUP9 = "2daf6e2023d3c4f468e19b09e3c10418"
POP_S = 14 / 44.0
BTN_SUB_M = "6bc90f038104f4f459558fca2f5fe7be"


PRESS_MASKED = {"BTN_YES", "BTN_NO", "BTN_CLOSE", "BTN_OK", "BTN_REDO", "BTN_DONE", "BTN_TOSHOP",
                "BTN_EXCHANGE", "DRAW1", "DRAW10", "RATE_BTN", "DETAIL_BTN", "FOOT_PLATE"}


def shadow_button(name, w, h, label=None, px=9, color=WHITE, nine=False):
    """EVERY's buttons: ShadowImage (the face in black, 2.5 units lower) + ButtonImage + Label."""
    img = nine_px(name, w, h) if nine else scaled(name, w, h)
    out = np.zeros((h + 2, w, 4))
    sh = img.copy()
    sh[..., :3] = 0
    over(out, sh * 0.35, 0, 2)
    over(out, img, 0, 0)
    if label:
        t = text_img(label, px, color, bold=True)
        centered(out, t, w / 2.0, h / 2.0)
    return out


def tint(p, rgb):
    q = p.copy()
    q[..., 0] *= rgb[0]
    q[..., 1] *= rgb[1]
    q[..., 2] *= rgb[2]
    return q


class Build:
    def __init__(self):
        self.pak = Pak()
        self.bg = Pak()
        self.ids = {}
        self.bgids = {}
        self.photos = None
        self.consts = {}
        self.decls = lay.Decls()
        self.cards = gc.load_cards()
        self.dealt = sum(c["open"] for c in self.cards)

    def add(self, name, p, fmt=Pak.FMT_RGBA, ox=0, oy=0):
        self.ids[name] = self.pak.add(name, p, ox, oy, fmt)
        if name in PRESS_MASKED:
            self.ids[name + "_M"] = self.pak.add(name + "_M", p, ox, oy, Pak.FMT_A8)
        return p

    def text(self, name, s, px=8, color=WHITE, bold=False, a8=True):
        p = text_img(s, px, color, bold=bold)
        self.add(name, p, Pak.FMT_A8 if a8 else Pak.FMT_RGBA)
        return p

    def font(self, chars, px, bold=False):
        glyphs = []
        lh = int(round(px * 1.3))
        for ch in chars:
            im = text_img(ch, px, WHITE, bold=bold)
            a = np.clip(np.round(im[..., 3] * 255), 0, 255).astype(np.uint8)
            h, w = a.shape
            glyphs.append((ord(ch), 0, 0, w, h, w, a.tobytes()))
        glyphs.append((ord(" "), 0, 0, 0, 0, max(2, px // 3), b""))
        glyphs.sort()
        self.pak.fonts.append(("digits%d" % px, lh, lh, glyphs, None))

    def const(self, k, v):
        self.consts[k] = v

    def dialog_layout(self):
        """GachaConfirmDialog (7e631f..) at POP_S: the title, the buttons (from the window's bottom), the InfoPane (690 x 150 units) and its two rows (icon, label, before > after, or one value), rects relative to the pane."""
        t = tree("tree_7e631f496fbb7bc419cfe8926c2d02c5.txt")
        win = (DLG_W / POP_S, 1000)
        d = self.decls
        d.rect("DLG_TITLE_R", scaled_rect(t.rect("Title", "GachaConfirmDialog", win), POP_S))
        for nm, node in (("DLG_NO_R", "NegativeButtonPos"), ("DLG_YES_R", "PositiveButtonPos")):
            r = scaled_rect(t.rect(node, "GachaConfirmDialog", win), POP_S)
            d.rect(nm, r.moved(0, -win[1] * POP_S))
        c = scaled_rect(t.rect("Contents", "GachaConfirmDialog", win), POP_S)
        d.rect("DLG_MSG_R", lay.Rect(c.x, c.y, c.w, 64 * POP_S))
        pane = "ConfirmElements/RichElements/InfoPane"
        size = (690, 150)
        d.int("DLG_PANE_W", int(round(690 * POP_S)))
        d.int("DLG_PANE_H", int(round(150 * POP_S)))
        for row, g in enumerate(("Gold", "Silver")):
            r = lambda p: scaled_rect(t.rect(pane + "/" + p, pane, size), POP_S)
            d.rect("INFO_ICON_R%d" % row, r("%sRichIcon" % g))
            d.rect("INFO_LABEL_R%d" % row, r("%sLabel" % g))
            d.rect("INFO_BEFORE_R%d" % row, r("%sRichApeealGroup/%sAmountBefor" % (g, g)))
            d.rect("INFO_ARROW_R%d" % row, r("%sRichApeealGroup/%sArrow" % (g, g)))
            d.rect("INFO_AFTER_R%d" % row, r("%sRichApeealGroup/%sAmountAfter" % (g, g)))
            d.rect("INFO_ONE_R%d" % row, r("%sRichNoUseText" % g))

    def dialog_window(self):
        top_h, mid_h, bot_h = 23, 14, 35
        H = top_h + 3 * mid_h + bot_h
        img, _ = prefab_img(POPUP9, pad=0, scale=POP_S, size=(DLG_W / POP_S, H / POP_S))
        assert img.shape[0] == H and img.shape[1] == DLG_W, img.shape
        self.add("DLG_TOP", img[:top_h].copy())
        self.add("DLG_MID", img[top_h:top_h + mid_h].copy())
        self.add("DLG_BOT", img[H - bot_h:].copy())
        self.const("DLG_TOP_H", top_h)
        self.const("DLG_MID_H", mid_h)
        self.const("DLG_BOT_H", bot_h)

    def common(self):
        plate = scaled("btn_footer_noshadow", FOOT_TAB_W - 1, 23)
        self.add("FOOT_PLATE", plate)
        icons = FOOTER_ICONS
        labels = ("アルバム", "ガチャ", "リッチ", gc.ed.loc("LABEL_ItemList_Toggle_Item", "アイテム"))
        face = "ButtonCard/HomeIconButton/ButtonSize/ButtonImagePosition"
        tw, th = FOOT_TAB_W - 1, 23
        home = tree("tree_level5.txt")
        icon_r = home.rect(face + "/Icon", face, (130, 71))
        label_r = home.rect(face + "/Label", face, (130, 71))
        kx, ky = tw / 130.0, th / 71.0
        icon_r = lay.Rect(icon_r.x * kx, icon_r.y * ky, icon_r.w * kx, icon_r.h * ky)
        label_r = lay.Rect(label_r.x * kx, label_r.y * ky, label_r.w * kx, label_r.h * ky)
        for k in range(len(FOOT_TABS)):
            im, _ = gc.sprite(icons[k])
            h = 12
            w = max(1, int(round(im.width * h / float(im.height))))
            if w > 22:
                w, h = 22, max(1, int(round(im.height * 22.0 / im.width)))
            tab = np.zeros((th, tw, 4))
            lay.place(tab, scaled(icons[k], w, h), lay.Rect(icon_r.cx - 11, icon_r.cy - 6, 22, 12), box=(0, 0, w, h))
            lay.place(tab, text_img(labels[k], 8, INK), label_r)
            self.add("FOOT_%d" % k, tab)
        self.add("BACK", scaled("btn_back", 20, int(round(65 * 20 / 60.0))))
        bw, bh = u(200), u(64)
        for nm, sp, lab, col in (("BTN_YES", "btn_primary", "はい", WHITE), ("BTN_NO", "btn_default", "いいえ", INK),
                                 ("BTN_CLOSE", "btn_default", "閉じる", INK), ("BTN_OK", "btn_primary", "OK", WHITE),
                                 ("BTN_REDO", "btn_primary", "もう一度引く", WHITE),
                                 ("BTN_DONE", "btn_default", "これでOK", INK),
                                 ("BTN_TOSHOP", "btn_primary", "はい", WHITE)):
            self.add(nm, shadow_button(sp, bw, bh, lab, 9, col))
        self.const("BTN_W", bw)
        self.const("BTN_H", bh + 2)
        self.add("BTN_EXCHANGE", shadow_button("btn_primary_s_9slice", u(130), u(65), "交換", 9, WHITE, nine=True))
        self.const("XBTN_W", u(130))
        self.const("XBTN_H", u(65))
        self.add("NINE_POPUP", nine_px("pop_up_frame", 24, 24))
        self.add("NINE_POPMASK", nine_px("pop_up_mask", 24, 24))
        self.add("POP_TILE", tiled("pop_up_tile", 14, 14))
        self.add("NINE_HEADER", nine_px("pop_up_header", 24, 24))
        self.dialog_window()
        self.dialog_layout()
        self.add("NINE_INFO", nine_px("syojisuu_bg", 12, 12))
        self.add("NINE_HOSOKU", nine_px("list_hosoku_bg", 10, 10))
        self.add("NINE_CONTENTS", nine_px("list_contents_bg", 12, 12))
        self.add("NINE_FUNC", nine_px("btn_function_s_9slice", 24, 16))
        self.add("I_SILVER", scaled("icon_rich_silver", 10, 10))
        self.add("I_GOLD", scaled("icon_rich_gold", 10, 10))
        self.add("I_RICH", scaled("icon_rich", 17, 10))
        self.add("I_NEW", scaled("icon_new", u(90), u(30)))
        self.add("SEL", nine_px("datecommand_select_frame", CELL + 6, CELL + 6, scale=0.25))
        self.add("LOCK", scaled("card_thum_m_mask", CELL, CELL))
        for a in range(5):
            self.add("TYPE_%d" % a, scaled(gc.TYPE_ICON[a], 14, 14))
        self.const("ARROW_W", gc.ARROW_W)
        self.const("ARROW_H", gc.ARROW_H)
        fh = u(90)
        for nm, n, cost in (("DRAW1", 1, COST1), ("DRAW10", 10, COST10)):
            b = np.zeros((fh + 2, G_BTN_W, 4))
            face = scaled("btn_rich_hosoku_m_9slice", G_BTN_W, fh)
            sh = face.copy()
            sh[..., :3] = 0
            over(b, sh * 0.4, 0, 2)
            over(b, face, 0, 0)
            lab = text_img("%d 枚引く" % n, 10, WHITE, bold=True)
            ls = text_img("%d 枚引く" % n, 10, (0.55, 0.25, 0.0, 1), bold=True)
            centered(b, ls * 0.6, G_BTN_W / 2.0 + 1, fh * 0.27 + 1)
            centered(b, lab, G_BTN_W / 2.0, fh * 0.27)
            pill_cy = fh / 2.0 + u(17)
            ic = scaled("icon_rich", u(51), int(round(u(51) * 32 / 52.0)))
            over(b, ic, u(27), int(round(pill_cy - ic.shape[0] / 2.0)))
            val = text_img(str(cost), 8, WHITE, bold=True)
            over(b, val, G_BTN_W - u(40) - val.shape[1], int(round(pill_cy - val.shape[0] / 2.0)))
            self.add(nm, b)
        badge = nine_px("icon_badge03", u(180), u(34) + 2, scale=(u(34) + 2) / 33.0)
        badge = lay.badge_label(badge, text_img("コスト不足", 8, WHITE, bold=True))
        self.add("SHORT", badge)
        sr = tree("tree_7be2e7843b367a148a5bc9868d3f20ec.txt").rect("ShortageElements", "GachaButton", (200, 95))
        sr = scaled_rect(sr, S)
        self.decls.rect("G_SHORT_R", lay.Rect(sr.cx - badge.shape[1] / 2.0, sr.cy - badge.shape[0] / 2.0,
                                              badge.shape[1], badge.shape[0]), src=lay.source(sr))
        for k, (nm, lab) in enumerate((("RATE_BTN", "提供割合"), ("DETAIL_BTN", "ガチャ詳細"))):
            img, _ = prefab_img(BTN_SUB_M, texts={"Label": lab})
            self.add(nm, img)
            cx = 120 + (k * 2 - 1) * G_DOWN_DX
            self.const_rect("G_RATE" if k == 0 else "G_DETAIL",
                            (int(round(cx - img.shape[1] / 2.0)), int(round(G_DOWN_CY - img.shape[0] / 2.0)),
                             img.shape[1], img.shape[0]))
        T = self.text
        T("T_CONFIRM_TITLE", "ガチャ購入確認", 10, bold=True)
        T("T_SHORT_TITLE", "リッチ不足", 10, bold=True)
        T("T_RATE_TITLE", "ガチャ提供割合", 10, bold=True)
        T("T_DETAIL_TITLE", "ガチャ詳細", 10, bold=True)
        T("T_SHOP_TITLE", "交換確認", 10, bold=True)
        T("T_DONE_TITLE", "交換完了", 10, bold=True)
        T("T_MAX_TITLE", "枚数上限", 10, bold=True)
        T("T_AUTO_TITLE", "デッキ自動編集", 10, bold=True)
        T("T_ERR_TITLE", "お知らせ", 10, bold=True)
        T("T_DAYMAX_TITLE", "交換上限", 10, bold=True)
        T("T_DAYLEFT", "今日の残り", 8, INK)
        T("T_GOLD", "所持金リッチ", 8, INK)
        T("T_SILVER", "所持銀リッチ", 8, INK)
        T("T_NLPP", "所持リッチ", 8, INK)
        T("T_NEED", "必要リッチ", 8, INK)
        T("T_ARROW", "＞", 8, INK)
        T("T_PITY", "★4確定まで あと", 8, INK)
        T("T_MAI", "枚", 8, INK)
        T("T_OWNED", "所持カード", 8, INK)
        T("T_INDECK", "編成中", 8, WHITE, bold=True)
        for nm, segs in (
                ("T_MSG1", [[("200", BLUE), (" リッチを消費して", INK)], [("カードを", INK), ("1", BLUE), ("枚引きますか？", INK)]]),
                ("T_MSG10", [[("2000", BLUE), (" リッチを消費して", INK)], [("カードを", INK), ("10", BLUE), ("枚引きますか？", INK)]]),
                ("T_SHORT_MSG", [[("リッチが足りません。", INK)], [("リッチショップへ行きますか？", INK)]]),
                ("T_MAX_MSG", [[("セットできるカードの最大数を", INK)], [("超えています。", INK)]]),
                ("T_AUTO_MSG", [[("自動でデッキ編集をします。", INK)], [("よろしいですか？", INK)]]),
                ("T_DONE_MSG", [[("リッチの交換が完了しました。", INK)]]),
                ("T_NOFUND_MSG", [[("所持リッチが不足しているため、", INK)], [("交換することができません。", INK)]]),
                ("T_DAYMAX_MSG", [[("1日に交換できるリッチは", INK)], [(str(EXCHANGE_DAY), BLUE), ("リッチまでです。", INK)]]),
                ("T_NOGAME_MSG", [[("リッチを確認できませんでした。", INK)], [("ホームから開いてください。", INK)]])):
            mono = all(c == INK for line in segs for _, c in line)
            self.add(nm, vcat([rich(s, 9) for s in segs], 2), Pak.FMT_A8 if mono else Pak.FMT_RGBA)
        for k, n in enumerate(PRODUCTS):
            self.add("T_SHOP_MSG_%d" % k, vcat([
                rich([("リッチ", INK), ("%d" % (n // RATE), BLUE), ("で", INK)], 9),
                rich([("金リッチ", INK), ("×%d" % n, BLUE), ("を交換しますか？", INK)], 9)], 2))
        rows = [rich([("提供割合(1～9枚目)", INK)], 9, True),
                rich([("★4  3.000%   ★3  12.000%   ★2  85.000%", INK)], 8),
                rich([("提供割合(10枚目)", INK)], 9, True),
                rich([("★4  3.000%   ★3  97.000%", INK)], 8),
                rich([("※1枚引くは1～9枚目と同じ割合です", INK)], 8),
                rich([("※★4が50枚出ないと次の1枚は★4", INK)], 8),
                rich([("※同じレア度では未所持のカードが優先", INK)], 8)]
        self.add("T_RATE_BODY", vcat(rows, 4, align=0), Pak.FMT_A8)
        rows = [rich([("カノジョカードガチャ", INK)], 9, True),
                rich([("期間  常設", INK)], 8),
                rich([("全%d種のカノジョカードが登場します。" % self.dealt, INK)], 8),
                rich([("1枚引く  リッチ %d" % COST1, INK)], 8),
                rich([("10枚引く  リッチ %d（10枚目は★3以上確定）" % COST10, INK)], 8),
                rich([("※同じカードは所持数に加わります", INK)], 8),
                rich([("※銀リッチから先に消費されます", INK)], 8),
                rich([("※金リッチはリッチショップで交換できます", INK)], 8)]
        self.add("T_DETAIL_BODY", vcat(rows, 4, align=0), Pak.FMT_A8)
        self.font("0123456789,/×+-%.", 8)
        self.font("0123456789,/×+-%.", 10, bold=True)

    def addbg(self, name, p):
        self.bgids[name] = self.bg.add(name, p, 0, 0, Pak.FMT_565)
        if dev_checks.on():
            gc.save(p, os.path.join(PREVIEW, "cmode_" + name.lower()))

    def banner(self, w, h, large):
        """the リッチガチャ's picture (gacha_banner.py): large with the pool's name, or its small copy."""
        if self.photos is None:
            by_id = {c["id"]: c for c in self.cards}
            self.photos = gacha_banner.sheet(lambda i: gc.card_image(by_id[i]))
        if large:
            im = gacha_banner.large(self.photos, w, h, *(gc.sprite(n)[0] for n in ("GoldRich_NonBg", "SilverRich_NonBg")))
        else:
            im = gacha_banner.small(self.photos, w, h)
        out = np.ones((h, w, 4))
        out[..., :3] = np.asarray(im, dtype=np.float64) / 255.0
        return out

    def gacha_bg(self):
        cv = screen(BH, "ガチャ")
        x, y, w, h = G_TAB
        over(cv, nine_px("tab_gacha_select_on", w, h), x, y)
        over(cv, self.banner(w - 10, h - 10, False), x + 5, y + 5)
        over(cv, scaled("btn_left", 11, 19) * 0.4, 8, y + h // 2 - 10)
        over(cv, scaled("btn_right", 11, 19) * 0.4, BW - 19, y + h // 2 - 10)
        x, y, w, h = G_DESC
        over(cv, nine_px("list_mask", w - 2, h - 2), x + 1, y + 1)
        tile = tiled("pop_up_tile", w - 8, h - 8) * 0.83
        over(cv, tile * nine_px("list_mask", w - 2, h - 2)[3:-3, 3:-3, 3:4], x + 4, y + 4)
        over(cv, nine_px("list_frame", w, h), x, y)
        lines = ["全%d種のカノジョカードが登場！" % self.dealt,
                 "10枚引くと10枚目は★3以上が確定！",
                 "★4は1枚ごとに3%で登場します。"]
        ty = y + u(23)
        for s in lines:
            t = text_img(s, 8, INK)
            over(cv, t, x + 10, ty)
            ty += t.shape[0] + 2
        x, y, w, h = G_PERIOD
        over(cv, nine_px("frame_jidouhenshu_bg", w, h) * 0.85, x, y)
        over(cv, text_img("期間", 8, WHITE, bold=True), x + 8, y + (h - 10) // 2)
        t = text_img("常設", 8, WHITE)
        over(cv, t, x + w - 6 - t.shape[1], y + (h - 10) // 2)
        img, rects = prefab_img(RICH_PANEL, texts={"GoldRichValueText": "", "SilverRichValueText": ""},
                                scale=RICH_S, group=True)
        rx, ry = 120 - img.shape[1] // 2, int(round(G_RES_CY - img.shape[0] / 2.0))
        over(cv, img, rx, ry)
        pl = find_rect(rects, "AddRichButton/ButtonSize/ButtonImagePosition/Hit")
        for nm, pill, nxt in (("G_GOLD_VAL_R", "GoldRichBackground", "SilverRichIcon"),
                              ("G_SILVER_VAL_R", "SilverRichBackground", "AddRichButtonPosition")):
            p, n = find_rect(rects, pill), find_rect(rects, nxt)
            self.decls.rect(nm, lay.Rect(rx + p[2], ry + p[1], n[0] - p[2], p[3] - p[1]),
                            src=(lay.SRC_EVERY, "RichPanel: between %s and %s" % (pill, nxt)))
        self.const_rect("G_PLUS", (rx + int(pl[0]), ry + int(pl[1]), int(round(pl[2] - pl[0])),
                                   int(round(pl[3] - pl[1]))), fixed="the hit box of the + in the baked RichPanel art")
        x, y, w, h = G_CAUTION
        over(cv, nine_px("list_hosoku_bg", w, h), x, y)
        over(cv, scaled("exclamationmark", 15, 15), x + 5, y + (h - 15) // 2)
        cl = text_img("実際に排出されるカードは", 8, WHITE)
        c2 = text_img("「提供割合」からご確認ください", 8, WHITE)
        over(cv, cl, x + 24, y + 1)
        over(cv, c2, x + 24, y + 1 + cl.shape[0])
        self.addbg("GACHA_BOT", cv)
        self.const_rect("G_TAB", G_TAB, fixed="baked into the screen's background")
        self.const("G_BTN_Y", G_BTN_Y)
        self.const("G_BTN_X0", G_BTN_X[0])
        self.const("G_BTN_X1", G_BTN_X[1])
        self.const("G_BTN_W", G_BTN_W)
        self.const("G_BTN_H", G_BTN_H)
        self.const("G_BTN_FH", u(90))

        top = screen(TH, "カノジョカードガチャ")
        bw, bh = 224, 268
        over(top, nine_px("tab_gacha_select_on", bw + 8, bh + 8), 4, 42)
        over(top, self.banner(bw, bh, True), 8, 46)
        info = (8, 322, 224, 70)
        over(top, nine_px("list_contents_bg", info[2], info[3]), info[0], info[1])
        l1 = rich([("1枚引く ", INK), ("200", BLUE), ("  /  10枚引く ", INK), ("2000", BLUE)], 9, True)
        centered(top, l1, 120, info[1] + 12)
        l2 = text_img("10枚目は★3以上確定", 8, INK)
        centered(top, l2, 120, info[1] + 27)
        self.addbg("GACHA_TOP", top)
        self.const("G_TOP_INFO_Y", info[1])

    def const_rect(self, k, r, fixed=None):
        """a rect as four ints K_X, K_Y, K_W, K_H: a sprite drawn there at run time, so the layout override moves it (its size is the art's)."""
        r = lay.note(k, r, why=fixed) if fixed else lay.adjust(k, lay.Rect(*r), resizable=False, emit="ints")
        for n, v in zip(("X", "Y", "W", "H"), r):
            self.const("%s_%s" % (k, n), v)

    def result_bg(self):
        cv = screen(BH, "ガチャ結果")
        panel(cv, *RESULT_PANEL)
        n = text_img("重複したカードは所持数に加わります。", 8, INK)
        nx, ny = lay.place(cv, n, lay.Rect(0, RESULT_PANEL.y1 + 2, BW, n.shape[0]))
        self.addbg("RESULT_BOT", cv)
        bw, bh = u(200), u(64) + 2
        y = lay.between(ny + n.shape[0], FOOT_Y, bh)
        res = tree("tree_level8.txt")
        for nm, node in (("RES_DONE_R", "RetryElements/DecideButton"), ("RES_REDO_R", "RetryElements/RetryButton")):
            cx = 120 + res.nodes[res.find(node)][2][0] * S
            self.decls.rect(nm, lay.Rect(cx - bw / 2.0, y, bw, bh),
                            src=(lay.SRC_EVERY, "tree_level8.txt %s (x; the row's y by a rule)" % node))
        x, y, w, h = RESULT_PANEL
        gw, gh = 5 * CELL + 4 * 4, 2 * CELL + 22
        self.decls.grid("RES_GRID", x + (w - gw) // 2, y + (h - gh) // 2, CELL, CELL, 4, 22, 5, 2)
        self.decls.rect("RES_ONE_R", lay.Rect(x + (w - CELL) // 2, y + (h - CELL) // 2, CELL, CELL))
        top = screen(TH)
        over(top, nine_px("card_syousai_bg", TW - 6, TH - 303 - 3), 3, 303)
        over(top, nine_px("card_syousai_midashi_date", TW - 12, 12), 6, 306)
        over(top, text_img("デートコマンド", 8, WHITE), 10, 306 + 1)
        self.addbg("RESULT_TOP", top)

    def shop_bg(self):
        cv = screen(BH, "リッチショップ")
        panel(cv, 3, 41, 234, 252)
        for k, n in enumerate(PRODUCTS):
            x, y, w, h = SHOP_ROW_X, SHOP_ROW_Y0 + k * (SHOP_ROW_H + SHOP_ROW_GAP), u(690), SHOP_ROW_H
            over(cv, nine_px("list_contents_bg", w, h), x, y)
            ic = scaled("icon_rich_gold", 30, 31)
            centered(cv, ic, x + u(78), y + h / 2.0)
            centered(cv, text_img("×%d" % n, 8, INK, bold=True), x + u(78), y + h / 2.0 + 19)
            over(cv, text_img("金リッチ ×%d" % n, 10, INK, bold=True), x + u(160), y + u(35) - 7)
            over(cv, tiled("horizontal_line_tile", u(519), 1), x + u(158), y + u(58.9))
            over(cv, text_img("ラブプラスのリッチと交換します", 8, INK), x + u(160), y + h - u(100))
            cx, cy = x + u(266), y + h - u(35)
            lab = nine_px("shop_price", 26, 12)
            centered(lab, text_img("価格", 8, WHITE, bold=True), lab.shape[1] / 2.0, 6)
            over(cv, lab, cx - u(108), cy - 6)
            val = hcat([scaled("icon_rich", 17, 10), text_img("%d" % (n // RATE), 9, INK, bold=True)], 2)
            over(cv, val, cx + u(108) - 4 - val.shape[1], cy - val.shape[0] // 2)
        self.addbg("SHOP_BOT", cv)
        self.const("SHOP_ROW_X", SHOP_ROW_X)
        self.const("SHOP_ROW_Y0", SHOP_ROW_Y0)
        self.const("SHOP_ROW_H", SHOP_ROW_H)
        self.const("SHOP_ROW_GAP", SHOP_ROW_GAP)
        self.const("SHOP_ROW_W", u(690))
        self.const("SHOP_BTN_DX", u(690) - u(80.6))
        self.const("SHOP_BTN_DY", SHOP_ROW_H - u(46.5))
        top = screen(TH, "リッチショップ")
        x, y, w, h = 8, 48, 224, 66
        over(top, nine_px("syojisuu_bg", w, h, scale=S * 0.5), x, y)
        for k, (ic, lab) in enumerate((("icon_rich", "所持リッチ(ラブプラス)"), ("icon_rich_silver", "所持銀リッチ"),
                                       ("icon_rich_gold", "所持金リッチ"))):
            row = lay.Rect(x + 8, y + 3 + k * 20, w - 16, 20)
            ii = scaled(ic, 17, 10) if ic == "icon_rich" else scaled(ic, 10, 10)
            il, _ = lay.icon_label(ii, text_img(lab, 8, INK), 4)
            lay.place(top, il, row, halign=0)
            if k < 2:
                over(top, tiled("horizontal_line_tile", w - 16, 1), row.x, row.y1)
            self.decls.rect("SHOP_TOP_VAL_R%d" % k, row)
        lines = ["ラブプラスで貯めたリッチを",
                 "金リッチと交換できます。",
                 "1リッチ → 金リッチ%d" % RATE,
                 "",
                 "ガチャでは銀リッチから先に消費されます。",
                 "銀リッチはポイント1につき10もらえます。"]
        y2 = 128
        over(top, nine_px("list_contents_bg", 224, 112), 8, y2)
        yy = y2 + 8
        for s in lines:
            if s:
                t = text_img(s, 8, INK)
                over(top, t, 18, yy)
            yy += 14
        self.addbg("SHOP_TOP", top)

    def deck_count(self, cv):
        t = tree("tree_level49.txt")
        root = "CardListRoot/CardCountPanel"
        k = DECK_COUNT.w / 690.0
        o = (DECK_COUNT.x, DECK_COUNT.y)
        over(cv, nine_px("frame_deck_number", DECK_COUNT.w, DECK_COUNT.h, scale=k), DECK_COUNT.x, DECK_COUNT.y)
        r = lambda p: scaled_rect(t.rect(root + "/" + p, root, (690, 45)), k, o)
        lay.place(cv, text_img("コマンド数", 8, WHITE), r("TotalCount/TotalCountLabel"), halign=0)
        self.decls.rect("DECK_TOTAL_VAL_R", r("TotalCount/TotalCountValue"), baked=True)
        for a in range(5):
            fr = r("Category%d" % (a + 1))
            fr = lay.Rect(*[int(round(v)) for v in fr])
            over(cv, nine_px("frame_deck_set_number", fr.w, fr.h, scale=k), fr.x, fr.y)
            ic = r("Category%d/Icon" % (a + 1))
            lay.place(cv, scaled(gc.TYPE_ICON_SMALL[a], int(round(ic.w)), int(round(ic.h))), ic,
                      box=(0, 0, int(round(ic.w)), int(round(ic.h))))
            self.decls.rect("DECK_CAT_VAL_R%d" % a, r("Category%d/Value" % (a + 1)), baked=True)

    def anim(self, skip=False):
        import gacha_anim as ga
        L = gc.L()
        fx = Pak()
        fx_ids = {}
        clips = []
        ops_all = {}
        if not skip:
            for r, g, part, name in ga.clip_names():
                fr, clip = ga.frames(L, name)
                if fr is None:
                    print("clip missing:", name)
                    continue
                clips.append((r, g, part, name, fr))
                print("clip %-40s %3d frames" % (name, len(fr)))
        caps = {"Gacha0101_EffGrd01": 64, "Eff_Bg01": 8, "Gacha0101_EffQuote01": 128, "Eff_Cicle01": 128,
                "Eff_Cicle04_org": 48}
        need = {}
        sliced = set()
        for r, g, part, name, fr in clips:
            for ops in fr:
                for o in ops:
                    if o["sprite"].startswith("@"):
                        continue
                    w = o["w"] * S * o["sx"]
                    h = o["h"] * S * o["sy"]
                    if o["itype"] == 1:
                        sliced.add(o["sprite"])
                    pw, ph = need.get(o["sprite"], (1, 1))
                    need[o["sprite"]] = (max(pw, w, o["w"] * S), max(ph, h, o["h"] * S))
        for nm in sorted(need):
            im, _ = gc.sprite(nm)
            w, h = need[nm]
            if nm in sliced:
                fx_ids[nm] = fx.add(nm, nine_px(nm, int(round(w)), int(round(h))), 0, 0, Pak.FMT_RGBA)
                continue
            k = min(1.0, im.width / max(1.0, w), im.height / max(1.0, h))
            w, h = max(1, int(round(w * k))), max(1, int(round(h * k)))
            cap = caps.get(nm, 256)
            if max(w, h) > cap:
                f = cap / float(max(w, h))
                w, h = max(1, int(round(w * f))), max(1, int(round(h * f)))
            fx_ids[nm] = fx.add(nm, scaled(nm, w, h), 0, 0, Pak.FMT_RGBA)
        fx_ids["TAP"] = fx.add("TAP", text_img("TAP SCREEN", 12, WHITE, bold=True,
                                               outline=(0.9, 0.35, 0.55, 1, 1.0)), 0, 0, Pak.FMT_RGBA)
        fx_ids["SKIP"] = fx.add("SKIP", scaled("btn_skip", u(132), u(60)), 0, 0, Pak.FMT_RGBA)
        fx_ids["CARD_BACK"] = fx.add("CARD_BACK", scaled("card_thum_m_default_m", CELL, CELL), 0, 0, Pak.FMT_RGBA)
        fx_ids["CARD_SEL"] = fx.add("CARD_SEL", nine_px("card_select_frame", u(148), u(148)), 0, 0, Pak.FMT_RGBA)
        fx_ids["NEW"] = fx.add("NEW", scaled("icon_new", u(90), u(30)), 0, 0, Pak.FMT_RGBA)
        fx.write(os.path.join(UI, "gfx.pak"))
        self.fx_ids = fx_ids
        q = Pak()
        for g in range(3):
            for n in range(1, 7):
                nm = "Gacha_Quote_%s_%02d" % (ga.GIRLS[g], n)
                im, _ = gc.sprite(nm)
                q.add(nm, scaled(nm, int(round(im.width * 0.5)), int(round(im.height * 0.5))), 0, 0, Pak.FMT_RGBA)
        q.write(os.path.join(UI, "gquote.pak"))
        special = {"@CARD": 250, "@BG": 251, "@QUOTE": 252}
        body = bytearray()
        index = []
        hdr_size = 8 + 16 * len(clips)
        for r, g, part, name, fr in clips:
            ftab = bytearray()
            ops_b = bytearray()
            n = 0
            for ops in fr:
                ftab += struct.pack("<HH", n, len(ops))
                for o in ops:
                    sid = special.get(o["sprite"], fx_ids.get(o["sprite"], 255))
                    flags = (1 if o["add"] else 0) | (2 if "/New_SRT" in o["node"] else 0)
                    if o["sprite"] in ("@CARD", "@BG"):
                        flags |= 8
                    if o["sprite"] == "@QUOTE":
                        flags |= 16
                    px = 120 + o["x"] * S
                    py = 200 - o["y"] * S
                    w = o["w"] * S * o["sx"]
                    h = o["h"] * S * o["sy"]
                    tr = [int(max(0, min(255, round(c * 127.5)))) for c in o["tint"]]
                    ops_b += struct.pack("<BBBB3Bxhhhhhxx", sid, flags, int(round(o["alpha"] * 255)), 0,
                                         tr[0], tr[1], tr[2],
                                         int(round(px * 4)), int(round(py * 4)),
                                         int(max(-32767, min(32767, round(w * 16)))),
                                         int(max(-32767, min(32767, round(h * 16)))),
                                         int(round(-o["rot"] * 64)))
                    n += 1
            while len(ftab) % 4:
                ftab += b"\0"
            off_f = hdr_size + len(body)
            body += ftab
            off_o = hdr_size + len(body)
            body += ops_b
            pidx = {"on": 0, "loop": 1, "off": 2, "start": 3, "exit": 4}[part]
            index.append(struct.pack("<BBBBHHII", r, 255 if g is None else g, pidx, 0, len(fr), 0, off_f, off_o))
        data = struct.pack("<4sHH", b"GANM", 1, len(clips)) + b"".join(index) + bytes(body)
        open(os.path.join(UI, "ganim.bin"), "wb").write(data)
        print("ganim.bin: %d clips, %d bytes; gfx.pak %d sprites" % (len(clips), len(data), len(fx.sprites)))

    def loading(self):
        import zlib
        import every_ui as eu
        ed = gc.ed
        L = gc.L()
        bar = None
        for r in L.load("level23"):
            for p, n in r.walk():
                if p.endswith("OverlayCanvas_LodinBer/base/Image/backBar"):
                    bar = n
        ed.DateScreen.localize(bar)
        parts = []
        for p, n in bar.walk():
            if "/NowLoading_Caption01/" in p and n.image:
                parts.append((p.split("/NowLoading_Caption01/")[1], n))
        keep = {}
        for rel, n in parts:
            keep[id(n)] = dict(n.image)
            n.image["color"] = (0, 0, 0, 0)
        w, h = bar.rt["size"]
        W, H = int(round(w * S)) + 2, int(round(h * S)) + 2 + 10
        bar.rt = dict(bar.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, -5 / S), pivot=(0.5, 0.5))
        r = ed.Renderer(L, S, (W, H), (W / 2.0, 0.0), canvas_h=H / (2.0 * S))
        img = r.render(bar)
        self.add("LD_BAR", img)
        names, xs, ys = [], [], []
        for rel, n in parts:
            x0, y0, x1, y1 = r.node_px[id(n)]
            im = keep[id(n)]
            sw, sh = int(round(x1 - x0)), int(round(y1 - y0))
            if rel.endswith("Icon_img"):
                ic = scaled(im["sprite"], sw, sh)
                for k in range(4):
                    self.add("LD_ICON_%d" % k, np.ascontiguousarray(np.rot90(ic, -k)))
                self.const("LD_ICON_X", int(round(x0)))
                self.const("LD_ICON_Y", int(round(y0)))
                icon_rel = rel.rsplit("/", 1)[0]
                continue
            c = im.get("color", (1, 1, 1, 1))
            sp = scaled(im["sprite"], sw, sh)
            sp = sp * np.array([c[0], c[1], c[2], 1.0]) * c[3]
            names.append(rel)
            self.add("LD_CH_%d" % len(xs), sp)
            xs.append(int(round(x0)))
            ys.append(int(round(y0)))
        fn, o = L.env.resolve("level23", 2, 1)
        ct = o.read_typetree()
        cref = ct["m_AnimationClips"][0]
        f2, co = L.env.resolve(fn, cref["m_FileID"], cref["m_PathID"])
        clip = eu.UIClip(L.env, f2, co.path_id)
        hs = {zlib.crc32(nm.encode()) & 0xffffffff: k for k, nm in enumerate(names)}
        hi = zlib.crc32(icon_rel.encode()) & 0xffffffff
        nf = int(round(clip.length * 30))
        dy, rot = [], []
        for f in range(nf):
            row = [0] * len(names)
            q = 0
            for hh, cls, prop, vals in clip.sample(f / 30.0):
                if hh in hs and prop == "m_AnchoredPosition.y":
                    row[hs[hh]] = -int(round(vals[0] * S))
                if hh == hi and prop == "euler":
                    q = int(round(-vals[2] / 90.0)) % 4
            dy.append(row)
            rot.append(q)
        self.const("LD_FRAMES", nf)
        self.const("LD_CHARS", len(names))
        self.const("LD_W", W)
        self.const("LD_H", H)
        self.load_tables = (xs, ys, dy, rot)

    def run(self, skip_anim=False):
        os.makedirs(UI, exist_ok=True)
        os.makedirs(PREVIEW, exist_ok=True)
        self.common()
        self.loading()
        self.gacha_bg()
        self.result_bg()
        self.shop_bg()
        n = self.pak.write(os.path.join(UI, "cmode.pak"))
        print("cmode.pak: %d sprites, %d bytes" % (len(self.pak.sprites), n))
        n = self.bg.write(os.path.join(UI, "cmode_bg.pak"))
        print("cmode_bg.pak: %d backgrounds, %d bytes" % (len(self.bg.sprites), n))
        base = Pak()
        base.add("BASE_BOT", screen(BH), 0, 0, Pak.FMT_565)
        base.add("BASE_TOP", screen(TH), 0, 0, Pak.FMT_565)
        n = base.write(os.path.join(UI, "cmode_base.pak"))
        print("cmode_base.pak: %d bytes" % n)
        ids_path = os.path.join(gc.WORK, "gen", "gfx_ids.json")
        if skip_anim and os.path.exists(ids_path):
            import json
            self.fx_ids = json.load(open(ids_path, encoding="utf-8"))
        else:
            self.fx_ids = {}
            self.anim(skip_anim)
            import json
            json.dump(self.fx_ids, open(ids_path, "w", encoding="utf-8"))
        self.write_inc()
        import sprite_guard
        sprite_guard.check(gc.BAKED, gc.sprite_sets() + [
            ("footer icons", FOOTER_ICONS, "from two EVERY screens (SceneHome ButtonCard / ButtonGacha, "
                                     "OverlaySceneCommonMenu RichShopButton / ItemButton), fitted to one box"),
            ("rich icons", ("icon_rich", "icon_rich_gold", "icon_rich_silver"),
             "EVERY's RichIcon array: icon_rich is the two-coin icon"),
        ], gc.sprite_size)

    def write_inc(self):
        import every_comm as ec
        o = ["// Generated by plugin/tools/gen/gen_gacha_ui.py - do not edit.", "#pragma once", "", "namespace cmodeui {"]
        o.append("enum CSpr : u32 {")
        for name, i in sorted(self.ids.items(), key=lambda x: x[1]):
            o.append("    CS_%s = %d," % (name, i))
        o.append("    CSPRITE_COUNT = %d" % len(self.pak.sprites))
        o.append("};")
        o += lay.id_runs("CS_", self.ids)
        o.append("enum CFont : u32 { CFONT_8 = 0, CFONT_10 = 1 };")
        o.append("enum CBg : u32 {")
        for name, i in sorted(self.bgids.items(), key=lambda x: x[1]):
            o.append("    BG_%s = %d," % (name, i))
        o.append("    BG_COUNT = %d" % len(self.bg.sprites))
        o.append("};")
        o.append("enum FxSpr : u32 {")
        for name, i in sorted(self.fx_ids.items(), key=lambda x: x[1]):
            o.append("    FX_%s = %d," % (name.replace(" ", "_"), i))
        o.append("    FX_COUNT = %d" % len(self.fx_ids))
        o.append("};")
        o.append("constexpr u32 FX_CARD = 250, FX_BG = 251, FX_QUOTE = 252;")
        o.append("constexpr u32 QUOTE_COUNT = 18;   // gquote.pak: girl * 6 + n")
        for k, v in (("BW", BW), ("BH", BH), ("TW", TW), ("TH", TH), ("HEADER_H", HEADER_H), ("FOOT_Y", FOOT_Y),
                     ("FOOT_TAB_X", FOOT_TAB_X), ("FOOT_TAB_W", FOOT_TAB_W), ("CELL", CELL), ("DLG_W", DLG_W),
                     ("COST1", COST1), ("COST10", COST10), ("RATE", RATE)):
            o.append("constexpr int %s = %d;" % (k, v))
        for k, v in sorted(self.consts.items()):
            o.append("constexpr int %s = %d;" % (k, v))
        o += self.decls.lines()
        o.append("constexpr int PRODUCT_COUNT = %d, EXCHANGE_DAY_TEXT = %d;" % (len(PRODUCTS), EXCHANGE_DAY))
        o.append("constexpr int FOOT_TAB_COUNT = %d;" % len(FOOT_TABS))
        o.append("constexpr u8 kFootTab[FOOT_TAB_COUNT] = {%s};   // per footer slot its CmTab" % (
            ", ".join(map(str, FOOT_TABS))))
        xs, ys, dy, rot = self.load_tables
        o.append("constexpr s16 kLoadX[%d] = {%s};" % (len(xs), ", ".join(map(str, xs))))
        o.append("constexpr s16 kLoadY[%d] = {%s};" % (len(ys), ", ".join(map(str, ys))))
        o.append("// NowLoading_Caption01 \"loop\" at 30 fps: per frame the letters' hop (px, up < 0)")
        o.append("constexpr s8 kLoadHop[%d][%d] = {%s};" % (len(dy), len(xs), ", ".join(
            "{%s}" % ",".join(map(str, row)) for row in dy)))
        o.append("constexpr u8 kLoadRot[%d] = {%s};   // the icon's quarter turns" % (len(rot), ",".join(map(str, rot))))
        o.append("constexpr int kProducts[%d] = {%s};   // 金リッチ; NLPP price = / RATE" % (
            len(PRODUCTS), ", ".join(map(str, PRODUCTS))))
        cards = ec.cards()
        st = [ec.starter_cards(cards, g[3]) for g in ec.GIRLS]
        o.append("// the girlfriend's starter cards (every_comm.starter_cards: per command type her two")
        o.append("// lowest-rarity cards; the same as comm.inc kStarter)")
        o.append("constexpr u8 kStarterCards[3][%d] = {%s};" % (len(st[0]), ", ".join(
            "{%s}" % ",".join(map(str, s)) for s in st)))
        o.append("}  // namespace cmodeui")
        open(INC, "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")
        print("wrote", INC)


def main(argv):
    try:
        Build().run(skip_anim="--no-anim" in argv)
    finally:
        lay.write_elements("gen_gacha_ui")


if __name__ == "__main__":
    main(sys.argv[1:])
