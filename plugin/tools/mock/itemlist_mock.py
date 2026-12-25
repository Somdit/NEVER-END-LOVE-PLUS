# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws EVERY's アイテムリスト for the 3DS held like a book."""
import contextlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
import fashion_mock as fm
import growth_mock as gm
import local_paths

eg = gm.eg
gc = gm.gc
S = gm.S
loc = fm.loc
OUT = os.path.join(local_paths.WORK, "cards", "itemlist_mock")

S22 = "SceneItemList_SceneObject/SceneItemList"
F_ITEMNODE = "57619b2e161a1c14091a53bcd61b06be"
F_BTN_LOCKED = "0bd6f85b117553b4cbf42481ad7275fd"
LIST = "SafeAreaPanel/Content/Listbg/MoveObjects/ScrollView"
ROW_H = 160.0

CMD = {"exchange": "LABEL_ItemList_Command_Exchange", "card": "LABEL_ItemList_Command_Card",
       "change": "LABEL_ItemList_Command_Costume"}
TICKET = "ticket"
TICKET_NAME = loc("LABEL_ItemName_CostumeTicket", "ファッションチケット")

ORDER = ([eg.item_id(t, a) for a in range(1, 6) for t in range(1, 5)] + [eg.ITEM_ENCYCLOPEDIA]
         + sorted(eg.ITEM_KAKERA.values()) + sorted(eg.ITEM_KEY.values()) + [TICKET])


def command(item):
    """the row's command."""
    if item == TICKET:
        return "change"
    if eg.exchange_of(item):
        return "exchange"
    return "card"


def need_of(item):
    """the count its exchange takes (0: no exchange)."""
    ex = eg.exchange_of(item) if item != TICKET else None
    return ex[0] if ex else 0


def rows_of(items):
    """CreateItemInfo: an item held 0 times gets no row."""
    return [i for i in ORDER if items.get(i, 0) > 0]


def name_of(i):
    return TICKET_NAME if i == TICKET else eg.item_name(i)


F_FSD = "316569f547a015a4d925363bf54528d0"
F_GROUP_HEADER = "d5eca63a7e5eaee48899c013c8d3a930"
F_ITEM_ROW = "cebdd2b05d27a7a489ea7e2689ab6c7c"
F_FILTER_NODE = "94246d45f6b1ec94b9f90857cc345b28"
F_ALL_NODE = "32286e09c4e97544c85f83e01fdbeca7"
F_RESET = "f63a4bd3ee63bcb42af4f5150b7d102e"
GROUP_ITEMTYPE = "LABEL_FilterGroup_Itemtype"
KEY_ALL = "LABEL_CardActionKindFilter_ALL"
KINDS = ("Powerup", "Unlock", "Ticket")


def kind_key(kind):
    return "LABEL_FilterItem_Itemtype_" + kind


def filter_kind(i):
    """the item's kind, as ItemNode.IsShowNode sorts EVERY's: a ticket (pis_midivision 3) -> Ticket, a CardPowerupItem (mi_effect1 21) -> Powerup, a CardCombineItem (31) -> Unlock."""
    if i == TICKET:
        return "Ticket"
    if i in eg.ITEM_KEY.values():
        return "Unlock"
    return "Powerup"


def shown_rows(items, kinds=None):
    """the rows the list shows with the フィルタ's checked kinds (None: すべて, every row)."""
    return [i for i in rows_of(items) if kinds is None or filter_kind(i) in kinds]


HEADER_H, SPACER_H, ROW_H_FILTER, BOTTOM_H, PER_ROW = 39.0, 30.0, 91.0, 20.0, 3
RESET_MARGIN = 80.0
CONTENT_CAP = 980
TOGGLE = "Toggle/ToggleButton/ButtonSize/ButtonImagePosition/Checkmark"


def layout_height(groups):
    rows = sum(1 + (len(keys) + PER_ROW - 1) // PER_ROW for keys in groups)
    return len(groups) * (HEADER_H + SPACER_H) + rows * ROW_H_FILTER + BOTTOM_H


def filter_node(key, on, all_node=False):
    """ItemNode.SetValue: no sprite for the key in FilterKeyNamedSprites (the item kinds have none) -> LabelOnlyPane with the key's text."""
    n = gm.load(F_ALL_NODE if all_node else F_FILTER_NODE)
    if not all_node:
        gm.edit(n, texts={"LabelOnlyPane/Label": loc(key, key)}, active={"LabelAndImagePane": False, "LabelOnlyPane": True})
    gm.edit(n, active={TOGGLE: on})
    return n


def filter_dialog(checked=None):
    """FilterSorterDialog.SetValue for ItemFilter: title LABEL_CommonFilterDialog_Title."""
    d = gm.load(F_FSD)
    gm.edit(d, texts={"TitleText": loc("LABEL_CommonFilterDialog_Title", "フィルタ")})
    h = layout_height([KINDS])
    content = d.find("Content")
    assert h <= gm.ep.content_height(h, cap=CONTENT_CAP), h
    content.find("Scroll View").active = False
    bg = next(k for k in content.children if k.name == "ContentsBg")
    bg.active = True
    bg.rt = dict(bg.rt, size=(bg.rt["size"][0], h))
    lg = bg.find("LayoutGroup")
    head = gm.load(F_GROUP_HEADER)
    gm.edit(head, texts={"CaptionText": loc(GROUP_ITEMTYPE, GROUP_ITEMTYPE)})
    gm.graft(lg, head, anchor=(0.0, 1.0))
    rows = [[filter_node(KEY_ALL, checked is None, all_node=True)]]
    nodes = [filter_node(kind_key(k), checked is not None and k in checked) for k in KINDS]
    rows += [nodes[i:i + PER_ROW] for i in range(0, len(nodes), PER_ROW)]
    for r in rows:
        row = gm.load(F_ITEM_ROW)
        for n in r:
            gm.graft(row.find("LayoutGroup"), n, anchor=(0.0, 0.5))
        gm.graft(lg, row, anchor=(0.0, 1.0))
    gm.ep.place_buttons(d, [("MidLeftButtonPosition", gm.ebutton("default", loc("BUTTON_Cancel", "キャンセル"))),
                            ("MidRightButtonPosition", gm.ebutton("primary", loc("BUTTON_Decide", "決定"))),
                            ("Content/ResetButtonPosition", gm.load(F_RESET))])
    return d, gm.ep.content_height(h + RESET_MARGIN, cap=CONTENT_CAP)


@contextlib.contextmanager
def raw_masks():
    """the popup window drawn with its RawImage masks (Renderer.raw_image_masks): each of HeaderMask / CenterMask / FooterMask clips its image to its own band, as in EVERY."""
    R = gm.ed.Renderer
    before = R.raw_image_masks
    R.raw_image_masks = True
    try:
        yield
    finally:
        R.raw_image_masks = before


def filter_popup(base, checked=None):
    """the フィルタ dialog over the bottom screen `base`."""
    d, h = filter_dialog(checked)
    with raw_masks():
        return gm.popup(base, d, h)[0]


def icon_of(i):
    return gm.TICKET_ICON if i == TICKET else gm.item_icon(i)


def set_icon(node, i):
    """ItemNode's Icon as IconManager sets it."""
    if i == TICKET:
        fm.ticket_sprite(node)
    else:
        node.image = dict(node.image, sprite_ref=gm.ref(icon_of(i)), sprite=icon_of(i))


def item_row(i, own, cmd=None, cover=None):
    """ItemNode as SetValue fills it: ItemName, Help (server text, none for the plugin's items: empty), the count (LABEL_ItemList_ItemNum), Icon, no expiry."""
    n = gm.load(F_ITEMNODE)
    gm.edit(n, texts={"ItemName": name_of(i), "Help": "",
                      "ItemNum": loc("LABEL_ItemList_ItemNum", "{0}").replace("{0}", str(own))},
            active={"ExpirationDateBg": False})
    set_icon(n.find("Icon"), i)
    cmd = cmd or command(i)
    low = cmd == "exchange" and own < need_of(i) if cover is None else cover
    b = gm.load(F_BTN_LOCKED)
    gm.edit(b, texts={"Label": loc(CMD[cmd])}, active={"LockedCover": low})
    gm.graft(n.find("ButtonPosition"), b)
    n.name = "ItemNode"
    return n


FILTER_ICON = "btn_filter/ButtonSize/ButtonImagePosition/Icon"


def scene22(filtered=False):
    """level22's Canvas as the plugin draws EVERY's scenes: CommonHeader with its Background and SceneTitle only, the safe area the whole screen."""
    cv = gm.load("level22", S22 + "/Canvas")
    for k in cv.find("SafeAreaPanel/CommonHeader").children:
        k.active = k.name in ("Background", "DummyParent")
    sa = cv.find("SafeAreaPanel")
    sa.rt = dict(sa.rt, amin=(0.0, 0.0), amax=(1.0, 1.0), pos=(0.0, 0.0), size=(0.0, 0.0))
    gm.edit(cv, texts={"SceneTitle": loc("LABEL_ItemList_Title", "アイテムリスト")})
    if filtered:
        gm.edit(cv, sprites={FILTER_ICON: "icon_function_filter_on"})
    return cv


def show_empty(cv):
    """UpdateFilter with every row hidden: EmptyMessageFrame with LABEL_ItemList_CanNotShow."""
    gm.edit(cv, texts={"EmptyMessage": loc("LABEL_ItemList_CanNotShow", "")}, active={"EmptyMessageFrame": True})


_LG = []


def layout_group():
    """level22's Content VerticalLayoutGroup: (padding top, spacing) in units."""
    if not _LG:
        lg = scene22().find(LIST + "/ViewPort/Content").layout_group
        _LG.append((lg["pad"][2], lg["spacing"]))
    return _LG[0]


def content_h(n):
    """the Content's height with n rows (units): its padding, the rows, the gaps."""
    top, gap = layout_group()
    return top + n * ROW_H + max(0, n - 1) * gap if n else 0.0


def pitch_px():
    top, gap = layout_group()
    return (ROW_H + gap) * S


_VIEW = []


def viewport():
    """the ViewPort's px rect (x0, y0, x1, y1) on the bottom screen, from a render of the scene."""
    if not _VIEW:
        _img, r = fm.draw("level22", S22, "BackgroundCanvas", None, scene22(), rects=[LIST + "/ViewPort"])
        v = list(r.values())[0]
        _VIEW.append((v.x, v.y, v.x + v.w, v.y + v.h))
    return _VIEW[0]


def scroll_max_px(n):
    """the list's scroll at its end in whole px (0: the rows fit)."""
    vx0, vy0, vx1, vy1 = viewport()
    return max(0, int(round(content_h(n) * S - (vy1 - vy0))))


def row_top_px(k):
    """the scroll (px) that puts row k at the viewport's top."""
    top, gap = layout_group()
    return int(round((top + k * (ROW_H + gap)) * S))


def set_bar(sv, n, scroll_px):
    """level22's Scrollbar (scroll_line track, scroll_bar Handle) for n rows scrolled scroll_px: the handle's anchors as Unity's Scrollbar sets them (size = viewport / content, value = 1 - scroll / (content - viewport))."""
    bar = sv.find("Scrollbar")
    vx0, vy0, vx1, vy1 = viewport()
    vp, ch = (vy1 - vy0) / S, content_h(n)
    bar.active = ch > vp + 0.5
    if not bar.active:
        return
    size = vp / ch
    value = 1.0 - (scroll_px / S) / max(1.0, ch - vp)
    h = bar.find("Sliding Area/Handle")
    lo = value * (1.0 - size)
    h.rt = dict(h.rt, amin=(0.0, lo), amax=(1.0, lo + size), size=(h.rt["size"][0], 0.0), pos=(0.0, 0.0))


def page(items, scroll_px=0, bar_rows=None, kinds=None):
    """level22's Canvas with the rows of `items`, the content moved up scroll_px px, the scrollbar set (for bar_rows rows instead of the rows shown)."""
    cv = scene22(kinds is not None)
    sv = cv.find(LIST)
    content = sv.find("ViewPort/Content")
    rows = shown_rows(items, kinds)
    if rows_of(items) and not rows:
        show_empty(cv)
    for i in rows:
        gm.graft(content, item_row(i, items[i]), anchor=(0.5, 1.0))
    content.rt = dict(content.rt, pos=(content.rt["pos"][0], scroll_px / S))
    set_bar(sv, len(rows) if bar_rows is None else bar_rows, scroll_px)
    return cv


def row_page(i, own, cmd=None, cover=None):
    """level22's Canvas with one row (item_row's cmd / cover) at the list's top, the scrollbar off."""
    cv = scene22()
    sv = cv.find(LIST)
    gm.graft(sv.find("ViewPort/Content"), item_row(i, own, cmd, cover), anchor=(0.5, 1.0))
    set_bar(sv, 1, 0)
    return cv


def list_page(items, scroll_px=0, kinds=None):
    """the bottom screen: level22's BackgroundCanvas (common_bg), the Canvas over it, the small back."""
    return fm.draw("level22", S22, "BackgroundCanvas", None, page(items, scroll_px, kinds=kinds),
                   plate_fixed=gm.plate_scales())


def top_screen():
    """level22's BackgroundCanvas (common_bg) on the top screen: EVERY's list has no top screen."""
    return gm.render(gm.load("level22", S22 + "/BackgroundCanvas"), fm.TOP_UNITS)


MOCK_EXTRA = {eg.ITEM_ENCYCLOPEDIA: 2, eg.ITEM_KAKERA[2]: 7, eg.ITEM_KAKERA[3]: 2, eg.ITEM_KAKERA[4]: 1,
              eg.ITEM_KEY[2]: 3, eg.ITEM_KEY[3]: 1, eg.ITEM_KEY[4]: 1}
MOCK_TICKETS = 45


def mock_items():
    items = dict(gm.state()["items"])
    items.update(MOCK_EXTRA)
    items[TICKET] = MOCK_TICKETS
    return items


def exchanged(items, src):
    """the items after src's exchange."""
    n, dst = eg.exchange_of(src)
    out = dict(items)
    out[src] -= n
    out[dst] = out.get(dst, 0) + 1
    return out


def frames():
    """[(name, pair)] of the states the docstring lists."""
    items = mock_items()
    rows = rows_of(items)
    top = top_screen()
    out = [("IL2_list_top", gm.pair(top, list_page(items, 0)))]
    out.append(("IL3_list_kakera_keys", gm.pair(top, list_page(items, row_top_px(rows.index(eg.ITEM_KAKERA[2]))))))
    out.append(("IL3b_list_end", gm.pair(top, list_page(items, scroll_max_px(len(rows))))))
    src = next(i for i in rows if command(i) == "exchange" and items[i] >= need_of(i))
    n, dst = eg.exchange_of(src)
    d, h = gm.exchange_confirm(src, dst, n, items[src], items.get(dst, 0))
    out.append(("IL4_exchange_confirm", gm.pair(top, gm.popup(list_page(items, 0), d, h)[0])))
    after = exchanged(items, src)
    d, h = gm.exchange_result(src, dst, after[dst])
    out.append(("IL5_exchange_result", gm.pair(top, gm.popup(list_page(after, 0), d, h)[0])))
    low = eg.ITEM_KEY[2]
    short = dict(items)
    short[low] = need_of(low) - 1
    out.append(("IL6_row_count_low", gm.pair(top, list_page(short, row_top_px(rows_of(short).index(low))))))
    out += filter_frames(items, top)
    return out


FILTER_MOCK = {"Unlock"}


def no_keys(items):
    return {i: n for i, n in items.items() if i not in eg.ITEM_KEY.values()}


def filter_frames(items, top):
    base = list_page(items, 0)
    return [("IL8_filter_open", gm.pair(top, filter_popup(base))),
            ("IL9_filter_one_kind", gm.pair(top, filter_popup(base, {"Powerup"}))),
            ("IL10_list_unlock", gm.pair(top, list_page(items, 0, FILTER_MOCK))),
            ("IL11_list_filter_empty", gm.pair(top, list_page(no_keys(items), 0, FILTER_MOCK)))]


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
    os.makedirs(out, exist_ok=True)
    for name, p in frames():
        gm.save(p, os.path.join(out, name + ".png"))
        print("wrote", os.path.join(out, name + ".png"))


if __name__ == "__main__":
    main(sys.argv[1:])
