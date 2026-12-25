# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws EVERY's ファッションショップ for the 3DS held like a book."""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import growth_mock as gm
import garment_icon as gi

S, BW, BH, TW, TH = gm.S, gm.BW, gm.BH, gm.TW, gm.TH
CANVAS = gm.CANVAS
TOP_UNITS = (TW / S, TH / S)
import local_paths
WORK = os.path.join(local_paths.SCRATCH, "fashion")
OUT = WORK + "/mock2"
ICONS = WORK + "/icons2"
LIVE = WORK + "/mock2/nlpp_live_1024.png"
S95 = "SceneCostumeShopTop_SceneObject/SceneCostumeShopTop"
S96 = "SceneCostumeShopRegular_SceneObject/SceneCostumeShopRegular"
F_ROW = "e5a624afefa336443a0aed7a0c2d6b02"
F_CONFIRM = "ed401dca284695249a27cf37e4e817c0"
F_PRESENT = "ae494c0f5b1f28c4ba8efed6583cd72b"
F_DETAIL = "604585a099f0d5b43b17350c60e5c61f"

BRANDS = {
    "coolear": dict(type=1, bg="fashionshop_bg_coolear", logo="logo_fashionshop_bg_coolear", col="46B09B", kind="Neat"),
    "sweety": dict(type=2, bg="fashionshop_bg_sweety", logo="logo_fashionshop_bg_sweety", col="EC768B", kind="Cute"),
    "cajumo": dict(type=3, bg="fashionshop_bg_caju-mo", logo="logo_fashionshop_bg_cajumo", col="FEA81D", kind="Casual"),
    "toybox": dict(type=4, bg="fashionshop_bg_toybox", logo="logo_fashionshop_bg_toybox", col="78839D", kind=None),
    "drim": dict(type=5, bg="fashionshop_bg_drim", logo="logo_fashionshop_bg_drim", col="AA76EC", kind=None),
}
BRAND_TEXT = {"cajumo": ("カジュモ", "カジュアルで日常的なファッションならココ！"),
              "sweety": ("スウィーティ", "甘くてかわいいファッションならココ！"),
              "drim": ("ドリム", "特別な日のファッションならココ！")}
SEASON_COL = ("EB91EA", "26B0BC", "E57269", "5280B1")
NOT_WEARABLE = "DBDBDB"
SEASON_NODES = ("spring", "summer", "autumn", "winter")
TICKETS = 24
TICKETS_BUY = 100
import every_school as es
import new_parts as npt
import parts
_SPEC = {p["id"]: p for p in npt.ALL_PARTS}
ITEMS, GOODS_PART, GOODS_GIRL, GOODS_ICON = {}, {}, {}, {}
for _pid, _code, _cloth, _name, _brand in es.SHOP_GOODS:
    _season = _SPEC[_pid]["row"]["season"]
    ITEMS[_code] = (_name, _brand, 1 if _code[3:5] == "01" else 2, es.PRICE_OUTFIT,
                    tuple(1 if _season & bit else 0 for bit in (npt.SPRING, npt.SUMMER, npt.AUTUMN, npt.WINTER)), True)
    GOODS_PART[_code], GOODS_GIRL[_code], GOODS_ICON[_code] = _pid, _SPEC[_pid]["girl"], 400000000 + _cloth


def goods_of(girl, release=True):
    """her goods in the table's order."""
    return [c for c in ITEMS if GOODS_GIRL[c] == girl and not (release and GOODS_PART[c] in npt.DEFERRED)]


OWNED0 = {"vr_02_417"}
OURS = [
    "ticket count 24 (100 in the exchange's states; 120, the starting gift, in the goods pages); every good 60 tickets (every_school.PRICE_OUTFIT), its seasons from its fsp row and NEW until seen (server data in EVERY)",
    "the names of vX_02_417 / 420 / 426 (EVERY's client and the shop pages found have none; the other names are EVERY's)",
    "the brand of the goods EVERY did not sell in a brand shop (ミニスカサンタ an event reward, 振袖セット a 10-pull bonus, the wedding dress an event exchange): Drim, the frame colour of their EVERY icons",
    "garment icons: EVERY's own cloth icon (Images/cloth/icon, 400000000 + the cloth id) for every good in the lists (the top screen's enlarged picture stays our flat render of the converted mesh, as for part 1024); NLPP stock pieces: our flat render on EVERY's tile in a cream frame",
    "Sweety's and Drim's names and descriptions (server data; CAJU-MO's come from level96's own texts)",
    "TOYBOX and Drim have no fashion type: the top screen leaves out the ファッションタイプ line and the rows below it close up",
    "ticket sprite icon_ticket_costume drawn with its aspect (preserveAspect) in EVERY's 57-unit icon rects: the "
    "runtime ticket image was a server icon with its own padding",
    "the D-pad focus (EVERY is touch only): the plugin's small pink datecommand_select_frame (gen_school_ui.FRAME) round the focused row's card",
    "footer: no メニュー (removed in the port) and our small common back button instead of EVERY's 戻る pill",
    "the brand-coloured card border: list_contents_bg in shopNameColors under each row's card, 6 units larger "
    "(as EVERY's own screen shows it; the client has no such field)",
    "top page: the PR banner area goes to the top screen; the brand buttons group is centred between the ticket "
    "pill and the footer (EVERY's phone column is 1334 units, ours 1000)",
    "confirm dialog: the network notice band is dropped (offline) and the window shortened by it",
    "着替え list: the worn piece shows EVERY's check badge without the yellow card_select_frame",
    "top screen (a): CostumeDetailDialog's content without its window, the icon enlarged to 640 units; its description line (server text) shows the brand name",
]


def hexcol(h, a=1.0):
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) + (a,)


def loc(key, fallback=""):
    return gm.ed.loc(key, fallback).replace("\r\n", "\n")


CLOTH_ICONS = os.path.join(local_paths.WORK, "every_decrypted", "png", "cloth_icon")
FRAME_RGB = {"sweety": (255, 187, 213), "cajumo": (255, 217, 102), "coolear": (125, 232, 206),
             "toybox": (180, 206, 216), "drim": (181, 158, 250)}
NLPP_FRAME = (236, 226, 204)


def frame_class(a):
    """the frame colour class of an icon (RGBA uint8 array): the median opaque pixel of the left frame band."""
    px = a[40:90, 2:7].reshape(-1, 4)
    px = px[px[:, 3] > 200][:, :3].astype(float)
    if not len(px):
        return None
    c = np.median(px, 0)
    return min(FRAME_RGB, key=lambda k: float(((c - np.array(FRAME_RGB[k])) ** 2).sum()))


def tile_template(brand):
    """(the brand's empty EVERY tile as a 130 x 130 RGBA image, the garments' median fill of the tile side)."""
    path = "%s/tile_%s.png" % (ICONS, brand)
    meta = path + ".fill"
    if not os.path.exists(path):
        os.makedirs(ICONS, exist_ok=True)
        cls = "toybox" if brand == "nlpp" else brand
        stack = []
        for f in sorted(os.listdir(CLOTH_ICONS)):
            a = np.asarray(Image.open(os.path.join(CLOTH_ICONS, f)).convert("RGBA"))
            if a.shape[:2] == (130, 130) and frame_class(a) == cls:
                stack.append(a)
        stack = np.array(stack[:200])
        q = (stack >> 4).astype(np.int64)
        key = ((q[..., 0] * 16 + q[..., 1]) * 16 + q[..., 2]) * 16 + q[..., 3]
        flat = key.reshape(len(stack), -1)
        mode = np.array([np.bincount(flat[:, i]).argmax() for i in range(flat.shape[1])]).reshape(130, 130)
        hit = key == mode[None]
        t = (np.where(hit[..., None], stack, 0).sum(0) / np.maximum(hit.sum(0), 1)[..., None]).astype(np.uint8)
        inner = np.zeros((130, 130), bool)
        inner[14:-14, 14:-14] = True
        rgb = t[..., :3].astype(float)
        lum, sat = rgb.mean(-1), rgb.max(-1) - rgb.min(-1)
        ground = np.median(t[inner & (lum > 240) & (sat < 12)], 0)
        off = np.abs(rgb - ground[:3]).max(-1)
        bad = inner & ((lum < 150) | ((sat < 30) & (off > 10)))
        t[bad] = ground.astype(np.uint8)
        fills = []
        for a in stack:
            d = np.abs(a[..., :3].astype(int) - t[..., :3].astype(int)).sum(-1) > 60
            ys, xs = np.where(d[8:-8, 8:-8])
            if len(xs):
                fills.append(max(xs.max() - xs.min(), ys.max() - ys.min()) / 130.0)
        if brand == "nlpp":
            fr = np.array(FRAME_RGB["toybox"], float)
            dist = np.sqrt(((t[..., :3].astype(float) - fr) ** 2).sum(-1))
            k = np.clip(1.0 - dist / 40.0, 0, 1)[..., None]
            t = t.astype(float)
            t[..., :3] = t[..., :3] * (1 - k) + (t[..., :3] / fr * np.array(NLPP_FRAME)) * k
            t = np.clip(t, 0, 255).astype(np.uint8)
        Image.fromarray(t, "RGBA").save(path)
        open(meta, "w").write("%.4f" % float(np.median(fills)))
    return Image.open(path).convert("RGBA"), float(open(meta).read())


def sticker(g, px):
    """EVERY's garment sticker: the garment over a white outline px wide."""
    a = np.asarray(g)[..., 3] > 20
    pad = np.zeros((g.height + 2 * px, g.width + 2 * px), bool)
    pad[px:-px, px:-px] = a
    grown = ndimage.binary_dilation(pad, iterations=px)
    out = Image.new("RGBA", (g.width + 2 * px, g.height + 2 * px))
    white = np.zeros(grown.shape + (4,), np.uint8)
    white[grown] = (255, 255, 255, 255)
    out.alpha_composite(Image.fromarray(white, "RGBA"))
    out.alpha_composite(g, (px, px))
    return out


def brand_of(code):
    return ITEMS[code][1] if code in ITEMS else "nlpp"


def tile_icon(code, size=260):
    if code is not None:
        own = os.path.join(CLOTH_ICONS, "%d.png" % GOODS_ICON[code]) if code in GOODS_ICON else None
        if own and os.path.exists(own):
            return ("png", own)
        path = "%s/%s_tile3.png" % (ICONS, icon_name(code))
        if not os.path.exists(path):
            t, fill = tile_template(brand_of(code))
            im = t.resize((size, size), Image.LANCZOS)
            g = icon_png(code, size)
            out_px = max(2, int(round(size * 3 / 130.0)))
            k = (size * fill - 2 * out_px) / max(g.width, g.height)
            g = g.resize((max(1, int(g.width * k)), max(1, int(g.height * k))), Image.LANCZOS)
            g = sticker(g, out_px)
            im.alpha_composite(g, ((size - g.width) // 2, (size - g.height) // 2))
            im.save(path)
        return ("png", path)
    path = "%s/empty_tile.png" % ICONS
    if not os.path.exists(path):
        os.makedirs(ICONS, exist_ok=True)
        cover, _ = gm._sprite("icon_fashionshop_cover")
        a = np.asarray(cover.convert("RGBA").resize((size, size), Image.LANCZOS))[..., 3] / 255.0
        m = np.clip(a / max(a.max(), 1e-6), 0, 1)
        edge = np.clip(m - ndimage.grey_erosion(m, size=(9, 9)), 0, 1)
        tile = np.zeros((size, size, 4))
        tile[..., :3] = np.array((0.91, 0.98, 1.0)) * (1 - edge[..., None]) + np.array((0.45, 0.82, 0.90)) * edge[..., None]
        tile[..., 3] = m
        Image.fromarray(np.round(tile * 255).astype(np.uint8), "RGBA").save(path)
    return ("png", path)


LEGS_ICON_TOP = (50.0, 46.0, 52.0)


def legs_top(code):
    """the height up to which a stock legs part (img.bin record) is drawn, None for every other garment."""
    if not isinstance(code, int):
        return None
    if not _LEGS_TOP:
        table = parts.part_table()
        for girl, ids in enumerate(npt.LEGS):
            _LEGS_TOP.update((table[p], LEGS_ICON_TOP[girl]) for p in ids if table.get(p))
    return _LEGS_TOP.get(code)


_LEGS_TOP = {}


def icon_name(code):
    """the garment's name in the icon files (a legs part's differ from those of the drawings without legs_top)."""
    return "%s_legs" % code if legs_top(code) else "%s" % code


def icon_png(code, size=520):
    """the bare flat garment (transparent background), cached."""
    path = "%s/%s_flat%d.png" % (ICONS, icon_name(code), size)
    if not os.path.exists(path):
        os.makedirs(ICONS, exist_ok=True)
        (gi.render_nlpp(code, size, legs_top=legs_top(code)) if isinstance(code, int) else gi.render(code, size)).save(path)
    return Image.open(path).convert("RGBA")


def flat_ref(code, size=520):
    icon_png(code, size)
    return ("png", "%s/%s_flat%d.png" % (ICONS, icon_name(code), size))


def ticket_sprite(node):
    """the ticket image at its node: icon_ticket_costume with its own aspect (OURS, see OURS[3])."""
    node.image = dict(node.image, sprite_ref=gm.ref("icon_ticket_costume"), sprite="icon_ticket_costume", preserve=True,
                      color=(1, 1, 1, 1))


def scene(level, path, tickets):
    cv = gm.load(level, path + "/Canvas")
    for k in cv.find("SafeAreaPanel/CommonHeader").children:
        k.active = k.name in ("Background", "DummyParent")
    sa = cv.find("SafeAreaPanel")
    sa.rt = dict(sa.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(0.0, 0.0))
    gm.edit(cv, texts={"SceneTitle": loc("LABEL_CostumeShop_Title", "ファッションショップ"),
                       "CostumeTicketPanel/Amount": str(tickets)},
            active={"PremiumTicketPanel": False, "TikectHole": False})
    for p, n in cv.walk():
        if p.endswith("CostumeTicketPanel/Icon"):
            ticket_sprite(n)
    return cv


def draw(level, path, bg_root, bg_sprite, canvas, units=CANVAS, rects=None, plate_fixed=None):
    """BackgroundCanvas (its bgimage set to the brand's sprite), then the Canvas over it."""
    bgc = gm.load(level, path + "/" + bg_root)
    if bg_sprite:
        gm.edit(bgc, sprites={"bgimage": bg_sprite})
    out = gm.render(bgc, units)
    img = gm.render(canvas, units, rects=rects, plate_fixed=plate_fixed)
    img, found = img if rects else (img, None)
    gm.over(out, img, 0, 0)
    if units == CANVAS:
        gm.small_back(out)
    return (out, found) if rects else out


def row_node(code, owned, brand, focus=False, focus_button=False):
    """SingleCostumeProductNode as SetValueAsync sets it: icon, name, wearable seasons (ClothSeasonColor, NotWearable grey), 期限 pane hidden (no limit), NEW, cost + 交換, or (owned) the cover with 交換済み and no button."""
    name, _b, _cat, price, seasons, new = ITEMS[code]
    n = gm.load(F_ROW)
    cols = {k: hexcol(SEASON_COL[i] if seasons[i] else NOT_WEARABLE) for i, k in enumerate(SEASON_NODES)}
    gm.edit(n, texts={"CostumeName": name, "CostValue": str(price),
                      "ButtonImagePosition/Label": loc("LABEL_Shop_Exchange", "交換")},
            sprites={"IconImage": tile_icon(code)}, colors=cols,
            active={"LimitPane": False, "Sale": False, "TutorialMask": False, "Mask": owned,
                    "PurchaseButton": not owned, "New_effects": new and not owned})
    ci = n.find("BgImage/PurchaseButton/ButtonSize/ButtonImagePosition/Cost/CostIcon")
    ticket_sprite(ci)
    ci.rt = dict(ci.rt, size=(48.0, 48.0))
    bg = n.find("BgImage")
    rim = gm.load(F_ROW).find("BgImage")
    rim.children = []
    rim.rt = dict(bg.rt, size=(bg.rt["size"][0] + 6.0, bg.rt["size"][1] + 6.0))
    rim.image = dict(rim.image, color=hexcol(BRANDS[brand]["col"]))
    n.children.insert(0, rim)
    rim.name = "BrandRim"
    if focus and focus_button and not owned:
        gm.focus_into(n.find("BgImage/PurchaseButton/ButtonSize/ButtonImagePosition/ButtonImage"))
    elif focus and not focus_button:
        gm.focus_into(bg)
    return n


def set_scrollbar(sv, vp_h, content_h, scroll=0.0):
    """the list ScrollRect's vertical Scrollbar (AutoHide, as gm.hide_fitting_scrollbar): shown only when the rows overflow the viewport."""
    bar = sv.find("ScrollbarRoot/Scrollbar")
    bar.active = content_h > vp_h + 0.5
    if not bar.active:
        return
    size = vp_h / content_h
    value = 1.0 - scroll / max(1.0, content_h - vp_h)
    h = bar.find("Sliding Area/Handle")
    lo = value * (1.0 - size)
    h.rt = dict(h.rt, amin=(0.0, lo), amax=(1.0, lo + size), size=(h.rt["size"][0], 0.0), pos=(0.0, 0.0))


def tabs(cv, active):
    """FourKindTab (ActionKindFilter): the four labels, the chosen toggle's ActiveImage."""
    texts, act = {}, {}
    for i, k in enumerate(("All", "Whole", "Tops", "Bottoms")):
        lab = loc("LABEL_CostumeShop_Tab_" + k)
        texts["Toggle%d/Background/Label" % (i + 1)] = lab
        texts["Toggle%d/Background/ActiveImage/Label" % (i + 1)] = lab
        act["Toggle%d/Background/ActiveImage" % (i + 1)] = i == active
        act["Toggle%d/Background/ActiveImage/Label" % (i + 1)] = i == active
    gm.edit(cv, texts=texts, active=act)


VIEWPORT_H = None


def brand_page(brand, owned, tickets=TICKETS, tab=0, focus=0, scroll=0.0, focus_button=False, girl=None):
    """girl: her goods only (goods_of), else every item of ITEMS."""
    cv = scene("level96", S96, tickets)
    b = BRANDS[brand]
    name, info = BRAND_TEXT[brand]
    fmt = loc("LABEL_CommonSorter_DescendingButtonFormat", "{0} （降順）")
    gm.edit(cv, texts={"ShopName": "<color=#%s>%s</color>" % (b["col"], name), "ShopInfo": info,
                       "btn_sorter/ButtonSize/ButtonImagePosition/Label":
                           fmt.replace("{0}", loc("LABEL_SortOption_ReleaseDate", "リリース順"))},
            sprites={"LogoImage": b["logo"]})
    logo = cv.find("SafeAreaPanel/Contents/FadeInObjects/LogoImage")
    w, h = gm._sprite(b["logo"])[0].size
    logo.rt = dict(logo.rt, size=(float(w), float(h)))
    tabs(cv, tab)
    base = "SafeAreaPanel/Contents/MoveObjects/TabScrollView/Viewport/Content/"
    for k in (1, 2, 3, 4):
        lst = cv.find(base + "List%d" % k)
        lst.active = k == tab + 1
        lst.rt = dict(lst.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(0.0, 0.0))
    lst = cv.find(base + "List%d" % (tab + 1))
    sv = lst.find("ScrollView")
    content = sv.find("ViewPort/Content")
    goods = [c for c in (ITEMS if girl is None else goods_of(girl))
             if ITEMS[c][1] == brand and (tab == 0 or ITEMS[c][2] == tab)]
    for i, code in enumerate(goods):
        gm.graft(content, row_node(code, code in owned, brand, focus == i, focus_button), anchor=(0.5, 1.0))
    pad = content.layout_group["pad"]
    content_h = pad[2] + pad[3] + 174.0 * len(goods)
    content.rt = dict(content.rt, size=(0.0, content_h), pos=(0.0, scroll))
    sv.find("EmptyMessageBG").active = not goods
    if not goods:
        gm.edit(sv, texts={"EmptyMessageText": loc("LABEL_CostumeShop_EmptyMessaege")})
    global VIEWPORT_H
    if VIEWPORT_H is None:
        _img, r = draw("level96", S96, "BackgroundCanvas", b["bg"], cv, rects=["List%d/ScrollView/ViewPort" % (tab + 1)])
        VIEWPORT_H = list(r.values())[0].h / S
    set_scrollbar(sv, VIEWPORT_H, content_h, scroll)
    return cv, goods


def brand_screen(brand, owned, tickets=TICKETS, **kw):
    cv, goods = brand_page(brand, owned, tickets, **kw)
    return draw("level96", S96, "BackgroundCanvas", BRANDS[brand]["bg"], cv), goods


DRESS_POS, DRESS_SIZE = (268.75, 37.5), (170.0, 60.0)


def dress_button(cv):
    b = gm.ebutton("default", gm.ed.loc("Button_LovePlus_Gettingdressed", "着替え"))
    b.name = "DressButton"
    gm.graft(cv.find("SafeAreaPanel"), b, pos=DRESS_POS, anchor=(0.5, 0.0))
    b.rt = dict(b.rt, size=DRESS_SIZE)
    return b


def top_page(tickets=TICKETS, new_brands=("cajumo", "sweety"), focus="cajumo", tree=False):
    """SceneCostumeShopTop: the five brand buttons, NEW on the brands with new goods."""
    cv = scene("level95", S95, tickets)
    fio = "SafeAreaPanel/Contents/FadeInObjects/"
    tp = cv.find(fio + "CostumeShopTicketPanel")
    tp.rt = dict(tp.rt, amin=(0.5, 1.0), amax=(0.5, 1.0), pos=(140.0, -160.0))
    btn = {"Sweety": "sweety", "Cajumo": "cajumo", "Coolear": "coolear", "Toybox": "toybox", "Drim": "drim"}
    act = {"PRCostumeShopBanners": False, "SeasonChangeInformation": False, "GirlFasionTypeRootsParent": False,
           "SaleIcon": False}
    for k, v in btn.items():
        act["Shop%sButton/ButtonSize/ButtonImagePosition/NewIcon" % k] = v in new_brands
    gm.edit(cv, active=act)
    group = [c for c in cv.find(fio[:-1]).children if c.name in ("BgTile", "HoleParents") or c.name.startswith("Shop")]
    bt = cv.find(fio + "BgTile").rt
    top = bt["pos"][1] + bt["size"][1] / 2.0 + 6.0
    dr = cv.find(fio + "ShopDrimButton")
    shadow = dr.find("ButtonSize/ShadowImagePosition").rt
    bottom = dr.rt["pos"][1] + shadow["pos"][1] - shadow["size"][1] / 2.0
    ticket_bottom = CANVAS[1] / 2.0 - 160.0 - 15.0
    footer_top = -CANVAS[1] / 2.0 + 100.0
    shift = (ticket_bottom + footer_top) / 2.0 - (top + bottom) / 2.0
    for c in group:
        c.rt = dict(c.rt, pos=(c.rt["pos"][0], c.rt["pos"][1] + shift))
    dress_button(cv)
    if focus:
        gm.focus_into(cv.find(fio + "Shop%sButton/ButtonSize/ButtonImagePosition/ButtonImage" % focus.capitalize()))
    if tree:
        return cv
    return draw("level95", S95, "BackGroundCanvas", None, cv)


CONFIRM_H = 440.0
NOTICE_BAND = 453.4 + 39.5 - (366.0 + 32.5)


def confirm_dialog(code, tickets):
    """RegularCostumeShopPurchaseConfirmDialog: 交換確認, the item's icon, the message (LABEL_Shop_PurchaseConfirmDialog_ConfirmMessage_Costume), 所持チケット before ＞ after (the after in LABEL_ItemList_ChangeValue_Decrease red), キャンセル / 交換."""
    name, _b, _c, price, _s, _n = ITEMS[code]
    d = gm.load(F_CONFIRM)
    msg = loc("LABEL_Shop_PurchaseConfirmDialog_ConfirmMessage_Costume").replace("{0}", loc(
        "LABEL_ItemName_CostumeTicket", "ファッションチケット")).replace("{1}", str(price)).replace("{2}", name)
    gm.edit(d, texts={"Title": loc("LABEL_Shop_PurchaseConfirmDialog_Title_Costume", "交換確認"), "ConfirmText": msg,
                      "TicketNameText": loc("LABEL_Shop_CostShortageDialog_AmountTicket", "所持チケット"),
                      "TicketAmountBefor": str(tickets),
                      "TicketAmountAfter": "<color=#%s>%d</color>" % (gm.RED, tickets - price)},
            active={"NoticePane": False})
    icon = d.find("TicketConfirmPane/Cost/TicketIcon")
    ticket_sprite(icon)
    icon.rt = dict(icon.rt, size=(40.0, 40.0))
    pi = d.find("ProductIcon")
    ref = tile_icon(code)
    pi.image = dict(pi.image or {}, sprite_ref=ref, sprite=ref[1], type=0, preserve=False, color=(1, 1, 1, 1),
                    fill_center=True)
    gm.graft(d.find("CancelButton"), gm.ebutton("default", loc("BUTTON_Cancel", "キャンセル")))
    gm.graft(d.find("DecideButton"), gm.ebutton("primary", loc("LABEL_Shop_Exchange", "交換")))
    return d, CONFIRM_H - NOTICE_BAND


PRESENT_H = 416.0


def event_set(code):
    """EVERY's event outfits (its Drim pieces: ドレス, プラスマス, 振袖): she wears them from 着替え, her dates do not pick them, so 交換完了 names 着替え only."""
    return ITEMS[code][1] == "drim"


PRESENT_EVENT_SET = "交換した商品をカノジョへ贈りました。\n着替えで着用可能となりました！"


def present_dialog(code, frame=0):
    """CostumePresentCompletedDialog (ExchangeAndPresent): 交換完了, the present truck (clip ShopFashionPresentTrack: 01 / 02 alternate every 0.5 s), the message, 閉じる."""
    d = gm.load(F_PRESENT)
    message = loc("LABEL_CostumePresentCompletedDialog_Message_ExchangeAndPresent")
    gm.edit(d, texts={"Header/TitleText": loc("LABEL_CostumePresentCompletedDialog_Title_ExchangeAndPresent", "交換完了"),
                      "Content/TitleText": PRESENT_EVENT_SET if event_set(code) else message},
            active={"PresentTrack/01": frame == 0, "PresentTrack/02": frame == 1})
    gm.graft(d.find("Footer/CloseButtonPosition"), gm.ebutton("default", loc("BUTTON_Close", "閉じる")))
    return d, PRESENT_H


def top_detail(code):
    """option (a): CostumeDetailDialog's content (EVERY's ファッション詳細) on the brand's background, without its window: the garment icon enlarged (OURS[8]), the name card, ファッションタイプ (the brand's type), ファッションカテゴリ, 着用可能季節."""
    name, brand, cat, _p, seasons, _n = ITEMS[code]
    b = BRANDS[brand]
    d = gm.load(F_DETAIL)
    big = 640.0
    grow = big - 130.0
    cols = {k: hexcol(SEASON_COL[i] if seasons[i] else NOT_WEARABLE) for i, k in enumerate(SEASON_NODES)}
    texts = {"CostumeName": name, "CostumeInfo": BRAND_TEXT[brand][0],
             "Type": loc("LABEL_CostumeDetailDialog_FashionType", "ファッションタイプ"),
             "CostumeType": loc("LABEL_CostumeType_" + b["kind"]) if b["kind"] else "",
             "Category": loc("LABEL_CostumeDetailDialog_FashionCategory", "ファッションカテゴリ"),
             "CostumeCategory": loc("LABEL_CostumeShop_Tab_" + ("Whole" if cat == 1 else "Tops")),
             "Season": loc("LABEL_CostumeDetailDialog_WearableSeason", "着用可能季節")}
    gm.edit(d, texts=texts, colors=cols, active={"Header": False, "Footer": False, "FittingButton": False,
                                                 "TypePane": bool(b["kind"])})
    ic = d.find("Content/ImageIcon")
    ref = flat_ref(code)
    ic.image = dict(gm.load(F_ROW).find("BgImage/CostumeIconPane/IconImage").image, sprite_ref=ref, sprite=ref[1],
                    preserve=True, color=(1, 1, 1, 1))
    ic.rt = dict(ic.rt, size=(big, big), pos=(0.0, ic.rt["pos"][1] - grow / 2.0))
    rows = ("CostumeTextPane", "TypePane", "CategoryPane", "SeasonPane")
    ys = [d.find("Content/" + k).rt["pos"][1] for k in rows]
    if not b["kind"]:
        ys = ys[:1] + [None] + ys[1:3]
    for k, y in zip(rows, ys):
        if y is None:
            continue
        p = d.find("Content/" + k)
        p.rt = dict(p.rt, pos=(0.0, y - grow))
    content = d.find("Content")
    content.rt = dict(content.rt, pos=(0.0, -95.4))
    bgc = gm.load("level96", S96 + "/BackgroundCanvas")
    gm.edit(bgc, sprites={"bgimage": b["bg"]})
    out = gm.render(bgc, TOP_UNITS)
    gm.over(out, gm.render(d, TOP_UNITS), 0, 0)
    return out


def top_banner(codes=("vr_02_426", "vr_01_422", "vr_02_420"), brand="cajumo"):
    """the top page's top screen: PRCostumeShopBanners/SingleBanner (EVERY's 660 x 320 banner card with its NEW tag) on common_bg."""
    path = ICONS + ("/banner2.png" if (tuple(codes), brand) == (("vr_02_426", "vr_01_422", "vr_02_420"), "cajumo")
                    else "/banner_%s_%s.png" % (brand, "_".join(codes)))
    if not os.path.exists(path):
        W, H = 660, 320
        bg = gm._sprite(BRANDS[brand]["bg"])[0].convert("RGBA").resize((1000, 1334), Image.LANCZOS)
        pic = bg.crop((170, 500, 170 + W, 500 + H))
        for i, c in enumerate(codes):
            g = icon_png(c)
            k = 250.0 / max(g.width, g.height)
            g = g.resize((int(g.width * k), int(g.height * k)), Image.LANCZOS)
            pic.alpha_composite(g, (int(W * (i + 0.5) / len(codes) - g.width / 2), (H - g.height) // 2))
        pic.save(path)
    cv = gm.load("level95", S95 + "/Canvas")
    sa = cv.find("SafeAreaPanel")
    sa.rt = dict(sa.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(0.0, 0.0))
    for k in sa.children:
        k.active = k.name == "Contents"
    fio = sa.find("Contents/FadeInObjects")
    for k in fio.children:
        k.active = k.name == "PRCostumeShopBanners"
    pr = fio.find("PRCostumeShopBanners")
    gm.edit(pr, active={"Banners": False, "EmptyMessageBG": False, "SingleBanner": True},
            sprites={"SingleBanner/Banner/banner": ("png", path)})
    pr.rt = dict(pr.rt, pos=(0.0, 0.0))
    bgc = gm.load("level95", S95 + "/BackGroundCanvas")
    out = gm.render(bgc, TOP_UNITS)
    gm.over(out, gm.render(cv, TOP_UNITS), 0, 0)
    return out


def top_live(path=None):
    """option (b): NLPP's own top screen left running."""
    out = np.zeros((TH, TW, 4))
    out[..., 3] = 1.0
    if path and os.path.exists(path):
        im = Image.open(path).convert("RGBA").resize((TW, TH), Image.LANCZOS)
        a = np.asarray(im, dtype=np.float64) / 255.0
        a[..., :3] *= a[..., 3:4]
        out = a
    else:
        out[..., :3] = 0.25
        gm.centered(out, gm.text("NLPP live top screen", 9, gm.WHITE, True), TW / 2.0, TH / 2.0)
    return out


F_COSTSEL = "d7962c9782d3d884ebac839bfea76c12"
F_SETTING = "73f2b10a8126aa4409e3db3334bc6daa"
F_RESET = "f63a4bd3ee63bcb42af4f5150b7d102e"
F_PAIR = "4e2298f63ed706a409a06beccd13ced0"
F_OWNICON = "30dd05b635abb054199e373ae9b822da"
F_TAB5 = ("c016d0d9a60d1594e89468ad2b2fce60", "FiveKindTab_s")
COORD_TABS = ("Whole", "Tops", "Bottoms", "Footwear", "Decoration")
COORD_SLOTS = ("Tops", "Bottoms", "Shoes")
COORD_HIDDEN = ("Legs", "Accessory1", "Accessory2", "Accessory3", "Accessory4", "Accessory5", "Accessory6")
SHOES_AT_LEGS = True
SLOT_GAP = 750.0 - (275.0 + 381.0 + 65.0)
COORD_WORN = {"Tops": "vr_02_417", "Bottoms": 1968, "Shoes": 2013}
COORD_TOPS = ["vr_02_417", "vr_02_426", 1799, 1757, 1763]
COORD_NEW = {"vr_02_426"}
A2_CHEST, A2_HIPS, A2_FEET = 0.30, 0.50, 0.917
A2_BG_H, A2_TILE = 146.1, 28.7
A2_BUTTONS_BOTTOM, A2_LIST_TOP, A2_MARGIN = 16.0, 133.1, 3.0
CAMERA_GAP = 10.0


def own_icon(code, worn, new, focus=False):
    """OwnCostumeIcon as CostumeSelectList sets it: the item icon, NEW, Selected (EVERY's worn mark: the yellow card_select_frame + check)."""
    n = gm.load(F_OWNICON)
    ic = n.find("ItemIcon")
    ref = tile_icon(code)
    ic.image = dict(gm.load(F_ROW).find("BgImage/CostumeIconPane/IconImage").image, sprite_ref=ref, sprite=ref[1],
                    color=(1, 1, 1, 1))
    gm.edit(n, active={"Selected": worn, "Selected/Frame": False, "NewBadge": new, "Disabled": False},
            texts={"NewBadge/Label": "NEW"})
    if focus:
        gm.focus_into(ic)
    return n


def coordinate_screen(tab=1, items=COORD_TOPS, worn=COORD_WORN, focus=1, **kw):
    """the bottom screen: CostumeSelectDialog over common_bg (OURS: EVERY's dialog sits over the 3D room)."""
    out = gm.background(BW, BH)
    gm.over(out, gm.render(coordinate_tree(tab, items, worn, focus, **kw), CANVAS), 0, 0)
    return out


def slots_a2(parts, k):
    """the slot panel 'a2': GirlBG and Parts at the largest scale whose group (the circle down to the shoes tile's bottom) fits between the buttons and the list with A2_MARGIN each side, centred."""
    g, p = parts.find("GirlBG"), parts.find("Parts")
    avail = A2_LIST_TOP - A2_BUTTONS_BOTTOM - 2 * A2_MARGIN
    group = max(A2_BG_H, A2_BG_H * A2_FEET + A2_TILE / 2)
    f = avail / group
    h = A2_BG_H * f
    top = A2_BUTTONS_BOTTOM + A2_MARGIN + (avail - group * f) / 2
    cy = top + h / 2
    for n in (g, p):
        n.rt = dict(n.rt, pos=(n.rt["pos"][0], -cy / S), scale=(k * f, k * f))
    for name, frac in (("Tops", A2_CHEST), ("Bottoms", A2_HIPS), ("Shoes", A2_FEET)):
        sl = p.find(name)
        sl.rt = dict(sl.rt, pos=(0.0, (cy - (top + frac * h)) / (k * f * S)))


def camera_button():
    """the free camera's toggle (OURS): btn_reset with the camera icon and the label カメラ."""
    b = gm.load(F_RESET)
    b.name = "btn_camera"
    gm.edit(b, texts={"ButtonImagePosition/Label": "カメラ"}, sprites={"ButtonImagePosition/Icon": "icon_function_camera02"})
    return b


def coordinate_tree(tab=1, items=COORD_TOPS, worn=COORD_WORN, focus=1, close_only=False, new=COORD_NEW,
                    disabled=(), snap=False, camera=None, shoes_at_legs=SHOES_AT_LEGS, slots="every"):
    d = gm.load(F_COSTSEL)
    parts = d.find("CostumeSelectParts")
    gm.edit(parts, active={k: False for k in COORD_HIDDEN})
    p = parts.find("Parts")
    if shoes_at_legs:
        sh = p.find("Shoes")
        sh.rt = dict(sh.rt, pos=p.find("Legs").rt["pos"])
    lowest = max(-(p.rt["pos"][1] + p.find(s).rt["pos"][1]) + 65.0 for s in COORD_SLOTS)
    lst = d.find("CostumeSelectList")
    list_top = CANVAS[1] - (lst.rt["pos"][1] + lst.rt["size"][1])
    k = (list_top - SLOT_GAP) / lowest
    for name in ("GirlBG", "Parts"):
        n = parts.find(name)
        n.rt = dict(n.rt, pos=(n.rt["pos"][0] * k, n.rt["pos"][1] * k), scale=(k, k))
    for s in COORD_SLOTS:
        slot = p.find(s)
        code = worn.get(s)
        ic = gm.load(F_SETTING)
        ref = tile_icon(code)
        img = ic.find("Local_SRT/Icon_SRT/Icon_img")
        img.image = dict(gm.load(F_ROW).find("BgImage/CostumeIconPane/IconImage").image, sprite_ref=ref, sprite=ref[1],
                         color=(1, 1, 1, 1))
        gm.edit(ic, active={"Budge_SRT": code is not None})
        ic.find("Local_SRT/Budge_SRT/Button_img").image.update(color=(1.0, 1.0, 1.0, 1.0), material=None)
        ic.find("Local_SRT/Budge_SRT").cg_alpha = 1.0
        gm.graft(slot, ic)
    gm.graft(parts.find("RemoveAllPosition"), gm.load(F_RESET), anchor=(0.5, 1.0), pos=(0.0, -27.5))
    if camera == "reset":
        w = gm.load(F_RESET).rt["size"][0]
        gm.graft(parts.find("RemoveAllPosition"), camera_button(), anchor=(0.5, 1.0), pos=(-(w + CAMERA_GAP), -27.5))
    vp = lst.find("Scroll View/Viewport")
    vp.rt = dict(vp.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), size=(0.0, 0.0), pos=(0.0, 0.0), pivot=(0.5, 0.5))
    content = vp.find("Content")
    lg = content.layout_group
    lg["enabled"] = False
    for col in range((len(items) + 1) // 2):
        pair = gm.load(F_PAIR)
        x = lg["pad"][0] + col * (130.0 + lg["spacing"]) + 65.0
        if snap:
            x = lg["pad"][0] + 65.0 + round(col * (130.0 + lg["spacing"]) * S) / S
            r1, r2 = pair.find("Root1"), pair.find("Root2")
            dy = r2.rt["pos"][1] - r1.rt["pos"][1]
            r2.rt = dict(r2.rt, pos=(r2.rt["pos"][0], r1.rt["pos"][1] + round(dy * S) / S))
        for r in (0, 1):
            i = col * 2 + r
            if i < len(items):
                c = items[i]
                ic = own_icon(c, c in worn.values(), c in new, i == focus)
                if c in disabled:
                    ic.find("Disabled").active = True
                gm.graft(pair.find("Root%d" % (r + 1)), ic)
        gm.graft(content, pair, anchor=(0.0, 0.5), pos=(x, 0.0))
    lst.find("Scroll View/Scrollbar Horizontal").active = False
    if slots == "a2":
        slots_a2(parts, k)
    tb = gm.load(*F_TAB5)
    texts, act = {}, {}
    for i, key in enumerate(COORD_TABS):
        lab = loc("LABEL_CostumeShop_Tab_" + key)
        texts["Toggle%d/Background/Label" % (i + 1)] = lab if i < 4 else "<color=#B4B4B4>%s</color>" % lab
        texts["Toggle%d/Background/ActiveImage/Label" % (i + 1)] = lab
        act["Toggle%d/Background/ActiveImage" % (i + 1)] = i == tab
        act["Toggle%d/Background/ActiveImage/Label" % (i + 1)] = i == tab
    gm.edit(tb, texts=texts, active=act)
    gm.graft(d.find("CostumeSelectTab"), tb)
    if close_only:
        cp, dp = d.find("ClosePositions/CancelPosition"), d.find("ClosePositions/DecidePosition")
        cp.rt = dict(cp.rt, pos=((cp.rt["pos"][0] + dp.rt["pos"][0]) / 2.0, cp.rt["pos"][1]))
        close = gm.graft(cp, gm.ebutton("default", loc("BUTTON_Close", "閉じる")))
        if camera == "close":
            w = gm.load(F_RESET).rt["size"][0]
            gm.graft(cp, camera_button(), pos=(close.rt["size"][0] / 2.0 + CAMERA_GAP + w / 2.0, 0.0))
    else:
        gm.graft(d.find("ClosePositions/CancelPosition"), gm.ebutton("default", loc("BUTTON_Cancel", "キャンセル")))
        gm.graft(d.find("ClosePositions/DecidePosition"), gm.ebutton("primary", loc("BUTTON_Decide", "決定")))
    return d

def open_strip(brand="cajumo"):
    """SceneStartAppeal (sharedassets7 clip 8, 0.767 s): MoveObjects y 1300 -> 0 over frames 0-35 (the clip's own curve, sampled below), FadeInObjects alpha 0 -> 1 over frames 35-46."""
    move = [1300.0, 1294.591, 1279.073, 1254.503, 1221.943, 1182.453, 1137.092, 1086.92, 1032.998, 976.385, 918.141,
            859.326, 801.0, 733.876, 651.742, 560.27, 465.132, 372.002, 286.551, 214.452, 161.378, 133.0, 118.954,
            105.165, 91.745, 78.803, 66.451, 54.798, 43.954, 34.031, 25.139, 17.387, 10.887, 5.749, 2.083, 0.0]
    fade = [0.0, 0.023, 0.087, 0.183, 0.301, 0.432, 0.568, 0.699, 0.817, 0.913, 0.977, 1.0]
    shots = []
    for f in (0, 10, 16, 22, 35, 40, 46):
        y = move[min(f, 35)]
        a = fade[f - 35] if f >= 35 else 0.0
        cv, _ = brand_page(brand, OWNED0)
        mo = cv.find("SafeAreaPanel/Contents/MoveObjects")
        mo.rt = dict(mo.rt, pos=(0.0, y))
        gm.ed.Renderer.unseen = a == 0
        try:
            full = draw("level96", S96, "BackgroundCanvas", BRANDS[brand]["bg"], cv)
        finally:
            gm.ed.Renderer.unseen = False
        cv.find("SafeAreaPanel/Contents/FadeInObjects").active = False
        none = draw("level96", S96, "BackgroundCanvas", BRANDS[brand]["bg"], cv)
        shots.append(("f%d" % f, none * (1 - a) + full * a))
    return shots


GIRL_NAMES = ("manaka", "rinko", "nene")
TICKETS_START = 120


def goods_mocks(out, release=True):
    shots = []
    for g, gname in enumerate(GIRL_NAMES):
        mine = goods_of(g, release)
        brands = [b for b in BRANDS if any(ITEMS[c][1] == b for c in mine)]
        first = [c for c in mine if ITEMS[c][1] == brands[0]]
        top = gm.pair(top_banner(tuple(first[:3]), brands[0]), top_page(TICKETS_START, new_brands=tuple(brands), focus=None))
        shots.append(("%s_1_top" % gname, top))
        for b in brands:
            cv, goods = brand_page(b, set(), TICKETS_START, focus=-1, girl=g)
            pages = [(0.0, cv)]
            content_h = cv.find("SafeAreaPanel/Contents/MoveObjects/TabScrollView/Viewport/Content/List1/ScrollView/"
                                "ViewPort/Content").rt["size"][1]
            if content_h > VIEWPORT_H + 0.5:
                end = content_h - VIEWPORT_H
                pages.append((end, brand_page(b, set(), TICKETS_START, focus=-1, scroll=end, girl=g)[0]))
            for scroll, page in pages:
                img = draw("level96", S96, "BackgroundCanvas", BRANDS[b]["bg"], page)
                shots.append(("%s_2_%s%s" % (gname, b, "_end" if scroll else ""), gm.pair(top_detail(goods[0]), img)))
    for name, p in shots:
        gm.save(p, os.path.join(out, name + ".png"))
    gm.contact_rows([(gname, [s for s in shots if s[0].startswith(gname)]) for gname in GIRL_NAMES],
                    os.path.join(out, "contact.png"))
    return shots


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    if "--goods" in argv:
        os.makedirs(out, exist_ok=True)
        goods_mocks(out, release="--all" not in argv)
        print("wrote", out)
        return
    live = argv[argv.index("--live") + 1] if "--live" in argv else LIVE
    os.makedirs(out, exist_ok=True)
    buy = "vr_02_426"
    t1 = top_page()
    b2, goods = brand_screen("cajumo", OWNED0, focus=0)
    b2s, _ = brand_screen("sweety", OWNED0, focus=0)
    b2b, _ = brand_screen("cajumo", OWNED0, TICKETS_BUY, focus=0)
    conf, _h = gm.popup(b2b, *confirm_dialog(buy, TICKETS_BUY))
    after = OWNED0 | {buy}
    b4, _ = brand_screen("cajumo", after, TICKETS_BUY - ITEMS[buy][3], focus=goods.index(buy))
    res, _h = gm.popup(b4, *present_dialog(buy))
    top_a = top_detail(buy)
    shots = [("1 トップ", gm.pair(top_banner(), t1)),
             ("2 ブランド CAJU-MO", gm.pair(top_a, b2)),
             ("2b ブランド Sweety", gm.pair(top_detail("vr_02_420"), b2s)),
             ("3 交換確認", gm.pair(top_a, conf)),
             ("4 交換完了", gm.pair(top_a, res)),
             ("4b 交換後", gm.pair(top_a, b4))]
    names = ("1_top", "2_brand_cajumo", "2b_brand_sweety", "3_confirm", "4_result", "4b_after")
    for (cap, p), n in zip(shots, names):
        gm.save(p, os.path.join(out, n + ".png"))
    opt = [("(a) EVERY ファッション詳細", gm.pair(top_a, b2)), ("(b) NLPP live", gm.pair(top_live(live), b2))]
    gm.save(opt[0][1], os.path.join(out, "5_option_a.png"))
    gm.save(opt[1][1], os.path.join(out, "5_option_b.png"))
    strip = open_strip()
    gm.contact(strip, os.path.join(out, "anim_open.png"))
    coord = gm.pair(top_live(live), coordinate_screen())
    gm.save(coord, os.path.join(out, "6_coordinate.png"))
    gm.contact_rows([("screens", shots[:3]), ("exchange", shots[3:]),
                     ("top screen options / coordinate preview", opt + [("6 着替え (EVERY CostumeSelectDialog)", coord)])],
                    os.path.join(out, "contact.png"))
    print("wrote", out)
    print("OURS:", *OURS, sep="\n  ")


if __name__ == "__main__":
    main(sys.argv[1:])
